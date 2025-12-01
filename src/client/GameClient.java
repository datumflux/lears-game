// GameClient.java 수정 - 즉각적인 로컬 이동
package client;

import javax.swing.*;
import java.awt.*;
import java.awt.event.*;
import java.io.*;
import java.net.Socket;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

public class GameClient extends JPanel implements KeyListener, MouseMotionListener {
    private Socket socket;
    private DataInputStream input;
    private DataOutputStream output;
    
    // 플레이어 상태
    private volatile double playerX = 400;
    private volatile double playerY = 300;
    private volatile double dirX = 1.0;
    private volatile double dirY = 0.0;
    private volatile int health = 100;
    private volatile int score = 0;
    private volatile int deaths = 0;
    
    // 클라이언트 예측을 위한 로컬 위치
    private double localX = 400;
    private double localY = 300;
    
    // 다른 플레이어들
    private final Map<Integer, OtherPlayer> otherPlayers = new ConcurrentHashMap<>();
    
    // 입력 상태
    private volatile boolean moveUp, moveDown, moveLeft, moveRight;
    private volatile boolean fireProjectile, coneAttack;
    
    private static final int WINDOW_WIDTH = 800;
    private static final int WINDOW_HEIGHT = 600;
    private static final int PLAYER_SIZE = 20;
    
    // 이동 속도 (서버와 동일해야 함)
    private static final double MOVEMENT_SPEED = 50.0; // units per second
    
    private volatile boolean connected = false;
    
    // 디버그
    private boolean debugMode = false;
    private long lastReceiveTime = System.currentTimeMillis();
    private int framesRendered = 0;
    private long lastFpsTime = System.currentTimeMillis();
    private int currentFps = 0;
    
    // 로컬 시뮬레이션
    private long lastLocalUpdateTime = System.currentTimeMillis();
    
    public GameClient(String host, int port) throws IOException {
        socket = new Socket(host, port);
        socket.setTcpNoDelay(true);
        
        input = new DataInputStream(new BufferedInputStream(socket.getInputStream()));
        output = new DataOutputStream(new BufferedOutputStream(socket.getOutputStream()));
        
        connected = true;
        
        setPreferredSize(new Dimension(WINDOW_WIDTH, WINDOW_HEIGHT));
        setBackground(Color.BLACK);
        setFocusable(true);
        addKeyListener(this);
        addMouseMotionListener(this);
        
        addMouseListener(new MouseAdapter() {
            @Override
            public void mousePressed(MouseEvent e) {
                if (e.getButton() == MouseEvent.BUTTON1) {
                    fireProjectile = true;
                }
            }
        });
        
        startReceiveThread();
        startSendThread();
        startRenderThread();
        startLocalSimulationThread(); // 로컬 시뮬레이션 추가
        
        System.out.println("Connected to " + host + ":" + port);
    }
    
    /**
     * 로컬 시뮬레이션 스레드 - 클라이언트 측 예측
     */
    private void startLocalSimulationThread() {
        Thread localSimThread = new Thread(() -> {
            while (connected) {
                long currentTime = System.currentTimeMillis();
                double deltaTime = (currentTime - lastLocalUpdateTime) / 1000.0;
                lastLocalUpdateTime = currentTime;
                
                // 로컬 위치 업데이트 (즉각 반응)
                updateLocalPosition(deltaTime);
                
                try {
                    Thread.sleep(16); // ~60Hz 업데이트
                } catch (InterruptedException e) {
                    break;
                }
            }
        }, "LocalSimulation");
        localSimThread.setDaemon(true);
        localSimThread.start();
    }
    
    /**
     * 로컬 위치 업데이트 (클라이언트 측 예측)
     */
    private void updateLocalPosition(double deltaTime) {
        boolean moved = false;
        
        if (moveUp) {
            localY -= MOVEMENT_SPEED * deltaTime;
            moved = true;
        }
        if (moveDown) {
            localY += MOVEMENT_SPEED * deltaTime;
            moved = true;
        }
        if (moveLeft) {
            localX -= MOVEMENT_SPEED * deltaTime;
            moved = true;
        }
        if (moveRight) {
            localX += MOVEMENT_SPEED * deltaTime;
            moved = true;
        }
        
        // 경계 체크
        if (localX < 0) localX = 0;
        if (localX > WINDOW_WIDTH) localX = WINDOW_WIDTH;
        if (localY < 0) localY = 0;
        if (localY > WINDOW_HEIGHT) localY = WINDOW_HEIGHT;
        
        // 서버 위치와의 차이가 크면 보정 (서버가 권위)
        if (moved) {
            double dx = playerX - localX;
            double dy = playerY - localY;
            double distance = Math.sqrt(dx * dx + dy * dy);
            
            // 차이가 50 픽셀 이상이면 서버 위치로 스냅
            if (distance > 50) {
                localX = playerX;
                localY = playerY;
            } else if (distance > 5) {
                // 작은 차이는 부드럽게 보정
                double lerpFactor = 0.1;
                localX += dx * lerpFactor;
                localY += dy * lerpFactor;
            }
        } else {
            // 이동하지 않으면 서버 위치로 수렴
            double lerpFactor = 0.2;
            localX += (playerX - localX) * lerpFactor;
            localY += (playerY - localY) * lerpFactor;
        }
    }
    
    private void startReceiveThread() {
        Thread receiveThread = new Thread(() -> {
            try {
                while (connected && !socket.isClosed()) {
                    receiveState();
                }
            } catch (EOFException e) {
                System.out.println("Connection closed by server");
            } catch (IOException e) {
                if (connected) {
                    System.err.println("Connection lost: " + e.getMessage());
                }
            } finally {
                connected = false;
            }
        }, "ReceiveThread");
        receiveThread.setDaemon(true);
        receiveThread.start();
    }
    
    private void receiveState() throws IOException {
        lastReceiveTime = System.currentTimeMillis();
        byte messageType = input.readByte();
        
        if (messageType == (byte)255) {
            String text = input.readUTF();
            System.out.println("Server: " + text);
            return;
        }
        
        if (messageType == 0) {
            // 서버로부터 자신의 권위 있는 위치
            playerX = input.readDouble();
            playerY = input.readDouble();
            dirX = input.readDouble();
            dirY = input.readDouble();
            health = input.readInt();
            score = input.readInt();
            deaths = input.readInt();
            
        } else if (messageType == 1) {
            int playerCount = input.readInt();
            otherPlayers.clear();
            
            for (int i = 0; i < playerCount; i++) {
                double x = input.readDouble();
                double y = input.readDouble();
                double dX = input.readDouble();
                double dY = input.readDouble();
                int hp = input.readInt();
                
                otherPlayers.put(i, new OtherPlayer(x, y, dX, dY, hp));
            }
            
            if (debugMode && playerCount > 0) {
                System.out.println("Received " + playerCount + " other players");
            }
        }
    }
    
    private void startSendThread() {
        Thread sendThread = new Thread(() -> {
            try {
                while (connected && !socket.isClosed()) {
                    sendInput();
                    Thread.sleep(50); // 20Hz
                }
            } catch (IOException e) {
                if (connected) {
                    System.err.println("Send error: " + e.getMessage());
                }
                connected = false;
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }, "SendThread");
        sendThread.setDaemon(true);
        sendThread.start();
    }
    
    private void sendInput() throws IOException {
        byte flags = 0;
        if (moveUp) flags |= 0x01;
        if (moveDown) flags |= 0x02;
        if (moveLeft) flags |= 0x04;
        if (moveRight) flags |= 0x08;
        if (fireProjectile) flags |= 0x10;
        if (coneAttack) flags |= 0x20;
        
        synchronized (output) {
            output.writeByte(flags);
            output.writeDouble(dirX);
            output.writeDouble(dirY);
            output.flush();
        }
        
        fireProjectile = false;
        coneAttack = false;
    }
    
    private void startRenderThread() {
        Thread renderThread = new Thread(() -> {
            while (connected) {
                repaint();
                framesRendered++;
                
                long now = System.currentTimeMillis();
                if (now - lastFpsTime >= 1000) {
                    currentFps = framesRendered;
                    framesRendered = 0;
                    lastFpsTime = now;
                }
                
                try {
                    Thread.sleep(16); // ~60 FPS
                } catch (InterruptedException e) {
                    break;
                }
            }
        }, "RenderThread");
        renderThread.setDaemon(true);
        renderThread.start();
    }
    
    @Override
    protected void paintComponent(Graphics g) {
        super.paintComponent(g);
        Graphics2D g2d = (Graphics2D) g;
        g2d.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        
        if (!connected) {
            g2d.setColor(Color.RED);
            g2d.setFont(new Font("Arial", Font.BOLD, 24));
            String msg = "DISCONNECTED";
            FontMetrics fm = g2d.getFontMetrics();
            int x = (WINDOW_WIDTH - fm.stringWidth(msg)) / 2;
            g2d.drawString(msg, x, WINDOW_HEIGHT / 2);
            return;
        }
        
        // 자신 그리기 (로컬 위치 사용)
        drawPlayer(g2d, localX, localY, dirX, dirY, Color.GREEN, true);
        
        // 디버그: 서버 위치 표시
        if (debugMode) {
            g2d.setColor(Color.CYAN);
            g2d.setStroke(new BasicStroke(1));
            int sx = (int)(playerX - PLAYER_SIZE / 2);
            int sy = (int)(playerY - PLAYER_SIZE / 2);
            g2d.drawOval(sx, sy, PLAYER_SIZE, PLAYER_SIZE);
        }
        
        // 다른 플레이어들 그리기
        for (OtherPlayer other : otherPlayers.values()) {
            Color playerColor = other.health > 50 ? Color.RED : 
                               other.health > 25 ? Color.ORANGE : Color.DARK_GRAY;
            drawPlayer(g2d, other.x, other.y, other.dirX, other.dirY, playerColor, false);
            drawHealthBar(g2d, other.x, other.y - 15, other.health);
        }
        
        drawUI(g2d);
    }
    
    private void drawPlayer(Graphics2D g2d, double x, double y, 
                           double dX, double dY, Color color, boolean isLocal) {
        g2d.setColor(color);
        int px = (int)(x - PLAYER_SIZE / 2);
        int py = (int)(y - PLAYER_SIZE / 2);
        g2d.fillOval(px, py, PLAYER_SIZE, PLAYER_SIZE);
        
        if (isLocal) {
            g2d.setColor(Color.YELLOW);
            g2d.setStroke(new BasicStroke(2));
            g2d.drawOval(px, py, PLAYER_SIZE, PLAYER_SIZE);
        }
        
        g2d.setColor(Color.WHITE);
        g2d.setStroke(new BasicStroke(2));
        int endX = (int)(x + dX * 30);
        int endY = (int)(y + dY * 30);
        g2d.drawLine((int)x, (int)y, endX, endY);
        
        drawArrowHead(g2d, x, y, endX, endY);
    }
    
    private void drawHealthBar(Graphics2D g2d, double x, double y, int health) {
        int barWidth = 30;
        int barHeight = 4;
        int barX = (int)(x - barWidth / 2);
        int barY = (int)y;
        
        g2d.setColor(Color.DARK_GRAY);
        g2d.fillRect(barX, barY, barWidth, barHeight);
        
        g2d.setColor(health > 50 ? Color.GREEN : health > 25 ? Color.YELLOW : Color.RED);
        int healthWidth = (int)((barWidth * health) / 100.0);
        g2d.fillRect(barX, barY, healthWidth, barHeight);
        
        g2d.setColor(Color.WHITE);
        g2d.drawRect(barX, barY, barWidth, barHeight);
    }
    
    private void drawArrowHead(Graphics2D g2d, double x1, double y1, double x2, double y2) {
        double angle = Math.atan2(y2 - y1, x2 - x1);
        int arrowSize = 8;
        
        int[] xPoints = new int[3];
        int[] yPoints = new int[3];
        
        xPoints[0] = (int) x2;
        yPoints[0] = (int) y2;
        
        xPoints[1] = (int) (x2 - arrowSize * Math.cos(angle - Math.PI / 6));
        yPoints[1] = (int) (y2 - arrowSize * Math.sin(angle - Math.PI / 6));
        
        xPoints[2] = (int) (x2 - arrowSize * Math.cos(angle + Math.PI / 6));
        yPoints[2] = (int) (y2 - arrowSize * Math.sin(angle + Math.PI / 6));
        
        g2d.fillPolygon(xPoints, yPoints, 3);
    }
    
    private void drawUI(Graphics2D g2d) {
        g2d.setFont(new Font("Arial", Font.BOLD, 14));
        
        g2d.setColor(Color.WHITE);
        g2d.drawString("Health: " + health, 10, 20);
        g2d.drawString("Score: " + score, 10, 40);
        g2d.drawString("Deaths: " + deaths, 10, 60);
        g2d.drawString("Players: " + (otherPlayers.size() + 1), 10, 80);
        
        // 디버그 정보
        if (debugMode) {
            g2d.setColor(Color.CYAN);
            g2d.drawString("=== DEBUG ===", 10, 120);
            g2d.drawString("FPS: " + currentFps, 10, 140);
            g2d.drawString("Local: (" + (int)localX + ", " + (int)localY + ")", 10, 160);
            g2d.drawString("Server: (" + (int)playerX + ", " + (int)playerY + ")", 10, 180);
            
            double dx = localX - playerX;
            double dy = localY - playerY;
            double error = Math.sqrt(dx * dx + dy * dy);
            g2d.drawString("Error: " + String.format("%.1f", error) + " px", 10, 200);
            
            long timeSinceLastReceive = System.currentTimeMillis() - lastReceiveTime;
            g2d.setColor(timeSinceLastReceive < 200 ? Color.GREEN : 
                        timeSinceLastReceive < 500 ? Color.YELLOW : Color.RED);
            g2d.drawString("Latency: " + timeSinceLastReceive + "ms", 10, 220);
            
            g2d.setColor(Color.CYAN);
            g2d.drawString("Other players: " + otherPlayers.size(), 10, 240);
        }
        
        // 체력바
        int barWidth = 200;
        int barHeight = 20;
        int barX = 10;
        int barY = 90;
        
        g2d.setColor(Color.DARK_GRAY);
        g2d.fillRect(barX, barY, barWidth, barHeight);
        
        g2d.setColor(health > 50 ? Color.GREEN : health > 25 ? Color.YELLOW : Color.RED);
        int healthWidth = (int)((barWidth * health) / 100.0);
        g2d.fillRect(barX, barY, healthWidth, barHeight);
        
        g2d.setColor(Color.WHITE);
        g2d.drawRect(barX, barY, barWidth, barHeight);
        
        // 조작 안내
        g2d.setFont(new Font("Arial", Font.PLAIN, 12));
        g2d.setColor(Color.LIGHT_GRAY);
        int instructY = WINDOW_HEIGHT - 85;
        g2d.drawString("WASD: Move", 10, instructY);
        g2d.drawString("Mouse: Aim", 10, instructY + 15);
        g2d.drawString("Left Click: Shoot", 10, instructY + 30);
        g2d.drawString("Space: Cone Attack", 10, instructY + 45);
        g2d.drawString("F3: Debug Info", 10, instructY + 60);
    }
    
    @Override
    public void keyPressed(KeyEvent e) {
        switch (e.getKeyCode()) {
            case KeyEvent.VK_W:
            case KeyEvent.VK_UP:
                moveUp = true;
                break;
            case KeyEvent.VK_S:
            case KeyEvent.VK_DOWN:
                moveDown = true;
                break;
            case KeyEvent.VK_A:
            case KeyEvent.VK_LEFT:
                moveLeft = true;
                break;
            case KeyEvent.VK_D:
            case KeyEvent.VK_RIGHT:
                moveRight = true;
                break;
            case KeyEvent.VK_SPACE:
                coneAttack = true;
                break;
            case KeyEvent.VK_F3:
                debugMode = !debugMode;
                System.out.println("Debug mode: " + (debugMode ? "ON" : "OFF"));
                break;
            case KeyEvent.VK_ESCAPE:
                disconnect();
                break;
        }
    }
    
    @Override
    public void keyReleased(KeyEvent e) {
        switch (e.getKeyCode()) {
            case KeyEvent.VK_W:
            case KeyEvent.VK_UP:
                moveUp = false;
                break;
            case KeyEvent.VK_S:
            case KeyEvent.VK_DOWN:
                moveDown = false;
                break;
            case KeyEvent.VK_A:
            case KeyEvent.VK_LEFT:
                moveLeft = false;
                break;
            case KeyEvent.VK_D:
            case KeyEvent.VK_RIGHT:
                moveRight = false;
                break;
        }
    }
    
    @Override
    public void keyTyped(KeyEvent e) {}
    
    @Override
    public void mouseMoved(MouseEvent e) {
        double dx = e.getX() - localX; // 로컬 위치 사용
        double dy = e.getY() - localY;
        double length = Math.sqrt(dx * dx + dy * dy);
        
        if (length > 0) {
            dirX = dx / length;
            dirY = dy / length;
        }
    }
    
    @Override
    public void mouseDragged(MouseEvent e) {
        mouseMoved(e);
    }
    
    private void disconnect() {
        connected = false;
        try {
            if (socket != null && !socket.isClosed()) {
                socket.close();
            }
        } catch (IOException e) {
            // Ignore
        }
        System.out.println("Disconnected");
        System.exit(0);
    }
    
    private static class OtherPlayer {
        double x, y, dirX, dirY;
        int health;
        
        OtherPlayer(double x, double y, double dirX, double dirY, int health) {
            this.x = x;
            this.y = y;
            this.dirX = dirX;
            this.dirY = dirY;
            this.health = health;
        }
    }
    
    public static void main(String[] args) {
        String host = "localhost";
        int port = 8080;
        
        if (args.length >= 1) {
            host = args[0];
        }
        if (args.length >= 2) {
            try {
                port = Integer.parseInt(args[1]);
            } catch (NumberFormatException e) {
                System.err.println("Invalid port number: " + args[1]);
                System.exit(1);
            }
        }
        
        System.out.println("Connecting to " + host + ":" + port + "...");
        
        try {
            GameClient client = new GameClient(host, port);
            
            JFrame frame = new JFrame("LEARS Game Client - " + host + ":" + port);
            frame.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
            frame.add(client);
            frame.pack();
            frame.setLocationRelativeTo(null);
            frame.setResizable(false);
            frame.setVisible(true);
            
            frame.addWindowListener(new WindowAdapter() {
                @Override
                public void windowClosing(WindowEvent e) {
                    client.disconnect();
                }
            });
            
        } catch (IOException e) {
            System.err.println("Failed to connect to server: " + e.getMessage());
            e.printStackTrace();
            JOptionPane.showMessageDialog(null, 
                "Failed to connect to server:\n" + e.getMessage(),
                "Connection Error",
                JOptionPane.ERROR_MESSAGE);
            System.exit(1);
        }
    }
}