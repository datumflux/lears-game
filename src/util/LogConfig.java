// LogConfig.java
package util;

/**
 * 로그 출력 제어를 위한 전역 설정
 */
public class LogConfig {

    // 디버그 로그 플래그
    public static volatile boolean DEBUG_CONNECTION = false;      // 클라이언트 연결 디버그
    public static volatile boolean DEBUG_GAME_OBJECT = false;     // GameObject 추가/제거 디버그
    public static volatile boolean DEBUG_TASK_SCHEDULE = false;   // 태스크 스케줄링 디버그
    public static volatile boolean DEBUG_LOAD_CALC = false;       // 부하 계산 디버그
    public static volatile boolean DEBUG_METRICS = false;         // 메트릭 수집 디버그
    public static volatile boolean DEBUG_INTERVAL = false;        // 메시지 전송 간격 디버그
    public static volatile boolean DEBUG_AVG_INTERVAL = false;    // 평균 메시지 간격 디버그

    // 일반 로그 플래그
    public static volatile boolean LOG_CONNECTION = false;        // 플레이어 연결/해제 로그
    public static volatile boolean LOG_CLEANUP = false;           // 클린업 로그
    public static volatile boolean LOG_STATS = false;             // 통계 출력 (10초마다)
    public static volatile boolean LOG_THROTTLER_STATS = false;   // 메시지 스로틀러 통계 (5초마다)

    // 시스템 로그 플래그 (항상 출력되어야 하는 중요 정보)
    public static volatile boolean LOG_SERVER_START = true;       // 서버 시작 정보
    public static volatile boolean LOG_SERVER_SHUTDOWN = true;    // 서버 종료 정보
    public static volatile boolean LOG_ERRORS = true;             // 에러 로그
    public static volatile boolean LOG_WARNINGS = true;           // 경고 로그

    /**
     * 모든 디버그 로그 활성화
     */
    public static void enableAllDebug() {
        DEBUG_CONNECTION = true;
        DEBUG_GAME_OBJECT = true;
        DEBUG_TASK_SCHEDULE = true;
        DEBUG_LOAD_CALC = true;
        DEBUG_METRICS = true;
        DEBUG_INTERVAL = true;
        DEBUG_AVG_INTERVAL = true;
    }

    /**
     * 모든 디버그 로그 비활성화
     */
    public static void disableAllDebug() {
        DEBUG_CONNECTION = false;
        DEBUG_GAME_OBJECT = false;
        DEBUG_TASK_SCHEDULE = false;
        DEBUG_LOAD_CALC = false;
        DEBUG_METRICS = false;
        DEBUG_INTERVAL = false;
        DEBUG_AVG_INTERVAL = false;
    }

    /**
     * 모든 일반 로그 활성화
     */
    public static void enableAllLogs() {
        LOG_CONNECTION = true;
        LOG_CLEANUP = true;
        LOG_STATS = true;
        LOG_THROTTLER_STATS = true;
    }

    /**
     * 모든 일반 로그 비활성화
     */
    public static void disableAllLogs() {
        LOG_CONNECTION = false;
        LOG_CLEANUP = false;
        LOG_STATS = false;
        LOG_THROTTLER_STATS = false;
    }

    /**
     * 완전 조용 모드 (시스템 로그만)
     */
    public static void setSilentMode() {
        disableAllDebug();
        disableAllLogs();
    }

    /**
     * 상세 모드 (모든 로그 활성화)
     */
    public static void setVerboseMode() {
        enableAllDebug();
        enableAllLogs();
    }

    /**
     * 환경 변수 또는 시스템 프로퍼티로부터 설정 로드
     */
    public static void loadFromSystemProperties() {
        // 예: java -DLOG_VERBOSE=true ...
        String verbose = System.getProperty("LOG_VERBOSE");
        if ("true".equalsIgnoreCase(verbose)) {
            setVerboseMode();
            return;
        }

        String silent = System.getProperty("LOG_SILENT");
        if ("true".equalsIgnoreCase(silent)) {
            setSilentMode();
            return;
        }

        // 개별 플래그 설정
        DEBUG_CONNECTION = Boolean.getBoolean("DEBUG_CONNECTION");
        DEBUG_GAME_OBJECT = Boolean.getBoolean("DEBUG_GAME_OBJECT");
        DEBUG_TASK_SCHEDULE = Boolean.getBoolean("DEBUG_TASK_SCHEDULE");
        DEBUG_LOAD_CALC = Boolean.getBoolean("DEBUG_LOAD_CALC");
        DEBUG_METRICS = Boolean.getBoolean("DEBUG_METRICS");
        DEBUG_INTERVAL = Boolean.getBoolean("DEBUG_INTERVAL");
        DEBUG_AVG_INTERVAL = Boolean.getBoolean("DEBUG_AVG_INTERVAL");

        LOG_CONNECTION = Boolean.getBoolean("LOG_CONNECTION");
        LOG_CLEANUP = Boolean.getBoolean("LOG_CLEANUP");
        LOG_STATS = Boolean.getBoolean("LOG_STATS");
        LOG_THROTTLER_STATS = Boolean.getBoolean("LOG_THROTTLER_STATS");
    }

    /**
     * 현재 설정 출력
     */
    public static void printConfig() {
        System.out.println("=== Log Configuration ===");
        System.out.println("Debug Logs:");
        System.out.println("  Connection      : " + DEBUG_CONNECTION);
        System.out.println("  GameObject      : " + DEBUG_GAME_OBJECT);
        System.out.println("  Task Schedule   : " + DEBUG_TASK_SCHEDULE);
        System.out.println("  Load Calc       : " + DEBUG_LOAD_CALC);
        System.out.println("  Metrics         : " + DEBUG_METRICS);
        System.out.println("  Interval        : " + DEBUG_INTERVAL);
        System.out.println("  Avg Interval    : " + DEBUG_AVG_INTERVAL);
        System.out.println("\nGeneral Logs:");
        System.out.println("  Connection      : " + LOG_CONNECTION);
        System.out.println("  Cleanup         : " + LOG_CLEANUP);
        System.out.println("  Stats (10s)     : " + LOG_STATS);
        System.out.println("  Throttler (5s)  : " + LOG_THROTTLER_STATS);
        System.out.println("\nSystem Logs:");
        System.out.println("  Server Start    : " + LOG_SERVER_START);
        System.out.println("  Server Shutdown : " + LOG_SERVER_SHUTDOWN);
        System.out.println("  Errors          : " + LOG_ERRORS);
        System.out.println("  Warnings        : " + LOG_WARNINGS);
        System.out.println("========================\n");
    }
}
