// PlayerInput.java
package gameobject;

/**
 * 클라이언트로부터 받은 입력 데이터를 담는 클래스
 */
public class PlayerInput {
    // 이동 입력
    public boolean moveUp;
    public boolean moveDown;
    public boolean moveLeft;
    public boolean moveRight;
    
    // 방향 (정규화된 벡터)
    public double directionX;
    public double directionY;
    
    // 액션
    public boolean fireProjectile;
    public boolean coneAttack;
    
    // 타임스탬프 (지연 측정용)
    public long timestamp;
    
    public PlayerInput() {
        this.directionX = 1.0;
        this.directionY = 0.0;
        this.timestamp = System.currentTimeMillis();
    }
    
    /**
     * 입력 복사본 생성
     */
    public PlayerInput copy() {
        PlayerInput copy = new PlayerInput();
        copy.moveUp = this.moveUp;
        copy.moveDown = this.moveDown;
        copy.moveLeft = this.moveLeft;
        copy.moveRight = this.moveRight;
        copy.directionX = this.directionX;
        copy.directionY = this.directionY;
        copy.fireProjectile = this.fireProjectile;
        copy.coneAttack = this.coneAttack;
        copy.timestamp = this.timestamp;
        return copy;
    }
    
    /**
     * 이동 입력이 있는지 확인
     */
    public boolean hasMovementInput() {
        return moveUp || moveDown || moveLeft || moveRight;
    }
    
    /**
     * 액션 입력이 있는지 확인
     */
    public boolean hasActionInput() {
        return fireProjectile || coneAttack;
    }
    
    /**
     * 디버그용 문자열 표현
     */
    @Override
    public String toString() {
        StringBuilder sb = new StringBuilder("PlayerInput{");
        if (moveUp) sb.append("UP ");
        if (moveDown) sb.append("DOWN ");
        if (moveLeft) sb.append("LEFT ");
        if (moveRight) sb.append("RIGHT ");
        sb.append("dir=(").append(String.format("%.2f", directionX))
          .append(",").append(String.format("%.2f", directionY)).append(") ");
        if (fireProjectile) sb.append("FIRE ");
        if (coneAttack) sb.append("CONE ");
        sb.append("}");
        return sb.toString();
    }
}