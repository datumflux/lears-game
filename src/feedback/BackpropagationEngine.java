// BackpropagationEngine.java
package feedback;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;
import feedback.MessageImpactTracker.MessageType;

/**
 * 역전파 알고리즘을 사용하여 메시지 타입별 부하 기여도를 학습
 *
 * 동작 원리:
 * 1. Forward Pass: 메시지 전송 → 서버 요청 증가 → 부하 증가
 * 2. Backward Pass: 부하 증가 → 원인 요청 추적 → 원인 메시지 식별
 * 3. 가중치 업데이트: 식별된 메시지의 영향도를 학습률 기반으로 조정
 */
public class BackpropagationEngine {

    // 메시지 타입별 학습된 가중치 (0~1, 높을수록 부하에 큰 영향)
    private final Map<MessageType, Double> learnedWeights;

    // 메시지 타입별 누적 그래디언트
    private final Map<MessageType, Double> gradientAccumulator;

    // 학습률 (learning rate) - 0.01 → 0.03로 조정 (학습 속도 적정화)
    private static final double LEARNING_RATE = 0.03;

    // 모멘텀 계수 (이전 그래디언트의 영향)
    private static final double MOMENTUM = 0.9;

    // 정규화 계수 (과적합 방지) - 0.0005 → 0.001로 증가 (가중치 고착 방지)
    private static final double REGULARIZATION = 0.001;

    // 가중치 감쇠 (시간이 지나면 가중치가 중립으로 회귀) - 0.998 → 0.996로 감소 (회귀 강화)
    private static final double WEIGHT_DECAY = 0.996;

    // 목표 부하 수준 (0~1) - 0.45 → 0.70으로 현실화
    public static final double TARGET_LOAD = 0.70;

    // 이전 그래디언트 (모멘텀용)
    private final Map<MessageType, Double> previousGradients;

    // MessageImpactTracker 참조 (예측용)
    private MessageImpactTracker impactTracker;

    // 타입별 마지막 전송 시간 (최대 간격 보장용)
    private final Map<MessageType, Long> lastTransmissionTime;

    // 타입별 실제 전송 간격 추적 (통계용)
    private final Map<MessageType, Long> actualTransmissionIntervals;

    // REGRESSION 모드용: 메시지 시퀀스 번호 (결정론적 blocking)
    private final Map<MessageType, AtomicLong> messageSequenceNumbers;

    public BackpropagationEngine() {
        this.learnedWeights = new ConcurrentHashMap<>();
        this.gradientAccumulator = new ConcurrentHashMap<>();
        this.previousGradients = new ConcurrentHashMap<>();
        this.lastTransmissionTime = new ConcurrentHashMap<>();
        this.actualTransmissionIntervals = new ConcurrentHashMap<>();
        this.messageSequenceNumbers = new ConcurrentHashMap<>();

        // 초기 가중치 설정 (메시지 타입별 차별화)
        long now = System.currentTimeMillis();
        for (MessageType type : MessageType.values()) {
            learnedWeights.put(type, getInitialWeightForType(type));
            gradientAccumulator.put(type, 0.0);
            previousGradients.put(type, 0.0);
            lastTransmissionTime.put(type, now);
            actualTransmissionIntervals.put(type, getBaseIntervalForType(type));
            messageSequenceNumbers.put(type, new AtomicLong(0));
        }
    }

    /**
     * 메시지 타입별 초기 가중치 (중요도에 따라 차별화)
     * 낮은 가중치 = 낮은 부하 기여도 = 높은 전송 우선순위
     */
    private double getInitialWeightForType(MessageType type) {
        switch (type) {
            case PLAYER_DEATH:      return 0.1;  // 매우 중요 (즉시 전송)
            case DAMAGE_DEALT:      return 0.2;  // 중요 (거의 차단 안 함)
            case PROJECTILE_FIRED:  return 0.4;  // 보통 중요
            case CONE_ATTACK:       return 0.5;  // 보통
            case OWN_STATE:         return 0.7;  // 차단 가능
            case NEARBY_PLAYERS:    return 0.7;  // 차단 가능
            default:                return 0.5;
        }
    }

    /**
     * 메시지 타입별 최소 가중치 (학습 후에도 유지할 최소값)
     */
    private double getMinWeightForType(MessageType type) {
        switch (type) {
            case PLAYER_DEATH:      return 0.05; // 거의 차단 안 함
            case DAMAGE_DEALT:      return 0.10;
            case PROJECTILE_FIRED:  return 0.20;
            case CONE_ATTACK:       return 0.30;
            case OWN_STATE:         return 0.50; // 최소 50% 차단 가능
            case NEARBY_PLAYERS:    return 0.50;
            default:                return 0.30;
        }
    }

    /**
     * 메시지 타입별 최대 가중치 (학습으로 도달 가능한 최대값)
     */
    private double getMaxWeightForType(MessageType type) {
        switch (type) {
            case PLAYER_DEATH:      return 0.30; // 최대 30% 차단
            case DAMAGE_DEALT:      return 0.40;
            case PROJECTILE_FIRED:  return 0.70;
            case CONE_ATTACK:       return 0.80;
            case OWN_STATE:         return 0.95; // 최대 95% 차단 가능
            case NEARBY_PLAYERS:    return 0.95;
            default:                return 0.90;
        }
    }

    /**
     * 메시지 타입별 기본 전송 간격 (밀리초)
     * 차단되더라도 이 간격을 최대 간격으로 보장
     */
    private long getBaseIntervalForType(MessageType type) {
        switch (type) {
            case OWN_STATE:
            case NEARBY_PLAYERS:
                return 50;   // 20fps (부드러운 움직임)

            case PROJECTILE_FIRED:
            case CONE_ATTACK:
                return 100;  // 10fps (이벤트)

            case DAMAGE_DEALT:
            case PLAYER_DEATH:
                return 0;    // 즉시 전송

            default:
                return 100;
        }
    }

    /**
     * 메시지 타입별 최대 차단율 (게임플레이 품질 보장)
     */
    private double getMaxBlockRateForType(MessageType type) {
        switch (type) {
            case PLAYER_DEATH:      return 0.05;  // 최대 5% 차단
            case DAMAGE_DEALT:      return 0.10;  // 최대 10% 차단
            case PROJECTILE_FIRED:  return 0.50;  // 최대 50% 차단
            case CONE_ATTACK:       return 0.50;  // 최대 50% 차단
            case OWN_STATE:         return 0.90;  // 최대 90% 차단
            case NEARBY_PLAYERS:    return 0.90;  // 최대 90% 차단
            default:                return 0.80;
        }
    }

    /**
     * MessageImpactTracker 설정 (예측 기능 활성화)
     */
    public void setImpactTracker(MessageImpactTracker tracker) {
        this.impactTracker = tracker;
    }

    /**
     * Forward Pass + Backward Pass + Weight Update
     *
     * @param impacts 현재 측정된 메시지별 영향도
     * @param currentLoad 현재 서버 부하 (0~1)
     */
    public void train(Map<MessageType, Double> impacts, double currentLoad) {
        // Loss 계산: 목표 부하와 실제 부하의 차이
        double loss = currentLoad - TARGET_LOAD;

        // 부하가 목표보다 높으면 loss > 0, 낮으면 loss < 0
        if (Math.abs(loss) < 0.05) {
            // 부하가 적정 수준이면 학습하지 않음 (0.1 → 0.05로 낮춰 더 자주 학습)
            return;
        }

        // Backward Pass: 각 메시지 타입의 그래디언트 계산
        for (MessageType type : MessageType.values()) {
            double impact = impacts.getOrDefault(type, 0.0);

            // 그래디언트 = 손실 × 메시지 영향도
            // loss > 0 (과부하)이고 impact가 크면 → 양의 그래디언트 (가중치 증가)
            // loss < 0 (저부하)이고 impact가 크면 → 음의 그래디언트 (가중치 감소)
            double gradient = loss * impact;

            // 정규화 항 추가 (L2 regularization)
            double weight = learnedWeights.get(type);
            gradient += REGULARIZATION * weight;

            // 모멘텀 적용 (이전 그래디언트 반영)
            double prevGradient = previousGradients.get(type);
            gradient = MOMENTUM * prevGradient + (1 - MOMENTUM) * gradient;

            // 그래디언트 누적
            gradientAccumulator.put(type, gradient);
            previousGradients.put(type, gradient);
        }

        // Weight Update
        updateWeights();
    }

    /**
     * 가중치 업데이트 (타입별 범위 제한 적용)
     */
    private void updateWeights() {
        for (MessageType type : MessageType.values()) {
            double currentWeight = learnedWeights.get(type);
            double gradient = gradientAccumulator.get(type);

            // 가중치 업데이트: w = w + learning_rate × gradient
            // 부하가 높고 해당 메시지 영향이 크면 가중치 증가
            double newWeight = currentWeight + LEARNING_RATE * gradient;

            // 타입별 최소/최대 범위 제한 (차별화된 학습)
            double minWeight = getMinWeightForType(type);
            double maxWeight = getMaxWeightForType(type);
            newWeight = Math.max(minWeight, Math.min(maxWeight, newWeight));

            // 가중치 감쇠 적용 (초기 가중치로 회귀)
            double initialWeight = getInitialWeightForType(type);
            newWeight = newWeight * WEIGHT_DECAY + initialWeight * (1 - WEIGHT_DECAY);

            learnedWeights.put(type, newWeight);
        }

        // 그래디언트 초기화
        for (MessageType type : MessageType.values()) {
            gradientAccumulator.put(type, 0.0);
        }
    }

    /**
     * 특정 메시지 타입의 학습된 가중치 조회
     * @return 0~1 사이 값, 1에 가까울수록 부하에 큰 영향
     */
    public double getWeight(MessageType type) {
        return learnedWeights.getOrDefault(type, 0.5);
    }

    /**
     * 모든 가중치 조회
     */
    public Map<MessageType, Double> getAllWeights() {
        return new ConcurrentHashMap<>(learnedWeights);
    }

    /**
     * 메시지 타입의 전송 우선순위 계산
     * 가중치가 높을수록 (부하 기여도가 클수록) 우선순위가 낮음
     *
     * @return 0~1, 1에 가까울수록 높은 우선순위 (전송 권장)
     */
    public double getTransmissionPriority(MessageType type) {
        double weight = getWeight(type);
        // 가중치를 반전: 부하 기여도가 높으면 우선순위 낮음
        return 1.0 - weight;
    }

    /**
     * 메시지 전송 여부 결정 (확률 기반) - 기존 reactive 방식
     *
     * @deprecated 예측 기반 방식인 shouldTransmitPredictive() 사용 권장
     */
    @Deprecated
    public boolean shouldTransmit(MessageType type, double currentLoad) {
        return shouldTransmitPredictive(type, currentLoad, 1);
    }

    /**
     * 메시지 전송 여부 결정 (예측 기반 + 최대 간격 보장 + 큐 기반 동적 차단)
     *
     * 개선 사항:
     * 1. 기본 간격 보장: 게임플레이 품질을 위해 강제 전송 (차단되더라도 최대 간격 유지)
     * 2. 예측 기반 판단: 현재 부하가 아닌 미래 예측 부하 기준
     * 3. 큐 크기 기반 동적 차단: 큐가 높으면 더 공격적으로 차단
     * 4. 타입별 차별화된 차단: 중요 메시지(damage, death)는 거의 차단 안 함
     *
     * @param type 메시지 타입
     * @param currentLoad 현재 부하 (0~1)
     * @param messageCount 전송할 메시지 개수 (예측용)
     * @return true: 전송 허용, false: 전송 차단
     */
    public boolean shouldTransmitPredictive(MessageType type, double currentLoad,
                                           int messageCount) {
        return shouldTransmitPredictiveWithQueue(type, currentLoad, messageCount, 0);
    }

    /**
     * 회귀 기반 전송 여부 결정 (REGRESSION 모드)
     *
     * 선형 회귀 분석을 통한 부하 제어:
     * - 회귀식: ΔLoad = α × messageCount + β
     * - 목표: currentLoad + ΔLoad ≤ TARGET_LOAD 유지
     * - 허용 전송량 = (TARGET_LOAD - currentLoad - β) / α
     * - 결정론적 throttling (확률 없음)
     *
     * @param type 메시지 타입
     * @param currentLoad 현재 부하 (0~1)
     * @param messageCount 전송할 메시지 개수
     * @param currentQueueSize 현재 큐 크기
     * @return true: 전송 허용, false: 전송 차단
     */
    public boolean shouldTransmitRegression(MessageType type, double currentLoad,
                                           int messageCount, int currentQueueSize) {
        long currentTime = System.currentTimeMillis();
        long lastSent = lastTransmissionTime.getOrDefault(type, 0L);
        long timeSinceLastSent = currentTime - lastSent;

        // 1. 중요 메시지 즉시 전송
        if (type == MessageType.DAMAGE_DEALT || type == MessageType.PLAYER_DEATH) {
            actualTransmissionIntervals.put(type, timeSinceLastSent);
            lastTransmissionTime.put(type, currentTime);
            messageSequenceNumbers.get(type).incrementAndGet();
            return true;
        }

        // 2. 기본 간격 보장
        long baseInterval = getBaseIntervalForType(type);
        if (baseInterval > 0 && timeSinceLastSent >= baseInterval) {
            if (currentLoad < 0.85) {
                actualTransmissionIntervals.put(type, timeSinceLastSent);
                lastTransmissionTime.put(type, currentTime);
                messageSequenceNumbers.get(type).incrementAndGet();
                return true;
            }
        }

        // 3. 부하가 낮으면 모두 전송
        if (currentLoad < TARGET_LOAD) {
            actualTransmissionIntervals.put(type, timeSinceLastSent);
            lastTransmissionTime.put(type, currentTime);
            messageSequenceNumbers.get(type).incrementAndGet();
            return true;
        }

        // 4. 회귀 분석으로 throttle 비율 계산
        double throttleRatio = calculateRegressionThrottleRatio(type, currentLoad, currentQueueSize);

        // 5. 결정론적 blocking (확률 제거)
        // 예: throttleRatio=0.7이면 10개 중 7개만 전송
        long seqNum = messageSequenceNumbers.get(type).incrementAndGet();
        boolean shouldSend = (seqNum % 10) < (throttleRatio * 10);

        if (shouldSend) {
            actualTransmissionIntervals.put(type, timeSinceLastSent);
            lastTransmissionTime.put(type, currentTime);
        }

        return shouldSend;
    }

    /**
     * 회귀 분석 기반 throttle 비율 계산
     *
     * 핵심 로직:
     * - 회귀식: ΔLoad = α × messageCount + β (데이터에서 학습)
     * - 목표 조건: currentLoad + ΔLoad ≤ TARGET_LOAD
     * - 허용 메시지 수: maxMessages = (TARGET_LOAD - currentLoad - β) / α
     * - throttle 비율: maxMessages / expectedMessages
     *
     * @param type 메시지 타입
     * @param currentLoad 현재 부하 (0~1)
     * @param currentQueueSize 현재 큐 크기
     * @return throttle 비율 (0.1 ~ 1.0)
     */
    private double calculateRegressionThrottleRatio(MessageType type, double currentLoad,
                                                    int currentQueueSize) {
        // 회귀 모델이 없으면 폴백
        if (impactTracker == null || !impactTracker.isRegressionModelValid(type)) {
            return calculateFallbackThrottleRatio(type, currentLoad, currentQueueSize);
        }

        // 학습된 회귀 계수 조회
        double alpha = impactTracker.getRegressionAlpha(type);  // 메시지당 부하 증가량
        double beta = impactTracker.getRegressionBeta(type);    // 기본 부하 증가량 (절편)

        // 허용 가능한 부하 여유분
        double loadHeadroom = TARGET_LOAD - currentLoad;

        // α가 0이거나 음수면 폴백 (회귀 모델 이상)
        if (alpha <= 0.0001) {
            return calculateFallbackThrottleRatio(type, currentLoad, currentQueueSize);
        }

        // 회귀식 역산: 허용 가능한 메시지 수 계산
        // currentLoad + (α × maxMessages + β) = TARGET_LOAD
        // maxMessages = (TARGET_LOAD - currentLoad - β) / α
        double maxAllowedMessages = (loadHeadroom - beta) / alpha;

        // 예상 메시지 수 (100ms 윈도우 기준, 타입별 평균)
        double expectedMessages = getExpectedMessagesPerWindow(type);

        // throttle 비율 계산
        double throttleRatio;
        if (maxAllowedMessages <= 0) {
            // 이미 과부하 → 최소 전송
            throttleRatio = 0.1;
        } else if (maxAllowedMessages >= expectedMessages) {
            // 여유 있음 → 모두 전송
            throttleRatio = 1.0;
        } else {
            // 비율 계산
            throttleRatio = maxAllowedMessages / expectedMessages;
        }

        // 큐 크기 기반 추가 차단
        if (currentQueueSize > 1000) {
            double queuePenalty = Math.min((currentQueueSize - 1000) / 10000.0, 0.1);
            throttleRatio -= queuePenalty;
        }

        // 범위 제한 (최소 10%는 전송)
        return Math.max(0.1, Math.min(1.0, throttleRatio));
    }

    /**
     * 폴백 throttle 비율 계산 (회귀 모델이 없을 때)
     */
    private double calculateFallbackThrottleRatio(MessageType type, double currentLoad,
                                                  int currentQueueSize) {
        double overload = currentLoad - TARGET_LOAD;
        double fallbackWeight = getFallbackWeight(type);

        double queuePenalty = 0.0;
        if (currentQueueSize > 1000) {
            queuePenalty = Math.min((currentQueueSize - 1000) / 10000.0, 0.1);
        }

        double throttleRatio = 1.0 - (fallbackWeight * overload * 3.0 + queuePenalty);
        return Math.max(0.1, Math.min(1.0, throttleRatio));
    }

    /**
     * 타입별 100ms 윈도우당 예상 메시지 수
     */
    private double getExpectedMessagesPerWindow(MessageType type) {
        switch (type) {
            case OWN_STATE:         return 10.0;  // 자주 발생
            case NEARBY_PLAYERS:    return 20.0;  // 매우 자주 발생
            case PROJECTILE_FIRED:  return 5.0;
            case CONE_ATTACK:       return 3.0;
            case DAMAGE_DEALT:      return 2.0;
            case PLAYER_DEATH:      return 0.5;
            default:                return 5.0;
        }
    }

    /**
     * 폴백 가중치 (회귀 모델이 없을 때 사용)
     */
    private double getFallbackWeight(MessageType type) {
        switch (type) {
            case PLAYER_DEATH:      return 0.1;
            case DAMAGE_DEALT:      return 0.2;
            case PROJECTILE_FIRED:  return 0.5;
            case CONE_ATTACK:       return 0.6;
            case OWN_STATE:         return 0.8;
            case NEARBY_PLAYERS:    return 0.8;
            default:                return 0.5;
        }
    }

    /**
     * 메시지 전송 여부 결정 (큐 크기 포함)
     *
     * @param type 메시지 타입
     * @param currentLoad 현재 부하 (0~1)
     * @param messageCount 전송할 메시지 개수 (예측용)
     * @param currentQueueSize 현재 큐 크기
     * @return true: 전송 허용, false: 전송 차단
     */
    public boolean shouldTransmitPredictiveWithQueue(MessageType type, double currentLoad,
                                                     int messageCount, int currentQueueSize) {
        long currentTime = System.currentTimeMillis();
        long lastSent = lastTransmissionTime.getOrDefault(type, 0L);
        long timeSinceLastSent = currentTime - lastSent;

        // ===== 0. 중요 메시지 즉시 전송 보장 (게임플레이 필수) =====
        if (type == MessageType.DAMAGE_DEALT || type == MessageType.PLAYER_DEATH) {
            // 피해/사망 메시지는 학습 정책 무시하고 항상 전송
            actualTransmissionIntervals.put(type, timeSinceLastSent);
            if (util.LogConfig.DEBUG_INTERVAL) {
                System.out.println("[DEBUG-INTERVAL] " + type + ": CRITICAL MESSAGE, ALWAYS SEND");
            }
            lastTransmissionTime.put(type, currentTime);
            return true;
        }

        // ===== 1. 기본 간격 보장 (플레이 품질 유지) =====
        long baseInterval = getBaseIntervalForType(type);
        if (baseInterval > 0 && timeSinceLastSent >= baseInterval) {
            // 기본 간격 도달 → 강제 전송 (부드러운 움직임 보장)
            // 부하가 극도로 높지 않으면 (< 0.85) 무조건 전송
            if (currentLoad < 0.85) {
                actualTransmissionIntervals.put(type, timeSinceLastSent);
                if (util.LogConfig.DEBUG_INTERVAL) {
                    System.out.println("[DEBUG-INTERVAL] " + type + ": BASE INTERVAL at " + timeSinceLastSent +
                                     "ms (base=" + baseInterval + "ms), FORCED SEND");
                }
                lastTransmissionTime.put(type, currentTime);
                return true;
            }
        }

        // ===== 2. 미래 부하 예측 =====
        double predictedLoad = currentLoad;

        if (impactTracker != null) {
            // 예측 모델 사용 가능하면 미래 부하 예측
            predictedLoad = impactTracker.predictLoadAfterTransmission(
                type, currentLoad, messageCount
            );
        }

        // 예측 부하가 target (여유 없이 목표 이하) 이하면 전송
        if (predictedLoad <= TARGET_LOAD) {
            actualTransmissionIntervals.put(type, timeSinceLastSent);
            if (util.LogConfig.DEBUG_INTERVAL) {
                System.out.println("[DEBUG-INTERVAL] " + type + ": PREDICTED OK at " + timeSinceLastSent +
                                 "ms (load=" + String.format("%.3f", predictedLoad) + " <= " +
                                 String.format("%.2f", TARGET_LOAD) + ")");
            }
            lastTransmissionTime.put(type, currentTime);
            return true;
        }

        // ===== 3. 예측 부하가 높으면 확률적 차단 (큐 크기 반영) =====
        double weight = getWeight(type);

        // 부하 초과 정도 계산 (0~1)
        double overload = Math.min(
            (predictedLoad - TARGET_LOAD) / (1.0 - TARGET_LOAD),
            1.0
        );

        // 큐 크기 기반 추가 차단 (큐가 1000 이상이면 차단율 증가)
        double queuePenalty = 0.0;
        if (currentQueueSize > 1000) {
            // 큐 1000~2000 → 0~0.15 추가 차단 (0.2 → 0.15로 완화)
            queuePenalty = Math.min((currentQueueSize - 1000) / 6666.0, 0.15);
        }

        // 차단 확률 = weight × overload × 1.2 + queuePenalty (2.5 → 1.2로 완화)
        double blockProbability = weight * overload * 1.2 + queuePenalty;

        // 타입별 최대 차단율 제한
        double maxBlockRate = getMaxBlockRateForType(type);
        blockProbability = Math.min(blockProbability, maxBlockRate);

        // 확률적 전송 결정
        boolean shouldSend = Math.random() > blockProbability;

        if (shouldSend) {
            actualTransmissionIntervals.put(type, timeSinceLastSent);
            if (util.LogConfig.DEBUG_INTERVAL) {
                System.out.println("[DEBUG-INTERVAL] " + type + ": PROBABILISTIC SEND at " + timeSinceLastSent +
                                 "ms (blockProb=" + String.format("%.2f", blockProbability) +
                                 ", queue=" + currentQueueSize + ")");
            }
            lastTransmissionTime.put(type, currentTime);
        } else {
            if (util.LogConfig.DEBUG_INTERVAL) {
                System.out.println("[DEBUG-INTERVAL] " + type + ": BLOCKED (blockProb=" +
                                 String.format("%.2f", blockProbability) + ", queue=" + currentQueueSize + ")");
            }
        }

        return shouldSend;
    }


    /**
     * 메시지 타입별 제한 비율 계산
     * @param currentLoad 현재 부하
     * @return 0~1, 전송할 메시지의 비율
     */
    public double getThrottleRatio(MessageType type, double currentLoad) {
        if (currentLoad < TARGET_LOAD) {
            return 1.0; // 부하 낮음 → 제한 없음
        }

        double weight = getWeight(type);
        double overload = currentLoad - TARGET_LOAD; // 초과 부하

        // 부하 기여도가 높고 초과 부하가 클수록 더 많이 제한 (2.0 → 3.0으로 증가)
        double throttleRatio = 1.0 - (weight * overload * 3.0);

        return Math.max(0.05, Math.min(1.0, throttleRatio)); // 최소 5%는 전송 (10% → 5%)
    }

    /**
     * 학습 통계 출력
     */
    public void printWeights() {
        System.out.println("\n=== Backpropagation Learned Weights ===");
        System.out.println("(Higher weight = Higher impact on load)");

        // 가중치 순으로 정렬 출력
        learnedWeights.entrySet().stream()
            .sorted((e1, e2) -> {
                int cmp = Double.compare(e2.getValue(), e1.getValue());
                // 동일 가중치일 경우 타입 이름으로 안정적 정렬
                if (cmp == 0) {
                    return e1.getKey().name().compareTo(e2.getKey().name());
                }
                return cmp;
            })
            .forEach(entry -> {
                MessageType type = entry.getKey();
                double weight = entry.getValue();
                double priority = getTransmissionPriority(type);
                long interval = actualTransmissionIntervals.getOrDefault(type, 100L);
                System.out.printf("%s: weight=%.3f, priority=%.3f, actual_interval=%dms\n",
                    type, weight, priority, interval);
            });

        System.out.println("========================================\n");
    }

    /**
     * 실제 메시지 전송 간격 조회 (통계용)
     */
    public long getActualTransmissionInterval(MessageType type) {
        return actualTransmissionIntervals.getOrDefault(type, 100L);
    }

    /**
     * 가중치 수동 조정 (디버깅/테스트용)
     */
    public void setWeight(MessageType type, double weight) {
        weight = Math.max(0.0, Math.min(1.0, weight));
        learnedWeights.put(type, weight);
    }

    /**
     * 모든 가중치 초기화
     */
    public void reset() {
        for (MessageType type : MessageType.values()) {
            learnedWeights.put(type, 0.5);
            gradientAccumulator.put(type, 0.0);
            previousGradients.put(type, 0.0);
        }
    }
}
