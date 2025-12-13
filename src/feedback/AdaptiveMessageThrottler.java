// AdaptiveMessageThrottler.java
package feedback;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import feedback.MessageImpactTracker.MessageType;
import feedback.LearningMode;
import util.LogConfig;

/**
 * 역전파 학습 결과를 기반으로 메시지 전송을 제어하는 적응형 스로틀러
 *
 * 동작 흐름:
 * 1. MessageImpactTracker가 메시지-부하 인과관계 추적
 * 2. BackpropagationEngine이 부하 기여도 학습
 * 3. AdaptiveMessageThrottler가 학습된 정책으로 메시지 전송 제어
 *
 * Phase 3 최적화: 백그라운드 학습 스레드
 */
public class AdaptiveMessageThrottler {

    private final MessageImpactTracker impactTracker;
    private final BackpropagationEngine backpropEngine;

    // 학습 모드
    private final LearningMode learningMode;

    // Phase 3: 백그라운드 학습 스레드
    private final ScheduledExecutorService learningExecutor;

    // 메시지 타입별 전송 카운터
    private final Map<MessageType, AtomicLong> transmitCounters;
    private final Map<MessageType, AtomicLong> blockCounters;

    // 동적 전송 간격 조정
    private final Map<MessageType, Long> adaptiveIntervals;

    // 기본 전송 간격 (밀리초)
    private static final long BASE_INTERVAL_MS = 100;

    // 학습 주기 (밀리초)
    private static final long TRAINING_INTERVAL_MS = 1000; // 1초마다 학습

    private long lastAnalysisTime = 0;
    private static final long ANALYSIS_INTERVAL_MS = 5000; // 5초마다 분석

    public AdaptiveMessageThrottler() {
        this(LearningMode.ON); // 기본값: 학습 활성화
    }

    public AdaptiveMessageThrottler(LearningMode learningMode) {
        this.learningMode = learningMode;
        this.impactTracker = new MessageImpactTracker();
        this.backpropEngine = new BackpropagationEngine();
        this.transmitCounters = new ConcurrentHashMap<>();
        this.blockCounters = new ConcurrentHashMap<>();
        this.adaptiveIntervals = new ConcurrentHashMap<>();

        // BackpropagationEngine에 impactTracker 연결 (예측 기능 활성화)
        this.backpropEngine.setImpactTracker(this.impactTracker);

        // Phase 3: 백그라운드 학습 스레드 시작 (ON 모드만)
        if (learningMode == LearningMode.ON) {
            this.learningExecutor = Executors.newSingleThreadScheduledExecutor(r -> {
                Thread t = new Thread(r, "Learning-Thread");
                t.setDaemon(true);
                return t;
            });

            // 1초마다 학습 실행
            this.learningExecutor.scheduleAtFixedRate(
                this::performBackgroundTraining,
                TRAINING_INTERVAL_MS,
                TRAINING_INTERVAL_MS,
                TimeUnit.MILLISECONDS
            );
        } else {
            this.learningExecutor = null;
        }

        // 초기화
        for (MessageType type : MessageType.values()) {
            transmitCounters.put(type, new AtomicLong(0));
            blockCounters.put(type, new AtomicLong(0));
            adaptiveIntervals.put(type, BASE_INTERVAL_MS);
        }

        if (LogConfig.LOG_SERVER_START) {
            System.out.println("AdaptiveMessageThrottler initialized - Mode: " + learningMode);
            switch (learningMode) {
                case OFF:
                    System.out.println("  - No throttling (100% transmission)");
                    break;
                case REGRESSION:
                    System.out.println("  - Linear regression-based throttling");
                    System.out.println("  - Deterministic blocking (no randomness)");
                    System.out.println("  - No background learning");
                    break;
                case ON:
                    System.out.println("  - Backpropagation-based adaptive learning");
                    System.out.println("  - Predictive throttling with load prediction");
                    System.out.println("  - Background learning thread: ENABLED");
                    break;
            }
        }
    }

    /**
     * 메시지 전송 요청 (전송 허용 여부 반환)
     *
     * @param type 메시지 타입
     * @param currentLoad 현재 서버 부하 (0~1)
     * @return true: 전송 허용, false: 전송 차단
     */
    public boolean requestTransmission(MessageType type, double currentLoad) {
        return requestTransmission(type, currentLoad, 1);
    }

    /**
     * 메시지 전송 요청 (메시지 개수 지정)
     *
     * @param type 메시지 타입
     * @param currentLoad 현재 서버 부하 (0~1)
     * @param messageCount 전송할 메시지 개수 (예측용)
     * @return true: 전송 허용, false: 전송 차단
     */
    public boolean requestTransmission(MessageType type, double currentLoad, int messageCount) {
        return requestTransmissionWithQueue(type, currentLoad, messageCount, 0);
    }

    /**
     * 메시지 전송 요청 (큐 크기 포함)
     *
     * @param type 메시지 타입
     * @param currentLoad 현재 서버 부하 (0~1)
     * @param messageCount 전송할 메시지 개수 (예측용)
     * @param queueSize 현재 큐 크기
     * @return true: 전송 허용, false: 전송 차단
     */
    public boolean requestTransmissionWithQueue(MessageType type, double currentLoad,
                                               int messageCount, int queueSize) {
        // 부하 기록
        double loadBefore = currentLoad;
        impactTracker.recordLoad(currentLoad);

        // Phase 3: 학습은 백그라운드 스레드에서 수행되므로 여기서는 제거
        // ON 또는 REGRESSION 모드에서 분석 및 정리 수행
        if (learningMode == LearningMode.ON || learningMode == LearningMode.REGRESSION) {
            // 주기적 분석
            periodicAnalysis();

            // 주기적 예측 모델 정리
            periodicCleanupPredictions();
        }

        // 전송 허용 여부 결정
        boolean shouldTransmit;
        switch (learningMode) {
            case OFF:
                // 학습 비활성화: 모든 메시지 전송 허용
                shouldTransmit = true;
                break;

            case REGRESSION:
                // 회귀 기반: 단순 선형 회귀로 제어
                shouldTransmit = backpropEngine.shouldTransmitRegression(
                    type, currentLoad, messageCount, queueSize
                );
                break;

            case ON:
                // 학습 활성화: 예측 기반 학습 정책 사용 (큐 크기 포함)
                shouldTransmit = backpropEngine.shouldTransmitPredictiveWithQueue(
                    type, currentLoad, messageCount, queueSize
                );
                break;

            default:
                shouldTransmit = true;
                break;
        }

        if (shouldTransmit) {
            transmitCounters.get(type).incrementAndGet();
            // 메시지 전송 기록 (예측 모델 학습용으로 부하 변화도 기록)
            // REGRESSION 모드에서도 회귀 계수 학습을 위해 데이터 수집 필요
            if (learningMode == LearningMode.ON || learningMode == LearningMode.REGRESSION) {
                impactTracker.recordMessageWithLoadChange(
                    type, messageCount, loadBefore, currentLoad
                );
            } else {
                impactTracker.recordMessageSent(type, messageCount);
            }
            return true;
        } else {
            blockCounters.get(type).incrementAndGet();
            return false;
        }
    }

    /**
     * 특정 메시지 타입의 동적 전송 간격 조회
     *
     * @param type 메시지 타입
     * @param currentLoad 현재 부하
     * @return 밀리초 단위 전송 간격
     */
    public long getAdaptiveInterval(MessageType type, double currentLoad) {
        long interval;

        if (learningMode == LearningMode.OFF) {
            // 학습 비활성화: 기본 간격 사용
            interval = BASE_INTERVAL_MS;
        } else {
            // REGRESSION 또는 ON: 동적 간격 계산
            double throttleRatio = backpropEngine.getThrottleRatio(type, currentLoad);

            // throttleRatio가 낮을수록 간격 증가 (전송 빈도 감소)
            interval = (long) (BASE_INTERVAL_MS / throttleRatio);

            // 간격 범위 제한: 50ms ~ 1000ms
            interval = Math.max(50, Math.min(1000, interval));
        }

        adaptiveIntervals.put(type, interval);
        return interval;
    }

    /**
     * 배치 메시지 전송 시 전송할 개수 계산
     *
     * @param type 메시지 타입
     * @param requestedCount 전송 요청 개수
     * @param currentLoad 현재 부하
     * @return 실제 전송할 개수
     */
    public int getAllowedBatchSize(MessageType type, int requestedCount, double currentLoad) {
        int allowedCount;

        if (learningMode == LearningMode.OFF) {
            // 학습 비활성화: 모든 요청 허용
            allowedCount = requestedCount;
        } else {
            // REGRESSION 또는 ON: 동적 배치 크기 계산
            double throttleRatio = backpropEngine.getThrottleRatio(type, currentLoad);
            allowedCount = (int) Math.ceil(requestedCount * throttleRatio);
        }

        // 최소 1개는 전송
        return Math.max(1, allowedCount);
    }

    /**
     * Phase 3: 백그라운드 스레드에서 학습 실행
     */
    private void performBackgroundTraining() {
        try {
            // 현재 부하 계산 (최근 기록된 부하의 평균)
            double currentLoad = getCurrentAverageLoad();

            // 영향도 계산
            Map<MessageType, Double> impacts = impactTracker.calculateAllImpacts();

            // 역전파 학습
            backpropEngine.train(impacts, currentLoad);
        } catch (Exception e) {
            if (LogConfig.LOG_THROTTLER_STATS) {
                System.err.println("[Learning Thread] Error during training: " + e.getMessage());
            }
        }
    }

    /**
     * Phase 3: 최근 평균 부하 계산 (백그라운드 학습용)
     */
    private double getCurrentAverageLoad() {
        return impactTracker.getCurrentAverageLoad();
    }

    /**
     * 주기적 분석 및 통계 출력
     */
    private void periodicAnalysis() {
        // OFF 모드에서는 통계 출력 생략
        if (learningMode == LearningMode.OFF) {
            return;
        }

        long currentTime = System.currentTimeMillis();

        if (currentTime - lastAnalysisTime >= ANALYSIS_INTERVAL_MS) {
            // REGRESSION 모드에서도 회귀 모델 업데이트를 위해 영향도 계산
            // (recordLoad에서 윈도우 플러시 시 자동으로 회귀 계수 업데이트됨)

            if (LogConfig.LOG_THROTTLER_STATS) {
                printStatistics();
            }
            lastAnalysisTime = currentTime;
        }
    }

    /**
     * 주기적 예측 모델 정리 (메모리 관리)
     */
    private long lastCleanupTime = 0;
    private static final long CLEANUP_INTERVAL_MS = 10000; // 10초마다

    private void periodicCleanupPredictions() {
        long currentTime = System.currentTimeMillis();

        if (currentTime - lastCleanupTime >= CLEANUP_INTERVAL_MS) {
            impactTracker.cleanupPredictionModels();
            lastCleanupTime = currentTime;
        }
    }

    /**
     * 통계 출력
     */
    public void printStatistics() {
        System.out.println("\n========== Adaptive Throttler Statistics ==========");

        // 메시지별 전송/차단 통계
        System.out.println("\n--- Message Transmission Stats ---");
        for (MessageType type : MessageType.values()) {
            long transmitted = transmitCounters.get(type).get();
            long blocked = blockCounters.get(type).get();
            long total = transmitted + blocked;

            if (total > 0) {
                double transmitRate = (transmitted * 100.0) / total;
                long interval = adaptiveIntervals.get(type);

                System.out.printf("%s: %d sent, %d blocked (%.1f%% sent), interval: %dms\n",
                    type, transmitted, blocked, transmitRate, interval);
            }
        }

        // 영향도 분석
        System.out.println("\n--- Message Impact Analysis ---");
        impactTracker.printStatistics();

        // 학습된 가중치
        System.out.println("--- Learned Weights ---");
        backpropEngine.printWeights();

        System.out.println("====================================================\n");
    }

    /**
     * 통계 초기화
     */
    public void resetStatistics() {
        for (MessageType type : MessageType.values()) {
            transmitCounters.get(type).set(0);
            blockCounters.get(type).set(0);
        }
        backpropEngine.reset();
    }

    /**
     * Phase 3: 백그라운드 학습 스레드 종료
     */
    public void shutdown() {
        if (learningExecutor != null && !learningExecutor.isShutdown()) {
            learningExecutor.shutdown();
            try {
                if (!learningExecutor.awaitTermination(2, TimeUnit.SECONDS)) {
                    learningExecutor.shutdownNow();
                }
                if (LogConfig.LOG_SERVER_START) {
                    System.out.println("Background learning thread stopped.");
                }
            } catch (InterruptedException e) {
                learningExecutor.shutdownNow();
                Thread.currentThread().interrupt();
            }
        }
    }

    /**
     * 외부에서 부하 점수 계산용 유틸리티 제공
     */
    public double computeLoadScore(int queueSize, int activeThreads, int maxThreads,
                                   long usedMemoryMB, long maxMemoryMB) {
        return MessageImpactTracker.computeLoadScore(
            queueSize, activeThreads, maxThreads, usedMemoryMB, maxMemoryMB
        );
    }

    /**
     * 직접 메시지 전송 기록 (외부에서 전송 후 호출)
     */
    public void recordMessageSent(MessageType type, int count) {
        impactTracker.recordMessageSent(type, count);
    }

    /**
     * 직접 부하 기록
     */
    public void recordLoad(double loadScore) {
        impactTracker.recordLoad(loadScore);
    }

    /**
     * 학습 엔진 조회 (고급 제어용)
     */
    public BackpropagationEngine getBackpropEngine() {
        return backpropEngine;
    }

    /**
     * 영향도 추적기 조회 (고급 제어용)
     */
    public MessageImpactTracker getImpactTracker() {
        return impactTracker;
    }

    /**
     * 역전파 엔진 조회 (메트릭 수집용)
     */
    public BackpropagationEngine getBackpropagationEngine() {
        return backpropEngine;
    }

    /**
     * 특정 메시지 타입의 전송 우선순위 조회
     */
    public double getTransmissionPriority(MessageType type) {
        return backpropEngine.getTransmissionPriority(type);
    }

    /**
     * 학습 모드 조회
     */
    public LearningMode getLearningMode() {
        return learningMode;
    }

    /**
     * 학습 활성화 여부 조회 (하위 호환성)
     * @deprecated Use getLearningMode() instead
     */
    @Deprecated
    public boolean isLearningEnabled() {
        return learningMode == LearningMode.ON;
    }

    /**
     * 전송/차단 카운터 조회 (메트릭용)
     */
    public long getTransmitCount(MessageType type) {
        return transmitCounters.get(type).get();
    }

    public long getBlockCount(MessageType type) {
        return blockCounters.get(type).get();
    }

    /**
     * 평균 메시지 간격 계산
     */
    public double getAverageMessageInterval() {
        if (learningMode == LearningMode.OFF) {
            // 학습 비활성화 시 기본 간격
            double sum = 0;
            for (Long interval : adaptiveIntervals.values()) {
                sum += interval;
            }
            double avg = sum / adaptiveIntervals.size();
            if (util.LogConfig.DEBUG_AVG_INTERVAL) {
                System.out.println("[DEBUG-AVG-INTERVAL] Learning OFF: avg=" + avg + "ms");
            }
            return avg;
        }

        // REGRESSION 또는 ON 시 BackpropagationEngine에서 실제 간격 조회
        double sum = 0;
        if (util.LogConfig.DEBUG_AVG_INTERVAL) {
            System.out.print("[DEBUG-AVG-INTERVAL] Learning ON intervals: ");
        }
        for (MessageType type : MessageType.values()) {
            long interval = backpropEngine.getActualTransmissionInterval(type);
            if (util.LogConfig.DEBUG_AVG_INTERVAL) {
                System.out.print(type + "=" + interval + "ms ");
            }
            sum += interval;
        }
        double avg = sum / MessageType.values().length;
        if (util.LogConfig.DEBUG_AVG_INTERVAL) {
            System.out.println("-> avg=" + avg + "ms");
        }
        return avg;
    }
}
