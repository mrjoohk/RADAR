# UF Blocks — RADAR 고충실도 모의 모델 1단계 (항공기 SAR)

> 입력: `rd/if_decomposition.md` (IF 12개, UF 188개 — P2-2 추가 15개와 기존 UF 18개 개정, 2026-12-21; P2-1 추가 14개와 기존 UF 28개 개정, 2026-12-18; P1-5 추가 14개와 기존 UF 25개 개정, 2026-12-17; P1-4 추가 13개와 기존 UF 14개 개정, 2026-12-14; P1-1 추가 26개와 기존 UF 20개 개정, 2026-12-10; P1-2 추가 14개와 기존 UF 19개 개정(UF-04-11은 무변경 주석), 2026-12-07; P1-3 추가 20개와 기존 UF 12개 개정, 2026-12-05), `rd/if_list.md` (공통 규약·공통 데이터형), `rd/requirements.md`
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
    *_deg 키를 rad로 바꿔 넣고, 범위 검사는 변환 전 단위로 합니다. 키 목록과 기본값·단위·범위의 정본은 `src/radarsim/config/schema.py`의 DEFAULT_SCHEMA입니다(구현 반영 2026-12-01). P1-3 개정(2026-12-05): scene.seed(int ≥ 0), scene.epoch{sigma_m [3] m, seed int, targets list[str]}, 분포면 polygon_m [M,3] m·texture{model, nu, patch_m m}·microstructure{m, size_m [3] m}, 점표적 microstructure, processing.subaperture[{center_deg, width_deg}](deg → rad)를 단위와 함께 등록합니다. 새 최상위 키(scene.seed, scene.epoch, processing.subaperture)는 `omit_when_absent`로 표시해, 주지 않으면 정규화본에 넣지 않습니다. P1-2 개정(2026-12-07): radar.polarization(열거 {HH, HV, VH, VV}), 분포면 scattering{model, rms_height_m, corr_length_m, correlation, rho_hhvv}·material{name, soil{mv, sand_pct, clay_pct}, water{salinity_ppt, temp_c}, eps}, 정준 표적 orientation_deg(deg → rad), 점표적 scattering_matrix를 단위와 함께 등록합니다. 복소수 형은 [re, im] 두 실수 목록이고 complex128로 바꿔 넣습니다. 최상위 키 radar.polarization만 `omit_when_absent`이고, 나머지는 TARGET_FIELDS의 선택 하위 필드(required = False)라 주지 않으면 표적 정규화가 키를 만들지 않습니다. scattering 면에서는 sigma0_db를 필수에서 뺍니다(키 조합 판정은 UF-01-04). P1-1 개정(2026-12-10): building·mesh 표적, surface(rough·smooth), raytracing 하위 키를 단위와 함께 등록합니다. *_deg는 rad로 바꾸고 block_deg만 deg 그대로 둡니다(후보 값과 비교·기록용). inline·파일 메시 표적은 UF-01-09로 읽습니다. shadow·update·ray_spacing_lambda 기본값(true, block, 0.5)은 raytracing이 있을 때만 채웁니다. P1-4 개정(2026-12-14): geo 표적(dem {file}, buildings {file, table?}, region, ground·walls·roof surface, height_rule {floor_m 기본 2.8, default_levels 기본 house 2·apartments 15·other 3})을 단위와 함께 정규화하고, surface의 density 기본값 10을 채웁니다. height_rule의 기본값은 정규화본에 쓰지 않고 IF-11(UF-11-07)이 합칩니다(그래서 config_hash에 기본값이 들어가지 않음) (3-Gate 2026-12-16). PRODUCT_NAMES에 truth_maps를 더합니다. P1-5 개정(2026-12-17): kind volume 표적(vertices m, base_z_m m, canopy_height_m m, extinction_db_per_m dB/m → extinction_np_per_m, gamma0_db dB → gamma0_v 선형, density 기본 10, ground surface), scattering model bragg_wind(u10_m_s m/s, wind_dir_deg deg → rad), geo.land_cover(file, canopy_height {file, codes, min_height_m m}, classes {코드: kind별 필드})를 단위와 함께 정규화합니다. 모두 표적 하위 선택 필드라 주지 않으면 정규화본에 없어 config_hash가 그대로입니다. 구현 반영(2026-12-17): 정규화본은 config 단위(extinction_db_per_m dB/m, gamma0_db dB, wind_dir_deg deg)를 그대로 두고, 쓰는 곳에서 바꿉니다(scene_volume.kappa_np·gamma0_lin, mesh.scattering_spec의 ScatteringSpec.wind_dir_rad). 다른 표적 하위 사전과 같은 방식이고 config_hash가 사용자가 쓴 값을 그대로 담습니다. 3-Gate(2026-12-18): land_cover.classes의 코드 키는 int 또는 십진 숫자 문자열만 받습니다(10.7 같은 값은 type_mismatch, 자르지 않음). P2-1 개정(2026-12-18): platform.mode에 flight_plan을 더하고 platform.flight_plan(start, course_deg → rad, airspeed_mps, wind {speed_mps, from_deg → rad}, segments [{kind, duration_s, bank_deg·roll_rate_deg_s·path_angle_deg·pitch_rate_deg_s → rad}], sample_rate_hz, turbulence {model, sigma_mps, length_m, response_tau_s, autopilot_tau_s, attitude_sigma_deg → rad, attitude_tau_s}), platform.attitude.antenna, radar.mount_squint_deg(→ rad), scene.earth_curvature(bool), output.products의 platform_attitude·platform_flight를 단위와 함께 등록합니다. flight_plan이면 platform.position_m·speed_mps·heading_deg를 필수에서 뺍니다. 새 키는 모두 `omit_when_absent`이고 기본값(roll_rate 10°/s, pitch_rate 1°/s, sample_rate 100 Hz, 난류 기본값)은 정규화본에 쓰지 않고 쓰는 곳에서 채웁니다(그래서 주지 않은 키가 config_hash에 들어가지 않음). P2-2 개정(2026-12-21): scene.atmosphere(refractivity.surface_n N-unit [0, 500] 기본 315, refractivity.scale_height_m m [1000, 20000] 기본 7350, gases.rho0_gm3 g/m³ [0, 30] 기본 7.5, rain.rate_mm_h mm/h (0, 150], rain.height_m m (0, 8000], rain의 두 키는 필수)와 processing.atmosphere_compensation(bool, 기본 true, scene.atmosphere가 있을 때만 정규화본에 넣음)을 단위와 함께 등록합니다(P22-D7). 범위 밖은 out_of_range, rain 키 누락은 missing_required(key="scene.atmosphere.rain.<키>")입니다. 사용자가 주지 않은 대기 키는 정규화본에 넣지 않아 config_hash가 그대로입니다. 구현 반영(2026-12-21): 하위 블록의 기본값은 정규화한 블록 사전 안에 씁니다(사전 키 하나라 키별 defaulted 표시는 없음, 보상 키는 defaulted=true). 하위 블록이 하나도 없는 블록은 여기서 missing_required입니다(`config/atmosphere.normalize_atmosphere`).
- Edge Cases:
    - 미등록 키: ConfigError(key=해당 점 표기 키, violated_rule="unknown_key")
    - 필수 키(기본값 없음) 누락: ConfigError(violated_rule="missing_required")
    - 타입 불일치(문자열 숫자, bool을 숫자로): ConfigError(violated_rule="type_mismatch"), 암묵 변환 없음
    - NaN·Inf 값: ConfigError(violated_rule="non_finite")
    - synthesis.method가 레지스트리에 없음: ConfigError(key="synthesis.method", violated_rule="unknown_synthesis_method")
    - (P1-3) 새 키를 주지 않은 P0 config: 정규화본의 키 집합과 값이 P0와 같음
    - (P1-3) 표적 항목의 미등록 하위 키(예: texture.sigma): ConfigError(violated_rule="unknown_key")
    - (P1-2) 복소수 값이 [re, im] 두 실수 목록이 아님(스칼라, 세 원소, 문자열): ConfigError(violated_rule="type_mismatch")
    - (P1-2) radar.polarization·material.name이 열거값 밖(예: "RR", "granite"): ConfigError(violated_rule="invalid_choice")
    - (P1-2) P1-2 키를 주지 않은 config: 정규화본의 키 집합과 값이 P1-3과 같음
    - (P1-1) P1-1 키를 주지 않은 config: 정규화본의 키 집합과 값이 P1-2와 같음
    - (P1-1) surface의 미등록 하위 키, 표적 kind의 미등록 값: ConfigError(unknown_key / invalid_choice)
    - (P1-4) geo 키를 주지 않은 config: 정규화본의 키 집합과 값이 P1-1과 같음
    - (P1-4) geo 표적의 미등록 하위 키(dem·buildings·region·height_rule 안 포함): ConfigError(key=그 하위 키, unknown_key), 필수 하위 키(dem.file, buildings.file, region의 세 키) 없음: missing_required, 하위 값이 매핑이 아님: type_mismatch (3-Gate 2026-12-16)
    - scene.earth_curvature = "yes": ConfigError(key="scene.earth_curvature", violated_rule="type_mismatch"). P2-1 키가 없는 config: 정규화본·config_hash가 P1-5와 바이트 같음
    - (P2-2) refractivity {}: 블록에 기본값 315·7350이 들어감(구현 반영: 블록 안 키별 defaulted 표시는 없음)
    - (P2-2) surface_n −1, scale_height_m 0, rate_mm_h 0, rate_mm_h −1, height_m 9000: 각각 out_of_range(REQ-057·REQ-058 수락)
    - (P2-2) rain {rate_mm_h 10}: ConfigError(key="scene.atmosphere.rain.height_m", violated_rule="missing_required")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_config_validation.py::test_normalize_flags_defaulted_keys
      - tests/unit/test_config_validation.py::test_normalize_rejects_unknown_key
      - tests/unit/test_config_validation.py::test_normalize_converts_deg_to_rad
      - tests/unit/test_config_validation.py::test_p1_keys_normalized_with_units
      - tests/unit/test_config_validation.py::test_p1_keys_absent_keep_p0_normalized_keys
      - tests/unit/test_config_validation.py::test_p12_keys_normalized_with_complex_pairs
      - tests/unit/test_config_validation.py::test_p12_keys_absent_keep_p13_normalized_keys
      - tests/unit/test_config_validation.py::test_p11_keys_normalized_with_defaults
      - tests/unit/test_config_validation.py::test_p11_keys_absent_keep_p12_normalized_keys
      - tests/unit/test_config_validation.py::test_p14_geo_target_normalized_with_defaults
      - tests/unit/test_config_validation.py::test_p14_keys_absent_keep_p11_normalized_keys
      - tests/unit/test_config_validation.py::test_p14_geo_sub_keys_unknown_and_missing
      - tests/unit/test_config_validation.py::test_p14_geo_field_types_height_rule_and_one_geo_target
      - tests/unit/test_config_validation.py::test_p15_keys_normalised_with_units
      - tests/unit/test_config_validation.py::test_p21_keys_normalised_with_units
      - tests/unit/test_config_validation.py::test_config_hash_unchanged_without_p21_keys
      - tests/unit/test_config_validation.py::test_p22_keys_normalised_with_units_and_defaults
      - tests/unit/test_config_validation.py::test_p22_key_ranges_and_missing_rain_keys
      - tests/unit/test_config_validation.py::test_config_hash_unchanged_without_p22_keys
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
      - (P2-1) derived.flight_states: FlightStates | None, pulse_rule ∈ {legacy, beam_centre}, earth_curvature: bool
- Algorithm Summary:
    λ = c/f_c, θ_az = 0.886·λ/L_a, θ_el = 0.886·λ/H_a, B_D = 2v·θ_az/λ를 계산합니다. 해상도 단위는 거리 c/(2B)(지상 ÷ sinθ_i), 방위 λ/(2Ψ)이고 Ψ 기본값은 θ_az입니다.
    공칭 궤적의 첫·끝 펄스 위치에서 장면∪격자 꼭짓점까지 거리로 R_min/R_max를 구합니다. t_win = 2R_min/c − tp/2 − 16/B, 창 끝 = 2R_max/c + tp/2 + 16/B, n_fast = ceil(창 길이·f_s)입니다.
    n_rep = ceil(tp·f_s)입니다. n_pulses는 config 값을 쓰고, 없으면 ceil((방위 장면 길이 + R_max·Ψ)/v·PRF)입니다. P1-3 개정(2026-12-05): 3D 다각형 꼭짓점을 수신창·측면 검사·n_pulses 추정에 넣습니다. DerivedQuantities에 density_cell_slant_m2 = slant_res_unit_m·az_res_unit_m와 subapertures(SubapertureSpec 튜플, rad)를 더합니다. 기존 필드 값은 바뀌지 않습니다. P1-2 개정(2026-12-07): DerivedQuantities에 polarization(str | None)과 face_incidence_rad(dict[target_id → (θ_min, θ_max) | None])를 더합니다. face_incidence_rad는 scattering 면마다 UF-03-06 FaceFrame과 공칭 직선 궤적 p_k = p_0 + v·t_k(k = 0 … n_pulses − 1)로 UF-01-08을 불러 구합니다. 기존 필드 값은 바뀌지 않습니다. P1-1 개정(2026-12-10): DerivedQuantities에 meshes(dict[target_id, MeshSource]), raytracing_block_deg(사용자 값, 없으면 {0.8, 0.4, 0.2, 0.1, 0.05, 0.025}° 중 Ψ 이하인 가장 큰 값, 그것도 없으면 Ψ. update = pulse나 메시 없음은 None), mesh_face_incidence_rad(메시 rough scattering 면마다 UF-01-08)를 더합니다. 메시 꼭짓점을 수신창·측면 검사·n_pulses 추정에 넣고, max_order ≥ 2면 R_max에 (max_order − 1)·D/2를 더합니다(D = 메시 경계 상자 대각선, P11-D11). P1-4 개정(2026-12-14): geo 표적이면 IF-11(UF-11-07)을 불러 geo_scene을 채우고, 그 지형·건물을 장면 경계(수신창, 측면 검사, P11-D11 다중 반사 여유)와 mesh_face_incidence_rad에 building·mesh 표적과 같이 넣습니다. P1-5 개정(2026-12-17): 체적 표적이나 volume 분류가 있으면 DerivedQuantities.volume_cell_m2 = density_cell_slant_m2를 채우고, 체적 표적의 윗면 꼭짓점(바닥 + h_v)을 수신창·측면 검사·n_pulses 추정에 넣습니다. P2-1 개정(2026-12-18): flight_plan이면 UF-02-08과 UF-02-09(IF-09의 turbulence 스트림 함수로 Generator를 받음)로 FlightStates를 만들어 derived.flight_states에 두고, 관측 쪽·수신창·PRF·펄스 수 판정의 기하를 공칭 직선 대신 그 표본(생성 표본율)에서 구합니다. 이 판정이 실패하면 ConfigError의 detail에 run.seed와 모자란 여유(m 또는 표본)를 적습니다(P21-D2). pulse_rule은 flight_plan이면 beam_centre, 아니면 legacy입니다. beam_centre면 생성 표본에서 길이 축(자세 지향이면 UF-02-11 축의 a, 아니면 v/|v|)으로 UF-02-12를 판정 점(격자 네 모서리·중심과 점 표적)에 불러 점마다 ψ_c를 얻고, ψ = asin(d̂·u_ref)가 ψ_c ± Ψ/2를 지나는 경계 시각을 인접 생성 표본 사이 선형 보간으로 구해 모든 점 구간의 합집합 [t_a, t_b]를 정합니다. 양 끝을 각각 max(1 펄스, 0.01·Ψ에 해당하는 시간)만큼 넓혀 t0 = 중점, n_pulses = ceil((t_b − t_a)·PRF) + 1로 둡니다. u_ref는 [t_a, t_b] 안 생성 표본의 수평 속도 방향 평균으로 두 번 고정점 반복해 정합니다(IF-02가 펄스로 구하는 u_ref와 같은 구간). t0_s만 주면 n_pulses를, n_pulses만 주면 t0를 이 규칙으로 정합니다(감사 2026-12-19). 생성·빔 중심 UF가 낸 TrajectoryError는 ConfigError(key="platform.flight_plan", violated_rule="out_of_range", detail에 원래 메시지·t_s·run.seed)로 바꿔 올립니다. earth_curvature이면 장면 경계 점(표적 꼭짓점, 격자 모서리)을 UF-03-28로 옮겨 수신창·측면 검사에 씁니다. DerivedQuantities.earth_curvature를 채웁니다. 3-Gate(2026-12-19): 빔 중심 규칙에서 난 TrajectoryError와 생성 궤적 판정의 ConfigError(관측 쪽, 수신창, 펄스 수, 처리 개구 부족)는 validate_config가 감싸 detail에 run.seed를 붙이고, 처리 개구 부족에는 모자란 생성 표본 수("short by N samples")를 적습니다(A2, A7). flight_plan이면 관측 쪽을 개구 중심 한 점이 아니라 모든 펄스에서 판정합니다(펄스마다 수평 속도 × 위쪽, A8, `check_side_per_pulse`). earth_curvature이면 격자 위 9 × 9 점을 옮긴 높이의 최저·최고 평면 둘을 장면 경계에 더해 수신창이 굽은 격자를 담습니다(grid.z_span_m, A6). 입사각은 격자 중심 평면 그대로입니다. u_ref 고정점 반복은 여백을 넣기 전 구간 [t_a, t_b]의 생성 표본에서 합니다. IF-02가 펄스로 구하는 u_ref와의 차는 TURB0·CRAB0·선회·복합 장면에서 ≤ 4.0e-5 rad(Ψ의 0.29 %)라 펄스 범위 여백(0.01 Ψ)이 덮으므로 그대로 둡니다(A13). P2-2 개정(2026-12-21): UF-01-14를 통과하면 UF-04-21로 AtmosphereModel을 만들어 derived.atmosphere에 둡니다. refractivity가 있으면 수신창 경계 점(장면·격자 합집합)과 궤적의 첫·중앙·끝 펄스 위치 사이 한 다리 ΔL(UF-04-22·04-23)의 최댓값 ΔL_max를 구해 수신창 먼 끝을 ΔL_max·1.01만큼 늘리고 derived.atmosphere_window_m에 기록합니다(가까운 끝은 그대로, P22-D4). t_win_s·n_fast는 늘린 창으로 구합니다. 대기 블록이 없으면 atmosphere = None, atmosphere_window_m = 0이고 나머지 파생량은 비트 동일합니다.
- Edge Cases:
    - B = 0, v = 0, L_a·H_a ≤ 0 (스키마 범위를 통과했더라도): ZeroDivision 대신 ConfigError(violated_rule="degenerate_parameter")
    - 장면·격자 꼭짓점이 공칭 궤적의 반대편(look_side 반대쪽)에 있음: ConfigError(key="scene", violated_rule="scene_on_wrong_side")
    - 장면 크기 0(점표적 1개): 격자 범위만으로 R_min/R_max를 정하고 PSF 여유 ±16 단위가 그대로 보장됨
    - n_fast > 2³¹−1 또는 메모리 추정 초과: ConfigError(violated_rule="window_too_large", detail=추정 바이트)
    - (P1-3) 3D 꼭짓점이 레이더 반대쪽: ConfigError(violated_rule="scene_on_wrong_side")
    - (P1-3) 부개구가 없으면 subapertures = 빈 튜플
    - (P1-2) polarization이 없거나 scattering 면이 없음: polarization = None, face_incidence_rad = 빈 dict
    - (P1-1) Ψ = 0.39°(X, aperture_fraction 0.25)이고 block_deg 없음: 0.2°
    - (P1-1) 메시 꼭짓점이 레이더 반대쪽: ConfigError(violated_rule="scene_on_wrong_side")
    - (P1-1) 메시 표적 없음: meshes = 빈 dict, raytracing_block_deg = None, 나머지 값 불변
    - (P1-4) geo 표적 없음: geo_scene = None, 나머지 값 불변
    - (P1-4) GEOREG0: 수신창이 지형 최고점(기복 59.5 m)과 72 m 건물을 담음
    - (P2-1) TURB0 같은 기하에서 PRF가 모자란 seed: ConfigError(key="radar.prf_hz", violated_rule="echo_exceeds_pri", detail에 "run.seed=<n>, short by <m> m"). IF-01의 수신창은 생성 펄스 위치로 만들므로 여기서 scene_outside_window는 생기지 않습니다(3-Gate 2026-12-19, A7). 빔 중심이 생성 구간의 첫·끝 표본에 걸려 처리 개구를 다 덮을 수 없음: ConfigError(key="platform.flight_plan.segments", violated_rule="out_of_range", detail="flight too short for processed aperture, short by <N> samples (run.seed=<n>)")
    - (P2-1) TURB0의 x = ±20 m 표적: 기본 펄스 범위가 그 표적의 처리 개구까지 덮어 APERTURE_TRUNCATED 없음. t0_s만 준 config: n_pulses는 빔 중심 규칙의 길이
    - (P2-1, 3-Gate 2026-12-19) 왼쪽 bank 30°에 오른쪽 look 75°(빔이 수평선 위) 또는 70 s 45° 선회(u_ref 정의 불가): ConfigError(key="platform.flight_plan", violated_rule="out_of_range", detail에 원래 메시지·t_s·run.seed)
    - (P2-2) 굴절률 없이 gases·rain만: 창을 늘리지 않음(atmosphere_window_m = 0)
    - (P2-2) ATM0F(곡률, 경사거리 약 46 km): ΔL_max(약 7.2 m)가 PSF 여유(약 4 m)보다 커도 먼 끝 에코가 창 안
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_config_validation.py::test_derived_beamwidth_and_doppler_bandwidth
      - tests/unit/test_config_validation.py::test_receive_window_covers_scene_and_grid_with_margin
      - tests/unit/test_config_validation.py::test_single_point_scene_keeps_psf_margin
      - tests/unit/test_config_validation.py::test_derived_includes_slant_cell_and_subapertures
      - tests/unit/test_config_validation.py::test_receive_window_covers_3d_polygon_vertices
      - tests/unit/test_config_validation.py::test_derived_face_incidence_range_on_nominal_track
      - tests/unit/test_config_validation.py::test_default_block_deg_not_above_processed_aperture
      - tests/unit/test_config_validation.py::test_receive_window_extended_for_multibounce
      - tests/unit/test_config_validation.py::test_geo_scene_extents_enter_receive_window
      - tests/unit/test_config_validation.py::test_volume_target_top_widens_receive_window
      - tests/unit/test_config_validation.py::test_flight_plan_derives_from_generated_trajectory
      - tests/unit/test_config_validation.py::test_beam_centre_pulse_default_covers_aperture
      - tests/unit/test_config_validation.py::test_receive_window_error_reports_seed_and_margin
      - tests/unit/test_config_validation.py::test_curvature_moves_scene_bounds
      - tests/unit/test_config_validation.py::test_beam_centre_pulse_default_covers_grid_azimuth_extent
      - tests/unit/test_config_validation.py::test_beam_centre_partial_pulse_keys
      - tests/unit/test_config_validation.py::test_receive_window_uses_generated_pulse_positions
      - tests/unit/test_p21_config_rules.py::test_beam_centre_trajectory_errors_become_config_errors_with_seed
      - tests/unit/test_p21_config_rules.py::test_flight_geometry_errors_carry_run_seed_and_shortfall
      - tests/unit/test_p21_config_rules.py::test_side_check_on_every_pulse
      - tests/unit/test_earth_curvature.py::test_receive_window_regions_bracket_the_curved_grid
      - tests/unit/test_config_validation.py::test_receive_window_far_end_extended_by_excess_path
      - tests/unit/test_config_validation.py::test_atmosphere_model_in_derived_only_with_atmosphere_block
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
    선택된 합성 방식의 supported_backends에 요청 backend가 없으면 거부하고, receiver.filter가 raised_cosine이면 통과 대역 (1 − rolloff)·f_s/2 ≥ B/2를 확인합니다. P1-3 개정(2026-12-05): texture·microstructure·epoch 범위(out_of_range), microstructure_too_large(분포면 면 내 ≤ 0.5·min(ρ_r, ρ_az), 점표적 각 성분 ≤ max(ρ_r, ρ_az), P1-D2·Q-22), unknown_target, ambiguous_polygon_height, outside_beam(|center| + width/2 > θ_az/2), outside_processed_aperture, missing_subaperture 규칙을 기존 규칙 뒤에 고정 순서로 더합니다. GRID_SURFACE_HEIGHT_MISMATCH는 P0 형식 면에만 적용합니다. P1-2 개정(2026-12-07): 기존 규칙 뒤에 고정 순서로 다음을 판정합니다. out_of_range·non_finite(새 수치 키), conflicting_fields(sigma0_db와 scattering 공존, material에 name과 eps 공존), missing_required(둘 다 없음, scattering에 material 없음, material만 있음, material에 name과 eps가 모두 없음(key=…material.name), scattering 면·scattering_matrix·orientation_deg가 있는데 radar.polarization 없음), unknown_key(dihedral 밖 orientation_deg), non_reciprocal(|S_hv − S_vh| > 1e-12·max|S_pq|), degenerate_parameter(S 원소가 모두 0), model_out_of_validity(SPM ks < 0.3·gaussian √2·s/l < 0.3, Oh 0.1 ≤ ks ≤ 6·재질 soil, water는 SPM만, derived.face_incidence_rad가 SPM [0°, 70°]·Oh [10°, 70°] 안). 경고 DIELECTRIC_EXTRAPOLATED(soil이고 f_c < 1.4 GHz 또는 f_c > 10 GHz, water이고 f_c ≥ 8 GHz 또는 0 < S < 4 ‰·S > 35 ‰ 또는 T ∉ [5, 30] °C)와 OH_KL_OUTSIDE_DATA(Oh이고 corr_length_m가 있으며 kl ∉ [2.6, 19.7]), OH_MV_OUTSIDE_DATA(Oh이고 m_v ∉ [0.09, 0.31]), OH_LOW_INCIDENCE(Oh이고 face_incidence_rad 최솟값 < 20°)를 더합니다(Q-28). 앞면 펄스가 없는 scattering 면(face_incidence_rad = None)은 유효 범위 판정에서 뺍니다. P1-1 개정(2026-12-10): 메시 rough 면은 face_incidence 유효 범위 검사에서 빼고 UF-01-10이 하한만 봅니다. 새 규칙은 없습니다. P2-1 개정(2026-12-18): PRF·단일 PRI 규칙의 기하(R_min, R_max, 속도)를 flight_plan이면 derived.flight_states의 생성 궤적에서 구합니다. 규칙 이름과 식은 그대로입니다. 자세 지향의 부개구는 center_deg를 ψ_c 기준 상대값으로 보므로 outside_beam·outside_processed_aperture 식을 바꾸지 않습니다(P21-D9). P2-2 개정(2026-12-21): 단일 PRI 규칙(수신창 + 펄스 폭 ≤ PRI)을 UF-01-03이 늘린 창으로 판정합니다(규칙 이름 불변). P2-2 키의 조합·높이 규칙은 UF-01-14가 판정합니다.
- Edge Cases:
    - 경계값 정확히 일치(f_s = 1.2B, PRF = 1.2B_D): 통과(≥ 비교), 시험으로 고정
    - raised_cosine 통과 대역 < B/2(예: rolloff 0.2, f_s = 1.2B): ConfigError(key="receiver.filter", violated_rule="receiver_passband_below_band")
    - 규칙 여러 개 동시 위반: 고정 순서상 첫 규칙만 보고하고 detail에 나머지 위반 수 기재
    - fast 모드 + output.products에 raw 포함: ConfigError(key="output.products", violated_rule="raw unavailable in fast mode")
    - backend="gpu"인데 방식이 cpu만 지원: ConfigError(key="synthesis.method", violated_rule="backend_not_supported")
    - (P1-3) 부개구 경계 정확히 |center| + width/2 = θ_az/2: 통과(≤ 비교)
    - (P1-3) m = 1 또는 nu = 0 또는 patch_m = 0: ConfigError(violated_rule="out_of_range")
    - (P1-3) 점표적 D = 1 m(GEOM0 X 처리 개구 0.5 빔, max(ρ_r, ρ_az) ≈ 1.13 m): 통과(REQ-019 고립 표적 시험 config)
    - (P1-2) ks = 0.3 정확히(SPM): 거부(< 비교), Oh ks = 0.1·6 정확히: 통과(≤ 비교), θ_loc = 70° 정확히: 통과
    - (P1-2) REQ-027 수락 3의 여섯 config: 차례로 model_out_of_validity, model_out_of_validity, out_of_range, missing_required, conflicting_fields, out_of_range
    - (P1-2) metal 재질의 SPM 면: 통과(완전 도체 극한), metal·water의 Oh 면: model_out_of_validity
    - (P1-2, Q-28) 경고 경계: Oh m_v = 0.09·0.31 정확히와 θ_loc 최솟값 = 20° 정확히는 경고 없음, water S = 4·35 ‰와 T = 5·30 °C 정확히는 경고 없음, S = 0은 경고 없음(증류수 식), soil f_c = 10 GHz 정확히는 경고 없음
    - (P1-1) 메시가 아닌 P1-2 면의 θ_loc > 70°: 지금처럼 model_out_of_validity
    - (P2-1) flight_plan의 선회 구간에서 R_max가 공칭 직선보다 커져 단일 PRI 규칙을 어김: ConfigError(violated_rule은 지금과 같은 이름)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_config_validation.py::test_nine_violation_types_each_raise_matching_rule
      - tests/unit/test_config_validation.py::test_boundary_values_pass
      - tests/unit/test_config_validation.py::test_taylor_nbar_and_height_mismatch_warnings
      - tests/unit/test_fast_mode.py::test_fast_mode_raw_request_rejected
      - tests/unit/test_config_validation.py::test_receiver_filter_passband_rule
      - tests/unit/test_config_validation.py::test_p1_rule_violations_each_raise_matching_rule
      - tests/unit/test_config_validation.py::test_subaperture_outside_beam_rejected
      - tests/unit/test_config_validation.py::test_point_microcluster_1m_accepted_surface_limit_enforced
      - tests/unit/test_config_validation.py::test_p12_rule_violations_each_raise_matching_rule
      - tests/unit/test_config_validation.py::test_p12_validity_boundaries_and_warnings
      - tests/unit/test_config_validation.py::test_flat_face_upper_incidence_limit_unchanged
      - tests/unit/test_config_validation.py::test_prf_rules_use_generated_flight
      - tests/unit/test_config_validation.py::test_single_pri_rule_uses_atmosphere_extended_window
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
    P1-3 개정(2026-12-05): `omit_when_absent` 키는 사용자가 주지 않았으면 해시 직렬화에서 뺍니다. 그래서 새 키가 없는 P0 config의 config_hash는 P1-3 전과 같습니다. 주면 값과 단위가 그대로 해시에 들어갑니다. P1-2 개정(2026-12-07): radar.polarization은 `omit_when_absent`이고 표적 하위 필드는 주지 않으면 정규화본에 생기지 않으므로, P1-2 키가 없는 config는 해시 직렬화가 그대로입니다. 복소수는 [re, im] 실수 쌍으로 직렬화합니다.
- Edge Cases:
    - −0.0과 0.0: 0.0으로 정규화한 뒤 직렬화
    - 키 삽입 순서만 다른 두 config: 같은 해시
    - ndarray·tuple 값: list로 바꿔 직렬화하고, 그 밖의 비직렬화 형은 ConfigError(violated_rule="unhashable_value")
    - (P1-3) P0 기준 config 5종: config_hash가 P1-3 전 기록값과 같음
    - (P1-2) polarization만 다른 두 config: config_hash가 다름(UF-08-30은 polarization을 뺀 정규화본의 해시로 묶음을 확인)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_config_validation.py::test_hash_stable_under_key_order
      - tests/unit/test_config_validation.py::test_hash_differs_on_value_change
      - tests/unit/test_config_validation.py::test_config_hash_unchanged_without_p1_keys
      - tests/unit/test_config_validation.py::test_config_hash_unchanged_without_p12_keys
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

### P1-2 추가 (2026-12-07)

- UF-ID: UF-01-08
- Parent IF: IF-01
- Goal: 평면 면이 레이더를 향하는 펄스들에서 국부 입사각의 최소·최대를 구한다
- I/O Contract:
    Input:
      - face: FaceFrame (UF-03-06), origin_m float64 [3], u·v·normal float64 [3] 단위벡터, uv_m float64 [M, 2] m
      - pos_m: ndarray float64, m, [K, 3] ENU, K ≥ 1 (IF-01은 공칭 직선 궤적, IF-02는 실궤적)
    Output:
      - incidence_range: tuple[float64, float64] rad, 0 ≤ θ_min ≤ θ_max < π/2 | None(앞면 펄스 없음)
      - n_front_pulses: int, 앞면 펄스 수 ∈ [0, K]
- Algorithm Summary:
    펄스마다 h_k = n̂·(p_k − origin)를 구합니다. 면 위 모든 점에서 cos θ = h_k/|p_k − x|이므로 앞뒤 판정은 면 전체에 같고, h_k > 0인 펄스만 씁니다.
    θ_max는 꼭짓점까지 최대 거리 d_max에서 arccos(h_k/d_max)입니다. θ_min은 p_k를 면에 내린 발이 다각형 안이면 0이고, 밖이면 발에서 다각형 경계까지 최단거리 e로 arccos(h_k/√(h_k² + e²))입니다. 전 펄스에 대해 최소·최대를 냅니다(분해 문서의 펄스·꼭짓점 표본 근사를 정확 극값으로 바꿈).
    P1-1 개정(2026-12-10): building 면은 다각형 FaceFrame으로 지금처럼 부르고, inline·파일 메시 그룹은 삼각형마다 불러 최솟값·최댓값을 합칩니다(호출자가 반복, 이 UF의 식은 불변). P1-5 개정(2026-12-17): bragg_wind 면(체적 표적 바닥 포함)의 국부 입사각 범위도 다른 scattering 면과 같은 식으로 냅니다.
- Edge Cases:
    - 모든 펄스에서 h_k ≤ 0(등진 면): None, n_front_pulses = 0 반환, 오류 아님(유효 범위 판정에서 빠짐)
    - h_k = 0 정확히(시선이 면 안에 놓임): 등진 펄스로 처리(P1-3 halfspace의 los·n̂ = 0 규약과 같음)
    - K < 1, pos_m 비유한, 형상 불일치, normal이 단위벡터가 아님(|‖n̂‖ − 1| > 1e-9): RadarSimError(detail="invalid incidence-range input"), 내부 불변식 위반
    - 발이 다각형 경계 위(e = 0): θ_min = 0
    - (P1-1) 그룹의 모든 삼각형이 등짐: None
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_surface_scattering_models.py::test_face_incidence_range_flat_face_matches_look_angles
      - tests/unit/test_surface_scattering_models.py::test_face_incidence_range_matches_dense_grid_bruteforce
      - tests/unit/test_surface_scattering_models.py::test_face_incidence_range_backfacing_returns_none
      - tests/unit/test_surface_scattering_models.py::test_mesh_group_incidence_range_is_union_of_triangles
      - tests/unit/test_surface_scattering_models.py::test_bragg_face_incidence_range_reported
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

### P1-1 추가 (2026-12-10)

- UF-ID: UF-01-09
- Parent IF: IF-01
- Goal: 메시 표적 명세나 OBJ·STL 파일을 읽어 ENU 좌표의 MeshSource를 만든다
- I/O Contract:
    Input:
      - spec: dict, {vertices_m [[x, y, z]] m, triangles [[i, j, k]] 0부터, triangle_groups [str]?} 또는 {file: str, units_m: float64 > 0, transform?: {translate_m [3] m, yaw_rad float64 rad}}
      - base_dir: Path, config 파일의 디렉터리(config가 dict면 작업 디렉터리), 상대 경로의 기준
    Output:
      - source: MeshSource, vertices_m float64 [V, 3] m, triangles int64 [T, 3](모든 MeshSource 공통, SceneMesh에서 int32), tri_group int32 [T], 나머지는 if_list.md 공통 데이터형 (3-Gate 2026-12-16)
      - warnings: list[tuple[str, str]], (code, detail), code ∈ {MESH_SKIPPED_STATEMENTS, MESH_NORMAL_MISMATCH}
- Algorithm Summary:
    확장자(.obj | .stl, 대소문자 무시)로 파서를 고릅니다. OBJ는 v·f·usemtl을 읽고, f의 꼭짓점은 첫 번호만 쓰며(v, v/vt, v//vn, v/vt/vn), 음수는 그 줄까지 읽은 꼭짓점 수 기준 상대 번호입니다. 삼각형보다 큰 다각형은 첫 꼭짓점 부채꼴로 나눕니다.
    STL은 84 + 50·n = 파일 길이면 binary, 아니면 ASCII(solid·facet 문법)로 읽고, 좌표가 비트 일치하는 꼭짓점을 처음 나온 순서로 합칩니다. 저장 법선과 감김 법선의 내적이 음수인 삼각형 비율을 normal_mismatch_fraction에 둡니다.
    좌표 × units_m → z축 yaw 회전 → translate 순서로 변환합니다. 파일 바이트의 SHA-256을 기록합니다. 그룹이 없으면 "default" 하나입니다.
- Edge Cases:
    - 파일 없음·읽기 실패: ConfigError(violated_rule="source_unreadable")
    - .ply 등 다른 확장자: ConfigError(violated_rule="unsupported_format")
    - 문법 오류(숫자 아님, f 꼭짓점 2개 이하, binary 길이 부족): ConfigError(violated_rule="parse_error", detail=줄 번호 또는 바이트 위치)
    - units_m 없음: ConfigError(violated_rule="missing_required")
    - OBJ의 무시 목록(빈 줄, #, mtllib, o, g, s, vt, vn) 밖의 문장: 건너뛰고 개수를 MESH_SKIPPED_STATEMENTS로 경고
    - 저장 법선이 0벡터인 STL 삼각형: 불일치로 세지 않음
    - normal_mismatch_fraction > 0.01: MESH_NORMAL_MISMATCH 경고, 법선은 감김 순서 그대로
    - 머리가 "solid"로 시작하는 binary STL: 길이 규칙으로 binary로 읽음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_mesh_input.py::test_mesh_file_syntax_errors_name_the_line
      - tests/unit/test_mesh_input.py::test_box0_from_five_sources_has_same_geometry
      - tests/unit/test_mesh_input.py::test_obj_face_forms_and_negative_indices
      - tests/unit/test_mesh_input.py::test_obj_usemtl_groups_and_polygon_fan
      - tests/unit/test_mesh_input.py::test_obj_skipped_statements_warn_with_count
      - tests/unit/test_mesh_input.py::test_stl_binary_starting_with_solid_is_read_as_binary
      - tests/unit/test_mesh_input.py::test_stl_normal_mismatch_warns
      - tests/unit/test_mesh_input.py::test_units_yaw_translate_order
      - tests/unit/test_mesh_input.py::test_missing_file_and_unknown_extension_raise
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-10
- Parent IF: IF-01
- Goal: 정규화 config의 메시 표적·raytracing 키에 P1-1 경계 조건 규칙을 적용해 위반을 거부한다
- I/O Contract:
    Input:
      - normalized: Mapping[str, ConfigValue], UF-01-02 출력
      - derived: DerivedQuantities, meshes·mesh_face_incidence_rad(rad)·processed_aperture_rad(rad) 포함
    Output:
      - warnings: list[tuple[str, str]], UF-01-09 경고를 표적 순서로 모은 목록; 위반이 있으면 반환 대신 ConfigError
- Algorithm Summary:
    UF-01-04 뒤에 다음 순서로 판정하고 첫 위반에서 ConfigError를 냅니다. (1) raytracing 키 조합, (2) 표적마다 형상, (3) surface, (4) 편파 필요, (5) 국부 입사각 하한.
    형상은 밑면 단순 다각형·반시계·꼭짓점 ≥ 3, height_m > 0, walls 길이 ∈ {1, 밑면 변 수}, 인덱스 ∈ [0, V)와 서로 다름, 삼각형 넓이 ≥ 1e-6 m², 장면 삼각형 합 ≤ 2·10⁶입니다. surface는 rough(sigma0_db와 scattering 중 하나, scattering이면 material)와 smooth(material만)이고, scattering이면 P1-2 모델 유효 범위(ks, √2·s/l, 재질)를 UF-01-04와 같은 함수로 봅니다.
    violated_rule 이름은 assumptions_and_constraints_p1.md P1-1 경계 조건표 그대로입니다. P1-4 개정(2026-12-14): geo 표적을 메시 표적 부류로 셉니다(raytracing.max_order 필수, raytracing 허용). 펼친 지형·건물 삼각형을 장면 삼각형 상한에 넣습니다.
- Edge Cases:
    - 메시 표적이 없는데 raytracing이 있음: ConfigError(key="raytracing", violated_rule="unknown_key")
    - 메시 표적이 있는데 raytracing.max_order 없음: ConfigError(key="raytracing.max_order", violated_rule="missing_required"), {1, 2, 3} 밖: invalid_choice
    - smooth 면이 있거나 max_order ≥ 2인데 radar.polarization 없음: ConfigError(key="radar.polarization", violated_rule="missing_required")
    - smooth 그룹에 sigma0_db·scattering·density가 있음: ConfigError(violated_rule="conflicting_fields"), material 없음: missing_required
    - 넓이 1e-8 m² 삼각형, 같은 인덱스, 자기 교차·시계 방향 밑면: ConfigError(violated_rule="degenerate_parameter")
    - 사용자 block_deg = Ψ 정확히: 통과(≤ 비교), 초과·0 이하: out_of_range
    - 메시 rough Oh 면의 θ_loc 최솟값 < 10°: ConfigError(violated_rule="model_out_of_validity"). 상한 70° 초과(옆벽 89°)는 통과
    - 메시 표적도 raytracing도 없는 config: 아무 판정도 하지 않음(기존 경로)
    - (P1-4) geo 표적만 있고 raytracing.max_order 없음: ConfigError(missing_required)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_mesh_input.py::test_invalid_mesh_target_raises_its_rule
      - tests/unit/test_mesh_input.py::test_face_id_clash_and_triangle_limit_are_refused
      - tests/unit/test_mesh_input.py::test_req031_nine_invalid_configs_raise_expected_rules
      - tests/unit/test_mesh_input.py::test_grazing_side_wall_config_is_accepted
      - tests/unit/test_mesh_input.py::test_oh_face_below_ten_degrees_is_rejected
      - tests/unit/test_mesh_input.py::test_footprint_winding_and_self_intersection
      - tests/unit/test_mesh_input.py::test_block_deg_boundary_at_processed_aperture
      - tests/unit/test_mesh_input.py::test_config_without_mesh_skips_mesh_rules
      - tests/unit/test_mesh_input.py::test_geo_target_counts_as_mesh_target
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


### P1-4 추가 (2026-12-14)

- UF-ID: UF-01-11
- Parent IF: IF-01
- Goal: geo 표적과 frame·truth_maps 요청에 P1-4 경계 조건 규칙을 적용해 위반을 거부한다
- I/O Contract:
    Input:
      - normalized: Mapping[str, ConfigValue], UF-01-02 출력(geo 표적, frame.lat0_deg·lon0_deg의 defaulted 표시, output.products)
      - derived: DerivedQuantities, geo_scene: GeoScene | None
    Output:
      - None; 위반이 있으면 ConfigError
- Algorithm Summary:
    다음 순서로 판정하고 첫 위반에서 ConfigError를 냅니다. (1) geo 표적 수 ≤ 1, (2) frame 직접 지정, (3) region 중심과 frame 원점의 수평 거리 ≤ 5 km(측지 → ENU, UF-06-04), (4) ground surface가 rough, (5) truth_maps 요청에 geo 표적이 있음. (1)~(3)은 파일을 읽기 전, UF-01-10보다 먼저 봅니다(IF-11이 frame으로 좌표를 옮기므로). (4)·(5)는 UF-01-10 뒤입니다 (3-Gate 2026-12-16).
    파일·CRS·nodata·DEM 범위 오류는 IF-11(UF-11-07)이 이미 ConfigError로 냈으므로 다시 보지 않습니다.
- Edge Cases:
    - geo 표적 둘: ConfigError(key="scene.targets", violated_rule="conflicting_fields")
    - frame.lat0_deg 또는 lon0_deg가 기본값(defaulted = true): ConfigError(key="frame.lat0_deg" | "frame.lon0_deg", violated_rule="missing_required")
    - region 중심이 frame에서 5 km 넘게 떨어짐: ConfigError(key="…region", violated_rule="out_of_range"), 정확히 5 km는 통과
    - ground가 smooth: ConfigError(key="…ground.surface", violated_rule="conflicting_fields")
    - geo 표적 없이 output.products에 truth_maps: ConfigError(key="output.products", violated_rule="missing_required", detail "truth_maps needs a geo target")
    - geo 표적이 없는 config: 아무 판정도 하지 않음(기존 경로)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_geo_input.py::test_geo_rules_reject_two_geo_targets_and_smooth_ground
      - tests/unit/test_geo_input.py::test_geo_rules_need_frame_and_region_within_5_km
      - tests/unit/test_geo_input.py::test_truth_maps_product_needs_geo_target
      - tests/unit/test_geo_input.py::test_config_without_geo_skips_geo_rules
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


### P1-5 추가 (2026-12-17)

- UF-ID: UF-01-12
- Parent IF: IF-01
- Goal: 체적 표적, bragg_wind 면, geo land_cover의 P1-5 경계 조건 규칙을 적용해 위반을 거부한다
- I/O Contract:
    Input:
      - normalized: Mapping[str, ConfigValue], UF-01-02 출력(kind volume 표적, scattering bragg_wind, geo.land_cover, radar.polarization)
      - derived: DerivedQuantities(face_incidence_rad, mesh_face_incidence_rad, geo_scene: GeoScene | None)
    Output:
      - None; 위반이 있으면 ConfigError
- Algorithm Summary:
    표적 목록 순서로 판정하고 첫 위반에서 ConfigError를 냅니다. 체적 표적: h_v (0, 60] m·κ_e (0, 10] dB/m·γ⁰_v [−40, 0] dB(out_of_range), radar.polarization(missing_required), ground rough(smooth면 conflicting_fields), 다른 다각형 표적(분포면·체적 바닥)과 겹침(UF-11 polygons_overlap 판정, conflicting_fields).
    bragg_wind 면: material.name = water(invalid_choice), U10 [2, 20] m/s·wind_dir_deg [0, 360)(out_of_range), 국부 입사각 범위 [20°, 70°](model_out_of_validity, 메시 rough 면은 하한만). geo land_cover: GeoScene.land_cover.codes_in_region에 water·volume 분류가 있으면 radar.polarization(missing_required). 영역에 없는 분류는 판정하지 않습니다.
    파일·CRS·격자·분류표 덮임 오류는 IF-11(UF-11-07)이 이미 ConfigError로 냈으므로 다시 보지 않습니다. 3-Gate(2026-12-18): 판정 순서는 (1) 체적 표적 범위·채널·지면, (2) 다각형 겹침(분포면은 2D·3D 다각형 모두 xy 투영), (3) bragg_wind 면, (4) land_cover 분류입니다. 각 단계 안에서는 표적 목록 순서입니다. bragg 재질 water에 water 매개변수가 없으면 material.water missing_required입니다. land_cover 분류 오류의 키는 scene.targets[i].land_cover.classes.<코드>…입니다.
- Edge Cases:
    - h_v = 0 또는 60.001 m, κ_e = 0 또는 10.1 dB/m, γ⁰_v = +3 dB: ConfigError(key="…canopy_height_m" | "…extinction_db_per_m" | "…gamma0_db", violated_rule="out_of_range"), h_v = 60 m·γ⁰_v = 0 dB는 통과
    - radar.polarization 없이 체적 표적: ConfigError(key="radar.polarization", violated_rule="missing_required")
    - 체적 표적 다각형이 분포면과 한 변을 공유(넓이 겹침 0): 통과, 넓이가 겹치면 conflicting_fields
    - bragg_wind 면의 material이 soil: invalid_choice. U10 = 1 m/s 또는 wind_dir_deg = 360: out_of_range. 국부 입사각 15°: model_out_of_validity
    - land_cover의 water 분류가 영역에 없으면 polarization 없이도 통과
    - P1-5 키가 없는 config: 아무 판정도 하지 않음(기존 경로)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_volume_config_rules.py::test_overlap_rule_includes_3d_polygon_surfaces
      - tests/unit/test_volume_config_rules.py::test_land_cover_class_keys_and_water_parameters
      - tests/unit/test_volume_config_rules.py::test_volume_target_ranges_and_polarization
      - tests/unit/test_volume_config_rules.py::test_volume_target_overlap_and_smooth_ground_rejected
      - tests/unit/test_volume_config_rules.py::test_bragg_wind_material_wind_and_incidence_rules
      - tests/unit/test_volume_config_rules.py::test_land_cover_classes_outside_region_are_not_checked
      - tests/unit/test_volume_config_rules.py::test_config_without_p15_keys_skips_rules
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


### P2-1 추가 (2026-12-18)

- UF-ID: UF-01-13
- Parent IF: IF-01
- Goal: 비행 계획·난류·자세 지향·장착 스퀸트·곡률·플랫폼 산출물 키에 P2-1 경계 조건과 조합 규칙을 적용해 위반을 거부한다
- I/O Contract:
    Input:
      - normalized: Mapping[str, ConfigValue], UF-01-02 출력(platform.mode, platform.flight_plan, platform.attitude.antenna, platform.external.source, radar.mount_squint_deg, scene.earth_curvature, output.products)
      - derived: DerivedQuantities(flight_states: FlightStates | None, earth_curvature: bool, pulse_rule)
    Output:
      - None; 위반이 있으면 ConfigError(key, value, violated_rule)
- Algorithm Summary:
    정해진 순서로 판정하고 첫 위반에서 멈춥니다. (1) 범위(out_of_range): P2-1 경계 조건표의 각 값, radar.mount_squint_deg ∉ [−45°, 45°], 그리고 생성 궤적 FlightStates.states의 ENU 속도 ∉ [50, 300] m/s·ENU z ∉ [500, 15 000] m·|롤| > 60°·|피치| > 30°(detail에 표본 시각과 run.seed). 진입 + 이탈 시간과 크랩 30° 한계는 생성 중 UF-02-08이 판정합니다(감사 2026-12-19).
    (2) 조합(conflicting_fields): flight_plan과 platform.position_m·speed_mps·heading_deg, attitude.antenna = velocity와 mount_squint ≠ 0, attitude.antenna ≠ velocity와 output.products의 truth_maps. (3) 출처(missing_required): body_fixed·stabilized인데 자세 출처 없음(flight_plan도 아니고 npz에 roll_deg·pitch_deg·yaw_deg 세 열이 다 있지도 않음. npz는 allow_pickle=False로 열어 키만 봄), platform_attitude인데 자세가 생길 출처 없음, platform_flight인데 flight_plan 아님.
    (4) earth_curvature이면 합성 표적마다 UF-03-28의 기준점 규칙으로 기준점을 구해 frame 원점에서 수평 50 km 밖이면 out_of_range(key = scene.targets[i]). 자세 지향의 부개구는 center를 ψ_c 기준으로 읽으므로 UF-01-04의 outside_beam·outside_processed_aperture 식을 그대로 둡니다(여기서 다시 판정하지 않음). P2-1 키가 하나도 없으면 아무것도 하지 않습니다. 구현 반영(2026-12-19): 판정 위치를 셋으로 나눴습니다. 필드 범위(1)는 정규화(UF-01-02, `config/platform.normalize_flight_plan`)에서, 조합·출처·50 km(2 ~ 4)는 파생량 계산 전에(`check_p21_rules`), 생성 궤적의 속도·고도·롤·피치(1의 뒷부분)는 생성 직후에(`check_generated_flight`) 판정합니다. 범위가 틀린 계획으로 생성기를 돌리지 않으려는 것이고, 규칙 이름과 키는 그대로입니다.
- Edge Cases:
    - bank_deg 45는 통과, 45.1이면 ConfigError(key="platform.flight_plan.segments[i].bank_deg", violated_rule="out_of_range")
    - V_a 50 m/s에 맞바람 40 m/s(대지 속도 10 m/s): ConfigError(key="platform.flight_plan", violated_rule="out_of_range", detail에 첫 표본 시각)
    - flight_plan에 platform.position_m을 함께 줌: conflicting_fields. velocity에 mount_squint_deg 0을 명시: 통과
    - body_fixed와 output.products의 truth_maps: ConfigError(key="output.products", violated_rule="conflicting_fields")
    - external npz에 roll_deg·yaw_deg 두 열만 있고 body_fixed: ConfigError(key="platform.external.source", violated_rule="missing_required"). npz 파일을 열 수 없으면 source_unreadable
    - earth_curvature의 표적 기준점이 정확히 50 km: 통과. 60 km: out_of_range. geo 표적은 기준점을 보지 않음
    - (3-Gate 2026-12-19, A1) platform.mode = flight_plan인데 platform.flight_plan이 없음: ConfigError(key="platform.flight_plan", violated_rule="missing_required")(KeyError가 아님)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_p21_config_rules.py::test_flight_plan_and_turbulence_ranges
      - tests/unit/test_p21_config_rules.py::test_generated_flight_speed_altitude_and_attitude_limits
      - tests/unit/test_p21_config_rules.py::test_conflicting_combinations
      - tests/unit/test_p21_config_rules.py::test_attitude_source_and_platform_products_required
      - tests/unit/test_p21_config_rules.py::test_curvature_reference_point_within_50km
      - tests/unit/test_p21_config_rules.py::test_config_without_p21_keys_skips_rules
      - tests/unit/test_p21_config_rules.py::test_flight_plan_mode_without_plan_is_missing_required
      - tests/unit/test_p21_config_rules.py::test_flight_plan_field_boundaries_pass_and_exact_keys
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

### P2-2 추가 (2026-12-21)

- UF-ID: UF-01-14
- Parent IF: IF-01
- Goal: 대기 블록과 결상 보상 키에 P2-2 조합 규칙과 높이 범위를 적용해 위반을 거부한다
- I/O Contract:
    Input:
      - normalized: Mapping[str, ConfigValue], UF-01-02 출력(scene.atmosphere.*, processing.atmosphere_compensation, radar.polarization). 키별 범위(surface_n, scale_height_m, rho0_gm3, rate_mm_h, height_m)와 rain 키의 필수 여부는 이미 UF-01-02가 판정한 값
      - derived: DerivedQuantities(수신창 경계 점 float64 [P,3] E, 궤적 안테나 위치 float64 [M,3] E(공칭 직선 또는 flight_states), earth_curvature)
    Output:
      - None; 위반이 있으면 ConfigError(key, value, violated_rule)
- Algorithm Summary:
    정해진 순서로 판정하고 첫 위반에서 멈춥니다. (1) processing.atmosphere_compensation이 사용자 값으로 있는데 scene.atmosphere가 없으면 conflicting_fields(key="processing.atmosphere_compensation"). (2) scene.atmosphere에 refractivity·gases·rain 중 하나도 없으면 missing_required(key="scene.atmosphere").
    (3) rain이 있는데 radar.polarization이 없으면 missing_required(key="radar.polarization")(P22-D6). (4) 경계 점과 안테나 위치의 높이(UF-04-22, 공통 규약 "좌표계")가 100 000 m를 넘으면 out_of_range(key="scene.atmosphere", detail에 높이와 점 종류). scene.atmosphere가 없으면 (1)만 봅니다. 구현 반영(2026-12-21): 판정 위치를 셋으로 나눴습니다. (1)·(3)은 정규화 직후(`config/atmosphere.check_atmosphere_rules`), (2)는 정규화(UF-01-02), (4)는 파생량 계산 안에서 궤적 펄스 위치와 수신창 경계 점이 정해진 뒤(`check_heights`)입니다. 규칙 이름과 키는 그대로입니다.
- Edge Cases:
    - scene.atmosphere 없이 processing.atmosphere_compensation false를 줌: 값과 무관하게 conflicting_fields
    - scene.atmosphere {}(하위 블록 없음): missing_required(key="scene.atmosphere")
    - gases {}만 있고 radar.polarization 없음: 통과(기체 감쇠는 편파와 무관)
    - 안테나 높이 정확히 100 000 m: 통과. 경계 점 z = −100 m(h < 0): 통과(프로파일은 h = 0 값)
    - P2-2 키가 하나도 없음: 아무것도 하지 않음(회귀 경로)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_p22_config_rules.py::test_compensation_without_atmosphere_conflicts
      - tests/unit/test_p22_config_rules.py::test_empty_atmosphere_block_missing_required
      - tests/unit/test_p22_config_rules.py::test_rain_requires_polarization_gases_do_not
      - tests/unit/test_p22_config_rules.py::test_height_limit_100km_boundary
      - tests/unit/test_p22_config_rules.py::test_config_without_p22_keys_skips_rules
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
    shape 일치(M ≥ 2)를 확인하고, diff(t) > 0, max diff(t) ≤ 1/50 s, 모든 값 유한, |vel| ∈ [50, 300] m/s, z ∈ [500, 15000] m를 차례로 검사합니다. P2-1 개정(2026-12-18): 외부 npz는 UF-02-07로 E에 옮긴 뒤 이 검사를 합니다. 그래서 속도 [50, 300] m/s·고도 검사는 입력 형식과 무관하게 ENU 속도와 ENU z로 합니다. attitude_rad가 있으면 같은 비유한 값 규칙과 롤·피치 한계(|롤| ≤ 60°, |피치| ≤ 30°)를 모든 입력 표본에 적용합니다(위반 → TrajectoryError(t_s = 첫 표본 시각)). UF-02-10은 펄스 시각에서 다시 검사합니다(감사 2026-12-19).
- Edge Cases:
    - M < 2 또는 [M,3] shape 불일치: TrajectoryError(detail="shape")
    - 같은 시각 중복·역행: TrajectoryError(t_s=첫 비단조 시각)
    - 한 구간이라도 간격 > 20 ms(표본율 < 50 Hz): TrajectoryError(t_s=그 구간 시작 시각)
    - NaN·Inf: TrajectoryError(t_s=해당 표본 시각)
    - (P2-1) 측지 npz의 h_m에 NaN: TrajectoryError(t_s = 그 표본 시각). 자세 열에 inf: TrajectoryError
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_trajectory.py::test_state_vectors_reject_non_monotonic
      - tests/unit/test_platform_trajectory.py::test_state_vectors_reject_low_rate_gap
      - tests/unit/test_platform_trajectory.py::test_state_vectors_reject_non_finite_and_speed
      - tests/unit/test_geodetic_trajectory.py::test_speed_altitude_checks_after_conversion
      - tests/unit/test_geodetic_trajectory.py::test_attitude_limits_checked_on_samples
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
    속도는 같은 다항식의 시간 미분입니다. 구간 길이로 정규화한 s ∈ [0, 1]을 씁니다. P2-1 개정(2026-12-18): flight_plan이면 derived.flight_states.states(생성 표본율)를 같은 3차 Hermite 식으로 펄스 시각에 보간합니다. 식·외삽 거부는 그대로이고, 그래서 metadata의 펄스 위치가 platform_flight 배열을 Hermite 보간한 값과 1e-9 m 안에서 같습니다(REQ-052).
- Edge Cases:
    - t_k < t_0 또는 t_k > t_{M−1}: 외삽하지 않고 TrajectoryError(t_s=범위를 벗어난 첫 t_k)
    - t_k가 표본 시각과 정확히 일치: 그 표본 값을 그대로 반환(오차 0)
    - 가속도 1 g·저크 1 g/s 해석 곡선을 50 Hz로 표본화: 최대 위치 오차 ≤ 0.1 mm(REQ-013 기준)
    - (P2-1) 비행 계획 구간 합이 펄스 시간보다 짧음: TrajectoryError(t_s = 범위를 벗어난 첫 펄스 시각)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_trajectory.py::test_hermite_error_below_0p1mm_on_curved_path
      - tests/unit/test_platform_trajectory.py::test_hermite_no_extrapolation
      - tests/unit/test_platform_trajectory.py::test_hermite_exact_at_knots
      - tests/unit/test_flight_plan.py::test_pulses_interpolate_flight_states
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
      - (2026-12-07 선택) scattering 면이 있으면 validated_config의 면 꼭짓점에서 UF-03-06으로 FaceFrame을 만들어 씀(궤적과 무관한 함수라 IF-03과 병렬 실행에 지장 없음)
    Output:
      - geometry_ok: bool, 항상 True(위반 시 ConfigError)
- Algorithm Summary:
    max|vel|로 B_D를 다시 계산해 PRF ≥ 1.2·B_D를 확인하고, 펄스마다 장면∪격자 꼭짓점까지의 최소·최대 경사거리를 구합니다.
    모든 펄스에서 2R_max/c + tp ≤ 1/PRF와 [2R_min/c − tp/2, 2R_max/c + tp/2] ⊂ 고정 수신창을 검사합니다.
    P1-2 개정(2026-12-07): scattering 면마다 실궤적 pos_m으로 UF-01-08을 불러 θ_loc 범위를 다시 구하고, IF-01과 같은 유효 범위(SPM [0°, 70°], Oh [10°, 70°])를 판정합니다. 직선 궤적이면 IF-01 판정과 결과가 같아야 합니다. P1-1 개정(2026-12-10): 메시 rough scattering 면은 실궤적에서 θ_loc 하한(Oh 10°)만 재판정합니다. 수신창 검사의 꼭짓점에 메시 꼭짓점을 더하고, max_order ≥ 2면 R_max에 UF-01-03과 같은 여유를 더합니다. P1-4 개정(2026-12-14): 실궤적 재판정(PRI·수신창, 메시 rough 면 θ_loc 하한)에 geo_scene의 지형·건물을 building·mesh 표적과 같이 넣습니다. P1-5 개정(2026-12-17): bragg_wind 면의 국부 입사각 [20°, 70°]를 실궤적으로 재판정하고(model_out_of_validity, 메시 rough 면은 하한만), 수신창 재검사에 체적 표적 윗면 꼭짓점을 넣습니다. P2-1 개정(2026-12-18): flight_plan의 실궤적 재판정 규칙(PRI·수신창·입사각)은 그대로이고 궤적만 보간한 생성 궤적입니다. earth_curvature이면 재판정의 장면 점을 UF-03-28로 옮긴 위치로 씁니다(IF-01과 같은 점).
- Edge Cases:
    - 한 펄스라도 창을 벗어남: ConfigError(key="processing.receive_window", violated_rule="scene_outside_window", detail=첫 펄스 번호)
    - 순간 속도가 상승해 PRF 조건 위반: ConfigError(key="radar.prf_hz", violated_rule="prf_below_doppler_bandwidth")
    - 직선 궤적(이미 IF-01에서 판정): 같은 판정을 반복하되 결과가 일치해야 함(회귀 방어)
    - (P1-2) 실궤적의 θ_loc 범위가 모델 유효 범위 밖: ConfigError(key="scene.targets[<i>].scattering", violated_rule="model_out_of_validity", detail=면 id와 범위)
    - (P1-2) scattering 면이 없음: 추가 판정 없음(P1-3과 같은 결과)
    - (P1-1) 메시 옆벽의 θ_loc > 70°: 통과(IF-10이 블록 기여를 0으로 둠)
    - (P1-4) geo 표적 없음: 판정 불변
    - (P2-1) earth_curvature 장면을 곡률 없이 판정하면 통과하지만 옮긴 점으로는 수신창 밖인 경우: ConfigError(scene_outside_window) — 옮긴 점으로 판정
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_trajectory.py::test_volume_ground_rechecked_on_actual_trajectory
      - tests/unit/test_platform_trajectory.py::test_geometry_recheck_detects_window_exit
      - tests/unit/test_platform_trajectory.py::test_geometry_recheck_detects_prf_violation
      - tests/unit/test_platform_trajectory.py::test_geometry_recheck_face_incidence_validity_on_real_track
      - tests/unit/test_platform_trajectory.py::test_mesh_vertices_checked_against_receive_window
      - tests/unit/test_platform_trajectory.py::test_recheck_includes_geo_scene
      - tests/unit/test_platform_trajectory.py::test_bragg_incidence_rechecked_on_real_track
      - tests/unit/test_earth_curvature.py::test_trajectory_recheck_uses_moved_points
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
      - (P2-1) source에 flight_plan; attitude_rad: float64 [K,3] | None; antenna_axes: float64 [K,3,3] | None; aperture_ref: float64 [3] | None
- Algorithm Summary:
    입력 출처를 하나로 정합니다(API 인자 또는 config npz). 펄스 시각을 만든 뒤 mode에 따라 UF-02-02 또는 UF-02-03→04를 호출합니다.
    UF-02-05로 재검사하고, frame을 붙여 동결된 PlatformState를 반환합니다. P2-1 개정(2026-12-18): mode에 flight_plan을 더해 derived.flight_states.states를 UF-02-04로 보간합니다(source = flight_plan). external이면 UF-02-07로 옮긴 뒤 지금 경로입니다. 자세(attitude_rad)가 있으면 UF-02-10으로 펄스 자세를 채우고, attitude.antenna ≠ velocity이면 UF-02-11로 antenna_axes를 채웁니다. flight_plan이거나 attitude.antenna ≠ velocity이면 UF-02-12를 길이 축(antenna_axes[:, 0] 또는 v/|v|)과 빈 점 목록으로 불러 u_ref를 aperture_ref에 둡니다. 화소별 ψ_c는 IF-05·IF-06이 같은 함수로 구합니다. API 상태 벡터에 자세가 없는데 attitude.antenna ≠ velocity이면 거부합니다. 새 키가 없으면 세 선택 필드가 None이고 경로가 비트 동일합니다. REQ-055 공칭 궤적 대조는 같은 config에서 turbulence만 빼고 t0_s·n_pulses를 TURB0 실행의 metadata 값으로 고정해 이 UF로 PlatformState를 만들고(같은 t_k), UF-05-08에 TURB0 raw를 넣어 결상합니다.
- Edge Cases:
    - external인데 출처 없음: ConfigError(key="platform.external.source", violated_rule="missing_source")
    - API 인자와 config 경로가 둘 다 있음: ConfigError(violated_rule="ambiguous_source")
    - straight_line인데 state_vectors가 주어짐: ConfigError(violated_rule="unexpected_state_vectors")
    - (P2-1) API 인자 StateVectors에 attitude_rad가 없고 body_fixed: ConfigError(key="platform.attitude.antenna", violated_rule="missing_required"). external + velocity + 자세 열: attitude_rad만 채우고 antenna_axes·aperture_ref는 None(SLC 불변)
    - (3-Gate 2026-12-19, A5) P2-1 필드 없는 npz에 다른 필드(object dtype 포함)가 더 있음: t_s·pos_m·vel_mps와 P2-1 필드만 읽으므로 P1-5와 같이 통과
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_platform_trajectory.py::test_build_rejects_ambiguous_or_missing_source
      - tests/unit/test_platform_trajectory.py::test_build_returns_frozen_state_with_frame
      - tests/unit/test_platform_trajectory.py::test_build_flight_plan_state_fields
      - tests/unit/test_platform_trajectory.py::test_api_vectors_without_attitude_rejected_for_pointing
      - tests/unit/test_platform_trajectory.py::test_velocity_mode_keeps_optional_fields_none
      - tests/unit/test_geodetic_trajectory.py::test_legacy_npz_with_an_extra_object_field_still_loads
    Chain Verification:
      - tests/integration/test_external_trajectory_integration.py::test_external_vectors_to_platform_state
      - tests/e2e/test_curved_trajectory_focus_e2e.py::test_curved_external_trajectory_focuses_point_target
      - tests/integration/test_external_geodetic_integration.py::test_three_frames_give_same_platform_state_and_slc
      - tests/integration/test_attitude_pointing_integration.py::test_att0_pulse_peak_profile_matches_prediction
      - tests/e2e/test_turbulent_flight_e2e.py::test_turb0_nominal_trajectory_control_drops_3db
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

### P2-1 추가 (2026-12-18)

> 회전 규약(UF-02-07 ~ UF-02-12, UF-08-44 공통): R_{E←ECEF}는 frame(lat0, lon0)의 ENU 회전, R_{ECEF←NED(a)}는 항공기 위치 a의 측지 위도·경도로 만든 NED → ECEF 회전입니다. 자세는 ZYX 오일러 각(요 ψ, 피치 θ, 롤 φ), C_b^n = R_z(ψ)R_y(θ)R_x(φ)이고, 기체 좌표는 x 기수, y 오른쪽 날개, z 아래입니다. 축 배열 antenna_axes[k]의 행은 차례로 a(길이), e(높이), d(시선)입니다.

- UF-ID: UF-02-07
- Parent IF: IF-02
- Goal: 외부 npz의 ENU·ECEF·측지 상태 벡터와 자세 열을 장면 E 좌표의 StateVectors로 옮긴다
- I/O Contract:
    Input:
      - arrays: Mapping[str, ndarray] — t_s float64 s [M](단조 증가); frame: str | None ∈ {enu, ecef, geodetic}; enu·ecef면 pos_m float64 m [M,3], vel_mps float64 m/s [M,3]; geodetic이면 lat_deg, lon_deg float64 deg [M], h_m float64 m [M](타원체 높이), vel_ned_mps float64 m/s [M,3]; 선택 roll_deg, pitch_deg, yaw_deg float64 deg [M]
      - frame: EnuFrame(lat0_deg, lon0_deg, h0_m)
    Output:
      - state_vectors: StateVectors(t_s [M], pos_m [M,3] E m, vel_mps [M,3] E m/s, attitude_rad float64 [M,3] | None(롤, 피치, 요, NED(a) 기준 ZYX), frame_in ∈ {enu, ecef, geodetic})
- Algorithm Summary:
    ecef: pos_E = R_{E←ECEF}(X − X0), vel_E = R_{E←ECEF}·V(X0 = frame 원점 ECEF). geodetic: (φ, λ, h) → ECEF(UF-06-04와 같은 WGS84 식) → E, 속도는 R_{E←ECEF}·R_{ECEF←NED(φ,λ)}·vel_ned.
    자세 세 열이 있으면 deg → rad로 바꿔 attitude_rad에 둡니다(요는 그대로, 감싸지 않음). frame이 없거나 enu이면 pos_m·vel_mps 배열을 복사 없이 그대로 쓰고 frame_in = enu입니다(비트 동일).
- Edge Cases:
    - frame = "utm": ConfigError(key="platform.external.source", violated_rule="invalid_choice", detail="frame utm")
    - geodetic인데 h_m 또는 vel_ned_mps 없음, ecef인데 vel_mps 없음: ConfigError(violated_rule="missing_required", detail에 빠진 필드)
    - 자세 열이 셋 중 하나나 둘만 있음: ConfigError(violated_rule="missing_required", detail="attitude columns roll_deg, pitch_deg, yaw_deg")
    - 필드 길이가 t_s와 다름: ConfigError(violated_rule="shape_mismatch")
    - 비유한 값: 그대로 넘기고 UF-02-03이 TrajectoryError(첫 시각)로 거부
    - frame 없음·자세 열 없음: 입력 배열과 같은 객체·같은 바이트, attitude_rad = None
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_geodetic_trajectory.py::test_ecef_and_geodetic_match_enu_samples
      - tests/unit/test_geodetic_trajectory.py::test_frame_and_attitude_column_errors
      - tests/unit/test_geodetic_trajectory.py::test_enu_without_frame_is_bitwise_unchanged
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-08
- Parent IF: IF-02
- Goal: 비행 계획(시작점, 항적각, 대기 속도, 바람, 구간)으로 타원체 위 공칭 궤적과 공칭 자세를 생성한다
- I/O Contract:
    Input:
      - plan: Mapping, 정규화본 platform.flight_plan(start {lat_deg, lon_deg, h_m} | {position_m [2], h_m}, course_deg, airspeed_mps ∈ [50, 300], wind {speed_mps ∈ [0, 40], from_deg}?, segments [{kind ∈ {level, turn, climb}, duration_s > 0, bank_deg, roll_rate_deg_s, path_angle_deg, pitch_rate_deg_s}], sample_rate_hz ∈ [50, 1000]); 각도는 rad로 바꾼 값
      - frame: EnuFrame
    Output:
      - nominal: StateVectors(t_s [M] = i / f_s, i = 0 … M − 1, pos_m [M,3] E, vel_mps [M,3] E, attitude_rad [M,3] 공칭(롤 = 경사각, 피치 = 경로각, 요 = 대기 속도 방향, 연속값), frame_in = "flight_plan")
      - segments: list[{kind, t_start_s, t_end_s, window_s: (판정 창 시작, 끝)}]
      - crab_rad: float64 rad [M](대기 속도 방향 − 대지 항적, 오른쪽 +)
- Algorithm Summary:
    상태 (φ, λ, h, 항적 방위 α, 기수 방위 ψ_a)를 표본 간격 1/f_s의 RK4로 적분합니다. 발밑점 진행 거리율은 ṡ = V_h·R_α/(R_α + h)(R_α = 방위 α의 법곡률 반경, V_h = 비행 높이의 수평 대지 속도)이고, 측지선 수송은 α̇ = ṡ·sin α·tan φ / N(φ)입니다.
    level·climb: 항적이 측지선을 따르고(α는 수송만), 표본마다 바람의 항적 기준 성분으로 sin β_c = W_⊥/(V_a cos γ), V_h = V_a cos γ cos β_c + W_∥, ḣ = V_a sin γ; climb의 γ는 0 → γ를 일정 피치율로 올리고 끝에서 같은 율로 내립니다. turn: 기수 방위가 수송 + g tan φ_b / V_a로 돌고(φ_b는 일정 롤 속도로 0 → φ_c → 0), 대지 속도 = 대기 속도 + 바람으로 α를 정합니다.
    위치는 (φ, λ, h) → ECEF → E, 속도는 NED(a)의 (V_h cos α, V_h sin α, −ḣ)를 E로 돌립니다. 구간 경계는 상태를 이어받아 위치·속도가 연속이고, 판정 창 = 진입 끝 ~ 이탈 시작(level은 구간 전체)입니다. g = 9.80665 m/s². 구현 반영(2026-12-19): 발밑점 진행률은 근사식 ṡ = V_h R_α/(R_α + h) 대신 같은 뜻의 정확한 꼴 φ̇ = V_N/(M + h), λ̇ = V_E/((N + h) cos φ)로 적분합니다(V_N, V_E는 비행 높이의 수평 대지 속도). 그래서 상태의 항적각은 발밑점 측지선 방위 α_f이고, course_deg와 바람 성분은 비행 높이의 속도 방향 α로 읽습니다(둘의 차는 약 e²h/R ≈ 2e-6 rad). 표본 수는 M = max(2, ⌊T f_s⌋ + 1)이고 t_s = i/f_s입니다(T < 1/f_s면 마지막 구간 규칙으로 1/f_s까지 이어 감).
- Edge Cases:
    - 진입 + 이탈 > duration_s, |β_c| > 30°: ConfigError(violated_rule="out_of_range", detail에 구간 번호 또는 표본 시각). IF-01 검증 중에 불리므로 이 UF가 두 규칙의 유일한 판정 위치이고 UF-01-13은 다시 보지 않음
    - 발밑점 위도 |φ| > 89.9°(tan φ 발산): TrajectoryError(t_s = 한계에 닿은 적분 걸음의 시작 시각, detail="polar latitude")(3-Gate 2026-12-19, A9)
    - 측지 시작점과 position_m 시작점을 함께 줌: ConfigError(violated_rule="conflicting_fields")(UF-01-02 스키마)
    - 바람 0이면 β_c = 0, V_h = V_a cos γ 정확히(크랩 배열이 모두 0.0)
    - 구간 하나·duration_s가 1/f_s보다 짧음: M = 2 표본(시작·끝)을 만들고, 펄스 시간이 더 길면 UF-02-04가 외삽을 거부
    - 진입 + 이탈이 duration_s와 같으면 통과(정상 구간 0 s). 바람으로 크랩이 정확히 30°면 통과, 30.01°면 out_of_range
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_flight_plan.py::test_level_geodesic_height_speed_and_azimuth
      - tests/unit/test_flight_plan.py::test_tangent_line_drop_at_2km
      - tests/unit/test_flight_plan.py::test_coordinated_turn_radius_and_roll
      - tests/unit/test_flight_plan.py::test_wind_crab_per_sample_and_climb_rate
      - tests/unit/test_flight_plan.py::test_segment_boundaries_continuous
      - tests/unit/test_flight_plan.py::test_invalid_plans_rejected
      - tests/unit/test_flight_plan.py::test_entry_exit_and_crab_limits
      - tests/unit/test_flight_plan.py::test_polar_latitude_error_carries_the_sample_time
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-09
- Parent IF: IF-02
- Goal: 공칭 궤적에 Dryden 돌풍에 따른 위치 편차와 Gauss-Markov 자세 섭동을 더해 FlightStates를 만든다
- I/O Contract:
    Input:
      - spec: Mapping | None, 정규화본 flight_plan.turbulence(sigma_mps [3] ∈ [0, 10], length_m [3] ∈ [10, 2000], response_tau_s T_r, autopilot_tau_s T_ap, attitude_sigma_deg [3] → rad, attitude_tau_s [3]); None이면 난류 없음
      - nominal: StateVectors, segments, crab_rad(UF-02-08 출력)
      - airspeed_mps: float64 V_a ∈ [50, 300]
      - rng: numpy.random.Generator | None(IF-09 turbulence 스트림, spec이 있을 때만)
    Output:
      - flight_states: FlightStates(states: StateVectors(E, 자세 = 공칭 + 섭동), nominal_attitude_rad [M,3], turbulence: {delta_p_m [M,3](대기 속도 축 앞·오른쪽·아래), attitude_perturbation_rad [M,3], rms: {position_m [3], attitude_rad [3]}} | None, segments, crab_rad)
- Algorithm Summary:
    대기 속도 축 i(앞 = 공칭 기수 방향의 수평 단위, 오른쪽, 아래 = NED(a) 아래)마다 연속 선형계 = Dryden 성형 필터(Taylor 가설 ω = ΩV_a, u는 1차, v·w는 2차, MIL-F-8785C 3.7.1.2 식) → 항공기 응답 1/(1 + T_r s) → 경로 유지 δṗ = w_f − δp/T_ap를 세우고, 표본 간격으로 정확히 이산화합니다(Φ = expm(AΔt), 공정 잡음 공분산 Q_d는 Van Loan, 인수는 대칭 고유분해 V√Λ(음의 고유값은 0)로 구해 작은 Δt에서 Q_d가 거의 특이해도 안정). 첫 상태는 정상 공분산(Lyapunov 해)에서 뽑습니다. 자세 섭동은 축마다 a_{n+1} = e^{−Δt/τ}a_n + σ√(1 − e^{−2Δt/τ})·z(첫 값 N(0, σ²)).
    난수는 축 순서(앞, 오른쪽, 아래, 롤, 피치, 요)대로 축마다 rng.standard_normal((M, n_i))를 한 번에 뽑습니다(n_i = 그 축의 상태 수, 0행은 정상 분포 첫 상태, 1 ~ M − 1행은 걸음, IF 목록 공통 규약과 같음). δp는 공칭 표본의 대기 속도 축(f, r = d × f, d)으로 E에 돌려 위치에 더하고, 속도에는 R·δṗ + ω_k × (R·δp)를 더합니다(ω_k = 공칭 기수 방위 변화율의 아래축 둘레 각속도. 그래서 선회 중에도 위치와 속도가 일관됨, 감사 2026-12-19).
    spec이 None이면 states = nominal, turbulence = None입니다. σ = 0인 축은 상태를 0으로 두고 더하므로 σ와 자세 σ가 모두 0이면 states가 nominal과 비트 동일합니다. rms는 실현의 표본 RMS입니다. 구현 반영(2026-12-19): ω_k는 공칭 앞축 f의 E 성분 변화율(np.gradient)에서 ω = ((f × ḟ)·d) d로 구합니다. 기수 방위 변화와 NED(a) 자체의 회전이 함께 들어갑니다.
- Edge Cases:
    - spec이 있는데 rng가 None: ValueError("turbulence stream required")(프로그램 오류, 사용자 config로는 생기지 않음)
    - σ_i = 0인 축: 공정 잡음 공분산이 특이하므로 촐레스키 대신 그 축을 0으로 두고 난수 열은 그대로 소비(다른 축 실현이 σ_i 값과 무관)
    - M = 2(아주 짧은 계획): 정상 분포 첫 상태와 한 걸음만 계산
    - 같은 config·같은 run.seed: 비트 동일. run.seed만 다르면 delta_p_m이 다름
    - 비유한 결과(매개변수 범위 안에서는 생기지 않음): TrajectoryError(첫 시각) — 위치·속도·자세 중 어느 하나라도 비유한인 첫 표본의 시각(3-Gate 2026-12-19, A15)
    - sample_rate_hz 1000(Δt = 1 ms): Q_d의 최소 고유값이 float64 반올림 아래여도 인수분해가 실패하지 않고 통계가 같은 허용치 안
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_turbulence.py::test_spectra_match_analytic_within_1db
      - tests/unit/test_turbulence.py::test_std_within_5_percent
      - tests/unit/test_turbulence.py::test_same_seed_bitwise_and_seed_changes_realisation
      - tests/unit/test_turbulence.py::test_zero_sigma_equals_no_turbulence
      - tests/unit/test_turbulence.py::test_delta_p_rotates_into_track_axes
      - tests/unit/test_turbulence.py::test_high_sample_rate_factorisation_stable
      - tests/unit/test_turbulence.py::test_turning_flight_velocity_consistent_with_position
      - tests/unit/test_turbulence.py::test_non_finite_attitude_reports_its_sample_time
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-10
- Parent IF: IF-02
- Goal: 표본 시각의 자세를 단위 사원수 SLERP로 펄스 시각에 보간하고 롤·피치 한계를 검사한다
- I/O Contract:
    Input:
      - attitude_rad: ndarray float64 rad [M,3](롤, 피치, 요; 요는 연속값이든 감싼 값이든 됨)
      - t_s: ndarray float64 s [M], 단조 증가, M ≥ 2
      - t_k: ndarray float64 s [K](펄스 시각)
    Output:
      - attitude_k: ndarray float64 rad [K,3](롤, 피치, 요; 요는 입력 표본 요를 연속값으로 펼친 열과 같은 2π 기준의 연속값)
- Algorithm Summary:
    입력 요를 인접 차가 (−π, π]가 되게 펼친 뒤 ZYX → 단위 사원수로 바꾸고, 인접 사원수의 내적이 음이면 부호를 뒤집어 짧은 호를 고릅니다. 펄스마다 감싸는 구간 [t_i, t_{i+1}]에서 SLERP(내적 > 1 − 1e-12면 정규화 선형 보간)하고 ZYX로 되돌립니다.
    되돌린 요는 그 구간의 펼친 요 선형 보간값에 가장 가까운 2π 배수를 골라 연속값으로 둡니다(그래서 산출물의 요 기준이 궤적 출처의 첫 표본과 같음, UF-07-04). 외삽은 하지 않습니다. 결과 |롤| > 60° 또는 |피치| > 30°인 펄스가 있으면 거부합니다.
- Edge Cases:
    - t_k가 [t_0, t_{M−1}] 밖: TrajectoryError(t_s = 첫 펄스 시각)
    - 롤 70°인 표본이 보간에 쓰여 |롤| > 60°인 펄스: TrajectoryError(t_s = 그 첫 펄스 시각, detail="roll limit")
    - M < 2 또는 비유한 값: TrajectoryError(t_s = 첫 시각)
    - 요가 359° → 1°로 넘어가는 입력: 짧은 호(2°)로 보간하고 출력 요는 359° → 361°처럼 연속
    - t_k가 표본 시각과 정확히 같음: 그 표본의 자세(반올림 1e-15 rad 안)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_geodetic_trajectory.py::test_slerp_attitude_boresight_within_1e_4_rad
      - tests/unit/test_geodetic_trajectory.py::test_attitude_limits_raise_with_time
      - tests/unit/test_geodetic_trajectory.py::test_yaw_continuous_across_360
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-11
- Parent IF: IF-02
- Goal: 펄스별 위치·자세와 장착 각에서 안테나 좌표계 (a, e, d)를 만들고 빔 중심이 지평선 아래인지 검사한다
- I/O Contract:
    Input:
      - pos_m: ndarray float64 m [K,3](E)
      - attitude_rad: ndarray float64 rad [K,3](UF-02-10 출력)
      - frame: EnuFrame
      - look_angle_rad: float64 L ∈ [15°, 75°]; mount_squint_rad: float64 s_m ∈ [−45°, 45°]; look_side ∈ {right, left}
      - antenna: str ∈ {body_fixed, stabilized}
    Output:
      - antenna_axes: ndarray float64 [K,3,3], 행 a(길이), e(높이), d(시선) E 단위벡터, 오른손 직교(e = d × a)
- Algorithm Summary:
    pos_m → 측지(φ, λ)(UF-06-04 역변환)로 R_{ECEF←NED(a_k)}를 만들고, M_k = R_{E←ECEF}·R_{ECEF←NED(a_k)}·C_k(body_fixed는 C_b^n, stabilized는 R_z(ψ)만)입니다.
    기체 좌표 b_b = (sin s_m, σ cos s_m sin L, cos s_m cos L), a_b = ∂b_b/∂s_m = (cos s_m, −σ sin s_m sin L, −sin s_m cos L), e_b = b_b × a_b(σ = +1 right, −1 left)를 M_k로 돌립니다. d의 NED(a) 아래 성분 < sin 5°인 펄스가 있으면 거부합니다.
- Edge Cases:
    - 빔 중심이 지평선 위로 감(right, L 75°, 롤 −20°): TrajectoryError(t_s = 첫 펄스 시각, detail="beam above horizon")
    - 롤 = 피치 = 0, 요 = 속도 방위, s_m = 0(body_fixed): A9 식의 연직축을 타원체 법선으로 바꾼 좌표계와 1e-12 rad 안
    - stabilized: 롤·피치를 바꿔도 축이 비트 동일
    - left: e의 위·아래가 right와 반대(sinc² 패턴은 v 부호와 무관)
    - K = 0: [0, 3, 3] 반환
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_attitude_pointing.py::test_axes_match_independent_rotation_1e_12
      - tests/unit/test_attitude_pointing.py::test_body_fixed_level_equals_a9_with_ellipsoid_normal
      - tests/unit/test_attitude_pointing.py::test_stabilized_ignores_roll_and_pitch
      - tests/unit/test_attitude_pointing.py::test_beam_above_horizon_raises_with_time
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-12
- Parent IF: IF-02
- Goal: 펄스 궤적과 안테나 길이 축으로 처리 개구 기준 방향 u_ref와 점마다 빔 중심 통과 펄스·사각을 구한다 (IF-01·IF-05·IF-06 공유)
- I/O Contract:
    Input:
      - pos_m: ndarray float64 m [K,3](E); vel_mps: ndarray float64 m/s [K,3]
      - along_axes: ndarray float64 [K,3], 안테나 길이 축 a_k(antenna_axes[:, 0]이 있으면 그것, 없으면 A9의 u_along = v/|v|. 호출자가 고름)
      - points: ndarray float64 m [P,3](E, 화소나 표적)
      - block: int ≥ 1(펄스 블록 크기, 기본 256)
    Output:
      - u_ref: ndarray float64 [3], E 수평 단위벡터(z = 0)
      - beam_centre: BeamCentre(pulse_index int64 [P], squint_rad float64 rad [P], u_min float64 [P], psi_first_rad, psi_last_rad float64 rad [P])
- Algorithm Summary:
    u_ref = Σ_k ĥ_k / ‖Σ_k ĥ_k‖(ĥ_k = 펄스 속도의 E 수평 성분 단위벡터). 점 p마다 d̂_k = (p − pos_k)/‖·‖, u_k = d̂_k·a_k, ψ_k = asin(clip(d̂_k·u_ref, −1, 1))(UF-05-05와 같은 ψ 식, 진행 방향 앞이 +)입니다.
    k_c = argmin_k |u_k|(같으면 앞 펄스), u_min = |u_{k_c}|입니다. squint_rad ψ_c는 그 점으로 가는 시선의 사각입니다: u가 k_c와 이웃 펄스 사이에서 부호를 바꾸면 u = 0으로 선형 보간한 ψ, 아니면 ψ_{k_c}(안테나 보어사이트 d의 사각이 아님). psi_first·psi_last는 ψ_0, ψ_{K−1}입니다.
    펄스 블록 × 점 묶음으로 나눠 최소를 이어 갱신하므로 결과가 블록 크기와 무관하고 메모리는 block × 묶음 크기에 묶입니다.
- Edge Cases:
    - ‖Σ ĥ_k‖ / K < 0.5(방향이 약 240° 넘게 퍼진 궤적, 왕복 비행 등): TrajectoryError(detail="aperture reference undefined"). 118° 선회 구간 전체(약 0.83)는 통과
    - P = 0: 빈 배열들을 돌려줌(u_ref는 계산)
    - 점이 펄스 위치와 겹침(‖p − pos_k‖ = 0): TrajectoryError(detail="point coincides with platform")(IF-01이 부르면 UF-01-03이 ConfigError로 바꿈)
    - |u|가 같은 펄스 둘: 앞 펄스. 모든 펄스에서 점이 빔 밖이어도 최소 |u|의 펄스를 돌려주고 u_min으로 판별하게 둠
    - K = 1: k_c = 0, ψ_c = ψ_0, 보간 없음
    - (3-Gate 2026-12-19, A14) 수평 속도가 0인 펄스가 있음: TrajectoryError(detail="aperture reference undefined")(NaN 대신)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_attitude_pointing.py::test_beam_centre_pulse_and_squint_for_crab
      - tests/unit/test_attitude_pointing.py::test_u_ref_is_mean_horizontal_direction
      - tests/unit/test_attitude_pointing.py::test_beam_centre_ties_pick_first_pulse
      - tests/unit/test_attitude_pointing.py::test_beam_centre_independent_of_block_size
      - tests/unit/test_attitude_pointing.py::test_aperture_reference_refuses_zero_horizontal_speed
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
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
    P1-2 개정(2026-12-07): polarization이 있으면 점·정준 표적마다 UF-03-18로 (S, gain, phase_shift)를 구해 TargetRecord.scattering_matrix·channel에 기록합니다. σ·위상 적용은 UF-03-05가 미세 군집 뒤 최종 점에 합니다. polarization이 없으면 P0와 같습니다.
- Edge Cases:
    - 빈 목록: n = 0인 빈 partial 반환(오류 아님)
    - σ < 0 또는 위치 비유한: SceneError(target_id)
    - 표적 id 중복: SceneError(detail="duplicate target id")
    - (P1-2) polarization 없는 실행: TargetRecord 추가 필드는 None, σ·phase0는 P0와 비트 동일
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_scatterer_contract.py::test_point_and_canonical_to_scatterers
      - tests/unit/test_scatterer_contract.py::test_point_targets_reject_negative_sigma_and_dup_id
      - tests/unit/test_scattering_matrix.py::test_point_targets_record_matrix_and_channel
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
      - (2026-12-07 선택) channel_specs: list[dict], scattering 면마다 {name "face:<id>", channel, ScatteringSpec, MaterialRecord, k_rad_per_m, normal float64 [3]}
    Output:
      - patterns: tuple[AspectPattern, ...], evaluate(los_unit [n,3], sigma [n]) → sigma_eff [n] ≥ 0
      - (2026-12-07) ChannelPattern이 섞일 수 있음: evaluate_complex(los_unit [n,3], sigma_m2 [n], phase0_rad [n], pol_phase_rad [n,2]) → (sigma_eff_m2 [n] ≥ 0, phase_rad [n])
      - name_to_id: dict[str, int], 패턴 이름 → pattern_id(0부터)
- Algorithm Summary:
    halfspace는 normal을 단위화하고 σ_eff = σ·[los·n̂ > 0]입니다. isotropic은 σ를 그대로 돌려주는 객체이고 pattern_id = −1과 같습니다.
    P1-2 개정(2026-12-07): channel_specs마다 UF-03-17을 본체로 하는 ChannelPattern을 만들어 예약 이름 `face:<id>`에 붙입니다(그 면에는 halfspace를 붙이지 않음). 위상 없는 evaluate(los, σ)는 채널 진폭이 φ′ − φ·φ″ − φ에 의존해 정의되지 않으므로 오류로 막습니다(설계 반영: if_list.md ChannelPattern 행).
    P1-1 개정(2026-12-10): building 면은 face_id 이름 `face:<face_id>`로 halfspace 또는 ChannelPattern을 만듭니다. inline·파일 메시 그룹은 법선이 같은(성분 차 ≤ 1e-12) 삼각형끼리 패턴 하나를 쓰고 이름은 `face:<id>:<group>#<번호>`입니다. P1-5 개정(2026-12-17): 체적 표적마다 VolumePattern(행별 dipole_u로 UF-03-26을 부름)을, bragg_wind 면에는 ChannelPattern(UF-03-14 bragg 분기)을 만듭니다. geo의 water 분류는 (삼각형 법선, 코드)마다 ChannelPattern 하나입니다.
- Edge Cases:
    - normal이 영벡터·비유한: SceneError(detail="invalid pattern normal")
    - 미지원 kind: SceneError(detail="unknown pattern kind")
    - los·n̂ = 0 정확히(경계): 0으로 처리(반공간 밖), 시험으로 고정
    - (P1-2) ChannelPattern.evaluate(los, σ)(위상 없는 호출): SignalError(detail="channel pattern requires evaluate_complex"), 위상 없는 근사로 조용히 대체하지 않음
    - (P1-2) channel_specs 이름이 사용자 패턴 이름과 겹침: SceneError(detail="reserved pattern name")
    - (P1-1) 법선이 모두 다른 곡면 메시: 패턴 수 = 삼각형 수(느리지만 허용)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_scatterer_contract.py::test_halfspace_pattern_values
      - tests/unit/test_scatterer_contract.py::test_pattern_spec_rejects_bad_normal
      - tests/unit/test_polarimetric_amplitudes.py::test_channel_pattern_evaluate_complex_matches_uf_03_17
      - tests/unit/test_polarimetric_amplitudes.py::test_channel_pattern_plain_evaluate_raises
      - tests/unit/test_mesh_scatterers.py::test_mesh_patterns_shared_by_equal_normals
      - tests/unit/test_volume_scattering.py::test_volume_pattern_channel_sigma_and_phase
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
      - (2026-12-07 선택) polarization: str | None; rng_pol: numpy.random.Generator (PCG64) | None
    Output:
      - scatterers: Scatterers, N = Σn, float64, targets의 slice가 연결 후 인덱스를 가리킴
- Algorithm Summary:
    부분 집합을 targets 목록 순서대로 이어 붙이고 TargetRecord slice를 오프셋만큼 옮깁니다. 패턴 이름을 pattern_id로 풀고, 결과를 읽기 전용 배열로 동결합니다.
    P1-3 개정(2026-12-05): IF-03 진입점이 표적마다 UF-03-06(3D 면) → UF-03-07 → UF-03-08 또는 UF-03-03 → UF-03-09(texture) → UF-03-10(microstructure)을 고정 순서로 호출하고, 조립 뒤 scene.epoch이 있으면 UF-03-11을 호출합니다. 3D 면에는 halfspace 패턴 `face:<id>`(FaceFrame.normal)를 자동으로 붙이고, TargetRecord 추가 필드(normal, area_true_m2, density_rule, n_points, texture, microstructure, epoch_sigma_m)를 채웁니다. P1 키를 쓰면 장면 전체 점 수 ≤ 10⁷를 검사합니다.
    P1-2 개정(2026-12-07): polarization이 있으면 다음 순서로 합니다. (1) scattering 면마다 UF-03-12로 MaterialRecord를 만들고(같은 재질 명세는 한 번), UF-03-07 → UF-03-08(단위 σ⁰) → 텍스처 → 미세 군집을 거친 뒤 UF-03-04로 ChannelPattern을 붙입니다. (2) 점·정준 표적은 미세 군집 뒤 최종 점에 UF-03-18의 σ_i·gain, phase0_i + phase_shift를 적용합니다. (3) sigma0_db 면은 HH·VV면 그대로, HV·VH면 σ = 0입니다(P1-A16). (4) 표적 조립이 끝나면 UF-03-16으로 pol_phase_rad를 붙이고, TargetRecord에 material·scattering·scattering_matrix·channel을 채웁니다. epoch 변위(UF-03-11)는 위치만 바꾸므로 순서와 무관하고 스트림도 다릅니다. polarization이 없으면 이 단계를 모두 건너뛰고 pol_phase_rad = None입니다. P1-1 개정(2026-12-10): building 표적은 UF-03-19의 다각형마다 P1-3 면 경로(UF-03-06 → 07 → 08 → 09, scattering이면 ChannelPattern)를 그대로 거치고, mesh 표적은 삼각형마다 UF-03-21을 부릅니다. smooth 면은 건너뜁니다. 메시 표적 하나의 면들은 조립 뒤 TargetRecord 하나(kind "building" | "mesh", index = 이어진 구간)로 모으고, 면별 정보는 선택 필드 faces(면마다 face_id, index, normal | None, area, sigma0_db | scattering·material)에 둡니다. UF-03-16은 이 faces의 구간도 scattering 면으로 봅니다. 메시 표적이 있으면 UF-03-20으로 SceneMesh를 만들고 tri_id를 채워 (Scatterers, SceneMesh)를 돌려줍니다. 기존 build_scene은 Scatterers만 돌려주는 껍질로 남깁니다. P1-4 개정(2026-12-14): geo 표적을 그 자리에서 지형 메시 표적(표적 id = geo id, 면 id `<geo id>:ground`)과 geo_scene.buildings의 building 표적들(표 행 순서)로 펼쳐 P1-1 경로로 표본화하고, 지형 표본화에 exclude_xy = footprints_xy를 넘깁니다. scene_truth에 펼친 표적의 기록을 남깁니다. P1-5 개정(2026-12-17): 체적 표적의 바닥은 같은 id·꼭짓점·surface의 다각형 분포면과 같은 경로·같은 scene 난수 순서로 표본화하고 CanopyRows(d⊥ = h_v, 법선 +z)를 붙입니다. geo land_cover면 지형 행을 만든 뒤 UF-03-27로 모델을 배정합니다. 모든 표적을 마친 뒤 volume 스트림으로 체적 행(UF-03-25·UF-03-27)을 표적 순서로 이어 붙이고 volume_rows·dipole_u·canopy·TargetRecord.volume을 채웁니다. P1-5 키가 없으면 세 필드는 None이고 경로 불변입니다. P2-1 개정(2026-12-18): derived.earth_curvature이면 조립 전에 표적 목록을 UF-03-28로 한 번 옮기고(geo 표적은 그대로), 옮긴 목록으로 지금 경로를 탑니다. scene_truth에 표적별 기준점의 측지 좌표를 남겨 IF-07이 metadata.platform.earth_curvature에 씁니다. false면 UF-03-28을 부르지 않아 비트 동일합니다.
- Edge Cases:
    - 전체 N = 0: 빈 Scatterers 반환, EMPTY_SCENE 경고
    - 미정의 패턴 이름 참조: SceneError(target_id, detail="unknown pattern name")
    - 부분 집합 dtype 불일치(float32 섞임): SceneError(detail="dtype must be float64"), 암묵 변환 없음
    - (P1-3) P1 키 장면의 전체 점 수 > 10⁷: SceneError(detail="too many sub-scatterers")
    - (P1-3) 사용자 패턴 이름이 `face:`로 시작: SceneError(detail="reserved pattern name")
    - (P1-3) 레이더를 등진 면을 표적 목록 끝에 둔 장면: 앞 표적들의 배열이 그 면이 없는 장면과 비트 동일
    - (P1-2) polarization 없는 P0·P1-3 config: Scatterers 배열과 TargetRecord가 P1-3과 비트 동일, rng_pol 미소비
    - (P1-2) polarization만 다른 두 실행: pos_m·phase0_rad(면)·pol_phase_rad·scattering 면 sigma_m2가 비트 동일, 채널 차이는 ChannelPattern과 점·정준 표적 σ·phase0에만 있음
    - (P1-2) σ = 0이 된 점(HV의 sigma0_db 면, 삼면각 HV): Scatterers에 남김
    - (P1-1) building(rough sigma0_db 5면)과 같은 다섯 다각형의 P1-3 3D 면 config: 부산란체 위치·σ·위상이 비트 동일(REQ-031)
    - (P1-1) 메시 표적 없음: tri_id = None, SceneMesh = None, 배열·기록 불변
    - (P1-1) planned_points에 메시 표적의 예상 점 수를 더함
    - (P1-1) epoch 대상이 메시 표적: 변위만 더하고 tri_id는 그대로
    - (P1-4) geo 표적 없음: 경로·배열 불변
    - (P1-4) 포함 건물 윤곽 안 지형 부산란체 0개
    - (P2-1) earth_curvature와 geo 표적이 함께 있음: geo 표적은 옮기지 않고 합성 표적만 옮김
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_product_metadata.py::test_land_cover_flag_is_set_by_the_scene_without_volume_rows
      - tests/unit/test_scatterer_contract.py::test_assemble_offsets_target_slices
      - tests/unit/test_scatterer_contract.py::test_assemble_empty_scene_warns
      - tests/unit/test_scatterer_contract.py::test_assemble_adds_face_halfspace_pattern
      - tests/unit/test_scatterer_contract.py::test_assemble_scene_total_limit_with_microclusters
      - tests/unit/test_scene_seed_sharing.py::test_scene_identical_across_trajectories_and_run_seed
      - tests/unit/test_polarimetric_amplitudes.py::test_assemble_channel_runs_share_positions_and_phases
      - tests/unit/test_polarimetric_amplitudes.py::test_assemble_sigma0db_face_zero_in_cross_pol
      - tests/unit/test_scattering_matrix.py::test_assemble_applies_gain_and_phase_after_microstructure
      - tests/unit/test_mesh_scatterers.py::test_building_scatterers_equal_p13_faces
      - tests/unit/test_mesh_scatterers.py::test_every_mesh_point_lies_in_its_triangle
      - tests/unit/test_mesh_scatterers.py::test_geo_target_expands_into_ground_and_buildings
      - tests/unit/test_scatterer_contract.py::test_volume_rows_appended_after_all_targets
      - tests/unit/test_earth_curvature.py::test_assembly_without_curvature_bitwise_unchanged
    Chain Verification:
      - tests/integration/test_volume_sigma0_integration.py::test_forest0_channel_sigma0_matches_layer_prediction
      - tests/integration/test_surface_speckle_integration.py::test_scene_to_image_speckle_statistics
      - tests/integration/test_tilted_surface_radiometry_integration.py::test_tilted_face_beta0_follows_projection
      - tests/integration/test_tilted_surface_radiometry_integration.py::test_backfacing_face_leaves_raw_bit_identical
      - tests/e2e/test_tessellation_independence_e2e.py::test_one_polygon_vs_64_triangles_enl_and_beta0
      - tests/integration/test_polarimetric_coherence_integration.py::test_spm_hh_vv_coherence_and_copol_phase
      - tests/integration/test_canonical_polarimetry_integration.py::test_trihedral_and_dihedral_channel_ratios_and_phases
      - tests/integration/test_earth_curvature_integration.py::test_curv0_peak_on_true_position_and_tangent_control
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

### P1-3 추가 (2026-12-05)

- UF-ID: UF-03-06
- Parent IF: IF-03
- Goal: 3D 평면 다각형을 검증하고 면 좌표계·법선·참 면적(FaceFrame)을 만든다
- I/O Contract:
    Input:
      - polygon_m: ndarray float64, m, [M, 3] ENU 꼭짓점, M ≥ 3; 또는 P0 형식 [M, 2] + z_m float64
      - target_id: str
    Output:
      - face: FaceFrame — origin_m float64 [3], u·v·normal float64 [3] 단위벡터(오른손 직교), uv_m float64 [M, 2], area_m2 float64 > 0, planarity_m float64 ∈ [0, 1e-3]
- Algorithm Summary:
    Newell 법 n = Σ v_i × v_(i+1)을 정규화해 법선으로 씁니다(꼭짓점이 반시계로 보이는 쪽이 앞면). origin은 꼭짓점 평균, planarity는 꼭짓점마다 나머지 꼭짓점의 Newell 평면까지 거리의 최댓값입니다(구현 반영 2026-12-05: 평균 평면 기준은 한 꼭짓점의 이탈을 약 1/4로 줄여 보이므로 REQ-014의 "꼭짓점 하나가 1 mm 넘게 벗어남"과 맞지 않음).
    u는 East를 면에 투영해 정규화하고(|n·East| > 0.9이면 North), v = n × u입니다. uv = ((v_i − o)·u, (v_i − o)·v), 면적은 uv 신발끈 공식입니다. P0 형식은 n = Up, u = East, v = North로 같은 출력을 냅니다.
- Edge Cases:
    - planarity > 1 mm: SceneError(target_id, detail="non-planar polygon")
    - uv 기준 자기교차, 면적 < 1e-9 m², M < 3, 비유한 꼭짓점: SceneError(detail="invalid polygon")
    - 꼭짓점 순서가 반대(시계 방향으로 보임): 오류 아님, normal이 반대쪽을 가리킴(앞면 규약을 시험으로 고정)
    - 법선이 East와 거의 평행(|n·East| > 0.9, 동서를 향한 수직 벽): u = North 투영으로 바꿈
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_tilted_surface.py::test_face_frame_normal_follows_vertex_order
      - tests/unit/test_tilted_surface.py::test_face_frame_axes_orthonormal_and_trajectory_free
      - tests/unit/test_tilted_surface.py::test_face_frame_rejects_non_planar_over_1mm
      - tests/unit/test_tilted_surface.py::test_face_frame_rejects_self_intersecting
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-07
- Parent IF: IF-03
- Goal: 표적과 config에 맞는 부산란체 개수 규칙과 셀 면적을 고른다
- I/O Contract:
    Input:
      - target_spec: dict, kind = surface (polygon_m [M,2] 또는 [M,3], texture·microstructure 선택)
      - scene_seed_given: bool, config에 scene.seed 키가 있는지
      - derived: DerivedQuantities (resolution_cell_area_m2, density_cell_slant_m2)
    Output:
      - cell_area_m2: float64, m², > 0
      - density_rule: str, ∈ {ground_cell_p0, slant_cell}
- Algorithm Summary:
    표적이 polygon_m [M,3]·texture·microstructure 중 하나를 쓰거나 scene_seed_given이면 slant_cell이고 cell = density_cell_slant_m2(c/2B · λ/2Ψ, 궤적 무관)입니다.
    그 밖에는 ground_cell_p0이고 cell = resolution_cell_area_m2(P0 규칙)입니다. 설계 결정 P1-D1.
    P1-2 개정(2026-12-07): scattering 면은 slant_cell 규칙입니다(단위 σ⁰ 표본화가 FaceFrame 경로를 쓰므로).
- Edge Cases:
    - 고른 셀 면적이 ≤ 0 또는 비유한: SceneError(target_id, detail="cell area must be > 0")
    - kind ≠ surface: SceneError(detail="not a surface target")
    - 새 키가 없는 P0 config: 반드시 ground_cell_p0(회귀 비트 동일, 시험으로 고정)
    - (P1-2) P0 형식 수평 다각형이라도 scattering이면 slant_cell
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_tilted_surface.py::test_density_rule_selection_matrix
      - tests/unit/test_tilted_surface.py::test_slant_cell_independent_of_trajectory
      - tests/unit/test_tilted_surface.py::test_density_rule_slant_cell_for_scattering_faces
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-08
- Parent IF: IF-03
- Goal: FaceFrame 위에 σ⁰ 지정 분포면 부산란체를 균일 무작위로 표본화한다
- I/O Contract:
    Input:
      - face: FaceFrame
      - sigma0_db: float64, dB, [−60, +10] (참 면적 기준, P1-A2)
      - (2026-12-07) sigma0_db = None이면 scattering 면: σ_i = A_true/N(단위 σ⁰)
      - density: int, ≥ 10
      - cell_area_m2: float64, m², > 0 (UF-03-07)
      - rng_scene: numpy.random.Generator (PCG64)
      - target_id: str
    Output:
      - partial: Scatterers, N = ceil(density·A/cell_area), pos_m float64 [N, 3] (면 위), σ_i = 10^(σ⁰/10)·A/N, phase0 ~ U[0, 2π), pattern 참조 이름 `face:<id>`
- Algorithm Summary:
    uv 꼭짓점을 ear-clip으로 삼각분할하고, 면적 비례 범주 추출 → 무게중심 균일 표본 → 위상 순서로 난수를 소비합니다(UF-03-03과 같은 순서).
    3D 위치는 pos = origin + a·u + b·v입니다. Σσ_i = σ⁰·A이고 상대오차 ≤ 1e-12입니다. P0 형식 면은 이 UF가 아니라 UF-03-03을 그대로 씁니다.
    P1-2 개정(2026-12-07): scattering 면은 sigma0_db 대신 단위 σ⁰(선형 1)로 σ_i = A_true/N이고, 채널 σ⁰는 ChannelPattern이 펄스마다 곱합니다. P0 형식 수평 다각형도 scattering이면 UF-03-06의 P0 형식 경로(n̂ = Up)로 이 UF를 씁니다. 난수 소비 순서는 같습니다. P1-1 개정(2026-12-10): 표본화에서 고른 ear-clip 삼각형 번호 int32 [N]을 함께 돌려줍니다. 표본 값과 난수 소비는 그대로입니다.
- Edge Cases:
    - density < 10: SceneError(detail="density below 10 per resolution cell")
    - σ⁰ 범위 밖: SceneError(detail="sigma0_db outside [-60, 10]")
    - N > 10⁷: SceneError(detail="too many sub-scatterers")
    - 모든 점이 면 위(평면 거리 ≤ 1e-9 m)이고 다각형 안: 시험으로 확인
    - (P1-2) scattering 면: Σσ_i = A_true(상대오차 ≤ 1e-12)
    - (P1-1) 삼각형 번호를 쓰지 않는 호출(P1-3·P1-2): 결과 비트 동일
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_tilted_surface.py::test_face_sigma_sum_equals_sigma0_true_area
      - tests/unit/test_tilted_surface.py::test_face_points_on_plane_and_inside_polygon
      - tests/unit/test_tilted_surface.py::test_face_sampling_deterministic_for_seed
      - tests/unit/test_tilted_surface.py::test_scattering_face_unit_sigma0_sum_equals_true_area
      - tests/unit/test_mesh_scatterers.py::test_face_sampling_unchanged_with_triangle_index
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-09
- Parent IF: IF-03
- Goal: 분포면 부산란체 σ에 패치별 감마 텍스처를 곱한다
- I/O Contract:
    Input:
      - sigma_m2: ndarray float64, m², [N], ≥ 0
      - pos_m: ndarray float64, m, [N, 3] (면 위 점)
      - face: FaceFrame (패치 격자 기준, P0 형식 면은 u = East, v = North)
      - texture: dict {model: "gamma", nu: float64 ∈ [0.5, 100], patch_m: float64 > 0}
      - rng_scene: numpy.random.Generator (PCG64)
    Output:
      - sigma_tex: ndarray float64, m², [N], ≥ 0
      - record: dict {nu, patch_m, origin_m [3], u [3], v [3], n_patches (n_u, n_v)}
- Algorithm Summary:
    꼭짓점 uv의 최솟값 (u0, v0)에서 시작해 n_u = ceil((u_max − u0)/L), n_v = ceil((v_max − v0)/L) 패치를 둡니다.
    τ = gamma(형상 ν, 척도 1/ν, size = (n_v, n_u))를 행 우선으로 한 번에 뽑고, 점마다 uv = ((pos − o)·u, (pos − o)·v)의 패치 τ를 σ에 곱합니다. 패치 격자는 꼭짓점만으로 정하므로 점 개수와 무관합니다.
- Edge Cases:
    - n_u·n_v > 10⁷: SceneError(detail="too many texture patches")
    - ν 또는 patch_m 범위 밖(IF-01 우회): SceneError(detail="texture out of range")
    - 점이 bbox 상한 경계 정확히 위: 마지막 패치로 자름
    - N = 0: 빈 배열 반환. τ는 패치 수만큼 그대로 뽑음(난수 소비가 점 개수와 무관)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_texture_field.py::test_texture_patch_gamma_mean_and_shape
      - tests/unit/test_texture_field.py::test_texture_constant_within_patch
      - tests/unit/test_texture_field.py::test_texture_absent_draws_no_random
      - tests/unit/test_texture_field.py::test_texture_patch_count_limit
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-10
- Parent IF: IF-03
- Goal: 부산란체마다 크기 D 상자 안의 미세점 m개로 이루어진 미세 군집을 만든다
- I/O Contract:
    Input:
      - partial: Scatterers, N개 점 (pos_m [N,3], sigma_m2 [N], pattern 참조)
      - axes: tuple(u, v, n), float64 [3] ×3, 정규 직교 (분포면은 FaceFrame 축, 점표적은 ENU)
      - microstructure: dict {m: int ∈ [2, 64], size_m: float64 [3] ≥ 0 (D_u, D_v, D_n)}
      - rng_scene: numpy.random.Generator (PCG64)
    Output:
      - partial: Scatterers, m·N개 점. 부모 i의 미세점은 행 i·m ~ i·m + m − 1, σ = σ_i/m, phase0 ~ U[0, 2π) 독립, pattern은 부모와 같음
- Algorithm Summary:
    오프셋 = (U[0,1)^(N×m×3) − 1/2)·D를 축 행렬 [u; v; n]로 변환해 부모 위치에 더합니다. 난수는 위치 3mN개 → 위상 mN개 순서로 뽑습니다.
    σ 합은 정확히 보존합니다(m등분).
- Edge Cases:
    - m·N > 10⁷: SceneError(detail="too many sub-scatterers")
    - D = 0 (모든 성분): 미세점이 부모 위치에 겹침(오류 아님, 위상만 독립)
    - 축이 정규 직교가 아님(|AᵀA − I| > 1e-12): SceneError(detail="invalid microstructure axes")
    - N = 0: 빈 partial 반환, 난수를 뽑지 않음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_microcluster.py::test_microcluster_sigma_conserved_and_points_in_box
      - tests/unit/test_microcluster.py::test_microcluster_phases_independent_uniform
      - tests/unit/test_microcluster.py::test_microcluster_order_keeps_parent_blocks
      - tests/unit/test_microcluster.py::test_microcluster_rejects_over_limit
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-11
- Parent IF: IF-03
- Goal: 두 촬영 사이 지정 표적의 모든 점을 seed 고정 가우시안으로 변위시킨다
- I/O Contract:
    Input:
      - scatterers: Scatterers (조립 완료)
      - epoch: dict {sigma_m: float64 [3] ≥ 0 유한, targets: list[str] | None (None = 전체)}
      - rng_epoch: numpy.random.Generator (PCG64), SeedSequence(epoch.seed).spawn(3)[2]
    Output:
      - scatterers: Scatterers, 지정 표적의 pos_m만 바뀜. σ·phase0·pattern_id·targets는 비트 동일, TargetRecord.epoch_sigma_m 기록
- Algorithm Summary:
    장면의 표적 순서대로(목록 순서가 아님) 지정 표적 slice마다 N(0, 1) [n, 3]을 뽑아 σ를 곱해 더합니다.
    sigma_m가 모두 0이면 난수를 뽑지 않고 입력을 그대로 돌려줍니다.
- Edge Cases:
    - 없는 표적 id(IF-01 우회): SceneError(detail="unknown epoch target")
    - σ 음수·비유한(IF-01 우회): SceneError(detail="epoch sigma out of range")
    - 지정 표적의 점이 0개: 건너뜀, 난수를 뽑지 않음
    - scene 스트림 소비량과 무관: epoch 스트림만 씀(시험으로 확인)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_epoch_displacement.py::test_displacement_std_matches_sigma
      - tests/unit/test_epoch_displacement.py::test_only_listed_targets_move
      - tests/unit/test_epoch_displacement.py::test_zero_sigma_is_bit_identical
      - tests/unit/test_epoch_displacement.py::test_displacement_independent_of_scene_stream
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

### P1-2 추가 (2026-12-07)

> 편파 기준 규약(UF-03-15, UF-03-17, UF-08-27, UF-08-28 공통): k̂ = −los(레이더 → 산란체 전파 방향). 레이더 기준 h = ẑ × k̂ / |ẑ × k̂|, v = h × k̂. 국부 기준 h_l = n̂ × k̂ / |n̂ × k̂|, v_l = h_l × k̂. 송수신 모두 같은 기준(BSA)이고, 레이더 기준 산란 행렬은 기저 변환 S_radar = Q·S_loc·Qᵀ, Q = [[h·h_l, h·v_l], [v·h_l, v·v_l]]입니다. β = atan2(k̂·(h_l × h), h·h_l)이면 Q = [[cos β, −sin β], [sin β, cos β]]이고, 이 규약에서 원편파 추정량(UF-08-28)은 β를 부호까지 돌려줍니다. 방위 경사 ω는 â = k̂ × ẑ / |k̂ × ẑ| 방향 오르막, 거리 경사 η는 레이더에서 멀어지는 지상 거리 방향 오르막을 양으로 두면 β = θ_or(Lee 2000)입니다(2026-12-07 수치 확인: φ = 45°, ω = 10° → 14.0019°, ω = 20° → 27.2363°, (ω, η) = (10°, ±15°) → 18.81°·11.13°, 부호 포함 일치). REQ-030이 IF 설계에 맡긴 부호 규약을 여기서 고정합니다.

- UF-ID: UF-03-12
- Parent IF: IF-03
- Goal: 재질 명세와 중심 주파수에서 복소 유전율 레코드(MaterialRecord)를 만든다
- I/O Contract:
    Input:
      - material_spec: dict, IF-01 검증본. {name ∈ {soil, water, concrete, asphalt, metal}, soil {mv ∈ [0, 0.5] cm³/cm³, sand_pct ∈ [0, 100], clay_pct ∈ [0, 100], 합 ≤ 100} | water {salinity_ppt ∈ [0, 40], temp_c ∈ [0, 40]}} 또는 {eps: [ε′ ≥ 1, ε″ ≥ 0]}
      - f_c_hz: float64, Hz, [1e9, 12e9]
      - target_id: str
    Output:
      - material: MaterialRecord — name ∈ {soil, water, concrete, asphalt, metal, user}, eps complex128 = ε′ − jε″ (e^{jωt} 규약, Im ≤ 0) | None(metal), pec bool, model str ∈ {hallikainen1985, klein_swift1977, itu_p2040_4, pec, user}, extrapolated bool
- Algorithm Summary:
    soil: Hallikainen 1985 다항식으로 ε′와 ε″를 각각 따로 계산합니다. x ∈ {ε′, ε″}마다 별도 계수표 (a_i^x, b_i^x, c_i^x)로 x = (a0 + a1 S + a2 C) + (b0 + b1 S + b2 C) m_v + (c0 + c1 S + c2 C) m_v²(S = 모래 %, C = 점토 %)입니다. 쓰는 행은 2차 출처 둘 이상이 일치하는 1.4·6·8·10 GHz뿐이고(6 GHz ε″ c1 = +0.452, P1-A17), 이웃 행 사이는 계수를 f에 대해 선형 보간합니다. 1.0 ≤ f_c < 1.4 GHz는 1.4 GHz 행, 10 < f_c ≤ 12 GHz는 10 GHz 행을 쓰고 extrapolated = true입니다(Q-28).
    water: Klein-Swift 1977 Debye식 ε = ε_∞ + (ε_s(T, S) − ε_∞)/(1 + j2πf·τ(T, S)) − jσ(T, S)/(2πf·ε0), ε_∞ = 4.9이고, S = 0은 증류수 ε_s(T)(원문 식 8)·σ = 0, S > 0은 해수 식 (9)–(18)입니다. f_c ≥ 8 GHz이거나 S > 0이 4–35 ‰ 밖이거나 T가 5–30 °C 밖이면 extrapolated = true입니다. concrete·asphalt는 ITU-R P.2040-4 Table 3 식 ε′ = a·f^b, σ = c·f^d, ε″ = 17.98·σ/f(f는 GHz; 콘크리트 a 5.24, b 0, c 0.0462, d 0.7822, p. 25; 아스팔트 a 4.83, b 0, c 0.0108, d 1.3969, p. 26)로 f_c에서 계산하고 model = itu_p2040_4, metal은 pec = true·eps = None, 사용자 eps는 ε′ − jε″ 그대로입니다. 계수표·고정값은 원문에서 옮긴 값만 넣습니다(2차 출처·기억값 금지). 원문 표 번호·쪽 대조(P1-A13)를 마치기 전 값은 출처 키에 unvalidated를 붙여 evidence와 수락 판정 보고서에 남깁니다(UF-08-25와 같은 정책, assumptions_and_constraints_p1.md 출처 기록 제약).
- Edge Cases:
    - 다항식·Debye 결과가 ε′ < 1 또는 ε″ < 0(적합 범위 밖): SceneError(target_id, detail="dielectric model out of physical range"), 조용히 자르지 않음
    - ITU 계수의 주파수 범위(콘크리트 1–100 GHz, 아스팔트 1–40 GHz) 밖: SceneError(target_id, detail="no sourced dielectric value for band"). REQ-001 대역 [1, 12] GHz에서는 생기지 않음(시험으로 경계만 고정)
    - water S = 0: 증류수 식으로 계산하고 extrapolated = false. S = 4 ‰ 바로 아래(0 < S < 4): 해수 식 + extrapolated = true
    - f_c가 표 주파수와 정확히 같음: 보간 없이 그 행(경계 시험으로 고정)
    - 미등록 name·필수 하위 키 누락(IF-01이 먼저 거부): SceneError(detail="invalid material spec"), 내부 불변식 위반
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_dielectric.py::test_soil_hallikainen_matches_independent_transcription
      - tests/unit/test_dielectric.py::test_soil_coefficients_interpolated_linearly_between_table_frequencies
      - tests/unit/test_dielectric.py::test_soil_below_1p4ghz_uses_1p4_row_and_flags_extrapolated
      - tests/unit/test_dielectric.py::test_water_klein_swift_l_band_within_2pct_of_published
      - tests/unit/test_dielectric.py::test_water_c_x_within_10pct_of_meissner_wentz_and_x_flagged
      - tests/unit/test_dielectric.py::test_itu_materials_match_p2040_4_table3_and_independent_copy
      - tests/unit/test_dielectric.py::test_soil_uses_only_cross_checked_rows_and_flags_above_10ghz
      - tests/unit/test_dielectric.py::test_water_zero_salinity_uses_distilled_formula_and_flags_outside_fit_range
      - tests/unit/test_dielectric.py::test_metal_is_pec_and_user_eps_passthrough
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-13
- Parent IF: IF-03
- Goal: 복소 유전율과 입사각에서 H·V 프레넬 반사 계수를 계산한다
- I/O Contract:
    Input:
      - eps: complex128 (Im ≤ 0, Re ≥ 1) | pec 표시(MaterialRecord.pec = true)
      - theta_rad: ndarray float64, rad, [n], ∈ [0, π/2)
    Output:
      - R_h: ndarray complex128, [n], |R_h| ≤ 1
      - R_v: ndarray complex128, [n], |R_v| ≤ 1
- Algorithm Summary:
    w = √(ε − sin²θ)(주값 제곱근, Re w > 0, ε″ > 0이면 Im w < 0)로 R_h = (cos θ − w)/(cos θ + w), R_v = (ε·cos θ − w)/(ε·cos θ + w)를 계산합니다. pec면 R_h = −1, R_v = +1입니다.
- Edge Cases:
    - θ ∉ [0, π/2) 또는 비유한: SceneError(detail="incidence angle out of range")
    - n = 0: 빈 배열 두 개 반환
    - 실수 ε = 4, θ = arctan 2(브루스터각): |R_v| ≤ 1e-9(REQ-026 수락 1)
    - θ = 0: R_v = −R_h = (√ε − 1)/(√ε + 1)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_fresnel.py::test_brewster_angle_grid_minimum_and_analytic_value
      - tests/unit/test_fresnel.py::test_normal_incidence_values
      - tests/unit/test_fresnel.py::test_magnitude_le_one_for_lossless_and_lossy_media
      - tests/unit/test_fresnel.py::test_pec_coefficients
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-14
- Parent IF: IF-03
- Goal: 거칠기 모델과 유전율에서 국부 입사각별 채널 σ⁰와 동일 편파 상관을 구한다
- I/O Contract:
    Input:
      - spec: ScatteringSpec (model ∈ {spm, oh}, rms_height_m > 0, corr_length_m > 0 | None, correlation ∈ {gaussian, exponential} | None, rho_hhvv complex128 | None)
      - material: MaterialRecord (UF-03-12)
      - k_rad_per_m: float64, rad/m, = 2π·f_c/c
      - theta_loc: ndarray float64, rad, [n], ∈ [0, π/2)
    Output:
      - sigma0_hh, sigma0_vv, sigma0_hv: ndarray float64, 선형 m²/m², [n], ≥ 0
      - u_hh, u_vv: ndarray complex128, [n], |u| = 1
      - rho: ndarray complex128, [n], |ρ| ≤ 1, u_hh·conj(u_vv) = ρ/|ρ| (|ρ| > 0일 때)
- Algorithm Summary:
    SPM 1차: Bragg 계수 α_hh = R_s = R_h(UF-03-13), α_vv = R_p = (ε − 1)(sin²θ − ε(1 + sin²θ))/(ε·cos θ + w)², pec면 α_hh = −1, α_vv = −(1 + sin²θ)/cos²θ입니다. σ⁰_pp = 4k⁴s²l²cos⁴θ·|α_pp|²·exp(−k²l²sin²θ)(gaussian), 8k⁴s²l²cos⁴θ·|α_pp|²/(1 + 4k²l²sin²θ)^{3/2}(exponential)이고 σ⁰_hv = 0, u_pp = α_pp/|α_pp|, ρ = u_hh·conj(u_vv)입니다.
    Oh 1992: Γ0 = |(1 − √ε)/(1 + √ε)|², Γ_h = |R_h|², Γ_v = |R_v|², √p = 1 − (2θ/π)^{1/(3Γ0)}·e^{−ks}, q = 0.23·√Γ0·(1 − e^{−ks}), g = 0.7·[1 − exp(−0.65(ks)^{1.8})], σ⁰_vv = g·cos³θ·(Γ_v + Γ_h)/√p, σ⁰_hh = p·σ⁰_vv, σ⁰_hv = q·σ⁰_vv입니다. rho_hhvv가 있으면 ρ = rho_hhvv, u_hh = 1, u_vv = conj(ρ/|ρ|)(ρ = 0이면 u_vv = 1)이고, 없으면 같은 θ·ε의 SPM Bragg 위상으로 u를 정하고 |ρ| = 1입니다(P1-A11). P1-5 개정(2026-12-17): model bragg_wind 분기를 더합니다. 선택 입력 phi_w float64 [n] rad를 받아 σ⁰_pq = 16π k⁴ cos⁴θ |α_pq|² Ψ(2k sin θ, φ_w)(UF-03-24), σ⁰_hv = 0, 위상은 SPM과 같은 arg α입니다. 같은 식에 가우스 스펙트럼을 넣으면 기존 SPM 가우스 식과 같습니다(REQ-046 수락 1).
- Edge Cases:
    - Oh인데 material.pec = true 또는 name ≠ soil(IF-01이 먼저 거부): SceneError(detail="oh model requires soil"), 내부 불변식 위반
    - SPM인데 corr_length_m·correlation 없음: SceneError(detail="spm requires corr_length_m and correlation"), 내부 불변식 위반
    - θ = 0: Oh의 (2θ/π)^{1/(3Γ0)} = 0이라 √p = 1, SPM은 cos θ = 1로 유한값(시험으로 고정)
    - |α_pp| ≤ 1e-12(ε = 1, 유전 대비 없음): σ⁰_pp = 0이고 u_pp = 1로 정의, ρ = u_hh·conj(u_vv)(NaN 없음, 시험으로 고정)
    - θ ∉ [0, π/2) 또는 비유한: SceneError(detail="incidence angle out of range")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_surface_scattering_models.py::test_spm_pec_ratio_matches_closed_form_within_1e9db
      - tests/unit/test_surface_scattering_models.py::test_spm_eps_1e10_ratio_within_0p01db
      - tests/unit/test_surface_scattering_models.py::test_spm_doubling_s_adds_6p02db_both_channels
      - tests/unit/test_surface_scattering_models.py::test_spm_gaussian_and_exponential_spectra
      - tests/unit/test_surface_scattering_models.py::test_spm_copol_phase_equals_arg_rs_rp
      - tests/unit/test_surface_scattering_models.py::test_oh_matches_independent_formula
      - tests/unit/test_surface_scattering_models.py::test_oh_rho_phase_carried_by_unit_phasors
      - tests/unit/test_surface_scattering_models.py::test_chain_and_reference_backscatter_agree_on_grid
      - tests/unit/test_bragg_wind_sea.py::test_bragg_branch_with_gaussian_spectrum_matches_spm
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-15
- Parent IF: IF-03
- Goal: 면 법선과 펄스별 시선에서 국부 입사각과 레이더·국부 편파 기준 사이 회전각을 구한다
- I/O Contract:
    Input:
      - normal: ndarray float64, [3], 단위벡터(면 앞면 방향)
      - los_unit: ndarray float64, [n, 3], 산란체 → 레이더 단위벡터
    Output:
      - theta_loc: ndarray float64, rad, [n], 앞면 ∈ [0, π/2), 등진 쌍은 π/2
      - beta_rad: ndarray float64, rad, [n], ∈ (−π, π], 등진 쌍은 0
      - front: ndarray bool, [n], n̂·los > 0
- Algorithm Summary:
    §P1-2 추가 머리말의 규약대로 k̂ = −los, h = ẑ × k̂/|ẑ × k̂|, h_l = n̂ × k̂/|n̂ × k̂|, θ_loc = arccos(n̂·los), β = atan2(k̂·(h_l × h), h·h_l)를 쌍마다 벡터화해 계산합니다. Q(β) = [[cos β, −sin β], [sin β, cos β]]는 [[h·h_l, h·v_l], [v·h_l, v·v_l]]과 같습니다.
- Edge Cases:
    - |n̂ × k̂| < 1e-12(시선이 법선과 평행, 수직 입사): h_l = h, β = 0
    - |ẑ × k̂| < 1e-12(천저 시선): h = East로 두고 β를 그 기준으로 계산(SAR 측면 기하에서는 나오지 않음, 시험으로 규약만 고정)
    - n̂·los = 0 정확히: 등진 쌍(P1-3 halfspace 규약과 같음)
    - 형상 불일치·비유한: SignalError(detail="polarization frame input shape mismatch")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_polarization_basis.py::test_flat_face_beta_zero_and_theta_equals_incidence
      - tests/unit/test_polarization_basis.py::test_beta_equals_signed_lee_slope_angle_on_grid
      - tests/unit/test_polarization_basis.py::test_basis_matrix_orthonormal_and_equals_dot_products
      - tests/unit/test_polarization_basis.py::test_normal_incidence_and_backfacing_conventions
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-16
- Parent IF: IF-03
- Goal: scattering 면의 최종 점마다 편파 진폭용 위상 φ′·φ″를 pol 스트림에서 뽑는다
- I/O Contract:
    Input:
      - face_slices: list[tuple[str, slice]], scattering 면의 (target_id, 최종 점 index slice), 표적 목록 순서, 미세점 포함
      - n_total: int, ≥ 0, 장면 전체 점 수 N
      - rng_pol: numpy.random.Generator (PCG64), IF-09 pol 스트림
    Output:
      - pol_phase_rad: ndarray float64, rad, [N, 2], scattering 면 행은 [0, 2π), 나머지 행 0
- Algorithm Summary:
    표적 목록 순서대로 면마다 n = slice 길이일 때 φ′ = 2π·rng_pol.random(n), 이어서 φ″ = 2π·rng_pol.random(n)을 뽑아 그 slice의 0열·1열에 둡니다. 채널과 무관하게 항상 둘 다 뽑으므로 polarization만 다른 실행은 같은 값을 씁니다. scene 스트림은 쓰지 않습니다.
- Edge Cases:
    - scattering 면이 없음: 0으로 채운 [N, 2] 반환, 난수 미소비
    - slice가 [0, N) 밖이거나 서로 겹침, 표적 순서와 오름차순이 아님: SceneError(detail="invalid face slices for polarimetric phases"), 내부 불변식 위반
    - n = 0인 면: 난수 미소비, 다음 면으로 진행
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_polarimetric_amplitudes.py::test_pol_phases_identical_across_channels_and_scene_stream_untouched
      - tests/unit/test_polarimetric_amplitudes.py::test_pol_phases_order_is_target_then_phi1_then_phi2
      - tests/unit/test_polarimetric_amplitudes.py::test_pol_phases_zero_outside_scattering_faces
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-17
- Parent IF: IF-03
- Goal: 펄스별 시선에서 scattering 면 점들의 요청 채널 유효 RCS와 위상을 평가한다(ChannelPattern.evaluate_complex 본체)
- I/O Contract:
    Input:
      - channel: str, ∈ {HH, HV, VH, VV}
      - spec: ScatteringSpec; material: MaterialRecord; k_rad_per_m: float64, rad/m
      - normal: ndarray float64, [3], 단위벡터
      - los_unit: ndarray float64, [n, 3]
      - sigma_m2: ndarray float64, m², [n], ≥ 0 (단위 σ⁰ 기준 A_true/N × 텍스처 τ ÷ 미세 분할)
      - phase0_rad: ndarray float64, rad, [n] (φ)
      - pol_phase_rad: ndarray float64, rad, [n, 2] (φ′, φ″)
    Output:
      - sigma_eff_m2: ndarray float64, m², [n], ≥ 0
      - phase_rad: ndarray float64, rad, [n]
- Algorithm Summary:
    UF-03-15로 θ_loc·β·front를, 앞면 쌍만 UF-03-14로 σ⁰·u·ρ를 구합니다. φ를 뺀 국부 성분 s_hh = √σ⁰_hh·u_hh, s_vv = √σ⁰_vv·u_vv·(|ρ| + √(1 − |ρ|²)·e^{j(φ′ − φ)}), s_hv = s_vh = √σ⁰_hv·e^{j(φ″ − φ)}를 만듭니다. 여기에 e^{jφ}를 곱한 진폭은 P1-A10과 같은 2차 통계(채널 세기, HH-VV 상관 ρ, 교차·동일 편파 무상관)를 가지는 동등 표현입니다(ρ의 위상을 u_hh·conj(u_vv)에 둠). 점 단위 값까지 P1-A10 식과 같지는 않습니다.
    S_radar = Q(β)·S_loc·Q(β)ᵀ에서 채널 원소 m(HH (0,0), HV (0,1), VV (1,1), VH는 상호성으로 HV와 같은 (0,1) 식)을 골라 sigma_eff = sigma_m2·|m|², phase = phase0 + arg m을 냅니다. |m| = 0이거나 등진 쌍이면 sigma_eff = 0, phase = phase0입니다. P1-5 개정(2026-12-17): bragg_wind 면이면 펄스별 시선의 수평 방위와 풍향으로 φ_w = (바람이 불어오는 방위) − (레이더 쪽 시선 수평 방위)를 구해 UF-03-14에 넘깁니다.
- Edge Cases:
    - 미등록 channel: SceneError(detail="unknown polarization channel")
    - 입력 형상 불일치(n이 서로 다름, pol_phase_rad가 [n, 2]가 아님)·비유한: SignalError(detail="channel pattern input shape mismatch")
    - HV와 VH: S_radar가 대칭이고 두 채널이 같은 (0,1) 식을 쓰므로 출력이 비트 동일(시험으로 고정). (1,0)을 따로 계산하면 덧셈 순서 차이로 마지막 비트가 다를 수 있음
    - 수평면(β = 0)·SPM: σ⁰_hv = 0이라 HV 출력 sigma_eff = 0
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_polarimetric_amplitudes.py::test_flat_face_channel_sigma_equals_model_sigma0
      - tests/unit/test_polarimetric_amplitudes.py::test_hv_and_vh_outputs_bit_identical
      - tests/unit/test_polarimetric_amplitudes.py::test_ensemble_copol_correlation_equals_rho
      - tests/unit/test_polarimetric_amplitudes.py::test_ensemble_cross_and_copol_uncorrelated
      - tests/unit/test_polarimetric_amplitudes.py::test_backfacing_pairs_zero_sigma_and_phase0_kept
      - tests/unit/test_polarization_basis.py::test_rotation_preserves_span_per_point
      - tests/unit/test_polarimetric_amplitudes.py::test_bragg_channel_amplitude_uses_pulse_wind_angle
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-18
- Parent IF: IF-03
- Goal: 점·정준 표적의 BSA 산란 행렬과 요청 채널의 세기 이득·위상 이동을 정한다
- I/O Contract:
    Input:
      - target_spec: dict, kind ∈ {point, canonical}; canonical은 shape ∈ {plate, dihedral, trihedral, sphere}, orientation_deg float64 | None(dihedral만); point는 scattering_matrix [[hh, hv], [vh, vv]](원소마다 [re, im]) | None
      - channel: str, ∈ {HH, HV, VH, VV}
    Output:
      - S: ndarray complex128, [2, 2], 대칭
      - gain: float64, ≥ 0, = |S_pq|²
      - phase_shift_rad: float64, rad, = arg S_pq (S_pq = 0이면 0)
- Algorithm Summary:
    plate·trihedral·sphere는 diag(1, 1), dihedral은 ψ = orientation_deg(rad, 없으면 0)로 [[cos 2ψ, sin 2ψ], [sin 2ψ, −cos 2ψ]], point는 사용자 행렬 또는 diag(1, 1)입니다(P1-A15). 채널 원소 S_pq를 골라 gain과 phase_shift를 냅니다.
    σ·위상 적용은 UF-03-05가 미세 군집까지 마친 그 표적의 최종 점에 σ_i·gain, phase0_i + phase_shift로 합니다(미세점 위상이 기본 위상을 대체하기 때문).
- Edge Cases:
    - 비대칭 행렬(상대 오차 > 1e-12)·원소가 모두 0(IF-01이 먼저 거부): SceneError(target_id, detail="invalid scattering matrix"), 내부 불변식 위반
    - dihedral 외 정준 표적에 orientation_deg(IF-01이 먼저 거부): SceneError(target_id, detail="orientation only for dihedral")
    - S_pq = 0(예: 삼면각 HV): gain = 0, phase_shift = 0, 점은 Scatterers에 남고 IF-04의 amp > 0 선택에서 빠짐
    - 미등록 channel: SceneError(detail="unknown polarization channel")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_scattering_matrix.py::test_canonical_bsa_matrices
      - tests/unit/test_scattering_matrix.py::test_dihedral_22p5deg_equal_hh_and_hv_magnitude
      - tests/unit/test_scattering_matrix.py::test_point_matrix_channel_gain_and_phase
      - tests/unit/test_scattering_matrix.py::test_zero_element_gives_zero_gain_and_zero_phase
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

### P1-1 추가 (2026-12-10)

> 레이트레이싱 공통 규약(UF-03-22·23, UF-10-06 ~ 11, UF-08-33·34): 시간 규약 exp(+jωt), 전파 exp(−jk·r), ε = ε′ − jε″. 전기장은 3차원 벡터로 따라가고, 송신·수신 기준은 P1-2 BSA 벡터 h = ẑ × k̂/|·|, v = h × k̂(k̂ = 레이더 → 장면)를 양쪽에 그대로 씁니다. 채널 값은 S_pq = e_p·E(송신 e_q)입니다. 등가 산란체의 진폭은 σ = |S|²(m²), 위상 arg S이고, 거리 위상은 p_eq에서 나옵니다. 이 규약에서 평판·삼면각 HH−VV 0°, 이면각 180°, 쌍정 SPM의 단상 극한 = UF-03-17임을 수치로 확인했습니다(2026-12-10, evidence_pack/p1_raytracing/uf_design_check/).

- UF-ID: UF-03-19
- Parent IF: IF-03
- Goal: 상자 건물 명세를 벽과 지붕의 3D 다각형 목록으로 바꾼다
- I/O Contract:
    Input:
      - spec: dict, footprint_m float64 [M, 2] m(M ≥ 3, 위에서 반시계), base_z_m float64 m, height_m float64 m > 0, walls: surface 또는 list[surface] [M], roof: surface
      - target_id: str
    Output:
      - polygons: list[FacePolygon(face_id: str, vertices_m: float64 [4 | M, 3] m, surface: dict)], 길이 M + 1, 벽 0 … M−1 다음 지붕
- Algorithm Summary:
    벽 i는 밑면 변 (P_i, P_{i+1})의 사각형 [P_i@base, P_{i+1}@base, P_{i+1}@top, P_i@top]이고, 밑면이 반시계라 법선(Newell)이 바깥을 향합니다. 지붕은 밑면 다각형을 top 높이에 그대로 둔 것이라 법선이 +z입니다. 바닥은 만들지 않습니다.
    face_id는 `<id>:wall:<i>`, `<id>:roof`입니다. walls가 하나면 모든 변에 같은 surface를 씁니다.
- Edge Cases:
    - 오목한 밑면(ㄱ자): 벽은 변마다 하나, 지붕은 오목 다각형 그대로(삼각분할은 UF-03-20)
    - 밑면이 시계 방향·자기 교차, height_m ≤ 0(IF-01이 먼저 거부): SceneError(target_id, detail="invalid footprint"), 내부 불변식 위반
    - walls 목록 길이 ≠ M: SceneError(target_id, detail="walls length mismatch"), 내부 불변식 위반
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_mesh_scatterers.py::test_box0_polygons_order_and_outward_normals
      - tests/unit/test_mesh_scatterers.py::test_concave_footprint_walls_and_roof
      - tests/unit/test_mesh_scatterers.py::test_wall_surface_list_maps_to_edges
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-20
- Parent IF: IF-03
- Goal: 장면의 모든 메시 면과 평면 분포면을 삼각형 메시 SceneMesh로 모은다
- I/O Contract:
    Input:
      - faces: list[FacePolygon], 표적 목록 순서(building의 벽·지붕, 메시가 아닌 2D·3D 평면 분포면; 2D면 z_m을 붙인 3D 꼭짓점)
      - sources: dict[target_id, MeshSource], inline·파일 메시
      - surfaces: dict[face_id, {surface, sigma0_db | scattering, material}], MaterialRecord는 UF-03-12 출력
    Output:
      - mesh: SceneMesh(if_list.md 공통 데이터형), tri_normal float64 [T, 3] 단위벡터, tri_area_m2 float64 [T] ≥ 1e-6
      - poly_tri_map: dict[face_id, int32 [n_ear]], 다각형의 ear-clip 삼각형 순서 → SceneMesh 삼각형 번호
- Algorithm Summary:
    표적 목록 순서로 면을 돕니다. 다각형은 UF-03-06 FaceFrame의 uv에서 UF-03-03·03-08과 같은 ear-clip으로 나누므로, 표본화가 고른 삼각형 번호와 poly_tri_map이 맞습니다. 메시 표적은 삼각형을 그대로 넣습니다.
    법선은 (b − a) × (c − a)를 정규화한 것이고 넓이는 그 길이의 절반입니다. MeshFace는 다각형마다 하나, inline·파일 메시는 그룹마다 하나이고, reflector = (material이 있음)입니다. 같은 평면인 면만 MeshFace.normal을 채웁니다(다각형은 항상, 그룹은 법선 성분 차 ≤ 1e-12일 때). P1-4 개정(2026-12-14): 펼친 지형·건물을 표적 목록 순서로 넣습니다. 지형 삼각형은 표본화에서 버린 점이 있어도 가림에 남습니다.
- Edge Cases:
    - 메시 표적이 없는 장면: 호출하지 않음(scene_mesh = None)
    - 넓이 < 1e-6 m² 삼각형(다각형 분할에서 생김): SceneError(target_id, detail="degenerate triangle")
    - 점·정준 표적: 담지 않음(가림·반사에 참여하지 않음)
    - surface 정의가 없는 그룹: SceneError(target_id, detail="group without surface"), 내부 불변식 위반
    - 같은 입력 두 번: 배열이 비트 동일(궤적·seed와 무관, REQ-017)
    - (P1-4) 지형 메시 그룹 ground가 material을 가지면 reflector
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_mesh_scatterers.py::test_box0_mesh_has_ten_triangles_with_outward_normals
      - tests/unit/test_mesh_scatterers.py::test_poly_tri_map_matches_ear_clip_sampling
      - tests/unit/test_mesh_scatterers.py::test_flat_ground_is_included_as_reflector_when_material_given
      - tests/unit/test_mesh_scatterers.py::test_sigma0_face_is_not_reflector
      - tests/unit/test_mesh_scatterers.py::test_geo_terrain_triangles_stay_in_scene_mesh
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-21
- Parent IF: IF-03
- Goal: inline·파일 메시의 rough 삼각형 하나에 부산란체를 균일하게 뿌린다
- I/O Contract:
    Input:
      - vertices_m: ndarray float64, m, [3, 3], 감김 순서
      - tri_id: int ≥ 0, SceneMesh 번호
      - surface: dict, {sigma0_db float dB ∈ [−60, 10] | scattering, density int ≥ 10}
      - cell_area_m2: float64, m², > 0 (DerivedQuantities.density_cell_slant_m2)
      - rng_scene: numpy.random.Generator
    Output:
      - partial: Scatterers, pos_m float64 [N, 3], sigma_m2 float64 [N], phase0_rad float64 [N] ∈ [0, 2π), tri_id int32 [N]
- Algorithm Summary:
    N = ⌈density·A_tri/cell_area⌉. 난수는 무게중심(2N개) → 위상(N개) 순서로 씁니다(삼각형 선택 추출이 없는 점만 UF-03-03과 다름). r1 + r2 > 1이면 (1 − r1, 1 − r2)로 접고 pos = a + r1(b − a) + r2(c − a)입니다.
    σ_i = σ⁰·A_tri/N(sigma0_db 면) 또는 A_tri/N(scattering 면, 단위 σ⁰)입니다. 텍스처는 그룹이 한 평면이면 UF-03-06 FaceFrame, 아니면 그 삼각형의 FaceFrame으로 UF-03-09를 씁니다. P1-4 개정(2026-12-14): 선택 인자 exclude_xy(ENU 수평 다각형 목록)를 받아, 표본화한 뒤 수평 투영이 그 다각형 안인 점을 버립니다. 난수 소비와 남은 점의 값은 제외하지 않았을 때와 같고, 인자가 없으면 기존과 비트 동일합니다. σ_i는 제외 전 N으로 정하므로 남은 σ 합은 윤곽 밖 넓이 × σ⁰의 기댓값입니다.
- Edge Cases:
    - Σσ_i = σ⁰·A_tri(상대오차 ≤ 1e-12)
    - density < 10: SceneError(detail="density below 10 per resolution cell")
    - 장면 전체 점 수 > 10⁷: UF-03-05가 planned_points 합으로 먼저 거부
    - 모든 점의 평면 거리 ≤ 1e-9 m, 무게중심 좌표 ∈ [−1e-12, 1 + 1e-12]
    - smooth 그룹: 호출하지 않음(부산란체 없음)
    - (P1-4) 삼각형 전체가 윤곽 안: 점 0개(오류 아님)
    - (P1-4) exclude_xy = []: 기존과 비트 동일
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_mesh_scatterers.py::test_triangle_samples_inside_and_on_plane
      - tests/unit/test_mesh_scatterers.py::test_triangle_sigma_sum_equals_sigma0_area
      - tests/unit/test_mesh_scatterers.py::test_triangle_count_follows_slant_cell_rule
      - tests/unit/test_mesh_scatterers.py::test_texture_of_a_flat_group_spans_its_triangles
      - tests/unit/test_mesh_scatterers.py::test_exclude_xy_drops_points_and_keeps_stream
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-22
- Parent IF: IF-03
- Goal: 재질 면의 결맞음 정반사 계수와 반사 방향·국부 편파 기준을 구한다
- I/O Contract:
    Input:
      - material: MaterialRecord(eps | pec); rms_height_m: float64, m, ≥ 0(smooth 면 0); k_rad_per_m: float64, rad/m
      - normal: ndarray float64, [3] 또는 [n, 3], 단위벡터
      - k_in: ndarray float64, [n, 3], 단위벡터, 면으로 들어가는 전파 방향(k_in·n̂ < 0)
      - xp: numpy | cupy
    Output:
      - gamma_s, gamma_p: ndarray complex128, [n], |Γ| ≤ 1
      - k_out: ndarray float64, [n, 3] = k_in − 2(k_in·n̂)n̂
      - s_hat, p_in, p_out: ndarray float64, [n, 3], 단위벡터
- Algorithm Summary:
    θ = arccos(−k_in·n̂), (R_h, R_v) = UF-03-13, Γ_s = R_h·f, Γ_p = R_v·f, f = exp(−2(k·s·cos θ)²)입니다(P1-A21).
    ŝ = k_in × n̂/|·|, p̂_in = ŝ × k_in, p̂_out = ŝ × k_out이고, 반사장은 E_r = Γ_s(ŝ·E)ŝ + Γ_p(p̂_in·E)p̂_out입니다. 이 부호에서 완전 도체(R_h = −1, R_v = +1)의 접선 전기장이 0이 됩니다(수치 확인: evidence_pack/p1_raytracing/uf_design_check/).
- Edge Cases:
    - 수직 입사(|k_in × n̂| < 1e-9): ŝ = n̂ × East(|n̂·East| > 0.9면 n̂ × North)를 정규화. Γ_s·Γ_p 부호 차이 때문에 E_r은 ŝ 선택과 무관해야 함(시험)
    - 뒷면 입사(k_in·n̂ ≥ 0): SignalError(detail="reflection from back side"), 호출자(UF-10-07·09)가 먼저 거름
    - θ → π/2: UF-03-13 입력을 π/2 − 1e-9로 자름
    - sigma0_db 면(material 없음): 호출하지 않음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_sbr_tracing.py::test_pec_reflection_cancels_tangential_field
      - tests/unit/test_sbr_tracing.py::test_rough_reflection_attenuation_factor
      - tests/unit/test_sbr_tracing.py::test_normal_incidence_independent_of_basis_choice
      - tests/unit/test_sbr_tracing.py::test_fresnel_magnitudes_match_p12
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-23
- Parent IF: IF-03
- Goal: SPM 면의 1차 쌍정 산란 진폭 계수를 구한다
- I/O Contract:
    Input:
      - spec: ScatteringSpec(model spm, rms_height_m, corr_length_m m, correlation); material: MaterialRecord; k_rad_per_m: float64, rad/m
      - normal: ndarray float64, [3] 또는 [n, 3], 단위벡터
      - k_in: ndarray float64, [n, 3], 단위벡터, k_in·n̂ < 0; k_out: ndarray float64, [n, 3], 단위벡터, k_out·n̂ > 0
      - xp: numpy | cupy
    Output:
      - f: ndarray complex128, [n, 2, 2], 행 = 산란 기준 (h_s, v_s), 열 = 입사 기준 (h_i, v_i), |f_pq|² = σ⁰_pq
      - h_i, v_i, h_s, v_s: ndarray float64, [n, 3], 단위벡터
- Algorithm Summary:
    기준은 h_i = n̂ × k_in/|·|, v_i = h_i × k_in, h_s = n̂ × k_out/|·|, v_s = h_s × k_out(FSA)이고 φ = 접선 성분 사이의 각입니다. α_pq는 evidence_pack/p1_raytracing/source_check/README.md의 닫힌 식(맥스웰 경계조건에서 유도해 확인)이고, 완전 도체는 ε → ∞ 극한 α_hh = cos φ, α_vh = sin φ/cos θ_s, α_hv = sin φ/cos θ_i, α_vv = (sin θ_i sin θ_s − cos φ)/(cos θ_i cos θ_s)입니다.
    f = −g·α, g = √(16π k⁴ cos²θ_i cos²θ_s·S(q)), q = k·|접선(k_out − k_in)|, S는 ∫S d²q = s²인 2차원 스펙트럼으로 gaussian S = s²l²/(4π)·e^{−q²l²/4}, exponential S = s²l²/(2π)·(1 + q²l²)^{−3/2}입니다. 부호 −는 단상 극한이 P1-2 채널 진폭(UF-03-17)과 부호까지 같게 하는 규약입니다.
- Edge Cases:
    - 단상 극한(k_out = −k_in): 레이더 기준으로 옮긴 네 채널 복소값이 UF-03-17과 같음(√σ⁰_hh 대비 차 ≤ 1e-7. 구현에서 1e-9에서 고침: P1-2 회전 코드가 √(1 − cos²)로 약 1.5e-8의 반올림을 가짐)
    - 수직 입사·산란(접선 성분 < 1e-9): h = n̂ × East 고정 규칙, φ = 0
    - k_out·n̂ ≤ 0 또는 k_in·n̂ ≥ 0: f = 0(가려진 쪽)
    - Oh·sigma0_db 면: 호출하지 않음(UF-10-09의 단상 근사)
    - ε = 1(대비 없음): f = 0
    - 상반성: f_pq(k_in → k_out)와 f_qp(−k_out → −k_in)의 크기가 같음(시험)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_bistatic_spm.py::test_backscatter_limit_matches_p12_channel_response
      - tests/unit/test_bistatic_spm.py::test_reciprocity_of_bistatic_amplitudes
      - tests/unit/test_bistatic_spm.py::test_matches_maxwell_perturbation_solution
      - tests/unit/test_bistatic_spm.py::test_pec_limit_matches_large_epsilon
      - tests/unit/test_bistatic_spm.py::test_spectrum_integral_equals_height_variance
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


### P1-5 추가 (2026-12-17)

- UF-ID: UF-03-24
- Parent IF: IF-03
- Goal: Elfouhaily 풍파 스펙트럼으로 Bragg 파수의 2D 높이 스펙트럼을 계산한다
- I/O Contract:
    Input:
      - u10_m_s: float64 ∈ [2, 20] m/s
      - k_rad_per_m: float64 [n] > 0 rad/m(Bragg 파수 K_B = 2k sin θ)
      - phi_rad: float64 [n] rad(바람이 불어오는 방향과 레이더 쪽 시선 수평 성분 사이 각, 0 = 마주 봄)
    Output:
      - psi: float64 [n] m⁴ ≥ 0(Ψ(K, φ), ∬Ψ K dK dφ = ⟨h²⟩)
      - s_omni: float64 [n] m³ ≥ 0(S(K))
      - delta: float64 [n] ∈ (−1, 1)(Δ(K))
- Algorithm Summary:
    Elfouhaily 외(1997) 완전 발달 바다(역 파령 Ω = 0.84): 위상 속도 c(K) = √(g/K·(1 + (K/K_m)²)), k_p = g·Ω²/U10², 장파 B_l(α_p, L_PM, J_p, γ, σ)와 단파 B_h(α_m(u*), c_m, K_m)의 합, S = K⁻³(B_l + B_h). 마찰 속도 u* = √C_d·U10, C_d = (0.8 + 0.065 U10)·10⁻³.
    Δ(K) = tanh(a_0 + a_p (c/c_p)^2.5 + a_m (c_m/c)^2.5), Φ = (1 + Δ cos 2φ)/(2π), Ψ = S·Φ/K. 원문 대조 완료(2026-12-17, `evidence_pack/p1_volume/source_check/elfouhaily1997_check.md`): 식 (2), (3), (24), (30) ~ (32), (34), (40), (41), (44), (49), (57), (59)를 따르고, F_m은 식 (41) exp{−¼(K/K_m − 1)²}만입니다(L_PM·J_p 없음). docstring에 식 번호를 적습니다.
- Edge Cases:
    - U10 범위 밖·비유한: ValueError(IF-01이 막으므로 내부 불변식 위반)
    - K ≤ 0 또는 비유한 원소: ValueError(detail에 첫 위치)
    - n = 0: 빈 배열 셋 반환
    - φ와 φ + π의 Ψ가 같음(Φ가 cos 2φ만 가짐, 풍상/풍하 비대칭 없음, P1-A42)
    - k와 phi의 shape가 다름: ValueError
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_bragg_wind_sea.py::test_elfouhaily_mean_square_slope_near_cox_munk
      - tests/unit/test_bragg_wind_sea.py::test_spectrum_spreading_is_pi_periodic_and_upwind_brighter
      - tests/unit/test_bragg_wind_sea.py::test_spectrum_constants_match_independent_transcription
      - tests/unit/test_bragg_wind_sea.py::test_spectrum_rejects_bad_inputs
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-25
- Parent IF: IF-03
- Goal: 수평 영역 위 수관 층에 체적 부산란체를 뽑고 쌍극자 방향과 수관 감쇠 행을 붙인다
- I/O Contract:
    Input:
      - region: FaceFrame(수평 다각형, normal +z) 또는 tri_m float64 [3,3] m(지형 삼각형)
      - h_v: float64 m ∈ (0, 60] 또는 함수 float64 [n,3] → float64 [n](geo: 위치별 수관 높이)
      - kappa_np_per_m: float64 > 0
      - gamma0_v: float64 ∈ [10⁻⁴, 1] 선형
      - density: int ≥ 10
      - cell_m2: float64 > 0(ρ_r·ρ_az)
      - layer_normal: float64 [3] 단위(층 위 법선 = 바닥 법선)
      - ground_z: 함수 float64 [n,2] → float64 [n] | None(geo 지형 높이, 다각형이면 base_z_m 상수)
      - keep: 함수 float64 [n,3] → bool [n] | None
      - rng_volume: numpy.random.Generator(PCG64)
    Output:
      - partial Scatterers: pos_m float64 [m,3], sigma_m2 float64 [m] > 0, phase0_rad float64 [m] ∈ [0, 2π), tri_id int32 [m] = −1
      - dipole_u: float64 [m,3] 단위
      - CanopyRows: depth_m float64 [m] ≥ 0, layer_normal float64 [m,3], kappa_np_per_m float64 [m]
- Algorithm Summary:
    N = ⌈density·A_h / cell_m2⌉(A_h = 수평 투영 넓이). 난수 순서: [N,2] 수평 위치(다각형은 ear-clip 삼각형 넓이 비례 선택 + 무게중심 √r 변환, 삼각형은 √r 변환) → [N] 높이 비율 s ~ U[0, 1] → [N] cos θ_u ~ U[−1, 1] → [N] φ_u ~ U[0, 2π) → [N] 위상 ~ U[0, 2π).
    z = h_v·s(바닥 위), pos = (x, y, ground_z + z), σ_i = 10·κ·h_v·γ⁰_v·A_h / N(h_v가 함수면 그 점의 값), d⊥ = (h_v − z)·cos α(α = arccos(n̂·ẑ)). keep이 거짓인 행은 모두 뽑은 뒤 버립니다(난수 소비 불변).
    3-Gate(2026-12-18): RNG 순서(구현): 다각형이면 먼저 [N] 삼각형 선택(면적 비례), 이어서 random(2N)을 (2, N)으로 나눈 무게중심 좌표(UF-03-21의 접기 규칙), [N] 높이, [N] cos θ_u, [N] φ_u, [N] 위상입니다. 삼각형은 6N, 다각형은 7N개를 씁니다. 높이 오류의 detail에 첫 위치를 적습니다.
- Edge Cases:
    - N = 0(넓이 0): 빈 결과, 난수 소비 0
    - density < 10: SceneError(target_id, P1-3과 같음)
    - h_v 함수가 0 이하·비유한을 냄: SceneError(target_id, detail에 위치)
    - keep이 모두 거짓: 빈 결과, 난수 소비는 N개분 그대로
    - layer_normal이 단위 벡터가 아님(|n| − 1 > 1e-9): ValueError
    - 같은 입력·같은 Generator 상태면 결과가 비트 동일(궤적 무관, REQ-017)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_volume_scattering.py::test_volume_rows_count_heights_and_uniform_dipoles
      - tests/unit/test_volume_scattering.py::test_volume_sigma_normalisation_reproduces_layer_sigma0
      - tests/unit/test_volume_scattering.py::test_volume_keep_mask_drops_rows_without_changing_draws
      - tests/unit/test_volume_scattering.py::test_volume_rows_reject_low_density_and_bad_height
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-26
- Parent IF: IF-03
- Goal: 레이더 채널의 BSA 기저로 무작위 쌍극자의 채널 산란 계수를 계산한다
- I/O Contract:
    Input:
      - channel: str ∈ {HH, HV, VH, VV}
      - dipole_u: float64 [n,3] 단위
      - los: float64 [n,3] 단위(산란체 → 레이더)
    Output:
      - m: float64 [n] ∈ [−1, 1](σ_eff = σ·m², 위상 = phase0 + (m < 0이면 π))
- Algorithm Summary:
    k̂ = −los, h = ẑ × k̂ / |ẑ × k̂|, v = h × k̂(P1-2 BSA, UF-03-15와 같은 정의), m = (p̂·u)(q̂·u). HV와 VH는 같은 값(상호성).
    3-Gate(2026-12-18): 오류 형식은 프로젝트 오류 클래스 SignalError입니다(연직 시선, 모르는 채널, 형 불일치). ValueError의 하위 클래스가 아닙니다.
- Edge Cases:
    - los가 연직(|ẑ × k̂| < 1e-12): ValueError(BSA 기저 정의 불가, SAR 기하에서는 생기지 않음)
    - channel이 집합 밖: ValueError
    - n = 0: 빈 배열
    - dipole_u와 los의 shape 불일치: ValueError
    - 구면 균일 u에 대한 평균: ⟨m²⟩ = 1/5(HH·VV), 1/15(HV), ⟨m_hh·m_vv⟩ = 1/15
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_volume_scattering.py::test_dipole_channel_amplitude_matches_projection
      - tests/unit/test_volume_scattering.py::test_random_dipole_channel_moments
      - tests/unit/test_volume_scattering.py::test_dipole_amplitude_rejects_vertical_los_and_bad_channel
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-27
- Parent IF: IF-03
- Goal: geo 지형의 지면 부산란체에 토지 피복 분류별 모델을 배정하고 volume 분류의 체적 행을 만든다
- I/O Contract:
    Input:
      - ground: partial Scatterers(geo 지형 행, pos_m float64 [n,3], tri_id int32 [n])
      - scene_mesh: SceneMesh(지형 삼각형 꼭짓점·법선)
      - land_cover: LandCover(GeoScene.land_cover)
      - frame: EnuFrame
      - cell_m2: float64 > 0
      - footprints_xy: list[float64 [k,2]]
      - rng_volume: numpy.random.Generator(PCG64)
    Output:
      - model_code: int16 [n](0 = ground, 그 밖 = 분류 코드)
      - CanopyRows(지면 행, volume 분류만 d⊥ = h_v·cos α, 그 밖 0)
      - water_groups: dict[(삼각형 법선 키, 코드) → int32 행 목록]
      - volume: partial Scatterers + dipole_u + CanopyRows(지형 삼각형 순서)
- Algorithm Summary:
    지면 점마다 UF-11-09로 (코드, h_v)를 구해 분류표의 kind로 나눕니다(지면 행의 위치·위상·scene 난수는 그대로). volume 지면 행에는 그 삼각형 기울기 α로 d⊥ = h_v·cos α를 붙입니다.
    체적 행은 지형 삼각형 순서로 UF-03-25를 부르되, h_v = 위치별 조회, keep = (분류 kind가 volume) ∧ (건물 윤곽 밖), ground_z = 삼각형 평면 높이입니다.
    3-Gate(2026-12-18): 체적 행은 영역(codes_in_region)에 있는 volume 분류만, 지면 행이 있는 삼각형만, 삼각형마다 분류별로(코드 오름차순) UF-03-25를 한 번씩 부릅니다(분류마다 κ·γ⁰_v·density가 달라서). 영역에 volume 분류가 없으면 volume 스트림을 쓰지 않습니다. 지면 행의 분류가 codes_in_region 밖이면 SceneError입니다(UF-11-07이 지형 정점 코드를 codes_in_region에 더하므로 보통 생기지 않음).
- Edge Cases:
    - land_cover가 None: 호출하지 않음(P1-4 경로)
    - 지면 점의 코드가 분류표에 없음: SceneError(내부 불변식 위반, UF-11-07이 막음)
    - volume 분류가 하나도 없는 영역: 체적 행 0개, volume 스트림 소비는 삼각형별 N개분(keep이 모두 거짓)
    - 삼각형이 연직(cos α < 1e-6): 그 삼각형에서 체적 행을 만들지 않음(수평 넓이 0)
    - 결과의 행 수·순서가 표적 정의와 seed만의 함수(궤적 무관)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_land_cover_input.py::test_assign_models_rejects_rows_outside_the_checked_codes
      - tests/unit/test_land_cover_input.py::test_assign_models_keeps_ground_rows_unchanged
      - tests/unit/test_land_cover_input.py::test_assign_models_rejects_unknown_code
    Chain Verification:
      - tests/integration/test_land_cover_assignment_integration.py::test_georeg0_class_fractions_match_terrain_area
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


### P2-1 추가 (2026-12-18)

- UF-ID: UF-03-28
- Parent IF: IF-03
- Goal: earth_curvature 장면의 합성 표적과 격자 점을 타원체면에 맞춰 E 좌표로 옮긴다 (IF-01·IF-03·IF-05 공유)
- I/O Contract:
    Input:
      - items: list[Mapping](정규화본 표적 dict 목록) 또는 points: ndarray float64 m [P,3](x, y = E 수평, z = 타원체 높이 − h0)
      - frame: EnuFrame
    Output:
      - 같은 형: 옮긴 표적 dict 목록(새 dict, 입력은 바꾸지 않음) 또는 points float64 m [P,3](E)
- Algorithm Summary:
    점: 수평 (x, y)를 두고 측지 높이 h(x, y, z')가 h0 + z가 되는 ENU z'를 연직선 위 Newton으로 풉니다(시작 z' = z, 갱신 z' −= (h − h0 − z)/(∂h/∂z'), 잔차 ≤ 1e-6 m, 최대 10회. h는 UF-06-04 역변환).
    강체 표적: 기준점 r(surface·volume = 꼭짓점 평균, building = 바닥 윤곽 꼭짓점 평균(바닥 높이), mesh = 꼭짓점 평균(inline은 config의 꼭짓점, 파일은 IF-01이 읽은 ENU 꼭짓점(units·yaw·translate 적용)의 평균을 DerivedQuantities.curvature_mesh_refs로 넘김. 3-Gate 2026-12-19, A3), canonical = position_m)을 점 규칙으로 r'에 옮기고, frame 연직 ẑ를 r'의 타원체 법선 n̂(E)로 보내는 최소 회전 R(Rodrigues)로 v' = r' + R(v − r)를 적용합니다. canonical의 orientation도 R을 받고, 메시는 꼭짓점 전체에 같은 강체 변환을 적용합니다. point 표적은 점 규칙, geo 표적은 그대로 둡니다(이미 정확 변환). 구현 반영(2026-12-19): 회전 R은 point·surface 다각형·inline mesh 꼭짓점에 적용합니다. building·volume(연직 기둥 스키마), canonical(스칼라 orientation), 파일 mesh(translate_m만 바꿀 수 있음)는 기준점 이동 r' − r만 적용합니다. 이 스키마에는 기울기를 담을 곳이 없기 때문이며, 남는 기울기는 수평 거리/R(8 km에서 1.3 mrad)입니다. 구현 보고서에 남겼습니다. 3-Gate(2026-12-19): 정규화가 파일 mesh에 translate_m을 늘 써 넣어 기준점이 원점이 되던 것을 고쳤습니다(파일 mesh는 읽은 꼭짓점의 평균, 50 km 규칙도 그 점). inline mesh는 정규화 뒤 transform이 없으므로 transform을 굽는 분기를 지웠습니다(A12). 2-D 면(polygon_m + z_m)은 R = I(frame 원점)이면 2-D 꼴을 지켜 P0 표본 경로가 그대로이고, R ≠ I이면 회전한 3-D 다각형이 되어 P1-3 면 경로(자동 face 패턴)로 표본화됩니다(A4).
- Edge Cases:
    - 기준점이 frame 원점에서 수평 50 km 밖: ConfigError(key="scene.targets[i]", violated_rule="out_of_range", detail에 거리 km). 정확히 50 km는 통과
    - Newton이 10회 안에 1e-6 m에 못 미침(수평 50 km 안·z ∈ [−100, 3000] m에서는 생기지 않음): ConfigError(violated_rule="out_of_range", detail="curvature solve did not converge")
    - P = 0 또는 빈 표적 목록: 그대로 빈 것을 돌려줌
    - geo 표적·이미 옮긴 표적의 중복 호출 방지: 호출자가 earth_curvature일 때 한 번만 부름(UF-03-05, UF-01-03, UF-05-04)
    - 기준점이 frame 원점(r = 0, z = 0): R = 단위, 표적 그대로(1e-12 m)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_earth_curvature.py::test_points_height_matches_geodetic_1e_6
      - tests/unit/test_earth_curvature.py::test_rigid_polygon_normal_and_distances
      - tests/unit/test_earth_curvature.py::test_canonical_orientation_and_mesh_reference_point
      - tests/unit/test_earth_curvature.py::test_geo_targets_skipped
      - tests/unit/test_earth_curvature.py::test_reference_beyond_50km_rejected
      - tests/unit/test_earth_curvature.py::test_file_mesh_reference_is_its_loaded_vertex_mean
      - tests/unit/test_earth_curvature.py::test_flat_surface_at_origin_keeps_its_form
      - tests/unit/test_earth_curvature.py::test_volume_moves_rigidly_with_its_reference_point
      - tests/unit/test_earth_curvature.py::test_three_d_polygon_reference_is_its_vertex_mean
      - tests/unit/test_earth_curvature.py::test_file_mesh_without_loaded_reference_is_refused
      - tests/unit/test_earth_curvature.py::test_empty_normals_and_non_convergence
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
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
    P1-1 개정(2026-12-10): RawSynthesizer의 선택 속성 capabilities: frozenset[str](없으면 빈 집합)를 읽습니다. 기본 제공 direct·impulse_fft는 {"illumination"}을 선언합니다.
- Edge Cases:
    - 미등록 이름: ConfigError(key="synthesis.method", violated_rule="unknown_synthesis_method")
    - 지원하지 않는 backend: ConfigError(violated_rule="backend_not_supported")
    - params에 미등록 키·단위 없는 스키마 키: ConfigError(key="synthesis.params.<k>", violated_rule="unknown_key" | "unit_missing")
    - 같은 이름 중복 등록: 등록 시점에 RadarSimError(code="duplicate_synthesizer")
    - engine=finufft인데 finufft(CPU)·cufinufft(GPU 백엔드)를 import할 수 없음: ConfigError(key="synthesis.params.engine", violated_rule="engine_unavailable"), 자동 설치나 builtin 대체 없음
    - (P1-1) capabilities가 없는 기존 등록 방식: 빈 집합으로 봄(등록 거부하지 않음)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_synthesizer_registry.py::test_resolve_known_methods
      - tests/unit/test_synthesizer_registry.py::test_resolve_rejects_unknown_method_and_params
      - tests/unit/test_synthesizer_registry.py::test_duplicate_registration_rejected
      - tests/unit/test_synthesizer_registry.py::test_builtin_params_schema_units_and_ranges
      - tests/unit/test_synthesizer_registry.py::test_finufft_engine_unavailable_rejected
      - tests/unit/test_synthesizer_registry.py::test_capabilities_default_empty_and_builtin_declared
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
      - (P2-1) antenna_axes: ndarray float64 [k,3,3] | None(행 a, e, d)
    Output:
      - frame: tuple of ndarray float64 [k, 3] ×3 — u_along(진행 방향 단위), u_el(고각 축 단위), u_bore(boresight 단위), 오른손 직교
- Algorithm Summary:
    u_along = v/|v|입니다. 수평 측면 벡터는 u_side = ±(u_along × ẑ)/|·|이고, right면 +, left면 −입니다.
    u_bore = −cos(θ_l)·ẑ' + sin(θ_l)·u_side입니다(ẑ'는 u_along에 직교화한 상향 벡터). u_el = u_bore × u_along을 단위화합니다(가정 A9: 자세 미모의). P2-1 개정(2026-12-18): 선택 입력 antenna_axes(PlatformState.antenna_axes, [k,3,3])가 있으면 계산하지 않고 그 펄스의 (a, e, d)를 (u_along, u_el, u_bore) 자리로 돌려줍니다. 없으면 지금의 A9 식 그대로입니다(비트 동일). 방향 코사인과 이득식(UF-04-06)은 바뀌지 않습니다.
- Edge Cases:
    - 속도가 수직에 가까움(|v_h|/|v| < 1e-3): SignalError(detail="velocity nearly vertical; side vector undefined")
    - |v| = 0 또는 비유한: SignalError(pulse_index)
    - k = 1 단일 펄스: [1, 3] shape 유지
    - (P2-1) antenna_axes의 k가 vel_mps와 다름: SignalError(detail="antenna axes length mismatch")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_pulse_geometry.py::test_antenna_frame_orthonormal_right_handed
      - tests/unit/test_pulse_geometry.py::test_antenna_frame_right_left_mirror
      - tests/unit/test_pulse_geometry.py::test_antenna_frame_rejects_vertical_velocity
      - tests/unit/test_attitude_pointing.py::test_antenna_frame_uses_axes_when_given
      - tests/unit/test_attitude_pointing.py::test_antenna_frame_without_axes_bitwise_a9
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
      - (P2-2) atmosphere: AtmosphereModel | None(기본 None); channel: str | None — 있으면 UF-04-25의 delta_tau_s를 τ0에 더함
    Output:
      - tau0_s: ndarray float64, s, [k, n_c], > 0
      - tau_rate: ndarray float64, 무차원, [k, n_c], |τ̇| < 1e-5
- Algorithm Summary:
    stop_and_go는 τ0 = 2‖p_k − x‖/c, τ̇ = 0입니다. exact는 p(t) = p_k + v_k(t − t_k)로 두고 cτ = r_tx + ‖d_tx + v_kτ‖(d_tx = p_k − x)의 닫힌 해 τ = 2(c·r_tx + d_tx·v_k)/(c² − ‖v_k‖²)를 씁니다(구현 반영 2026-12-01, M4: 고정점 반복 대체, 차이 ≤ 2e-20 s).
    τ̇ = dτ/du = (ṙ_tx + ṙ_rx)/(c − ṙ_rx)이고 ṙ = v_k·(p − x)/‖p − x‖입니다. u는 송신 시각 오프셋이며, 이 식은 고정점 식을 정확히 미분한 값입니다(구현 반영 2026-12-01). (ṙ_tx + ṙ_rx)/c와는 상대 1e-6 수준 차이입니다. P2-2 개정(2026-12-21): 선택 인자 atmosphere가 있으면 진공 τ0와 R_tx로 UF-04-25(같은 delay_model의 다리 기하)를 불러 τ0 + delta_tau_s를 돌려줍니다. τ̇는 진공 값 그대로입니다(P2-2 제약 "초과 지연"). IF-05 BP가 보상할 때만 넘기고, None이면 지금 식과 비트 동일합니다.
- Edge Cases:
    - ‖v_k‖ ≥ c(닫힌 해의 분모가 0 이하): SignalError(detail="platform speed must be below c"), 결과 미반환
    - 미지원 delay_model 문자열: RadarSimError(code="invalid_delay_model")
    - v = 0: exact와 stop_and_go 결과가 비트 단위로 같고 τ̇ = 0
    - (P2-2) atmosphere = None: 출력이 지금과 비트 동일
    - (P2-2) atmosphere에 refractivity가 없음: τ0가 진공 값과 비트 동일
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_two_way_delay.py::test_exact_delay_matches_closed_form_for_constant_velocity
      - tests/unit/test_two_way_delay.py::test_stop_and_go_equals_exact_when_stationary
      - tests/unit/test_two_way_delay.py::test_tau_rate_sign_and_magnitude
      - tests/unit/test_two_way_delay.py::test_exact_delay_satisfies_receive_condition_and_rejects_superluminal
      - tests/unit/test_two_way_delay.py::test_atmosphere_adds_excess_delay_and_keeps_rate
      - tests/unit/test_two_way_delay.py::test_atmosphere_none_bitwise_identical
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
      - (2026-12-07 선택) phase0_rad: ndarray float64 [n_c]; pol_phase_rad: ndarray float64 [n_c, 2] | None
    Output:
      - sigma_eff_m2: ndarray float64, m², [k, n_c], ≥ 0
      - (2026-12-07) phase_rad: ndarray float64, rad, [k, n_c] | None — 청크에 ChannelPattern이 있을 때만 만들고(그 밖의 산란체 열은 phase0), 없으면 None
- Algorithm Summary:
    pattern_id = −1은 σ를 [k, n_c]로 브로드캐스트합니다. 나머지는 pattern_id별로 묶어 AspectPattern.evaluate를 한 번씩 호출하고 결과를 제자리에 씁니다.
    P1-2 개정(2026-12-07): ChannelPattern인 pattern_id 묶음은 evaluate_complex(los, σ, phase0, pol_phase)를 불러 sigma_eff와 쌍별 phase를 받습니다. 같은 청크의 나머지 열은 phase0입니다. 청크에 ChannelPattern이 없으면 phase_rad = None을 내고 배열을 만들지 않으므로, 편파 키가 없는 실행은 계산·할당과 값이 P1-3과 같습니다.
    P1-1 개정(2026-12-10): illumination이 있으면 sigma_eff에 f(n, k)를 곱합니다. 앞 n_base행은 가시성 비트(n, block_of_pulse[k]), 뒤 행은 block_of_pulse[k] ∈ [row_blocks[n,0], row_blocks[n,1])이면 1입니다. phase는 바꾸지 않습니다. P1-5 개정(2026-12-17): Scatterers.canopy가 있으면 n < n_base 행의 sigma_eff에 UF-04-17 계수를 곱합니다(등가 산란체 행에는 곱하지 않음, Q-54). VolumePattern 행은 sigma_eff = σ·m², phase = phase0 + π·[m < 0]입니다. canopy·체적 행이 없으면 경로 불변입니다.
- Edge Cases:
    - 패턴이 음수·NaN 반환: SignalError(detail="aspect pattern returned invalid sigma", pattern_id)
    - 범위 밖 pattern_id: SignalError(detail="unknown pattern_id")
    - 모든 산란체가 등방: 패턴 호출 0회
    - (P1-2) ChannelPattern이 있는데 pol_phase_rad = None: SignalError(detail="channel pattern requires pol_phase_rad")
    - (P1-2) evaluate_complex가 비유한 phase 반환: SignalError(detail="aspect pattern returned invalid phase", pattern_id)
    - (P1-1) illumination = None: 지금과 비트 동일
    - (P1-1) 모든 비트가 1: illumination 없는 결과와 비트 동일(σ·1.0)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_scatterer_contract.py::test_aspect_sigma_isotropic_broadcast
      - tests/unit/test_scatterer_contract.py::test_aspect_sigma_halfspace_per_pulse
      - tests/unit/test_scatterer_contract.py::test_aspect_sigma_rejects_negative_pattern_output
      - tests/unit/test_polarimetric_amplitudes.py::test_aspect_sigma_channel_pattern_returns_pair_phase
      - tests/unit/test_scatterer_contract.py::test_aspect_sigma_without_channel_pattern_unchanged
      - tests/unit/test_shadow_visibility.py::test_illumination_factor_zeroes_hidden_pairs
      - tests/unit/test_shadow_visibility.py::test_all_visible_is_bit_identical
      - tests/unit/test_scatterer_contract.py::test_canopy_attenuation_applied_to_single_bounce_rows_only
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
    P1-2(2026-12-07): 변경 없음. 편파 실행의 채널별 noise 스트림은 IF-09(UF-09-01)가 넘깁니다.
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
    P1-1 개정(2026-12-10): illumination이 있는데 고른 방식의 capabilities에 "illumination"이 없으면 합성 전에 SignalError(code="synthesizer_contract")를 냅니다. 작업자 메모리 추정의 산란체 수는 n_base + (한 작업 펄스 구간에서 켜지는 등가 산란체 행의 최댓값)입니다.
- Edge Cases:
    - 방식이 불변식 위반(비유한 표본, 보고서 누락): SignalError(code="synthesizer_contract", detail=방식 이름·버전)
    - 모든 산란체가 창 밖: on_all_outside="error"면 SignalError, "continue"면 SCATTERERS_OUTSIDE_WINDOW 경고 후 0 raw
    - 산란체 0개 + 잡음 off: raw = 0, EMPTY_SCENE 경고(IF-03에서 이미 기록되어 있으면 중복 기록 안 함)
    - (P1-1) capabilities 없는 방식 + 메시 없음: 지금처럼 동작
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_raw_echo_radar_equation.py::test_synthesize_echo_rejects_contract_violation
      - tests/unit/test_raw_echo_radar_equation.py::test_synthesize_echo_all_outside_policy
      - tests/unit/test_shadow_visibility.py::test_synthesizer_without_illumination_is_rejected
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
    P1-2 개정(2026-12-07): PulseContributions.phase0_rad를 UF-04-07의 쌍별 phase로 채웁니다(필드 이름·형태 불변). ChannelPattern이 없으면 지금처럼 산란체 phase0를 모으므로 비트 동일합니다. amp > 0 선택은 그대로라 σ_eff = 0인 쌍(HV의 sigma0_db 면, 삼면각 HV, 등진 면)은 빠집니다. P1-1 개정(2026-12-10): 등가 산란체 행은 그 작업의 펄스 구간과 블록 구간이 겹치는 행만 평가합니다(앞 n_base행은 항상). 펄스 단위 실행처럼 행이 많을 때의 비용을 줄이는 것이고 결과는 전체를 평가한 것과 같습니다. n_outside_window·n_gated_pairs도 평가한 쌍만 셉니다. P2-1 개정(2026-12-18, 감사 2026-12-19에 UF-04-07에서 옮김): UF-04-03을 부를 때 PlatformState.antenna_axes가 있으면 그 펄스 블록의 축 [k,3,3]을 넘깁니다. direct·impulse_fft가 같은 기여 쌍 스트림을 쓰므로 두 방식 모두 같은 지향입니다. 계약과 순서는 그대로입니다. P2-2 개정(2026-12-21): DerivedQuantities.atmosphere가 있으면 청크마다 진공 τ0·R_tx로 UF-04-25(exact, 실행 채널)를 불러 tau0_s += delta_tau_s, amp_sqrt_w ×= amp_factor를 적용합니다. 게이트(UF-04-13)는 안테나 이득만으로 판정하고, 수신창 판정은 대기 지연을 더한 τ0로 합니다. 모든 행(IF-03, IF-10 등가, P1-5 체적·수관 행)에 같은 식을 씁니다. 작업자당 바이트 추정에 대기 임시 배열(쌍당 float64 약 6개)을 더합니다.
- Edge Cases:
    - 산란체 0개: 빈 PulseContributions만 산출, 오류 아님
    - 기여 쌍이 블록당 메모리 상한 초과: chunk를 절반으로 줄여 재시도, 최소 1024에서도 초과면 SignalError(detail="contribution block too large")
    - 수신창과 일부만 겹치는 쌍: 유지(방식이 창 안 표본만 씀), 완전히 밖이면 n_outside_window에 계수
    - (P1-2) 채널 실행의 기여 쌍: (펄스, 산란체) 순서 규칙이 다른 채널과 같고, amp > 0 집합만 다를 수 있음
    - (P1-2) phase_rad = None(ChannelPattern 없음): 지금처럼 산란체 phase0를 모음
    - (P1-2) 편파 실행의 작업자 메모리: ChannelPattern 임시 배열(쌍당 complex128 [2,2] 회전 행렬과 국부 성분)을 작업자당 바이트 추정(contributions.py WORKER_BYTES_PER_SCATTERER)에 더하고, 구현 후 실측으로 갱신
    - (P1-1) 등가 산란체 없음: 순서·값이 지금과 비트 동일
    - (P1-1) 겹치는 행이 없음: 앞 n_base행만
    - (P2-1) antenna_axes가 None: 기여 쌍의 순서·값이 지금과 비트 동일
    - (P2-2) atmosphere = None: 순서·값이 지금과 비트 동일
    - (P2-2) 대기 지연으로 수신창 밖에 놓이는 쌍: n_outside_window에 계수(수신창은 IF-01이 늘림)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_raw_echo_radar_equation.py::test_contributions_deterministic_order
      - tests/unit/test_raw_echo_radar_equation.py::test_contributions_window_and_gate_counts
      - tests/unit/test_raw_echo_radar_equation.py::test_contributions_identical_for_any_chunking
      - tests/unit/test_raw_echo_radar_equation.py::test_scatterer_chunk_default_follows_worker_count
      - tests/unit/test_raw_echo_radar_equation.py::test_map_blocks_independent_of_worker_count_and_workers_resolved_within_budget
      - tests/unit/test_raw_echo_radar_equation.py::test_contributions_carry_pair_phase_from_channel_pattern
      - tests/unit/test_shadow_visibility.py::test_inactive_equivalent_rows_are_skipped
      - tests/unit/test_raw_echo_radar_equation.py::test_contributions_pass_pulse_axes_to_antenna_frame
      - tests/unit/test_raw_echo_radar_equation.py::test_contributions_apply_atmosphere_delay_and_amplitude
      - tests/unit/test_raw_echo_radar_equation.py::test_contributions_bitwise_identical_without_atmosphere
    Chain Verification:
      - tests/integration/test_aspect_coupling_integration.py::test_per_pulse_aspect_through_contributions
      - tests/e2e/test_rotation_invariance_e2e.py::test_scene_and_heading_rotation_invariance
      - tests/integration/test_polarimetric_coherence_integration.py::test_spm_hh_vv_coherence_and_copol_phase
      - tests/integration/test_attitude_pointing_integration.py::test_att0_pulse_peak_profile_matches_prediction
      - tests/integration/test_atmosphere_imaging_integration.py::test_atm0_phase_history_and_reference_excess_path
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
    펄스 내 시간 축척 1/(1+τ̇)의 1차 포락선 항 −2jπκτ̇·w·M_2(f)는 (πκtp²/2)·max|τ̇| > 1e-4 rad일 때만 차수와 무관하게 더합니다. 가중 배치는 미리 표로 만든 Kaiser-sinc 커널(`kernels.py`, 정확 커널과의 오차 ≤ 1e-7)로 8192쌍씩 나눠(캐시 블로킹) 하고, 커널의 연속 푸리에 변환으로 나눠(deconvolution) 커널 형상을 제거합니다. 펄스 작업은 UF-04-14 map_blocks로 병렬 실행하고, backend=gpu면 같은 식 전체를 CuPy float64로 장치에서 계산하고, 배치는 펄스·가중 집합별 2의 거듭제곱 척도의 int64 두 워드 고정소수점 원자적 덧셈이라 실행 간 비트 동일합니다(CPU 대비 상대오차 ~1e-10)(구현 반영 2026-12-01). P1-2 개정(2026-12-07): backend=gpu의 장치 진폭 계산(_aspect_sigma)에 ChannelPattern을 장치 식으로 넣습니다. 식은 UF-03-13 ~ UF-03-17(프레넬, SPM/Oh, 기준 회전, 채널 원소, VH는 HV와 같은 (0,1) 식)과 같고, pol_phase_rad를 장치로 올려 쌍별 위상 phase0 + arg m을 가중 A·exp(−j2πf_cτ0 + jφ)에 씁니다. CPU 경로(builtin·finufft)는 PulseContributions의 쌍별 phase를 이미 쓰므로 바뀌지 않습니다. 장치 식이 아직 없는 상태에서 ChannelPattern 실행이 GPU로 오면 BackendError(detail="channel pattern not available on device")로 실패하고 gpu_fallback 정책을 따릅니다(호스트 evaluate로 위상 없이 대체하지 않음). P1-1 개정(2026-12-10): GPU 경로는 가시성 비트와 block_of_pulse를 장치에 올려 같은 계수를 곱하고, 등가 산란체 행은 펄스 묶음(32개)마다 켜지는 행만 올립니다. P1-5 개정(2026-12-17): GPU 장치 식에 감쇠(UF-04-17), VolumePattern(UF-03-26), bragg ChannelPattern을 CPU와 같은 식으로 더합니다(REQ-049 등가). 없으면 장치 경로 불변입니다. P2-1 개정(2026-12-18): 호스트 경로는 UF-04-14가 넘긴 축을 쓰고, backend=gpu면 펄스별 축 [K,3,3]을 장치로 올려 같은 방향 코사인 u = d̂·a, v = d̂·e를 구합니다(CPU 기준과 REQ-056 등가). antenna_axes가 없으면 장치 경로가 바뀌지 않습니다. P2-2 개정(2026-12-21, GPU 경로): 장치 [P, C] 배열 식에서 UF-04-22 ~ UF-04-25를 cupy 배열로 평가해 CPU와 같은 지연·진폭 계수를 넣습니다. 곡률 장면의 산란체·펄스 높이와 상향 벡터는 호스트에서 한 번 구해 올리고, 기체 누적표(10 001 float64)도 올립니다. CPU 경로는 UF-04-14의 PulseContributions를 그대로 씁니다(P22-D11).
- Edge Cases:
    - taps·oversample이 범위 밖: ConfigError(key="synthesis.params.<k>", violated_rule="out_of_range")
    - 도플러 묶음 수 > 64(극단 기하): SignalError(detail="too many doppler bins; use direct"), 조용히 정확도를 낮추지 않음
    - 임펄스가 과표본 격자 끝에서 커널 일부가 잘림: 창 밖 부분만 버림(direct와 같은 끝 규칙)
    - (P1-2) GPU 편파 실행: 채널마다 CPU 대비 REQ-023 허용치 안, 5회 실행 raw 비트 동일
    - (P1-2) HV·VH GPU 실행: 잡음 off raw 비트 동일
    - (P1-1) illumination = None: raw 비트 동일
    - (P1-1) CPU와 GPU의 raw: REQ-023 허용치 안
    - (P2-1) 자세 지향 장면의 GPU 실행: ‖SLC_gpu − SLC_cpu‖/‖SLC_cpu‖ ≤ 1e-4, GPU 두 실행 비트 동일
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_single_scatterer_error_vs_bandlimited_direct_below_minus60db
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_builtin_and_finufft_engines_agree
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_doppler_binning_bounds_phase_error
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_params_out_of_range_rejected
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_path_matches_cpu_with_gate_aspect_and_doppler_bins
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_raw_bit_identical_over_five_runs
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_channel_pattern_matches_cpu_per_channel
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_hv_vh_raw_bit_identical
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_illumination_matches_cpu
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_volume_and_bragg_rows_match_cpu
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_uses_pulse_antenna_axes
      - tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_atmosphere_delay_and_attenuation_match_cpu (GPU 없으면 skip, 통과로 세지 않음)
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


### P1-5 추가 (2026-12-17)

- UF-ID: UF-04-17
- Parent IF: IF-04
- Goal: 수관 층을 지나는 왕복 시선 경로의 감쇠 계수를 펄스별로 계산한다
- I/O Contract:
    Input:
      - depth_m: float64 [n] ≥ 0(d⊥)
      - layer_normal: float64 [n,3] 단위
      - kappa_np_per_m: float64 [n] ≥ 0
      - los: float64 [n,3] 단위(산란체 → 레이더, 그 펄스)
    Output:
      - factor: float64 [n] ∈ [0, 1]
- Algorithm Summary:
    c = n̂·û, factor = exp(−2κ·d⊥ / c)(c > 0), c ≤ 0이면 0, d⊥ = 0이면 정확히 1(지수 계산을 건너뜀). GPU 경로는 같은 식을 장치에서 평가합니다(UF-04-15).
    3-Gate(2026-12-18): 오류 형식은 SignalError입니다(형 불일치, 음수·비유한 입력).
- Edge Cases:
    - n = 0: 빈 배열
    - 음수 depth·kappa·비유한: ValueError(IF-03이 만들지 않으므로 내부 불변식 위반)
    - c가 아주 작음(1e-12): factor가 0으로 내려감(언더플로, 오류 아님)
    - shape 불일치: ValueError
    - d⊥ = 0 행은 바이트 단위로 1.0(감쇠가 없는 행의 sigma_eff가 바뀌지 않음, 회귀)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_volume_scattering.py::test_canopy_attenuation_matches_two_way_path
      - tests/unit/test_volume_scattering.py::test_canopy_attenuation_zero_depth_is_exactly_one
      - tests/unit/test_volume_scattering.py::test_canopy_attenuation_back_facing_is_zero
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


### P2-2 추가 (2026-12-21)

모듈 `radarsim/atmosphere.py`(선 목록·계수 상수는 `radarsim/itu_tables.py`). 함수는 xp(numpy | cupy) 공용이고 IF-01·IF-04·IF-05·IF-06·IF-07이 같은 구현을 부릅니다(P22-D1, P22-D11).

- UF-ID: UF-04-18
- Parent IF: IF-04
- Goal: ITU-R 기준 대기(P.835-7 Annex 1)에서 높이별 기온·기압·수증기 밀도·수증기압을 계산한다
- I/O Contract:
    Input:
      - h_m: ndarray float64, m, [n], 기하 높이 ∈ [0, 100 000](h < 0은 호출 쪽이 0으로 둠)
      - rho0_gm3: float64, g/m³, [0, 30], 지표 수증기 밀도
      - xp: numpy | cupy
    Output:
      - T_K: ndarray float64, K, [n], ∈ [180, 300]
      - P_hPa: ndarray float64, hPa, [n], > 0(전체 기압)
      - rho_gm3: ndarray float64, g/m³, [n], ≥ 0
      - e_hPa: ndarray float64, hPa, [n], ≥ 0, = ρT/216.7
- Algorithm Summary:
    0 ≤ h ≤ 86 km는 지오퍼텐셜 높이 h′ = 6356.766·h/(6356.766 + h)(km, 식 (1a))로 구간별 식 (2a ~ g)·(3a ~ g)를 쓰고, 86 ~ 100 km는 기하 높이 식 (4)·(5)를 씁니다.
    수증기는 ρ = rho0·exp(−h/2 km)이고, e/P < 2·10⁻⁶이면 ρ = 2·10⁻⁶·P·216.7/T로 둡니다(식 (6) ~ (8)). rho0 = 0이면 ρ = e = 0으로 둡니다(혼합비 하한을 적용하지 않음, 건조 대기 설정). 구현 반영(2026-12-21): 구간 식은 원문에 인쇄된 기저 기압(226.3226, 54.74980, 8.680422, 1.109106, 0.6694167, 0.03956649 hPa)을 그대로 씁니다. IF-08(UF-08-50)은 기저 기압을 1013.25 hPa에서 적분해 따로 구하므로 두 구현의 기압 차는 상대 6·10⁻⁵ 이하입니다.
- Edge Cases:
    - h = 0: T 288.15 K, P 1013.25 hPa(원문 값과 비트 단위로 같음)
    - h > 100 000 m 또는 비유한: SignalError(detail="height outside ITU-R reference atmosphere")(IF-01이 막으므로 내부 불변식 위반)
    - n = 0: 빈 배열 넷
    - rho0 = 0: rho·e가 정확히 0
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_atmosphere_attenuation.py::test_reference_profile_matches_p835_segment_values
      - tests/unit/test_atmosphere_attenuation.py::test_reference_profile_water_vapour_floor_and_dry_setting
      - tests/unit/test_atmosphere_attenuation.py::test_reference_profile_rejects_heights_above_100km
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-19
- Parent IF: IF-04
- Goal: ITU-R P.676-13 Annex 1 선 목록 식으로 산소와 수증기의 비감쇠를 계산한다
- I/O Contract:
    Input:
      - f_hz: float64, Hz, [1e9, 1e12]
      - p_dry_hPa, e_hPa, T_K: ndarray float64, [n], p_dry ≥ 0, e ≥ 0, T > 0
      - xp: numpy | cupy
    Output:
      - gamma_o_db_per_km, gamma_w_db_per_km: ndarray float64, dB/km, [n], ≥ 0
- Algorithm Summary:
    γ = 0.1820·f·N″(f)(f GHz). N″_O = Σ S_i F_i + N″_D, N″_W = Σ S_i F_i이고, 선 세기·폭·간섭 계수·선 모양·건조 연속 흡수는 원문 식 (3) ~ (9)입니다. θ = 300/T, p는 건조 기압입니다.
    선 목록(산소 44, 수증기 35)은 원문 PDF에서 생성한 상수 모듈 `radarsim/itu_tables.py`에서 읽습니다(원문 sha256·쪽·표 번호 기록, P22-D8). 건조 연속 흡수는 0으로 나누지 않도록 6.14·10⁻⁵·d/(d² + f²) 꼴로 씁니다.
- Edge Cases:
    - f ∉ [1, 1000] GHz: SignalError(detail에 f)
    - e = 0: γ_w가 정확히 0
    - p_dry = e = 0(대기 상단): γ_o = γ_w = 0, 0으로 나눔 없음
    - 음수·비유한 입력 또는 길이가 다른 배열: SignalError
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_atmosphere_attenuation.py::test_gas_attenuation_matches_validation_examples (source_check.json의 P.676 29개 주파수 대비 상대 10⁻⁶)
      - tests/unit/test_atmosphere_attenuation.py::test_gas_attenuation_matches_reference_within_1_percent (REQ-058 수락 1: 높이 0, 2, 5, 10 km × f_c 1.25, 5.4, 9.65 GHz, UF-04-18 + 19 대 UF-08-50)
      - tests/unit/test_atmosphere_attenuation.py::test_gas_attenuation_dry_and_zero_pressure_limits
      - tests/unit/test_atmosphere_attenuation.py::test_line_tables_identical_to_reference_transcription (두 옮김의 완전 일치, P22-D8)
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-20
- Parent IF: IF-04
- Goal: ITU-R P.838-3 식으로 강우 비감쇠 계수를 구하고 경로 앙각과 편파 기울기로 결합한다
- I/O Contract:
    Input:
      - f_hz: float64, Hz, [1e9, 1e12]
      - (결합) elevation_rad: ndarray float64, rad, [n], ∈ [−π/2, π/2]; tau_rad: float64 ∈ {0, π/2}
    Output:
      - k_h, alpha_h, k_v, alpha_v: float64, > 0
      - (결합) k, alpha: ndarray float64, [n], > 0. γ_R = k·R_r^α dB/km
- Algorithm Summary:
    log10 k = Σ_j a_j exp(−((log10 f − b_j)/c_j)²) + m_k log10 f + c_k(식 (2)), α = Σ_j a_j exp(−((log10 f − b_j)/c_j)²) + m_α log10 f + c_α(식 (3)), 상수는 Tables 1 ~ 4(`radarsim/itu_tables.py`).
    결합 k = [k_H + k_V + (k_H − k_V) cos²θ cos 2τ]/2, α = [k_Hα_H + k_Vα_V + (k_Hα_H − k_Vα_V) cos²θ cos 2τ]/(2k)(식 (4)·(5)).
- Edge Cases:
    - f ∉ [1, 1000] GHz: SignalError
    - θ = 90°(연직 경로): H와 V의 k·α가 같음((k_H + k_V)/2 등)
    - 10 GHz: Table 5 값(k_H 0.01217, α_H 1.2571, k_V 0.01129, α_V 1.2156)과 표기 자릿수 안에서 같음
    - tau_rad가 0·π/2 밖: SignalError(편파 기울기는 H·V만, P2-A20)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_atmosphere_attenuation.py::test_rain_coefficients_match_table5_and_validation_examples (Table 5와 source_check.json의 P.838 16행 상대 10⁻⁶)
      - tests/unit/test_atmosphere_attenuation.py::test_rain_specific_attenuation_matches_reference (REQ-058 수락 2: 9.65 GHz, 1·10·50 mm/h, 앙각 0°·45°·90°, H·V, UF-08-50 대비 10⁻⁶ dB/km)
      - tests/unit/test_atmosphere_attenuation.py::test_combined_coefficients_vertical_path_polarization_independent
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-21
- Parent IF: IF-04
- Goal: 정규화한 대기 블록과 반송파 주파수로 기체 누적표와 강우 계수를 가진 AtmosphereModel을 만든다
- I/O Contract:
    Input:
      - atmosphere: Mapping, 정규화본 scene.atmosphere(refractivity {surface_n, scale_height_m}?, gases {rho0_gm3}?, rain {rate_mm_h, height_m}?)
      - f_c_hz: float64, Hz; frame: EnuFrame; earth_curvature: bool
    Output:
      - model: AtmosphereModel(공통 데이터형, h_m float64 [10 001] = 0, 10, …, 100 000 m, cum_db float64 [10 001] 단조 증가)
- Algorithm Summary:
    gases가 있으면 노드 h_i와 중점 h_i + 5 m에서 UF-04-18 → p_dry = P − e → UF-04-19로 γ(dB/m)를 구하고, Γ_{i+1} = Γ_i + Δh/6·(γ_i + 4γ_mid + γ_{i+1})로 누적합니다(Simpson, P22-D3). gamma_surface_db_per_m = γ(0)입니다.
    rain이 있으면 UF-04-20으로 f_c의 k_H, α_H, k_V, α_V를 둡니다. refractivity는 값만 옮깁니다. 없는 하위 블록의 항은 None입니다.
- Edge Cases:
    - gases 없음: gases = None(누적표를 만들지 않음)
    - rho0_gm3 = 0: 산소만의 누적표
    - 하위 블록이 하나도 없음: 여기 오지 않음(UF-01-14가 막음). 와도 세 항이 모두 None인 모델을 돌려줌
    - 같은 입력 두 번: 비트 단위로 같은 모델(결정적)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_atmosphere_attenuation.py::test_gas_table_matches_direct_quadrature (5 km·15 km·100 km 누적이 적응 적분 대비 10⁻⁶ dB)
      - tests/unit/test_atmosphere_attenuation.py::test_model_terms_follow_sub_blocks
      - tests/unit/test_atmosphere_attenuation.py::test_model_build_is_deterministic
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-22
- Parent IF: IF-04
- Goal: ENU 점의 대기 모델 높이와 상향 단위벡터를 높이 정의에 맞춰 계산한다
- I/O Contract:
    Input:
      - points_m: ndarray float64, m, [n, 3] E
      - model: AtmosphereModel(frame, earth_curvature)
    Output:
      - h_m: ndarray float64, m, [n](h < 0도 그대로)
      - up: ndarray float64, [n, 3], 단위벡터(E)
- Algorithm Summary:
    earth_curvature가 false면 h = h0 + z, up = (0, 0, 1)입니다. true면 UF-06-04(convert_enu_geodetic)로 측지 높이를 구하고 up은 그 점의 타원체 법선을 E로 돌린 벡터입니다.
    호스트 numpy로 계산합니다. GPU 경로는 결과를 한 번 장치로 올립니다(P22-D11).
- Edge Cases:
    - n = 0: 빈 배열
    - 비유한 좌표: SignalError(detail="non-finite point")
    - shape가 [n, 3]이 아님: SignalError
    - earth_curvature false: up이 정확히 (0, 0, 1)이고 h가 h0 + z와 비트 동일
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_atmosphere_path.py::test_point_heights_flat_and_geodetic (곡률은 UF-08-47 대비 1e-6 m, 법선 1e-12 rad)
      - tests/unit/test_atmosphere_path.py::test_point_heights_rejects_bad_shapes_and_values
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-23
- Parent IF: IF-04
- Goal: 지수 굴절률의 직선 다리 적분을 닫힌 식으로 계산해 한 다리의 초과 광경로를 구한다
- I/O Contract:
    Input:
      - h_a_m, h_x_m: ndarray float64, m, 안테나·산란체 쪽 높이(서로 broadcast, 결과 shape [k, n_c])
      - R_m: ndarray float64, m, [k, n_c], > 0, 다리 길이
      - refractivity: {surface_n: float64 ∈ [0, 500], scale_height_m: float64 ∈ [1000, 20000]}
      - xp: numpy | cupy
    Output:
      - dL_m: ndarray float64, m, [k, n_c], ≥ 0
- Algorithm Summary:
    ΔL = 10⁻⁶·R·ΔF/(h_a − h_x), ΔF = N_s·(min(h_a, 0) − min(h_x, 0)) + N_s H·(e^{−max(h_x,0)/H} − e^{−max(h_a,0)/H})이고, 둘째 항은 e^{−h_lo/H}·(−expm1(−Δh/H)) 꼴로 상쇄를 피합니다(P22-D3).
    |h_a − h_x| < 1 mm인 쌍은 10⁻⁶·N(max(h̄, 0))·R입니다(N(h) = N_s e^{−h/H}). 평탄 세계에서는 같은 높이 정의의 직선 적분과 정확히 같습니다. Q-67 개정(2026-12-21): earth_radius(곡률 장면, frame 위도의 가우스 평균 반경)를 받으면 처짐의 1차 보정 10⁻⁶ N_s R (q/H) e^{−h_x/H} ∫ s(1 − s) e^{−(Δh/H) s} ds(h_선형 ≥ 0인 구간, q = (R² − Δh²)/(2R_e))를 더합니다. 적분은 닫힌 식이고 |Δh/H| < 0.5이면 급수(14항)입니다. 보정 뒤 타원체 위 직선 적분과의 차는 시험 표본에서 상대 3·10⁻⁵ 이하입니다.
- Edge Cases:
    - surface_n = 0: ΔL = 0
    - h_a = h_x(수평 다리): 극한식, 1 mm 문턱 양쪽에서 상대 연속 ≤ 1e-9
    - 두 끝이 모두 h < 0: ΔL = 10⁻⁶·N_s·R
    - 비유한 입력 또는 broadcast 불가: SignalError
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_atmosphere_path.py::test_excess_path_matches_numerical_integration_flat (REQ-057 수락 1: 쌍 10⁴, (N_s, H) 두 조합, UF-08-51 flat 대비 max(0.1 mm, 10⁻⁵ΔL))
      - tests/unit/test_atmosphere_path.py::test_excess_path_curvature_within_tolerance (REQ-057 수락 2: 측지 높이 끝점, UF-08-51 geodetic 대비 max(1 mm, 5·10⁻³ΔL))
      - tests/unit/test_atmosphere_path.py::test_excess_path_equal_heights_and_negative_heights
      - tests/unit/test_atmosphere_path.py::test_excess_path_zero_refractivity
      - tests/unit/test_atmosphere_path.py::test_sag_correction_series_closed_form_and_flat_limit
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-24
- Parent IF: IF-04
- Goal: 기체 누적표와 강우 닫힌 식으로 한 다리의 감쇠를 편파별로 계산한다
- I/O Contract:
    Input:
      - h_a_m, h_x_m, R_m: UF-04-23과 같음
      - sin_elev: ndarray float64, [k, n_c], ∈ [−1, 1], 다리의 경로 앙각(산란체 국부 수평면 기준)
      - model: AtmosphereModel; pol: str ∈ {H, V} | None(강우가 없을 때만 None)
      - xp: numpy | cupy
    Output:
      - A_db: ndarray float64, dB, [k, n_c], ≥ 0
- Algorithm Summary:
    기체: Γ(h)는 누적표 선형 보간(h < 0은 γ(0)·h로 연장)이고 A = R·(Γ(h_a) − Γ(h_x))/(h_a − h_x), |Δh| < 1 mm면 그 높이 구간의 표 기울기 × R입니다.
    강우: (k, α) = UF-04-20 결합(θ = asin sin_elev, τ = 0(H)·π/2(V)), γ_R = k·R_r^α/1000 dB/m, A = γ_R·R·(min(h_a, h_R) − min(h_x, h_R))/(h_a − h_x), |Δh| < 1 mm면 h̄ < h_R일 때 γ_R·R. 두 항을 더합니다. 곡률 장면에서도 h_a, h_x 사이 선형 높이이고 처짐은 넣지 않습니다(Q-68). 그 차(지면 강우 ≤ 0.094 dB, 강우 높이 근처 낮은 앙각 약 4.7 dB)는 `evidence_pack/p2_atmosphere/attenuation/attenuation_sag_check.py`가 잽니다. 곡률 장면 감쇠 오차의 첫 확인 대상입니다.
- Edge Cases:
    - gases·rain 모두 None: A = 0
    - rain이 있는데 pol = None: SignalError(detail="rain attenuation needs a polarization")
    - 두 끝이 모두 h_R 위: 강우 항 0. 한 끝만 아래: 아래 부분의 길이 비율만큼
    - 높이 > 100 km(표 범위 밖): SignalError
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_atmosphere_attenuation.py::test_leg_attenuation_matches_numerical_integration (REQ-058 수락 3: 쌍 10⁴, ATM1 대기, 두 높이 정의, UF-08-51 대비 0.001 dB)
      - tests/unit/test_atmosphere_attenuation.py::test_rain_fraction_above_below_and_equal_heights
      - tests/unit/test_atmosphere_attenuation.py::test_leg_attenuation_negative_heights_and_no_terms
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-25
- Parent IF: IF-04
- Goal: 펄스-산란체 쌍의 송신·수신 다리 기하를 세워 대기 지연과 진폭 계수를 조립한다
- I/O Contract:
    Input:
      - pos_m, vel_mps: ndarray float64, [k, 3] E; scat_pos_m: ndarray float64, [n_c, 3] E(IF-05·IF-06은 화소·결합점)
      - tau_vac_s: ndarray float64, s, [k, n_c](UF-04-05의 진공 지연); R_tx_m: ndarray float64, m, [k, n_c] | None(송신 다리 길이. UF-04-14는 UF-04-04의 R_m을 넘기고, UF-04-05·UF-06-02처럼 없으면 |p_k − x|로 구함 — 연결 검사 2026-12-21)
      - model: AtmosphereModel; channel: str ∈ {HH, HV, VH, VV} | None; delay_model: str ∈ {exact, stop_and_go}
      - (선택) h_x_m [n_c], up_x [n_c, 3], h_k_m [k], up_k [k, 3]: 미리 구한 높이(GPU·타일 재사용, 없으면 UF-04-22로 구함)
      - xp: numpy | cupy
    Output:
      - legs: LegAtmosphere(delta_tau_s, amp_factor float64 [k, n_c]; 선택 진단 excess_path_m, attenuation_db [2, k, n_c])
- Algorithm Summary:
    송신 다리는 p_k ↔ x(길이 R_tx, 안테나 높이 h_k)입니다. exact면 수신 다리는 R_rx = cτ_vac − R_tx, 안테나 높이 h_k + (v_k·up_k)τ_vac, 앙각 분자 (p_k − x)·up_x + τ_vac(v_k·up_x)이고, stop_and_go면 송신 다리와 같습니다(P22-D2).
    다리마다 sin θ = 분자/R, UF-04-23으로 ΔL, UF-04-24로 A(채널 S_pq의 q는 송신, p는 수신, P22-D6)를 구해 delta_tau = (ΔL_tx + ΔL_rx)/c, amp_factor = 10^{−(A_tx + A_rx)/20}을 냅니다. 없는 항은 0입니다. 구현 반영(2026-12-21): 선택 인자 terms ∈ {both, delay, attenuation}을 더했습니다(BP는 delay, 보정은 attenuation만 계산). 호출 시간은 UF-09-04 atmosphere 단계로 누적합니다.
- Edge Cases:
    - k = 0 또는 n_c = 0: 빈 LegAtmosphere
    - rain이 있는데 channel = None: SignalError(IF-01이 막으므로 내부 불변식)
    - 비유한 결과: SignalError(pulse_index = 첫 비유한 쌍의 펄스)
    - refractivity만 있음: amp_factor가 정확히 1. gases·rain만 있음: delta_tau가 정확히 0
    - HV와 VH: 송신·수신 다리의 편파가 서로 바뀜(값 차는 다리 기하 차 수준)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_atmosphere_path.py::test_pair_atmosphere_shapes_and_identity_terms (guard-rail: shape·빈 입력·없는 항)
      - tests/unit/test_atmosphere_path.py::test_pair_atmosphere_cross_channel_uses_h_and_v_legs (guard-rail)
      - tests/unit/test_atmosphere_path.py::test_pair_atmosphere_stop_and_go_legs_equal (guard-rail)
    Chain Verification:
      - tests/integration/test_atmosphere_imaging_integration.py::test_atm0_phase_history_and_reference_excess_path (REQ-057 수락 3)
      - tests/e2e/test_atmosphere_polarimetric_e2e.py::test_atm1_channel_peak_ratio_matches_leg_attenuation (REQ-058 수락 4)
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
    x_i = origin_x + i·dx, y_j = origin_y + j·dy를 직접 계산합니다. tile_pixels 이하가 되도록 행 블록으로 나눕니다. P2-1 개정(2026-12-18): derived.earth_curvature이면 grid.z_m(타원체 높이 − h0, 스칼라 또는 [Ny, Nx])을 화소마다 UF-03-28의 점 규칙으로 옮겨 z 지도 [Ny, Nx]를 만듭니다. 화소의 수평 좌표는 그대로입니다. geo 장면에서도 같습니다.
- Edge Cases:
    - z 지도 shape ≠ [Ny, Nx]: ImagingError(detail="z map shape mismatch")
    - 2 × 2 최소 격자: 타일 1개
    - 간격이 해상도/2 초과(IF-01 우회 호출): ImagingError(detail="grid undersampled")
    - (P2-1) earth_curvature이고 grid.z_m 스칼라 0: 화소마다 다른 ENU z(원점에서 8 km면 약 −5.0 m)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_bp_grid.py::test_grid_axes_exact
      - tests/unit/test_bp_grid.py::test_tiles_cover_grid_without_overlap
      - tests/unit/test_bp_grid.py::test_curvature_grid_z_map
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
      - (P2-1) u_ref: ndarray float64 [3] | None; psi_c: ndarray float64 rad [n_pix] | None
    Output:
      - w: ndarray float64, [k, n_pix], ∈ [0, 1], 처리 개구 밖 0
- Algorithm Summary:
    d = (x − p_k)/‖·‖, ψ = asin(d·u_along)(squint)입니다. |ψ| ≤ Ψ/2이면 w = window(ψ/Ψ + 1/2), 밖이면 0입니다. uniform은 개구 안에서 1입니다. P2-1 개정(2026-12-18): 선택 입력 u_ref([3])와 psi_c([n_pix])가 있으면 u_along 대신 u_ref로 ψ = asin(d·u_ref)를 재고, w = window((ψ − ψ_c)/Ψ + 1/2), |ψ − ψ_c| ≤ Ψ/2입니다. ψ_c는 호출자가 UF-02-12(points = 화소)로 구합니다. 둘 다 없으면 지금 식 그대로입니다(비트 동일). IF-06 UF-06-02도 같은 입력으로 부릅니다.
- Edge Cases:
    - |d·u_along| > 1(반올림): [−1, 1]로 클립 후 asin
    - Ψ가 θ_az보다 큼: 허용(빔 밖 펄스도 가중), 이론 IRW 계산은 L_eff = min(...)으로 처리
    - n_pix = 0: [k, 0] 반환
    - (P2-1) u_ref만 있고 psi_c가 없음: ValueError(둘은 함께 줌). psi_c 길이가 n_pix와 다름: ValueError
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_azimuth_weights.py::test_weights_zero_outside_aperture
      - tests/unit/test_azimuth_weights.py::test_hamming_weights_profile
      - tests/unit/test_azimuth_weights.py::test_aperture_ref_window_centred_on_beam_centre
      - tests/unit/test_azimuth_weights.py::test_without_aperture_ref_bitwise_unchanged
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
      - (P2-2) atmosphere: AtmosphereModel | None, channel, 화소 높이 float64 [n_pix]·상향 벡터 float64 [n_pix, 3](UF-05-08이 UF-04-22로 구함) — 보상 true일 때만
    Output:
      - acc: ndarray complex128, [n_pix], acc + Σ_k w·interp(rc_k, τ_q)·exp(+j2πf_c·τ0)
- Algorithm Summary:
    펄스 오름차순으로 UF-04-05로 τ0(·τ̇)를 구합니다. 질의 지연 τ_q는 stop_and_go면 τ0이고, exact면 τ0 + f_c·τ̇/κ(LFM 거리-도플러 결합 이동)입니다.
    UF-05-06으로 보간한 값에 exp(+j2πf_c·τ0)·w를 곱해 acc에 더합니다. GPU 경로(`imaging/bp_gpu.py`, 2026-12-01 구현)는 UF-05-05·04-05·05-06·05-07을 하나로 융합한 float64 커널입니다. 스레드 하나가 화소 하나를 맡아 펄스 오름차순으로 자기 누산기에 더하므로(원자적 연산 없음), 실행 간·펄스 블록 크기 간 결과가 비트 동일합니다. P2-1 개정(2026-12-18): PlatformState.aperture_ref가 있으면 화소 타일마다 UF-02-12로 ψ_c를 구해(길이 축은 antenna_axes[:, 0] 또는 v/|v|) UF-05-05에 u_ref와 함께 넘깁니다. backend=gpu의 BP 커널은 화소별 창 중심 배열 psi_c와 u_ref를 인자로 받습니다(부개구의 스칼라 중심 인자를 배열로 일반화). 누적 순서는 그대로입니다. P2-2 개정(2026-12-21): 보상 true면 UF-04-05에 atmosphere를 넘겨 τ = τ_vac + Δτ로 위상 보상 exp(+j2πf_cτ)와 보간 시각을 정합니다(지연 모델은 UF-05-09가 고른 것, stop_and_go면 두 다리가 같음). GPU BP 커널은 화소 높이 지도, 펄스 안테나 높이·상향 벡터, surface_n·scale_height_m를 받아 UF-04-23의 닫힌 식을 장치에서 평가합니다. 감쇠는 보정(UF-06-02)이 되돌리므로 BP에 넣지 않습니다. atmosphere가 None이면 지금과 비트 동일합니다.
- Edge Cases:
    - w = 0인 화소: 계산 생략(결과 동일)
    - acc dtype이 complex128이 아님: ImagingError(detail="accumulator must be complex128")
    - 비유한 누적값: ImagingError(detail="non-finite accumulation", 펄스 인덱스)
    - fast 모드 rc 입력(LFM 결합 없음): exact 모델이어도 결합 이동 0, τ_q = τ0
    - (P2-1) aperture_ref None: CPU·GPU 모두 지금 경로와 비트 동일
    - (P2-2) 보상 false: atmosphere를 넘기지 않음(진공 BP)
    - (P2-2) 굴절률 없이 감쇠만: BP 지연이 진공과 비트 동일
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_backprojection.py::test_single_pulse_bp_matches_direct_formula
      - tests/unit/test_backprojection.py::test_exact_model_range_doppler_shift
      - tests/unit/test_backprojection.py::test_pulse_order_accumulation_deterministic
      - tests/unit/test_backprojection_gpu.py::test_gpu_form_slc_matches_cpu (GPU 커널 = CPU 식, 상대오차 ≤ 1e-9; GPU 없으면 skip, 통과로 세지 않음)
      - tests/unit/test_backprojection_gpu.py::test_gpu_form_slc_bit_identical_across_runs_and_pulse_blocks
      - tests/unit/test_backprojection.py::test_tile_uses_per_pixel_beam_centre
      - tests/unit/test_backprojection_gpu.py::test_gpu_window_centre_array_matches_cpu
      - tests/unit/test_backprojection.py::test_compensated_bp_refocuses_atmospheric_delay
      - tests/unit/test_backprojection_gpu.py::test_gpu_atmosphere_compensation_matches_cpu (GPU 없으면 skip, 통과로 세지 않음)
      - tests/unit/test_backprojection_gpu.py::test_gpu_atmosphere_compensation_with_sag_matches_cpu (GPU 없으면 skip, 통과로 세지 않음)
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
      - (2026-12-05 선택) slc_subaperture: ArrayStore complex64 [L, Ny, Nx], processing.subaperture가 있을 때만
- Algorithm Summary:
    격자와 지연 모델(UF-05-09)을 먼저 정합니다. 펄스 블록마다 raw면 UF-05-01·02로 압축하고 rc면 그대로 씁니다. UF-05-03으로 업샘플한 뒤 타일마다 UF-05-05·07로 누적합니다.
    타일 누산기는 complex128입니다. 모든 펄스를 마친 타일은 complex64로 slc에 씁니다.
    kind=raw이고 output.products에 "rc"가 있으면 truth 압축 결과 rc를 ArrayStore에 함께 기록합니다(구현 반영 2026-12-01). backend.kind=gpu이면 압축·업샘플·BP를 장치에서 수행하고(UF-05-07 GPU 경로) bp_backend="gpu"로 표시합니다. 격자·지연 모델·커버 검사·이득 계산은 두 경로가 공유합니다(2026-12-01). CPU 경로는 펄스 블록마다 타일(서로 겹치지 않는 행 묶음)을 processing.workers 스레드(None이면 min(코어 수, 8))에 나눕니다. 각 타일은 여전히 펄스 블록 오름차순으로 자기 행에 더하므로 결과는 스레드 수와 무관하게 비트 동일합니다(2026-12-03). P1-3 개정(2026-12-05): processing.subaperture가 있으면 같은 펄스 블록·타일 순회 안에서 UF-05-11을 호출해 slc_subaperture를 함께 만듭니다. 전체 개구 누산과 그 순서는 바뀌지 않으므로 slc는 부개구 유무와 관계없이 바이트가 같습니다. P2-1 개정(2026-12-18): aperture_ref가 있으면 화소마다 [ψ_c − Ψ/2, ψ_c + Ψ/2]와 [min(ψ_first, ψ_last), max(…)]의 겹침 비율을 구해, 1보다 작은 화소가 있으면 RunLog.warn("APERTURE_TRUNCATED", detail에 덮이지 않은 화소 비율과 최소 덮임 비율)을 남기고 결상을 계속합니다(P21-D5). P2-2 개정(2026-12-21): SLCImage.atmosphere_compensated를 채웁니다(대기 블록이 없으면 None). 보상 true면 UF-04-22로 화소 높이·상향 벡터를 한 번 구해 타일과 GPU 커널에 넘기고, 격자 커버 판정을 대기 지연을 더한 시각으로 합니다.
- Edge Cases:
    - kind=raw인데 waveform 없음, kind=rc인데 rc_gain 없음: ImagingError
    - 격자가 수신창 커버 밖(실궤적 재검사 우회): ImagingError(detail=벗어난 경사거리 범위)
    - 블록 크기를 바꿔도 결과가 일괄 처리 대비 상대오차 ≤ 1e-6이어야 함: 블록 크기만 다른 두 실행을 시험으로 비교
    - (P1-3) 부개구 L개 누산기 메모리(complex128 L × 타일 화소): 타일 크기 계산에 포함
    - (P2-1) 기본 펄스 범위의 CRAB0: 경고 없음. t0_s를 옮겨 처리 개구 일부가 펄스 밖: 경고 1회, detail의 덮이지 않은 화소 비율 ∈ (0, 1], 최소 덮임 비율 ∈ [0, 1)
    - (P2-2) 보상 true인데 대기 지연을 더한 격자 먼 끝이 수신창 밖: ImagingError(detail에 경사거리 범위)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_backprojection.py::test_form_slc_rejects_inconsistent_echo
      - tests/unit/test_backprojection.py::test_form_slc_block_size_invariance
      - tests/unit/test_backprojection.py::test_form_slc_threads_over_tiles_bit_identical
      - tests/unit/test_backprojection.py::test_form_slc_uses_worker_threads
      - tests/unit/test_backprojection.py::test_form_slc_full_aperture_bytes_unchanged_with_subapertures
      - tests/unit/test_backprojection.py::test_aperture_truncated_warning_detail
      - tests/unit/test_backprojection.py::test_form_slc_records_atmosphere_compensation_flag
    Chain Verification:
      - tests/integration/test_rc_to_bp_integration.py::test_bp_vs_direct_reference_minus40db
      - tests/integration/test_waveform_matched_filter_integration.py::test_matched_filter_psf_per_window
      - tests/e2e/test_point_target_chain_e2e.py::test_point_target_timing_phase_power_and_geolocation
      - tests/integration/test_subaperture_decorrelation_integration.py::test_subaperture_coherence_follows_spectral_overlap
      - tests/integration/test_attitude_pointing_integration.py::test_aperture_truncated_warning_only_when_shifted
      - tests/integration/test_atmosphere_imaging_integration.py::test_atm0_atm0f_compensated_peaks_at_true_positions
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
    화소 단위 환산에는 격자 간격 중 작은 쪽을 씁니다. 비행 방향이 격자 축과 어긋날 때 보수적인 값이 됩니다(구현 반영 2026-12-01). 구현 반영(2026-12-19, P2-1 UF 설계에서 빠진 연결): PlatformState.aperture_ref가 있으면 stop-and-go 예산의 방위 창도 결상과 같은 빔 중심 창(UF-05-05에 u_ref와 UF-02-12의 ψ_c)으로 잽니다. 그렇지 않으면 크랩 2.1°에서 ψ = 0 창 안의 펄스가 없어 예산이 inf가 되고 metadata 검사가 실패했습니다(CRAB0 통합 시험에서 발견). aperture_ref가 없으면 지금 식 그대로입니다. P2-2 개정(2026-12-21, F-284, P22-D9): 거리 이동(평균 지연 차 × c/2)과 결합 이동을 판정 점의 처리 개구 중심 펄스 입사각 θ_i(cos θ_i = (p − x)·up_x/R, up_x는 UF-04-22)로 지거리에 투영(/ sin θ_i)한 뒤 지거리 격자 간격 min(dx, dy)로 나눕니다. 방위 이동은 지금처럼 min(dx, dy)로 나눕니다. 예산은 진공 지연 차로 구하고 대기 항은 넣지 않습니다. 이 수정은 거리 이동을 1/sin θ_i배 크게 잡으므로 stop_and_go가 exact로 바뀌는 장면이 생길 수 있고, REQ-061 회귀 판정에서 장면별 선택을 변경 전 기록과 비교합니다.
- Edge Cases:
    - 처리 개구 안 펄스 < 3(최소제곱 불가): exact를 고르고 detail에 사유 기록
    - config가 결상 지연 모델을 명시(processing.delay_model): 명시값을 쓰되 stop_and_go 명시 + 예산 초과면 ConfigError(violated_rule="stop_and_go_budget_exceeded")
    - 정지 플랫폼(v = 0): 예산 0, stop_and_go
    - (P2-2) look 45° 평탄 장면: 거리 이동 화소가 수정 전의 √2배
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/integration/test_geolocation_integration.py::test_delay_model_selection_matches_reference_budget
      - tests/integration/test_p22_regression_integration.py::test_delay_model_selection_compared_with_recorded_choice
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

### P1-3 추가 (2026-12-05)

- UF-ID: UF-05-10
- Parent IF: IF-05
- Goal: 부개구 하나의 펄스×화소 방위 가중을 계산한다
- I/O Contract:
    Input:
      - pos_m: ndarray float64, m, [k, 3]
      - u_along: ndarray float64, [k, 3] 단위벡터 (UF-04-03)
      - pix_xyz_m: ndarray float64, m, [n_pix, 3]
      - az_window: WindowSpec
      - sub: SubapertureSpec (center_rad, width_rad > 0)
      - (P2-1) u_ref: ndarray float64 [3] | None; psi_c: ndarray float64 rad [n_pix] | None(UF-05-05와 같음)
    Output:
      - w: ndarray float64, [k, n_pix], ∈ [0, 1]
- Algorithm Summary:
    ψ = asin(d·u_along), d = (x − p)/|x − p|로 UF-05-05와 같은 사각을 씁니다.
    w = window((ψ − center)/width + 1/2)이고 |ψ − center| > width/2이면 0입니다. P2-1 개정(2026-12-18): aperture_ref가 있으면 부개구 l의 창 중심을 화소별 ψ_c + center_l로 둡니다(ψ는 u_ref 기준). 없으면 지금 식(ψ = 0 기준)입니다. 전체 개구 누적 순서는 그대로라 slc는 부개구 유무와 무관합니다(P21-D9).
- Edge Cases:
    - n_pix = 0: shape [k, 0] 반환
    - width ≤ 0 또는 비유한: ImagingError(detail="invalid subaperture width")
    - center = 0, width = Ψ: UF-05-05 가중과 비트 동일(시험으로 고정)
    - (P2-1) center_l = 0, 폭 = Ψ: 전체 개구 창과 같음(aperture_ref 유무 모두)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_subaperture_weights.py::test_subaperture_weights_zero_outside_window
      - tests/unit/test_subaperture_weights.py::test_full_width_subaperture_equals_azimuth_weights
      - tests/unit/test_subaperture_weights.py::test_subaperture_weights_reject_bad_width
      - tests/unit/test_subaperture_weights.py::test_subaperture_centre_relative_to_beam_centre
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-11
- Parent IF: IF-05
- Goal: 전체 개구와 같은 펄스 블록·화소 타일 순회에서 부개구 SLC를 함께 누적한다
- I/O Contract:
    Input:
      - rc_up: ndarray complex128, √W, [k, N_up] 펄스 블록 + up_axis (UF-05-03)
      - pos_m, vel_mps: ndarray float64, [k, 3] (같은 펄스 블록)
      - pix_xyz_m: ndarray float64, m, [n_pix, 3] (타일)
      - subapertures: tuple[SubapertureSpec, ...], L ≥ 1
      - processing_delay_model: str ∈ {stop_and_go, exact}; backend: BackendHandle
      - acc: ndarray complex128, [L, n_pix] (타일 누산기, 호출 사이 유지)
    Output:
      - acc: 갱신된 누산기 complex128 [L, n_pix]
      - (모든 펄스 후) slc_subaperture: ArrayStore complex64 [L, Ny, Nx]
- Algorithm Summary:
    부개구 l마다 UF-05-10으로 w_l을 만들고 UF-05-07과 같은 BP 식으로 acc[l]에 펄스 오름차순으로 더합니다. 전체 개구 누산기와 순서는 건드리지 않습니다.
    GPU 경로는 같은 커널에 창 중심·폭을 인자로 넘깁니다. 타일이 모든 펄스를 마치면 complex64로 씁니다.
- Edge Cases:
    - L = 0 (부개구 없음): 호출하지 않음, 배열 할당 없음
    - ArrayStore 할당 실패(디스크 부족): ProductError(path), .partial 정리
    - GPU 커널 실패: IF-09 백엔드 정책(조용한 폴백 없음)
    - 누산기 shape가 [L, n_pix]가 아님: ImagingError(detail="subaperture accumulator shape")
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_subaperture_weights.py::test_subaperture_accumulator_shape_and_dtype
      - tests/unit/test_subaperture_weights.py::test_subaperture_cpu_gpu_equivalent
    Chain Verification:
      - tests/integration/test_subaperture_decorrelation_integration.py::test_subaperture_coherence_follows_spectral_overlap
      - tests/integration/test_subaperture_decorrelation_integration.py::test_full_aperture_slc_unchanged_with_subapertures
      - tests/e2e/test_multilook_enl_e2e.py::test_four_look_enl_and_autocovariance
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
    화소마다 최근접 거리 펄스(최소 경사거리, zero-Doppler 근사)를 찾습니다. 지면 법선 n̂ = ẑ(1단계 평면)과 화소→플랫폼 단위벡터 사이 각 θ_i = acos(n̂·û)를 구합니다. CPU는 행 타일 단위(스레드 가능), GPU는 화소당 스레드가 펄스 오름차순으로 첫 최솟값을 찾습니다. P2-1 개정(2026-12-18): derived.earth_curvature이면 입사각 θ_i를 화소 위치(옮긴 z)의 타원체 법선(UF-06-04로 구한 측지 위도·경도의 위쪽 단위벡터, E로 회전) 기준으로 잽니다. false면 지금 식(평지 법선 ẑ)입니다.
- Edge Cases:
    - θ_i ≤ 0 또는 ≥ π/2(플랫폼이 지면 아래·수평): CalibrationError(detail=화소 범위)
    - z 지도 입력: 1단계는 법선을 ẑ로 고정하고 기울기 무시(가정), 메타데이터에 "flat_normal" 기록
    - 최근접 펄스가 궤적 끝(개구가 잘림): 그대로 계산하고 truncated_aperture_pixels 개수를 cal_derivation에 기록
    - (P2-1) 원점 화소(r = 0): 곡률 유무와 관계없이 같은 θ_i(1e-12 rad)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_radiometric_calibration.py::test_incidence_matches_geometry_45deg
      - tests/unit/test_radiometric_calibration.py::test_incidence_rejects_invalid_geometry
      - tests/unit/test_radiometric_calibration.py::test_kg_and_incidence_threads_are_bit_identical
      - tests/unit/test_calibration_gpu.py::test_gpu_incidence_and_kg_match_cpu
      - tests/unit/test_radiometric_calibration.py::test_incidence_from_ellipsoid_normal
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
    결합점 격자(기본 32 화소)에서 계산해 이중 3차 보간(축별 차수 min(3, 결합점 수 − 1))하고, 보간 오차 ≤ 0.01 dB를 확인합니다. K_g는 CPU에서 펄스 × 점 ≤ 2²¹/스레드 수 쌍씩 점 묶음으로(스레드 가능), GPU에서 점당 CUDA 스레드가 펄스 오름차순으로 계산합니다(점별 합은 묶음·스레드와 무관, 2026-12-03). cal_map = K_g·sinθ_i입니다. P2-1 개정(2026-12-18): 보정 지도 K_cal의 안테나 이득은 PlatformState.antenna_axes가 있으면 UF-04-03에 그 축을 넘겨 구하고, 방위 창은 결상과 같은 UF-05-05(u_ref, 화소별 ψ_c = UF-02-12)로 구합니다. 그래서 자세·크랩 장면의 σ⁰가 결상과 같은 지향·개구로 보정됩니다. 두 필드가 없으면 지금 경로와 비트 동일합니다. 3-Gate(2026-12-19): PlatformState에 antenna_axes나 aperture_ref가 있으면 K_g는 GPU 백엔드에서도 CPU 경로로 계산합니다(calib_gpu에 펄스별 축·화소별 ψ_c가 없음). 값은 같고 속도만 다르며, 이 전환은 기록하지 않습니다(B11, 후속 과제). P2-2 개정(2026-12-21): 보상 true면 K_g의 펄스 항 P_k에 결합점·펄스의 왕복 감쇠 amp_factor²(UF-04-25, exact 다리 기하, 실행 채널)를 곱합니다(P22-D5). GPU K_g 커널은 기체 누적표·강우 계수·화소 높이를 받아 UF-04-24의 식을 장치에서 평가합니다. cal_derivation에 atmosphere {compensated, round_trip_db_min, round_trip_db_max}를 더합니다. 보상 false나 대기 블록 없음이면 지금과 비트 동일합니다. 구현 반영(2026-12-21): 보상 감쇠가 있으면 K_g를 백엔드와 무관하게 호스트에서 계산합니다(P2-1의 지향·빔 중심 창과 같은 처리). K_g는 결합점에서만 계산하므로 비용이 작고, CPU·GPU 보정 지도가 같아집니다. GPU K_g 커널은 바꾸지 않았습니다.
- Edge Cases:
    - 어떤 화소에서 Σ_k w_k² = 0(처리 개구 밖 화소): CalibrationError(detail="pixel outside processed aperture", 화소 범위)
    - 결합점 보간 오차 > 0.01 dB: 결합점 간격을 절반으로 줄여 재계산, 4 화소에서도 초과면 화소별 직접 계산(균일 윈도우는 개구에 드나드는 펄스 때문에 K_g에 약 0.03 dB 잔물결이 있어 대개 화소별 계산으로 감). 화소별 계산도 점 묶음으로 하므로 메모리는 화소 수와 무관합니다
    - 한 축의 결합점이 4개 미만(좁은 격자): 그 축의 스플라인 차수를 결합점 수 − 1로 낮춤
    - 비유한·≤ 0 결과: CalibrationError
    - (P2-1) CRAB0-D의 균일 면 σ⁰ 평균이 무풍 실행 대비 ±0.3 dB
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_radiometric_calibration.py::test_calibration_map_on_grid_with_few_tie_columns (guard-rail: 좁은 격자)
      - tests/unit/test_radiometric_calibration.py::test_kg_at_points_chunking_is_bit_identical (guard-rail: 묶음 크기 불변)
      - tests/unit/test_radiometric_calibration.py::test_cal_map_uses_axes_and_beam_centre_window
      - tests/unit/test_radiometric_calibration.py::test_kg_includes_round_trip_attenuation_when_compensated (guard-rail)
      - tests/unit/test_radiometric_calibration.py::test_gpu_kg_atmosphere_matches_cpu (guard-rail, GPU 없으면 skip, 통과로 세지 않음)
    Chain Verification:
      - tests/e2e/test_radiometry_bandset_e2e.py::test_point_rcs_and_sigma0_within_0p5db_all_bands
      - tests/integration/test_attitude_pointing_integration.py::test_crab_uniform_surface_sigma0_matches_no_wind
      - tests/integration/test_atmosphere_imaging_integration.py::test_atm1s_sigma0_compensated_and_uncompensated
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
    P1-3 개정(2026-12-05): 실행 추적 플래그 density_rule·texture·microstructure·epoch·subaperture에서 가정 문장(예: "speckle texture: gamma per patch, K-distributed intensity")을 자동으로 만듭니다. 플래그가 없으면 P0와 같은 항목입니다.
    P1-2 개정(2026-12-07): 플래그 polarization·surface_models(면별 모델과 유효 범위)·dielectric_models·sigma0_db_polarization_rule이 있으면 "polarization basis: BSA, reciprocal (S_hv = S_vh)", "surface scattering: <모델> (<유효 범위>)", "dielectric: <모델 이름>", "sigma0_db surfaces: HH = VV, cross-pol zero" 같은 문장을 자동으로 만듭니다. 플래그가 없으면 P1-3과 같은 항목입니다. P1-1 개정(2026-12-10): 플래그 raytracing(shadow, max_order, update, block_deg, ray_spacing_lambda, cell_m, polarized)이 있으면 P1-A18 ~ P1-A29의 가정 문장을 만듭니다. 차수 2 이상에서만 성립하는 항목(P1-A19 ~ A24, A28)은 polarized일 때만 넣습니다. P1-4 개정(2026-12-14): 실행 추적 플래그(geo, truth_maps)에서 P1-A30 ~ P1-A35 가정 문장을 자동으로 만듭니다. P1-5 개정(2026-12-17): 체적 행·수관 감쇠·bragg 면·land_cover 실행 플래그에서 P1-A38 ~ P1-A46 항목을 만듭니다. 3-Gate(2026-12-18): land_cover 플래그는 체적·수관 행이 없어도 land_cover가 있으면 세웁니다. water 분류가 있으면 land_cover_water 문장(P1-A42, P1-A43)을 냅니다. geo 표적의 TargetRecord.land_cover도 체적 행 유무와 관계없이 채웁니다. P2-1 개정(2026-12-18): 실행 추적 플래그 flight_plan, turbulence, attitude(body_fixed·stabilized), stabilized, earth_curvature에서 P2-A1 ~ P2-A8, P2-A10 문장(타원체 높이, 질점 운동학, Dryden·Taylor 가설, 1차 응답·경로 유지, 독립 자세 섭동, 강체·레버 암 없음, 완전 안정화, 접평면 강체 변환, 일정 속도 왕복 지연)을 만듭니다. 플래그가 없으면 P1-5와 같은 항목입니다. P2-2 개정(2026-12-21): P2-A11 ~ P2-A17, P2-A20 문장을 실행 추적 플래그(refractivity, gases, rain, compensation)에서 만듭니다. P2-A12는 refractivity, P2-A13은 refractivity 또는 gases, P2-A14·A20은 rain, P2-A17은 compensation true가 있을 때만 넣고, P2-A11·A15·A16은 대기 블록이 있으면 넣습니다.
- Edge Cases:
    - flags 필수 항목 누락: ProductError(detail="trace missing flag <name>")
    - 같은 가정 키를 두 모듈이 다른 문장으로 선언: ProductError(detail="conflicting assumption")
    - 호출되지 않은 모듈의 가정: 포함하지 않음(시험으로 확인)
    - (P1-3) P1 플래그가 하나도 없는 실행: model_assumptions가 P0와 같음
    - (P1-2) polarization 없는 실행: model_assumptions가 P1-3과 같음
    - (P1-1) raytracing 플래그 없음: model_assumptions가 P1-2와 같음
    - (P1-4) geo 플래그 없음: model_assumptions가 P1-1과 같음
    - (P2-1) stabilized 플래그만 있고 turbulence 없음: 안정화·자세 문장만, Dryden 문장 없음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_product_metadata.py::test_land_cover_flags_without_volume_rows
      - tests/unit/test_product_metadata.py::test_assumptions_reflect_flags
      - tests/unit/test_product_metadata.py::test_assumptions_exclude_unexecuted_modules
      - tests/unit/test_product_metadata.py::test_model_assumptions_include_p1_flags
      - tests/unit/test_product_metadata.py::test_model_assumptions_include_p12_flags
      - tests/unit/test_product_metadata.py::test_raytracing_assumptions_from_flags
      - tests/unit/test_product_metadata.py::test_p14_assumptions_from_flags
      - tests/unit/test_product_metadata.py::test_p15_model_assumptions_from_flags
      - tests/unit/test_product_metadata.py::test_p21_assumption_sentences_from_flags
      - tests/unit/test_product_metadata.py::test_p22_assumption_sentences_from_flags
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
    P1-3 개정(2026-12-05): 선택 필드 subapertures(center_rad·width_rad, slc_subaperture 첫 축 순서), scene_seed, epoch(seed·sigma_m·targets), scene_truth의 TargetRecord 추가 필드를 기록합니다. 스키마는 선택 필드만 더합니다.
    P1-2 개정(2026-12-07): polarization이 있으면 metadata.polarization {channel, basis: "BSA"}를 쓰고, 없으면 키를 생략합니다. scene_truth의 TargetRecord에 material(name·eps [re, im]·model·extrapolated·pec)·scattering·scattering_matrix([2,2] 원소마다 [re, im])·channel을 기록합니다. config_values의 복소수(rho_hhvv, scattering_matrix 원소)도 [re, im]으로 바꿔 기록합니다(현재 _jsonable에 complex 분기가 없어 json 직렬화가 실패함). 스키마는 선택 필드만 더합니다. P1-1 개정(2026-12-10): 최상위 raytracing(RaytracingSummary)과 scene_truth 메시 표적의 n_triangles·faces(face_id 목록)·source를 기록합니다. P1-4 개정(2026-12-14): 최상위 `scene_geo`(source, origin = frame, region, terrain, buildings = records)와 `truth_maps`(legend, track_origin_m, track_dir, terrain_foldover_pixels)를 기록합니다. geo 표적이 없으면 두 키를 생략합니다. P1-5 개정(2026-12-17): scene_truth의 volume·land_cover 기록, bragg 매개변수, scene_geo.land_cover {files, class_pixels, class_sub_scatterers, canopy_height_source, classes}, metadata.truth_maps.legend의 4·5를 더합니다. P2-1 개정(2026-12-18): 최상위 선택 객체 platform {mode, frame_in, attitude {antenna, mount_squint_deg, look_angle_deg, roll·pitch·yaw 최솟값·최댓값 deg}, flight_plan {정규화본, segments의 시작·끝·판정 창 s, crab 최솟값·최댓값 deg}, turbulence {매개변수, stream "turbulence", rms {position_m [3], attitude_deg [3]}}, aperture {u_ref, psi_c_deg {grid_centre, min, max}, pulse_rule}, earth_curvature {targets [{id, lat_deg, lon_deg, h_m}]}}를 기록합니다. 해당 키가 없으면 생략합니다(velocity이고 자세 출처가 없으면 attitude도 생략). 구현 반영(2026-12-19): metadata에는 이미 최상위 platform 객체(source, n_pulses, file, frame)가 있어, P2-1 기록(mode, frame_in, attitude, flight_plan, turbulence, aperture, earth_curvature)은 그 객체에 키를 더하는 방식으로 씁니다. ECEF·측지 npz나 자세 열이 있는 외부 궤적은 P2-1 config 키가 없어도 frame_in·attitude를 기록합니다. ENU npz(frame 없음)·자세 열 없음·P2-1 키 없음이면 키를 더하지 않아 P1-5 metadata와 같습니다. P2-2 개정(2026-12-21): 최상위 선택 객체 atmosphere {model, params, compensation, f_c_hz, reference {pixel_index, point_m, pulse_index, excess_path_m {tx, rx}, attenuation_db {channel {tx, rx, round_trip}, H?, V?}, elevation_deg {tx, rx}}}를 기록합니다. reference는 격자 중심 화소와 그 화소의 처리 개구 중심 펄스(UF-05-05 창의 가중 중심) 사이이고 UF-04-25의 진단 출력으로 구합니다. H·V는 rain이 있을 때만 씁니다. 대기 블록이 없으면 키를 생략합니다.
- Edge Cases:
    - 선택 산출물이 없음(rc 미요청): 해당 항목 생략, 스키마의 선택 필드로 처리
    - 비유한 수치(NaN): ProductError(detail="non-finite metadata value", 필드 경로)
    - 대용량 배열을 metadata에 직접 넣으려는 시도(> 10⁴ 원소): 파일 참조로 대체
    - (P1-3) P1 키 없는 실행: 새 필드를 쓰지 않음(스키마 검증 통과)
    - (P1-2) metal(eps = None): material.eps 키 생략, pec = true 기록
    - (P1-2) polarization 없는 실행: polarization 키 없음(스키마 검증 통과)
    - (P1-1) 메시 표적 없음: raytracing 키를 생략
    - (P1-1) update = pulse: block_deg = null
    - (P1-4) geo 표적 없음: scene_geo·truth_maps 키 없음
    - (P2-1) P2-1 키 없는 실행: platform 키 없음(metadata 바이트가 P1-5와 같음)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_product_metadata.py::test_metadata_fields_present_for_full_run
      - tests/unit/test_product_metadata.py::test_metadata_rejects_non_finite
      - tests/unit/test_product_metadata.py::test_metadata_records_range_gain_without_imaging
      - tests/unit/test_product_metadata.py::test_metadata_records_p1_scene_fields
      - tests/unit/test_product_metadata.py::test_metadata_records_polarization_and_material
      - tests/unit/test_product_metadata.py::test_metadata_config_values_complex_as_re_im
      - tests/unit/test_product_metadata.py::test_raytracing_metadata_recorded
      - tests/unit/test_product_metadata.py::test_scene_geo_and_truth_maps_metadata
      - tests/unit/test_product_metadata.py::test_scene_geo_land_cover_metadata
      - tests/unit/test_product_metadata.py::test_platform_metadata_block
      - tests/unit/test_product_metadata.py::test_atmosphere_metadata_block
      - tests/unit/test_product_metadata.py::test_metadata_without_atmosphere_has_no_key
    Chain Verification:
      - tests/integration/test_model_assumptions_integration.py::test_assumptions_match_settings_matrix
      - tests/integration/test_polarimetric_coherence_integration.py::test_polarimetric_metadata_schema_and_assumptions
      - tests/integration/test_attitude_pointing_integration.py::test_crab_peak_irw_intensity_and_doppler
      - tests/integration/test_atmosphere_imaging_integration.py::test_atm0_metadata_atmosphere_and_assumptions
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
    P1-2 개정(2026-12-07): 스키마에 선택 속성 polarization{channel enum [HH, HV, VH, VV], basis enum ["BSA"]}과 scene_truth 추가 필드만 더합니다. 내장 부분집합 검증기가 지원하는 키워드만 쓰므로 검증기는 바꾸지 않습니다. P1-1 개정(2026-12-10): 스키마에 선택 속성 raytracing과 scene_truth 항목의 n_triangles·faces·source를 더합니다. required는 바꾸지 않습니다. P1-4 개정(2026-12-14): 스키마에 최상위 선택 속성 scene_geo·truth_maps만 더합니다. P1-5 개정(2026-12-17): 위 P1-5 키를 metadata.schema.json의 선택 속성으로 더합니다. P2-1 개정(2026-12-18): metadata.schema.json에 최상위 선택 속성 platform과 산출물 이름 platform_attitude·platform_flight만 더합니다. required와 검증기는 바꾸지 않습니다. P2-2 개정(2026-12-21): 스키마에 atmosphere 선택 속성(필수 하위 키 model, params, compensation, f_c_hz, reference)을 더합니다.
- Edge Cases:
    - 스키마 파일 없음·깨짐: ProductError(path=schema_path, detail="schema unreadable")
    - 추가 필드(additionalProperties=false 위반): ProductError(detail=필드 경로)
    - 빈 metadata: ProductError(첫 필수 필드 경로)
    - (P1-2) metadata.polarization.channel = "RR": ProductError(detail=필드 경로)
    - (P1-1) raytracing 없는 기존 metadata: 그대로 통과
    - (P1-4) scene_geo·truth_maps 없는 기존 metadata: 그대로 통과
    - (P2-1) platform.aperture.pulse_rule이 열거 밖: ProductError(detail=필드 경로)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_product_metadata.py::test_schema_accepts_valid_metadata
      - tests/unit/test_product_metadata.py::test_schema_reports_first_error_path
      - tests/unit/test_product_metadata.py::test_schema_reports_type_range_and_pattern_violations
      - tests/unit/test_product_metadata.py::test_schema_accepts_polarization_and_rejects_bad_channel
      - tests/unit/test_product_metadata.py::test_schema_accepts_optional_raytracing
      - tests/unit/test_product_metadata.py::test_schema_accepts_scene_geo_and_truth_maps
      - tests/unit/test_product_metadata.py::test_metadata_schema_accepts_p15_keys
      - tests/unit/test_product_metadata.py::test_schema_accepts_platform_block
      - tests/unit/test_product_metadata.py::test_schema_accepts_atmosphere_block
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-04
- Parent IF: IF-07
- Goal: 산출물 배열을 원자적으로 확정 기록하고 sha256을 계산한다
- I/O Contract:
    Input:
      - arrays: dict[str, ndarray | ArrayStore handle], 이름 ∈ {raw, rc, slc, beta0_db, sigma0_db, platform_state, (P2-1) platform_attitude_deg, platform_flight_t_s, platform_flight_pos_m, platform_flight_vel_mps, platform_flight_attitude_deg, platform_flight_nominal_pos_m, platform_flight_delta_p_m, platform_flight_attitude_perturbation_deg}
      - output_dir: pathlib.Path; format: str, ∈ {npy, hdf5}
    Output:
      - files: list[FileEntry(name, path, shape, dtype, sha256)]
- Algorithm Summary:
    ArrayStore 배열은 flush 후 .partial에서 최종 경로로 os.replace만 합니다(복사 없음). 메모리 배열은 .partial에 쓴 뒤 os.replace합니다. sha256은 1 MiB 단위 스트리밍으로 구합니다.
    hdf5는 h5py로 단일 파일 `products.h5`에 산출물 이름별 데이터셋으로 기록합니다(구현 반영 2026-12-05, D-F 해결). 파일은 .partial에 쓴 뒤 os.replace합니다. ArrayStore 배열은 약 64 MiB 행 묶음으로 복사하고, 복사 뒤 .partial에 남은 원본은 호출자가 삭제합니다(run_scenario는 성공 후 discard_all). hdf5의 sha256은 컨테이너 바이트가 아니라 데이터셋의 C 순서 데이터 바이트에 대해 구하므로, 같은 배열이면 npy 실행의 데이터와 같은 값입니다. metadata의 산출물·platform 항목에는 file = "products.h5"와 dataset 이름을 함께 기록하고, 소비자(평가 IF-08, 기록 후 대조 UF-07-05)는 `load_product_array`로 두 형식을 같은 방식으로 읽습니다.
    Windows에서는 memmap 뷰가 열려 있으면 os.replace가 실패합니다. 그래서 호출자(run_scenario)는 기록 전에 대용량 배열 대신 shape·dtype만 담은 대체 객체를 넘기고 뷰를 해제합니다(구현 반영 2026-12-01). P1-3 개정(2026-12-05): 산출물 이름 slc_subaperture(complex64 [L, Ny, Nx])를 등록합니다. npy·hdf5 모두 같은 규칙이고, sha256은 데이터 바이트에 대해 구합니다. P1-4 개정(2026-12-14): truth_maps 산출물이면 배열 다섯(truth_terrain_height_m float32, truth_building int32, truth_shadow·truth_layover·truth_material uint8, [Ny, Nx])을 쓰고 sha256을 목록에 넣습니다. P1-5 개정(2026-12-17): land_cover가 있으면 truth_maps 산출물에 truth_canopy_height_m(float32 [Ny, Nx])과 truth_land_cover_code(uint8 [Ny, Nx])를 더해 일곱 배열을 쓰고 sha256을 목록에 넣습니다. 없으면 다섯 그대로입니다. P2-1 개정(2026-12-18): output.products에 platform_attitude가 있으면 platform_attitude_deg(float64 [K, 3], 롤·피치·요 deg)를, platform_flight가 있으면 FlightStates의 배열 일곱(platform_flight_t_s, _pos_m, _vel_mps, _attitude_deg, _nominal_pos_m, _delta_p_m, _attitude_perturbation_deg)을 쓰고 sha256을 목록에 넣습니다. 요는 연속값이고, 기준은 궤적 출처(비행 계획의 첫 생성 표본, 외부 npz의 첫 표본)의 요를 [0, 360)에 두는 360° 배수 하나입니다. 두 산출물이 같은 배수를 쓰므로 platform_attitude_deg는 platform_flight_attitude_deg를 SLERP 보간한 값과 1e-9° 안에서 같습니다(UF-02-10이 출처의 연속 요 기준을 유지).
- Edge Cases:
    - 디스크 공간 부족·쓰기 실패: ProductError(path), 이번 호출에서 만든 .partial 파일 삭제
    - format=hdf5인데 h5py 없음: ProductError(detail="h5py not installed")
    - format=hdf5에서 기록 도중 실패: .partial/products.h5 삭제 후 ProductError, 최종 products.h5는 만들지 않음
    - 최종 경로에 이미 파일 존재: 덮어쓰지 않고 ProductError(detail="output exists")
    - (P1-3) 3차원 배열을 ArrayStore에서 hdf5로 복사: 첫 축 행 묶음 복사(H5_BLOCK_BYTES)
    - (P1-4) truth_maps 미요청: 배열을 쓰지 않음
    - (P2-1) 시작 항적 300°, 오른쪽 선회 60 s: 두 산출물의 요가 360°를 지나도 연속, 끝 약 418.5°. 펄스가 360°를 지난 뒤에 시작해도 platform_attitude 첫 값은 360° 이상(출처 기준)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_product_metadata.py::test_write_arrays_atomic_and_hashed
      - tests/unit/test_product_metadata.py::test_write_arrays_no_overwrite
      - tests/unit/test_product_metadata.py::test_write_arrays_cleanup_on_failure
      - tests/unit/test_product_metadata.py::test_write_arrays_rejects_unknown_format
      - tests/unit/test_product_hdf5.py::test_write_arrays_hdf5_single_file_with_datasets_and_data_hash
      - tests/unit/test_product_hdf5.py::test_write_arrays_hdf5_copies_array_store_arrays_in_blocks
      - tests/unit/test_product_hdf5.py::test_write_arrays_hdf5_no_overwrite
      - tests/unit/test_product_hdf5.py::test_write_arrays_hdf5_cleanup_on_failure
      - tests/unit/test_product_hdf5.py::test_write_arrays_hdf5_without_h5py_rejected
      - tests/unit/test_product_hdf5.py::test_load_product_array_reads_npy_and_hdf5_entries
      - tests/unit/test_product_hdf5.py::test_write_arrays_hdf5_write_failure_leaves_no_file
      - tests/integration/test_hdf5_output_integration.py::test_hdf5_run_matches_npy_run_and_records_datasets
      - tests/integration/test_hdf5_output_integration.py::test_hdf5_run_with_evaluation_writes_metrics
      - tests/unit/test_product_metadata.py::test_write_arrays_accepts_slc_subaperture
      - tests/unit/test_product_metadata.py::test_truth_map_arrays_written_with_dtypes
      - tests/unit/test_product_metadata.py::test_truth_maps_seven_arrays_with_land_cover
      - tests/unit/test_platform_products.py::test_platform_attitude_and_flight_arrays_written
      - tests/unit/test_platform_products.py::test_yaw_anchor_shared_with_flight_source
      - tests/unit/test_turbulence.py::test_turb0a_flight_products_consistent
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
    거리-도플러 결합 이동 f_c·τ̇/κ와 ENU 평면 z=0의 타원체 대비 높이 차 d²/(2R_E)를 참고값으로 함께 기록합니다. P2-2 개정(2026-12-21, P22-D9): 거리 이동 dr_m을 sin(look)으로 나눠 지거리 화소 rg_px로 바꿉니다(지금은 경사거리 이동을 지거리 화소로 바로 나눠 sin(look)배 작게 잡음, F-284와 같은 잘못). 결합 이동은 이미 나누므로 그대로입니다. UF-08-53·08-54의 행을 approximation_budget.json의 선택 배열 p22로 씁니다.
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
      - tests/unit/test_stop_and_go_budget.py::test_extreme_budget_range_shift_uses_ground_projection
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
      - tests/unit/test_quality_metrics.py::test_point_chip_keeps_the_sample_phase
      - tests/unit/test_quality_metrics.py::test_polarimetric_peak_values_keep_the_channel_phase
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
    피크를 지나는 각 방향의 1D 절단에서 −3 dB 폭을 선형 보간으로 구합니다. 첫 영점(국소 최소)으로 주엽을 나누고 PSLR = 최대 부엽/피크, ISLR = 부엽 에너지/주엽 에너지(칩 전체 적분)를 계산합니다. P2-1 개정(2026-12-18): 표적의 빔 중심 사각 ψ_c(metadata.platform.aperture가 있을 때 이 IF 안에서 UF-08-44 규칙으로 다시 구함)가 0이 아니면 절단 축을 격자 축 대신 표적의 k_c 펄스 시선 수평 투영(거리)과 그 수직(방위)으로 두고, 칩을 그 축으로 보간해 IRW·PSLR을 잽니다(P21-D8). ψ_c = 0이거나 metadata.platform이 없으면 지금과 같습니다. 구현 반영(2026-12-19): 칩을 잘라낸 뒤 축마다 전력 스펙트럼의 원형 중심으로 복조합니다(`evaluation/metrics.centre_spectrum`, 크기는 그대로). BP 영상은 거리 2 f_c sinθ/c, 방위(스퀸트) 2 sinψ/λ의 공간 반송파를 가져, 격자 간격에 따라 ±1/2 표본⁻¹을 넘어 접히면 fft_interpolate_2d·trig_line의 0 중심 가정이 깨지고 절단·피크가 울렸습니다(격자 간격 = 해상도 단위/2가 아니면 직선 비행 P0 장면에서도 생김, TURB0A 방위에서 발견). 해상도 단위/2 격자에서는 반송파가 0 근처라 값이 거의 바뀌지 않습니다. 3-Gate(2026-12-19): 복조는 보간 안에서만 합니다(`metrics.interpolate_chip`: 복조 → 보간 → 고운 격자에서 반송파를 되돌림). 보간 칩은 SLC의 위상을 지키고(P1-2 채널 위상 판독, B1), 크기는 대역 중심 보간입니다. raw 칩(trig_line·절단용)은 복조한 표본입니다(크기만 씀). 이 변경은 P2-1 키가 없는 실행에도 적용되어 PSF·위치 지표가 바뀝니다. 기존 보고 reports/psf_bandset/summary.json과 reports/fast_mode/*.json은 0.01 % 이하로 바뀌었고 기존 PSF·위치 시험 13건이 통과합니다(B8).
- Edge Cases:
    - 부엽이 칩 안에 없음: PSLR·ISLR skipped(reason="no sidelobe in chip")
    - −3 dB 점이 칩 밖: EvaluationError(metric="psf", detail="mainlobe exceeds chip")
    - 해석 2D sinc 칩(uniform, 간격 = 해상도/2): IRW 0.886 ±1%, PSLR −13.26 ± 0.1 dB, ISLR −9.97 ± 0.1 dB(REQ-012)
    - (P2-1) ψ_c = 2.1°의 점 표적: 회전한 축 절단의 방위 IRW가 이론값 ±2 %(격자 축 절단은 약 0.53 % 좁음, evidence_pack/p2_platform/feasibility/psf_cut_angle_20261219.txt)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_quality_metrics.py::test_psf_cuts_on_analytic_sinc_chip
      - tests/unit/test_quality_metrics.py::test_psf_cuts_skip_without_sidelobes
      - tests/unit/test_quality_metrics.py::test_psf_cuts_along_beam_centre_los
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
    P1-3 개정(2026-12-05): eval_spec.metrics의 face_radiometry(3D 면마다 UF-08-20 마스크 + UF-08-09, 예측 β⁰ = σ⁰/|n̂·n̂_sp|), speckle(UF-08-13 ~ 17: 부개구 쌍 |γ|·다중 look ENL·자기공분산), texture(패치 중심 강도 → UF-08-21), target_aspect(UF-08-23 → UF-08-13, 예측 UF-08-19)를 처리해 metrics.json 선택 키 faces·speckle·texture·target_aspect로 기록합니다. 기존 키는 바뀌지 않습니다. 점표적 칩은 psf·position·point_rcs를 요청했을 때만 추출합니다(구현 반영 2026-12-05).
    P1-2 개정(2026-12-07): scattering 면의 distributed·faces 항목에 predicted_sigma0_db·predicted_beta0_db를 더합니다. 마스크 안 독립 셀마다 개구 중심 기하로 θ_loc를 구해 UF-08-25 → UF-08-26(수평면) 또는 UF-08-27(기울어진 면, 회전 후 채널 값)으로 실행 채널의 σ⁰를 예측하고, 선형 평균을 dB로 씁니다. β⁰ 예측은 σ⁰/|n̂·n̂_sp|입니다. 기존 키는 그대로입니다. P1-1 개정(2026-12-10): eval_spec.metrics의 shadow(UF-08-31·32, 비교 장면은 eval_spec.reference_beta0_db), double_bounce(UF-08-34·35), mesh_rcs(UF-08-36 + UF-08-05·08, 표적 형상은 eval_spec.mesh_targets [{target, shape, dims_m, position_m, material}]로 받음)를 처리해 metrics.json 선택 키로 기록합니다. double_bounce.families는 metadata.raytracing.families와 예측을 나란히 적습니다. 상자 건물은 config의 building 표적에서 찾습니다. P1-4 개정(2026-12-14): eval_spec.metrics의 truth_consistency를 UF-08-38로 처리해 metrics.json 선택 키로 기록합니다. 정답 지도 산출물이 없으면 skipped(reason "truth_maps product required")입니다. 실행의 처리 창(processing.range_window·az_window)을 UF-08-38의 windows로 넘깁니다(2026-12-16 개정, Q-47). P1-5 개정(2026-12-17): eval_spec.metrics에 volume(UF-08-39), water(UF-08-41), vegetation_consistency(UF-08-42), volume_shadow(UF-08-43)를 더합니다. 성립 조건이 안 되면 skipped에 사유를 씁니다. P2-1 개정(2026-12-18): metadata.platform이 있고 eval_spec.metrics에 p21이 있으면 UF-08-49를 불러 metrics.json에 p21 블록을 씁니다. 없으면 지금과 같습니다. P2-2 개정(2026-12-21): metadata.atmosphere가 있으면 UF-08-55를 불러 metrics.json에 atmosphere 블록을 쓰고, eval_spec.metrics에 delay_budget이 있으면 approximation_budget.json에 p22 배열을 씁니다. 없으면 지금과 같습니다.
- Edge Cases:
    - 요청 지표의 필수 산출물 없음(reference_bp인데 raw 없음): 해당 지표 skipped(reason)
    - 표적 0개 장면: psf·position·point_rcs는 skipped, distributed·nesz만 평가
    - 같은 output_dir에 보고서가 이미 있음: 덮어쓰지 않고 EvaluationError(metric="report", detail="exists")
    - (P1-3) slc_subaperture가 없는데 speckle·target_aspect 요청: 해당 지표 skipped(reason)
    - (P1-3) 직선 궤적이 아닌 실행의 face_radiometry: skipped(reason="trajectory not straight")
    - (2026-12-07) sigma0_db 산출물 없이 point_rcs·distributed·nesz 요청: 해당 지표 skipped(reason="sigma0_db product required"). 이전에는 기록 없이 빠졌습니다.
    - (2026-12-07) speckle 추정기의 성립 조건 미충족(영역이 작아 lag 쌍이 없음, 독립 셀 부족 등): speckle.autocovariance 또는 speckle.subaperture를 skipped(reason=EvaluationError detail)로 기록하고 평가를 계속함. 이전에는 실행 전체가 실패했습니다.
    - (P1-2) sigma0_db 면: 지금처럼 config σ⁰를 예측값으로 씀(편파 실행의 HV·VH는 σ⁰ = 0이라 distributed 평균을 skipped(reason="zero cross-pol by P1-A16"))
    - (P1-1) 수평 지면 위 상자가 아님, 벽 요 각 > 1°, 그림자·선 영역이 다른 건물의 그림자·layover와 겹침: skipped에 사유
    - (P1-1) metadata에 raytracing이 없음: 세 지표 모두 skipped(reason="no raytracing")
    - (P1-4) truth_maps 산출물 없음: skipped(reason "truth_maps product required")
    - (P2-1) eval_spec에 p21이 있지만 metadata.platform 없음: p21을 skipped(reason "no P2-1 platform record")
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/e2e/test_geo_landcover_e2e.py::test_georeg0_land_cover_run_maps_and_vegetation_consistency
      - tests/integration/test_volume_shadow_integration.py::test_vegetation_behind_building_is_dark
      - tests/integration/test_wind_sea_integration.py::test_water0_sigma0_follows_bragg_prediction
      - tests/integration/test_volume_sigma0_integration.py::test_forest0_channel_sigma0_matches_layer_prediction
      - tests/unit/test_raytracing_metrics.py::test_metrics_skipped_without_raytracing_metadata
      - tests/unit/test_raytracing_metrics.py::test_metrics_skipped_when_products_are_missing
      - tests/unit/test_raytracing_metrics.py::test_metrics_skipped_when_the_prediction_premise_fails
      - tests/unit/test_raytracing_metrics.py::test_metrics_skipped_when_another_building_overlaps
      - tests/e2e/test_psf_bandset_e2e.py::test_psf_all_bands_within_tolerance
      - tests/e2e/test_nesz_bandset_e2e.py::test_nesz_matches_prediction_within_0p5db
      - tests/integration/test_metrics_on_chain_integration.py::test_metrics_json_on_chain_products
      - tests/integration/test_fast_vs_truth_integration.py::test_fast_vs_truth_irw_rcs_differences_reported
      - tests/integration/test_tilted_surface_radiometry_integration.py::test_tilted_face_beta0_follows_projection
      - tests/integration/test_k_distribution_speckle_integration.py::test_textured_surface_intensity_is_k_distributed
      - tests/integration/test_microcluster_anisotropy_integration.py::test_isolated_cluster_aspect_coherence
      - tests/integration/test_microcluster_anisotropy_integration.py::test_flat_microcluster_keeps_second_order_statistics
      - tests/e2e/test_multilook_enl_e2e.py::test_four_look_enl_and_autocovariance
      - tests/e2e/test_tessellation_independence_e2e.py::test_one_polygon_vs_64_triangles_enl_and_beta0
      - tests/integration/test_eval_skipped_reasons_integration.py::test_uf_08_12_missing_products_are_skipped_with_reason
      - tests/integration/test_eval_skipped_reasons_integration.py::test_uf_08_12_curved_track_skips_p1_metrics
      - tests/integration/test_incidence_dependent_sigma0_integration.py::test_spm_sigma0_follows_incidence_prediction
      - tests/integration/test_incidence_dependent_sigma0_integration.py::test_oh_sigma0_and_ratios_follow_prediction
      - tests/integration/test_orientation_angle_integration.py::test_tilted_face_vv_beta0_vs_rotated_prediction
      - tests/integration/test_building_shadow_integration.py::test_box0_shadow_edges_and_depth
      - tests/integration/test_double_bounce_integration.py::test_double_bounce_line_matches_prediction
      - tests/integration/test_mesh_canonical_rcs_integration.py::test_mesh_canonical_targets_match_predictions
      - tests/unit/test_truth_consistency.py::test_evaluate_run_records_or_skips_truth_consistency
      - tests/integration/test_attitude_pointing_integration.py::test_crab_peak_irw_intensity_and_doppler
      - tests/integration/test_atmosphere_imaging_integration.py::test_atm0_atm0f_uncompensated_shift_matches_prediction
      - tests/integration/test_atmosphere_imaging_integration.py::test_evaluate_run_writes_atmosphere_block
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

### P1-3 추가 (2026-12-05)

- UF-ID: UF-08-13
- Parent IF: IF-08
- Goal: 두 복소 영상의 복소 상관 크기와 평균 위상을 독립 셀에서 추정한다
- I/O Contract:
    Input:
      - s1, s2: ndarray complex64 또는 complex128, 같은 shape (2D 영상 또는 1D 표적 값)
      - mask: ndarray bool, 같은 shape
      - step_px: tuple[int, ...], ≥ 1, 축마다 해상도 단위 간격(화소)
    Output:
      - estimate: CoherenceEstimate (abs_gamma ∈ [0, 1], mean_phase_rad ∈ (−π, π], n_cells int, step_px)
- Algorithm Summary:
    마스크 bbox 시작점부터 step 간격 격자에서 마스크 안 셀만 고릅니다.
    num = Σ s1·conj(s2)(complex128), |γ| = |num| / √(Σ|s1|²·Σ|s2|²), 평균 위상은 arg(num)입니다.
- Edge Cases:
    - shape 불일치: EvaluationError(metric="coherence", detail="shape mismatch")
    - 고른 셀 0개 또는 분모 0: EvaluationError(metric="coherence", detail="no valid cells")
    - step < 1: EvaluationError(metric="coherence")
    - 같은 영상 두 번: |γ| = 1, 위상 0(시험으로 고정)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_speckle_metrics.py::test_coherence_of_identical_images_is_one
      - tests/unit/test_speckle_metrics.py::test_coherence_of_mixed_gaussian_fields_matches_rho
      - tests/unit/test_speckle_metrics.py::test_coherence_rejects_shape_mismatch
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-14
- Parent IF: IF-08
- Goal: look별로 정규화한 다중 look 강도의 ENL을 추정한다
- I/O Contract:
    Input:
      - looks: ndarray complex, [L, Ny, Nx], L ≥ 1
      - mask: ndarray bool, [Ny, Nx]
      - step_px: tuple[int, int], ≥ 1
    Output:
      - enl: float64, > 0 (분산 0이면 inf)
      - n_cells: int
- Algorithm Summary:
    독립 셀마다 I_l = |s_l|²를 구하고 look별 마스크 평균으로 나눈 뒤 L개를 평균합니다.
    ENL = ⟨I⟩² / var(I)입니다.
- Edge Cases:
    - 평균 강도 0인 look: EvaluationError(metric="enl", detail="zero-power look")
    - 분산 0: enl = inf 기록(오류 아님)
    - look 전력이 서로 달라도 정규화 후 같은 결과: 시험으로 확인
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_speckle_metrics.py::test_enl_of_n_independent_exponential_looks
      - tests/unit/test_speckle_metrics.py::test_enl_normalizes_unequal_look_power
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-15
- Parent IF: IF-08
- Goal: 단일 look 강도의 정규화 공간 자기공분산을 지연별로 계산한다
- I/O Contract:
    Input:
      - slc: ndarray complex, [Ny, Nx]
      - mask: ndarray bool, [Ny, Nx]
      - lags_px: list[tuple[int, int]], 각 성분 ≥ 0 (행, 열)
    Output:
      - c_i: ndarray float64, [n_lag], (0, 0)에서 1
- Algorithm Summary:
    지연마다 두 화소가 모두 마스크 안인 쌍을 모아 C_I(Δ) = (⟨I(x)I(x+Δ)⟩ − ⟨I⟩²) / (⟨I²⟩ − ⟨I⟩²)를 구합니다. ⟨I⟩·⟨I²⟩는 마스크 전체 값입니다.
- Edge Cases:
    - 음수 지연: EvaluationError(metric="autocovariance")
    - 지연에 맞는 쌍이 0개: EvaluationError(metric="autocovariance", detail="no pairs for lag")
    - 강도 분산 0: EvaluationError(detail="zero variance")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_speckle_metrics.py::test_autocovariance_lag0_is_one
      - tests/unit/test_speckle_metrics.py::test_autocovariance_of_filtered_gaussian_field_matches_theory
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-16
- Parent IF: IF-08
- Goal: 두 부개구 SLC의 상관을 가중 도플러 스펙트럼 겹침으로 예측한다
- I/O Contract:
    Input:
      - antenna_length_m: float64, m, > 0; wavelength_m: float64, m, > 0
      - az_window: dict (IF-08 자체 윈도우 정의, 결상 사슬 import 금지)
      - sub1, sub2: SubapertureSpec
    Output:
      - gamma_pred: float64, ∈ [0, 1]
- Algorithm Summary:
    두 부개구 합집합 구간을 ψ 표본 ≥ 4096개로 나눕니다. H_l(ψ) = sinc²(L_a·sinψ/λ) × 윈도우 × 부개구 l 지시함수입니다(sinc(x) = sin πx/πx, 왕복 진폭 패턴).
    γ = |∫H₁H₂ dψ| / √(∫H₁²dψ·∫H₂²dψ)를 사다리꼴 적분으로 구합니다.
- Edge Cases:
    - 겹침 없음: 0(≤ 1e-12)
    - 같은 부개구: 1
    - width ≤ 0 또는 비유한 입력: EvaluationError(metric="subaperture_prediction")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_coherence_predictions.py::test_subaperture_prediction_identical_is_one_disjoint_is_zero
      - tests/unit/test_coherence_predictions.py::test_subaperture_prediction_uniform_overlap_fraction
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-17
- Parent IF: IF-08
- Goal: 단일 look 강도 자기공분산의 이론값 |R_h(Δ)|²를 계산한다
- I/O Contract:
    Input:
      - bandwidth_hz, f_c_hz: float64, Hz; incidence_rad: float64 ∈ (0, π/2)
      - antenna_length_m, processed_aperture_rad: float64 > 0
      - range_window, az_window: dict (IF-08 자체 정의)
      - spacing_m: tuple(Δ_ground_range, Δ_azimuth), m, > 0
      - lags_px: list[tuple[int, int]]
    Output:
      - rh2: ndarray float64, [n_lag], ∈ [0, 1]
- Algorithm Summary:
    SLC는 무작위 장에 PSF를 컨벌루션한 것이므로 장 자기상관은 |H(K)|²의 역변환입니다. 거리는 지상 파수 K = 4πf·sinθ/c에서 |W_r|², 방위는 K = 2k·sinψ에서 |H(ψ)|²(패턴 × 윈도우, 처리 개구 안)를 씁니다.
    R_h(Δ) = Σ|H(K)|²e^(jKΔ) / Σ|H(K)|²를 축마다 구하고 |R_h|² = |R_r·R_a|²입니다.
- Edge Cases:
    - 지연 (0, 0): 1
    - 간격 ≤ 0: EvaluationError(metric="autocovariance_prediction")
    - 균일 대역·균일 윈도우: 거리 축이 sinc²와 1e-6 이내로 일치(시험)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_coherence_predictions.py::test_autocovariance_prediction_uniform_band_is_sinc_squared
      - tests/unit/test_coherence_predictions.py::test_autocovariance_prediction_lag0_is_one
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-18
- Parent IF: IF-08
- Goal: 촬영 쌍 coherence를 기하·체적·SNR·시간 요인의 곱으로 예측한다
- I/O Contract:
    Input:
      - bandwidth_hz, f_c_hz: float64, Hz, > 0
      - slant_range_m: float64, m, > 0; look_rad, local_incidence_rad: float64 ∈ (0, π/2)
      - b_perp_m: float64, m, ≥ 0; d_n_m: float64, m, ≥ 0
      - snr_a, snr_b: float64, > 0 또는 inf
      - sigma_los_m: float64, m, ≥ 0
    Output:
      - pred: dict {geo, volume, snr, temporal, total: float64 ∈ [0, 1], k_z_rad_per_m: float64, critical_b_perp_m: float64, above_critical: bool}
- Algorithm Summary:
    γ_geo = max(0, 1 − f_c·B⊥/(R·tan θ_loc·B)), B⊥c = B·R·tan θ_loc/f_c, k_z = 4πB⊥/(λ·R·sin θ), γ_vol = |sinc(k_z·D_n/2)|(sinc x = sin x / x).
    γ_snr = 1/√((1 + 1/SNR_a)(1 + 1/SNR_b)), γ_tmp = exp(−½(4π/λ)²σ_LOS²), total은 네 요인의 곱입니다. P1-5 개정(2026-12-17): 체적 표적이 있는 영역은 γ_vol을 UF-08-40의 RVoG로 바꾸고 predicted.phase_center_height_m을 냅니다(μ는 영역의 지면 예측 σ⁰과 체적 예측 σ⁰로 구함). 체적이 없는 영역은 기존 미세 군집 식 그대로입니다.
- Edge Cases:
    - B⊥ ≥ B⊥c: geo = 0, above_critical = true(호출자가 BASELINE_ABOVE_CRITICAL 경고)
    - SNR = inf: snr = 1
    - 음수·비유한 입력: EvaluationError(metric="pair_prediction")
    - B⊥ = 0: k_z = 0, volume = 1
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_coherence_predictions.py::test_pair_prediction_geo_values_geom0
      - tests/unit/test_coherence_predictions.py::test_pair_prediction_volume_and_temporal_values
      - tests/unit/test_coherence_predictions.py::test_pair_prediction_above_critical_flag
      - tests/unit/test_coherence_predictions.py::test_pair_prediction_uses_rvog_for_volume_regions
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-19
- Parent IF: IF-08
- Goal: 미세 군집 고립 표적의 두 부개구 피크 상관을 예측한다
- I/O Contract:
    Input:
      - size_m: float64 [3], m, ≥ 0; axes: (u, v, n) float64 [3] ×3
      - wavelength_m: float64, m, > 0
      - los_center: float64 [3] 단위벡터(산란체 → 레이더, 개구 중심); u_along: float64 [3] 단위벡터
      - sub1, sub2: SubapertureSpec; antenna_length_m: float64; az_window: dict
    Output:
      - gamma_pred: float64, ∈ [0, 1]
- Algorithm Summary:
    ℓ(ψ)를 경사면에서 ψ만큼 돌린 시선으로 두면, 미세점의 위상이 독립이라 E[P₁P₂*] ∝ ∫∫H₁(ψ₁)H₂(ψ₂)·χ(Δq) dψ₁dψ₂이고 χ = Π_i sinc(Δq·a_i·D_i/2), Δq = 2k(ℓ(ψ₁) − ℓ(ψ₂))입니다.
    |γ| = |E[P₁P₂*]| / √(E|P₁|²·E|P₂|²)를 ψ 격자(≥ 512 × 512) 이중 적분으로 구합니다.
- Edge Cases:
    - D = 0: 1
    - 같은 부개구: 1
    - 비유한 입력: EvaluationError(metric="microcluster_prediction")
    - 몬테카를로 군집 모의(10⁴개)와 0.01 이내 일치: 시험으로 확인
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_coherence_predictions.py::test_microcluster_prediction_point_is_one
      - tests/unit/test_coherence_predictions.py::test_microcluster_prediction_matches_monte_carlo
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-20
- Parent IF: IF-08
- Goal: 3D 평면 면을 레이더 기하로 영상 격자에 투영해 마스크와 화소별 높이를 만든다
- I/O Contract:
    Input:
      - polygon_m: ndarray float64, m, [M, 3]
      - platform_pos_m: ndarray float64, m, [K, 3] (직선 궤적)
      - grid: x_m float64 [Nx], y_m float64 [Ny], z_m float64 스칼라
      - res_m: tuple(ρ_ground, ρ_az), m, > 0; inset_res: float64 ≥ 0 (기본 3)
    Output:
      - mask: ndarray bool, [Ny, Nx]
      - h_m: ndarray float64, m, [Ny, Nx] (마스크 밖 NaN)
- Algorithm Summary:
    위치에 직선 p(s) = p0 + s·û를 맞추고, 화소 g의 방위 좌표 s_g와 궤적선 거리 ρ_g를 구합니다. 면 위에서 같은 s_g·같은 ρ_g인 점(면과 원의 교점 중 g와 같은 쪽)을 찾아 다각형 안이면 마스크에 넣고 높이를 기록합니다.
    마스크를 축마다 ceil(inset·ρ/Δ) 화소만큼 침식합니다. 결상 사슬·IF-03 모듈을 import하지 않습니다.
- Edge Cases:
    - 직선 잔차 > 1 mm: EvaluationError(metric="face_projection", detail="trajectory not straight")
    - 교점 없음(면이 그 단면과 평행): 그 화소 제외
    - 마스크가 비어 있음: 빈 마스크 반환(호출자가 skipped 기록)
    - 동일 평면 오차 > 1 mm: EvaluationError(metric="face_projection")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_face_projection.py::test_horizontal_face_projects_to_itself
      - tests/unit/test_face_projection.py::test_tilted_face_layover_matches_range_geometry
      - tests/unit/test_face_projection.py::test_projection_inset_erodes_three_resolution_units
      - tests/unit/test_face_projection.py::test_projection_rejects_curved_track
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-21
- Parent IF: IF-08
- Goal: 독립 강도 표본을 K-분포에 적합하고 형상 모수를 모멘트로 추정한다
- I/O Contract:
    Input:
      - intensity: ndarray float64, [n], ≥ 0 (패치당 1개)
      - mean_pred: float64, > 0 (예측 평균 강도)
      - nu: float64, ∈ [0.5, 100] (설정 형상)
    Output:
      - fit: dict {ks_p: float64 ∈ [0, 1], nu_hat: float64 > 0 또는 inf, n: int, m1: float64 ≥ 0 (⟨I⟩), m2: float64 ≥ 0 (⟨I²⟩)}
- Algorithm Summary:
    K-분포 CDF F(I) = 1 − (2/Γ(ν))·x^(ν/2)·K_ν(2√x), x = νI/μ로 단일 표본 K-S 검정을 합니다(scipy.special.kve, 로그 영역 계산).
    ν̂ = 1/(⟨I²⟩/(2⟨I⟩²) − 1)입니다. m1·m2를 함께 내보내므로 독립 장면의 ν̂를 Σn·m / Σn으로 합칠 수 있습니다(Q-23).
- Edge Cases:
    - n < 2: EvaluationError(metric="k_distribution")
    - ⟨I²⟩/(2⟨I⟩²) − 1 ≤ 0: nu_hat = inf
    - ν = 100에서 수치 안정: kve로 오버플로 없이 계산(시험)
    - I = 0: F = 0
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_speckle_metrics.py::test_k_distribution_fit_accepts_simulated_k_samples
      - tests/unit/test_speckle_metrics.py::test_k_distribution_fit_rejects_exponential_when_nu_small
      - tests/unit/test_speckle_metrics.py::test_nu_moment_estimate_within_25pct
      - tests/unit/test_speckle_metrics.py::test_k_fit_moments_pool_to_the_whole_sample_nu_hat
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-22
- Parent IF: IF-08
- Goal: 간섭 위상의 높이 기울기를 위상 펼침 없이 추정한다
- I/O Contract:
    Input:
      - interferogram: ndarray complex128, [n] (s₁·s₂*)
      - h_m: ndarray float64, m, [n], 유한
      - k_z_hint: float64, rad/m, ≠ 0 (UF-08-18)
    Output:
      - fit: dict {slope_rad_per_m: float64, n_bins: int}
- Algorithm Summary:
    높이 구간 폭 Δh = π/(2|k_z_hint|)로 나누고 구간별 복소 합 c_b와 평균 높이 h̄_b를 구합니다. 인접한 두 구간이 모두 비어 있지 않을 때 기울기 = Σw·arg(c_(b+1)·conj(c_b)) / Σw·(h̄_(b+1) − h̄_b), w = |c_(b+1)||c_b|입니다(구현 반영 2026-12-05: 화소 행으로 양자화된 높이에서 Δh로 나누면 약 4% 치우침).
    참 기울기가 hint와 Δh 안에서 π 이내로 다르면 접힘 없이 맞습니다.
- Edge Cases:
    - 비어 있지 않은 구간 < 3: EvaluationError(metric="phase_height", detail="height range too small")
    - k_z_hint = 0: EvaluationError(metric="phase_height")
    - 빈 구간을 사이에 둔 쌍: 사용하지 않음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_speckle_metrics.py::test_phase_slope_recovers_kz_with_wrapping
      - tests/unit/test_speckle_metrics.py::test_phase_slope_rejects_flat_height
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-23
- Parent IF: IF-08
- Goal: 격자 절점 위 표적 위치의 복소 화소 값을 읽는다
- I/O Contract:
    Input:
      - slc: ndarray complex, [Ny, Nx] 또는 [L, Ny, Nx]
      - grid: x_m float64 [Nx], y_m float64 [Ny] (등간격)
      - positions_m: ndarray float64, m, [n, 3]
      - tol_frac: float64, 기본 1e-3 (간격 대비)
    Output:
      - values: ndarray complex128, [n] 또는 [L, n]
- Algorithm Summary:
    ix = round((x − x0)/Δx), iy = round((y − y0)/Δy)로 가장 가까운 절점을 찾고, 절점과의 차가 tol_frac·간격 이내이면 그 화소 값을 돌려줍니다.
- Edge Cases:
    - 격자 밖 표적: EvaluationError(metric="target_values", detail에 표적 번호)
    - 절점에서 벗어남: EvaluationError(metric="target_values", detail="off grid node")
    - n = 0: 빈 배열
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_speckle_metrics.py::test_target_values_read_on_node_pixels
      - tests/unit/test_speckle_metrics.py::test_target_values_reject_off_node
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-24
- Parent IF: IF-08
- Goal: 두 촬영 산출물의 영역별 coherence·위상을 측정하고 예측과 함께 pair_metrics.json으로 기록하는 쌍 평가 진입점을 제공한다
- I/O Contract:
    Input:
      - bundle_a, bundle_b: ProductBundle (slc 필수, 같은 격자)
      - scatterers_a, scatterers_b: Scatterers; platform_a, platform_b: PlatformState; config_a, config_b: ValidatedConfig
      - pair_spec: dict {regions: list[str], metrics ⊆ {coherence, phase_height}, snr: float | None}
      - out_dir: Path (쓰기 가능)
    Output:
      - pair_metrics_path: Path — {b_perp_m, critical_b_perp_m, k_z_rad_per_m, regions{id: CoherenceEstimate, predicted{geo, volume, snr, temporal, total}, phase_height_slope_rad_per_m?}, warnings}
- Algorithm Summary:
    두 격자(x, y, z)가 비트 단위로 같은지 확인합니다. 개구 중심에서 B⊥(LOS_a에 수직인 기선 성분), R, θ_loc를 구합니다.
    영역마다 UF-08-20 마스크(3 단위 안쪽)에서 UF-08-13으로 측정하고, TargetRecord의 microstructure.D_n·epoch_sigma_m(LOS 투영)·pair_spec.snr로 UF-08-18 예측을 붙입니다. phase_height면 UF-08-22로 기울기를 구합니다. 높이 폭이 3 구간 이상인 영역은 UF-08-22 기울기로 간섭 위상을 평탄화한 뒤 |γ|를 구하고 두 영상의 평균 전력을 함께 기록합니다(구현 반영 2026-12-05: 평탄화하지 않으면 지형 줄무늬가 합을 상쇄). P1-5 개정(2026-12-17): 체적 영역의 regions 항목에 phase_center_height_m(측정 = 평균 위상 / k_z)과 predicted.phase_center_height_m을 더합니다. 구현 반영(2026-12-17): 반향이 exp(−j4πR/λ)라 arg(s_a·s_b*)는 법선 n으로 h만큼 올라간 점에서 (4π/λ)·h·n·(l_a − l_b)(l = 점에서 안테나로 가는 단위 벡터)입니다. 그래서 측정은 평균 위상 / (s·k_z), s = sign(n·(l_a − l_b))이고 phase_per_height_sign = s를 함께 적습니다(b 궤적이 위로 옮겨진 REQ-017 방식에서 s = −1).
- Edge Cases:
    - 격자 불일치: EvaluationError(metric="pair", detail="grid mismatch")
    - 영역 id가 한쪽 장면에 없음: EvaluationError(metric="pair", detail="unknown region")
    - pair_metrics.json이 이미 있음: EvaluationError(metric="report", detail="exists")
    - B⊥ ≥ B⊥c: warnings에 BASELINE_ABOVE_CRITICAL, 예측 geo = 0
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/e2e/test_volume_insar_e2e.py::test_forest1_coherence_and_phase_centre_follow_rvog
      - tests/e2e/test_insar_pair_e2e.py::test_insar_pair_coherence_and_phase_slope
      - tests/integration/test_baseline_decorrelation_integration.py::test_baseline_coherence_matches_spectral_shift
      - tests/integration/test_baseline_decorrelation_integration.py::test_snr_coherence_half_at_unit_snr
      - tests/integration/test_temporal_decorrelation_integration.py::test_temporal_coherence_follows_los_displacement
      - tests/integration/test_temporal_decorrelation_integration.py::test_decorrelation_confined_to_displaced_face
      - tests/integration/test_microcluster_anisotropy_integration.py::test_height_spread_volume_decorrelation
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

### P1-2 추가 (2026-12-07)

> UF-08-25 ~ UF-08-29는 IF-03 모듈(유전율·프레넬·산란 모델·편파 기준)을 import하지 않습니다(import 그래프 검사). 계수표도 원문에서 따로 옮깁니다(P12-D8). 편파 기준 규약은 IF-03 §P1-2 추가 머리말과 같은 물리 정의(기저 변환)를 이 IF 안에서 다시 구현합니다.

- UF-ID: UF-08-25
- Parent IF: IF-08
- Goal: 사슬과 따로 옮긴 계수로 재질의 기준 복소 유전율과 원문 측정값을 낸다
- I/O Contract:
    Input:
      - material_spec: dict, UF-03-12와 같은 형식
      - f_c_hz: float64, Hz, [1e9, 12e9]
      - model: str, ∈ {hallikainen1985, klein_swift1977, meissner_wentz2004, itu_p2040_4, pec, user}. 예측(UF-08-12, UF-08-30)은 재질에서 정함: soil → hallikainen1985, water → klein_swift1977, concrete·asphalt → itu_p2040_4, metal → pec, eps 지정 → user. meissner_wentz2004는 REQ-026 물 대조 전용
    Output:
      - eps: complex128, ε′ − jε″ (Im ≤ 0) | "pec"
      - measured: complex128 | None, 원문이 그 조합(조직·m_v·주파수 또는 물 조건)의 측정값을 보고하면 그 값
      - source: str, 문헌·표 번호·쪽
- Algorithm Summary:
    hallikainen1985·klein_swift1977·itu_p2040_4는 UF-03-12와 같은 식을 이 모듈의 계수표(출처에서 따로 옮김, Q-28의 행 선택 포함)로 계산합니다. meissner_wentz2004는 물의 C·X 대역 대조 전용 이중 Debye식 ε = (ε_s − ε_1)/(1 + jf/f_1) + (ε_1 − ε_∞)/(1 + jf/f_2) + ε_∞ − jσ/(2πε0·f)입니다.
    측정값 표는 판정이 아니라 다항식 적합 잔차를 `evidence_pack/p1_scattering/dielectric/reference_values.json`에 기록하는 데만 씁니다.
- Edge Cases:
    - model과 재질이 맞지 않음(soil에 klein_swift1977 등): EvaluationError(metric="dielectric", detail="model not applicable")
    - 측정값이 없는 조합: measured = None(오류 아님)
    - 원문 대조(P1-A13) 전 계수: source에 "unvalidated"를 붙이고, 수락 판정 보고서에 그 사실을 기록
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_dielectric.py::test_reference_dielectric_reproduces_published_values
      - tests/unit/test_dielectric.py::test_reference_meissner_wentz_differs_from_klein_swift_within_10pct_c_x
      - tests/unit/test_dielectric.py::test_reference_dielectric_module_imports_no_chain_module
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-26
- Parent IF: IF-08
- Goal: 사슬과 독립인 식으로 국부 입사각별 채널 σ⁰와 동일 편파 위상을 예측한다
- I/O Contract:
    Input:
      - spec: ScatteringSpec
      - eps: complex128 | "pec" (UF-08-25)
      - k_rad_per_m: float64, rad/m
      - theta_loc: ndarray float64, rad, [n], ∈ [0, π/2)
    Output:
      - sigma0_hh, sigma0_vv, sigma0_hv: ndarray float64, 선형, [n], ≥ 0
      - rho: ndarray complex128, [n], |ρ| ≤ 1 (SPM은 R_s·R_p*/|R_s·R_p|, Oh는 rho_hhvv 또는 SPM 위상·크기 1)
- Algorithm Summary:
    프레넬 R_h·R_v, SPM 1차(gaussian·exponential, Bragg R_s·R_p, pec 극한), Oh 1992를 REQ-026·REQ-027 Constraints의 식 그대로 이 모듈에서 구현합니다. 동일 편파 위상은 arg ρ입니다.
- Edge Cases:
    - θ ∉ [0, π/2): EvaluationError(metric="surface_model", detail="incidence out of range")
    - Oh에 pec: EvaluationError(metric="surface_model", detail="oh requires dielectric soil")
    - n = 0: 빈 배열 반환
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_surface_scattering_models.py::test_reference_spm_pec_ratio_closed_form
      - tests/unit/test_surface_scattering_models.py::test_reference_oh_ratios_p_q_formula_values
      - tests/unit/test_surface_scattering_models.py::test_reference_surface_module_imports_no_chain_module
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-27
- Parent IF: IF-08
- Goal: 기울어진 면의 셀마다 레이더 기준 채널 σ⁰와 Lee 2000 편파 방위각을 서로 독립인 두 경로로 예측한다
- I/O Contract:
    Input:
      - normal: ndarray float64, [3], 단위벡터
      - cells_m: ndarray float64, m, [n, 3] ENU, 면 위 독립 셀 위치
      - p_center_m: ndarray float64, m, [3], 처리 개구 중심 플랫폼 위치
      - spec: ScatteringSpec; eps: complex128 | "pec"; k_rad_per_m: float64
    Output:
      - sigma0_radar: dict[str, ndarray float64 [n]], 키 hh·vv·hv, 선형 ≥ 0
      - theta_or_pred_rad: ndarray float64, rad, [n] (Lee 2000)
      - slopes: dict[str, ndarray float64 [n]], 키 omega·eta·phi, rad
- Algorithm Summary:
    경로 1(회전): 셀마다 los와 θ_loc를 구해 UF-08-26으로 국부 σ⁰·ρ를 얻고, 국부 공분산(⟨|hh|²⟩ = σ⁰_hh, ⟨|vv|²⟩ = σ⁰_vv, ⟨hh·vv*⟩ = ρ·√(σ⁰_hh·σ⁰_vv), ⟨|hv|²⟩ = σ⁰_hv, 교차 편파와 동일 편파 상관 0)을 S_radar = Q·S_loc·Qᵀ의 선형 사상으로 옮긴 기대 세기를 냅니다. Q는 IF-03 머리말의 기저 정의를 이 모듈에서 다시 계산합니다.
    경로 2(경사): â = k̂ × ẑ/|k̂ × ẑ|, r̂ = k̂의 수평 성분 단위벡터로 tan ω = −(n̂·â)/(n̂·ẑ), tan η = −(n̂·r̂)/(n̂·ẑ), φ = arccos(ẑ·los)를 구해 θ_or = atan2(tan ω, −tan η·cos φ + sin φ)입니다. 두 경로는 회전 행렬과 경사 공식을 공유하지 않습니다.
- Edge Cases:
    - n̂·ẑ ≤ 1e-6(수직·뒤집힌 면): 경사 정의 불가, theta_or_pred_rad = NaN이고 호출자가 orientation을 skipped(reason="vertical face")로 기록
    - 셀이 등진 면(n̂·los ≤ 0): 그 셀은 NaN, 호출자가 표본에서 뺌
    - n = 0: 빈 배열 반환
    - 예측과 추정량의 비교: theta_or_pred_rad는 atan2 원값 (−π, π]으로 내고, 비교하는 호출자(UF-08-30)가 추정량과 같이 π/2 주기로 (−π/4, π/4]에 접어 비교함. 분모 −tan η·cos φ + sin φ ≤ 0은 레이더 쪽 경사가 look각 이상인 면(layover)이며 같은 접기 규칙으로 처리
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_polarization_basis.py::test_reference_lee_formula_14p0_and_27p2_at_look_45
      - tests/unit/test_polarization_basis.py::test_reference_estimator_on_rotated_matrix_equals_lee_signed
      - tests/unit/test_polarization_basis.py::test_reference_rotated_expected_power_conserves_span
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-28
- Parent IF: IF-08
- Goal: 같은 셀들의 HH·HV·VV 복소값에서 원편파 상관으로 편파 방위각을 추정한다
- I/O Contract:
    Input:
      - s_hh, s_hv, s_vv: ndarray complex64 | complex128, [n], 같은 셀 순서 (HV·VH가 모두 있으면 호출자가 s_hv = (s_hv + s_vh)/2로 넘김)
    Output:
      - theta_or_rad: float64, rad, ∈ (−π/4, π/4] | NaN
      - n: int, 사용한 셀 수
- Algorithm Summary:
    s_RR = (s_hh − s_vv + 2j·s_hv)/2, s_LL = (s_vv − s_hh + 2j·s_hv)/2, θ̂ = ¼[arg⟨s_RR·s_LL*⟩ + π]이고 θ̂ > π/4이면 θ̂ − π/2로 접습니다(Lee 외 2002, P1-A13 확인 대상). 평균 ⟨·⟩는 complex128 누적입니다. IF-03 머리말 규약에서 S = Q(θ)·diag(a, b)·Q(θ)ᵀ(a ≠ b)에 대해 θ를 부호까지 돌려줍니다.
- Edge Cases:
    - n = 0: EvaluationError(metric="orientation", detail="no cells")
    - |⟨s_RR·s_LL*⟩| = 0(s_hh = s_vv이고 s_hv = 0, 방위각 정의 불가): NaN 반환, 호출자가 skipped(reason="degenerate circular correlation")
    - 입력 길이 불일치·비유한: EvaluationError(metric="orientation", detail="input mismatch")
    - θ = π/4 정확히: 접지 않음(구간 끝 포함, 시험으로 고정)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_polarization_basis.py::test_estimator_recovers_signed_rotation_angle
      - tests/unit/test_polarization_basis.py::test_estimator_fold_boundary_at_pi_over_4
      - tests/unit/test_polarization_basis.py::test_estimator_degenerate_and_empty_inputs
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-29
- Parent IF: IF-08
- Goal: 채널 복소값에서 Pauli 홀수·짝수·교차 성분 세기를 계산한다
- I/O Contract:
    Input:
      - s_hh, s_hv, s_vv: ndarray complex64 | complex128, [n]
    Output:
      - odd: ndarray float64, [n], = |s_hh + s_vv|²
      - even: ndarray float64, [n], = |s_hh − s_vv|²
      - cross: ndarray float64, [n], = 4|s_hv|²
- Algorithm Summary:
    complex128로 올려 세 성분을 원소별로 계산합니다. 정준 표적 피크(n = 1)와 분포면 독립 셀 평균 모두에 씁니다.
- Edge Cases:
    - 입력 길이 불일치·비유한: EvaluationError(metric="pauli", detail="input mismatch")
    - n = 0: 빈 배열 세 개 반환
    - s_hh = s_vv(삼면각 이론값): even = 0 정확히
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_scattering_matrix.py::test_pauli_components_trihedral_dihedral_and_cross
      - tests/unit/test_scattering_matrix.py::test_pauli_components_reject_length_mismatch
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-30
- Parent IF: IF-08
- Goal: 같은 장면의 채널 실행 묶음에서 편파 지표와 독립 예측을 계산해 pol_metrics.json을 기록하는 공개 진입점을 제공한다
- I/O Contract:
    Input:
      - pol_set: PolarimetricSet (bundles·scatterers·validated_config는 채널별 dict, platform_state, 채널 2 ~ 4개)
      - pol_spec: dict, {regions: list[target_id], targets: list[target_id], metrics ⊆ {channel_ratio, copol_coherence, cross_coherence, canonical, pauli, orientation}, noise_region: (x_m, y_m 범위) | None}
      - output_dir: pathlib.Path
    Output:
      - pol_metrics_path: pathlib.Path, pol_metrics.json(if_list.md IF-08 Output Contract 2026-12-07 스키마: channels, regions, targets, noise_region, skipped)
- Algorithm Summary:
    먼저 채널별 validated_config에서 radar.polarization을 뺀 config_hash, BPGrid, platform_state가 모두 같은지 확인합니다. 영역은 UF-08-20(기울어진 면) 또는 분포면 마스크 안 독립 셀에서 채널 σ⁰·비, UF-08-13 HH-VV·HH-HV 상관, UF-08-28 방위각, UF-08-29 Pauli 평균을 구하고, 예측은 UF-08-25(재질에서 정한 model) → 26 → 27이고, 방위각 예측은 추정량과 같이 π/2 주기로 (−π/4, π/4]에 접어 비교합니다.
    표적은 UF-08-05 칩 보간 복소 피크(P1-1 구현에서 고침: 모든 채널을 가장 강한 채널의 피크 창에서 읽음. 전에는 채널마다 자기 피크 창을 잘라 한 화소 어긋날 수 있었음)로 채널 비·위상차·Pauli를 구하고, noise_region은 HV·VH SLC의 UF-08-13 상관입니다. 필요한 채널·산출물이 없는 지표는 skipped에 사유를 남기고 계속합니다.
    P1-1 개정(2026-12-10): HH·VV 묶음이면 이중 반사 선 영역(UF-08-35 line_pixels, HH 기준)의 에너지 비와 에너지 가중 arg⟨s_hh·s_vv*⟩, 메시 정준 표적 피크의 채널 비·위상을 예측(UF-08-34, BSA 행렬)과 함께 pol_metrics.json의 double_bounce·targets에 적습니다. P1-5 개정(2026-12-17): 체적 표적 영역의 predicted_ratio_db(hv_vv −4.77 dB, hh_vv 0 dB)와 copol의 predicted abs_gamma 1/3을 더합니다. 3-Gate(2026-12-18): 체적 영역의 예측은 지면 항을 넣습니다: predicted_ratio_db는 (w·V + τ²σ⁰_g,pq)/(V + τ²σ⁰_g,vv), predicted_copol.abs_rho = (V/3 + τ²√(σ⁰_g,hh σ⁰_g,vv))/√(S_hh S_vv)입니다(V는 체적 항, S는 채널 합). 지면이 어두우면 −4.77 dB, 1/3이 됩니다.
- Edge Cases:
    - 묶음의 config(polarization 외)·격자·궤적이 다름: EvaluationError(metric="polarimetric", detail="set mismatch")
    - 같은 채널이 두 번: EvaluationError(metric="polarimetric", detail="duplicate channel")
    - orientation인데 HH·VV·(HV 또는 VH) 중 하나라도 없음, copol인데 HH 또는 VV 없음: 해당 지표 skipped(reason="channel <x> missing")
    - 독립 셀 < 1000: 해당 영역 지표 skipped(수락 시험은 셀 수를 따로 확인)
    - pol_metrics.json이 이미 있음: EvaluationError(metric="report", detail="exists")
    - 채널 피크 세기가 0(예: 잡음 off의 이면각 ψ = 0 HV): ratio_db = null, zero_peak = true로 기록(JSON에 −∞를 쓰지 않음). 수락 시험은 zero_peak를 "≤ −40 dB" 통과로 판정
    - (P1-1) HH·VV 중 하나가 없음: double_bounce를 skipped에 기록
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/integration/test_volume_polarimetry_integration.py::test_forest0_cross_pol_ratio_and_copol_coherence
      - tests/unit/test_raytracing_metrics.py::test_polarimetric_double_bounce_needs_both_channels
      - tests/integration/test_polarimetric_coherence_integration.py::test_spm_hh_vv_coherence_and_copol_phase
      - tests/integration/test_polarimetric_coherence_integration.py::test_oh_hh_hv_decorrelated_and_rho_half
      - tests/integration/test_polarimetric_coherence_integration.py::test_hv_vh_bit_identical_without_noise_decorrelated_with_noise
      - tests/integration/test_canonical_polarimetry_integration.py::test_trihedral_and_dihedral_channel_ratios_and_phases
      - tests/integration/test_canonical_polarimetry_integration.py::test_point_target_user_matrix_ratios_and_phases
      - tests/e2e/test_quad_pol_scene_e2e.py::test_quad_pol_scene_pauli_separation
      - tests/integration/test_orientation_angle_integration.py::test_orientation_angle_vs_lee_and_hv_ratio
      - tests/integration/test_orientation_angle_integration.py::test_tilted_face_vv_beta0_vs_rotated_prediction
      - tests/integration/test_orientation_angle_integration.py::test_flat_face_no_cross_pol_and_zero_orientation
      - tests/integration/test_eval_skipped_reasons_integration.py::test_polarimetric_set_mismatch_and_missing_channel_skips
      - tests/integration/test_double_bounce_integration.py::test_double_bounce_line_matches_prediction
      - tests/integration/test_mesh_canonical_rcs_integration.py::test_mesh_canonical_targets_match_predictions
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

### P1-1 추가 (2026-12-10)

- UF-ID: UF-08-31
- Parent IF: IF-08
- Goal: 상자 건물이 영상에 만드는 그림자와 layover 구간을 해석식으로 예측한다
- I/O Contract:
    Input:
      - y_front, y_back: float64, m, 지거리 축(레이더 쪽 +) 좌표, y_back < y_front
      - height_m: float64, m, > 0; incidence_rad: float64, rad, ∈ (0, π/2), 개구 중심
    Output:
      - dark_m: tuple[float64, float64], m, = (y_back − h·tan θ_i, y_front)
      - layover_m: tuple[float64, float64], m, = (y_front, y_front + h·cot θ_i)
- Algorithm Summary:
    수평 지면 격자에 결상한 좌표입니다. 먼 끝은 지붕 뒷모서리의 그림자 끝, 가까운 끝은 앞벽 밑선입니다(REQ-032). 지거리 축은 격자 중심에서 개구 중심 레이더 쪽을 향한 수평 단위벡터이고, GEOM0에서는 +y입니다.
- Edge Cases:
    - BOX0(y ∈ [−5, 5], h 10 m, 45°): dark = (−15, 5), layover = (5, 15)
    - height_m ≤ 0, 입사각 범위 밖: EvaluationError(metric="shadow")
    - 벽이 지거리 축과 나란하지 않은 건물(요 각 > 1°): 호출자가 skipped 처리
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_raytracing_predictions.py::test_shadow_interval_for_box0
      - tests/unit/test_raytracing_predictions.py::test_shadow_interval_scales_with_incidence
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-32
- Parent IF: IF-08
- Goal: 영상의 거리 단면에서 그림자 양 끝과 깊이를 잰다
- I/O Contract:
    Input:
      - beta0_db: ndarray float32, dB, [Ny, Nx]; grid: BPGrid
      - x_span_m: tuple[float64, float64], m, 건물 방위 구간
      - dark_m, layover_m: tuple[float64, float64], m, UF-08-31 출력
      - ground_res_m: float64, m, > 0
      - reference_beta0_db: ndarray float32, dB, [Ny, Nx] | None, 건물 없는 장면
    Output:
      - measured_dark_m: tuple[float64, float64], m
      - depth_db: float64, dB, 바깥 지면 평균 − 어두운 구간 평균
      - outside_delta_db: float64, dB | None, 바깥 지면의 건물 없는 장면 대비 차
- Algorithm Summary:
    방위 가운데 60 %의 β⁰(선형)를 평균해 거리 단면을 만듭니다. 바깥 지면은 어두운·layover 구간에서 4셀 넘게 떨어진 곳, 어두운 구간 평균은 예측 구간의 양 끝 2셀을 뺀 곳입니다. 끝은 밝은 쪽 평균보다 6 dB 낮은 위치(먼 끝은 바깥 지면 평균, 가까운 끝은 layover 구간 평균 기준, 그림자 한가운데에서 바깥으로 훑어 처음 만나는 곳)이고, 예측 끝 ±5 m 안에서 선형 보간으로 찾습니다(Q-37에서 dB 중간값을 대신함).
- Edge Cases:
    - 그 값을 지나는 곳이 없음: EvaluationError가 아니라 skipped(reason="no shadow edge")
    - 어두운 구간이 4셀 이하: skipped(reason="shadow too short")
    - 바깥 지면 화소 없음: skipped(reason="no ground outside")
    - reference_beta0_db = None: outside_delta_db = None
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_raytracing_metrics.py::test_shadow_edges_on_synthetic_profile
      - tests/unit/test_raytracing_metrics.py::test_shadow_edge_is_6_db_below_the_bright_side
      - tests/unit/test_raytracing_metrics.py::test_shadow_depth_and_outside_delta
      - tests/unit/test_raytracing_metrics.py::test_shadow_skipped_when_edge_missing
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-33
- Parent IF: IF-08
- Goal: SPM 면의 쌍정 산란 진폭을 사슬과 따로 구현해 예측한다
- I/O Contract:
    Input:
      - spec: ScatteringSpec; eps: complex128 | "pec"(UF-08-25); k_rad_per_m: float64, rad/m
      - normal: ndarray float64, [3]; k_in, k_out: ndarray float64, [n, 3], 단위벡터
    Output:
      - f: ndarray complex128, [n, 2, 2], 행 (h_s, v_s)·열 (h_i, v_i)
      - h_i, v_i, h_s, v_s: ndarray float64, [n, 3]
- Algorithm Summary:
    UF-03-23을 import하지 않고, 닫힌 식 대신 1차 섭동의 경계조건 4 × 4 선형계를 점마다 풉니다(evidence_pack/p1_raytracing/source_check/scripts/bistatic_spm_check.py와 같은 방법). 같은 식을 두 번 옮기는 것보다 옮김 오류를 잘 잡습니다. σ⁰ 정규화는 16π k⁴ cos²θ_i cos²θ_s|α|²S(q)입니다.
- Edge Cases:
    - 단상 극한의 σ⁰_hh·σ⁰_vv가 UF-08-26 SPM과 같음(상대 차 ≤ 1e-9)
    - 수직 입사(접선 성분 < 1e-9): 접선 방향을 1e-9로 살짝 기울여 풂
    - 가려진 쪽: f = 0
    - 사슬 모듈 import 금지(import 그래프 검사 대상)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_raytracing_predictions.py::test_bistatic_prediction_backscatter_limit
      - tests/unit/test_raytracing_predictions.py::test_bistatic_prediction_matches_chain_formula
      - tests/unit/test_raytracing_predictions.py::test_bistatic_prediction_imports_no_chain_module
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-34
- Parent IF: IF-08
- Goal: 지면-벽 이중 반사 선의 위치·에너지·편파 특성을 독립 해석식으로 예측한다
- I/O Contract:
    Input:
      - box: dict, 앞벽 밑선 양 끝 m, 벽 길이 L m, 높이 h m; ground·wall: {scattering, material | sigma0_db}
      - platform_state: PlatformState, 처리 개구 펄스; az_window: WindowSpec; channel: str
      - scatterers: Scatterers(IF-03, 등가 산란체 행 없음)
      - raytracing: dict, metadata.raytracing(max_order, update, block_center_pulses)
    Output:
      - line_m: float64, m, 앞벽 밑선의 지거리 좌표
      - energy_m2: dict[{coherent, incoherent, single, total}, float64], m²
      - families: dict[str, float64], (경로, 블록) 쌍의 Σ|a|², m²
      - hh_vv_db: float64, dB; phase_hhvv_deg: float64, deg, coherent 성분
- Algorithm Summary:
    ① coherent = 16π·sin²θ_i·L²h²|Γ_g·Γ_w|²/λ² × F(h) × ⟨sinc²(kL sin φ_k)⟩입니다(45°에서 8π). ⟨·⟩는 처리 개구 펄스의 방위 창·양방향 안테나 이득의 제곱 가중 평균(안테나 이득은 구현에서 더함: 긴 벽은 이득이 가장 큰 방향에서만 되돌아와 URBAN0에서 1.3 dB 차이가 났음), F(h) = |∫₀¹exp(j c t²)dt|², c = k h² sin²θ_i/R입니다(1,000구간 사다리꼴). Γ는 UF-08-26의 프레넬 × exp(−2(ks cos θ)²)이고, 지면은 θ_i, 벽은 π/2 − θ_i에서 구합니다. HH−VV 위상은 arg(Γ_gh Γ_wh·conj(Γ_gv Γ_wv)) + 180°입니다.
    ② families는 부산란체마다 블록 중심 기하로 구합니다. 지면 반사 → 벽: 벽 점의 거울상 광선이 지면 다각형 안에 닿으면, 벽 반사 → 지면: 지면 점의 거울상 광선이 벽의 높이·길이 안에 닿으면 경로가 있습니다. 진폭은 UF-08-33과 Γ로 UF-10-09와 같은 정의(상호 쌍 합)를 따로 구현합니다. incoherent = families 합 ÷ 블록 수입니다(같은 점이 모든 블록에서 같은 위상으로 더해지므로).
    ③ single은 선 영역(앞벽 밑선 ±2 지거리 셀)에 결상되는(y + z·cot θ_i) 지면·벽 부산란체의 σ_i·σ⁰ 합입니다. 같은 건물의 다른 면(옆벽·지붕)도 보이는 개구 비율로 가중해 더합니다(구현에서 더함). max_order = 1이면 ①·②는 0입니다.
- Edge Cases:
    - 지면이 sigma0_db: ① = 0, 지면 반사 가족 = 0
    - 지면·벽이 모두 sigma0_db: ①·② = 0
    - update = pulse: families = None(블록 단위 정의라 비교하지 않음)
    - HV·VH 채널: coherent = 0(수평 지면·수직 벽), hh_vv_db = None
    - 경사 지면·요 각 > 1°인 벽·상자가 아닌 건물, Oh 지면·벽(쌍정 예측식 없음): EvaluationError가 아니라 skipped(reason="prediction premise")
    - 사슬 모듈 import 금지(import 그래프 검사 대상)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_raytracing_predictions.py::test_coherent_energy_matches_direct_path_sum
      - tests/unit/test_raytracing_predictions.py::test_near_field_loss_for_tall_wall
      - tests/unit/test_raytracing_predictions.py::test_family_prediction_zero_without_reflector
      - tests/unit/test_raytracing_predictions.py::test_copol_phase_is_180_for_pec
      - tests/unit/test_raytracing_predictions.py::test_bistatic_prediction_imports_no_chain_module
      - tests/unit/test_raytracing_metrics.py::test_cross_pol_run_has_no_copol_prediction
      - tests/unit/test_raytracing_metrics.py::test_double_bounce_with_oh_wall_is_skipped_not_raised
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-35
- Parent IF: IF-08
- Goal: 영상에서 이중 반사 선의 위치·길이·적분 에너지를 잰다
- I/O Contract:
    Input:
      - sigma0_db: ndarray float32, dB, [Ny, Nx]; grid: BPGrid
      - line_m: float64, m, 예측 지거리; x_span_m: tuple[float64, float64], m, 벽 방위 구간
      - ground_res_m, az_res_m: float64, m, > 0
    Output:
      - measured_line_m: float64, m
      - length_m: float64, m, −6 dB 길이
      - energy_m2: float64, m²
      - line_pixels: ndarray bool, [Ny, Nx], 선 영역
- Algorithm Summary:
    거리 단면은 방위 가운데 60 %의 선형 평균이고, 예측 ±3셀 안의 최대 화소와 이웃 둘에 포물선을 맞춰 위치를 냅니다. 방위 단면은 거리 ±2셀을 더하고 3셀 이동 평균한 값이며, 가운데 60 % 평균의 1/4(−6 dB) 이상이 이어지는 가장 긴 구간이 길이입니다.
    선 영역은 방위 [−L/2 − 2Δaz, L/2 + 2Δaz], 거리 예측 ±2셀이고, energy = Σσ⁰·A_pix입니다(UF-08-08과 같은 정규화, 배경은 빼지 않음: 예측 ③이 배경 몫).
- Edge Cases:
    - 선 영역이 격자 밖: skipped(reason="line outside grid")
    - 최대가 탐색 구간 끝: skipped(reason="no line peak")
    - −200 dB 하한 화소: 선형 1e-20으로 취급
    - 잡음 on: energy에 잡음 몫이 포함되므로 detail에 noise_enabled 기록
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_raytracing_metrics.py::test_line_position_and_length_on_synthetic_line
      - tests/unit/test_raytracing_metrics.py::test_line_energy_matches_point_rcs_normalisation
      - tests/unit/test_raytracing_metrics.py::test_line_skipped_when_outside_grid
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-36
- Parent IF: IF-08
- Goal: 메시 정준 표적(평판·이면각·삼면각)의 영상 RCS를 해석식과 개구 패턴으로 예측한다
- I/O Contract:
    Input:
      - shape: str, ∈ {plate, dihedral, trihedral}; dims_m: tuple[float64, ...], m; wavelength_m: float64, m
      - psi_rad: float64, rad, 처리 개구; az_window: dict(방위 창과 안테나 길이/λ)(구현에서 펄스 표본 대신 해석 개구를 씀); 삼면각 축 판정은 호출자(_mesh_rcs)가 메시와 궤적으로 함
      - eps: complex128 | "pec", 평판 재질
    Output:
      - rcs_m2: float64, m²
      - pattern_loss_db: float64, dB, ≤ 0
- Algorithm Summary:
    평판 4πa²b²/λ², 이면각 8πa²b²/λ², 삼면각 4πa⁴/(3λ²)에 개구 손실 ⟨sinc²(k a sin φ_k)⟩을 곱합니다(a = 방위 변, 삼면각은 손실 없음). φ_k는 펄스 시선과 개구 중심 시선의 방위각, ⟨·⟩는 방위 창·양방향 안테나 이득의 제곱 가중 평균입니다. 유전체 평판은 |R(0)|²을 더 곱합니다. UF-03-01을 import하지 않습니다.
- Edge Cases:
    - X 대역 1 m 평판, aperture_fraction 0.25: pattern_loss_db ∈ (−0.71, 0)
    - 미지원 shape: EvaluationError(metric="mesh_rcs")
    - 삼면각 축이 시선에서 5° 넘게 벗어남: skipped(reason="trihedral not facing radar")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_raytracing_predictions.py::test_plate_prediction_with_aperture_loss
      - tests/unit/test_raytracing_predictions.py::test_dihedral_and_trihedral_predictions
      - tests/unit/test_raytracing_predictions.py::test_dielectric_plate_prediction
      - tests/unit/test_raytracing_metrics.py::test_trihedral_turned_away_from_the_radar_is_skipped
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-37
- Parent IF: IF-08
- Goal: 블록 단위 실행과 펄스 단위 실행의 차이를 정량해 기본 블록 크기를 판정한다
- I/O Contract:
    Input:
      - pulse_bundle: ProductBundle(update = pulse); block_bundles: dict[float64 deg, ProductBundle]
      - validated_configs: 각 실행의 ValidatedConfig
      - block_spec: dict, {stage_s: dict[float64, float64] s, pulse_stage_s: float64 s, default_block_deg: float64 deg}
    Output:
      - block_error.json: {candidates: [{block_deg, diff_energy_db, shadow_edge_shift_cells, line_shift_cells, scene_stage_s}], pulse_scene_stage_s, default_block_deg, default_passes bool, next_larger_violates bool | null}
- Algorithm Summary:
    차 에너지는 Σ|SLC_b − SLC_p|²/Σ|SLC_p|²(dB), 경계·선 위치는 UF-08-32·35로 각각 재서 뺀 값(셀)입니다. 그림자 경계는 block_spec.shadow_bundles(같은 장면의 max_order 1 실행)가 있으면 거기서 잽니다(Q-37: 이중 반사 선의 사이드로브가 그림자를 덮음). 그 실행들의 차 에너지도 참고로 적습니다. 통과 기준은 −30 dB 이하와 0.1셀 이하입니다(REQ-035).
    next_larger_violates는 후보 목록에서 기본값 바로 위 크기의 판정이고, 그런 후보가 없으면(기본값이 최대이거나 처리 개구를 넘음) null입니다.
- Edge Cases:
    - 격자나 scene.targets가 다름: EvaluationError(metric="block_update", detail="grid mismatch" | "scene mismatch")
    - pulse 실행의 SLC가 모두 0: EvaluationError(metric="block_update", detail="empty reference")
    - 그림자·선 지표가 skipped인 표적: 그 칸은 null이고 차 에너지로만 판정
    - 두 SLC가 비트 동일: diff_energy_db = −inf 대신 −400으로 기록
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/unit/test_raytracing_metrics.py::test_block_update_refuses_bad_references
      - tests/integration/test_block_vs_pulse_integration.py::test_default_block_within_tolerance_of_pulse_update
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


### P1-4 추가 (2026-12-14)

- UF-ID: UF-08-38
- Parent IF: IF-08
- Goal: 정답 지도의 그림자 화소와 지면 화소에서 모의 영상 β⁰를 비교해 그림자 깊이를 잰다
- I/O Contract:
    Input:
      - beta0_db: ndarray float32, dB, [Ny, Nx]
      - truth_shadow, truth_layover, truth_material: ndarray uint8, [Ny, Nx]; truth_building: ndarray int32, [Ny, Nx]
      - x_m [Nx], y_m [Ny]: BPGrid의 등간격 축(ENU)
      - az_dir: 수평 궤적 방향 (x, y), 기본 (1, 0) = x가 방위 (3-Gate 2026-12-16)
      - ground_res_m, az_res_m: float64, m, > 0 (지거리·방위 해상도 단위)
      - windows: (range_window, az_window) 각 {kind ∈ {uniform, hamming, taylor}, nbar, sll_db} | None, 처리 창. 주면 부엽 보호를 켬(2026-12-16 개정, Q-47)
      - leakage_beta0_db: ndarray float32, dB, [Ny, Nx] | None, 누설과 그 기준 지면 평균을 잴 영상(기본 beta0_db)(2026-12-16 개정, Q-47)
    Output:
      - consistency: dict {shadow_mean_db float64 dB, ground_mean_db float64 dB, depth_db float64 dB = ground − shadow, n_shadow_pixels int, n_ground_pixels int, n_shadow_sidelobe_excluded int ≥ 0}
- Algorithm Summary:
    그림자 마스크 = (shadow = 1) ∧ (layover = 0) ∧ (building = 0), 지면 마스크 = (material = 1) ∧ (shadow = 0) ∧ (layover = 0)입니다. 각 마스크를 방위 2·az_res_m × 거리 2·ground_res_m 직사각형을 x·y축에 투영한 반폭(x: ⌈2·(az_res·|a_x| + ground_res·|a_y|)/Δx⌉, y: ⌈2·(az_res·|a_y| + ground_res·|a_x|)/Δy⌉ 화소, a = az_dir 단위)의 직사각 구조 요소로 침식합니다(진행 방향 0°면 x 방위, y 거리. (3-Gate 2026-12-16))(scipy.ndimage.binary_erosion, 격자 밖은 마스크 밖으로 봄).
    부엽 보호(2026-12-16 개정, Q-47): windows를 주면, leakage_beta0_db(기본 beta0_db)의 선형 세기를 두 창 점 응답 부엽 포락선의 곱(방위·거리 축은 az_dir 기준, 두 축 모두 주엽 안인 곳은 0)으로 FFT 합성곱하고, 점 표적 영상이 자기 부엽을 예측하도록 Δx·Δy/(ρ_a·ρ_g·∫I_a·∫I_g)를 곱해 누설 지도를 만듭니다. 포락선은 IF-08 자체 창(oracles.window_psf)의 세기를 ±0.5 셀 최댓값으로 덮고, 32 셀 밖은 C/u²로 잇습니다. 누설이 그 영상의 지면 평균보다 10 dB(GUARD_DB) 넘게 낮은 그림자 화소만 남기고, 뺀 화소 수를 n_shadow_sidelobe_excluded로 씁니다(windows가 없으면 0).
    남은 화소의 β⁰를 선형으로 평균해 dB로 냅니다(−200 dB 하한 화소는 1e-20). IF-12 모듈을 import하지 않고 산출물 배열만 씁니다.
- Edge Cases:
    - 침식 뒤 그림자나 지면 화소가 0개: Skipped(reason="no shadow pixels" | "no ground pixels")
    - 지도와 β⁰의 크기가 다름: EvaluationError(metric="truth_consistency", detail="shape mismatch")
    - 격자 간격이 해상도보다 커서 반폭이 0화소: 반폭 1화소로 올림
    - 모든 β⁰가 −200 dB 하한: 평균 −200 dB, 오류 아님
    - 부엽 보호 뒤 그림자 화소 0개: Skipped(reason="shadow covered by sidelobes of brighter scatterers")(2026-12-16 개정, Q-47)
    - leakage_beta0_db의 크기가 다름: EvaluationError(metric="truth_consistency", detail="leakage image shape mismatch")(2026-12-16 개정, Q-47)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_truth_consistency.py::test_masks_are_eroded_by_resolution_cells_per_direction
      - tests/unit/test_truth_consistency.py::test_depth_on_synthetic_maps
      - tests/unit/test_truth_consistency.py::test_skipped_without_pixels_and_shape_mismatch
      - tests/unit/test_truth_consistency.py::test_truth_consistency_imports_no_truth_map_module
      - tests/unit/test_truth_consistency.py::test_erosion_follows_track_heading
      - tests/unit/test_truth_consistency.py::test_sidelobe_guard_predicts_a_point_targets_own_sidelobes
      - tests/unit/test_truth_consistency.py::test_sidelobe_guard_leaves_out_shadow_at_the_range_of_a_bright_line
      - tests/unit/test_truth_consistency.py::test_sidelobe_guard_skips_when_every_shadow_pixel_is_covered
      - tests/unit/test_truth_consistency.py::test_sidelobe_guard_from_another_image_keeps_its_pixels
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


### P1-5 추가 (2026-12-17)

- UF-ID: UF-08-39
- Parent IF: IF-08
- Goal: 경사 체적식으로 식생 체적의 채널 σ⁰를 사슬과 독립적으로 예측한다
- I/O Contract:
    Input:
      - h_v: float64 [n] m > 0
      - kappa_np_per_m: float64 > 0
      - gamma0_v: float64 선형
      - channel: str ∈ {HH, HV, VH, VV}
      - theta_n, alpha, alpha_r, theta_i: float64 [n] rad(국부 입사각, 경사, 그 거리 방향 성분, 영상 격자 입사각)
      - sigma0_ground: float64 [n] 선형 ≥ 0
    Output:
      - sigma0_img: float64 [n] 선형(σ⁰ 산출물 기준)
      - tau2: float64 [n] ∈ (0, 1]
- Algorithm Summary:
    τ² = exp(−2κ h_v cos α / cos θ_n), σ⁰_h = γ⁰_v·w·(cos θ_n / cos α)·(1 − τ²) + τ²·σ⁰_ground(w = 1, HV·VH 1/3), F = sin θ_i cos α_r / sin(θ_i − α_r), σ⁰_img = σ⁰_h·F. IF-03을 import하지 않습니다.
    3-Gate(2026-12-18): 오류 형식은 EvaluationError입니다.
- Edge Cases:
    - θ_n ≥ π/2 또는 θ_i − α_r ≤ 0(등진 면·접힘): 그 원소는 NaN(측정에서 뺌)
    - n = 0: 빈 배열 둘
    - α = 0이면 수평 식 γ⁰_v·w·cos θ·(1 − τ²) + τ²σ⁰_g와 상대 오차 1e-12
    - shape 불일치: ValueError
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_volume_predictions.py::test_flat_volume_prediction_matches_water_cloud_form
      - tests/unit/test_volume_predictions.py::test_sloped_volume_prediction_reduces_to_flat
      - tests/unit/test_volume_predictions.py::test_volume_prediction_matches_monte_carlo_layer
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-40
- Parent IF: IF-08
- Goal: RVoG 모델로 식생 체적의 간섭 결맞음과 위상 중심 높이를 예측한다
- I/O Contract:
    Input:
      - h_v: float64 m > 0
      - kappa_np_per_m: float64 ≥ 0
      - theta_n, alpha: float64 rad
      - k_z: float64 rad/m ≥ 0
      - mu: float64 ≥ 0
    Output:
      - gamma: complex128(|γ| ≤ 1)
      - phase_center_height_m: float64(k_z = 0이면 NaN)
- Algorithm Summary:
    a = 2κ cos α / cos θ_n. γ_v = a(e^{(a + i k_z) h_v} − 1) / ((a + i k_z)(e^{a h_v} − 1)), a = 0이면 (e^{i k_z h_v} − 1)/(i k_z h_v), k_z = 0이면 1. γ = (γ_v + μ)/(1 + μ), h_c = arg γ / k_z. 기선 탈상관은 UF-08-18이 곱합니다.
    3-Gate(2026-12-18): 오류 형식은 EvaluationError입니다. 닫힌 식은 expm1로 계산해 κ가 아주 작아도(10⁻¹⁴ Np/m) 수치 적분과 10⁻⁹ 안에서 맞습니다.
- Edge Cases:
    - k_z = 0: γ = 1, h_c = NaN
    - κ = 0: 균일 층 극한(sinc 꼴)과 1e-12 안에서 같음
    - a·h_v가 커서 e^{a h_v}가 넘침(> 700): 분자·분모를 e^{a h_v}로 나눈 꼴로 계산
    - 음수 입력·비유한: ValueError
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_volume_predictions.py::test_rvog_small_extinction_keeps_precision
      - tests/unit/test_volume_predictions.py::test_rvog_closed_form_matches_quadrature
      - tests/unit/test_volume_predictions.py::test_rvog_limits_zero_kz_zero_extinction_and_overflow
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-41
- Parent IF: IF-08
- Goal: Elfouhaily 스펙트럼과 1차 Bragg 식으로 수면 σ⁰를 사슬과 독립적으로 예측한다
- I/O Contract:
    Input:
      - u10_m_s: float64
      - wind_dir_rad: float64
      - eps: complex128(UF-08-25의 독립 물 유전율)
      - k_rad_per_m: float64
      - theta: float64 [n] rad(국부 입사각)
      - phi_w: float64 [n] rad
      - channel: str
    Output:
      - sigma0: float64 [n] 선형 ≥ 0
      - k_bragg: float64 [n] rad/m
      - psi: float64 [n] m⁴
- Algorithm Summary:
    스펙트럼은 원문에서 IF-03(UF-03-24)과 따로 옮긴 독립 구현입니다(P15-D8). σ⁰_pq = 16π k⁴ cos⁴θ |α_pq|² Ψ(2k sin θ, φ_w), α_hh·α_vv는 UF-08-26의 독립 Bragg 계수, HV·VH는 0입니다.
    3-Gate(2026-12-18): 오류 형식은 EvaluationError입니다. metrics.json water 항목은 NaN(20° ~ 70° 밖) 화소를 측정 평균과 예측 평균 모두에서 빼고 n_nan_excluded로 적습니다.
- Edge Cases:
    - θ ∉ [20°, 70°]: 그 원소는 NaN(모델 범위 밖, 측정에서 뺌)
    - n = 0: 빈 배열 셋
    - 가우스 스펙트럼을 넣은 규약 검사 경로(시험 전용 인자)는 UF-08-26 SPM 가우스 식과 1e-12 안에서 같음
    - U10 범위 밖: ValueError
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_bragg_wind_sea.py::test_water_metric_leaves_out_pixels_outside_the_model_range
      - tests/unit/test_bragg_wind_sea.py::test_bragg_prediction_with_gaussian_spectrum_matches_spm
      - tests/unit/test_bragg_wind_sea.py::test_independent_spectrum_matches_chain_spectrum
      - tests/unit/test_bragg_wind_sea.py::test_bragg_prediction_wind_speed_and_direction_trends
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-42
- Parent IF: IF-08
- Goal: 실제 영역의 식생 화소 σ⁰ 평균을 정답 지도로 따로 계산한 체적 예측 평균과 비교한다
- I/O Contract:
    Input:
      - sigma0_db: float32 [Ny,Nx] dB(σ⁰ 산출물)
      - truth_material, truth_shadow, truth_layover, truth_land_cover_code: uint8 [Ny,Nx]
      - truth_canopy_height_m, truth_terrain_height_m: float32 [Ny,Nx] m
      - grid: BPGrid
      - classes: dict[int, {κ, γ⁰_v}](volume 분류)
      - ground_model: 지면 surface spec(UF-08-26 입력)
      - theta_i: float32 [Ny,Nx] rad
      - ground_res_m, az_res_m: float64 m
      - az_dir: float64 [2]
      - windows: (range_window, az_window) dict
    Output:
      - {measured_mean_db, predicted_mean_db, diff_db, n_pixels, n_sidelobe_excluded}(Skipped면 사유)
- Algorithm Summary:
    판정 화소: material = 4, shadow = layover = 0을 거리 방향 (max h_v·cot θ_i + 2 지거리 셀), 방위 2 셀로 침식(az_dir 방향 투영, UF-08-38과 같은 구조 요소 규칙). 부엽 보호(UF-08-38의 누설 식)는 기준을 식생 예측 평균으로 바꿔 적용.
    화소별 경사는 정답 지형 높이의 중앙 차분 기울기에서, θ_n·α_r은 처리 개구 중심 시선으로 구해 UF-08-39로 예측합니다. 분류별 κ·γ⁰_v는 truth_land_cover_code(같은 지형 점의 코드)로 고릅니다. 구현 반영(2026-12-17): 정답 지도는 지형 점을 결상 위치(레이더 쪽으로 z·cot θ_i 옮김)에 두므로, 지도에서 잰 지거리 방향 기울기 g는 참 기울기 s의 s/(1 − s·cot θ_i)입니다. 그래서 s = g/(1 + g·cot θ_i)로 되돌리고(1 + g·cot θ_i ≤ 0은 foldover라 NaN; 방위 성분은 아래 3-Gate 참고), α_r = arctan(s)(레이더를 향하면 양수, 지거리가 멀어질수록 높아짐)입니다. 처음 구현은 α_r 부호가 반대였고 이 환산이 없었습니다. 10° 경사 합성 숲에서 예측이 평지와 같게 나와 찾았습니다(고친 뒤 차 −0.03 dB).
    3-Gate(2026-12-18): 정답 지도의 방위 기울기도 같은 이동으로 g_a = s_a/(1 − s_r·cot θ_i)가 되므로 s_a = g_a/(1 + g_r·cot θ_i)로 되돌립니다(앞 구현 반영의 '방위 성분은 그대로'는 틀림). 거리 방향 침식은 화소마다의 max(h_v·cot θ_i)입니다. class mismatch는 그림자·layover와 관계없이 material = 4인 모든 화소에서 봅니다. 식생 화소가 없으면 Skipped('too few vegetation pixels: 0 < 1000')입니다.
- Edge Cases:
    - 판정 화소 < 10³: Skipped("too few vegetation pixels")
    - truth_canopy_height_m 또는 truth_land_cover_code 없음: Skipped("land-cover truth maps required")
    - material = 4인데 코드가 분류표의 volume이 아님: EvaluationError("vegetation_consistency", "class mismatch")
    - 배열 shape 불일치: EvaluationError("vegetation_consistency", "shape mismatch")
    - 예측이 NaN인 화소(접힘): 판정에서 빼고 수를 기록
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_vegetation_consistency.py::test_sloped_forest_uses_local_geometry
      - tests/unit/test_vegetation_consistency.py::test_class_mismatch_on_any_vegetation_pixel_and_skip_reason
      - tests/unit/test_vegetation_consistency.py::test_range_margin_uses_each_pixels_incidence
      - tests/unit/test_vegetation_consistency.py::test_azimuth_slope_is_deshifted_too
      - tests/unit/test_vegetation_consistency.py::test_flat_synthetic_forest_matches_prediction
      - tests/unit/test_vegetation_consistency.py::test_vegetation_margins_and_sidelobe_guard
      - tests/unit/test_vegetation_consistency.py::test_vegetation_consistency_skips_and_errors
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-43
- Parent IF: IF-08
- Goal: 상자 건물 뒤 식생의 완전 그림자 구역과 열린 구역의 β⁰ 평균을 잰다
- I/O Contract:
    Input:
      - beta0_db: float32 [Ny,Nx] dB
      - grid: BPGrid
      - box: {back_y_m float64, x_range_m float64 [2], height_m float64}
      - volume_far_y_m: float64(체적 영역 먼 끝)
      - h_v: float64 m
      - theta_i: float64 rad
      - ground_res_m, az_res_m: float64 m
    Output:
      - {dark_mean_db, open_mean_db, n_dark, n_open}
- Algorithm Summary:
    뒷벽에서 지면 거리 d: 어두운 구역 [2 지거리 셀, (H − h_v/sin²θ)·tan θ − 2 셀], 열린 구역 [25 m, 영역 끝 − (h_v cot θ + 2 셀)], 방위는 건물 끝에서 2 방위 셀 안쪽. 각 구역 β⁰ 선형 평균의 dB(REQ-047).
- Edge Cases:
    - 어두운 구역 길이 ≤ 0(h_v가 커서 완전 그림자 없음): Skipped("no fully shadowed zone")
    - 구역 화소 < 10²: Skipped("too few zone pixels")
    - 격자 밖 구역: 격자 안 부분만 씀, 남지 않으면 Skipped
    - 비유한 β⁰: DB_FLOOR 규칙(UF-08-38의 _lin)과 같이 처리
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_volume_predictions.py::test_volume_shadow_zone_bounds_at_45_degrees
      - tests/unit/test_volume_predictions.py::test_volume_shadow_zones_skip_when_canopy_too_tall
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


### P2-1 추가 (2026-12-18)

> 독립성: UF-08-44 ~ UF-08-49는 IF-02(UF-02-07 ~ UF-02-12), IF-03의 UF-03-28, IF-04·IF-05 모듈을 import하지 않습니다. 입력은 산출물 묶음(metadata.json, raw, slc, platform_attitude_deg)과 config입니다. 측지 식은 UF-08-47, 회전식은 UF-08-44 안에 따로 둡니다. 펄스 피크의 절대 규약(UF-08-44·UF-08-45 공통, 감사 2026-12-19): 기준 신호 s_rx는 단위 진폭 이상 LFM을 실행의 수신 필터 H_rx(receiver.filter)로 거른 표본열이고, 압축 기준은 conj(s_rx(−t))/‖s_rx‖입니다. 그래서 진폭 A_k인 점 표적 반향의 압축 피크 전력은 A_k²·‖s_rx‖²이고, UF-08-44의 정합필터 피크 이득은 ‖s_rx‖²(표본 단위)입니다.

- UF-ID: UF-08-44
- Parent IF: IF-08
- Goal: 펄스 위치·자세와 장착 각으로 안테나 지향, 표적 방향 이득, 펄스별 피크 세기와 결상 피크 세기를 독립 예측한다
- I/O Contract:
    Input:
      - pulse_pos_m: ndarray float64 m [K,3](platform_state 산출물의 펄스 위치 E); pulse_vel_mps [K,3]
      - attitude_deg: ndarray float64 deg [K,3] | None(platform_attitude_deg 산출물, 요 연속값)
      - mount: {look_angle_deg, mount_squint_deg, look_side}; antenna ∈ {velocity, body_fixed, stabilized}; frame: {lat0_deg, lon0_deg, h0_m}
      - target_m: ndarray float64 m [T,3](E)
      - radar: {wavelength_m, L_a_m, H_a_m, pt_w, g0, losses_db, waveform, receiver.filter}(정합필터 피크 이득 ‖s_rx‖²는 IF-08 머리말 규약으로 이 UF가 구함), az_window: WindowSpec, processed_aperture_rad, subapertures: list[(center_rad, width_rad)](ψ_c 기준, 없으면 빈 목록)
    Output:
      - axes: float64 [K,3,3](a, e, d); gain_one_way: float64 [T,K](G_k, 선형)
      - pulse_peak_w: float64 W [T,K](레이더 방정식 × G_k² × 정합필터 피크 이득)
      - image_peak_pred: float64 [T]((Σ_k w_k G_k / R_k²)², 비로만 씀); image_peak_pred_sub: float64 [T, L](부개구 l의 창 w_l로 같은 식)
- Algorithm Summary:
    펄스 위치 → 측지(UF-08-47) → NED(a) 회전, ZYX 자세 회전(stabilized는 요만), 장착 벡터 b_b·a_b·e_b로 축을 만듭니다. antenna = velocity면 u_along = v/|v|와 ENU 연직의 A9 식을 따로 구현해 씁니다.
    G_k = G0 sinc²(L_a u/λ) sinc²(H_a v/λ)(u = d̂·a, v = d̂·e, REQ-003 식), 펄스 피크 = P_t G_k² λ² σ / ((4π)³ R_k⁴ L) × 정합필터 피크 이득입니다. 결상 예측의 창 w_k는 이 UF 안에서 u_ref(펄스 수평 속도 방향 평균), 표적의 |u| 최소 펄스에서 표적으로 가는 시선의 사각 ψ_c, ψ_k = asin(d̂_k·u_ref)로 window((ψ_k − ψ_c)/Ψ + 1/2)를 다시 구합니다.
- Edge Cases:
    - antenna ≠ velocity인데 attitude_deg가 None: EvaluationError(metric="p21", detail="platform_attitude product required"); 호출자 UF-08-49는 skipped로 기록
    - attitude_deg의 K가 펄스 수와 다름: EvaluationError(detail="attitude length mismatch")
    - 표적이 모든 펄스에서 빔 밖(G_k < 1e-12): 예측을 계산하되 image_peak_pred ≈ 0, 비교 지표는 호출자가 skipped
    - T = 0: 빈 배열
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_references.py::test_pointing_axes_match_analytic_rotation
      - tests/unit/test_platform_references.py::test_gain_and_pulse_peak_prediction_known_geometry
      - tests/unit/test_platform_references.py::test_beam_centre_window_prediction_for_crab
      - tests/unit/test_reference_independence.py::test_p21_references_do_not_import_chain
      - tests/unit/test_platform_references.py::test_subaperture_peak_prediction
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-45
- Parent IF: IF-08
- Goal: raw를 IF-08 안에서 거리 압축해 펄스별 점 표적 피크 세기를 잰다
- I/O Contract:
    Input:
      - raw: ndarray complex64 [K, n_fast]
      - waveform: {bandwidth_hz, pulse_width_s, f_s_hz, chirp_sign}; receiver_filter: {kind, rolloff?}; range_gate: (표적 근처 거리 표본 구간) | None
    Output:
      - peak_w: ndarray float64 [K](펄스별 |압축 피크|², raw 단위의 전력)
- Algorithm Summary:
    IF-08 머리말 규약의 기준 conj(s_rx(−t))/‖s_rx‖를 이 UF 안에서 만들어 FFT 정합 압축(창 없음)하고, 피크 이웃 ±4 표본을 0 채움 FFT로 8배 업샘플한 뒤 최대 표본과 양옆으로 포물선 보정해 피크 |·|²를 냅니다. range_gate가 있으면 그 구간에서만 찾습니다. 구현 반영(2026-12-19): range_gate는 펄스마다 [K, 2](표본 단위)도 받습니다(여러 점 표적 장면의 펄스별 예상 지연 ±16 표본). 업샘플은 피크 이웃 대신 기록 전체의 0 채움 스펙트럼으로 합니다(같은 대역 제한 보간).
- Edge Cases:
    - 모든 표본이 0인 펄스: peak 0.0(호출자가 dB 비교에서 제외)
    - n_fast < 기준 신호 길이: EvaluationError(metric="p21", detail="record shorter than pulse")
    - K = 0: 빈 배열
    - 피크가 기록 끝 4 표본 안: 있는 이웃만으로 업샘플(경계 바깥 0 채움)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_references.py::test_pulse_peak_profile_matches_known_echo
      - tests/unit/test_platform_references.py::test_pulse_peak_zero_and_short_record
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-46
- Parent IF: IF-08
- Goal: 펄스 사이 위상 상관(ACCC)으로 도플러 중심 주파수를 추정한다
- I/O Contract:
    Input:
      - data: ndarray complex [K, n](raw 또는 거리 압축 결과)
      - prf_hz: float64 Hz > 0
    Output:
      - f_dc_hz: float64 Hz ∈ (−PRF/2, PRF/2](PRF로 접은 값)
- Algorithm Summary:
    C = Σ_{k,n} s(k+1, n)·s*(k, n)(거리 표본 전체 합), f_dc = PRF/(2π)·arg C입니다.
- Edge Cases:
    - K < 2: EvaluationError(metric="p21", detail="need at least two pulses")
    - C = 0(모든 표본 0): EvaluationError(detail="zero correlation")
    - 단일 톤 e^{j2πf_0 k/PRF}: f_0를 (−PRF/2, PRF/2]로 접은 값과 1e-9 Hz 안
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_references.py::test_accc_single_tone_and_folding
      - tests/unit/test_platform_references.py::test_accc_rejects_short_or_zero_input
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-47
- Parent IF: IF-08
- Goal: 사슬과 독립인 측지 기준(Vincenty 역해, ECEF → 측지, 연직선 위 높이 풀이)을 제공한다
- I/O Contract:
    Input:
      - 측지 점 쌍 (φ1, λ1), (φ2, λ2) rad, 또는 ECEF 점 float64 m [P,3], 또는 E 점 float64 m [P,3]과 frame
    Output:
      - inverse: (s_m float64 m, α1_rad, α2_rad)(측지선 거리, 출발·도착 방위, 북에서 시계 방향)
      - geodetic: (φ, λ rad, h m) float64 [P]
      - height_above: float64 m [P](E 점의 타원체 높이 − h0)
- Algorithm Summary:
    Vincenty(1975) 역해를 λ 수렴 1e-12 rad까지 반복합니다. ECEF → 측지는 Bowring 초기값 + 위도 고정점 반복(|Δφ| < 1e-14 rad)으로 UF-06-04와 다른 식을 씁니다. E → ECEF는 frame 회전과 원점 ECEF를 이 UF 안에서 다시 만듭니다.
- Edge Cases:
    - 같은 점: s = 0, 방위는 0으로 정의
    - 거의 대척점에서 200회 안에 수렴하지 않음: EvaluationError(metric="p21", detail="vincenty did not converge")(P2-1 판정 거리 수 km에서는 생기지 않음)
    - 극점(|φ| = 90°): 경도 0으로 두고 h 계산
    - P = 0: 빈 배열
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_references.py::test_vincenty_against_numerical_geodesic
      - tests/unit/test_platform_references.py::test_ecef_geodetic_roundtrip_independent
      - tests/unit/test_platform_references.py::test_vincenty_degenerate_cases
      - tests/unit/test_platform_references.py::test_vincenty_against_normal_section_arc_1e_9
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-48
- Parent IF: IF-08
- Goal: 난류 위치 편차·자세 섭동 실현의 스펙트럼과 분산을 Dryden × 응답 × 경로 유지와 Gauss-Markov 해석식과 비교한다
- I/O Contract:
    Input:
      - spec: Mapping(sigma_mps [3], length_m [3], response_tau_s, autopilot_tau_s, attitude_sigma_deg [3], attitude_tau_s [3]); airspeed_mps: float64
      - delta_p_m: ndarray float64 m [R, M, 3]; attitude_perturbation_deg: ndarray float64 deg [R, M, 3]; f_s_hz: float64
    Output:
      - bands: [{f_lo, f_hi, f_c Hz, diff_db [6]}](1/3 옥타브, 0.05 ≤ f ≤ 5 Hz); std_ratio: float64 [6](측정 표준편차 / 해석값); skipped_axes: list[int]
- Algorithm Summary:
    해석: S_w(ω) = Φ(ω/V_a)/V_a(MIL-F-8785C 3.7.1.2 식을 이 UF 안에서 다시 씀), S_δp = S_w/((1 + ω²T_r²)(ω² + T_ap⁻²))(rad/s 당 한쪽)이고, Welch와 비교할 때 Hz 당 한쪽 S(f) = 2π·S(ω = 2πf)로 바꿉니다. 자세 섭동은 S(f) = 4σ²τ/(1 + (2πfτ)²)(Hz 당 한쪽, ∫₀^∞ S df = σ²)입니다. 분산은 해석 스펙트럼의 수치 적분입니다.
    측정: 실현마다 Welch(Hann, 세그먼트 = 길이 262.144 s 이상인 가장 짧은 2의 거듭제곱 표본(100 Hz에서 2¹⁵ = 327.68 s, Δf ≈ 0.0031 Hz), 50 % 겹침) 한쪽 PSD를 구해 실현 평균을 내고, 1/3 옥타브 대역마다 측정·해석의 대역 평균 비를 dB로 냅니다. 대역마다 Welch 빈이 3개 이상이어야 합니다(0.05 Hz 대역 폭 약 0.0115 Hz). 구현 반영(2026-12-19): 1/3 옥타브 대역 중심은 밑 10 계열 10^(k/10)이고, 공칭 0.05 ~ 5 Hz를 5 % 여유로 포함합니다(실제 중심 0.0501 ~ 5.012 Hz, 21대역).
- Edge Cases:
    - σ_i = 0인 축: 비교하지 않고 skipped_axes에 넣음(diff·ratio는 NaN)
    - 실현 길이 < 세그먼트 길이, 또는 빈이 3개 미만인 대역: EvaluationError(metric="p21", detail="record too short for 0.05 Hz bands")
    - R = 0: EvaluationError(detail="no realisation")
    - 해석 스펙트럼으로 생성한 대조 신호: 모든 대역 ±0.2 dB(시험 자체의 판별력 확인)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_platform_references.py::test_turbulence_reference_on_synthetic_spectrum
      - tests/unit/test_platform_references.py::test_turbulence_reference_skips_zero_axes
      - tests/unit/test_platform_references.py::test_welch_bins_per_third_octave_band
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-49
- Parent IF: IF-08
- Goal: P2-1 지표(펄스 피크 프로파일, 도플러 중심, 피크 위치·세기 비, 빔 중심 축 PSF, 곡률 대조)를 metrics.json의 p21 블록으로 모은다
- I/O Contract:
    Input:
      - bundle: ProductBundle(metadata.platform, raw, slc, platform_attitude_deg 선택)
      - reference: ProductBundle | None(세기 비의 기준 실행, 예: 무풍·LEVEL0)
      - targets: list[TargetRecord](점 표적), eval_spec.metrics.p21: {pulse_profile, doppler, peaks, subapertures, curvature}의 부분집합
    Output:
      - p21: {pulse_profile: [{target, max_abs_diff_db, n_pulses, contrast: {mode, max_abs_diff_db} | None}](stabilized 실행이면 contrast는 같은 자세로 body_fixed 예측과의 차), doppler: {measured_hz, predicted_hz, diff_prf}, peaks: [{target, offset_px, intensity_ratio_db, predicted_ratio_db}], subapertures: [{target, l, offset_px, ratio_db, predicted_ratio_db}](slc_subaperture 산출물에서), psf: [{target, axis_rad, irw_range_m, irw_az_m, pslr_db}], curvature: [{target, offset_px, true_position_m}], skipped: [{metric, reason}]}
- Algorithm Summary:
    지표마다 필요한 입력을 확인하고 UF-08-44 ~ UF-08-47과 기존 UF-08-06(빔 중심 축 절단)·UF-08-07을 불러 값을 냅니다. 펄스 프로파일은 예측 왕복 이득이 최댓값 −6 dB 이상인 펄스만 비교합니다. 도플러 예측은 평균 2v·d/λ를 PRF로 접은 값입니다.
    곡률 대조의 참 위치는 config 표적의 (x, y, z)에서 UF-08-47 height_above로 타원체 높이 h0 + z가 되는 z'를 푼 E 점입니다(사슬의 metadata 기록과 독립. 기록 점과의 거리는 record_error_m, 3-Gate 2026-12-19, B5). 입력이 없으면 그 지표를 skipped(reason)에 적고 나머지를 계속합니다. 구현 반영(2026-12-19): eval_spec["p21"]은 항목 목록이거나 {items, reference_dir}입니다. reference_dir은 세기 비의 기준 실행 산출물 폴더입니다. items에 빔 중심 축 PSF "psf"를 더했습니다. 3-Gate(2026-12-19): 칩 단계의 Skipped·EvaluationError(예: grid undersampled)는 표적마다 skipped에 적고 계속합니다(B4). 이름은 요청한 항목(peaks 또는 psf)입니다(B10). 펄스 프로파일은 모든 펄스에서 G < 1e-12이면 "target outside beam", 고른 펄스가 없으면 그 사유로 건너뜁니다(B2, B3). 세기 비는 측정·예측 피크가 0이면 건너뜁니다. 부개구는 (표적, l)마다 한 행(offset_px, peak, l ≥ 1이면 ratio_db·predicted_ratio_db)이고 방위 해상도 단위는 Ψ/width_l배입니다(B7).
- Edge Cases:
    - attitude.antenna ≠ velocity인데 platform_attitude_deg가 없음: pulse_profile·peaks를 skipped(reason "platform_attitude product required")
    - raw가 없음: pulse_profile·doppler를 skipped(reason "raw product required")
    - reference가 None: peaks의 세기 비만 skipped, 위치 오차는 계산
    - metadata.platform에 P2-1 기록(mode)이 없음(P2-1 키 없는 실행): p21 블록을 계산하지 않고 skipped에 {metric: "p21", reason: "no P2-1 platform record"}를 적음(3-Gate 2026-12-19, B9: 문서를 코드에 맞춤)
    - (3-Gate 2026-12-19) 표적이 모든 펄스에서 빔 밖이거나 고른 펄스가 없음, 격자가 해상도 단위/2보다 성김: 그 표적을 skipped에 적고 JSON에 inf를 쓰지 않음
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_platform_references.py::test_p21_metrics_skips_missing_products
      - tests/unit/test_platform_references.py::test_p21_pulse_profile_skips_targets_without_pulses_or_gain
      - tests/unit/test_platform_references.py::test_p21_chip_skips_are_recorded_not_raised
      - tests/unit/test_platform_references.py::test_p21_curvature_true_position_is_independent_of_the_record
    Chain Verification:
      - tests/integration/test_attitude_pointing_integration.py::test_att0_pulse_peak_profile_matches_prediction
      - tests/integration/test_attitude_pointing_integration.py::test_crab_peak_irw_intensity_and_doppler
      - tests/integration/test_earth_curvature_integration.py::test_curv0_peak_on_true_position_and_tangent_control
      - tests/e2e/test_turbulent_flight_e2e.py::test_turb0_focus_and_intensity_ratio
      - tests/integration/test_attitude_pointing_integration.py::test_crab_subapertures_peaks_and_ratio
      - tests/integration/test_attitude_pointing_integration.py::test_att0s_differs_from_body_fixed_prediction
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

### P2-2 추가 (2026-12-21)

독립 기준식은 사슬의 대기 모듈(UF-04-18 ~ UF-04-25, `radarsim/atmosphere.py`, `radarsim/itu_tables.py`)과 IF-04·IF-05·IF-06을 import하지 않습니다(모듈 `radarsim/evaluation/atmosphere_ref.py`, 선 목록 `radarsim/evaluation/itu_tables_ref.py`).

- UF-ID: UF-08-50
- Parent IF: IF-08
- Goal: ITU-R P.835-7·P.676-13·P.838-3을 사슬과 따로 구현해 대기 프로파일·비감쇠의 독립 기준값을 낸다
- I/O Contract:
    Input:
      - h_m: ndarray float64, m, [n] ∈ [0, 100 000]; rho0_gm3: float64 ∈ [0, 30]; f_hz: float64 ∈ [1e9, 1e12]
      - (강우) rate_mm_h: float64 ∈ (0, 150]; elevation_rad: ndarray float64 [n]; tau_rad ∈ {0, π/2}
    Output:
      - profile: (T_K, P_hPa, rho_gm3, e_hPa) float64 [n]
      - gamma_o, gamma_w: float64 [n], dB/km; rain: (k, alpha, gamma_db_per_km) float64 [n]
- Algorithm Summary:
    원문 식을 이 모듈 안에서 다시 씁니다. 선 목록과 P.838 상수는 사슬과 다른 추출 경로(PDF 글자 위치 기반, 표 열 좌표로 값 배정)로 옮긴 `itu_tables_ref.py`이고, 파일 머리에 원문 sha256과 쪽을 적습니다(P22-D8).
    검증 예제 기준값(`evidence_pack/p2_atmosphere/source_check/source_check.json`의 itu_validation_examples)과의 대조는 이 UF의 시험입니다.
- Edge Cases:
    - f 범위 밖: EvaluationError(metric="atmosphere", detail에 f)
    - 검증 예제 조건(p_dry 1013.25 hPa, e 9.973 hPa, 288.15 K)은 프로파일을 거치지 않고 직접 넣는 경로로 계산
    - rho0 = 0: 수증기 항이 정확히 0(사슬과 같은 해석)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_atmosphere_reference.py::test_reference_matches_validation_examples_p676 (29개 주파수, 산소·수증기 상대 10⁻⁶)
      - tests/unit/test_atmosphere_reference.py::test_reference_matches_validation_examples_p838 (16행 k, α, γ_R 상대 10⁻⁶)
      - tests/unit/test_atmosphere_reference.py::test_reference_profile_matches_p835_values (11 km 216.65 K, 20 km, 47 km 구간 경계)
      - tests/unit/test_atmosphere_reference.py::test_reference_does_not_import_chain_atmosphere (import 그래프)
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-51
- Parent IF: IF-08
- Goal: 안테나와 산란체를 잇는 직선을 따라 굴절률과 비감쇠를 수치 적분해 한 다리의 기준 초과 광경로와 감쇠를 낸다
- I/O Contract:
    Input:
      - antenna_m, scatterer_m: ndarray float64, [n, 3] E
      - frame: EnuFrame; height_def: str ∈ {flat, geodetic}
      - params: {surface_n, scale_height_m}?, {rho0_gm3}?, {rate_mm_h, height_m}?; f_hz; pol ∈ {H, V} | None
    Output:
      - dL_m: float64 [n]; A_gas_db: float64 [n]; A_rain_db: float64 [n](pol이 없거나 rain이 없으면 0)
- Algorithm Summary:
    s ∈ [0, 1]로 점 x + s(p − x)를 두고 scipy.integrate.quad(Gauss–Kronrod, epsrel 10⁻¹⁰)로 10⁻⁶∫N(h(s)) R ds와 ∫γ(h(s)) R ds를 적분합니다. flat은 h = h0 + z, geodetic은 적분점마다 UF-08-47의 타원체 높이입니다.
    h = 0과 h = h_R을 지나는 s에서 구간을 나눕니다(뉴턴으로 교차점을 찾음). 기체 γ는 적분점마다 UF-08-50을 직접 부르고(누적표 없음), 강우 앙각은 산란체의 국부 수평면 기준입니다. 구현 반영(2026-12-21): 적응 Gauss–Kronrod(scipy.quad) 대신 쌍을 벡터화한 복합 Gauss–Legendre(24점·48점, 두 결과의 상대 차 ≤ 10⁻⁹을 수렴 판정으로 씀)를 씁니다. 구간은 h = 0, 11 km′ 층 경계, h_R에서 나눕니다. 10⁴ 쌍 시험이 수십 초 안에 끝나게 하려는 것입니다. 높이 정의에 geodetic_linear(양 끝 타원체 높이 사이 선형, Q-62의 모델 정의)를 더했습니다.
- Edge Cases:
    - 같은 높이의 두 점(평탄 세계, 수평 다리): 피적분 함수가 상수, 결과 = N·R
    - 수렴 경고(quad 오차 추정 > 허용): EvaluationError(metric="atmosphere", detail에 쌍 번호)
    - n = 0: 빈 배열
    - 높이 > 100 km인 적분점: EvaluationError
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_atmosphere_reference.py::test_leg_integral_flat_matches_exponential_closed_form (해석 적분 대비 10⁻⁹ 상대)
      - tests/unit/test_atmosphere_reference.py::test_leg_integral_geodetic_sag_matches_estimate (ATM0F 다리에서 닫힌 식보다 약 0.34 % 긺)
      - tests/unit/test_atmosphere_reference.py::test_leg_integral_splits_at_rain_height
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-52
- Parent IF: IF-08
- Goal: 대기 모델에서 위상 이력, 미보상 영상 이동, 채널별 피크 세기 비, 미보상 σ⁰ 편향의 예측을 계산한다
- I/O Contract:
    Input:
      - metadata: dict(펄스 t_k·위치·속도, grid, radar, atmosphere.params, polarization)
      - targets: ndarray float64 [P, 3] E(참 위치); mask: ndarray bool [Ny, Nx] | None(면 마스크, 경계에서 3 해상도 단위 안쪽)
      - height_def: str ∈ {flat, geodetic}
    Output:
      - phase_rad: ndarray float64 [P, K](펄스별 −2π f_c(ΔL_tx + ΔL_rx)/c)
      - shift_px: ndarray float64 [P, 2](격자 열·행 방향 화소) 와 shift_range_azimuth_px float64 [P, 2]
      - peak_ratio_db: ndarray float64 [P](−(A_tx + A_rx), 처리 개구 중심 펄스)
      - sigma0_bias_db: float64 | None(마스크가 있을 때)
- Algorithm Summary:
    표적마다 처리 개구 중심 펄스 k_c(영 도플러, 비행 방향 성분 (p_k − x)·v̂_k가 0인 펄스를 선형 보간)에서 격자 면(z = 격자 높이) 위 점 y를 찾습니다. 조건은 |p_c − y| = |p_c − x| + (ΔL_tx + ΔL_rx)/2와 그 시간 변화율 식이고, 뉴턴 반복(야코비는 중앙 차분, 수렴 1e-6 m)으로 풉니다. y − x를 격자 간격으로 나눠 화소로 바꿉니다.
    지연·감쇠는 UF-08-51입니다. σ⁰ 편향은 마스크 안 독립 셀(해상도 단위 간격)마다 그 셀의 k_c 펄스 −(A_tx + A_rx)를 구해 평균합니다. 구현 반영(2026-12-21): 곡률 장면의 예측은 타원체 위 실제 직선으로 적분합니다. Q-67의 처짐 보정 전에는 사슬(선형 높이)과 이 예측이 ATM0F에서 0.2 화소 어긋났으나(처짐 약 24 mm), 보정 뒤에는 0.0005 화소입니다.
- Edge Cases:
    - 대기 매개변수 없음(metadata.atmosphere 없음): EvaluationError(metric="atmosphere", detail="no atmosphere metadata")
    - 뉴턴이 20회 안에 수렴하지 않음: EvaluationError(detail에 표적 번호)
    - 굴절률 없음: shift = 0, phase = 0
    - 마스크 셀 < 100: sigma0_bias_db = None, skipped 사유 기록
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_atmosphere_image_prediction.py::test_shift_prediction_matches_flat_broadside_analytic (평탄 broadside에서 지거리 이동 ≈ ΔL/sin θ_i, 방위 ≈ 0)
      - tests/unit/test_atmosphere_image_prediction.py::test_peak_ratio_equals_round_trip_attenuation
      - tests/unit/test_atmosphere_image_prediction.py::test_sigma0_bias_is_mask_mean_of_cell_attenuation
      - tests/unit/test_atmosphere_image_prediction.py::test_prediction_errors_without_atmosphere_metadata
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-53
- Parent IF: IF-08
- Goal: 생성 궤적의 실제 왕복과 등속 왕복 근사의 위상 차를 판정 점마다 계산해 stop-and-go 예산을 낸다
- I/O Contract:
    Input:
      - samples: (t_s float64 [M], pos_m float64 [M, 3], vel_mps float64 [M, 3]) E, 생성 표본율(platform_flight 산출물 또는 FlightStates.states)
      - pulses: (t_k float64 [K], p_k float64 [K, 3], v_k float64 [K, 3]); points_m: float64 [P, 3] E
      - f_c_hz: float64; grid_spacing_m: (dx, dy) float64 > 0; processed_aperture_rad: float64 > 0
      - aperture_mask: ndarray bool [K, P] | None(판정 점마다 처리 개구 안 펄스. 없으면 이 UF가 만듦: 표본 수평 속도 평균 방향 u_ref ⟂ 면 기준 사각 ψ_k를 구해 |ψ_k − ψ_c| ≤ Ψ/2, ψ_c는 |ψ_k| 최소 펄스의 값 — 연결 검사 2026-12-21)
    Output:
      - rows: list[dict], 점마다 {max_phase_diff_rad, residual_rad, shift_px, analytic_rad}
- Algorithm Summary:
    등속 왕복 τ_cv는 UF-04-05와 같은 닫힌 해를 이 모듈에서 따로 구현합니다. 생성 궤적 왕복 τ_gen은 cτ = |p(t_k) − x| + |p_H(t_k + τ) − x|를 고정점 반복(수렴 1e-16 s)으로 풉니다. p_H는 표본의 3차 Hermite 보간입니다.
    Δφ = 2πf_c(τ_gen − τ_cv)에서 최대, 선형 맞춤 뒤 잔류, 이동(선형항 → 방위, 평균 → 거리를 / sin θ_i로 지거리에 투영, P22-D9)을 구하고, 해석 추정 2π/λ·|û·½aτ²|(a는 Hermite 2차 미분)을 함께 냅니다.
- Edge Cases:
    - 등속 표본(가속도 0): 위상 차가 반올림 수준(≤ 1e-9 rad)
    - 처리 개구 안 펄스 < 3: 그 점의 residual·shift = nan, 사유 기록
    - 펄스 시각이 표본 범위 밖(t_k + τ > t_M): EvaluationError(metric="delay_budget")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_stop_and_go_budget.py::test_trajectory_budget_zero_for_constant_velocity_samples
      - tests/unit/test_stop_and_go_budget.py::test_trajectory_budget_matches_analytic_for_turn (REQ-060 수락 2: ±20 %)
      - tests/unit/test_stop_and_go_budget.py::test_trajectory_budget_range_shift_uses_ground_projection
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-54
- Parent IF: IF-08
- Goal: 구면 성층 대기의 광선 추적과 타원체 직선 적분으로 직선 경로·닫힌 식 근사의 광경로 오차를 낸다
- I/O Contract:
    Input:
      - antenna_m, scatterer_m: ndarray float64 [n, 3] E(고도 500 ~ 15 000 m, 경사거리 ≤ 50 km); frame: EnuFrame
      - refractivity: {surface_n, scale_height_m}; ground_spacing_m: float64 > 0
    Output:
      - rows: list[dict], 쌍마다 {bending_m, bending_slant_px, closed_form_vs_ellipsoid_m, skipped?}
- Algorithm Summary:
    곡률 반경 R_c(frame 위도의 가우스 평균 반경)의 구면 성층 매질 n(r) = 1 + 10⁻⁶N(r − R_c)에서 Snell 불변량 b = n r sin z가 일정한 광선을 Brent 사격법(중심각 일치)으로 찾고, 광경로 ∫ n² r dr / √(n²r² − b²)를 적분합니다. 같은 매질에서 직선 현의 광경로 ∫ n ds와의 차가 bending_m입니다(Fermat, ≥ 0).
    경사거리 화소는 ground_spacing × sin θ_i입니다. 닫힌 식(UF-04-23과 같은 식을 이 모듈에서 따로 씀, 측지 끝 높이)과 UF-08-51 geodetic의 차도 냅니다. Q-67 개정(2026-12-21): 닫힌 식 대 타원체 직선의 차를 둘 기록합니다. closed_form_vs_ellipsoid_m은 사슬 모델(닫힌 식 + 처짐 1차 보정, 이 IF에서 64점 Gauss–Legendre로 따로 계산)이고, linear_closed_form_vs_ellipsoid_m은 보정 없는 선형 높이 식입니다.
- Edge Cases:
    - 기하 앙각 ≤ 0(산란체에서 안테나가 지평선 아래): skipped("below horizon")
    - surface_n = 0: bending 0
    - 사격법이 50회 안에 수렴하지 않음: EvaluationError(metric="delay_budget")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_stop_and_go_budget.py::test_ray_bending_matches_audit_estimate (고도 500 m·경사거리 50 km에서 약 9 mm)
      - tests/unit/test_stop_and_go_budget.py::test_ray_bending_zero_without_refractivity
      - tests/unit/test_stop_and_go_budget.py::test_closed_form_vs_ellipsoid_line_matches_sag_estimate (ATM0F 약 24 mm)
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-55
- Parent IF: IF-08
- Goal: 대기 실행의 측정과 독립 예측을 비교해 metrics.json의 atmosphere 블록과 근사 예산의 p22 배열로 모은다
- I/O Contract:
    Input:
      - bundle: ProductBundle(slc, sigma0_db, metadata.atmosphere 필수); pair_bundle: ProductBundle | None(대기 없는 짝 실행)
      - targets: list[target_id]; regions: list[target_id](면); budget_inputs: dict | None(UF-08-53·08-54 입력)
    Output:
      - metrics_atmosphere: dict {targets [{id, measured_shift_px {range, azimuth}, predicted_shift_px, peak_offset_px}], peak_ratio_db {measured, predicted}, sigma0_bias_db {measured, predicted, n_cells}, compensation}
      - budget_p22: list[dict](REQ-060 열)
- Algorithm Summary:
    보상 false면 칩 중심을 UF-08-52 예측 위치에 두고 UF-08-05·08-07로 피크를 재며, true면 참 위치에 둡니다. 피크 세기 비와 면 σ⁰ 평균(UF-08-09, IF-08 면 마스크)은 짝 실행과 비교합니다.
    budget_inputs가 있으면 UF-08-53·08-54 행을 budget_p22로 냅니다.
- Edge Cases:
    - metadata.atmosphere 없음: 블록 생략, skipped에 사유
    - pair_bundle 없음: peak_ratio·sigma0_bias를 skipped로(사유 "pair run required")
    - 칩이 격자 밖: EvaluationError(metric="atmosphere", detail에 target_id)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_atmosphere_image_prediction.py::test_p22_metrics_skipped_without_atmosphere_metadata_or_pair (guard-rail)
    Chain Verification:
      - tests/integration/test_atmosphere_imaging_integration.py::test_atm0_atm0f_compensated_peaks_at_true_positions (REQ-059 수락 1)
      - tests/integration/test_atmosphere_imaging_integration.py::test_atm0_atm0f_uncompensated_shift_matches_prediction (REQ-059 수락 2, 중앙 표적 ≥ 5 화소 대조)
      - tests/integration/test_atmosphere_imaging_integration.py::test_atm1s_sigma0_compensated_and_uncompensated (REQ-059 수락 3·4)
      - tests/integration/test_atmosphere_imaging_integration.py::test_budget_rows_recorded_and_within_limits (REQ-060 수락 1·3)
      - tests/e2e/test_atmosphere_polarimetric_e2e.py::test_atm1_channel_peak_ratio_matches_leg_attenuation (REQ-058 수락 4)
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

## IF-09 — 실행 조정 (공개 API)

- UF-ID: UF-09-01
- Parent IF: IF-09
- Goal: seed에서 장면용·잡음용 독립 호스트 난수 생성기 두 개를 만든다
- I/O Contract:
    Input:
      - seed: int, ≥ 0, < 2⁶³
      - (2026-12-05 선택) scene_seed: int | None, ≥ 0; epoch_seed: int | None, ≥ 0
      - (2026-12-07 선택) channel: str | None, ∈ {HH, HV, VH, VV}
    Output:
      - rng_scene: numpy.random.Generator (PCG64), SeedSequence(seed).spawn(2)[0]
      - rng_noise: numpy.random.Generator (PCG64), SeedSequence(seed).spawn(2)[1]
      - (2026-12-05 선택) rng_epoch: numpy.random.Generator (PCG64) | None
      - (2026-12-07 선택) rng_pol: numpy.random.Generator (PCG64) | None
- Algorithm Summary:
    SeedSequence(seed).spawn(2)로 두 하위 시퀀스를 만들어 각각 PCG64 Generator로 감쌉니다. 장치(GPU) 난수는 만들지 않습니다.
    P1-3 개정(2026-12-05): 선택 인자 scene_seed·epoch_seed를 받습니다. rng_scene = SeedSequence(scene_seed 또는 seed).spawn(2)[0], rng_noise = SeedSequence(seed).spawn(2)[1], rng_epoch = SeedSequence(epoch_seed).spawn(3)[2](epoch_seed가 없으면 None)입니다. 선택 인자를 주지 않으면 P0와 같은 두 스트림입니다. 구현(2026-12-05): 반환 개수를 바꾸지 않도록 make_rng_streams(seed, scene_seed=None) → (scene, noise)와 make_epoch_rng(epoch_seed) → Generator | None 두 함수로 나눴습니다.
    P1-2 개정(2026-12-07): channel이 있으면 rng_pol = SeedSequence(scene_seed 또는 seed).spawn(4)[3], rng_noise = SeedSequence(seed).spawn(2)[1].spawn(4)[c](c = HH 0, HV 1, VH 2, VV 3)입니다. rng_scene은 바뀌지 않습니다. channel이 없으면 rng_pol = None이고 기존 스트림 그대로입니다. 구현은 기존 반환 개수를 유지하도록 make_rng_streams(seed, scene_seed=None, channel=None)과 make_pol_rng(scene_seed 또는 seed) → Generator로 나눕니다. P1-5 개정(2026-12-17): 체적 행이 있으면 volume 스트림 SeedSequence(scene.seed 또는 run.seed).spawn(5)[4]를 더합니다. 없으면 만들지 않습니다(scene·noise·epoch·pol 스트림 불변). P2-1 개정(2026-12-18): 별도 함수 make_turbulence_rng(run.seed) → Generator(PCG64(SeedSequence(run.seed).spawn(6)[5]))를 둡니다. spawn(6)의 앞 다섯 자식은 spawn(5)와 같으므로 기존 스트림이 그대로입니다(2026-12-19 확인). IF-09 UF-09-05가 이 함수를 IF-01에 넘기고, turbulence가 없으면 부르지 않습니다.
- Edge Cases:
    - 음수·비정수 seed: ConfigError(key="run.seed", violated_rule="invalid_seed")
    - 같은 seed 두 번: 두 스트림의 처음 10⁴ 표본이 비트 단위로 같음
    - 장면 스트림 소비량이 잡음 스트림에 영향 없음(독립 스트림): 시험으로 확인
    - (P1-3) scene_seed = seed: P0 스트림과 비트 동일
    - (P1-3) epoch_seed = scene_seed = seed: 세 스트림이 서로 다름(spawn 키가 다름)
    - (P1-2) 같은 seed의 HH·VV: rng_scene·rng_pol은 비트 동일, rng_noise는 서로 다름
    - (P1-2) channel = None: P1-3과 비트 동일한 스트림, rng_pol 미생성
    - (P1-2) rng_pol은 scene·noise·epoch 스트림과 다름(spawn 키 (3,))
    - (P2-1) 반복 촬영 쌍(scene.seed 같음, run.seed 다름): turbulence 실현이 다름. run.seed가 같으면 scene.seed와 무관하게 turbulence가 같음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_rng_streams.py::test_streams_reproducible_for_seed
      - tests/unit/test_rng_streams.py::test_streams_independent_of_consumption
      - tests/unit/test_rng_streams.py::test_scene_seed_equal_run_seed_matches_p0_streams
      - tests/unit/test_rng_streams.py::test_epoch_stream_differs_from_scene_and_noise
      - tests/unit/test_rng_streams.py::test_pol_stream_shared_across_channels_noise_per_channel
      - tests/unit/test_rng_streams.py::test_no_channel_keeps_p13_streams
      - tests/unit/test_rng_streams.py::test_volume_stream_independent_of_scene_and_pol
      - tests/unit/test_rng_streams.py::test_turbulence_stream_prefix_stable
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
    P1-1 개정(2026-12-10): GPU 단계의 장치 메모리는 지금처럼 메모리 풀 총량을 기록하고, IF-10 단계는 RaytracingSummary.stage_s의 하위 시간을 StageRecord와 따로 둡니다(합이 단계 시간과 5 % 안에서 같음). P2-2 개정(2026-12-21): atmosphere 단계(UF-04-21 모델 생성과 UF-04-25 호출의 누적 시간)를 더합니다. 대기 블록이 없으면 기록하지 않습니다.
- Edge Cases:
    - fn 예외: record를 status="error"로 남기고 예외 재발생
    - CPU 백엔드: peak_device_mem_b = None
    - profile=false: 측정 없이 fn만 호출(오버헤드 0에 가깝게)
    - (P1-1) IF-10을 부르지 않은 실행: raytracing 단계 기록 없음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_profiling.py::test_stage_record_fields_filled
      - tests/unit/test_profiling.py::test_stage_record_on_exception
      - tests/unit/test_profiling.py::test_raytracing_stage_recorded_only_with_mesh
      - tests/unit/test_profiling.py::test_atmosphere_stage_recorded_only_with_atmosphere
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
    오류가 나면 .partial과 이미 쓴 배열 산출물(ARRAY_NAMES 전부, 정답 지도·부개구 포함 (3-Gate 2026-12-16))을 정리하고 예외를 전파합니다. GPU BackendError + allow면 CPU로 한 번 재실행합니다.
    성공하면 산출물로 요청되지 않은 ArrayStore 중간 배열(예: slc만 요청할 때 raw)을 .partial과 함께 지웁니다(2026-12-04). P1-3 개정(2026-12-05): scene.seed·scene.epoch.seed를 UF-09-01에 넘기고 rng_epoch를 IF-03에 전달합니다. slc_subaperture가 요청되면 ArrayStore에 할당합니다. 촬영 쌍은 이 함수를 두 번 호출하고 UF-08-24로 평가합니다(쌍 API 없음, P1-D6). P1-2 개정(2026-12-07): radar.polarization을 UF-09-01의 channel로 넘겨 rng_pol과 채널별 rng_noise를 만들고, rng_pol을 IF-03에 전달합니다. 편파 전용 공개 API는 두지 않습니다. 채널 묶음은 `scenarios.polarimetric_channel_configs(config, channels)`(radar.polarization만 바꾼 config 목록)로 만들어 이 함수를 채널마다 부르고 UF-08-30으로 평가합니다(P12-D7). P1-1 개정(2026-12-10): 메시 표적이 있으면 scene 단계 다음에 raytracing 단계(UF-10-10)를 실행해 TracedScene.scatterers를 IF-04에, summary를 IF-07에 넘깁니다. IF-08에는 IF-03 Scatterers를 넘깁니다. input_hash는 메시 파일이 있을 때만 SHA-256(config_hash ‖ state_vectors 바이트 ‖ 파일 sha256들(표적 순서))입니다. raytracing 단계의 BackendError도 gpu_fallback 정책을 따릅니다. P1-4 개정(2026-12-14): truth_maps가 요청되면 IF-05 다음에 IF-12(UF-12-04)를 CPU에서 부르고(궤적선 = 처리 개구 중심 펄스의 위치·속도 방향) 결과를 IF-07에 넘깁니다. input_hash에 geo 파일 sha256(DEM, 건물, 표적 순서)을 넣고, profile 단계에 geo·truth_maps를 더합니다. P1-5 개정(2026-12-17): input_hash에 land_cover 파일 sha256(분류, 수관 높이, 표적 순서)을 더하고, profile 단계에 land_cover·volume을 더합니다. IF-12에 GeoScene.land_cover를 그대로 넘깁니다. P2-1 개정(2026-12-18): IF-01 호출에 turbulence 스트림 함수(UF-09-01)를 넘기고, profile 단계에 trajectory(생성·변환·보간)와 attitude(자세 보간·축·빔 중심)를 더합니다. input_hash 정의는 그대로입니다(비행 계획은 config_hash에 있음). P2-2 개정(2026-12-21): 대기 블록이 있으면 DerivedQuantities.atmosphere를 IF-04·IF-05·IF-06·IF-07에 넘기고, processing.atmosphere_compensation은 IF-05·IF-06만 읽습니다. 새 난수 스트림은 없고 input_hash 정의는 그대로입니다. 회귀 기록(REQ-061)은 P2-2 코드 변경 전에 CPU로 남깁니다.
- Edge Cases:
    - output_dir이 비어 있지 않음: ProductError(path, detail="output_dir not empty"), 실행 전 거부
    - 하위 RadarSimError: 재포장 없이 전파, 그 외 예외는 RadarSimError(code="internal")로 감싸 원인 연결
    - GPU 재실행 후에도 실패: 원래 예외와 재실행 예외를 함께 보고
    - (P1-3) 새 키가 없는 P0 기준 config 5종: raw·slc·sigma0_db sha256이 P1-3 전 기록값과 같음
    - (P1-2) P0 기준 config 5종과 P1-3 수락 장면 config 6종: 산출물 해시가 기록값(`evidence_pack/p1_speckle/p0_regression_hashes_20261205.json`, `evidence_pack/p1_scattering/p13_regression_hashes.json`)과 같음
    - (P1-1) 메시 표적 없음: 호출 순서·산출물·해시가 P1-2와 같음
    - (P1-1) 같은 경로의 메시 파일 내용이 바뀜: config_hash는 같고 input_hash가 다름
    - (P1-4) geo 표적 없음: input_hash·단계 목록 불변
    - (P1-4) GPU 실행: 정답 지도는 CPU 계산이라 CPU 실행과 비트 동일
    - (P2-1) P2-1 키 없는 회귀 config: raw·SLC·σ⁰·정답 지도 해시가 변경 전 기록과 같음
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/e2e/test_geo_landcover_e2e.py::test_georeg0_land_cover_run_maps_and_vegetation_consistency
      - tests/integration/test_p15_regression_integration.py::test_configs_without_p15_keys_match_recorded_hashes
      - tests/e2e/test_reproducibility_e2e.py::test_cpu_runs_bit_identical
      - tests/integration/test_gpu_cpu_equivalence_integration.py::test_gpu_slc_within_1e4_and_backend_used_gpu
      - tests/integration/test_gpu_cpu_equivalence_integration.py::test_gpu_runs_bit_identical_raw_and_slc
      - tests/integration/test_truth_mode_call_trace_integration.py::test_banned_functions_never_called
      - tests/integration/test_gpu_fallback_rerun_integration.py::test_gpu_failure_mid_run_reruns_on_cpu_with_warning
      - tests/integration/test_gpu_fallback_rerun_integration.py::test_gpu_failure_then_cpu_rerun_failure_reports_both
      - tests/integration/test_gpu_fallback_rerun_integration.py::test_gpu_failure_mid_run_with_forbid_raises
      - tests/integration/test_output_dir_cleanup_integration.py::test_successful_run_leaves_only_requested_products
      - tests/integration/test_output_dir_cleanup_integration.py::test_evaluation_still_runs_when_intermediates_are_removed
      - tests/integration/test_tilted_surface_radiometry_integration.py::test_p0_configs_match_recorded_hashes
      - tests/e2e/test_insar_pair_e2e.py::test_insar_pair_coherence_and_phase_slope
      - tests/integration/test_polarimetric_coherence_integration.py::test_p0_and_p13_configs_match_recorded_hashes
      - tests/integration/test_polarimetric_coherence_integration.py::test_hv_vh_bit_identical_without_noise_decorrelated_with_noise
      - tests/integration/test_mesh_face_equivalence_integration.py::test_building_run_equals_p13_faces_run
      - tests/e2e/test_urban_scene_e2e.py::test_urban_scene_cpu_gpu_performance_and_metrics
      - tests/unit/test_profiling.py::test_input_hash_includes_geo_files
      - tests/unit/test_profiling.py::test_truth_maps_stage_only_when_requested
      - tests/unit/test_profiling.py::test_cleanup_removes_truth_and_subaperture_arrays
      - tests/integration/test_p21_regression_integration.py::test_regression_hashes_unchanged
      - tests/integration/test_p21_regression_integration.py::test_gpu_cpu_equivalence_p21_scenes
      - tests/e2e/test_turbulent_flight_e2e.py::test_turb0a_focus_and_attitude_intensity_ratio
      - tests/integration/test_p22_regression_integration.py::test_regression_hashes_unchanged_without_p22_keys
      - tests/integration/test_p22_regression_integration.py::test_atmosphere_cpu_gpu_equivalence (GPU 없으면 skip, 통과로 세지 않음)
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

### P1-1 추가 (2026-12-10)

- UF-ID: UF-09-08
- Parent IF: IF-09
- Goal: 도심 기준 장면을 백엔드마다 실행해 레이트레이싱 성능 기록을 남긴다
- I/O Contract:
    Input:
      - config: dict, scenarios.urban0_config 출력
      - output_dir: Path; backends: tuple[str, ...] ⊆ (cpu, gpu); reference_block_deg: float64 deg | None; work_dir: Path | None; options: dict | None(run_scenario 옵션)
    Output:
      - p1_raytracing_urban0.json: {backends: {cpu | gpu: {hardware, bvh_build_s, rays_by_order, n_equivalents, stage_s{scene, visibility, paths, raw, bp, total}, peak_host_mem_b, peak_device_mem_b | null, warnings, slc_sha256}}, block_vs_reference: {block_deg, reference_block_deg, diff_energy_db} | null}
- Algorithm Summary:
    백엔드마다 run_scenario(gpu_fallback = forbid)를 warmup 없이 한 번 실행하고, 단계 시간은 StageRecord와 RaytracingSummary.stage_s에서, 최대 호스트 메모리는 프로세스 최대 작업 집합에서 읽습니다. 백엔드마다 새 프로세스로 돌려 최대 메모리가 섞이지 않게 합니다.
    reference_block_deg를 주면 GPU로 더 잘게 나눈 블록 실행을 더해 차 에너지를 적습니다(판정 없음). GPU가 없으면 null입니다. 구현에서 펄스 기준을 이 기준으로 바꿨습니다: URBAN0의 pulse 실행은 등가 산란체가 약 7×10⁷행(추정)이라 호스트 메모리 8 GB를 넘습니다. P1-4 개정(2026-12-14): 기록 파일 이름과 추가 필드(geo 단계 시간, 부산란체 수, 삼각형 수, 정답 지도 시간)를 인자로 받아 GEOREG0 기록 reports/performance/p1_geo_georeg0.json을 같은 방식(백엔드별 별도 프로세스)으로 남깁니다. URBAN0 기록 형식은 그대로입니다. P1-5 개정(2026-12-17): 기록 파일 p1_volume_georeg0.json과 추가 필드(land_cover 단계 시간, 체적·수면 부산란체 수)를 더합니다(REQ-049). P2-1 개정(2026-12-18): 같은 백엔드별 별도 프로세스 방식으로 reports/performance/p2_platform.json({장면, backend, 측정 환경, 단계별 시간 s(궤적 생성·자세 보간·장면·합성·결상), 최대 호스트 메모리 B, 최대 GPU 메모리 B})을 ATT0·CRAB0·TURB0A·CURV0에 대해 남깁니다. 구현 반영(2026-12-19): `runner/raytracing_benchmark.run_platform_benchmark`가 장면·백엔드마다 별도 프로세스로 실행해 p2_platform.json의 scenes.<장면>.<backend>에 단계 시간(flight_generation, trajectory, attitude, scene, raw, bp, total)·최대 호스트·GPU 메모리·측정 환경을 씁니다. P2-2 개정(2026-12-21): 같은 별도 프로세스 방식으로 reports/performance/p2_atmosphere.json(장면 ATM0 보상 true·false, ATM1 HH·HV, ATM1S VV 보상 true; backend; 측정 환경; 단계별 시간 s(atmosphere·raw·bp·calibration); 최대 호스트·GPU 메모리 B)을 남깁니다(REQ-061). 구현 반영(2026-12-21): P2-1의 run_platform_benchmark에 stages 인자를 더해 같은 별도 프로세스 기록기를 씁니다(ATMOSPHERE_STAGES = config, atmosphere, raw, bp, calibration). atmosphere 단계는 raw·bp·calibration 안에 들어 있는 시간이라 total에서 뺍니다.
- Edge Cases:
    - GPU 없음: gpu 항목을 사유와 함께 생략(CPU로 대신하지 않음)
    - 실행 실패: 예외를 그대로 올리고 파일을 쓰지 않음
    - 경고가 허용 목록 {WORKERS_CAPPED, MESH_FACE_GRAZING} 밖: 기록은 하되 시험이 실패 처리
    - 출력 파일이 이미 있음: 덮어쓰기 전에 backend 키 단위로 합침
    - (P1-4) 기록 이름을 주지 않음: p1_raytracing_urban0.json(기존)
    - (P2-1) GPU 없음: 지금 규칙대로 gpu 항목을 사유와 함께 생략하고 CPU 항목만 기록
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/e2e/test_geo_landcover_e2e.py::test_georeg0_land_cover_run_maps_and_vegetation_consistency
      - tests/integration/test_raytracing_benchmark_integration.py::test_record_merges_backends_and_survives_a_failed_run
      - tests/integration/test_raytracing_benchmark_integration.py::test_reference_block_difference_is_recorded_on_the_gpu
      - tests/integration/test_raytracing_benchmark_integration.py::test_slc_difference_in_db
      - tests/e2e/test_urban_scene_e2e.py::test_urban_scene_cpu_gpu_performance_and_metrics
      - tests/e2e/test_urban_scene_e2e.py::test_back_row_shadow_without_multibounce
      - tests/integration/test_raytracing_benchmark_integration.py::test_geo_record_name_and_fields
      - tests/e2e/test_geo_scene_e2e.py::test_georeg0_cpu_gpu_record_and_equivalence
      - tests/integration/test_p21_regression_integration.py::test_performance_record_fields
      - tests/integration/test_p22_regression_integration.py::test_performance_record_fields
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

## IF-10 — 메시 가시성과 다중 반사 경로 (레이트레이싱, 2026-12-10)

> 좌표·편파 규약은 IF-03 §P1-1 머리말을 따릅니다. `RayTubes`·`Interactions`·`BVH`는 이 IF 안에서만 쓰는 자료형이라 if_list.md 공통 데이터형에 넣지 않습니다.

- UF-ID: UF-10-01
- Parent IF: IF-10
- Goal: 펄스를 방위 각도 블록으로 나누고 블록마다 중심 펄스의 레이더 위치를 정한다
- I/O Contract:
    Input:
      - platform_state: PlatformState, pos_m·vel_mps float64 [K, 3], K ≥ 2
      - ref_point_m: ndarray float64, m, [3], 영상 격자 중심
      - update: str, ∈ {block, pulse}
      - block_deg: float64, deg, > 0 (update = pulse면 None)
    Output:
      - plan: BlockPlan, block_of_pulse int32 [K](비감소, 0부터 연속), center_pulse int32 [B], radar_pos_m float64 [B, 3] m
- Algorithm Summary:
    ψ_k = arcsin(û_k·v̂_k), û_k = (ref − p_k)/|·|(기준점이 진행 방향 앞이면 +, UF-05-05 부호). 누적 각 a_k = Σ_{1≤j≤k} |ψ_j − ψ_{j−1}|(a_0 = 0), 블록 = ⌊a_k/block_rad⌋입니다.
    빈 번호는 당겨서 연속으로 만들고, 블록 중심 펄스는 그 블록 펄스 번호의 가운데(짝수 개면 작은 쪽)입니다. update = pulse면 block_of_pulse = 0 … K−1입니다.
- Edge Cases:
    - block_deg가 전체 각도보다 큼: 블록 1개
    - 마지막 블록이 짧음: 그대로 둠(합치지 않음)
    - 외부 궤적에서 ψ가 되돌아감: 누적 각이라 블록 번호는 비감소
    - block_deg ≤ 0 또는 비유한, K < 2: RaytracingError(block_index=None, detail="invalid block plan input"), 내부 불변식 위반
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_raytracing_blocks.py::test_block_boundaries_follow_azimuth_angle
      - tests/unit/test_raytracing_blocks.py::test_center_pulse_is_middle_index
      - tests/unit/test_raytracing_blocks.py::test_pulse_update_is_one_block_per_pulse
      - tests/unit/test_raytracing_blocks.py::test_non_monotonic_squint_keeps_block_index_monotonic
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-02
- Parent IF: IF-10
- Goal: 장면 메시의 경계 상자 계층(BVH)을 결정적으로 만든다
- I/O Contract:
    Input:
      - mesh: SceneMesh, vertices_m float64 [V, 3] m, triangles int32 [T, 3], 1 ≤ T ≤ 2·10⁶
    Output:
      - bvh: BVH, node_min·node_max float64 [n_nodes, 3] m, node_left int32 [n_nodes](오른쪽 자식은 왼쪽 + 1, 잎은 −1), node_first·node_count int32 [n_nodes](잎의 tri_order 구간, 안쪽 노드는 0), tri_order int32 [T], depth int
- Algorithm Summary:
    호스트(NumPy)에서 위에서 아래로 나눕니다. 노드의 삼각형 중심 상자에서 가장 긴 축을 고르고, (그 축 중심 좌표, 삼각형 번호) 순으로 정렬해 가운데에서 둘로 나눕니다. 삼각형 ≤ 4개면 잎입니다.
    경계 상자는 꼭짓점 최소·최대를 바깥쪽으로 1 ulp(np.nextafter) 넓힙니다. 노드 배열은 너비 우선 순서이고 그대로 CuPy로 올립니다.
- Edge Cases:
    - T = 1: 뿌리가 잎
    - 모든 삼각형 중심이 같음: 번호 순으로 절반씩 나눔(무한 재귀 없음)
    - T = 0: RaytracingError(block_index=None, detail="empty mesh"), 내부 불변식 위반
    - 깊이 > 63: RaytracingError(detail="bvh too deep")(중앙값 분할이라 T ≤ 2·10⁶에서 깊이 ≤ 21)
    - 같은 메시 두 번: 배열이 비트 동일
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_bvh.py::test_empty_mesh_is_refused
      - tests/unit/test_bvh.py::test_every_triangle_appears_once
      - tests/unit/test_bvh.py::test_child_boxes_contain_triangles
      - tests/unit/test_bvh.py::test_build_is_deterministic
      - tests/unit/test_bvh.py::test_coincident_centroids_terminate
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-03
- Parent IF: IF-10
- Goal: 광선 묶음과 장면 메시의 교차를 찾는다(가림 여부 또는 가장 가까운 삼각형)
- I/O Contract:
    Input:
      - bvh: BVH; mesh: SceneMesh
      - origins: ndarray float64, m, [n, 3]; dirs: ndarray float64, [n, 3], 단위벡터
      - t_min: float64, m, > 0 (1e-6); t_max: ndarray float64, m, [n]
      - exclude_tri: ndarray int32, [n](−1 = 없음); exclude_face: ndarray int32, [n](SceneMesh.faces 번호, −1 = 없음)
      - mode: str, ∈ {any, closest}; backend: BackendHandle
    Output:
      - hit_tri: ndarray int32, [n], −1 = 없음
      - t: ndarray float64, m, [n], 교차 없으면 +inf
- Algorithm Summary:
    BVH를 깊이 우선 스택으로 돌며 상자 판정(슬랩, 출구 거리에 (1 + 4·2⁻⁵²) 여유)을 통과한 잎의 삼각형을 검사합니다. 왼쪽 자식을 먼저 봅니다.
    삼각형은 광선 주축 정렬 전단 변환 뒤 변 함수 U·V·W의 부호가 모두 ≥ 0이거나 모두 ≤ 0이고 합이 0이 아니면 만난 것이고(양면), t ∈ (t_min, t_max)와 제외 조건을 봅니다. 꼭짓점마다 같은 연산을 쓰므로 공유 모서리 양쪽에서 부호가 맞아 틈으로 빠지지 않습니다.
    any는 하나 찾으면 멈추고, closest는 t가 가장 작은 것(같으면 작은 번호)입니다. CPU는 광선 배열을 트리 층마다 한꺼번에 내리는 너비 우선 NumPy(잎에서 남은 삼각형을 모두 검사하므로 결과는 깊이 우선과 같음), GPU는 같은 식의 float64 CUDA 커널이고 광선마다 스레드 하나입니다.
- Edge Cases:
    - 방향 성분이 0: 슬랩 역수 ±inf 허용, 0·inf(NaN)는 판정 통과로 봄(놓치지 않는 쪽)
    - 광선이 공유 모서리·꼭짓점을 정확히 지남: 적어도 한 삼각형이 보고함(둘 다 보고할 수 있음)
    - 면과 평행한 광선(U + V + W = 0): 만나지 않음
    - t_max ≤ t_min: 만나지 않음
    - 비유한 origins·dirs: RaytracingError(detail="non-finite ray")
    - GPU 커널 실패: BackendError로 올려 IF-09 정책을 따름
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_ray_triangle.py::test_hit_distance_and_index_on_known_triangles
      - tests/unit/test_ray_triangle.py::test_no_gap_on_shared_edges_random_rays
      - tests/unit/test_ray_triangle.py::test_exclude_triangle_and_face
      - tests/unit/test_ray_triangle.py::test_parallel_and_degenerate_rays_miss
      - tests/unit/test_bvh.py::test_bvh_matches_bruteforce_any_and_closest
      - tests/unit/test_bvh.py::test_gpu_matches_cpu_hits
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-04
- Parent IF: IF-10
- Goal: 블록마다 산란체가 레이더에 보이는지 판정해 가시성 비트와 스침각 통계를 만든다
- I/O Contract:
    Input:
      - scatterers: Scatterers, pos_m float64 [N, 3] m, tri_id int32 [N], targets
      - mesh: SceneMesh; bvh: BVH; plan: BlockPlan
      - shadow: bool; grazing_limit_rad: float64, rad (70°)
      - backend: BackendHandle; memory_budget_b: int, B
    Output:
      - visibility: VisibilityMask, bits uint8 [N, ⌈B/8⌉], 1 = 보임
      - grazing: dict[face_id, float64 ∈ [0, 1]], 레이더를 향한 (점, 블록) 쌍 중 θ_loc 상한을 넘은 비율, 0보다 큰 면만
      - n_occluded_pairs: int, 가림으로 0이 된 쌍 수
- Algorithm Summary:
    점마다 소속 면을 정합니다: tri_id ≥ 0이면 그 삼각형의 면, −1이면 TargetRecord 구간으로 찾은 평면 분포면, 점·정준 표적은 없음. 출발점은 tri_id ≥ 0이면 p + 1e-6 m·n̂, 아니면 p + 1e-6 m·û이고, 블록 중심 레이더 위치까지 UF-10-03 any로 봅니다(t_max = |R − p|).
    제외는 자기 삼각형과, 소속 면이 평면이면 그 면 전체입니다. 평면은 자기 점을 가릴 수 없고, 미세 군집·촬영 간 변위로 면에서 벗어난 점이 자기 면에 가려지는 것을 막습니다. n̂·û ≤ 0인 점은 광선을 쏘지 않고 1로 둡니다(등진 면은 IF-04 패턴이 0으로 만듦).
    메시 rough scattering 면에서 θ_loc > 70°인 쌍은 shadow와 무관하게 0으로 둡니다. (점, 블록) 쌍은 예산 안의 묶음으로 처리하고 비트로 묶습니다(little). P1-5 개정(2026-12-17): 체적 행은 tri_id = −1 규칙(출발점 p + 1e-6 m·û, 속한 면 없음)으로 부산란체마다 그 높이에서 가시성을 판정합니다. 식은 바뀌지 않습니다.
- Edge Cases:
    - shadow = false: 광선을 쏘지 않고 스침각 규칙만 적용
    - 메시가 아닌 P1-2 면의 θ_loc > 70°: IF-01이 이미 거부했으므로 여기서 다루지 않음
    - 점표적이 건물 안에 있음: 모든 블록에서 0
    - N = 0: bits [0, ⌈B/8⌉]
    - 면 하나의 점이 모두 등짐: grazing에 넣지 않음(0으로 나누지 않음)
    - 출발점이 레이더와 1 m 안: RaytracingError(block_index, detail="scatterer at radar position")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_shadow_visibility.py::test_point_targets_inside_and_outside_box_shadow
      - tests/unit/test_shadow_visibility.py::test_shadow_length_matches_height_times_tan
      - tests/unit/test_shadow_visibility.py::test_own_planar_face_never_occludes_displaced_points
      - tests/unit/test_shadow_visibility.py::test_shadow_false_keeps_all_but_grazing
      - tests/unit/test_shadow_visibility.py::test_grazing_side_wall_is_zero_and_reported
      - tests/unit/test_shadow_visibility.py::test_packed_bits_roundtrip
      - tests/unit/test_shadow_visibility.py::test_result_independent_of_batch_size_and_workers
      - tests/unit/test_shadow_visibility.py::test_volume_rows_shadowed_at_their_height
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-05
- Parent IF: IF-10
- Goal: 다중 반사 경로를 대신할 등가 산란체의 위치를 실제 경로 길이로 정한다
- I/O Contract:
    Input:
      - p_first, p_last: ndarray float64, m, [n, 3], 레이더에서 처음·마지막 상호작용점
      - d_int: ndarray float64, m, [n], ≥ 0, 내부 경로 길이
      - radar_pos_m: ndarray float64, m, [3], 블록 중심 레이더 위치
    Output:
      - p_eq: ndarray float64, m, [n, 3]
- Algorithm Summary:
    L_tot = |R_c − p_first| + d_int + |p_last − R_c|, p_eq = R_c + (L_tot/2)·unit((p_first + p_last)/2 − R_c)입니다(P1-A20, P11-D12). 그래서 2|R_c − p_eq| = L_tot입니다.
- Edge Cases:
    - m = 1(p_first = p_last, d_int = 0): p_eq = p₁(차 ≤ 1e-9 m)
    - 3차 혼합 경로(반사점 → 부산란체 → 같은 반사점): p_first = p_last = 반사점, d_int = 2|s − p_r|
    - n = 0: 빈 배열
    - 비유한 입력, d_int < 0, 중점이 R_c와 1 m 안: RaytracingError(detail="invalid equivalent position input")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_po_facet.py::test_equivalent_position_matches_total_path
      - tests/unit/test_po_facet.py::test_single_bounce_position_is_hit_point
      - tests/unit/test_po_facet.py::test_phase_error_small_at_block_edge_for_mirror_chains
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-06
- Parent IF: IF-10
- Goal: 블록 중심 레이더 위치에서 반사면 쪽으로 쏠 광선관 격자를 만든다
- I/O Contract:
    Input:
      - radar_pos_m: ndarray float64, m, [3]
      - mesh: SceneMesh; ref_point_m: ndarray float64, m, [3], 메시 경계 상자 중심
      - spacing_m: float64, m, = ray_spacing_lambda·λ
      - max_order: int, ∈ {1, 2, 3}
    Output:
      - batches: Iterator[RayTubes], dirs float64 [n, 3] 단위벡터(출발점은 모두 radar_pos_m), cross float64 [n, 2, 3] 단면 축, tube_id int64 [n](격자 행·열 번호로 만든 값, 오름차순), 묶음당 n ≤ 2²⁰
      - ref_range_m: float64, m, = |ref − R_c|
- Algorithm Summary:
    기준점을 지나고 시선에 수직인 평면에 축 e1 = û × ẑ/|·|(û = 기준점 → 레이더), e2 = e1 × û, 간격 s의 격자를 두고 칸 중심 (i + ½, j + ½)·s로 광선을 쏩니다. 관 하나는 입체각 (s/L_ref)²이고, 경로 길이 L에서 단면은 (s·L/L_ref)²입니다.
    쏠 칸은 다음 직사각형들의 합집합입니다(64 × 64칸 타일 단위로 모아 한 번씩). smooth 면 삼각형은 투영의 경계 상자. 거친 reflector 평면 T는 max_order ≥ 2일 때만, T 앞쪽에 있는 다른 reflector 삼각형 U를 T에 거울 대칭한 U′의 투영 경계 상자 ∩ T의 투영 경계 상자입니다. T에서 반사한 광선이 U에 닿으려면 U′ 쪽을 향해야 하므로 빠지는 광선이 없습니다.
- Edge Cases:
    - reflector가 없음: 묶음 0개
    - max_order = 1이고 smooth 면이 없음: 묶음 0개
    - 곡면 메시의 거친 reflector(그룹이 한 평면이 아님): 줄이지 않고 투영 경계 상자 전체
    - û가 ẑ와 평행(바로 위): e1 = East
    - 광선 수 > 2·10⁹/블록: RaytracingError(block_index, detail="too many ray tubes"), 간격을 조용히 늘리지 않음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_sbr_tracing.py::test_tube_grid_covers_smooth_plate
      - tests/unit/test_sbr_tracing.py::test_launch_region_reduction_keeps_second_bounce_hits
      - tests/unit/test_sbr_tracing.py::test_no_tubes_without_reflectors
      - tests/unit/test_sbr_tracing.py::test_tube_ids_are_deterministic
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-07
- Parent IF: IF-10
- Goal: 광선관을 재질 면에서 정반사로 따라가며 상호작용점마다 전기장과 경로를 기록한다
- I/O Contract:
    Input:
      - tubes: RayTubes; radar_pos_m: ndarray float64, m, [3]
      - bvh: BVH; mesh: SceneMesh(면별 reflector·material·rms_height_m)
      - max_order: int, ∈ {1, 2, 3}; k_rad_per_m: float64, rad/m
      - backend: BackendHandle
    Output:
      - hits: Interactions, 배열 길이 m: tube_id int64, order int8 ∈ {1, 2, 3}, tri int32, point float64 [m, 3] m, p_first float64 [m, 3] m, k_in float64 [m, 3], e_refl complex128 [m, 3, 2](송신 h·v 단위장에 대한 반사장 벡터), path_m float64 [m](레이더 → 이 점), cross float64 [m, 2, 3], path_tri int32 [m, 3]
      - n_rays: dict[int, int], 차수별 광선 수
- Algorithm Summary:
    송신장은 h = ẑ × k̂/|·|, v = h × k̂(P1-2 BSA 벡터)입니다. 차수마다 UF-10-03 closest로 닿은 삼각형을 찾고, 앞면(k_in·n̂ < 0)의 reflector면 UF-03-22로 E_r과 k_out을 구해 기록하고 이어 갑니다(자기 삼각형과, 평면이면 자기 면을 제외). 단면 축은 반사마다 거울 대칭합니다.
    상호작용점마다 레이더까지 UF-10-03 any로 귀환 다리를 검사해 막히면 기록하지 않습니다(사슬은 계속). 마지막 점이 레이더를 등지면(n̂·û ≤ 0) 기록하지 않습니다.
- Edge Cases:
    - sigma0_db 면이나 뒷면에 닿음: 그 관은 끝(반사·기록 없음)
    - 아무것도 닿지 않음: 그 관은 끝
    - 차수가 max_order에 이름: 기록하고 끝
    - 거친 면의 m = 1: 기록하지 않지만 사슬은 이어 감(P1-A28)
    - shadow = false: 귀환 다리 검사는 그대로 함(P11-D6)
    - 반사장이 비유한: RaytracingError(block_index, detail="non-finite field")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_sbr_tracing.py::test_dihedral_two_bounces_return_to_radar
      - tests/unit/test_sbr_tracing.py::test_trihedral_three_bounces_return_to_radar
      - tests/unit/test_sbr_tracing.py::test_sigma0_face_stops_the_chain
      - tests/unit/test_sbr_tracing.py::test_back_face_hit_stops_the_chain
      - tests/unit/test_sbr_tracing.py::test_blocked_return_leg_is_not_recorded
      - tests/unit/test_sbr_tracing.py::test_rough_first_bounce_not_recorded_but_continued
      - tests/unit/test_sbr_tracing.py::test_max_order_limits_interactions
      - tests/unit/test_sbr_tracing.py::test_non_finite_field_is_refused
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-08
- Parent IF: IF-10
- Goal: 상호작용점의 관 단면이 레이더로 되돌리는 PO 진폭과 등가 위치를 구한다
- I/O Contract:
    Input:
      - hits: Interactions(UF-10-07)
      - radar_pos_m: ndarray float64, m, [3]; ref_range_m: float64, m; spacing_m: float64, m
      - k_rad_per_m: float64, rad/m; channel: str, ∈ {HH, HV, VH, VV}
    Output:
      - parts: EquivalentScatterers(kind 0, 관마다 한 행), pos_m float64 [m, 3], amp_m complex128 [m] m(|amp|² = RCS m²), order, block, path_tri
- Algorithm Summary:
    û = unit(R_c − point), A = (s·path/L_ref)², S = (2√π/λ)·A·w·(e_p·E_r^{(q)})입니다. e_p·e_q는 레이더 h 또는 v(채널 pq), E_r^{(q)}는 송신 q의 반사장입니다. 정반사 귀환에서 관 진폭의 합이 REQ-009 식과 같습니다.
    w = Π_{i=1,2} sinc(g·a_i/2), g = k(k_in − û), a_i는 단면 축을 k_in을 따라 면에 내린 발자국 변입니다. 정반사에서 벗어난 방향의 위상 기울기를 관 안에서 적분한 값이라, 45°로 본 평평한 금속 지붕처럼 이웃 관이 2π씩 어긋나는 경우에도 격자 잡음이 생기지 않습니다(evidence_pack/p1_raytracing/uf_design_check/).
    p_eq는 UF-10-05(p_first, point, d_int = path − |R_c − p_first|)로 구합니다. 위상은 p_eq의 거리로 들어가므로 amp에는 arg S만 남깁니다.
- Edge Cases:
    - S = 0(교차 편파 등): 행을 내지 않음
    - 평판 정면: 관 합의 RCS가 4πA²/λ² 대비 ±0.2 dB(간격 0.5λ)
    - 이면각: HH−VV 위상 180°, 삼면각·평판: 0°
    - 유전체 평판: 도체 평판 × |R(0)|²
    - sinc 인자가 매우 큼(스침각 발자국): w → 0, 오류 아님
    - 비유한 진폭: RaytracingError(block_index, detail="non-finite amplitude")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_po_facet.py::test_plate_tube_sum_matches_analytic_rcs
      - tests/unit/test_po_facet.py::test_dihedral_rcs_and_copol_phase
      - tests/unit/test_po_facet.py::test_trihedral_rcs_and_copol_phase
      - tests/unit/test_po_facet.py::test_dielectric_plate_scales_with_fresnel
      - tests/unit/test_po_facet.py::test_off_specular_roof_has_no_grating_lobe
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-09
- Parent IF: IF-10
- Goal: 거친 면 부산란체가 반사면을 거쳐 되돌리는 혼합 경로를 찾아 등가 산란체로 만든다
- I/O Contract:
    Input:
      - scatterers: Scatterers 앞 N행, pos_m·sigma_m2·phase0_rad·pol_phase_rad·tri_id·targets(면별 scattering·material·sigma0_db·법선)
      - mesh: SceneMesh; bvh: BVH; plan: BlockPlan(담당 블록 번호 목록)
      - max_order: int, ∈ {2, 3}; k_rad_per_m: float64, rad/m; channel: str; backend: BackendHandle
    Output:
      - parts: EquivalentScatterers(kind 1), pos_m float64 [m, 3], amp_m complex128 [m] m, order ∈ {2, 3}, block_range int32 [m, 2], scat_index int64 [m], path_tri int32 [m, 3]
      - families: dict["<반사 면>→<산란 면>", {order, n_paths int, sum_abs2_m2 float64}], (경로, 블록) 쌍마다 |amp|²을 더한 값
- Algorithm Summary:
    reflector 면을 평면(법선 차 ≤ 1e-9, 거리 차 ≤ 1e-6 m)으로 묶고, 부산란체 s와 레이더가 모두 앞쪽인 평면마다 레이더의 거울상 R′으로 광선을 쏩니다. UF-10-03 closest로 처음 닿은 면이 그 평면의 reflector면 반사점 p_r이고(한 평면에 여러 면이 있으면 실제로 닿은 면의 재질과 이름을 씀, 2026-12-11 검증에서 고침), p_r → 레이더를 any로 검사합니다. 2차 경로는 s → 레이더 다리도 막히지 않아야 합니다(UF-10-04의 판정을 씀, 구현에서 더함).
    레이더 → p_r 방향 k₁, 반사 뒤 k₂(UF-03-22), û = unit(R_c − s)로, 2차는 X_pq = e_p·F(k₂ → û)·Γ·e_q, 진폭 a = √σ_i·e^{jφ}·(X + Xᵀ)_pq입니다(상호 경로 쌍, P1-A23. 동일 편파면 2X). 3차는 Y_pq = e_p·Γ·F(k₂ → −k₂)·Γ·e_q, a = √σ_i·e^{jφ}·Y_pq입니다. F는 SPM이면 UF-03-23의 f를 벡터로 편 것이고, Oh·sigma0_db면 들어오는 다리의 θ에서 구한 단상 값 f = [[−s_hh, −s_hv], [s_hv, s_vv]]입니다(UF-03-17의 국부 성분, 부호는 UF-03-23 SPM의 단상 극한과 같게 맞춘 것(구현에서 바로잡음), sigma0_db는 s_hh = s_vv = √σ⁰의 몫이 σ_i에 이미 있어 1, P1-A22).
    p_eq는 UF-10-05(2차: p_r·s·|s − p_r|, 3차: p_r·p_r·2|s − p_r|)입니다. update = pulse면 경로 성립은 펄스마다 보고, 진폭과 p_eq는 0.1° 묶음의 중심 펄스 값을 이어지는 성립 구간마다 한 행으로 냅니다(block_range). block이면 블록마다 한 행입니다. P1-5 개정(2026-12-17): 후보 부산란체에서 Scatterers.volume_rows를 뺍니다. 감쇠(CanopyRows)는 a_s에 곱하지 않습니다(Q-54, P15-D3). 3-Gate(2026-12-18): land_cover water 행은 그 분류의 bragg_wind 모형과 water 재질로 혼합 경로 후보가 됩니다(분류마다 _Surface 하나). 나머지 지형 행은 지면 모형 그대로입니다.
- Edge Cases:
    - 점·정준 표적: 부산란체가 아니라 제외
    - 들어오는 다리나 나가는 다리의 θ_loc > 70°(SPM·Oh): 경로 없음
    - s가 반사 평면 위 또는 뒤(거리 ≤ 1e-6 m): 경로 없음
    - sigma0_db 면: 부산란체는 될 수 있고 반사면은 될 수 없음(Q-35)
    - HV·VH 채널의 sigma0_db 부산란체(σ_i = 0): 행 없음
    - 지면·벽이 모두 sigma0_db: 행 0개
    - max_order = 1: 호출하지 않음
    - 혼합 경로 행의 합 > 5·10⁷(약 3 GB): RaytracingError(detail="too many mixed paths"), 조용히 버리지 않음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_land_cover_input.py::test_land_cover_water_rows_are_bragg_surfaces_in_mixed_paths
      - tests/unit/test_mixed_paths.py::test_too_many_mixed_paths_is_refused
      - tests/unit/test_mixed_paths.py::test_ground_wall_double_bounce_position_is_wall_base
      - tests/unit/test_mixed_paths.py::test_second_order_amplitude_is_twice_one_way
      - tests/unit/test_mixed_paths.py::test_third_order_path_geometry
      - tests/unit/test_mixed_paths.py::test_reflector_eligibility
      - tests/unit/test_mixed_paths.py::test_blocked_leg_removes_path
      - tests/unit/test_mixed_paths.py::test_family_sums
      - tests/unit/test_mixed_paths.py::test_pulse_update_merges_amplitude_groups
      - tests/unit/test_mixed_paths.py::test_cross_pol_symmetrised
      - tests/unit/test_mixed_paths.py::test_coplanar_reflectors_keep_their_own_material_and_name
      - tests/unit/test_mixed_paths.py::test_mixed_paths_ignore_volume_rows
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-10
- Parent IF: IF-10
- Goal: 블록 계획부터 혼합 경로까지를 조립해 합성 입력 TracedScene을 만든다
- I/O Contract:
    Input:
      - validated_config: ValidatedConfig; platform_state: PlatformState
      - scatterers: Scatterers(N행, tri_id 포함); scene_mesh: SceneMesh
      - backend: BackendHandle
    Output:
      - traced: TracedScene(if_list.md 공통 데이터형)
      - warnings: list[tuple[str, str]], MESH_FACE_GRAZING(면마다 하나, detail = 면 id와 비율)
- Algorithm Summary:
    UF-10-01 → UF-10-02 → UF-10-04(모든 블록) → 블록마다 UF-10-06 → 07 → 08 → 11, 이어서 UF-10-09 순서입니다. polarization이 없으면 UF-10-06 ~ 09·11을 건너뜁니다.
    등가 산란체를 (시작 블록, kind, 순번) 순서로 Scatterers 뒤에 붙입니다(pattern_id −1, σ = |amp|², phase0 = arg amp mod 2π, tri_id −1, pol_phase 0). Illumination(row_blocks는 앞 N행 (−1, −1), 뒤 행은 블록 구간), n_base = N, RaytracingSummary를 채우고 실행 추적 플래그 raytracing을 기록합니다.
- Edge Cases:
    - 등가 산란체 0개(max_order 1, smooth 면 없음): scatterers는 illumination만 더한 같은 배열
    - 앞 N행이 입력과 바이트 동일한지, 뒤 행이 유한한지, row_blocks가 [0, B] 안인지 방어 시험
    - scene_mesh = None으로 호출: RaytracingError(block_index=None, detail="no mesh")
    - 같은 입력·백엔드 두 번: 출력 바이트 동일, 작업자 수와 무관
    - polarization 없이 max_order ≥ 2(IF-01이 먼저 거부): RaytracingError, 내부 불변식 위반
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_raytracing_assembly.py::test_base_rows_unchanged_and_rows_sorted
      - tests/unit/test_raytracing_assembly.py::test_no_polarization_gives_shadow_only
      - tests/unit/test_raytracing_assembly.py::test_missing_mesh_raises
      - tests/unit/test_raytracing_assembly.py::test_error_inside_a_block_names_the_block
    Chain Verification:
      - tests/integration/test_building_shadow_integration.py::test_box0_shadow_edges_and_depth
      - tests/integration/test_mesh_canonical_rcs_integration.py::test_mesh_canonical_targets_match_predictions
      - tests/integration/test_double_bounce_integration.py::test_double_bounce_line_matches_prediction
      - tests/integration/test_block_vs_pulse_integration.py::test_default_block_within_tolerance_of_pulse_update
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-11
- Parent IF: IF-10
- Goal: 한 블록에서 가까이 모인 관별 기여를 작은 칸마다 하나의 등가 산란체로 합친다
- I/O Contract:
    Input:
      - parts: EquivalentScatterers(kind 0, 관마다 한 행, 한 블록)
      - radar_pos_m: ndarray float64, m, [3]; k_rad_per_m: float64, rad/m
      - cell_m: float64, m, = 0.4·min(c/2B, λ/2Ψ)
      - backend: BackendHandle
    Output:
      - merged: EquivalentScatterers(kind 0), (차수, 칸) 순서로 정렬, 행 수 ≪ 관 수
- Algorithm Summary:
    칸 번호는 ⌊(p_eq − o)/cell⌋이고, o = 메시 경계 상자 중심 + (0.37, 0.41, 0.43)·cell입니다. 벽 밑선처럼 좌표가 칸 경계에 딱 놓이는 흔한 배치를 피하려는 오프셋입니다. 차수와 칸이 같은 행을 합칩니다.
    위치 p̄는 |amp| 가중 평균, 진폭은 Σ amp_i·exp(−2jk(|R_c − p_i| − |R_c − p̄|))입니다. 그래서 블록 중심에서 합이 그대로이고, 블록 가장자리에서는 방위 칸 폭만큼의 위상 차(X 대역 0.1 m·0.4°에서 ±0.14 rad, 진폭 손실 약 0.3 %)만 남습니다.
    GPU 합은 int64 고정소수점 원자적 덧셈이라 순서와 무관하게 비트 동일하고, CPU 합은 tube_id 순서의 float64입니다.
- Edge Cases:
    - 입력 0행: 빈 결과
    - 합한 |amp| = 0(상쇄): 행을 내지 않음
    - 가중치 합이 0(모든 amp = 0): 들어오지 않음(UF-10-08이 거름)
    - 고정소수점 한도(|합| ≥ 2²⁰ m) 초과: RaytracingError(detail="amplitude overflow")
    - path_tri는 칸에 처음 들어온 관의 값(기록용, 구현에서 바꿈. 진폭 비교는 부동소수 순서에 민감해 백엔드마다 달라질 수 있음)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_po_facet.py::test_merge_preserves_coherent_sum_at_block_center
      - tests/unit/test_po_facet.py::test_merge_error_below_tolerance_at_block_edge
      - tests/unit/test_po_facet.py::test_merge_is_independent_of_input_order
      - tests/unit/test_po_facet.py::test_points_on_cell_boundary_stay_in_one_cell
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

## IF-11 — 지리 자료 → 장면 메시 표적 (2026-12-14)

> 좌표: UTM ↔ 측지는 Krüger 6차(Karney 2011), 측지 ↔ 국부 ENU는 UF-06-04 convert_enu_geodetic(공유, 복제 금지)입니다. 설계 확인(2026-12-14, `evidence_pack/p1_scene/uf_design_check/coordinate_check_result.txt`): 정방향 변환은 QGIS(PROJ) 결과와 4,469개 꼭짓점에서 최대 5.1e-9 m, UTM 왕복 3.3e-9 m, ENU 왕복 2.4e-9 m입니다.
> 기호: (E, N) UTM m, (φ, λ) deg, (x, y, z) frame 기준 국부 ENU m. DEM 정표고는 타원체 높이로 씁니다(P1-A31).

- UF-ID: UF-11-01
- Parent IF: IF-11
- Goal: 단일 밴드 float32 GeoTIFF를 읽어 정점 좌표·CRS·nodata를 가진 GeoRaster를 만든다
- I/O Contract:
    Input:
      - file: str, 상대 경로면 base_dir 기준
      - base_dir: Path | None
    Output:
      - raster: GeoRaster, heights float32 [rows, cols] m, post_x float64 [cols], post_y float64 [rows](UTM이면 m, EPSG 4326이면 deg), crs int, nodata float | None, raster_type ∈ {point, area}, file str, sha256 str(64자리)
- Algorithm Summary:
    PIL로 열어 모드 "F"(float32)·밴드 1개를 확인하고 배열을 읽습니다. 태그 ModelPixelScale(33550)의 (Δx, Δy), ModelTiepoint(33922)의 (i, j, 0, X, Y, 0) 하나에서 post_x = X + (c − i)·Δx, post_y = Y − (r − j)·Δy입니다.
    GeoKeyDirectory(34735)에서 1025(GTRasterType: 1 = PixelIsArea, 2 = PixelIsPoint), 3072(투영 EPSG) 또는 2048(지리 EPSG)을 읽고, PixelIsArea면 post를 반 셀(+Δx/2, −Δy/2) 옮깁니다. GDAL_NODATA(42113) 문자열을 float로 읽습니다. 파일 바이트의 SHA-256을 기록합니다.
- Edge Cases:
    - 파일 없음·읽기 실패: ConfigError(key="…dem.file", violated_rule="source_unreadable")
    - TIFF가 아님(PNG 등), 밴드 둘 이상, float32가 아님, ModelTransformation(34264) 있음, tiepoint 둘 이상: ConfigError(violated_rule="unsupported_format")
    - EPSG가 4326·326xx·327xx 밖이거나 GeoKey에 없음: ConfigError(violated_rule="unsupported_crs")
    - nodata 태그 없음: nodata = None(모든 값 유효)
    - 실제 dem_clip.tif: 64행 × 62열, EPSG 32652, PixelIsPoint, 마지막 정점 열 E = 335272.99 m
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_geo_input.py::test_dem_clip_reads_posts_crs_and_statistics
      - tests/unit/test_geo_input.py::test_pixel_is_area_shifts_posts_half_cell
      - tests/unit/test_geo_input.py::test_geotiff_format_and_crs_errors_raise_rules
      - tests/unit/test_geo_input.py::test_missing_nodata_tag_means_all_valid
      - tests/unit/test_geo_input.py::test_truncated_dem_and_gpkg_without_geometry_column_raise_rules
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-02
- Parent IF: IF-11
- Goal: GeoPackage의 건물 표에서 도형(WKB)과 높이·층수·용도 속성을 읽는다
- I/O Contract:
    Input:
      - file: str, 상대 경로면 base_dir 기준; base_dir: Path | None
      - table: str | None
    Output:
      - rows: list[GeoBuildingRow], 표의 fid 오름차순
      - crs: int, EPSG; table: str, 실제로 읽은 표 이름
- Algorithm Summary:
    sqlite3(읽기 전용 URI)로 gpkg_contents에서 data_type = features인 표를 고르고(table이 없으면 하나여야 함), gpkg_geometry_columns·gpkg_spatial_ref_sys에서 도형 열과 EPSG를 얻습니다.
    도형 BLOB은 "GP" 머리(버전, 플래그의 envelope 종류 0 ~ 4 → 0/32/48/48/64바이트, 빈 도형 비트) 뒤 WKB입니다. 바이트 순서 표시를 따라 Polygon(3)·MultiPolygon(6)을 풀고, 다른 형(Z·M 포함 코드 1000·2000·3000 단위)은 geom_type만 남깁니다.
    속성 height, building:levels, building, osm_id(없는 열은 None)는 문자열 그대로 둡니다.
- Edge Cases:
    - 파일 없음·SQLite가 아님: ConfigError(key="…buildings.file", violated_rule="source_unreadable")
    - features 표가 여럿인데 table 없음: ConfigError(key="…buildings.table", violated_rule="missing_required"); table이 없는 이름: ConfigError(violated_rule="invalid_choice")
    - 표의 EPSG가 4326·326xx·327xx 밖: ConfigError(violated_rule="unsupported_crs")
    - 빈 도형(플래그 비트)·Point 등: 행은 남기고 geom_type = "Empty" | "Point" …, parts = []
    - 실제 buildings_raw.gpkg: features 표 둘, table "buildings"면 563행(MultiPolygon 3행, height 172행, building:levels 184행)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_geo_input.py::test_gpkg_reads_563_rows_with_attributes
      - tests/unit/test_geo_input.py::test_gpkg_two_feature_tables_need_table
      - tests/unit/test_geo_input.py::test_wkb_byte_order_multipolygon_and_other_types
      - tests/unit/test_geo_input.py::test_polygon_without_rings_decodes_to_no_parts
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-03
- Parent IF: IF-11
- Goal: WGS84 UTM 좌표와 측지 좌표를 Krüger 6차 급수로 서로 바꾼다
- I/O Contract:
    Input:
      - E, N: ndarray float64, m, [n] (역변환) 또는 φ, λ: ndarray float64, deg, [n] (정변환), 유한
      - zone: int ∈ [1, 60]; north: bool
    Output:
      - 반대쪽 좌표: ndarray float64, [n] × 2
- Algorithm Summary:
    n = f/(2 − f), A = a/(1 + n)·(1 + n²/4 + n⁴/64 + n⁶/256), α_j·β_j(j = 1 … 6)는 Karney 2011 식 (35)·(36)의 계수입니다. 정변환은 등각 위도 τ′ → (ξ′, η′) → x = η′ + Σα_j cos 2jξ′ sinh 2jη′, y = ξ′ + Σα_j sin 2jξ′ cosh 2jη′, E = 500 km + k0·A·x, N = k0·A·y(남반구는 + 10⁷ m)입니다.
    역변환은 β 급수로 (ξ′, η′)를 구하고 τ′에서 τ를 Newton 6회로 풉니다(수렴 1e-15). k0 = 0.9996, 중앙 자오선 = 6·zone − 183°입니다.
- Edge Cases:
    - 비유한 입력, zone ∉ [1, 60]: ConfigError(violated_rule="out_of_range")(IF-11 안에서는 내부 불변식 위반)
    - 중앙 자오선 위(η′ = 0): 급수가 그대로 성립, 특별 처리 없음
    - 남반구(north = false): 가짜 북향 10⁷ m를 더하고 뺌
    - 실제 자료 4,469개 꼭짓점: QGIS 결과와 1 mm 이내(REQ-037, 설계 확인 5.1e-9 m)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_geo_coordinates.py::test_utm_round_trip_within_1e6_m
      - tests/unit/test_geo_coordinates.py::test_central_meridian_scale_and_false_easting
      - tests/unit/test_geo_coordinates.py::test_southern_hemisphere_false_northing
      - tests/unit/test_geo_coordinates.py::test_geodetic_enu_round_trip_with_uf_06_04
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-04
- Parent IF: IF-11
- Goal: region이나 포함 건물 윤곽과 겹치는 DEM 셀을 국부 ENU 삼각형 메시로 만든다
- I/O Contract:
    Input:
      - raster: GeoRaster (UF-11-01)
      - region: {center_lat_deg, center_lon_deg, size_m [w, h] m}
      - cover_xy: list[ndarray float64 [n, 2] m], 함께 덮을 다각형(ENU, 포함 건물 윤곽), 빈 목록 가능
      - frame: EnuFrame
    Output:
      - terrain: MeshSource(kind "geo_dem", vertices_m float64 [V, 3] ENU, triangles int64 [T, 3] 위에서 반시계, tri_group 0, group_names ("ground",), sha256 = DEM sha256)
      - dem_index: ndarray int32, [V, 2] (원천 DEM 행, 열)
      - terrain_info: dict {n_cells, n_triangles, height_range_m [2], dem_cells_with_buildings}
- Algorithm Summary:
    모든 정점을 (UTM이면 UF-11-03 역변환 →) 측지 → ENU(UF-06-04, h = DEM 값)로 옮깁니다. 셀 (r, c)의 네 정점 사각형(ENU 수평 투영)이 region 사각형(중심 ENU, 축 정렬 w × h)이나 cover_xy 다각형과 겹치면 고릅니다(분리축 판정, 경계 접촉 포함).
    고른 셀은 대각선 (r, c)–(r+1, c+1)로 삼각형 둘을 만들고 위에서 반시계로 감습니다. 꼭짓점은 처음 나온 순서로 번호를 매기고 같은 정점은 공유합니다.
- Edge Cases:
    - region 사각형이 정점 범위(첫·마지막 정점) 밖으로 나감: ConfigError(key="…region", violated_rule="out_of_range")
    - 고른 셀에 nodata: ConfigError(key="…dem.file", violated_rule="out_of_range", detail에 (행, 열))
    - 평탄 DEM: 모든 법선과 국부 천정 사이 각 ≤ 1e-4 rad(곡률 약 6.5e-5 rad)
    - UTM 격자 동쪽 10 % 경사 DEM: 법선이 평면 법선을 수렴각 γ만큼 돌린 값과 2e-4 rad 이내
    - 꼭짓점의 원천 DEM 값은 파일 값과 비트 동일(dem_index로 확인)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_geo_terrain.py::test_flat_dem_normals_within_1e4_rad_and_region_covered
      - tests/unit/test_geo_terrain.py::test_tilted_dem_normal_rotated_by_convergence
      - tests/unit/test_geo_terrain.py::test_cells_cover_region_and_building_footprints
      - tests/unit/test_geo_terrain.py::test_nodata_and_region_outside_dem_raise
      - tests/unit/test_geo_terrain.py::test_vertex_dem_values_bit_identical_and_enu_exact
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-05
- Parent IF: IF-11
- Goal: 건물 행의 높이·층수·용도 속성에서 규칙 높이와 그 출처를 정한다
- I/O Contract:
    Input:
      - row: GeoBuildingRow (height_raw, levels_raw, building)
      - height_rule: {floor_m float64 m > 0, default_levels dict[str, int ≥ 1](other 포함)}
    Output:
      - height_m: float64, m, > 0
      - height_source: str ∈ {osm_height, levels, default}
      - levels: int | None
      - reason: str | None, 해석할 수 없던 값의 설명
- Algorithm Summary:
    height_raw가 유한한 양의 실수 문자열(앞뒤 공백 허용, 단위 표기 없음)이면 그 값과 osm_height입니다. 아니면 levels_raw가 양의 정수 문자열이면 levels × floor_m와 levels입니다. 둘 다 아니면 default_levels.get(building, default_levels["other"]) × floor_m와 default입니다.
    해석할 수 없던 값(예: "abc", "0", "-3", "12 m")은 reason에 "height 'abc' not a positive number"처럼 남깁니다.
- Edge Cases:
    - height "20": 20 m, osm_height
    - height 없음, levels "5": 14 m(floor 2.8), levels
    - 둘 다 없음, building "house": 5.6 m, default
    - height "abc", levels "4": 11.2 m, levels, reason에 "abc"
    - building이 None이거나 default_levels에 없음: other 사용
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_geo_buildings.py::test_height_rule_order_and_reasons
      - tests/unit/test_geo_buildings.py::test_default_levels_per_building_type
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-06
- Parent IF: IF-11
- Goal: 건물 행의 윤곽을 정리해 지형 위 LOD1 각기둥(building 표적)과 BuildingRecord를 만든다
- I/O Contract:
    Input:
      - row: GeoBuildingRow; height: (height_m, height_source, levels, reason), UF-11-05 출력
      - crs: int, EPSG; frame: EnuFrame
      - terrain: MeshSource(UF-11-04 출력, vertices_m float64 [V, 3] ENU, triangles int64 [T, 3])
      - region: {중심 ENU [2], size_m [2]}; dem_bounds: 정점 범위(입력 CRS)
      - geo_id: str; walls, roof: surface dict
    Output:
      - items: list[tuple[dict | None, BuildingRecord]], 조각마다 하나(윤곽 중심이 region 밖이면 빈 목록). 도형이 Polygon·MultiPolygon이 아니거나 비어 있는 행은 region과 무관하게 reason 항목 하나 (3-Gate 2026-12-16)
- Algorithm Summary:
    조각마다 바깥 고리를 ENU 수평 좌표로 옮기고 넓이 중심이 region 밖이면 그 조각을 건너뜁니다. 닫는 꼭짓점과 앞 꼭짓점에서 1 cm 미만인 꼭짓점을 빼고, 부호 넓이가 음수면 뒤집어 반시계로 맞춥니다.
    꼭짓점 < 3, 자기 교차(UF-03-03과 같은 단순 다각형 판정), 입력 CRS에서 꼭짓점 하나라도 DEM 정점 범위 밖이면 included = false와 reason("invalid footprint", "footprint outside DEM")을 남깁니다. 도형이 Polygon·MultiPolygon이 아니면 reason "unsupported geometry"입니다.
    base_z = 윤곽 변 위 지형 최솟값(꼭짓점과, 변이 지형 삼각형 모서리와 만나는 점의 지형 높이), roof_z = max(중심의 지형 높이, base_z) + height_m입니다. 지형 높이는 수평 위치가 들어 있는 삼각형 면의 무게중심 보간입니다. building 표적은 {id, kind "building", footprint_m, base_z_m = base_z, height_m = roof_z − base_z, walls = [walls] × 변 수, roof}입니다.
- Edge Cases:
    - 자기 교차(나비넥타이): included = false, reason "invalid footprint"
    - 두 조각 MultiPolygon: 조각마다 하나(`:b<fid>_0`, `:b<fid>_1`)
    - 안뜰이 있는 Polygon: 바깥 고리만, holes = 안 고리 수
    - 실제 fid 289(꼭짓점이 DEM보다 7.8 m 동쪽): reason "footprint outside DEM"
    - 비탈: base_z ≤ 변 위 모든 지형 높이, roof_z − base_z ≥ height_m
    - 포함 건물의 윤곽 넓이 = 입력 바깥 고리의 ENU 넓이(상대 오차 ≤ 1e-9)
    - 고리 없는 Polygon 조각: included = false, reason "empty polygon" (3-Gate 2026-12-16)
    - 꼭짓점에 비유한 값(NaN 등): included = false, reason "non-finite vertex"(장면 오류가 아님) (3-Gate 2026-12-16)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_geo_buildings.py::test_footprint_cleanup_and_exclusions
      - tests/unit/test_geo_buildings.py::test_base_follows_terrain_along_edges
      - tests/unit/test_geo_buildings.py::test_roof_never_below_rule_height
      - tests/unit/test_geo_buildings.py::test_footprint_area_preserved
      - tests/unit/test_geo_buildings.py::test_unusual_rows_become_reasons_not_errors
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-07
- Parent IF: IF-11
- Goal: 지리 자료 읽기부터 지형·건물까지 조립해 GeoScene을 만든다
- I/O Contract:
    Input:
      - geo: dict, 정규화한 geo 표적
      - frame: EnuFrame; base_dir: Path | None
    Output:
      - geo_scene: GeoScene(if_list.md 공통 데이터형)
- Algorithm Summary:
    UF-11-01·UF-11-02로 읽고, 행마다 윤곽을 정리해(UF-11-06 앞부분) 중심이 region 안이고 단순하며 꼭짓점이 DEM 안인 윤곽을 cover_xy로 모읍니다. region과 cover_xy로 UF-11-04를 한 번 불러 지형을 만들고, 그 지형으로 행마다 UF-11-05·UF-11-06을 불러 바닥·지붕을 정합니다. region 경계에 걸친 건물도 지형이 덮습니다 (3-Gate 2026-12-16).
    records는 표 행 순서(조각마다 한 항목), buildings는 포함 건물만, footprints_xy는 포함 건물 윤곽입니다. source에 두 파일의 sha256·crs·table, region과 terrain_info를 채웁니다. P1-5 개정(2026-12-17): land_cover가 있으면 UF-11-08로 읽고, region 사각형의 측지 범위를 덮는지(out_of_range), 화소 중심 기준 영역 안 분류별 화소 수(class_pixels, codes_in_region), 그 코드가 모두 분류표에 있는지(missing_required, detail에 코드), 지형 정점 위치의 nodata 분류(out_of_range)를 확인해 GeoScene.land_cover에 둡니다. 없으면 경로 불변입니다.
    3-Gate(2026-12-18): 지형 메시는 region 사각형보다 넓습니다. 그래서 모든 지형 정점에서 래스터 덮임(out_of_range, '…terrain mesh'), nodata(out_of_range), 분류표 유무(missing_required)를 확인하고, 정점의 코드를 codes_in_region에 더합니다(class_pixels는 그대로 영역 안 화소 수).
- Edge Cases:
    - 포함 건물 0동: buildings = [], 지형만(오류 아님)
    - 같은 입력 두 번: GeoScene 비트 동일(방어 시험)
    - 포함 건물의 모든 꼭짓점이 지형 메시 수평 투영 안(방어 시험)
    - 하위 UF의 ConfigError는 key 앞에 "scene.targets[<i>]"를 붙여 그대로 올림
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_land_cover_input.py::test_terrain_vertices_outside_the_region_are_checked
      - tests/unit/test_land_cover_input.py::test_raster_must_cover_the_terrain_mesh
      - tests/unit/test_geo_buildings.py::test_geo_scene_is_deterministic
      - tests/unit/test_geo_buildings.py::test_footprints_lie_on_terrain_mesh
      - tests/unit/test_geo_buildings.py::test_no_included_building_gives_terrain_only
      - tests/unit/test_geo_buildings.py::test_file_errors_are_reported_under_the_target_key
      - tests/unit/test_land_cover_input.py::test_geo_scene_land_cover_coverage_and_table_checks
    Chain Verification:
      - tests/integration/test_land_cover_assignment_integration.py::test_georeg0_class_fractions_match_terrain_area
      - tests/integration/test_geo_scene_integration.py::test_georeg0_terrain_and_buildings
      - tests/integration/test_geo_reference_data_integration.py::test_reference_copies_read_and_convert
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


### P1-5 추가 (2026-12-17)

- UF-ID: UF-11-08
- Parent IF: IF-11
- Goal: 토지 피복 분류와 수관 높이 GeoTIFF를 읽어 같은 격자의 LandCover로 만든다
- I/O Contract:
    Input:
      - spec: dict {file: str, canopy_height: {file, codes [int], min_height_m float64 > 0} | None, classes: dict[int, dict]}
      - base_dir: Path | None
    Output:
      - land_cover: LandCover(classes uint8 [rows, cols], canopy_m uint8 [rows, cols] | None, lon0_deg, lat0_deg, step_deg, files [{path, sha256}], class_table, canopy_codes, min_height_m)
- Algorithm Summary:
    PIL로 단일 밴드 uint8(mode L 또는 P), ModelTiepoint·ModelPixelScale·GeoKeyDirectory를 읽어 EPSG 4326·회전 없음·정사각 화소를 확인합니다(UF-11-01과 같은 태그 판독, 형식만 uint8). 원점은 tie 점(PixelIsArea 모서리)입니다.
    수관 높이 파일은 원점·화소 크기(1e-12° 안)·행열 수가 분류 파일과 같아야 합니다. sha256은 파일 바이트입니다.
- Edge Cases:
    - 파일 없음·읽기 실패: ConfigError(key="…land_cover.file", violated_rule="source_unreadable")
    - uint8 단일 밴드가 아님·회전 변환·태그 없음: ConfigError("unsupported_format")
    - EPSG 4326이 아님(예: 32652): ConfigError("unsupported_crs")
    - 두 파일의 원점·화소 크기·행열 수가 다름: ConfigError(key="…canopy_height.file", violated_rule="conflicting_fields")
    - canopy_height.codes에 분류표에 없는 코드: ConfigError("missing_required")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_land_cover_input.py::test_land_cover_reader_matches_pil_and_tie_point
      - tests/unit/test_land_cover_input.py::test_land_cover_reader_rejects_crs_grid_and_format
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-09
- Parent IF: IF-11
- Goal: ENU 점의 토지 피복 분류와 수관 높이·출처를 조회한다
- I/O Contract:
    Input:
      - land_cover: LandCover
      - points_enu: float64 [n,3] m
      - frame: EnuFrame
    Output:
      - codes: uint8 [n]
      - canopy_h_m: float64 [n] m(volume 분류만, 그 밖 0)
      - source: int8 [n] ∈ {0 없음, 1 data, 2 default, 3 clipped}
- Algorithm Summary:
    ENU → 측지(UF-06-04, 점 높이 그대로) → 화소 (⌊(lat0 − lat)/step⌋, ⌊(lon − lon0)/step⌋). canopy_codes 분류는 canopy_m 값(255·min_height_m 미만이면 분류 canopy_height_m, 출처 2; 60 초과면 60, 출처 3; 그 밖 출처 1), 다른 volume 분류는 canopy_height_m(출처 2).
- Edge Cases:
    - n = 0: 빈 배열 셋
    - 화소가 래스터 밖: ValueError(UF-11-07이 영역 덮임을 보장하므로 내부 불변식 위반)
    - 화소 경계 위의 점: 내림(⌊⌋) 규칙으로 정해짐(경계 1 mm 안은 시험에서 뺌, REQ-043)
    - 분류 코드가 표에 없는 kind(nodata 0 포함): 코드 그대로 돌려주고 판정은 호출자(UF-11-07, UF-03-27)가 함
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_land_cover_input.py::test_lookup_codes_on_synthetic_raster
      - tests/unit/test_land_cover_input.py::test_lookup_canopy_height_sources_default_and_clip
      - tests/unit/test_land_cover_input.py::test_georeg0_region_class_counts
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


## IF-12 — 장면 정답 지도 (2026-12-14)

> 기하: 직선 궤적선 L(t) = O + t·d̂(O = 처리 개구 중심 펄스 위치, d̂ = 그 속도 방향)입니다. 점 X의 영 도플러 좌표는 s(X) = (X − O)·d̂, 거리는 ρ(X) = |X − O − s(X)·d̂|, 영 도플러 레이더 위치는 R(X) = O + s(X)·d̂입니다. 화소 (x_p, y_p, z_g)는 s_p = s(P), ρ_p = ρ(P)입니다.
> 독립성: IF-10, UF-03-19 ~ UF-03-23, IF-04를 import하지 않습니다(import 그래프 검사 대상). CPU NumPy만 씁니다.

- UF-ID: UF-12-01
- Parent IF: IF-12
- Goal: 화소마다 같은 영 도플러 좌표·같은 거리에 놓인 지형 면 위의 점을 찾는다
- I/O Contract:
    Input:
      - terrain_tri: ndarray float64, m, [T, 3, 3] (ENU)
      - grid: BPGrid, x_m [Nx], y_m [Ny], z_m 스칼라
      - track_origin_m: ndarray float64, m, [3]; track_dir: ndarray float64, [3] 단위벡터
    Output:
      - point: ndarray float64, m, [Ny, Nx, 3] (NaN = 지형점 없음)
      - n_points: ndarray int16, [Ny, Nx]
      - foldover_pixels: int, n_points ≥ 2인 화소 수
- Algorithm Summary:
    삼각형마다 세 꼭짓점의 (s, ρ) 범위로 후보 화소를 줄이고, 화소의 영 도플러면 {X : s(X) = s_p}로 삼각형을 잘라 선분을 얻습니다. 그 선분 위에서 ρ(X) = ρ_p인 점을 이차식으로 풀어 [0, 1] 안의 근만 남깁니다.
    한 화소에 근이 여럿이면(지형 겹침) z가 가장 큰 점을 point에 두고 n_points에 개수를 셉니다. 같은 점이 이웃 삼각형 모서리에서 두 번 나오면 하나로 셉니다(좌표를 1e-6 m 격자로 반올림해 같은 값이면 같은 점). 근은 바라보는 쪽(격자 화소들의 평균 측면) 점만 남깁니다. 궤적선 반대편의 거울 근은 버립니다 (3-Gate 2026-12-16).
- Edge Cases:
    - 평탄 지형(z = z_g): point = 화소 중심(차 ≤ 1e-9 m), n_points = 1
    - 북쪽으로 10 % 오르는 합성 DEM: point의 z가 같은 조건을 지형 메시에서 이분법으로 따로 푼 값과 0.01 m 이내
    - 지형 겹침(레이더 쪽으로 급한 비탈): 가장 높은 점, foldover_pixels에 셈
    - 화소가 지형 메시 밖: NaN, n_points = 0
    - track_dir가 단위벡터가 아님(|‖d̂‖ − 1| > 1e-9)·비유한: TruthMapError(map="geometry")
    - track_dir에 수직 성분이 있음: 수평으로 투영해 씀(P1-A35). metadata.truth_maps.track_dir도 수평 단위벡터
    - grid.x_m·y_m·z_m에 비유한 값: TruthMapError(map="geometry") (3-Gate 2026-12-16)
    - 지형이 궤적선 양쪽에 걸침: 바라보는 쪽 점만, 거울 근은 세지 않음 (3-Gate 2026-12-16)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_truth_maps.py::test_flat_terrain_points_lie_under_pixels
      - tests/unit/test_truth_maps.py::test_tilted_plane_height_matches_bisection
      - tests/unit/test_truth_maps.py::test_foldover_keeps_highest_point_and_counts
      - tests/unit/test_truth_maps.py::test_pixels_outside_terrain_are_nan
      - tests/unit/test_truth_maps.py::test_terrain_across_the_track_keeps_look_side_points
      - tests/unit/test_truth_maps.py::test_nonfinite_grid_raises_geometry
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-02
- Parent IF: IF-12
- Goal: 점에서 그 영 도플러 레이더 위치까지의 선분이 건물 각기둥이나 지형에 막히는지 판정한다
- I/O Contract:
    Input:
      - start: ndarray float64, m, [n, 3]; end: ndarray float64, m, [n, 3] (점마다 영 도플러 레이더 위치)
      - prisms: list[(footprint float64 [m, 2] m 반시계, base_z float64 m, roof_z float64 m)]
      - terrain_tri: ndarray float64, m, [T, 3, 3]
      - skip_prism: ndarray int32, [n] (−1 = 없음, 자기 건물 제외용)
    Output:
      - blocked: ndarray bool, [n]
- Algorithm Summary:
    각기둥: 선분의 수평 투영이 윤곽 변과 만나는 매개변수 t마다 그 점의 높이가 [base_z, roof_z] 안이면 벽에 막힘이고, 선분이 지붕 높이 roof_z를 지나는 t의 수평 위치가 윤곽 안이면 지붕에 막힘입니다. 시작점 쪽 t ≤ 1e-9는 제외합니다.
    지형: 시작점을 1e-6 m 위로 띄운 선분과 지형 삼각형의 교차를 Möller–Trumbore로 판정합니다(양면, 1e-9 < t < 1). 후보는 삼각형 수평 경계 상자와 선분 수평 경계 상자의 겹침으로 줄입니다. IF-10의 BVH·교차 커널과 독립 구현입니다.
- Edge Cases:
    - 시작점이 지형 위(지형점): 자기 삼각형에 막히지 않음(1e-6 m 띄움)
    - 선분이 각기둥 모서리를 정확히 지남: 막힘으로 셈(경계 포함)
    - skip_prism ≥ 0: 그 각기둥은 판정에서 뺌(벽·지붕 점의 자기 건물)
    - 빈 입력 n = 0: 빈 배열
    - 상자 건물 뒤 지면 점: 막힘, 앞 지면 점: 안 막힘(BOX0 해석 구간과 일치)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_truth_maps.py::test_segment_blocked_by_box_prism_walls_and_roof
      - tests/unit/test_truth_maps.py::test_segment_blocked_by_terrain_ridge
      - tests/unit/test_truth_maps.py::test_skip_prism_and_start_on_terrain
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-03
- Parent IF: IF-12
- Goal: 레이더를 향하고 가리지 않은 건물 벽·지붕 점이 결상되는 화소를 표시한다
- I/O Contract:
    Input:
      - prisms: list[(footprint, base_z, roof_z)], terrain_tri float64 [T, 3, 3]
      - grid: BPGrid; track_origin_m float64 [3]; track_dir float64 [3]
    Output:
      - layover: ndarray uint8, [Ny, Nx] ∈ {0, 1}
      - material_building: ndarray uint8, [Ny, Nx] ∈ {0, 2 지붕, 3 벽}
- Algorithm Summary:
    벽(변 × [base_z, roof_z])과 지붕(윤곽 다각형 @ roof_z)을 표본화합니다. 표본 간격은 면의 두 축마다, 한 걸음이 영상에서 0.5 화소 이하로 움직이도록 국부 차분으로 정합니다. 그래서 따로 받는 spacing 입력과 그 오류는 없습니다 (3-Gate 2026-12-16). 점 X마다 바깥 법선 n̂와 û = unit(R(X) − X)로 n̂·û > 0인 점만 남기고, UF-12-02(skip_prism = 자기 건물, 지형 포함)로 막히지 않은 점을 고릅니다.
    고른 점을 (s(X), ρ(X))에서 가장 가까운 화소((s, ρ) → 화소 중심의 (s_p, ρ_p) 격자 역보간)에 떨어뜨려 layover = 1로 두고, material_building은 지붕(2)이 벽(3)보다 우선입니다.
- Edge Cases:
    - BOX0(높이 10 m, 45°): layover 구간 [y_f, y_f + h·cot θ_i]가 해석값 ±1 지거리 셀
    - 뒷벽·옆벽(n̂·û ≤ 0): 결상되지 않음
    - 앞 건물에 가린 뒷 건물의 벽 아래쪽: 표시되지 않음
    - 결상 위치가 격자 밖: 버림
    - 격자 간격이 해상도보다 거침: 표본 걸음은 0.5 화소 이하라 결상 구간에 구멍이 없음 (3-Gate 2026-12-16)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_truth_maps.py::test_box_layover_interval_and_roof_priority
      - tests/unit/test_truth_maps.py::test_back_and_side_walls_not_imaged
      - tests/unit/test_truth_maps.py::test_occluded_wall_points_not_marked
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-04
- Parent IF: IF-12
- Goal: 지형점·가림·layover를 조립해 TruthMaps 다섯 지도를 만든다
- I/O Contract:
    Input:
      - geo_scene: GeoScene
      - grid: BPGrid; track_origin_m float64 [3]; track_dir float64 [3]
    Output:
      - truth: TruthMaps(if_list.md 공통 데이터형)
- Algorithm Summary:
    UF-12-01로 지형점을 구하고, 지형점을 담는 포함 건물(수평 투영, 윤곽 안)을 찾아 building = records 순번(1부터)으로 둡니다. 윤곽 밖 지형점은 UF-12-02(skip 없음)로 shadow를 정하고, 윤곽 안 지형점의 shadow는 0입니다.
    UF-12-03의 layover·material_building을 쓰고, material = material_building > 지면(1, 윤곽 밖 지형점이 있는 화소) > 0 순서입니다. terrain_height = 지형점 z(float32, 없으면 NaN), legend와 궤적선, foldover_pixels를 채웁니다. 같은 장면의 다른 표적(점, 면, building·mesh)은 지도에 넣지 않고, IF-09가 그 id를 omitted_targets에 적습니다 (3-Gate 2026-12-16). P1-5 개정(2026-12-17): GeoScene.land_cover가 있으면 UF-12-05를 불러 material, canopy_height_m, land_cover_code를 채웁니다. 없으면 두 지도는 None이고 경로 불변입니다. P2-1 개정(2026-12-18): flight_plan이면 track_dir을 개구 중심 펄스의 순간 속도 대신 PlatformState.aperture_ref(u_ref)의 수평 방향으로 둡니다(track_origin_m은 그대로 개구 중심 펄스 위치). flight_plan이 아니면 지금 그대로입니다. 자세 지향과 truth_maps는 IF-01이 거부하므로 여기 오지 않습니다. 구현 반영(2026-12-19): 선택 규칙은 `runner.core.truth_track(ps)`(개구 중심 펄스 위치, flight_plan이면 u_ref, 아니면 그 펄스 속도 방향)입니다.
- Edge Cases:
    - geo_scene None: TruthMapError(map="input")
    - 지도 다섯의 크기 = [Ny, Nx](방어 시험)
    - building ≠ 0인 화소는 shadow = 0(방어 시험)
    - 같은 입력 두 번: 비트 동일, 백엔드와 무관(CPU만)
    - (P2-1) flight_plan + 난류에서 개구 중심 펄스 속도가 u_ref와 0.6° 다름: track_dir = u_ref(정답 기하에 흔들림 없음)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/unit/test_truth_maps.py::test_truth_maps_shapes_and_building_shadow_exclusive
      - tests/unit/test_truth_maps.py::test_truth_maps_deterministic
      - tests/unit/test_truth_maps.py::test_missing_geo_scene_raises
      - tests/unit/test_truth_maps.py::test_truth_maps_without_land_cover_unchanged
      - tests/unit/test_truth_maps.py::test_flight_plan_track_dir_from_aperture_ref
    Chain Verification:
      - tests/integration/test_truth_maps_integration.py::test_box0_truth_intervals
      - tests/integration/test_truth_maps_integration.py::test_tilted_plane_truth_heights
      - tests/integration/test_truth_maps_integration.py::test_georeg0_truth_maps_written
      - tests/integration/test_truth_maps_integration.py::test_truth_maps_record_omitted_targets
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha


### P1-5 추가 (2026-12-17)

- UF-ID: UF-12-05
- Parent IF: IF-12
- Goal: 정답 지도의 지형 점에 토지 피복으로 식생·물 재질, 수관 높이, 분류 코드를 채운다
- I/O Contract:
    Input:
      - points: float64 [Ny,Nx,3] m(UF-12-01 지형 점, NaN = 없음)
      - land_cover: LandCover
      - frame: EnuFrame
      - material: uint8 [Ny,Nx] ∈ {0, 1, 2, 3}(지붕·벽·지면을 채운 것)
    Output:
      - material: uint8 [Ny,Nx] ∈ {0, 1, 2, 3, 4, 5}
      - canopy_height_m: float32 [Ny,Nx] m ≥ 0
      - land_cover_code: uint8 [Ny,Nx](지형 점의 분류 코드, 지형 점 없음·지붕·벽 화소 0)
- Algorithm Summary:
    지형 점이 있는 화소마다 UF-11-09로 분류를 구해, material = 1인 화소만 volume이면 4, water면 5로 바꿉니다(지붕 > 벽 > 식생·물 > 지면). canopy_height_m = volume 화소의 h_v, 그 밖 0. land_cover_code = material이 1·4·5인 화소의 분류 코드, 그 밖 0. IF-03을 import하지 않습니다.
- Edge Cases:
    - 지형 점이 없는 화소(NaN): material·canopy 그대로(0)
    - land_cover가 None: 호출하지 않음(UF-12-04가 canopy_height_m = None)
    - shape 불일치: TruthMapError(map="land_cover")
    - 지붕·벽 화소는 분류와 무관하게 그대로
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/unit/test_truth_maps.py::test_land_cover_truth_sets_vegetation_water_and_height
      - tests/unit/test_truth_maps.py::test_land_cover_truth_keeps_roof_and_wall_priority
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha
