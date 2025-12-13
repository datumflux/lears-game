// GameServer.java 수정
package server;

import java.io.IOException;

import network.NetworkManager;
import metrics.PerformanceMetricsLogger;
import feedback.MessageImpactTracker.MessageType;
import feedback.AdaptiveMessageThrottler;
import feedback.LearningMode;
import util.LogConfig;

public class GameServer {
    private final int port;
    private final int threadPoolSize;
    private final LearningMode learningMode;
    private final NetworkManager networkManager;
    private final PerformanceMetricsLogger metricsLogger;
    private volatile boolean running;

    // 이전 통계값 (증가량 계산용)
    private long previousTotalTransmitted = 0;
    private long previousTotalBlocked = 0;
    private long startTime = 0;
    
    public GameServer(int port, int threadPoolSize) {
        this(port, threadPoolSize, LearningMode.ON, "./logs"); // 기본값: 학습 활성화
    }

    public GameServer(int port, int threadPoolSize, LearningMode learningMode, String logDirectory) {
        this.port = port;
        this.threadPoolSize = threadPoolSize;
        this.learningMode = learningMode;
        this.networkManager = new NetworkManager(port);
        this.metricsLogger = new PerformanceMetricsLogger(logDirectory, learningMode);
    }
    
    public void start() throws IOException {
        startTime = System.currentTimeMillis();

        // 게임 월드 초기화
        GameWorld.initialize(threadPoolSize, learningMode);

        // BackpropagationEngine 연결 (학습 데이터 수집용)
        GameWorld world = GameWorld.getInstance();
        if (learningMode == LearningMode.ON && world.getMessageThrottler() != null) {
            metricsLogger.setBackpropEngine(
                world.getMessageThrottler().getBackpropagationEngine()
            );
        }

        if (LogConfig.LOG_SERVER_START) {
            System.out.println("=== LEARS Game Server ===");
            System.out.println("Port: " + port);
            System.out.println("Thread pool size: " + threadPoolSize);
            System.out.println("Learning mode: " + learningMode);
            System.out.println("========================");
        }

        // 성능 메트릭 수집 시작
        metricsLogger.startCollection();

        // 네트워크 매니저 시작
        networkManager.start();

        running = true;

        // 통계 출력 스레드
        startStatsThread();

        // 클라이언트 연결 모니터링 시작
        startConnectionMonitoring();

        // 메인 스레드는 대기
        while (running) {
            try {
                Thread.sleep(1000);
            } catch (InterruptedException e) {
                break;
            }
        }
    }
    
    private void startStatsThread() {
        // 메트릭 업데이트 스레드 (1초마다 - PerformanceMetricsLogger와 동기화)
        Thread metricsThread = new Thread(() -> {
            while (running) {
                try {
                    Thread.sleep(1000); // 1초마다 메트릭 업데이트
                    updateMetrics();
                } catch (InterruptedException e) {
                    break;
                }
            }
        }, "MetricsUpdater");
        metricsThread.setDaemon(true);
        metricsThread.start();

        // 통계 출력 스레드 (10초마다 - 콘솔 출력)
        Thread statsThread = new Thread(() -> {
            while (running) {
                try {
                    Thread.sleep(10000); // 10초마다 콘솔 출력
                    printStatistics();
                } catch (InterruptedException e) {
                    break;
                }
            }
        }, "StatsReporter");
        statsThread.setDaemon(true);
        statsThread.start();
    }

    /**
     * 메트릭만 업데이트 (콘솔 출력 없음)
     */
    private void updateMetrics() {
        GameWorld world = GameWorld.getInstance();
        ThreadPoolManager threadPool = world.getThreadPoolManager();

        // 메트릭 로거 업데이트
        Runtime runtime = Runtime.getRuntime();
        long usedMemory = (runtime.totalMemory() - runtime.freeMemory()) / (1024 * 1024);
        long maxMemory = runtime.maxMemory() / (1024 * 1024);

        updateMetricsLogger(world, threadPool, usedMemory, maxMemory);
    }
    
    private void printStatistics() {
        if (LogConfig.LOG_STATS) {
            GameWorld world = GameWorld.getInstance();
            ThreadPoolManager threadPool = world.getThreadPoolManager();

            System.out.println("\n========== SERVER STATISTICS ==========");

            // 네트워크 통계
            System.out.println("--- Network ---");
            System.out.println("Active connections: " + networkManager.getActiveConnectionCount());
            System.out.println("Total connections served: " + networkManager.getTotalConnectionsServed());

            // 게임 오브젝트 통계
            System.out.println("\n--- Game Objects ---");
            System.out.println("Active objects: " + world.getActiveObjectCount());
            System.out.println("Total created: " + world.getTotalCreated());
            System.out.println("Total destroyed: " + world.getTotalDestroyed());

            // 스레드 풀 통계
            System.out.println("\n--- Thread Pool ---");
            System.out.println("Pool size: " + threadPool.getCurrentPoolSize() + "/" + threadPool.getCorePoolSize());
            System.out.println("Active threads: " + threadPool.getActiveThreadCount());
            System.out.println("Queue size: " + threadPool.getQueueSize());
            System.out.println("Tasks completed: " + threadPool.getTotalTasksCompleted());
            System.out.println("Tasks failed: " + threadPool.getTotalTasksFailed());

            // 메모리 사용량
            Runtime runtime = Runtime.getRuntime();
            long usedMemory = (runtime.totalMemory() - runtime.freeMemory()) / (1024 * 1024);
            long maxMemory = runtime.maxMemory() / (1024 * 1024);
            System.out.println("\n--- Memory ---");
            System.out.println("Used: " + usedMemory + " MB / Max: " + maxMemory + " MB");

            System.out.println("======================================\n");
        }
    }

    private void updateMetricsLogger(GameWorld world, ThreadPoolManager threadPool,
                                      long usedMemory, long maxMemory) {
        // 서버 메트릭 업데이트
        double serverLoad = world.getCurrentLoadScore();
        int activePlayers = networkManager.getActiveConnectionCount();
        int activeObjects = world.getActiveObjectCount();

        // 디버그 로그 (첫 60초간 매 초마다)
        long elapsed = System.currentTimeMillis() - startTime;
        if (LogConfig.DEBUG_METRICS && elapsed < 60000) {
            System.out.println("\n==========================================");
            System.out.println("[DEBUG METRICS @ " + (elapsed/1000) + "s]");
            System.out.println("  serverLoad     = " + String.format("%.3f", serverLoad));
            System.out.println("  queueSize      = " + threadPool.getQueueSize());
            System.out.println("  activeThreads  = " + threadPool.getActiveThreadCount());
            System.out.println("  activePlayers  = " + activePlayers);
            System.out.println("  activeObjects  = " + activeObjects);
            System.out.println("  completedTasks = " + threadPool.getTotalTasksCompleted());
            System.out.println("==========================================\n");
        }

        int queueSizeForCSV = (int) threadPool.getQueueSize();
        int activeThreadsForCSV = threadPool.getActiveThreadCount();

        // CSV 기록 직전 값 확인 (첫 60초간)
        if (LogConfig.DEBUG_METRICS && elapsed < 60000 && (queueSizeForCSV > 0 || activeThreadsForCSV > 0 || activePlayers > 0)) {
            System.out.println(">>> ABOUT TO WRITE TO CSV: serverLoad=" + String.format("%.3f", serverLoad) +
                             ", queueSize=" + queueSizeForCSV +
                             ", activeThreads=" + activeThreadsForCSV +
                             ", activePlayers=" + activePlayers);
        }

        metricsLogger.updateServerMetrics(
            serverLoad,
            queueSizeForCSV,
            activeThreadsForCSV,
            threadPool.getCorePoolSize(),
            activePlayers,
            activeObjects
        );

        // 메시지 전송/차단 통계 업데이트 (초당 증가량 계산)
        long currentTotalTransmitted = 0;
        long currentTotalBlocked = 0;

        for (MessageType type : MessageType.values()) {
            currentTotalTransmitted += world.getMessageThrottler().getTransmitCount(type);
            currentTotalBlocked += world.getMessageThrottler().getBlockCount(type);
        }

        // 이전 측정 이후 증가량 계산
        long transmittedDelta = currentTotalTransmitted - previousTotalTransmitted;
        long blockedDelta = currentTotalBlocked - previousTotalBlocked;

        metricsLogger.updateMessageStats(transmittedDelta, blockedDelta);

        // 현재값을 이전값으로 저장
        previousTotalTransmitted = currentTotalTransmitted;
        previousTotalBlocked = currentTotalBlocked;

        // 평균 메시지 간격 업데이트
        double avgInterval = world.getMessageThrottler().getAverageMessageInterval();
        metricsLogger.updateAverageMessageInterval(avgInterval);
    }

    /**
     * 클라이언트 연결 모니터링
     * 30초 후에도 연결이 없으면 경고 메시지 출력
     */
    private void startConnectionMonitoring() {
        Thread monitorThread = new Thread(() -> {
            try {
                Thread.sleep(30000); // 30초 대기

                if (running && networkManager.getActiveConnectionCount() == 0) {
                    if (LogConfig.LOG_WARNINGS) {
                        System.err.println("\n" + "=".repeat(60));
                        System.err.println("⚠️  WARNING: No clients connected after 30 seconds!");
                        System.err.println("=".repeat(60));
                        System.err.println("\nPlease start the load test client:");
                        System.err.println("  java test.EnhancedLoadTestClient \\");
                        System.err.println("    100 localhost " + port + " BURST \\");
                        System.err.println("    ./logs/client_" + learningMode.toString().toLowerCase() + ".csv \\");
                        System.err.println("    300");
                        System.err.println("\nOr see EXPERIMENT_GUIDE.md for detailed instructions.");
                        System.err.println("=".repeat(60) + "\n");
                    }
                }
            } catch (InterruptedException e) {
                // Thread interrupted, ignore
            }
        }, "ConnectionMonitor");
        monitorThread.setDaemon(true);
        monitorThread.start();
    }

    public void stop() {
        if (LogConfig.LOG_SERVER_SHUTDOWN) {
            System.out.println("\nStopping server...");
        }
        running = false;

        // 성능 메트릭 로거 종료 (요약 출력)
        metricsLogger.shutdown();

        // 네트워크 종료
        networkManager.shutdown();

        // 게임 월드 종료
        GameWorld.getInstance().shutdown();

        if (LogConfig.LOG_SERVER_SHUTDOWN) {
            System.out.println("Server stopped.");
        }
    }
    
    public static void main(String[] args) {
        int port = 8080;
        int threadPoolSize = 48;
        LearningMode learningMode = LearningMode.ON; // 기본값: 학습 활성화
        String logDirectory = "./logs";
        int durationSeconds = 0; // 0 = 무한 실행

        // LogConfig 초기화 (기본값: 조용한 모드)
        LogConfig.setSilentMode();

        // 명령줄 인자 파싱
        if (args.length >= 1) {
            threadPoolSize = Integer.parseInt(args[0]);
        }
        if (args.length >= 2) {
            port = Integer.parseInt(args[1]);
        }
        if (args.length >= 3) {
            learningMode = LearningMode.fromString(args[2]);
        }
        if (args.length >= 4) {
            logDirectory = args[3];
        }
        if (args.length >= 5) {
            durationSeconds = Integer.parseInt(args[4]);
        }
        if (args.length >= 6) {
            // 6번째 인자: 로그 모드 (silent, verbose, 또는 개별 플래그)
            String logMode = args[5].toLowerCase();
            if ("verbose".equals(logMode) || "v".equals(logMode)) {
                LogConfig.setVerboseMode();
            } else if ("silent".equals(logMode) || "s".equals(logMode)) {
                LogConfig.setSilentMode();
            } else {
                // 개별 플래그 파싱 (예: "connection,stats")
                for (String flag : logMode.split(",")) {
                    switch (flag.trim().toLowerCase()) {
                        case "connection": LogConfig.LOG_CONNECTION = true; break;
                        case "cleanup": LogConfig.LOG_CLEANUP = true; break;
                        case "stats": LogConfig.LOG_STATS = true; break;
                        case "throttler": LogConfig.LOG_THROTTLER_STATS = true; break;
                        case "debug_connection": LogConfig.DEBUG_CONNECTION = true; break;
                        case "debug_object": LogConfig.DEBUG_GAME_OBJECT = true; break;
                        case "debug_task": LogConfig.DEBUG_TASK_SCHEDULE = true; break;
                        case "debug_load": LogConfig.DEBUG_LOAD_CALC = true; break;
                        case "debug_metrics": LogConfig.DEBUG_METRICS = true; break;
                    }
                }
            }
        }

        // 시스템 프로퍼티에서도 로드
        LogConfig.loadFromSystemProperties();

        if (LogConfig.LOG_SERVER_START) {
            System.out.println("\n========== Server Configuration ==========");
            System.out.println("Thread Pool Size: " + threadPoolSize);
            System.out.println("Port: " + port);
            System.out.println("Learning Mode: " + learningMode);
            System.out.println("Log Directory: " + logDirectory);
            if (durationSeconds > 0) {
                System.out.println("Duration: " + durationSeconds + " seconds");
            }
            System.out.println("==========================================\n");
            LogConfig.printConfig();
        }

        GameServer server = new GameServer(port, threadPoolSize, learningMode, logDirectory);

        // 지정된 시간 후 자동 종료 스레드
        if (durationSeconds > 0) {
            final int duration = durationSeconds;
            Thread autoShutdownThread = new Thread(() -> {
                try {
                    Thread.sleep(duration * 1000L);
                    if (LogConfig.LOG_SERVER_SHUTDOWN) {
                        System.out.println("\n⏰ Duration elapsed (" + duration + "s). Shutting down...");
                    }
                    server.stop();
                    System.exit(0);
                } catch (InterruptedException e) {
                    // Ignored
                }
            }, "AutoShutdown");
            autoShutdownThread.setDaemon(true);
            autoShutdownThread.start();
        }

        // Shutdown hook
        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            server.stop();
        }));

        try {
            server.start();
        } catch (IOException e) {
            if (LogConfig.LOG_ERRORS) {
                System.err.println("Server error: " + e.getMessage());
                e.printStackTrace();
            }
        }
    }
}