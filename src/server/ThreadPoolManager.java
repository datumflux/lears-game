// ThreadPoolManager.java
package server;

import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicLong;

/**
 * LEARS의 핵심 컴포넌트: 스레드 풀 관리
 * 모든 게임 오브젝트 업데이트를 병렬로 실행
 */
public class ThreadPoolManager {
    private final ScheduledThreadPoolExecutor mainPool;
    private final ScheduledExecutorService delayedPool;
    
    // 통계
    private final AtomicLong totalTasksSubmitted;
    private final AtomicLong totalTasksCompleted;
    private final AtomicLong totalTasksFailed;
    
    // 설정
    private final int corePoolSize;
    private final int maxPoolSize;
    
    public ThreadPoolManager(int threadCount) {
        this.corePoolSize = threadCount;
        this.maxPoolSize = threadCount * 2; // 피크 시간 대비
        
        // 메인 스레드 풀 (게임 로직 실행)
        this.mainPool = new ScheduledThreadPoolExecutor(
            corePoolSize,
            new ThreadFactory() {
                private int counter = 0;
                @Override
                public Thread newThread(Runnable r) {
                    Thread t = new Thread(r, "GameWorker-" + counter++);
                    t.setDaemon(false);
                    return t;
                }
            },
            new ThreadPoolExecutor.CallerRunsPolicy() // 큐가 가득 차면 호출자 스레드에서 실행
        );
        
        // 스레드 풀 설정
        mainPool.setMaximumPoolSize(maxPoolSize);
        mainPool.setKeepAliveTime(60, TimeUnit.SECONDS);
        mainPool.allowCoreThreadTimeOut(false);
        
        // 큐 크기 제한 (메모리 보호)
        // ScheduledThreadPoolExecutor는 unbounded queue를 사용하므로
        // RejectedExecutionHandler로 제어
        
        // 지연 실행용 별도 풀 (타이머, 정리 작업 등)
        this.delayedPool = Executors.newScheduledThreadPool(2, new ThreadFactory() {
            private int counter = 0;
            @Override
            public Thread newThread(Runnable r) {
                Thread t = new Thread(r, "DelayedTask-" + counter++);
                t.setDaemon(true);
                return t;
            }
        });
        
        // 통계
        this.totalTasksSubmitted = new AtomicLong(0);
        this.totalTasksCompleted = new AtomicLong(0);
        this.totalTasksFailed = new AtomicLong(0);
        
        // 통계 모니터링 시작
        startMonitoring();
    }
    
    /**
     * 즉시 실행
     */
    public void execute(Runnable task) {
        totalTasksSubmitted.incrementAndGet();
        
        mainPool.execute(wrapTask(task));
    }
    
    /**
     * 지연 실행 (게임 틱 스케줄링)
     */
    public ScheduledFuture<?> schedule(Runnable task, long delayMs) {
        totalTasksSubmitted.incrementAndGet();
        
        return mainPool.schedule(
            wrapTask(task),
            delayMs,
            TimeUnit.MILLISECONDS
        );
    }
    
    /**
     * 반복 실행 (고정 간격)
     */
    public ScheduledFuture<?> scheduleAtFixedRate(Runnable task, long initialDelayMs, long periodMs) {
        totalTasksSubmitted.incrementAndGet();
        
        return mainPool.scheduleAtFixedRate(
            wrapTask(task),
            initialDelayMs,
            periodMs,
            TimeUnit.MILLISECONDS
        );
    }
    
    /**
     * 관리 작업용 지연 실행 (별도 풀)
     */
    public ScheduledFuture<?> scheduleManagementTask(Runnable task, long delayMs) {
        return delayedPool.schedule(task, delayMs, TimeUnit.MILLISECONDS);
    }
    
    /**
     * 관리 작업용 반복 실행 (별도 풀)
     */
    public ScheduledFuture<?> scheduleManagementTaskAtFixedRate(
            Runnable task, long initialDelayMs, long periodMs) {
        
        return delayedPool.scheduleAtFixedRate(
            wrapManagementTask(task),
            initialDelayMs,
            periodMs,
            TimeUnit.MILLISECONDS
        );
    }
    
    /**
     * 관리 작업용 래퍼 (에러 처리 강화)
     */
    private Runnable wrapManagementTask(Runnable task) {
        return () -> {
            try {
                task.run();
            } catch (Exception e) {
                // 관리 작업은 실패해도 계속 실행되어야 함
                System.err.println("Management task failed (will retry): " + e.getMessage());
                e.printStackTrace();
            }
        };
    }
        
    /**
     * 태스크를 래핑하여 통계 수집 및 에러 처리
     */
    private Runnable wrapTask(Runnable task) {
        return () -> {
            try {
                task.run();
                totalTasksCompleted.incrementAndGet();
            } catch (Exception e) {
                totalTasksFailed.incrementAndGet();
                System.err.println("Task execution failed: " + e.getMessage());
                e.printStackTrace();
            }
        };
    }
    
    /**
     * 주기적 통계 모니터링
     */
    private void startMonitoring() {
        delayedPool.scheduleAtFixedRate(() -> {
            try {
                logStatistics();
            } catch (Exception e) {
                System.err.println("Monitoring error: " + e.getMessage());
            }
        }, 10, 10, TimeUnit.SECONDS);
    }
    
    private void logStatistics() {
        long submitted = totalTasksSubmitted.get();
        long completed = totalTasksCompleted.get();
        long failed = totalTasksFailed.get();
        long pending = submitted - completed - failed;
        
        System.out.println("=== Thread Pool Stats ===");
        System.out.println("Pool size: " + mainPool.getPoolSize() + "/" + mainPool.getCorePoolSize());
        System.out.println("Active threads: " + mainPool.getActiveCount());
        System.out.println("Queue size: " + mainPool.getQueue().size());
        System.out.println("Tasks - Submitted: " + submitted + 
                         ", Completed: " + completed + 
                         ", Failed: " + failed +
                         ", Pending: " + pending);
        
        // 완료율
        if (submitted > 0) {
            double completionRate = (completed * 100.0) / submitted;
            System.out.println("Completion rate: " + String.format("%.2f", completionRate) + "%");
        }
        
        System.out.println();
    }
    
    /**
     * 우아한 종료
     */
    public void shutdown() {
        System.out.println("Shutting down thread pools...");
        
        // 새 작업 거부
        mainPool.shutdown();
        delayedPool.shutdown();
        
        try {
            // 실행 중인 작업 완료 대기 (최대 10초)
            if (!mainPool.awaitTermination(10, TimeUnit.SECONDS)) {
                System.out.println("Forcing shutdown...");
                mainPool.shutdownNow();
                
                // 강제 종료 후에도 대기 (최대 5초)
                if (!mainPool.awaitTermination(5, TimeUnit.SECONDS)) {
                    System.err.println("Thread pool did not terminate");
                }
            }
            
            delayedPool.shutdownNow();
            
        } catch (InterruptedException e) {
            mainPool.shutdownNow();
            delayedPool.shutdownNow();
            Thread.currentThread().interrupt();
        }
        
        System.out.println("Thread pools shut down. Final stats:");
        logStatistics();
    }
    
    // Getters for monitoring
    public int getCorePoolSize() { return corePoolSize; }
    public int getCurrentPoolSize() { return mainPool.getPoolSize(); }
    public int getActiveThreadCount() { return mainPool.getActiveCount(); }
    public long getQueueSize() { return mainPool.getQueue().size(); }
    public long getTotalTasksSubmitted() { return totalTasksSubmitted.get(); }
    public long getTotalTasksCompleted() { return totalTasksCompleted.get(); }
    public long getTotalTasksFailed() { return totalTasksFailed.get(); }
    
    /**
     * 동적 스레드 풀 크기 조정
     */
    public void adjustPoolSize(int newSize) {
        if (newSize > 0 && newSize <= maxPoolSize) {
            mainPool.setCorePoolSize(newSize);
            System.out.println("Thread pool size adjusted to: " + newSize);
        }
    }
}