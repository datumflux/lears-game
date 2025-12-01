// PlayerCharacter.java 수정
package gameobject;

import message.Message;
import message.MessageType;
import network.ClientConnection;
import server.GameWorld;
import util.Vector2D;
import feedback.AdaptiveMessageThrottler;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.UUID;
import java.util.List;
import java.util.Map;
import java.util.HashMap;

public class PlayerCharacter extends GameObject {
    private final ClientConnection client;
    private final Vector2D direction;
    private final AtomicInteger health;
    private final AtomicInteger score;
    private final AtomicInteger deathCount;
    
    // 무적 시간 (리스폰 후)
    private volatile long invulnerableUntil = 0;
    private static final long INVULNERABLE_TIME_MS = 2000; // 2초
    
    // 죽음 처리 플래그
    private final AtomicBoolean isDying = new AtomicBoolean(false);
    
    private volatile int lastGridX = -1;
    private volatile int lastGridY = -1;
    private static final int GRID_SIZE = 50;
    
    private static final double MOVEMENT_SPEED = 50.0;
    private static final double PROJECTILE_SPEED = 100.0;
    private static final int INITIAL_HEALTH = 100;
    
    private long lastProjectileTime = 0;
    private long lastConeAttackTime = 0;
    private static final long PROJECTILE_COOLDOWN_MS = 500;
    private static final long CONE_COOLDOWN_MS = 2000;
    
    private long lastActivityTime;
    private static final long TIMEOUT_MS = 30000;
    
    private long lastStateSendTime = 0;
    private static final long STATE_SEND_INTERVAL_MS = 100;

    // 메시지 전송 카운터 (통계용)
    private long ownStateMessagesSent = 0;
    private long nearbyPlayerMessagesSent = 0;
    
    public PlayerCharacter(Vector2D position, ClientConnection client) {
        super(position);
        this.client = client;
        this.direction = new Vector2D(1, 0);
        this.health = new AtomicInteger(INITIAL_HEALTH);
        this.score = new AtomicInteger(0);
        this.deathCount = new AtomicInteger(0);
        this.lastActivityTime = System.currentTimeMillis();
        
        updateGridPosition();
    }
    
    @Override
    protected void updateState() {
        if (!client.isConnected()) {
            markDead();
            return;
        }
        
        if (System.currentTimeMillis() - lastActivityTime > TIMEOUT_MS) {
            System.out.println("Player " + id + " timed out");
            markDead();
            return;
        }
        
        PlayerInput input = client.pollInput();
        if (input == null) return;

        // 클라이언트 입력 메트릭 기록
        metrics.PerformanceMetricsLogger metricsLogger =
            metrics.PerformanceMetricsLogger.getInstance();
        if (metricsLogger != null) {
            metricsLogger.recordClientInput("MOVE");
        }

        lastActivityTime = System.currentTimeMillis();
        
        double oldX = position.x;
        double oldY = position.y;
        
        double deltaTime = TICK_INTERVAL_MS / 1000.0;
        
        if (input.moveUp) {
            position.y -= MOVEMENT_SPEED * deltaTime;
        }
        if (input.moveDown) {
            position.y += MOVEMENT_SPEED * deltaTime;
        }
        if (input.moveLeft) {
            position.x -= MOVEMENT_SPEED * deltaTime;
        }
        if (input.moveRight) {
            position.x += MOVEMENT_SPEED * deltaTime;
        }
        
        if (input.directionX != 0 || input.directionY != 0) {
            direction.x = input.directionX;
            direction.y = input.directionY;
            Vector2D normalized = direction.normalize();
            direction.x = normalized.x;
            direction.y = normalized.y;
        }
        
        clampToWorldBounds();
        
        if (oldX != position.x || oldY != position.y) {
            updateSpatialGridPosition();
        }
        
        simulateSyntheticLoad();
    }
    
    @Override
    protected void performActions() {
        if (!client.isConnected()) {
            markDead();
            return;
        }

        PlayerInput input = client.getLastInput();
        if (input == null) return;

        // 메트릭 로거 가져오기
        metrics.PerformanceMetricsLogger metricsLogger =
            metrics.PerformanceMetricsLogger.getInstance();

        long currentTime = System.currentTimeMillis();
        
        if (input.fireProjectile &&
            currentTime - lastProjectileTime >= PROJECTILE_COOLDOWN_MS) {
            fireProjectile();
            lastProjectileTime = currentTime;

            // 투사체 발사 메트릭 기록
            if (metricsLogger != null) {
                metricsLogger.recordProjectileShot();
                metricsLogger.recordClientInput("SHOOT");
            }
        }

        if (input.coneAttack &&
            currentTime - lastConeAttackTime >= CONE_COOLDOWN_MS) {
            performConeAttack();
            lastConeAttackTime = currentTime;

            // 특수 공격 메트릭 기록
            if (metricsLogger != null) {
                metricsLogger.recordConeAttack();
                metricsLogger.recordClientInput("CONE");
            }
        }
        
        // 동적 메시지 전송 간격 사용
        GameWorld world = GameWorld.getInstance();
        AdaptiveMessageThrottler throttler = world.getMessageThrottler();
        double currentLoad = world.getCurrentLoadScore();

        long dynamicInterval = throttler.getAdaptiveInterval(
            feedback.MessageImpactTracker.MessageType.OWN_STATE,
            currentLoad
        );

        if (currentTime - lastStateSendTime >= dynamicInterval) {
            sendStateToClient(throttler, currentLoad);
            lastStateSendTime = currentTime;
        }
    }
    
    private void fireProjectile() {
        Vector2D spawnPos = position.copy();
        Vector2D velocity = direction.multiply(PROJECTILE_SPEED);

        Projectile projectile = new Projectile(spawnPos, velocity, this.id);

        GameWorld world = GameWorld.getInstance();
        world.addGameObject(projectile);
        world.scheduleTask(projectile, 0);

        // 발사체 생성 메시지 기록
        world.getMessageThrottler().recordMessageSent(
            feedback.MessageImpactTracker.MessageType.PROJECTILE_FIRED, 1
        );
    }
    
    private void performConeAttack() {
        ConeAttack attack = new ConeAttack(
            position.copy(),
            direction.copy(),
            this.id
        );

        GameWorld world = GameWorld.getInstance();
        world.scheduleTask(attack, 0);

        // 범위 공격 메시지 기록
        world.getMessageThrottler().recordMessageSent(
            feedback.MessageImpactTracker.MessageType.CONE_ATTACK, 1
        );
    }
    
    @Override
    protected void handleMessage(Message msg) {
        switch (msg.getType()) {
            case HIT_DAMAGE:
                handleDamage(msg);
                break;
                
            case KILL_CONFIRMED:
                score.incrementAndGet();
                break;
                
            case ATTACK_RESULT:
                int hitCount = msg.getInt("hitCount");
                // UI 업데이트 등
                break;
        }
    }
    
    /**
     * 데미지 처리 개선
     */
    private void handleDamage(Message msg) {
        // 이미 죽는 중이면 무시
        if (isDying.get()) {
            return;
        }

        // 무적 시간 체크
        if (System.currentTimeMillis() < invulnerableUntil) {
            return;
        }

        int damage = msg.getInt("damage");
        UUID attackerId = (UUID) msg.get("attackerId");

        // 자기 자신의 공격은 무시 (안전장치)
        if (attackerId != null && attackerId.equals(this.id)) {
            return;
        }

        // 원자적으로 체력 감소
        int newHealth = health.addAndGet(-damage);

        // 데미지 메시지 기록
        GameWorld.getInstance().getMessageThrottler().recordMessageSent(
            feedback.MessageImpactTracker.MessageType.DAMAGE_DEALT, 1
        );

        // 데미지 이벤트 메트릭 기록
        metrics.PerformanceMetricsLogger metricsLogger =
            metrics.PerformanceMetricsLogger.getInstance();
        if (metricsLogger != null) {
            metricsLogger.recordDamageEvent();
        }

        // 죽음 처리
        if (newHealth <= 0 && isDying.compareAndSet(false, true)) {
            // 체력을 0으로 고정
            health.set(0);

            // 킬 처리
            handleDeath(attackerId);

            // 플레이어 사망 메시지 기록
            GameWorld.getInstance().getMessageThrottler().recordMessageSent(
                feedback.MessageImpactTracker.MessageType.PLAYER_DEATH, 1
            );

            // 사망 이벤트 메트릭 기록
            if (metricsLogger != null) {
                metricsLogger.recordDeathEvent();
            }

            // 리스폰
            GameWorld.getInstance().scheduleTask(() -> {
                respawn();
                isDying.set(false);
            }, 1000); // 1초 후 리스폰
        }
    }
    
    private void handleDeath(UUID killerId) {
        deathCount.incrementAndGet();
        
        if (killerId != null) {
            GameObject killer = GameWorld.getInstance().findObject(killerId);
            if (killer != null && killer.isAlive()) {
                Message killMsg = new Message(MessageType.KILL_CONFIRMED, this.id);
                killer.messageQueue.offer(killMsg);
            }
        }
    }
    
    private void respawn() {
        int oldGridX = lastGridX;
        int oldGridY = lastGridY;
        
        // 랜덤 위치
        position.x = Math.random() * 800;
        position.y = Math.random() * 600;
        
        // 체력 회복
        health.set(INITIAL_HEALTH);
        
        // 무적 시간 설정
        invulnerableUntil = System.currentTimeMillis() + INVULNERABLE_TIME_MS;
        
        // 그리드 업데이트
        int newGridX = (int)(position.x / GRID_SIZE);
        int newGridY = (int)(position.y / GRID_SIZE);
        
        GameWorld.getInstance().updatePlayerGridPosition(
            this, oldGridX, oldGridY, newGridX, newGridY
        );
        
        lastGridX = newGridX;
        lastGridY = newGridY;
        
        // System.out.println("Player " + id + " respawned at (" + (int)position.x + ", " + (int)position.y + ")");
    }
    
    private void updateSpatialGridPosition() {
        int currentGridX = (int)(position.x / GRID_SIZE);
        int currentGridY = (int)(position.y / GRID_SIZE);
        
        if (currentGridX != lastGridX || currentGridY != lastGridY) {
            GameWorld.getInstance().updatePlayerGridPosition(
                this, lastGridX, lastGridY, currentGridX, currentGridY
            );
            
            lastGridX = currentGridX;
            lastGridY = currentGridY;
        }
    }
    
    private void updateGridPosition() {
        lastGridX = (int)(position.x / GRID_SIZE);
        lastGridY = (int)(position.y / GRID_SIZE);
    }
    
    private void clampToWorldBounds() {
        if (position.x < 0) position.x = 0;
        if (position.x > 800) position.x = 800;
        if (position.y < 0) position.y = 0;
        if (position.y > 600) position.y = 600;
    }
    
    private void simulateSyntheticLoad() {
        double sum = 0;
        for (int i = 0; i < 1000; i++) {
            sum += Math.sqrt(i) * Math.sin(i);
        }
    }
    
    private void sendStateToClient(AdaptiveMessageThrottler throttler, double currentLoad) {
        if (!client.isConnected()) return;

        // 메트릭 로거 가져오기
        metrics.PerformanceMetricsLogger metricsLogger =
            metrics.PerformanceMetricsLogger.getInstance();

        // 상태 업데이트 시도 기록
        if (metricsLogger != null) {
            metricsLogger.recordStateUpdateAttempt();
        }

        try {
            // OWN_STATE 메시지 전송 제어
            if (throttler.requestTransmission(
                feedback.MessageImpactTracker.MessageType.OWN_STATE, currentLoad)) {

                client.sendOwnState(
                    position.x, position.y,
                    direction.x, direction.y,
                    health.get(), score.get(), deathCount.get()
                );
                ownStateMessagesSent++;

                // 상태 업데이트 성공 기록
                if (metricsLogger != null) {
                    metricsLogger.recordStateUpdateSuccess();
                }
            } else {
                // 상태 업데이트 억제 기록
                if (metricsLogger != null) {
                    metricsLogger.recordStateUpdateThrottled();
                }
            }

            // NEARBY_PLAYERS 메시지 전송 제어
            double viewDistance = 500.0;
            List<PlayerCharacter> nearbyPlayers =
                GameWorld.getInstance().queryNearbyPlayers(position, viewDistance);

            nearbyPlayers.removeIf(p -> p.getId().equals(this.id));

            // 시야 내 플레이어 수 기록
            if (metricsLogger != null) {
                metricsLogger.recordNearbyPlayersCount(nearbyPlayers.size());
            }

            // 부하 상황에 따라 전송할 플레이어 수 동적 조정
            int allowedPlayers = throttler.getAllowedBatchSize(
                feedback.MessageImpactTracker.MessageType.NEARBY_PLAYERS,
                nearbyPlayers.size(),
                currentLoad
            );

            if (nearbyPlayers.size() > allowedPlayers) {
                // 거리 순으로 정렬하여 가까운 플레이어만 전송
                // 현재 위치 스냅샷과 각 플레이어 위치 스냅샷을 사용하여 일관된 비교 보장
                final Vector2D currentPos = position.copy();

                // 각 플레이어의 위치를 미리 계산하여 Map에 저장 (동시성 문제 방지)
                final Map<UUID, Double> distanceCache = new HashMap<>();
                for (PlayerCharacter p : nearbyPlayers) {
                    if (p != null && p.getPosition() != null) {
                        double dist = currentPos.distanceTo(p.getPosition());
                        distanceCache.put(p.getId(), dist);
                    }
                }

                nearbyPlayers.sort((p1, p2) -> {
                    if (p1 == null || p2 == null) return 0;

                    Double d1 = distanceCache.get(p1.getId());
                    Double d2 = distanceCache.get(p2.getId());

                    if (d1 == null) d1 = Double.MAX_VALUE;
                    if (d2 == null) d2 = Double.MAX_VALUE;

                    int cmp = Double.compare(d1, d2);
                    // 동일 거리일 경우 UUID로 안정적 정렬
                    if (cmp == 0) {
                        return p1.getId().compareTo(p2.getId());
                    }
                    return cmp;
                });
                nearbyPlayers = nearbyPlayers.subList(0, allowedPlayers);
            }

            if (throttler.requestTransmission(
                feedback.MessageImpactTracker.MessageType.NEARBY_PLAYERS, currentLoad)) {

                client.sendNearbyPlayers(nearbyPlayers);
                nearbyPlayerMessagesSent++;

                // 실제 전송된 플레이어 수 기록 (적응형 필터링 후)
                if (metricsLogger != null) {
                    metricsLogger.recordTransmittedPlayersCount(nearbyPlayers.size());
                }
            } else {
                // 전송이 차단된 경우 0명 전송으로 기록
                if (metricsLogger != null) {
                    metricsLogger.recordTransmittedPlayersCount(0);
                }
            }

        } catch (Exception e) {
            System.err.println("Error sending state: " + e.getMessage());
        }
    }
    
    @Override
    protected boolean shouldReschedule() {
        return alive && client.isConnected();
    }
    
    @Override
    protected void onDestroy() {
        System.out.println("Player " + id + " destroyed. Score: " + score.get());
        
        if (lastGridX >= 0 && lastGridY >= 0) {
            GameWorld.getInstance().removePlayerFromGrid(this, lastGridX, lastGridY);
        }
        
        disconnect();
    }
    
    public void disconnect() {
        client.close();
    }
    
    public boolean isConnected() {
        return client.isConnected();
    }
    
    public int getHealth() { return health.get(); }
    public int getScore() { return score.get(); }
    public Vector2D getDirection() { return direction; }
    public int getLastGridX() { return lastGridX; }
    public int getLastGridY() { return lastGridY; }
    public boolean isInvulnerable() { 
        return System.currentTimeMillis() < invulnerableUntil; 
    }
}