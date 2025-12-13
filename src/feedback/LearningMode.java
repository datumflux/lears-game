// LearningMode.java
package feedback;

/**
 * 학습 모드 열거형
 *
 * OFF: 학습 없음, 모든 메시지 전송 (기준선)
 * REGRESSION: 선형 회귀 기반 단순 제어
 * ON: 역전파 기반 적응형 학습
 */
public enum LearningMode {
    OFF,        // 학습 비활성화 (100% 전송)
    REGRESSION, // 회귀 기반 간단한 throttling
    ON;         // 역전파 학습 활성화

    /**
     * 문자열로부터 LearningMode 파싱
     * @param str "OFF", "REGRESSION", "ON", 또는 "true"/"false" (하위 호환)
     * @return 해당하는 LearningMode
     */
    public static LearningMode fromString(String str) {
        if (str == null || str.isEmpty()) {
            return ON; // 기본값
        }

        String upper = str.toUpperCase();

        // 하위 호환성: boolean 문자열 지원
        if ("TRUE".equals(upper)) {
            return ON;
        } else if ("FALSE".equals(upper)) {
            return OFF;
        }

        // 정규 모드 파싱
        try {
            return valueOf(upper);
        } catch (IllegalArgumentException e) {
            System.err.println("Invalid learning mode: " + str + ". Using default (ON).");
            return ON;
        }
    }

    @Override
    public String toString() {
        return name();
    }
}
