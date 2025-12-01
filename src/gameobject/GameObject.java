// GameObject.java
package gameobject;

import message.Message;
import server.GameWorld;
import util.Vector2D;
import java.util.UUID;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;

public abstract class GameObject implements Runnable {
    protected final UUID id;
    protected final Vector2D position;
    public final BlockingQueue<Message> messageQueue;
    protected volatile boolean alive;
    protected long lastUpdateTime;
    
    protected static final long TICK_INTERVAL_MS = 50;
    
    public GameObject(Vector2D position) {
        this.id = UUID.randomUUID();
        this.position = position;
        this.messageQueue = new LinkedBlockingQueue<>();
        this.alive = true;
        this.lastUpdateTime = System.currentTimeMillis();
    }
    
    @Override
    public void run() {
        try {
            // 1. 메시지 처리
            processMessages();
            
            // 2. 상태 업데이트
            updateState();
            
            // 3. 액션 수행
            performActions();
            
            // 4. 생존 체크 및 재스케줄
            if (shouldReschedule() && alive) {
                scheduleNextUpdate();
            } else {
                // 더 이상 스케줄하지 않으면 제거
                onDestroy();
                GameWorld.getInstance().removeGameObject(this.id);
            }
            
        } catch (Exception e) {
            System.err.println("Error in GameObject update: " + e.getMessage());
            e.printStackTrace();
            // 에러 발생시에도 정리
            onDestroy();
            GameWorld.getInstance().removeGameObject(this.id);
        }
    }
    
    protected void processMessages() {
        Message msg;
        while ((msg = messageQueue.poll()) != null) {
            handleMessage(msg);
        }
    }
    
    protected abstract void updateState();
    protected abstract void performActions();
    protected abstract void handleMessage(Message msg);
    protected abstract boolean shouldReschedule();
    
    /**
     * 객체가 제거될 때 호출되는 정리 메서드
     */
    protected void onDestroy() {
        // 자식 클래스에서 오버라이드하여 정리 작업 수행
    }
    
    protected void scheduleNextUpdate() {
        long delay = TICK_INTERVAL_MS;
        GameWorld.getInstance().scheduleTask(this, delay);
    }
    
    public void sendMessage(GameObject target, Message msg) {
        if (target != null && target.isAlive()) {
            target.messageQueue.offer(msg);
        }
    }
    
    public UUID getId() { return id; }
    public Vector2D getPosition() { return position; }
    public boolean isAlive() { return alive; }
    
    public void markDead() {
        this.alive = false;
    }
}