// GameWorld.java 수정
package server;

import gameobject.*;
import util.Vector2D;
import util.LogConfig;
import feedback.AdaptiveMessageThrottler;
import feedback.LearningMode;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

public class GameWorld {
    private static GameWorld instance;

    private final ConcurrentHashMap<UUID, GameObject> allObjects;
    private final ThreadPoolManager threadPoolManager;
    private final AdaptiveMessageThrottler messageThrottler;

    public static final int GRID_SIZE = 50; // public으로 변경
    private final ConcurrentHashMap<String, Set<PlayerCharacter>> spatialGrid;

    private final AtomicInteger totalObjectsCreated;
    private final AtomicInteger totalObjectsDestroyed;
    
    private ScheduledFuture<?> cleanupTask;
    private static final long CLEANUP_INTERVAL_MS = 10000;
    
    private GameWorld(int threadCount, LearningMode learningMode) {
        this.allObjects = new ConcurrentHashMap<>();
        this.spatialGrid = new ConcurrentHashMap<>();
        this.totalObjectsCreated = new AtomicInteger(0);
        this.totalObjectsDestroyed = new AtomicInteger(0);

        this.threadPoolManager = new ThreadPoolManager(threadCount);
        this.messageThrottler = new AdaptiveMessageThrottler(learningMode);

        startPeriodicCleanup();
    }

    public static void initialize(int threadCount) {
        initialize(threadCount, LearningMode.ON); // 기본값: 학습 활성화
    }

    public static void initialize(int threadCount, LearningMode learningMode) {
        instance = new GameWorld(threadCount, learningMode);
    }
    
    public static GameWorld getInstance() {
        return instance;
    }
    
    public void addGameObject(GameObject obj) {
        allObjects.put(obj.getId(), obj);
        totalObjectsCreated.incrementAndGet();

        if (LogConfig.DEBUG_GAME_OBJECT) {
            System.out.println("[DEBUG] GameObject added: " + obj.getClass().getSimpleName() +
                             " (ID: " + obj.getId() + ") - Total objects: " + allObjects.size());
        }

        if (obj instanceof PlayerCharacter) {
            PlayerCharacter player = (PlayerCharacter) obj;
            addPlayerToGrid(player, player.getLastGridX(), player.getLastGridY());
            if (LogConfig.DEBUG_GAME_OBJECT) {
                System.out.println("[DEBUG] Player added to grid at (" +
                                 player.getLastGridX() + ", " + player.getLastGridY() + ")");
            }
        }
    }
    
    public void removeGameObject(UUID id) {
        GameObject obj = allObjects.remove(id);
        
        if (obj != null) {
            totalObjectsDestroyed.incrementAndGet();
            
            if (obj instanceof PlayerCharacter) {
                PlayerCharacter player = (PlayerCharacter) obj;
                removePlayerFromGrid(player, player.getLastGridX(), player.getLastGridY());
                player.disconnect();
            }
            
            obj.messageQueue.clear();
        }
    }
    
    /**
     * 플레이어 그리드 위치 업데이트 (이전 셀에서 제거하고 새 셀에 추가)
     */
    public void updatePlayerGridPosition(
            PlayerCharacter player, 
            int oldGridX, int oldGridY,
            int newGridX, int newGridY) {
        
        // 이전 셀에서 제거
        if (oldGridX >= 0 && oldGridY >= 0) {
            removePlayerFromGrid(player, oldGridX, oldGridY);
        }
        
        // 새 셀에 추가
        addPlayerToGrid(player, newGridX, newGridY);
    }
    
    /**
     * 특정 그리드 셀에 플레이어 추가
     */
    public void addPlayerToGrid(PlayerCharacter player, int gridX, int gridY) {
        String key = gridX + "," + gridY;
        spatialGrid.computeIfAbsent(key, k -> ConcurrentHashMap.newKeySet())
                   .add(player);
    }
    
    /**
     * 특정 그리드 셀에서 플레이어 제거
     */
    public void removePlayerFromGrid(PlayerCharacter player, int gridX, int gridY) {
        String key = gridX + "," + gridY;
        Set<PlayerCharacter> cell = spatialGrid.get(key);
        if (cell != null) {
            cell.remove(player);
        }
    }
    
    private void startPeriodicCleanup() {
        cleanupTask = threadPoolManager.scheduleManagementTaskAtFixedRate(
            this::cleanupDeadObjects,
            CLEANUP_INTERVAL_MS,
            CLEANUP_INTERVAL_MS
        );

        if (LogConfig.LOG_CLEANUP) {
            System.out.println("Periodic cleanup started (interval: " + CLEANUP_INTERVAL_MS + "ms)");
        }
    }
    
    private void cleanupDeadObjects() {
        try {
            int removedCount = 0;
            List<UUID> toRemove = new ArrayList<>();
            
            for (Map.Entry<UUID, GameObject> entry : allObjects.entrySet()) {
                GameObject obj = entry.getValue();
                
                if (!obj.isAlive()) {
                    toRemove.add(entry.getKey());
                    continue;
                }
                
                if (obj instanceof PlayerCharacter) {
                    PlayerCharacter player = (PlayerCharacter) obj;
                    if (!player.isConnected()) {
                        toRemove.add(entry.getKey());
                    }
                }
            }
            
            for (UUID id : toRemove) {
                removeGameObject(id);
                removedCount++;
            }

            if (removedCount > 0) {
                if (LogConfig.LOG_CLEANUP) {
                    System.out.println("Cleanup: removed " + removedCount + " dead objects" +
                                     " (active: " + allObjects.size() + ")");
                }
            }

            cleanupSpatialGrid();
            
        } catch (Exception e) {
            System.err.println("Error during cleanup: " + e.getMessage());
            e.printStackTrace();
        }
    }
    
    private void cleanupSpatialGrid() {
        int removedCells = 0;
        int orphanedPlayers = 0;
        
        Iterator<Map.Entry<String, Set<PlayerCharacter>>> iterator = 
            spatialGrid.entrySet().iterator();
        
        while (iterator.hasNext()) {
            Map.Entry<String, Set<PlayerCharacter>> entry = iterator.next();
            Set<PlayerCharacter> cell = entry.getValue();
            
            // 죽은 플레이어 제거
            int before = cell.size();
            cell.removeIf(player -> !player.isAlive() || !player.isConnected());
            orphanedPlayers += (before - cell.size());
            
            // 빈 셀 제거
            if (cell.isEmpty()) {
                iterator.remove();
                removedCells++;
            }
        }
        
        if (removedCells > 0 || orphanedPlayers > 0) {
            if (LogConfig.LOG_CLEANUP) {
                System.out.println("Spatial grid cleanup: removed " + removedCells +
                                 " empty cells, " + orphanedPlayers + " orphaned players");
            }
        }
    }
    
    public GameObject findObject(UUID id) {
        return allObjects.get(id);
    }
    
    public void scheduleTask(Runnable task, long delayMs) {
        threadPoolManager.schedule(task, delayMs);
        if (LogConfig.DEBUG_TASK_SCHEDULE) {
            System.out.println("[DEBUG] Task scheduled with delay " + delayMs + "ms. Queue size: " +
                             threadPoolManager.getQueueSize());
        }
    }
    
    public void executeTask(Runnable task) {
        threadPoolManager.execute(task);
    }
    
    public List<PlayerCharacter> queryNearbyPlayers(Vector2D pos, double radius) {
        List<PlayerCharacter> results = new ArrayList<>();
        
        int minGridX = (int)((pos.x - radius) / GRID_SIZE);
        int maxGridX = (int)((pos.x + radius) / GRID_SIZE);
        int minGridY = (int)((pos.y - radius) / GRID_SIZE);
        int maxGridY = (int)((pos.y + radius) / GRID_SIZE);
        
        for (int gx = minGridX; gx <= maxGridX; gx++) {
            for (int gy = minGridY; gy <= maxGridY; gy++) {
                String key = gx + "," + gy;
                Set<PlayerCharacter> cell = spatialGrid.get(key);
                
                if (cell != null) {
                    for (PlayerCharacter player : cell) {
                        if (player.isAlive() && player.isConnected()) {
                            double distance = pos.distanceTo(player.getPosition());
                            if (distance <= radius) {
                                results.add(player);
                            }
                        }
                    }
                }
            }
        }
        
        return results;
    }
    
    public List<PlayerCharacter> queryPlayersInCone(
            Vector2D pos, Vector2D dir, double angle, double range) {
        
        List<PlayerCharacter> nearby = queryNearbyPlayers(pos, range);
        List<PlayerCharacter> results = new ArrayList<>();
        
        for (PlayerCharacter player : nearby) {
            Vector2D toPlayer = new Vector2D(
                player.getPosition().x - pos.x,
                player.getPosition().y - pos.y
            );
            
            double distance = toPlayer.magnitude();
            if (distance > range) continue;
            
            Vector2D normalized = toPlayer.normalize();
            double dotProduct = dir.x * normalized.x + dir.y * normalized.y;
            double angleToPlayer = Math.acos(Math.max(-1, Math.min(1, dotProduct)));
            
            if (angleToPlayer <= angle / 2) {
                results.add(player);
            }
        }
        
        return results;
    }
    
    public void shutdown() {
        if (LogConfig.LOG_CLEANUP) {
            System.out.println("Shutting down GameWorld...");
        }

        if (cleanupTask != null && !cleanupTask.isCancelled()) {
            cleanupTask.cancel(false);
            if (LogConfig.LOG_CLEANUP) {
                System.out.println("Cleanup task cancelled");
            }
        }

        if (LogConfig.LOG_CLEANUP) {
            System.out.println("Removing all game objects...");
        }
        for (UUID id : new ArrayList<>(allObjects.keySet())) {
            removeGameObject(id);
        }

        threadPoolManager.shutdown();

        if (LogConfig.LOG_CLEANUP) {
            System.out.println("GameWorld shutdown complete");
            System.out.println("Final stats: created=" + totalObjectsCreated.get() +
                             ", destroyed=" + totalObjectsDestroyed.get());
        }
    }
    
    public int getThreadPoolSize() {
        return threadPoolManager.getCorePoolSize();
    }
    
    public long getCompletedTaskCount() {
        return threadPoolManager.getTotalTasksCompleted();
    }
    
    public int getActiveObjectCount() {
        return allObjects.size();
    }
    
    public int getTotalCreated() {
        return totalObjectsCreated.get();
    }
    
    public int getTotalDestroyed() {
        return totalObjectsDestroyed.get();
    }
    
    public ThreadPoolManager getThreadPoolManager() {
        return threadPoolManager;
    }
    
    public void forceCleanup() {
        if (LogConfig.LOG_CLEANUP) {
            System.out.println("Forcing cleanup...");
        }
        cleanupDeadObjects();
    }
    
    /**
     * 디버그: Spatial grid 상태 출력
     */
    public void printSpatialGridStats() {
        int totalCells = spatialGrid.size();
        int totalPlayers = 0;
        int maxPlayersInCell = 0;

        for (Set<PlayerCharacter> cell : spatialGrid.values()) {
            int cellSize = cell.size();
            totalPlayers += cellSize;
            maxPlayersInCell = Math.max(maxPlayersInCell, cellSize);
        }

        if (LogConfig.DEBUG_GAME_OBJECT) {
            System.out.println("Spatial Grid Stats:");
            System.out.println("  Total cells: " + totalCells);
            System.out.println("  Total players in grid: " + totalPlayers);
            System.out.println("  Max players in a cell: " + maxPlayersInCell);
            System.out.println("  Average players per cell: " +
                             (totalCells > 0 ? (double)totalPlayers / totalCells : 0));
        }
    }

    /**
     * 메시지 스로틀러 조회 (PlayerCharacter에서 사용)
     */
    public AdaptiveMessageThrottler getMessageThrottler() {
        return messageThrottler;
    }

    /**
     * 현재 서버 부하 점수 계산
     */
    public double getCurrentLoadScore() {
        Runtime runtime = Runtime.getRuntime();
        long usedMemoryMB = (runtime.totalMemory() - runtime.freeMemory()) / (1024 * 1024);
        long maxMemoryMB = runtime.maxMemory() / (1024 * 1024);

        int queueSize = (int) threadPoolManager.getQueueSize();
        int activeThreads = threadPoolManager.getActiveThreadCount();
        int corePoolSize = threadPoolManager.getCorePoolSize();

        // 디버그 로그 (처음 60초간)
        if (LogConfig.DEBUG_LOAD_CALC) {
            if (System.currentTimeMillis() - instance.getStartTime() < 60000) {
                System.out.println("[DEBUG LOAD] queueSize=" + queueSize +
                                 ", activeThreads=" + activeThreads +
                                 ", corePoolSize=" + corePoolSize +
                                 ", memory=" + usedMemoryMB + "/" + maxMemoryMB + "MB");
            }
        }

        return messageThrottler.computeLoadScore(
            queueSize,
            activeThreads,
            corePoolSize,
            usedMemoryMB,
            maxMemoryMB
        );
    }

    private static long startTimeForDebug = System.currentTimeMillis();

    private long getStartTime() {
        return startTimeForDebug;
    }
}