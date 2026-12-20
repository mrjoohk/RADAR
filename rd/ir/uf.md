# Unit Functions — IR 센서 모의기 (irsim) P0·P1

> 입력: `rd/ir/if_decomposition.md`(UF 후보 86개), `rd/ir/if_list.md`(공통 규약·공유 자료형·D-IR1 ~ D-IR8), `rd/ir/requirements.md`(REQ-001 ~ REQ-020)
> ID 범위: 이 폴더 전용입니다(RADAR `rd/uf.md`와 별개).
> 상태: 모든 UF는 PLANNED입니다(구현 전).
> 표기: (P1)은 thermal 절 또는 P1 소재가 있을 때만 호출되는 UF입니다. 시험 경로는 `tests/ir/`입니다. 공유 자료형의 필드 정의는 if_list.md가 정본이고, 아래 I/O는 그 이름을 씁니다.

## config 키 정본 (구현 정본은 `src/irsim/config/schema.py`)

| 절 | 키(기본값) |
|---|---|
| run | seed int ≥ 0 (0), backend ∈ {auto, cpu, gpu} (auto), gpu_fallback ∈ {allow, forbid} (allow) |
| output | format ∈ {npy, hdf5} (npy), truth: list ⊆ {material_id, object_id, temperature_k, range_m, sunlit, view_zenith_deg, v_sky} (전체), face_temperature: bool (false, P1만) |
| scene | origin{lat_deg, lon_deg, h_m (0)} (필수), time_utc: str ISO 8601 `Z` 또는 `+00:00` (필수), materials_db: list[str] (["data/materials"]), objects: list (필수, 빈 목록 허용), ground{regions: list ([]), background{material, temperature_k}} (background 필수) |
| scene.objects[] | id (필수, 유일), mesh_path (필수, .obj/.usd/.usda/.usdc/.gltf/.glb), axes ∈ {z_up, y_up} (OBJ 필수, USD·glTF 금지), scale (1.0), position_m [3] ([0,0,0]), yaw_deg·pitch_deg·roll_deg (0), parts{부품 키: {material, temperature_k, thickness_m, back}} (OBJ 필수, 그 밖 선택), mapping_path (없음), temperature_k (없음), temperature_map_path (없음) |
| platform | start_position_m [3], speed_mps, heading_deg — API state_vectors를 주면 이 절이 없어야 함 |
| sensor | preset ∈ {SW0, MW0, LW0} (없음), aim_point_m [3] (필수), supersample s (4), frame{t0_s (0), frame_rate_hz, n_frames (1), times_utc: list[str] (없음), geometry ∈ {track, fixed} (track)}, spectral{band_um [2] \| response{lambda_um[], value[]}, n_lambda (201, 홀수)}, optics{focal_mm, f_number, tau, t_optics_k (293), aberration_sigma_um (0), jitter_urad (0), cos4 (true), optics_emission (true), weight_t_ref_k (300)}, fpa{nx, ny, pitch_um, fill_factor (1.0)}, detector{kind ∈ {photon, bolometer}, …} |
| sensor.detector (photon) | qe (스칼라) 또는 qe_table{lambda_um[], value[]}, t_int_s, well_e, read_noise_e, dark_current_eps, adc_bits, fpn_gain_pct (0), fpn_offset_e (0), dead_fraction (0) |
| sensor.detector (bolometer) | absorptance (스칼라) 또는 absorptance_table, netd_mk, netd_ref_k (300), dn_per_k, adc_bits, fpn_gain_pct (0), fpn_offset_dn (0), dead_fraction (0) |
| render | engine (builtin), shadow_texel_m (= min(gsd_aim_m 두 성분)/(2s)), max_glass_layers (4, [1, 16], REQ-032) |
| atmosphere | model ∈ {none, homogeneous, table} (필수, 기본 없음); homogeneous{extinction_per_km 스칼라 \| {lambda_um[], value[]}, t_air_k, t_air_source ∈ {config, weather} (없음 = config), scale_height_m (2000), diffuse_sun ∈ {none, weather} (none, REQ-041), humidity_source ∈ {none, weather} (없음 = none, REQ-042), water_extinction_per_km 스칼라 \| {lambda_um[], value[]} (1 g/m³당, weather일 때 필수), reference_humidity_gm3 ((0, 60], weather일 때 필수), mixed_extinction_per_km 스칼라 \| {lambda_um[], value[]} ([0, 100], 선택, REQ-043), mixed_scale_height_m (> 0, 없음 = 8000, mixed와 함께만), clouds ∈ {none, weather} (없음 = none, REQ-044), cloud_temperature_offset_k ([0, 80], 없음 = 11, weather와 함께만), cloud_emissivity ((0, 1], 없음 = 1, weather와 함께만)}; table{path} |
| solar | spectrum{model ∈ {blackbody, table} (blackbody), table_path}, pressure_hpa (1013.25), temp_c (15), enabled (true) |
| thermal (P1) | weather_path (필수), dt_s (60), spinup_h (48), mean_reset (true, REQ-039), ground_cell_m (0.5), ground_extent_m [xmin, xmax, ymin, ymax] (객체 경계 상자 + 30 m), max_facet_m (1.0), svf_directions (256), sun_samples_per_facet (16, 제곱수), sample_seed (0), convection{a (2.8), b (3.0); 대류만, A14}, t_env_mode ∈ {scene_mean, air} (scene_mean), enclosures [{object (필수), air_changes_per_hour (필수, [0, 100]), h_inside_wm2k (2.5), parts (선택, REQ-037)}] ([], REQ-031) |

---

## IF-01 — 시나리오 config 검증과 파생량 산출

- UF-ID: UF-01-01
- Parent IF: IF-01
- Goal: config 원본(dict 또는 YAML/JSON 파일)을 읽어 원본과 메모리를 공유하지 않는 dict로 만든다
- I/O Contract:
    Input:
      - config: dict | pathlib.Path | str, 경로면 확장자 ∈ {.yaml, .yml, .json}, UTF-8
    Output:
      - raw_config: dict[str, Any], 깊은 복사본
- Algorithm Summary:
    `radarsim.config.validate.load_config_source`를 호출합니다(중복 키 거부, 최상위 mapping 검사).
    radarsim ConfigError를 잡아 같은 key·violated_rule·detail의 irsim ConfigError로 옮깁니다(원 예외는 __cause__).
- Edge Cases:
    - 파일 없음·읽기 불가: ConfigError(violated_rule="source_unreadable")
    - YAML/JSON 구문 오류·중복 키: ConfigError("parse_error")
    - 최상위가 mapping이 아님·빈 파일: ConfigError("root_not_mapping")
    - 지원하지 않는 확장자: ConfigError("unsupported_format")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_config_validation.py::test_load_ir_config_sources_and_error_mapping
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-02
- Parent IF: IF-01
- Goal: raw_config를 IrConfigSchema에 맞춰 점 표기 키로 펼치고 preset·기본값·단위 변환·범위 검사를 적용한다
- I/O Contract:
    Input:
      - raw_config: dict, UF-01-01 출력
      - schema: IrConfigSchema, 키별 (type, unit, range, default, required), 목록 항목(objects, regions)의 하위 필드 명세 포함
    Output:
      - normalized: Mapping[str, IrConfigValue(value, unit, defaulted: bool, source: str | None)], 길이 m, 파장 m, 각도 rad, 온도 K(예외: solar.temp_c는 굴절식 입력이라 °C 유지), 비율 무차원, 시각 datetime(UTC)
- Algorithm Summary:
    preset이 있으면 SENSSET 값 중 사용자가 주지 않은 키만 채우고 defaulted = true·출처 "preset:<이름>"을 표시합니다. 그다음 재귀로 펼치며 미등록 키를 거부합니다.
    빠진 키는 기본값으로 채우고, 타입 강제는 int → float만 허용합니다. 범위는 변환 전 단위로 검사합니다(assumptions §Boundary Conditions).
    접미사로 변환합니다: _um ×1e-6 m, _mm ×1e-3 m, _deg → rad, _urad ×1e-6 rad, _mk ×1e-3 K, _pct ×1e-2, _per_km ×1e-3 m⁻¹, _h ×3600 s, _hpa·_c·_e·_eps·_dn·_m·_k·_s·_hz·_mps는 그대로입니다. time_utc는 ISO 8601 `Z` 또는 `+00:00`만 받아 datetime(UTC)으로 바꿉니다.
- Edge Cases:
    - 미등록 키(최상위·목록 항목 하위): ConfigError(key=점 표기 키, violated_rule="unknown_key")
    - 필수 키 누락(axes, atmosphere.model, scene.time_utc 등): ConfigError("missing_required")
    - 타입 불일치(문자열 숫자, bool을 숫자로): ConfigError("type_mismatch")
    - NaN·Inf: ConfigError("non_finite")
    - 범위 밖(F/# 0.5, s 20, 온도 100 K, 방사율 1.2): ConfigError("out_of_range")
    - 시간대 없는 time_utc, 형식 오류: ConfigError("parse_error"), 1950–2050 밖: ConfigError("out_of_range")
    - 등록되지 않은 preset 이름: ConfigError("invalid_choice")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_config_validation.py::test_normalize_units_defaults_and_preset
      - tests/ir/unit/test_ir_config_validation.py::test_normalize_rejects_each_violation
      - tests/ir/unit/test_enclosure.py::test_enclosures_config_key
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-03
- Parent IF: IF-01
- Goal: 정규화본의 키 조합 규칙을 검사하고 실행 단계(phase)를 정한다
- I/O Contract:
    Input:
      - normalized: Mapping[str, IrConfigValue], UF-01-02 출력
      - has_state_vectors: bool, API 인자에 외부 궤적이 있는지
    Output:
      - phase: str ∈ {P0, P1}, thermal 절이 있으면 P1
- Algorithm Summary:
    규칙표를 차례로 검사합니다. 규칙은 다음과 같습니다. platform 절과 외부 궤적 중 정확히 하나, frame_rate_hz와 times_utc 중 정확히 하나(n_frames = 1이고 times_utc가 없으면 frame_rate_hz 생략 가능), spectral.band_um과 response 중 정확히 하나, detector.kind별 필수 키, atmosphere.model별 필수 키, solar table이면 table_path, thermal 절이면 weather_path.
    photon이면 t_int_s ≤ 프레임 간격(frame_rate_hz면 1/frame_rate_hz, times_utc면 최소 간격, 프레임 1장이면 검사 없음)을 확인합니다. sun_samples_per_facet은 제곱수여야 합니다. 소재 수준의 온도 누락은 IF-02가 검사합니다.
- Edge Cases:
    - platform 절과 외부 궤적이 모두 있거나 모두 없음: ConfigError(key="platform", violated_rule="conflicting_fields" / "missing_required")
    - band_um과 response가 모두 있음: ConfigError("conflicting_fields")
    - photon인데 well_e 누락, bolometer인데 netd_mk 누락: ConfigError("missing_required")
    - t_int_s > 프레임 간격: ConfigError(key="sensor.detector.t_int_s", violated_rule="out_of_range")
    - sun_samples_per_facet이 제곱수가 아님(예: 10): ConfigError(key="thermal.sun_samples_per_facet", violated_rule="out_of_range")
    - atmosphere.model = table인데 path 없음: ConfigError("missing_required")
    - humidity_source = weather인데 weather_path·water_extinction_per_km·reference_humidity_gm3 중 하나 없음: ConfigError("missing_required"). 뒤의 두 키를 weather 없이 줌: ConfigError("conflicting_fields")(REQ-042)
    - mixed_scale_height_m을 mixed_extinction_per_km 없이 줌: ConfigError("conflicting_fields")(REQ-043)
    - clouds = weather인데 weather_path 없음: ConfigError("missing_required"). cloud_temperature_offset_k·cloud_emissivity를 weather 없이 줌: ConfigError("conflicting_fields")(REQ-044)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_config_validation.py::test_key_combination_rules
      - tests/ir/unit/test_ir_config_validation.py::test_humidity_source_rules
      - tests/ir/unit/test_ir_config_validation.py::test_mixed_gas_rules
      - tests/ir/unit/test_ir_config_validation.py::test_cloud_rules
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-04
- Parent IF: IF-01
- Goal: 센서 분광 응답에서 대역 라벨과 균등 분광 격자·Simpson 구적 가중·검출기 가중을 만든다
- I/O Contract:
    Input:
      - spectral: {band_um: float[2] m 단위 변환 후 | response{lambda_m float64 [Q] 증가, value float64 [Q] ≥ 0}, n_lambda int ∈ [17, 4001] 홀수}
      - detector: {kind, qe | qe_table | absorptance | absorptance_table}
    Output:
      - grid: SpectralGrid(lam_m float64 [L], w_quad float64 [L], resp_rel float64 [L] ∈ [0, 1], qe | absorptance float64 [L])
      - band: str ∈ {SW, MW, LW}
- Algorithm Summary:
    응답이 양수인 구간 [λ_min, λ_max]가 BANDS 한 범위 안에 있으면 그 라벨을 정합니다. λ_j = λ_min + j·Δλ(L점, L 홀수), w_quad는 복합 Simpson 가중 Δλ/3·(1, 4, 2, 4, …, 2, 4, 1)입니다.
    응답 표는 λ_j로 선형 보간하고 최댓값으로 나눠 resp_rel을 만듭니다(band_um이면 1). qe·absorptance 표도 선형 보간하고, 스칼라면 상수 배열입니다.
- Edge Cases:
    - 응답 구간이 두 BANDS 범위에 걸치거나 어느 범위에도 없음: ConfigError(key="sensor.spectral", violated_rule="band_out_of_range")
    - 응답 최댓값 0, 음수 값, λ 비증가: ConfigError("invalid_response")
    - qe 표가 응답 구간을 덮지 않음: ConfigError("table_coverage")
    - n_lambda < 17 또는 짝수: UF-01-02에서 이미 거부(방어적 재검사 시 ConfigError("out_of_range"))
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_spectral_grid.py::test_band_label_grid_and_weights
      - tests/ir/unit/test_spectral_grid.py::test_response_table_interpolation_and_rejections
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-05
- Parent IF: IF-01
- Goal: 모든 프레임 기하에서 IFOV·응시점 GSD·시선 천정각 범위·여유 화소를 계산하고 시야가 지면 아래를 향하는지 검사한다
- I/O Contract:
    Input:
      - normalized: Mapping[str, IrConfigValue], grid: SpectralGrid
      - positions: float64 [K,3] m ENU(모든 프레임 플랫폼 위치, UF-03-07 순수 함수로 계산, geometry = fixed면 같은 행 K개), vel: float64 [K,3] m/s
    Output:
      - derived: IrDerived(ifov_rad = p/f, gsd_aim_m: (float64, float64) = (R·IFOV, R·IFOV/cos θ_v,aim), view_zenith_range_rad, margin_px M int ≥ 4, spectral, band)
- Algorithm Summary:
    M = max(4, ⌈(2.44·λ_max·F + 3·√(σ_ab² + (f·σ_j)²))/p⌉)입니다. 위쪽 기준(UF-03-04 규칙, 실행 전체 고정)을 정한 뒤 모든 프레임 자세에서 여유를 포함한 시야를 9 × 9 광선(UF-03-06)으로 덮습니다. 직선 궤적이 응시점 위를 지나도 중간 프레임을 놓치지 않습니다.
    모든 광선이 dir_z < 0이고 z = 0 평면과 앞쪽(t > 0)에서 만나야 합니다. 교점의 시선 천정각 최소·최대가 view_zenith_range입니다.
    R은 응시점 경사거리이고 θ_v,aim은 응시점 시선 천정각입니다.
- Edge Cases:
    - 한 광선이라도 dir_z ≥ 0: ConfigError(key="sensor.aim_point_m", violated_rule="view_above_horizon")
    - 플랫폼 고도 ≤ 응시점 높이: ConfigError("view_above_horizon")
    - |aim − pos| < 1 m: UF-03-04의 GeometryError("degenerate_pointing")를 그대로 전파
    - 시선 천정각이 89.9°를 넘는 광선: ConfigError("view_above_horizon")(지평선 근접 거부)
    - Hs·Ws = (ny + 2M)s·(nx + 2M)s > 6×10⁷(예: 640 × 512, s = 16) 또는 Hs, Ws 중 하나 > 16384(예: 4096 × 16, s = 4, 래스터 변 상한): ConfigError(key="sensor.supersample", violated_rule="sample_grid_too_large")
    - 위쪽 기준 후보가 모두 어떤 프레임에서 시선과 거의 평행: UF-03-04 select_up_reference의 GeometryError("no_stable_up_reference" / "undefined_roll") 전파
    - K가 커서(10⁴) 자세 계산이 많음: 프레임 위치가 같은 행은 한 번만 계산(fixed면 1회)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_config_validation.py::test_derive_view_quantities_geom_ir0
      - tests/ir/unit/test_ir_config_validation.py::test_view_above_horizon_rejected
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-06
- Parent IF: IF-01
- Goal: 정규화본에서 키 순서와 무관한 SHA-256 config 해시를 계산한다
- I/O Contract:
    Input:
      - normalized: Mapping[str, IrConfigValue]
    Output:
      - config_hash: str, 16진 64자
- Algorithm Summary:
    (키, value, unit) 목록을 키 정렬해 JSON으로 직렬화합니다. float는 repr, datetime은 ISO 8601 UTC, 경로 값은 그 파일의 SHA-256으로 바꿉니다(메시·소재 DB·대기 표·기상 표의 내용이 해시에 들어감).
    직렬화 바이트의 SHA-256을 계산합니다.
- Edge Cases:
    - 같은 내용, 다른 키 순서: 같은 해시
    - 참조 파일 내용이 바뀜(같은 경로): 다른 해시
    - 참조 파일 읽기 실패: ConfigError(key=해당 키, violated_rule="source_unreadable")
    - 디렉터리 경로(materials_db): 그 안 *.yaml을 이름순으로 해시
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_config_validation.py::test_config_hash_order_independent_and_content_sensitive
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-07
- Parent IF: IF-01
- Goal: UF-01-01 ~ 06을 차례로 불러 ValidatedIrConfig를 조립한다
- I/O Contract:
    Input:
      - config: dict | Path | str, has_state_vectors: bool, state_vectors: StateVectors | None
    Output:
      - validated: ValidatedIrConfig(values, config_hash, derived, phase)
- Algorithm Summary:
    로드 → 정규화 → 키 조합 → 분광 격자 → (UF-03-03으로 프레임 시각, UF-03-07로 모든 프레임 위치) → 파생량 → 해시 순서로 부릅니다. 첫 예외를 그대로 전파합니다.
- Edge Cases:
    - 중간 UF 예외: 그대로 전파(감싸지 않음)
    - 같은 입력 두 번 호출: 같은 결과(부작용 없음)
    - 외부 궤적이 프레임 시각을 덮지 않음: UF-03-07의 GeometryError 전파
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_ir_config_validation.py::test_validate_ir_config_returns_frozen_result
    Chain Verification:
      - tests/ir/integration/test_ir_config_to_chain_integration.py::test_valid_configs_pass_and_hash_stable
      - tests/ir/e2e/test_ir_invalid_scenario_rejected_e2e.py::test_ten_violations_rejected
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-01-08
- Parent IF: IF-01
- Goal: 온도 값 "air[+-N]"을 기온 따라가기 표식으로 바꾼다
- I/O Contract:
    Input:
      - v: float(K, [150, 2000]) | str("air", "air+N", "air-N", 대소문자·공백 무시)
    Output:
      - float: 숫자면 그대로, air면 AIR_BASE_K + N(−10000 + N). is_air(t) = t < −5000, resolve_air(t, T_air) = T_air + N
- Algorithm Summary:
    정규식 air\s*([+-]\s*숫자)?로 차이를 읽어 AIR_BASE_K에 더함. config의 temp 형(parts·object·region·background temperature_k)과 매핑·태그의 check_part_condition이 같은 함수를 씀. 열 모델(UF-05-07)은 단계마다, 복사(UF-07-03)는 열 프레임에서 값을 읽음.
- Edge Cases:
    - 숫자 없는 "air+", 다른 글자: ConfigError(type_mismatch)
    - |N| > 50 K: ConfigError(out_of_range)
    - P0에서 air: UF-02-08·09가 ConfigError(conflicting_fields)
    - 이미 표식으로 바뀐 값이 다시 들어옴(config → 부품 해석): 그대로 받음
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_air_temperature.py::test_parse_encode_resolve
      - tests/ir/unit/test_air_temperature.py::test_config_accepts_air_and_rejects_bad_values
      - tests/ir/unit/test_air_temperature.py::test_mapping_and_tags_accept_air
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

---

## IF-02 — 장면 구성

- UF-ID: UF-02-01
- Parent IF: IF-02
- Goal: OBJ 파일을 파싱해 꼭짓점과 부채꼴 삼각분할한 면, 원 다각형 색인, usemtl 이름을 얻는다
- I/O Contract:
    Input:
      - mesh_path: pathlib.Path, 확장자 .obj(로더 등록표의 키. .usd·.usda·.usdc는 UF-12-01, .gltf·.glb는 UF-12-02가 같은 RawMesh 계약으로 처리)
    Output:
      - raw: RawMesh(vertices float64 [V,3] OBJ 단위, faces int32 [F,3] 0 기반, src_poly int32 [F], usemtl tuple[str] 길이 F, n_poly int)
- Algorithm Summary:
    줄 단위로 `v x y z`, `f a/b/c …`(정점 색인만, 음수 색인은 현재 정점 수 기준), `usemtl 이름`을 읽고 나머지 문장(o, g, vt, vn, mtllib, s 등)은 무시합니다.
    n각형 (i0, …, i_{n−1})은 (i0, i_k, i_{k+1}), k = 1 … n−2로 나눕니다. usemtl 전에 나온 면의 이름은 "default"입니다.
- Edge Cases:
    - 파일 없음·읽기 불가: SceneError(code="mesh_unreadable")
    - 색인 0, 범위 밖 색인: SceneError("mesh_index_out_of_range")
    - 꼭짓점 2개 이하 면: SceneError("mesh_bad_face")
    - 면이 하나도 없음: SceneError("mesh_empty")
    - 비유한 좌표: SceneError("mesh_non_finite")
    - 등록되지 않은 확장자: ConfigError(key="mesh_path", violated_rule="unsupported_format")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_mesh_loader.py::test_parse_cube_quads_and_negative_indices
      - tests/ir/unit/test_mesh_loader.py::test_parse_errors
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-02
- Parent IF: IF-02
- Goal: OBJ 꼭짓점에 축 규약·배율·자세·위치를 적용해 ENU 좌표로 바꾼다
- I/O Contract:
    Input:
      - vertices: float64 [V,3] OBJ 단위, axes ∈ {z_up, y_up}, scale: float > 0
      - yaw, pitch, roll: float rad, position_m: float64 [3] ENU
    Output:
      - vertices_enu: float64 [V,3] m
- Algorithm Summary:
    y_up이면 (x, y, z) → (x, −z, y)입니다(det = +1). 그다음 배율을 곱하고 R = Rz(yaw)·Ry(pitch)·Rx(roll)(ZYX 내재)을 적용한 뒤 position을 더합니다.
    yaw는 z축 반시계(+x → +y), pitch는 y축, roll은 x축 회전입니다.
- Edge Cases:
    - V = 0: 빈 배열 반환(UF-02-01이 먼저 거부하므로 방어적)
    - scale ≤ 0: UF-01-02에서 거부(방어적 재검사 시 ConfigError("out_of_range"))
    - 비유한 position: ConfigError("non_finite")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_scene_assembly.py::test_transform_y_up_scale_yaw_position
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-03
- Parent IF: IF-02
- Goal: 삼각형마다 단위 법선과 면적을 계산하고 퇴화 삼각형을 표시한다
- I/O Contract:
    Input:
      - vertices_enu: float64 [V,3] m, faces: int32 [F,3]
    Output:
      - normal: float64 [F,3] 단위 벡터, area_m2: float64 [F], keep: bool [F](면적 ≥ 1e-12 m²)
- Algorithm Summary:
    c = (v1 − v0) × (v2 − v0), area = |c|/2, normal = c/|c|입니다(꼭짓점이 반시계로 보이는 쪽). 퇴화 면은 keep = false이고 normal은 0입니다.
    제거 수가 > 0이면 경고 DEGENERATE_FACES_REMOVED(객체 id, 개수)를 남깁니다.
- Edge Cases:
    - 세 점이 한 직선 위(면적 0): keep = false
    - 모든 면이 퇴화: SceneError("mesh_empty")
    - 매우 큰 좌표(1e6 m)와 작은 삼각형: float64 상대 정밀도 안에서 계산, 1e-12 기준 그대로
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_scene_assembly.py::test_face_normals_outward_and_area_sum
      - tests/ir/unit/test_scene_assembly.py::test_degenerate_faces_removed_with_warning
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-04
- Parent IF: IF-02
- Goal: 소재 DB YAML 파일들을 읽어 id별 원 레코드 사전을 만든다
- I/O Contract:
    Input:
      - paths: list[pathlib.Path], 파일(.yaml) 또는 디렉터리(안의 *.yaml 이름순)
    Output:
      - records: dict[str, dict], 각 레코드는 id, status, infrared, thermal, microwave, 파일 경로를 가짐
- Algorithm Summary:
    파일마다 최상위 `materials: list`를 읽습니다(중복 키 거부 로더). 레코드마다 id·infrared.source 존재, status ∈ {validated, unvalidated}(기본 unvalidated)를 검사합니다.
    microwave 절은 깊은 복사로 보존하고 해석하지 않습니다.
- Edge Cases:
    - 같은 id가 두 번(같은 파일 또는 다른 파일): ConfigError(key="materials.<id>", violated_rule="duplicate_material")
    - infrared.source 없음 또는 빈 문자열: ConfigError("missing_source")
    - 파일 읽기 실패·YAML 오류: ConfigError("source_unreadable" / "parse_error")
    - 빈 DB(소재 0개): records = {}(사용 소재가 없을 때만 문제, UF-02-08이 unknown_material로 판정)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_material_db.py::test_load_records_and_preserve_microwave
      - tests/ir/unit/test_material_db.py::test_db_errors
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-05
- Parent IF: IF-02
- Goal: 소재 레코드의 infrared 절에서 분광 격자 위 방사율 모델을 만든다
- I/O Contract:
    Input:
      - infrared: dict, model ∈ {band_gray, spectral, spectral_directional, nk}
      - band: str ∈ {SW, MW, LW}, grid: SpectralGrid
    Output:
      - emis: EmissivityModel(kind, emissivity(cos_theta: float64 [N]) → float64 [N, L] ∈ [0, 1], transmittance(cos_theta [N]) → float64 [N] ∈ [0, 1](REQ-034), clamp_count(cos_theta [N]) → int, is_gray_isotropic: bool, tau_value: float ∈ [0, 1](REQ-029 수직 입사 대역 투과율, 없으면 0), slab_n: float | None(REQ-034)) — 상태 없는 순수 함수
- Algorithm Summary:
    band_gray는 band 키 값의 상수이고, 선택 transmittance {sw, mw, lw}의 band 값이 tau_value입니다(REQ-029). τ > 0인 대역에 refractive_index가 있으면 slab_angular(Fresnel 두 면 + 다중 반사, θ = 0에서 정확)로 ε(θ)·τ(θ)가 되고 is_gray_isotropic은 거짓입니다(REQ-034). spectral(ε 또는 R 표, ε = 1 − R)은 λ 선형 보간이고 θ 무관입니다.
    spectral_directional은 (θ, λ) 이중 선형 보간이고, θ > θ_max면 θ_max 값을 씁니다. 그런 표본 수는 clamp_count가 돌려주고, 경고 EMISSIVITY_ANGLE_CLAMPED는 IF-07(UF-07-05)이 실행당 1회 남깁니다.
    nk는 ε_c = (n − jk)²로 R_h·R_v(RADAR REQ-026 식)를 구하고 ε(θ) = 1 − (|R_h|² + |R_v|²)/2입니다. θ 격자 0.1° 표로 만든 뒤 cos θ로 보간합니다.
- Edge Cases:
    - band 값 없음(band_gray): ConfigError(key="materials.<id>.infrared.<band>", violated_rule="missing_band_value")
    - transmittance: ε + τ > 1 또는 τ ∉ [0, 1] → out_of_range, 모르는 대역 키 → unknown_key, 매핑 아님·수 아님 → type_mismatch, band_gray 아닌 모델 → conflicting_fields
    - refractive_index: n ∉ (1, 4] → out_of_range, 모르는 대역 키 → unknown_key, 매핑 아님·수 아님 → type_mismatch, band_gray 아닌 모델 → conflicting_fields, 이번 대역 τ = 0이면 무시(등방)
    - 값 ∉ [0, 1](ε 또는 R), n < 1, k < 0: ConfigError("out_of_range")
    - 표 λ가 격자를 덮지 않음: ConfigError("table_coverage")
    - 표 λ·θ 비증가, 형상 불일치: ConfigError("shape_mismatch")
    - cos_theta ≤ 0 질의: 0으로 잘라 θ = 90°로 처리
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_material_db.py::test_band_gray_values_exact
      - tests/ir/unit/test_spectral_emissivity.py::test_reflectance_table_to_emissivity
      - tests/ir/unit/test_spectral_emissivity.py::test_nk_normal_incidence_and_brewster
      - tests/ir/unit/test_spectral_emissivity.py::test_directional_table_clamp_warning
      - tests/ir/unit/test_glass_transmission.py::test_band_transmittance_is_read_per_band_and_reduces_reflectance
      - tests/ir/unit/test_glass_transmission.py::test_bad_transmittance_is_rejected
      - tests/ir/unit/test_glass_transmission.py::test_lossless_slab_matches_the_fresnel_formula
      - tests/ir/unit/test_glass_transmission.py::test_glass_window_angles_normal_monotone_and_bounded
      - tests/ir/unit/test_glass_transmission.py::test_refractive_index_field
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-06
- Parent IF: IF-02
- Goal: 방사율 모델과 brdf 절로 키르히호프 일관 BRDF 평가 함수(lambert, lobe)를 만든다
- I/O Contract:
    Input:
      - brdf: dict | None, model ∈ {lambert, lobe}(없으면 lambert), specular_fraction s_f ∈ [0, 1], lobe_width_deg σ_l ∈ [0.5, 45]
      - emis: EmissivityModel, UF-02-05 출력
    Output:
      - brdf_model: BrdfModel(kind, brdf_eval(wi float64 [N,3], wr float64 [N,3], n float64 [N,3]) → float64 [N, L] sr⁻¹ ≥ 0, norm_table float64 [900])
- Algorithm Summary:
    f_r = ρ_DHR(θ_i)·[(1 − s_f)/π + s_f·D(ψ)/N(θ_i)]입니다. ρ_DHR = 1 − ε(θ_i)이고, ψ는 거울 방향 2(n·wi)n − wi와 wr 사이 각, D = exp(−ψ²/(2σ_l²))입니다.
    N(θ_i) = ∫ D·max(0, cos θ_r) dΩ_r를 거울 방향을 극으로 둔 좌표(ψ, β)에서 ψ ∈ [0, min(π, 8σ_l)] 128점 Gauss–Legendre × β 256점으로 θ_i 0 ~ 89.9°(0.1° 간격 900점)마다 미리 구하고, 질의 때 선형 보간합니다. 엽 폭에 맞춘 좌표라 σ_l = 0.5°에서도 엽 안 표본이 줄지 않습니다.
    lambert는 f_r = ρ_DHR(θ_i)/π이고, wr가 상반구 밖(n·wr ≤ 0)이거나 n·wi ≤ 0이면 0입니다.
- Edge Cases:
    - s_f ∉ [0, 1], σ_l ∉ [0.5°, 45°]: ConfigError("out_of_range")
    - θ_i ≥ 89.9°: 표 끝값 사용
    - σ_l = 0.5°(하한)·45°(상한, 지평선 꺾임 때문에 최악): 표의 N을 고밀도 적분(ψ 1024점)과 비교해 상대 ≤ 1e-4(단위 시험. 고침 확인 탐침에서 0.5°는 6.5e-6, 45°는 2.8e-5)
    - θ_i > 89°: 0.1° 선형 보간 오차가 σ_l = 0.5°에서 최대 약 3e-3(상대)까지 커짐. 스치는 입사의 거울 성분에만 해당하고 수락 각도(≤ 80°) 밖이라 허용
    - wi·wr가 단위 벡터가 아님: 내부에서 정규화하지 않고 RadiometryError("non_unit_direction")(1e-9 허용)
    - N(θ_i) ≤ 0(수치상 엽이 상반구 밖): 해당 θ_i 표 값은 lambert로 대체하고 표 생성 때 RadiometryError 없이 기록(σ_l 범위에서는 발생하지 않음을 시험)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_brdf_lobe.py::test_dhr_equals_one_minus_emissivity
      - tests/ir/unit/test_brdf_lobe.py::test_lambert_limit_and_mirror_peak
      - tests/ir/unit/test_brdf_lobe.py::test_brdf_input_rejections
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-07
- Parent IF: IF-02
- Goal: (P1) 소재 레코드의 thermal 절에서 열 물성·층 구성·뒷면 경계조건을 만든다
- I/O Contract:
    Input:
      - thermal: dict, solar_absorptivity ∈ [0, 1], solar_transmittance ∈ [0, 1](선택, REQ-030), refractive_index ∈ (1, 4](선택, REQ-035, τ_s > 0일 때만), emissivity_lw ∈ [0, 1], layers: list[{thickness_m ≥ 1e-4, k_wmk > 0, rho_kgm3 > 0, cp_jkgk > 0}] 길이 1 ~ 50, back{type ∈ {adiabatic, exposed, fixed_temp, convective, heat_flux}, t_k | h_wm2k·t_k | q_wm2}, source
    Output:
      - tm: ThermalMaterial(alpha_s, eps_lw, layers float64 [J_l, 4], back: BackSpec, source, tau_s)
- Algorithm Summary:
    필드 존재·범위를 검사하고 배열로 묶습니다. 뒷면 종류별 필수 값을 확인합니다.
- Edge Cases:
    - thermal 절 없는 소재를 열 계산 면이 씀: ConfigError(key="materials.<id>.thermal", violated_rule="missing_required")
    - 층 0개 또는 51개: ConfigError("out_of_range")
    - fixed_temp인데 t_k 없음, convective인데 h 없음: ConfigError("missing_required")
    - solar_absorptivity + solar_transmittance > 1 또는 τ_s ∉ [0, 1]: ConfigError("out_of_range")
    - refractive_index ∉ (1, 4]: out_of_range, 수 아님: type_mismatch, τ_s = 0이면 무시(n_s None)
    - 비유한 값: ConfigError("non_finite")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_material_db.py::test_thermal_material_parsing_and_errors
      - tests/ir/unit/test_pane_visibility.py::test_solar_transmittance_field
      - tests/ir/unit/test_pane_visibility.py::test_thermal_refractive_index_field
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-08
- Parent IF: IF-02
- Goal: 면마다 소재·객체·부품 색인과 고정 온도를 우선순위 규칙으로 붙인다
- I/O Contract:
    Input:
      - objects: list[정규화 객체], 객체별 RawMesh.usemtl tuple[str] [F_o], src_poly int32 [F_o], keep bool [F_o]
      - material_index: dict[str, int], phase ∈ {P0, P1}, temperature_map: float64 [n_poly] | None(객체별 .npy)
    Output:
      - material_idx int16 [F], object_idx int16 [F], part_idx int16 [F], fixed_temperature_k float64 [F](NaN = 열 모델로 풂)
- Algorithm Summary:
    usemtl 이름 → parts 항목 → 소재 색인입니다. 온도는 temperature_map[src_poly] > parts[usemtl].temperature_k > object.temperature_k 순으로 정합니다.
    keep = false 면은 뺍니다. P0에서 NaN이 남으면 오류입니다.
- Edge Cases:
    - parts에 없는 usemtl 이름: ConfigError(key="scene.objects[i].parts", violated_rule="unmapped_part", value=이름)
    - DB에 없는 소재 이름: ConfigError("unknown_material")
    - temperature_map 길이 ≠ n_poly 또는 1차원 아님: ConfigError("temperature_map_shape")
    - temperature_map 값 범위 밖(150–2000 K) 또는 NaN: ConfigError("out_of_range")
    - P0에서 온도 미지정 면: ConfigError("missing_temperature")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_scene_assembly.py::test_temperature_precedence_and_part_mapping
      - tests/ir/unit/test_scene_assembly.py::test_face_attribute_errors
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-09
- Parent IF: IF-02
- Goal: 지면 영역 다각형과 배경을 검사·정규화해 GroundModel을 만든다
- I/O Contract:
    Input:
      - ground: {regions: list[{polygon_m float64 [M,2] m, material, temperature_k | 없음}], background{material, temperature_k | 없음}}, material_index, phase
    Output:
      - ground_model: GroundModel(regions, background), 다각형은 반시계 정렬
- Algorithm Summary:
    다각형마다 꼭짓점 ≥ 3, 단순성(변끼리 교차 없음), 부호 면적 > 0을 검사합니다. 시계 방향이면 뒤집습니다.
    영역 순서는 입력 순서이고, 겹치면 앞 영역이 이깁니다(UF-04-05 규칙).
- Edge Cases:
    - 꼭짓점 < 3, 면적 0: ConfigError(key="scene.ground.regions[i]", violated_rule="invalid_polygon")
    - 자기 교차 다각형: ConfigError("invalid_polygon")
    - P0에서 영역·배경 온도 없음: ConfigError("missing_temperature")
    - regions = []: 배경만 있는 지면(정상)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_scene_assembly.py::test_ground_model_orientation_and_validation
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-10
- Parent IF: IF-02
- Goal: (P1) 최대 변이 max_facet_m 이하가 될 때까지 삼각형을 최장 변 중점으로 이분한다
- I/O Contract:
    Input:
      - mesh: SceneMesh, max_facet_m: float > 0 m
    Output:
      - mesh_sub: SceneMesh(세분, 면 속성 상속, 면적 합·법선 보존)
- Algorithm Summary:
    max_facet_m보다 긴 모든 변을 중점에서 나누고, 그 중점은 그 변을 가진 모든 면이 함께 씁니다. 나뉜 변이 1·2·3개인 면은 2·3·4개 면이 됩니다(2개면 남는 사각형을 짧은 대각선으로 나눔). 반복은 모든 변이 조건을 만족할 때까지입니다.
    T-junction이 없어야 합니다. 2026-12-14 이전에는 최장 변 하나만 나눠 T-junction을 허용했는데, 렌더 영상에 화소 이하의 틈(판 아래 지면이 비침, 밝기온도 최대 0.6 K)이 생겨 바꿨습니다.
    새 꼭짓점은 추가만 하고 기존 색인은 바꾸지 않습니다.
- Edge Cases:
    - 이미 조건을 만족하는 메시: 입력과 같은 메시(배열 동일)
    - 세분 후 면 수 > 5×10⁶: ConfigError(key="thermal.max_facet_m", violated_rule="mesh_too_large")
    - 매우 가는 삼각형: 반복 상한 64회, 넘으면 SceneError("subdivision_diverged")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_scene_assembly.py::test_subdivide_preserves_area_normals_attributes
      - tests/ir/unit/test_scene_assembly.py::test_subdivision_is_conforming
      - tests/ir/integration/test_thin_shell_integration.py::test_subdivided_plate_has_no_cracks
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-02-11
- Parent IF: IF-02
- Goal: 객체 메시·지면·소재 레코드를 합쳐 SceneMesh, GroundModel, MaterialRecord 목록을 만든다
- I/O Contract:
    Input:
      - validated: ValidatedIrConfig
    Output:
      - mesh: SceneMesh, ground: GroundModel, materials: tuple[MaterialRecord](실제로 쓰인 소재만, index 순)
- Algorithm Summary:
    먼저 config(parts, regions, background)에서 쓰인 소재 이름을 모아 등장 순서로 색인을 정하고, 그 소재만 UF-02-04 → 05 → 06(→ 07)으로 만듭니다. 객체마다 UF-02-01 → 02 → 03 → 08을 하고 꼭짓점·면 색인을 이어 붙입니다.
    지면은 UF-02-09로 만들고, P1이면 UF-02-10을 적용합니다. 객체가 0개면 경고 EMPTY_SCENE을 남깁니다.
- Edge Cases:
    - 객체 id 중복: ConfigError(key="scene.objects", violated_rule="duplicate_object_id")
    - 객체 0개, 지면만: 빈 SceneMesh(F = 0) + 경고 EMPTY_SCENE
    - 하위 UF 예외: 그대로 전파
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_scene_assembly.py::test_assemble_scene_concatenates_objects
    Chain Verification:
      - tests/ir/integration/test_scene_to_render_integration.py::test_cube_scene_attributes_reach_truth_layers
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

---

## IF-03 — 천문·센서 기하

- UF-ID: UF-03-01
- Parent IF: IF-03
- Goal: UTC 시각과 위치에서 굴절 보정한 태양 천정각·방위각과 일-지 거리를 계산한다
- I/O Contract:
    Input:
      - t_utc: datetime(UTC) ∈ [1950-01-01, 2050-12-31], lat_rad ∈ [−89°, 89°], lon_rad ∈ [−π, π]
      - pressure_hpa: float ∈ [300, 1100], temp_c: float ∈ [−60, 60]
    Output:
      - sun: SunState(zenith_rad ∈ [0, π], azimuth_rad ∈ [0, 2π) 북 기준 시계방향, dir_enu float64 [3], earth_sun_au, below_horizon)
- Algorithm Summary:
    Michalsky(1988)를 씁니다. 율리우스일 → 평균 경도·평균 근점이각 → 황경·황도 경사 → 적경·적위 → GMST·지방 항성시 → 시간각 → 고도를 구하고, 방위각은 atan2(−sin H, tan δ·cos φ − sin φ·cos H)로 사분면을 정합니다.
    굴절은 Sæmundsson식 R = 1.02/tan(h + 10.3/(h + 5.11)) arcmin × (P/1010)·(283/(273 + T))이고(h는 굴절 전 참고도), 참고도 h > −1°에서만 더합니다.
    일-지 거리는 1.00014 − 0.01671 cos g − 0.00014 cos 2g(AU)입니다. 상수는 sunae.f와 대조했습니다(A10, evidence_pack/ir/source_check/, 논문 원문 대조는 남음).
- Edge Cases:
    - 고도 ≤ 0(굴절 후): below_horizon = true, 값은 계산 그대로
    - 극 근처 위도(|φ| = 89°): atan2로 방위 정의 유지
    - 시각 범위 밖: ConfigError(key="scene.time_utc", violated_rule="out_of_range")
    - tz 없는 datetime: GeometryError("naive_datetime")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_solar_position.py::test_spa_reference_case
      - tests/ir/unit/test_solar_position.py::test_solstice_noon_zenith
      - tests/ir/unit/test_solar_position.py::test_below_horizon_and_errors
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-02
- Parent IF: IF-03
- Goal: 분광 격자에서 대기 상단 태양 법선 분광 조도 모델을 만든다
- I/O Contract:
    Input:
      - spectrum: {model ∈ {blackbody, table}, table_path: Path | None}, grid: SpectralGrid
    Output:
      - solar: SolarSpectrum(e_sun(earth_sun_au: float) → float64 [L] W/(m²·m) ≥ 0, source: str)
- Algorithm Summary:
    blackbody는 π·B_λ(λ_j, 5772 K)·(R_sun/1 AU)²입니다(UF-07-01 사용). table은 CSV(lambda_um, e_w_m2_um, 1 AU)를 λ 선형 보간하고 ×1e6으로 W/(m²·m)로 바꿉니다.
    질의 값은 기준 배열 / d²입니다.
- Edge Cases:
    - 표가 격자를 덮지 않음: ConfigError(key="solar.spectrum.table_path", violated_rule="table_coverage")
    - 음수·비유한 표 값: ConfigError("out_of_range")
    - earth_sun_au ∉ [0.98, 1.02]: GeometryError("earth_sun_distance")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_solar_spectrum.py::test_blackbody_total_and_distance_scaling
      - tests/ir/unit/test_solar_spectrum.py::test_table_spectrum_units_and_coverage
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-03
- Parent IF: IF-03
- Goal: frame 절에서 프레임 시각 배열(상대 초와 UTC)을 만든다
- I/O Contract:
    Input:
      - time_utc: datetime, frame: {t0_s ≥ 0, frame_rate_hz > 0, n_frames ∈ [1, 10000]} | {times_utc: list[datetime] 길이 1 ~ 10000}
    Output:
      - t_s: float64 [K](time_utc 기준 초, times_utc면 첫 시각 기준), t_utc: tuple[datetime] 길이 K
- Algorithm Summary:
    등간격이면 t_k = t0 + k/frame_rate입니다. times_utc면 각 시각 − times_utc[0]의 초입니다. UTC 시각은 기준 + timedelta(t_k)입니다.
- Edge Cases:
    - times_utc 비오름차순·중복: ConfigError(key="sensor.frame.times_utc", violated_rule="non_monotonic")
    - n_frames = 1: t_s = [t0]
    - frame_rate_hz 없이 n_frames > 1: ConfigError("missing_required")(UF-01-03에서 선검사, 방어적)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_camera_geometry.py::test_frame_times_uniform_and_list
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-04
- Parent IF: IF-03
- Goal: 실행당 고정 위쪽 기준(up_ref)을 고르고, 플랫폼 위치·응시점·up_ref에서 카메라 회전 행렬과 내부 매개변수를 담은 CameraPose를 만든다
- I/O Contract:
    Input:
      - select_up_reference: f_hat float64 [K,3](모든 프레임 시선 단위 벡터), vel0_mps float64 [3](첫 프레임 속도)
      - camera_pose: pos_m float64 [3], aim_m float64 [3], up_ref float64 [3] 단위, focal_m > 0, pitch_m > 0, nx, ny: int
    Output:
      - up_ref: float64 [3] 단위(실행당 1개), pose: CameraPose(origin_m, R_cam2enu float64 [3,3] 열 (r̂, d̂, f̂), focal_m, pitch_m, nx, ny)
- Algorithm Summary:
    select_up_reference는 후보 ẑ, 첫 프레임 속도의 수평 방향 v̂_h, 옆 방향 ẑ × v̂_h를 이 순서로 보고, 모든 프레임에서 |f̂·u| ≤ 0.99인 첫 후보를 up_ref로 고릅니다(UF-01-05·UF-03-08이 같은 함수를 부름). 응시점 위를 지나는 직선 비행은 시선이 늘 비행 수직면 안이라 옆 방향이 뽑힙니다. f̂ = (aim − pos)/|aim − pos|입니다.
    r̂ = normalize(f̂ × up), d̂ = f̂ × r̂이고, R = [r̂ d̂ f̂]입니다(det = +1 보장).
- Edge Cases:
    - |aim − pos| < 1 m: GeometryError("degenerate_pointing")
    - ẑ가 탈락했는데 첫 프레임 속도 수평 성분 < 1e-6 m/s(v̂_h·옆 방향 정의 불가): GeometryError("undefined_roll")
    - 세 후보가 모두 어떤 프레임에서 |f̂·u| > 0.99(선회 외부 궤적 등): GeometryError("no_stable_up_reference")
    - 고도 3 km, 응시점 30 km 앞에서 위를 지나는 직선 비행(401프레임): ẑ·v̂_h 탈락, 옆 방향 선택(단위 시험)
    - 비유한 입력: GeometryError("non_finite")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_camera_geometry.py::test_pose_orthonormal_right_handed
      - tests/ir/unit/test_camera_geometry.py::test_select_up_reference_candidates_and_errors
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-05
- Parent IF: IF-03
- Goal: ENU 점들을 핀홀 모델로 분수 화소 좌표 (row, col)에 투영한다
- I/O Contract:
    Input:
      - pose: CameraPose, P_enu: float64 [N,3] m
    Output:
      - rc: float64 [N,2](row, col, 화소 중심 = 정수), in_front: bool [N](z_cam > 0)
- Algorithm Summary:
    (x_r, y_d, z_f) = Rᵀ(P − origin)입니다. col = f·x_r/(z_f·p) + (nx − 1)/2, row = f·y_d/(z_f·p) + (ny − 1)/2이고, z_f ≤ 0이면 in_front = false·rc = NaN입니다.
- Edge Cases:
    - N = 0: 빈 배열
    - 카메라 뒤의 점: in_front = false, rc = NaN
    - 비유한 점: rc = NaN, in_front = false
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_camera_geometry.py::test_aim_point_projects_to_center
      - tests/ir/unit/test_camera_geometry.py::test_project_ray_roundtrip
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-06
- Parent IF: IF-03
- Goal: 분수 화소 좌표에서 ENU 단위 광선 방향을 계산한다(UF-03-05의 역)
- I/O Contract:
    Input:
      - pose: CameraPose, rc: float64 [N,2] 또는 [..., 2](분수 허용, 시야 밖 허용)
    Output:
      - dir: float64 [N,3] 또는 [..., 3] 단위 벡터
- Algorithm Summary:
    x_fp = (col − (nx − 1)/2)·p, y_fp = ((ny − 1)/2 − row)·p입니다. v = f·f̂ + x_fp·r̂ − y_fp·d̂를 정규화합니다.
- Edge Cases:
    - N = 0: 빈 배열
    - 비유한 rc: 해당 방향 NaN
    - 매우 큰 rc(시야 90° 밖에 해당): 수학적으로 정의되는 방향 반환(앞쪽 반구 유지)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_camera_geometry.py::test_project_ray_roundtrip
      - tests/ir/unit/test_camera_geometry.py::test_pixel_rays_unit_and_center_is_forward
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-07
- Parent IF: IF-03
- Goal: 직선 궤적 또는 외부 상태벡터에서 주어진 시각들의 플랫폼 위치·속도를 구한다
- I/O Contract:
    Input:
      - platform: {start_position_m [3], speed_mps, heading_rad} | None, state_vectors: StateVectors | None(정확히 하나)
      - t_s: float64 [K] 상대 초, geometry ∈ {track, fixed}(기본 track)
    Output:
      - pos_m: float64 [K,3] ENU, vel_mps: float64 [K,3]
- Algorithm Summary:
    직선이면 `radarsim.trajectory.straight_line_trajectory(start, speed, heading, t_s)`이고, 외부면 `check_state_vectors` → `hermite_interpolate(sv, t_s)`입니다. geometry = fixed면 t_s[0] 한 시각으로 구해 K행으로 복제합니다.
    radarsim ConfigError → irsim ConfigError, TrajectoryError → GeometryError(같은 code·detail·t_s)로 옮깁니다. heading은 radarsim 규약(x축 기준 반시계)으로 변환해 넘깁니다(config heading_deg는 북 기준 시계방향: heading_rad_radarsim = π/2 − heading).
- Edge Cases:
    - 상태벡터가 프레임 시각을 덮지 않음: GeometryError(t_s = 첫 위반 시각)
    - 고도·속도 범위 밖(radarsim 검사): ConfigError 또는 GeometryError로 변환
    - K = 1: 두 radarsim 함수 모두 길이 1 배열을 그대로 받습니다(직선은 t − t[0] = 0, Hermite는 구간 색인을 clip, src/radarsim/trajectory.py 확인). 단위 시험으로 고정
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_camera_geometry.py::test_platform_error_translation_and_heading_convention
      - tests/ir/unit/test_camera_geometry.py::test_fixed_geometry_replicates_first_time
    Chain Verification:
      - tests/ir/integration/test_trajectory_reuse_integration.py::test_straight_vs_state_vectors_within_0p1mm
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-03-08
- Parent IF: IF-03
- Goal: 프레임 시각·위치·자세·태양 상태를 묶어 FrameSet을 만든다
- I/O Contract:
    Input:
      - validated: ValidatedIrConfig, state_vectors: StateVectors | None
    Output:
      - frames: FrameSet(t_s [K], t_utc, pos_m [K,3], poses, suns)
- Algorithm Summary:
    UF-03-03 → UF-03-07 → 모든 프레임 f̂로 UF-03-04 select_up_reference를 한 번 부름 → 프레임마다 UF-03-04 camera_pose와 UF-03-01을 부르고 묶습니다.
    solar.enabled = false면 모든 SunState(와 IF-05의 sun_at 결과)를 below_horizon = true로 바꾸고 각도는 그대로 둡니다.
- Edge Cases:
    - 하위 UF 예외: 그대로 전파
    - 모든 프레임 태양이 수평선 아래: 정상(야간), suns.below_horizon 전부 true
    - K = 10000: 프레임별 객체 생성 비용만 있음(메모리 < 50 MB)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_camera_geometry.py::test_build_frame_set_lengths_consistent
    Chain Verification:
      - tests/ir/integration/test_trajectory_reuse_integration.py::test_frame_set_geom_ir0_aim_at_center
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

---
## IF-04 — 가시성 렌더링 엔진

> 래스터 공통 규약: 화면 좌표는 표본 격자 색인과 같습니다(표본 (i, j)의 중심 = (x = j, y = i)). 삼각형 꼭짓점은 (x, y, q)이고, 엔진은 q를 화면 공간에서 선형 보간해 **q가 가장 큰 삼각형**을 남깁니다. 원근 투영은 q = 1/z_cam(가까울수록 큼)이고, 정사영은 q = 태양 방향 좌표(태양에 가까울수록 큼)입니다. 비교 키는 두 백엔드 모두 float32로 반올림한 q이고, 같으면 작은 tri_id가 이깁니다(결정적, CPU/GPU 동일 규칙).

- UF-ID: UF-04-01
- Parent IF: IF-04
- Goal: 화면 공간 삼각형들을 표본 격자에 래스터해 표본마다 가장 가까운 삼각형과 키를 구한다(CPU)
- I/O Contract:
    Input:
      - tris: float64 [F,3,3](x, y, q), W: int, H: int(표본 격자 크기 ≤ 16384), below: float32 [H,W] | None(REQ-032 깊이 벗기기, q < below인 조각만)
    Output:
      - key: float32 [H,W](빈 표본 −inf), tri_id: int32 [H,W](빈 표본 −1)
- Algorithm Summary:
    32 × 32 표본 타일로 삼각형 경계 상자를 나눠 담습니다(binning). 타일마다 담긴 삼각형과 타일 표본의 모서리 함수를 벡터화로 계산합니다.
    포함 판정은 세 모서리 함수 ≥ 0(상단-왼쪽 규칙으로 공유 변 중복 방지)입니다. 무게중심 좌표로 q를 보간해 float32로 반올림하고, (key 최대, tri_id 최소) 축약을 합니다.
    화면 면적 0인 삼각형(옆으로 본 면)은 건너뜁니다. below가 있으면 float32 q < below인 조각만 축약에 넣습니다(모양이 [H,W]가 아니면 RenderError bad_below).
- Edge Cases:
    - F = 0: key 전부 −inf, tri_id 전부 −1
    - 화면 밖 삼각형·부분 걸침: 경계 상자를 화면으로 잘라 처리
    - 비유한 꼭짓점: RenderError("non_finite_projection")
    - W > 16384 또는 H > 16384: RenderError("raster_too_large")(면적 상한은 UF-04-04의 6×10⁷)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_rasterizer.py::test_two_triangles_share_edge_no_gap_no_overlap
      - tests/ir/unit/test_rasterizer.py::test_depth_order_and_tie_break
      - tests/ir/unit/test_rasterizer.py::test_coverage_area_converges
      - tests/ir/unit/test_rasterizer.py::test_rasterize_below_peels_layers
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-02
- Parent IF: IF-04
- Goal: UF-04-01과 같은 계약을 GPU(CuPy)에서 수행한다
- I/O Contract:
    Input:
      - tris: cupy float64 [F,3,3], W, H, below: float32 [H,W] | None(UF-04-01과 같음)
    Output:
      - key: float32 [H,W], tri_id: int32 [H,W](호스트 배열로 반환)
- Algorithm Summary:
    삼각형마다 스레드 블록 하나가 경계 상자 표본을 돌며 UF-04-01과 같은 모서리 함수·상단-왼쪽 규칙·float32 키를 계산합니다.
    결과는 64비트 정수 (key 순서 보존 비트 ≪ 32) | (0xFFFFFFFF − tri_id)의 atomicMax로 합칩니다. 끝나면 풀어 key·tri_id로 돌립니다. below가 있으면 float32 키가 below보다 작을 때만 합칩니다.
- Edge Cases:
    - CUDA 장치 없음·CuPy 미설치: BackendError("gpu")(IF-11이 fallback 판단)
    - 장치 메모리 부족: RenderError("gpu_oom")
    - F = 0: UF-04-01과 같은 빈 결과
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_rasterizer.py::test_gpu_matches_cpu_bitwise
      - tests/ir/unit/test_rasterizer.py::test_rasterize_below_gpu_matches_cpu
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-03
- Parent IF: IF-04
- Goal: 카메라 좌표 삼각형을 근평면 z = z_near로 잘라 앞쪽 부분만 남긴다
- I/O Contract:
    Input:
      - tris_cam: float64 [F,3,3](x_r, y_d, z_f) m, z_near: float = 1.0 m
    Output:
      - tris_out: float64 [F',3,3], src_face: int32 [F'](원 면 색인)
- Algorithm Summary:
    꼭짓점이 모두 z ≥ z_near면 그대로 두고, 모두 z < z_near면 버립니다. 걸친 면은 Sutherland–Hodgman 한 평면 절단으로 삼각형 1개 또는 사각형(삼각형 2개)을 만듭니다.
- Edge Cases:
    - F = 0: 빈 배열
    - 꼭짓점이 정확히 z = z_near: 앞쪽으로 취급
    - 모든 면이 근평면 뒤: 빈 결과(정상, 장면이 카메라 뒤)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_rasterizer.py::test_near_plane_clipping_cases
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-04
- Parent IF: IF-04
- Goal: 여유 화소를 포함한 초표본 격자의 광선 방향과 광축 cos를 만든다
- I/O Contract:
    Input:
      - pose: CameraPose, s: int ∈ [1, 16], M: int ≥ 4
    Output:
      - dir: float64 [Hs,Ws,3] 단위(Hs = (ny + 2M)s, Ws = (nx + 2M)s), offaxis_cos: float64 [Hs,Ws] ∈ (0, 1]
- Algorithm Summary:
    표본 (i, j)의 화소 좌표는 row = (i − ⌊s/2⌋)/s − M, col = (j − ⌊s/2⌋)/s − M입니다(D-IR1: 화소 중심 = 격자점). UF-03-06으로 방향을 구하고, offaxis_cos = dir·f̂입니다.
- Edge Cases:
    - s = 1: 화소 중심만(Hs = ny + 2M)
    - Hs·Ws > 6×10⁷: RenderError("sample_grid_too_large")(메모리 보호)
    - 시야각이 매우 넓음(offaxis_cos < 0.1): 계산은 그대로, cos⁴ 계산은 IF-08
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_rasterizer.py::test_sample_grid_center_alignment
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-05
- Parent IF: IF-04
- Goal: 표본 광선과 z = 0 지면의 교점을 해석적으로 구하고 지면 영역을 판정한다
- I/O Contract:
    Input:
      - origin: float64 [3](z > 0), dir: float64 [Hs,Ws,3], ground: GroundModel
    Output:
      - t_ground: float64 [Hs,Ws] m(> 0), point: float64 [Hs,Ws,3](z = 0), region_idx: int16 [Hs,Ws](−1 = 배경)
- Algorithm Summary:
    t = −origin_z/dir_z, point = origin + t·dir입니다. 영역마다 짝홀 규칙 점-다각형 판정(벡터화)을 하고, 앞 영역부터 아직 정해지지 않은 표본에 색인을 줍니다.
- Edge Cases:
    - dir_z ≥ 0 표본(IF-01이 거부했으므로 방어적): RenderError("ray_misses_ground")
    - 점이 다각형 변 위: 짝홀 규칙 결과 그대로(결정적)
    - 영역 0개: region_idx 전부 −1
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_rasterizer.py::test_ground_intersection_and_region_priority
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-06
- Parent IF: IF-04
- Goal: 래스터 결과와 지면 교차를 합쳐 표본별 가시 면·교점·법선·각도를 담은 SampleField를 만든다
- I/O Contract:
    Input:
      - tri_id: int32 [Hs,Ws], src_face: int32 [F'], ground hit(t_ground, point, region_idx), mesh: SceneMesh, origin, dir, offaxis_cos
    Output:
      - sample: SampleField(sunlit은 0으로 채워 둠, UF-04-12가 채움)
- Algorithm Summary:
    tri_id ≥ 0인 표본은 원 면(src_face)과 Möller–Trumbore 정확 교차로 거리 t_obj를 구하고, t_obj < t_ground면 객체(hit_kind 0), 아니면 지면(1 또는 2)입니다.
    normal_eff는 면 법선을 −dir 쪽으로 뒤집은 것이고(지면은 +ẑ), cos_view = max(|n·dir|, 1e-9)입니다. view_zenith는 acos((origin − point)_z/range)입니다.
- Edge Cases:
    - 래스터는 덮었는데 정확 교차가 실패(가장자리 수치 오차): 무게중심 허용 1e-9로 다시 시험해 통과하면 그 거리를 씀(공유 변 위 표본이 양쪽 삼각형에서 모두 실패해 지면이 비치던 틈을 막음). 그래도 실패하면 지면으로 처리하고 개수를 진단값으로 기록
    - 객체가 지면 아래(t_obj > t_ground): 지면 선택
    - tri_id 범위 밖: RenderError("bad_tri_id")
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_rasterizer.py::test_resolve_visibility_guards
    Chain Verification:
      - tests/ir/integration/test_render_truth_integration.py::test_plate_projected_area_within_0p5pct
      - tests/ir/integration/test_render_truth_integration.py::test_hidden_faces_never_visible
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-07
- Parent IF: IF-04
- Goal: 주어진 방향(태양 또는 하늘 방향) 정사영으로 메시 깊이 지도(그림자 지도)를 만든다
- I/O Contract:
    Input:
      - mesh: SceneMesh, w: float64 [3] 단위 방향(w_z > 0; 태양이면 SunState.dir_enu, SVF면 하늘 방향 ω), bbox_points: float64 [P,3](덮어야 할 점들의 경계 상자 꼭짓점), texel_m: float > 0(그림자·SVF 모두 render.shadow_texel_m), faces: bool [F] | None, below: float32 [Hm,Wm] | None(같은 격자의 앞 층 키, REQ-032)
    Output:
      - smap: ShadowMap(u_axis, v_axis, w_axis float64 [3], origin_uv float64 [2], texel_m 실제값, key float32 [Hm,Wm], tri_id int32 [Hm,Wm])
- Algorithm Summary:
    u = normalize(ẑ × w)(w가 천정 근처면 x̂ × w), v = w × u입니다. 점·메시 꼭짓점의 (u, v) 경계 + 2 텍셀이 범위입니다.
    텍셀 수가 8192²를 넘으면 texel_m을 키우고 실제값을 기록합니다. 꼭짓점 (u, v, q = w·P)를 텍셀 좌표로 바꿔 UF-04-01/02로 래스터합니다(below는 그대로 넘겨 태양에서 다음으로 가까운 층을 얻음).
- Edge Cases:
    - w_z ≤ 0(태양 수평선 아래): 호출하지 않음(호출되면 RenderError("direction_below_horizon"))
    - F = 0: key 전부 −inf(그림자 없음)
    - 텍셀 확대 발생: smap.texel_m에 실제값, metadata 진단값에 기록
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_shadow_map.py::test_shadow_map_axes_and_extent
      - tests/ir/unit/test_shadow_map.py::test_shadow_map_below_peels_toward_the_sun
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-08
- Parent IF: IF-04
- Goal: 그림자 지도로 점들의 일사 여부를 판정한다
- I/O Contract:
    Input:
      - smap: ShadowMap, points: float64 [N,3], normals: float64 [N,3] 단위, w: float64 [3] 단위(smap을 만든 방향)
    Output:
      - sunlit: uint8 [N] ∈ {0, 1}
- Algorithm Summary:
    점의 (u, v)로 최근접 텍셀의 키 K를 읽고, K ≤ w·P + bias면 일사(가리지 않음)입니다. bias = 1.5·texel·min(tan θ_i, 10) + 2⁻²¹·max(|K|, 1 m)이고, 둘째 항은 float32 키 반올림 여유(약 4 ulp)라 θ_i = 0 면의 자기 그림자를 막습니다. cos θ_i = n·w입니다.
    n·w ≤ 0(면이 그 방향을 등짐)이면 0입니다.
- Edge Cases:
    - 점이 지도 범위 밖: 가림 없음으로 판정(범위는 UF-04-07이 덮도록 만듦), 개수 진단 기록
    - N = 0: 빈 배열
    - 지면 점(n = ẑ): 같은 규칙
    - 정면 입사(n = w, tan θ_i = 0): float32 반올림 여유 항만으로 자기 그림자 없음(단위 시험)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_shadow_map.py::test_pole_shadow_length_and_direction
      - tests/ir/unit/test_shadow_map.py::test_no_self_shadow_acne_on_lit_faces
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-09
- Parent IF: IF-04
- Goal: SampleField의 화소 중심 표본에서 화소 해상도 기하 진실 레이어를 뽑는다
- I/O Contract:
    Input:
      - sample: SampleField(sunlit 채운 뒤), mesh: SceneMesh, ground: GroundModel, s, M, (ny, nx)
    Output:
      - truth: TruthGeom(material_id int16, object_id int16(−1 = 지면), range_m float32, view_zenith_deg float32, sunlit uint8), 모두 [ny,nx]
- Algorithm Summary:
    중심 표본 [(r + M)s + ⌊s/2⌋, (c + M)s + ⌊s/2⌋]를 고릅니다. hit_kind별로 면 속성 또는 영역·배경 소재를 조회합니다.
- Edge Cases:
    - 중심 표본이 지면 배경: material_id = 배경 소재, object_id = −1
    - s = 1: 중심 = 유일 표본
    - sunlit 미기록 상태로 호출: RenderError("sunlit_not_set")(UF-04-12 순서 보호)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_rasterizer.py::test_truth_layers_from_center_samples
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-10
- Parent IF: IF-04
- Goal: (P1) 열 면마다 코사인 가중 하늘 조망 계수를 반구 방향 가림으로 계산한다
- I/O Contract:
    Input:
      - facets: ThermalFacets, points: float64 [N_f,S,3](면 표본점), mesh: SceneMesh, D: int ≥ 64, texel_m: float > 0(render.shadow_texel_m 유효값)
    Output:
      - v_sky: float64 [N_f] ∈ [0, 1]
- Algorithm Summary:
    상반구(z > 0)에 Fibonacci 격자 방향 D개를 놓고 각 방향의 입체각은 2π/D입니다. 방향마다 UF-04-07(w = 그 하늘 방향, texel = render.shadow_texel_m, 8192² 상한 규칙 동일)로 깊이 지도를 만들고 UF-04-08(같은 w)로 표본점 가림을 판정합니다.
    V = (1/π)·Σ_d vis̄_d·max(0, n·ω_d)·(2π/D)이고, vis̄는 면 표본점 평균입니다. far_ground 면은 1입니다.
- Edge Cases:
    - 메시 없음(F = 0): 수평 면 1, 기운 면은 열린 하늘의 해석값과 같아짐(가림 0)
    - n·ω ≤ 0인 방향: 기여 0
    - D < 64: ConfigError(key="thermal.svf_directions", violated_rule="out_of_range")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_sky_view_factor.py::test_open_wall_canyon_analytic
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-11
- Parent IF: IF-04
- Goal: (P1) 한 시각의 열 면별 일사 비율(표본점 중 일사 비율)을 계산한다
- I/O Contract:
    Input:
      - facets: ThermalFacets, points: float64 [N_f,S,3], mesh: SceneMesh, sun: SunState, visibility: FacetVisibility | None(실행 동안 점·메시를 장치에 두는 공용 질의)
    Output:
      - lit: float32 [N_f] ∈ [0, 1]
- Algorithm Summary:
    태양이 수평선 아래면 0입니다. 아니면 표본점마다 태양 쪽에 메시 삼각형이 있는지 본 뒤(태양 방향에 수직인 평면에서 점이 삼각형 안이고 깊이 차 > 1e-6 m, 지도 해상도 없음), 면별로 비추는 점의 비율을 냅니다. far_ground 면은 1입니다.
    CPU는 삼각형마다 격자에 담은 점을 훑고, GPU는 점 하나에 스레드 하나로 그 칸에 담은 삼각형만 봅니다. 점·삼각형 판정 식이 같고 가림은 어느 삼각형이든 하나면 되므로 두 백엔드 결과가 비트 단위로 같습니다.
- Edge Cases:
    - 태양이 수평선 아래: lit 전부 0
    - 메시 삼각형이 없음: 가림 없음
    - S = 1: 0 또는 1
    - 면이 태양을 등짐(n·w ≤ 0): 0
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_thermal_facets.py::test_lit_fraction_pole_shadow_cells
      - tests/ir/unit/test_thermal_occlusion_curved.py::test_gpu_visibility_is_identical_to_cpu
      - tests/ir/unit/test_thermal_occlusion_curved.py::test_gpu_visibility_identical_when_bins_coarsen
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-12
- Parent IF: IF-04
- Goal: 한 프레임의 센서 시점 렌더링(광선 → 클리핑 → 래스터 → 가시성 → 그림자 → 진실 레이어)을 조립한다
- I/O Contract:
    Input:
      - mesh: SceneMesh, ground: GroundModel, pose: CameraPose, sun: SunState, s, M, texel_m, engine: str, backend: BackendHandle, tau_face: float64 [F] | None(REQ-029), max_glass_layers: int ≥ 1(기본 4, REQ-032)
    Output:
      - sample: SampleField(sunlit 포함, 판이 있으면 sun_factor float64 [Hs,Ws]), truth: TruthGeom(판 화소는 첫 판), glass: GlassLayer | None(첫 판, .behind로 다음 판), diag{glass_samples, glass_deeper_samples, glass_layers_truncated}
- Algorithm Summary:
    UF-04-04 → 면을 카메라 좌표로 변환 → UF-04-03 → 원근 투영(x = f·x_r/(z p)·s + 중심, q = 1/z) → UF-04-01 또는 02 → UF-04-05 → UF-04-06 순서입니다.
    태양이 떠 있으면 UF-04-07(범위 = 표본 교점 경계 + 메시 경계) → UF-04-08로 sunlit을 채우고, 마지막으로 UF-04-09를 합니다.
    τ > 0 면(판)은 불투명 패스·그림자 지도에서 빼고 따로 래스터해 UF-04-13으로 판 층을 만들며, 서로 다른 τ마다 판만의 그림자 지도로 가려지는 점의 sun_factor에 τ를 곱합니다. 판 층(시선 max(1 mm, z·2⁻²⁰) 간격)과 판 그림자 지도(1 mm, 한 장씩 만들고 버림, 판정은 텍셀의 판 평면까지 점에서 잰 거리 > 0.5 mm)는 below로 max_glass_layers장까지 벗기고(REQ-032), 더 깊은 판에 걸린 표본 수를 glass_layers_truncated·glass_sun_layers_truncated로 남깁니다. 태양을 등진 점은 계수 1입니다. pane_tau_at(면, cos θ_i)이 주어지면 곱하는 τ는 가린 판 면의 입사각에서의 값입니다(REQ-034).
- Edge Cases:
    - tau_face 길이 ≠ 면 수: RenderError("bad_tau_face"); 모든 τ가 0: 판 없음과 같은 경로(결과 동일)
    - 등록되지 않은 엔진 이름: ConfigError(key="render.engine", violated_rule="unknown_engine")
    - GPU 엔진 실패: 예외 전파(IF-11이 전체 CPU 재실행)
    - 태양 아래: sunlit 전부 0, 그림자 지도 생략
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_rasterizer.py::test_render_view_rejects_unknown_engine
    Chain Verification:
      - tests/ir/integration/test_render_truth_integration.py::test_plate_projected_area_within_0p5pct
      - tests/ir/integration/test_render_truth_integration.py::test_pole_shadow_in_rendered_view
      - tests/ir/integration/test_render_truth_integration.py::test_cpu_gpu_render_equivalence
      - tests/ir/integration/test_glass_integration.py::test_sun_passes_through_pane_with_tau
      - tests/ir/integration/test_glass_integration.py::test_band_without_transmittance_keeps_pane_opaque
      - tests/ir/integration/test_glass_layers_integration.py::test_sun_through_two_panes_of_one_material
      - tests/ir/integration/test_glass_layers_integration.py::test_run_warns_when_panes_are_truncated
      - tests/ir/integration/test_glass_layers_integration.py::test_panes_a_centimetre_apart_peel_in_view_and_sun
      - tests/ir/integration/test_glass_layers_integration.py::test_sun_layers_beyond_the_limit_are_counted
      - tests/ir/integration/test_glass_layers_integration.py::test_points_facing_away_from_the_sun_keep_factor_one
      - tests/ir/integration/test_glass_layers_integration.py::test_inner_pane_of_close_double_glazing_gets_the_outer_tau
      - tests/ir/integration/test_glass_layers_integration.py::test_sun_through_an_angle_dependent_pane
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-13
- Parent IF: IF-04
- Goal: 불투명 면보다 카메라에 가까운 판(τ > 0 면)을 표본마다 찾아 판 층을 만든다
- I/O Contract:
    Input:
      - tri_id_g: int32 [Hs,Ws](판만 래스터한 결과), src_g: int32(잘린 판 삼각형 → 면), behind: SampleField(불투명 패스), mesh, origin: float64 [3], dirs: float64 [Hs,Ws,3]
    Output:
      - glass: GlassLayer(mask bool [Hs,Ws], sample: SampleField [n], n = mask 수, hit_kind 0), n_fail: int(정확 교차 실패 수)
- Algorithm Summary:
    UF-04-06에 판 래스터 결과를 넣고 땅 거리 자리에 behind.range_m을 줍니다. 그래서 판이 불투명 면보다 엄밀히 가까운 표본만 hit_kind 0이 되고, 그 표본을 1-D로 뽑습니다.
    가장 가까운 판 하나를 남깁니다. 더 깊은 판은 UF-04-12가 below로 벗긴 래스터를 다시 넣어 얻습니다(REQ-032). sunlit·sun_factor는 UF-04-12가 채웁니다.
- Edge Cases:
    - 판이 불투명 면 뒤: mask false(판이 보이지 않음)
    - 판 표본 0개: 빈 GlassLayer(합성 생략)
    - 공유 모서리 정확 교차 실패: UF-04-06과 같은 허용 오차로 다시 시험하고 남은 수를 진단 glass_exact_hit_failures로
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_rasterizer.py::test_glass_layer_only_where_pane_is_in_front
    Chain Verification:
      - tests/ir/integration/test_glass_integration.py::test_night_pane_shows_what_is_behind
      - tests/ir/integration/test_glass_integration.py::test_glass_layer_cpu_gpu_identical
      - tests/ir/integration/test_glass_layers_integration.py::test_night_two_panes_composite_back_to_front
      - tests/ir/integration/test_glass_layers_integration.py::test_glass_layers_cpu_gpu_identical
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-04-14
- Parent IF: IF-04
- Goal: (P1) 판(τ_s > 0 면)을 지나는 빛의 몫을 열 면마다 방향별로 계산한다
- I/O Contract:
    Input:
      - facets: ThermalFacets, points: float64 [N_f,S,3], mesh: SceneMesh, tau_face: float64 [F] ∈ [0, 1](면 소재의 τ_s, 서로 다른 값 ≤ 8), backend, full: FacetVisibility | None(같은 메시·백엔드면 장치 표본점을 나눠 씀), tau_at: (faces, cos θ_i) → τ | None(REQ-035)
    Output:
      - PaneVisibility.fraction(w: float64 [3]) → float64 [N_f] ∈ [0, 1](UF-04-10·11이 FacetVisibility 대신 받음)
- Algorithm Summary:
    표본점마다 w 쪽에 있는 면을 FacetVisibility와 같은 격자·판정으로 찾아, 불투명 면이 있으면 0, 없으면 τ 무리 g마다 센 판 면 수 n_g로 Π_g τ_g^(n_g)입니다(REQ-030, 판 뒤의 판 REQ-033).
    곱은 무리 순서대로 한 번씩, 면 값은 표본 순서대로 더해 평균합니다. 셈이 정수라 CPU와 GPU(cross_facets 커널)가 비트 단위로 같습니다. tau_at이 있으면 면마다 τ(|n·w|)를 바로 곱합니다(pane_product·prod_facets, CPU·GPU 차 ≤ 1e-13, REQ-035).
- Edge Cases:
    - tau_face 길이 ≠ 면 수 또는 τ ∉ [0, 1]: RenderError("bad_tau_face")
    - 서로 다른 τ가 8개 초과: RenderError("too_many_pane_groups")
    - 판 하나가 다른 판 뒤: 두 τ를 곱함(REQ-033)
    - 같은 자리에 겹친 판 면(양면 판, 1 µm 안에서 꼭짓점이 같음): 하나만 셈
    - 두 판 삼각형의 공유 모서리 위의 점: 두 번 셈(모서리 포함 판정). 흩뿌린 표본점은 확률 0
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_pane_visibility.py::test_lit_fraction_through_panes_matches_geometry
      - tests/ir/unit/test_pane_visibility.py::test_sky_view_through_panes_lies_between_opaque_and_open
      - tests/ir/unit/test_pane_visibility.py::test_pane_visibility_rejects_bad_tau
      - tests/ir/unit/test_pane_visibility.py::test_pane_visibility_gpu_identical
      - tests/ir/unit/test_pane_visibility.py::test_stacked_panes_multiply_their_transmittances
      - tests/ir/unit/test_pane_visibility.py::test_too_many_pane_groups
      - tests/ir/unit/test_pane_visibility.py::test_stacked_panes_gpu_identical
      - tests/ir/unit/test_pane_visibility.py::test_pane_modelled_on_both_sides_counts_once
      - tests/ir/unit/test_pane_visibility.py::test_oblique_sun_through_stacked_angle_dependent_panes
      - tests/ir/unit/test_pane_visibility.py::test_angle_dependent_panes_gpu_matches_cpu
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

---

## IF-05 — 열 모델 (P1)

> 열 모델 공통 기호: 면 f의 절점 j = 0(표면) … J_f − 1(뒷면), 유한체적 열용량 C_j = ρ c_p Δz_j(표면·뒷면 절점은 반 체적), 절점 사이 전도도 G_j = k/Δz. 표면 순열유속 q_s(T₀) = q_sw + ε_lw·lw_in − ε_lw σ T₀⁴ + h_c(T_air − T₀). 기호 lw_in = dlw·V_sky + (1 − V_sky)·σT_env⁴.

- UF-ID: UF-05-01
- Parent IF: IF-05
- Goal: (P1) 객체 면·지면 격자 셀·원거리 지면 면으로 열 면 집합과 면 표본점을 만든다
- I/O Contract:
    Input:
      - mesh: SceneMesh(세분), ground: GroundModel, thermal{ground_cell_m > 0, ground_extent_m [4] | None}, S: int ≥ 4, rng: Generator(facet 흐름)
    Output:
      - facets: ThermalFacets, points: float64 [N_f,S,3] m(법선 방향 1e-3 m 띄움)
- Algorithm Summary:
    객체 면 F개를 그대로 쓰고(D-IR6), ground_extent를 ground_cell_m 격자로 나눠 셀마다 중심이 든 영역의 소재·고정 온도를 붙입니다. 원거리 면은 영역마다 1개 + 배경 1개입니다.
    표본점은 삼각형이면 √S × √S 층화 무게중심 표본(지터), 셀이면 층화 사각 표본이고, 원거리 면은 면 중심 1개를 복제합니다.
    facet_of는 hit_kind 0 → face_idx, 지면 점이 격자 안 → F + 셀 색인, 밖 → 그 영역(또는 배경)의 원거리 면으로 정합니다.
- Edge Cases:
    - 셀 수 > 4×10⁶: ConfigError(key="thermal.ground_cell_m", violated_rule="thermal_grid_too_large")
    - ground_extent 없음: 객체 경계 상자 + 30 m, 객체도 없으면 ConfigError("missing_required")
    - S가 제곱수가 아님: UF-01-03이 거부(방어적 재검사 시 ConfigError("out_of_range")). 앞 S개만 쓰면 층이 한쪽에 몰려 면 평균이 편향되므로 잘라 쓰지 않음
    - 고정 온도 없는 셀인데 소재 thermal 절 없음: ConfigError("missing_required")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_thermal_facets.py::test_facets_counts_mapping_and_samples
      - tests/ir/unit/test_thermal_facets.py::test_facet_of_sample_mapping
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-02
- Parent IF: IF-05
- Goal: (P1) 기상 CSV를 읽고 필요한 시간 구간을 덮는지 검사한다
- I/O Contract:
    Input:
      - path: pathlib.Path(CSV 머리글 time_utc, t_air_k, wind_mps, dni_wm2, dhi_wm2[, dlw_wm2][, q_gkg, p_kpa]), t_start, t_end: datetime UTC
    Output:
      - weather: WeatherSeries(t_s float64 [Nw](t_start 기준 초), t_air_k, wind_mps, dni_wm2, dhi_wm2 float64 [Nw], dlw_wm2 float64 [Nw] | None, q_gkg·p_kpa float64 [Nw](있을 때, REQ-042), cloud_pct float64 [Nw] ∈ [0, 100](있을 때, REQ-044)), at(t_s) → 선형 보간 값
- Algorithm Summary:
    CSV를 파싱해 열 존재·단위 범위를 검사합니다(t_air 200–330 K, 바람 0–60 m/s, 복사 0–1500 W/m², dlw 50–600 W/m², q 0–40 g/kg, p 50–110 kPa). 시각 오름차순과 [t_start, t_end] 피복을 확인하고, 질의는 시간 선형 보간입니다.
- Edge Cases:
    - 필수 열 누락: ConfigError(key="thermal.weather_path", violated_rule="missing_required")
    - 시각 비오름차순·중복: ConfigError("non_monotonic")
    - 구간 미피복: ConfigError("weather_coverage")
    - 범위 밖 값·비유한: ConfigError("out_of_range")
    - dlw 열 없음: dlw = None(UF-05-04가 Swinbank + 경고)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_surface_energy_balance.py::test_weather_parse_coverage_interp
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-03
- Parent IF: IF-05
- Goal: (P1) 열 면마다 층 구성에서 유한체적 절점 격자(열용량·전도도·뒷면 조건)를 만든다
- I/O Contract:
    Input:
      - facets: ThermalFacets, materials: tuple[MaterialRecord](thermal 절), dt_s: float, n_frames: int K ≥ 1
    Output:
      - grid: LayerGrid(J_max int ≤ 200, C float64 [N_f, J_max] J/(m²·K), G float64 [N_f, J_max − 1] W/(m²·K), active bool [N_f, J_max], back BackSpec 배열, total_depth_m [N_f])
- Algorithm Summary:
    층마다 절점 수 n = max(3, ⌈두께/Δz_max⌉)이고, Δz_max = 0.25·√(2κ/ω)(ω = 2π/86400)입니다. 층 경계 전도도는 직렬 합성입니다.
    면마다 절점 수가 달라 J_max로 맞추고 남는 절점은 비활성(항등 행)입니다. 지면 셀의 총 두께 < 3·√(2κ_eff/ω)이면 경고 THERMAL_DEPTH_SHALLOW를 남깁니다. κ_eff = k_eff/(ρc)_eff, k_eff = Σd_i / Σ(d_i/k_i)(직렬), (ρc)_eff = Σ(ρc)_i d_i / Σd_i입니다.
- Edge Cases:
    - 면의 절점 합 > 200: Δz_max를 키워 200에 맞추고 진단 기록
    - 고정 온도 면: 격자 만들지 않음(active 전부 false)
    - 매우 얇은 층(1e-4 m): 절점 3개(최소)
    - 열 상태 메모리 추정(N_f·J_max·8 B × 8 배열) > 4 GB 또는 프레임 온도 K·N_f·4 B > 1 GB: ConfigError(key="thermal", violated_rule="thermal_memory_too_large")(격자를 만들기 전, J_max를 센 직후)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_thermal_conduction.py::test_layer_grid_capacity_conductance_sums
      - tests/ir/unit/test_thermal_conduction.py::test_shallow_depth_warning
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-04
- Parent IF: IF-05
- Goal: (P1) 한 시각의 면별 흡수 단파·입사 장파·대류 계수·기온을 계산한다
- I/O Contract:
    Input:
      - t_s: float, sun: SunState, lit: float32 [N_f], v_sky: float64 [N_f], weather: WeatherSeries, facets, alpha_s·eps_lw float64 [N_f], T_env: float K, convection{a, b}, v_sky_sw: float64 [N_f] | None(REQ-030, 없으면 v_sky)
    Output:
      - forcing: Forcing(q_sw float64 [N_f] W/m², lw_in float64 [N_f] W/m², h_c float64 W/(m²·K), t_air float64 K; 선택 h_c_f·t_air_f·t_back float64 [N_f](REQ-031, UF-05-07이 공간 안 면에만 바꿔 채움, 없으면 None))
- Algorithm Summary:
    q_sw = α_s·(DNI·max(0, n·ŝ)·lit + DHI·V_sky,sw)이고(V_sky,sw: 판을 τ_s만큼 지나는 하늘 조망, 판 없으면 V_sky), 태양이 수평선 아래면 DNI 항은 0입니다. lw_in = dlw·V_sky + (1 − V_sky)·σT_env⁴입니다.
    dlw가 없으면 5.31e-13·T_air⁶(Swinbank)를 쓰고 경고 SKY_LW_ESTIMATED를 실행당 1회 남깁니다. h_c = a + b·wind입니다(대류만; 장파는 lw_in·방출 항으로 한 번만 셉니다, A14).
- Edge Cases:
    - V_sky ∉ [0, 1](수치 오차 ±1e-12): [0, 1]로 자름
    - DNI > 0인데 태양 아래(기상 자료 불일치): DNI 항 0, 진단 기록
    - 바람 0: h_c = a
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_surface_energy_balance.py::test_forcing_terms_and_swinbank_warning
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-05
- Parent IF: IF-05
- Goal: (P1) Crank–Nicolson과 표면 복사 선형화로 열 면 전체를 한 시간 단계 전진한다
- I/O Contract:
    Input:
      - T: float64 [N_f, J_max] K, grid: LayerGrid, forcing_n, forcing_n1: Forcing(t_n, t_{n+1}), eps_lw float64 [N_f], dt: float s
      - front_bc: "energy_balance"(기본) | ("dirichlet", T₀(t) → K)(시험용 인자, config 키 아님; 해석해 수락 시험에서 표면 절점을 주어진 값으로 고정)
    Output:
      - T_next: float64 [N_f, J_max] K, q_surf_mean: float64 [N_f] W/m²(단계 평균 표면 순유속, 에너지 잔차용), q_back_mean: float64 [N_f] W/m²(CN과 같은 ½(qⁿ + qⁿ⁺¹) 뒷면 유속, 유입 +, 단열이면 0)
- Algorithm Summary:
    C(T^{n+1} − T^n)/dt = ½[A T^{n+1} + b^{n+1}] + ½[A T^n + b^n]입니다. 표면 행에는 q_s를 넣되 σT⁴는 T^n 주변에서 1차 선형화합니다.
    뒷면 행은 back 종류(단열·고정·대류·유속)를 따릅니다. 일괄 Thomas로 풀고, 얻은 T^{n+1}에서 선형화를 다시 해 Newton 1회 더 풉니다.
    back = exposed 묶음은 뒷면 행에도 뒷면 열 면(UF-05-08)의 forcing으로 같은 선형화 표면 유속을 넣습니다. 행렬이 단계마다 바뀌므로 그 묶음만 매 단계 Thomas 소거를 다시 하고, 두 표면을 함께 Newton 1회 더 풉니다. q_back_mean은 뒷면 표면 순유속입니다. 고정 온도 면은 건너뜁니다. forcing에 면별 h_c_f·t_air_f·t_back(REQ-031)이 있으면 스칼라 h_c·t_air와 convective 뒷면의 재질 t_k 대신 그 면의 값을 씁니다. GPU 백엔드(REQ-018, thermal/gpu.py GpuThermalStepper)는 같은 묶음·상수 소거를 호스트에서 만들고, 단계마다 묶음당 CUDA 커널 하나로 면 열마다 한 스레드가 같은 식을 같은 순서로 풉니다(--fmad=false). CPU와의 차이는 pow·합의 반올림뿐입니다(상대 1e-9 안). front_bc는 energy_balance만 받습니다.
- Edge Cases:
    - 풀이 결과 비유한 또는 T ≤ 0 K: ThermalError(facet_index = 첫 위반 면, GPU도 같은 면)
    - GPU에 dirichlet 앞면: ThermalError(unsupported_front_bc)
    - dt가 매우 큼(900 s): CN은 무조건 안정, 정확도는 시험 허용치로 관리
    - 비활성 절점: 값 유지(항등 행)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_thermal_conduction.py::test_slab_steady_linear_profile
      - tests/ir/unit/test_thermal_conduction.py::test_periodic_semi_infinite_amplitude_phase
      - tests/ir/unit/test_surface_energy_balance.py::test_radiative_equilibrium_thin_plate
      - tests/ir/unit/test_surface_energy_balance.py::test_exposed_back_thin_and_thick_plate
      - tests/ir/unit/test_thermal_gpu.py::test_gpu_stepper_matches_cpu_for_every_back_condition
      - tests/ir/unit/test_thermal_gpu.py::test_gpu_stepper_reports_the_bad_facet
      - tests/ir/unit/test_thermal_gpu.py::test_gpu_rejects_dirichlet_front
      - tests/ir/unit/test_enclosure.py::test_per_facet_overrides_equal_scalars_and_move_only_their_rows
      - tests/ir/unit/test_enclosure.py::test_per_facet_overrides_gpu_matches_cpu
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-08
- Parent IF: IF-05
- Goal: (P1) back = exposed인 면마다 법선이 반대인 뒷면 열 면을 덧붙인다
- I/O Contract:
    Input:
      - facets: ThermalFacets, points float64 [N_f, S, 3], exposed: bool [n_object](열로 풀고 소재 back = exposed인 객체 면)
    Output:
      - facets': ThermalFacets(끝에 kind = 3 뒷면 열 면 추가, back_of int64 [N_f'](앞면 → 뒷면 열 면 색인, 없으면 −1)), points' float64 [N_f', S, 3]
- Algorithm Summary:
    뒷면 열 면은 앞면과 같은 중심·면적·소재, 법선 −n, fixed_temperature NaN. 표본점은 앞면 표본점을 법선 반대로 2e-3 m 옮김(앞면은 +1e-3 m 띄움). 기존 색인은 바꾸지 않음(D-IR6 유지).
    facet_of는 객체 면을 뒤에서 본 표본(normal_eff · n < 0)이고 back_of ≥ 0이면 뒷면 열 면을 고름. 열 층 격자는 kind 3을 풀지 않고, 앞면 행의 뒷면 경계가 그 forcing을 씀.
- Edge Cases:
    - exposed 면 0개: 입력 그대로
    - exposed인데 고정 온도 면: 대상 아님(풀지 않으므로)
    - 하늘 조망·일사 비율·주변 온도는 다른 면과 같은 함수로 계산(뒷면 열 면도 장면 평균 T_env에 들어감)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_thermal_facets.py::test_back_facets_for_exposed_faces
      - Coverage target: >= 90%
    Chain Verification:
      - tests/ir/integration/test_thin_shell_integration.py::test_back_side_seen_by_sensor
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-06
- Parent IF: IF-05
- Goal: (P1) 주변 교환 온도 T_env를 계산한다
- I/O Contract:
    Input:
      - T_surface: float64 [N_f] K, facets: ThermalFacets, mode ∈ {scene_mean, air}, t_air: float K
    Output:
      - T_env: float K
- Algorithm Summary:
    scene_mean이면 객체 면과 지면 셀(far 제외)의 면적 가중 평균이고, air면 t_air입니다.
- Edge Cases:
    - 객체·셀 면적 합 0: t_air 반환
    - NaN 포함: ThermalError("non_finite_env")
    - 고정 온도 면: 그 고정값을 평균에 포함
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_surface_energy_balance.py::test_env_temperature_modes
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-07
- Parent IF: IF-05
- Goal: (P1) 예열부터 마지막 프레임까지 열 모델을 시간 적분하고 프레임 시각 면 온도와 진단을 낸다
- I/O Contract:
    Input:
      - facets, points, grid: LayerGrid, materials, weather: WeatherSeries, sun_at: Callable, render 질의(UF-04-07/10/11), frames.t_utc [K], dt_s, spinup_h, convection, t_env_mode, backend: "cpu" | "gpu"(기본 cpu, 실행 백엔드를 따름), enclosures: Enclosures | None(UF-05-09, REQ-031), labels: str [N_f] | None(REQ-038, 면 이름 "<물체>/<부품>"(노출 뒷면은 앞면 이름)·"ground"·"far ground", 실행기가 만듦; None이면 면 종류), mean_reset: bool(REQ-039, 실행기는 thermal.mean_reset, 함수 기본 false)
    Output:
      - result: ThermalResult(t_frames_k float32 [K, N_f], t_env_k [K], v_sky [N_f], report{converged, init_sensitivity_k, energy_residual_rel, n_steps, lit_queries(태양이 떠 있을 때 새로 푼 일사 질의 수), enclosures(있을 때만: <id> → volume_m3, air_changes_per_hour, inside_fronts, inward_backs, air_k [K]), 미수렴이면 unconverged [{group, facets, max_k, spinup_needed_h}](max_k 큰 순서)·spinup_needed_h(REQ-038), mean_resets(REQ-039), start_memory_k(REQ-040)})
- Algorithm Summary:
    V_sky를 한 번 구합니다(UF-04-10). t_start = t_first − spinup에서 dt 간격으로 진행하며, 단계마다 sun_at → lit(지금 쓰는 방향, 없으면 이미 푼 어느 방향이든 0.25° 안이면 재사용: 예열 날마다 같은 길을 되밟는 태양. 512 MiB까지 보관) → UF-05-04 → UF-05-05 → UF-05-06 → (공간이 있으면) UF-05-10을 합니다. 공간 안 면의 forcing은 한 걸음 전 공기 온도로, 안쪽 앞면의 하늘 아닌 장파는 T_mrt(복사 전도 가중 평균)로, 안을 향한 convective 뒷면의 뒤쪽 온도는 작용 온도 (h_c·T_a + h_r·T_mrt)/h로 덮어씁니다(REQ-031).
    본 해는 모든 절점을 t_start의 T_air로 두고 시작합니다(고정 온도 면 제외). 예열 구간에서는 초기 T_air + 10 K인 탐침 사본을 같은 일괄 풀이에 붙여 함께 풀고, 첫 프레임 시각 t_b의 최대 차가 init_sensitivity_k입니다(> 0.1 K면 경고 THERMAL_NOT_CONVERGED, 탐침은 그 뒤 버림). mean_reset이면 예열 첫 floor(D/2)일(D = 예열 일수)의 끝마다 단열·고정 뒷면 열의 하루 평균 분포를 정상 분포(표면 평균 균일 / 열저항 직선)로 바꾸고 출렁임은 남깁니다(본 해·탐침 모두, REQ-039). 차를 하루의 정수 배 앞 t_a(t_0 = 마지막 리셋 또는 시작과 t_b의 가운데에 가장 가까움, 이틀 미만이면 가운데)에도 읽어 d ∝ (t − t_0)^(−p)로 맞추고, 0.1 K 넘는 면을 이름별로 묶어 필요한 예열의 최댓값을 냅니다(REQ-038, 예열의 100배 넘으면 None). 탐침은 자기 공간 공기(+10 K)를 갖고 공기도 비교하며, 판정은 차 × max(1, |마지막 하루 평균 − 시작 온도| / 10 K)로 합니다(REQ-040).
    고정 온도 면 중 기온을 따르는 것(UF-01-08)은 단계마다 그 시각 기온 + 차이로 둡니다. 프레임 시각 온도는 앞뒤 단계의 선형 보간이고, 에너지 잔차는 Σ(q_surf_mean + q_back_mean)·dt − Σ C ΔT(J/m², 유입 +, UF-05-05 출력)를 면별로 누적해 상대값 최대를 기록합니다. backend = gpu이면 절점 상태, forcing(UF-05-04), 기온 따르기, 장면 평균 환경 온도(UF-05-06)를 장치 배열로 두고 UF-05-05의 GPU 풀이를 씁니다. 햇빛 질의 결과와 프레임 온도만 호스트를 오갑니다.
- Edge Cases:
    - 기상 구간 미피복: UF-05-02의 ConfigError 전파
    - 프레임 시각이 단계 격자와 정확히 일치: 보간 가중 1
    - 모든 면이 고정 온도: 적분 생략, 고정값을 결과로(경고 없음)
    - ThermalError: 그대로 전파
    - 미수렴 면의 차가 줄지 않음(p ≤ 0)·첫 읽기 없음: 그 묶음과 실행의 spinup_needed_h = None, 경고 본문은 "no estimate"
    - 차가 거의 줄지 않아 어림이 부동소수 범위를 넘음: None(넘침 경고를 내지 않음)
    - 묶음이 다섯보다 많음: 경고 본문은 다섯까지와 "and <n> more", report에는 전부
    - 예열 이틀 미만(D < 2) 또는 단열·고정 뒷면 열이 없음: 리셋 없음(mean_resets = 0)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_thermal_conduction.py::test_run_thermal_simulation_guards
      - tests/ir/unit/test_thermal_gpu.py::test_run_thermal_gpu_matches_cpu
      - tests/ir/unit/test_thermal_conduction.py::test_sunlit_fractions_reused_across_spinup_days
      - tests/ir/unit/test_enclosure.py::test_enclosure_air_overrides_inside_forcing_and_tracks_surface_means
      - tests/ir/unit/test_thermal_conduction.py::test_not_converged_report_groups_facets_and_estimates_the_spinup
      - tests/ir/unit/test_thermal_conduction.py::test_facet_labels_name_object_parts_backs_and_ground
      - tests/ir/unit/test_thermal_conduction.py::test_mean_reset_replaces_the_day_mean_profile_and_keeps_the_swing
      - tests/ir/unit/test_thermal_conduction.py::test_start_scale_grows_with_the_start_error_and_never_shrinks
      - tests/ir/unit/test_thermal_conduction.py::test_spinup_estimate_of_a_barely_shrinking_tail_is_none_without_overflow_warnings
    Chain Verification:
      - tests/ir/integration/test_thermal_solver_integration.py::test_energy_residual_and_convergence_warning
      - tests/ir/integration/test_thermal_solver_integration.py::test_not_converged_warning_names_the_parts_and_a_spinup_that_converges
      - tests/ir/integration/test_thermal_solver_integration.py::test_mean_reset_converges_a_short_spinup_towards_a_long_one
      - tests/ir/integration/test_enclosure_integration.py::test_probe_has_its_own_air_and_the_start_error_sizes_the_warning
      - tests/ir/integration/test_thermal_geometry_integration.py::test_shadowed_ground_cools
      - tests/ir/integration/test_enclosure_integration.py::test_enclosed_air_warms_the_glasshouse
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-09
- Parent IF: IF-05
- Goal: (P1) thermal.enclosures 물체의 부피와 그 공기를 마주한 면의 앞·뒤를 찾는다(REQ-031)
- I/O Contract:
    Input:
      - facets: ThermalFacets, mesh: SceneMesh, specs: tuple[{object: str, air_changes_per_hour: float ≥ 0, h_inside_wm2k: float > 0, parts?: tuple[str](REQ-037, 공간을 이루는 부품, 기본 전부)}], back_convective: bool [N_f](뒷면 경계가 convective인 풀이 객체 면)
    Output:
      - Enclosures(names tuple[str], volume_m3 float64 [E] > 0, ach_per_h [E], h_inside [E] W/(m²·K), front int64 [N_f], back int64 [N_f](공간 색인, 없으면 −1), notes tuple[(경고 코드, 내용)])
- Algorithm Summary:
    물체 삼각형으로 V = Σ z̄ n_z A를 구합니다(바닥 없는 껍질은 땅 z = 0이 닫음). 면 중심 ± 1e-3 m·n의 점 위의 물체 삼각형 수를 UF-04-11의 격자 탐색(pane_crossings)으로 세어 홀수면 안입니다(앞: far 아닌 면, 뒤: back_convective 면).
    여러 공간 안의 점은 가장 작은 공간에, 땅에 놓인 바닥(n_z < 0, z ≤ 2 mm) 밑 지면 셀은 밖에 둡니다. 공유 모서리는 질의점을 수 μm 옮겨 피합니다.
- Edge Cases:
    - specs 빈 목록: E = 0, front·back 모두 −1
    - 물체가 장면에 없음 / 두 번 적음: ConfigError(unknown_object / duplicate_enclosure, key thermal.enclosures[i].object)
    - V ≤ 1e-6 m³(안쪽을 향한 면, 평면): ConfigError(enclosure_not_closed)
    - 수직 삼각형(투영 면적 0): 만남 판정에서 뺌
    - 바닥 없이 땅에서 떠 있음 / 마주한 면 없음: notes에 ENCLOSURE_OPEN_ABOVE_GROUND / ENCLOSURE_NO_SURFACES(UF-11-05가 경고)
    - parts에 물체에 없는 부품: ConfigError(unknown_part, key thermal.enclosures[i].parts)
    - 삼각형 수만 개: 격자 탐색이라 점 × 삼각형에 비례하지 않음(1.9만 삼각형·4만 점 < 5 s 시험)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_enclosure.py::test_floor_on_the_ground_hides_the_cells_below
      - tests/ir/unit/test_enclosure.py::test_open_shell_above_ground_is_noted
      - tests/ir/unit/test_enclosure.py::test_inside_test_scales_with_many_triangles
      - tests/ir/unit/test_enclosure.py::test_enclosure_parts_leave_out_a_canopy
      - tests/ir/unit/test_enclosure.py::test_inside_open_shell_is_closed_by_the_ground
      - tests/ir/unit/test_enclosure.py::test_inside_raised_closed_box_excludes_the_space_below
      - tests/ir/unit/test_enclosure.py::test_shell_volume_open_and_closed
      - tests/ir/unit/test_enclosure.py::test_locate_enclosures_marks_inside_fronts_and_inward_backs
      - tests/ir/unit/test_enclosure.py::test_locate_enclosures_smallest_wins_and_errors
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-05-10
- Parent IF: IF-05
- Goal: (P1) 공간마다 공기 온도를 한 시간 단계 진행한다(REQ-031)
- I/O Contract:
    Input:
      - t_air: float64 [E] K, t_out: float K, dt: float s > 0, volume_m3 [E], ach_per_h [E], ha_e: float64 [E] W/K(Σ hA ≥ 0), hat_e: float64 [E] W(Σ hA·T_s)
    Output:
      - t_air': float64 [E] K
- Algorithm Summary:
    후진 오일러 T' = (ρcV/dt·T + Σ hA T_s + G_v T_out)/(ρcV/dt + Σ hA + G_v), G_v = ρcV·ACH/3600, ρc = 1.2 × 1005 J/(m³·K).
- Edge Cases:
    - dt ≤ 0 또는 t_out 비유한: ValueError
    - hat_e 비유한 또는 ha_e < 0: ValueError
    - ACH = 0이고 마주한 면 없음: 공기 온도 유지
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_enclosure.py::test_step_enclosure_air_steady_state_and_ventilation
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

---

## IF-06 — 대기·조명 모델

- UF-ID: UF-06-01
- Parent IF: IF-06
- Goal: 대기 표 .npz를 읽어 필수 배열·형상·값 범위를 검사하고 SI 단위로 바꾼다
- I/O Contract:
    Input:
      - path: pathlib.Path(.npz), 배열 lambda_um [L_t], view_zenith_deg [V], sun_zenith_deg [Z], tau_view [V,L_t], path_radiance [Z,V,L_t], tau_sun [Z,L_t], sky_irradiance [Z,L_t], 속성 배열(0차원 문자열·실수) sensor_alt_m, ground_alt_m, source
    Output:
      - table: AtmTable(lam_m, theta_v_rad, theta_s_rad 증가, tau_view, l_path W/(m²·sr·m), tau_sun, e_sky W/(m²·m), sensor_alt_m, ground_alt_m, source)
- Algorithm Summary:
    np.load(allow_pickle = False)로 읽고 필수 키·형상·격자 단조 증가·τ ∈ [0, 1]·복사량 ≥ 0을 검사합니다. 복사량은 ×1e6(μm⁻¹ → m⁻¹), 각도는 rad, λ는 m로 바꿉니다.
- Edge Cases:
    - 파일 없음·pickle 필요: ConfigError(key="atmosphere.path", violated_rule="source_unreadable")
    - 키 누락: ConfigError("missing_required")
    - 형상 불일치: ConfigError("shape_mismatch")
    - τ ∉ [0, 1], 음수 복사량, 비유한: ConfigError("out_of_range")
    - 격자 비증가: ConfigError("non_monotonic")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_atmosphere_models.py::test_load_table_units_and_validation
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-06-02
- Parent IF: IF-06
- Goal: 대기 표의 파장 축을 센서 분광 격자로 선형 보간한다
- I/O Contract:
    Input:
      - table: AtmTable, grid: SpectralGrid
    Output:
      - table_g: AtmTable(λ = grid.lam_m, L열)
- Algorithm Summary:
    모든 분광 배열을 λ에 대해 선형 보간합니다(np.interp, 축별). 격자가 표 범위 밖이면 거부합니다.
- Edge Cases:
    - 격자가 표 λ 범위를 넘음: ConfigError("table_coverage")
    - 표 λ가 격자와 같음: 값 비트 동일 복사
    - L_t = 1: ConfigError("table_coverage")(보간 불가)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_atmosphere_models.py::test_spectral_resample_nodes_exact
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-06-03
- Parent IF: IF-06
- Goal: 균질 등온층 근사로 프레임 대기 상태를 만든다
- I/O Contract:
    Input:
      - beta: float64 [L] 1/m(지면 소광계수, config _per_km에서 ×1e-3 변환, 스칼라는 상수 배열), t_air_k: float ∈ [200, 330], H_s: float m > 0, h_sensor_m: float, sun: SunState, grid: SpectralGrid, dhi_wm2: float ≥ 0(기본 0, REQ-041), beta_mixed: float64 [L] 1/m | None(기본 None, REQ-043), H_m: float m > 0(기본 8000), cloud_fraction: float ∈ [0, 1](기본 0, REQ-044), cloud_temperature_offset_k: float ∈ [0, 80](기본 11), cloud_emissivity: float ∈ (0, 1](기본 1)
    Output:
      - state: AtmosphereState(tau_v(θ_v), l_path(θ_v), tau_s [L], e_sky [L])
- Algorithm Summary:
    소광계수 β·e^{−z/H_s} 한 연직 분포에서 τ_v(θ) = exp(−β·H_s·(1 − e^{−h_sensor/H_s})/cos θ), L_path = (1 − τ_v)·B_λ(T_air)입니다. τ_s = exp(−β·H_s/cos θ_s)(전층)이고 태양 아래면 0입니다.
    E_sky = π·(1 − exp(−1.66·β·H_s))·B_λ(T_air) + DHI·π·B_λ(λ, 5772 K)/(σ·5772⁴)(REQ-041, 산란 햇빛, 회색 모양)입니다. B는 UF-07-01입니다.
    beta_mixed가 있으면 β_m·H_m·(1 − e^{−h_sensor/H_m})를 시선 두께에, β_m·H_m을 전층 두께에 더해 같은 식들에 씁니다(REQ-043). cloud_fraction c > 0이면 E_sky에 π·c·ε_c·exp(−1.66·col)·B_λ(T_air − ΔT_c)를 더합니다(구름층 하나, 그 아래 맑은 기주를 지남, REQ-044).
- Edge Cases:
    - β = 0: τ = 1, L_path = 0, E_sky = 0(none과 같음)
    - beta_mixed = None: 이전과 비트 단위로 같음. H_m = H_s: β + β_m 하나와 같음(시험)
    - cloud_fraction = 0: 이전과 비트 단위로 같음. 구름은 E_sky만 바꾸고 τ_v·L_path·τ_s는 그대로(시험)
    - h_sensor ≫ H_s(15 km, H_s 2 km): 시선 광학 두께가 전층 β·H_s/cos θ에 다가가고 넘지 않음(시험)
    - θ_v ≥ 89.9°: IF-01이 거부했으므로 방어적으로 RadiometryError("grazing_view")
    - 태양 천정각 > 89°이고 위에 있음: τ_s 식 그대로(1/cos θ_s 큼)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_atmosphere_models.py::test_homogeneous_isothermal_identity
      - tests/ir/unit/test_atmosphere_models.py::test_homogeneous_zero_extinction_equals_none
      - tests/ir/unit/test_atmosphere_models.py::test_homogeneous_high_sensor_bounded_by_column
      - tests/ir/unit/test_atmosphere_models.py::test_homogeneous_diffuse_sun_from_weather_dhi
      - tests/ir/unit/test_atmosphere_models.py::test_homogeneous_mixed_gas_scale_height
      - tests/ir/unit/test_atmosphere_models.py::test_homogeneous_cloud_term
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-06-04
- Parent IF: IF-06
- Goal: 대기 표에서 프레임의 태양 천정각으로 보간한 대기 상태를 만든다
- I/O Contract:
    Input:
      - table_g: AtmTable(격자 λ), sun: SunState, theta_v_range: (float, float) rad
    Output:
      - state: AtmosphereState(tau_v(θ_v) [N,L], l_path(θ_v) [N,L], tau_s [L], e_sky [L])
- Algorithm Summary:
    θ_s로 l_path [Z,V,L] → [V,L], tau_sun·sky_irradiance [Z,L] → [L]을 한 번 선형 보간합니다(태양 아래면(solar.enabled = false 포함) tau_s = 0이고, e_sky·l_path는 실제 θ_s와 무관하게 표의 최대 θ_s 행(≥ 90°, 야간 행) 값을 씁니다. 박명의 산란광은 무시하고, 최대 행 ≥ 90°는 UF-06-05가 보장).
    질의 θ_v [N]는 V 축 선형 보간으로 [N, L]을 냅니다.
- Edge Cases:
    - θ_s가 표 범위 밖(태양 위): ConfigError(key="atmosphere.path", violated_rule="table_coverage")
    - 태양 아래인데 표의 최대 θ_s 행 < 90°: ConfigError("table_coverage")(UF-06-05 선검사 뒤라 방어적)
    - 질의 θ_v가 표 범위 밖: RadiometryError("table_coverage")(IF-01·IF-06 선검사 뒤라 방어적)
    - 격자점과 같은 θ: 표 값 비트 동일
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_atmosphere_models.py::test_table_bilinear_matches_independent
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-06-05
- Parent IF: IF-06
- Goal: atmosphere 절에 따라 대기 모델을 만들고 피복·고도 검사와 출처 정리를 한다
- I/O Contract:
    Input:
      - atmosphere: 정규화 절, grid: SpectralGrid, h_sensor_m: float(프레임 평균 고도), theta_v_range: (float, float), sun_zenith_range: (float, float)(프레임들), t_air_frames: 프레임별 기온 K(t_air_source = weather일 때), dhi_frames: 프레임별 날씨 DHI W/m²(diffuse_sun = weather일 때, REQ-041), humidity_frames: 프레임별 날씨 절대습도 g/m³(humidity_source = weather일 때, REQ-042; 실행기가 q_gkg·p_kpa·t_air_k로 ρ_w = 216.7·e/T를 구함), cloud_frames: 프레임별 날씨 구름양 0–1(clouds = weather일 때, REQ-044; 실행기가 cloud_pct/100)
    Output:
      - model: AtmosphereModel(kind, source dict, frame_state(sun, h_sensor_m, frame = 0) → AtmosphereState)
- Algorithm Summary:
    none은 상수 상태(τ = 1, 0)이고, homogeneous는 UF-06-03을 감쌉니다(t_air_source = weather이면 그 프레임의 기온을 넣음. humidity_source = weather이면 β = max(0, β_ref + k_w·(ρ_frame − ρ_ref))를 넣음, REQ-042. mixed_extinction_per_km이 있으면 β_m과 H_m을 넣음, REQ-043. clouds = weather이면 그 프레임의 구름양을 [0, 1]로 잘라 넣음, REQ-044). table은 UF-06-01 → 02를 한 번 하고, θ_v 범위·태양 위 프레임의 θ_s 범위 피복을 검사한 뒤 UF-06-04를 감쌉니다.
    |sensor_alt_m − h_sensor|/h_sensor > 0.05면 경고 ATMOSPHERE_ALTITUDE_MISMATCH입니다. source는 none·homogeneous면 {"model": kind, 매개변수}, table이면 파일 속성과 sha256입니다.
- Edge Cases:
    - θ_v 범위 미피복: ConfigError("table_coverage")
    - 야간 프레임(solar.enabled = false 포함)이 하나라도 있음: 표의 최대 θ_s 행 ≥ 90°인지 검사, 아니면 ConfigError("table_coverage")(야간 행 없음). 모든 프레임이 야간이면 태양 위 피복 검사는 생략
    - t_air_source = weather인데 t_air_frames 없음: ConfigError("missing_required")
    - diffuse_sun = weather인데 dhi_frames 없음: ConfigError(key="thermal.weather_path", "missing_required"). 태양 아래 프레임은 DHI를 더하지 않음
    - humidity_source = weather인데 humidity_frames 없음(또는 날씨에 q_gkg·p_kpa 열 없음): ConfigError(key="thermal.weather_path", "missing_required"). 수증기 표가 격자 미피복: ConfigError("table_coverage"). ρ_frame = ρ_ref이면 β_ref 그대로(비트 동일), β < 0은 0으로 자름
    - mixed 표가 격자 미피복: ConfigError(key="atmosphere.homogeneous.mixed_extinction_per_km", "table_coverage")
    - clouds = weather인데 cloud_frames 없음(또는 날씨에 cloud_pct 열 없음): ConfigError(key="thermal.weather_path", "missing_required")
    - 하위 UF 예외: 전파
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_atmosphere_models.py::test_build_model_dispatch_and_warnings
      - tests/ir/unit/test_atmosphere_models.py::test_homogeneous_air_temperature_per_frame
      - tests/ir/unit/test_atmosphere_models.py::test_absolute_humidity_from_weather_columns
      - tests/ir/unit/test_atmosphere_models.py::test_homogeneous_beta_follows_weather_humidity
    Chain Verification:
      - tests/ir/integration/test_atmosphere_radiometry_integration.py::test_air_temperature_follows_weather
      - tests/ir/integration/test_atmosphere_radiometry_integration.py::test_table_coverage_and_altitude_warning
      - tests/ir/integration/test_atmosphere_radiometry_integration.py::test_isothermal_blackbody_through_chain
      - tests/ir/integration/test_atmosphere_radiometry_integration.py::test_diffuse_sun_lights_the_swir_shadow
      - tests/ir/integration/test_atmosphere_radiometry_integration.py::test_extinction_follows_weather_humidity
      - tests/ir/integration/test_atmosphere_radiometry_integration.py::test_mixed_gas_scale_height_run
      - tests/ir/integration/test_atmosphere_radiometry_integration.py::test_sky_takes_weather_clouds
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

---
## IF-07 — 복사 계산

> 기호: 분광 격자 λ_j, Simpson 구적 가중 w_j(SpectralGrid.w_quad), 상대 응답 R_j(광학·필터), 검출기 가중 D_j = η_j·λ_j/(hc)(photon) 또는 α_j(bolometer). 대역량 l_band = Σ_j w_j R_j L_j, l_det = Σ_j w_j R_j D_j L_j(검출기 신호는 필터 응답과 검출기 응답을 함께 곱함).

- UF-ID: UF-07-01
- Parent IF: IF-07
- Goal: 파장 격자와 온도 배열에서 플랑크 분광 복사휘도를 계산한다
- I/O Contract:
    Input:
      - lam_m: float64 [L] m > 0, T_k: float64 [N] K > 0, xp: numpy | cupy
    Output:
      - B: float64 [N, L] W/(m²·sr·m) ≥ 0
- Algorithm Summary:
    x = c₂/(λT), c₂ = hc/k_B, B = c₁/λ⁵/expm1(x), c₁ = 2hc²입니다. x > 700이면 0으로 둡니다(오버플로 방지, 값 < 1e-300).
- Edge Cases:
    - T ≤ 0 또는 비유한: RadiometryError("bad_temperature")
    - N = 0: [0, L] 빈 배열
    - 매우 작은 x(장파장·고온): expm1로 정밀도 유지
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_planck_band.py::test_planck_against_quad_and_stefan_boltzmann
      - tests/ir/unit/test_planck_band.py::test_planck_overflow_and_bad_inputs
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-02
- Parent IF: IF-07
- Goal: 대역 복사휘도에서 같은 이산 적분 규칙으로 밝기온도를 역산한다
- I/O Contract:
    Input:
      - grid: SpectralGrid, l_band: float64 [N] W/(m²·sr), weight ∈ {resp, det}(기본 resp)
    Output:
      - T_b: float64 [N] K, 범위 밖은 NaN
- Algorithm Summary:
    L_band(T) = Σ w_j R_j B(λ_j, T)를 T = 100 ~ 3000 K, 1 K 간격 표로 만들고(실행당 1회 캐시), 단조 보간으로 초기값을 얻습니다.
    해석 미분 ∂B/∂T로 Newton 3회를 합니다. 순방향과 같은 이산 규칙이라 왕복 오차는 Newton 수렴 오차뿐입니다.
- Edge Cases:
    - l_band < L_band(100 K) 또는 > L_band(3000 K): NaN, 개수 반환(오류 아님)
    - l_band ≤ 0: NaN
    - N = 0: 빈 배열
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_planck_band.py::test_brightness_inverse_roundtrip_1mK
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-03
- Parent IF: IF-07
- Goal: 표본마다 소재 색인과 온도(와 P1 열 면의 V_sky)를 조회한다
- I/O Contract:
    Input:
      - sample: SampleField, mesh: SceneMesh, ground: GroundModel
      - (P1) thermal: ThermalResult | None, facets: ThermalFacets | None, k: int(프레임 색인)
    Output:
      - mat_idx: int16 [Hs,Ws], T: float64 [Hs,Ws] K, v_sky: float64 [Hs,Ws] | None
- Algorithm Summary:
    소재 색인은 hit_kind 0 → mesh.material_idx[face_idx], 1 → 영역 소재, 2 → 배경 소재입니다. 열 결과가 없으면 온도도 같은 규칙(mesh.fixed_temperature_k, 영역·배경 온도)입니다.
    열 결과가 있으면 f = facets.facet_of(sample)로 T = thermal.t_frames_k[k, f], v_sky = thermal.v_sky[f]를 읽고, 고정 온도 면은 고정값입니다. 기온을 따르는 면(UF-01-08)도 열 프레임 값을 씁니다. 열 결과 없이 그런 면이 남으면 RadiometryError(missing_temperature)입니다.
- Edge Cases:
    - 조회 결과 NaN(P0에서 온도 누락): RadiometryError("missing_temperature")
    - 열 결과 있는데 facets 없음: RadiometryError("thermal_mapping_missing")
    - k 범위 밖: RadiometryError("bad_frame_index")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_radiance_model.py::test_resolve_temperatures_p0_and_p1
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-04
- Parent IF: IF-07
- Goal: P0 식(대역 회색체 방출 + Lambert 태양·하늘 반사 + 경로)으로 표본별 대역량을 분광 적분한다
- I/O Contract:
    Input:
      - sample: SampleField, mat_idx: int16 [Hs,Ws], T: float64 [Hs,Ws](UF-07-03 출력), eps_band: float64 [n_material]
      - sun: SunState, e_sun: float64 [L], atm: AtmosphereState, grid: SpectralGrid, detector_kind, chunk: int(기본 2¹⁶), xp
    Output:
      - rad: SampleRadiance(l_band, l_det float64 [Hs,Ws], temperature_k = T)
- Algorithm Summary:
    표본 묶음마다 [n, L] 배열을 만듭니다. L = τ_v(θ_v)·[ε·B(T) + (1 − ε − τ)/π·(E_sun·τ_s·cos_i + E_sky)] + L_path(θ_v)이고, cos_i = max(0, n_eff·ŝ)·sunlit·sun_factor입니다(태양 아래면 0, τ·sun_factor는 REQ-029, 판 없으면 0·1).
    l_band = Σ_j L_j·(w_j R_j), l_det = Σ_j L_j·(w_j R_j D_j)를 j = 0 … L − 1 순서의 고정 누적 루프로 줄입니다(행렬곱·BLAS를 쓰지 않아 합 순서가 정해짐).
- Edge Cases:
    - 음수 L(표 값 오류 등): RadiometryError("negative_radiance")
    - 묶음 크기만 다른 두 호출(같은 백엔드): 결과 비트 동일(시험). 표본마다 같은 순서로 누적하므로 묶음 경계와 무관
    - 표본 수 0: 빈 결과
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_radiance_model.py::test_blackbody_band_against_quad
      - tests/ir/unit/test_radiance_model.py::test_lambert_solar_reflection_sw0
      - tests/ir/unit/test_radiance_model.py::test_chunk_size_invariance
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-05
- Parent IF: IF-07
- Goal: (P1) 방향 방사율·lobe BRDF·주변 반사를 넣은 P1 식으로 표본별 대역량을 분광 적분한다
- I/O Contract:
    Input:
      - UF-07-04 입력 + materials(EmissivityModel·BrdfModel), v_sky float64 [Hs,Ws](없으면 1), T_env: float K(없으면 사용 안 함)
    Output:
      - rad: SampleRadiance
- Algorithm Summary:
    소재별로 표본을 묶어 ε(λ, θ_r)(cos θ_r = cos_view), f_r(ŝ → −dir), ρ_DHR = 1 − ε − τ(θ_r)(REQ-034, opaque면 τ = 0, UF-07-07의 불투명 패스)를 구합니다.
    L = τ_v·[ε·B(T) + f_r·E_sun·τ_s·cos_i + ρ_DHR·(E_sky/π·V + (1 − V)·B(T_env))] + L_path이고, 적분은 UF-07-04와 같습니다.
- Edge Cases:
    - V = 1·lambert·회색 소재: UF-07-04 결과와 상대 ≤ 1e-12(시험)
    - n·ŝ ≤ 0: f_r 항 0
    - 소재 모델 호출 실패(non_unit_direction): RadiometryError 전파
    - 방향 방사율 θ > θ_max 표본: 소재 모델 clamp_count를 모아 0보다 크면 실행당 1회 경고 EMISSIVITY_ANGLE_CLAMPED(개수)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_p1_radiance.py::test_p1_reduces_to_p0_for_gray_lambert_open_sky
      - tests/ir/unit/test_p1_radiance.py::test_environment_term_and_specular_glint
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-06
- Parent IF: IF-07
- Goal: 표본 대역 복사휘도를 화소 면적 평균한 radiance_ap와 그 밝기온도를 만든다
- I/O Contract:
    Input:
      - l_band: float64 [Hs,Ws], s, M, (ny, nx), grid: SpectralGrid
    Output:
      - radiance_ap: float32 [ny,nx] W/(m²·sr), brightness_temp_k: float32 [ny,nx] K(범위 밖 NaN)
- Algorithm Summary:
    s가 홀수면 화소 중심을 가운데 둔 s × s 블록의 단순 평균입니다. s가 짝수면 중심 기준 ±s/2 표본(경계 공유) (s + 1) × (s + 1) 블록에 사다리꼴 가중(끝 ½)을 써서 화소 [−½, ½]p를 대칭으로 덮습니다.
    밝기온도는 UF-07-02입니다(float64로 계산 후 float32 저장).
- Edge Cases:
    - s = 1: 중심 표본 값 그대로
    - 블록이 여유 밖으로 나감: M ≥ 4라 발생하지 않음(방어적 RenderError 없이 assert)
    - 범위 밖 밝기온도: NaN, 개수를 진단값으로
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_radiance_model.py::test_pixel_average_symmetric_even_odd_s
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-07
- Parent IF: IF-07
- Goal: 한 프레임의 복사 계산(온도 조회 → P0/P1 분광 적분 → 화소 평균·밝기온도 → 진실 온도)을 조립한다
- I/O Contract:
    Input:
      - sample, mesh, ground, materials, (P1) thermal·facets, k, sun, solar, atm, grid, detector_kind, mode ∈ {p0, p1}, backend, glass: GlassLayer | None(REQ-029, .behind로 이어진 판 층, REQ-032)
    Output:
      - rad: SampleRadiance, radiance_ap, brightness_temp_k, truth_temperature_k float32 [ny,nx], truth_v_sky float32 [ny,nx] | None
- Algorithm Summary:
    UF-07-03 → mode가 p0이면 UF-07-04, p1이면 UF-07-05 → UF-07-06 순서이고, 진실 온도·V_sky는 중심 표본에서 뽑습니다. mode는 IF-11이 정합니다(thermal 절이 없고 모든 소재가 band_gray·lambert이면 p0).
    판 층이 있으면 층마다 그 1-D 표본에 UF-07-03 → 04/05를 같은 mode로 돌리고, 가장 깊은 층부터 UF-07-08로 합성한 뒤 UF-07-06을 합니다. 판 화소의 온도·V_sky는 첫 판의 값입니다. 합성의 τ는 판 표본의 시선 각도에서의 τ(θ_v)입니다(REQ-034). 불투명 패스는 τ = 0으로 계산하고, 그 안의 투과 텍셀 표본 수를 mapped_glass로 남깁니다.
- Edge Cases:
    - mode = p0인데 비회색 소재: RadiometryError("mode_mismatch")
    - 하위 UF 예외: 전파
    - GPU backend: 분광 적분만 GPU, 결과는 호스트로 복사
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_radiance_model.py::test_compute_radiometry_mode_guard
    Chain Verification:
      - tests/ir/integration/test_atmosphere_radiometry_integration.py::test_isothermal_blackbody_through_chain
      - tests/ir/integration/test_brdf_radiometry_integration.py::test_glint_appears_at_mirror_geometry
      - tests/ir/integration/test_glass_glint_integration.py::test_glass_glints_at_the_mirror_geometry
      - tests/ir/integration/test_thermal_radiometry_integration.py::test_thermal_map_equals_p0_temperature_map
      - tests/ir/integration/test_glass_integration.py::test_run_scenario_sees_through_pane_in_swir
      - tests/ir/integration/test_glass_integration.py::test_hollow_house_seen_through_glass_roof_warns
      - tests/ir/integration/test_glass_integration.py::test_glass_radiometry_cpu_gpu_agree
      - tests/ir/integration/test_glass_layers_integration.py::test_day_two_panes_match_analytic
      - tests/ir/integration/test_glass_layers_integration.py::test_mapped_glass_on_an_opaque_face_is_drawn_opaque
      - tests/ir/integration/test_glass_layers_integration.py::test_angle_dependent_pane_composite_at_night
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-07-08
- Parent IF: IF-07
- Goal: 판 층과 그 뒤 표면의 대역 복사휘도를 판 투과율로 합성한다
- I/O Contract:
    Input:
      - behind: SampleRadiance [Hs,Ws], front: SampleRadiance [n], mask: bool [Hs,Ws](n개 true), tau: float64 [n] ∈ [0, 1], view_zenith_rad: float64 [n], atm: AtmosphereState, grid, detector_kind
    Output:
      - SampleRadiance [Hs,Ws](mask 밖은 behind 그대로, temperature_k는 mask에서 판의 값)
- Algorithm Summary:
    l = l_front + τ·(l_behind − Σ_j L_path,j·c_j)를 l_band(응답 가중)와 l_det(검출기 가중)에 각각 적용합니다.
    두 층이 한 광선 위라 τ_v·L_path가 같고 τ가 대역 안에서 회색이므로, 분광 합성 τ_v·(L_g + τ·L_b) + L_path의 대역 적분과 같습니다.
- Edge Cases:
    - mask 수·tau·front 길이 불일치: RadiometryError("glass_shape_mismatch")
    - τ ∉ [0, 1]: RadiometryError("bad_transmittance")
    - τ = 0: 판 자신의 복사휘도만(불투명 판과 같음)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_glass_transmission.py::test_composite_equals_spectral_formula
      - tests/ir/unit/test_glass_transmission.py::test_composite_rejects_bad_inputs
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

---

## IF-08 — 센서 (광학 → 검출기)

- UF-ID: UF-08-01
- Parent IF: IF-08
- Goal: 표본별 검출기 가중 복사량을 카메라 방정식으로 초점면 조도로 바꾸고 광학 자체 방출을 더한다
- I/O Contract:
    Input:
      - l_det: float64 [Hs,Ws], offaxis_cos: float64 [Hs,Ws], F: float, tau_o ∈ [0.05, 1], cos4: bool, optics_emission: bool, t_optics_k: float, grid: SpectralGrid, detector_kind
    Output:
      - e_fp: float64 [Hs,Ws](photon: photons/(s·m²), bolometer: W/m²)
- Algorithm Summary:
    e_fp = π·τ_o·l_det/(1 + 4F²)·(cos⁴φ 또는 1)입니다. optics_emission이면 π·(1 − τ_o)·Σ w R D B(λ, T_optics)/(1 + 4F²)를 더합니다(cos⁴ 없음, l_det·UF-08-07과 같은 R·D 가중).
- Edge Cases:
    - 비유한 l_det: SensorError("non_finite_irradiance")
    - τ_o = 1: 방출 항 0
    - offaxis_cos ≤ 0(정의상 불가): SensorError("bad_offaxis")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_camera_equation.py::test_uniform_scene_camera_equation
      - tests/ir/unit/test_camera_equation.py::test_cos4_corner_ratio_and_optics_emission
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-02
- Parent IF: IF-08
- Goal: 광학·검출기 매개변수로 시스템 광학 전달 함수(OTF)와 MTF 평가 함수를 만든다
- I/O Contract:
    Input:
      - F, focal_m, aberration_sigma_m ≥ 0, jitter_rad ≥ 0, pitch_m, fill_factor, grid: SpectralGrid, weight: float64 [L](A8 가중 스펙트럼 B × R × D)
    Output:
      - mtf: SystemMtf(otf(nu_x, nu_y cyc/m) → float64(부호 있음), eval(nu) → |OTF|, params dict)
- Algorithm Summary:
    OTF = MTF_diff,poly(ν) × exp(−2π²σ_ab²ν²) × exp(−2π²(f·σ_j)²ν²) × sinc(a·ν_x)·sinc(a·ν_y)이고, a = √FF·p, sinc(x) = sin(πx)/(πx)입니다.
    MTF_diff,poly = Σ_j W_j·MTF_circ(ν λ_j F)/Σ W_j, MTF_circ(x) = (2/π)(acos x − x√(1 − x²))(x ≤ 1, 그 밖 0)입니다.
    가중 W는 SW 대역이면 B(λ, 5772 K)·R·D, MW·LW면 B(λ, T_ref)·R·D입니다(T_ref = optics.weight_t_ref_k, A8).
- Edge Cases:
    - 가중 합 0: SensorError("zero_weight_spectrum")
    - σ_ab = σ_j = 0: 해당 인자 1
    - ν = 0: OTF = 1(정확히)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_optics_mtf.py::test_mtf_components_and_dc_gain
      - tests/ir/unit/test_optics_mtf.py::test_polychromatic_diffraction_weighting
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-03
- Parent IF: IF-08
- Goal: 초표본 초점면 조도에 OTF를 FFT로 적용하고 여유를 잘라 화소 중심에서 표본화한다
- I/O Contract:
    Input:
      - e_fp: float64 [Hs,Ws], mtf: SystemMtf, s, M, pitch_m, (ny, nx), xp
    Output:
      - irr_px: float64 [ny,nx](능동 면적 평균 조도, e_fp 단위)
- Algorithm Summary:
    표본 간격 Δ = p/s의 rfft2 주파수 격자에서 OTF를 곱하고 irfft2합니다. 그다음 중심 표본 [(r + M)s + ⌊s/2⌋, (c + M)s + ⌊s/2⌋]를 고릅니다.
    p/s > λ_min·F/2이면 경고 SUPERSAMPLING_LOW를 실행당 1회 남깁니다.
- Edge Cases:
    - 음수 결과(링잉, 1e-12 상대 이하): 0으로 자르고 개수 진단 기록, 그 이상은 SensorError("negative_irradiance")
    - Hs·Ws가 FFT에 비효율적인 크기: scipy.fft.next_fast_len으로 0이 아닌 가장자리 복제 패딩 뒤 잘라냄
    - s = 1: 주파수 격자가 화소 나이퀴스트까지라 앨리어싱 그대로(경고 SUPERSAMPLING_LOW)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_optics_mtf.py::test_uniform_field_preserved
      - tests/ir/unit/test_optics_mtf.py::test_point_source_psf_matches_inverse_otf
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-04
- Parent IF: IF-08
- Goal: 실행당 한 번 FPN 이득·오프셋 지도와 불량 화소 지도를 만든다
- I/O Contract:
    Input:
      - detector: {fpn_gain_pct ≥ 0, fpn_offset (e⁻ 또는 DN) ≥ 0, dead_fraction ∈ [0, 0.1]}, (ny, nx), rng_fpn: Generator
    Output:
      - fpn: FpnMaps(gain float64 [ny,nx] ~ N(1, σ_g), offset float64 [ny,nx] ~ N(0, σ_o)), dead: uint8 [ny,nx]
- Algorithm Summary:
    rng에서 gain → offset → dead 순서로 뽑습니다(순서 고정). dead는 ⌊dead_fraction·ny·nx⌋개 화소를 비복원 추출합니다. gain은 [0, 2]로 자릅니다.
- Edge Cases:
    - σ 또는 비율이 0인 항목: 그 항목은 난수를 뽑지 않고 gain = 1, offset = 0, dead 없음(결정적)
    - dead_fraction > 0.1: ConfigError("out_of_range")
    - (ny, nx) 바뀜: 다른 지도(같은 seed라도)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_detector_photon.py::test_fpn_maps_statistics_and_determinism
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-05
- Parent IF: IF-08
- Goal: 광자 검출기 모델로 화소 조도에서 전자 수·잡음·FPN·포화·양자화를 거쳐 DN을 만든다
- I/O Contract:
    Input:
      - irr_px: float64 [ny,nx] photons/(s·m²), detector{t_int_s, well_e, read_noise_e, dark_current_eps, adc_bits}, pitch_m, fill_factor, fpn: FpnMaps, dead: uint8, rng_noise: Generator
    Output:
      - out: DetectorOutput(dn uint16, signal_ideal float64 = N_sig e⁻, saturated uint8)
- Algorithm Summary:
    N_sig = irr·FF·p²·t_int, μ = gain·N_sig + I_dark·t_int입니다. N = Poisson(μ) + N(0, σ_read) + offset이고, 뽑는 순서는 poisson → normal로 고정합니다.
    saturated = N > well이고, N을 [0, well]로 자른 뒤 DN = round(N·(2^b − 1)/well)입니다. dead 화소는 0입니다.
- Edge Cases:
    - μ > 1e12(포아송 한계): μ로 정규 근사 N(μ, μ), 진단 기록
    - 포화 화소 > 0: 경고 PIXELS_SATURATED(비율)
    - irr 음수: SensorError("negative_irradiance")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_detector_photon.py::test_photon_mean_variance_and_quantization
      - tests/ir/unit/test_detector_photon.py::test_saturation_and_dead_pixels
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-06
- Parent IF: IF-08
- Goal: 볼로미터 모델로 화소 흡수 전력에서 NETD·감도 매개화 DN을 만든다
- I/O Contract:
    Input:
      - irr_px: float64 [ny,nx] W/m²(흡수율 가중), pitch_m, fill_factor, ref: BolometerRef(P_ref W, R DN/W), detector{netd_mk, dn_per_k, adc_bits}, fpn, dead, rng_noise
    Output:
      - out: DetectorOutput(dn uint16, signal_ideal float64 = 2^(b−1) + R(P − P_ref) 연속 DN, saturated uint8)
- Algorithm Summary:
    P = irr·FF·p²입니다. DN_f = 2^(b−1) + gain·R·(P − P_ref) + offset + N(0, NETD·dn_per_k)이고, [0, 2^b − 1]로 자른 뒤 반올림합니다.
    saturated는 자르기가 일어난 화소이고, dead는 0입니다.
- Edge Cases:
    - 포화(하한·상한 모두): 경고 PIXELS_SATURATED
    - NETD = 0: 시간 잡음 없음(시험용)
    - irr 비유한: SensorError("non_finite_irradiance")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_detector_bolometer.py::test_bolometer_response_and_noise_sigma
      - tests/ir/unit/test_detector_bolometer.py::test_bolometer_clipping
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-07
- Parent IF: IF-08
- Goal: 볼로미터 기준 전력 P_ref와 온도 감도 dP/dT를 해석 계산해 응답 계수 R을 정한다
- I/O Contract:
    Input:
      - optics{F, tau_o, optics_emission, t_optics_k}, pitch_m, fill_factor, grid: SpectralGrid(absorptance), detector{netd_ref_k, dn_per_k}
    Output:
      - ref: BolometerRef(P_ref W, dPdT W/K, R = dn_per_k/dPdT DN/W)
- Algorithm Summary:
    T_ref(= detector.netd_ref_k) 흑체가 시야를 채우고 대기가 없을 때의 P(T) = FF·p²·π/(1 + 4F²)·[τ_o·Σ w R α B(λ, T) + (1 − τ_o)·Σ w R α B(λ, T_optics)·[optics_emission]]입니다(l_det와 같은 R·α 가중).
    dP/dT는 ∂B/∂T = B·x·eˣ/((eˣ − 1)·T), x = c₂/(λT)로 해석 계산합니다(광축 위, cos⁴ = 1).
- Edge Cases:
    - dPdT ≤ 0(흡수율 0): SensorError("zero_responsivity")
    - netd_ref_k 범위 밖(150–400 K): ConfigError("out_of_range")
    - τ_o = 1: 광학 방출 항 0
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_detector_bolometer.py::test_reference_power_and_derivative_vs_finite_difference
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-08-08
- Parent IF: IF-08
- Goal: 한 프레임의 센서 처리(초점면 조도 → MTF·표본화 → 검출기)를 조립한다
- I/O Contract:
    Input:
      - rad: SampleRadiance, sample.offaxis_cos, sensor 절, grid, s, M, mtf: SystemMtf(실행당 1회), fpn·dead(실행당 1회), ref: BolometerRef | None, rng_noise[k], backend
    Output:
      - focal: FocalPlaneImage, det: DetectorOutput
- Algorithm Summary:
    UF-08-01 → UF-08-03 → detector.kind가 photon이면 UF-08-05, bolometer면 UF-08-06입니다. FFT만 backend를 따르고 난수는 호스트에서 뽑습니다.
- Edge Cases:
    - kind와 ref 불일치(bolometer인데 ref 없음): SensorError("missing_reference")
    - 하위 UF 예외: 전파
    - 경고는 하위 UF가 남긴 것을 그대로 유지
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_camera_equation.py::test_run_sensor_guards
    Chain Verification:
      - tests/ir/integration/test_optics_detector_integration.py::test_slanted_edge_mtf_within_0p02
      - tests/ir/integration/test_optics_detector_integration.py::test_netd_photon_and_bolometer_within_5pct
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

---
## IF-09 — 산출물과 메타데이터 기록

- UF-ID: UF-09-01
- Parent IF: IF-09
- Goal: 출력 디렉터리를 검사하고 .partial 안에 프레임 축 배열 저장소를 할당한다
- I/O Contract:
    Input:
      - output_dir: pathlib.Path, specs: list[(name: str, shape: (K, ny, nx) 또는 (ny, nx), dtype ∈ {uint16, uint8, int16, float32})]
    Output:
      - partial: PartialOutput(dir_partial: Path, store: radarsim ArrayStore)
- Algorithm Summary:
    output_dir가 있고 비어 있지 않으면 거부합니다. `<output_dir>.partial`을 만들고 `radarsim.runner.array_store.allocate_array_store`로 메모리 사상 배열을 할당합니다.
- Edge Cases:
    - output_dir 비어 있지 않음: ProductError("output_exists", path)
    - .partial 남아 있음(이전 실패): 지우고 새로 만듦
    - 디스크 공간 부족: ProductError("disk_full", path)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_products.py::test_init_partial_output_rules
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-09-02
- Parent IF: IF-09
- Goal: 한 프레임의 결과를 저장소의 k번째 행에 기록한다
- I/O Contract:
    Input:
      - partial: PartialOutput, k: int ∈ [0, K), frame: FrameProducts(dn, signal_ideal, saturated, radiance_ap, brightness_temp_k, truth), truth_select: set[str]
    Output:
      - None(저장소 갱신)
- Algorithm Summary:
    배열 이름별로 dtype을 확인한 뒤(float64 → float32 변환은 여기서만) store[name][k] = 값을 씁니다. 진실 레이어는 선택된 것만 씁니다.
- Edge Cases:
    - 형상 불일치: ProductError("shape_mismatch", name)
    - 같은 k 두 번: ProductError("frame_rewritten")
    - k 범위 밖: ProductError("bad_frame_index")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_products.py::test_write_frame_rows_and_guards
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-09-03
- Parent IF: IF-09
- Goal: 실행 정보·프레임·센서 유효값·출처·추적·경고로 metadata dict를 만든다
- I/O Contract:
    Input:
      - run_info{config_hash, input_hash, code_version, backend_used, timing}, frames: FrameSet, sensor_effective dict, materials(쓰인 것), atmosphere_source, solar_source, thermal_report | None, trace: ExecutionTrace, log: IrRunLog, files: list[FileEntry]
    Output:
      - metadata: dict(schema_version "1.0", 위 항목, model_assumptions [{module, assumptions, equation}], material_sources {id: {source, status}}, warnings [{code, detail}], arrays [{name, shape, dtype, unit, sha256}])
- Algorithm Summary:
    trace.module_ids 중 `irsim.` 접두사만 골라 모듈별 선언 가정·식 ID를 적습니다. 쓰인 소재 중 unvalidated가 있으면 log.warn(UNVALIDATED_MATERIAL, id 목록)을 먼저 남깁니다.
    프레임마다 t_utc·pos_m·R_cam2enu·태양(zenith, azimuth, below_horizon)을 기록하고, 투영 재현값(aim_point_m, focal_m, pitch_m, nx, ny)과 solar_enabled를 적습니다. 값은 JSON 직렬화 가능 형태(유한 float, 목록)로 바꿉니다.
- Edge Cases:
    - 비유한 숫자(NaN 등): 진단 배열 외 metadata에 들어가면 ProductError("non_finite_metadata")
    - trace 비어 있음(라이브러리 호출): model_assumptions = []
    - 소재 0개(빈 장면 + 배경만): 배경 소재 1개 기록
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_traceability.py::test_model_assumptions_match_called_modules
      - tests/ir/unit/test_ir_traceability.py::test_unvalidated_material_warning
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-09-04
- Parent IF: IF-09
- Goal: metadata를 irsim 스키마로 검증한다
- I/O Contract:
    Input:
      - metadata: dict, schema_path: pathlib.Path(`src/irsim/schemas/metadata.schema.json`)
    Output:
      - ok: bool = True(실패는 예외)
- Algorithm Summary:
    `radarsim.products.metadata.validate_metadata(metadata, schema_path)`를 호출합니다. radarsim ProductError는 irsim ProductError("metadata_schema")로 옮깁니다.
- Edge Cases:
    - 필수 키 누락·형식 불일치: ProductError("metadata_schema", 위반 경로)
    - 스키마 파일 없음: ProductError("schema_missing")
    - 추가 키: 스키마가 additionalProperties = false인 절에서는 거부
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_products.py::test_metadata_schema_accept_and_reject
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-09-05
- Parent IF: IF-09
- Goal: 저장소 배열을 최종 형식으로 쓰고 해시를 붙인 metadata.json을 기록해 산출물을 확정한다
- I/O Contract:
    Input:
      - partial: PartialOutput, metadata_base: dict, format ∈ {npy, hdf5}, output_dir: Path
    Output:
      - bundle: IrProductBundle(output_dir, files, metadata_path)
- Algorithm Summary:
    irsim `write_ir_arrays(arrays, format, array_store)`로 배열을 쓰고 `radarsim.products.metadata.sha256_file`(npy) 또는 데이터 바이트 SHA-256(hdf5)을 받습니다. radarsim write_arrays는 ARRAY_NAMES 밖 이름을 거부해 쓰지 않습니다. metadata에 arrays 항목을 넣고 UF-09-04로 검증한 뒤 metadata.json을 씁니다.
    .partial → output_dir로 이름을 바꿉니다. 어느 단계든 실패하면 .partial을 지우고 예외를 다시 던집니다.
- Edge Cases:
    - 쓰기 실패(디스크·권한): ProductError(path), 완성 metadata.json 없음
    - 이름 바꾸기 실패(대상 생김): ProductError("output_exists")
    - hdf5인데 h5py 없음: ProductError("hdf5_unavailable")
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_ir_products.py::test_finalize_cleans_partial_on_failure
    Chain Verification:
      - tests/ir/integration/test_ir_products_integration.py::test_npy_hdf5_bitwise_and_hashes
      - tests/ir/e2e/test_ir_run_scenario_e2e.py::test_three_frame_run_products
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

---

## IF-10 — 평가와 독립 기준모델

> 격리 규칙: `src/irsim/evaluation/`는 irsim.scene·geometry·render·thermal·atmosphere·radiometry·sensor를 import하지 않습니다(`tests/ir/unit/test_ir_metrics.py::test_evaluation_import_isolation`). 아래 기준 함수는 사슬 UF와 같은 물리식을 다른 코드로 구현합니다.

- UF-ID: UF-10-01
- Parent IF: IF-10
- Goal: scipy 구적법으로 대역 플랑크 적분 기준값과 그 역산 기준 밝기온도를 계산한다
- I/O Contract:
    Input:
      - lam_lo_m, lam_hi_m: float, response: Callable[[float], float] | None(없으면 1), T_k: float ∈ [100, 3000]
    Output:
      - l_ref: float W/(m²·sr), T_inv: float K(brentq, 허용 1e-9 K)
- Algorithm Summary:
    scipy.integrate.quad(epsabs 0, epsrel 1e-12, limit 200)로 ∫R·B dλ를 구합니다. 역산은 [100, 3000] K에서 brentq입니다.
- Edge Cases:
    - quad 수렴 경고: EvaluationError("planck_reference", "quad_not_converged")
    - 역산 대상이 구간 밖: EvaluationError("planck_reference", "out_of_range")
    - λ_lo ≥ λ_hi: EvaluationError("bad_request")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_metrics.py::test_planck_reference_stefan_boltzmann
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-02
- Parent IF: IF-10
- Goal: 두 온도의 균일 장면 영상열에서 시간 NETD를 측정한다
- I/O Contract:
    Input:
      - dn_hot, dn_cold: uint16 [K ≥ 16, ny, nx], roi: (r0, r1, c0, c1), delta_t_k: float > 0, to_signal: Callable(DN → 전자 또는 DN), predicted_k: float
    Output:
      - result: {netd_k, predicted_k, rel_err, n_pixels}
- Algorithm Summary:
    화소별 시간 표준편차(ddof = 1)의 RMS를 σ로 둡니다(cold 실행). 평균 신호 차를 ΔT로 나눈 값이 감도이고, NETD = σ/감도입니다.
- Edge Cases:
    - K < 16: EvaluationError("netd", "too_few_frames") 대신 skipped(사유)
    - ROI 안 포화·불량 화소: 제외하고 개수 기록, 남은 화소 < 100이면 skipped
    - 감도 ≤ 0: EvaluationError("netd", "non_positive_responsivity")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_metrics.py::test_netd_on_synthetic_gaussian_frames
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-03
- Parent IF: IF-10
- Goal: 기울어진 가장자리 ROI에서 MTF 곡선을 측정한다
- I/O Contract:
    Input:
      - image: float64 [h, w](연속 신호 권장), angle_hint_deg: float ∈ [2, 15]
    Output:
      - nu: float64 [n] cyc/px ∈ [0, 1], mtf: float64 [n] ∈ [0, 1.2]
- Algorithm Summary:
    행별 LSF 무게중심을 직선 맞춤해 가장자리 각을 얻고, 화소를 가장자리 수직 거리로 사영해 1/4 화소 bin ESF를 만듭니다.
    중앙 차분 미분 → Hann 창 → FFT 크기 → DC 정규화를 하고, bin 평균과 중앙 차분의 전달 함수 sinc(ν·Δ)·sinc(2ν·Δ)(Δ = 1/4 화소, ν cyc/px, sinc(x) = sin(πx)/(πx))로 나눕니다.
- Edge Cases:
    - 가장자리 검출 실패(대비 < 10 σ): skipped(사유)
    - 빈 bin: 이웃 선형 보간, 빈 bin 비율 > 5 %면 skipped
    - 각도 맞춤이 힌트와 3° 넘게 다름: skipped(사유)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_metrics.py::test_edge_mtf_on_analytic_gaussian_edge
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-04
- Parent IF: IF-10
- Goal: 광학·검출기 매개변수로 해석 시스템 MTF 기준값을 독립 계산한다
- I/O Contract:
    Input:
      - params: {F, focal_m, aberration_sigma_m, jitter_rad, pitch_m, fill_factor, lam_m [L], weight [L]}, nu_cyc_per_px: float64 [n], 방향 각 θ(가장자리 수직 방향)
    Output:
      - mtf_ref: float64 [n]
- Algorithm Summary:
    UF-08-02와 같은 식을 독립 코드로 평가합니다. 방향 θ의 ν_x = ν cos θ, ν_y = ν sin θ로 sinc 곱을 계산하고 |OTF|를 냅니다.
- Edge Cases:
    - weight 합 0: EvaluationError("mtf_reference", "zero_weight")
    - ν = 0: 1
    - 음의 매개변수: EvaluationError("bad_request")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_metrics.py::test_mtf_reference_limits
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-05
- Parent IF: IF-10
- Goal: 기준 ENU 점의 독립 투영 위치와 영상 응답 질량 중심의 차를 측정한다
- I/O Contract:
    Input:
      - image: float64 [ny, nx], points_enu: float64 [N,3], pose 기록값(metadata frames[k]: pos_m, R_cam2enu와 투영 재현값 focal_m, pitch_m, nx, ny; UF-09-03이 기록), roi_half_px: int ≥ 3, background: float
    Output:
      - err_px: float64 [N], max_err_px: float
- Algorithm Summary:
    metadata 자세로 독립 핀홀 투영을 합니다. 투영점 주변 ROI에서 배경을 뺀 양수 응답의 질량 중심을 구해 차를 잽니다.
- Edge Cases:
    - 투영점이 영상 밖: 해당 점 skipped
    - ROI 응답 합 ≤ 0: skipped
    - 이웃 표적과 ROI 겹침: skipped(사유)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_metrics.py::test_centroid_on_synthetic_gaussian_spots
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-06
- Parent IF: IF-10
- Goal: 태양 위치 기준 예제와 독립 적위 근사식으로 태양 위치 계산을 판정한다
- I/O Contract:
    Input:
      - sun_fn: Callable(t_utc, lat, lon, h, p, T) → (zenith_deg, azimuth_deg), cases: list[{t_utc, lat, lon, h, p, T, zenith_ref, azimuth_ref, source}]
    Output:
      - results: list[{case, dz_deg, daz_deg, pass}]
- Algorithm Summary:
    기준 예제(NREL SPA 보고서 예제, 보고서 표 A5.1 원문과 대조)와 비교합니다. 하지·동지 사례는 sun_fn으로 그날 천정각 최솟값을 1분 간격 탐색해 구하고(굴절 끔), 독립 적위 근사(Spencer 1971 급수, 재수록본과 대조, d = 0은 1월 1일 0시)로 만든 |φ − δ|와 ≤ 0.1°로 비교합니다.
- Edge Cases:
    - 기준값 출처가 Unvalidated: 결과에 status = unvalidated 표시(판정은 함)
    - 천정각 ≥ 80° 사례: 허용치 밖으로 기록만(판정 제외)
    - sun_fn 예외: EvaluationError("solar", detail)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_metrics.py::test_solar_reference_cases_structure
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-07
- Parent IF: IF-10
- Goal: BRDF 함수의 방향-반구 반사율을 독립 2D 구적법으로 계산한다
- I/O Contract:
    Input:
      - brdf: Callable(wi [N,3], wr [N,3], n [N,3]) → [N, L], theta_i: float rad, n_theta: int(기본 512), n_phi: int(기본 1024)
    Output:
      - dhr: float64 [L]
- Algorithm Summary:
    θ_r ∈ [0, π/2] Gauss–Legendre n_theta점 × φ_r 균등 n_phi점으로 ∫ f_r cos θ_r sin θ_r dθ dφ를 계산합니다. 거울 방향 주변 3σ 영역은 격자를 4배로 세분해 다시 적분하고 둘의 차를 오차 추정으로 냅니다.
- Edge Cases:
    - 오차 추정 > 1e-5: n을 두 배로 한 번 더, 그래도 크면 EvaluationError("dhr", "not_converged")
    - θ_i ≥ 89.9°: EvaluationError("bad_request")
    - brdf가 음수 반환: EvaluationError("dhr", "negative_brdf")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_metrics.py::test_dhr_quadrature_on_lambert_and_known_lobe
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-08
- Parent IF: IF-10
- Goal: 단순 기하의 하늘 조망 계수 해석값을 낸다
- I/O Contract:
    Input:
      - case ∈ {open_horizontal, vertical_wall, canyon_floor_center}, dims{H_m, W_m}(canyon만)
    Output:
      - v_ref: float ∈ [0, 1]
- Algorithm Summary:
    open = 1, wall = 0.5, canyon = 1/√(1 + (2H/W)²)입니다(무한 길이 협곡 바닥 중앙 미소 띠의 2D 조망 계수).
- Edge Cases:
    - H 또는 W ≤ 0: EvaluationError("bad_request")
    - 알 수 없는 case: EvaluationError("bad_request")
    - W ≫ H: 1에 수렴(수치 확인)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_metrics.py::test_svf_analytic_values
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-09
- Parent IF: IF-10
- Goal: 열전도 해석해 세 가지(정상 판, 반무한 주기 강제, 얇은 판 복사 평형)를 계산한다
- I/O Contract:
    Input:
      - case ∈ {slab_steady, periodic_semi_infinite, radiative_equilibrium}, params dict(사례별 물성·경계·강제)
    Output:
      - ref: dict(slab_steady: T(z) 함수, periodic: 진폭·지연 함수 (z) → (A, lag_s), radiative: T_eq K)
- Algorithm Summary:
    정상 판은 선형 보간입니다. 반무한 주기 강제는 A(z) = A₀e^{−z/d}, 지연 = z/(dω), d = √(2κ/ω)입니다. 복사 평형은 ε σ T⁴ = α E + ε L↓를 brentq로 풉니다.
- Edge Cases:
    - κ ≤ 0, 주기 ≤ 0: EvaluationError("bad_request")
    - 복사 평형 해 없음(우변 ≤ 0): EvaluationError("heat_reference", "no_solution")
    - z < 0: EvaluationError("bad_request")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_metrics.py::test_heat_conduction_reference_cases
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-10-10
- Parent IF: IF-10
- Goal: 산출물 무결성을 확인하고 요청 항목을 측정·예측·판정해 metrics.json을 쓴다
- I/O Contract:
    Input:
      - bundles: list[Path], request: dict(netd, mtf_edge, brightness, geometry, solar 중 일부), out_path: Path
    Output:
      - metrics: dict(항목별 {predicted, measured, tolerance, pass} | {skipped: reason}), metrics.json 파일
- Algorithm Summary:
    각 산출물의 sha256을 metadata와 대조합니다. 요청 항목마다 해당 측정 UF와 기준 UF를 불러 허용치(assumptions A16)로 판정하고, 조건 미달 항목은 skipped로 둡니다.
- Edge Cases:
    - 해시 불일치·파일 누락: EvaluationError(metric = 항목, "product_integrity")
    - 알 수 없는 요청 키: EvaluationError("bad_request")
    - 모든 항목 skipped: metrics.json 정상 기록(판정 없음 표시)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_ir_metrics.py::test_evaluate_rejects_tampered_products
      - tests/ir/unit/test_ir_metrics.py::test_evaluation_import_isolation
    Chain Verification:
      - tests/ir/integration/test_ir_evaluation_integration.py::test_metrics_json_from_real_run
      - tests/ir/e2e/test_chain_radiometric_accuracy_e2e.py::test_blackbody_brightness_within_10mK
      - tests/ir/e2e/test_chain_radiometric_accuracy_e2e.py::test_point_targets_centroid_within_0p1px
      - tests/ir/e2e/test_netd_measurement_e2e.py::test_temporal_netd_mw0_lw0_within_5pct
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

---

## IF-11 — 실행 조정 (공개 API)

- UF-ID: UF-11-01
- Parent IF: IF-11
- Goal: seed에서 프레임별 잡음·FPN·열 면 표본점 난수 생성기를 만든다
- I/O Contract:
    Input:
      - seed: int ≥ 0(run.seed), n_frames: int ≥ 1, sample_seed: int ≥ 0(thermal.sample_seed, 기본 0)
    Output:
      - streams: (noise: tuple[Generator] 길이 K, fpn: Generator, facet: Generator), 모두 PCG64
- Algorithm Summary:
    ss = SeedSequence(seed)이고, (noise_root, fpn_ss) = ss.spawn(2), noise = [Generator(PCG64(c)) for c in noise_root.spawn(K)]입니다. facet = Generator(PCG64(SeedSequence(sample_seed, spawn_key = (7,))))이고 run.seed와 독립입니다(seed만 다른 실행의 signal_ideal이 같음).
    spawn 자식 i는 K와 무관하게 같아, 프레임 k의 잡음이 프레임 수에 의존하지 않습니다.
- Edge Cases:
    - seed 음수·비정수·bool: ConfigError(key="run.seed", violated_rule="type_mismatch" / "out_of_range")
    - K = 1: 길이 1 튜플
    - seed > 2⁶⁴: 그대로 SeedSequence에 전달(허용)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_rng_streams.py::test_frame_stream_independent_of_frame_count
      - tests/ir/unit/test_ir_rng_streams.py::test_streams_distinct_and_seed_errors
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-02
- Parent IF: IF-11
- Goal: 요청 백엔드와 fallback 정책으로 실행 백엔드를 고른다
- I/O Contract:
    Input:
      - requested ∈ {auto, cpu, gpu}, gpu_fallback ∈ {allow, forbid}, device_probe: Callable[[], bool]
    Output:
      - (handle: BackendHandle, backend_used ∈ {cpu, gpu}, reason: str | None)
- Algorithm Summary:
    `radarsim.runner.core.select_backend`를 호출하고 radarsim ConfigError·BackendError를 irsim 오류로 옮깁니다. reason이 있으면 경고 GPU_FALLBACK을 남깁니다.
- Edge Cases:
    - gpu 요청, 장치 없음, forbid: BackendError("gpu")
    - gpu 요청, 장치 없음, allow: cpu + GPU_FALLBACK
    - 알 수 없는 값: ConfigError(key="run.backend", violated_rule="invalid_choice")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_rng_streams.py::test_select_backend_policy_with_fake_probe
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-03
- Parent IF: IF-11
- Goal: 입력 해시와 irsim 코드 버전 문자열을 계산한다
- I/O Contract:
    Input:
      - config_hash: str, state_vectors: StateVectors | None
    Output:
      - input_hash: str 64 hex, code_version: str("irsim <버전>+g<sha>" 또는 "irsim <버전>")
- Algorithm Summary:
    외부 궤적이 없으면 input_hash = config_hash이고, 있으면 SHA-256(config_hash ‖ StateVectors.to_bytes())입니다. 버전은 irsim.__version__에 git 짧은 sha(실패 시 생략)를 붙입니다.
- Edge Cases:
    - git 없음·저장소 밖: sha 생략
    - state_vectors 배열이 C 연속이 아님: to_bytes가 연속 복사(radarsim 구현)
    - config_hash 형식 오류: IrSimError("bad_hash")
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_ir_rng_streams.py::test_input_hash_and_version
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-04
- Parent IF: IF-11
- Goal: 한 프레임을 렌더링 → 복사 → 센서 순서로 처리해 FrameProducts를 만든다
- I/O Contract:
    Input:
      - k: int, ctx: RunContext(mesh, ground, materials, frames, solar, atm_model, thermal·facets | None, grid, mode, sensor 상수(mtf, fpn, dead, ref)), backend, rng_noise[k]
    Output:
      - frame: FrameProducts(dn, signal_ideal, saturated, radiance_ap, brightness_temp_k, truth)
- Algorithm Summary:
    UF-04-12(pose_k, sun_k) → atm_model.frame_state(sun_k, h_k) → UF-07-07 → UF-08-08을 차례로 부르고, 진실 레이어(기하 + 온도 + V_sky)를 합칩니다.
- Edge Cases:
    - 하위 예외: 그대로 전파
    - 야간 프레임: 정상 처리(sunlit 0, 태양 항 0)
    - 프레임 사이 상태 공유 금지: 입력 ctx를 바꾸지 않음(시험으로 확인)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_ir_rng_streams.py::test_run_frame_does_not_mutate_context
    Chain Verification:
      - tests/ir/e2e/test_ir_run_scenario_e2e.py::test_three_frame_run_products
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-05
- Parent IF: IF-11
- Goal: 공개 API run_ir_scenario로 검증부터 기록까지 전체 실행을 조정한다
- I/O Contract:
    Input:
      - config: dict | Path, output_dir: Path | str, state_vectors: StateVectors | None, backend: str | None, benchmark: bool
    Output:
      - result: IrRunResult(bundle, config_hash, input_hash, backend_used, warnings, benchmark_path)
- Algorithm Summary:
    trace_context 안에서 IF-01 → IF-02·IF-03 → 복사 mode 결정 → IF-06 → (IF-05) → 센서 상수(MTF, FPN, 볼로미터 기준) → UF-09-01 → 프레임마다 UF-11-04·UF-09-02 → UF-09-03 ~ 05 순서로 실행합니다.
    GPU 단계 예외면 gpu_fallback = allow일 때 .partial을 지우고 전체를 CPU로 다시 실행하며 GPU_FALLBACK을 남깁니다. 그 밖의 예외는 .partial 정리 후 전파합니다.
- Edge Cases:
    - 출력 디렉터리 존재: ProductError("output_exists"), 아무것도 쓰지 않음
    - GPU 실패 + forbid: 예외 전파, .partial 없음
    - 빈 장면: 경고 EMPTY_SCENE과 함께 정상 산출
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/ir/e2e/test_ir_run_scenario_e2e.py::test_three_frame_run_products
      - tests/ir/e2e/test_ir_reproducibility_e2e.py::test_cpu_runs_bitwise_identical
      - tests/ir/integration/test_ir_gpu_equivalence_integration.py::test_gpu_cpu_equivalence_tolerances
      - tests/ir/e2e/test_diurnal_sequence_e2e.py::test_noon_midnight_truth_and_brightness
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-11-06
- Parent IF: IF-11
- Goal: 기준 장면으로 단계별 시간·피크 메모리를 재고 benchmark.json을 쓴다
- I/O Contract:
    Input:
      - config: dict | Path, output_dir: Path, n_warmup: int ≥ 0(기본 1), n_repeat: int ≥ 1(기본 5), limits: dict | None(단계 이름 → s, peak_rss_bytes → 바이트; REQ-019 값은 Q-06)
    Output:
      - benchmark.json: {stages: {이름: 중앙값 s}, total_s, peak_rss_bytes, gpu_pool_bytes | null, hardware: {cpu, logical_cpus, ram_bytes, gpu, gpu_name, gpu_memory_bytes}, limits, pass | null, n_warmup, n_repeat, backend_used}
- Algorithm Summary:
    워밍업 뒤 반복 실행하며 단계별 벽시계 시간(time.perf_counter)과 피크 RSS(radarsim runner의 측정 함수 재사용), GPU면 CuPy 기본 풀의 최대 바이트를 기록합니다. 하드웨어는 실행 전에 한 번 읽습니다.
    judge_benchmark: limits의 단계마다 중앙값 ≤ 상한, peak_rss_bytes ≤ 상한이면 pass = true(잰 값이 없으면 false), limits가 없으면 null입니다.
- Edge Cases:
    - limits 없음: pass = null, 판정 안 함
    - limits에 있는데 재지 못한 값(단계 없음, RSS null): 그 항목 불합격
    - 반복 중 실패: 예외 전파, 부분 benchmark.json 없음
    - 피크 RSS 측정 불가 OS: null 기록
    - GPU 없음 또는 CPU 백엔드: gpu_pool_bytes = null, hardware.gpu = false(이름·메모리 생략). CPU 이름·RAM을 못 읽으면 그 필드만 null
- Verification Plan:
    Ownership: IF-acceptance
    Unit Verification:
      - N/A — ownership: IF-acceptance
    Chain Verification:
      - tests/ir/e2e/test_ir_benchmark_e2e.py::test_benchmark_json_fields_and_null_verdict
      - tests/ir/unit/test_benchmark_scene.py::test_benchmark_hardware_record_names_cpu_cores_ram_and_gpu (하드웨어 기록 가드)
      - tests/ir/unit/test_benchmark_scene.py::test_benchmark_verdict_checks_each_limited_stage_and_peak_memory (판정 가드)
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

---
## IF-12 — 3D 모델 교환 (2026-12-14 추가)

- UF-ID: UF-12-01
- Parent IF: IF-12
- Goal: USD stage에서 메시를 읽어 m·z-up 삼각형과 부품 키·태그를 얻는다
- I/O Contract:
    Input:
      - mesh_path: Path(.usd/.usda/.usdc)
    Output:
      - ImportedMesh(raw: RawMesh — vertices float64 [V,3] m z-up 오른손, faces int32 [F,3], src_poly int32 [F], usemtl = part_key tuple[str] 길이 F; node_path tuple[str] 길이 F; tags dict[str, dict](part_key 또는 node_path → 부품 조건); aliases dict[str, (base, coating)]; double_sided dict[str, bool])
- Algorithm Summary:
    Usd.Stage.Open → UsdGeom.GetStageMetersPerUnit·GetStageUpAxis. 활성·보이는 UsdGeom.Mesh마다 ComputeLocalToWorldTransform(기본 시각)으로 점을 옮기고 m 배율, Y-up이면 (x, y, z) → (x, −z, y).
    faceVertexCounts·Indices를 부채꼴 삼각분할(orientation = leftHanded면 꼭짓점 순서를 뒤집음). 결합 소재는 UsdShade.MaterialBindingAPI.ComputeBoundMaterial(면 GeomSubset 포함)이고 그 경로가 part_key. irsim:* 와 omni:simready:nonvisual:* 속성을 Material·Mesh prim에서 읽음.
- Edge Cases:
    - usd-core 없음: ConfigError(key=mesh_path, unsupported_format, "usd-core not installed")
    - 열기 실패: SceneError(mesh_unreadable)
    - Mesh 0개 또는 면 0개: SceneError(mesh_empty)
    - faceVertexCounts < 3 또는 색인 범위 밖: SceneError(mesh_bad_face / mesh_index_out_of_range)
    - 비유한 점: SceneError(mesh_non_finite)
    - 태그 값 형식 오류: ConfigError(key=<prim 경로>.irsim:…, type_mismatch)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_usd_loader.py::test_units_axes_and_transforms
      - tests/ir/unit/test_usd_loader.py::test_bindings_subsets_and_tags
      - tests/ir/unit/test_usd_loader.py::test_usd_errors
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-02
- Parent IF: IF-12
- Goal: glTF·GLB 파일에서 메시를 읽어 m·z-up 삼각형과 부품 키·태그를 얻는다
- I/O Contract:
    Input:
      - mesh_path: Path(.gltf/.glb)
    Output:
      - ImportedMesh(raw: RawMesh — vertices float64 [V,3] m z-up 오른손, faces int32 [F,3], src_poly int32 [F], usemtl = part_key tuple[str] 길이 F; node_path tuple[str] 길이 F; tags dict[str, dict](part_key 또는 node_path → 부품 조건); aliases dict[str, (base, coating)]; double_sided dict[str, bool])
- Algorithm Summary:
    GLB면 12바이트 머리글과 JSON·BIN 청크를 나누고, .gltf면 JSON과 상대 경로 버퍼·base64 data URI를 읽음. accessor(componentType·type·byteStride·normalized)를 NumPy로 풂.
    장면(scene 또는 0번)의 노드를 따라 matrix 또는 T·R(쿼터니언)·S를 누적하고, 행렬식 < 0이면 꼭짓점 순서를 뒤집음. Y-up → Z-up, 소재 이름이 part_key, materials[].extras·nodes[].extras의 irsim(객체 또는 JSON 문자열)과 평면 키 irsim_*가 태그(collect_tag_props).
- Edge Cases:
    - mode ≠ 4: SceneError(unsupported_primitive)
    - 외부 URI(http, 상위 폴더) 또는 Draco 등 필수 확장: SceneError(mesh_unreadable)
    - indices 없음: 연속 정점 3개씩
    - accessor 범위 밖: SceneError(mesh_index_out_of_range)
    - GLB 매직·버전 불일치: SceneError(mesh_unreadable)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_gltf_loader.py::test_glb_and_gltf_same_mesh
      - tests/ir/unit/test_gltf_loader.py::test_node_transforms_and_winding
      - tests/ir/unit/test_gltf_loader.py::test_gltf_errors
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-03
- Parent IF: IF-12
- Goal: 매핑 파일을 읽어 부품 규칙 목록과 미매핑 정책을 만든다
- I/O Contract:
    Input:
      - mapping_path: Path(.yaml), model_sha256: str
    Output:
      - irmap: IrMap(rules: tuple[(kind ∈ {node, material}, pattern str, exact bool, 부품 조건 dict)], unmapped ∈ {error, warn_default}, default_material: str | None)
- Algorithm Summary:
    YAML 읽기(중복 키 거부), irmap_version = 1 검사, 규칙마다 match 키 하나와 material 필수. model.sha256이 있고 다르면 경고 MAPPING_MODEL_CHANGED.
- Edge Cases:
    - 알 수 없는 키: ConfigError(unknown_key)
    - match 키 0개 또는 2개: ConfigError(shape_mismatch)
    - warn_default인데 default_material 없음: ConfigError(missing_required)
    - 파일 없음: ConfigError(source_unreadable)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_part_mapping.py::test_load_mapping_file
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-04
- Parent IF: IF-12
- Goal: 면마다 부품 조건을 출처 우선순위대로 정하고 해석 보고를 만든다
- I/O Contract:
    Input:
      - imported: ImportedMesh, irmap: IrMap | None, config_parts: dict | None, aliases: list[{simready_base, simready_coating?, material}], area_m2: float64 [F]
    Output:
      - parts: dict[part_key, 부품 조건 + origin], face_part: str[F](부품 키, node 태그면 node_path), report: list[{part, origin, material, area_m2}]
- Algorithm Summary:
    (node_path, part_key) 쌍마다 node 태그 → material 태그 → 매핑 node 규칙 → 매핑 material 규칙(정확 > 패턴) → config parts[part_key] → 별칭 → default 순으로 첫 결과를 씀. 같은 단계에서 둘 이상 맞으면 모호.
    node 태그로 정한 면은 node_path를 부품 키로 써서 같은 소재 다른 조건을 구분.
- Edge Cases:
    - 정해지지 않음 + unmapped = error: ConfigError(unmapped_part)
    - 같은 순위 둘: ConfigError(ambiguous_mapping)
    - 별칭으로 정함: 경고 MATERIAL_FROM_ALIAS
    - default로 정함: 경고 UNMAPPED_PARTS_DEFAULTED(면적 비율)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_part_mapping.py::test_precedence_and_origin
      - tests/ir/unit/test_part_mapping.py::test_ambiguous_and_unmapped
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-05
- Parent IF: IF-12
- Goal: 부품 조건이 소재 열 값을 바꾸면 파생 소재 레코드를 만든다
- I/O Contract:
    Input:
      - parts: dict(UF-12-04), records: dict[id, raw record](UF-02-04)
    Output:
      - records: 원본 + 파생 `<소재>@<부품>`, part_material: dict[part_key, 소재 이름]
- Algorithm Summary:
    thickness_m는 thermal.layers[0].thickness_m, back은 thermal.back을 바꾼 깊은 복사본. 원본 id·바꾼 값을 source에 덧붙임. 조건이 같은 부품은 같은 파생 소재를 씀.
- Edge Cases:
    - thermal 절 없는 소재에 thickness_m·back: ConfigError(key=…parts.<p>, missing_required)
    - thickness_m < 1e-4 m: ConfigError(out_of_range)
    - 파생 id가 DB id와 겹침: ConfigError(duplicate_material)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_part_mapping.py::test_derived_materials
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-06
- Parent IF: IF-12
- Goal: 열 면 온도를 원본 모델의 면 단위로 모은다
- I/O Contract:
    Input:
      - t_frames_k: float32 [K, N_f], mesh: SceneMesh(src_face int32 [F] = 로더 면 색인, object_idx), n_src: list[int](객체별 로더 면 수), area_m2
    Output:
      - face_t: float32 [K, Σ n_src], 퇴화로 뺀 면은 NaN
- Algorithm Summary:
    (객체, src_face)마다 세분 면 온도의 면적 가중 평균(np.add.at). 객체 순서대로 잇습니다. 열 면 0 ~ n_object − 1이 SceneMesh 면과 1:1(D-IR6).
- Edge Cases:
    - P0 실행: 호출하지 않음(output.face_temperature는 P1만, 아니면 ConfigError(conflicting_fields))
    - 면 0개 객체: 길이 0 구간
    - 퇴화로 빠져 열 면이 없는 원본 면: NaN
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_face_temperature.py::test_area_weighted_mean_of_subfacets
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-07
- Parent IF: IF-12
- Goal: 실행 결과의 면 온도를 원본 USD에 시간 표본으로 덧입힌 층을 쓴다
- I/O Contract:
    Input:
      - run_dir: Path, out_path: Path(.usda/.usdc)
    Output:
      - USD 층: 원본 stage를 sublayer로 두고 Mesh마다 primvar irsim:temperatureK(float[], uniform)·displayColor(color3f[], uniform)를 timeCode 0 … K−1에 기록, customLayerData에 프레임 UTC·색 눈금
- Algorithm Summary:
    metadata에서 모델 경로·sha256·객체별 면 위치를 읽고 원본을 UF-12-01과 같은 순서로 다시 읽어 삼각형 → 다각형(src_poly) 평균으로 되돌림.
- Edge Cases:
    - 모델 sha256 불일치: ProductError(model_changed)
    - face_temperature_k 없음: ProductError(missing_product)
    - usd-core 없음: ConfigError(unsupported_format)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_face_temperature.py::test_export_guards
    Chain Verification:
      - tests/ir/integration/test_model_export_integration.py::test_usd_round_trip
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-08
- Parent IF: IF-12
- Goal: 실행 결과의 한 프레임 면 온도를 색으로 칠한 glTF를 쓴다
- I/O Contract:
    Input:
      - run_dir: Path, frame: int, out_path: Path(.glb)
    Output:
      - .glb: 부품 키마다 원시 하나(월드 좌표, +Y up), 면별 정점 분리 + COLOR_0(float32 RGB) + _TEMPERATURE_K(float32 면 온도, 값 없음 0 K — glTF 접근자는 NaN 불가), 소재 이름 = 부품 키, asset.extras.irsim에 프레임 UTC·색 눈금. 원본 노드 구조는 유지하지 않음
- Algorithm Summary:
    원본을 UF-12-02와 같은 순서로 읽고 면 값을 색 눈금(전 프레임 최소·최대, 검정 → 흰색)으로 바꿈.
- Edge Cases:
    - 모델 sha256 불일치: ProductError(model_changed)
    - frame 범위 밖: ConfigError(out_of_range)
    - 값 없는 면(NaN): 색 자홍(0.5, 0, 0.5), _TEMPERATURE_K 0
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_face_temperature.py::test_export_guards
    Chain Verification:
      - tests/ir/integration/test_model_export_integration.py::test_gltf_round_trip
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha
- UF-ID: UF-12-09
- Parent IF: IF-12
- Goal: 모델 파일과 그 파일이 끌어오는 파일들의 내용을 하나의 해시로 만든다
- I/O Contract:
    Input:
      - mesh_path: Path(.obj/.glb/.gltf/.usd/.usda/.usdc)
    Output:
      - digest: str(sha256 hex 64자)
- Algorithm Summary:
    .obj·.glb는 파일 자체의 sha256. .gltf는 JSON과 상대 경로 buffers·images 파일들의 (이름, sha256) 목록의 sha256. USD는 UsdUtils.ComputeAllDependencies의 층·자산 파일(경로를 모델 폴더 기준 상대로 바꿔 정렬)의 (이름, sha256)과 해결 안 된 경로 이름의 sha256.
    config 해시(UF-01-06)의 mesh_path, metadata scene_models.sha256, 내보내기의 모델 변경 검사가 이 값을 씀.
- Edge Cases:
    - 파일 없음: ConfigError(source_unreadable)
    - usd-core 없음: 루트 파일 sha256만(의존 파일은 반영 안 됨)
    - 의존 파일 없음: 이름만 넣고 계속(로더가 따로 오류를 냄)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_model_digest.py::test_digest_follows_dependencies
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-10
- Parent IF: IF-12
- Goal: 모델에서 매핑 파일 초안을 만들고, 매핑 결과를 계산 없이 점검한다
- I/O Contract:
    Input:
      - init: mesh_path, out_path(선택), materials_db
      - check: mesh_path, mapping_path(선택), materials_db
    Output:
      - init: *.irmap.yaml(부품마다 규칙 하나, 태그·별칭이 있으면 그 소재, 없으면 UNMAPPED, 주석에 면 수·면적)
      - check: 표(부품, 출처, 소재, 면적 %, 상태 ∈ {ok, unknown_material, unmapped, ambiguous, no_thermal}), 종료 코드 0(문제 없음)·1(문제 있음)
- Algorithm Summary:
    UF-02-01 로더 → UF-12-03·04로 해석(예외는 잡아 상태로 바꿈) → 소재 DB에서 각 소재 존재·thermal 절 여부를 확인. 면적은 모델 단위 그대로(OBJ는 m로 봄).
    명령줄: python -m irsim.interop.cli {init, check, preview} …
- Edge Cases:
    - init 출력 파일이 이미 있음: --force 없으면 ConfigError(output_exists)
    - 부품 0개 모델: 로더의 SceneError(mesh_empty)
    - check에서 매핑 파일 형식 오류: 상태 표 대신 오류 메시지와 종료 코드 1
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_mapping_cli.py::test_init_writes_a_loadable_draft
      - tests/ir/unit/test_mapping_cli.py::test_check_reports_status_and_exit_code
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-11
- Parent IF: IF-12
- Goal: 매핑된 소재의 대역 방사율이나 태양 흡수율로 모델을 칠한 미리보기 glb를 쓴다
- I/O Contract:
    Input:
      - mesh_path, mapping_path(선택), quantity ∈ {sw, mw, lw, alpha}, out_path(.glb), materials_db
    Output:
      - .glb(부품별 원시, 면 색 = 값 0 → 검정, 1 → 흰색, 값 없음 = 자홍), asset.extras.irsim {quantity, 부품별 소재·값}
- Algorithm Summary:
    UF-12-04로 부품 소재를 정함. sw·mw·lw는 SENSSET 프리셋 대역 격자에서 UF-02-05 방사율의 수직 입사 대역 평균, alpha는 thermal.solar_absorptivity. 쓰기는 UF-12-08의 glb 기록기.
- Edge Cases:
    - 매핑 실패: check와 같은 ConfigError를 그대로 냄
    - thermal 절 없는 소재의 alpha: 값 없음(자홍)
    - quantity 범위 밖: ConfigError(invalid_choice)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_mapping_cli.py::test_preview_colours_match_material_values
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha
- UF-ID: UF-12-12
- Parent IF: IF-12
- Goal: 소재 맵 그림과 값→소재 표를 텍셀별 소재 색인 배열로 만든다
- I/O Contract:
    Input:
      - spec: {image: Path, lut: {int | '#rrggbb': 소재 id}}, fallback: 소재 id(부품 material), material_index: dict[id → 색인]
    Output:
      - mmap: MaterialMap(texel_material int16 [H, W], image sha256, 사용 소재 id 목록)
- Algorithm Summary:
    Pillow로 그림을 읽음. 모드 L·P·I는 값 = 번호, RGB·RGBA는 값 = '#rrggbb'. 표에 없는 값은 fallback 소재. lookup(uv [N, 2])은 ix = ⌊u·W⌋ mod W, iy = ⌊(1 − v)·H⌋ mod H의 최근접 텍셀.
- Edge Cases:
    - 그림 없음·읽기 실패: ConfigError(source_unreadable)
    - 표 키 형식 오류(음수, '#'이 아닌 문자열): ConfigError(type_mismatch)
    - 표의 소재가 DB에 없음: ConfigError(unknown_material)
    - Pillow 없음: ConfigError(unsupported_format)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_material_map.py::test_load_map_index_and_rgb
      - tests/ir/unit/test_material_map.py::test_lookup_orientation_and_wrap
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-13
- Parent IF: IF-12
- Goal: 세분된 면마다 꼭짓점 UV를 다시 구하고 면 중심 텍셀로 면 소재를 정한다
- I/O Contract:
    Input:
      - mesh: SceneMesh(src_face, object_idx, part_idx), 객체별 원본 삼각형 ENU [F_src, 3, 3]·UV [F_src, 3, 2], 부품 → 맵 번호, maps
    Output:
      - mesh': SceneMesh(material_idx 갱신, texture = TextureMaps(face_map int16 [F], corner_uv float64 [F, 3, 2], maps))
- Algorithm Summary:
    각 면의 꼭짓점을 원본 삼각형의 무게중심 좌표로 나타내 UV를 보간(세분은 평면 안이라 정확). 면 중심 UV의 텍셀 소재를 material_idx에 넣음. 표본 소재는 TextureMaps.sample_material(face, point, vertices, faces)이 같은 보간으로 구함.
- Edge Cases:
    - 맵 부품의 면에 UV 없음(NaN): ConfigError(missing_uv)
    - 맵 없는 장면: 입력 그대로(texture = None)
    - 퇴화에 가까운 삼각형: 무게중심 좌표 분모 0이면 첫 꼭짓점 UV
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_material_map.py::test_subdivided_faces_keep_uv
      - Coverage target: >= 90%
    Chain Verification:
      - tests/ir/integration/test_material_map_integration.py::test_half_and_half_plate
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-14
- Parent IF: IF-12
- Goal: 게임 엔진 원본 자산을 Blender로 irsim GLB로 바꾼다
- I/O Contract:
    Input:
      - src: Path(.fbx/.glb/.gltf/.usd*/.obj/.blend), out: Path(.glb, 기본 <src 이름>.irsim.glb), keep_lods: bool, keep_collision: bool, scale: float > 0, obj_up: 'Y'|'Z', blender: Path | None
    Output:
      - .glb(m, +Y up, 소재마다 원시, extras.irsim 태그), report dict {output, dropped [{object, reason}], materials, double_sided (양면으로 쓴 소재), tags, triangles, extent_m [3], bbox_min/max_m_zup, warnings} — <out>.bridge.json에도 씀
- Algorithm Summary:
    blender -b --factory-startup로 blender/irsim_bridge.py to-gltf 실행: 빈 장면에 가져오기 → 이름 규칙으로 UCX_·UBX_·USP_·UCP_와 _LOD1+ 메시 삭제 → scale 적용 → 평면 속성 irsim_*·JSON 속성 irsim을 irsim 묶음 속성으로 → FBX·OBJ(면 방향 정보 없음)는 back = exposed 소재만 양면, 나머지는 한 면(엔진 기본, glTF doubleSided false) → glTF 내보내기(extras, 수정자 적용, 그림 없음). 보고를 읽어 크기 경고를 붙임.
- Edge Cases:
    - 지원하지 않는 확장자, 출력이 .glb 아님: ConfigError(unsupported_format)
    - 원본 없음: SceneError(mesh_unreadable); scale ≤ 0·NaN: ConfigError(out_of_range); obj_up 잘못: ConfigError(invalid_choice); 출력 = 원본: ConfigError(conflicting_fields)
    - Blender 없음: SceneError(tool_missing); 가져오기 실패·메시 없음·보고 없이 종료·시간 초과: SceneError(tool_failed)
    - 크기 0.05 m 미만·2 km 초과: 경고(단위 확인)
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_engine_bridge.py::test_import_guards
      - tests/ir/unit/test_engine_bridge.py::test_find_blender_order
      - tests/ir/unit/test_engine_bridge.py::test_run_bridge_without_report
    Chain Verification:
      - tests/ir/integration/test_engine_bridge_integration.py::test_engine_fbx_becomes_irsim_glb
      - tests/ir/integration/test_engine_bridge_integration.py::test_engine_fbx_parts_are_one_sided
      - tests/ir/integration/test_engine_bridge_integration.py::test_blend_tags_and_options
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-15
- Parent IF: IF-12
- Goal: 실행의 한 프레임 면 온도를 Unity·Unreal용 FBX 또는 GLB와 곁 JSON으로 쓴다
- I/O Contract:
    Input:
      - run_dir: Path, out: Path(.fbx|.glb), engine: 'unity'|'unreal', frame: int, object_id: str | None, blender: Path | None
    Output:
      - out: 정점 색(선형 회색, 자홍 = 값 없음)과 UV 맵 irsim_T(U = T [K], V = 1|0), <out 이름>.irsim.json {engine, frame_utc, encoding{scale_k}, part_mean_temperature_k, config_hash}; report dict
- Algorithm Summary:
    UF-12-08로 임시 결과 GLB(_TEMPERATURE_K 포함)를 쓰고 Blender irsim_bridge.py to-engine으로 가져와 모서리마다 UV irsim_T를 만든 뒤 엔진 설정으로 FBX(unity: -Z 앞, Y 위, 변환 굽기 / unreal: -Y 앞, Z 위) 또는 GLB로 씀. 임시 파일은 지움. 확인용 inspect_engine_file이 같은 스크립트의 inspect로 면 꼭짓점과 UV를 돌려줌.
- Edge Cases:
    - engine 범위 밖: ConfigError(invalid_choice); 출력 확장자: ConfigError(unsupported_format)
    - glTF 객체 아님·frame 범위 밖·모델 바뀜: UF-12-08과 같은 오류
    - 값 없는 면(퇴화): V = 0, U = 0
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/unit/test_engine_bridge.py::test_export_guards
      - tests/ir/unit/test_engine_bridge.py::test_part_means
    Chain Verification:
      - tests/ir/integration/test_engine_bridge_integration.py::test_results_go_back_to_the_engine
      - tests/ir/integration/test_engine_bridge_integration.py::test_export_refuses_a_changed_model
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-16
- Parent IF: IF-12
- Goal: 소재 DB를 태그 도구가 읽는 소재 목록 JSON으로 쓴다
- I/O Contract:
    Input:
      - out_path: Path(.json), materials_db: 경로 목록
    Output:
      - JSON {irsim_catalog: 1, materials_db, db_sha256 {파일: sha256}, back_types, flat_keys, materials: [{id, status, model, source, epsilon {sw, mw, lw}(소수 4자리), alpha | null, thermal: bool}]}(id 순)
- Algorithm Summary:
    load_material_records로 읽고, 대역 ε는 UF-12-11과 같은 SENSSET 프리셋 대역 격자의 수직 입사 대역 평균, α는 thermal.solar_absorptivity.
- Edge Cases:
    - DB 경로 없음·읽기 실패: UF-02-04의 ConfigError 그대로(명령줄 종료 코드 1)
    - thermal 절 없는 소재: alpha null, thermal false
    - 출력 폴더 없음: 만듦
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_tag_props.py::test_material_catalog
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-17
- Parent IF: IF-12
- Goal: Blender 안에서 객체·소재에 irsim 태그를 붙이고 미리 보기·점검·내보내기를 한다
- I/O Contract:
    Input:
      - 소재 목록 JSON(UF-12-16), Blender 장면(메시 객체, 소재 칸), 사용자 선택(소재 id, 값, back 유형·매개변수, 대역)
    Output:
      - 사용자 속성 irsim_material·irsim_temperature_k·irsim_thickness_m·irsim_back, 뷰포트 색(미리 보기), 점검 행 [{object, material, id, origin, status ok|untagged|unknown|double_sided}], GLB(extras 포함, m, +Y up)
- Algorithm Summary:
    Blender 확장(src/irsim/interop/blender/irsim_tags). 연산자가 평면 속성을 쓰고, 미리 보기는 소재의 diffuse_color를 목록 값으로 바꾸며 원래 색을 속성에 보관했다가 되돌림. 점검은 객체 태그 > 소재 태그 순으로 id를 정해 사이드바에 나열함. Backface Culling이 꺼졌고(glTF doubleSided) back = exposed도 고정 온도도 없는 부품은 double_sided로 표시함. Tag from names는 태그 없는 소재에 목록의 이름 힌트(UF-12-18)를 씀. 내보내기는 glTF(export_extras) 호출.
- Edge Cases:
    - 목록 없음·형식 다름: 상태 줄에 오류, 미리 보기 거부
    - 목록에 없는 id 선택: Blender 열거형이 거부. 손으로 넣은 id: 점검 unknown, 미리 보기 자홍
    - 범위 밖 온도·두께: 연산자 오류(속성 안 바뀜)
    - 활성 객체·소재 없음: 연산자 취소
- Verification Plan:
    Ownership: guard-rail+chain
    Unit Verification:
      - tests/ir/integration/test_tags_addon_integration.py::test_extension_package
    Chain Verification:
      - tests/ir/integration/test_tags_addon_integration.py::test_operators_write_tags_and_guard_input
      - tests/ir/integration/test_tags_addon_integration.py::test_preview_and_check
      - tests/ir/integration/test_tags_addon_integration.py::test_tags_reach_irsim
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-18
- Parent IF: IF-12
- Goal: 소재·부품 이름에서 소재 DB의 이름 힌트로 후보 소재를 고른다
- I/O Contract:
    Input:
      - name: str(소재 이름 또는 부품 키), hints: [{pattern: str(소문자 fnmatch), material: str}](load_name_hints, DB 파일 순서)
    Output:
      - material id: str | None(처음 맞는 힌트)
- Algorithm Summary:
    load_name_hints가 DB YAML의 최상위 name_hints를 파일 순서로 모음. hint_for는 이름을 소문자로 바꿔 fnmatchcase로 차례로 맞춤. init_mapping은 태그·별칭 다음으로 힌트를 쓰고 "# name hint: check"를 붙임. 목록(UF-12-16)과 Blender 확장(UF-12-17)이 같은 표를 씀.
- Edge Cases:
    - pattern·material 빠짐: ConfigError(missing_required)
    - 맞는 힌트 없음: None(초안은 UNMAPPED)
    - 너무 넓은 패턴(예: iron이 environment와 맞음): 표에서 좁힘, 시험 이름 목록으로 확인
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_name_hints.py::test_db_hints_suggest_engine_names
      - tests/ir/unit/test_name_hints.py::test_init_uses_hints_and_marks_them
      - tests/ir/unit/test_name_hints.py::test_bad_hint_and_catalog
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha

- UF-ID: UF-12-19
- Parent IF: IF-12
- Goal: 배치 파일대로 인계 자산을 놓고 겹침을 검사해 실행 config를 만든다
- I/O Contract:
    Input:
      - layout: dict | Path(YAML·JSON) {assets_root: str, place: [{asset, id?, at_m: [x, y] m, yaw_deg? °} | {asset, id?, scatter: {polygon_m: [[x, y]] ≥ 3, count ≥ 1, seed ≥ 0, min_gap_m ≥ 0 (기본 0), yaw_deg: float | "random"}}, 둘 다 선택 enclosure: {air_changes_per_hour (필수), h_inside_wm2k?, parts?}(REQ-037)]}
      - base: dict | Path | None(기본 config), fit_ground: bool
    Output:
      - (config dict: scene.objects += [{id, mesh_path 절대 경로 str, position_m [x, y, 0.0], yaw_deg}], thermal.enclosures += [{object: id, …enclosure}](REQ-037), report {placed: [{id, asset, at_m, yaw_deg, footprint_m [4, 2]}], scatter_tries {id: n}, warnings [code: detail]})
- Algorithm Summary:
    자산마다 assets_root/assets/<id>/asset.json의 dimensions_m x·y로 발자국 직사각형(원점 = 바닥 가운데)을 yaw만큼 돌림. 고정 배치를 먼저 놓고, 흩뿌리기는 default_rng(seed)로 다각형 경계 상자 안 균등 위치·yaw를 뽑아 네 꼭짓점이 다각형 안이고 다각형 변과 만나지 않으며 놓인 모든 발자국과 겹치지 않으면 받음(count × 200번까지).
    겹침은 두 직사각형을 각각 min_gap_m/2만큼 넓혀 분리축 검사(SAT)로 판정(모서리 근처는 최대 √2배까지 보수적). 고정 배치끼리는 넓히지 않음.
    기본 config의 thermal.ground_extent_m [x0, x1, y0, y1] 밖으로 나간 발자국은 경고 LAYOUT_OUTSIDE_GROUND, fit_ground면 모든 발자국 + 5 m를 덮도록 넓힘. enclosure가 있으면 놓인 물체(흩뿌리기는 사본마다)의 thermal.enclosures 항목을 덧붙이고(parts가 없으면 asset.json의 enclosure_parts), 기본 config에 thermal 절이 없으면 경고 LAYOUT_ENCLOSURE_WITHOUT_THERMAL로 뺌.
- Edge Cases:
    - 자산 GLB·asset.json 없음: ConfigError(source_unreadable); dimensions_m 없음·0 이하: ConfigError(missing_required / out_of_range)
    - 고정 배치 겹침, id가 기본 config·배치에서 겹침: ConfigError(conflicting_fields, 두 id)
    - 흩뿌리기를 다 놓지 못함: ConfigError(out_of_range, 놓은 수 / count); 다각형 꼭짓점 < 3: ConfigError(invalid_polygon)
    - 모르는 키: ConfigError(unknown_key); at_m과 scatter 둘 다 또는 둘 다 없음: ConfigError(conflicting_fields / missing_required)
    - enclosure가 매핑이 아님 / 모르는 키 / air_changes_per_hour 없음: ConfigError(type_mismatch / unknown_key / missing_required)
    - asset.json enclosure_parts가 비었거나 문자열 목록이 아님: ConfigError(type_mismatch)
- Verification Plan:
    Ownership: UF-local
    Unit Verification:
      - tests/ir/unit/test_layout.py::test_fixed_and_scattered_placement_is_deterministic_and_clear
      - tests/ir/unit/test_layout.py::test_layout_errors
      - tests/ir/unit/test_layout.py::test_ground_extent_warning_and_fit
      - tests/ir/unit/test_layout.py::test_layout_enclosures_become_thermal_enclosures
      - tests/ir/unit/test_layout.py::test_asset_enclosure_parts_fill_in_missing_parts
      - Coverage target: >= 90%
    Chain Verification:
      - N/A — ownership: UF-local (P1 실행까지는 tests/ir/integration/test_layout_integration.py::test_layout_config_runs)
- Evidence Pack Fields: scenario_id, run_id, metrics, environment, commit_sha
