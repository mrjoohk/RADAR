# Requirements — RADAR 고충실도 모의 모델 1단계 (항공기 SAR, L/C/X)

> 입력: `rd/problem_statement.md`, `rd/clarification_log.md`, `rd/assumptions_and_constraints.md`
> 범위: 검토 문서(`review_docs/261128_sar_reference_review.md`) §5.2의 P0와, Q-01~Q-04 답변으로 앞당긴 항목(raw 산출, 2D 파라미터형 안테나, 분포 표적 σ⁰).
> P1 확장(2026-12-05~): P1-3 원인 수준 스페클과 탈상관은 REQ-014 ~ REQ-019입니다. P1-2 물리 산란 모델과 편파(2026-12-07~)는 REQ-026 ~ REQ-030입니다. P1-1 메시 레이트레이싱(2026-12-10~)은 REQ-031 ~ REQ-036입니다. P1-4 장면 정답 데이터 경로(2026-12-14~)는 REQ-037 ~ REQ-042입니다. P1-5 체적 산란과 수면 산란(2026-12-17~)은 REQ-043 ~ REQ-049입니다. 추가 가정은 `rd/assumptions_and_constraints_p1.md`에 있습니다.
> P2 확장(2026-12-18~): P2-1 지구 곡률, 항공기 기동·난류 궤적, 자세와 안테나 지향은 REQ-050 ~ REQ-056입니다. 추가 가정은 `rd/assumptions_and_constraints_p2.md`에 있습니다.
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

## Functional Requirements — P1-3 원인 수준 스페클과 탈상관 (2026-12-05)

> 입력: `rd/problem_statement.md` P1-3 절, `rd/clarification_log.md` Q-16 ~ Q-21, `rd/assumptions_and_constraints_p1.md`.
> 공통 조건: 수락 수치는 X 대역 × GEOM0 기준입니다(R ≈ 7071 m, θ = 45°, ρ_r = 0.25 m, ρ_az ≈ 2.26 m). 상관은 화소 값 s₁·s₂로 |γ| = |Σ s₁s₂*| / √(Σ|s₁|²·Σ|s₂|²)를 해상도 단위 간격의 독립 셀에서 구합니다. 예측값은 IF-08의 독립 기준식으로 계산합니다(사슬 모듈 import 금지, IF-08 독립성 규칙).

### REQ-014 — 기울어진 평면 분포면과 셀 밀도 규칙
- ID: REQ-014
- Title: 임의 법선의 3D 평면 다각형에 σ⁰ 분포면을 만들고, 방사량과 스페클 통계가 면 기울기와 다각형 분할에 맞게 나온다
- Context: P0 분포면은 수평 다각형(z 고정)뿐입니다. 레퍼런스는 면당 산란체 1개라 스페클 통계가 격자 간격에 종속되었습니다(L-16). 기울어진 면은 국부 입사각과 면적 투영이 달라지므로 방사량 규칙을 따로 고정해야 합니다.
- Inputs:
    surface: polygon float64 m [M, 3] (3D 꼭짓점, 동일 평면 오차 ≤ 1 mm) 또는 P0 형식 [M, 2] + z_m
    sigma0_db float ∈ [−60, 10] (참 면적 기준, P1-A2), density int ≥ 10 /해상도 셀, scene seed int
- Outputs:
    Scatterers (REQ-008 계약). 면 부산란체는 면 법선 halfspace 패턴을 가집니다.
- Constraints:
    부산란체 σ의 합은 σ⁰ × 참 면적입니다. 영상 해상도 셀 하나에 대응하는 면 위 면적 ρ_r·ρ_az / |n̂·n̂_sp|마다 평균 density개 이상이 들어가도록 개수를 정합니다(개구 안에서 가장 불리한 값 기준).
    통계 수락(지수·K 분포 K-S, ν̂)은 density = 40에서 판정합니다. 부산란체 수가 유한하면 단일 look ENL ≈ 1/(1 + 1/N_eff)이고(X × GEOM0에서 N_eff ≈ 3.2·density), density 10에서는 ENL ≈ 0.97이라 독립 셀 10⁴개 K-S가 이 편차를 검출합니다(Q-22).
    펄스마다 n̂·LOS ≤ 0이면 그 펄스에서 면의 기여는 0입니다. 다른 물체의 그림자는 다루지 않습니다(P1-A1, P1-1).
    새 키를 쓰지 않은 config는 P0와 비트 동일합니다.
- Acceptance Criteria:
    Given σ⁰ = −10 dB 평면 3개(수평, 레이더 쪽으로 거리 방향 +20° 기울기, 반대쪽 −20° 기울기), density = 40, 잡음 off, X × GEOM0,
    When  결상하고, 각 면을 레이더 기하로 격자에 투영한 영역에서 경계로부터 3 해상도 단위 안쪽의 β⁰ 평균을 구하면,
    Then  각 면의 β⁰ 평균이 σ⁰ / |n̂·n̂_sp| 대비 ±0.5 dB이고, 단일 look 강도 표본(독립 셀 ≥ 10⁴개)의 지수분포 적합 K-S p ≥ 0.05이다.
    Given 개구의 모든 펄스에서 n̂·LOS < 0인(레이더를 등진) 면을 표적 목록 끝에, 다른 표적의 거리·방위 범위 안에 넣은 장면(수신창·펄스 수가 같도록, 설계 결정 P1-D3),
    When  raw와 SLC를 만들면,
    Then  그 면을 뺀 장면의 raw·SLC와 비트 동일하다.
    Given 같은 400 m × 400 m 수평 영역을 다각형 1개와 삼각형 64개로 각각 정의한 두 장면(density = 10, 잡음 off),
    When  각 장면의 단일 look ENL과 평균 β⁰를 구하면,
    Then  ENL 차 ≤ 0.1이고 평균 β⁰ 차 ≤ 0.2 dB이다.
    Given 꼭짓점 하나가 평면에서 1 mm 넘게 벗어난 다각형,
    When  장면을 만들면,
    Then  SceneError("non-planar polygon")가 발생하고 산출물은 생성되지 않는다.
    Given P0의 기준 config 세트(새 키 없음),
    When  run_scenario를 실행하면,
    Then  raw·SLC의 sha256이 P1-3 작업 전에 기록한 기준 해시와 같다.
- Tests:
    Unit:        tests/unit/test_tilted_surface.py
    Integration: tests/integration/test_tilted_surface_radiometry_integration.py
    E2E:         tests/e2e/test_tessellation_independence_e2e.py
- Evidence:
    reports/p1_speckle/tilted_surface/
    evidence_pack/p1_speckle/tilted_surface/

---

### REQ-015 — 개구 내 aspect 탈상관 (부개구 look)과 공간 상관
- ID: REQ-015
- Title: 한 촬영 안의 두 부개구 영상 상관이 도플러 스펙트럼 겹침을 따르고, 다중 look ENL과 강도 공간 상관이 이론과 맞는다
- Context: 레퍼런스의 영상 영역 스페클은 화소별 백색이라 해상도 상관 길이가 없었습니다(M-06). 원인 수준 스페클이면 aspect가 달라질 때의 탈상관과 공간 상관이 기하에서 저절로 생겨야 합니다.
- Inputs:
    부개구 선택: 중심 각 φ_c rad(정측면 기준 방위 사각), 폭 Ψ_sub rad (> 0, 3 dB 빔 안)
    분포면 장면 (REQ-009, REQ-014)
- Outputs:
    부개구 SLC (같은 지상 격자, complex64)
    평가 지표: 복소 상관 |γ|, N-look ENL, 강도 정규화 자기공분산 C_I(Δr, Δa)
- Constraints:
    부개구 영상은 같은 격자에 결상하므로 영상 정합을 하지 않습니다.
    상관 예측은 방위 안테나 패턴(왕복)과 방위 윈도우를 가중한 두 부개구 도플러 스펙트럼의 겹침 적분입니다.
    다중 look은 각 look을 자기 평균 강도로 정규화한 뒤 평균합니다.
- Acceptance Criteria:
    Given σ⁰ = −10 dB 수평면, density = 10, 잡음 off, 3 dB 빔 안에서 폭이 같은 두 부개구를 겹침 비율 {0, 0.25, 0.5, 0.75}로 결상,
    When  독립 셀 ≥ 10⁴개에서 두 부개구 SLC의 |γ|를 추정하면,
    Then  각 |γ|가 가중 스펙트럼 겹침 예측 대비 ±0.05이다(겹침 0이면 |γ| ≤ 0.05).
    Given 같은 장면에서 겹치지 않는 부개구 4개를 정규화해 평균한 강도 영상,
    When  독립 셀 ≥ 10⁴개로 ENL을 구하면,
    Then  ENL = 4.0 ± 0.4이다.
    Given 전체 개구·균일 윈도우의 단일 look SLC,
    When  거리·방위 지연 0 ~ 3 해상도 단위에서 강도 정규화 자기공분산을 구하면,
    Then  이론값 |R_h(Δ)|²(정규화 PSF 자기상관의 크기 제곱) 대비 절대오차 ≤ 0.05이다.
    Given 3 dB 빔을 벗어나는 부개구 중심 각,
    When  config를 검증하면,
    Then  ConfigError(key="processing.subaperture", violated_rule="outside_beam")가 발생한다.
- Tests:
    Unit:        tests/unit/test_speckle_metrics.py
    Integration: tests/integration/test_subaperture_decorrelation_integration.py
    E2E:         tests/e2e/test_multilook_enl_e2e.py
- Evidence:
    reports/p1_speckle/aspect_decorrelation/
    evidence_pack/p1_speckle/aspect_decorrelation/

---

### REQ-016 — K-분포 텍스처 스페클
- ID: REQ-016
- Title: 분포면의 σ⁰를 감마 텍스처로 변조해, 단일 look 강도가 형상 ν의 K-분포를 따르게 한다
- Context: 도심·해면 같은 불균질 클러터는 강도 꼬리가 지수분포보다 두껍습니다. 텍스처를 영상이 아니라 부산란체 σ에 넣어야 원인 수준 생성 원칙(M-06)을 지킵니다(Q-17, Q-21).
- Inputs:
    surface.texture: {model: "gamma", nu float ∈ [0.5, 100], patch_m float > 0}
- Outputs:
    Scatterers: 패치별 텍스처 τ를 곱한 부산란체 σ
- Constraints:
    면 좌표의 한 변 patch_m 정사각 패치마다 τ ~ Gamma(형상 ν, 척도 1/ν)를 독립으로 뽑습니다(P1-A4). 그래서 면 σ 합의 기댓값은 σ⁰ × 참 면적입니다.
    texture 키가 없으면 난수를 뽑지 않으며 P0와 비트 동일합니다.
- Acceptance Criteria:
    Given σ⁰ = −10 dB 수평면, ν ∈ {1, 4}, patch_m ≥ 4·ρ_az, density = 40(REQ-014 통계 수락 조건), 잡음 off,
    When  패치 중심에서 단일 look 강도를 패치당 하나씩, 장면마다 2000개 이상 모으고, seed가 다른 독립 장면 4개를 실행하면,
    Then  첫 장면의 K-분포(형상 ν, 평균 σ⁰ 환산값) 적합 K-S p ≥ 0.05이고, 장면 4개의 패치를 합친 모멘트 추정 ν̂ = 1/(⟨I²⟩/(2⟨I⟩²) − 1)가 ν 대비 ±25%이며(Q-23), 첫 장면의 면 평균 β⁰가 무텍스처 예측 대비 ±0.5 dB이다.
    Given nu = 0 또는 patch_m = 0인 config,
    When  config를 검증하면,
    Then  ConfigError(violated_rule="out_of_range")가 발생한다.
- Tests:
    Unit:        tests/unit/test_texture_field.py
    Integration: tests/integration/test_k_distribution_speckle_integration.py
    E2E:         N/A — 통합 시험이 장면 → raw → SLC → 평가 전 사슬을 실행함
- Evidence:
    reports/p1_speckle/texture/
    evidence_pack/p1_speckle/texture/

---

### REQ-017 — 두 촬영의 장면 공유와 기선(InSAR) 탈상관
- ID: REQ-017
- Title: 같은 장면을 두 평행 궤적으로 촬영한 SLC 쌍의 간섭 coherence와 위상이 기선 이론을 따른다
- Context: 레퍼런스는 영상 위상을 균일 난수로 덮어써 InSAR가 불가능했습니다(M-06). 원인 수준 장면이면 같은 장면을 다른 궤적에서 볼 때 coherence와 높이 위상이 기하에서 나와야 합니다.
- Inputs:
    scene.seed int ≥ 0 (기본 = run.seed)
    두 config: 장면 정의와 scene.seed는 같고, 궤적(평행 직선, 수직 기선 B⊥ m)과 run.seed는 다름
- Outputs:
    같은 격자의 SLC 두 개. 평가 지표로 간섭 coherence |γ|와 간섭 위상 φ = arg(s₁s₂*)
- Constraints:
    부산란체 집합은 장면 정의와 scene.seed만의 함수입니다. 궤적, 레이더 외 설정, run.seed, 백엔드에 무관하게 비트 동일합니다.
    잡음 난수는 run.seed에서 따로 만듭니다. BP가 두 영상을 같은 지상 격자에 결상하므로 영상 정합을 하지 않습니다(P1-A3).
- Acceptance Criteria:
    Given 장면 정의·scene.seed가 같고 궤적·run.seed가 다른 두 config,
    When  각각 장면을 만들면,
    Then  두 Scatterers의 모든 배열이 비트 동일하다.
    Given σ⁰ = −10 dB 수평면, 잡음 off, 균일 거리 윈도우, 평행 궤적 B⊥ ∈ {0, 110 m, 220 m},
    When  두 SLC의 |γ|를 독립 셀 ≥ 10⁴개로 추정하면,
    Then  |γ|가 1 − Δf/B (Δf = f_c·B⊥ / (R·tan θ_loc), 예측 1.00 / 0.75 / 0.50) 대비 ±0.05이고, B⊥ = 0이면 |γ| ≥ 0.99이다.
    Given B⊥ = 0, 잡음 on, run.seed가 서로 다르고, σ⁰를 NESZ 예측값과 같게 둔 수평면(SNR = 1),
    When  |γ|를 추정하면,
    Then  |γ| = SNR/(1 + SNR) = 0.50 ± 0.05이다.
    Given 거리 방향 +10° 기울기 면과 수평면, B⊥ = 110 m, 잡음 off,
    When  기울어진 면의 간섭 위상을 면 위 높이 h에 대해 선형 적합하면,
    Then  기울기가 k_z = 4πB⊥ / (λ·R·sin θ) 대비 ±5%이고, 수평면의 평균 위상 |φ̄| ≤ 0.05 rad이다.
- Tests:
    Unit:        tests/unit/test_scene_seed_sharing.py
    Integration: tests/integration/test_baseline_decorrelation_integration.py
    E2E:         tests/e2e/test_insar_pair_e2e.py
- Evidence:
    reports/p1_speckle/baseline_decorrelation/
    evidence_pack/p1_speckle/baseline_decorrelation/

---

### REQ-018 — 촬영 간 시간 탈상관 (부산란체 변위)
- ID: REQ-018
- Title: 두 촬영 사이에 부산란체를 seed 고정 가우시안으로 변위시키면, coherence가 LOS 변위 분산의 이론식을 따르고 변위한 영역에만 국한된다
- Context: 변화 탐지(CCD)와 시간 탈상관 분석은 촬영 사이 장면 변화가 원인 수준이어야 합니다(Q-20). 촬영 안에서는 장면이 정지해 있다고 둡니다.
- Inputs:
    scene.epoch: {sigma_m: [σ_x, σ_y, σ_z] float64 m ≥ 0, seed: int ≥ 0, targets: list[str] (기본 전체)}
- Outputs:
    변위된 Scatterers (위치만 바뀜, σ·위상·패턴은 같음)
- Constraints:
    변위는 장면 seed와 분리된 epoch seed 스트림으로 점(미세점 포함)마다 독립으로 뽑습니다(P1-A6).
    sigma_m = 0이거나 epoch 키가 없으면 변위가 없고 원 장면과 비트 동일합니다.
- Acceptance Criteria:
    Given B⊥ = 0, 잡음 off, σ⁰ = −10 dB 수평면, 등방 변위 σ = 1.65 mm와 2.91 mm(예측 |γ| = 0.80, 0.50),
    When  변위 전후 두 SLC의 |γ|를 독립 셀 ≥ 10⁴개로 추정하면,
    Then  |γ|가 exp(−½·(4π/λ)²·σ_LOS²) 대비 ±0.05이고, 두 영상의 평균 강도 차 ≤ 0.2 dB이다.
    Given 면 A만 변위(σ = 2.91 mm)하고 면 B는 정지시킨 장면 쌍,
    When  면별로 |γ|를 구하면,
    Then  A는 0.50 ± 0.05, B는 ≥ 0.99이다.
    Given sigma_m에 음수 또는 비유한 값이 있는 config,
    When  config를 검증하면,
    Then  ConfigError(violated_rule="out_of_range")가 발생한다.
- Tests:
    Unit:        tests/unit/test_epoch_displacement.py
    Integration: tests/integration/test_temporal_decorrelation_integration.py
    E2E:         tests/e2e/test_insar_pair_e2e.py
- Evidence:
    reports/p1_speckle/temporal_decorrelation/
    evidence_pack/p1_speckle/temporal_decorrelation/

---

### REQ-019 — 미세 군집 부산란체 (고유 이방성)
- ID: REQ-019
- Title: 부산란체를 크기 D 안의 미세점 M개로 만들어, 고립 표적의 aspect 탈상관과 높이 폭에 의한 기선 탈상관이 이론대로 나온다
- Context: 실제 산란 요소는 점이 아니라 크기가 있어 보는 방향에 따라 응답이 바뀝니다(Q-19). 균질 분포면에서는 이 구조가 2차 통계를 바꾸지 않으므로(P1-A8), 고립 표적과 높이 폭이 있는 면에서 효과를 확인합니다.
- Inputs:
    microstructure: {m: int ∈ [2, 64], size_m: [D_u, D_v, D_n] float64 m ≥ 0 (면 좌표 두 축과 법선)}. 분포면 또는 점표적에 붙임
- Outputs:
    Scatterers: 부산란체마다 미세점 m개(상자 안 균일 위치, 독립 균일 위상, σ는 m등분)
- Constraints:
    σ 합은 보존합니다. 분포면에 붙인 군집은 면 내 크기 D_u, D_v가 각각 0.5·min(ρ_r, ρ_az) 이하, 점표적에 붙인 군집은 세 성분이 각각 max(ρ_r, ρ_az) 이하이고(설계 결정 P1-D2, Q-22로 개정), 미세점까지 센 총수는 10⁷개 이하입니다.
    microstructure 키가 없으면 P0·REQ-014와 비트 동일합니다.
- Acceptance Criteria:
    Given 미세 군집 점표적 1000개 이상(m = 16, 방위 크기 D = 1 m, 다른 축 0, 서로 8 해상도 단위 이상 간격), 처리 개구 0.5·θ_az(ρ_az ≈ 1.13 m), 잡음 off,
    When  방위 각 간격이 부개구 폭 Ψ인 인접 두 부개구 SLC에서 표적 피크 복소 진폭의 상관을 구하면,
    Then  |γ|가 균일 상자 특성함수를 두 부개구에 걸쳐 적분한 예측(약 0.7) 대비 ±0.05이고, D = 0(점)이면 |γ| ≥ 0.99이다.
    Given 높이 폭 D_n = 0.3 m의 미세 군집 수평면, B⊥ = 110 m, 잡음 off,
    When  두 촬영 SLC의 |γ|를 추정하면,
    Then  |γ|가 γ_geo·|sinc(k_z·D_n/2)| (sinc(x) = sin x / x, 예측 약 0.75 × 0.73 = 0.55) 대비 ±0.05이다.
    Given 같은 수평면에 높이 폭 0의 미세 군집을 붙인 장면과 붙이지 않은 장면(같은 density),
    When  두 부개구 look의 |γ|(겹침 0.5)와 평균 β⁰를 비교하면,
    Then  |γ| 차 ≤ 0.03이고 평균 β⁰ 차 ≤ 0.2 dB이다.
    Given m = 1 또는 면 내 크기가 해상도 단위의 절반을 넘는 config,
    When  config를 검증하면,
    Then  ConfigError가 발생하고 산출물은 생성되지 않는다.
- Tests:
    Unit:        tests/unit/test_microcluster.py
    Integration: tests/integration/test_microcluster_anisotropy_integration.py
    E2E:         tests/e2e/test_insar_pair_e2e.py
- Evidence:
    reports/p1_speckle/microcluster/
    evidence_pack/p1_speckle/microcluster/

---

## Functional Requirements — P1-2 물리 산란 모델과 편파 (2026-12-07)

> 입력: `rd/problem_statement.md` P1-2 절, `rd/clarification_log.md` Q-24 ~ Q-27, `rd/assumptions_and_constraints_p1.md` P1-2 절(P1-A9 ~ P1-A16).
> 공통 조건: 수락 수치는 X 대역(f_c 9.65 GHz, λ ≈ 3.11 cm) × GEOM0 기준입니다. 이 절에서 k는 볼츠만 상수가 아니라 파수 k = 2π/λ(X 대역 ≈ 202 rad/m)입니다. 편파 지표는 같은 config에서 radar.polarization만 바꾼 실행들의 SLC로 구합니다. 상관 |γ|와 독립 셀은 P1-3 공통 정의를 따릅니다. 예측값은 IF-08의 독립 기준식으로 계산합니다(사슬 모듈 import 금지). 기준 토양 SOIL0 = {m_v 0.20, 모래 40 %, 점토 20 %}입니다. config의 복소수는 [실수부, 허수부] 두 원소 목록으로 씁니다(YAML·JSON에 복소 리터럴이 없음).
> 기하 기호: k̂ = −LOS(레이더 → 산란체 단위 벡터, 기존 계약의 LOS는 산란체 → 레이더), n̂ = 면 법선, θ_loc = arccos(n̂·LOS) = 국부 입사각입니다.

### REQ-026 — 재질 유전율과 프레넬 계수
- ID: REQ-026
- Title: 재질 이름이나 물리 변수에서 복소 유전율을 구하고, 그 유전율로 H·V 프레넬 반사 계수를 계산한다
- Context: 분포면 산란 모델(REQ-027)의 세기와 편파비는 유전율과 프레넬 계수로 정해집니다. 지금은 재질 개념이 없어 토양 수분이나 재질 차이를 영상에 반영할 수 없습니다(L-15, Q-26).
- Inputs:
    surface.material: {name ∈ {soil, water, concrete, asphalt, metal}, soil: {...}, water: {...}} 또는 {eps: [ε′ float ≥ 1, ε″ float ≥ 0]}
    surface.material.soil: {mv float cm³/cm³ ∈ [0, 0.5], sand_pct float ∈ [0, 100], clay_pct float ∈ [0, 100], 합 ≤ 100}(name = soil일 때 필수)
    surface.material.water: {salinity_ppt float ∈ [0, 40], temp_c float ∈ [0, 40]}(name = water일 때 필수)
    f_c: float Hz, θ: float rad ∈ [0, π/2)
- Outputs:
    eps: complex128, ε′ − jε″ (e^{jωt} 규약), metal은 완전 도체 표시
    R_h(θ), R_v(θ): complex128, |R| ≤ 1
- Constraints:
    토양은 Hallikainen(1985) 다항식이고, 2차 출처 둘 이상이 일치하는 1.4·6·8·10 GHz 행 사이에서 계수를 주파수에 대해 선형 보간합니다. 1.0 ≤ f_c < 1.4 GHz(L 대역 하한은 REQ-001)는 1.4 GHz 행, 10 GHz 초과는 10 GHz 행으로 외삽하고 경고합니다. 물은 Debye형 Klein-Swift(1977)이고, S = 0은 증류수 식, S > 0은 해수 식입니다. 원문이 1.43 GHz에서 적합하고 X 대역 아래 정확도를 밝히므로 f_c ≥ 8 GHz, 그리고 적합 범위(염도 4–35 ‰, 온도 5–30 °C) 밖에서 외삽 경고를 남깁니다. 콘크리트·아스팔트는 ITU-R P.2040-4 Table 3 식(ε′ = a·f^b, σ = c·f^d, ε″ = 17.98σ/f, f는 GHz)을 f_c에서 계산합니다. 계수에는 출처 표 번호·쪽을 함께 기록하고, 출처를 확인하지 못한 재질은 이름 목록에서 뺍니다(P1-A13, Q-28).
    R_h = (cos θ − √(ε − sin²θ)) / (cos θ + √(ε − sin²θ)), R_v = (ε cos θ − √(ε − sin²θ)) / (ε cos θ + √(ε − sin²θ))입니다. 완전 도체는 R_h = −1, R_v = +1입니다.
- Acceptance Criteria:
    Given 실수 ε = 4,
    When  θ ∈ [0°, 89°]를 0.01° 간격으로 R_h, R_v를 계산하고, 해석 브루스터각 θ_B = arctan √ε(63.435°)에서 따로 R_v를 계산하면,
    Then  격자 위 |R_v| 최솟값의 위치가 θ_B ± 0.01° 안에 있고, |R_v(θ_B)| ≤ 1e-9이며, R_v(0) = −R_h(0) = 1/3(오차 ≤ 1e-12)이고, 모든 격자점에서 |R_h|, |R_v| ≤ 1이다.
    Given 토양(SOIL0와 다른 토양 조직 하나, 계수 행 주파수 1.4·6·8·10 GHz와 그 사이 주파수 하나, m_v ∈ {0.1, 0.3}),
    When  유전율을 계산하면,
    Then  IF-08이 원문에서 따로 옮긴 계수로 계산한 값과 ε′·ε″ 상대 오차 ≤ 1e-12이다(옮김 오류 검출). 원문이 측정값을 보고한 조합은 측정값 대비 편차를 `evidence_pack/p1_scattering/dielectric/reference_values.json`에 출처와 함께 기록한다(다항식 적합 잔차, 판정 아님).
    Given 순수한 물과 바닷물(35 ‰, 20 °C), BANDSET 세 주파수,
    When  유전율을 계산하면,
    Then  L 대역은 Klein-Swift 원문에 실린 값 대비 ε′·ε″ 각각 ±2 %이고, C·X 대역은 독립 모델 Meissner·Wentz(2004) 대비 ±10 %이며(차이를 evidence에 기록), X 대역 실행에는 경고 `DIELECTRIC_EXTRAPOLATED`가 남는다.
    Given 콘크리트·아스팔트(ITU-R P.2040-4 Table 3 계수)와 BANDSET 세 주파수,
    When  유전율을 계산하면,
    Then  모든 계수에 출처(문헌, 표 번호·쪽)가 있고, IF-08이 따로 옮긴 계수로 계산한 값과 ε′·ε″ 상대 오차 ≤ 1e-12이다.
    Given f_c = 1.3 GHz의 토양, m_v = 0.6인 토양, 등록되지 않은 재질 이름(예: "granite"), name과 eps가 모두 없는 material,
    When  config를 검증하면,
    Then  첫째는 경고 `DIELECTRIC_EXTRAPOLATED`가 metadata.warnings에 기록되고, 둘째는 ConfigError(violated_rule="out_of_range"), 셋째는 ConfigError(violated_rule="invalid_choice"), 넷째는 ConfigError(violated_rule="missing_required")가 발생한다.
- Tests:
    Unit:        tests/unit/test_dielectric.py, tests/unit/test_fresnel.py
    Integration: N/A — 유전율이 영상에 미치는 영향은 REQ-027 통합 시험이 확인함
    E2E:         N/A — 사슬 전체는 REQ-027·REQ-029가 확인함
- Evidence:
    reports/p1_scattering/dielectric/
    evidence_pack/p1_scattering/dielectric/

---

### REQ-027 — 분포면 거칠기 산란 모델과 입사각 의존 σ⁰ (SPM, Oh)
- ID: REQ-027
- Title: 분포면의 채널별 σ⁰를 재질·거칠기·펄스별 국부 입사각에서 SPM 또는 Oh 모델로 구한다
- Context: 지금 σ⁰는 사용자 지정 상수라 입사각·재질·편파와 무관합니다(P1-A2). 실제 분포면은 입사각이 커질수록 어두워지고, 거칠기와 수분에 따라 HH/VV/HV 세기가 다릅니다(L-14, L-19, Q-25).
- Inputs:
    surface.scattering(spm): {model "spm", rms_height_m float > 0, corr_length_m float > 0, correlation ∈ {gaussian, exponential}} — 모두 필수, 기본값 없음
    surface.scattering(oh): {model "oh", rms_height_m float > 0, corr_length_m float > 0(선택, kl 경고에만 씀), rho_hhvv [re, im](선택, |ρ| ≤ 1)}
    surface.material: REQ-026
    radar.polarization: REQ-028, f_c: float Hz
- Outputs:
    펄스별 σ⁰_pq(θ_loc): float64 선형 ≥ 0, pq ∈ {hh, vv, hv}
    SPM 동일 편파 위상 arg(R_s·R_p*): float64 rad
- Constraints:
    SPM(1차): σ⁰_pp = 4k⁴s²l²cos⁴θ|α_pp|²·exp(−k²l²sin²θ)(gaussian), 8k⁴s²l²cos⁴θ|α_pp|² / (1 + 4k²l²sin²θ)^{3/2}(exponential). α_hh = R_s = (cos θ − √(ε − sin²θ)) / (cos θ + √(ε − sin²θ)), α_vv = R_p = (ε − 1)(sin²θ − ε(1 + sin²θ)) / (ε cos θ + √(ε − sin²θ))². metal은 극한 α_hh = −1, α_vv = −(1 + sin²θ)/cos²θ를 씁니다. σ⁰_hv = 0. 유효 범위는 ks < 0.3이고, gaussian은 rms 기울기 √2·s/l < 0.3도 요구합니다(exponential은 rms 기울기가 정의되지 않아 ks만 봅니다).
    Oh(1992): √p = 1 − (2θ/π)^{1/(3Γ0)}·e^{−ks}, q = 0.23·√Γ0·(1 − e^{−ks}), g = 0.7·[1 − exp(−0.65(ks)^{1.8})], σ⁰_vv = g·cos³θ·(Γ_v + Γ_h)/√p, σ⁰_hh = p·σ⁰_vv, σ⁰_hv = q·σ⁰_vv. Γ0 = |(1 − √ε)/(1 + √ε)|², Γ_h = |R_h|², Γ_v = |R_v|²입니다. 유효 범위 0.1 ≤ ks ≤ 6이고, 맨땅 토양 측정에서 만든 경험식이라 재질은 soil만 허용합니다.
    θ는 펄스별 국부 입사각 θ_loc입니다. config 단계에서 면이 레이더를 향하는 펄스(n̂·LOS > 0)만으로 θ_loc 범위를 구해, SPM 0°~70°, Oh 10°~70°를 벗어나면 거부합니다. 레이더를 등지는 펄스는 P1-3처럼 기여 0이고 범위 검사에서 뺍니다.
    키 조합 규칙(경계 조건표, P1-2 절): 면은 sigma0_db와 scattering 중 정확히 하나를 가지고, scattering에는 material이 필요하며, scattering 면이 있으면 radar.polarization이 필요합니다. water는 SPM 면의 재질로만 쓰고, 해면 파랑 스펙트럼은 P1-5입니다.
- Acceptance Criteria:
    Given SPM, θ ∈ {20°, 40°, 60°}, 재질 metal(완전 도체)과 ε = 10¹⁰,
    When  σ⁰_hh, σ⁰_vv를 계산하고 s를 유효 범위 안에서 두 배로 하면,
    Then  σ⁰_vv/σ⁰_hh가 [(1 + sin²θ)/cos²θ]² 대비 metal은 ±1e-9 dB, ε = 10¹⁰은 ±0.01 dB이고, s를 두 배로 하면 두 채널이 각각 6.02 ± 0.01 dB 커진다.
    Given SOIL0 수평면, density 10, 잡음 off, look ∈ {30°, 45°, 60°}, SPM(s = 1 mm, l = 10 mm, gaussian, ks ≈ 0.20, 독립 셀 ≥ 2000)과 Oh(s = 5 mm, ks ≈ 1.0, 독립 셀 ≥ 10⁴) 면 각각,
    When  HH·VV(Oh는 HV도) 실행의 σ⁰ 산출물을 독립 셀에서 평균하면,
    Then  채널별 평균 σ⁰가 셀별 θ_loc에서 구한 모델 예측의 평균 대비 ±0.5 dB이고, σ⁰_hh/σ⁰_vv(Oh는 σ⁰_hv/σ⁰_vv도)가 예측 대비 ±0.3 dB이며, look 30° → 60°에서 σ⁰가 예측과 같은 방향으로 감소한다.
    Given SPM 면 s = 3 mm(X 대역 ks ≈ 0.61), Oh 면의 재질이 concrete, rms_height_m = 0, radar.polarization 없이 scattering 면을 둔 config, sigma0_db와 scattering을 함께 둔 면, |rho_hhvv| = 1.2,
    When  config를 검증하면,
    Then  차례로 ConfigError(violated_rule="model_out_of_validity"), ConfigError("model_out_of_validity"), ConfigError("out_of_range"), ConfigError("missing_required"), ConfigError("conflicting_fields"), ConfigError("out_of_range")가 발생한다.
- Tests:
    Unit:        tests/unit/test_surface_scattering_models.py
    Integration: tests/integration/test_incidence_dependent_sigma0_integration.py
    E2E:         N/A — 통합 시험이 장면 → raw → SLC → σ⁰ → 평가 전 사슬을 실행함
- Evidence:
    reports/p1_scattering/surface_models/
    evidence_pack/p1_scattering/surface_models/

---

### REQ-028 — 편파 채널 실행과 채널 간 간섭성
- ID: REQ-028
- Title: 실행마다 편파 채널 하나를 만들고, 같은 장면의 채널 실행들이 서로 간섭 가능하게 한다
- Context: 편파 분해·HH-VV 상관 분석에는 같은 장면의 여러 채널이 위상까지 맞아야 합니다. 실행당 채널 하나로 두면 산출물·평가 계약을 바꾸지 않고, 장면 seed로 채널 간 간섭성을 얻습니다(Q-24).
- Inputs:
    radar.polarization: str ∈ {HH, HV, VH, VV}, 없으면 편파 무관 실행(P0·P1-3과 같음)
    scene.seed: int ≥ 0
- Outputs:
    raw·SLC·β⁰·σ⁰: 그 채널의 산출물(형태는 지금과 같음)
    metadata.polarization: {channel str, basis "BSA"}. 편파 무관 실행에서는 키를 생략합니다
    metadata.model_assumptions: 편파 기준(BSA), 면별 산란 모델·유전율 모델 항목을 실행 경로에서 자동 생성(REQ-011)
- Constraints:
    부산란체의 채널별 복소 진폭은 P1-A10으로 만듭니다. φ′·φ″는 IF-09가 scene 스트림과 따로 만든 전용 스트림에서, 채널과 무관하게 항상 같은 순서·개수로 뽑습니다. 그래서 polarization만 다른 실행들이 같은 진폭 기반을 공유합니다. 상호성 S_hv = S_vh입니다. 열잡음 스트림은 채널마다 독립으로 유도합니다(유도식은 IF-09 설계에서 고정). REQ-023의 CPU·GPU 등가와 실행 간 재현성은 채널마다 성립합니다.
    polarization 키가 없으면 새 난수를 뽑지 않으며, P0·P1-3과 비트 동일합니다. 점표적 scattering_matrix, 정준 표적 orientation_deg, scattering 면은 polarization이 있어야 씁니다(없으면 ConfigError(missing_required)).
- Acceptance Criteria:
    Given SOIL0 SPM 수평면(s = 1 mm, l = 10 mm, 독립 셀 ≥ 10⁴), 잡음 off,
    When  polarization만 HH와 VV로 바꿔 두 번 실행하고 두 SLC의 상관을 구하면,
    Then  |γ_hhvv| ≥ 0.98이고 arg⟨s_hh·s_vv*⟩가 예측 arg(R_s·R_p*) 대비 ±5°이다.
    Given SOIL0 Oh 수평면(s = 5 mm, 독립 셀 ≥ 10⁴), 잡음 off,
    When  HH·HV 실행의 상관과, rho_hhvv = [0.5, 0]으로 둔 HH·VV 실행의 상관을 구하면,
    Then  |γ_hhhv| ≤ 0.05이고 |γ_hhvv| = 0.50 ± 0.05이다.
    Given SOIL0 Oh 면(교차 편파가 0이 아님)과, 면 밖에 독립 셀 ≥ 10⁴개인 빈 영역이 있는 장면,
    When  HV와 VH를 잡음 off로 각각 실행하고, 잡음 on으로 다시 각각 실행하면,
    Then  잡음 off의 두 SLC는 비트 동일하고, 잡음 on에서 빈 영역의 두 SLC 상관은 |γ| ≤ 0.05이다.
    Given P0 기준 config 5종(`evidence_pack/p1_speckle/p0_regression_hashes_20261205.json`)과, P1-3 수락 장면 config 6종(REQ-014 ~ REQ-019마다 하나, P1-2 코드 변경 전에 해시를 `evidence_pack/p1_scattering/p13_regression_hashes.json`에 기록),
    When  P1-2 구현 뒤 실행하면,
    Then  산출물 해시가 두 기록과 같다.
    Given polarization = "RR", 또는 polarization 없이 scattering_matrix를 준 점표적,
    When  config를 검증하면,
    Then  각각 ConfigError(violated_rule="invalid_choice"), ConfigError("missing_required")가 발생하고, 편파 실행의 metadata는 스키마 검증을 통과하며 polarization.channel·basis와 model_assumptions의 새 항목을 담는다.
- Tests:
    Unit:        tests/unit/test_polarimetric_amplitudes.py
    Integration: tests/integration/test_polarimetric_coherence_integration.py
    E2E:         N/A — 통합 시험이 채널별 전 사슬 실행을 포함함. 네 채널 장면은 REQ-029 E2E가 다룸
- Evidence:
    reports/p1_scattering/polarimetric_coherence/
    evidence_pack/p1_scattering/polarimetric_coherence/

---

### REQ-029 — 정준·점 표적의 산란 행렬
- ID: REQ-029
- Title: 정준 표적은 도체 이론 산란 행렬을, 점표적은 사용자가 준 산란 행렬을 채널별 진폭으로 쓴다
- Context: 삼면각·이면각은 편파 SAR 보정과 분해 검증의 표준 표적입니다. 홀수 반사(삼면각)와 짝수 반사(이면각)의 위상 차이가 재현돼야 편파 분해 알고리즘을 시험할 수 있습니다(Q-27).
- Inputs:
    canonical: shape ∈ {plate, dihedral, trihedral, sphere}, dims_m, orientation_deg float(dihedral만, 시선축 회전 ψ)
    point: scattering_matrix [[hh, hv], [vh, vv]](원소마다 [re, im], 선택), sigma_m2
- Outputs:
    Scatterers: 채널별 복소 진폭(σ_pq = 크기 × |S_pq|², 위상 arg S_pq)
- Constraints:
    BSA 기준 이론 행렬입니다. 삼면각·평판·구 diag(1, 1), 이면각 [[cos 2ψ, sin 2ψ], [sin 2ψ, −cos 2ψ]]입니다. 크기는 REQ-009 canonical_rcs입니다(P1-A15). scattering_matrix는 S_hv = S_vh(상대 오차 ≤ 1e-12)여야 합니다. dihedral이 아닌 정준 표적의 orientation_deg는 알 수 없는 키로 거부합니다(REQ-001).
- Acceptance Criteria:
    Given 삼면각(a = 1 m), 이면각(1 m × 1 m, ψ = 0°), 이면각(ψ = 22.5°)을 서로 거리·방위 각각 40 해상도 단위 이상 떨어뜨린 X 대역 GEOM0 장면, 거리·방위 Taylor 윈도우(n̄ = 5, −35 dB), 잡음 off,
    When  HH·HV·VH·VV 네 번 실행하고, 표적 위치마다 REQ-012 규약(칩 ≥ 8배 보간)의 피크 복소값을 읽으면,
    Then  삼면각은 |s_hh|²/|s_vv|² = 0 ± 0.1 dB, arg(s_hh·s_vv*) = 0 ± 5°이고 HH 피크가 canonical_rcs 기준 ±0.5 dB이며, 이면각 ψ = 0°는 arg(s_hh·s_vv*) = 180 ± 5°이고 그 위치의 HV 피크 ≤ HH 피크 −40 dB이며, 이면각 ψ = 22.5°는 |s_hv|²/|s_hh|² = 0 ± 0.2 dB이다.
    Given scattering_matrix = [[1, 0.5j], [0.5j, −0.5]]인 점표적,
    When  네 채널을 실행하면,
    Then  피크 세기비가 |S_pq|²비 대비 ±0.1 dB, 채널 간 위상차가 arg 차 대비 ±5°이고, [[1, 0.5j], [0.4j, −0.5]]이면 ConfigError(violated_rule="non_reciprocal"), 삼면각에 orientation_deg를 주면 ConfigError("unknown_key")가 발생한다.
    Given 위 정준 표적 셋과 SOIL0 SPM 수평면이 함께 있는 장면,
    When  네 채널을 실행해 Pauli 성분 |s_hh + s_vv|², |s_hh − s_vv|²를 구하면,
    Then  삼면각 위치에서 |s_hh − s_vv|²/|s_hh + s_vv|² ≤ −30 dB, 이면각 ψ = 0° 위치에서 |s_hh + s_vv|²/|s_hh − s_vv|² ≤ −30 dB이고, 수평면 독립 셀 평균에서 |s_hh + s_vv|²가 |s_hh − s_vv|²보다 크다.
- Tests:
    Unit:        tests/unit/test_scattering_matrix.py
    Integration: tests/integration/test_canonical_polarimetry_integration.py
    E2E:         tests/e2e/test_quad_pol_scene_e2e.py
- Evidence:
    reports/p1_scattering/canonical_polarimetry/
    evidence_pack/p1_scattering/canonical_polarimetry/

---

### REQ-030 — 기울어진 면의 편파 기준 회전과 편파 방위각
- ID: REQ-030
- Title: 기울어진 면은 국부 입사면 기준 산란 행렬을 레이더 h/v 기준으로 회전해, 방위 경사에 따른 편파 방위각 이동을 재현한다
- Context: 방위 방향으로 기운 지형은 국부 입사면이 레이더 입사면과 달라 편파 방위각이 이동하고 교차 편파가 생깁니다. 편파 SAR 지형 보정 알고리즘의 시험 입력입니다(Lee 외 2000, P1-A12). P1-3의 기울어진 면(REQ-014)에 편파를 얹을 때 필요합니다.
- Inputs:
    surface: 기울어진 평면 다각형(REQ-014), scattering(REQ-027), material(REQ-026)
    펄스별 시선 k̂ = −LOS, 면 법선 n̂
- Outputs:
    레이더 BSA 기준 채널별 복소 진폭(교차 편파 포함)
- Constraints:
    국부 입사면(n̂와 k̂가 펼치는 면) 기준으로 S를 계산하고, 그 면과 레이더 입사면(ẑ와 k̂가 펼치는 면) 사이의 시선축 회전각으로 레이더 기준에 옮깁니다. σ⁰는 θ_loc = arccos(n̂·LOS)에서 구합니다. 수평면이면 회전각이 0이라 REQ-027과 같습니다.
- Acceptance Criteria:
    Given SOIL0 SPM 면(s = 1 mm, l = 10 mm), 거리 경사 η = 0, 방위 경사 ω ∈ {0°, 10°, 20°}, X 대역 GEOM0(look φ = 45°), 잡음 off, 면마다 독립 셀 ≥ 2000,
    When  HH·HV·VV를 실행하고, 원편파 추정량 θ̂_or = ¼[arg⟨s_RR·s_LL*⟩ + π]를 구한 뒤 θ̂_or > π/4이면 θ̂_or − π/2로 접어((−π/4, π/4]) 편파 방위각을 얻으면(Lee 외 2002; s_RR = (s_hh − s_vv + 2j·s_hv)/2, s_LL = (s_vv − s_hh + 2j·s_hv)/2, 부호 규약은 IF 설계에서 고정),
    Then  |θ̂_or|가 Lee 외(2000) 예측 tan θ_or = tan ω / (−tan η·cos φ + sin φ)(η = 0, φ = 45°에서 0°, 14.0°, 27.2°) 대비 ±2°이고, ω = 20°의 σ⁰_hv/σ⁰_vv가 회전한 SPM 예측 대비 ±0.5 dB이다.
    Given 위 세 면,
    When  REQ-014 방식(면 투영 영역에서 경계로부터 3 해상도 단위 안쪽)으로 VV 실행의 β⁰ 평균을 구하면,
    Then  각 면의 β⁰ 평균이 σ⁰_vv,radar / |n̂·n̂_sp| 대비 ±0.5 dB이다. σ⁰_vv,radar는 θ_loc에서 구한 국부 산란 행렬을 레이더 h/v 기준으로 회전한 뒤의 VV 세기입니다(ω = 20°에서 회전 전 국부 σ⁰_vv보다 약 1 dB 낮음).
    Given ω = 0°인 면,
    When  위와 같이 실행하면,
    Then  σ⁰_hv가 σ⁰_vv 대비 −40 dB 이하이고(1차 SPM 수평면은 교차 편파 0), 접기를 거친 |θ̂_or| ≤ 2°이다.
- Tests:
    Unit:        tests/unit/test_polarization_basis.py
    Integration: tests/integration/test_orientation_angle_integration.py
    E2E:         N/A — 통합 시험이 장면 → raw → SLC → 평가 전 사슬을 실행함
- Evidence:
    reports/p1_scattering/orientation_angle/
    evidence_pack/p1_scattering/orientation_angle/

---

## Functional Requirements — P1-1 메시 레이트레이싱: 그림자와 다중 반사 (2026-12-10)

> 입력: `rd/problem_statement.md` P1-1 절, `rd/clarification_log.md` Q-29 ~ Q-35, `rd/assumptions_and_constraints_p1.md` P1-1 절(P1-A18 ~ P1-A29). 독립 감사 반영: `review_docs/261210_1530_fresh_eyes_audit.md`(F-127 ~ F-157).
> 공통 조건: 수락 수치는 X 대역(f_c 9.65 GHz, λ ≈ 3.107 cm) × GEOM0 기준이고, 따로 적지 않으면 잡음 off입니다. GEOM0에서 레이더는 +y 쪽에 있고 −y 쪽을 봅니다. 그래서 건물의 +y 벽(앞벽)이 레이더를 향하고, 그림자는 건물의 −y 쪽 지면에 생깁니다. 지거리 해상도 셀은 약 0.35 m, 방위 해상도 셀 Δaz는 aperture_fraction 0.5에서 약 1.13 m입니다. 영상 격자는 지면(z = grid.z_m)에 있으므로, 높이 z인 점은 레이더 쪽(+y)으로 z·cot θ_i만큼 옮겨 결상됩니다(layover).
> 기준 건물 **BOX0** = 밑면 20 m(방위, x) × 10 m(거리, y), 중심 (0, 0), base_z_m 0, 높이 10 m인 상자 건물입니다. 벽 4면과 지붕만 있고 바닥은 없습니다(삼각형 10개). 기준 건물 **BOX1** = 밑면 60 m × 10 m, 높이 15 m인 상자 건물이고, 앞벽만 rough concrete SPM(s = 1 mm, l = 10 mm, gaussian, density 10), 옆벽·뒷벽은 rough sigma0_db −15 dB, 지붕은 rough sigma0_db −20 dB입니다. 지면 **GROUND0** = SOIL0 SPM(s = 1 mm, l = 10 mm, gaussian), density 10인 수평 사각형입니다. 장면의 표적 목록에서 지면은 건물보다 앞에 둡니다(건물 유무와 관계없이 지면 부산란체가 같은 난수로 생김).
> 기호: û = LOS(산란체 → 레이더), p₁ … p_m = 상호작용점, d_int = 내부 경로 길이, p_eq = R_c + (L_tot/2)·unit((p₁ + p_m)/2 − R_c)(R_c = 블록 중심 레이더 위치, L_tot = |R_c − p₁| + d_int + |p_m − R_c|, P1-A20), Γ = 결맞음 반사 계수(P1-A21). 예측값은 IF-08의 독립 해석식으로 계산합니다(가속 구조·SBR·경로 모듈 import 금지). 정준 표적 해석식은 REQ-009의 식입니다.

### REQ-031 — 메시 형상 입력과 삼각형 연결성
- ID: REQ-031
- Title: 상자 건물, config 안 삼각형 목록, OBJ·STL 파일로 메시 표적을 만들고, 부산란체가 속한 삼각형 번호를 산란체 계약에 보존한다
- Context: 지금 장면은 점·정준 표적과 평면 분포면뿐이고, 면을 부산란체로 바꾸는 순간 연결성이 사라집니다. 그림자와 다중 반사는 연결된 삼각형 메시가 있어야 계산할 수 있습니다(L-21, 전략서 C-3 ADR, Q-29).
- Inputs:
    target(building): {id, kind "building", footprint_m [[x, y] float m, ≥ 3, 반시계], base_z_m float m, height_m float m > 0, walls: surface 또는 [surface](밑면 변마다 하나), roof: surface}
    target(mesh): {id, kind "mesh", vertices_m [[x, y, z] float m], triangles [[i, j, k] int, 0부터], triangle_groups [str](선택, 없으면 모두 "default"), groups {이름: surface}} 또는 {id, kind "mesh", file: str(.obj | .stl), units_m float > 0, transform: {translate_m [3] float m, yaw_deg float}(선택), groups {OBJ usemtl 이름 또는 "default": surface}}
    surface: {surface "rough", sigma0_db 또는 scattering + material(REQ-027), density int ≥ 10, texture(선택, REQ-016)} 또는 {surface "smooth", material(REQ-026)}
    raytracing: {max_order int ∈ {1, 2, 3}(필수, 기본값 없음), shadow bool(기본 true), update ∈ {block, pulse}(기본 block), block_deg float deg ∈ (0, 처리 개구 각도](기본값: {0.8°, 0.4°, 0.2°, 0.1°, 0.05°, 0.025°} 중 처리 개구 각도 이하인 가장 큰 값, 없으면 처리 개구 각도. 잠정값이고 REQ-035로 확정, IF 설계 P11-D7), ray_spacing_lambda float ∈ (0, 2](기본 0.5. 잠정값이고 REQ-033으로 확정, P11-D7)}. building·mesh가 있을 때만 씁니다.
- Outputs:
    Mesh: vertices float64 [V, 3] m, triangles int32 [T, 3](바깥에서 볼 때 반시계), tri_group int32 [T], 그룹별 surface 정의, tri_normal float64 [T, 3]
    Scatterers.tri_id: int32 [N], 메시 위 부산란체는 그 삼각형 번호, 메시 밖 산란체(점·정준 표적, 메시가 아닌 평면 분포면은 해당 없음)는 −1
    metadata.scene_truth(메시 표적): {n_triangles, groups, source: {file, sha256, units_m, transform} | "inline" | "building"}
    metadata.raytracing(최상위 선택 객체, 스키마에 추가): {shadow, max_order, update, block_deg(pulse면 null), ray_spacing_lambda, 차수별 경로 수}
- Constraints:
    building은 벽(밑면 변마다 사각형 다각형 하나)과 지붕(밑면 다각형)으로 바꿉니다. rough 부산란체는 이 다각형 단위로 P1-3 3D 면과 같은 경로(ear-clip 삼각형 선택 → 무게중심 → 위상, slant_cell 밀도, 텍스처, P1-2 산란 모델)로 만들고, 다각형 순서는 벽(밑면 변 순서) 다음 지붕입니다. tri_id는 그 다각형의 ear-clip 삼각형 번호입니다. inline·OBJ·STL 메시의 rough 부산란체는 삼각형 단위(N = ⌈density·A_tri / 셀 넓이⌉)로 만듭니다.
    OBJ 문법과 STL 형식은 P1-1 경계 조건표를 따릅니다. 법선은 감김 순서로 정합니다(P1-A26). 파일 좌표에 units_m를 곱한 뒤 yaw_deg(z축 회전), translate_m 순서로 변환합니다.
    smooth 삼각형은 부산란체가 없고 REQ-033으로만 기여합니다. 기존 평면 분포면은 rough 면으로 가림·반사에 참여합니다.
    메시 rough 면의 국부 입사각 검사: 레이더를 향하는 펄스의 θ_loc가 모델 상한(SPM·Oh 70°)을 넘으면 그 펄스(블록)의 기여는 0이고 경고 MESH_FACE_GRAZING(면 id, 해당 펄스 비율)을 남깁니다. 하한(Oh 10°) 위반은 P1-2와 같이 ConfigError(model_out_of_validity)입니다. 메시가 아닌 P1-2 면의 규칙은 바꾸지 않습니다(회귀).
    새 키(building·mesh 표적, raytracing)를 쓰지 않은 config는 P1-2 구현과 비트 동일해야 합니다. P1-2 수락 장면의 산출물 해시는 P1-1 코드 변경 전에 CPU로 기록합니다.
    새 경고 코드 MESH_SKIPPED_STATEMENTS, MESH_NORMAL_MISMATCH, MESH_FACE_GRAZING은 errors.WARNING_CODES와 `rd/if_list.md` 공통 경고 목록에 함께 등록합니다.
- Acceptance Criteria:
    Given BOX0를 다섯 가지로 준 config(building 기본형, 꼭짓점·삼각형 목록, units_m 1인 OBJ, 꼭짓점을 mm로 쓰고 units_m 0.001인 ASCII STL과 binary STL), 모두 raytracing {max_order 1, shadow true},
    When  장면을 만들면,
    Then  다섯 경우 모두 삼각형이 10개이고, 면(벽 4, 지붕 1)별 넓이 합이 같고(차 ≤ 1e-9 m²), 모든 삼각형 꼭짓점이 BOX0 꼭짓점이며(좌표 차 ≤ 1e-9 m, 분할 대각선은 달라도 됨), 모든 삼각형 법선이 바깥을 향하고(n̂·(삼각형 중심 − 상자 중심) > 0), metadata.scene_truth에 n_triangles = 10과 source(파일은 sha256과 units_m 포함)가 기록된다.
    Given 벽·지붕이 rough(sigma0_db −10 dB, density 10)인 building 기본형 BOX0와 raytracing {max_order 1, shadow false}, 그리고 같은 다섯 다각형을 같은 순서의 P1-3 3D 면(같은 sigma0_db·density)으로 준 config, 같은 seed,
    When  두 config를 실행하면,
    Then  두 실행의 부산란체 위치·위상·σ와 SLC가 비트 동일하고, 메시 실행의 모든 부산란체에서 tri_id가 그 점을 담은 삼각형이다(평면 거리 ≤ 1e-9 m, 무게중심 좌표 ∈ [−1e-12, 1 + 1e-12]).
    Given P1-1 키가 없는 P0 기준 config 5종, P1-3 수락 장면 6종, P1-2 수락 장면,
    When  P1-1 구현으로 CPU 실행하면,
    Then  산출물 sha256이 P1-1 코드 변경 전 CPU 기록과 모두 같다.
    Given 범위 밖 인덱스를 가진 삼각형, 넓이 1e-8 m² 삼각형, 없는 OBJ 파일, .ply 파일, units_m 없는 STL, smooth 면에 sigma0_db를 같이 둔 그룹, 메시 없는 config의 raytracing 키, raytracing.max_order 없음, radar.polarization 없이 max_order 2,
    When  config를 검증하면,
    Then  차례로 ConfigError(violated_rule="out_of_range"), ConfigError("degenerate_parameter"), ConfigError("source_unreadable"), ConfigError("unsupported_format"), ConfigError("missing_required"), ConfigError("conflicting_fields"), ConfigError("unknown_key"), ConfigError("missing_required"), ConfigError("missing_required")가 발생한다.
    Given 옆벽이 rough SPM인 BOX0(옆벽 θ_loc ≈ 89°인 펄스가 있음), max_order 1,
    When  실행하면,
    Then  config가 거부되지 않고, 경고 MESH_FACE_GRAZING이 옆벽 id와 함께 metadata.warnings에 기록되며, 그 펄스에서 옆벽 기여가 0이다.
- Tests:
    Unit:        tests/unit/test_mesh_input.py, tests/unit/test_mesh_scatterers.py
    Integration: tests/integration/test_mesh_face_equivalence_integration.py
    E2E:         N/A — 메시가 영상에 미치는 영향은 REQ-032 ~ REQ-034 통합 시험이 확인함
- Evidence:
    reports/p1_raytracing/mesh_input/
    evidence_pack/p1_raytracing/mesh_input/

---

### REQ-032 — 다른 물체에 의한 그림자
- ID: REQ-032
- Title: 산란체에서 레이더까지의 시선이 메시 삼각형에 막히면 그 블록(또는 펄스)의 기여를 0으로 둔다
- Context: 지금은 면이 자기 법선으로만 앞뒤를 가려서, 건물 뒤 지면이 그대로 밝게 나옵니다. 그림자 길이는 건물 높이 추정의 핵심 단서입니다(L-18, Q-30, P1-A1 개정).
- Inputs:
    Mesh, Scatterers(tri_id 포함, 점·정준 표적 포함), 블록(또는 펄스)별 레이더 위치 float64 [3] m
    raytracing.shadow: bool, raytracing.update, raytracing.block_deg
- Outputs:
    가시성 v: uint8 [N, 블록 수](update = pulse면 [N, 펄스 수]), 0 = 가려짐, 1 = 보임
    metrics.json shadow 지표: {target, predicted_dark_m [2], measured_dark_m [2], depth_db, outside_delta_db}
- Constraints:
    출발점은 메시 위 산란체(tri_id ≥ 0)면 p + 1e-6 m·n̂, 법선이 없는 산란체(tri_id = −1: 점·정준 표적과 메시가 아닌 면의 부산란체)면 p + 1e-6 m·û입니다. 출발점에서 레이더 위치 R까지의 선분이 자기 삼각형이 아닌 삼각형과 1e-6 m < t < |R − p|에서 만나면 v = 0입니다(P1-A18). 교차는 watertight 판정으로 해서 공유 모서리 틈으로 빠지지 않게 합니다. 가려진 블록의 진폭은 0이고, 등지는 면(n̂·û ≤ 0)의 기존 규칙(P1-3)은 그대로입니다.
    그림자 예측(IF-08, 영상 좌표): 수평 지면 위 상자 건물(앞벽 y_f, 뒷벽 y_b, 높이 h)에서 영상의 어두운 구간은 [y_b − h·tan θ_i, y_f]입니다. 먼 끝은 지붕 뒷모서리가 지면에 드리운 그림자 끝이고, 가까운 끝은 앞벽 밑선입니다(건물 바닥 아래 지면은 앞벽·지붕에 가려짐). 앞벽·지붕의 layover 구간은 [y_f, y_f + h·cot θ_i]입니다.
- Acceptance Criteria:
    Given 앞벽·지붕 rough(sigma0_db −10 dB, density 10)이고 옆벽·뒷벽 rough concrete SPM(BOX1 앞벽과 같은 값)인 BOX0, 그 앞에 둔 80 m × 80 m 수평 지면(sigma0_db −15 dB, density 10), aperture_fraction 0.5, Taylor 창, HH, raytracing {max_order 1, shadow true}(Q-37),
    When  실행하고 건물 방위 길이의 가운데 60 % 구간에서 β⁰를 방위 평균한 거리 단면을 보면,
    Then  어두운 구간의 양 끝(밝은 쪽 평균보다 6 dB 낮은 위치(먼 끝은 바깥 지면 평균, 가까운 끝은 layover 구간 평균 기준, 그림자 한가운데에서 바깥으로 훑어 처음 만나는 곳))이 예측 [y_b − h·tan θ_i, y_f] = [−15 m, +5 m] 대비 각각 ±1 지거리 셀 안에 있고, 어두운 구간 평균 β⁰(양 끝 2셀 제외)가 바깥 지면 평균보다 20 dB 이상 낮으며, 어두운 구간과 layover 구간 [+5 m, +15 m]에서 4셀 넘게 떨어진 지면의 β⁰가 건물 없는 같은 장면 대비 ±0.5 dB이다.
    Given 같은 장면에서 그림자 한가운데(y = −10 m)와 그림자 밖 지면(y = −25 m)에 지면 위 0.5 m 높이로 둔 점표적(σ 10 m²),
    When  장면을 만들고 가시성을 계산하면,
    Then  그림자 안 점표적은 모든 블록에서 v = 0, 그림자 밖 점표적은 모든 블록에서 v = 1이다.
    Given 같은 장면에서 raytracing.shadow = false,
    When  실행하면,
    Then  건물 뒤 구간 [−15 m, −5 m](양 끝 2셀 제외)의 β⁰가 건물 없는 장면 대비 ±0.5 dB이다(그림자 경로만 끄는지 확인).
- Tests:
    Unit:        tests/unit/test_ray_triangle.py, tests/unit/test_bvh.py, tests/unit/test_shadow_visibility.py
    Integration: tests/integration/test_building_shadow_integration.py
    E2E:         N/A — 도심 장면 전 사슬은 REQ-036 E2E가 확인함
- Evidence:
    reports/p1_raytracing/shadow/
    evidence_pack/p1_raytracing/shadow/

---

### REQ-033 — 재질 면의 결맞음 정반사 사슬 (SBR/PO)
- ID: REQ-033
- Title: 재질이 있는 메시 면 사이의 결맞음 정반사 사슬을 광선관으로 3차까지 따라가고, 상호작용마다 PO로 레이더 방향 산란을 구해 등가 산란체로 합성한다
- Context: 이면각·삼면각 같은 강한 반사 구조는 지금 해석식 정준 표적으로만 넣을 수 있습니다. 메시 면 사이의 정반사를 따라가면 형상에서 RCS와 편파 특성이 나옵니다. 거친 면도 결맞음 성분을 반사하므로, 지면-벽처럼 거친 면끼리 만든 이면각도 같은 경로로 나옵니다(L-18, Q-30, Q-31, Q-35).
- Inputs:
    Mesh(material이 있는 그룹: smooth 면과 scattering + material인 rough 면), 블록(또는 펄스)별 레이더 위치, radar.polarization(REQ-028), f_c
    raytracing.max_order, raytracing.ray_spacing_lambda
- Outputs:
    등가 산란체: 위치 p_eq float64 [3] m, 채널별 복소 진폭 complex128, 차수 m int ∈ {1, 2, 3}, 경로 삼각형 번호 int32 [m], 블록 번호 int
    metadata.raytracing 경로 요약: 차수별 광선 수와 등가 산란체 수
- Constraints:
    레이더 위치에서 material이 있는 삼각형 쪽으로 간격 ray_spacing_lambda·λ인 광선관을 쏩니다. 정반사마다 그 면의 결맞음 반사 행렬을 곱합니다. smooth 면은 프레넬 행렬(metal은 완전 도체), rough 면은 프레넬 행렬 × exp(−2(k s cos θ)²)입니다(P1-A21, s = 그 면의 rms_height_m). 상호작용점마다 레이더 방향 PO 적분을 더합니다(P1-A19, P1-A24). 단, rough 면의 첫 상호작용(m = 1) PO는 더하지 않습니다(그 몫은 부산란체가 맡음, P1-A28). sigma0_db 면은 유전율이 없어 반사하지 않고 가림에만 참여합니다. 다른 삼각형에 막힌 다리는 버리고, 상호작용 수가 max_order를 넘으면 멈춥니다.
    각 기여는 p_eq에 놓인 등가 산란체로 합성합니다(P1-A20). 블록 안의 진폭은 블록 중심 값이고, 위상 이력은 p_eq에서 나옵니다.
    IF-08 예측은 REQ-009의 해석 RCS(평판 4πA²/λ², 이면각 8πa²b²/λ², 삼각형 삼면각 4πa⁴/(3λ²))에, PO 방위 패턴(평판·이면각은 sinc²(k a sin φ))을 처리 개구 펄스에 걸쳐 창 가중한 손실을 넣은 값과 P1-2 이론 산란 행렬입니다.
- Acceptance Criteria:
    Given smooth metal 메시 표적 세 개를 서로 ≥ 40 해상도 셀 떨어뜨린 장면(개구 중심 시선에 수직인 1 m × 1 m 평판, 접힘선이 방위 방향이고 개구가 레이더를 향한 1 m × 1 m 직각 이면각, 대칭축이 개구 중심 시선과 나란한 a = 1 m 삼각형 삼면각), aperture_fraction 0.25, Taylor 창, max_order 3, HH·HV·VH·VV,
    When  실행해 점표적 칩 적분 RCS와 복소 피크를 읽으면,
    Then  평판 RCS가 예측(4πA²/λ² × 개구 패턴 손실) 대비 ±0.5 dB, 이면각 RCS가 예측(8πa²b²/λ² × 개구 패턴 손실) 대비 ±1.0 dB, 삼면각 RCS가 4πa⁴/(3λ²) 대비 ±1.0 dB이고, 이면각 HH−VV 위상이 180 ± 10°이고 HV ≤ HH −30 dB이며, 평판·삼면각 |s_hh|²/|s_vv|²가 0 ± 0.2 dB이고 위상이 0 ± 10°이다.
    Given 같은 장면에서 max_order = 1,
    When  실행하면,
    Then  평판 RCS는 max_order 3 대비 ±0.1 dB이고, 이면각과 삼면각 RCS는 max_order 3 대비 각각 20 dB 이상 낮다.
    Given 같은 평판을 smooth concrete(REQ-026)로 바꾼 장면,
    When  실행하면,
    Then  평판 RCS가 metal 평판 RCS × |R(0)|²(수직 입사 프레넬) 대비 ±0.5 dB이다.
- Tests:
    Unit:        tests/unit/test_sbr_tracing.py, tests/unit/test_po_facet.py
    Integration: tests/integration/test_mesh_canonical_rcs_integration.py
    E2E:         N/A — 도심 장면 전 사슬은 REQ-036 E2E가 확인함
- Evidence:
    reports/p1_raytracing/sbr/
    evidence_pack/p1_raytracing/sbr/

---

### REQ-034 — 정반사 + 거친 면 혼합 경로와 지면-벽 이중 반사
- ID: REQ-034
- Title: 재질 면에서 결맞음 정반사한 뒤 거친 면 부산란체에서 쌍정 산란하는 경로를 3차까지 만들고, 결맞음 사슬(REQ-033)과 함께 지면-벽 이중 반사의 위치·세기·편파를 재현한다
- Context: 도심 SAR 영상에서 가장 밝고 안정된 선은 지면에서 반사한 뒤 벽에서 돌아오는 이중 반사로, 벽 밑선 한 거리에 모입니다. 수평 지면과 수직 벽에서는 벽이 지면 반사파를 정반사 방향으로 돌려보내므로, 결맞음 성분(REQ-033)이 주성분이고 거친 면의 비결맞음 성분은 쌍정 산란입니다. 벽 위치 추정과 건물 검출 알고리즘이 이 선을 씁니다(L-18, Q-30, Q-35).
- Inputs:
    Mesh(material이 있는 반사면), rough 부산란체(REQ-031, P1-2 채널별 진폭), 블록(또는 펄스)별 레이더 위치, radar.polarization, raytracing.max_order
- Outputs:
    혼합 경로 등가 산란체: 위치 p_eq, 채널별 복소 진폭, 차수 m ∈ {2, 3}, 반사면 삼각형 번호, 블록 번호
    metrics.json double_bounce 지표: {target, predicted_line_m, measured_line_m, length_m, energy_dbsm, predicted_energy_dbsm}. 채널 비·위상 {hh_vv_db, predicted_hh_vv_db, phase_hhvv_deg, predicted_phase_hhvv_deg}은 한 실행이 채널 하나이므로 편파 묶음 평가의 pol_metrics.json double_bounce에 기록합니다(IF 설계 P11-D8).
- Constraints:
    부산란체 s마다 반사면 법선별로 û를 그 면에서 거울 반사한 방향으로 광선을 쏘아, 처음 닿는 면이 그 법선의 반사면이고 두 다리가 막히지 않으면 경로를 만듭니다. 2차는 상호 경로 쌍(진폭 2Γ·a_s, P1-A23), 3차는 반사면 → 부산란체 → 반사면(진폭 Γ²·a_s)입니다. Γ는 REQ-033의 결맞음 반사 행렬입니다. 반사면은 material이 있는 면만입니다(sigma0_db 면 제외). 그래서 벽과 지면이 모두 재질 면이면 "지면 반사 → 벽 부산란체"와 "벽 반사 → 지면 부산란체" 두 가족이 모두 생깁니다.
    a_s는 쌍정 산란 진폭입니다. SPM 면은 1차 SPM 쌍정식(들어오는 방향 = 반사면에서 거울 반사한 k̂, 나가는 방향 = û)이고, 단상 극한에서 REQ-027 SPM과 같습니다(P1-A22). Oh 면과 sigma0_db 면은 쌍정식이 없어 들어오는 다리의 국부 입사각에서 구한 단상 값으로 근사하고, 그 한계를 P1-A22에 적습니다. 부산란체의 위상 φ는 단일 산란과 같은 값을 씁니다. 거친 면끼리의 확산 상호반사는 만들지 않습니다(Q-30).
    IF-08 예측(수평 지면 + 수직 앞벽): ① 결맞음 이면각 — 앞벽 밑선에 놓이고, 선 적분 에너지는 8πL²h²|Γ_g·Γ_w|²/λ² × F(h) × sinc²(k L sin φ)를 처리 개구 펄스에 걸쳐 창 가중 평균한 값입니다. F(h) = |∫₀¹ exp(j·c·t²)dt|², c = k·h²·sin²θ_i/R는 벽 높이 방향의 근거리(구면파) 손실입니다(R = 개구 중심에서 앞벽 밑선까지 거리, θ_i = 그 점의 입사각. BOX1에서 −4.2 dB, Q-36). 채널별 Γ_g·Γ_w는 P1-2 BSA 규약의 이면각 산란 행렬에 맞춥니다(PEC 극한에서 HH−VV 180°). ② 비결맞음 두 가족 — 경로 진폭의 제곱합 Σ|a|²를 독립 쌍정 SPM식으로 구합니다. ③ 단일 산란 몫 — 선 영역에 결상되는 지면·벽 부산란체의 σ⁰·넓이 합입니다.
    선 적분 에너지는 선 영역(방위 x ∈ [−L/2 − 2Δaz, L/2 + 2Δaz], 거리 앞벽 밑선 ±2 지거리 셀)의 Σ|SLC|²를 REQ-012 점표적 적분 RCS와 같은 정규화로 바꾼 값(m², dBsm)입니다.
- Acceptance Criteria:
    Given GROUND0 160 m × 80 m와 그 위의 BOX1, look 45°, aperture_fraction 0.5, Taylor 창, raytracing {max_order 2, shadow true}, HH·VV,
    When  실행하고, 앞벽 방위 길이의 가운데 60 %에서 β⁰를 방위 평균한 거리 단면, 선 적분 에너지, 거리 ±2셀을 더한 방위 단면(3셀 이동 평균)을 보면,
    Then  거리 단면 최대 위치가 앞벽 밑선 예측 대비 ±0.5 지거리 셀이고, 방위 단면이 가운데 60 % 평균의 −6 dB 이상인 길이가 L = 60 m ± 2Δaz이며, 선 적분 에너지가 예측(① + ② + ③) 대비 ±1.0 dB이고, 선 적분 에너지의 HH/VV가 예측 대비 ±0.5 dB이며, 선 영역 화소의 에너지 가중 평균 arg(s_hh·s_vv*)가 예측 대비 ±10°이다.
    Given 같은 장면,
    When  혼합 경로 등가 산란체의 채널별 진폭 제곱합을 가족별(지면 반사 → 벽, 벽 반사 → 지면)로 모으면,
    Then  각 가족의 Σ|a|²가 IF-08 독립 쌍정 SPM 예측 대비 ±0.5 dB이다(부산란체 진폭은 무작위 위상만 가지므로 결정적 비교).
    Given 같은 장면에서 max_order = 1,
    When  실행하면,
    Then  혼합 경로와 2차 이상 결맞음 경로의 등가 산란체가 0개이고, 선 적분 에너지가 예측 ③ 대비 ±1.5 dB이다.
    Given 같은 장면에서 지면을 sigma0_db −15 dB 면으로 바꾼 config와, 지면·앞벽을 모두 sigma0_db 면으로 바꾼 config,
    When  실행하면,
    Then  첫째는 "지면 반사 → 벽" 가족과 2차 결맞음 경로가 0개이고 "벽 반사 → 지면" 가족만 남으며, 둘째는 혼합 경로와 2차 이상 결맞음 경로가 모두 0개이다(반사면 자격).
- Tests:
    Unit:        tests/unit/test_mixed_paths.py, tests/unit/test_bistatic_spm.py
    Integration: tests/integration/test_double_bounce_integration.py
    E2E:         N/A — 도심 장면 전 사슬은 REQ-036 E2E가 확인함
- Evidence:
    reports/p1_raytracing/double_bounce/
    evidence_pack/p1_raytracing/double_bounce/

---

### REQ-035 — 경로 갱신 블록과 펄스 단위 기준의 차이 정량
- ID: REQ-035
- Title: 가시성과 다중 반사 경로를 방위 각도 블록마다 계산하고, 펄스마다 계산한 기준 경로와의 차이를 정량해 기본 블록 크기를 정한다
- Context: 펄스마다 광선을 쏘면 비용이 (산란체 수 × 펄스 수)에 비례합니다. 블록 단위 갱신은 이 비용을 줄이지만, 블록 경계에서 가시성이 계단처럼 바뀌고, 블록 중심에서 벗어난 펄스에서 p_eq의 위상 오차가 생깁니다. fast/truth처럼 근사의 오차를 수치로 남겨야 합니다(Q-33, P1-A20, P1-A27).
- Inputs:
    raytracing.update ∈ {block, pulse}, raytracing.block_deg float > 0
    같은 config의 block 실행과 pulse 실행
- Outputs:
    evidence_pack/p1_raytracing/block_update/block_error.json: 후보 블록 크기별 {차 에너지 dB, 그림자 경계 이동 셀, 이중 반사 선 이동 셀, 장면 단계 시간 s}
    metadata.raytracing.block_deg: 실제로 쓴 블록 크기(pulse면 null)
- Constraints:
    블록은 처리 개구를 방위 각도 block_deg 간격으로 나누고, 블록 중심 펄스의 레이더 위치에서 계산합니다. 마지막 블록은 남은 펄스를 담습니다. pulse 실행은 같은 판정 함수를 펄스마다 부릅니다.
    기본 block_deg는 후보 {0.8°, 0.4°, 0.2°, 0.1°, 0.05°, 0.025°} 중 아래 기준을 만족하는 가장 큰 값이고, IF 설계에서 수치로 고정합니다(P1-A27). 이 값은 이 기준 장면에서 정한 것이므로, URBAN0(REQ-036)의 같은 차이도 기록합니다(판정은 하지 않음).
- Acceptance Criteria:
    Given REQ-034 장면(GROUND0, BOX1, max_order 2, shadow true), aperture_fraction 1.0, HH, 처리 개구 각도 이하인 후보 block_deg 전부와 update = pulse,
    When  각 실행의 SLC를 pulse 실행과 비교하면,
    Then  기본 block_deg에서 차 에너지 Σ|SLC_block − SLC_pulse|² / Σ|SLC_pulse|² ≤ −30 dB이고, 그림자 경계(max_order만 1로 바꾼 같은 실행들에서 잼, Q-37)와 이중 반사 선의 위치 차가 0.1 셀 이하이며, 기본값보다 한 단계 큰 후보(후보 목록에 있고 처리 개구 이하일 때)는 이 기준 중 하나를 위반하고, 모든 후보의 결과가 block_error.json에 기록된다.
    Given 같은 config를 update = block과 update = pulse로 실행,
    When  metadata를 보면,
    Then  metadata.raytracing에 update와 실제 block_deg(pulse는 null)가 기록된다.
- Tests:
    Unit:        tests/unit/test_raytracing_blocks.py
    Integration: tests/integration/test_block_vs_pulse_integration.py
    E2E:         N/A — 통합 시험이 장면 → raw → SLC 전 사슬을 실행함
- Evidence:
    reports/p1_raytracing/block_update/
    evidence_pack/p1_raytracing/block_update/

---

## Functional Requirements — P1-4 장면 정답 데이터 경로 (2026-12-14)

> 입력: `rd/problem_statement.md` P1-4 절, `rd/clarification_log.md` Q-38 ~ Q-45, `rd/assumptions_and_constraints_p1.md` P1-4 절(P1-A30 ~ P1-A36).
> 공통 조건: 실제 자료는 `data/radar_scene/`의 사본(COP30 DEM UTM 52N 잘라낸 본 `dem_clip.tif`와 그 GDAL 통계 `dem_clip.tif.aux.xml`, OSM 건물 `buildings_raw.gpkg`, 대조용 QGIS 변환본 `buildings_utm.gpkg`)입니다. `buildings_raw.gpkg`에는 같은 563행의 features 표가 둘(`buildings`, `buildings_raw__buildings`)이고, 이 문서의 수락은 `buildings` 표를 씁니다. 수락 영역 **GEOREG0** = 중심 위도 37.60795474°, 경도 127.13075599°(정본. UTM 52N으로 335008.00, 4163961.00 m), 500 m × 500 m입니다. 국부 좌표는 기존 config의 `frame`(lat0_deg, lon0_deg, h0_m)에 접하는 ENU입니다(IF-06이 metadata.platform.frame과 지오코딩에 쓰는 원점과 같음). GEOREG0 config는 frame을 GEOREG0 중심과 그 점의 DEM 높이(정점 이중선형 보간, 38.145 m)로 둡니다. 레이더 기하는 X 대역 GEOM0이고(레이더는 +y = 북쪽에 있고 남쪽을 봄), 따로 적지 않으면 잡음 off입니다. 
> 지리 자료 표적: `{id, kind "geo", dem: {file}, buildings: {file, table(선택)}, region: {center_lat_deg, center_lon_deg, size_m [w, h]}, ground: surface, walls: surface, roof: surface, height_rule: {floor_m(기본 2.8), default_levels {용도: int ≥ 1}(기본 house 2, apartments 15, other 3)}(선택)}`. surface는 REQ-031과 같고, density를 주지 않으면 10입니다. geo 표적은 P1-1 규칙에서 메시 표적(building·mesh와 같은 부류)이므로 raytracing.max_order가 필요하고 raytracing 키를 쓸 수 있습니다. 장면에 geo 표적은 하나까지이고, 다른 표적(점, 면, 건물, 메시)과 함께 쓸 수 있습니다. 상대 경로는 config 파일의 폴더 기준입니다.

### REQ-037 — 지리 자료 읽기와 국부 좌표 변환
- ID: REQ-037
- Title: GeoTIFF DEM과 GeoPackage 건물 윤곽을 읽고, 입력 CRS(위경도·UTM)의 좌표를 수락 영역 중심의 국부 ENU로 정확히 바꾼다
- Context: 장면 정답 자료는 지리 좌표로 옵니다. 레퍼런스의 장면 tif는 지오레퍼런싱이 없었고(L-23), `SAR_TERRAIN`은 변환본만 있고 연결되지 않았습니다(L-24). 새 패키지는 설치하지 않습니다(Q-40).
- Inputs:
    dem.file: str, 단일 밴드 float32 GeoTIFF(ModelTiepoint·ModelPixelScale, 회전 없음, PixelIsArea 또는 PixelIsPoint, nodata 태그 선택), CRS ∈ {EPSG 4326, 326xx, 327xx}
    buildings.file: str, GeoPackage(Polygon·MultiPolygon WKB, CRS ∈ {EPSG 4326, 326xx, 327xx}), buildings.table: str(없으면 features 표가 하나여야 함)
    region: {center_lat_deg float ∈ [−80, 84], center_lon_deg float ∈ [−180, 180], size_m [float > 0, float > 0]}
- Outputs:
    DEM: heights float32 [rows, cols] m, 정점 좌표(E, N 또는 λ, φ), CRS EPSG int, nodata
    건물 원본: 표 행마다 {fid, OSM id, building, height 문자열 | None, building:levels 문자열 | None, 다각형 고리 float64 [n, 2]}
    국부 변환: 측지 (φ, λ, h) ↔ UTM (E, N) ↔ 국부 ENU (x, y, z) m, float64
    metadata.scene_geo(최상위 선택 객체, metadata 스키마에 추가): {dem: {file, sha256, crs}, buildings: {file, sha256, crs, table}, origin: frame 값, region: {center_lat_deg, center_lon_deg, size_m}}
- Constraints:
    UTM ↔ 측지 변환은 Krüger 급수(6차, Karney 2011)로 직접 구현합니다. 국부 ENU는 측지 → ECEF → ENU의 정확 변환이고 원점은 frame입니다. geo 표적이 있으면 frame.lat0_deg·frame.lon0_deg를 config에 직접 써야 하고(기본값 0이면 ConfigError(missing_required)), region 중심은 frame 원점에서 5 km 안이어야 합니다(밖이면 ConfigError(out_of_range)). DEM 정표고는 타원체 높이로 그대로 씁니다(P1-A31).
    DEM 정점 좌표는 PixelIsPoint면 tie 점이 정점이고, PixelIsArea면 반 셀 옮긴 셀 중심입니다.
    새 키(geo 표적)를 쓰지 않은 config는 P1-1 구현과 비트 동일해야 합니다.
- Acceptance Criteria:
    Given `data/radar_scene/dem_clip.tif`,
    When  읽으면,
    Then  크기가 64행 × 62열이고, CRS가 EPSG 32652이며, 정점 값이 PIL 직접 읽기와 비트 동일하고, 최솟값·최댓값·평균이 `data/radar_scene/dem_clip.tif.aux.xml`(GDAL 통계 기록 사본)과 1e-4 m 이내이다.
    Given `data/radar_scene/buildings_raw.gpkg`(EPSG 4326)와 QGIS(PROJ)로 UTM 52N에 옮긴 `data/radar_scene/buildings_utm.gpkg`(대조용 사본),
    When  앞 파일의 모든 꼭짓점을 직접 구현한 변환으로 UTM 52N에 옮겨 뒤 파일과 비교하면,
    Then  `buildings` 표의 563행이 모두 읽히고(여러 조각 3행, height 172행, building:levels 184행), 모든 꼭짓점의 위치 차가 1 mm 이내이다.
    Given GEOREG0 안의 정점 10⁴개,
    When  UTM → 측지 → UTM과 측지 → ENU → 측지로 왕복하면,
    Then  위치 차가 모두 1e-6 m 이내이다.
    Given 없는 DEM 파일, PNG 파일, EPSG 3857 GeoTIFF, 회전 항이 있는 GeoTIFF, GEOREG0와 겹치는 셀에 nodata가 있는 DEM, DEM 범위 밖 region, features 표가 둘인데 table이 없는 GeoPackage(실제 `buildings_raw.gpkg`), geo 표적이 있는데 frame.lat0_deg를 쓰지 않은 config,
    When  config를 검증하면,
    Then  차례로 ConfigError(violated_rule="source_unreadable"), ConfigError("unsupported_format"), ConfigError("unsupported_crs"), ConfigError("unsupported_format"), ConfigError("out_of_range"), ConfigError("out_of_range"), ConfigError("missing_required"), ConfigError("missing_required")가 발생한다.
    Given geo 표적이 없는 P0 기준 config 5종, P1-2 수락 장면 6종, P1-1 수락 장면(REQ-031 ~ REQ-035마다 수락 시험의 첫 장면, P1-4 코드 변경 전에 CPU로 해시를 기록함),
    When  P1-4 구현으로 CPU 실행하면,
    Then  산출물 sha256이 P1-4 코드 변경 전 CPU 기록과 모두 같다.
- Tests:
    Unit:        tests/unit/test_geo_input.py, tests/unit/test_geo_coordinates.py
    Integration: tests/integration/test_geo_reference_data_integration.py
    E2E:         N/A — 자료 읽기와 변환은 장면 구성 전 단계라 REQ-041 E2E가 전 사슬을 확인함
- Evidence:
    evidence_pack/p1_scene/geo_input/

---

### REQ-038 — DEM 지형 메시
- ID: REQ-038
- Title: 수락 영역과 겹치는 DEM 셀을 국부 좌표의 삼각형 메시로 바꾸고, 한 surface의 지형 부산란체를 만든다
- Context: 레퍼런스는 2.5D DEM을 높이맵의 부산물로만 썼습니다(L-21). 지형 기복은 그림자·layover와 국부 입사각을 바꾸므로 메시 경로(P1-1)에 넣어야 합니다.
- Inputs:
    DEM(REQ-037), region, ground: surface(rough만, REQ-031), 포함된 건물 윤곽(REQ-039)
- Outputs:
    지형 메시 면 `<id>:ground`: 삼각형 float64 [T, 3, 3] m(셀마다 둘, 바깥 = 위쪽 법선), Scatterers의 지형 부산란체(tri_id 포함)
    metadata.scene_geo.terrain: {n_cells, n_triangles, height_range_m [2], dem_cells_with_buildings}
- Constraints:
    region 사각형 또는 포함된 건물 윤곽(REQ-039)과 겹치는 DEM 셀마다 네 정점을 국부 좌표로 바꾸고, 대각선 (i, j)–(i+1, j+1)로 삼각형 두 개를 만듭니다. 메시는 잘라 내지 않습니다(영역보다 최대 한 셀 넓음). 지형 부산란체는 REQ-031 inline 메시 rough 면과 같은 경로로 만들되, 포함된 건물 윤곽 안(수평 투영)의 점은 버립니다(난수는 버리기 전과 같게 씀).
    ground가 smooth이면 ConfigError(conflicting_fields)입니다(지형은 rough만).
- Acceptance Criteria:
    Given 높이가 모두 40 m인 합성 DEM(30 m, UTM 52N)과 GEOREG0 크기의 region,
    When  지형 메시를 만들면,
    Then  모든 삼각형 법선과 국부 천정(+z) 사이 각이 1e-4 rad 이하이고(지구 곡률로 기울어짐은 영역 모서리에서 약 6.5e-5 rad), region 정사각형의 모든 점이 어떤 삼각형의 수평 투영 안에 있으며, 꼭짓점 좌표가 같은 정점을 측지 → ECEF → ENU로 따로 옮긴 값과 1e-9 m 이내이다.
    Given UTM 52N 격자 동쪽(+E)으로 10 % 오르는 평면 합성 DEM,
    When  지형 메시를 만들면,
    Then  모든 삼각형 법선이 그 평면 법선을 원점의 격자 수렴각 γ만큼 z축으로 돌린 해석 법선 대비 2e-4 rad 이내이다(곡률과 영역 안 수렴각 변화 포함).
    Given 실제 DEM과 GEOREG0,
    When  지형 메시와 부산란체를 만들면,
    Then  삼각형 수가 겹치는 셀 수 × 2이고, 각 꼭짓점의 원래 DEM 정점 값이 파일 값과 비트 동일하며, 포함된 건물 윤곽 안의 지형 부산란체가 0개이고, 지형 부산란체의 σ 합이 윤곽 밖 지형의 3D 삼각형 넓이 합 × σ⁰(SPM 면은 단위 σ⁰ = 1)와 1 % 이내이다(윤곽 경계 셀의 표본 수 변동).
- Tests:
    Unit:        tests/unit/test_geo_terrain.py
    Integration: tests/integration/test_geo_scene_integration.py
    E2E:         N/A — REQ-041 E2E가 지형이 든 장면 전 사슬을 확인함
- Evidence:
    evidence_pack/p1_scene/terrain/

---

### REQ-039 — 건물 윤곽과 높이로 LOD1 건물 만들기
- ID: REQ-039
- Title: 윤곽 중심이 수락 영역 안인 건물을 지형 위 LOD1 각기둥으로 만들고, 건물마다 높이와 그 출처를 기록한다
- Context: 레퍼런스는 밝기 > 0.65인 곳에 상수 높이를 주어 건물을 만들었습니다(L-22). OSM 건물 563동 중 높이가 있는 건물은 31 %라(L-24), 높이를 채우는 규칙과 그 출처 기록이 필요합니다(Q-43).
- Inputs:
    건물 원본(REQ-037), 지형 메시(REQ-038), walls·roof: surface(REQ-031), height_rule
- Outputs:
    building 표적(REQ-031 형식, footprint 반시계, base_z_m, height_m = roof_z_m − base_z_m), id = `<geo id>:b<fid>`(여러 조각이면 `:b<fid>_<k>`)
    metadata.scene_geo.buildings: [{id, osm_id, building, height_m, height_source ∈ {osm_height, levels, default}, levels, base_z_m, roof_z_m, holes, included bool, reason | None}]
- Constraints:
    높이 규칙: height가 양의 실수면 그 값, 아니면 building:levels(양의 정수) × floor_m, 둘 다 없거나 해석할 수 없으면 default_levels[building](없으면 other) × floor_m입니다. 해석할 수 없는 값은 reason에 남깁니다.
    윤곽은 바깥 고리만 쓰고, 닫는 꼭짓점과 1 cm 미만 간격 꼭짓점을 뺀 뒤 반시계로 맞춥니다. 자기 교차하거나 꼭짓점이 3개 미만이면 그 건물을 빼고 reason을 남깁니다(설정 오류 아님).
    base_z_m = 윤곽 변 위 지형 높이의 최솟값(꼭짓점과, 변이 지형 메시 삼각형 모서리와 만나는 점에서 잼), roof_z_m = max(윤곽 중심의 지형 높이, base_z_m) + 규칙 높이입니다. 지형 높이는 지형 메시의 삼각형 면 위 값입니다. 그래서 벽 밑에 지형과의 틈이 생기지 않고 building의 height_m은 항상 규칙 높이 이상입니다.
    윤곽 꼭짓점이 하나라도 DEM 범위 밖이면 그 건물을 빼고 reason "footprint outside DEM"을 남깁니다.
- Acceptance Criteria:
    Given 합성 GeoPackage(정사각형 height "20", levels "5"만 있는 건물, height·levels 없는 house, 자기 교차 윤곽, 두 조각 MultiPolygon, 안뜰 하나가 있는 Polygon, height "abc"이고 levels "4"인 건물, Point 도형)와 평탄한 합성 DEM,
    When  건물을 만들면,
    Then  높이가 차례로 20 m(osm_height), 14 m(levels), 5.6 m(default), 제외(reason "invalid footprint"), 두 건물, 안뜰을 뺀 한 건물(holes = 1), 11.2 m(levels, reason에 "abc"), 제외(reason "unsupported geometry")이고, 포함된 건물의 윤곽 넓이가 입력 바깥 고리의 국부 좌표 넓이와 1e-9 상대 오차 이내이다.
    Given 실제 자료와 GEOREG0,
    When  건물을 만들면,
    Then  윤곽 중심이 영역 안인 89행이 모두 metadata.scene_geo.buildings에 있고, fid 289(OSM 높이 62 m, 꼭짓점 하나가 DEM보다 7.8 m 동쪽)가 reason "footprint outside DEM"으로 빠지며, 포함된 88동의 height_source가 osm_height 38동·default 50동이고(levels 0동), osm_height 건물의 규칙 높이가 OSM 값과 같으며, 모든 포함 건물에서 base_z_m ≤ 윤곽 변 위 지형 높이이고 roof_z_m − base_z_m ≥ 규칙 높이이다.
- Tests:
    Unit:        tests/unit/test_geo_buildings.py
    Integration: tests/integration/test_geo_scene_integration.py
    E2E:         N/A — REQ-041 E2E가 건물이 든 장면 전 사슬을 확인함
- Evidence:
    evidence_pack/p1_scene/buildings/

---

### REQ-040 — SLC 격자의 장면 정답 지도
- ID: REQ-040
- Title: SLC 격자와 같은 크기로 지형 높이, 건물, 그림자, layover, 재질 정답 지도를 지리 기하에서 독립적으로 계산해 산출물로 쓴다
- Context: 하위 알고리즘(건물 검출, 높이 추정, 그림자·layover 해석)을 시험하려면 모의 영상과 화소 단위로 맞는 정답이 필요합니다(Q-41). 정답은 모의 사슬(IF-10)과 독립이어야 모의 영상을 판정하는 데 쓸 수 있습니다.
- Inputs:
    지형 메시(REQ-038), 건물 각기둥(REQ-039), BPGrid(x, y 축, grid.z_m), 직선 궤적선(처리 개구 중심 펄스 위치 float64 [3] m와 그 속도 방향)
    output.products에 truth_maps
- Outputs:
    truth_terrain_height_m: float32 [Ny, Nx] m(해당 지형점이 없으면 NaN)
    truth_building: int32 [Ny, Nx](0 = 없음, k ≥ 1 = metadata.scene_geo.buildings 목록에서 1부터 센 순번. 목록에는 제외 건물과 여러 조각의 조각마다 한 항목이 들어 있고, 지도에는 포함 건물의 번호만 나옴)
    truth_shadow, truth_layover: uint8 [Ny, Nx] ∈ {0, 1}
    truth_material: uint8 [Ny, Nx] ∈ {0 없음, 1 지면, 2 지붕, 3 벽}, metadata.truth_maps(최상위 선택 객체, 스키마에 추가): {legend, track_origin_m, track_dir, terrain_foldover_pixels}
    산출물 이름: output.products의 `truth_maps` 하나가 다섯 배열(truth_terrain_height_m, truth_building, truth_shadow, truth_layover, truth_material)을 씁니다. config의 PRODUCT_NAMES에 truth_maps를 더합니다.
- Constraints:
    화소 (x_p, y_p)에 결상되는 장면 점은 직선 궤적선에 대해 화소 중심(높이 grid.z_m)과 같은 방위(영 도플러, 궤적 방향 좌표)·같은 거리(궤적선까지의 최근접 거리)인 점입니다. 가림·향함 판정의 레이더 위치는 그 점의 영 도플러 위치(궤적선 위 최근접점)입니다(UF 설계 2026-12-14: 개구 중심 한 점을 쓰면 영역 가장자리 250 m에서 시선이 약 2° 기울어 그림자가 옆으로 밀림). 지형점은 그런 점 중 지형 면 위의 점입니다. 같은 화소에 지형점이 여럿이면(지형 겹침) 모두 그 화소에 결상되며, 지도에는 그중 높이가 가장 큰 점을 쓰고 그런 화소 수를 terrain_foldover_pixels에 적습니다.
    truth_terrain_height_m은 그 지형점의 z, truth_building은 그 지형점을 수평 투영으로 담는 건물, truth_shadow는 건물 윤곽 밖 지형점에서 레이더까지의 선분이 건물 각기둥이나 다른 지형 삼각형에 막히는지(1. 윤곽 안 지형점은 truth_building으로만 나타내고 truth_shadow는 0), truth_layover는 레이더를 향하고(n̂·û > 0) 다른 면에 가리지 않는 건물 면(벽·지붕) 위 점이 그 화소에 결상되는지(1)입니다. truth_material은 지붕 > 벽 > 지면 순서로 그 화소에 결상되는 면의 종류입니다. 지형점이 건물 윤곽 안이면 지면으로 세지 않습니다.
    IF-10 모듈(가속 구조, 가시성, 경로)을 import하지 않습니다(P1-4 제약 "정답 지도의 독립성").
- Acceptance Criteria:
    Given 높이 0인 평탄 합성 DEM(UTM 52N, frame 원점 둘레), 그 위 BOX0 크기 건물 하나(GeoPackage, height "10", 앞벽 y_f = +5 m, 뒷벽 y_b = −5 m), grid.z_m = 0, aperture_fraction 0.5, raytracing {max_order 1},
    When  정답 지도를 만들고 건물 방위 가운데 60 % 구간의 거리 단면을 보면,
    Then  truth_shadow = 1 구간이 [y_b − h·tan θ_i, y_b], truth_building ≠ 0 구간이 [y_b, y_f], truth_layover = 1 구간이 [y_f, y_f + h·cot θ_i]이고, 각 끝이 해석값 대비 ±1 지거리 해상도 셀 안이며, truth_material이 layover 구간에서 2(지붕), 윤곽 구간 [y_b, y_f]에서 0, 그 밖에서 1이다(뒷벽·옆벽은 레이더를 향하지 않아 결상되지 않음).
    Given UTM 52N 격자 북쪽(+N)으로 10 % 오르는 평면 합성 DEM(건물 없음),
    When  정답 지도를 만들면,
    Then  truth_terrain_height_m이 화소마다, 같은 합성 DEM을 측지 → ENU로 옮긴 지형 면에서 같은 거리·방위 조건을 이분법으로 따로 푼 높이와 0.01 m 이내이고, truth_shadow·truth_layover가 모두 0이다.
    Given GEOREG0 장면,
    When  output.products에 truth_maps를 넣어 실행하면,
    Then  다섯 지도가 SLC와 같은 [Ny, Nx]로 기록되고, metadata.truth_maps에 legend와 계산에 쓴 궤적선(track_origin_m, track_dir)이 있으며, products의 sha256 목록에 다섯 파일이 있다.
- Tests:
    Unit:        tests/unit/test_truth_maps.py
    Integration: tests/integration/test_truth_maps_integration.py
    E2E:         N/A — 실제 장면의 정답 지도와 영상의 일치는 REQ-041 E2E가 확인함
- Evidence:
    evidence_pack/p1_scene/truth_maps/

---

### REQ-041 — 실제 수락 영역의 장면 → 영상 → 정답 대조
- ID: REQ-041
- Title: GEOREG0의 지형·건물 장면을 P1-1 경로로 결상하고, 모의 영상이 정답 지도의 그림자·layover와 맞는지 확인한다
- Context: 지리 자료 장면이 실제로 영상까지 이어지고, 정답 지도가 그 영상을 설명하는지를 한 번에 확인합니다. 장면 크기는 산란체 상한과 메모리 8 GB 안입니다(Q-39).
- Inputs:
    GEOREG0 geo 표적: buildings.table "buildings", ground rough SOIL0 SPM(s = 1 mm, l = 10 mm, gaussian, density 10), walls rough concrete SPM(같은 거칠기, density 10), roof rough sigma0_db −15 dB(density 10). frame = GEOREG0 중심과 DEM 높이 38.145 m
    X 대역 GEOM0, aperture_fraction 0.1(제안값, 장면 산란체 ≤ 10⁷을 위한 값. IF 설계에서 산란체 수 추정으로 확정), HH, raytracing {max_order 1, shadow true, 그 밖 기본값}, output.products {slc, beta0_db, sigma0_db, truth_maps}. max_order 1인 이유: 이 영역은 블록이 50개라 max_order 2면 최대 호스트 메모리가 8 GB를 넘습니다(Q-46). 이중 반사는 REQ-034·REQ-036에서 확인합니다
- Outputs:
    산출물 묶음(SLC, β⁰, σ⁰, 정답 지도 다섯, metadata.scene_geo·truth_maps), metrics.json의 truth_consistency: {shadow_mean_db, ground_mean_db, depth_db, n_shadow_pixels, n_ground_pixels, n_shadow_sidelobe_excluded}
- Constraints:
    판정 화소: 그림자 화소는 truth_shadow = 1, truth_layover = 0, truth_building = 0이고 그림자 영역 경계에서 거리 방향 2 지거리 해상도 셀, 방위 방향 2 방위 해상도 셀 넘게 떨어진 화소입니다. 지면 화소는 truth_material = 1이고 truth_shadow = truth_layover = 0이며 그 영역 경계에서 같은 거리만큼 떨어진 화소입니다.
    부엽 보호(2026-12-16 개정, Q-47): 그림자 화소 가운데, 영상 β⁰를 처리 창(거리·방위)의 부엽 포락선으로 퍼뜨려 예측한 주엽 밖 누설이 지면 화소 β⁰ 평균보다 10 dB 넘게 낮은 화소만 씁니다. 나머지는 n_shadow_sidelobe_excluded로 셉니다(훨씬 밝은 산란체와 같은 거리에 있어 영상에서 그림자를 볼 수 없는 화소). 남는 그림자 화소가 없으면 truth_consistency는 skipped입니다. shadow = false 대조는 shadow = true 실행의 영상으로 고른 같은 화소에서 잽니다.
- Acceptance Criteria:
    Given 위 config,
    When  CPU에서 실행하면,
    Then  허용 목록 {WORKERS_CAPPED, MESH_FACE_GRAZING} 밖의 경고 없이 끝나고, 장면 부산란체가 10⁷개 이하이며, 다섯 정답 지도와 metadata.scene_geo가 기록된다.
    Given 위 CPU 실행 결과,
    When  정답 지도로 평가하면,
    Then  그림자 화소 β⁰ 평균이 지면 화소 β⁰ 평균보다 10 dB 이상 낮고, 그림자 화소와 지면 화소가 각각 10³개 이상이다.
    Given raytracing.shadow = false로 바꾼 같은 장면,
    When  실행하고 같은 화소로 평가하면,
    Then  그림자 화소 β⁰ 평균이 지면 화소 β⁰ 평균의 ±3 dB 안이다(어두움이 그림자 경로에서 나옴을 확인. 화소는 shadow = true 실행에서 고른 것).
- Tests:
    Unit:        N/A — 장면 전체에서만 의미가 있음
    Integration: N/A — E2E가 자료 → 장면 → raw → SLC → 정답 대조 전 사슬을 실행함
    E2E:         tests/e2e/test_geo_scene_e2e.py
- Evidence:
    evidence_pack/p1_scene/georeg0/

---

## Functional Requirements — P1-5 체적 산란(식생)과 수면 산란 (2026-12-17)

> 입력: `rd/problem_statement.md` P1-5 절, `rd/clarification_log.md` Q-48 ~ Q-54, `rd/assumptions_and_constraints_p1.md` P1-5 절(P1-A38 ~ P1-A47).
> 공통 조건: 따로 적지 않으면 X 대역 × GEOM0, aperture_fraction 0.5(Δaz ≈ 1.13 m, 대역과 무관), 잡음 off, 평가는 IF-08의 독립 기준식(체적 예측식, RVoG, Elfouhaily-Bragg, 정답 지도 기반 예측)입니다. 예측은 사슬 모듈을 import하지 않습니다. 실제 자료는 `data/radar_scene/worldcover_aoi.tif`, `canopy_height_aoi.tif`입니다(Q-53).
> 식생 체적 표적(다각형): `{id, kind "volume", vertices [[x, y], …] m(수평 다각형, 지면 z = base_z_m), base_z_m, canopy_height_m h_v, extinction_db_per_m κ_e, gamma0_db γ⁰_v, density(선택, 정수 ≥ 10, 기본 10. 해상도 셀 ρ_r·ρ_az의 수평 면적당 개수, P1-3 규칙과 같고 범위 밖은 SceneError), ground: surface(REQ-027·REQ-031의 surface)}`. 체적 표적의 지면 부산란체는 같은 id·같은 surface의 다각형 표적이 만드는 부산란체와 비트 동일하고, 감쇠 τ²는 그 부산란체의 단일 반사 기여에만 곱합니다. 다중 반사·혼합 경로의 진폭에는 곱하지 않습니다(Q-54). 체적 표적의 다각형이 다른 다각형 표적과 겹치면 ConfigError(conflicting_fields)입니다. 수면 Bragg는 surface.scattering의 새 모델 `{model "bragg_wind", u10_m_s, wind_dir_deg}`이고 material은 water여야 합니다. 둘 다 radar.polarization이 필요합니다(REQ-028).
> 기준 장면 **FOREST0** = 100 m × 100 m 수평 사각형 체적 표적(중심 (0, 0)), h_v 5 m, κ_e 0.5 dB/m, γ⁰_v −10 dB, density 10, 지면 rough sigma0_db −40 dB(어두운 지면)입니다. **FOREST0B**는 지면만 sigma0_db 0 dB(밝은 지면)로 바꾼 것입니다. 기준 수면 **WATER0** = 200 m × 200 m 수평 다각형, rough water(salinity 35 psu, 20 °C) bragg_wind, density 10입니다. 평가 화소는 영역 경계에서 거리 방향 (h_v·cot θ + 2 지거리 셀), 방위 방향 2 방위 셀 넘게 떨어진 화소입니다(높은 부산란체가 레이더 쪽으로 옮겨 보이는 거리만큼 뺌). 독립 셀 수 = 평가 영역의 지거리 길이 / (ρ_r / sin θ) × 방위 길이 / Δaz입니다. 이 조건에서 FOREST0는 look 30°·45°·60°에 약 1.4·10⁴·2.1·10⁴·2.7·10⁴, FOREST1은 약 2.6·10⁴, WATER0는 look 30°에 약 6.8·10⁴입니다.

### REQ-043 — 토지 피복·수관 높이 자료로 지면 모델 배정
- ID: REQ-043
- Title: geo 표적의 지면 부산란체마다 토지 피복 분류로 지면·식생 체적·수면 모델을 고르고, 나무의 수관 높이를 수관 높이 자료에서 가져오며, 그 출처를 기록한다
- Context: P1-4 장면은 지면이 한 재질이었습니다(Q-42). 토지 피복 자료(WorldCover)와 수관 높이 자료(ETH)를 받았으므로(Q-50, Q-52, Q-53), 실제 지역의 숲과 물을 자료에서 장면으로 옮길 수 있습니다.
- Inputs:
    geo 표적의 새 선택 키 land_cover: {file(uint8 분류 GeoTIFF), canopy_height: {file(같은 격자 uint8 m), codes [int](이 자료로 h_v를 정할 분류 코드), min_height_m float > 0}(선택), classes: {코드: {kind "ground"} | {kind "volume", canopy_height_m, extinction_db_per_m, gamma0_db, density(선택)} | {kind "water", u10_m_s, wind_dir_deg, material(water)}}}
    `data/radar_scene/worldcover_aoi.tif`, `canopy_height_aoi.tif`, GEOREG0 geo 표적(REQ-041)
- Outputs:
    지면 부산란체마다 분류 코드와 모델 종류, 체적 부산란체 집합(REQ-044), 수면 부산란체(REQ-046)
    metadata.scene_geo.land_cover: {files: [{path, sha256}], class_pixels {코드: 화소 수}(영역 안), class_sub_scatterers {코드: 수}, canopy_height_source {data: 화소 수, default: 화소 수, clipped: 화소 수}, classes(config 그대로)}
- Constraints:
    분류는 부산란체의 측지 위치가 든 화소 하나로 정합니다(P1-A45). canopy_height.codes의 분류는 화소 값을 h_v로 쓰고, 값이 nodata(255)이거나 min_height_m 미만이면 그 분류의 canopy_height_m을 씁니다. 화소 값이 60 m를 넘으면 60 m로 자르고 canopy_height_source.clipped로 셉니다. 다른 volume 분류는 canopy_height_m입니다. 분류표에 기본값은 없습니다. 영역에 나오지 않는 코드의 분류는 모델·재질을 만들지 않고 경고도 내지 않습니다.
    geo 표적의 생성 규칙: 지형 삼각형마다 기존 지면 부산란체(P1-4)를 만든 뒤 그 위치의 분류로 모델을 바꿉니다(ground는 그대로, water는 bragg_wind 면, volume은 지면 부산란체에 τ²). volume 분류의 체적 부산란체는 지형 삼각형마다 수평 투영 면적 × density / (ρ_r·ρ_az)개를 삼각형 안 수평 균일 위치로 뽑고, 그 위치의 분류가 volume인 것만 남기며, 높이는 그 점의 지형 높이 위 [0, h_v] 균일입니다. 난수는 장면 seed의 체적 전용 스트림에서 삼각형 순서대로 뽑습니다. 건물 윤곽 안에는 체적 부산란체도 만들지 않습니다(REQ-038).
    land_cover를 쓰지 않은 geo 표적은 P1-4와 비트 동일합니다(REQ-049).
    파일 형식·CRS·격자·분류표 거부 규칙은 P1-5 경계 조건표입니다.
- Acceptance Criteria:
    Given `worldcover_aoi.tif`, `canopy_height_aoi.tif`,
    When  land_cover 판독기로 읽으면,
    Then  두 배열이 PIL 전체 판독 값과 비트 동일하고, 왼쪽 위 화소 모서리가 (127.1105°, 39 − 16552/12000 = 37.6206666…°) ± 1e-9°, 화소 크기가 1/12000° ± 1e-15°이며, 화소 중심을 frame의 ENU(frame 높이)로 옮겨 GEOREG0 사각형 안에 드는 화소의 분류별 개수가 {10: 583, 30: 10, 40: 53, 50: 3014, 60: 12}(합 3672, `evidence_pack/p1_volume/source_data/source_data_20261217.txt`의 region_counts)와 같다.
    Given 4 × 4 화소 합성 래스터(분류 10·30·50·80이 2 × 2 블록씩, 분류 10 블록 안 한 화소의 수관 높이가 nodata)와 그 영역을 덮는 수평 DEM의 geo 표적, canopy_height.codes [10],
    When  장면을 만들면,
    Then  지면 부산란체마다 고른 분류가 그 위치의 화소 값과 같고(화소 경계 1 mm 안의 부산란체는 판정에서 뺌), nodata 화소의 체적은 기본 h_v를 쓰며 canopy_height_source.default가 1이다.
    Given GEOREG0 geo 표적 + REQ-048의 land_cover,
    When  장면을 만들면,
    Then  분류별 지면 부산란체 비율이, 영역 안이고 건물 윤곽 밖인 지형 메시 면적(1 m 이하 간격 표본으로 셈)의 분류별 비율 대비 ±1 %p이고, metadata.scene_geo.land_cover의 모든 항목이 기록된다.
    Given CRS가 EPSG 32652인 분류 파일, 수관 높이 파일의 원점이 한 화소 어긋난 경우, 영역 안 코드 40이 분류표에 없는 경우,
    When  config를 검증하면,
    Then  차례로 ConfigError(violated_rule="unsupported_crs"), ConfigError("conflicting_fields"), ConfigError("missing_required", detail에 40)이 발생한다.
- Tests:
    Unit:        tests/unit/test_land_cover_input.py
    Integration: tests/integration/test_land_cover_assignment_integration.py
    E2E:         N/A — REQ-048 E2E가 자료 → 장면 → 영상 전 사슬을 실행함
- Evidence:
    evidence_pack/p1_volume/land_cover/

### REQ-044 — 식생 체적 산란의 세기와 지면 감쇠
- ID: REQ-044
- Title: 식생 체적의 채널별 σ⁰와 수관 아래 지면의 감쇠가 층 적분 예측식(water-cloud 꼴)을 따른다
- Context: 지금 모델에는 체적 산란과 투과 감쇠가 없습니다(L-20). 3D 체적 부산란체(Q-48)가 층 적분 σ⁰와 τ²를 원인에서 재현해야 합니다.
- Inputs:
    FOREST0, FOREST0B, look ∈ {30°, 45°, 60°}, radar.polarization ∈ {hh, vv, hv}
- Outputs:
    채널별 SLC와 σ⁰ 산출물, metadata의 체적 부산란체 수
- Constraints:
    예측식: σ⁰_pq = γ⁰_v · w_pq · cos θ · (1 − τ²) + τ² · σ⁰_ground,pq, τ² = exp(−2κ_e h_v / cos θ), w_hh = w_vv = 1, w_hv = 1/3(P1-5 제약 "체적 예측식"). 체적 부산란체의 높이는 [0, h_v] 균일, 쌍극자 방향은 구면 균일이고, 둘 다 장면 seed 전용 스트림에서 뽑습니다(REQ-017과 같이 궤적·run.seed와 무관).
    독립 셀 ≥ 10⁴입니다.
- Acceptance Criteria:
    Given FOREST0, look ∈ {30°, 45°, 60°}, HH·VV·HV,
    When  평가 화소의 σ⁰를 평균하면,
    Then  채널별 평균 σ⁰가 예측식 대비 ±0.5 dB이고, look 30° → 60°에서 예측과 같은 방향으로 변한다.
    Given FOREST0와 FOREST0B(체적 부산란체는 장면 seed가 같아 비트 동일), look 45°, VV,
    When  두 실행의 선형 평균 σ⁰ 차를 선형 지면 σ⁰ 차(1 − 10⁻⁴)로 나누면,
    Then  그 값(τ² 추정)이 exp(−2κ_e h_v / cos 45°) = −7.1 dB 대비 ±0.5 dB이다.
    Given h_v = 0, κ_e = 0, γ⁰_v = +3 dB, radar.polarization 없이 체적 표적을 둔 config,
    When  config를 검증하면,
    Then  차례로 ConfigError("out_of_range"), ConfigError("out_of_range"), ConfigError("out_of_range"), ConfigError("missing_required")가 발생한다.
- Tests:
    Unit:        tests/unit/test_volume_scattering.py
    Integration: tests/integration/test_volume_sigma0_integration.py
    E2E:         N/A — 통합 시험이 장면 → raw → SLC → σ⁰ → 평가 전 사슬을 실행함
- Evidence:
    evidence_pack/p1_volume/sigma0/

### REQ-045 — 식생 체적의 편파와 InSAR 체적 결맞음
- ID: REQ-045
- Title: 체적의 교차 편파 비와 HH-VV 상관이 무작위 쌍극자 값을 따르고, 두 촬영의 간섭 결맞음과 위상 중심 높이가 RVoG 예측을 따른다
- Context: 체적 산란의 특징은 큰 교차 편파와 낮은 동일 편파 상관, 그리고 InSAR 위상 중심이 수관 안에 있는 것입니다. 하위 도구(편파 분해, 수관 높이 추정)를 시험하려면 이것이 원인에서 나와야 합니다.
- Inputs:
    편파: FOREST0, look 45°, HH·VV·HV(같은 장면 seed)
    InSAR: **FOREST1** = L 대역 × GEOM0, 300 m × 300 m 체적, h_v 15 m, κ_e 0.15 dB/m, γ⁰_v −10 dB, density 10, 지면 sigma0_db −40 dB(μ ≈ 0) 또는 −9.2 dB(μ ≈ 0.5), VV, 평행 궤적 B⊥ ∈ {0, 10, 20} m(REQ-017과 같은 방식)
- Outputs:
    채널별 SLC, 간섭 결맞음 |γ|, 위상 φ, 위상 중심 높이 h_c = φ / k_z
- Constraints:
    편파 예측: σ⁰_hv/σ⁰_vv = 1/3(−4.77 dB), σ⁰_hh/σ⁰_vv = 1(0 dB), |γ_hhvv| = 1/3.
    InSAR 예측: RVoG γ = (γ_v + μ) / (1 + μ)에 기선 스펙트럼 탈상관 1 − Δf/B를 곱한 값(P1-5 제약 "InSAR 체적 결맞음"). 실현 가능성 계산: μ = 0에서 B⊥ 10·20 m의 |γ| 0.882·0.624, h_c 9.34·9.62 m, μ = 0.5에서 0.808·0.376, 6.13·5.85 m(`evidence_pack/p1_volume/feasibility/rvog_20261217.txt`). 예측 위상 arg γ = k_z·h_c가 π보다 작아(B⊥ 20 m에서 k_z h_v = 3.27 rad이지만 arg γ ≈ 2.10 rad) 위상이 감기지 않습니다. 지면 위상 기준은 수평 지면의 0입니다(REQ-017).
    독립 셀 ≥ 10⁴입니다.
- Acceptance Criteria:
    Given FOREST0의 HH·VV·HV SLC,
    When  평가 화소에서 채널 세기 비와 HH-VV 결맞음을 추정하면,
    Then  σ⁰_hv/σ⁰_vv가 −4.77 ± 0.3 dB, σ⁰_hh/σ⁰_vv가 0 ± 0.3 dB, |γ_hhvv|가 0.33 ± 0.05이다.
    Given FOREST1(μ ≈ 0, μ ≈ 0.5 각각), B⊥ ∈ {0, 10, 20} m,
    When  두 SLC의 |γ|와 평균 위상을 평가 화소에서 추정하면,
    Then  |γ|가 예측 대비 ±0.05이고(B⊥ = 0이면 ≥ 0.99), B⊥ = 10·20 m의 h_c가 예측 대비 ±1 m이다.
- Tests:
    Unit:        N/A — 편파·결맞음은 장면 전체 통계에서만 의미가 있음(쌍극자 행렬 단위 검사는 REQ-044 단위 시험)
    Integration: tests/integration/test_volume_polarimetry_integration.py
    E2E:         tests/e2e/test_volume_insar_e2e.py
- Evidence:
    evidence_pack/p1_volume/polarimetry_insar/

### REQ-046 — 바람에 따른 수면 Bragg 산란
- ID: REQ-046
- Title: 수면 σ⁰가 풍속·풍향·입사각·편파에 따라 Elfouhaily 스펙트럼의 1차 Bragg 예측을 따른다
- Context: 물은 지금 사용자가 거칠기를 준 SPM 면일 뿐이라 바람 조건을 나타낼 수 없습니다(L-20, P1-2 제약). 수면 검출·풍속 추정 도구를 시험하려면 바람에서 밝기가 나와야 합니다.
- Inputs:
    WATER0, U10 ∈ {5, 10} m/s, 풍향은 φ_w ∈ {0°(마주 봄), 90°(측풍)}이 되게 둠, look ∈ {30°, 45°}, HH·VV
- Outputs:
    채널별 σ⁰ 산출물, metadata의 수면 매개변수(U10, 풍향, φ_w, K_B, Ψ(K_B, φ_w))
- Constraints:
    예측식: σ⁰_pq = 16π k⁴ cos⁴θ |α_pq|² Ψ(K_B, φ_w)(P1-5 제약 "수면"). 상수는 구현 전에 원문과 대조합니다(P1-A43). 수면은 촬영 중 정지입니다(Q-49). HV는 0입니다.
    독립 셀 ≥ 10⁴입니다.
- Acceptance Criteria:
    Given Bragg 식에 가우스 스펙트럼 Ψ = s² l² / (4π) · exp(−K² l² / 4)(s = 1 mm, l = 10 mm)을 넣고 θ ∈ {20°, 40°, 60°}, 재질 water·metal,
    When  σ⁰_hh, σ⁰_vv를 계산하면,
    Then  REQ-027 SPM 가우스 식 값과 상대 오차 1e-12 안에서 같다.
    Given WATER0, U10 · φ_w · look의 8 조합, HH·VV,
    When  평가 화소의 σ⁰를 평균하면,
    Then  채널별 평균 σ⁰가 예측 대비 ±0.5 dB이고, 풍상/측풍 비(φ_w 0° 대 90°)가 예측 대비 ±0.3 dB이며, 모든 조합에서 U10 10 m/s의 σ⁰가 5 m/s보다 크다.
    Given U10 = 1 m/s, wind_dir_deg = 360, 재질 soil인 bragg_wind 면, 수면 국부 입사각이 15°가 되는 look,
    When  config를 검증하면,
    Then  차례로 ConfigError("out_of_range"), ConfigError("out_of_range"), ConfigError("invalid_choice"), ConfigError("model_out_of_validity")가 발생한다.
- Tests:
    Unit:        tests/unit/test_bragg_wind_sea.py
    Integration: tests/integration/test_wind_sea_integration.py
    E2E:         N/A — 통합 시험이 장면 → raw → SLC → σ⁰ → 평가 전 사슬을 실행함
- Evidence:
    evidence_pack/p1_volume/water/

### REQ-047 — 건물 그림자 속 식생과 다중 반사 경로 불변
- ID: REQ-047
- Title: 건물이 가린 식생 부산란체는 기여하지 않고, 식생은 다른 경로를 바꾸지 않는다
- Context: 사용자 결정 Q-54(식생은 가려지기만 함). 도심 숲 장면에서 건물 그림자가 수관에도 생겨야 하고, 식생 때문에 P1-1 경로 결과가 달라지면 안 됩니다.
- Inputs:
    BOX1(REQ-031 절, 높이 15 m) + 건물 뒤(−y 쪽) 지면에 붙인 체적 표적 80 m(방위) × 60 m(거리), h_v 5 m, κ_e 0.5 dB/m, γ⁰_v −10 dB, 체적의 ground는 GROUND0와 같은 surface이고 GROUND0 다각형은 체적 바닥을 뺀 나머지, look 45°, HH, raytracing {max_order 1, shadow true}과 shadow false
    BOX1 + 앞벽(+y 쪽) 앞에 같은 체적 표적(ground 구성도 같음), raytracing {max_order 2, shadow true}. 비교 config는 체적 표적을 같은 id·같은 꼭짓점·같은 ground surface의 다각형 표적으로 바꾼 것
- Outputs:
    SLC, β⁰, IF-10 경로 기록(등가 산란체 배열)
- Constraints:
    가시성은 부산란체의 3D 위치에서 판정합니다. look 45°에서 뒷벽으로부터 지면 거리 d인 화소의 모든 체적 원천이 가려지는 조건은 d ≤ H − 2h_v = 5 m이고, 모든 원천이 열리는 조건은 d ≥ H·tan θ = 15 m입니다(높이 z인 점은 레이더 쪽으로 z·cot θ 옮겨 보임). 열린 구역의 하한 25 m는 여유를 둔 값입니다.
- Acceptance Criteria:
    Given 건물 뒤 체적 표적, shadow true,
    When  방위 방향이 건물 끝에서 2 방위 셀 안쪽이고, 뒷벽에서 d ∈ [2 지거리 셀, 5 m − 2 지거리 셀]인 화소와 d ∈ [25 m, 60 m − (h_v·cot θ + 2 지거리 셀)]인 화소의 β⁰ 평균을 비교하면,
    Then  앞 구역이 10 dB 이상 어둡고, 두 구역 화소가 각각 10²개 이상이다.
    Given 같은 장면, shadow false,
    When  같은 화소로 비교하면,
    Then  두 구역 β⁰ 평균 차가 ±3 dB 안이다.
    Given 앞벽 앞 체적 표적 config와 그 체적 표적을 다각형 표적으로 바꾼 config(max_order 2),
    When  IF-10 경로 기록을 비교하면,
    Then  다중 반사 등가 산란체 배열(위치, 경로 길이, 진폭)이 비트 동일하다.
- Tests:
    Unit:        N/A — 가시성 판정 단위 시험은 REQ-033의 것을 그대로 씀
    Integration: tests/integration/test_volume_shadow_integration.py
    E2E:         N/A — 통합 시험이 전 사슬을 실행함
- Evidence:
    evidence_pack/p1_volume/shadow/

### REQ-048 — 실제 수락 영역의 토지 피복 장면 → 영상 → 정답 대조
- ID: REQ-048
- Title: GEOREG0에 토지 피복·수관 높이를 넣은 장면을 결상하고, 식생 화소의 밝기가 정답 지도로 따로 계산한 예측과 맞으며, 정답 지도에 식생·물과 수관 높이가 기록된다
- Context: P1-4 GEOREG0에 자료 기반 식생을 더해 실제 지역 장면의 충실도를 올립니다. GEOREG0(화소 중심 기준 3672 화소)는 건물지 82.1 %, 나무 15.9 %, 농경지 1.4 %, 맨땅 0.3 %, 초지 0.3 %입니다.
- Inputs:
    REQ-041의 GEOREG0 config(X 대역, max_order 1) + land_cover {file worldcover_aoi.tif, canopy_height {file canopy_height_aoi.tif, codes [10], min_height_m 2}, classes {10: volume(canopy_height_m 15, κ_e 0.8 dB/m, γ⁰_v −7 dB), 20: volume(2 m, 1.5 dB/m, −10 dB), 30: volume(0.5 m, 3.0 dB/m, −13 dB), 40: volume(1.0 m, 2.5 dB/m, −11 dB), 50: ground, 60: ground, 80: water(U10 5 m/s, wind_dir_deg 0, material water {salinity_ppt 0, temp_c 15})}}. GEOREG0에는 코드 20·80이 없어 그 분류는 모델·재질을 만들지 않습니다(REQ-043). 분류표 값은 장면 매개변수입니다(P1-A46). output.products에 truth_maps
- Outputs:
    산출물 묶음(SLC, β⁰, σ⁰, 정답 지도 일곱: P1-4의 다섯 + land_cover를 쓸 때만 만드는 truth_canopy_height_m과 truth_land_cover_code(지형 점의 분류 코드, uint8, 지형 점 없음·지붕·벽 화소 0). 2026-12-17 UF 설계 개정: 분류별 κ·γ⁰_v로 예측하려면 화소의 분류가 필요함), truth_material 값 {0 없음, 1 지면, 2 지붕, 3 벽, 4 식생, 5 물}, metadata.scene_geo.land_cover, metrics.json의 vegetation_consistency: {measured_mean_db, predicted_mean_db, diff_db, n_pixels}
- Constraints:
    정답 지도의 4·5: 지형 점(P1-4 정답 지도의 지형 표본)의 분류가 volume이면 4, water면 5입니다(수관 높이만큼 옮겨 보이는 위치가 아니라 지형 점 기준). 우선순위는 지붕 > 벽 > 식생·물 > 지면이라, 4·5는 1만 대신합니다. truth_canopy_height_m은 같은 지형 점에 배정된 h_v(식생 밖 0)입니다.
    식생 화소: truth_material = 4, truth_shadow = truth_layover = 0, 식생 영역 경계에서 거리 방향 (max h_v · cot θ_i + 2 지거리 셀), 방위 방향 2 방위 셀 넘게 떨어진 화소. max h_v는 장면 전체 h_v의 최댓값, θ_i는 σ⁰ 산출물의 입사각(개구 중심, 영상 격자 평면 기준)입니다. 부엽 보호는 REQ-041의 방식에서 기준만 식생 예측 평균으로 바꿔 적용합니다(누설이 그보다 10 dB 넘게 낮은 화소만 씀).
    판정량은 σ⁰ 산출물(σ⁰ = β⁰·sin θ_i, 영상 격자 평면 기준)입니다. 예측: 화소마다 truth_canopy_height_m, truth_land_cover_code로 고른 분류표 값, 정답 지도 지형의 경사(α, 거리 방향 성분 α_r)와 국부 입사각 θ_n으로 경사 체적 예측식(P1-5 제약 "체적 예측식")의 σ⁰_h를 구하고, 영상 격자 면적 환산 F = sin θ_i cos α_r / sin(θ_i − α_r)를 곱해 선형 평균합니다. 지면 항은 P1-4 지면 surface 모델 값에 τ²를 곱합니다.
    정답 지도는 지리 자료와 분류표만으로 계산합니다(IF-10 결과를 쓰지 않음).
- Acceptance Criteria:
    Given 위 config,
    When  CPU에서 실행하면,
    Then  허용 목록 {WORKERS_CAPPED, MESH_FACE_GRAZING} 밖의 경고 없이 끝나고, 장면 부산란체(체적 포함)가 10⁷개 이하이며, 정답 지도 일곱과 metadata.scene_geo.land_cover가 기록되고, 지형 점의 실제 위치(결상 위치에서 거리 방향으로 (높이 − 격자 높이)·cot θ_i만큼 되돌린 위치)가 영역 안인 truth_material ∈ {1, 4, 5} 화소 가운데 4의 비율이, 같은 화소의 실제 위치에서 토지 피복 래스터를 독립 조회(UF-11-09)한 volume 분류 비율 대비 ±2 %p이다(2026-12-17 개정, Q-55: 지붕·벽 화소가 가리는 지면은 대부분 건물지라 지형 메시 면적 비율과는 다른 지면 집합임).
    Given 위 실행 결과,
    When  식생 화소의 σ⁰ 평균을 예측과 비교하면,
    Then  diff_db가 ±1 dB 안이고 식생 화소가 10³개 이상이다.
    Given land_cover를 뺀 같은 config,
    When  실행하면,
    Then  P1-4 GEOREG0 기록과 SLC·정답 지도 다섯이 비트 동일하다(REQ-049).
- Tests:
    Unit:        N/A — 장면 전체에서만 의미가 있음(배정·판독 단위 시험은 REQ-043)
    Integration: N/A — E2E가 전 사슬을 실행함
    E2E:         tests/e2e/test_geo_landcover_e2e.py
- Evidence:
    evidence_pack/p1_volume/georeg0/

---

## Functional Requirements — P2-1 지구 곡률, 항공기 기동·난류 궤적, 자세와 안테나 지향 (2026-12-18)

> 입력: `rd/problem_statement.md` P2-1 절, `rd/clarification_log.md` Q-56 ~ Q-59, `rd/assumptions_and_constraints_p2.md` P2-1 절(P2-A1 ~ P2-A10).
> 공통 조건: 따로 적지 않으면 X 대역, look 45°, right, PRF 300 Hz, 잡음 off입니다. frame은 lat0 37.5°, lon0 127.0°, h0 0 m입니다. 평가는 IF-08의 독립 기준식(측지 변환, 회전식, 선회·크랩 식, Dryden 해석 스펙트럼, 레이더 방정식 × 왕복 이득, ACCC 도플러 중심)이고, 예측은 사슬 모듈을 import하지 않습니다.
> 기호와 키: 자세 기준, 안테나 장착(b_b, a_b, e_b), 비행 계획, 난류 모델, 처리 개구 중심, 타원체 장면의 정의는 `rd/assumptions_and_constraints_p2.md` Constraints에 있습니다. 새 키(이름은 IF 설계에서 확정)는 다음과 같습니다.
> - 외부 npz의 frame·자세 열
> - platform.mode = flight_plan과 flight_plan 블록(시작점, χ0, V_a, 바람, 구간, 난류, 표본율)
> - platform.attitude.antenna ∈ {velocity(기본, 지금의 A9), body_fixed, stabilized}
> - radar.mount_squint_deg(s_m, 기본 0)
> - scene.earth_curvature(bool, 기본 false)
> 기준 비행 **LEVEL0** = flight_plan, level 구간 하나(60 s), 시작점은 E (−1000, 5000) m 위 타원체 높이 5000 m, χ0 = 90°(동쪽), V_a = 100 m/s, 무풍, attitude.antenna body_fixed입니다. 빔 중심이 시작 약 10 s 뒤 원점 근처를 지나는 GEOM0 상당 기하이고, 타원체 곡률 때문에 ENU z는 약 4998 m입니다. 펄스 범위는 따로 적지 않으면 기본값(격자 중심의 빔 중심 통과 펄스를 처리 개구 중심으로, P2-1 제약 "처리 개구와 펄스 범위")입니다. BP 격자 간격은 GEOM0 규칙(해상도 단위 / 2, 지거리 약 0.177 m)입니다.
> 기준 장면:
> - **ATT0** = LEVEL0 궤적을 측지 npz로 쓰고 자세 열을 더한 외부 궤적입니다. 자세는 롤 3° + 2° sin(2π·0.2 t), 피치 0.5°, 요 90° + 0.5° sin(2π·0.1 t)(50 Hz 표본)입니다. 원점에 점 표적(σ 1 m²) 하나를 두고, 펄스는 원점 표적의 3 dB 빔 통과 전체를 덮도록 n_pulses 900(3 s)입니다. npz의 시간 원점은 원점 표적의 빔 중심 통과 시각이고 t0는 external의 지금 기본값(t = 0 중심)입니다(IF 설계 P21-D5). 산출물은 raw, slc, platform_attitude입니다(IF-08 지향 예측이 펄스 자세를 이 산출물에서 읽음).
> - **ATT0S** = ATT0을 stabilized로 바꾼 것입니다.
> - **CRAB0** = LEVEL0에 바람 5.234 m/s(항적에 수직, 크랩 약 3.0°)를 더한 것입니다. 원점 점 표적에 aperture_fraction 0.5를 씁니다. 도플러 중심용으로 방위 빔 자국을 덮는 균일 거친 면(sigma0_db −10 dB, density 10)을 따로 둡니다.
> - **TURB0** = LEVEL0 + 난류 σ_u = σ_v = σ_w = 1.5 m/s, L 533.4 m, T_r 1 s, T_ap 10 s, 자세 섭동 0입니다. 점 표적 5개(원점과 거리·방위 ±20 m)에 aperture_fraction 0.5를 씁니다.
> - **TURB0A** = TURB0에 자세 섭동 σ_att(롤 1°, 피치 0.5°, 요 0.3°)와 τ_att 2 s를 더한 것입니다.
> - **CURV0** = earth_curvature true입니다. 점 표적은 E (0, 8000) m, z = 0(타원체 높이 h0)에 두고, 비행은 LEVEL0과 같되 시작점이 E (−1000, 13000) m 위 타원체 높이 5000 m입니다. BP 격자는 표적 둘레이고 z는 타원체를 따릅니다.

### REQ-050 — 측지·ECEF 상태 벡터와 자세를 가진 외부 궤적
- ID: REQ-050
- Title: 외부 상태 벡터를 ENU·ECEF·측지 좌표로 받고 자세 열을 함께 받아, 같은 궤적이면 좌표 형식과 무관하게 같은 PlatformState와 SLC를 만든다
- Context: GNSS/INS 기록과 외부 비행 모델은 위치를 측지나 ECEF로, 자세를 NED 기준 오일러 각으로 줍니다. 지금은 ENU 위치·속도만 받고 자세가 없습니다(REQ-013, L-06, D-E).
- Inputs:
    npz: t_s float64 s [M](단조 증가, ≥ 50 Hz), frame ∈ {enu, ecef, geodetic}(없으면 enu)
    enu·ecef: pos_m float64 m [M,3], vel_mps float64 m/s [M,3]
    geodetic: lat_deg, lon_deg float64 deg [M], h_m float64 m [M](타원체 높이), vel_ned_mps float64 m/s [M,3]
    선택: roll_deg, pitch_deg, yaw_deg float64 deg [M](NED(a) 기준 ZYX)
- Outputs:
    PlatformState: t_k [K], 위치·속도 E [K,3], 자세가 있으면 attitude_rad [K,3](롤, 피치, 요, 내부 rad 규약. 산출물은 deg)
- Constraints:
    위치·속도는 E로 옮긴 뒤 지금의 3차 Hermite 보간을 씁니다. 자세는 단위 사원수 SLERP입니다. 외삽은 하지 않습니다(REQ-013). 속도·고도 검사는 E로 옮긴 뒤 ENU 값으로 합니다(입력 형식과 무관). 자세 열이 없는 npz와 frame이 없는 npz는 지금과 같게 동작합니다.
- Acceptance Criteria:
    Given LEVEL0 궤적(100 Hz 표본)을 ENU, ECEF, 측지 npz로 각각 쓴 세 config,
    When  PlatformState를 만들고 GEOM0 원점 점 표적을 결상하면,
    Then  E로 옮긴 표본점이 위치 1e-8 m, 속도 1e-9 m/s 안에서 같고, 펄스 위치가 1e-8 m, 펄스 속도가 1e-6 m/s 안에서 같으며(Hermite 미분의 반올림 증폭), 세 SLC의 ‖ΔSLC‖/‖SLC‖가 ≤ 1e-5이다.
    Given 롤 5° sin(2π·0.5 t), 피치 3° sin(2π·0.3 t), 요 90° + 4° sin(2π·0.4 t)를 50 Hz로 표본화한 자세 열,
    When  PRF 300 Hz 펄스 시각으로 보간하면,
    Then  보간한 자세로 회전한 시선 방향(b_b, s_m = 0)이 해석 자세의 시선 방향과 최대 1e-4 rad 안이다.
    Given 자세 열이 둘만 있는 npz, frame = "utm"인 npz, geodetic인데 h_m이 없는 npz, 롤 70°인 표본이 있는 npz,
    When  config를 검증하거나 PlatformState를 만들면,
    Then  차례로 ConfigError("missing_required"), ConfigError("invalid_choice"), ConfigError("missing_required"), 그 시각을 담은 TrajectoryError가 발생한다.
- Tests:
    Unit:        tests/unit/test_geodetic_trajectory.py
    Integration: tests/integration/test_external_geodetic_integration.py
    E2E:         N/A — 통합 시험이 파일 → 궤적 → 합성 → 결상을 실행함
- Evidence:
    evidence_pack/p2_platform/external/

### REQ-051 — 비행 계획 생성: 등고도 측지선, 정상 선회, 상승·하강, 바람과 크랩
- ID: REQ-051
- Title: 비행 계획(구간 목록, 대기 속도, 바람)으로 타원체 위 궤적과 공칭 자세를 생성하고, 선회 반경·크랩 각·높이가 해석식과 맞는다
- Context: 지금 내장 궤적은 ENU 평면 위의 직선뿐이라 지구 곡률, 기동, 측풍 크랩을 만들 수 없습니다(L-06). 시작점의 접선 방향으로 곧게 날면 2 km 뒤 등고도보다 약 0.31 m 높아집니다.
- Inputs:
    flight_plan: start {lat_deg, lon_deg, h_m} 또는 position_m(E), course_deg χ0, airspeed_mps V_a ∈ [50, 300], wind {speed_mps, from_deg}(선택), segments [{kind ∈ {level, turn, climb}, duration_s, bank_deg(turn), roll_rate_deg_s(turn, 기본 10), path_angle_deg(climb), pitch_rate_deg_s(climb, 기본 1)}], sample_rate_hz(기본 100), t0_s(선택)
- Outputs:
    StateVectors(E, 표본율 간격) + 공칭 자세 [M,3], 이어서 REQ-050과 같은 보간으로 PlatformState
- Constraints:
    정의는 P2-1 제약 "비행 계획"입니다. 속도는 비행 높이에서 잰 항공기 위치의 3차원 속도입니다. turn·climb의 판정 창은 진입 끝 ~ 이탈 시작입니다. g = 9.80665 m/s²입니다(P2-A2). 비행 계획의 각도는 북에서 시계 방향이고, straight_line의 heading_deg(동쪽에서 반시계 방향)는 그대로 둡니다. 측지선은 IF-08에서 독립 식(Vincenty 역해)으로 대조합니다.
- Acceptance Criteria:
    Given level 구간을 120 s로 늘린 LEVEL0,
    When  궤적을 생성하면,
    Then  모든 표본의 타원체 높이가 5000 m ± 1 mm이고, 3차원 속도 크기가 100 m/s 대비 상대 1e-6 안이며, 시작점에서 100 m 넘게 떨어진 표본마다 발밑점까지 Vincenty 역해의 도착 방위각이 그 표본의 항적각과 1e-6 rad 안이며, 시작점의 초기 속도 방향 직선에서 잰 궤적의 아래쪽 거리가 2 km 지점에서 0.31 ± 0.01 m이다.
    Given LEVEL0에 이어 turn(φ_c 20°, 60 s), 무풍,
    When  궤적을 생성하면,
    Then  판정 창(롤 진입 끝 ~ 롤 이탈 시작)에서 비행 높이의 국부 수평면에서 잰 선회 반경이 V_a²/(g tan 20°) = 2802 m 대비 상대 1e-4 안이고, 공칭 자세의 롤이 20°이며, 구간 경계에서 위치 불연속이 ≤ 1e-9 m이다.
    Given level 구간을 120 s로 늘린 LEVEL0에 바람 5.234 m/s(시작점 항적에 수직, 북 기준 방향 고정)와 이어지는 climb(γ 3°, 30 s),
    When  궤적을 생성하면,
    Then  level 구간의 표본마다 요와 항적의 차가 asin(W_⊥(t)/100) 대비 1e-9 rad 안이고(W_⊥(t)는 그 시각 항적에 수직인 바람 성분), 발밑점이 시작 측지선에서 벗어남이 ≤ 1 mm이며, climb 판정 창에서 높이 변화율이 V_a sin 3° 대비 상대 1e-6, 피치가 3°이고, 구간 경계에서 위치·속도가 연속이다(위치 ≤ 1e-9 m).
    Given 시작 항적각 300°, 이어지는 turn(φ_c 20°, 60 s, 오른쪽), output.products [platform_attitude, platform_flight],
    When  실행하면,
    Then  산출물의 요가 360°를 지나는 곳에서도 연속이고(인접 펄스 차 < 1°), 선회 끝의 요가 300° + 선회각(롤 진입·이탈 2 s씩 포함 약 118.5°, 곧 약 418.5°)으로 기록된다.
    Given 경사각 50°, 바람 45 m/s, γ 12°, 구간 길이 합이 펄스 시간보다 짧은 비행 계획,
    When  config를 검증하거나 궤적을 만들면,
    Then  차례로 ConfigError("out_of_range") 셋과 외삽을 거부하는 TrajectoryError가 발생한다.
- Tests:
    Unit:        tests/unit/test_flight_plan.py
    Integration: N/A — 궤적 생성은 단위 시험으로 판정하고, 결상 사슬은 REQ-053·REQ-055가 실행함
    E2E:         N/A — REQ-055가 같은 생성기로 전 사슬을 실행함
- Evidence:
    evidence_pack/p2_platform/flight_plan/

### REQ-052 — 대기 난류: Dryden 돌풍에 따른 위치 편차와 자세 섭동
- ID: REQ-052
- Title: 난류 블록이 seed로 재현되는 위치 편차와 자세 섭동을 만들고, 그 스펙트럼과 분산이 Dryden × 항공기 응답 × 경로 유지의 해석식과 맞는다
- Context: 실제 항공기 SAR의 궤적은 난류로 공칭 경로에서 흔들리고, 이 흔들림이 위상 오차와 빔 이동의 원인입니다. 다음 단계의 MoCo·자동초점(P2-5)을 시험하려면 통계가 알려진 흔들림이 필요합니다(L-06, Q-58).
- Inputs:
    flight_plan.turbulence: model "dryden", sigma_mps [3](앞, 오른쪽, 아래), length_m [3](기본 533.4), response_tau_s T_r(기본 1), autopilot_tau_s T_ap(기본 10), attitude_sigma_deg [3](롤, 피치, 요, 기본 0), attitude_tau_s [3](기본 1); run.seed
- Outputs:
    StateVectors와 자세(공칭 + 섭동), metadata.platform.turbulence(매개변수, 스트림 이름, 실현 통계: 축별 위치 편차·자세 섭동 RMS), 선택 산출물 platform_flight(생성 표본율의 연속 궤적: platform_flight_t_s float64 [M], platform_flight_pos_m float64 [M,3](E), platform_flight_vel_mps float64 [M,3], platform_flight_attitude_deg float64 [M,3], platform_flight_nominal_pos_m float64 [M,3](난류 전 공칭), platform_flight_delta_p_m float64 [M,3](대기 속도 축 앞·오른쪽·아래의 난류 위치 편차, 난류 없으면 0), platform_flight_attitude_perturbation_deg float64 [M,3](자세 섭동, 없으면 0); 요는 연속값입니다. 기준은 궤적 출처(비행 계획의 첫 생성 표본, 외부 npz의 첫 표본)의 요를 [0, 360)에 두는 360° 배수 하나이고, platform_attitude와 platform_flight가 같은 배수를 씁니다(UF 설계 2026-12-18). 그 뒤는 인접 값의 차가 (−180°, 180°]가 되게 펼칩니다(360°를 지나도 튀지 않음))
- Constraints:
    모델은 P2-1 제약 "난류"입니다(Dryden 길이 규약은 MIL-F-8785C, L_u = L_v = L_w). 정확한 이산화를 쓰고, 난수는 run.seed에서 갈라진 새 난류 전용 스트림에서만 뽑습니다. 그래서 난류를 쓰지 않은 실행의 다른 스트림은 바뀌지 않습니다.
- Acceptance Criteria:
    Given σ = [1.5, 1.5, 1.5] m/s, L 533.4 m, T_r 1 s, T_ap 10 s, 자세 σ [1, 0.5, 0.3]°, τ 2 s, V_a 100 m/s, 100 Hz, seed 1 ~ 64로 각 600 s,
    When  위치 편차와 자세 섭동의 Welch 스펙트럼을 실현에 걸쳐 평균하면,
    Then  1/3 옥타브 대역 평균이 해석 스펙트럼(S_δp, 1차 Gauss-Markov) 대비 ±1 dB(0.05 Hz ≤ f ≤ 5 Hz)이고, 축별 표준편차가 해석값 대비 ±5 %이다.
    Given 같은 config와 seed로 두 번,
    When  궤적을 생성하면,
    Then  StateVectors와 자세가 비트 동일하고, seed만 바꾼 실현은 위치 편차가 다르다.
    Given TURB0A에 output.products [platform_flight, platform_attitude]를 더한 실행,
    When  산출물을 읽으면,
    Then  platform_flight_pos_m이 platform_flight_nominal_pos_m + (대기 속도 축 → E 회전)·platform_flight_delta_p_m과 1e-9 m 안에서 같고, metadata의 펄스 위치가 platform_flight를 3차 Hermite로 보간한 값과 1e-9 m 안에서 같으며, platform_attitude_deg가 platform_flight_attitude_deg를 SLERP 보간한 값과 1e-9° 안에서 같다.
    Given σ = 0, 자세 σ = 0인 난류 블록,
    When  궤적을 생성하면,
    Then  난류 블록이 없는 같은 비행 계획과 비트 동일하다.
    Given σ = 12 m/s, L = 5 m, T_ap = 0.5 s,
    When  config를 검증하면,
    Then  각각 ConfigError("out_of_range")가 발생한다.
- Tests:
    Unit:        tests/unit/test_turbulence.py
    Integration: N/A — 통계는 생성기 단위에서 판정하고, 결상 효과는 REQ-055가 봄
    E2E:         N/A — REQ-055
- Evidence:
    evidence_pack/p2_platform/turbulence/

### REQ-053 — 자세에 따른 안테나 지향(기체 고정·안정화)과 빔 중심 처리 개구
- ID: REQ-053
- Title: 안테나 시선이 자세와 장착 각에서 나오고, 펄스별 점 표적 세기와 도플러 중심이 그 지향의 예측과 맞으며, 결상이 빔 중심을 따라 처리 개구를 잡는다
- Context: 지금 빔은 속도를 따르는 broadside에 고정되어(A9) 지향 오차, 스퀸트 변동, 빔 이동을 모의할 수 없습니다(L-07, D-E). 측풍 크랩은 기체 고정 안테나를 스퀸트시키고, 처리 개구가 broadside에 남으면 표적이 빔 밖에 있게 됩니다(X 대역 1 m 안테나의 방위 빔폭 1.58°, 크랩 3°는 look 45°에서 실효 스퀸트 asin(sin 3° · sin 45°) = 2.1°).
- Inputs:
    platform.attitude.antenna ∈ {velocity(기본), body_fixed, stabilized}, radar.mount_squint_deg s_m, radar.look_angle_deg L(장착 시선각), 자세 출처(REQ-050 자세 열 또는 REQ-051 비행 계획)
- Outputs:
    펄스별 안테나 좌표계(a, e, d) E [K,3,3], raw·SLC, metadata.platform.attitude(모드, 장착, 자세·시선 통계, 처리 개구 중심 스퀸트), 선택 배열 산출물 platform_attitude_deg [K,3]
- Constraints:
    정의는 P2-1 제약 "자세 기준", "안정화", "자세 모드", "처리 개구와 펄스 범위"입니다. 패턴 모양은 지금의 분리형 sinc입니다(REQ-003). IF-06 보정도 같은 지향과 처리 개구를 씁니다. 예측은 IF-08이 metadata의 펄스 위치·자세와 독립 회전식으로 구합니다. 예측 피크 세기 비는 (Σ_k w_k G_k / R_k²)²의 비입니다(G_k 단방향 전력 이득, w_k 방위 창 가중, R_k 거리).
- Acceptance Criteria:
    Given 무작위 자세 10⁴ 표본(롤 ±60°, 피치 ±30°, 요 0 ~ 360°)과 항공기 위치(frame에서 50 km 안), L ∈ {30°, 45°, 60°}, s_m ∈ {0°, 10°}, look_side ∈ {right, left} 가운데 빔 중심이 지평선 아래(아래 성분 ≥ sin 5°)인 표본,
    When  안테나 좌표계를 구하면,
    Then  시선·길이·높이 방향이 독립 회전식 대비 ≤ 1e-12 rad이고, body_fixed에 롤 = 피치 = 0, 요 = 속도 방향, s_m = 0을 주면 A9 식의 연직축을 항공기 위치의 타원체 법선으로 바꾼 좌표계와 1e-12 rad 안에서 같다.
    Given ATT0과 ATT0S,
    When  raw를 거리 압축하고(REQ-005) 펄스별 점 표적 피크 세기를 재면,
    Then  예측 왕복 이득이 최댓값 −6 dB 이상인 펄스에서 측정이 예측(레이더 방정식 × 왕복 이득) 대비 ±0.2 dB이다. 또 ATT0S의 측정이 롤·피치를 넣은 body_fixed 예측과 다른 펄스(차 ≥ 1 dB)가 있다(안정화가 실제로 작동한다는 대조).
    Given CRAB0과 같은 config의 무풍 실행,
    When  결상하고 도플러 중심을 ACCC로 재면,
    Then  두 실행의 점 표적 피크가 참 위치에서 ≤ 0.1 화소이고, 방위 IRW가 이론값 ±2 %이며, 피크 세기 비가 예측 비 대비 ±0.3 dB이다. 균일 면의 도플러 중심은 예측 2 v·d / λ(PRF로 접음) 대비 ±0.02 PRF이고, 균일 면의 σ⁰ 평균이 무풍 실행 대비 ±0.3 dB이다(보정이 지향을 따른다는 확인).
    Given CRAB0에 부개구 둘 processing.subaperture [{center_deg −0.25·Ψ, width_deg 0.5·Ψ}, {center_deg +0.25·Ψ, width_deg 0.5·Ψ}](Ψ = 처리 개구 deg, 중심은 ψ_c 기준),
    When  결상하면,
    Then  두 부개구 영상 모두 점 표적 피크가 참 위치에서 ≤ 0.1 화소이고, 두 피크 세기의 비가 예측 비(각 부개구 창 가중 G_k / R_k² 합의 제곱 비) 대비 ±0.3 dB이다. 부개구 중심이 ψ = 0 기준이면 두 부개구가 실효 스퀸트 2.1°의 빔에서 벗어나므로, 이 판정이 빔 기준 해석을 가른다.
    Given CRAB0에서 platform.t0_s를 옮겨 원점 표적의 처리 개구 일부가 펄스 범위 밖에 놓이게 한 config와 기본 펄스 범위의 CRAB0,
    When  결상하면,
    Then  앞의 실행은 경고 APERTURE_TRUNCATED를 남기고 detail에 처리 개구가 다 덮이지 않은 화소 비율(> 0)과 최소 덮임 비율(< 1)을 적으며, 뒤의 실행에는 이 경고가 없다.
    Given attitude.antenna = stabilized인데 자세 출처가 없는 config, s_m = 50°, body_fixed와 output.products의 truth_maps를 함께 쓴 config, 빔 중심이 지평선 위로 가는 자세(right, look 75°, 롤 −20°),
    When  config를 검증하거나 실행하면,
    Then  차례로 ConfigError("missing_required"), ConfigError("out_of_range"), ConfigError("conflicting_fields"), 그 시각을 담은 TrajectoryError가 발생한다.
- Tests:
    Unit:        tests/unit/test_attitude_pointing.py
    Integration: tests/integration/test_attitude_pointing_integration.py
    E2E:         N/A — 통합 시험이 궤적 → 합성 → 거리 압축·결상 → 평가를 실행함
- Evidence:
    evidence_pack/p2_platform/pointing/

### REQ-054 — 타원체를 따르는 합성 장면과 결상 격자
- ID: REQ-054
- Title: earth_curvature를 켜면 합성 표적과 BP 격자가 타원체면을 따르고, 영상 속 표적 위치가 측지 기준 참 위치와 맞는다
- Context: 합성 표적과 격자는 지금 frame 접평면 위에 있습니다. 접평면은 원점에서 8 km 떨어진 곳에서 타원체보다 약 5.0 m 높고, look 45°에서는 이것이 약 5 m의 지거리 오차가 됩니다(GEOM0 지거리 해상도 단위 0.35 m). geo 표적은 이미 정확 변환입니다(P1-4).
- Inputs:
    scene.earth_curvature bool(기본 false), 합성 표적(point, canonical, surface, building, mesh, volume), grid.z_m(타원체 높이 − h0)
- Outputs:
    E 좌표로 옮긴 표적·격자, metadata.platform.earth_curvature(표적별 기준점의 측지 좌표)
- Constraints:
    정의는 P2-1 제약 "타원체 장면"입니다. geo 표적은 이미 정확 변환이라 건너뛰고, geo 장면의 합성 표적과 격자는 옮깁니다. 표적 기준점은 frame 원점에서 수평 50 km 안이어야 합니다.
- Acceptance Criteria:
    Given 점 표적과 격자 화소의 (x, y, z) 10⁴ 표본(수평 50 km 안, z −100 ~ 3000 m),
    When  earth_curvature로 옮기면,
    Then  옮긴 점의 측지 높이(IF-08 독립 측지 변환)가 h0 + z 대비 ≤ 1e-6 m이고, 수평 E 좌표가 그대로이다.
    Given 한 변 200 m 정사각 다각형 표적(기준점 E (0, 8000))과 상자 건물,
    When  earth_curvature로 옮기면,
    Then  기준점의 측지 높이가 h0 + z 대비 ≤ 1e-6 m이고, 다각형 법선이 기준점의 타원체 법선과 1e-9 rad 안이며, 꼭짓점 사이 거리가 그대로이다(1e-9 m).
    Given CURV0,
    When  결상하면,
    Then  피크가 참 E 위치(측지 변환으로 독립 계산)에서 ≤ 0.1 화소이다. 같은 raw를 z = 0 접평면 격자에 결상하면 피크가 지거리 방향으로 ≥ 4 m 옮겨진다(예측 약 5.0 m, 곡률이 실제로 들어갔다는 대조).
    Given earth_curvature = "yes", 기준점이 frame에서 60 km인 표적,
    When  config를 검증하면,
    Then  차례로 ConfigError("type_mismatch"), ConfigError("out_of_range")가 발생한다.
- Tests:
    Unit:        tests/unit/test_earth_curvature.py
    Integration: tests/integration/test_earth_curvature_integration.py
    E2E:         N/A — 통합 시험이 장면 → 합성 → 결상 → 평가를 실행함
- Evidence:
    evidence_pack/p2_platform/curvature/

### REQ-055 — 난류·자세 궤적의 장면 → 영상 사슬
- ID: REQ-055
- Title: 난류와 자세 섭동이 있는 비행에서 참 궤적으로 결상한 점 표적이 이론 PSF로 초점이 맞고, 세기가 지향 예측을 따른다
- Context: P2-1의 궤적·자세·지향이 합성·결상 사슬 전체에서 함께 맞아야 합니다. 이 결과(참 궤적 결상)는 P2-5의 항법 오차·MoCo 시험의 기준이 됩니다.
- Inputs:
    TURB0, TURB0A, 비교용 LEVEL0-5(TURB0에서 turbulence만 뺀 것, 같은 점 표적 5개)의 장면, run.backend cpu
- Outputs:
    raw, slc, metadata.platform(난류 실현 통계, 자세), 평가 기록 evidence_pack/p2_platform/turbulent_focus/
- Constraints:
    결상은 참 궤적과 참 자세를 씁니다(P2-1 제약 "결상"). IRW·PSLR 이론값은 REQ-012 규약과 처리 창에서 구합니다.
- Acceptance Criteria:
    Given TURB0,
    When  CPU에서 장면 → raw → SLC를 실행하면,
    Then  다섯 점 표적의 피크가 참 위치에서 ≤ 0.1 화소이고, 거리·방위 IRW가 이론값 ±2 %, 거리 PSLR이 이론값 ±0.3 dB, 방위 PSLR이 LEVEL0-5의 같은 표적 값 ±0.3 dB이며(Q-60), 피크 세기가 LEVEL0-5 대비 예측 비((Σ_k w_k G_k / R_k²)²의 비) ±0.3 dB이다. 같은 raw를 공칭 궤적(난류 없는 비행 계획)으로 결상하면 피크 세기가 3 dB 넘게 떨어진다(난류가 실제로 들어갔다는 대조).
    Given TURB0A,
    When  같은 사슬을 실행하면,
    Then  다섯 피크가 참 위치에서 ≤ 0.1 화소이고, 피크 세기가 TURB0 대비 예측 비((Σ_k w_k G_k / R_k²)²의 비, G_k 단방향 전력 이득) ±0.3 dB이다.
- Tests:
    Unit:        N/A — 전 사슬에서만 의미가 있음(생성·지향 단위 시험은 REQ-051 ~ REQ-053)
    Integration: N/A — E2E가 전 사슬을 실행함
    E2E:         tests/e2e/test_turbulent_flight_e2e.py
- Evidence:
    evidence_pack/p2_platform/turbulent_focus/

---

## Functional Requirements — P2-2 대기 지연·감쇠와 stop-and-go 예산 (2026-12-20)

> 입력: `rd/problem_statement.md` P2-2 절, `rd/clarification_log.md` Q-61 ~ Q-65, `rd/assumptions_and_constraints_p2.md` P2-2 절(P2-A11 ~ P2-A21).
> 공통 조건: 따로 적지 않으면 X 대역(f_c 9.65 GHz), GEOM0(고도 5 km, look 45°, 100 m/s, 직선 수평 비행), right, PRF 300 Hz, 잡음 off입니다. frame은 lat0 37.5°, lon0 127.0°, h0 0 m입니다. 평가는 IF-08의 독립 기준식(같은 높이 정의로 경로를 따른 수치 적분, 측위 이동 예측, σ⁰ 편향 예측)이고, 예측은 사슬 모듈을 import하지 않습니다.
> 기호와 키: ΔL, A, γ, 높이 h, 다리별 편파의 정의는 `rd/assumptions_and_constraints_p2.md` P2-2 Constraints에 있습니다. 새 키(이름은 IF 설계에서 확정)는 다음과 같습니다.
> - scene.atmosphere: 하위 블록 refractivity {N_s, H_m}, gases {rho0_gm3}, rain {rate_mm_h, height_m}. 하위 블록을 생략하면 그 항은 없습니다(0). 하위 블록을 주고 그 안의 키를 생략하면 기본값입니다(N_s 315, H_m 7350, rho0_gm3는 기준 대기 값). rain의 두 키는 필수입니다.
> - processing.atmosphere_compensation(bool, 기본 true, scene.atmosphere가 있을 때만)
> 모델 식과 계수는 ITU-R 원문과 대조해 확정합니다(Q-65, P2-A18). 아래 예상 크기는 대조 전 값입니다.
> 기준 장면:
> - **ATM0** = GEOM0 + scene.atmosphere {refractivity {}, gases {}}(굴절률·기체 기본값, 강우 없음), earth_curvature 없음(높이 h = h0 + z)입니다. 점 표적(σ 1 m²) 셋을 근거리·중앙·원거리(지거리 −400, 0, +400 m)에 두고, 평탄 지면 z = 0입니다. 보상 true와 false로 두 번 결상합니다. 예상 한 다리 초과 경사거리는 근거리 1.553, 중앙 1.616, 원거리 1.682 m이고, 지거리 이동은 세 표적 모두 약 2.29 m(GEOM0 지거리 화소 약 0.18 m로 약 13 화소)입니다. 지거리 이동 ΔL/sin θ_i는 θ_i = 45° 근처에서 거의 일정하므로 영상이 거리 방향으로 거의 늘지 않습니다.
> - **ATM0F** = ATM0의 원거리판입니다. 고도 12 km, look 75°(설정 상한), scene.earth_curvature true(높이 h = 측지 높이), 표적은 빔 중심 지점 하나입니다. 수평 약 44.8 km, 경사거리 약 46.4 km이고, 예상 한 다리 초과 경사거리는 약 7.2 m, 미보상 지거리 이동은 약 7.4 m(약 57 화소, 약 29 해상도 셀)입니다. 미보상 측정은 칩 중심을 IF-08 예측 위치에 두고, BP 격자가 참 위치와 예측 위치를 모두 ±16 해상도 셀 여유로 덮습니다.
> - **ATM1** = GEOM0 + scene.atmosphere {gases {}, rain {rate_mm_h 10, height_m 3000}}(굴절률 없음, 그래서 영상 이동 없음)입니다. 원점 점 표적의 scattering_matrix는 config 형식 [[[1, 0], [0.5, 0]], [[0.5, 0], [1, 0]]](HH 1, HV·VH 0.5, VV 1)입니다. 편파 HH, HV, VH, VV를 각각 실행합니다. 예상 왕복 강우 감쇠(P.838 결합 식, 경로 앙각 45°)는 HH 약 1.6 dB, VV 약 1.5 dB, HV·VH 약 1.5 dB이고, 기체가 약 0.1 dB를 더합니다.
> - **ATM1S** = ATM1의 대기로, 점 표적 대신 원점 중심 400 m × 400 m 균일 거친 면(sigma0_db −10 dB, density 10)만 둔 장면입니다. 편파 HH와 VV를 실행합니다(sigma0_db 면의 HV·VH는 0, P1-A16).
> - **TURN0** = P2-1 LEVEL0에 구간 [level 10 s, turn 10 s(경사 30°, 오른쪽, 롤 속도 10°/s), level 10 s]를 쓰고 attitude.antenna stabilized인 비행입니다. 처리 개구 중심을 선회 구간 가운데(t = 15 s)에 둡니다. 판정 점 다섯은 t = 15 s의 빔 중심 지면점을 중심으로 한 200 m × 200 m 격자의 네 모서리와 중심입니다.

### REQ-057 — 대류권 초과 지연을 raw에 넣는다
- ID: REQ-057
- Title: 대기 블록에 굴절률이 있으면 raw의 펄스·산란체 지연에 굴절률의 직선 경로 닫힌 식 적분(송신·수신 다리)을 더하고, 그 값이 같은 높이 정의의 독립 수치 적분과 맞는다
- Context: 지금 지연은 진공 기하 지연입니다. 대류권 굴절률은 고도 5 km·look 45°에서 경사거리를 약 1.6 m, 고도 12 km·look 75°(수평 약 45 km)에서 약 7.2 m 늘립니다. 닫힌 식(양 끝 높이 사이 선형)은 earth_curvature가 없으면 같은 높이 정의에서 정확하고, earth_curvature가 있으면 타원체 위 직선의 처짐 때문에 ATM0F에서 약 24 mm(0.34 %) 짧습니다. 그래서 곡률 장면은 닫힌 식에 처짐의 1차 보정을 더합니다(Q-67, 2026-12-21). 보정 뒤 남는 차(시험 표본에서 상대 3·10⁻⁵ 이하, H = 1000 m에서 7·10⁻⁴)는 REQ-060 예산에 기록합니다.
- Inputs:
    scene.atmosphere.refractivity {N_s N-unit [0, 500], H_m m [1000, 20000]}, 펄스별 송신·수신 위치(PlatformState), 산란체 위치(E), frame, scene.earth_curvature
- Outputs:
    raw 지연 τ = τ_vac + (ΔL_tx + ΔL_rx)/c, metadata.atmosphere(모델·매개변수, 기준점의 한 다리 초과 경사거리 m: 격자 중심점과 격자 중심의 처리 개구 중심 펄스 사이)
- Constraints:
    정의는 P2-2 제약 "높이"와 "초과 지연"입니다. 펄스 내 τ̇는 진공 값입니다. 대기 블록이 없으면 지연은 지금 그대로입니다(REQ-061).
- Acceptance Criteria:
    Given 산란체·안테나 쌍 10⁴ 표본(수평 거리 ≤ 50 km, 산란체 z −100 ~ 3000 m, 안테나 z 500 ~ 15,000 m)과 (N_s, H_m) ∈ {(315, 7350), (400, 6000)}, earth_curvature 없음,
    When  사슬의 한 다리 초과 광경로 ΔL을 구하면,
    Then  같은 높이 정의(h = h0 + z)로 직선을 따른 IF-08 독립 수치 적분 대비 오차가 max(0.1 mm, 10⁻⁵·ΔL) 이하이다.
    Given 같은 표본, earth_curvature true(산란체·안테나를 측지 높이로 둠),
    When  ΔL을 구하면,
    Then  타원체 위 실제 직선을 따른 IF-08 독립 수치 적분(측지 높이는 IF-08 측지 변환) 대비 오차가 max(1 mm, 5·10⁻³·ΔL) 이하이다.
    Given ATM0,
    When  raw를 합성하면,
    Then  원점 표적 응답의 펄스별 위상 이력이 진공 raw 대비 −2π f_c (ΔL_tx + ΔL_rx)/c(IF-08 수치 적분 예측)와 0.05 rad(두 다리 합 약 0.25 mm) 안에서 같고, metadata.atmosphere의 기준점 초과 경사거리가 IF-08 예측과 0.1 mm 안이다.
    Given N_s = −1, H_m = 0, scene.atmosphere 없이 준 processing.atmosphere_compensation,
    When  config를 검증하면,
    Then  차례로 ConfigError("out_of_range"), ConfigError("out_of_range"), ConfigError("conflicting_fields")가 발생한다.
- Tests:
    Unit:        tests/unit/test_atmosphere_path.py
    Integration: tests/integration/test_atmosphere_imaging_integration.py
    E2E:         N/A — 통합 시험이 장면 → 합성 → 결상 → 평가를 실행함
- Evidence:
    evidence_pack/p2_atmosphere/delay/

### REQ-058 — 기체·강우 감쇠를 경로를 따라 넣는다
- ID: REQ-058
- Title: 대기 블록의 기체(ITU-R P.676)와 강우(ITU-R P.838) 감쇠를 다리마다 경로 적분해 raw 진폭에 곱하고, 편파 채널마다 송신·수신 다리의 편파 감쇠를 쓴다
- Context: 지금 대기 감쇠는 레이더 방정식의 상수 손실 L뿐입니다(A4). X 대역 기체 감쇠는 GEOM0에서 왕복 약 0.1 dB, 강우 10 mm/h(강우 높이 3 km)는 왕복 약 1.5 ~ 1.6 dB이고 수평·수직 편파가 다릅니다(P.838 결합 식, 경로 앙각 45°).
- Inputs:
    scene.atmosphere.gases {rho0_gm3}(P.835-7 Annex 1 ITU-R 기준 대기, 기본 7.5 g/m³), scene.atmosphere.rain {rate_mm_h (0, 150], height_m (0, 8000]}, f_c, radar.polarization, 펄스·산란체 기하
- Outputs:
    raw 진폭 × 10^{−(A_tx + A_rx)/20}, metadata.atmosphere(기준점의 다리별 감쇠 dB, 편파별)
- Constraints:
    정의는 P2-2 제약 "감쇠"입니다. 열잡음에는 곱하지 않습니다. 강우의 지연·산란·탈편파는 넣지 않습니다(P2-A14). 대기 블록이 있으면 radar.loss_db에는 대기 손실을 넣지 않는다고 봅니다(P2-2 제약 "손실 항").
- Acceptance Criteria:
    Given 기준 대기의 높이 0, 2, 5, 10 km와 f_c 1.25, 5.4, 9.65 GHz,
    When  사슬의 기체 비감쇠 γ_gas를 구하면,
    Then  IF-08의 독립 구현(P.676 Annex 1 선 목록을 사슬과 따로 옮긴 코드) 대비 1 % 안이고, 그 독립 구현이 ITU-R 제3연구반 검증 예제(`CG-3M3J-13-ValEx-Rev8.3.1.xlsx`) 시트 P.676-13 SpAtt의 산소·수증기 비감쇠(건조 기압 1013.25 hPa, 수증기압 9.973 hPa, 288.15 K, 1 ~ 350 GHz 1 GHz 간격 350행; 기준값은 `evidence_pack/p2_atmosphere/source_check/source_check.json`)와 상대 10⁻⁶ 안이다.
    Given f_c 9.65 GHz, 강우율 1, 10, 50 mm/h, 경로 앙각 0°, 45°, 90°, 편파 H·V,
    When  사슬의 강우 비감쇠를 구하면,
    Then  P.838-3 식 (2)·(3)(Tables 1 ~ 4 상수)과 결합 식 (4)·(5)로 IF-08이 독립 계산한 값과 10⁻⁶ dB/km 안이고, 그 독립 계산이 같은 검증 예제 시트 P.838-3 Sp.Att(14.25·29 GHz, τ 0°·90°, 16행)의 k, α, γ_R과 상대 10⁻⁶ 안이다.
    Given 쌍 10⁴ 표본(REQ-057과 같은 범위, 두 높이 정의)과 ATM1의 대기,
    When  사슬의 한 다리 감쇠 A를 구하면,
    Then  같은 높이 정의의 IF-08 독립 수치 적분 대비 0.001 dB 안이다.
    Given ATM1의 원점 점 표적, 편파 HH, HV, VH, VV,
    When  대기 있는 raw와 대기 없는 raw를 보상 false로 같이 결상하면,
    Then  채널마다 피크 세기의 비가 −(A_tx + A_rx)(IF-08 예측, HV·VH는 A_H + A_V)와 0.05 dB 안이다.
    Given 강우율 0, 강우율 −1, 강우 높이 9000 m, height_m 없는 rain 블록,
    When  config를 검증하면,
    Then  차례로 ConfigError("out_of_range") 셋과 ConfigError("missing_required")가 발생한다.
- Tests:
    Unit:        tests/unit/test_atmosphere_attenuation.py
    Integration: tests/integration/test_atmosphere_imaging_integration.py
    E2E:         tests/e2e/test_atmosphere_polarimetric_e2e.py
- Evidence:
    evidence_pack/p2_atmosphere/attenuation/
    evidence_pack/p2_atmosphere/source_check/

### REQ-059 — 결상·보정의 대기 보상 선택과 측위·σ⁰
- ID: REQ-059
- Title: 보상 키가 참이면 BP와 보정이 같은 대기 모델로 지연과 감쇠를 되돌려 측위 ≤ 0.1 화소와 σ⁰ ±0.05 dB를 지키고, 거짓이면 영상 이동과 σ⁰ 편향이 IF-08 예측과 맞는다
- Context: Q-61. 보상하지 않은 영상은 대기 효과를 측위 오차와 방사 편향으로 보여 주는 용도이고, 보상한 영상은 대기가 있는 장면의 정상 산출물입니다.
- Inputs:
    processing.atmosphere_compensation bool(기본 true), ATM0·ATM0F·ATM1S raw
- Outputs:
    SLC, σ⁰, metadata.atmosphere.compensation, metadata.model_assumptions의 P2-2 문장(P2-A11 ~ P2-A17, P2-A20), 평가 기록 metrics.atmosphere{표적별 측정·예측 이동(거리·방위 화소), σ⁰ 편향 측정·예측 dB}
- Constraints:
    보상은 raw 합성과 같은 모델·같은 매개변수입니다(P2-A17). 보상하면 BP 지연이 τ_vac + (ΔL_tx + ΔL_rx)/c이고, IF-06이 화소마다 왕복 감쇠를 되돌립니다. 미보상 이동 예측은 IF-08이 처리 개구 중심 펄스에서 "진공 거리 = 참 거리 + (ΔL_tx + ΔL_rx)/2"와 "진공 거리 변화율 = 참 거리 변화율 + d/dt((ΔL_tx + ΔL_rx)/2)"를 격자 면 위에서 풀어 구합니다. 미보상 측정의 칩 중심은 그 예측 위치입니다.
- Acceptance Criteria:
    Given ATM0와 ATM0F, 보상 true,
    When  결상하면,
    Then  표적 피크가 참 위치에서 ≤ 0.1 화소이다.
    Given ATM0와 ATM0F, 보상 false,
    When  결상하면,
    Then  표적마다 피크 이동(거리·방위)이 IF-08 예측과 0.1 화소 안이고, ATM0 중앙 표적의 거리 이동이 ≥ 5 화소이다(대기가 실제로 들어갔다는 대조).
    Given ATM1S, 편파 HH와 VV, 보상 true,
    When  결상·보정하면,
    Then  면 안 평균 σ⁰(IF-08 면 마스크: 경계에서 3 해상도 단위 안쪽)가 대기 없는 같은 장면 대비 ±0.05 dB이다.
    Given 같은 장면, 보상 false,
    When  결상·보정하면,
    Then  면 안 평균 σ⁰ 편향이 IF-08 예측(화소별 −(A_tx + A_rx)의 면 평균)과 ±0.05 dB 안이다.
    Given ATM0, 보상 true와 false,
    When  산출물을 쓰면,
    Then  metadata.atmosphere가 모델·매개변수·보상 여부·기준점 초과 경사거리·다리별 감쇠를 담고, metadata.model_assumptions에 P2-2 문장이 있으며, 대기 블록 없는 실행의 metadata에는 atmosphere가 없다.
- Tests:
    Unit:        N/A — 보상 동작은 결상·보정을 거쳐야 판정됨(BP·보정의 단위 시험은 UF 설계에서 둠)
    Integration: tests/integration/test_atmosphere_imaging_integration.py
    E2E:         tests/e2e/test_atmosphere_polarimetric_e2e.py
- Evidence:
    evidence_pack/p2_atmosphere/imaging/

### REQ-060 — stop-and-go와 직선 경로 근사의 예산
- ID: REQ-060
- Title: 등속 왕복 근사(P2-A10)의 오차를 P2-1 비행의 가속도로, 직선 경로와 닫힌 식 근사(P2-A12)의 오차를 기준 광선 추적과 타원체 직선 적분으로 정량해 기록하고 한계 안에 둔다
- Context: Q-64. stop-and-go는 P0의 exact 지연(등속 왕복, 펄스 내 이동)과 REQ-022 예산으로 다뤄집니다. P2-1의 선회·난류는 가속도가 있어 등속 왕복이 근사가 됩니다. 최대 경사 45° 선회(가속도 9.81 m/s²), 경사거리 50 km에서 수신 다리 위치 차는 약 5.5·10⁻⁷ m, X 대역 위상 약 1.1·10⁻⁴ rad로 추정합니다(P2-A16). 광선 휨은 Fermat 원리상 광경로에 2차 크기로만 들어갑니다(P2-A12).
- Inputs:
    TURB0A, TURN0, 각 장면의 판정 점 다섯(TURB0A는 격자 네 모서리·중심), ATM0·ATM0F 기하와 고도 500 ~ 15,000 m·경사거리 ≤ 50 km의 격자
- Outputs:
    reports/geometry/approximation_budget.json에 더하는 행: {장면, 판정 점, 등속 왕복 대 생성 궤적 왕복의 펄스별 위상 차 최대 rad·선형 맞춤 뒤 잔류 위상 rad·이동 화소, 직선 대 휨 광선의 광경로 차 m·이동 화소, 닫힌 식 대 타원체 직선 적분의 차 m}
- Constraints:
    동작은 바꾸지 않습니다. 생성 궤적 왕복의 수신 위치는 생성 표본의 3차 Hermite 보간입니다(IF-08 독립 계산). 기준 광선 추적은 구면 성층 매질의 Snell 불변량(n r sin z = 상수)입니다. 거리 이동의 화소 수는 지거리로 투영한 뒤(경사거리 이동 / sin θ_i) 지거리 격자 간격으로 나눕니다. 경사거리 화소는 지거리 격자 간격 × sin θ_i입니다. 지금 UF-05-09 예산이 경사거리 이동을 지면 격자 간격으로 바로 나누는 것은 이 규칙으로 고칩니다.
- Acceptance Criteria:
    Given TURB0A와 TURN0의 판정 점,
    When  예산을 계산하면,
    Then  잔류 위상이 π/8 rad 이하이고 이동이 0.1 화소 이하이며, 값이 approximation_budget.json에 기록된다.
    Given TURN0의 판정 점,
    When  펄스별 위상 차 최대를 계산하면,
    Then  IF-08 해석 추정(2π/λ · |û · ½ a τ²|, a = 선회 구심 가속도, û = 시선 단위 벡터, τ = 왕복 시간)과 ±20 % 안이다(예산 계산이 실제로 가속도를 본다는 대조).
    Given ATM0·ATM0F와 고도·경사거리 격자,
    When  직선 경로와 기준 광선 추적의 광경로를 비교하고, 닫힌 식과 타원체 직선 적분을 비교하면,
    Then  광선 휨 차가 경사거리 화소의 0.1 이하이고, 두 차가 approximation_budget.json에 기록된다.
- Tests:
    Unit:        tests/unit/test_stop_and_go_budget.py
    Integration: tests/integration/test_atmosphere_imaging_integration.py
    E2E:         N/A — 예산은 기하 계산이라 장면 사슬이 필요 없음
- Evidence:
    reports/geometry/approximation_budget.json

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

---

### REQ-036 — P1-1 도심 기준 장면의 성능 기록과 CPU/GPU 등가 (Performance)
- ID: REQ-036
- Title: 도심 기준 장면의 단계별 시간·메모리·광선 수를 CPU와 GPU에서 측정해 기록하고, 두 백엔드 결과의 등가를 확인한다
- Context: 레이트레이싱 비용은 장면 규모와 차수에 따라 크게 바뀝니다. 사용자는 시간 상한 대신 기록을 요구했고(Q-34), 메모리는 기준 하드웨어 8 GB(REQ-024)를 넘으면 안 됩니다. 자체 구현 엔진(Q-32)은 CPU와 GPU가 같은 판정을 내야 합니다(REQ-023).
- Inputs:
    도심 기준 장면 URBAN0: 상자 건물 9동, 밑면 20 m × 20 m, 중심 (x, y) = (40i, 40j)(i, j ∈ {−1, 0, 1}), 높이 10 m + 10 m·((i + j + 2) mod 3). 앞벽은 rough concrete SPM(s = 1 mm, l = 10 mm, gaussian, density 10), 옆벽·뒷벽은 rough sigma0_db −15 dB, 중심 건물 지붕은 smooth metal, 나머지 지붕은 rough sigma0_db −20 dB. GROUND0 200 m × 200 m(건물보다 앞에 둠). X 대역 GEOM0, aperture_fraction 1.0, raytracing {max_order 3, 그 밖은 기본값}, HH
    run.backend ∈ {cpu, gpu}
- Outputs:
    reports/performance/p1_raytracing_urban0.json: {backend, 측정 환경(CPU 모델·코어 수, GPU 모델, 라이브러리 버전), BVH 구축 s, 차수별 광선 수, 등가 산란체 수, 단계별 시간 s(장면·가시성·경로·합성·결상), 최대 호스트 메모리 B, 최대 GPU 메모리 B, block 대 pulse 차 에너지 dB}
- Constraints:
    시간 상한은 두지 않습니다(Q-34). 가시성·경로 계산은 광선 묶음을 나눠 processing.memory_budget_gb 안에서 처리하므로, 메모리로 config를 거부하지 않습니다(메시 크기 상한은 REQ-031 경계 조건). 최대 호스트 메모리는 8 GB 이하여야 합니다.
- Acceptance Criteria:
    Given URBAN0와 run.backend = cpu, gpu(gpu_fallback = forbid),
    When  각각 실행하면,
    Then  두 실행 모두 허용 목록 {WORKERS_CAPPED, MESH_FACE_GRAZING} 밖의 경고 없이 끝나고, p1_raytracing_urban0.json에 위 항목이 모두 기록되며, 최대 호스트 메모리가 8 GB 이하이다.
    Given URBAN0의 CPU·GPU 실행과 GPU 반복 실행,
    When  SLC와 장면 중간 결과를 비교하면,
    Then  slc 상대오차 ‖SLC_gpu − SLC_cpu‖ / ‖SLC_cpu‖ ≤ 1e-4이고(REQ-023과 같은 지표), GPU 두 실행의 SLC sha256이 같으며, 두 백엔드의 가시성이 다른 (산란체, 블록) 쌍의 비율과 등가 산란체 수의 상대 차가 각각 1e-4 이하이다(경계 근처 부동소수 판정 차이 허용).
    Given URBAN0 실행 결과와, raytracing.max_order만 1로 바꾼 URBAN0의 GPU 실행 결과(Q-37),
    When  shadow·double_bounce 지표를 평가하면,
    Then  URBAN0 실행에서 9동 모두 측정되거나 사유가 있는 skipped로 기록되고, max_order 1 실행에서 뒤가 비어 있는 뒷줄(j = −1) 3동은 그림자 먼 끝이 예측 y_b − h·tan θ_i 대비 ±1 지거리 셀로 측정되며, URBAN0 실행에서 앞이 비어 있는 앞줄(j = 1) 3동은 이중 반사 선이 앞벽 밑선 예측 대비 ±0.5 지거리 셀로 측정된다(가운데 줄은 다른 건물의 그림자와 겹칠 수 있어 판정하지 않음).
- Tests:
    Unit:        N/A — 성능·등가는 장면 전체에서만 의미가 있음
    Integration: N/A — E2E가 장면 → raw → SLC → 평가 전 사슬을 실행함
    E2E:         tests/e2e/test_urban_scene_e2e.py
- Evidence:
    reports/performance/
    evidence_pack/p1_raytracing/urban0/

---

### REQ-042 — P1-4 수락 영역의 성능 기록과 CPU/GPU 등가 (Performance)
- ID: REQ-042
- Title: GEOREG0 장면의 단계별 시간·메모리를 CPU와 GPU에서 측정해 기록하고, 두 백엔드 결과의 등가를 확인한다
- Context: 실제 지역 장면은 지금까지 가장 큰 메시 장면입니다. 사용자는 시간 상한 대신 기록을 요구했고(Q-34와 같은 방침), 메모리는 기준 하드웨어 8 GB(REQ-024)를 넘으면 안 됩니다.
- Inputs:
    REQ-041의 GEOREG0 config(max_order 1, Q-46), run.backend ∈ {cpu, gpu}
- Outputs:
    reports/performance/p1_geo_georeg0.json: {backend, 측정 환경, 자료 읽기·지형·건물·정답 지도 시간 s, 부산란체 수, 삼각형 수, 등가 산란체 수, 단계별 시간 s(장면·가시성·경로·합성·결상), 최대 호스트 메모리 B, 최대 GPU 메모리 B}
- Constraints:
    시간 상한은 두지 않습니다. 정답 지도는 CPU에서 계산합니다(백엔드와 무관하게 같은 값).
- Acceptance Criteria:
    Given GEOREG0와 run.backend = cpu, gpu(gpu_fallback = forbid),
    When  각각 실행하면,
    Then  두 실행 모두 허용 목록 {WORKERS_CAPPED, MESH_FACE_GRAZING} 밖의 경고 없이 끝나고, p1_geo_georeg0.json에 위 항목이 모두 기록되며, 최대 호스트 메모리가 8 GB 이하이다.
    Given 두 백엔드 실행과 GPU 반복 실행,
    When  비교하면,
    Then  slc 상대오차 ‖SLC_gpu − SLC_cpu‖ / ‖SLC_cpu‖ ≤ 1e-4이고, GPU 두 실행의 SLC sha256이 같으며, 정답 지도 다섯이 두 백엔드에서 비트 동일하다.
- Tests:
    Unit:        N/A — 성능·등가는 장면 전체에서만 의미가 있음
    Integration: N/A — E2E가 전 사슬을 실행함
    E2E:         tests/e2e/test_geo_scene_e2e.py
- Evidence:
    reports/performance/
    evidence_pack/p1_scene/georeg0/

### REQ-049 — P1-5 회귀 불변, CPU/GPU 등가와 성능 기록 (Regression, Performance)
- ID: REQ-049
- Title: P1-5 키를 쓰지 않은 config는 P1-4 결과와 비트 동일하고, 체적·수면 장면은 CPU/GPU가 등가이며, 토지 피복 GEOREG0의 시간·메모리를 기록한다
- Context: 새 모델이 기존 장면을 바꾸면 안 되고(REQ-031·REQ-039와 같은 방침), GPU 경로도 같은 결과를 내야 합니다(REQ-023). 사용자는 시간 상한 대신 기록을 요구해 왔습니다(Q-34).
- Inputs:
    회귀: P0 기준 5종, P1-2 수락 장면 6종, P1-1 수락 장면 5종, P1-4 GEOREG0(max_order 1) config. 해시(GEOREG0는 정답 지도 다섯 포함)는 P1-5 코드 변경 전에 기록
    등가: FOREST0(VV), WATER0(U10 10 m/s, VV), REQ-048 config, run.backend ∈ {cpu, gpu}(gpu_fallback = forbid)
- Outputs:
    회귀 기록 evidence_pack/p1_volume/regression/, reports/performance/p1_volume_georeg0.json: {backend, 측정 환경, 단계별 시간 s(자료 읽기·배정·장면·가시성·합성·결상·정답 지도), 체적·수면 부산란체 수, 최대 호스트 메모리 B, 최대 GPU 메모리 B}
- Constraints:
    시간 상한은 두지 않습니다. 메모리는 기준 하드웨어 8 GB(REQ-024) 안입니다.
- Acceptance Criteria:
    Given 회귀 config 전부,
    When  P1-5 코드로 실행하면,
    Then  raw(있으면)·SLC·σ⁰ sha256과 GEOREG0 정답 지도 다섯의 sha256이 변경 전 기록과 모두 같다.
    Given 등가 config 각각,
    When  CPU와 GPU로 실행하고 GPU를 한 번 더 실행하면,
    Then  ‖SLC_gpu − SLC_cpu‖ / ‖SLC_cpu‖ ≤ 1e-4이고, GPU 두 실행의 SLC sha256이 같으며, geo 표적이 있는 config(REQ-048)는 정답 지도가 두 백엔드에서 비트 동일하다.
    Given REQ-048 config, run.backend ∈ {cpu, gpu},
    When  실행하면,
    Then  p1_volume_georeg0.json에 위 항목이 모두 기록되고 최대 호스트 메모리가 8 GB 이하이다.
- Tests:
    Unit:        N/A — 회귀·등가·성능은 장면 실행에서만 의미가 있음
    Integration: tests/integration/test_p15_regression_integration.py
    E2E:         tests/e2e/test_geo_landcover_e2e.py
- Evidence:
    evidence_pack/p1_volume/regression/
    reports/performance/

### REQ-056 — P2-1 회귀 불변, CPU/GPU 등가와 시간 기록 (Regression, Performance)
- ID: REQ-056
- Title: P2-1 키를 쓰지 않은 config는 P1-5 결과와 비트 동일하고, 자세·난류·곡률 장면은 CPU/GPU가 등가이며, 생성·합성 시간을 기록한다
- Context: 새 궤적·지향 경로가 기존 장면을 바꾸면 안 되고(REQ-049와 같은 방침), GPU 경로도 같은 결과를 내야 합니다(REQ-023). 시간 상한 대신 기록을 둡니다(Q-34).
- Inputs:
    회귀: P1-5 회귀 기준 16종, GEOREG0(max_order 1), FOREST0(VV), WATER0(U10 10 m/s, VV), REQ-013 외부 곡선 궤적 장면, REQ-015 부개구 장면. 해시는 P2-1 코드 변경 전에 기록
    등가: ATT0, CRAB0, TURB0A, CURV0, run.backend ∈ {cpu, gpu}(gpu_fallback = forbid)
- Outputs:
    회귀 기록 evidence_pack/p2_platform/regression/, reports/performance/p2_platform.json: {장면, backend, 측정 환경, 단계별 시간 s(궤적 생성·자세 보간·장면·합성·결상), 최대 호스트 메모리 B, 최대 GPU 메모리 B}
- Constraints:
    시간 상한은 두지 않습니다. 메모리는 기준 하드웨어 8 GB(REQ-024) 안입니다.
- Acceptance Criteria:
    Given 회귀 config 전부,
    When  P2-1 코드로 실행하면,
    Then  raw(있으면)·SLC·σ⁰ sha256과 GEOREG0 정답 지도 다섯의 sha256이 변경 전 기록과 모두 같다.
    Given 등가 config 각각,
    When  CPU와 GPU로 실행하고 GPU를 한 번 더 실행하면,
    Then  ‖SLC_gpu − SLC_cpu‖ / ‖SLC_cpu‖ ≤ 1e-4이고, GPU 두 실행의 SLC sha256이 같으며, 궤적·자세(PlatformState)가 두 백엔드에서 비트 동일하다.
    Given 등가 config 각각,
    When  실행하면,
    Then  p2_platform.json에 위 항목이 모두 기록되고 최대 호스트 메모리가 8 GB 이하이다.
- Tests:
    Unit:        N/A — 회귀·등가·성능은 장면 실행에서만 의미가 있음
    Integration: tests/integration/test_p21_regression_integration.py
    E2E:         N/A — 통합 시험이 장면 실행을 포함함
- Evidence:
    evidence_pack/p2_platform/regression/
    reports/performance/

### REQ-061 — P2-2 회귀 불변, CPU/GPU 등가와 시간 기록 (Regression, Performance)
- ID: REQ-061
- Title: P2-2 키를 쓰지 않은 config는 P2-1 결과와 비트 동일하고, 대기 장면은 CPU/GPU가 등가이며, 대기 계산 시간을 기록한다
- Context: 새 전파 경로가 기존 장면을 바꾸면 안 되고(REQ-056과 같은 방침), GPU 경로도 같은 결과를 내야 합니다(REQ-023). 시간 상한 대신 기록을 둡니다(Q-34).
- Inputs:
    회귀: REQ-056 회귀 장면 전부와 P2-1 기준 장면 ATT0, CRAB0, TURB0A, CURV0. 해시는 P2-2 코드 변경 전에 기록
    등가: ATM0(보상 true·false), ATM1(HH, HV), ATM1S(VV, 보상 true), run.backend ∈ {cpu, gpu}(gpu_fallback = forbid)
- Outputs:
    회귀 기록 evidence_pack/p2_atmosphere/regression/, reports/performance/p2_atmosphere.json: {장면, backend, 측정 환경, 단계별 시간 s(대기 경로 계산·합성·결상·보정), 최대 호스트 메모리 B, 최대 GPU 메모리 B}
- Constraints:
    시간 상한은 두지 않습니다. 메모리는 기준 하드웨어 8 GB(REQ-024) 안입니다.
- Acceptance Criteria:
    Given 회귀 config 전부,
    When  P2-2 코드로 실행하면,
    Then  산출물에 있는 raw·SLC·σ⁰ 각각의 sha256과 GEOREG0 정답 지도 다섯의 sha256이 변경 전 기록과 모두 같다.
    Given 등가 config 각각,
    When  CPU와 GPU로 실행하고 GPU를 한 번 더 실행하면,
    Then  ‖SLC_gpu − SLC_cpu‖ / ‖SLC_cpu‖ ≤ 1e-4이고, ATM1S의 면 안 평균 σ⁰가 두 백엔드에서 0.01 dB 안이며, GPU 두 실행의 raw·SLC sha256이 같다.
    Given 등가 config 각각,
    When  실행하면,
    Then  p2_atmosphere.json에 위 항목이 모두 기록되고 최대 호스트 메모리가 8 GB 이하이다.
- Tests:
    Unit:        N/A — 회귀·등가·성능은 장면 실행에서만 의미가 있음
    Integration: tests/integration/test_p22_regression_integration.py
    E2E:         N/A — 통합 시험이 장면 실행을 포함함
- Evidence:
    evidence_pack/p2_atmosphere/regression/
    reports/performance/
