// Projectile.java
package gameobject;

import message.Message;
import message.MessageType;
import server.GameWorld;
import util.Vector2D;
import java.util.UUID;
import java.util.List;

public class Projectile extends GameObject {
    private final Vector2D velocity;
    private final UUID ownerId;
    private double distanceTraveled;
    private boolean hasHit;
    
    private static final double MAX_RANGE = 300.0;
    private static final double COLLISION_RADIUS = 10.0;
    private static final int DAMAGE = 20;
    
    // 충돌 검사 최적화
    private int ticksSinceLastCheck = 0;
    private static final int CHECK_INTERVAL = 1; // 매 틱마다 체크
    
    public Projectile(Vector2D position, Vector2D velocity, UUID ownerId) {
        super(position);
        this.velocity = velocity;
        this.ownerId = ownerId;
        this.distanceTraveled = 0.0;
        this.hasHit = false;
    }
    
    @Override
    protected void updateState() {
        double deltaTime = TICK_INTERVAL_MS / 1000.0;
        
        double dx = velocity.x * deltaTime;
        double dy = velocity.y * deltaTime;
        
        position.x += dx;
        position.y += dy;
        
        double moveDist = Math.sqrt(dx * dx + dy * dy);
        distanceTraveled += moveDist;
        
        // 범위 초과
        if (distanceTraveled >= MAX_RANGE) {
            markDead();
            return;
        }
        
        // 맵 밖
        if (position.x < -100 || position.x > 900 || 
            position.y < -100 || position.y > 700) {
            markDead();
        }
    }
    
    @Override
    protected void performActions() {
        if (!alive || hasHit) return;
        
        ticksSinceLastCheck++;
        if (ticksSinceLastCheck < CHECK_INTERVAL) {
            return;
        }
        ticksSinceLastCheck = 0;
        
        // 충돌 검사 - 넉넉한 범위로 검색
        double searchRadius = Math.max(COLLISION_RADIUS * 3, 50.0);
        List<PlayerCharacter> nearbyPlayers = 
            GameWorld.getInstance().queryNearbyPlayers(position, searchRadius);
        
        PlayerCharacter hitTarget = null;
        double minDistance = Double.MAX_VALUE;
        
        // 가장 가까운 적 찾기
        for (PlayerCharacter player : nearbyPlayers) {
            // 자기 자신 제외
            if (player.getId().equals(ownerId)) {
                continue;
            }
            
            // 죽은 플레이어 제외
            if (!player.isAlive() || !player.isConnected()) {
                continue;
            }
            
            double distance = position.distanceTo(player.getPosition());
            
            if (distance <= COLLISION_RADIUS && distance < minDistance) {
                hitTarget = player;
                minDistance = distance;
            }
        }
        
        // 충돌 처리
        if (hitTarget != null) {
            // 데미지 메시지 전송
            Message hitMsg = new Message(MessageType.HIT_DAMAGE, this.id);
            hitMsg.put("damage", DAMAGE);
            hitMsg.put("attackerId", ownerId); // 공격자 ID 추가
            
            boolean sent = hitTarget.messageQueue.offer(hitMsg);
            
            if (sent) {
                hasHit = true;
                markDead();
                
                if (debugLog()) {
                    System.out.println("Projectile hit player " + hitTarget.getId() + 
                                     " at distance " + String.format("%.2f", minDistance));
                }
            }
        }
    }
    
    @Override
    protected void handleMessage(Message msg) {
        // 투사체는 메시지를 받지 않음
    }
    
    @Override
    protected boolean shouldReschedule() {
        return alive && !hasHit;
    }
    
    @Override
    protected void onDestroy() {
        // 정리 작업
    }
    
    private boolean debugLog() {
        return false; // 필요시 true로 변경
    }
}