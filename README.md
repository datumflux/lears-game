# AFLL 성능 검증 프로젝트

## 프로젝트 개요

본 프로젝트는 **"AFLL: MMO 게임 서버의 순환 인과관계 학습 기반 실시간 부하 안정화"** 논문의 핵심 아이디어를 실험적으로 검증하기 위한 구현체입니다.

### 📚 연구 배경

**기반 아키텍처**: 
- **LEARS: A Lockless, Relaxed-Atomicity State Model for Parallel Execution of a Game Server Partition**
  - Lock-free 병렬 실행 모델 기반 게임 서버 구현
  - Relaxed Atomicity를 통한 고성능 파티션 처리
  - 높은 동시성 지원을 위한 기반 플랫폼 제공

**제안 기법**:
- **AFLL (Adaptive Feedback Loop Learning): MMO 게임 서버의 순환 인과관계 학습 기반 실시간 부하 안정화**
  - LEARS 서버에 역전파 학습 메커니즘 추가
  - 메시지 타입별 부하 기여도 학습 및 적응형 스로틀링
  - 실시간 피드백 루프를 통한 서버 부하 안정화

### 🎯 연구 목적

LEARS 아키텍처로 구현된 기본 게임 서버에 **AFLL 기법을 적용했을 때와 적용하지 않았을 때의 성능 차이를 정량적으로 비교**하여, AFLL의 효과를 실험적으로 입증합니다.

### 🔬 실험 설계

**독립 변수**: AFLL 학습 모드 활성화 여부 (ON/OFF)

**종속 변수**:
- **처리량 (Throughput)**: 초당 처리 메시지 수 (TPS)
- **응답 지연 (Latency)**: 평균/최소/최대 응답 시간
- **부하 안정성 (Stability)**: CPU/메모리 사용률의 표준편차
- **확장성 (Scalability)**: 동시 접속자 수 증가에 따른 성능 변화

**통제 변수**: 
- 서버 하드웨어 사양
- 스레드 풀 크기
- 네트워크 환경
- 부하 테스트 시나리오 (동일한 클라이언트 수, 동일한 테스트 시간)

**가설**:
> "AFLL을 적용한 서버(Learning ON)는 미적용 서버(Learning OFF)에 비해 동일한 부하 조건에서 **더 높은 TPS, 더 낮은 응답 지연, 더 안정적인 리소스 사용률**을 보인다."

## 시스템 아키텍처

### 1. LEARS 기반 서버 구현 (베이스라인)
**목적**: 고성능 병렬 처리 게임 서버 플랫폼 제공

- **Lock-free 병렬 실행**: 동기화 오버헤드 최소화, CAS 연산 활용
- **ThreadPoolManager**: 동적 스레드 풀 기반 작업 분산
- **Relaxed Atomicity**: 완벽한 일관성 대신 성능 우선 (게임 특성상 허용)
- **공간 분할 그리드**: 충돌 감지 최적화를 위한 파티셔닝

### 2. AFLL 시스템 (제안 기법) - 실험군
**목적**: 메시지 전송 패턴 학습을 통한 부하 안정화

AFLL은 **AdaptiveMessageThrottler** 클래스에 통합 구현되어 있으며, 다음 3단계 최적화 기법을 적용합니다:

**Phase 1 - 예측 캐싱 (Predictive Caching)**:
- 학습된 가중치를 기반으로 메시지 전송 여부를 **사전 예측**
- 현재 부하 상태와 메시지 타입별 가중치로 전송 가능 여부 판단
- 불필요한 메시지 생성 및 직렬화 작업을 **사전 차단**하여 CPU 절감
- 실시간 의사결정으로 즉각적인 부하 대응

**Phase 2 - 증분 통계 캐시 (Incremental Statistics Cache)**:
- 메시지 전송/차단 시점마다 시스템 부하를 **증분적으로** 수집
- MessageImpactTracker가 순환 버퍼에 시계열 데이터 저장
- 메시지 타입과 부하의 순환 인과관계 추적
- 백그라운드 학습을 위한 통계 데이터 제공

**Phase 3 - 역전파 학습 (Backpropagation Learning)**:
- BackpropagationEngine이 주기적으로(1초마다) 백그라운드에서 학습 실행
- Phase 2에서 수집한 증분 통계로 메시지 타입별 부하 기여도 학습
- 역전파 알고리즘으로 가중치 업데이트 (Gradient Descent)
- 학습된 가중치를 Phase 1의 예측 캐싱에 반영하여 순환

### 3. 성능 측정 시스템
**목적**: 객관적 성능 비교 데이터 수집

- **PerformanceMetricsLogger**: CPU, 메모리, 네트워크 처리량 실시간 추적 및 CSV 저장
- **EnhancedLoadTestClient**: 표준화된 부하 생성 및 상세 메트릭 수집
- **비교 분석**: Learning ON vs OFF 모드 간 성능 차이 정량화

## 시스템 요구사항

- **Java**: 11 이상
- **운영체제**: Windows (batch files), Linux/Mac (bash 스크립트 필요시 별도 작성)
- **메모리**: 최소 2GB RAM 권장

---

## 실행 방법 상세

### 0. 빌드

```bash
build.bat
```

- Java 11 이상 필요
- 모든 소스 파일 컴파일 후 `bin/` 디렉토리에 저장
- `logs/` 디렉토리 자동 생성

---

### 1. 게임 서버 실행

```bash
run-server.bat [THREADS] [PORT] [LEARNING_MODE]
```

**매개변수:**
- `THREADS`: 스레드 풀 크기 (기본값: 48)
  - 권장값: CPU 코어 수 × 2 ~ 4

- `PORT`: 서버 포트 (기본값: 8080)

- `LEARNING_MODE`: **AFLL 활성화 여부** (기본값: false)
  - `false`: **베이스라인 (LEARS만 사용)** - 대조군
  - `true`: **AFLL 적용 (LEARS + AFLL)** - 실험군

**실행 예시:**
```bash
# 베이스라인 측정 (AFLL 미적용)
run-server.bat 48 8080 false

# AFLL 성능 측정 (AFLL 적용)
run-server.bat 48 8080 true
```

**⚠️ 실험 시 주의사항**:
- 베이스라인과 AFLL 테스트는 **동일한 하드웨어**에서 수행
- 각 테스트 간 서버 **재시작** 필수
- **다른 프로세스 종료**로 환경 통제

**서버 메트릭 자동 수집** (1초마다):
서버는 실행 중 자동으로 `logs/metrics_*.csv` 파일에 다음 메트릭을 기록합니다:
- **시스템 리소스**: CPU 시간, 메모리 사용률, GC 통계
- **스레드 풀**: 큐 크기, 활성 스레드 수, 스레드 활용률
- **게임 상태**: 활성 플레이어 수, 게임 오브젝트 수
- **메시지 통계**: 전송/차단 메시지 수, 차단율, 평균 전송 간격
- **학습 데이터** (AFLL ON 시): 메시지 타입별 가중치, 전송 간격, 차단/전송 횟수
- **게임 활동**: 클라이언트 입력, 공격 이벤트, 데미지/사망 이벤트

---

### 2. 게임 클라이언트 실행 (GUI)

```bash
run-client.bat [HOST] [PORT]
```

**매개변수:**
- `HOST`: 서버 주소 (기본값: localhost)
- `PORT`: 서버 포트 (기본값: 8080)

**실행 예시:**
```bash
# 로컬 서버 접속
run-client.bat

# 원격 서버 접속
run-client.bat 192.168.1.100 8080
```

**클라이언트 조작법:**
- **이동**: W, A, S, D 키 (또는 방향키 ↑↓←→)
- **투사체 발사**: 마우스 좌클릭 (Projectile)
- **광역 공격**: 스페이스바 (Cone Attack)
- **마우스 이동**: 조준 방향 제어
- **디버그 모드**: F3 키로 토글
- **게임 종료**: ESC 키

**화면 정보:**
- 좌측 상단: 체력(HP), 점수(Score), 사망 횟수(Deaths)
- 우측 상단: FPS 및 네트워크 지연(Latency)

---

### 3. 부하 테스트 실행 (성능 측정)

```bash
run-loadtest.bat [CLIENTS] [HOST] [PORT] [LOG_FILE] [DURATION_SECONDS]
```

**매개변수:**
- `CLIENTS`: 동시 접속 클라이언트 수 (기본값: 100)
- `HOST`: 서버 주소 (기본값: localhost)
- `PORT`: 서버 포트 (기본값: 8080)
- `LOG_FILE`: 결과 저장 CSV 파일 (기본값: ./logs/client_test.log)
- `DURATION_SECONDS`: 테스트 지속 시간 (기본값: 120초)

**실험 프로토콜 예시:**
```bash
# === 실험 1: 베이스라인 측정 (AFLL OFF) ===
# 서버 시작: run-server.bat 48 8080 false
run-loadtest.bat 100 localhost 8080 ./logs/baseline_100.csv 120
run-loadtest.bat 200 localhost 8080 ./logs/baseline_200.csv 120
run-loadtest.bat 500 localhost 8080 ./logs/baseline_500.csv 120

# === 실험 2: AFLL 적용 측정 (AFLL ON) ===
# 서버 재시작: run-server.bat 48 8080 true
run-loadtest.bat 100 localhost 8080 ./logs/afll_100.csv 120
run-loadtest.bat 200 localhost 8080 ./logs/afll_200.csv 120
run-loadtest.bat 500 localhost 8080 ./logs/afll_500.csv 120
```

**클라이언트 부하 테스트 메트릭** (1초마다 CSV에 기록):
- **클라이언트 상태**: 활성 클라이언트 수
- **입력 통계**: 총 입력 수, 이동/발사/광역공격 입력 수
- **메시지 수신**: 총 메시지 수, 자신의 상태 메시지, 주변 플레이어 메시지
- **네트워크**: 평균 시야 범위 내 플레이어 수, 메시지 수신율(%), 평균 지연 시간(ms)

---

## 실험 방법 (Performance Comparison)

### 실험 환경 설정

#### Step 1: 베이스라인 측정 (LEARS Only - 대조군)
**목적**: AFLL 미적용 시 기본 성능 측정

```bash
# AFLL 학습 비활성화 (LEARS만 사용)
run-server.bat 48 8080 false

# 부하 테스트 수행 (100, 200, 500 클라이언트)
run-loadtest.bat 100 localhost 8080 ./logs/baseline_100.csv 120
run-loadtest.bat 200 localhost 8080 ./logs/baseline_200.csv 120
run-loadtest.bat 500 localhost 8080 ./logs/baseline_500.csv 120
```

**측정 항목**:
- TPS (Transactions Per Second)
- 평균/최소/최대 응답 지연
- CPU/메모리 사용률 및 표준편차
- 패킷 드롭률

#### Step 2: AFLL 적용 측정 (LEARS + AFLL - 실험군)
**목적**: AFLL 적용 시 성능 개선 검증

```bash
# AFLL 학습 활성화
run-server.bat 48 8080 true

# 동일한 부하 조건으로 테스트
run-loadtest.bat 100 localhost 8080 ./logs/afll_100.csv 120
run-loadtest.bat 200 localhost 8080 ./logs/afll_200.csv 120
run-loadtest.bat 500 localhost 8080 ./logs/afll_500.csv 120
```

**측정 항목**: (베이스라인과 동일)

#### Step 3: 확장성 테스트 (대규모 동시 접속)
**목적**: 고부하 상황에서 AFLL의 효과 검증

```bash
# 베이스라인 (AFLL OFF)
run-server.bat 128 8080 false
run-loadtest.bat 1000 localhost 8080 ./logs/baseline_1000.csv 300

# AFLL 적용 (AFLL ON)
run-server.bat 128 8080 true
run-loadtest.bat 1000 localhost 8080 ./logs/afll_1000.csv 300
```

### 성능 비교 분석

#### 예상 결과 (가설 검증)

| 메트릭 | 베이스라인 (LEARS Only) | AFLL 적용 (LEARS + AFLL) | 개선 목표 |
|--------|------------------------|--------------------------|-----------|
| **TPS** | 기준값 | 기준값 + 15~30% | 학습 기반 최적화 |
| **평균 지연** | 기준값 | 기준값 - 20~40% | 스로틀링 효과 |
| **CPU 표준편차** | 높음 | -30~50% 감소 | 부하 안정화 |
| **메모리 표준편차** | 높음 | -25~45% 감소 | 부하 안정화 |
| **패킷 드롭** | 높음 | -40~60% 감소 | 우선순위 제어 |
| **학습 오버헤드** | 0% | +5~10% CPU | 학습 비용 |

**ROI (Return on Investment)**:
- 학습 오버헤드 5-10% 투자로 전체 처리량 15-30% 향상
- 응답 지연 20-40% 감소로 사용자 경험 개선
- 부하 안정성 향상으로 서버 안정성 증대

### 데이터 수집 및 분석

```bash
# 실험 데이터 확인
dir logs\*.csv

# 주요 확인 항목:
# 1. logs/metrics_learning_OFF_*.csv - 베이스라인 시계열 데이터
# 2. logs/metrics_learning_ON_*.csv - AFLL 적용 시계열 데이터
#    (CSV 파일에 CPU, 메모리, 메시지 통계, 학습 가중치 등 모든 메트릭 포함)
```

### 그래프 생성 (논문용 시각화)

실험 완료 후 `generate_paper_graphs.py`를 실행하여 논문용 고품질 그래프를 자동 생성합니다.

```bash
# Python 3.x 필요 (matplotlib, numpy, scipy 설치)
python generate_paper_graphs.py
```

**생성되는 그래프** (자동으로 `paper_graphs/` 폴더에 저장):
- `fig1_cpu_time_series_comparison.png` - CPU 사용률 시계열 비교
- `fig2_cpu_distribution_analysis.png` - CPU 분포 및 안정성 분석
- `fig3_thread_contention_analysis.png` - 스레드 경합 분석
- `fig4_server_load_and_queue.png` - 서버 부하 및 큐 상태
- `fig5_weight_convergence.png` - 학습 가중치 수렴 곡선
- `fig6_performance_summary.png` - 성능 요약 비교
- `fig7_mechanism_comparison.png` - LEARS vs AFLL 메커니즘 비교

**필수 조건**:
- `logs/metrics_learning_OFF_*.csv` 파일 존재 (베이스라인 데이터)
- `logs/metrics_learning_ON_*.csv` 파일 존재 (AFLL 데이터)
- Python 패키지: `pip install matplotlib numpy scipy`

---

## 코드 구조 설명

### 📁 `src/server/`
서버 핵심 로직

- **GameServer.java**
  - 서버 초기화 및 생명주기 관리
  - NetworkManager, GameWorld, MetricsLogger 통합
  - 주기적인 통계 출력 및 모니터링

- **GameWorld.java**
  - 게임 월드 싱글톤 관리
  - 공간 분할 그리드 시스템 (충돌 감지 최적화)
  - 플레이어 및 게임 오브젝트 관리
  - 게임 루프 및 물리 업데이트

- **ThreadPoolManager.java**
  - 동적 스레드 풀 생성 및 관리
  - 작업 큐 모니터링 및 부하 추적
  - 우아한 종료 (Graceful Shutdown) 처리

### 📁 `src/network/`
네트워크 통신 레이어

- **NetworkManager.java**
  - ServerSocket 기반 클라이언트 연결 수락
  - 비동기 연결 핸들링
  - 클라이언트 세션 생명주기 관리

- **ClientConnection.java**
  - 개별 클라이언트 I/O 처리
  - 메시지 직렬화/역직렬화
  - 연결 상태 모니터링 및 타임아웃 처리

- **NetworkProtocol.java**
  - 메시지 프로토콜 정의 (바이너리 형식)
  - 메시지 인코딩/디코딩 유틸리티

### 📁 `src/feedback/`
적응형 학습 시스템 (AFLL 핵심 구현)

- **AdaptiveMessageThrottler.java** (AFLL 통합 구현체)
  - Phase 1-3 전체를 통합 관리하는 핵심 클래스
  - **Phase 1 구현**: 예측 캐싱 - 학습된 가중치로 메시지 전송 여부 사전 예측
  - **Phase 2 구현**: 증분 통계 캐시 - MessageImpactTracker로 메시지-부하 인과관계 수집
  - **Phase 3 구현**: 역전파 학습 - BackpropagationEngine으로 가중치 학습
  - 백그라운드 학습 스레드 관리 (1초마다 자동 학습)
  - 전송/차단 통계 수집 및 순환 피드백

- **BackpropagationEngine.java**
  - Phase 3: 역전파 학습 알고리즘 구현
  - 메시지 타입별 가중치(weight) 학습
  - 학습률(learning rate) 동적 조정
  - 기울기 소실 방지 메커니즘
  - AdaptiveMessageThrottler에 의해 주기적으로 호출됨

- **MessageImpactTracker.java**
  - Phase 2: 증분 통계 캐시 구현
  - 메시지 전송/차단 시점과 시스템 부하 상관관계 추적
  - 시계열 데이터 증분 수집 및 샘플링 (순환 버퍼)
  - BackpropagationEngine에 학습 데이터 제공

### 📁 `src/gameobject/`
게임 엔티티 및 로직

- **GameObject.java**
  - 모든 게임 오브젝트의 기본 클래스
  - 위치, 속도, UUID 등 공통 속성

- **PlayerCharacter.java**
  - 플레이어 상태 관리 (위치, 방향, 체력, 점수)
  - 입력 처리 및 이동 로직
  - 공격 쿨다운 관리
  - 메시지 전송 스로틀링 적용
  - 무적 시간 및 리스폰 로직

- **Projectile.java**
  - 투사체 물리 시뮬레이션
  - 충돌 감지 및 데미지 처리
  - 생명주기 관리 (자동 소멸)

- **ConeAttack.java**
  - 부채꼴 범위 공격
  - 각도 기반 충돌 판정
  - 지속 시간 관리

### 📁 `src/client/`
클라이언트 UI 및 렌더링

- **GameClient.java**
  - Swing 기반 GUI 클라이언트
  - 서버 통신 및 상태 동기화
  - 입력 처리 (키보드/마우스)
  - 클라이언트 예측 (Client-side Prediction)
  - 네트워크 지연 보상

- **GameRenderer.java**
  - 게임 화면 렌더링
  - 플레이어/투사체/이펙트 그리기
  - HUD 표시 (체력, 점수 등)

### 📁 `src/metrics/`
성능 모니터링

- **PerformanceMetricsLogger.java**
  - CPU, 메모리, 스레드 사용량 추적
  - 네트워크 처리량 측정
  - CSV 형식 로그 출력
  - 실시간 성능 지표 계산

### 📁 `src/test/`
테스트 및 벤치마킹

- **LoadTestClient.java**
  - 기본 부하 테스트 클라이언트
  - 다중 연결 시뮬레이션

- **EnhancedLoadTestClient.java**
  - 고급 부하 테스트 시나리오
  - 상세 메트릭 수집 및 분석
  - CSV 리포트 생성

- **PerformanceMonitor.java**
  - 시스템 리소스 모니터링
  - JVM 메트릭 수집

### 📁 `src/util/`
유틸리티 클래스

- **Vector2D.java**
  - 2D 벡터 연산 (덧셈, 뺄셈, 정규화, 내적 등)
  - 게임 물리 계산 지원

- **InputValidator.java**
  - 사용자 입력 검증 및 새니타이제이션
  - 보안 및 안정성 향상

- **LogConfig.java**
  - 로깅 설정 및 관리
  - 로그 레벨 제어

---

## AFLL 핵심 알고리즘 설명

### 3단계 최적화 프로세스

AFLL은 **AdaptiveMessageThrottler** 클래스에 통합 구현되어 있으며, 3개의 Phase가 순환적으로 동작합니다.

```
┌─────────────────────────────────────────────────────────────┐
│    AFLL (Adaptive Feedback Loop Learning)                   │
│    구현 클래스: AdaptiveMessageThrottler.java               │
└─────────────────────────────────────────────────────────────┘

Phase 1: 예측 캐싱 (Predictive Caching)
┌──────────────────────────────────────────────┐
│ 메시지 전송 시도 시마다 (실시간):            │
│ 1. Phase 3에서 학습한 가중치 조회            │
│    W = {w_STATE, w_INPUT, w_DAMAGE, ...}     │
│ 2. 현재 부하 상태 확인                       │
│    CurrentLoad = CPU + Memory + QueueSize    │
│ 3. 전송 가능 여부 예측                       │
│    if (W × CurrentLoad > Threshold)          │
│      → 차단 (메시지 생성 안 함)              │
│    else                                      │
│      → 전송 허용                             │
│ 4. 불필요한 직렬화 작업 사전 차단            │
└──────────────────────────────────────────────┘
                    ↓ (전송/차단 결정 시)
Phase 2: 증분 통계 캐시 (Incremental Statistics Cache)
┌──────────────────────────────────────────────┐
│ 메시지 전송/차단 발생 시마다:                │
│ 1. 메시지 타입 기록 (STATE, INPUT, DAMAGE)   │
│ 2. 현재 시스템 부하 측정                     │
│    - CPU 사용률 (JMX)                        │
│    - 메모리 사용률                           │
│    - 스레드 풀 큐 크기                       │
│ 3. 순환 버퍼에 증분 통계 저장                │
│    (MessageImpactTracker)                    │
│ 4. 메시지-부하 인과관계 추적                 │
└──────────────────────────────────────────────┘
                    ↓ (1초마다)
Phase 3: 역전파 학습 (Backpropagation Learning)
┌──────────────────────────────────────────────┐
│ 백그라운드 스레드 (1초마다 자동 실행):       │
│ 1. Phase 2의 증분 통계 데이터 분석           │
│    Correlation(MSG_type, Load) 계산          │
│ 2. 역전파 알고리즘 적용                      │
│    (BackpropagationEngine)                   │
│    ∂Loss/∂Weight 계산 (Gradient)             │
│ 3. 가중치 업데이트                           │
│    W_new = W_old - α × ∇Loss                 │
│ 4. 수렴 여부 확인                            │
│    |∇Loss| < threshold                       │
│ 5. 학습된 가중치를 Phase 1로 전달            │
└──────────────────────────────────────────────┘
                    ↓
            ┌──────────────┐
            │ 순환 피드백  │ ← Phase 1로 복귀
            │ (Feedback)   │    (예측 캐싱 갱신)
            └──────────────┘
```

### 수학적 모델

**손실 함수 (Loss Function)**:
```
L = Σ(Load_actual - Load_target)²
```

**가중치 업데이트 (Gradient Descent)**:
```
W_i(t+1) = W_i(t) - α × ∂L/∂W_i

where:
  α = learning rate (0.01 ~ 0.1)
  ∂L/∂W_i = gradient for message type i
```

**전송 간격 조정**:
```
Interval_i = BASE_INTERVAL × (1 + W_i × CurrentLoad / TargetLoad)
```

### 검증 메트릭

1. **학습 수렴성**: 가중치 변화율이 임계값 이하로 수렴
2. **부하 안정성**: CPU/메모리 사용률 표준편차 감소 (Learning ON vs OFF)
3. **처리량 향상**: TPS(Transactions Per Second) 증가
4. **응답 지연**: 평균/최대 지연 시간 감소
5. **예측 효율성**: Phase 1의 예측 정확도 (불필요한 메시지 차단율)

---

## 실험 설정 가이드

### 하드웨어 권장 사양

**최소 사양** (100~200 클라이언트):
- CPU: 4코어 이상
- RAM: 2GB
- Thread Pool: 16-32

**권장 사양** (500~1000 클라이언트):
- CPU: 8코어 이상
- RAM: 4-8GB
- Thread Pool: 64-128

### 실험 변수 설정

**스레드 풀 크기 결정**:
```
권장값 = CPU 코어 수 × 2 ~ 4

예시:
- 4코어 CPU: 16-32 threads
- 8코어 CPU: 32-64 threads
- 16코어 CPU: 64-128 threads
```

**메모리 설정** (`run-server.bat` 수정):
```batch
# 대규모 접속용 (500+ 플레이어)
set MEMORY=4G

# 초대규모 접속용 (1000+ 플레이어)
set MEMORY=8G
```

---

## 라이선스 및 인용

본 프로젝트는 [MIT 라이선스](LICENSE) 하에 배포됩니다.

### 기반 연구

본 구현은 LEARS 아키텍처를 베이스라인으로 사용합니다:

> Raaen, K., Espeland, H., Stensland, H. K., Petlund, A., Halvorsen, P., and Griwodz, C.
> "LEARS: A Lockless, Relaxed-Atomicity State Model for Parallel Execution of a Game Server Partition"
> *Proc. IEEE Int'l Conf. Parallel Processing Workshops (ICPPW)*, pp. 84-93, 2012.

### 실험 재현성 (Reproducibility)

본 프로젝트는 **재현 가능한 실험**을 목표로 합니다:
- ✅ 모든 소스 코드 공개
- ✅ 상세한 실험 프로토콜 제공
- ✅ 표준화된 부하 테스트 도구
- ✅ 측정 메트릭 및 분석 방법 명시

다른 연구자들이 동일한 조건에서 실험을 재현하여 AFLL의 효과를 검증할 수 있습니다.

### 기여 및 문의

- **버그 리포트**: GitHub Issues
- **실험 데이터 공유**: 다양한 환경에서의 측정 결과 환영
- **코드 개선**: Pull Request

---

**개발자**: KANG SHIN SUK  
**Repository**: [datumflux/lears-game](https://github.com/datumflux/lears-game)  
**목적**: AFLL 논문 발표를 위한 성능 검증 프로젝트  
**최종 업데이트**: 2025년 12월