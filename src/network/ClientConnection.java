// ClientConnection.java 수정
package network;

import gameobject.PlayerCharacter;
import gameobject.PlayerInput;
import message.Message;
import java.io.*;
import java.net.Socket;
import java.util.List;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;

public class ClientConnection {
    private final Socket socket;
    private final DataInputStream input;
    private final DataOutputStream output;
    private final BlockingQueue<PlayerInput> inputQueue;
    private volatile PlayerInput lastInput;
    private volatile boolean connected;
    
    private long totalInputsReceived = 0;
    private long totalStatesSent = 0;

    // 클라이언트 메트릭 (수신률, 지연시간)
    private long messagesExpectedToReceive = 0;  // 서버가 보낸 메시지 수
    private long lastMessageTimestamp = 0;        // 마지막 메시지 전송 시간
    private volatile double averageLatency = 0.0; // 평균 왕복 지연시간 (ms)
    
    public ClientConnection(Socket socket) throws IOException {
        this.socket = socket;
        this.input = new DataInputStream(new BufferedInputStream(socket.getInputStream()));
        this.output = new DataOutputStream(new BufferedOutputStream(socket.getOutputStream()));
        this.inputQueue = new LinkedBlockingQueue<>(100);
        this.lastInput = new PlayerInput();
        this.connected = true;
        
        startInputReader();
    }
    
    private void startInputReader() {
        Thread reader = new Thread(() -> {
            try {
                while (connected && !socket.isClosed()) {
                    PlayerInput input = readInput();
                    if (input != null) {
                        if (!inputQueue.offer(input)) {
                            inputQueue.poll();
                            inputQueue.offer(input);
                        }
                        lastInput = input;
                        totalInputsReceived++;
                    }
                }
            } catch (EOFException e) {
                connected = false;
            } catch (IOException e) {
                if (connected) {
                    System.err.println("Input reader error: " + e.getMessage());
                }
                connected = false;
            }
        }, "InputReader-" + socket.getRemoteSocketAddress());
        reader.setDaemon(true);
        reader.start();
    }
    
    private PlayerInput readInput() throws IOException {
        PlayerInput input = new PlayerInput();
        
        byte flags = this.input.readByte();
        input.moveUp = (flags & 0x01) != 0;
        input.moveDown = (flags & 0x02) != 0;
        input.moveLeft = (flags & 0x04) != 0;
        input.moveRight = (flags & 0x08) != 0;
        input.fireProjectile = (flags & 0x10) != 0;
        input.coneAttack = (flags & 0x20) != 0;
        
        input.directionX = this.input.readDouble();
        input.directionY = this.input.readDouble();
        
        input.timestamp = System.currentTimeMillis();
        
        if (!util.InputValidator.validateInput(input)) {
            input = util.InputValidator.sanitizeInput(input);
        }
        
        return input;
    }
    
    public PlayerInput pollInput() {
        return inputQueue.poll();
    }
    
    public PlayerInput getLastInput() {
        return lastInput;
    }
    
    /**
     * 자신의 상태 전송
     */
    public void sendOwnState(double x, double y, double dirX, double dirY,
                             int health, int score, int deaths) {
        if (!connected) return;

        messagesExpectedToReceive++;
        lastMessageTimestamp = System.currentTimeMillis();

        try {
            synchronized (output) {
                // 메시지 타입: 0 = 자신의 상태
                output.writeByte(0);
                
                output.writeDouble(x);
                output.writeDouble(y);
                output.writeDouble(dirX);
                output.writeDouble(dirY);
                output.writeInt(health);
                output.writeInt(score);
                output.writeInt(deaths);
                
                // flush는 나중에 한 번만
            }
        } catch (IOException e) {
            connected = false;
        }
    }
    
    /**
     * 근처 플레이어들 정보 전송
     */
    public void sendNearbyPlayers(List<PlayerCharacter> players) {
        if (!connected) return;
        
        try {
            synchronized (output) {
                // 메시지 타입: 1 = 다른 플레이어들
                output.writeByte(1);
                
                // 플레이어 수
                output.writeInt(players.size());
                
                // 각 플레이어 정보
                for (PlayerCharacter player : players) {
                    output.writeDouble(player.getPosition().x);
                    output.writeDouble(player.getPosition().y);
                    output.writeDouble(player.getDirection().x);
                    output.writeDouble(player.getDirection().y);
                    output.writeInt(player.getHealth());
                }
                
                output.flush();
                totalStatesSent++;
            }
        } catch (IOException e) {
            connected = false;
        }
    }
    
    /**
     * 상태 메시지를 클라이언트에 전송 (하위 호환)
     */
    public void sendMessage(Message msg) {
        if (!connected) return;

        messagesExpectedToReceive++;
        lastMessageTimestamp = System.currentTimeMillis();

        try {
            synchronized (output) {
                output.writeByte(msg.getType().ordinal());
                
                output.writeDouble((Double) msg.get("x"));
                output.writeDouble((Double) msg.get("y"));
                output.writeDouble((Double) msg.get("dirX"));
                output.writeDouble((Double) msg.get("dirY"));
                
                output.writeInt((Integer) msg.get("health"));
                output.writeInt((Integer) msg.get("score"));
                output.writeInt((Integer) msg.get("deaths"));
                
                output.flush();
                totalStatesSent++;
            }
        } catch (IOException e) {
            connected = false;
        }
    }
    
    public void sendTextMessage(String text) {
        if (!connected) return;
        
        try {
            synchronized (output) {
                output.writeByte(255);
                output.writeUTF(text);
                output.flush();
            }
        } catch (IOException e) {
            connected = false;
        }
    }
    
    public boolean isConnected() {
        return connected && !socket.isClosed();
    }
    
    public void close() {
        connected = false;
        try {
            socket.close();
        } catch (IOException e) {
            // Ignore
        }
    }
    
    public long getTotalInputsReceived() {
        return totalInputsReceived;
    }
    
    public long getTotalStatesSent() {
        return totalStatesSent;
    }
    
    public String getRemoteAddress() {
        return socket.getRemoteSocketAddress().toString();
    }

    /**
     * 클라이언트 수신률 계산 (서버 전송 대비 클라이언트 수신 비율)
     * @return 수신률 (0.0 ~ 1.0)
     */
    public double getReceiveRate() {
        if (messagesExpectedToReceive == 0) return 1.0;
        // 실제로는 클라이언트로부터 ACK를 받아야 하지만,
        // 현재는 전송 성공률로 근사치 계산
        return totalStatesSent > 0 ? (double) totalStatesSent / messagesExpectedToReceive : 0.0;
    }

    /**
     * 평균 지연시간 반환 (ms)
     * @return 평균 왕복 지연시간
     */
    public double getAverageLatency() {
        return averageLatency;
    }

    /**
     * 지연시간 업데이트 (클라이언트 입력에 타임스탬프 포함 시)
     * @param clientTimestamp 클라이언트가 보낸 타임스탬프
     */
    public void updateLatency(long clientTimestamp) {
        long now = System.currentTimeMillis();
        double newLatency = now - clientTimestamp;
        // 지수 이동 평균 (alpha=0.1)
        averageLatency = averageLatency * 0.9 + newLatency * 0.1;
    }

    /**
     * 서버가 보낸 메시지 수 (기대 수신 메시지 수)
     * @return 전송된 메시지 수
     */
    public long getMessagesExpectedToReceive() {
        return messagesExpectedToReceive;
    }

    /**
     * 마지막 메시지 전송 이후 경과 시간 (ms)
     * @return 경과 시간
     */
    public long getTimeSinceLastMessage() {
        if (lastMessageTimestamp == 0) return 0;
        return System.currentTimeMillis() - lastMessageTimestamp;
    }
}