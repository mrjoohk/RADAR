# Requirements — RADAR 고충실도 모의 모델 1단계 (항공기 SAR, L/C/X)

> 입력: `rd/problem_statement.md`, `rd/clarification_log.md`, `rd/assumptions_and_constraints.md`
> 범위: 검토 문서(`review_docs/261128_sar_reference_review.md`) §5.2의 P0와, Q-01~Q-04 답변으로 앞당긴 항목(raw 산출, 2D 파라미터형 안테나, 분포 표적 σ⁰).
> 표기: θ_az/θ_el = 3 dB 단방향 빔폭, R = 경사거리, λ = c/f_c, k = 볼츠만 상수, T0 = 290 K.
> 기준 대역 시험 세트 **BANDSET** = { L: 1.3 GHz / 80 MHz, C: 5.4 GHz / 300 MHz, X: 9.65 GHz / 600 MHz }.
> 기준 기하 **GEOM0** = 고도 5 km, look 45°, 속도 100 m/s, 직선 수평 비행, 방위각 0°.

## Functional Requirements

### REQ-001 — 시나리오 config 검증 (물리 단위·표본화 조건)
- ID: REQ-001
- Title: 레이더·플랫폼·장면·처리 파라미터를 SI 단위로 받아 물리 범위와 표본화 조건을 실행 전에 검증한다
- Context: 레퍼런스에서는 사문 키, 조용히 무시되는 값, 언더샘플 격자(M-02)가 결과를 오염시켰습니다. 실행 전에 거부해야 합니다.
- Inputs:
    config: YAML/JSON dict, 키마다 SI 단위 명시(Hz, s, m, m/s, deg, W, dB), 범위는 assumptions_and_constraints.md §Physical parameter domain
- Outputs:
    validated_config: dict (기본값이 채워진 정규화본 + config_hash: str SHA-256)
    error: ConfigError(key: str, value, violated_rule: str) — 위반 시
- Constraints:
    알 수 없는 키는 오류입니다(조용히 무시하지 않음). 기본값을 채운 키는 정규화본에 `defaulted: true`로 표시합니다.
- Acceptance Criteria:
    Given BANDSET의 각 대역과 GEOM0로 구성한 유효 config,
    When  검증을 실행하면,
    Then  ConfigError 없이 validated_config와 64자리 16진 config_hash가 반환되고, 같은 입력에서 해시가 같다.
    Given 다음 위반을 하나씩 넣은 config 9종 — B > 0.15·f_c, f_c가 L/C/X 대역 밖, f_s < 1.2·B, 영상 격자 간격 > 지상 해상도/2, PRF < 1.2·(2v·θ_az/λ), tp > 0.5/PRF, 고도 ∉ [0.5, 15] km, 2·R_max/c + tp > 1/PRF(에코가 한 PRI 안에 들어오지 않음 — 1단계는 거리 모호성을 모의하지 않고 거부), 미등록 키,
    When  검증을 실행하면,
    Then  9건 모두 ConfigError가 발생하고, 오류의 key와 violated_rule이 넣은 위반과 일치한다.
- Tests:
    Unit:        tests/unit/test_config_validation.py
    Integration: tests/integration/test_config_to_pipeline_integration.py
    E2E:         tests/e2e/test_invalid_scenario_rejected_e2e.py
- Evidence:
    reports/config_validation/
    evidence_pack/config_validation/

---

### REQ-002 — 송신 파형 생성 (LFM)
- ID: REQ-002
- Title: 기저대역 LFM chirp를 해석식으로 생성하고, 임의 지연 시각에서 해석적으로 평가할 수 있게 한다
- Context: raw 산출(Q-02)에는 실제 파형이 필요합니다. 레퍼런스는 이상적 sinc로 대체해 tp가 무효였습니다(L-01).
- Inputs:
    B: float, Hz, (0, min(대역 상한, 0.15·f_c)]
    tp: float, s, [1e-6, 0.5/PRF]
    f_s: float, Hz, ≥ 1.2·B
    t: ndarray float64, s, 임의 시각 배열 (지연 평가용)
- Outputs:
    s(t): ndarray complex128, 단위 진폭(√W 정규화 전), s(t) = rect(t/tp)·exp(jπ·(B/tp)·t²)
    replica: ndarray complex128, shape [ceil(tp·f_s)], f_s로 표본화한 정합필터 기준 신호
- Constraints:
    파형은 임의 시각에서 해석식으로 평가할 수 있어야 합니다(기준 합성 방식 `direct`가 이를 씁니다). 다른 합성 방식이 쓰는 표본·스펙트럼 표현은 이 해석식에서 유도하며, 정확도는 REQ-003의 방식 적합성 기준으로 판정합니다. 파형 모듈은 수신기 대역 필터를 곱한 스펙트럼 S(f)·H_rx(f)도 제공합니다(REQ-003). 파형 인터페이스는 NLFM·위상부호를 같은 시그니처로 추가할 수 있어야 합니다.
- Acceptance Criteria:
    Given B=80 MHz, tp=10 µs, f_s=96 MHz,
    When  replica의 순시 주파수를 위상 미분으로 계산하면,
    Then  주파수가 −B/2에서 +B/2까지 선형이고 선형 적합 잔차의 최대값 ≤ 0.01·B이다.
    Given BANDSET의 대역폭과 tp ∈ {2, 10, 40} µs,
    When  replica의 자기상관을 계산하면,
    Then  주엽 −3 dB 폭이 0.886/B 대비 ±2% 이내이고, 에너지 Σ|replica|²/f_s가 N_rep/f_s(N_rep = replica 길이) 대비 ±0.1% 이내이며, |N_rep/f_s − tp| ≤ 1/f_s이다.
- Tests:
    Unit:        tests/unit/test_waveform_lfm.py
    Integration: tests/integration/test_waveform_matched_filter_integration.py
    E2E:         N/A — 파형 단독 E2E 없음, REQ-020 E2E가 포함 (tests/e2e/test_psf_bandset_e2e.py)
- Evidence:
    reports/waveform/
    evidence_pack/waveform/

---

### REQ-003 — raw 에코 합성 (레이더 방정식 + 2D 안테나 패턴)
- ID: REQ-003
- Title: 펄스마다 산란체별 지연 파형을 레이더 방정식 진폭과 반송파 위상으로 합성해 압축 전 I/Q raw를 만든다
- Context: raw·σ⁰ 산출(Q-02)과 방사량 해석(M-04)의 기반입니다. 레퍼런스는 진폭=σ, R⁴ 감쇠 없음, 안테나 기본 off였습니다.
- Inputs:
    scatterers: Scatterers (REQ-008 계약), 위치 float64 m, σ float m² ≥ 0
    platform: PlatformState, t_k float64 s [K], 위치·속도 float64 m, m/s [K,3]
    radar: Pt W > 0, L_a m > 0, H_a m > 0, 손실 L dB ≥ 0, f_c Hz, 수신창 시작 t_win s, 길이 N_fast int ≥ 1
    receiver_filter: H_rx, kind ∈ {ideal_nyquist, raised_cosine}, 기본 ideal_nyquist(|f| < f_s/2 통과, 밖 차단); raised_cosine은 rolloff ∈ (0, 0.2]이고 통과 대역 ≥ B/2를 만족해야 함
    antenna_pointing: 방위 0°(broadside, 속도 방향 기준), 고각 boresight의 off-nadir 각 = look angle, look_side ∈ {right, left}, deg
    synthesis: method: str (등록된 합성 방식 이름, 기본 "impulse_fft", 기준 "direct"), params: dict (방식별 스키마, 단위 명시), gate_db: float ≤ 0 또는 null (양방향 조사 게이트, 기본 null = 게이트 없음)
- Outputs:
    raw: ndarray complex64, √W, shape [K, N_fast]
    fast_time_axis: t_win + n/f_s, float64 s
    stats: dict (창 밖 산란체 수: int, 게이트로 제외한 산란체-펄스 쌍 수: int, 펄스별 최대 진폭: float)
    synthesis_info: 사용한 방식 이름·버전·params·gate_db·방식이 선언한 근사 목록
- Constraints:
    진폭 A_i(k) = √(Pt·G(θ,φ)²·λ²·σ_i / ((4π)³·R_i(k)⁴·L)). 단방향 이득 G = G0·sinc²(L_a·sinφ/λ)·sinc²(H_a·sinθ'/λ), G0 = 4π·L_a·H_a/λ², sinc(x) = sin(πx)/(πx), φ·θ'는 boresight 기준 방위·고각 이탈각.
    신호 = Σ_i A_i(k)·s(t − τ_i(k,t))·exp(−j2π·f_c·τ_i(k,t)). raw 합성의 지연은 합성 방식과 무관하게 항상 exact입니다. 송신·수신 시각의 플랫폼 위치(왕복 중 이동)와 펄스 내 이동을 포함하며, τ(t) = τ0 + τ̇·(t − t_k − τ0)로 평가합니다. stop-and-go는 결상 단계에서만 고를 수 있는 근사이고, 그 오차는 REQ-022에서 정량합니다.
    raw는 수신기 대역 필터 H_rx를 거친 대역 제한 신호입니다(raw = 표본화(H_rx ⊛ 에코)). 필터 없이 해석식을 표본 시각에서 바로 평가하면 대역 밖 chirp 성분이 접혀 raw에 약 −36 dB의 앨리어싱이 생기므로 truth로 쓰지 않습니다(근거: review_docs/261128_raw_synthesis_acceleration_survey.md §3.2).
    기준 방식 direct는 해석식을 os_factor·f_s(os_factor ≥ 16, 기본 16)로 평가한 뒤 H_rx를 적용하고 데시메이션합니다.
    수신창 밖 산란체는 제외하되 개수를 stats에 기록합니다.
    양방향 안테나 이득이 boresight 대비 gate_db 미만인 산란체-펄스 쌍은 제외할 수 있습니다. 제외한 쌍의 수와 gate_db를 메타데이터에 기록합니다. 기본값은 게이트 없음입니다. −60 dB 게이트는 raw 에너지의 약 −54 dB를 버리므로 raw 적합성 기준(−60 dB)보다 크고, 주파수 영역 방식에서는 절감 효과도 작기 때문입니다.
    합성 방식은 교체 가능한 플러그인입니다. 모든 방식은 같은 입력(장면·궤적·파형·수신창)을 받아 잡음 없는 raw를 반환하는 공통 인터페이스를 구현합니다. 방식별 params는 단위가 있는 스키마로 선언합니다(REQ-025). 잡음 주입(REQ-004)은 방식 밖에서 공통으로 수행합니다. 새 방식은 아래 방식 적합성 기준을 통과해야 등록됩니다.
- Acceptance Criteria:
    Given GEOM0, X-band, σ=1 m² 점표적 1개, 잡음 off,
    When  raw를 합성하고 REQ-005로 압축하면,
    Then  압축 피크의 시각이 2R/c 대비 ≤ 0.01 표본 오차이고, 피크 위상이 −4π·f_c·R/c (mod 2π) 대비 ≤ 0.01 rad이며, 피크 전력이 레이더 방정식 수신전력에 정합필터 정규화 규약(메타데이터에 기재)의 피크 이득을 곱한 예측값 대비 ±0.1 dB이다.
    Given 같은 점표적을 안테나 boresight 선상의 경사거리 R과 2R에 두고 (두 위치의 안테나 이득이 같도록),
    When  두 raw의 압축 피크 전력을 비교하면,
    Then  차이가 −12.04 ± 0.05 dB이다.
    Given 점표적을 방위각 θ_az/2(단방향 3 dB 반폭)에 두고,
    When  해당 펄스의 압축 피크 전력을 boresight 표적과 비교하면,
    Then  양방향 패턴 감쇠가 −6.0 ± 0.1 dB이다.
    Given 등록된 합성 방식 각각(direct 제외)과 BANDSET × GEOM0의 점표적 1개 + 무작위 분포 산란체 400개 장면, gate_db = null, 잡음 off,
    When  같은 입력으로 해당 방식과 direct(os_factor = 16)로 raw를 합성해 비교하면 (방식 적합성 기준),
    Then  raw 오차 에너지 ‖Δ‖²/‖raw_direct‖² ≤ −60 dB, 정합필터 후 대역 내(|f| ≤ B/2) 오차 에너지 ≤ −70 dB이고, 점표적 압축 피크의 위상 차 ≤ 0.01 rad, 시각 차 ≤ 0.01 표본이며, 위 세 Acceptance(타이밍·위상·전력, R/2R, 3 dB 반폭)를 그 방식으로도 만족한다.
    Given 같은 장면을 gate_db = −60 dB와 null로 각각 합성하면,
    When  두 raw를 비교하면,
    Then  게이트로 인한 raw 오차 에너지 ≤ −45 dB이고, 측정값이 reports/raw_echo/에 기록된다.
- Tests:
    Unit:        tests/unit/test_raw_echo_radar_equation.py
    Conformance: tests/conformance/test_raw_synthesizer.py (등록 방식 전체로 매개변수화)
    Integration: tests/integration/test_raw_to_range_compression_integration.py
    E2E:         tests/e2e/test_point_target_chain_e2e.py
- Evidence:
    reports/raw_echo/
    evidence_pack/raw_echo/

---

### REQ-004 — 열잡음 주입
- ID: REQ-004
- Title: 수신기 잡음을 원형 복소 가우시안으로 raw에 더한다 (분산 = k·T0·F·f_s)
- Context: NESZ·SNR이 물리적 의미를 가지려면 잡음이 있어야 합니다. 레퍼런스는 잡음 없이 NESZ를 보고했습니다(M-08).
- Inputs:
    raw: ndarray complex64, √W, [K, N_fast]
    F: float, dB 잡음지수, [0, 15]
    seed: int ≥ 0
    enable: bool
- Outputs:
    raw_noisy: ndarray complex64, √W, [K, N_fast]
    noise_power_per_sample: float, W
- Constraints:
    난수 표본(잡음, REQ-009 부산란체 위상)은 백엔드와 무관하게 호스트의 단일 난수 생성기에서 만듭니다. 그래서 seed가 같으면 CPU·GPU가 같은 표본을 쓰고, REQ-023 등가시험이 잡음 on에서도 성립합니다(레퍼런스 F-023 재발 방지). enable=false이면 입력과 바이트 단위로 같아야 합니다.
- Acceptance Criteria:
    Given 0으로 채운 raw [1000, 1000], F=3 dB, f_s=96 MHz, seed=1,
    When  잡음을 주입하면,
    Then  평균 표본 전력이 k·T0·F·f_s 대비 ±0.05 dB, 실수·허수 상관계수 |ρ| ≤ 0.01, 실수부 분포의 정규성 K-S 검정 p ≥ 0.05이다.
    Given 같은 입력과 seed로 2회 실행하고, enable=false로 1회 실행하면,
    When  출력을 비교하면,
    Then  두 실행 결과가 비트 단위로 같고, enable=false 출력은 입력과 바이트 단위로 같다.
- Tests:
    Unit:        tests/unit/test_thermal_noise.py
    Integration: tests/integration/test_noise_nesz_integration.py
    E2E:         tests/e2e/test_nesz_bandset_e2e.py
- Evidence:
    reports/thermal_noise/
    evidence_pack/thermal_noise/

---

### REQ-005 — 거리 압축 (정합필터 + 윈도우)
- ID: REQ-005
- Title: FFT 기반 정합필터로 raw를 거리 압축하고, 거리 윈도우를 선택할 수 있게 한다
- Context: 레퍼런스에는 정합필터가 없었고 거리 사이드로브 지표는 가정한 sinc의 성질이었습니다(L-01).
- Inputs:
    raw: ndarray complex64, √W, [K, N_fast]
    replica: REQ-002 출력. 정합 기준 스펙트럼은 수신기 필터를 곱한 S(f)·H_rx(f)를 씁니다(REQ-003; f_s로 바로 표본화한 replica의 FFT는 대역 밖 chirp 성분이 접혀 있어 쓰지 않음)
    window: enum {uniform, hamming, taylor(nbar: int ≥ 2, sll_db: float ∈ [−60, −20])}; nbar < 2A²+0.5(A = acosh(10^(−sll_db/20))/π)이면 경고
- Outputs:
    rc: ndarray complex64, [K, N_rc], 압축 신호
    rc_range_axis: float64 s, 압축 지연 축
- Constraints:
    순환 컨볼루션 겹침을 막도록 N_fft ≥ N_fast + len(replica) − 1로 영채움합니다. 윈도우는 주파수 영역에서 대역 B 위에 적용합니다. 압축 이득과 윈도우 손실을 메타데이터에 기록합니다.
- Acceptance Criteria:
    Given BANDSET 각 대역, tp = 10 µs(TBP ≥ 800)의 점표적 raw(잡음 off),
    When  window ∈ {uniform, hamming, taylor(5, −35)}로 압축하면,
    Then  range PSLR·IRW가 LFM 이론값 대비 각각 ±0.3 dB, ±2%이다. LFM 이론값은 윈도우 W(f)에 LFM 스펙트럼 |S(f)|²(Fresnel 리플)를 곱한 응답에서 구하며, IF-08 독립 기준모델(UF-08-01)이 계산합니다. 평탄 스펙트럼 문헌값(−13.26 / −42.7 / −35 dB)과의 차이는 reports/range_compression/에 기록만 합니다(Q-15).
    Given 수신창 마지막 표본 근처에 놓인 점표적,
    When  압축하면,
    Then  창 반대쪽 끝 10% 구간의 최대 전력이 피크 대비 ≤ −80 dB이다 (순환 겹침 없음).
- Tests:
    Unit:        tests/unit/test_range_compression.py
    Integration: tests/integration/test_waveform_matched_filter_integration.py
    E2E:         tests/e2e/test_psf_bandset_e2e.py
- Evidence:
    reports/range_compression/
    evidence_pack/range_compression/

---

### REQ-006 — 시간영역 백프로젝션 결상 (정밀 보간)
- ID: REQ-006
- Title: 거리 압축 데이터를 ≥8배 업샘플해 임의 3D 격자에 백프로젝션하고, 장면 크기와 무관하게 PSF를 보존한다
- Context: 레퍼런스 사슬은 해석해 대비 −17 dB 오차였고, 소규모 장면에서는 PSF가 1/4로 잘렸습니다(SAR-B01, M-01).
- Inputs:
    rc: REQ-005 출력
    platform: PlatformState
    grid: BPGrid, x/y float64 m, z float64 m (상수 또는 [Ny, Nx] 지도)
    upsample: int ≥ 8
    az_window: enum {uniform, hamming, taylor}
- Outputs:
    slc: ndarray complex64, [Ny, Nx]
    grid_meta: 격자 원점·간격·좌표계(ENU, 원점 위경도)
- Constraints:
    위치, 거리, 위상, 누적기는 float64/complex128입니다. 보간 지원 폭은 표본 수가 아니라 해상도 셀 단위로 정의합니다.
- Acceptance Criteria:
    Given BANDSET × GEOM0, 점표적 1개와 무작위 분포 산란체 400개 장면 2종, 격자 간격 ≤ 해상도/8,
    When  BP를 수행하고, 보간 없이 화소마다 압축 응답을 직접 평가한 기준 BP와 비교하면,
    Then  영상 오차 에너지 ≤ −40 dB, 점표적 피크 손실 ≤ 0.05 dB이다.
    Given 장면 거리범위가 1 해상도 셀 미만인 단일 점표적 (SAR-B01 재현 조건),
    When  BP를 수행하면,
    Then  range IRW가 이론값 대비 ±2%이다.
- Tests:
    Unit:        tests/unit/test_backprojection.py
    Integration: tests/integration/test_rc_to_bp_integration.py
    E2E:         tests/e2e/test_point_target_chain_e2e.py
- Evidence:
    reports/backprojection/
    evidence_pack/backprojection/

---

### REQ-007 — 방사 보정 산출물 (β⁰ / σ⁰)
- ID: REQ-007
- Title: SLC에 보정 상수를 적용해 β⁰와 σ⁰(dB) 영상을 만든다
- Context: σ⁰ 산출(Q-02)이 필수입니다. 레퍼런스의 R² 이득·밝기 변조는 폐기합니다(M-04).
- Inputs:
    slc: REQ-006 출력
    calibration map K_cal: ndarray float64, [Ny, Nx], > 0, β⁰ = |slc|²/K_cal. 레이더 방정식·안테나 이득·압축 이득·BP 누적 이득·윈도우 손실에서 화소별로 해석 도출 (안테나 패턴과 R⁴가 화소마다 달라 스칼라 상수로는 보정할 수 없음)
    incidence_angle_map: ndarray float32, rad, [Ny, Nx], 국소 입사각 (1단계는 평면 지면)
- Outputs:
    beta0_db: ndarray float32, dB, [Ny, Nx]
    sigma0_db: ndarray float32, dB, [Ny, Nx], σ⁰ = β⁰·sin(θ_i)
    K_cal 도출 과정: 메타데이터 문자열과 수치
- Constraints:
    K_cal은 해석적으로 도출해야 합니다. 시험 결과에 맞춰 조정한 경험 상수는 금지합니다.
- Acceptance Criteria:
    Given X-band × GEOM0, σ⁰ = −10 dB 균일 분포면(REQ-009, 셀당 부산란체 ≥ 10), 잡음 off,
    When  σ⁰ 영상을 만들고 ≥ 1000개 독립 해상도 셀의 선형 평균을 dB로 바꾸면,
    Then  결과가 −10.0 ± 0.5 dB이다.
    Given X-band × GEOM0, σ = 10 m² 점표적,
    When  보정 영상에서 적분 에너지법(배경 차감, 화소 면적 환산 규약은 메타데이터에 기재)으로 RCS를 추출하면,
    Then  10.0 ± 0.5 dBsm이다. (전 대역 수락은 REQ-021)
- Tests:
    Unit:        tests/unit/test_radiometric_calibration.py
    Integration: tests/integration/test_slc_to_sigma0_integration.py
    E2E:         tests/e2e/test_radiometry_bandset_e2e.py
- Evidence:
    reports/radiometric_calibration/
    evidence_pack/radiometric_calibration/

---

### REQ-008 — 산란체 계약과 펄스별 기하 결합
- ID: REQ-008
- Title: 산란체를 단위가 명시된 계약으로 정의하고, aspect 의존 값을 실제 궤적에서 펄스별로 계산한다
- Context: 레퍼런스는 산란 기준 위치를 `(-ground_range, 0, h)`로 하드코딩해 방위각을 무시했습니다(M-03). σ의 단위도 정의돼 있지 않았습니다(F-017).
- Inputs:
    positions: ndarray float64, m, [N, 3], ENU
    sigma: ndarray float64, m², [N], ≥ 0
    pattern (선택): callable(los_unit [N,3] float64) → sigma_eff [N] float64 m², 또는 None(등방)
    platform: PlatformState
- Outputs:
    per-pulse sigma_eff: float64 m² (REQ-003 내부에서 펄스마다 평가)
- Constraints:
    산란 계산에 쓰이는 시선 벡터는 그 펄스의 실제 플랫폼 위치에서 구해야 합니다. 대표 위치를 하드코딩하는 경로는 존재하지 않아야 합니다.
- Acceptance Criteria:
    Given 점표적 9개 격자 장면과 GEOM0,
    When  장면과 비행 방위를 함께 φ ∈ {0°, 45°, 90°, 180°}만큼 회전해 각각 결상하고, 결과를 같은 기준계로 되돌려 비교하면,
    Then  표적별 피크 전력 차이 ≤ 0.1 dB, 피크 위치 차이 ≤ 0.1 화소이다.
    Given +x 방향 반공간에서 볼 때만 σ=1 m²이고 반대쪽에서는 0인 pattern을 가진 산란체,
    When  비행 방위 0°와 180°로 각각 결상하면,
    Then  레이더가 +x 쪽에 있는 실행에서는 피크가 σ=1 m² 점표적 기준값 ±0.1 dB로 나타나고, 반대쪽 실행에서는 같은 위치의 전력이 그 기준값 대비 ≤ −60 dB이다.
- Tests:
    Unit:        tests/unit/test_scatterer_contract.py
    Integration: tests/integration/test_aspect_coupling_integration.py
    E2E:         tests/e2e/test_rotation_invariance_e2e.py
- Evidence:
    reports/scatterer_geometry/
    evidence_pack/scatterer_geometry/

---

### REQ-009 — 표적 라이브러리 (점·분포면·정준 형상 RCS 계산기)
- ID: REQ-009
- Title: 점표적, σ⁰ 지정 분포면(부산란체로 스페클 자연 발생), 정준 형상의 해석 RCS 계산기를 제공한다
- Context: 외부 진실 기반 검증(M-07)의 기준 자료입니다. 영상 영역 곱셈 스페클(M-06)을 원인 수준 생성으로 대체합니다.
- Inputs:
    point: (position float64 m [3], sigma float64 m² ≥ 0)
    surface: (polygon float64 m, sigma0_db float, density int ≥ 10 /해상도 셀, seed int)
    canonical: kind ∈ {plate, dihedral, trihedral, sphere}, 치수 float64 m, f_c Hz
- Outputs:
    Scatterers (REQ-008 계약)
    canonical_rcs: float64 m², 피크(정면) RCS
- Constraints:
    분포면 부산란체의 σ 합은 σ⁰ × 면적과 같고, 위상은 seed 고정 균일 난수입니다. 정준 형상 계산기는 광학 영역(최소 치수 ≥ 10λ)만 허용하고, 그 밖이면 오류를 냅니다.
- Acceptance Criteria:
    Given σ⁰ = −10 dB 분포면, density=10, 잡음 off,
    When  결상하고 단일 look 강도 표본 ≥ 10⁴개(해상도 셀 간격으로 뽑은 독립 셀)를 모으면,
    Then  지수분포 적합 K-S 검정 p ≥ 0.05이고 ENL이 1.0 ± 0.15이다.
    Given plate(1 m × 1 m), dihedral(1 m × 1 m), trihedral(a = 1 m), sphere(r = 1 m), X-band,
    When  canonical_rcs를 계산하면,
    Then  각각 4πA²/λ², 8πa²b²/λ², 4πa⁴/(3λ²), πr² 대비 ±0.01 dB이고, L-band에서 a=1 m trihedral(< 10λ)은 오류가 발생한다.
- Tests:
    Unit:        tests/unit/test_target_library.py
    Integration: tests/integration/test_surface_speckle_integration.py
    E2E:         tests/e2e/test_radiometry_bandset_e2e.py
- Evidence:
    reports/target_library/
    evidence_pack/target_library/

---

### REQ-010 — fast 모드 (이상적 압축 근사)와 오차 정량
- ID: REQ-010
- Title: 이상적 sinc로 압축 신호를 직접 합성하는 fast 모드를 제공하고, truth 모드 대비 오차를 측정해 기록한다
- Context: 레퍼런스 경로를 근사 모드로 보존합니다. 근사 오차를 모르는 채로 쓰지 않도록 측정값을 산출물에 남깁니다.
- Inputs:
    config.mode: enum {truth, fast}
    나머지는 REQ-003·REQ-006과 동일
- Outputs:
    rc (fast 모드에서는 raw 없음), slc, sigma0_db
    metadata.mode: "fast" | "truth"
- Constraints:
    fast 모드는 raw 산출물을 만들지 않으며, 요청하면 오류를 냅니다. sinc 지지 폭은 해상도 셀 단위(≥ ±16 셀)입니다. fast 응답은 LFM 스펙트럼 리플이 없는 이상적 응답이라 TBP가 작을수록 truth와 IRW가 벌어집니다(TBP 160에서 2.2%). 그래서 IRW 수락은 TBP ≥ 800에서 판정합니다(Q-15).
- Acceptance Criteria:
    Given BANDSET × GEOM0 점표적, uniform 윈도우, TBP ≥ 800(tp = 10 µs),
    When  fast와 truth로 각각 결상하면,
    Then  두 IRW 차이 ≤ 2%, 피크 RCS 차이 ≤ 0.2 dB이고, 두 모드의 PSLR·ISLR 차이가 reports/fast_mode/에 기록된다.
    Given mode=fast에서 raw 산출물을 요청한 config,
    When  실행하면,
    Then  ConfigError(key="output.products", violated_rule="raw unavailable in fast mode")가 발생한다.
- Tests:
    Unit:        tests/unit/test_fast_mode.py
    Integration: tests/integration/test_fast_vs_truth_integration.py
    E2E:         tests/e2e/test_fast_mode_e2e.py
- Evidence:
    reports/fast_mode/
    evidence_pack/fast_mode/

---

### REQ-011 — 산출물과 메타데이터
- ID: REQ-011
- Title: raw·SLC·σ⁰ 산출물과, 실행 경로에서 자동 생성한 메타데이터를 형식 독립 스키마로 기록한다
- Context: 모의 환경이 산출물을 소비합니다. 레퍼런스의 `model_assumptions`는 수동 기재라 허위 항목이 생겼습니다(F-006).
- Inputs:
    products: raw / rc / slc / beta0_db / sigma0_db (설정된 것만)
    run_context: 실제 실행된 모듈·백엔드·모드
- Outputs:
    산출물 파일: 기본 npy + json, 선택 HDF5 (A6)
    metadata.json: 레이더 파라미터, 펄스별 t_k·위치·속도, fast-time 축(t_win, f_s), 윈도우, 수신기 필터(kind·rolloff), K_cal, mode, synthesis(method·version·params·gate_db), 결상 지연 모델, backend_used ∈ {cpu, gpu}, seed, config_hash, 코드 버전, model_assumptions
- Constraints:
    model_assumptions의 각 항목은 실행된 경로에서 자동 생성해야 하며, 수동 문자열은 금지합니다.
- Acceptance Criteria:
    Given 모든 산출물을 켠 truth 모드 실행,
    When  metadata.json을 JSON Schema로 검증하면,
    Then  스키마 오류 0건이고, 산출물 배열의 shape·dtype이 메타데이터 기재값과 일치한다.
    Given 잡음 on/off, 윈도우 uniform/hamming, mode truth/fast의 조합 실행,
    When  각 실행의 model_assumptions를 비교하면,
    Then  해당 항목(noise, range_window, range_compression, receiver_filter, synthesis_method, processing_delay_model)이 실제 설정값과 100% 일치한다.
- Tests:
    Unit:        tests/unit/test_product_metadata.py
    Integration: tests/integration/test_model_assumptions_integration.py
    E2E:         tests/e2e/test_products_e2e.py
- Evidence:
    reports/products/
    evidence_pack/products/

---

### REQ-012 — 영상 품질 지표 산출 규약
- ID: REQ-012
- Title: PSF·방사 지표를 정의된 규약으로 계산하고, 성립 조건이 안 되는 지표는 산출하지 않는다
- Context: 레퍼런스는 언더샘플 격자에서 PSLR −50 dB를, 잡음 없이 NESZ −76 dB를 보고했습니다(M-02, M-08).
- Inputs:
    slc: complex64 [Ny, Nx]
    target_positions: float64 m [M, 3] (점표적 지표용)
    noise_enabled: bool
- Outputs:
    metrics.json: 표적별 range/azimuth 축 라벨이 붙은 IRW(m), PSLR(dB), ISLR(dB), 위치 오차(px), 피크 RCS(dBsm); noise_enabled일 때만 NESZ(dB)
- Constraints:
    점표적 칩(±16 해상도 셀)을 ≥ 8배 FFT 보간한 뒤 range·azimuth 축별 1D 절단으로 계산합니다. ISLR 주엽 경계는 첫 영점, 적분 범위는 칩 전체(±16 셀)로 정의합니다. 이 규약에서 uniform의 이론 ISLR은 −9.97 dB입니다(무한 적분이면 −9.68 dB).
- Acceptance Criteria:
    Given 해석적으로 생성한 2D sinc 칩 (uniform, 격자 간격 = 해상도/2),
    When  지표를 계산하면,
    Then  IRW 0.886 셀 ±1%, PSLR −13.26 ± 0.1 dB, ISLR −9.97 ± 0.1 dB이다.
    Given noise_enabled=false인 실행,
    When  metrics.json을 생성하면,
    Then  NESZ 키가 존재하지 않는다.
- Tests:
    Unit:        tests/unit/test_quality_metrics.py
    Integration: tests/integration/test_metrics_on_chain_integration.py
    E2E:         tests/e2e/test_psf_bandset_e2e.py
- Evidence:
    reports/quality_metrics/
    evidence_pack/quality_metrics/

---

### REQ-013 — 플랫폼 궤적 입력 (내장 생성 + 외부 상태벡터)
- ID: REQ-013
- Title: 직선 등속 궤적을 생성하거나, 모의 환경이 준 시각 태그 상태벡터를 펄스 시각으로 보간해 PlatformState를 만든다
- Context: 이 모델은 사용자 모의 환경 안에서 쓰이므로 항공기 궤적은 외부 모델이 줄 수 있습니다. 레퍼런스는 내장 직선 궤적만 지원했습니다(L-06).
- Inputs:
    mode: enum {straight_line, external}
    straight_line: 시작 위치 float64 m [3], 속도 m/s ∈ [50, 300], 방위각 deg, 고도 m ∈ [500, 15000]
    external: t float64 s [M] (단조 증가, 표본율 ≥ 50 Hz), 위치 float64 m [M,3] ENU, 속도 float64 m/s [M,3]
    PRF: float Hz, 펄스 수 K: int ≥ 2
- Outputs:
    PlatformState: t_k float64 s [K], 위치 float64 m [K,3], 속도 float64 m/s [K,3]
- Constraints:
    외부 상태벡터는 위치·속도를 함께 쓰는 3차 Hermite 보간을 사용합니다. 펄스 시각이 입력 시간 범위 밖이면 외삽하지 않고 오류를 냅니다.
- Acceptance Criteria:
    Given 가속도 ≤ 1 g, 저크 ≤ 1 g/s인 해석적 곡선 궤적을 50 Hz로 표본화한 외부 상태벡터,
    When  PRF 500 Hz 펄스 시각으로 보간하면,
    Then  해석 궤적 대비 최대 위치 오차 ≤ 0.1 mm이다 (X-band 왕복 위상 약 0.04 rad, π/8 예산의 약 1/10).
    Given 펄스 시각 일부가 외부 입력 시간 범위를 벗어난 config,
    When  PlatformState를 만들면,
    Then  범위를 벗어난 첫 펄스 시각을 담은 오류가 발생하고 산출물은 생성되지 않는다.
- Tests:
    Unit:        tests/unit/test_platform_trajectory.py
    Integration: tests/integration/test_external_trajectory_integration.py
    E2E:         tests/e2e/test_curved_trajectory_focus_e2e.py
- Evidence:
    reports/platform_trajectory/
    evidence_pack/platform_trajectory/

---

## Non-Functional Requirements

### REQ-020 — PSF 정확도, 전 대역 (Accuracy)
- ID: REQ-020
- Title: BANDSET 전 대역에서 점표적 PSF가 이론값과 일치한다
- Context: 다중 대역(Q-03)을 하나의 경로로 지원하므로 대역별로 수락해야 합니다.
- Inputs:
    BANDSET × GEOM0 × window ∈ {uniform, hamming} × 장면 {점표적 단독, 점표적 + 분포면 σ⁰ −20 dB}
- Outputs:
    reports/psf_bandset/summary.json: 조합별 IRW·PSLR·ISLR·오차 에너지
- Constraints:
    방위 이론 IRW는 유효 합성개구 L_eff = min(처리 개구, λR/L_a)로 계산합니다.
- Acceptance Criteria:
    Given 점표적 단독 장면의 6개 조합(BANDSET × window, truth 모드, 잡음 off),
    When  REQ-012 규약으로 지표를 계산하면,
    Then  range·azimuth IRW가 이론값 ±2%, PSLR·ISLR가 이론값 ±0.3 dB를 6개 조합 모두 만족한다.
    Given 12개 조합 전부 (분포면이 포함된 장면은 클러터가 사이드로브를 가리므로 PSF 지표 대신 오차 에너지만 판정),
    When  보간 없이 직접 평가한 기준 BP와 비교하면,
    Then  영상 오차 에너지 ≤ −40 dB를 12개 조합 모두 만족한다.
- Tests:
    Unit:        N/A — 개별 모듈 단위 정확도는 REQ-002/005/006 unit 시험이 담당
    Integration: tests/integration/test_rc_to_bp_integration.py
    E2E:         tests/e2e/test_psf_bandset_e2e.py
- Evidence:
    reports/psf_bandset/
    evidence_pack/psf_bandset/

---

### REQ-021 — 방사 정확도와 NESZ (Accuracy)
- ID: REQ-021
- Title: 점표적 RCS, 분포면 σ⁰, NESZ가 입력값 또는 레이더 방정식 예측과 ±0.5 dB 안에서 일치한다
- Context: σ⁰ 산출물의 신뢰 근거입니다.
- Inputs:
    BANDSET × GEOM0, Pt ∈ {100, 1000} W, F = 3 dB, 잡음 on/off
    NESZ 예측: 결상 사슬과 독립적으로 구현한 레이더 방정식 모듈 (유도 과정을 문서화)
- Outputs:
    reports/radiometry/summary.json
- Constraints:
    NESZ 측정은 표적이 없고 잡음만 있는 장면의 σ⁰ 평균으로 정의합니다(≥ 10⁴ 화소).
- Acceptance Criteria:
    Given BANDSET 각 대역, 잡음 on, 표적 없는 장면,
    When  σ⁰ 영상의 선형 평균을 dB로 바꾸면,
    Then  NESZ 예측 대비 ±0.5 dB이고, Pt를 10배로 올리면 측정 NESZ가 −10.0 ± 0.3 dB 변한다.
    Given BANDSET 각 대역, 잡음 off, σ = 10 m² 점표적과 σ⁰ = −10 dB 분포면,
    When  REQ-007 방법으로 추출하면,
    Then  두 값 모두 입력 대비 ±0.5 dB이다.
- Tests:
    Unit:        tests/unit/test_nesz_prediction.py
    Integration: tests/integration/test_noise_nesz_integration.py
    E2E:         tests/e2e/test_nesz_bandset_e2e.py
- Evidence:
    reports/radiometry/
    evidence_pack/radiometry/

---

### REQ-022 — 기하·위상 정확도와 근사 오차 정량 (Accuracy)
- ID: REQ-022
- Title: 점표적 측위 ≤ 0.1 화소를 보장하고, stop-and-go·평면 ENU 근사 오차를 정량해 허용 한계 안에 둔다
- Context: A2(stop-and-go), A3(평면 ENU) 가정을 검증하는 요건입니다.
- Inputs:
    파라미터 극한: 고도 15 km, 속도 300 m/s, look 75°, 경사거리 ≤ 50 km, BANDSET
- Outputs:
    reports/geometry/approximation_budget.json: 조건별 stop-and-go 위상 오차(rad), 평면 근사 거리 오차(m)
- Constraints:
    raw는 항상 exact 지연으로 합성합니다(REQ-003). 아래 stop-and-go 예산은 결상(BP)이 stop-and-go를 쓸 때의 오차입니다. 근사 오차가 한계를 넘는 조건에서는 결상이 exact 지연 모델로 보정하거나 config 단계에서 거부해야 합니다. 조용히 진행하지 않습니다.
- Acceptance Criteria:
    Given BANDSET × GEOM0, 장면 모서리를 포함한 점표적 9개,
    When  결상하고 피크 위치를 추출하면,
    Then  range·azimuth 측위 오차가 모두 ≤ 0.1 화소이다.
    Given 파라미터 극한 조합,
    When  펄스 내·왕복 중 이동을 포함한 정밀 지연 모델과 stop-and-go 모델의 위상 이력 차를 계산하면,
    Then  상수·선형 성분을 뺀 잔차의 최대값 ≤ π/8 rad이고, 선형 성분이 만드는 방위 이동 ≤ 0.1 화소이다. 어느 하나라도 넘는 조건에서는 보정이 적용되어 보정 후 같은 기준을 만족한다.
    Given 원점에서 수평 50 km 이내, 고도 0~15 km의 점 10⁴개,
    When  ENU → WGS84 → ENU 왕복 변환을 하면,
    Then  최대 왕복 오차 ≤ 1 mm이다 (장면은 원점 접평면 ENU에서 정의하고, 지리좌표 변환은 근사 없는 정확 변환으로 수행).
- Tests:
    Unit:        tests/unit/test_stop_and_go_budget.py
    Integration: tests/integration/test_geolocation_integration.py
    E2E:         tests/e2e/test_point_target_chain_e2e.py
- Evidence:
    reports/geometry/
    evidence_pack/geometry/

---

### REQ-023 — 재현성과 CPU/GPU 등가 (Reliability)
- ID: REQ-023
- Title: 같은 config·seed는 같은 결과를 내고, GPU 경로는 CPU 기준모델과 등가이며 실제로 실행되었음을 증명한다
- Context: 레퍼런스의 등가시험은 GPU가 조용히 CPU로 폴백해도 통과했습니다(F-009).
- Inputs:
    config, seed, backend ∈ {cpu, gpu}
- Outputs:
    metadata.backend_used, 등가시험 결과 json
- Constraints:
    GPU 실패 시 폴백은 허용하되 backend_used에 기록합니다. 등가시험은 backend_used == "gpu"를 단언해야 합니다. GPU가 없는 환경에서 GPU 시험은 skip으로 보고하며 통과로 집계하지 않습니다(레퍼런스 F-010 재발 방지).
- Acceptance Criteria:
    Given 같은 config와 seed로 CPU 2회 실행,
    When  raw·slc를 비교하면,
    Then  비트 단위로 같다.
    Given GPU가 있는 환경에서 BANDSET 점표적·분포면 장면,
    When  CPU와 GPU로 각각 실행하면,
    Then  GPU 실행의 backend_used == "gpu"이고, slc 상대오차 ‖Δ‖/‖ref‖ ≤ 1e-4이다.
    Given GPU가 있는 환경에서 같은 config와 seed로 GPU 2회 실행(같은 장치·드라이버),
    When  raw·slc를 비교하면,
    Then  비트 단위로 같다(원자적 덧셈 순서 등 비결정적 누적 금지).
- Tests:
    Unit:        tests/unit/test_backend_selection.py, tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_raw_bit_identical_over_five_runs
    Integration: tests/integration/test_gpu_cpu_equivalence_integration.py (등가 ≤ 1e-4; ::test_gpu_runs_bit_identical_raw_and_slc — GPU 3회 raw·slc 비트 동일)
    E2E:         tests/e2e/test_reproducibility_e2e.py
- Evidence:
    reports/reproducibility/
    evidence_pack/reproducibility/

---

### REQ-024 — 처리 성능 (Performance)
- ID: REQ-024
- Title: 기준 하드웨어(CPU 8코어, 메모리 8 GB)에서 처리 시간·메모리·비용 모델을 측정해 보고하고, 메모리 상한과 기준 장면 처리 시간 상한을 지킨다
- Context: 오프라인 배치(Q-04)이므로 정확도가 우선이고, 같은 정확도라면 빠를수록 좋습니다. 기준 하드웨어는 CPU 8코어, 메모리 8 GB이며 확장될 수 있습니다(Q-05). 기준 장면과 시간 상한은 트레이드오프 실험(evidence_pack/q06_tradeoff_20261202/) 뒤 정했습니다(Q-06). 상한은 성능 퇴행 판정선이고, "빠를수록 좋음" 원칙은 그대로입니다.
- Inputs:
    기준 장면(Q-06): X 대역 GEOM0, σ⁰ −10 dB 400 m × 400 m 면, 처리 개구 = 방위 3 dB 빔폭 × 0.25(셀 0.35 × 2.26 m), 셀당 산란체 10개, 잡음 on, truth 모드 impulse_fft, 산출물 raw·slc·beta0_db·sigma0_db (radarsim.scenarios.q06_reference_config). 산란체 약 200만 개, 펄스 1350개
    작업자 sweep 장면: 위 장면보다 작은 장면(X GEOM0 면 120 m × 30 m + 점표적, 산란체 45 140개, 펄스 128개)
    기준 하드웨어: CPU 8코어, 메모리 8 GB (Q-05). 확장 하드웨어(더 많은 코어, GPU)는 참고 측정
    병렬 설정: 작업자 수(config), 1 ≤ 작업자 수 ≤ 코어 수
- Outputs:
    reports/performance/benchmark.json: 단계별 시간(raw·압축·BP·보정), 피크 메모리(모든 작업자 합), backend_used, 작업자 수, 반복 횟수, warmup 여부, HW 사양
    reports/performance/req024_reference_{cpu,gpu}.json: 기준 장면의 실행별 전체 사슬 벽시계 시간과 중앙값, 시간 상한과 판정, 프로세스 피크 메모리, HW 사양
    비용 모델 계수: 쌍당 시간 [ns/쌍], 펄스당 고정 시간 [ms/펄스], 작업자 수별 확장 효율 — 트레이드오프 실험의 입력
- Constraints:
    측정 조건(warmup 1회, 반복 ≥ 5회, 중앙값 보고, HW 사양)을 기록하지 않은 수치는 증거로 인정하지 않습니다.
    병렬 실행 결과는 작업자 수와 관계없이 단일 작업자 결과와 비트 동일해야 합니다(REQ-023 재현성).
- Acceptance Criteria:
    Given 기준 하드웨어(CPU 8코어, 메모리 8 GB)와 성능 측정 장면 집합,
    When  truth 모드 전체 사슬을 작업자 1·2·4·8로 warmup 1회 후 5회씩 실행하면,
    Then  benchmark.json이 생성되고 단계별 시간·피크 메모리·측정 조건·비용 모델 계수 필드가 모두 채워진다.
    Given 같은 조건,
    When  피크 메모리를 측정하면,
    Then  모든 작업자를 합친 피크 메모리 ≤ 8 GB이다.
    Given 같은 장면과 seed,
    When  작업자 1과 작업자 8로 raw를 합성하면,
    Then  두 raw가 비트 동일하다.
    Given 기준 하드웨어(CPU 8코어, 메모리 8 GB)와 기준 장면(Q-06),
    When  truth 모드 전체 사슬(run_scenario, 산출물 쓰기 포함)을 작업자 8로 warmup 1회 후 5회 실행하면,
    Then  실행별 벽시계 시간의 중앙값 ≤ 1800 s(30분)이고, 프로세스 피크 메모리 ≤ 8 GB이다.
    Given GPU가 있는 확장 하드웨어와 기준 장면(Q-06),
    When  같은 사슬을 backend=gpu로 warmup 1회 후 5회 실행하면,
    Then  backend_used == "gpu"이고 실행별 벽시계 시간의 중앙값 ≤ 30 s이다. GPU가 없으면 이 기준은 판정하지 않는다(통과로 세지 않음).
- Tests:
    Unit:        tests/unit/test_profiling.py::test_peak_process_memory_is_measured — 프로세스 피크 메모리 계측이 실제 값을 낸다
    Integration: tests/integration/test_parallel_determinism_integration.py — 작업자 1 vs 8 raw·SLC 비트 동일 (impulse_fft, direct, 잡음 on 전체 사슬)
    E2E:         tests/e2e/test_benchmark_e2e.py (benchmark.json 필드, 시간 상한 판정 필드); 기준 장면 수락 실행은 evidence_pack/req024_reference_20261203/run_req024_reference.py (CPU 약 2.5시간, 시험 묶음 밖에서 실행)
- Evidence:
    reports/performance/
    evidence_pack/performance/

---

### REQ-025 — 물리 추적성 (Maintainability)
- ID: REQ-025
- Title: truth 모드의 모든 파라미터는 단위가 있는 물리량이며, 겉모습 튜닝 계수와 사문 config가 없다
- Context: 레퍼런스에서는 겉모습 튜닝 계수(M-09)와 사문 config 키(F-007, F-025)가 반복해서 생겼습니다.
- Inputs:
    config 스키마 (키, 단위, 범위, 소비 모듈)
    소스 트리
- Outputs:
    reports/traceability/config_usage.json: 키별 정의 위치와 읽는 위치
- Constraints:
    config 스키마의 각 키는 단위와 소비 모듈을 선언합니다. 무차원 계수는 물리적 근거(문헌·유도)를 함께 적은 경우에만 허용합니다.
- Acceptance Criteria:
    Given 소스 트리와 config 스키마,
    When  정적 검사로 키 정의와 읽기 위치를 대조하면,
    Then  정의만 있고 읽히지 않는 키가 0건, 단위가 선언되지 않은 truth 모드 키가 0건이다.
    Given truth 모드 실행,
    When  모듈 호출 기록을 확인하면,
    Then  밝기→RCS 변환, R^n 거리 정규화 이득, 영상 영역 곱셈 스페클 함수가 한 번도 호출되지 않는다.
- Tests:
    Unit:        tests/unit/test_config_schema_units.py
    Integration: tests/integration/test_truth_mode_call_trace_integration.py
    E2E:         N/A — 정적 검사와 통합 호출 추적으로 충분
- Evidence:
    reports/traceability/
    evidence_pack/traceability/
