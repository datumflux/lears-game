// LoadTestClient.java
package test;

import java.io.*;
import java.net.Socket;
import java.util.Random;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 논문의 실험을 재현하기 위한 부하 테스트 클라이언트
 * 녹화된 게임 세션을 재생
 */
public class LoadTestClient implements Runnable {
    private final String host;
    private final int port;
    private final int clientId;
    private final Random random;
    
    private Socket socket;
    private DataInputStream input;
    private DataOutputStream output;
    
    private volatile boolean running = true;
    private long totalResponseTime = 0;
    private long messageCount = 0;
    
    private static final AtomicLong globalResponseTime = new AtomicLong(0);
    private static final AtomicLong globalMessageCount = new AtomicLong(0);
    
    public LoadTestClient(String host, int port, int clientId) {
        this.host = host;
        this.port = port;
        this.clientId = clientId;
        this.random = new Random(clientId);
    }
    
    @Override
    public void run() {
        try {
            connect();
            simulateGameplay();
        } catch (Exception e) {
            System.err.println("Client " + clientId + " error: " + e.getMessage());
        } finally {
            disconnect();
        }
    }
    
    private void connect() throws IOException {
        socket = new Socket(host, port);
        input = new DataInputStream(socket.getInputStream());
        output = new DataOutputStream(socket.getOutputStream());
        
        // 수신 스레드 시작
        Thread receiveThread = new Thread(this::receiveLoop);
        receiveThread.setDaemon(true);
        receiveThread.start();
    }
    
    private void simulateGameplay() throws IOException, InterruptedException {
        long startTime = System.currentTimeMillis();
        long duration = 60000; // 1분간 실행
        
        while (running && System.currentTimeMillis() - startTime < duration) {
            sendRandomInput();
            Thread.sleep(100); // 10 Hz
        }
    }
    
    private void sendRandomInput() throws IOException {
        long sendTime = System.nanoTime();
        
        byte flags = 0;
        if (random.nextDouble() < 0.3) flags |= 0x01; // up
        if (random.nextDouble() < 0.3) flags |= 0x02; // down
        if (random.nextDouble() < 0.3) flags |= 0x04; // left
        if (random.nextDouble() < 0.3) flags |= 0x08; // right
        if (random.nextDouble() < 0.1) flags |= 0x10; // fire
        if (random.nextDouble() < 0.05) flags |= 0x20; // cone
        
        double dirX = random.nextDouble() * 2 - 1;
        double dirY = random.nextDouble() * 2 - 1;
        double length = Math.sqrt(dirX * dirX + dirY * dirY);
        if (length > 0) {
            dirX /= length;
            dirY /= length;
        }
        
        output.writeByte(flags);
        output.writeDouble(dirX);
        output.writeDouble(dirY);
        output.flush();
        
        // 응답 시간 측정을 위해 전송 시간 기록
        synchronized (this) {
            this.notifyAll();
        }
    }
    
    private void receiveLoop() {
        try {
            while (running && !socket.isClosed()) {
                long receiveTime = System.nanoTime();
                
                // 상태 수신
                byte type = input.readByte();
                double x = input.readDouble();
                double y = input.readDouble();
                double dirX = input.readDouble();
                double dirY = input.readDouble();
                int health = input.readInt();
                int score = input.readInt();
                int deaths = input.readInt();
                
                // 응답 시간 계산 (간단한 근사)
                // 실제로는 메시지에 타임스탬프를 포함해야 함
                long latency = System.currentTimeMillis(); // placeholder
                
                messageCount++;
                globalMessageCount.incrementAndGet();
            }
        } catch (IOException e) {
            running = false;
        }
    }
    
    private void disconnect() {
        running = false;
        try {
            if (socket != null) socket.close();
        } catch (IOException e) {
            // Ignore
        }
    }
    
    public static void main(String[] args) throws InterruptedException {
        String host = "localhost";
        int port = 8080;
        int numClients = 40; // 초기 클라이언트 수
        
        if (args.length >= 1) numClients = Integer.parseInt(args[0]);
        if (args.length >= 2) host = args[1];
        if (args.length >= 3) port = Integer.parseInt(args[2]);
        
        System.out.println("Starting load test with " + numClients + " clients");
        System.out.println("Target: " + host + ":" + port);
        
        // 클라이언트 생성
        Thread[] clients = new Thread[numClients];
        for (int i = 0; i < numClients; i++) {
            LoadTestClient client = new LoadTestClient(host, port, i);
            clients[i] = new Thread(client);
            clients[i].start();
            
            // 점진적 연결 (논문의 실험 설정)
            Thread.sleep(100);
        }
        
        // 통계 출력 스레드
        Thread statsThread = new Thread(() -> {
            while (true) {
                try {
                    Thread.sleep(5000);
                    long messages = globalMessageCount.get();
                    System.out.println("Total messages received: " + messages);
                } catch (InterruptedException e) {
                    break;
                }
            }
        });
        statsThread.setDaemon(true);
        statsThread.start();
        
        // 모든 클라이언트 대기
        for (Thread client : clients) {
            client.join();
        }
        
        System.out.println("Load test completed");
    }
}