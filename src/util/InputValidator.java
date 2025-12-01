// InputValidator.java
package util;

import gameobject.PlayerInput;

/**
 * 클라이언트 입력 검증 (치트 방지)
 */
public class InputValidator {
    
    private static final double MAX_DIRECTION_ERROR = 0.1;
    private static final double MIN_DIRECTION_LENGTH = 0.9;
    private static final double MAX_DIRECTION_LENGTH = 1.1;
    
    /**
     * 방향 벡터가 정규화되어 있는지 검증
     */
    public static boolean isValidDirection(double x, double y) {
        double length = Math.sqrt(x * x + y * y);
        
        // 길이가 0이면 유효 (방향 없음)
        if (length < 0.01) {
            return true;
        }
        
        // 정규화된 벡터 확인 (길이가 1 근처)
        return length >= MIN_DIRECTION_LENGTH && length <= MAX_DIRECTION_LENGTH;
    }
    
    /**
     * 입력이 유효한지 전체 검증
     */
    public static boolean validateInput(PlayerInput input) {
        if (input == null) {
            return false;
        }
        
        // 방향 벡터 검증
        if (!isValidDirection(input.directionX, input.directionY)) {
            return false;
        }
        
        // NaN, Infinity 체크
        if (Double.isNaN(input.directionX) || Double.isNaN(input.directionY) ||
            Double.isInfinite(input.directionX) || Double.isInfinite(input.directionY)) {
            return false;
        }
        
        return true;
    }
    
    /**
     * 입력을 정규화 (안전한 값으로 보정)
     */
    public static PlayerInput sanitizeInput(PlayerInput input) {
        if (input == null) {
            return new PlayerInput();
        }
        
        // 방향 벡터 정규화
        double length = Math.sqrt(
            input.directionX * input.directionX + 
            input.directionY * input.directionY
        );
        
        if (length > 0.01 && (length < MIN_DIRECTION_LENGTH || length > MAX_DIRECTION_LENGTH)) {
            input.directionX /= length;
            input.directionY /= length;
        } else if (length < 0.01) {
            input.directionX = 1.0;
            input.directionY = 0.0;
        }
        
        // NaN 제거
        if (Double.isNaN(input.directionX)) input.directionX = 1.0;
        if (Double.isNaN(input.directionY)) input.directionY = 0.0;
        
        return input;
    }
}