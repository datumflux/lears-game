// NetworkManager.java
package network;

import gameobject.PlayerCharacter;
import server.GameWorld;
import util.Vector2D;
import util.LogConfig;

import java.io.IOException;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.UUID;

/**
 * 클라이언트 연결 관리 및 플레이어 생성
 */
public class NetworkManager {
    private final int port;
    private ServerSocket serverSocket;
    private volatile boolean running;
    
    // 연결 관리
    private final ConcurrentHashMap<UUID, ClientConnection> activeConnections;
    private final AtomicInteger connectionCounter;
    
    // 설정
    private static final int MAX_CONNECTIONS = 1000;
    private static final int ACCEPT_TIMEOUT_MS = 1000;
    
    // 스폰 영역
    private static final double SPAWN_AREA_WIDTH = 800;
    private static final double SPAWN_AREA_HEIGHT = 600;
    
    public NetworkManager(int port) {
        this.port = port;
        this.activeConnections = new ConcurrentHashMap<>();
        this.connectionCounter = new AtomicInteger(0);
        this.running = false;
    }
    
    /**
     * 네트워크 매니저 시작
     */
    public void start() throws IOException {
        serverSocket = new ServerSocket(port);
        serverSocket.setSoTimeout(ACCEPT_TIMEOUT_MS);
        running = true;
        
        System.out.println("NetworkManager started on port " + port);
        System.out.println("Max connections: " + MAX_CONNECTIONS);
        
        // 연결 수락 스레드 시작
        Thread acceptThread = new Thread(this::acceptLoop, "ConnectionAcceptor");
        acceptThread.start();
        
        // 연결 모니터링 스레드 시작
        Thread monitorThread = new Thread(this::monitorConnections, "ConnectionMonitor");
        monitorThread.setDaemon(true);
        monitorThread.start();
    }
    
    /**
     * 클라이언트 연결 수락 루프
     */
    private void acceptLoop() {
        while (running) {
            try {
                Socket clientSocket = serverSocket.accept();
                handleNewConnection(clientSocket);
                
            } catch (SocketTimeoutException e) {
                // 타임아웃은 정상 (running 체크용)
                continue;
                
            } catch (IOException e) {
                if (running) {
                    System.err.println("Error accepting connection: " + e.getMessage());
                }
            }
        }
    }
    
    /**
     * 새 클라이언트 연결 처리
     */
    private void handleNewConnection(Socket socket) {
        if (LogConfig.DEBUG_CONNECTION) {
            System.out.println("[DEBUG] New connection attempt from " + socket.getRemoteSocketAddress());
        }

        // 최대 연결 수 체크
        if (activeConnections.size() >= MAX_CONNECTIONS) {
            if (LogConfig.LOG_WARNINGS) {
                System.out.println("Connection rejected: max connections reached");
            }
            try {
                socket.close();
            } catch (IOException e) {
                // Ignore
            }
            return;
        }

        try {
            // 소켓 옵션 설정
            socket.setTcpNoDelay(true); // Nagle 알고리즘 비활성화 (지연 감소)
            socket.setKeepAlive(true);
            socket.setSoTimeout(5000); // 읽기 타임아웃

            if (LogConfig.DEBUG_CONNECTION) {
                System.out.println("[DEBUG] Socket configured");
            }

            // 클라이언트 연결 생성
            ClientConnection connection = new ClientConnection(socket);

            if (LogConfig.DEBUG_CONNECTION) {
                System.out.println("[DEBUG] ClientConnection created");
            }

            // 랜덤 스폰 위치
            Vector2D spawnPos = generateSpawnPosition();

            if (LogConfig.DEBUG_CONNECTION) {
                System.out.println("[DEBUG] Spawn position: (" + (int)spawnPos.x + ", " + (int)spawnPos.y + ")");
            }

            // 플레이어 캐릭터 생성
            PlayerCharacter player = new PlayerCharacter(spawnPos, connection);

            if (LogConfig.DEBUG_CONNECTION) {
                System.out.println("[DEBUG] PlayerCharacter created with ID: " + player.getId());
            }

            // 게임 월드에 추가
            GameWorld.getInstance().addGameObject(player);

            if (LogConfig.DEBUG_CONNECTION) {
                System.out.println("[DEBUG] Player added to GameWorld. Active objects: " +
                                 GameWorld.getInstance().getActiveObjectCount());
            }

            // 연결 추적
            activeConnections.put(player.getId(), connection);

            if (LogConfig.DEBUG_CONNECTION) {
                System.out.println("[DEBUG] Connection tracked. Active connections: " + activeConnections.size());
            }

            // 첫 업데이트 스케줄
            GameWorld.getInstance().scheduleTask(player, 0);

            if (LogConfig.DEBUG_CONNECTION) {
                System.out.println("[DEBUG] Initial update task scheduled");
            }

            int count = connectionCounter.incrementAndGet();

            if (LogConfig.LOG_CONNECTION) {
                System.out.println("✓ Player connected from " + connection.getRemoteAddress() +
                                 " (Active: " + activeConnections.size() +
                                 ", Total: " + count + ")");
            }

            // 환영 메시지 전송
            connection.sendTextMessage("Welcome to LEARS Game Server!");

        } catch (IOException e) {
            if (LogConfig.LOG_ERRORS) {
                System.err.println("[ERROR] Failed to create player: " + e.getMessage());
                e.printStackTrace();
            }
            try {
                socket.close();
            } catch (IOException ex) {
                // Ignore
            }
        }
    }
    
    /**
     * 스폰 위치 생성 (랜덤)
     */
    private Vector2D generateSpawnPosition() {
        double x = Math.random() * SPAWN_AREA_WIDTH;
        double y = Math.random() * SPAWN_AREA_HEIGHT;
        return new Vector2D(x, y);
    }
    
    /**
     * 연결 상태 모니터링
     */
    private void monitorConnections() {
        while (running) {
            try {
                Thread.sleep(5000); // 5초마다
                
                // 끊어진 연결 제거
                int removedCount = 0;
                for (var entry : activeConnections.entrySet()) {
                    ClientConnection conn = entry.getValue();
                    if (!conn.isConnected()) {
                        activeConnections.remove(entry.getKey());
                        removedCount++;
                    }
                }
                
                if (removedCount > 0 && LogConfig.LOG_CLEANUP) {
                    System.out.println("Removed " + removedCount + " disconnected clients");
                }

                // 통계 출력
                if (activeConnections.size() > 0 && LogConfig.LOG_STATS) {
                    System.out.println("Active connections: " + activeConnections.size());

                    // 트래픽 통계
                    long totalInputs = 0;
                    long totalStates = 0;
                    for (ClientConnection conn : activeConnections.values()) {
                        totalInputs += conn.getTotalInputsReceived();
                        totalStates += conn.getTotalStatesSent();
                    }
                    System.out.println("Traffic - Inputs: " + totalInputs +
                                     ", States: " + totalStates);
                }
                
            } catch (InterruptedException e) {
                break;
            }
        }
    }
    
    /**
     * 특정 연결 제거
     */
    public void removeConnection(UUID playerId) {
        ClientConnection conn = activeConnections.remove(playerId);
        if (conn != null) {
            conn.close();
            System.out.println("Connection removed for player: " + playerId);
        }
    }
    
    /**
     * 모든 연결에 브로드캐스트
     */
    public void broadcast(String message) {
        for (ClientConnection conn : activeConnections.values()) {
            conn.sendTextMessage(message);
        }
    }
    
    /**
     * 네트워크 매니저 종료
     */
    public void shutdown() {
        System.out.println("Shutting down NetworkManager...");
        running = false;
        
        // 모든 연결 종료
        for (ClientConnection conn : activeConnections.values()) {
            conn.close();
        }
        activeConnections.clear();
        
        // 서버 소켓 종료
        try {
            if (serverSocket != null && !serverSocket.isClosed()) {
                serverSocket.close();
            }
        } catch (IOException e) {
            System.err.println("Error closing server socket: " + e.getMessage());
        }
        
        System.out.println("NetworkManager shut down. Total connections served: " + 
                         connectionCounter.get());
    }
    
    // Getters
    public int getActiveConnectionCount() {
        return activeConnections.size();
    }
    
    public int getTotalConnectionsServed() {
        return connectionCounter.get();
    }
    
    public boolean isRunning() {
        return running;
    }
}