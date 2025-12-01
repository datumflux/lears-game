// EnhancedLoadTestClient.java
package test;

import java.io.*;
import java.net.Socket;
import java.util.*;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.ConcurrentLinkedQueue;

/**
 * 메시지 학습 효과를 검증하기 위한 개선된 부하 테스트 클라이언트
 *
 * 주요 기능:
 * - 다양한 부하 패턴 시나리오 지원
 * - 메시지 수신/누락 통계 수집
 * - 응답 지연 측정
 * - CSV 로그 출력
 */
public class EnhancedLoadTestClient implements Runnable {
    private final String host;
    private final int port;
    private final int clientId;
    private final Random random;
    private final LoadPattern pattern;
    private final long durationMs;

    private Socket socket;
    private DataInputStream input;
    private DataOutputStream output;

    private volatile boolean running = true;

    // 통계
    private long inputsSent = 0;
    private long messagesReceived = 0;
    private long ownStateReceived = 0;
    private long nearbyPlayersReceived = 0;
    private final Queue<Long> latencies = new ConcurrentLinkedQueue<>();

    // 상세 메시지 타입별 통계
    private long movementInputsSent = 0;
    private long fireInputsSent = 0;
    private long coneInputsSent = 0;
    private int lastNearbyPlayerCount = 0;  // 마지막 NEARBY_PLAYERS 메시지의 플레이어 수

    // 전역 통계
    private static final AtomicLong globalInputsSent = new AtomicLong(0);
    private static final AtomicLong globalMessagesReceived = new AtomicLong(0);
    private static final AtomicLong globalOwnStateReceived = new AtomicLong(0);
    private static final AtomicLong globalNearbyPlayersReceived = new AtomicLong(0);

    // 전역 상세 통계
    private static final AtomicLong globalMovementInputsSent = new AtomicLong(0);
    private static final AtomicLong globalFireInputsSent = new AtomicLong(0);
    private static final AtomicLong globalConeInputsSent = new AtomicLong(0);
    private static final AtomicLong globalTotalNearbyPlayers = new AtomicLong(0);  // 모든 클라이언트가 본 플레이어 수 합계
    private static final AtomicLong globalNearbyPlayerSamples = new AtomicLong(0);  // NEARBY_PLAYERS 메시지 샘플 수

    // 부하 패턴
    public enum LoadPattern {
        CONSTANT,    // 일정한 부하
        RAMP_UP,     // 점진적 증가
        BURST,       // 급격한 부하 증가
        SPIKE        // 주기적 급증
    }

    public EnhancedLoadTestClient(String host, int port, int clientId, LoadPattern pattern, long durationMs) {
        this.host = host;
        this.port = port;
        this.clientId = clientId;
        this.random = new Random(clientId);
        this.pattern = pattern;
        this.durationMs = durationMs;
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
        socket.setTcpNoDelay(true);
        input = new DataInputStream(new BufferedInputStream(socket.getInputStream()));
        output = new DataOutputStream(new BufferedOutputStream(socket.getOutputStream()));

        // 수신 스레드 시작
        Thread receiveThread = new Thread(this::receiveLoop, "Client-" + clientId + "-Receiver");
        receiveThread.setDaemon(true);
        receiveThread.start();
    }

    private void simulateGameplay() throws IOException, InterruptedException {
        long startTime = System.currentTimeMillis();

        while (running && System.currentTimeMillis() - startTime < durationMs) {
            long elapsed = System.currentTimeMillis() - startTime;

            // 부하 패턴에 따른 전송 빈도 조정
            long sleepTime = calculateSleepTime(elapsed, durationMs);

            sendRandomInput();
            Thread.sleep(sleepTime);
        }
    }

    /**
     * 부하 패턴에 따른 전송 간격 계산
     */
    private long calculateSleepTime(long elapsed, long duration) {
        switch (pattern) {
            case CONSTANT:
                return 100; // 10 Hz 고정

            case RAMP_UP:
                // 점진적으로 빠르게 (100ms → 50ms)
                double progress = (double) elapsed / duration;
                return (long) (100 - (50 * progress));

            case BURST:
                // 30초 후 급격히 빠르게
                if (elapsed > 30000 && elapsed < 60000) {
                    // 15초마다 5초간 급증
                    long cycle = elapsed % 15000;
                    if (cycle < 5000) {
                        return 16; // 60 Hz
                    }
                    return 50; // 20 Hz
                }
                return 100; // 10 Hz

            case SPIKE:
                // 15초마다 5초간 급증
                long cycle = elapsed % 15000;
                if (cycle < 5000) {
                    return 30; // 33 Hz
                }
                return 100; // 10 Hz

            default:
                return 100;
        }
    }

    private void sendRandomInput() throws IOException {
        long sendTime = System.currentTimeMillis();

        byte flags = 0;
        boolean hasMovement = false;
        boolean hasFire = false;
        boolean hasCone = false;

        // 이동 (30% 확률)
        if (random.nextDouble() < 0.3) { flags |= 0x01; hasMovement = true; } // up
        if (random.nextDouble() < 0.3) { flags |= 0x02; hasMovement = true; } // down
        if (random.nextDouble() < 0.3) { flags |= 0x04; hasMovement = true; } // left
        if (random.nextDouble() < 0.3) { flags |= 0x08; hasMovement = true; } // right

        // 공격 (부하 생성을 위해 빈도 높임)
        if (random.nextDouble() < 0.2) { flags |= 0x10; hasFire = true; } // fire (20%)
        if (random.nextDouble() < 0.1) { flags |= 0x20; hasCone = true; } // cone (10%)

        double dirX = random.nextDouble() * 2 - 1;
        double dirY = random.nextDouble() * 2 - 1;
        double length = Math.sqrt(dirX * dirX + dirY * dirY);
        if (length > 0) {
            dirX /= length;
            dirY /= length;
        }

        synchronized (output) {
            output.writeByte(flags);
            output.writeDouble(dirX);
            output.writeDouble(dirY);
            output.flush();
        }

        inputsSent++;
        globalInputsSent.incrementAndGet();

        // 상세 통계 기록
        if (hasMovement) {
            movementInputsSent++;
            globalMovementInputsSent.incrementAndGet();
        }
        if (hasFire) {
            fireInputsSent++;
            globalFireInputsSent.incrementAndGet();
        }
        if (hasCone) {
            coneInputsSent++;
            globalConeInputsSent.incrementAndGet();
        }
    }

    private void receiveLoop() {
        try {
            while (running && !socket.isClosed()) {
                long receiveTime = System.currentTimeMillis();

                byte type = input.readByte();

                if (type == 0) {
                    // OWN_STATE 메시지
                    double x = input.readDouble();
                    double y = input.readDouble();
                    double dirX = input.readDouble();
                    double dirY = input.readDouble();
                    int health = input.readInt();
                    int score = input.readInt();
                    int deaths = input.readInt();

                    ownStateReceived++;
                    globalOwnStateReceived.incrementAndGet();

                } else if (type == 1) {
                    // NEARBY_PLAYERS 메시지
                    int count = input.readInt();

                    for (int i = 0; i < count; i++) {
                        double x = input.readDouble();
                        double y = input.readDouble();
                        double dirX = input.readDouble();
                        double dirY = input.readDouble();
                        int health = input.readInt();
                    }

                    nearbyPlayersReceived++;
                    globalNearbyPlayersReceived.incrementAndGet();

                    // 시야 범위 내 플레이어 수 기록
                    lastNearbyPlayerCount = count;
                    globalTotalNearbyPlayers.addAndGet(count);
                    globalNearbyPlayerSamples.incrementAndGet();

                } else if (type == (byte) 255) {
                    // 텍스트 메시지
                    String text = input.readUTF();
                    // System.out.println("Client " + clientId + " received: " + text);
                }

                messagesReceived++;
                globalMessagesReceived.incrementAndGet();

                // 간단한 지연 추정 (실제로는 타임스탬프 필요)
                long latency = System.currentTimeMillis() - receiveTime;
                latencies.offer(latency);
                if (latencies.size() > 100) {
                    latencies.poll(); // 최근 100개만 유지
                }
            }
        } catch (EOFException e) {
            // 정상 종료
            running = false;
        } catch (IOException e) {
            if (running) {
                System.err.println("Client " + clientId + " receive error: " + e.getMessage());
            }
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

    public ClientStats getStats() {
        double avgLatency = 0;
        if (!latencies.isEmpty()) {
            long sum = 0;
            for (Long l : latencies) {
                sum += l;
            }
            avgLatency = (double) sum / latencies.size();
        }

        return new ClientStats(
            clientId,
            inputsSent,
            messagesReceived,
            ownStateReceived,
            nearbyPlayersReceived,
            avgLatency,
            movementInputsSent,
            fireInputsSent,
            coneInputsSent,
            lastNearbyPlayerCount
        );
    }

    // 통계 데이터 클래스
    public static class ClientStats {
        public final int clientId;
        public final long inputsSent;
        public final long messagesReceived;
        public final long ownStateReceived;
        public final long nearbyPlayersReceived;
        public final double avgLatency;
        public final long movementInputsSent;
        public final long fireInputsSent;
        public final long coneInputsSent;
        public final int nearbyPlayerCount;

        public ClientStats(int clientId, long inputsSent, long messagesReceived,
                          long ownStateReceived, long nearbyPlayersReceived, double avgLatency,
                          long movementInputsSent, long fireInputsSent, long coneInputsSent,
                          int nearbyPlayerCount) {
            this.clientId = clientId;
            this.inputsSent = inputsSent;
            this.messagesReceived = messagesReceived;
            this.ownStateReceived = ownStateReceived;
            this.nearbyPlayersReceived = nearbyPlayersReceived;
            this.avgLatency = avgLatency;
            this.movementInputsSent = movementInputsSent;
            this.fireInputsSent = fireInputsSent;
            this.coneInputsSent = coneInputsSent;
            this.nearbyPlayerCount = nearbyPlayerCount;
        }
    }

    public static void main(String[] args) throws InterruptedException, IOException {
        String host = "localhost";
        int port = 8080;
        int numClients = 100;
        LoadPattern pattern = LoadPattern.BURST;
        String logFile = "./logs/client_test.csv";
        int durationSec = 120; // 기본 2분

        if (args.length >= 1) numClients = Integer.parseInt(args[0]);
        if (args.length >= 2) host = args[1];
        if (args.length >= 3) port = Integer.parseInt(args[2]);
        if (args.length >= 4) pattern = LoadPattern.valueOf(args[3].toUpperCase());
        if (args.length >= 5) logFile = args[4];
        if (args.length >= 6) durationSec = Integer.parseInt(args[5]);

        long durationMs = durationSec * 1000L;

        System.out.println("\n========== Enhanced Load Test ==========");
        System.out.println("Target: " + host + ":" + port);
        System.out.println("Clients: " + numClients);
        System.out.println("Pattern: " + pattern);
        System.out.println("Duration: " + durationSec + " seconds");
        System.out.println("Log file: " + logFile);
        System.out.println("=========================================\n");

        // CSV 로거 준비
        PrintWriter csvWriter = new PrintWriter(new FileWriter(logFile));
        csvWriter.println("timestamp,elapsed_sec,active_clients," +
            "total_inputs_sent,movement_inputs_sent,fire_inputs_sent,cone_inputs_sent," +
            "total_messages_received,own_state_received,nearby_players_received," +
            "avg_nearby_player_count,message_receive_rate,avg_latency_ms");
        csvWriter.flush();

        // 클라이언트 생성
        List<EnhancedLoadTestClient> clientList = new ArrayList<>();
        List<Thread> threads = new ArrayList<>();

        for (int i = 0; i < numClients; i++) {
            EnhancedLoadTestClient client = new EnhancedLoadTestClient(host, port, i, pattern, durationMs);
            Thread thread = new Thread(client, "LoadTest-Client-" + i);

            clientList.add(client);
            threads.add(thread);
            thread.start();

            // 점진적 연결 (서버 부하 분산)
            Thread.sleep(50);
        }

        // 통계 수집 스레드
        Thread statsThread = new Thread(() -> {
            long startTime = System.currentTimeMillis();

            while (true) {
                try {
                    Thread.sleep(1000); // 1초마다

                    long elapsed = System.currentTimeMillis() - startTime;
                    long activeClients = threads.stream().filter(Thread::isAlive).count();
                    long inputsSent = globalInputsSent.get();
                    long movementInputs = globalMovementInputsSent.get();
                    long fireInputs = globalFireInputsSent.get();
                    long coneInputs = globalConeInputsSent.get();
                    long messagesReceived = globalMessagesReceived.get();
                    long ownState = globalOwnStateReceived.get();
                    long nearbyPlayers = globalNearbyPlayersReceived.get();

                    // 평균 시야 범위 플레이어 수 계산
                    long totalNearby = globalTotalNearbyPlayers.get();
                    long nearbySamples = globalNearbyPlayerSamples.get();
                    double avgNearbyPlayerCount = nearbySamples > 0 ?
                        (double) totalNearby / nearbySamples : 0;

                    // 메시지 수신율 계산
                    double receiveRate = inputsSent > 0 ?
                        (double) messagesReceived / inputsSent : 0;

                    // 평균 지연 계산
                    double avgLatency = 0;
                    int latencyCount = 0;
                    for (EnhancedLoadTestClient client : clientList) {
                        if (!client.latencies.isEmpty()) {
                            for (Long l : client.latencies) {
                                avgLatency += l;
                                latencyCount++;
                            }
                        }
                    }
                    if (latencyCount > 0) {
                        avgLatency /= latencyCount;
                    }

                    // CSV 기록
                    csvWriter.printf("%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%.2f,%.3f,%.2f%n",
                        System.currentTimeMillis(),
                        elapsed / 1000,
                        activeClients,
                        inputsSent,
                        movementInputs,
                        fireInputs,
                        coneInputs,
                        messagesReceived,
                        ownState,
                        nearbyPlayers,
                        avgNearbyPlayerCount,
                        receiveRate,
                        avgLatency
                    );
                    csvWriter.flush();

                    // 콘솔 출력
                    System.out.printf("[%ds] Clients: %d, Inputs: %d (Mov:%d Fire:%d Cone:%d), " +
                        "Messages: %d (%.1f%%), Nearby Avg: %.1f, Latency: %.1fms%n",
                        elapsed / 1000,
                        activeClients,
                        inputsSent,
                        movementInputs,
                        fireInputs,
                        coneInputs,
                        messagesReceived,
                        receiveRate * 100,
                        avgNearbyPlayerCount,
                        avgLatency
                    );

                    if (activeClients == 0) {
                        break;
                    }

                } catch (InterruptedException e) {
                    break;
                }
            }
        });
        statsThread.setDaemon(true);
        statsThread.start();

        // 모든 클라이언트 대기
        for (Thread thread : threads) {
            thread.join();
        }

        // 최종 통계
        System.out.println("\n========== Final Statistics ==========");
        System.out.println("Total inputs sent: " + globalInputsSent.get());
        System.out.println("Total messages received: " + globalMessagesReceived.get());
        System.out.println("Own state messages: " + globalOwnStateReceived.get());
        System.out.println("Nearby players messages: " + globalNearbyPlayersReceived.get());

        double finalReceiveRate = globalInputsSent.get() > 0 ?
            (double) globalMessagesReceived.get() / globalInputsSent.get() : 0;
        System.out.printf("Message receive rate: %.2f%%%n", finalReceiveRate * 100);

        System.out.println("======================================\n");

        csvWriter.close();
        System.out.println("Load test completed. Results saved to: " + logFile);
    }
}
