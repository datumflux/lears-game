// PerformanceMetricsLogger.java
package metrics;

import java.io.*;
import java.text.SimpleDateFormat;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicLong;
import server.GameWorld;

/**
 * 성능 메트릭을 수집하고 CSV 파일로 로그를 남기는 클래스
 * 그래프 시각화를 위한 시계열 데이터 생성
 */
public class PerformanceMetricsLogger {

    private static volatile PerformanceMetricsLogger instance;

    private final String logDirectory;
    private final boolean learningEnabled;
    private final String sessionId;

    // CSV 작성기
    private PrintWriter csvWriter;
    private final Object writerLock = new Object();

    // 메트릭 수집 주기
    private static final long COLLECTION_INTERVAL_MS = 1000; // 1초마다

    // 메트릭 데이터
    private final ConcurrentLinkedQueue<MetricSnapshot> metricsHistory;
    private static final int MAX_HISTORY_SIZE = 3600; // 1시간치 (1초 × 3600)

    // 최신 스냅샷 (업데이트용)
    private volatile MetricSnapshot currentSnapshot;

    // 통계용 누적 카운터
    private final AtomicLong totalMessagesBlocked;
    private final AtomicLong totalMessagesTransmitted;

    // CPU 측정 최적화 (1초 동안의 CPU 사용량 측정)
    private long lastCpuMeasureTime = 0;
    private long lastTotalCpuTime = 0;
    private long cpuTimePerSecondMs = 0;

    // 실행 중 플래그
    private volatile boolean running;
    private ScheduledExecutorService scheduler;

    // BackpropagationEngine 참조 (학습 데이터 수집용)
    private feedback.BackpropagationEngine backpropEngine;

    // 추가 메트릭 카운터: 클라이언트 입력
    private final AtomicLong clientInputCount = new AtomicLong(0);
    private final AtomicLong clientInputMoveCount = new AtomicLong(0);
    private final AtomicLong clientInputShootCount = new AtomicLong(0);
    private final AtomicLong clientInputConeCount = new AtomicLong(0);

    // 추가 메트릭 수집: 시야 내 플레이어 수
    private final ConcurrentLinkedQueue<Integer> nearbyPlayersCounts = new ConcurrentLinkedQueue<>();
    private static final int MAX_NEARBY_SAMPLE_SIZE = 1000;

    // 추가 메트릭 수집: 실제 전송된 플레이어 수 (적응형 필터링 후)
    private final ConcurrentLinkedQueue<Integer> transmittedPlayersCounts = new ConcurrentLinkedQueue<>();
    private static final int MAX_TRANSMITTED_SAMPLE_SIZE = 1000;

    // 추가 메트릭 카운터: 상태 업데이트 빈도
    private final AtomicLong stateUpdateAttempts = new AtomicLong(0);
    private final AtomicLong stateUpdateSuccess = new AtomicLong(0);
    private final AtomicLong stateUpdateThrottled = new AtomicLong(0);

    // 추가 메트릭 카운터: 공격 활동
    private final AtomicLong projectileShots = new AtomicLong(0);
    private final AtomicLong coneAttacks = new AtomicLong(0);
    private final AtomicLong damageEvents = new AtomicLong(0);
    private final AtomicLong deathEvents = new AtomicLong(0);

    public PerformanceMetricsLogger(String logDirectory, boolean learningEnabled) {
        this.logDirectory = logDirectory;
        this.learningEnabled = learningEnabled;
        this.sessionId = generateSessionId();
        this.metricsHistory = new ConcurrentLinkedQueue<>();
        this.totalMessagesBlocked = new AtomicLong(0);
        this.totalMessagesTransmitted = new AtomicLong(0);
        this.currentSnapshot = new MetricSnapshot(); // 초기 스냅샷 생성

        createLogDirectory();
        initializeCsvWriter();

        // 싱글톤 인스턴스 설정
        instance = this;
    }

    /**
     * 싱글톤 인스턴스 가져오기
     */
    public static PerformanceMetricsLogger getInstance() {
        return instance;
    }

    /**
     * 싱글톤 인스턴스 직접 설정 (GameServer에서 호출)
     */
    public static void setInstance(PerformanceMetricsLogger logger) {
        instance = logger;
    }

    /**
     * BackpropagationEngine 설정 (학습 데이터 수집용)
     */
    public void setBackpropEngine(feedback.BackpropagationEngine engine) {
        this.backpropEngine = engine;
    }

    /**
     * 세션 ID 생성 (파일명 구분용)
     */
    private String generateSessionId() {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyyMMdd_HHmmss");
        String mode = learningEnabled ? "learning_ON" : "learning_OFF";
        return mode + "_" + sdf.format(new Date());
    }

    /**
     * 로그 디렉토리 생성
     */
    private void createLogDirectory() {
        File dir = new File(logDirectory);
        if (!dir.exists()) {
            dir.mkdirs();
        }
    }

    /**
     * CSV 파일 초기화 및 헤더 작성
     */
    private void initializeCsvWriter() {
        try {
            String filename = logDirectory + File.separator + "metrics_" + sessionId + ".csv";
            csvWriter = new PrintWriter(new BufferedWriter(new FileWriter(filename, false)));

            // CSV 헤더
            csvWriter.println("timestamp,elapsed_sec,learning_enabled," +
                "server_load,queue_size,active_threads,thread_utilization," +
                "used_memory_mb,memory_utilization," +
                "active_players,active_objects," +
                "messages_transmitted_per_sec,messages_blocked_per_sec," +
                "total_transmitted,total_blocked,block_rate," +
                "avg_message_interval_ms," +
                "cpu_time_ms,gc_count,gc_time_ms," +
                // 학습 데이터 (메시지 타입별)
                "weight_own_state,weight_nearby_players,weight_projectile,weight_cone,weight_damage,weight_death," +
                "interval_own_state,interval_nearby_players,interval_projectile,interval_cone,interval_damage,interval_death," +
                // 타입별 차단 통계
                "blocked_own_state,blocked_nearby_players,blocked_projectile,blocked_cone,blocked_damage,blocked_death," +
                "transmitted_own_state,transmitted_nearby_players,transmitted_projectile,transmitted_cone,transmitted_damage,transmitted_death," +
                // 추가 메트릭: 클라이언트 입력
                "client_input_received_per_sec,client_input_move,client_input_shoot,client_input_cone," +
                // 추가 메트릭: 시야 내 플레이어 수
                "avg_nearby_players_count,max_nearby_players_count,min_nearby_players_count,std_nearby_players_count," +
                // 추가 메트릭: 실제 전송된 플레이어 수 (적응형 필터링 후)
                "avg_transmitted_players_count,max_transmitted_players_count,min_transmitted_players_count,std_transmitted_players_count," +
                // 추가 메트릭: 상태 업데이트 빈도
                "state_update_attempts_per_sec,state_update_success_per_sec,state_update_throttled_per_sec," +
                // 추가 메트릭: 공격 활동 통계
                "projectile_shots_per_sec,cone_attacks_per_sec,damage_events_per_sec,death_events_per_sec");

            csvWriter.flush();

            System.out.println("Performance log initialized: " + filename);

        } catch (IOException e) {
            System.err.println("Failed to create CSV log: " + e.getMessage());
        }
    }

    /**
     * 메트릭 수집 시작
     */
    public void startCollection() {
        running = true;
        scheduler = Executors.newScheduledThreadPool(1, r -> {
            Thread t = new Thread(r, "MetricsCollector");
            t.setDaemon(true);
            return t;
        });

        scheduler.scheduleAtFixedRate(
            this::collectAndLogMetrics,
            0,
            COLLECTION_INTERVAL_MS,
            TimeUnit.MILLISECONDS
        );

        System.out.println("Performance metrics collection started (interval: " +
            COLLECTION_INTERVAL_MS + "ms)");
    }

    /**
     * 메트릭 수집 및 로그 기록
     */
    private void collectAndLogMetrics() {
        try {
            MetricSnapshot snapshot = collectCurrentMetrics();

            // 현재 스냅샷 업데이트
            currentSnapshot = snapshot;

            // 히스토리에 추가
            metricsHistory.offer(snapshot);
            if (metricsHistory.size() > MAX_HISTORY_SIZE) {
                metricsHistory.poll();
            }

            // CSV에 기록
            logToCsv(snapshot);

        } catch (Exception e) {
            System.err.println("Error collecting metrics: " + e.getMessage());
            e.printStackTrace();
        }
    }

    /**
     * 현재 메트릭 수집
     */
    private MetricSnapshot collectCurrentMetrics() {
        // 기존 currentSnapshot을 복사 (GameServer에서 업데이트한 값 유지)
        MetricSnapshot snapshot;
        if (currentSnapshot != null) {
            snapshot = currentSnapshot.copy();
        } else {
            snapshot = new MetricSnapshot();
        }

        snapshot.timestamp = System.currentTimeMillis();
        snapshot.learningEnabled = this.learningEnabled;

        // 런타임 메트릭
        Runtime runtime = Runtime.getRuntime();
        snapshot.usedMemoryMB = (runtime.totalMemory() - runtime.freeMemory()) / (1024 * 1024);
        snapshot.maxMemoryMB = runtime.maxMemory() / (1024 * 1024);
        snapshot.memoryUtilization = (double) snapshot.usedMemoryMB / snapshot.maxMemoryMB;

        // GC 메트릭
        collectGarbageCollectionMetrics(snapshot);

        // CPU 시간 (근사치)
        collectCpuMetrics(snapshot);

        // 추가 메트릭 수집
        collectAdditionalMetrics(snapshot);

        return snapshot;
    }

    /**
     * 추가 메트릭 수집 및 카운터 리셋
     */
    private void collectAdditionalMetrics(MetricSnapshot snapshot) {
        // 클라이언트 입력 메트릭 (카운터 리셋)
        snapshot.clientInputReceivedPerSec = clientInputCount.getAndSet(0);
        snapshot.clientInputMove = clientInputMoveCount.getAndSet(0);
        snapshot.clientInputShoot = clientInputShootCount.getAndSet(0);
        snapshot.clientInputCone = clientInputConeCount.getAndSet(0);

        // 시야 내 플레이어 수 통계
        if (!nearbyPlayersCounts.isEmpty()) {
            double sum = 0;
            int min = Integer.MAX_VALUE;
            int max = Integer.MIN_VALUE;
            int count = 0;

            for (Integer nearby : nearbyPlayersCounts) {
                sum += nearby;
                min = Math.min(min, nearby);
                max = Math.max(max, nearby);
                count++;
            }

            double avg = sum / count;
            snapshot.avgNearbyPlayersCount = avg;
            snapshot.minNearbyPlayersCount = min;
            snapshot.maxNearbyPlayersCount = max;

            // 표준편차 계산
            double variance = 0;
            for (Integer nearby : nearbyPlayersCounts) {
                variance += Math.pow(nearby - avg, 2);
            }
            snapshot.stdNearbyPlayersCount = Math.sqrt(variance / count);

            // 샘플 큐 초기화 (다음 1초를 위해)
            nearbyPlayersCounts.clear();
        } else {
            snapshot.avgNearbyPlayersCount = 0;
            snapshot.minNearbyPlayersCount = 0;
            snapshot.maxNearbyPlayersCount = 0;
            snapshot.stdNearbyPlayersCount = 0;
        }

        // 실제 전송된 플레이어 수 통계 (적응형 필터링 후)
        if (!transmittedPlayersCounts.isEmpty()) {
            double sum = 0;
            int min = Integer.MAX_VALUE;
            int max = Integer.MIN_VALUE;
            int count = 0;

            for (Integer transmitted : transmittedPlayersCounts) {
                sum += transmitted;
                min = Math.min(min, transmitted);
                max = Math.max(max, transmitted);
                count++;
            }

            double avg = sum / count;
            snapshot.avgTransmittedPlayersCount = avg;
            snapshot.minTransmittedPlayersCount = min;
            snapshot.maxTransmittedPlayersCount = max;

            // 표준편차 계산
            double variance = 0;
            for (Integer transmitted : transmittedPlayersCounts) {
                variance += Math.pow(transmitted - avg, 2);
            }
            snapshot.stdTransmittedPlayersCount = Math.sqrt(variance / count);

            // 샘플 큐 초기화 (다음 1초를 위해)
            transmittedPlayersCounts.clear();
        } else {
            snapshot.avgTransmittedPlayersCount = 0;
            snapshot.minTransmittedPlayersCount = 0;
            snapshot.maxTransmittedPlayersCount = 0;
            snapshot.stdTransmittedPlayersCount = 0;
        }

        // 상태 업데이트 빈도 메트릭 (카운터 리셋)
        snapshot.stateUpdateAttemptsPerSec = stateUpdateAttempts.getAndSet(0);
        snapshot.stateUpdateSuccessPerSec = stateUpdateSuccess.getAndSet(0);
        snapshot.stateUpdateThrottledPerSec = stateUpdateThrottled.getAndSet(0);

        // 공격 활동 통계 (카운터 리셋)
        snapshot.projectileShotsPerSec = projectileShots.getAndSet(0);
        snapshot.coneAttacksPerSec = coneAttacks.getAndSet(0);
        snapshot.damageEventsPerSec = damageEvents.getAndSet(0);
        snapshot.deathEventsPerSec = deathEvents.getAndSet(0);
    }

    /**
     * GC 메트릭 수집
     */
    private void collectGarbageCollectionMetrics(MetricSnapshot snapshot) {
        long totalGcCount = 0;
        long totalGcTime = 0;

        for (java.lang.management.GarbageCollectorMXBean gc :
             java.lang.management.ManagementFactory.getGarbageCollectorMXBeans()) {
            long count = gc.getCollectionCount();
            if (count >= 0) {
                totalGcCount += count;
            }
            long time = gc.getCollectionTime();
            if (time >= 0) {
                totalGcTime += time;
            }
        }

        snapshot.gcCount = totalGcCount;
        snapshot.gcTimeMs = totalGcTime;
    }

    /**
     * CPU 메트릭 수집 (1초 동안의 CPU 사용 시간 측정)
     *
     * 이전 측정 시점과 현재 시점의 CPU 시간 차이를 계산하여
     * 1초 동안 실제로 사용한 CPU 시간을 밀리초 단위로 측정
     */
    private void collectCpuMetrics(MetricSnapshot snapshot) {
        long currentTime = System.currentTimeMillis();

        java.lang.management.ThreadMXBean threadMXBean =
            java.lang.management.ManagementFactory.getThreadMXBean();

        // 현재 모든 스레드의 총 CPU 시간 측정
        long totalCpuTime = 0;
        for (long threadId : threadMXBean.getAllThreadIds()) {
            long cpuTime = threadMXBean.getThreadCpuTime(threadId);
            if (cpuTime > 0) {
                totalCpuTime += cpuTime;
            }
        }

        // 첫 측정이 아닌 경우, 차분값 계산
        if (lastCpuMeasureTime > 0) {
            long cpuTimeDelta = totalCpuTime - lastTotalCpuTime; // 나노초
            long timeDelta = currentTime - lastCpuMeasureTime;   // 밀리초

            if (timeDelta > 0) {
                // 1초 동안의 CPU 사용 시간 (밀리초)
                cpuTimePerSecondMs = (cpuTimeDelta / 1_000_000) * 1000 / timeDelta;
            }
        }

        // 다음 측정을 위해 현재 값 저장
        lastCpuMeasureTime = currentTime;
        lastTotalCpuTime = totalCpuTime;

        // 스냅샷에 1초당 CPU 사용 시간 기록
        snapshot.cpuTimeMs = cpuTimePerSecondMs;
    }

    /**
     * 서버 메트릭 업데이트 (외부에서 호출)
     */
    public void updateServerMetrics(
            double serverLoad,
            int queueSize,
            int activeThreads,
            int maxThreads,
            int activePlayers,
            int activeObjects) {

        MetricSnapshot snapshot = currentSnapshot;
        if (snapshot != null) {
            snapshot.serverLoad = serverLoad;
            snapshot.queueSize = queueSize;
            snapshot.activeThreads = activeThreads;
            snapshot.maxThreads = maxThreads;
            snapshot.threadUtilization = maxThreads > 0 ? (double) activeThreads / maxThreads : 0;
            snapshot.activePlayers = activePlayers;
            snapshot.activeObjects = activeObjects;
        }
    }

    /**
     * 메시지 전송 통계 업데이트
     */
    public void updateMessageStats(long transmitted, long blocked) {
        totalMessagesTransmitted.addAndGet(transmitted);
        totalMessagesBlocked.addAndGet(blocked);

        MetricSnapshot snapshot = currentSnapshot;
        if (snapshot != null) {
            snapshot.messagesTransmittedPerSec = transmitted;
            snapshot.messagesBlockedPerSec = blocked;
            snapshot.totalTransmitted = totalMessagesTransmitted.get();
            snapshot.totalBlocked = totalMessagesBlocked.get();

            long total = snapshot.totalTransmitted + snapshot.totalBlocked;
            snapshot.blockRate = total > 0 ? (double) snapshot.totalBlocked / total : 0;
        }
    }

    /**
     * 평균 메시지 전송 간격 업데이트
     */
    public void updateAverageMessageInterval(double intervalMs) {
        MetricSnapshot snapshot = currentSnapshot;
        if (snapshot != null) {
            snapshot.avgMessageIntervalMs = intervalMs;
        }
    }

    /**
     * CSV에 메트릭 기록
     */
    private void logToCsv(MetricSnapshot snapshot) {
        synchronized (writerLock) {
            if (csvWriter == null) {
                return;
            }

            // 첫 스냅샷의 타임스탬프 기준으로 경과 시간 계산
            MetricSnapshot first = metricsHistory.peek();
            long elapsedSec = first != null ?
                (snapshot.timestamp - first.timestamp) / 1000 : 0;

            csvWriter.printf("%d,%d,%s," +
                "%.3f,%d,%d,%.3f," +
                "%d,%.3f," +
                "%d,%d," +
                "%d,%d," +
                "%d,%d,%.3f," +
                "%.2f," +
                "%d,%d,%d",

                snapshot.timestamp,
                elapsedSec,
                snapshot.learningEnabled ? "true" : "false",

                snapshot.serverLoad,
                snapshot.queueSize,
                snapshot.activeThreads,
                snapshot.threadUtilization,

                snapshot.usedMemoryMB,
                snapshot.memoryUtilization,

                snapshot.activePlayers,
                snapshot.activeObjects,

                snapshot.messagesTransmittedPerSec,
                snapshot.messagesBlockedPerSec,

                snapshot.totalTransmitted,
                snapshot.totalBlocked,
                snapshot.blockRate,

                snapshot.avgMessageIntervalMs,

                snapshot.cpuTimeMs,
                snapshot.gcCount,
                snapshot.gcTimeMs
            );

            // 학습 데이터 추가 (BackpropagationEngine에서 수집)
            if (backpropEngine != null) {
                // 메시지 타입별 가중치 (학습된 부하 기여도)
                for (feedback.MessageImpactTracker.MessageType type :
                     feedback.MessageImpactTracker.MessageType.values()) {
                    double weight = backpropEngine.getWeight(type);
                    csvWriter.printf(",%.3f", weight);
                }

                // 메시지 타입별 실제 전송 간격
                for (feedback.MessageImpactTracker.MessageType type :
                     feedback.MessageImpactTracker.MessageType.values()) {
                    long interval = backpropEngine.getActualTransmissionInterval(type);
                    csvWriter.printf(",%d", interval);
                }
            } else {
                // BackpropagationEngine이 없으면 기본값 출력
                for (int i = 0; i < feedback.MessageImpactTracker.MessageType.values().length * 2; i++) {
                    csvWriter.print(",0");
                }
            }

            // 타입별 차단/전송 통계 추가
            if (backpropEngine != null) {
                feedback.AdaptiveMessageThrottler throttler =
                    GameWorld.getInstance().getMessageThrottler();

                if (throttler != null) {
                    // 메시지 타입별 차단 통계
                    for (feedback.MessageImpactTracker.MessageType type :
                         feedback.MessageImpactTracker.MessageType.values()) {
                        long blocked = throttler.getBlockCount(type);
                        csvWriter.printf(",%d", blocked);
                    }

                    // 메시지 타입별 전송 통계
                    for (feedback.MessageImpactTracker.MessageType type :
                         feedback.MessageImpactTracker.MessageType.values()) {
                        long transmitted = throttler.getTransmitCount(type);
                        csvWriter.printf(",%d", transmitted);
                    }
                } else {
                    // throttler가 없으면 0으로 채움
                    for (int i = 0; i < feedback.MessageImpactTracker.MessageType.values().length * 2; i++) {
                        csvWriter.print(",0");
                    }
                }
            } else {
                // BackpropagationEngine이 없으면 0으로 채움
                for (int i = 0; i < feedback.MessageImpactTracker.MessageType.values().length * 2; i++) {
                    csvWriter.print(",0");
                }
            }

            // 추가 메트릭 출력
            csvWriter.printf(",%d,%d,%d,%d",
                snapshot.clientInputReceivedPerSec,
                snapshot.clientInputMove,
                snapshot.clientInputShoot,
                snapshot.clientInputCone);

            csvWriter.printf(",%.2f,%d,%d,%.2f",
                snapshot.avgNearbyPlayersCount,
                snapshot.maxNearbyPlayersCount,
                snapshot.minNearbyPlayersCount,
                snapshot.stdNearbyPlayersCount);

            csvWriter.printf(",%.2f,%d,%d,%.2f",
                snapshot.avgTransmittedPlayersCount,
                snapshot.maxTransmittedPlayersCount,
                snapshot.minTransmittedPlayersCount,
                snapshot.stdTransmittedPlayersCount);

            csvWriter.printf(",%d,%d,%d",
                snapshot.stateUpdateAttemptsPerSec,
                snapshot.stateUpdateSuccessPerSec,
                snapshot.stateUpdateThrottledPerSec);

            csvWriter.printf(",%d,%d,%d,%d",
                snapshot.projectileShotsPerSec,
                snapshot.coneAttacksPerSec,
                snapshot.damageEventsPerSec,
                snapshot.deathEventsPerSec);

            csvWriter.println();
            csvWriter.flush();
        }
    }

    // ========================================================================
    // 추가 메트릭 기록 메서드들
    // ========================================================================

    /**
     * 클라이언트 입력 메시지 기록
     */
    public void recordClientInput(String inputType) {
        clientInputCount.incrementAndGet();

        if (inputType != null) {
            switch (inputType) {
                case "MOVE":
                    clientInputMoveCount.incrementAndGet();
                    break;
                case "SHOOT":
                    clientInputShootCount.incrementAndGet();
                    break;
                case "CONE":
                    clientInputConeCount.incrementAndGet();
                    break;
            }
        }
    }

    /**
     * 시야 내 플레이어 수 기록
     */
    public void recordNearbyPlayersCount(int count) {
        nearbyPlayersCounts.offer(count);
        if (nearbyPlayersCounts.size() > MAX_NEARBY_SAMPLE_SIZE) {
            nearbyPlayersCounts.poll(); // 오래된 샘플 제거
        }
    }

    /**
     * 실제 전송된 플레이어 수 기록 (적응형 필터링 후)
     */
    public void recordTransmittedPlayersCount(int count) {
        transmittedPlayersCounts.offer(count);
        if (transmittedPlayersCounts.size() > MAX_TRANSMITTED_SAMPLE_SIZE) {
            transmittedPlayersCounts.poll(); // 오래된 샘플 제거
        }
    }

    /**
     * 상태 업데이트 시도 기록
     */
    public void recordStateUpdateAttempt() {
        stateUpdateAttempts.incrementAndGet();
    }

    /**
     * 상태 업데이트 성공 기록
     */
    public void recordStateUpdateSuccess() {
        stateUpdateSuccess.incrementAndGet();
    }

    /**
     * 상태 업데이트 억제 기록
     */
    public void recordStateUpdateThrottled() {
        stateUpdateThrottled.incrementAndGet();
    }

    /**
     * 투사체 발사 기록
     */
    public void recordProjectileShot() {
        projectileShots.incrementAndGet();
    }

    /**
     * 특수 공격 기록
     */
    public void recordConeAttack() {
        coneAttacks.incrementAndGet();
    }

    /**
     * 데미지 이벤트 기록
     */
    public void recordDamageEvent() {
        damageEvents.incrementAndGet();
    }

    /**
     * 사망 이벤트 기록
     */
    public void recordDeathEvent() {
        deathEvents.incrementAndGet();
    }

    /**
     * 요약 통계 출력 및 저장
     */
    public void printSummary() {
        System.out.println("\n========== Performance Summary ==========");
        System.out.println("Session: " + sessionId);
        System.out.println("Learning Enabled: " + learningEnabled);
        System.out.println("Duration: " + metricsHistory.size() + " seconds");

        if (!metricsHistory.isEmpty()) {
            // 평균 계산
            double avgLoad = 0;
            double avgMemory = 0;
            double avgThreadUtil = 0;
            long totalTransmitted = 0;
            long totalBlocked = 0;

            for (MetricSnapshot snapshot : metricsHistory) {
                avgLoad += snapshot.serverLoad;
                avgMemory += snapshot.memoryUtilization;
                avgThreadUtil += snapshot.threadUtilization;
            }

            int size = metricsHistory.size();
            avgLoad /= size;
            avgMemory /= size;
            avgThreadUtil /= size;

            // 마지막 스냅샷 가져오기 (iterator 사용)
            MetricSnapshot last = null;
            for (MetricSnapshot s : metricsHistory) {
                last = s;
            }

            if (last != null) {
                totalTransmitted = last.totalTransmitted;
                totalBlocked = last.totalBlocked;
            }

            System.out.printf("Avg Server Load: %.3f%n", avgLoad);
            System.out.printf("Avg Memory Utilization: %.1f%%%n", avgMemory * 100);
            System.out.printf("Avg Thread Utilization: %.1f%%%n", avgThreadUtil * 100);
            System.out.printf("Total Messages Transmitted: %d%n", totalTransmitted);
            System.out.printf("Total Messages Blocked: %d%n", totalBlocked);
            if (last != null) {
                System.out.printf("Block Rate: %.1f%%%n", last.blockRate * 100);
            }
        }

        System.out.println("=========================================\n");

        // 요약 파일 저장
        saveSummaryToFile();
    }

    /**
     * 요약 통계를 별도 파일로 저장
     */
    private void saveSummaryToFile() {
        try {
            String filename = logDirectory + File.separator + "summary_" + sessionId + ".txt";
            PrintWriter writer = new PrintWriter(new FileWriter(filename));

            writer.println("Performance Test Summary");
            writer.println("========================");
            writer.println("Session: " + sessionId);
            writer.println("Learning Enabled: " + learningEnabled);
            writer.println("Duration: " + metricsHistory.size() + " seconds");
            writer.println();

            // 통계 계산 및 기록
            if (!metricsHistory.isEmpty()) {
                calculateAndWriteStatistics(writer);
            }

            writer.close();
            System.out.println("Summary saved to: " + filename);

        } catch (IOException e) {
            System.err.println("Failed to save summary: " + e.getMessage());
        }
    }

    /**
     * 통계 계산 및 작성
     */
    private void calculateAndWriteStatistics(PrintWriter writer) {
        double sumLoad = 0, sumMemory = 0, sumThreadUtil = 0;
        double maxLoad = 0, maxMemory = 0, maxThreadUtil = 0;
        double minLoad = Double.MAX_VALUE, minMemory = Double.MAX_VALUE;

        for (MetricSnapshot s : metricsHistory) {
            sumLoad += s.serverLoad;
            sumMemory += s.memoryUtilization;
            sumThreadUtil += s.threadUtilization;

            maxLoad = Math.max(maxLoad, s.serverLoad);
            maxMemory = Math.max(maxMemory, s.memoryUtilization);
            maxThreadUtil = Math.max(maxThreadUtil, s.threadUtilization);

            minLoad = Math.min(minLoad, s.serverLoad);
            minMemory = Math.min(minMemory, s.memoryUtilization);
        }

        int size = metricsHistory.size();

        writer.printf("Server Load - Avg: %.3f, Min: %.3f, Max: %.3f%n",
            sumLoad / size, minLoad, maxLoad);
        writer.printf("Memory Utilization - Avg: %.1f%%, Min: %.1f%%, Max: %.1f%%%n",
            (sumMemory / size) * 100, minMemory * 100, maxMemory * 100);
        writer.printf("Thread Utilization - Avg: %.1f%%, Max: %.1f%%%n",
            (sumThreadUtil / size) * 100, maxThreadUtil * 100);

        // 마지막 스냅샷 가져오기
        MetricSnapshot last = null;
        for (MetricSnapshot s : metricsHistory) {
            last = s;
        }

        if (last != null) {
            writer.printf("%nMessages Transmitted: %d%n", last.totalTransmitted);
            writer.printf("Messages Blocked: %d%n", last.totalBlocked);
            writer.printf("Block Rate: %.2f%%%n", last.blockRate * 100);
        }
    }

    /**
     * 로거 종료
     */
    public void shutdown() {
        running = false;

        if (scheduler != null) {
            scheduler.shutdown();
            try {
                scheduler.awaitTermination(5, TimeUnit.SECONDS);
            } catch (InterruptedException e) {
                scheduler.shutdownNow();
            }
        }

        printSummary();

        synchronized (writerLock) {
            if (csvWriter != null) {
                csvWriter.close();
            }
        }

        System.out.println("Performance metrics logger stopped.");
    }

    // 메트릭 스냅샷 클래스
    private static class MetricSnapshot {
        long timestamp;
        boolean learningEnabled;

        // 서버 부하
        double serverLoad;
        int queueSize;
        int activeThreads;
        int maxThreads;
        double threadUtilization;

        // 메모리
        long usedMemoryMB;
        long maxMemoryMB;
        double memoryUtilization;

        // 게임 오브젝트
        int activePlayers;
        int activeObjects;

        // 메시지 통계
        long messagesTransmittedPerSec;
        long messagesBlockedPerSec;
        long totalTransmitted;
        long totalBlocked;
        double blockRate;

        // 메시지 간격
        double avgMessageIntervalMs;

        // CPU & GC
        long cpuTimeMs;
        long gcCount;
        long gcTimeMs;

        // 추가 메트릭: 클라이언트 입력
        long clientInputReceivedPerSec;
        long clientInputMove;
        long clientInputShoot;
        long clientInputCone;

        // 추가 메트릭: 시야 내 플레이어 수
        double avgNearbyPlayersCount;
        int maxNearbyPlayersCount;
        int minNearbyPlayersCount;
        double stdNearbyPlayersCount;

        // 추가 메트릭: 실제 전송된 플레이어 수 (적응형 필터링 후)
        double avgTransmittedPlayersCount;
        int maxTransmittedPlayersCount;
        int minTransmittedPlayersCount;
        double stdTransmittedPlayersCount;

        // 추가 메트릭: 상태 업데이트 빈도
        long stateUpdateAttemptsPerSec;
        long stateUpdateSuccessPerSec;
        long stateUpdateThrottledPerSec;

        // 추가 메트릭: 공격 활동 통계
        long projectileShotsPerSec;
        long coneAttacksPerSec;
        long damageEventsPerSec;
        long deathEventsPerSec;

        /**
         * 스냅샷 복사 (Race Condition 방지)
         */
        MetricSnapshot copy() {
            MetricSnapshot copy = new MetricSnapshot();
            copy.timestamp = this.timestamp;
            copy.learningEnabled = this.learningEnabled;
            copy.serverLoad = this.serverLoad;
            copy.queueSize = this.queueSize;
            copy.activeThreads = this.activeThreads;
            copy.maxThreads = this.maxThreads;
            copy.threadUtilization = this.threadUtilization;
            copy.usedMemoryMB = this.usedMemoryMB;
            copy.maxMemoryMB = this.maxMemoryMB;
            copy.memoryUtilization = this.memoryUtilization;
            copy.activePlayers = this.activePlayers;
            copy.activeObjects = this.activeObjects;
            copy.messagesTransmittedPerSec = this.messagesTransmittedPerSec;
            copy.messagesBlockedPerSec = this.messagesBlockedPerSec;
            copy.totalTransmitted = this.totalTransmitted;
            copy.totalBlocked = this.totalBlocked;
            copy.blockRate = this.blockRate;
            copy.avgMessageIntervalMs = this.avgMessageIntervalMs;
            copy.cpuTimeMs = this.cpuTimeMs;
            copy.gcCount = this.gcCount;
            copy.gcTimeMs = this.gcTimeMs;

            // 추가 메트릭 복사
            copy.clientInputReceivedPerSec = this.clientInputReceivedPerSec;
            copy.clientInputMove = this.clientInputMove;
            copy.clientInputShoot = this.clientInputShoot;
            copy.clientInputCone = this.clientInputCone;

            copy.avgNearbyPlayersCount = this.avgNearbyPlayersCount;
            copy.maxNearbyPlayersCount = this.maxNearbyPlayersCount;
            copy.minNearbyPlayersCount = this.minNearbyPlayersCount;
            copy.stdNearbyPlayersCount = this.stdNearbyPlayersCount;

            copy.avgTransmittedPlayersCount = this.avgTransmittedPlayersCount;
            copy.maxTransmittedPlayersCount = this.maxTransmittedPlayersCount;
            copy.minTransmittedPlayersCount = this.minTransmittedPlayersCount;
            copy.stdTransmittedPlayersCount = this.stdTransmittedPlayersCount;

            copy.stateUpdateAttemptsPerSec = this.stateUpdateAttemptsPerSec;
            copy.stateUpdateSuccessPerSec = this.stateUpdateSuccessPerSec;
            copy.stateUpdateThrottledPerSec = this.stateUpdateThrottledPerSec;

            copy.projectileShotsPerSec = this.projectileShotsPerSec;
            copy.coneAttacksPerSec = this.coneAttacksPerSec;
            copy.damageEventsPerSec = this.damageEventsPerSec;
            copy.deathEventsPerSec = this.deathEventsPerSec;

            return copy;
        }
    }
}
