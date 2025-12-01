// PerformanceMonitor.java
package test;

import server.GameWorld;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.ArrayList;
import java.util.List;

/**
 * 논문 Figure 3, 4의 데이터 수집
 */
public class PerformanceMonitor {
    private final List<Long> responseTimes;
    private final List<Integer> playerCounts;
    private final ScheduledExecutorService scheduler;
    
    private long lastTaskCount = 0;
    
    public PerformanceMonitor() {
        this.responseTimes = new ArrayList<>();
        this.playerCounts = new ArrayList<>();
        this.scheduler = Executors.newSingleThreadScheduledExecutor();
    }
    
    public void start() {
        scheduler.scheduleAtFixedRate(() -> {
            collectMetrics();
        }, 0, 1, TimeUnit.SECONDS);
    }
    
    private void collectMetrics() {
        GameWorld world = GameWorld.getInstance();
        
        long currentTaskCount = world.getCompletedTaskCount();
        long tasksPerSecond = currentTaskCount - lastTaskCount;
        lastTaskCount = currentTaskCount;
        
        // 평균 응답 시간 계산 (근사)
        // 실제로는 각 태스크의 실행 시간을 측정해야 함
        
        System.out.printf("Tasks/sec: %d, Thread pool: %d%n",
            tasksPerSecond, world.getThreadPoolSize());
    }
    
    public void stop() {
        scheduler.shutdown();
    }
    
    public void exportResults(String filename) {
        // CSV로 결과 저장
        try (java.io.PrintWriter writer = new java.io.PrintWriter(filename)) {
            writer.println("players,responseTime");
            for (int i = 0; i < responseTimes.size(); i++) {
                writer.printf("%d,%d%n", playerCounts.get(i), responseTimes.get(i));
            }
        } catch (Exception e) {
            e.printStackTrace();
        }
    }
}