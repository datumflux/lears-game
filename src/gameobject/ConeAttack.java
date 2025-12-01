// ConeAttack.java
package gameobject;

import message.Message;
import message.MessageType;
import server.GameWorld;
import util.Vector2D;
import java.util.UUID;
import java.util.List;
import java.util.HashSet;
import java.util.Set;

public class ConeAttack extends GameObject {
    private final Vector2D direction;
    private final UUID attackerId;
    private boolean executed = false;
    
    private static final double CONE_RANGE = 100.0;
    private static final double CONE_ANGLE = Math.PI / 3; // 60도
    private static final int DAMAGE = 30;
    
    public ConeAttack(Vector2D position, Vector2D direction, UUID attackerId) {
        super(position);
        this.direction = direction;
        this.attackerId = attackerId;
    }
    
    @Override
    protected void updateState() {
        // One-shot이므로 상태 업데이트 없음
    }
    
    @Override
    protected void performActions() {
        if (executed) return;
        executed = true;
        
        // 공격자 확인
        GameObject attackerObj = GameWorld.getInstance().findObject(attackerId);
        if (attackerObj == null || !attackerObj.isAlive()) {
            markDead();
            return;
        }
        
        // 범위 내 플레이어 찾기
        List<PlayerCharacter> targets = 
            GameWorld.getInstance().queryPlayersInCone(
                position, direction, CONE_ANGLE, CONE_RANGE
            );
        
        // 히트한 플레이어 추적 (중복 방지)
        Set<UUID> hitPlayers = new HashSet<>();
        int hitCount = 0;
        
        for (PlayerCharacter target : targets) {
            // 자기 자신 제외
            if (target.getId().equals(attackerId)) {
                continue;
            }
            
            // 죽은 플레이어 제외
            if (!target.isAlive() || !target.isConnected()) {
                continue;
            }
            
            // 이미 맞은 플레이어 제외 (중복 방지)
            if (hitPlayers.contains(target.getId())) {
                continue;
            }
            
            // 데미지 적용
            Message hitMsg = new Message(MessageType.HIT_DAMAGE, this.id);
            hitMsg.put("damage", DAMAGE);
            hitMsg.put("attackerId", attackerId);
            
            boolean sent = target.messageQueue.offer(hitMsg);
            
            if (sent) {
                hitPlayers.add(target.getId());
                hitCount++;
            }
        }
        
        // 공격자에게 결과 통보
        if (attackerObj.isAlive()) {
            Message resultMsg = new Message(MessageType.ATTACK_RESULT, this.id);
            resultMsg.put("hitCount", hitCount);
            attackerObj.messageQueue.offer(resultMsg);
        }
        
        if (debugLog() && hitCount > 0) {
            System.out.println("ConeAttack hit " + hitCount + " players");
        }
        
        markDead();
    }
    
    @Override
    protected void handleMessage(Message msg) {
        // 메시지 받지 않음
    }
    
    @Override
    protected boolean shouldReschedule() {
        return false; // One-shot
    }
    
    @Override
    protected void onDestroy() {
        // 정리 작업
    }
    
    private boolean debugLog() {
        return false;
    }
}