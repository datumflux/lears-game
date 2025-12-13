// MessageImpactTracker.java
package feedback;

import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.atomic.AtomicLong;
import java.util.Map;
import java.util.Queue;
import util.LogConfig;

/**
 * 메시지 전송과 서버 부하 간의 인과관계를 추적
 * 각 메시지 타입이 서버 부하에 미치는 영향을 시계열로 기록
 */
public class MessageImpactTracker {

    // 메시지 타입별 전송 이력 (시간, 개수)
    private final Map<String, Queue<MessageEvent>> messageHistory;

    // 서버 부하 이력 (시간, 부하 수치)
    private final Queue<LoadEvent> loadHistory;

    // 예측 모델 (메시지 타입별)
    private final Map<MessageType, LoadPredictionModel> predictionModels;

    // 윈도우 수집기
    private WindowCollector windowCollector;

    // 윈도우 관측 데이터 (회귀 분석용)
    private final Queue<WindowedObservation> windowedObservations;

    // Phase 2: 회귀 분석 캐시 (메시지 타입별 누적 통계)
    private final Map<MessageType, CachedStatistics> cachedStats;

    // 윈도우 크기 (밀리초)
    private static final long WINDOW_SIZE_MS = 5000; // 5초
    private static final long CORRELATION_LAG_MS = 1000; // 메시지 전송 후 부하 발생까지 지연

    // 윈도우 기반 측정 설정
    private static final long PREDICTION_WINDOW_SIZE_MS = 100; // 100ms 윈도우
    private static final int MAX_WINDOWED_OBSERVATIONS = 200; // 최대 윈도우 관측 데이터

    // 예측 모델 설정
    private static final int MIN_OBSERVATIONS_FOR_PREDICTION = 50; // 최소 관측 데이터
    private static final double MIN_CONFIDENCE_THRESHOLD = 0.3; // 최소 신뢰도

    // 메시지 타입 정의
    public enum MessageType {
        OWN_STATE,          // 자신의 상태 (위치, 체력 등)
        NEARBY_PLAYERS,     // 주변 플레이어 정보
        PROJECTILE_FIRED,   // 발사체 발사
        CONE_ATTACK,        // 범위 공격
        DAMAGE_DEALT,       // 피해 처리
        PLAYER_DEATH        // 플레이어 사망
    }

    public MessageImpactTracker() {
        this.messageHistory = new ConcurrentHashMap<>();
        this.loadHistory = new ConcurrentLinkedQueue<>();
        this.predictionModels = new ConcurrentHashMap<>();
        this.windowedObservations = new ConcurrentLinkedQueue<>();
        this.windowCollector = new WindowCollector(PREDICTION_WINDOW_SIZE_MS);
        this.cachedStats = new ConcurrentHashMap<>();

        // 모든 메시지 타입 초기화
        for (MessageType type : MessageType.values()) {
            messageHistory.put(type.name(), new ConcurrentLinkedQueue<>());
            predictionModels.put(type, new LoadPredictionModel());
            cachedStats.put(type, new CachedStatistics());
        }
    }

    /**
     * 메시지 전송 기록 (윈도우 방식)
     */
    public void recordMessageSent(MessageType type, int count) {
        // 현재 윈도우에 추가
        windowCollector.recordMessage(type, count);

        // 기존 이력 기록 (상관관계 분석용 - 유지)
        long timestamp = System.currentTimeMillis();
        Queue<MessageEvent> history = messageHistory.get(type.name());

        if (history != null) {
            history.offer(new MessageEvent(timestamp, count));
            cleanupOldMessages(history, timestamp);
        }
    }

    /**
     * 서버 부하 기록 (윈도우 체크 포함)
     * @param loadScore 0~1 사이의 정규화된 부하 점수
     */
    public void recordLoad(double loadScore) {
        long timestamp = System.currentTimeMillis();
        loadHistory.offer(new LoadEvent(timestamp, loadScore));
        cleanupOldLoad(timestamp);

        // 윈도우 시작 부하 초기화
        windowCollector.initializeStartLoad(loadScore);

        // 윈도우 완료 체크
        if (windowCollector.shouldFlush(timestamp)) {
            flushWindow(loadScore);
        }
    }

    /**
     * 윈도우 완료 → 관측 데이터 생성 및 모델 업데이트
     * Phase 2 최적화: 증분 통계 업데이트
     */
    private void flushWindow(double currentLoad) {
        // 관측 데이터 생성
        WindowedObservation obs = windowCollector.flush(currentLoad);

        // Phase 2: 새 윈도우 데이터를 캐시에 추가
        for (MessageType type : MessageType.values()) {
            int count = obs.messageCountsByType.getOrDefault(type, 0);
            if (count > 0) {
                CachedStatistics stats = cachedStats.get(type);
                if (stats != null) {
                    stats.add(count, obs.deltaLoad);
                }
            }
        }

        // 관측 데이터 저장
        windowedObservations.offer(obs);

        // Phase 2: 최대 개수 초과 시 오래된 데이터 제거하고 캐시에서도 제거
        while (windowedObservations.size() > MAX_WINDOWED_OBSERVATIONS) {
            WindowedObservation removed = windowedObservations.poll();
            if (removed != null) {
                for (MessageType type : MessageType.values()) {
                    int count = removed.messageCountsByType.getOrDefault(type, 0);
                    if (count > 0) {
                        CachedStatistics stats = cachedStats.get(type);
                        if (stats != null) {
                            stats.remove(count, removed.deltaLoad);
                        }
                    }
                }
            }
        }

        // 충분한 데이터가 모이면 단변량 회귀 분석 (캐시 사용)
        if (windowedObservations.size() >= MIN_OBSERVATIONS_FOR_PREDICTION) {
            updatePredictionModelFromCache();
        }
    }

    /**
     * Phase 2 최적화: 캐시된 통계로 예측 모델 업데이트
     * O(n*200) → O(n) 시간 복잡도 개선
     */
    private void updatePredictionModelFromCache() {
        for (MessageType type : MessageType.values()) {
            LoadPredictionModel model = predictionModels.get(type);
            CachedStatistics stats = cachedStats.get(type);

            if (model == null || stats == null) continue;

            // Phase 2: 캐시된 통계 사용 (O(1))
            int dataCount = stats.count;

            // 데이터가 부족하면 스킵
            if (dataCount < MIN_OBSERVATIONS_FOR_PREDICTION) {
                continue;
            }

            // 단순 선형 회귀: y = alpha * x + beta
            // alpha = (n*ΣXY - ΣX*ΣY) / (n*ΣX² - (ΣX)²)
            // beta = (ΣY - alpha*ΣX) / n

            double denominator = dataCount * stats.sumX2 - stats.sumX * stats.sumX;

            if (Math.abs(denominator) > 0.0001) {
                double alpha = (dataCount * stats.sumXY - stats.sumX * stats.sumY) / denominator;
                double beta = (stats.sumY - alpha * stats.sumX) / dataCount;

                // R² 계산 (여전히 윈도우 순회 필요하지만, 전체 타입이 아닌 해당 타입만)
                double avgY = stats.sumY / dataCount;
                double ssTotal = 0, ssResidual = 0;

                for (WindowedObservation obs : windowedObservations) {
                    int count = obs.messageCountsByType.getOrDefault(type, 0);
                    if (count > 0) {
                        double predicted = alpha * count + beta;
                        ssTotal += Math.pow(obs.deltaLoad - avgY, 2);
                        ssResidual += Math.pow(obs.deltaLoad - predicted, 2);
                    }
                }

                double r2 = ssTotal > 0.0001 ? 1.0 - (ssResidual / ssTotal) : 0.0;
                r2 = Math.max(0.0, Math.min(1.0, r2));

                // 모델 업데이트
                model.alpha = alpha;
                model.beta = beta;
                model.confidence = r2;
            }
        }
    }

    /**
     * 메시지 전송과 부하 변화를 함께 기록 (예측 모델 학습용)
     */
    public void recordMessageWithLoadChange(MessageType type, int count,
                                           double loadBefore, double loadAfter) {
        // 기본 메시지 기록
        recordMessageSent(type, count);

        // 예측 모델에 관측 데이터 추가
        LoadPredictionModel model = predictionModels.get(type);
        if (model != null && count > 0) {
            model.addObservation(System.currentTimeMillis(), count,
                               loadBefore, loadAfter);
        }
    }

    /**
     * 메시지 전송 후 미래 부하 예측
     * @param type 메시지 타입
     * @param currentLoad 현재 부하 (0~1)
     * @param messageCount 전송할 메시지 개수
     * @return 예측되는 미래 부하 (0~1)
     */
    public double predictLoadAfterTransmission(MessageType type,
                                              double currentLoad,
                                              int messageCount) {
        LoadPredictionModel model = predictionModels.get(type);
        if (model == null) {
            return currentLoad; // 모델 없으면 현재 부하 반환
        }

        // 예측된 부하 증가량
        double predictedDelta = model.predictLoadDelta(messageCount);

        // 미래 부하 = 현재 부하 + 예측 증가량
        double predictedLoad = currentLoad + predictedDelta;

        // 물리적 제약 (0~1)
        return Math.max(0.0, Math.min(1.0, predictedLoad));
    }

    /**
     * 예측 모델의 신뢰도 조회
     */
    public double getPredictionConfidence(MessageType type) {
        LoadPredictionModel model = predictionModels.get(type);
        return model != null ? model.confidence : 0.0;
    }

    /**
     * 회귀 계수 alpha 조회 (REGRESSION 모드용)
     * alpha = 메시지 개수당 부하 증가량
     */
    public double getRegressionAlpha(MessageType type) {
        LoadPredictionModel model = predictionModels.get(type);
        return model != null ? model.alpha : 0.001;  // 기본값
    }

    /**
     * 회귀 계수 beta 조회 (REGRESSION 모드용)
     * beta = 기본 부하 증가량 (절편)
     */
    public double getRegressionBeta(MessageType type) {
        LoadPredictionModel model = predictionModels.get(type);
        return model != null ? model.beta : 0.0;  // 기본값
    }

    /**
     * 회귀 모델이 유효한지 확인 (충분한 데이터로 학습되었는지)
     */
    public boolean isRegressionModelValid(MessageType type) {
        LoadPredictionModel model = predictionModels.get(type);
        if (model == null) return false;
        return model.confidence >= MIN_CONFIDENCE_THRESHOLD;
    }

    /**
     * 예측 모델 정리 (주기적으로 호출)
     */
    public void cleanupPredictionModels() {
        long currentTime = System.currentTimeMillis();
        for (LoadPredictionModel model : predictionModels.values()) {
            model.cleanupOldObservations(currentTime);
        }
    }

    /**
     * 특정 메시지 타입이 현재 부하에 기여한 정도를 계산
     * 시간 지연을 고려한 상관관계 분석
     */
    public double calculateMessageImpact(MessageType type) {
        long currentTime = System.currentTimeMillis();
        long lookbackStart = currentTime - WINDOW_SIZE_MS;

        Queue<MessageEvent> msgEvents = messageHistory.get(type.name());
        if (msgEvents == null || msgEvents.isEmpty()) {
            return 0.0;
        }

        // 최근 부하 평균 계산
        double recentLoad = calculateRecentAverageLoad(currentTime);
        if (recentLoad < 0.3) { // 부하가 낮으면 영향도 0
            return 0.0;
        }

        // 메시지 전송량 계산 (지연 시간 고려)
        int messageCount = 0;
        for (MessageEvent event : msgEvents) {
            // 메시지 전송 후 CORRELATION_LAG_MS ~ CORRELATION_LAG_MS + WINDOW_SIZE_MS 범위의 부하 영향
            if (event.timestamp >= lookbackStart - CORRELATION_LAG_MS &&
                event.timestamp <= currentTime - CORRELATION_LAG_MS) {
                messageCount += event.count;
            }
        }

        if (messageCount == 0) {
            return 0.0;
        }

        // 메시지량과 부하의 상관도 계산
        // 단순화: 메시지량이 많고 부하가 높을수록 높은 영향도
        double normalizedMessageCount = Math.min(messageCount / 100.0, 1.0);
        double impact = normalizedMessageCount * recentLoad;

        return impact;
    }

    /**
     * 모든 메시지 타입의 영향도를 계산하여 반환
     */
    public Map<MessageType, Double> calculateAllImpacts() {
        Map<MessageType, Double> impacts = new ConcurrentHashMap<>();

        for (MessageType type : MessageType.values()) {
            double impact = calculateMessageImpact(type);
            impacts.put(type, impact);
        }

        return impacts;
    }

    /**
     * 최근 평균 부하 계산
     */
    private double calculateRecentAverageLoad(long currentTime) {
        long lookbackStart = currentTime - WINDOW_SIZE_MS;

        double sum = 0.0;
        int count = 0;

        for (LoadEvent event : loadHistory) {
            if (event.timestamp >= lookbackStart) {
                sum += event.loadScore;
                count++;
            }
        }

        return count > 0 ? sum / count : 0.0;
    }

    /**
     * Phase 3: 현재 평균 부하 조회 (백그라운드 학습용)
     */
    public double getCurrentAverageLoad() {
        return calculateRecentAverageLoad(System.currentTimeMillis());
    }

    /**
     * 오래된 메시지 이력 제거
     */
    private void cleanupOldMessages(Queue<MessageEvent> history, long currentTime) {
        long threshold = currentTime - WINDOW_SIZE_MS - CORRELATION_LAG_MS;

        while (!history.isEmpty()) {
            MessageEvent oldest = history.peek();
            if (oldest.timestamp < threshold) {
                history.poll();
            } else {
                break;
            }
        }
    }

    /**
     * 오래된 부하 이력 제거
     */
    private void cleanupOldLoad(long currentTime) {
        long threshold = currentTime - WINDOW_SIZE_MS;

        while (!loadHistory.isEmpty()) {
            LoadEvent oldest = loadHistory.peek();
            if (oldest.timestamp < threshold) {
                loadHistory.poll();
            } else {
                break;
            }
        }
    }

    /**
     * 현재 부하 점수 계산 (0~1)
     * CPU, 메모리, 스레드풀 상태를 종합
     *
     * 최적화:
     * - 큐 임계값: 1000 → 100 (48 스레드 기준, 스레드당 약 2개 작업 대기)
     * - 가중치 조정: 큐 60%, 스레드 30%, 메모리 10%
     * - 비선형 변환 적용: 중간 부하 구간(0.3~0.7)에서 민감도 증가
     */
    public static double computeLoadScore(int queueSize, int activeThreads, int maxThreads,
                                          long usedMemoryMB, long maxMemoryMB) {
        // 큐 부하 (0~1) - 임계값 100으로 조정
        // 48 스레드 환경에서 큐 100 = 스레드당 약 2개 작업 = 높은 부하
        double queueLoad = Math.min(queueSize / 100.0, 1.0);

        // 스레드 부하 (0~1)
        double threadLoad = maxThreads > 0 ? (double) activeThreads / maxThreads : 0.0;

        // 메모리 부하 (0~1)
        double memoryLoad = maxMemoryMB > 0 ? (double) usedMemoryMB / maxMemoryMB : 0.0;

        // 가중 평균 (큐 중심으로 조정: 60%, 30%, 10%)
        double rawLoad = queueLoad * 0.6 + threadLoad * 0.3 + memoryLoad * 0.1;

        // 비선형 변환: 중간 구간 민감도 증가
        // Target 0.6 부근에서 변화가 명확하게 보이도록
        // f(x) = x + 0.3 * x * (1 - x) * 2
        // - x < 0.5: 약간 증폭
        // - x ~ 0.5: 최대 증폭
        // - x > 0.5: 증폭 감소
        double enhanced = rawLoad + 0.3 * rawLoad * (1 - rawLoad) * 2;

        double finalLoad = Math.min(Math.max(enhanced, 0.0), 1.0); // [0, 1] 범위 보장

        // 디버그 로그 (큐나 스레드가 활성화되어 있을 때만)
        if (LogConfig.DEBUG_LOAD_CALC && (queueSize > 0 || activeThreads > 0)) {
            System.out.println("[DEBUG LOAD CALC] queueLoad=" + String.format("%.3f", queueLoad) +
                             " (queue=" + queueSize + "/100)" +
                             ", threadLoad=" + String.format("%.3f", threadLoad) +
                             " (threads=" + activeThreads + "/" + maxThreads + ")" +
                             ", memoryLoad=" + String.format("%.3f", memoryLoad) +
                             ", rawLoad=" + String.format("%.3f", rawLoad) +
                             ", enhanced=" + String.format("%.3f", enhanced) +
                             ", FINAL=" + String.format("%.3f", finalLoad));
        }

        return finalLoad;
    }

    /**
     * 디버그용 통계 출력
     */
    public void printStatistics() {
        System.out.println("\n=== Message Impact Analysis ===");

        Map<MessageType, Double> impacts = calculateAllImpacts();

        // 영향도 순으로 정렬
        impacts.entrySet().stream()
            .sorted((e1, e2) -> {
                int cmp = Double.compare(e2.getValue(), e1.getValue());
                // 동일 영향도일 경우 타입 이름으로 안정적 정렬
                if (cmp == 0) {
                    return e1.getKey().name().compareTo(e2.getKey().name());
                }
                return cmp;
            })
            .forEach(entry -> {
                System.out.printf("%s: %.3f\n", entry.getKey(), entry.getValue());
            });

        double avgLoad = calculateRecentAverageLoad(System.currentTimeMillis());
        System.out.printf("Recent Avg Load: %.3f\n", avgLoad);
        System.out.println("================================\n");
    }

    // 내부 클래스: 메시지 이벤트
    private static class MessageEvent {
        final long timestamp;
        final int count;

        MessageEvent(long timestamp, int count) {
            this.timestamp = timestamp;
            this.count = count;
        }
    }

    // 내부 클래스: 부하 이벤트
    private static class LoadEvent {
        final long timestamp;
        final double loadScore;

        LoadEvent(long timestamp, double loadScore) {
            this.timestamp = timestamp;
            this.loadScore = loadScore;
        }
    }

    /**
     * 시간 윈도우 단위 관측 데이터
     * 100ms 동안의 메시지 전송과 부하 변화를 집계
     */
    private static class WindowedObservation {
        final long windowStartTime;
        final long windowEndTime;

        // 메시지 타입별 전송 개수
        final Map<MessageType, Integer> messageCountsByType;

        // 부하 측정
        final double loadStart;
        final double loadEnd;
        final double deltaLoad;

        WindowedObservation(long startTime, long endTime,
                           Map<MessageType, Integer> counts,
                           double loadStart, double loadEnd) {
            this.windowStartTime = startTime;
            this.windowEndTime = endTime;
            this.messageCountsByType = new ConcurrentHashMap<>(counts);
            this.loadStart = loadStart;
            this.loadEnd = loadEnd;
            this.deltaLoad = loadEnd - loadStart;
        }
    }

    /**
     * 현재 윈도우의 데이터를 수집
     */
    private static class WindowCollector {
        private final long windowSize;  // 100ms
        private long windowStartTime;
        private double windowStartLoad;

        // 현재 윈도우에서 전송된 메시지 집계
        private final Map<MessageType, AtomicLong> currentWindowCounts;

        WindowCollector(long windowSizeMs) {
            this.windowSize = windowSizeMs;
            this.windowStartTime = System.currentTimeMillis();
            this.windowStartLoad = 0.0;
            this.currentWindowCounts = new ConcurrentHashMap<>();

            for (MessageType type : MessageType.values()) {
                currentWindowCounts.put(type, new AtomicLong(0));
            }
        }

        /**
         * 메시지 전송 기록
         */
        void recordMessage(MessageType type, int count) {
            currentWindowCounts.get(type).addAndGet(count);
        }

        /**
         * 윈도우 완료 여부 확인
         */
        boolean shouldFlush(long currentTime) {
            return (currentTime - windowStartTime) >= windowSize;
        }

        /**
         * 윈도우 완료 → 관측 데이터 생성
         */
        synchronized WindowedObservation flush(double currentLoad) {
            long endTime = System.currentTimeMillis();

            // 메시지 카운트 복사
            Map<MessageType, Integer> counts = new ConcurrentHashMap<>();
            for (Map.Entry<MessageType, AtomicLong> entry :
                 currentWindowCounts.entrySet()) {
                counts.put(entry.getKey(), (int) entry.getValue().get());
            }

            // 관측 데이터 생성
            WindowedObservation obs = new WindowedObservation(
                windowStartTime, endTime, counts,
                windowStartLoad, currentLoad
            );

            // 다음 윈도우 시작
            reset(endTime, currentLoad);

            return obs;
        }

        private void reset(long startTime, double startLoad) {
            this.windowStartTime = startTime;
            this.windowStartLoad = startLoad;

            for (AtomicLong counter : currentWindowCounts.values()) {
                counter.set(0);
            }
        }

        /**
         * 윈도우 시작 부하 설정 (첫 부하 기록 시)
         */
        synchronized void initializeStartLoad(double load) {
            if (this.windowStartLoad == 0.0) {
                this.windowStartLoad = load;
            }
        }
    }

    /**
     * 부하 예측 모델 (메시지 타입별)
     * 선형 회귀: ΔLoad = alpha × messageCount + beta
     *
     * Phase 1 최적화: 예측 결과 캐싱
     */
    private static class LoadPredictionModel {
        private double alpha = 0.0;      // 메시지 개수당 부하 증가량
        private double beta = 0.0;       // 기본 부하 증가량
        private double confidence = 0.0; // 예측 신뢰도 (R² 결정계수)

        // Phase 1: 예측 캐시 (messageCount → predictedDelta)
        private final Map<Integer, Double> predictionCache = new ConcurrentHashMap<>();
        private static final int MAX_CACHE_SIZE = 100;

        // 최근 관측 데이터 (최대 200개 유지)
        private final Queue<Observation> observations = new ConcurrentLinkedQueue<>();
        private static final int MAX_OBSERVATIONS = 200;

        /**
         * 관측 데이터 추가
         */
        synchronized void addObservation(long timestamp, int messagesSent,
                                        double loadBefore, double loadAfter) {
            double deltaLoad = loadAfter - loadBefore;
            observations.offer(new Observation(timestamp, messagesSent, loadBefore,
                                              loadAfter, deltaLoad));

            // 최대 개수 초과 시 오래된 데이터 제거
            while (observations.size() > MAX_OBSERVATIONS) {
                observations.poll();
            }

            // 충분한 데이터가 쌓이면 모델 업데이트
            if (observations.size() >= MIN_OBSERVATIONS_FOR_PREDICTION) {
                updateModel();
            }
        }

        /**
         * 선형 회귀 모델 업데이트
         * Phase 1 최적화: 모델 업데이트 시 캐시 무효화
         */
        private void updateModel() {
            if (observations.isEmpty()) return;

            // 평균 계산
            double avgMessages = 0;
            double avgDelta = 0;
            int count = 0;

            for (Observation obs : observations) {
                avgMessages += obs.messagesSent;
                avgDelta += obs.deltaLoad;
                count++;
            }

            avgMessages /= count;
            avgDelta /= count;

            // alpha 계산 (기울기)
            double numerator = 0;
            double denominator = 0;

            for (Observation obs : observations) {
                double msgDiff = obs.messagesSent - avgMessages;
                double deltaDiff = obs.deltaLoad - avgDelta;
                numerator += msgDiff * deltaDiff;
                denominator += msgDiff * msgDiff;
            }

            if (denominator > 0.0001) { // 분모가 0에 가까우면 업데이트 스킵
                this.alpha = numerator / denominator;
                this.beta = avgDelta - this.alpha * avgMessages;

                // Phase 1: 모델 파라미터 변경 시 캐시 무효화
                predictionCache.clear();

                // R² 신뢰도 계산
                double ssTotal = 0;
                double ssResidual = 0;

                for (Observation obs : observations) {
                    double predicted = this.alpha * obs.messagesSent + this.beta;
                    ssTotal += Math.pow(obs.deltaLoad - avgDelta, 2);
                    ssResidual += Math.pow(obs.deltaLoad - predicted, 2);
                }

                if (ssTotal > 0.0001) {
                    this.confidence = 1.0 - (ssResidual / ssTotal);
                    this.confidence = Math.max(0.0, Math.min(1.0, this.confidence));
                } else {
                    this.confidence = 0.0;
                }
            }
        }

        /**
         * 부하 증가량 예측
         * Phase 1 최적화: 예측 결과 캐싱
         */
        double predictLoadDelta(int messageCount) {
            // Phase 1: 캐시 조회
            Double cached = predictionCache.get(messageCount);
            if (cached != null) {
                return cached;
            }

            // 계산
            double delta;
            if (confidence < MIN_CONFIDENCE_THRESHOLD) {
                // 신뢰도가 낮으면 보수적 예측 (약간 높게)
                delta = messageCount * 0.001; // 기본값
            } else {
                delta = alpha * messageCount + beta;
            }

            // Phase 1: 캐싱 (최대 크기 제한)
            if (predictionCache.size() < MAX_CACHE_SIZE) {
                predictionCache.put(messageCount, delta);
            }

            return delta;
        }

        /**
         * 관측 데이터 정리 (오래된 데이터 제거)
         */
        void cleanupOldObservations(long currentTime) {
            long threshold = currentTime - WINDOW_SIZE_MS * 2; // 10초 이전 데이터 제거

            while (!observations.isEmpty()) {
                Observation oldest = observations.peek();
                if (oldest != null && oldest.timestamp < threshold) {
                    observations.poll();
                } else {
                    break;
                }
            }
        }

        // 관측 데이터 클래스
        private static class Observation {
            final long timestamp;
            final int messagesSent;
            final double loadBefore;
            final double loadAfter;
            final double deltaLoad;

            Observation(long timestamp, int messagesSent, double loadBefore,
                       double loadAfter, double deltaLoad) {
                this.timestamp = timestamp;
                this.messagesSent = messagesSent;
                this.loadBefore = loadBefore;
                this.loadAfter = loadAfter;
                this.deltaLoad = deltaLoad;
            }
        }
    }

    /**
     * Phase 2: 회귀 분석을 위한 누적 통계 캐시
     * 윈도우 추가/제거 시 O(1) 시간에 업데이트
     */
    private static class CachedStatistics {
        double sumX = 0.0;      // Σcount
        double sumY = 0.0;      // ΣdeltaLoad
        double sumXY = 0.0;     // Σ(count × deltaLoad)
        double sumX2 = 0.0;     // Σ(count²)
        int count = 0;          // 데이터 개수

        /**
         * 윈도우 관측 데이터 추가
         */
        synchronized void add(int messageCount, double deltaLoad) {
            if (messageCount > 0) {
                sumX += messageCount;
                sumY += deltaLoad;
                sumXY += messageCount * deltaLoad;
                sumX2 += messageCount * messageCount;
                count++;
            }
        }

        /**
         * 윈도우 관측 데이터 제거
         */
        synchronized void remove(int messageCount, double deltaLoad) {
            if (messageCount > 0 && count > 0) {
                sumX -= messageCount;
                sumY -= deltaLoad;
                sumXY -= messageCount * deltaLoad;
                sumX2 -= messageCount * messageCount;
                count--;
            }
        }

        /**
         * 초기화
         */
        synchronized void clear() {
            sumX = 0.0;
            sumY = 0.0;
            sumXY = 0.0;
            sumX2 = 0.0;
            count = 0;
        }
    }
}
