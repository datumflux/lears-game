// NetworkProtocol.java (문서화용)
package network;

/**
 * LEARS 게임 네트워크 프로토콜
 * 
 * === 클라이언트 -> 서버 ===
 * [flags:1byte][dirX:8bytes][dirY:8bytes]
 * 
 * flags 비트:
 *   0x01 (bit 0): moveUp
 *   0x02 (bit 1): moveDown
 *   0x04 (bit 2): moveLeft
 *   0x08 (bit 3): moveRight
 *   0x10 (bit 4): fireProjectile
 *   0x20 (bit 5): coneAttack
 * 
 * === 서버 -> 클라이언트 ===
 * 
 * 메시지 타입 0: 자신의 상태
 * [type:1byte=0][x:8][y:8][dirX:8][dirY:8][health:4][score:4][deaths:4]
 * 
 * 메시지 타입 1: 다른 플레이어들
 * [type:1byte=1][count:4]
 *   [x:8][y:8][dirX:8][dirY:8][health:4] ... (count번 반복)
 * 
 * 메시지 타입 255: 텍스트 메시지
 * [type:1byte=255][text:UTF-8 String]
 */
public class NetworkProtocol {
    // 메시지 타입
    public static final byte MSG_OWN_STATE = 0;
    public static final byte MSG_OTHER_PLAYERS = 1;
    public static final byte MSG_TEXT = (byte) 255;
    
    // 입력 플래그
    public static final byte INPUT_MOVE_UP = 0x01;
    public static final byte INPUT_MOVE_DOWN = 0x02;
    public static final byte INPUT_MOVE_LEFT = 0x04;
    public static final byte INPUT_MOVE_RIGHT = 0x08;
    public static final byte INPUT_FIRE = 0x10;
    public static final byte INPUT_CONE_ATTACK = 0x20;
}