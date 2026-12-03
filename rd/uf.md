# UF Blocks — RADAR 고충실도 모의 모델 1단계 (항공기 SAR)

> 입력: `rd/if_decomposition.md` (IF 9개, UF 72개), `rd/if_list.md` (공통 규약·공통 데이터형), `rd/requirements.md`
> 공통 규약은 다시 적지 않습니다: SI 단위, ENU 좌표계, 기하·위상·누적은 float64/complex128, 실패는 `RadarSimError` 하위 예외, 진행 가능한 이상은 `RunLog.warn`, 난수는 IF-09의 호스트 Generator만 사용.
> 상수: c = 299 792 458 m/s, k = 1.380 649e-23 J/K, T0 = 290 K, WGS84 a = 6 378 137 m, f = 1/298.257 223 563.
> 표기: "해상도 단위"는 거리 c/(2B), 방위 λ/(2·Ψ) (Ψ = 처리 개구 각)입니다. IRW는 해상도 단위 × 윈도우별 3 dB 폭 계수입니다.
> I/O 목록 형식: 여러 입력을 받는 UF가 많으므로 입력·출력을 목록으로 적습니다. 형제 UF 사이의 연결은 순차 사슬이 아니라 DAG이므로, 연결 검사는 `rd/uf_if_coverage_review.md` §2에서 간선 단위로 합니다.

## IF-01 — 시나리오 config 검증과 파생량 산출

- UF-ID: UF-01-01
- Parent IF: IF-01
- Goal: config 원본(dict 또는 YAML/JSON 파일)을 파싱해 독립 사본 dict로 만든다
- I/O Contract:
    Input:
      - config: dict | pathlib.Path, 경로면 확장자 ∈ {.yaml, .yml, .json}, UTF-8
    Output:
      - raw_config: dict[str, Any], 중첩 dict, 원본과 메모리 공유 없음(깊은 복사)
- Algorithm Summary:
    경로면 확장자로 파서를 고릅니다(YAML은 safe_load, JSON은 json.load). dict면 copy.deepcopy합니다.
    최상위가 dict가 아니면 거부합니다. 중복 키를 허용하지 않는 로더를 씁니다.
- Edge Cases:
    - 파일 없음·읽기 권한 없음: ConfigError(key=None, violated_rule="source_unreadable", detail=경로)
    - YAML/JSON 구문 오류 또는 중복 키: ConfigError(key=None, violated_rule="parse_error", detail=줄 번호)
    - 최상위가 list·스칼라·None, 빈 파일: ConfigError(violated_rule="root_not_mapping")
    - 지원하지 않는 확장자: ConfigError(violated_rule="unsupported_format")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_config_validation.py::test_load_yaml_json_and_dict_equivalent
      - tests/unit/test_config_validation.py::test_load_rejects_duplicate_keys_and_bad_root
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-02
- Parent IF: IF-01
- Goal: raw_config를 ConfigSchema에 맞춰 점 표기 키로 펼치고 기본값·단위 변환을 적용한다
- I/O Contract:
    Input:
      - raw_config: dict[str, Any], UF-01-01 출력
      - schema: ConfigSchema, 키별 (type, unit, range, default, consumers), receiver.filter(kind ∈ {ideal_nyquist, raised_cosine}, rolloff 단위 "1" ∈ (0, 0.2]) 포함, synthesis.params는 선택된 RawSynthesizer의 params_schema로 동적 확장
    Output:
      - normalized: Mapping[str, ConfigValue], ConfigValue = (value, unit: str, defaulted: bool), 각도는 rad, 나머지 SI
- Algorithm Summary:
    raw_config를 재귀로 펼쳐 "radar.f_c_hz" 같은 점 표기 키로 만들고, 스키마에 없는 키는 즉시 거부합니다.
    빠진 키는 스키마 기본값으로 채우고 defaulted=true를 표시합니다. 타입 강제는 int→float만 허용합니다.
    *_deg 키를 rad로 바꿔 넣고, 범위 검사는 변환 전 단위로 합니다. 키 목록과 기본값·단위·범위의 정본은 `src/radarsim/config/schema.py`의 DEFAULT_SCHEMA입니다(구현 반영 2026-12-01).
- Edge Cases:
    - 미등록 키: ConfigError(key=해당 점 표기 키, violated_rule="unknown_key")
    - 필수 키(기본값 없음) 누락: ConfigError(violated_rule="missing_required")
    - 타입 불일치(문자열 숫자, bool을 숫자로): ConfigError(violated_rule="type_mismatch"), 암묵 변환 없음
    - NaN·Inf 값: ConfigError(violated_rule="non_finite")
    - synthesis.method가 레지스트리에 없음: ConfigError(key="synthesis.method", violated_rule="unknown_synthesis_method")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_config_validation.py::test_normalize_flags_defaulted_keys
      - tests/unit/test_config_validation.py::test_normalize_rejects_unknown_key
      - tests/unit/test_config_validation.py::test_normalize_converts_deg_to_rad
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-03
- Parent IF: IF-01
- Goal: 정규화 config에서 레이더·기하·수신창 파생량을 해석식으로 계산한다
- I/O Contract:
    Input:
      - normalized: Mapping[str, ConfigValue], UF-01-02 출력
    Output:
      - derived: DerivedQuantities, float64/int, if_list.md 공통 데이터형 정의(λ, θ_az, θ_el, 도플러 대역, 해상도 단위, R_min/R_max, t_win, n_fast, n_rep, n_pulses, processed_aperture_rad, resolution_cell_area_m2)
- Algorithm Summary:
    λ = c/f_c, θ_az = 0.886·λ/L_a, θ_el = 0.886·λ/H_a, B_D = 2v·θ_az/λ를 계산합니다. 해상도 단위는 거리 c/(2B)(지상 ÷ sinθ_i), 방위 λ/(2Ψ)이고 Ψ 기본값은 θ_az입니다.
    공칭 궤적의 첫·끝 펄스 위치에서 장면∪격자 꼭짓점까지 거리로 R_min/R_max를 구합니다. t_win = 2R_min/c − tp/2 − 16/B, 창 끝 = 2R_max/c + tp/2 + 16/B, n_fast = ceil(창 길이·f_s)입니다.
    n_rep = ceil(tp·f_s)입니다. n_pulses는 config 값을 쓰고, 없으면 ceil((방위 장면 길이 + R_max·Ψ)/v·PRF)입니다.
- Edge Cases:
    - B = 0, v = 0, L_a·H_a ≤ 0 (스키마 범위를 통과했더라도): ZeroDivision 대신 ConfigError(violated_rule="degenerate_parameter")
    - 장면·격자 꼭짓점이 공칭 궤적의 반대편(look_side 반대쪽)에 있음: ConfigError(key="scene", violated_rule="scene_on_wrong_side")
    - 장면 크기 0(점표적 1개): 격자 범위만으로 R_min/R_max를 정하고 PSF 여유 ±16 단위가 그대로 보장됨
    - n_fast > 2³¹−1 또는 메모리 추정 초과: ConfigError(violated_rule="window_too_large", detail=추정 바이트)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_config_validation.py::test_derived_beamwidth_and_doppler_bandwidth
      - tests/unit/test_config_validation.py::test_receive_window_covers_scene_and_grid_with_margin
      - tests/unit/test_config_validation.py::test_single_point_scene_keeps_psf_margin
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-04
- Parent IF: IF-01
- Goal: 정규화 config와 파생량에 물리 범위·표본화·모드 규칙을 적용해 위반을 거부하고 경고를 모은다
- I/O Contract:
    Input:
      - normalized: Mapping[str, ConfigValue]
      - derived: DerivedQuantities
    Output:
      - warnings: list[tuple[str, str]], (code, detail); 위반이 있으면 반환 대신 ConfigError
- Algorithm Summary:
    REQ-001의 9개 규칙(B ≤ 0.15f_c, 대역 범위, f_s ≥ 1.2B, 격자 ≤ 해상도/2, PRF ≥ 1.2B_D, tp ≤ 0.5/PRF, 고도, 단일 PRI, 미등록 키)과 fast 모드 raw 금지를 고정 순서로 판정합니다. 첫 위반에서 ConfigError를 냅니다.
    Taylor nbar < 2A²+0.5(A = acosh(10^(−sll/20))/π)이면 TAYLOR_NBAR_LOW 경고, 분포면 z와 격자 z 차이가 0.1·지상 해상도 이상이면 GRID_SURFACE_HEIGHT_MISMATCH 경고를 냅니다.
    선택된 합성 방식의 supported_backends에 요청 backend가 없으면 거부하고, receiver.filter가 raised_cosine이면 통과 대역 (1 − rolloff)·f_s/2 ≥ B/2를 확인합니다.
- Edge Cases:
    - 경계값 정확히 일치(f_s = 1.2B, PRF = 1.2B_D): 통과(≥ 비교), 시험으로 고정
    - raised_cosine 통과 대역 < B/2(예: rolloff 0.2, f_s = 1.2B): ConfigError(key="receiver.filter", violated_rule="receiver_passband_below_band")
    - 규칙 여러 개 동시 위반: 고정 순서상 첫 규칙만 보고하고 detail에 나머지 위반 수 기재
    - fast 모드 + output.products에 raw 포함: ConfigError(key="output.products", violated_rule="raw unavailable in fast mode")
    - backend="gpu"인데 방식이 cpu만 지원: ConfigError(key="synthesis.method", violated_rule="backend_not_supported")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_config_validation.py::test_nine_violation_types_each_raise_matching_rule
      - tests/unit/test_config_validation.py::test_boundary_values_pass
      - tests/unit/test_config_validation.py::test_taylor_nbar_and_height_mismatch_warnings
      - tests/unit/test_fast_mode.py::test_fast_mode_raw_request_rejected
      - tests/unit/test_config_validation.py::test_receiver_filter_passband_rule
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-05
- Parent IF: IF-01
- Goal: 정규화 config를 정준 직렬화해 SHA-256 config_hash를 계산한다
- I/O Contract:
    Input:
      - normalized: Mapping[str, ConfigValue]
    Output:
      - config_hash: str, 64자리 소문자 16진
- Algorithm Summary:
    (키, 값, 단위)를 키 정렬 JSON으로 직렬화합니다. 부동소수는 repr 최단 왕복 표기, 구분자는 (",", ":"), ensure_ascii=True입니다. 그 UTF-8 바이트의 SHA-256을 구합니다.
    defaulted 플래그는 해시에 넣지 않습니다. 명시값과 기본값이 같으면 해시도 같습니다.
- Edge Cases:
    - −0.0과 0.0: 0.0으로 정규화한 뒤 직렬화
    - 키 삽입 순서만 다른 두 config: 같은 해시
    - ndarray·tuple 값: list로 바꿔 직렬화하고, 그 밖의 비직렬화 형은 ConfigError(violated_rule="unhashable_value")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_config_validation.py::test_hash_stable_under_key_order
      - tests/unit/test_config_validation.py::test_hash_differs_on_value_change
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-06
- Parent IF: IF-01
- Goal: UF-01-01~05를 조립해 ValidatedConfig를 만드는 IF-01 공개 진입점을 제공한다
- I/O Contract:
    Input:
      - config: dict | pathlib.Path
      - schema: ConfigSchema (기본 = 패키지 내장 스키마)
    Output:
      - validated_config: ValidatedConfig, 불변(frozen) 객체, values·derived·config_hash·warnings 포함
- Algorithm Summary:
    load → normalize → derive → check → hash 순서로 호출하고, 결과를 동결된 ValidatedConfig로 묶습니다.
    하위 UF의 예외는 감싸지 않고 그대로 전파합니다.
- Edge Cases:
    - 하위 UF가 ConfigError를 냄: 그대로 전파, 부분 결과 반환 없음
    - schema 인자에 잘못된 타입: TypeError가 아니라 ConfigError(violated_rule="invalid_schema")
    - 반환 객체를 수정하려는 시도: FrozenInstanceError(불변 보장)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_config_validation.py::test_validate_config_returns_frozen_object
      - tests/unit/test_config_validation.py::test_validate_config_propagates_config_error
    Chain Verification:
      - tests/integration/test_config_to_pipeline_integration.py::test_validated_config_drives_all_ifs
      - tests/e2e/test_invalid_scenario_rejected_e2e.py::test_each_violation_rejected_before_any_output
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-07
- Parent IF: IF-01
- Goal: 소스 트리를 정적 분석해 config 키의 정의·읽기 위치와 단위 선언 여부를 보고한다
- I/O Contract:
    Input:
      - schema: ConfigSchema
      - source_tree: pathlib.Path, 패키지 루트 디렉터리
    Output:
      - usage_report: dict, config_usage.json 내용 {key: {defined_at, read_at: list[str], unit: str | None}}, 요약 {dead_keys: int, unitless_truth_keys: int}
- Algorithm Summary:
    ast로 모든 .py를 파싱해 `cfg["a.b"]`·`cfg.get("a.b")`·`require_key("a.b")` 형태의 문자열 상수 키 읽기를 모읍니다.
    스키마 키와 대조해 읽히지 않는 키(dead), truth 모드 키 중 unit이 빈 키를 셉니다. 동적 키 생성은 금지 패턴으로 따로 보고합니다.
- Edge Cases:
    - 구문 오류가 있는 .py: 해당 파일을 parse_errors에 기록하고 계속, 요약에 개수 포함
    - f-string 등 동적으로 만든 키 접근: dynamic_access 목록에 위치 보고(정적으로 판정 불가)
    - 빈 소스 트리: 모든 키가 dead로 보고됨(오류 아님)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_config_schema_units.py::test_audit_detects_dead_key
      - tests/unit/test_config_schema_units.py::test_audit_detects_unitless_key
      - tests/unit/test_config_schema_units.py::test_audit_reports_dynamic_access
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

## IF-02 — 플랫폼 궤적 생성·보간

- UF-ID: UF-02-01
- Parent IF: IF-02
- Goal: PRF와 펄스 수로 펄스 송신 기준 시각 배열을 만든다
- I/O Contract:
    Input:
      - prf_hz: float64, Hz, > 0
      - n_pulses: int, ≥ 2
      - t0_s: float64, s, 유한
    Output:
      - t_s: ndarray float64, s, shape [K], 엄격 단조 증가, t_k = t0 + k/PRF (송신 chirp 중심 시각)
- Algorithm Summary:
    t_k = t0 + k/PRF를 정수 배열 k에서 직접 계산합니다(누적합 없음, 반올림 누적 없음).
- Edge Cases:
    - n_pulses < 2: ConfigError(key="platform.n_pulses", violated_rule="min_pulses")
    - prf_hz ≤ 0 또는 비유한: ConfigError(violated_rule="non_positive_prf")
    - 매우 큰 K(10⁶)와 t0 ≫ 1/PRF: 직접 계산이므로 간격 오차 ≤ 1 ulp(t_k), 시험으로 확인
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_trajectory.py::test_pulse_times_exact_spacing
      - tests/unit/test_platform_trajectory.py::test_pulse_times_reject_invalid
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-02
- Parent IF: IF-02
- Goal: 등속 수평 직선 궤적의 펄스별 위치·속도를 해석식으로 계산한다
- I/O Contract:
    Input:
      - start_pos_m: ndarray float64, m, [3] ENU, z ∈ [500, 15000]
      - speed_mps: float64, m/s, [50, 300]
      - heading_rad: float64, rad, ENU에서 +x(East)로부터 반시계
      - t_s: ndarray float64, s, [K]
    Output:
      - pos_m: ndarray float64, m, [K, 3] ENU
      - vel_mps: ndarray float64, m/s, [K, 3], 모든 행 동일
- Algorithm Summary:
    u = (cos h, sin h, 0), pos_k = start + speed·u·(t_k − t_0), vel_k = speed·u입니다.
- Edge Cases:
    - 범위 밖 속도·고도: ConfigError(같은 규칙 이름, IF-01을 우회한 직접 호출 방어)
    - heading이 2π 이상·음수: 그대로 허용(삼각함수 주기), 정규화하지 않음
    - K = 2 최소 입력: 정상 처리
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_trajectory.py::test_straight_line_matches_closed_form
      - tests/unit/test_platform_trajectory.py::test_straight_line_rejects_out_of_range_speed
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-03
- Parent IF: IF-02
- Goal: 외부 상태벡터의 시간 단조성·표본율·유한성·물리 범위를 검증한다
- I/O Contract:
    Input:
      - state_vectors: StateVectors, t_s float64 [M], pos_m float64 [M,3] ENU, vel_mps float64 [M,3]
    Output:
      - state_vectors_checked: StateVectors, 입력과 같은 값(검증 통과본, 읽기 전용 뷰)
- Algorithm Summary:
    shape 일치(M ≥ 2)를 확인하고, diff(t) > 0, max diff(t) ≤ 1/50 s, 모든 값 유한, |vel| ∈ [50, 300] m/s, z ∈ [500, 15000] m를 차례로 검사합니다.
- Edge Cases:
    - M < 2 또는 [M,3] shape 불일치: TrajectoryError(detail="shape")
    - 같은 시각 중복·역행: TrajectoryError(t_s=첫 비단조 시각)
    - 한 구간이라도 간격 > 20 ms(표본율 < 50 Hz): TrajectoryError(t_s=그 구간 시작 시각)
    - NaN·Inf: TrajectoryError(t_s=해당 표본 시각)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_trajectory.py::test_state_vectors_reject_non_monotonic
      - tests/unit/test_platform_trajectory.py::test_state_vectors_reject_low_rate_gap
      - tests/unit/test_platform_trajectory.py::test_state_vectors_reject_non_finite_and_speed
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-04
- Parent IF: IF-02
- Goal: 검증된 상태벡터를 펄스 시각에서 위치·속도 3차 Hermite로 보간한다
- I/O Contract:
    Input:
      - state_vectors_checked: StateVectors
      - t_s: ndarray float64, s, [K]
    Output:
      - pos_m: ndarray float64, m, [K, 3] ENU
      - vel_mps: ndarray float64, m/s, [K, 3]
- Algorithm Summary:
    각 t_k가 속한 구간 [t_i, t_{i+1}]을 searchsorted로 찾습니다. 양 끝 위치·속도로 3차 Hermite 기저(h00, h10, h01, h11)를 평가합니다.
    속도는 같은 다항식의 시간 미분입니다. 구간 길이로 정규화한 s ∈ [0, 1]을 씁니다.
- Edge Cases:
    - t_k < t_0 또는 t_k > t_{M−1}: 외삽하지 않고 TrajectoryError(t_s=범위를 벗어난 첫 t_k)
    - t_k가 표본 시각과 정확히 일치: 그 표본 값을 그대로 반환(오차 0)
    - 가속도 1 g·저크 1 g/s 해석 곡선을 50 Hz로 표본화: 최대 위치 오차 ≤ 0.1 mm(REQ-013 기준)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_trajectory.py::test_hermite_error_below_0p1mm_on_curved_path
      - tests/unit/test_platform_trajectory.py::test_hermite_no_extrapolation
      - tests/unit/test_platform_trajectory.py::test_hermite_exact_at_knots
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-05
- Parent IF: IF-02
- Goal: 실궤적으로 PRF·단일 PRI·수신창 포함 조건을 다시 판정한다
- I/O Contract:
    Input:
      - pos_m: ndarray float64, m, [K, 3]
      - vel_mps: ndarray float64, m/s, [K, 3]
      - validated_config: ValidatedConfig (derived.t_win_s, n_fast, 장면·격자 꼭짓점, PRF, tp, λ, θ_az)
    Output:
      - geometry_ok: bool, 항상 True(위반 시 ConfigError)
- Algorithm Summary:
    max|vel|로 B_D를 다시 계산해 PRF ≥ 1.2·B_D를 확인하고, 펄스마다 장면∪격자 꼭짓점까지의 최소·최대 경사거리를 구합니다.
    모든 펄스에서 2R_max/c + tp ≤ 1/PRF와 [2R_min/c − tp/2, 2R_max/c + tp/2] ⊂ 고정 수신창을 검사합니다.
- Edge Cases:
    - 한 펄스라도 창을 벗어남: ConfigError(key="processing.receive_window", violated_rule="scene_outside_window", detail=첫 펄스 번호)
    - 순간 속도가 상승해 PRF 조건 위반: ConfigError(key="radar.prf_hz", violated_rule="prf_below_doppler_bandwidth")
    - 직선 궤적(이미 IF-01에서 판정): 같은 판정을 반복하되 결과가 일치해야 함(회귀 방어)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_trajectory.py::test_geometry_recheck_detects_window_exit
      - tests/unit/test_platform_trajectory.py::test_geometry_recheck_detects_prf_violation
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-06
- Parent IF: IF-02
- Goal: mode에 따라 직선 생성 또는 외부 보간을 골라 PlatformState를 조립하는 IF-02 공개 진입점을 제공한다
- I/O Contract:
    Input:
      - validated_config: ValidatedConfig
      - state_vectors: StateVectors | None (API 인자)
    Output:
      - platform_state: PlatformState, t_s [K], pos_m [K,3], vel_mps [K,3] float64, frame: EnuFrame, source ∈ {straight_line, external}
- Algorithm Summary:
    입력 출처를 하나로 정합니다(API 인자 또는 config npz). 펄스 시각을 만든 뒤 mode에 따라 UF-02-02 또는 UF-02-03→04를 호출합니다.
    UF-02-05로 재검사하고, frame을 붙여 동결된 PlatformState를 반환합니다.
- Edge Cases:
    - external인데 출처 없음: ConfigError(key="platform.external.source", violated_rule="missing_source")
    - API 인자와 config 경로가 둘 다 있음: ConfigError(violated_rule="ambiguous_source")
    - straight_line인데 state_vectors가 주어짐: ConfigError(violated_rule="unexpected_state_vectors")
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_platform_trajectory.py::test_build_rejects_ambiguous_or_missing_source
      - tests/unit/test_platform_trajectory.py::test_build_returns_frozen_state_with_frame
    Chain Verification:
      - tests/integration/test_external_trajectory_integration.py::test_external_vectors_to_platform_state
      - tests/e2e/test_curved_trajectory_focus_e2e.py::test_curved_external_trajectory_focuses_point_target
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

## IF-03 — 장면·표적 구성

- UF-ID: UF-03-01
- Parent IF: IF-03
- Goal: 정준 형상의 정면 피크 RCS를 광학 영역 해석식으로 계산한다
- I/O Contract:
    Input:
      - kind: str, ∈ {plate, dihedral, trihedral, sphere}
      - dims_m: tuple[float64, ...], m, > 0 (plate: (a, b), dihedral: (a, b), trihedral: (a,), sphere: (r,))
      - f_c_hz: float64, Hz, L/C/X 대역
    Output:
      - sigma_m2: float64, m², > 0
- Algorithm Summary:
    plate는 4π(ab)²/λ², dihedral은 8πa²b²/λ², 삼각 trihedral은 4πa⁴/(3λ²), sphere는 πr²입니다.
    sphere를 뺀 형상은 최소 치수 ≥ 10λ, sphere는 r ≥ 10λ일 때만 허용합니다.
- Edge Cases:
    - 최소 치수 < 10λ(L-band a = 1 m trihedral): SceneError(target_id, detail="below optical region: min_dim < 10λ")
    - 미지원 kind: SceneError(detail="unknown canonical kind")
    - dims 개수 불일치·0·음수: SceneError(detail="invalid dims")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_target_library.py::test_canonical_rcs_matches_closed_form_0p01db
      - tests/unit/test_target_library.py::test_canonical_rcs_rejects_below_optical_region
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-02
- Parent IF: IF-03
- Goal: 점표적·정준 표적 명세를 위상 0의 점산란체 부분 집합으로 바꾼다
- I/O Contract:
    Input:
      - target_specs: list[dict], kind ∈ {point, canonical}, position_m float64 [3] ENU, sigma_m2 ≥ 0 (point) 또는 kind/dims (canonical), pattern spec 선택
    Output:
      - partial: Scatterers, pos_m [n,3], sigma_m2 [n], phase0_rad [n] = 0, pattern_id [n] int32, targets 기록
- Algorithm Summary:
    point는 그대로 쓰고, canonical은 UF-03-01의 피크 RCS를 σ로 쓰는 점산란체 1개로 바꿉니다.
    TargetRecord(id, kind, slice, nominal_pos, sigma)를 붙이고, pattern spec 이름은 pattern_id 참조로 둡니다.
- Edge Cases:
    - 빈 목록: n = 0인 빈 partial 반환(오류 아님)
    - σ < 0 또는 위치 비유한: SceneError(target_id)
    - 표적 id 중복: SceneError(detail="duplicate target id")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_scatterer_contract.py::test_point_and_canonical_to_scatterers
      - tests/unit/test_scatterer_contract.py::test_point_targets_reject_negative_sigma_and_dup_id
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-03
- Parent IF: IF-03
- Goal: σ⁰ 지정 다각형 분포면을 균일 무작위 부산란체로 표본화한다
- I/O Contract:
    Input:
      - polygon_m: ndarray float64, m, [P, 2] ENU 수평 꼭짓점, P ≥ 3, 단순 다각형
      - z_m: float64, m, 면 높이
      - sigma0_db: float64, dB, [−60, +10]
      - density: int, ≥ 10 (해상도 셀당 개수)
      - cell_area_m2: float64, m², > 0 (derived.resolution_cell_area_m2)
      - rng_scene: numpy.random.Generator (PCG64)
    Output:
      - partial: Scatterers, N = ceil(density·A/cell_area), σ_i = 10^(σ⁰/10)·A/N, phase0 ~ U[0, 2π)
- Algorithm Summary:
    귀 자르기(ear clipping)로 다각형을 삼각형으로 나눕니다. 면적 비례 범주 추출로 삼각형을 고르고 무게중심 균일 표본으로 점을 찍습니다.
    난수 소비 순서는 (삼각형 선택 N개 → 무게중심 2N개 → 위상 N개)로 고정합니다. Σσ_i = σ⁰·A이며 상대오차 ≤ 1e-12입니다.
- Edge Cases:
    - 자기교차·면적 0·P < 3: SceneError(target_id, detail="invalid polygon")
    - density < 10: SceneError(detail="density below 10 per resolution cell")
    - N > 10⁷ 상한: SceneError(detail="too many sub-scatterers", 추정 메모리 포함)
    - 시계 방향 다각형: 방향을 정규화해 처리(오류 아님)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_target_library.py::test_surface_sigma_sum_equals_sigma0_area
      - tests/unit/test_target_library.py::test_surface_points_uniform_inside_polygon
      - tests/unit/test_target_library.py::test_surface_deterministic_for_seed
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-04
- Parent IF: IF-03
- Goal: config의 aspect 패턴 명세를 AspectPattern 객체 튜플로 만든다
- I/O Contract:
    Input:
      - pattern_specs: list[dict], kind ∈ {isotropic, halfspace}, halfspace는 normal float64 [3](0이 아닌 벡터)
    Output:
      - patterns: tuple[AspectPattern, ...], evaluate(los_unit [n,3], sigma [n]) → sigma_eff [n] ≥ 0
      - name_to_id: dict[str, int], 패턴 이름 → pattern_id(0부터)
- Algorithm Summary:
    halfspace는 normal을 단위화하고 σ_eff = σ·[los·n̂ > 0]입니다. isotropic은 σ를 그대로 돌려주는 객체이고 pattern_id = −1과 같습니다.
- Edge Cases:
    - normal이 영벡터·비유한: SceneError(detail="invalid pattern normal")
    - 미지원 kind: SceneError(detail="unknown pattern kind")
    - los·n̂ = 0 정확히(경계): 0으로 처리(반공간 밖), 시험으로 고정
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_scatterer_contract.py::test_halfspace_pattern_values
      - tests/unit/test_scatterer_contract.py::test_pattern_spec_rejects_bad_normal
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-05
- Parent IF: IF-03
- Goal: 표적 종류별 부분 산란체 집합을 하나의 Scatterers로 연결하는 IF-03 공개 진입점을 제공한다
- I/O Contract:
    Input:
      - partials: list[Scatterers], targets 목록 순서
      - patterns: tuple[AspectPattern, ...], name_to_id
    Output:
      - scatterers: Scatterers, N = Σn, float64, targets의 slice가 연결 후 인덱스를 가리킴
- Algorithm Summary:
    부분 집합을 targets 목록 순서대로 이어 붙이고 TargetRecord slice를 오프셋만큼 옮깁니다. 패턴 이름을 pattern_id로 풀고, 결과를 읽기 전용 배열로 동결합니다.
- Edge Cases:
    - 전체 N = 0: 빈 Scatterers 반환, EMPTY_SCENE 경고
    - 미정의 패턴 이름 참조: SceneError(target_id, detail="unknown pattern name")
    - 부분 집합 dtype 불일치(float32 섞임): SceneError(detail="dtype must be float64"), 암묵 변환 없음
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_scatterer_contract.py::test_assemble_offsets_target_slices
      - tests/unit/test_scatterer_contract.py::test_assemble_empty_scene_warns
    Chain Verification:
      - tests/integration/test_surface_speckle_integration.py::test_scene_to_image_speckle_statistics
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

## IF-04 — 신호 합성 (파형 → 에코 → 잡음)

> 교체 경계: `RawSynthesizer` 플러그인(UF-04-09 direct, UF-04-15 impulse_fft, 이후 등록 방식)만 바뀝니다. UF-04-03~08·13·14는 방식이 선택해 쓰는 공통 도우미, UF-04-11·12는 방식과 무관합니다.
> 지연 규약: t_k는 송신 chirp 중심 시각입니다. τ0는 중심 지연, τ̇ = dτ/dt(펄스 내 변화율)입니다. raw 합성은 항상 exact입니다.

- UF-ID: UF-04-01
- Parent IF: IF-04
- Goal: 기저대역 LFM 파형을 해석식 평가 함수와 표본 replica로 생성한다
- I/O Contract:
    Input:
      - bandwidth_hz: float64, Hz, (0, min(대역 상한, 0.15·f_c)]
      - pulse_width_s: float64, s, [1e-6, 0.5/PRF]
      - f_s_hz: float64, Hz, ≥ 1.2·B
      - receiver_filter: (kind ∈ {ideal_nyquist, raised_cosine}, rolloff ∈ (0, 0.2]), 기본 ideal_nyquist
    Output:
      - waveform: WaveformSpec, chirp_rate κ = B/tp, replica complex128 [N_rep = ceil(tp·f_s)], evaluate(t: float64 ndarray, s) → complex128 ndarray (|t| > tp/2에서 0), spectrum(n_fft: int, oversample: int = 1) → complex128 [oversample·n_fft], S(f)·H_rx(f)
- Algorithm Summary:
    s(t) = rect(t/tp)·exp(jπκt²)이고, 시각 t는 펄스 중심 기준입니다. replica는 t_m = (m − (N_rep−1)/2)/f_s에서 평가합니다.
    evaluate는 float64 t를 직접 받아 complex128을 돌려줍니다. 표본 보간을 쓰지 않습니다.
    spectrum은 S(f)를 Fresnel 적분 닫힌식으로 계산한 뒤 H_rx(f)를 곱합니다. 이 값은 replica를 과표본해 FFT한 결과에서 과표본 배율을 무한대로 보낸 극한과 같습니다(구현 반영 2026-12-01). 펄스 내 도플러 보정용 모멘트 스펙트럼 M_m(f) = ∫t^m·s(t)·e^(−j2πft) dt(m ≤ 2)도 부분적분 점화식으로 함께 제공합니다. ideal_nyquist는 |f| < (f_s/2)·(1 − 1e-9)만 통과(Nyquist 빈의 부동소수 판정 허용오차), raised_cosine은 통과 대역 ≥ B/2 조건을 확인합니다.
- Edge Cases:
    - |t| = tp/2 정확히(경계): rect 경계를 포함(1)으로 정의하고 시험으로 고정
    - tp·f_s < 2(replica 2표본 미만): SignalError(detail="replica too short")
    - 비유한 t 입력: SignalError(detail="non-finite time"), NaN을 전파하지 않음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_waveform_lfm.py::test_instantaneous_frequency_linear_within_0p01B
      - tests/unit/test_waveform_lfm.py::test_autocorrelation_width_and_energy
      - tests/unit/test_waveform_lfm.py::test_evaluate_matches_replica_at_sample_times
      - tests/unit/test_waveform_lfm.py::test_spectrum_applies_receiver_filter
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-02
- Parent IF: IF-04
- Goal: config의 합성 방식 이름을 레지스트리에서 찾아 RawSynthesizer와 검증된 params를 돌려준다
- I/O Contract:
    Input:
      - method: str, 등록 이름 (기본 "impulse_fft", 기준 "direct")
      - params: dict[str, Any], 방식별 값
      - backend: BackendHandle, kind ∈ {cpu, gpu}
    Output:
      - synthesizer: RawSynthesizer, name·version·params_schema·declared_assumptions·supported_backends 보유
      - params_checked: dict[str, Any], params_schema로 기본값을 채우고 단위·범위를 검증한 값. 기본 방식 스키마 — direct: os_factor(int, 단위 "1", ≥ 16, 기본 16); impulse_fft: engine(enum {builtin, finufft}, 단위 "1", 기본 builtin), taps(int, "1", [8, 128], 12), oversample(int, "1", [2, 8], 2), kaiser_beta(float, "1", 10.0), nufft_tol(float, "1", [1e-14, 1e-6], 1e-9), max_intrapulse_phase_rad(float, rad, 0.01), taylor_order(int, "1", [0, 2], 1) — taps·kaiser_beta 기본값 변경과 taylor_order 추가는 2026-11-30 raw 합성 비용 연구(M1·M2) 반영(구현 반영 2026-12-01)
- Algorithm Summary:
    모듈 수준 레지스트리(dict[name → factory])에서 방식을 찾습니다. params_schema로 UF-01-02와 같은 규칙(미등록 키 거부, 기본값, 단위)을 적용하고 backend 지원 여부를 확인합니다.
    레지스트리 등록은 `register_raw_synthesizer(cls)` 데코레이터로 합니다. 같은 이름의 중복 등록은 거부합니다.
- Edge Cases:
    - 미등록 이름: ConfigError(key="synthesis.method", violated_rule="unknown_synthesis_method")
    - 지원하지 않는 backend: ConfigError(violated_rule="backend_not_supported")
    - params에 미등록 키·단위 없는 스키마 키: ConfigError(key="synthesis.params.<k>", violated_rule="unknown_key" | "unit_missing")
    - 같은 이름 중복 등록: 등록 시점에 RadarSimError(code="duplicate_synthesizer")
    - engine=finufft인데 finufft(CPU)·cufinufft(GPU 백엔드)를 import할 수 없음: ConfigError(key="synthesis.params.engine", violated_rule="engine_unavailable"), 자동 설치나 builtin 대체 없음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_synthesizer_registry.py::test_resolve_known_methods
      - tests/unit/test_synthesizer_registry.py::test_resolve_rejects_unknown_method_and_params
      - tests/unit/test_synthesizer_registry.py::test_duplicate_registration_rejected
      - tests/unit/test_synthesizer_registry.py::test_builtin_params_schema_units_and_ranges
      - tests/unit/test_synthesizer_registry.py::test_finufft_engine_unavailable_rejected
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-03
- Parent IF: IF-04
- Goal: 펄스별 속도 벡터와 관측 방향으로 안테나 직교 좌표계를 만든다
- I/O Contract:
    Input:
      - vel_mps: ndarray float64, m/s, [k, 3], |v| ∈ [50, 300]
      - look_side: str, ∈ {right, left}
      - look_angle_rad: float64, rad, [15°, 75°] (boresight off-nadir)
    Output:
      - frame: tuple of ndarray float64 [k, 3] ×3 — u_along(진행 방향 단위), u_el(고각 축 단위), u_bore(boresight 단위), 오른손 직교
- Algorithm Summary:
    u_along = v/|v|입니다. 수평 측면 벡터는 u_side = ±(u_along × ẑ)/|·|이고, right면 +, left면 −입니다.
    u_bore = −cos(θ_l)·ẑ' + sin(θ_l)·u_side입니다(ẑ'는 u_along에 직교화한 상향 벡터). u_el = u_bore × u_along을 단위화합니다(가정 A9: 자세 미모의).
- Edge Cases:
    - 속도가 수직에 가까움(|v_h|/|v| < 1e-3): SignalError(detail="velocity nearly vertical; side vector undefined")
    - |v| = 0 또는 비유한: SignalError(pulse_index)
    - k = 1 단일 펄스: [1, 3] shape 유지
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_pulse_geometry.py::test_antenna_frame_orthonormal_right_handed
      - tests/unit/test_pulse_geometry.py::test_antenna_frame_right_left_mirror
      - tests/unit/test_pulse_geometry.py::test_antenna_frame_rejects_vertical_velocity
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-04
- Parent IF: IF-04
- Goal: 펄스 블록과 산란체 청크 사이의 경사거리·시선 단위벡터·boresight 기준 방향 코사인을 계산한다
- I/O Contract:
    Input:
      - pos_m: ndarray float64, m, [k, 3] (펄스 송신 시 위치)
      - frame: (u_along, u_el, u_bore) float64 [k, 3] ×3
      - scat_pos_m: ndarray float64, m, [n_c, 3]
    Output:
      - R_m: ndarray float64, m, [k, n_c], > 0
      - los_unit: ndarray float64, [k, n_c, 3], 산란체 → 레이더 단위벡터
      - dir_cos: ndarray float64, [k, n_c, 2], (u = d·u_along, v = d·u_el), d = −los_unit, 범위 [−1, 1]
      - forward: ndarray bool, [k, n_c], d·u_bore > 0
- Algorithm Summary:
    Δ = pos_k − x_i, R = ‖Δ‖, los = Δ/R, d = −los입니다. u = d·u_along, v = d·u_el, forward = d·u_bore > 0이며 einsum으로 [k, n_c] 브로드캐스트합니다.
- Edge Cases:
    - R < 1 m(산란체가 레이더 위치와 겹침): SignalError(detail="scatterer at radar position")
    - n_c = 0: shape [k, 0] 빈 배열 반환
    - d·u_bore ≤ 0(레이더 뒤쪽): forward = false로 표시하고, UF-04-06이 이득 0으로 처리
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_pulse_geometry.py::test_range_and_los_against_hand_values
      - tests/unit/test_pulse_geometry.py::test_direction_cosines_zero_at_boresight
      - tests/unit/test_pulse_geometry.py::test_geometry_empty_chunk
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-05
- Parent IF: IF-04
- Goal: 지정한 지연 모델로 펄스-산란체 쌍의 중심 지연과 펄스 내 지연 변화율을 계산한다 (IF-04·IF-05 공유)
- I/O Contract:
    Input:
      - pos_m: ndarray float64, m, [k, 3]; vel_mps: ndarray float64, m/s, [k, 3]
      - scat_pos_m: ndarray float64, m, [n_c, 3] (IF-05에서는 화소 좌표)
      - delay_model: str, ∈ {stop_and_go, exact} (IF-04는 항상 exact)
    Output:
      - tau0_s: ndarray float64, s, [k, n_c], > 0
      - tau_rate: ndarray float64, 무차원, [k, n_c], |τ̇| < 1e-5
- Algorithm Summary:
    stop_and_go는 τ0 = 2‖p_k − x‖/c, τ̇ = 0입니다. exact는 p(t) = p_k + v_k(t − t_k)로 두고 cτ = r_tx + ‖d_tx + v_kτ‖(d_tx = p_k − x)의 닫힌 해 τ = 2(c·r_tx + d_tx·v_k)/(c² − ‖v_k‖²)를 씁니다(구현 반영 2026-12-01, M4: 고정점 반복 대체, 차이 ≤ 2e-20 s).
    τ̇ = dτ/du = (ṙ_tx + ṙ_rx)/(c − ṙ_rx)이고 ṙ = v_k·(p − x)/‖p − x‖입니다. u는 송신 시각 오프셋이며, 이 식은 고정점 식을 정확히 미분한 값입니다(구현 반영 2026-12-01). (ṙ_tx + ṙ_rx)/c와는 상대 1e-6 수준 차이입니다.
- Edge Cases:
    - ‖v_k‖ ≥ c(닫힌 해의 분모가 0 이하): SignalError(detail="platform speed must be below c"), 결과 미반환
    - 미지원 delay_model 문자열: RadarSimError(code="invalid_delay_model")
    - v = 0: exact와 stop_and_go 결과가 비트 단위로 같고 τ̇ = 0
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_two_way_delay.py::test_exact_delay_matches_closed_form_for_constant_velocity
      - tests/unit/test_two_way_delay.py::test_stop_and_go_equals_exact_when_stationary
      - tests/unit/test_two_way_delay.py::test_tau_rate_sign_and_magnitude
      - tests/unit/test_two_way_delay.py::test_exact_delay_satisfies_receive_condition_and_rejects_superluminal
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-06
- Parent IF: IF-04
- Goal: 방향 코사인에서 균일 직사각 개구의 단방향 안테나 이득을 계산한다
- I/O Contract:
    Input:
      - dir_cos: ndarray float64, [k, n_c, 2], (u, v)
      - forward: ndarray bool, [k, n_c], d·u_bore > 0
      - L_a_m: float64, m, > 0; H_a_m: float64, m, > 0; wavelength_m: float64, m, > 0
    Output:
      - G: ndarray float64, 선형 무차원, [k, n_c], ∈ [0, G0]
      - G0: float64, 선형 무차원, = 4π·L_a·H_a/λ² (UF-04-13 게이트 기준)
- Algorithm Summary:
    G = G0·sinc²(L_a·u/λ)·sinc²(H_a·v/λ), sinc(x) = sin(πx)/(πx)(numpy.sinc)이고, 뒤쪽 반구(forward=false)는 0입니다.
- Edge Cases:
    - u = v = 0: G = G0 정확히
    - 영점 위치(L_a·u/λ = 정수): G = 0, 이후 UF가 0 진폭을 허용
    - 입력 shape 불일치: SignalError(detail="shape mismatch dir_cos/forward")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_antenna_gain.py::test_gain_peak_equals_g0
      - tests/unit/test_antenna_gain.py::test_two_way_minus_6db_at_half_3db_beamwidth
      - tests/unit/test_antenna_gain.py::test_backward_hemisphere_zero
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-07
- Parent IF: IF-04
- Goal: 펄스별 시선 방향으로 산란체의 aspect 의존 유효 RCS를 평가한다
- I/O Contract:
    Input:
      - scatterers: Scatterers (청크 슬라이스), sigma_m2 [n_c], pattern_id [n_c]
      - los_unit: ndarray float64, [k, n_c, 3]
    Output:
      - sigma_eff_m2: ndarray float64, m², [k, n_c], ≥ 0
- Algorithm Summary:
    pattern_id = −1은 σ를 [k, n_c]로 브로드캐스트합니다. 나머지는 pattern_id별로 묶어 AspectPattern.evaluate를 한 번씩 호출하고 결과를 제자리에 씁니다.
- Edge Cases:
    - 패턴이 음수·NaN 반환: SignalError(detail="aspect pattern returned invalid sigma", pattern_id)
    - 범위 밖 pattern_id: SignalError(detail="unknown pattern_id")
    - 모든 산란체가 등방: 패턴 호출 0회
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_scatterer_contract.py::test_aspect_sigma_isotropic_broadcast
      - tests/unit/test_scatterer_contract.py::test_aspect_sigma_halfspace_per_pulse
      - tests/unit/test_scatterer_contract.py::test_aspect_sigma_rejects_negative_pattern_output
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-08
- Parent IF: IF-04
- Goal: 레이더 방정식으로 펄스-산란체 쌍의 수신 진폭을 계산한다
- I/O Contract:
    Input:
      - Pt_w: float64, W, > 0; loss_db: float64, dB, ≥ 0; wavelength_m: float64, m
      - G: ndarray float64, [k, n_c]; sigma_eff_m2: ndarray float64, m², [k, n_c]; R_m: ndarray float64, m, [k, n_c]
    Output:
      - amp_sqrt_w: ndarray float64, √W, [k, n_c], ≥ 0 (단위 진폭 파형 기준 수신 전력 = amp²)
- Algorithm Summary:
    A = √(Pt·G²·λ²·σ_eff / ((4π)³·R⁴·10^(L/10)))입니다. R⁴ 언더플로를 피하려고 로그 영역 대신 (λ/(4πR))²·…로 묶어 계산합니다.
- Edge Cases:
    - σ_eff = 0 또는 G = 0: A = 0(오류 아님)
    - 결과 비유한(R 언더플로 등): SignalError(detail="non-finite amplitude")
    - Pt 매우 작음(1e-12 W): 정상 처리, 상대 정밀도 float64 유지
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_raw_echo_radar_equation.py::test_amplitude_matches_radar_equation
      - tests/unit/test_raw_echo_radar_equation.py::test_amplitude_r4_scaling_minus_12db
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-09
- Parent IF: IF-04
- Goal: 기준 합성 방식 "direct"로 기여 쌍마다 파형 해석식을 과표본 격자에서 직접 평가하고 수신기 필터·데시메이션을 거쳐 잡음 없는 대역 제한 raw를 기록한다
- I/O Contract:
    Input:
      - request: SynthesisRequest (waveform, t_axis(t_win_s, f_s_hz, n_fast), radar.f_c_hz, receiver_filter, contributions: PulseContributionSource, backend, params: os_factor int ≥ 16 기본 16)
      - out: ndarray complex64 쓰기 뷰, √W, [K, n_fast] (ArrayStore raw)
    Output:
      - report: SynthesisReport, n_outside_window·n_gated_pairs(도우미 집계), pulse_peak_amp float32 [K], diagnostics {"method": "direct"}
- Algorithm Summary:
    펄스 행마다 os_factor·n_fast 길이 complex128 누산기를 두고, 쌍마다 겹치는 표본 n(|t_n − t_k − τ0| ≤ tp/2, t_n = t_win + n/(os_factor·f_s))에서 A·s(t' /(1+τ̇))·exp(−j2πf_c(τ0 + τ̇·t'/(1+τ̇)) + jφ0)를 더합니다. 여기서 t' = t_n − t_k − τ0입니다. 펄스 양 끝 표본은 표본 구간 안에 펄스가 걸친 비율 clip((tp/2 − |u|)·os_factor·f_s + 0.5, 0, 1)로 가중합니다(면적 표본화, u는 펄스 중심 기준 시각)(구현 반영 2026-12-01). rect 끝을 점 표본하면 수렴이 느려 L 대역 2 µs에서 오차가 −52 dB에 머물지만, 면적 표본화와 Nyquist 빈 허용오차(UF-04-01)를 함께 쓰면 −82 dB가 되고 os_factor를 2배 올릴 때마다 11~13 dB씩 줄어듭니다.
    행을 FFT해 H_rx를 곱하고(필터 앞쪽 울림이 창 앞에서 잘리지 않도록 창 앞뒤에 tp 이상 여유 구간을 둠) os_factor로 데시메이션합니다. 필터 없이 f_s에서 바로 평가하면 대역 밖 chirp 성분이 접혀 raw에 약 −36 dB 오차가 생기므로 그 경로는 두지 않습니다.
    청크 순서는 산란체 인덱스 오름차순입니다. 행을 완성하면 complex64로 out[k]에 씁니다. GPU 경로는 같은 식의 융합 커널입니다.
- Edge Cases:
    - 기여 쌍 0개인 펄스: out[k] = 0, pulse_peak_amp = 0
    - out shape·dtype이 [K, n_fast] complex64가 아님: SignalError(code="synthesizer_contract")
    - 누산 결과가 complex64 범위 초과: SignalError(detail="raw overflow complex64")
    - GPU 커널 실패: BackendError로 올리고 IF-09 정책이 처리(조용한 폴백 없음)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_raw_synthesizer_direct.py::test_single_scatterer_matches_closed_form_echo
      - tests/unit/test_raw_synthesizer_direct.py::test_intrapulse_doppler_term_applied
      - tests/unit/test_raw_synthesizer_direct.py::test_cpu_bit_identical_repeat
      - tests/unit/test_raw_synthesizer_direct.py::test_os_factor_convergence_6db_per_doubling
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-10
- Parent IF: IF-04
- Goal: fast 모드에서 윈도우 반영 이상적 압축 응답을 직접 합성해 rc를 만든다
- I/O Contract:
    Input:
      - contributions: PulseContributionSource (amp_sqrt_w, tau0_s, phase0_rad)
      - bandwidth_hz: float64, Hz; f_s_hz: float64, Hz; f_c_hz: float64, Hz
      - range_window: WindowSpec, ∈ {uniform, hamming, taylor(nbar, sll_db)}
      - rc_axis: (t0_s float64, f_s_hz float64, N_rc int), truth 압축과 같은 축 규약
    Output:
      - rc_block: ndarray complex128, √W·(압축 이득), [k, N_rc]
      - rc_gain: RangeGain, peak_gain·noise_gain은 truth 규약(UF-05-02)과 같은 식(Σ|S_rx|²W/n_fft, Σ|S_rx|²W²/n_fft, S_rx = S(f)·H_rx(f)), broadening, loss_db, convention="fast_ideal"
- Algorithm Summary:
    윈도우를 코사인 급수 W(f) = Σ a_m·cos(2πm f/B)로 나타내면 압축 응답은 χ_w(Δ) = B·Σ a_m·[sinc(BΔ − m) + sinc(BΔ + m)]/2의 닫힌식입니다(uniform은 m = 0만).
    쌍마다 |Δ| ≤ 16/B 범위 표본에 A·G_c·χ_w(Δ)·exp(−j2πf_cτ0 + jφ0)를 더합니다.
- Edge Cases:
    - Taylor 윈도우: Taylor 계수 F_m(m < nbar)으로 같은 급수 형태를 씀, nbar < 2 거부(IF-01 통과 후 방어)
    - 쌍이 축 끝에 걸쳐 ±16 단위가 잘림: 잘린 부분은 버리고 truth와 같은 끝 처리(창 밖)
    - 기여 0개: rc_block = 0
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_fast_mode.py::test_ideal_rc_matches_numeric_compressed_response
      - tests/unit/test_fast_mode.py::test_ideal_rc_gain_matches_truth_convention
      - tests/unit/test_fast_mode.py::test_ideal_rc_support_16_cells
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-11
- Parent IF: IF-04
- Goal: raw 또는 fast rc 블록에 열잡음을 펄스 행 순서대로 더한다
- I/O Contract:
    Input:
      - block: ndarray complex64 | complex128, [k, n] (raw: n = n_fast, rc: n = N_rc), 펄스 시작 인덱스 k0
      - kind: str, ∈ {raw, rc}
      - F_db: float64, dB, [0, 15]; f_s_hz: float64, Hz
      - rng_noise: numpy.random.Generator (PCG64)
      - enable: bool
      - filt: ndarray complex128 [n_fft] | None, rc일 때 conj(S(f)·H_rx(f))·W(f)
    Output:
      - block_noisy: ndarray, 입력과 같은 dtype, [k, n]
      - noise_power_w: float64, W, = k·T0·10^(F/10)·f_s (raw 표본당), enable=false면 0
- Algorithm Summary:
    펄스 행마다 rng.standard_normal(2·n_draw)을 (실수, 허수)로 쪼개 √(P/2)를 곱합니다. raw는 n_draw = n_fast이고 그대로 더합니다.
    rc는 n_draw = n_fft 백색 잡음을 FFT·filt·IFFT로 정형해 rc 길이만큼 더합니다. 행 순서가 고정이므로 방식·백엔드와 무관하게 같은 표본입니다.
- Edge Cases:
    - enable=false: 입력을 바이트 단위 그대로 반환, 난수 미소비
    - rc인데 filt 없음: SignalError(detail="rc noise requires filter")
    - 블록이 펄스 순서를 건너뜀(k0가 이전 블록 끝과 불연속): SignalError(detail="noise blocks out of order"), 난수 순서 보호
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_thermal_noise.py::test_noise_power_within_0p05db
      - tests/unit/test_thermal_noise.py::test_noise_circular_gaussian_ks
      - tests/unit/test_thermal_noise.py::test_noise_disabled_byte_identical
      - tests/unit/test_thermal_noise.py::test_rc_noise_matches_compressed_white_noise_stats
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-12
- Parent IF: IF-04
- Goal: mode에 따라 선택된 합성 방식 또는 fast 합성을 호출하고 잡음을 더해 EchoData를 조립하는 IF-04 공개 진입점을 제공한다
- I/O Contract:
    Input:
      - validated_config: ValidatedConfig; platform_state: PlatformState; scatterers: Scatterers
      - rng_noise: numpy.random.Generator; backend: BackendHandle; array_store: ArrayStore
    Output:
      - echo: EchoData, truth: kind=raw, data = ArrayStore memmap complex64 [K, n_fast], waveform, receiver_filter, synthesis: SynthesisInfo; fast: kind=rc, rc_gain
- Algorithm Summary:
    파형을 만들고 방식을 고릅니다. truth면 SynthesisRequest를 구성해 synthesizer.synthesize(out)를 호출하고 불변식(shape·dtype·유한·보고서 필드)을 검사합니다. fast면 UF-04-10을 호출합니다.
    펄스 블록 순서로 UF-04-11을 적용하고, SynthesisInfo·stats·경고를 조립합니다. 작업자 수는 processing.workers(None이면 min(코어 수, 8))를 memory_budget_gb(기본 8) 안으로 줄여 정하고, 줄였으면 WORKERS_CAPPED 경고를 남깁니다(구현 반영 2026-12-01).
- Edge Cases:
    - 방식이 불변식 위반(비유한 표본, 보고서 누락): SignalError(code="synthesizer_contract", detail=방식 이름·버전)
    - 모든 산란체가 창 밖: on_all_outside="error"면 SignalError, "continue"면 SCATTERERS_OUTSIDE_WINDOW 경고 후 0 raw
    - 산란체 0개 + 잡음 off: raw = 0, EMPTY_SCENE 경고(IF-03에서 이미 기록되어 있으면 중복 기록 안 함)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_raw_echo_radar_equation.py::test_synthesize_echo_rejects_contract_violation
      - tests/unit/test_raw_echo_radar_equation.py::test_synthesize_echo_all_outside_policy
    Chain Verification:
      - tests/integration/test_raw_to_range_compression_integration.py::test_point_target_raw_compresses_to_predicted_peak
      - tests/e2e/test_fast_mode_e2e.py::test_fast_mode_produces_rc_slc_without_raw
      - tests/integration/test_parallel_determinism_integration.py::test_raw_bit_identical_for_workers_1_and_8
      - tests/integration/test_parallel_determinism_integration.py::test_full_chain_raw_and_slc_identical_for_workers_1_and_8
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-13
- Parent IF: IF-04
- Goal: 양방향 안테나 이득이 문턱값보다 낮은 펄스-산란체 쌍을 제외하는 마스크를 만든다
- I/O Contract:
    Input:
      - G: ndarray float64, [k, n_c]; G0: float64, > 0
      - gate_db: float64 ≤ 0 | None (기본 None, 게이트 없음)
    Output:
      - keep_mask: ndarray bool, [k, n_c]
      - n_gated: int, ≥ 0, 제외한 쌍 수
- Algorithm Summary:
    keep = (G/G0)² ≥ 10^(gate_db/10)입니다. gate_db = None이면 전부 True이고 n_gated = 0입니다.
- Edge Cases:
    - gate_db > 0: ConfigError(key="synthesis.gate_db", violated_rule="gate_must_be_nonpositive")
    - G = 0(영점·뒤쪽): gate가 None이 아니면 항상 제외
    - gate_db = −inf: None과 같게 처리(전부 유지)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_antenna_gain.py::test_gate_threshold_two_way
      - tests/unit/test_antenna_gain.py::test_gate_none_keeps_all
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-14
- Parent IF: IF-04
- Goal: 펄스 블록 × 산란체 청크 단위로 기하·exact 지연·이득·aspect·진폭·게이트·수신창 판정을 묶어 기여 쌍 스트림을 만든다
- I/O Contract:
    Input:
      - platform_state: PlatformState; scatterers: Scatterers
      - radar: (Pt_w, L_a_m, H_a_m, loss_db, f_c_hz, look_angle_rad, look_side)
      - t_axis: (t_win_s, f_s_hz, n_fast); pulse_width_s: float64; gate_db: float64 | None
      - pulse_block: int ≥ 1; chunk: int, ≤ 2²⁰(processing.scatterer_chunk = None이면 작업자 1은 4096(캐시 크기에 맞춤), 작업자 2 이상은 16384. 4096 크기 임시 배열을 여러 스레드가 할당·해제하면 Windows 힙이 단편화돼 같은 프로세스의 실행이 점점 느려졌습니다(2026-12-03)); workers: int ≥ 1(구현 반영 2026-12-01)
    Output:
      - contributions: PulseContributionSource, iter_blocks()가 PulseContributions(k slice, scat_index int64 [m], pulse_index int64 [m], amp_sqrt_w, tau0_s, tau_rate, phase0_rad float64 [m])를 펄스 블록 → 청크 오름차순으로 산출, 누적 n_outside_window·n_gated
- Algorithm Summary:
    블록·청크마다 UF-04-03 → 04 → 05(exact) → 06 → 13 → 07 → 08을 차례로 계산하고(04·05는 p − x를 한 번만 계산해 공유), [τ0 − tp/2, τ0 + tp/2]가 수신창과 겹치는 쌍만 남깁니다.
    청크 결과는 정렬 없이 펄스별 개수로 (펄스, 산란체) 순서에 배치합니다(M4). 순서와 값은 청크 크기·작업자 수와 무관하게 결정적이며, map_blocks는 고정 8펄스 작업을 스레드 workers개로 나눠 실행하고 결과·계수를 펄스 순으로 합칩니다(구현 반영 2026-12-01).
- Edge Cases:
    - 산란체 0개: 빈 PulseContributions만 산출, 오류 아님
    - 기여 쌍이 블록당 메모리 상한 초과: chunk를 절반으로 줄여 재시도, 최소 1024에서도 초과면 SignalError(detail="contribution block too large")
    - 수신창과 일부만 겹치는 쌍: 유지(방식이 창 안 표본만 씀), 완전히 밖이면 n_outside_window에 계수
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_raw_echo_radar_equation.py::test_contributions_deterministic_order
      - tests/unit/test_raw_echo_radar_equation.py::test_contributions_window_and_gate_counts
      - tests/unit/test_raw_echo_radar_equation.py::test_contributions_identical_for_any_chunking
      - tests/unit/test_raw_echo_radar_equation.py::test_scatterer_chunk_default_follows_worker_count
      - tests/unit/test_raw_echo_radar_equation.py::test_map_blocks_independent_of_worker_count_and_workers_resolved_within_budget
    Chain Verification:
      - tests/integration/test_aspect_coupling_integration.py::test_per_pulse_aspect_through_contributions
      - tests/e2e/test_rotation_invariance_e2e.py::test_scene_and_heading_rotation_invariance
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-15
- Parent IF: IF-04
- Goal: 기본 합성 방식 "impulse_fft"로 복소 임펄스 배치와 파형 스펙트럼 곱으로 잡음 없는 raw를 기록한다
- I/O Contract:
    Input:
      - request: SynthesisRequest (params: engine ∈ {builtin, finufft} 기본 builtin, taps int ∈ [8, 128] 기본 12, oversample int ∈ [2, 8] 기본 2, kaiser_beta float 기본 10.0, nufft_tol float ∈ [1e-14, 1e-6] 기본 1e-9(engine=finufft), max_intrapulse_phase_rad float 기본 0.01, taylor_order int ∈ [0, 2] 기본 1)
      - out: ndarray complex64 쓰기 뷰, √W, [K, n_fast]
    Output:
      - report: SynthesisReport, diagnostics {"method": "impulse_fft", "doppler_bins": int, "kernel": params}
- Algorithm Summary:
    펄스마다 과표본 격자(f_s·oversample) 위에 쌍별 복소 가중 A·exp(−j2πf_cτ0 + jφ0)를 Kaiser 창 sinc 분수 지연 커널(taps)로 τ0 위치에 배치합니다. 이 배치와 FFT는 type-1 NUFFT Σ w_i·exp(−j2πfτ0_i)와 같은 계산이므로, engine=finufft이면 FINUFFT(CPU)·cuFINUFFT(GPU)를 tol로 호출해 같은 스펙트럼을 얻습니다. 파형 스펙트럼은 UF-04-01의 S(f)·H_rx(f)를 씁니다.
    τ̇로 생기는 펄스 내 도플러 f_d = −f_c·τ̇는 위상 오차가 max_intrapulse_phase 이하가 되도록 도플러 묶음으로 나눕니다. 묶음마다 FFT → 도플러 이동 파형 스펙트럼 곱 → IFFT를 하고, 합산·다운샘플해 out[k]에 씁니다. 구현 반영(2026-12-01): 묶음 중심과의 잔여 도플러 δ는 Taylor 전개 Σ_{m ≤ taylor_order} w·(j2πδ)^m/m!·M_m(f)로 보정합니다(M_m은 UF-04-01 모멘트 스펙트럼). taylor_order 0은 넓은 방위 장면에서 대역 내 오차 −67.9 dB로 적합성 기준을 못 넘으므로 기본은 1입니다.
    펄스 내 시간 축척 1/(1+τ̇)의 1차 포락선 항 −2jπκτ̇·w·M_2(f)는 (πκtp²/2)·max|τ̇| > 1e-4 rad일 때만 차수와 무관하게 더합니다. 가중 배치는 미리 표로 만든 Kaiser-sinc 커널(`kernels.py`, 정확 커널과의 오차 ≤ 1e-7)로 8192쌍씩 나눠(캐시 블로킹) 하고, 커널의 연속 푸리에 변환으로 나눠(deconvolution) 커널 형상을 제거합니다. 펄스 작업은 UF-04-14 map_blocks로 병렬 실행하고, backend=gpu면 같은 식 전체를 CuPy float64로 장치에서 계산하고, 배치는 펄스·가중 집합별 2의 거듭제곱 척도의 int64 두 워드 고정소수점 원자적 덧셈이라 실행 간 비트 동일합니다(CPU 대비 상대오차 ~1e-10)(구현 반영 2026-12-01).
- Edge Cases:
    - taps·oversample이 범위 밖: ConfigError(key="synthesis.params.<k>", violated_rule="out_of_range")
    - 도플러 묶음 수 > 64(극단 기하): SignalError(detail="too many doppler bins; use direct"), 조용히 정확도를 낮추지 않음
    - 임펄스가 과표본 격자 끝에서 커널 일부가 잘림: 창 밖 부분만 버림(direct와 같은 끝 규칙)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_single_scatterer_error_vs_bandlimited_direct_below_minus60db
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_builtin_and_finufft_engines_agree
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_doppler_binning_bounds_phase_error
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_params_out_of_range_rejected
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_path_matches_cpu_with_gate_aspect_and_doppler_bins
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_raw_bit_identical_over_five_runs
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-16
- Parent IF: IF-04
- Goal: 등록된 합성 방식 하나를 기준 방식 direct와 같은 입력으로 대조해 방식 적합성을 판정한다
- I/O Contract:
    Input:
      - synthesizer: RawSynthesizer (검사 대상, direct 제외), params: dict
      - scene_set: list[ConformanceScene], ConformanceScene = (validated_config: ValidatedConfig, platform_state: PlatformState, scatterers: Scatterers), BANDSET × GEOM0 × {점표적 1개 + 무작위 분포 산란체 400개} = 3개 + 넓은 방위 X 장면 1개(64펄스, tp 4 µs, 산란체 200개를 방위 ±8°·거리 ±8셀에 분포, 펄스 내 도플러 차수 판별용)(구현 반영 2026-12-01), gate_db = None, 잡음 off, 고정 seed
    Output:
      - conformance_report: dict(json), 장면별 raw 오차 에너지 dB, 정합필터 후 대역 내 오차 에너지 dB, 점표적 피크 위상 차 rad·시각 차 표본, REQ-003 세 Acceptance 결과, CPU 비트 재현 여부, 난수 미사용 여부, (GPU 있으면) GPU 상대오차, 판정 PASS/FAIL
- Algorithm Summary:
    같은 SynthesisRequest로 대상 방식과 direct(os_factor = 16)를 실행해 ‖Δ‖²/‖raw_direct‖² ≤ −60 dB와, 정합필터 후 |f| ≤ B/2 대역 내 오차 에너지 ≤ −70 dB를 판정합니다. 두 raw를 같은 정합필터로 압축해 피크 위상(≤ 0.01 rad)·시각(≤ 0.01 표본)을 비교합니다.
    같은 입력 2회 실행 비트 일치, 전역 난수 상태 불변, GPU 지원 시 상대오차 ≤ 1e-4를 함께 확인합니다.
- Edge Cases:
    - 대상이 direct 자신: 판정 생략, report에 "reference" 표시
    - GPU 없음: GPU 항목은 skip으로 보고하고 PASS 집계에서 제외
    - 방식이 예외를 냄: FAIL로 기록하고 예외 요약 포함(시험 실패)
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/conformance/test_raw_synthesizer.py::test_registered_synthesizer_conforms_to_direct
      - tests/conformance/test_raw_synthesizer.py::test_wide_azimuth_scene_discriminates_intrapulse_doppler_order
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

## IF-05 — SAR 결상 (거리 압축 → 백프로젝션)

- UF-ID: UF-05-01
- Parent IF: IF-05
- Goal: 주파수 영역 거리 윈도우를 만들고 확폭 계수와 SNR 손실을 수치로 구한다
- I/O Contract:
    Input:
      - window: WindowSpec, kind ∈ {uniform, hamming, taylor(nbar int ≥ 2, sll_db ∈ [−60, −20])}
      - bandwidth_hz: float64, Hz; f_s_hz: float64, Hz; n_fft: int, ≥ n_fast + N_rep − 1
    Output:
      - W_f: ndarray float64, [n_fft], FFT 순서, 대역 |f| ≤ B/2에서 윈도우 값, 밖은 0
      - broadening: float64, ≥ 1 (IRW_w / IRW_uniform)
      - loss_db: float64, ≤ 0, 10·log10((ΣW)²/(N_b·ΣW²)), coherent_gain: float64 = mean_band(W)
- Algorithm Summary:
    f = fftfreq(n_fft, 1/f_s)에서 x = (f + B/2)/B ∈ [0, 1]인 대역 안에만 값을 둡니다. hamming은 0.54 − 0.46cos(2πx), taylor는 표준 Taylor 계수 급수입니다.
    확폭 계수는 W_f의 역 FFT를 64배 영채움해 −3 dB 폭을 uniform과 비교해 수치로 구합니다. 표 상수를 쓰지 않습니다.
- Edge Cases:
    - 대역 안 표본 수 < 16: ImagingError(detail="too few in-band bins")
    - B > f_s: ImagingError(detail="bandwidth exceeds sampling rate")(IF-01 통과 후 방어)
    - taylor nbar < 2A²+0.5: 경고는 IF-01이 이미 냈으므로 여기서는 그대로 생성
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_range_compression.py::test_window_zero_out_of_band
      - tests/unit/test_range_compression.py::test_window_broadening_numeric_vs_literature
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-02
- Parent IF: IF-05
- Goal: raw 펄스 블록을 FFT 정합필터와 거리 윈도우로 압축한다
- I/O Contract:
    Input:
      - raw_block: ndarray complex64, √W, [k, n_fast]
      - S_rx: ndarray complex128, [n_fft], waveform.spectrum(n_fft) = S(f)·H_rx(f) (f_s로 바로 표본화한 replica의 FFT가 아님); N_rep: int; W_f: ndarray float64, [n_fft]; t_win_s: float64, s
    Output:
      - rc_block: ndarray complex128, [k, N_rc = n_fast + N_rep − 1], 선형 상관 전 구간
      - rc_axis: (t0_s = t_win − (N_rep−1)/(2f_s), f_s_hz, N_rc), 표본 ℓ의 지연 = t0 + ℓ/f_s
      - range_gain: RangeGain, peak_gain = Σ|S_rx(f)|²W(f)/n_fft, noise_gain = Σ|S_rx(f)|²W(f)²/n_fft, broadening, loss_db, convention="matched_filter_fft_rx"
- Algorithm Summary:
    rc = IFFT(FFT(raw, n_fft)·conj(S_rx)·W_f)의 앞 N_rc 표본입니다. 정합 기준은 raw와 같은 수신기 필터를 거친 대역 제한 스펙트럼이고(A10), 지연 축은 replica 중심 정렬로 정의합니다.
    n_fft는 ≥ n_fast + N_rep − 1인 5-smooth 정수입니다(순환 겹침 없음).
- Edge Cases:
    - n_fft < n_fast + N_rep − 1: ImagingError(detail="circular wrap risk")
    - raw 행이 모두 0: rc 0, 오류 아님
    - 창 끝 근처 점표적: 반대쪽 끝 10% 구간 전력 ≤ −80 dB(REQ-005), 시험으로 확인
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_range_compression.py::test_compression_pslr_irw_per_window
      - tests/unit/test_range_compression.py::test_no_circular_wrap_minus80db
      - tests/unit/test_range_compression.py::test_rc_axis_peak_at_echo_delay
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-03
- Parent IF: IF-05
- Goal: 압축 신호를 FFT 영채움으로 대역 제한 업샘플한다
- I/O Contract:
    Input:
      - rc_block: ndarray complex128, [k, N_rc]
      - rc_axis: (t0_s, f_s_hz, N_rc)
      - factor: int, ≥ 8
      - xp: numpy | cupy (기본 numpy; GPU 경로는 같은 연산을 장치 배열로 수행, 2026-12-01 추가)
    Output:
      - rc_up: ndarray complex128, [k, factor·N_rc] (xp=cupy이면 장치 배열)
      - up_axis: (t0_s, factor·f_s_hz, factor·N_rc), 원 표본 위치에서 값이 일치
- Algorithm Summary:
    축 방향 FFT 후 양·음 주파수 사이에 0을 삽입합니다. 짝수 길이면 Nyquist 빈을 반씩 나눕니다. IFFT 후 factor를 곱해 진폭을 보존합니다.
- Edge Cases:
    - factor < 8: ImagingError(detail="upsample factor below 8")
    - N_rc = 1: 상수 신호로 확장(정의된 동작)
    - 메모리 부족: MemoryError를 감싸지 않고 전파(블록 크기는 호출자 UF-05-08이 정함)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_range_interpolation.py::test_upsample_preserves_original_samples
      - tests/unit/test_range_interpolation.py::test_upsample_bandlimited_tone_exact
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-04
- Parent IF: IF-05
- Goal: config의 격자 명세로 등간격 BP 격자와 화소 타일 분할을 만든다
- I/O Contract:
    Input:
      - grid_spec: dict (origin_m float64 [2], spacing_m float64 [2] > 0, size int [2] ≥ 2, z_m float64 | ndarray [Ny, Nx])
      - frame: EnuFrame; tile_pixels: int, ≥ 1024
    Output:
      - grid: BPGrid, x_m float64 [Nx], y_m float64 [Ny], z_m
      - tiles: list[tuple[slice, slice]], 행 우선 고정 순서, 전체 격자를 겹침 없이 덮음
      - grid.tile_xyz(tile) → pix_xyz_m: ndarray float64, m, [n_pix, 3] ENU, 행 우선 (UF-05-05·07이 받는 화소 좌표의 유일한 생성 경로)
- Algorithm Summary:
    x_i = origin_x + i·dx, y_j = origin_y + j·dy를 직접 계산합니다. tile_pixels 이하가 되도록 행 블록으로 나눕니다.
- Edge Cases:
    - z 지도 shape ≠ [Ny, Nx]: ImagingError(detail="z map shape mismatch")
    - 2 × 2 최소 격자: 타일 1개
    - 간격이 해상도/2 초과(IF-01 우회 호출): ImagingError(detail="grid undersampled")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_bp_grid.py::test_grid_axes_exact
      - tests/unit/test_bp_grid.py::test_tiles_cover_grid_without_overlap
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-05
- Parent IF: IF-05
- Goal: 펄스-화소 aspect 각으로 방위 윈도우 가중치를 계산한다 (IF-06 재사용)
- I/O Contract:
    Input:
      - pos_m: ndarray float64, m, [k, 3]; u_along: ndarray float64, [k, 3]
      - pix_xyz_m: ndarray float64, m, [n_pix, 3]
      - az_window: WindowSpec; processed_aperture_rad: float64, rad, (0, π/2)
    Output:
      - w: ndarray float64, [k, n_pix], ∈ [0, 1], 처리 개구 밖 0
- Algorithm Summary:
    d = (x − p_k)/‖·‖, ψ = asin(d·u_along)(squint)입니다. |ψ| ≤ Ψ/2이면 w = window(ψ/Ψ + 1/2), 밖이면 0입니다. uniform은 개구 안에서 1입니다.
- Edge Cases:
    - |d·u_along| > 1(반올림): [−1, 1]로 클립 후 asin
    - Ψ가 θ_az보다 큼: 허용(빔 밖 펄스도 가중), 이론 IRW 계산은 L_eff = min(...)으로 처리
    - n_pix = 0: [k, 0] 반환
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_azimuth_weights.py::test_weights_zero_outside_aperture
      - tests/unit/test_azimuth_weights.py::test_hamming_weights_profile
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-06
- Parent IF: IF-05
- Goal: 업샘플 거리선에서 임의 지연의 값을 해상도 셀 단위 지원 폭의 창 sinc로 보간한다
- I/O Contract:
    Input:
      - line: ndarray complex128, [N_up]; up_axis: (t0_s, f_up_hz, N_up)
      - query_tau_s: ndarray float64, s, [n_pix]
      - half_width_cells: float64, 해상도 단위, 기본 1.0, ∈ [0.5, 8]; bandwidth_hz: float64
    Output:
      - values: ndarray complex128, [n_pix], 축 밖 질의는 0
- Algorithm Summary:
    반폭 탭 수 h = ceil(half_width_cells·f_up/B)로 정해 해상도 단위를 표본 수로 바꿉니다. Kaiser 창 sinc 가중합으로 보간하고, 가중합을 1로 정규화합니다.
- Edge Cases:
    - 질의가 축 끝에서 h 이내: 존재하는 탭만 사용하되 정규화하지 않고 0 패딩(창 밖 = 0 신호)
    - NaN 질의: ImagingError(detail="non-finite delay query")
    - half_width_cells 범위 밖: ConfigError(key="processing.interp_half_width_cells", violated_rule="out_of_range")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_range_interpolation.py::test_interp_error_below_minus50db_on_bandlimited_signal
      - tests/unit/test_range_interpolation.py::test_interp_support_defined_in_resolution_cells
      - tests/unit/test_range_interpolation.py::test_interp_out_of_axis_zero
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-07
- Parent IF: IF-05
- Goal: 펄스 블록 하나를 화소 타일에 시간영역 백프로젝션해 누적한다
- I/O Contract:
    Input:
      - rc_up: ndarray complex128, [k, N_up]; up_axis
      - pos_m, vel_mps: ndarray float64, [k, 3]; pix_xyz_m: ndarray float64, m, [n_pix, 3]
      - processing_delay_model: str, ∈ {stop_and_go, exact}; f_c_hz: float64; chirp_rate: float64, Hz/s | None (fast rc 입력이면 None)
      - w: ndarray float64, [k, n_pix]; acc: ndarray complex128, [n_pix] (누적 대상, 제자리 갱신)
    Output:
      - acc: ndarray complex128, [n_pix], acc + Σ_k w·interp(rc_k, τ_q)·exp(+j2πf_c·τ0)
- Algorithm Summary:
    펄스 오름차순으로 UF-04-05로 τ0(·τ̇)를 구합니다. 질의 지연 τ_q는 stop_and_go면 τ0이고, exact면 τ0 + f_c·τ̇/κ(LFM 거리-도플러 결합 이동)입니다.
    UF-05-06으로 보간한 값에 exp(+j2πf_c·τ0)·w를 곱해 acc에 더합니다. GPU 경로(`imaging/bp_gpu.py`, 2026-12-01 구현)는 UF-05-05·04-05·05-06·05-07을 하나로 융합한 float64 커널입니다. 스레드 하나가 화소 하나를 맡아 펄스 오름차순으로 자기 누산기에 더하므로(원자적 연산 없음), 실행 간·펄스 블록 크기 간 결과가 비트 동일합니다.
- Edge Cases:
    - w = 0인 화소: 계산 생략(결과 동일)
    - acc dtype이 complex128이 아님: ImagingError(detail="accumulator must be complex128")
    - 비유한 누적값: ImagingError(detail="non-finite accumulation", 펄스 인덱스)
    - fast 모드 rc 입력(LFM 결합 없음): exact 모델이어도 결합 이동 0, τ_q = τ0
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_backprojection.py::test_single_pulse_bp_matches_direct_formula
      - tests/unit/test_backprojection.py::test_exact_model_range_doppler_shift
      - tests/unit/test_backprojection.py::test_pulse_order_accumulation_deterministic
      - tests/unit/test_backprojection_gpu.py::test_gpu_form_slc_matches_cpu (GPU 커널 = CPU 식, 상대오차 ≤ 1e-9; GPU 없으면 skip, 통과로 세지 않음)
      - tests/unit/test_backprojection_gpu.py::test_gpu_form_slc_bit_identical_across_runs_and_pulse_blocks
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-08
- Parent IF: IF-05
- Goal: kind 분기·펄스 블록 × 타일 스트리밍으로 거리 압축과 BP를 조립해 SLCImage를 만드는 IF-05 공개 진입점을 제공한다
- I/O Contract:
    Input:
      - echo: EchoData; platform_state: PlatformState; validated_config: ValidatedConfig
      - backend: BackendHandle; array_store: ArrayStore
    Output:
      - slc_image: SLCImage, slc = ArrayStore complex64 [Ny, Nx], grid, range_gain, az_window, upsample, processing_delay_model, delay_budget, bp_backend ∈ {cpu, gpu}
- Algorithm Summary:
    격자와 지연 모델(UF-05-09)을 먼저 정합니다. 펄스 블록마다 raw면 UF-05-01·02로 압축하고 rc면 그대로 씁니다. UF-05-03으로 업샘플한 뒤 타일마다 UF-05-05·07로 누적합니다.
    타일 누산기는 complex128입니다. 모든 펄스를 마친 타일은 complex64로 slc에 씁니다.
    kind=raw이고 output.products에 "rc"가 있으면 truth 압축 결과 rc를 ArrayStore에 함께 기록합니다(구현 반영 2026-12-01). backend.kind=gpu이면 압축·업샘플·BP를 장치에서 수행하고(UF-05-07 GPU 경로) bp_backend="gpu"로 표시합니다. 격자·지연 모델·커버 검사·이득 계산은 두 경로가 공유합니다(2026-12-01). CPU 경로는 펄스 블록마다 타일(서로 겹치지 않는 행 묶음)을 processing.workers 스레드(None이면 min(코어 수, 8))에 나눕니다. 각 타일은 여전히 펄스 블록 오름차순으로 자기 행에 더하므로 결과는 스레드 수와 무관하게 비트 동일합니다(2026-12-03).
- Edge Cases:
    - kind=raw인데 waveform 없음, kind=rc인데 rc_gain 없음: ImagingError
    - 격자가 수신창 커버 밖(실궤적 재검사 우회): ImagingError(detail=벗어난 경사거리 범위)
    - 블록 크기를 바꿔도 결과가 일괄 처리 대비 상대오차 ≤ 1e-6이어야 함: 블록 크기만 다른 두 실행을 시험으로 비교
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_backprojection.py::test_form_slc_rejects_inconsistent_echo
      - tests/unit/test_backprojection.py::test_form_slc_block_size_invariance
      - tests/unit/test_backprojection.py::test_form_slc_threads_over_tiles_bit_identical
      - tests/unit/test_backprojection.py::test_form_slc_uses_worker_threads
    Chain Verification:
      - tests/integration/test_rc_to_bp_integration.py::test_bp_vs_direct_reference_minus40db
      - tests/integration/test_waveform_matched_filter_integration.py::test_matched_filter_psf_per_window
      - tests/e2e/test_point_target_chain_e2e.py::test_point_target_timing_phase_power_and_geolocation
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-09
- Parent IF: IF-05
- Goal: stop-and-go 결상의 근사 예산을 추정해 결상 지연 모델을 고른다
- I/O Contract:
    Input:
      - platform_state: PlatformState; grid: BPGrid
      - derived: DerivedQuantities (λ, B, κ, 해상도 단위, processed_aperture_rad)
    Output:
      - processing_delay_model: str, ∈ {stop_and_go, exact}
      - delay_budget: (residual_rad float64 ≥ 0, shift_px float64 ≥ 0, coupling_shift_px float64 ≥ 0)
- Algorithm Summary:
    격자 꼭짓점·중심 5점에서 처리 개구 안 펄스마다 UF-04-05로 exact와 stop-and-go τ를 구합니다. 위상차 2πf_c·Δτ에 최소제곱으로 상수·선형항을 맞춰 잔차 최대값과 선형항의 방위 이동을 구합니다.
    거리-도플러 결합 이동 f_c·τ̇/κ도 화소 단위로 함께 구합니다. 잔차 > π/8, 이동 > 0.1 px, 결합 이동 > 0.1 px 중 하나라도 해당하면 exact를 고르고 DELAY_MODEL_EXACT 경고를 냅니다.
    화소 단위 환산에는 격자 간격 중 작은 쪽을 씁니다. 비행 방향이 격자 축과 어긋날 때 보수적인 값이 됩니다(구현 반영 2026-12-01).
- Edge Cases:
    - 처리 개구 안 펄스 < 3(최소제곱 불가): exact를 고르고 detail에 사유 기록
    - config가 결상 지연 모델을 명시(processing.delay_model): 명시값을 쓰되 stop_and_go 명시 + 예산 초과면 ConfigError(violated_rule="stop_and_go_budget_exceeded")
    - 정지 플랫폼(v = 0): 예산 0, stop_and_go
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/integration/test_geolocation_integration.py::test_delay_model_selection_matches_reference_budget
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

## IF-06 — 방사 보정과 지리좌표 부여

> 보정 규약: K_g(x)는 점표적 σ = 1 m²의 영상 적분 에너지 ∫|slc|²dA(지상 격자 면적)입니다. 분포면에서는 E|slc|² = σ⁰·K_g입니다. cal_map = K_g·sinθ_i이고 β⁰ = |slc|²/cal_map, σ⁰ = β⁰·sinθ_i = |slc|²/K_g입니다.

- UF-ID: UF-06-01
- Parent IF: IF-06
- Goal: 화소마다 합성개구 중심 기준 국소 입사각을 계산한다
- I/O Contract:
    Input:
      - grid: BPGrid (x_m [Nx], y_m [Ny], z_m)
      - platform_state: PlatformState
      - backend: BackendHandle | None (gpu: 화소당 CUDA 스레드); workers: int ≥ 1 (CPU 행 타일 스레드)(2026-12-03)
    Output:
      - incidence_rad: ndarray float32, rad, [Ny, Nx], ∈ (0, π/2)
- Algorithm Summary:
    화소마다 최근접 거리 펄스(최소 경사거리, zero-Doppler 근사)를 찾습니다. 지면 법선 n̂ = ẑ(1단계 평면)과 화소→플랫폼 단위벡터 사이 각 θ_i = acos(n̂·û)를 구합니다. CPU는 행 타일 단위(스레드 가능), GPU는 화소당 스레드가 펄스 오름차순으로 첫 최솟값을 찾습니다.
- Edge Cases:
    - θ_i ≤ 0 또는 ≥ π/2(플랫폼이 지면 아래·수평): CalibrationError(detail=화소 범위)
    - z 지도 입력: 1단계는 법선을 ẑ로 고정하고 기울기 무시(가정), 메타데이터에 "flat_normal" 기록
    - 최근접 펄스가 궤적 끝(개구가 잘림): 그대로 계산하고 truncated_aperture_pixels 개수를 cal_derivation에 기록
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_radiometric_calibration.py::test_incidence_matches_geometry_45deg
      - tests/unit/test_radiometric_calibration.py::test_incidence_rejects_invalid_geometry
      - tests/unit/test_radiometric_calibration.py::test_kg_and_incidence_threads_are_bit_identical
      - tests/unit/test_calibration_gpu.py::test_gpu_incidence_and_kg_match_cpu
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-06-02
- Parent IF: IF-06
- Goal: 처리 사슬 이득에서 화소별 보정 지도 cal_map을 해석적으로 도출한다
- I/O Contract:
    Input:
      - validated_config: ValidatedConfig (Pt, L_a, H_a, loss_db, λ, B, f_s, upsample, interp 커널)
      - platform_state: PlatformState; grid: BPGrid; incidence_rad: float32 [Ny, Nx]
      - range_gain: RangeGain; az_window: WindowSpec; processed_aperture_rad: float64
    Output:
      - cal_map: ndarray float64, [Ny, Nx], > 0 (β⁰ = |slc|²/cal_map)
      - cal_derivation: dict, 식 문자열, 항별 수치(Pt, G0, λ, 압축 이득, 윈도우 손실, 결합점 간격, 보간 오차 추정)
- Algorithm Summary:
    지상 공간주파수 영역 Parseval로 K_g(x) = Σ_k w_k²·P_k·c²/(4·sin²θ_k·Δψ_k)·∫G(f)²·|H_i(f)|²/(f_c + f) df를 구합니다(구현 반영 2026-12-01). 유도는 docs/calibration_derivation.md에 있습니다. P_k는 단위 σ 수신전력(UF-04-06·08 식), G(f)는 RangeGain.spectrum_density(압축·윈도우를 반영한 거리 스펙트럼 밀도, RangeGain의 선택 필드), H_i는 BP 거리 보간기의 주파수 응답(분수 위치 평균), sinθ_k = |û_h,k|, Δψ_k는 펄스 간 aspect 각 간격, w_k는 UF-05-05 가중입니다.
    결합점 격자(기본 32 화소)에서 계산해 이중 3차 보간(축별 차수 min(3, 결합점 수 − 1))하고, 보간 오차 ≤ 0.01 dB를 확인합니다. K_g는 CPU에서 펄스 × 점 ≤ 2²¹/스레드 수 쌍씩 점 묶음으로(스레드 가능), GPU에서 점당 CUDA 스레드가 펄스 오름차순으로 계산합니다(점별 합은 묶음·스레드와 무관, 2026-12-03). cal_map = K_g·sinθ_i입니다.
- Edge Cases:
    - 어떤 화소에서 Σ_k w_k² = 0(처리 개구 밖 화소): CalibrationError(detail="pixel outside processed aperture", 화소 범위)
    - 결합점 보간 오차 > 0.01 dB: 결합점 간격을 절반으로 줄여 재계산, 4 화소에서도 초과면 화소별 직접 계산(균일 윈도우는 개구에 드나드는 펄스 때문에 K_g에 약 0.03 dB 잔물결이 있어 대개 화소별 계산으로 감). 화소별 계산도 점 묶음으로 하므로 메모리는 화소 수와 무관합니다
    - 한 축의 결합점이 4개 미만(좁은 격자): 그 축의 스플라인 차수를 결합점 수 − 1로 낮춤
    - 비유한·≤ 0 결과: CalibrationError
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_radiometric_calibration.py::test_calibration_map_on_grid_with_few_tie_columns (guard-rail: 좁은 격자)
      - tests/unit/test_radiometric_calibration.py::test_kg_at_points_chunking_is_bit_identical (guard-rail: 묶음 크기 불변)
    Chain Verification:
      - tests/e2e/test_radiometry_bandset_e2e.py::test_point_rcs_and_sigma0_within_0p5db_all_bands
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-06-03
- Parent IF: IF-06
- Goal: SLC와 보정 지도·입사각으로 β⁰·σ⁰ dB 영상을 만든다
- I/O Contract:
    Input:
      - slc: ndarray complex64, [Ny, Nx]
      - cal_map: ndarray float64, [Ny, Nx], > 0; incidence_rad: ndarray float32, [Ny, Nx]
    Output:
      - beta0_db: ndarray float32, dB, [Ny, Nx], ≥ −200
      - sigma0_db: ndarray float32, dB, [Ny, Nx], ≥ −200
      - n_floored: int, ≥ 0
- Algorithm Summary:
    β⁰ = |slc|²/cal_map, σ⁰ = β⁰·sinθ_i를 float64로 계산하고 10·log10을 취합니다. −200 dB 미만(0 포함)은 −200으로 하한하고 개수를 셉니다. 저장은 float32입니다.
- Edge Cases:
    - shape 불일치: CalibrationError(detail="shape mismatch slc/cal_map/incidence")
    - slc에 NaN·Inf: CalibrationError(detail="non-finite slc")
    - 전 화소 0(잡음 off, 빈 장면): 전 화소 −200 dB, n_floored = Ny·Nx, 경고는 UF-06-05가 기록
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_radiometric_calibration.py::test_beta0_sigma0_formula
      - tests/unit/test_radiometric_calibration.py::test_db_floor_counted
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-06-04
- Parent IF: IF-06
- Goal: ENU 좌표와 WGS84 측지좌표를 근사 없이 양방향 변환한다
- I/O Contract:
    Input:
      - coords: ndarray float64, [n, 3], ENU m 또는 (lat_deg, lon_deg, h_m)
      - frame: EnuFrame (lat0_deg ∈ [−90, 90], lon0_deg, h0_m)
      - direction: str, ∈ {to_geodetic, to_enu}
    Output:
      - converted: ndarray float64, [n, 3], 반대 좌표계
- Algorithm Summary:
    ENU→ECEF는 원점 ECEF + 회전 R(lat0, lon0)ᵀ·enu이고, ECEF→측지좌표는 Bowring 초기값의 반복법(|Δh| ≤ 1e-6 m)입니다. 역방향은 측지좌표→ECEF(닫힌식) → 회전입니다. WGS84 상수를 씁니다.
- Edge Cases:
    - 극점 근처(|lat| > 89.9°): 경도 특이점 처리, 수렴 확인 후 반환
    - 반복 20회 내 미수렴: CalibrationError(detail="geodetic iteration did not converge")
    - n = 0: [0, 3] 반환
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_geodesy.py::test_enu_wgs84_round_trip_below_1mm
      - tests/unit/test_geodesy.py::test_known_reference_points
      - tests/unit/test_geodesy.py::test_polar_origin
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-06-05
- Parent IF: IF-06
- Goal: 입사각·보정 지도·dB 영상·결합점 지리좌표를 조립해 CalibratedImage를 만드는 IF-06 공개 진입점을 제공한다
- I/O Contract:
    Input:
      - slc_image: SLCImage; platform_state: PlatformState; validated_config: ValidatedConfig; array_store: ArrayStore
      - backend: BackendHandle | None, 없으면 CPU(2026-12-03). CPU 스레드 수 = processing.workers(None이면 min(코어 수, 8))
    Output:
      - calibrated: CalibratedImage, beta0_db·sigma0_db(ArrayStore float32 [Ny, Nx]), incidence_rad, cal_map, cal_derivation, geo: GeoGrid(tie_step_px = 32, lat/lon/h float64 [⌈Ny/32⌉+1, ⌈Nx/32⌉+1])
- Algorithm Summary:
    UF-06-01 → 02 → 03을 호출하고, 결합점 ENU 좌표를 UF-06-04로 변환해 GeoGrid를 만듭니다. n_floored > 0이면 DB_FLOOR_APPLIED 경고를 냅니다. backend=gpu이면 UF-06-01과 K_g를 GPU에서 계산하고 cal_derivation.calibration_backend에 기록합니다.
- Edge Cases:
    - 격자가 결합점 간격보다 작음(2 × 2): 꼭짓점 4개만 결합점으로 사용
    - 하위 UF의 CalibrationError: 그대로 전파, 부분 산출물은 IF-09가 정리
    - fast 모드 SLC: 같은 방식으로 보정(range_gain convention="fast_ideal"이 이득을 반영)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_radiometric_calibration.py::test_assemble_geo_tie_points_shape
      - tests/unit/test_radiometric_calibration.py::test_assemble_warns_on_floor
      - tests/unit/test_calibration_gpu.py::test_gpu_calibrate_slc_matches_cpu_and_is_bit_identical_across_runs
      - tests/unit/test_calibration_gpu.py::test_cpu_backend_handle_is_the_default
    Chain Verification:
      - tests/integration/test_slc_to_sigma0_integration.py::test_uniform_surface_sigma0_minus10db
      - tests/integration/test_noise_nesz_integration.py::test_noise_only_scene_nesz_matches_prediction
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

## IF-07 — 산출물과 메타데이터 기록

- UF-ID: UF-07-01
- Parent IF: IF-07
- Goal: 실행 추적에서 실제로 실행된 모듈이 선언한 가정만 모아 model_assumptions를 만든다
- I/O Contract:
    Input:
      - execution_trace: ExecutionTrace (module_ids: list[str] 호출 순서, flags: dict — mode, noise_enabled, range_window, range_compression, receiver_filter, synthesis_method, synthesis_engine, processing_delay_model, declared_assumptions: dict[module_id → tuple[str]])
    Output:
      - model_assumptions: dict[str, str], 키 정렬, 값은 실행 플래그와 선언 가정에서 생성한 문장
- Algorithm Summary:
    flags 항목을 고정 규칙 표로 문장화합니다(예: noise → "thermal noise k·T0·F·f_s" 또는 "noise disabled"). 호출된 모듈의 declared_assumptions를 합집합으로 더합니다. 수동 문자열 입력 경로는 없습니다.
- Edge Cases:
    - flags 필수 항목 누락: ProductError(detail="trace missing flag <name>")
    - 같은 가정 키를 두 모듈이 다른 문장으로 선언: ProductError(detail="conflicting assumption")
    - 호출되지 않은 모듈의 가정: 포함하지 않음(시험으로 확인)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_product_metadata.py::test_assumptions_reflect_flags
      - tests/unit/test_product_metadata.py::test_assumptions_exclude_unexecuted_modules
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-02
- Parent IF: IF-07
- Goal: 각 IF의 메타 정보를 metadata 스키마 필드로 모은다
- I/O Contract:
    Input:
      - validated_config, platform_state, echo 메타(t0_s, f_s_hz, waveform, receiver_filter, synthesis, stats, noise), slc_image 메타(grid, range_gain, az_window, upsample, processing_delay_model, delay_budget), calibrated.cal_derivation, scatterers.targets, run_info(config_hash, input_hash, seed, backend_used, code_version, warnings), model_assumptions
    Output:
      - metadata: dict, schemas/metadata.schema.json 구조, 배열은 list(float), 산출물 항목마다 shape·dtype 기재
- Algorithm Summary:
    고정 매핑 표로 필드를 채웁니다. 펄스별 t_k·위치·속도는 별도 npy(platform_state.npy)로 쓰고 metadata에는 파일 참조와 sha256만 둡니다. scene_truth는 TargetRecord 요약입니다.
- Edge Cases:
    - 선택 산출물이 없음(rc 미요청): 해당 항목 생략, 스키마의 선택 필드로 처리
    - 비유한 수치(NaN): ProductError(detail="non-finite metadata value", 필드 경로)
    - 대용량 배열을 metadata에 직접 넣으려는 시도(> 10⁴ 원소): 파일 참조로 대체
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_product_metadata.py::test_metadata_fields_present_for_full_run
      - tests/unit/test_product_metadata.py::test_metadata_rejects_non_finite
      - tests/unit/test_product_metadata.py::test_metadata_records_range_gain_without_imaging
    Chain Verification:
      - tests/integration/test_model_assumptions_integration.py::test_assumptions_match_settings_matrix
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-03
- Parent IF: IF-07
- Goal: metadata dict를 JSON Schema로 검증한다
- I/O Contract:
    Input:
      - metadata: dict
      - schema_path: pathlib.Path, schemas/metadata.schema.json (draft 2020-12)
    Output:
      - valid: bool, 항상 True(실패 시 ProductError)
- Algorithm Summary:
    jsonschema Draft202012Validator로 전체 오류를 모아 경로 순으로 정렬합니다. 첫 오류 경로와 총 개수를 ProductError에 담습니다.
    jsonschema가 없으면 내장한 2020-12 부분집합 검증기(type·enum·required·properties·additionalProperties·items·minimum·maximum·pattern)로 같은 방식으로 검사합니다(구현 반영 2026-12-01).
- Edge Cases:
    - 스키마 파일 없음·깨짐: ProductError(path=schema_path, detail="schema unreadable")
    - 추가 필드(additionalProperties=false 위반): ProductError(detail=필드 경로)
    - 빈 metadata: ProductError(첫 필수 필드 경로)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_product_metadata.py::test_schema_accepts_valid_metadata
      - tests/unit/test_product_metadata.py::test_schema_reports_first_error_path
      - tests/unit/test_product_metadata.py::test_schema_reports_type_range_and_pattern_violations
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-04
- Parent IF: IF-07
- Goal: 산출물 배열을 원자적으로 확정 기록하고 sha256을 계산한다
- I/O Contract:
    Input:
      - arrays: dict[str, ndarray | ArrayStore handle], 이름 ∈ {raw, rc, slc, beta0_db, sigma0_db, platform_state}
      - output_dir: pathlib.Path; format: str, ∈ {npy, hdf5}
    Output:
      - files: list[FileEntry(name, path, shape, dtype, sha256)]
- Algorithm Summary:
    ArrayStore 배열은 flush 후 .partial에서 최종 경로로 os.replace만 합니다(복사 없음). 메모리 배열은 .partial에 쓴 뒤 os.replace합니다. sha256은 1 MiB 단위 스트리밍으로 구합니다.
    hdf5는 h5py로 단일 파일에 데이터셋별로 기록합니다. [미구현 — D-F] 1단계 구현은 npy만 지원하고, format=hdf5는 ProductError로 거부합니다. h5py 설치를 결정한 뒤 구현합니다.
    Windows에서는 memmap 뷰가 열려 있으면 os.replace가 실패합니다. 그래서 호출자(run_scenario)는 기록 전에 대용량 배열 대신 shape·dtype만 담은 대체 객체를 넘기고 뷰를 해제합니다(구현 반영 2026-12-01).
- Edge Cases:
    - 디스크 공간 부족·쓰기 실패: ProductError(path), 이번 호출에서 만든 .partial 파일 삭제
    - format=hdf5인데 h5py 없음: ProductError(detail="h5py not installed")
    - 최종 경로에 이미 파일 존재: 덮어쓰지 않고 ProductError(detail="output exists")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_product_metadata.py::test_write_arrays_atomic_and_hashed
      - tests/unit/test_product_metadata.py::test_write_arrays_no_overwrite
      - tests/unit/test_product_metadata.py::test_write_arrays_cleanup_on_failure
      - tests/unit/test_product_metadata.py::test_write_arrays_rejects_unknown_format
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-05
- Parent IF: IF-07
- Goal: 배열 확정·메타데이터 생성·검증·기록을 조립해 ProductBundle을 만드는 IF-07 공개 진입점을 제공한다
- I/O Contract:
    Input:
      - products: dict (echo, slc_image, calibrated 중 요청분), execution_trace, run_info, output_dir: pathlib.Path, format: str
    Output:
      - bundle: ProductBundle (output_dir, files, metadata_path)
- Algorithm Summary:
    UF-07-04 → 07-01 → 07-02 → 07-03 순서로 호출하고 metadata.json을 원자적으로 기록합니다. 기록 직후 각 파일을 다시 열어 shape·dtype이 metadata 기재값과 같은지 대조합니다.
- Edge Cases:
    - 대조 불일치: ProductError(detail="shape/dtype mismatch", 파일 이름)
    - 스키마 실패: metadata.json을 쓰지 않고 ProductError, 배열은 .partial로 되돌림
    - fast 모드에서 raw가 products에 들어옴: ProductError(detail="internal invariant: raw in fast mode")
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/e2e/test_products_e2e.py::test_full_truth_run_products_match_metadata
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

## IF-08 — 영상 품질 평가와 독립 기준모델

> 독립성: UF-08-01~04는 IF-04·IF-05·IF-06 모듈을 import하지 않습니다. LFM·윈도우·지연·레이더 방정식은 평가 패키지 안에 따로 구현하고, `tests/unit/test_reference_independence.py::test_oracles_do_not_import_chain`이 import 그래프로 확인합니다.

- UF-ID: UF-08-01
- Parent IF: IF-08
- Goal: 윈도우·대역·처리 개구에서 이론 IRW·PSLR·ISLR을 독립적으로 계산한다
- I/O Contract:
    Input:
      - validated_config: ValidatedConfig (B, λ, R 기하, L_a, processed_aperture_rad)
      - range_window, az_window: WindowSpec
      - incidence_rad: float64, rad (지상 환산용)
    Output:
      - theory: dict, axis ∈ {range, azimuth}별 irw_m float64, pslr_db float64, islr_db float64 (±16 해상도 단위 규약)
- Algorithm Summary:
    응답 스펙트럼의 역변환을 1/64 해상도 단위 간격으로 ±16 단위 범위에서 수치 평가해 −3 dB 폭·최대 부엽·ISLR(첫 영점 경계)을 구합니다. 거리 스펙트럼은 W(f)·|S(f)|²(LFM Fresnel 리플, Q-15), 방위 스펙트럼은 W(ψ)·sinc²(L_a sinψ/λ)(양방향 안테나 테이퍼)이고, 방위 절단은 극좌표 k-공간 결합 (1 + f/f_c)으로 거리 스펙트럼 가중 평균합니다.
    거리 IRW = 폭·c/(2B)/sinθ_i(지상), 방위 IRW = 폭·λ/(2Ψ_eff)이고 Ψ_eff는 L_eff = min(처리 개구, λR/L_a)에서 구합니다. antenna_taper=False면 윈도우만의 문헌값을 돌려줍니다.
- Edge Cases:
    - uniform 검증값: IRW 0.886 단위, PSLR −13.26 dB, ISLR −9.97 dB(±16 규약)와 일치해야 함
    - 첫 영점이 없는 윈도우(강한 테이퍼): 주엽 경계를 최소점으로 정의하고 report에 표시
    - θ_i가 0에 가까움: EvaluationError(metric="theory", detail="grazing incidence")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_quality_metrics.py::test_theory_uniform_matches_closed_form
      - tests/unit/test_quality_metrics.py::test_theory_hamming_taylor_literature_values
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-02
- Parent IF: IF-08
- Goal: 산출된 raw로부터 보간 없는 직접 평가 기준 BP 영상을 만든다
- I/O Contract:
    Input:
      - raw: ndarray complex64, √W, [K, n_fast] (산출물, 장면 산란체 ≤ 10³)
      - platform_state: PlatformState; validated_config: ValidatedConfig (파형·윈도우·결상 지연 모델)
      - grid: BPGrid (≤ 256 × 256)
    Output:
      - slc_ref: ndarray complex128, [Ny, Nx]
- Algorithm Summary:
    펄스마다 압축 스펙트럼 C_k(f) = RAW_k(f)·conj(S(f)·H_rx(f))·W(f)(S·H_rx는 평가 패키지의 자체 구현)를 만들고, 화소 지연 τ_p에서 역 DFT Σ_f C_k(f)·e^{j2πfτ_p}/n_fft를 계산합니다(무한 업샘플과 동등). 기본 계산은 평가 패키지 안의 Gaussian gridding type-2 NUFFT(Greengard–Lee)입니다(구현 반영 2026-12-01). 직접 합산과의 차이는 −200 dB 이하이고(시험으로 확인), method="direct"로 직접 합산을 고를 수도 있습니다.
    결과에 exp(+j2πf_cτ_p)·w_k를 곱해 펄스 오름차순으로 누적합니다. 지연·가중·파형은 자체 구현입니다.
- Edge Cases:
    - 규모 상한 초과(산란체 > 10³ 장면, 격자 > 256²): EvaluationError(metric="reference_bp")
    - raw가 산출물에 없음(fast 모드): EvaluationError(metric="reference_bp", detail="raw required")
    - 비유한 누적: EvaluationError(metric="reference_bp", detail=펄스 인덱스)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_reference_bp.py::test_reference_bp_point_target_closed_form
      - tests/unit/test_reference_bp.py::test_reference_bp_equals_infinite_upsample_limit
      - tests/unit/test_reference_independence.py::test_oracles_do_not_import_chain
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-03
- Parent IF: IF-08
- Goal: 고전 stripmap NESZ 식으로 화소별 NESZ를 결상 사슬과 독립적으로 예측한다
- I/O Contract:
    Input:
      - validated_config: ValidatedConfig (Pt, F, L, L_a, H_a, λ, tp, PRF, v, 윈도우)
      - grid: BPGrid; platform_state: PlatformState
    Output:
      - nesz_db: ndarray float64, dB, [Ny, Nx]
      - derivation: str, 사용한 식과 보정 인자
- Algorithm Summary:
    NESZ = 4(4π)³·R³·v·k·T0·F·L·B·sinθ_i / (Pt·⟨G²⟩_w·λ³·c·tp·PRF)입니다. 유도는 docs/nesz_derivation.md에 있습니다. R·θ_i는 화소의 최근접 경사거리와 그 시점의 입사각이고, ⟨G²⟩_w는 처리 개구 안에서 방위 가중 w_k²로 평균한 단방향 이득의 제곱입니다(안테나 테이퍼와 처리 개구 비율 Ψ/θ_az를 함께 반영).
    적분 에너지 σ⁰ 규약에서는 거리·방위 윈도우의 SNR 손실이 신호와 잡음에 똑같이 작용해 상쇄되므로 윈도우 보정 인자는 1입니다.
    정정(구현 반영 2026-12-01): 이전 식 2(4π)³R³vkT0FL sinθ/(Pt G²λ³c tp PRF)는 대역폭 B가 빠져 차원이 맞지 않았고, 이 구현의 해상도 정의(δ_rg = c/(2B sinθ), δ_az = λ/(2Ψ))에서는 계수가 4입니다.
- Edge Cases:
    - 화소가 안테나 영점 근처(G → 0): 해당 화소를 nan 마스크로 두고 평가에서 제외(오류 아님)
    - Pt를 10배: 예측 NESZ가 정확히 −10 dB 이동(시험)
    - 잡음 off 실행: 예측은 계산하되 측정 비교는 UF-08-12가 생략
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_nesz_prediction.py::test_nesz_closed_form_hand_values
      - tests/unit/test_nesz_prediction.py::test_nesz_pt_scaling_minus_10db
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-04
- Parent IF: IF-08
- Goal: 파라미터 극한 조합에서 stop-and-go 결상 근사 예산을 독립 지연 모델로 정량한다
- I/O Contract:
    Input:
      - extremes: list[dict], 고도 ∈ {0.5, 15} km × 속도 ∈ {50, 300} m/s × look ∈ {15°, 75°} × BANDSET, 경사거리 ≤ 50 km
    Output:
      - budget: dict(json), 조건별 residual_rad float64, shift_px float64, coupling_shift_px float64, enu_plane_height_offset_m float64(참고), exceeds: bool
- Algorithm Summary:
    자체 구현한 exact 지연(왕복 중·펄스 내 이동)과 stop-and-go로 처리 개구 위상 이력 2πf_c·Δτ를 구하고, 최소제곱 상수·선형항 제거 후 잔차 최대와 선형항의 방위 이동을 구합니다.
    거리-도플러 결합 이동 f_c·τ̇/κ와 ENU 평면 z=0의 타원체 대비 높이 차 d²/(2R_E)를 참고값으로 함께 기록합니다.
- Edge Cases:
    - 조건이 config 범위를 벗어남(R > 50 km): 해당 조합을 skipped로 기록
    - 처리 개구 펄스 < 3: 해당 조합 residual = nan, exceeds = true(보수적)
    - BANDSET 외 대역 요청: EvaluationError(metric="delay_budget", detail="unsupported band")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_stop_and_go_budget.py::test_budget_zero_for_stationary_platform
      - tests/unit/test_stop_and_go_budget.py::test_budget_matches_analytic_small_angle
      - tests/unit/test_stop_and_go_budget.py::test_budget_flags_extreme_condition
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-05
- Parent IF: IF-08
- Goal: 점표적 주변 ±16 해상도 단위 칩을 잘라 8배 이상 FFT 보간한다
- I/O Contract:
    Input:
      - slc: ndarray complex64, [Ny, Nx]; grid: BPGrid
      - target_pos_m: ndarray float64, m, [3]; resolution_m: (range, azimuth) float64, m
      - factor: int, ≥ 8
    Output:
      - chip: ndarray complex128, [M_y, M_x], ±16 해상도 단위 × factor 보간
      - chip_axes: (x_m float64 [M_x], y_m float64 [M_y]), 격자 좌표, 피크 근방
- Algorithm Summary:
    진실 위치 근방의 최대 |slc| 화소를 중심으로 ±16 해상도 단위 창을 자릅니다. 2D FFT 영채움으로 factor배 보간합니다. 임의 방향 절단이 필요하면 칩의 2D DFT를 직접 평가(삼각 보간)합니다.
- Edge Cases:
    - 칩이 격자 밖으로 나감: EvaluationError(metric="psf", detail=target_id)
    - 근방에 피크 없음(전력 0): EvaluationError(metric="psf", detail="no peak near target")
    - 격자 간격 > 해상도/2: 칩을 만들지 않고 skipped(reason="grid undersampled")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_quality_metrics.py::test_chip_extraction_centered_on_peak
      - tests/unit/test_quality_metrics.py::test_chip_out_of_grid_raises
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-06
- Parent IF: IF-08
- Goal: 칩의 거리·방위 1D 절단에서 IRW·PSLR·ISLR을 측정한다
- I/O Contract:
    Input:
      - chip: ndarray complex128, [M_y, M_x]; chip_axes
      - axes_dirs: (range_dir float64 [2], azimuth_dir float64 [2]), 지상 단위벡터
    Output:
      - psf: dict, axis별 irw_m float64 > 0, pslr_db float64 ≤ 0, islr_db float64
- Algorithm Summary:
    피크를 지나는 각 방향의 1D 절단에서 −3 dB 폭을 선형 보간으로 구합니다. 첫 영점(국소 최소)으로 주엽을 나누고 PSLR = 최대 부엽/피크, ISLR = 부엽 에너지/주엽 에너지(칩 전체 적분)를 계산합니다.
- Edge Cases:
    - 부엽이 칩 안에 없음: PSLR·ISLR skipped(reason="no sidelobe in chip")
    - −3 dB 점이 칩 밖: EvaluationError(metric="psf", detail="mainlobe exceeds chip")
    - 해석 2D sinc 칩(uniform, 간격 = 해상도/2): IRW 0.886 ±1%, PSLR −13.26 ± 0.1 dB, ISLR −9.97 ± 0.1 dB(REQ-012)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_quality_metrics.py::test_psf_cuts_on_analytic_sinc_chip
      - tests/unit/test_quality_metrics.py::test_psf_cuts_skip_without_sidelobes
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-07
- Parent IF: IF-08
- Goal: 보간 칩의 피크 위치와 진실 위치의 차이를 화소 단위로 측정한다
- I/O Contract:
    Input:
      - chip: ndarray complex128; chip_axes; target_pos_m: ndarray float64, m, [3]; grid: BPGrid; axes_dirs
    Output:
      - offset_px: (range float64, azimuth float64), 격자 화소 단위, 부호 있음
- Algorithm Summary:
    보간 칩 최대점에 3점 포물선 보정을 더해 부화소 피크를 구합니다. 진실 위치(격자 z 평면 투영)와의 차를 거리·방위 방향으로 분해해 격자 간격으로 나눕니다.
- Edge Cases:
    - 진실 z와 격자 z가 다름: 기하 투영 이동이 섞이므로 경고 GRID_SURFACE_HEIGHT_MISMATCH가 있으면 skipped(reason="height mismatch")
    - 피크가 칩 경계: EvaluationError(metric="position", detail="peak at chip edge")
    - 대칭 칩(정확한 중심): offset = 0 ± 1e-3 px
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_quality_metrics.py::test_peak_offset_known_shift
      - tests/unit/test_quality_metrics.py::test_peak_offset_zero_for_centered_chip
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-08
- Parent IF: IF-08
- Goal: σ⁰ 영상 칩의 적분 에너지법으로 점표적 RCS를 추출한다
- I/O Contract:
    Input:
      - sigma0_chip_lin: ndarray float64, m²/m², [m_y, m_x], 보간 전 원 격자 칩, ±16 해상도 단위
      - background_lin: float64, m²/m², 칩 밖 고리 영역 평균
      - pixel_area_m2: float64, m², > 0
    Output:
      - rcs_dbsm: float64, dBsm
- Algorithm Summary:
    σ = Σ_chip(σ⁰_lin − bg)·A_pix입니다(IF-06 규약상 σ⁰ = |slc|²/K_g이므로 적분이 σ와 같음). 10·log10을 취합니다.
- Edge Cases:
    - 배경 차감 후 합 ≤ 0: EvaluationError(metric="point_rcs", detail="no energy above background")
    - 칩 안에 다른 표적이 섞임(근접 표적 < 16 단위): skipped(reason="neighbor target in chip")
    - −200 dB 하한 화소: 선형 1e-20으로 취급(무시 가능)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_quality_metrics.py::test_point_rcs_integral_on_synthetic_chip
      - tests/unit/test_quality_metrics.py::test_point_rcs_background_subtraction
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-09
- Parent IF: IF-08
- Goal: 분포면 영역에서 독립 셀 표본으로 σ⁰ 평균·ENL·지수분포 적합도를 측정한다
- I/O Contract:
    Input:
      - sigma0_lin: ndarray float64, m²/m², [Ny, Nx]; grid: BPGrid
      - polygon_m: ndarray float64, [P, 2]; irw_m: (range, azimuth) float64, m
    Output:
      - stats: dict, mean_db float64, enl float64, ks_p float64 ∈ [0, 1], n_cells int
- Algorithm Summary:
    다각형 안쪽(경계에서 2·IRW 이상 떨어진 곳)에서 두 축 모두 2·IRW 간격으로 화소를 뽑아 독립 표본으로 씁니다. mean_db = 10·log10(mean), ENL = mean²/var입니다.
    ks_p는 표본 평균을 모수로 쓰는 지수분포 Lilliefors 검정으로 구합니다. 계산은 scipy.stats.goodness_of_fit(Monte Carlo, 고정 seed)로 하며 statsmodels에 의존하지 않습니다(구현 반영 2026-12-01).
- Edge Cases:
    - 표본 < 1000: EvaluationError(metric="distributed", detail="insufficient independent cells")
    - 표본에 −200 dB 하한값 포함: 해당 표본 제외 후 개수 보고
    - 잡음 on 실행: 측정은 하되 report에 "noise included" 표시(REQ-007 수락은 잡음 off에서 판정)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_quality_metrics.py::test_distributed_stats_on_exponential_samples
      - tests/unit/test_quality_metrics.py::test_distributed_stats_insufficient_cells
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-10
- Parent IF: IF-08
- Goal: 표적 없는 영역의 σ⁰ 평균으로 측정 NESZ를 구하고, 잡음 off면 산출하지 않는다
- I/O Contract:
    Input:
      - sigma0_lin: ndarray float64, m²/m², [Ny, Nx]; region_mask: ndarray bool, [Ny, Nx]
      - noise_enabled: bool
    Output:
      - nesz: float64 dB | None (None이면 metrics.json에 키 없음, skipped에 사유)
- Algorithm Summary:
    noise_enabled = true이고 마스크 화소 ≥ 10⁴이면 선형 평균의 dB를 반환합니다. 그렇지 않으면 None과 사유를 반환합니다.
- Edge Cases:
    - noise_enabled = false: None, 사유 "noise disabled"
    - 마스크 화소 < 10⁴: None, 사유 "insufficient noise-only pixels"
    - 마스크 안에 −200 dB 하한값: 잡음 on에서는 발생하지 않아야 하므로 EvaluationError(metric="nesz", detail="floored pixels in noise region")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_quality_metrics.py::test_nesz_absent_when_noise_disabled
      - tests/unit/test_quality_metrics.py::test_nesz_mean_of_noise_region
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-11
- Parent IF: IF-08
- Goal: 결상 영상과 기준 영상의 오차 에너지와 점표적 피크 손실을 계산한다
- I/O Contract:
    Input:
      - slc: ndarray complex64, [Ny, Nx]; slc_ref: ndarray complex128, [Ny, Nx]
      - target_px: list[tuple[int, int]], 점표적 피크 화소
    Output:
      - comparison: dict, error_energy_db float64, peak_loss_db list[float64]
- Algorithm Summary:
    error_energy_db = 10·log10(‖slc − slc_ref‖²/‖slc_ref‖²)를 float64로 계산합니다. 피크 손실은 표적마다 20·log10(|slc|/|slc_ref|)입니다(보간 칩 피크 기준).
- Edge Cases:
    - shape 불일치: EvaluationError(metric="reference_bp", detail="shape mismatch")
    - ‖slc_ref‖ = 0: EvaluationError(metric="reference_bp", detail="empty reference")
    - 표적 없음: peak_loss_db = [], 오차 에너지만 계산
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_quality_metrics.py::test_error_energy_known_perturbation
      - tests/unit/test_quality_metrics.py::test_compare_rejects_empty_reference
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-12
- Parent IF: IF-08
- Goal: eval_spec에 따라 지표와 기준모델 비교를 실행하고 metrics·comparison·budget 보고서를 기록하는 IF-08 공개 진입점을 제공한다
- I/O Contract:
    Input:
      - bundle: ProductBundle; scatterers: Scatterers; platform_state: PlatformState; validated_config: ValidatedConfig
      - eval_spec: dict, metrics ⊆ {psf, position, point_rcs, distributed, nesz, reference_bp, delay_budget}
    Output:
      - report_paths: dict, metrics.json·comparison.json·approximation_budget.json 경로, 각 파일에 skipped 목록과 사유
- Algorithm Summary:
    산출물을 memmap으로 열고, 표적 종류별로 해당 UF를 호출합니다. 성립 조건(잡음, 격자 간격, 칩 범위)이 안 되는 지표는 skipped에 기록합니다. fast 모드 실행이면 fast/truth 비교 보고(reports/fast_mode/)를 함께 씁니다.
- Edge Cases:
    - 요청 지표의 필수 산출물 없음(reference_bp인데 raw 없음): 해당 지표 skipped(reason)
    - 표적 0개 장면: psf·position·point_rcs는 skipped, distributed·nesz만 평가
    - 같은 output_dir에 보고서가 이미 있음: 덮어쓰지 않고 EvaluationError(metric="report", detail="exists")
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/e2e/test_psf_bandset_e2e.py::test_psf_all_bands_within_tolerance
      - tests/e2e/test_nesz_bandset_e2e.py::test_nesz_matches_prediction_within_0p5db
      - tests/integration/test_metrics_on_chain_integration.py::test_metrics_json_on_chain_products
      - tests/integration/test_fast_vs_truth_integration.py::test_fast_vs_truth_irw_rcs_differences_reported
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

## IF-09 — 실행 조정 (공개 API)

- UF-ID: UF-09-01
- Parent IF: IF-09
- Goal: seed에서 장면용·잡음용 독립 호스트 난수 생성기 두 개를 만든다
- I/O Contract:
    Input:
      - seed: int, ≥ 0, < 2⁶³
    Output:
      - rng_scene: numpy.random.Generator (PCG64), SeedSequence(seed).spawn(2)[0]
      - rng_noise: numpy.random.Generator (PCG64), SeedSequence(seed).spawn(2)[1]
- Algorithm Summary:
    SeedSequence(seed).spawn(2)로 두 하위 시퀀스를 만들어 각각 PCG64 Generator로 감쌉니다. 장치(GPU) 난수는 만들지 않습니다.
- Edge Cases:
    - 음수·비정수 seed: ConfigError(key="run.seed", violated_rule="invalid_seed")
    - 같은 seed 두 번: 두 스트림의 처음 10⁴ 표본이 비트 단위로 같음
    - 장면 스트림 소비량이 잡음 스트림에 영향 없음(독립 스트림): 시험으로 확인
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_rng_streams.py::test_streams_reproducible_for_seed
      - tests/unit/test_rng_streams.py::test_streams_independent_of_consumption
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-09-02
- Parent IF: IF-09
- Goal: 요청 백엔드·폴백 정책·장치 가용성으로 BackendHandle을 정한다
- I/O Contract:
    Input:
      - requested: str, ∈ {auto, cpu, gpu}; gpu_fallback: str, ∈ {allow, forbid}
      - device_probe: callable() → bool (CuPy import·장치 수·작은 커널 실행 성공 여부)
    Output:
      - backend: BackendHandle(kind ∈ {cpu, gpu}, xp: numpy | cupy)
      - backend_used: str, ∈ {cpu, gpu}; fallback_reason: str | None
- Algorithm Summary:
    auto는 probe 성공 시 gpu, 아니면 cpu(사유 기록)입니다. gpu 요청 + probe 실패면 allow일 때 cpu와 GPU_FALLBACK 경고, forbid일 때 BackendError입니다. probe는 실제 커널 1회 실행까지 확인합니다.
- Edge Cases:
    - CuPy import 성공했지만 커널 실행 실패: GPU 불가로 판정(조용한 성공 금지)
    - cpu 요청: probe 호출하지 않음
    - 실행 도중 GPU 실패(하위 IF에서 BackendError): run_scenario가 allow면 CPU로 처음부터 재실행, backend_used="cpu"
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_backend_selection.py::test_auto_selects_gpu_when_probe_passes
      - tests/unit/test_backend_selection.py::test_gpu_forbid_raises_without_device
      - tests/unit/test_backend_selection.py::test_fallback_recorded_with_warning
      - tests/unit/test_backend_selection.py::test_invalid_backend_choice_rejected
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-09-03
- Parent IF: IF-09
- Goal: 공개 UF 호출을 기록해 실행 추적과 선언 가정을 모은다
- I/O Contract:
    Input:
      - (데코레이터) module_id: str, declared_assumptions: tuple[str], flags 갱신 함수
      - (컨텍스트) trace_context(): contextvars 기반 범위
    Output:
      - execution_trace: ExecutionTrace(module_ids: list[str], flags: dict, declared_assumptions: dict[str, tuple[str]])
- Algorithm Summary:
    `@traced(module_id, assumptions=...)`가 호출 시 현재 컨텍스트의 trace에 module_id를 추가합니다. 반환값으로 flags를 갱신합니다(예: synthesis_method).
    컨텍스트 밖 호출은 추적하지 않고(라이브러리 단독 사용), 실행 중 중첩 컨텍스트는 거부합니다.
- Edge Cases:
    - 중첩 trace_context: RadarSimError(code="nested_trace")
    - 예외로 끝난 호출: module_id는 기록하고 status="error" 표시
    - 같은 모듈 반복 호출(펄스 블록마다): 호출 횟수만 증가, 목록은 첫 호출 순서 유지
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_execution_trace.py::test_traced_records_module_and_flags
      - tests/unit/test_execution_trace.py::test_nested_context_rejected
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-09-04
- Parent IF: IF-09
- Goal: 단계 실행 시간과 피크 메모리를 측정해 StageRecord로 남긴다
- I/O Contract:
    Input:
      - stage: str, ∈ {config, trajectory, scene, raw, compression, bp, calibration, products, evaluation}
      - fn: callable; backend: BackendHandle
    Output:
      - result: fn의 반환값(그대로)
      - record: StageRecord(stage, wall_s float64 ≥ 0, peak_host_mem_b int, peak_device_mem_b int | None, backend_used)
- Algorithm Summary:
    perf_counter로 시간을 잽니다. GPU면 시작·끝에 장치 동기화를 합니다. 호스트 피크는 tracemalloc과 프로세스 RSS 최대값, 장치 피크는 CuPy 메모리 풀 최대값입니다.
- Edge Cases:
    - fn 예외: record를 status="error"로 남기고 예외 재발생
    - CPU 백엔드: peak_device_mem_b = None
    - profile=false: 측정 없이 fn만 호출(오버헤드 0에 가깝게)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_profiling.py::test_stage_record_fields_filled
      - tests/unit/test_profiling.py::test_stage_record_on_exception
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-09-05
- Parent IF: IF-09
- Goal: config 한 건으로 IF-01~IF-07(선택적으로 IF-08)을 실행해 RunResult를 반환하는 공개 API를 제공한다
- I/O Contract:
    Input:
      - config: dict | pathlib.Path; state_vectors: StateVectors | None; output_dir: pathlib.Path
      - options: dict, backend ∈ {auto, cpu, gpu}, gpu_fallback ∈ {allow, forbid}, evaluate: bool, profile: bool
    Output:
      - result: RunResult (bundle, input_hash, backend_used, warnings, metrics_path | None, benchmark_path | None)
- Algorithm Summary:
    trace_context 안에서 IF-01 → (IF-02 ‖ IF-03) → IF-04 → IF-05 → IF-06 → IF-07 → (IF-08) 순서로 각 단계를 profile_stage로 감싸 호출합니다. input_hash = SHA-256(config_hash ‖ state_vectors 바이트)입니다.
    오류가 나면 .partial을 정리하고 예외를 전파합니다. GPU BackendError + allow면 CPU로 한 번 재실행합니다.
    성공하면 산출물로 요청되지 않은 ArrayStore 중간 배열(예: slc만 요청할 때 raw)을 .partial과 함께 지웁니다(2026-12-04).
- Edge Cases:
    - output_dir이 비어 있지 않음: ProductError(path, detail="output_dir not empty"), 실행 전 거부
    - 하위 RadarSimError: 재포장 없이 전파, 그 외 예외는 RadarSimError(code="internal")로 감싸 원인 연결
    - GPU 재실행 후에도 실패: 원래 예외와 재실행 예외를 함께 보고
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/e2e/test_reproducibility_e2e.py::test_cpu_runs_bit_identical
      - tests/integration/test_gpu_cpu_equivalence_integration.py::test_gpu_slc_within_1e4_and_backend_used_gpu
      - tests/integration/test_gpu_cpu_equivalence_integration.py::test_gpu_runs_bit_identical_raw_and_slc
      - tests/integration/test_truth_mode_call_trace_integration.py::test_banned_functions_never_called
      - tests/integration/test_gpu_fallback_rerun_integration.py::test_gpu_failure_mid_run_reruns_on_cpu_with_warning
      - tests/integration/test_gpu_fallback_rerun_integration.py::test_gpu_failure_then_cpu_rerun_failure_reports_both
      - tests/integration/test_gpu_fallback_rerun_integration.py::test_gpu_failure_mid_run_with_forbid_raises
      - tests/integration/test_output_dir_cleanup_integration.py::test_successful_run_leaves_only_requested_products
      - tests/integration/test_output_dir_cleanup_integration.py::test_evaluation_still_runs_when_intermediates_are_removed
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-09-06
- Parent IF: IF-09
- Goal: 같은 config를 warmup 1회 후 5회 이상 반복 실행해 benchmark.json을 만든다
- I/O Contract:
    Input:
      - config: dict | pathlib.Path; output_dir: pathlib.Path
      - n_warmup: int, = 1; n_repeat: int, ≥ 5; options: dict (backend, profile 기본 true 등); workers: list[int] | None(작업자 수 sweep, 예: [1, 2, 4, 8])(구현 반영 2026-12-01)
      - time_limit_s: float > 0 | None, 실행별 벽시계 시간 중앙값의 상한 s (Q-06 기준 장면: CPU 1800, GPU 30)(2026-12-03)
    Output:
      - benchmark_path: pathlib.Path, benchmark.json (단계별 시간 중앙값 s, 피크 메모리 B, backend_used, n_repeat, warmup=true, HW 사양: CPU 모델·코어·RAM, GPU 모델·VRAM·드라이버, 패키지 버전; total_wall_all_s·total_wall_median_s s, time_limit {limit_s, total_wall_median_s, within_limit: bool | None}, peak_process_rss_b B)
- Algorithm Summary:
    작업자 수마다 반복 실행해 run_scenario(profile=true)의 StageRecord를 단계별로 모아 중앙값을 내고, warmup 결과는 버립니다. by_workers(시간·피크 메모리·raw sha256), cost_model(raw ns/쌍, ms/펄스, 확장 효율), 작업자 간 raw 비트 동일 여부, 메모리 예산 준수를 기록합니다. 실행별 run_scenario 벽시계 시간의 중앙값을 time_limit_s와 비교해 within_limit을 냅니다. profile=false이면 메모리 판정은 프로세스 피크 working set ≤ 예산입니다(2026-12-03).
- Edge Cases:
    - n_repeat < 5: ConfigError(key="benchmark.n_repeat", violated_rule="min_repeat_5")
    - 반복 중 backend_used가 바뀜(폴백): 결과를 무효로 표시하고 benchmark.json에 valid=false
    - HW 사양 조회 실패: 해당 필드 "unknown"으로 기록, 증거 인정 불가 표시
    - time_limit_s 없음: limit_s·within_limit = null(판정 안 함). 중앙값 > 상한: within_limit = false
    - 프로세스 피크 메모리 조회 실패: peak_process_rss_b = 0, profile=false이면 메모리 판정 false
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/e2e/test_benchmark_e2e.py::test_benchmark_json_fields_complete
      - tests/e2e/test_benchmark_e2e.py::test_benchmark_time_limit_violation_and_unprofiled_memory
      - tests/e2e/test_benchmark_e2e.py::test_q06_reference_scene_geometry
      - evidence_pack/req024_reference_20261203/run_req024_reference.py (기준 장면 수락 실행, 시험 묶음 밖)
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-09-07
- Parent IF: IF-09
- Goal: 대용량 산출 배열을 output_dir/.partial에 memmap으로 한 번만 할당한다
- I/O Contract:
    Input:
      - output_dir: pathlib.Path
      - specs: list[tuple[str, tuple[int, ...], numpy.dtype]], (이름, shape, dtype)
    Output:
      - array_store: ArrayStore, 이름별 np.memmap 쓰기 핸들, finalize(name) → 최종 경로, discard_all()
- Algorithm Summary:
    필요한 총 바이트를 계산해 디스크 여유(shutil.disk_usage)를 미리 확인합니다. .partial/<name>.npy를 np.lib.format.open_memmap으로 만들고, 핸들과 경로를 기록합니다.
- Edge Cases:
    - 디스크 여유 < 필요량 × 1.1: ProductError(path=output_dir, detail="insufficient disk", 필요·여유 바이트)
    - 같은 이름 중복 할당: ProductError(detail="duplicate array name")
    - 예외 발생 후 discard_all: .partial 안의 이 ArrayStore 파일만 삭제(다른 파일은 건드리지 않음)
    - 성공 후 finalize되지 않은 배열(요청되지 않은 중간 산출물): run_scenario가 discard_all로 삭제하고 빈 .partial도 지움(2026-12-04)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_array_store.py::test_allocate_and_finalize_rename_only
      - tests/unit/test_array_store.py::test_insufficient_disk_rejected
      - tests/unit/test_array_store.py::test_discard_removes_only_own_files
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha
