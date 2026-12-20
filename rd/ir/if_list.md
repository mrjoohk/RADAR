# Integration Function List — IR 센서 모의기 (irsim) P0·P1

> 입력: `rd/ir/requirements.md`(REQ 20개, Gate G1 PASS — WARN: REQ-019 GATE-BLOCKED Q-06 — 2026-12-18 해소, 미해결 Q-05·Q-07 ~ Q-10은 설계를 막지 않음), `rd/ir/assumptions_and_constraints.md`, `rd/ir/clarification_log.md`
> ID 범위: 이 폴더 전용입니다(RADAR `rd/if_list.md`와 별개).
> 사슬: config 검증 → 장면 구성 ‖ 천문·센서 기하 → (P1) 열 모델 → 프레임마다 [가시성 렌더링 → 대기 → 복사 → 센서(광학·검출기)] → 산출물 기록. 평가(지표·독립 기준모델)는 사슬 밖에서 산출물을 소비합니다.
> REQ-019(성능)의 상한은 Q-06에서 정했습니다(2026-12-18). IF-11은 계측과 판정 계약을 두고, 상한값은 호출자(evidence_pack/ir/performance/benchmark.py)가 넘깁니다.

## 공통 규약 (모든 IF에 적용)

- **단위:**
  - 내부는 SI입니다. 길이 m, 파장 m, 각도 rad, 온도 K, 시간 s(UTC 기준 시각은 `datetime`, tz = UTC)를 씁니다.
  - config는 이름 접미사의 단위(_um, _mm, _deg, _mk, _pct, _per_km 등)로 받고 IF-01이 바꿉니다. 접미사별 변환표의 정본은 uf.md UF-01-02입니다.
  - 분광 복사휘도는 내부에서 W/(m²·sr·m), 분광 조도는 W/(m²·m)이고, 입력 표는 μm 기준(W/(m²·sr·μm), W/(m²·μm))입니다. 변환은 표를 읽는 IF에서만 합니다: IF-02(소재 분광 표의 λ), IF-03(태양 분광 조도 표), IF-06(대기 표). 산출물에는 분광 배열이 없고 대역량(W/(m²·sr))만 기록합니다.
- **좌표계:**
  - 장면 원점 접평면 ENU(x = East, y = North, z = Up), `radarsim.types.EnuFrame`, WGS84를 씁니다. 지면은 z = 0 평면입니다(A1).
  - 카메라 좌표는 (r̂ 오른쪽, d̂ 아래쪽, f̂ 앞쪽)입니다.
  - 영상 좌표는 `assumptions_and_constraints.md` §영상 좌표입니다.
- **수치 정밀도:**
  - 기하·분광 적분·열 계산은 float64입니다.
  - 저장 산출물은 dn uint16, 연속량 float32, ID int16입니다.
- **오류 표현(통일):**
  - 실패는 예외로만 알립니다. 기반형은 `IrSimError(code: str, key: str | None, detail: str)`이고, IF별 하위형은 아래 표와 같습니다.

    | 하위형 | 발생 IF | 추가 필드 |
    |---|---|---|
    | `ConfigError` | IF-01, IF-02(소재·매핑), IF-03(시각·태양 표), IF-04(엔진 이름), IF-05(기상 범위·열 격자·열 메모리), IF-06(표 범위), IF-11(seed) | `violated_rule: str`, `value` |
    | `SceneError` | IF-02 | `object_id: str \| None` |
    | `GeometryError` | IF-01(궤적·응시 사전 검사), IF-03 | `t_s: float \| None` |
    | `RenderError` | IF-04 | — |
    | `ThermalError` | IF-05 | `facet_index: int \| None` |
    | `RadiometryError` | IF-06, IF-07 | — |
    | `SensorError` | IF-08 | — |
    | `ProductError` | IF-09 | `path: str` |
    | `EvaluationError` | IF-10 | `metric: str` |
    | `BackendError` | IF-11 | `requested: str` |

  - `radarsim` 재사용 함수가 낸 `RadarSimError`는 그 함수를 부른 IF가 바로 잡습니다. 같은 key·detail로 위 하위형에 옮기고, 원 예외는 `__cause__`로 둡니다. radarsim ConfigError는 code가 항상 "config_error"이고 규칙이 `violated_rule`에 있으므로 `violated_rule`을 그대로 옮깁니다. 그 밖의 radarsim 오류는 code를 옮깁니다. 대응은 radarsim ConfigError → ConfigError, TrajectoryError → GeometryError, BackendError → BackendError, ProductError → ProductError(path 유지)이고, 그 밖의 RadarSimError(예: trace_context의 "nested_trace")는 IrSimError 기반형(code 유지)입니다(D-IR7).
- **경고(통일):**
  - 진행 가능한 이상은 `IrRunLog.warn(code, detail)`로 기록하고 metadata.json `warnings`에 남깁니다.
  - 코드 집합은 다음과 같습니다. 집합 밖 코드는 IrSimError("unknown_warning_code")입니다.
    - `DEGENERATE_FACES_REMOVED`, `EMPTY_SCENE`
    - `ATMOSPHERE_ALTITUDE_MISMATCH`, `SUPERSAMPLING_LOW`, `PIXELS_SATURATED`, `GPU_FALLBACK`
    - `EMISSIVITY_ANGLE_CLAMPED`(IF-07이 소재 모델의 클램프 개수를 받아 실행당 1회 기록), `SKY_LW_ESTIMATED`, `THERMAL_NOT_CONVERGED`, `THERMAL_DEPTH_SHALLOW`
    - `FACES_SEEN_FROM_BEHIND`(P1, IF-11이 객체마다 실행당 1회 기록. 온도를 푸는 면이 뒤쪽에서 보이면 렌더링은 양면이지만 열 모델은 반시계 쪽만 풀어 그 면의 온도가 반대쪽 값임을 알림. 판 너머로 보인 표본은 세지 않음)
    - `BACK_FACES_THROUGH_GLASS`(P1, REQ-029. 판 너머로 온도를 푸는 면의 안쪽이 보이면 객체마다 실행당 1회. 내부 면이 모델링되지 않아 바깥면 온도가 보임을 알림)
    - `GLASS_LAYERS_TRUNCATED`(REQ-032. 시선 또는 태양 쪽으로 render.max_glass_layers장보다 많은 판이 있는 표본이 있으면 실행당 1회, 두 표본 수)
    - `MAPPED_GLASS_OPAQUE`(REQ-029. 면 소재는 불투명인데 재질 지도의 텍셀 소재가 투과하는 표본이 있으면 실행당 1회. 불투명으로 그림)
    - `ENCLOSURE_OPEN_ABOVE_GROUND`, `ENCLOSURE_NO_SURFACES`(P1, REQ-031. 공간 물체가 바닥 없이 떠 있음 / 공기와 마주한 면이 없음, 공간마다 1회)
    - `UNVALIDATED_MATERIAL`
    - `MATERIAL_FROM_ALIAS`, `MAPPING_MODEL_CHANGED`, `UNMAPPED_PARTS_DEFAULTED`, `DOUBLE_SIDED_SOLVED`(IF-12, REQ-021), `LAYOUT_OUTSIDE_GROUND`, `LAYOUT_ENCLOSURE_WITHOUT_THERMAL`(IF-12, REQ-028·037, 배치 보고의 경고)
- **난수:** 모든 난수는 IF-11이 만듭니다. `SeedSequence(run.seed).spawn(2)` → (noise_root, fpn)입니다. 프레임 k의 잡음 생성기는 `Generator(PCG64(noise_root.spawn(K)[k]))`입니다. 열 면 표본점은 `SeedSequence(thermal.sample_seed, spawn_key=(7,))`에서 뽑습니다(기본 0, run.seed와 독립이라 seed만 다른 실행의 signal_ideal이 같음). 장치 난수는 없습니다(REQ-018).
- **백엔드:**
  - `radarsim.runner.core.select_backend`와 `radarsim.types.BackendHandle(kind, xp)`를 재사용합니다.
  - GPU 경로가 있는 단계는 IF-04 래스터, IF-07 분광 적분, IF-08 FFT입니다. 나머지는 CPU입니다.
  - GPU 실패 시 run.gpu_fallback = allow이면 CPU로 다시 하고 경고 `GPU_FALLBACK`을 남깁니다.
- **추적:** 공개 UF는 `radarsim.trace.traced(module_id, assumptions=(A#…))`로 감쌉니다. IF-11이 `trace_context()`를 열고, IF-09가 기록합니다(REQ-020). module_id 접두사는 `irsim.`입니다.
- **radarsim 불변:** irsim은 radarsim을 import로만 씁니다. radarsim 파일을 바꾸지 않으며, RADAR 시험·회귀 기록에 영향이 없습니다.

## 공유 자료형

| 자료형 | 생산 IF | 필드·불변식 |
|---|---|---|
| `ValidatedIrConfig` | IF-01 | `values: Mapping[str, IrConfigValue(value, unit, defaulted: bool, source: str \| None)]`(irsim 자체 형. radarsim ConfigValue에는 source 필드가 없음; source는 "preset:<이름>" 또는 None); `config_hash: str`(64 hex); `derived: IrDerived`; `phase ∈ {P0, P1}`(thermal 절 유무) |
| `IrDerived` | IF-01 | `ifov_rad: float64`; `gsd_aim_m: (float64, float64)`(응시점 GSD (R·IFOV, R·IFOV/cos θ_v,aim), 첫 프레임 기준); `view_zenith_range_rad: (float64, float64)`; `margin_px: int ≥ 4`; `spectral: SpectralGrid`; `band ∈ {SW, MW, LW}` |
| `SpectralGrid` | IF-01 | `lam_m: float64 [L]`(균등, 응답 대역 [λ_min, λ_max], L 홀수); `w_quad: float64 [L]`(복합 Simpson 가중 Δλ/3·(1, 4, 2, …, 4, 1), Σ = λ_max − λ_min); `resp_rel: float64 [L] ∈ [0, 1]`; `qe: float64 [L] \| None`(photon); `absorptance: float64 [L] \| None`(bolometer) |
| `MaterialRecord` | IF-02 | `id: str`; `index: int16`; `ir: IrMaterialModel`(분광 격자를 생성 때 묶음. `emissivity(cos_theta [N]) → float64 [N, L]`, `brdf_eval(wi [N,3], wr [N,3], n [N,3]) → float64 [N, L]`, `clamp_count(cos_theta [N]) → int`(θ > θ_max 표본 수, 경고용), `kind ∈ {band_gray, spectral, spectral_directional, nk}`, `brdf_kind ∈ {lambert, lobe}`); `thermal: ThermalMaterial \| None`; `source: str \| dict`; `status ∈ {validated, unvalidated}`; `microwave: dict \| None`(보존만) |
| `SceneMesh` | IF-02 | `vertices: float64 [V,3]`; `faces: int32 [F,3]`; `normal: float64 [F,3]`(단위); `area_m2: float64 [F] > 0`; `material_idx`, `object_idx`, `part_idx: int16 [F]`; `fixed_temperature_k: float64 [F]`(NaN = 열 모델로 풂, P0에서는 NaN 없음); `object_ids: tuple[str]`; P1에서는 삼각형 최대 변 ≤ thermal.max_facet_m로 세분된 상태 |
| `GroundModel` | IF-02 | `regions: tuple[(polygon_m float64 [M,2], material_idx, fixed_temperature_k \| NaN)]`; `background: (material_idx, fixed_temperature_k \| NaN)`; 평면 z = 0 |
| `SunState` | IF-03 | `zenith_rad`, `azimuth_rad: float64`; `dir_enu: float64 [3]`(단위); `earth_sun_au: float64`; `below_horizon: bool` |
| `FrameSet` | IF-03 | `t_s: float64 [K]`(scene.time_utc 기준); `t_utc: tuple[datetime]`; `pos_m: float64 [K,3]`; `poses: tuple[CameraPose]`; `suns: tuple[SunState]` |
| `CameraPose` | IF-03 | `origin_m: float64 [3]`; `R_cam2enu: float64 [3,3]`(열 r̂, d̂, f̂; 직교, det = +1); `focal_m`, `pitch_m: float64`; `nx`, `ny: int` |
| `SampleField` | IF-04 | 격자 [Hs, Ws] = [(ny + 2M)s, (nx + 2M)s]. 필드는 `hit_kind: int8 {0 객체, 1 지면 영역, 2 배경 지면}`; `face_idx: int32`(−1 지면); `region_idx: int16`(−1 = 배경 또는 객체); `point_m: float64 [Hs,Ws,3]`; `range_m: float64`; `normal_eff: float64 [Hs,Ws,3]`; `cos_view: float64 ∈ (0, 1]`; `view_zenith_rad: float64`; `sunlit: uint8`; `offaxis_cos: float64`(화소 시선과 광축 사이 cos)입니다. 화소 (r, c)의 중심 표본은 [(r + M)s + ⌊s/2⌋, (c + M)s + ⌊s/2⌋]입니다. 표본 (i, j)의 초점면 좌표는 화소 격자 좌표 ((j − ⌊s/2⌋)/s − M, (i − ⌊s/2⌋)/s − M)에서 정합니다(D-IR1) |
| `TruthLayers` | IF-04(기하), IF-07(온도) | `material_id`, `object_id: int16 [ny,nx]`; `temperature_k`, `range_m`, `view_zenith_deg: float32 [ny,nx]`; `sunlit: uint8 [ny,nx]`; `v_sky: float32 [ny,nx] \| None`(P1) |
| `AtmosphereModel` / `AtmosphereState` | IF-06 | Model: `kind ∈ {none, homogeneous, table}`; `source: dict`; `frame_state(sun: SunState, h_sensor_m, frame = 0) → AtmosphereState`. State: `tau_v(theta_v: float64 [N]) → float64 [N, L]`; `l_path(theta_v) → float64 [N, L]` W/(m²·sr·m); `tau_s: float64 [L]`; `e_sky: float64 [L]` W/(m²·m) |
| `SolarSpectrum` | IF-03 | 분광 격자를 생성 때 묶음. `e_sun(earth_sun_au) → float64 [L]` W/(m²·m), 대기 상단 법선; `source: str` |
| `SampleRadiance` | IF-07 | `l_band: float64 [Hs,Ws]` W/(m²·sr)(응답 가중); `l_det: float64 [Hs,Ws]` — photon이면 photons/(s·m²·sr)(R·η·λ/(hc) 가중), bolometer면 W/(m²·sr)(R·α 가중); `temperature_k: float64 [Hs,Ws]` |
| `FocalPlaneImage` | IF-08 | `irr_px: float64 [ny,nx]`(능동 면적 평균 초점면 조도, l_det 단위 × sr); `mtf: SystemMtf`(`eval(nu_x, nu_y) → float64`, 성분별 파라미터) |
| `DetectorOutput` | IF-08 | `dn: uint16 [ny,nx]`; `signal_ideal: float64 [ny,nx]`; `saturated: uint8 [ny,nx]`; 공유 `dead: uint8 [ny,nx]`, `fpn: FpnMaps(gain, offset: float64 [ny,nx])` |
| `ThermalFacets` | IF-05 | `n_object: int`(= SceneMesh F, 객체 면과 1:1); `ground_grid: (x0, y0, cell_m, nx_c, ny_c)`; `far_ground: region_idx → facet`(지면 영역마다 1개, −1 = 배경 1개); `center_m`, `normal: float64 [N_f,3]`; `area_m2: float64 [N_f]`; `material_idx: int16 [N_f]`; `kind: int8 {0 object, 1 ground_cell, 2 far_ground}`; `fixed_temperature_k: float64 [N_f]`(NaN = 풂); `facet_of(sample: SampleField) → int32 [Hs,Ws]` |
| `ThermalResult` | IF-05 | `t_frames_k: float32 [K, N_f]`; `t_env_k: float64 [K]`; `v_sky: float64 [N_f]`; `report: {converged: bool, init_sensitivity_k, energy_residual_rel, n_steps}`; 미수렴이면 `unconverged: [{group, facets, max_k, spinup_needed_h}]`, `spinup_needed_h`(REQ-038); `mean_resets`(REQ-039); `start_memory_k`(REQ-040) |
| `IrProductBundle` | IF-09 | `output_dir: Path`; `files: list[IrFileEntry(name, path, shape, dtype, unit, sha256)]`(irsim 자체 형. radarsim FileEntry에는 unit이 없음); `metadata_path: Path` |
| `IrRunResult` | IF-11 | `bundle`; `config_hash`; `input_hash: str`(외부 궤적이 있으면 상태벡터 바이트 포함); `backend_used ∈ {cpu, gpu}`; `warnings: list[(code, detail)]`; `benchmark_path: Path \| None` |

---

## IF-01 — 시나리오 config 검증과 파생량 산출
- IF-ID: IF-01
- Title: config 원본을 정규화·검증하고 시야·분광·초표본 파생량을 계산한다
- Producer: 사용자 config(dict·YAML·JSON) → IF-11 공개 API
- Consumer: IF-02 ~ IF-08, IF-09(config_hash), IF-11
- Input Contract:
    config: dict | pathlib.Path(.yaml/.yml/.json, UTF-8), 키 집합은 IrConfigSchema(키별 type·unit·range·default·consumers)
    sensor.preset: str ∈ {SW0, MW0, LW0} | 없음
    state_vectors: StateVectors | None(IF-11 API 인자. 주면 platform 절이 없어야 하고, 시야·궤적 사전 검사에 씀)
- Output Contract:
    validated: ValidatedIrConfig(공유 자료형), derived: IrDerived
    config_hash: SHA-256(정규화본의 키 정렬 JSON 직렬화, float는 repr), 64 hex
- Constraints:
    원본 로드는 `radarsim.config.validate.load_config_source`(중복 키 거부)를 씁니다.
    preset 값은 개별 키가 없을 때만 채우고 defaulted = true, source = "preset:<이름>"으로 표시합니다(IrConfigValue).
    시야 검사(view_above_horizon)는 IF-03의 자세·광선 식을 독립 구현하지 않고 그대로 부릅니다. 수식의 정본은 uf.md UF-03-04(자세)와 UF-03-06(광선)입니다. 검사는 모든 프레임의 플랫폼 위치·자세에서 합니다(UF-03-07로 위치 계산).
    분광 격자 기본 L = 201(홀수)입니다.
    (REQ-032) render.max_glass_layers는 [1, 16]의 정수이고 기본 4입니다.
    (REQ-031) thermal.enclosures는 항목 목록(object 필수, air_changes_per_hour 필수 [0, 100], h_inside_wm2k 기본 2.5 (0, 50], parts 선택 문자열 목록(REQ-037))이고 기본은 빈 목록입니다. thermal.mean_reset은 bool, 기본 true입니다(REQ-039). 물체 이름의 존재는 장면을 읽은 뒤 IF-05가 검사합니다.
    메모리 사전 검사: 초표본 격자 Hs·Ws ≤ 6×10⁷, Hs, Ws ≤ 16384입니다. (P1) 열 상태 메모리는 메시를 읽어야 면 수를 알 수 있어 IF-05가 열 면을 만든 직후 검사합니다.
- Failure Modes:
    - 미등록 키·누락·형식·범위·키 조합 위반 → ConfigError(key, violated_rule)
    - 시야가 수평선 위 → ConfigError(violated_rule="view_above_horizon")
    - 응답이 BANDS 두 범위에 걸침 → ConfigError("band_out_of_range")
    - 초표본 격자 메모리 추정 초과 → ConfigError("sample_grid_too_large")
    - 궤적 범위 밖·상태벡터가 프레임 시각을 덮지 않음·응시 퇴화 → GeometryError(t_s) 또는 ConfigError(radarsim 궤적 검사에서 옮김)
- Linked REQs: REQ-001, REQ-027, REQ-031, REQ-032, REQ-037, REQ-039

---

## IF-02 — 장면 구성 (메시·지면·소재 DB·온도 지정)
- IF-ID: IF-02
- Title: OBJ 메시와 지면 영역을 ENU 장면으로 조립하고, 소재 DB를 읽어 면마다 소재·객체·부품·고정 온도를 붙인다
- Producer: 메시 파일(.obj), 소재 DB(.yaml), temperature_map(.npy), ValidatedIrConfig
- Consumer: IF-04(렌더), IF-05(열 면), IF-07(소재 모델), IF-09(material_sources)
- Input Contract:
    validated.scene.objects[], scene.ground, scene.materials_db: list[Path]
    band: {SW, MW, LW}(IF-01 파생), phase ∈ {P0, P1}, thermal.max_facet_m(P1)
- Output Contract:
    mesh: SceneMesh, ground: GroundModel, materials: tuple[MaterialRecord](index 순)
- Constraints:
    P0에서는 모든 면에 고정 온도가 있어야 합니다(NaN 금지).
    P1에서 고정 온도가 없는 면은 소재의 thermal 절이 필요합니다.
    P1 메시 세분은 최대 변이 max_facet_m 이하가 될 때까지 가장 긴 변의 중점으로 이분합니다. 세분해도 면적 합과 법선은 보존됩니다.
    소재 모델 객체는 순수 함수(상태 없음)이고, CPU/GPU 배열 모두 받습니다(xp 인자).
    (REQ-030) thermal 절은 선택 필드 solar_transmittance(광대역 태양 투과율 τ_s)를 가질 수 있고, ThermalMaterial.tau_s가 됩니다. α_s + τ_s > 1이면 out_of_range입니다. (REQ-035) 선택 필드 refractive_index ∈ (1, 4]가 있고 τ_s > 0이면 ThermalMaterial.n_s가 되어 τ_s가 입사각을 따릅니다.
    (REQ-029) band_gray 소재는 선택 필드 transmittance {sw, mw, lw}를 가질 수 있습니다. MaterialRecord.ir.tau가 이번 대역의 τ(없으면 0)이고, ρ_DHR = 1 − ε − τ입니다. ε + τ > 1이면 out_of_range, band_gray가 아니면 conflicting_fields입니다. (REQ-034) 선택 필드 refractive_index {sw, mw, lw} ∈ (1, 4]가 있고 이번 대역 τ > 0이면 ε·τ가 입사각을 따르고(transmittance(cos θ)), 소재는 회색 등방이 아닙니다(P1 복사).
- Failure Modes:
    - 메시 읽기 실패·색인 범위 밖·빈 메시 → SceneError(mesh_unreadable / mesh_index_out_of_range / mesh_empty)
    - usemtl 매핑 없음, 없는 소재, temperature_map 길이 불일치, P0 고정 온도 누락 → ConfigError(unmapped_part / unknown_material / temperature_map_shape / missing_temperature)
    - 소재 DB의 출처 누락·범위 밖·중복 id·요청 대역 값 없음·분광 표 범위 부족 → ConfigError(missing_source / out_of_range / duplicate_material / missing_band_value / table_coverage)
    - 퇴화 삼각형 → 제거 + 경고 DEGENERATE_FACES_REMOVED, 객체 0개 → 경고 EMPTY_SCENE
- Linked REQs: REQ-002, REQ-003, REQ-013, REQ-027, REQ-029, REQ-030, REQ-034, REQ-035, REQ-036

---

## IF-03 — 천문·센서 기하 (태양 위치, 태양 스펙트럼, 프레임, 카메라 자세)
- IF-ID: IF-03
- Title: 프레임 시각마다 플랫폼 위치·카메라 자세·태양 상태를 계산하고, 태양 분광 조도 모델과 핀홀 투영을 제공한다
- Producer: ValidatedIrConfig, 외부 StateVectors(선택)
- Consumer: IF-04(자세·태양 방향), IF-05(시간 단계별 태양), IF-06(태양 천정각), IF-07(E_sun), IF-09(프레임 기록), IF-01(시야 수식 공유)
- Input Contract:
    scene.time_utc: datetime UTC, scene.origin(lat, lon, h), platform 절 또는 StateVectors(t_s [N], pos_m [N,3], vel_mps [N,3]), sensor.frame{t0_s, frame_rate_hz, n_frames | times_utc, geometry ∈ {track, fixed}}, sensor.aim_point_m [3], solar{spectrum, enabled}
- Output Contract:
    frames: FrameSet, solar: SolarSpectrum
    sun_at(t_utc: datetime) → SunState(IF-05가 시간 단계마다 부름)
    project(pose, P_enu [N,3]) → float64 [N,2](row, col), pixel_ray(pose, rc [N,2]) → float64 [N,3] 단위
- Constraints:
    궤적은 `radarsim.trajectory.straight_line_trajectory`, `check_state_vectors`, `hermite_interpolate`를 재사용합니다(A2).
    times_utc가 주어지면 플랫폼 시각은 첫 times_utc를 기준으로 상대 초입니다. 외부 상태벡터는 모든 프레임 시각을 덮어야 합니다.
    geometry = fixed면 모든 프레임이 첫 프레임의 플랫폼 위치·속도·자세를 쓰고, 태양·대기만 프레임 시각으로 새로 계산합니다(일주기 영상열). track이면 플랫폼이 프레임 시각대로 움직입니다.
    위쪽 기준 벡터는 실행 전체에서 하나로 고정합니다(REQ-005, 후보 ẑ → 비행 수평 방향 → 옆 방향, 정본 UF-03-04).
    solar.enabled = false면 모든 SunState가 below_horizon = true입니다(각도는 기록).
    태양 위치는 Michalsky(1988) + 굴절 보정입니다(A10). 태양 방위는 북 기준 시계방향이고, dir_enu = (sin z·sin az, sin z·cos az, cos z)입니다.
- Failure Modes:
    - 시각 범위 밖(1950–2050) → ConfigError(out_of_range)
    - 궤적 검사 실패·보간 범위 밖 → GeometryError(t_s)
    - 응시점과 플랫폼 위치가 같음(|aim − pos| < 1 m) → GeometryError("degenerate_pointing")
    - 위쪽 기준 후보가 모두 탈락 → GeometryError("no_stable_up_reference"), 후보를 정할 비행 방향 없음 → GeometryError("undefined_roll")
    - 태양 스펙트럼 표가 분광 격자를 덮지 않음 → ConfigError(table_coverage)
- Linked REQs: REQ-004, REQ-005

---

## IF-04 — 가시성 렌더링 엔진 (센서 시점, 그림자, 반구 가림)
- IF-ID: IF-04
- Title: 하나의 깊이 버퍼 래스터 엔진으로 센서 시점 초표본 필드, 태양 그림자 지도, 반구 방향 가림을 계산한다
- Producer: SceneMesh, GroundModel(IF-02), CameraPose·SunState(IF-03)
- Consumer: IF-07(SampleField), IF-05(V_sky, lit_fraction), IF-09(TruthLayers 기하 부분)
- Input Contract:
    mesh, ground, pose, sun, s ∈ [1, 16], margin_px M, shadow_texel_m > 0, backend: BackendHandle
    (P1) facets: ThermalFacets, directions: float64 [D,3](상반구 Fibonacci 격자, 균등 입체각 2π/D; 코사인 가중은 V 합에서 max(0, n̂·ω)로 넣음), 표본점 float64 [N_f, S, 3]
- Output Contract:
    render_view(pose, sun, tau_face?) → (SampleField, TruthGeom: material_id, object_id, range_m, view_zenith_deg, sunlit, GlassLayer | None)
    (REQ-029) tau_face float64 [F](면 소재의 대역 τ)가 있으면 τ > 0인 면(판)은 불투명 패스에서 빠지고, 그 앞에 있는 판이 GlassLayer(mask bool [Hs,Ws], 가려진 표본만의 1-D SampleField)가 됩니다. SampleField.sun_factor float64 [Hs,Ws](판을 지나는 직달 햇빛 비, 판 없으면 None)를 더합니다. 진실 레이어는 첫 면(판)을 적습니다.
    shadow_query(sun, points_m [N,3], normals [N,3]) → uint8 [N] {1 = 일사}
    sky_view_factor(facets, directions) → float64 [N_f] ∈ [0, 1]
    lit_fraction(facets, sun, samples) → float32 [N_f] ∈ [0, 1]
- Constraints:
    엔진 계약은 `RasterEngine.raster(tris float64 [F,3,3](x, y, q), width, height) → (key float32 [H,W](빈 표본 −inf), tri_id int32 [H,W](빈 표본 −1))`입니다. 표본마다 q가 가장 큰 삼각형을 남기고, 같은 키면 작은 tri_id를 남깁니다. q는 원근이면 1/z_cam, 정사영이면 태양(또는 하늘) 방향 좌표이고, 투영 종류는 호출자가 미리 적용합니다. builtin 엔진은 CPU(NumPy, 삼각형 묶음 반복)와 GPU(CuPy RawKernel, (float32 키, tri_id) 64비트 묶음 atomicMax)를 가지며 같은 규칙입니다. 정본은 uf.md UF-04 래스터 공통 규약입니다. 엔진 결과는 결정적이어야 합니다(같은 입력 → 같은 출력).
    근평면은 1 m입니다. 근평면 뒤 삼각형은 버리고, 걸친 삼각형은 잘라 다각형을 삼각분할합니다.
    지면은 해석 평면 교차이고, 객체 깊이와 비교해 가까운 쪽을 고릅니다(D-IR2).
    그림자 지도 범위는 렌더링된 표본 점들의 경계 상자 + 객체 경계 상자입니다. 텍셀 수가 8192²를 넘으면 텍셀을 키우고 실제 값을 metadata에 기록합니다.
    (REQ-030) 열 질의: τ_s > 0 면을 판으로 보는 PaneVisibility가 lit_fraction과 단파 하늘 조망에 쓰입니다. 표본점마다 불투명 면이 앞에 있으면 0, 아니면 앞에 있는 판마다 τ를 곱합니다(REQ-033). 판 소재에 n_s가 있으면 τ는 그 방향의 입사각에서의 τ_s(θ)입니다(REQ-035). 장파 하늘 조망은 모든 면이 가립니다.
    (REQ-029) 판은 그림자 지도에서 빠지고, 서로 다른 τ마다 판만 그린 그림자 지도를 하나씩 더 만들어 그 지도가 가리는 점의 sun_factor에 τ를 곱합니다. 판이 없으면 결과가 이전과 같습니다.
    (REQ-032) 래스터 계약에 선택 인자 below(float32 [H,W])가 있어 q < below인 조각만 남깁니다. 판 층과 τ별 판 그림자 지도는 이것으로 render.max_glass_layers장까지 벗기고, 판 층은 GlassLayer.behind로 이어집니다.
- Failure Modes:
    - 래스터 엔진 실패·메모리 부족 → RenderError(detail), GPU면 IF-11의 fallback 규칙
    - 투영 결과 NaN/Inf → RenderError("non_finite_projection")
    - 엔진 이름이 등록되지 않음 → ConfigError(key="render.engine", violated_rule="unknown_engine")
- Linked REQs: REQ-006, REQ-014, REQ-029, REQ-030, REQ-032, REQ-033, REQ-034, REQ-035

---

## IF-05 — 열 모델 (P1)
- IF-ID: IF-05
- Title: 열 면을 만들고, 기상 입력·일사 비율·하늘 조망 계수로 표면 에너지 수지와 1D 다층 전도를 시간 적분해 프레임 시각의 면 온도를 낸다
- Producer: SceneMesh·GroundModel·MaterialRecord.thermal(IF-02), sun_at(IF-03), IF-04 질의, 기상 CSV
- Consumer: IF-07(면 온도·V_sky·T_env), IF-09(진실 레이어·ThermalReport)
- Input Contract:
    thermal 절(dt_s, spinup_h, mean_reset(REQ-039), ground_cell_m, ground_extent_m, svf_directions, sun_samples_per_facet, convection{a, b}, t_env_mode, weather_path, enclosures[{object, air_changes_per_hour, h_inside_wm2k}]), frames.t_utc [K]
    weather: CSV(time_utc, t_air_k, wind_mps, dni_wm2, dhi_wm2[, dlw_wm2][, q_gkg, p_kpa](REQ-042)[, cloud_pct](REQ-044)), 오름차순, [t_first − spinup, t_last]를 덮음
- Output Contract:
    facets: ThermalFacets, result: ThermalResult
- Constraints:
    phase = P0이면 호출되지 않습니다(D-IR8).
    전도는 Crank–Nicolson(층 내부 균등 격자, 층마다 절점 ≥ 3)입니다. 표면은 T⁴를 선형화하고 Newton 1회를 더 합니다. 면 사이 계산은 벡터화(삼중대각 일괄 풀이)합니다.
    T_env(scene_mean)는 직전 단계의 객체·지면 셀 면적 가중 평균입니다.
    기상은 시간 선형 보간이고 외삽하지 않습니다.
    lit_fraction은 시간 단계마다 IF-04에 질의합니다. 태양 방향 변화가 0.25° 미만이면 직전 결과를 다시 씁니다.
    (REQ-030) 판이 있으면 산란 단파는 V_sky,sw(판 τ_s만큼 통과)로, 장파는 V_sky(판 불투명)로 가중합니다. 판이 없으면 둘이 같습니다.
    (REQ-031) enclosures의 물체마다 공기 노드 T_a 하나를 둡니다. 앞면이 안에 있는 면은 h_inside·T_a로, 안을 향한 convective 뒷면은 t_k 대신 T_a로 대류합니다. 안쪽 앞면의 하늘 아닌 장파는 T_env 대신 공간을 마주한 면의 면적 가중 평균 온도 T_mrt로 셉니다. T_a·T_mrt는 면 적분 뒤 진행하고(T_a는 후진 오일러, 면은 한 걸음 전 값), 프레임 공기 온도는 ThermalReport.enclosures에 남깁니다. 비어 있으면 결과가 이전과 같습니다.
- Failure Modes:
    - 기상 범위 부족·열 누락·비단조 시각 → ConfigError(weather_coverage / missing_required / parse_error)
    - enclosures의 물체가 장면에 없음·두 번 적음·부피 ≤ 0 → ConfigError(unknown_object / duplicate_enclosure / enclosure_not_closed)
    - 격자 셀 수 > 4×10⁶ → ConfigError(thermal_grid_too_large), 열 상태(N_f·J_max·8 B × 8) > 4 GB 또는 프레임 온도(K·N_f·4 B) > 1 GB → ConfigError(thermal_memory_too_large)(층 격자 구성 직후, 시간 적분 전)
    - 풀이 중 비유한 온도·음의 온도 → ThermalError(facet_index)
    - 예열 미수렴 → 경고 THERMAL_NOT_CONVERGED(덜 가라앉은 면·공간 공기의 묶음과 0.1 K 아래로 들 예열 어림, REQ-038; 탐침 차를 시작 오차로 키워 판정, REQ-040), dlw 없음 → 경고 SKY_LW_ESTIMATED, 얕은 지면층 → 경고 THERMAL_DEPTH_SHALLOW
- Linked REQs: REQ-014, REQ-015, REQ-016, REQ-027, REQ-030, REQ-031, REQ-037, REQ-038, REQ-039, REQ-040

---

## IF-06 — 대기·조명 모델
- IF-ID: IF-06
- Title: 분광 격자에서 프레임별 대기 상태(경로 투과율·경로 복사·태양 경로 투과율·하늘 조도)를 제공한다
- Producer: atmosphere 절, 대기 표(.npz), SpectralGrid(IF-01)
- Consumer: IF-07, IF-09(atmosphere_source)
- Input Contract:
    atmosphere: {model ∈ {none, homogeneous, table}, ...}(REQ-007), spectral: SpectralGrid, h_sensor_m(프레임 평균 고도), view_zenith_range_rad
- Output Contract:
    model: AtmosphereModel, frame_state(sun, h_sensor_m, frame = 0) → AtmosphereState. t_air_source = weather이면 frame이 기상 자료의 기온을 고름. diffuse_sun = weather이면 그 프레임의 날씨 DHI를 태양 스펙트럼 모양으로 e_sky에 더함(REQ-041). humidity_source = weather이면 그 프레임의 날씨 절대습도로 β의 수증기 몫을 바꿈(REQ-042). mixed_extinction_per_km이 있으면 그 기체를 mixed_scale_height_m(기본 8 km)로 따로 쌓아 광학 두께에 더함(REQ-043). clouds = weather이면 그 프레임의 날씨 구름양으로 구름층 하나의 복사를 e_sky에 더함(REQ-044)
- Constraints:
    표는 적재할 때 분광 격자로 한 번 보간해 둡니다(λ 선형). 시선 천정각은 질의 때 선형 보간하고, 태양 천정각은 frame_state에서 한 번 보간합니다.
    표 단위 W/(m²·sr·μm)는 적재 때 ×1e6으로 W/(m²·sr·m)로 바꿉니다.
    태양이 수평선 아래면 tau_s = 0입니다.
- Failure Modes:
    - 표 파일 읽기 실패·필수 배열 누락·형상 불일치 → ConfigError(key="atmosphere.path", violated_rule ∈ {source_unreadable, missing_required, shape_mismatch})
    - 격자가 요청 범위를 덮지 않음 → ConfigError(table_coverage)
    - τ ∉ [0, 1] 또는 음의 복사량 → ConfigError(out_of_range)
    - 표 고도 불일치 > 5 % → 경고 ATMOSPHERE_ALTITUDE_MISMATCH
- Linked REQs: REQ-007, REQ-041, REQ-042, REQ-043, REQ-044

---

## IF-07 — 복사 계산 (표본별 분광 → 대역)
- IF-ID: IF-07
- Title: 표본마다 방출·태양 반사·하늘 반사·주변 반사·경로 복사를 분광으로 계산하고, 응답·검출기 가중으로 대역 적분한다
- Producer: SampleField(IF-04), MaterialRecord(IF-02), 고정 온도 또는 ThermalResult(IF-05), SolarSpectrum·SunState(IF-03), AtmosphereState(IF-06), SpectralGrid(IF-01)
- Consumer: IF-08(l_det), IF-09(radiance_ap, brightness_temp_k, TruthLayers 온도)
- Input Contract:
    sample: SampleField, materials, temperature source: P0이면 면·영역 고정 온도, P1이면 ThermalResult.t_frames_k[k]와 facets.facet_of
    sun: SunState, e_sun: float64 [L], atm: AtmosphereState, spectral: SpectralGrid, detector_kind ∈ {photon, bolometer}, backend
- Output Contract:
    radiance: SampleRadiance
    radiance_ap: float32 [ny,nx](화소 영역 [−½, ½]p의 l_band 평균. s가 홀수면 s × s 블록 평균, 짝수면 경계를 공유하는 (s + 1) × (s + 1) 블록의 사다리꼴 가중(끝 ½) 평균, 정본 UF-07-06), brightness_temp_k: float32 [ny,nx](radiance_ap의 대역 플랑크 역산)
    truth_temperature_k: float32 [ny,nx](중심 표본), truth_v_sky: float32 [ny,nx] | None
- Constraints:
    P0 식은 REQ-008이고, P1 식은 REQ-016입니다. 복사 경로 mode는 thermal 절이 없고 모든 소재가 band_gray·lambert이면 p0, 그 밖은 p1입니다. p0이면 P1 항(주변 반사, 방향 방사율, lobe BRDF)을 계산하지 않습니다. p0 결과는 P1 코드 추가 전후로 비트 동일해야 합니다(D-IR8). thermal 절 없이 p1 소재를 쓰면 V_sky = 1(주변 반사 항 0)입니다.
    분광 적분은 표본 묶음(기본 2¹⁶ 표본 × L) 단위입니다. λ 축 합은 j = 0 … L − 1 순서의 고정 누적 루프이고 행렬곱(BLAS)을 쓰지 않습니다. 그래서 같은 백엔드에서 묶음 크기만 다른 두 호출의 결과가 비트 동일합니다. CPU·GPU 사이는 REQ-018 허용 오차를 따릅니다.
    밝기온도 역산은 대역 플랑크 표(T 100 ~ 3000 K, 1 K 간격, 실행당 1회)의 단조 보간 + 해석 미분 Newton 3회입니다.
    소재 모델의 방향 방사율 클램프 개수(clamp_count)를 모아, 0보다 크면 실행당 한 번 경고 EMISSIVITY_ANGLE_CLAMPED(개수)를 남깁니다.
    (REQ-029) 반사 항의 ρ는 1 − ε − τ입니다. 직달 햇빛의 cos_i에 sun_factor를 곱합니다. GlassLayer가 있으면 판 표본의 복사휘도를 따로 계산해 L = L_g + τ·(L_b − L_path) 로 대역 공간에서 합성합니다(같은 광선이라 τ_v·L_path가 같고 τ가 대역 안 회색이라 분광 합성과 같음). 판 화소의 진실 온도·V_sky는 판의 값입니다. (REQ-032) 판 층이 behind로 이어지면 뒤에서부터 차례로 합성합니다. (REQ-034) 반사 항의 τ와 합성의 τ는 판 표본의 시선 각도에서의 τ(θ_v)입니다.
- Failure Modes:
    - 온도가 없거나 비유한 표본 → RadiometryError("missing_temperature")
    - 음의 복사휘도 → RadiometryError("negative_radiance")
    - 밝기온도 역산 범위 밖(대역량이 표 범위 밖) → 해당 화소 NaN + metadata 집계(오류 아님)
- Linked REQs: REQ-008, REQ-013, REQ-016, REQ-027, REQ-029, REQ-032, REQ-034, REQ-036

---

## IF-08 — 센서 (광학 → 검출기 → DN)
- IF-ID: IF-08
- Title: 표본 복사량을 초점면 조도로 바꾸고 시스템 MTF를 적용해 화소에서 표본화한 뒤, 검출기 신호·잡음·FPN·양자화로 DN을 만든다
- Producer: SampleRadiance·SampleField.offaxis_cos(IF-04/07), sensor 절, 난수 생성기(IF-11)
- Consumer: IF-09, IF-10(MTF 기록값)
- Input Contract:
    l_det: float64 [Hs,Ws], offaxis_cos: float64 [Hs,Ws], optics{f_number, tau, t_optics_k, aberration_sigma_m, jitter_rad, cos4, optics_emission}, fpa{nx, ny, pitch_m, fill_factor}, s, M, detector 절, spectral, weight_spectrum(A8), rng_noise: Generator, fpn: FpnMaps(실행당 한 번 생성)
- Output Contract:
    focal: FocalPlaneImage, det: DetectorOutput
- Constraints:
    FFT 적용 격자는 [Hs, Ws]입니다. 결과에서 여유 M 화소를 잘라냅니다.
    화소 표본은 중심 표본 위치입니다(D-IR1·D-IR5).
    bolometer 기준값 P_ref와 dP/dT는 실행 시작 때 한 번 해석 계산합니다(T_ref 흑체, 대기 none, 같은 광학).
    FPN은 IF-11이 fpn 흐름으로 한 번 만들고 모든 프레임에 같은 객체를 넘깁니다.
    광학·검출기의 유효값은 metadata에 기록합니다.
- Failure Modes:
    - 비유한 조도 → SensorError("non_finite_irradiance")
    - ADC 비트·우물 용량 비정상(IF-01이 먼저 거부하므로 방어적) → SensorError
    - 포화 화소 > 0 → 경고 PIXELS_SATURATED, 초표본 간격 > λ_min·F/2 → 경고 SUPERSAMPLING_LOW
- Linked REQs: REQ-009, REQ-010

---

## IF-09 — 산출물과 메타데이터 기록
- IF-ID: IF-09
- Title: 프레임별 결과를 모아 배열 파일과 metadata.json을 쓰고, 해시·단위·가정·출처·경고를 기록한다
- Producer: IF-04·IF-07·IF-08 프레임 결과, IF-05 ThermalResult, ExecutionTrace, IrRunLog
- Consumer: 사용자·하위 분석 도구, IF-10
- Input Contract:
    frames: list[FrameProducts(dn, signal_ideal, saturated, radiance_ap, brightness_temp_k, truth)], dead [ny,nx], run_info(config_hash, input_hash, code_version, backend_used, timing), FrameSet, materials, atmosphere source, solar source, output{format ∈ {npy, hdf5}, truth: list[str]}, output_dir: Path
- Output Contract:
    bundle: IrProductBundle. 배열 이름 집합 ⊆ {dn, signal_ideal, saturated, dead, radiance_ap, brightness_temp_k, truth_material_id, truth_object_id, truth_temperature_k, truth_range_m, truth_sunlit, truth_view_zenith_deg, truth_v_sky}입니다.
    metadata.json(irsim 스키마 `src/irsim/schemas/metadata.schema.json`, schema_version "1.0")
- Constraints:
    배열 쓰기는 irsim 전용 함수(`write_ir_arrays`)가 합니다. radarsim `write_arrays`는 배열 이름을 radarsim ARRAY_NAMES로 제한하고 FileEntry에 unit이 없어 재사용하지 않습니다. `sha256_file`과 `allocate_array_store`(ArrayStore)는 재사용합니다.
    metadata frames에는 프레임마다 t_utc, pos_m, R_cam2enu, sun을 쓰고, 투영 재현값(aim_point_m, focal_m, pitch_m, nx, ny)을 씁니다(IF-10 투영 오차 측정의 입력).
    쓰기는 `.partial` 디렉터리에 먼저 하고, 성공하면 이름을 바꿉니다. 실패하면 `.partial`을 지웁니다.
    model_assumptions는 ExecutionTrace에 실제 기록된 irsim 모듈만 담습니다.
    unvalidated 소재가 쓰였으면 경고 UNVALIDATED_MATERIAL을 기록 전에 남깁니다.
- Failure Modes:
    - 출력 디렉터리가 이미 있고 비어 있지 않음 → ProductError("output_exists")
    - 쓰기 실패 → ProductError(path), 완성 metadata.json 없음
    - 스키마 검증 실패 → ProductError("metadata_schema")
- Linked REQs: REQ-011, REQ-020

---

## IF-10 — 평가와 독립 기준모델
- IF-ID: IF-10
- Title: 산출물에서 NETD·MTF·밝기온도·투영 오차·태양 위치 오차를 측정하고, 사슬과 독립인 기준식으로 예측값을 만들어 판정한다
- Producer: IrProductBundle(들), 평가 요청
- Consumer: 시험(REQ 수락), 보고서(`reports/ir/`)
- Input Contract:
    bundles: list[Path], request: {netd: {hot, cold, roi}, mtf_edge: {roi, angle_hint_deg}, brightness: {roi, expected_k}, geometry: {points_enu [N,3], roi_half_px}, solar: {reference_cases}}
- Output Contract:
    metrics.json: {항목: {predicted, measured, tolerance, pass | skipped(reason)}}
    독립 기준 함수(UF 이름): planck_band_reference(밝기온도 역산 포함, UF-10-01), mtf_reference, project_points_reference(투영 오차 측정 UF-10-05 안), sun_position_reference, dhr_quadrature_reference(BRDF), svf_analytic_reference, heat_conduction_reference(해석해 3종)
- Constraints:
    `irsim.evaluation`은 irsim.scene·geometry·render·thermal·atmosphere·radiometry·sensor를 import하지 않습니다. import 검사 시험이 이를 지킵니다.
    기준 함수는 scipy 구적법 또는 닫힌 식입니다.
    측정 조건 미달은 skipped(사유)이고 실행을 실패시키지 않습니다.
- Failure Modes:
    - 산출물 누락·해시 불일치 → EvaluationError(metric, "product_integrity")
    - 요청 형식 오류 → EvaluationError(metric, "bad_request")
- Linked REQs: REQ-012, REQ-017, REQ-013, REQ-014, REQ-015

---

## IF-11 — 실행 조정 (공개 API)
- IF-ID: IF-11
- Title: 공개 API `run_ir_scenario`로 검증 → 장면 → 기하 → (열) → 프레임 루프 → 기록을 조정하고, 백엔드·난수·추적·벤치마크를 관리한다
- Producer: 사용자 호출
- Consumer: 사용자, 시험, 벤치마크 도구
- Input Contract:
    run_ir_scenario(config: dict | Path, output_dir: Path | str, state_vectors: StateVectors | None = None, backend: str ∈ {auto, cpu, gpu} | None(= run.backend), benchmark: bool = False)
    run.seed: int ≥ 0, run.gpu_fallback ∈ {allow, forbid}(기본 allow)
- Output Contract:
    IrRunResult
    benchmark.json(benchmark = True): 단계별 벽시계 시간(검증, 장면, 기하, 열, 렌더, 대기, 복사, 센서, 기록), 피크 RSS, 하드웨어 사양, 판정 필드(상한을 넘기지 않으면 null)
- Constraints:
    단계 순서는 IF-01 → IF-02 ‖ IF-03 → IF-06 → (IF-05) → 프레임 k마다 [IF-04 → IF-07 → IF-08] → IF-09입니다.
    프레임 결과는 프레임마다 디스크(.partial)로 내보내고, 메모리에 프레임 전체를 쌓지 않습니다.
    (P1) 열 적분 작업 배열(≤ 4 GB)은 프레임 루프 전에 해제하고 ThermalResult(≤ 1 GB)만 남깁니다. 그래서 렌더 중 동시 최대는 초표본 필드(≤ 약 5.3 GB)와 ThermalResult(≤ 1 GB)입니다(8 GB 제약).
    GPU 단계 실패는 gpu_fallback = allow면 그 실행 전체를 CPU로 다시 하고 경고 GPU_FALLBACK을 남깁니다(부분 혼합 금지).
    `trace_context()` 안에서 실행합니다.
- Failure Modes:
    - 하위 IF 예외 전파(IrSimError 하위형 그대로), .partial 정리
    - backend = gpu, 장치 없음, gpu_fallback = forbid → BackendError("gpu")
    - seed 비정수·음수 → ConfigError(key="run.seed", violated_rule="type_mismatch" / "out_of_range")
- Linked REQs: REQ-018, REQ-019, REQ-001, REQ-016

---

## IF-12 — 3D 모델 교환 (USD·glTF 적재, 계수 매핑, 결과 내보내기)
- IF-ID: IF-12
- Title: USD·glTF 모델을 RawMesh로 읽고 면마다 소재·부품 조건을 정하며, 면 온도를 원본 모델로 돌려준다
- Producer: 모델 파일(.usd/.usda/.usdc/.gltf/.glb), 매핑 파일(.yaml), 소재 DB 별칭, 실행 산출물, 게임 엔진 원본 자산(.fbx 등, Blender로 .glb로 바꿈), 배치 파일과 인계 자산 폴더(assets/<id>/export/<id>.glb + asset.json)
- Consumer: IF-02(RawMesh·부품 표), IF-09(face_temperature_k, metadata.mapping), 사용자(내보낸 USD·glTF, Unity·Unreal용 FBX·GLB, Blender 태그 도구용 소재 목록)
- Input Contract:
    mesh_path, mapping_path(선택), config parts(선택), 소재 DB 별칭, (내보내기) run_dir·원본 모델
- Output Contract:
    ImportedMesh = RawMesh + part_key str[F] + node_path str[F] + tags {part_key|node_path → 부품 조건} + double_sided {part_key → bool}
    PartTable {part_key → {material, temperature_k?, thickness_m?, back?, origin}}, 해석 보고
    내보낸 파일(USD 층, glTF, 엔진용 FBX·GLB + .irsim.json)
    배치한 config(scene.objects에 자산 GLB·위치·회전, 배치 항목의 enclosure는 thermal.enclosures로(REQ-037)) + 배치 보고(REQ-028)
- Constraints:
    정점은 m·z-up 오른손으로 바꿔 냅니다. 이후 IF-02의 transform_vertices는 axes = z_up으로 부릅니다.
    태그에는 소재 id와 부품 조건만 둡니다. 방사율·열물성 수치는 받지 않습니다(소재 DB가 정본).
    USD 읽기·쓰기는 usd-core(pxr)를 씁니다. 없으면 ConfigError(unsupported_format, "usd-core not installed")입니다. glTF는 NumPy만 씁니다. FBX 등 엔진 원본은 Blender(선택 외부 도구, 백그라운드 실행)로만 바꿉니다.
- Failure Modes:
    - 읽기 실패·지원하지 않는 원시 → SceneError(mesh_unreadable / unsupported_primitive)
    - 매핑 없음·모호·모르는 소재·axes 충돌 → ConfigError(unmapped_part / ambiguous_mapping / unknown_material / conflicting_fields)
    - 모델이 바뀐 뒤 내보내기 → ProductError(model_changed)
    - 엔진 자산 변환에 쓰는 Blender 없음·실패 → SceneError(tool_missing / tool_failed)
    - 배치: 자산·asset.json 없음 → ConfigError(source_unreadable / missing_required), 발자국 겹침·id 겹침 → ConfigError(conflicting_fields), 흩뿌리기 실패 → ConfigError(out_of_range)
    - 경고: MATERIAL_FROM_ALIAS, MAPPING_MODEL_CHANGED, UNMAPPED_PARTS_DEFAULTED, DOUBLE_SIDED_SOLVED, LAYOUT_OUTSIDE_GROUND
- Linked REQs: REQ-021, REQ-022, REQ-023, REQ-024, REQ-025, REQ-026, REQ-028, REQ-037

---

## REQ→IF Coverage Matrix

| REQ ID | IF Coverage | Status |
|--------|-------------|--------|
| REQ-001 | IF-01, IF-11 | COVERED |
| REQ-002 | IF-02 | COVERED |
| REQ-003 | IF-02 | COVERED |
| REQ-004 | IF-03 | COVERED |
| REQ-005 | IF-03 | COVERED |
| REQ-006 | IF-04 | COVERED |
| REQ-007 | IF-06 | COVERED |
| REQ-008 | IF-07 | COVERED |
| REQ-009 | IF-08 | COVERED |
| REQ-010 | IF-08 | COVERED |
| REQ-011 | IF-09 | COVERED |
| REQ-012 | IF-10 | COVERED |
| REQ-013 | IF-02, IF-07, IF-10 | COVERED |
| REQ-014 | IF-04, IF-05, IF-10 | COVERED |
| REQ-015 | IF-05, IF-10 | COVERED |
| REQ-016 | IF-05, IF-07, IF-11 | COVERED |
| REQ-017 | IF-10 | COVERED |
| REQ-018 | IF-11 | COVERED |
| REQ-019 | IF-11 | COVERED |
| REQ-020 | IF-09 | COVERED |
| REQ-021 | IF-12, IF-02 | COVERED |
| REQ-022 | IF-12, IF-09 | COVERED |
| REQ-023 | IF-12, IF-04, IF-07 | COVERED |
| REQ-024 | IF-12 | COVERED |
| REQ-025 | IF-12 | COVERED |
| REQ-026 | IF-12, IF-02 | COVERED |
| REQ-027 | IF-01, IF-02, IF-05, IF-07 | COVERED |
| REQ-028 | IF-12 | COVERED |
| REQ-029 | IF-02, IF-04, IF-07 | COVERED |
| REQ-030 | IF-02, IF-04, IF-05 | COVERED |
| REQ-031 | IF-01, IF-05 | COVERED |
| REQ-032 | IF-01, IF-04, IF-07 | COVERED |
| REQ-033 | IF-04 | COVERED |
| REQ-034 | IF-02, IF-04, IF-07 | COVERED |
| REQ-035 | IF-02, IF-04 | COVERED |
| REQ-036 | IF-02, IF-07 | COVERED |
| REQ-037 | IF-01, IF-05, IF-12 | COVERED |
| REQ-038 | IF-05 | COVERED |
| REQ-039 | IF-01, IF-05 | COVERED |
| REQ-040 | IF-05 | COVERED |
| REQ-041 | IF-01, IF-06 | COVERED |
| REQ-042 | IF-01, IF-06 | COVERED |
| REQ-043 | IF-01, IF-06 | COVERED |
| REQ-044 | IF-01, IF-06 | COVERED |

고아 IF 없음: IF-01 ~ IF-12가 모두 REQ 하나 이상에 연결됩니다. 책임 중복 없음: 래스터는 IF-04만, 분광 적분은 IF-07만, 파일 쓰기는 IF-09만 합니다.

## 설계 결정 (2026-12-09 사용자 승인)

| ID | 결정 | 이유 | 대안 |
|---|---|---|---|
| D-IR1 | 초표본 격자를 화소 중심에 맞춥니다(화소 중심 = 격자점). 진실 레이어는 중심 표본 값이고, 검출기 표본화도 중심 표본입니다. | 진실 레이어와 영상 화소가 같은 위치를 가리키고, 검출기 개구를 MTF로 넣을 수 있음 | 화소 안 균등 s × s 격자(중심 표본 없음, 진실 레이어는 다수결) |
| D-IR2 | 지면은 해석 평면 교차 + 영역 다각형 판정입니다(지면 삼각형을 래스터하지 않음). | z-fighting이 없고 지면 해상도가 무한 | 지면 삼각망 래스터 |
| D-IR3 | 센서 시점·태양 그림자·반구 가림이 래스터 엔진 하나(깊이 버퍼)를 씁니다. 광선추적은 P2입니다. | 구현·검증 대상이 하나이고 GPU 가속이 쉬움 | BVH 광선추적(정확하지만 내장 구현 비용 큼, Q-07) |
| D-IR4 | 분광 적분은 표본 묶음 단위이고, 표본당 대역 스칼라 둘(l_band, l_det)만 남깁니다. | 분광 × 초표본 배열(수 GB)을 피함 | 대역 LUT(T, θ_v) 보간(빠르지만 보간 오차) |
| D-IR5 | PSF는 초표본 격자 FFT의 MTF 곱으로 적용하고, 검출기 개구는 sinc MTF입니다. 화소 값은 중심 점 표본입니다. | 해석 MTF와 직접 대조할 수 있음 | 공간 PSF 커널 합성곱 + 화소 상자 적분 |
| D-IR6 | P1에서 열 면 = 렌더 면(세분된 메시) + 지면 격자 셀 + 원거리 지면(지면 영역마다 1개 + 배경 1개)입니다. 렌더 표본 → 열 면 매핑은 색인 계산입니다. | 표본별 보간이 없고 진실 레이어와 일치 | 열 면을 따로 만들고 무게중심 보간 |
| D-IR7 | irsim 자체 오류·경고 계층을 둡니다. radarsim 예외는 IF 경계에서 옮깁니다. trace·select_backend·sha256_file·allocate_array_store는 재사용합니다. write_arrays는 배열 이름이 radarsim 산출물로 제한돼 재사용하지 않습니다(irsim 전용 기록 함수). | radarsim의 WARNING_CODES·오류형을 바꾸지 않음(회귀 보호) | radarsim 오류형 공유(radarsim 수정 필요) |
| D-IR8 | thermal 절이 없고 모든 소재가 band_gray·lambert이면 P1 코드를 거치지 않고, P0 산출물이 P1 구현 전후로 비트 동일합니다. 열 모델 없이 분광 소재만 쓰는 실행(고정 온도 + P1 소재)도 허용하며, 이때 V_sky = 1입니다. | RADAR P1-3·P1-2와 같은 회귀 보호 원칙 | P0도 P1 경로로 계산(퇴화 설정) |

2026-12-09 사용자가 D-IR1 ~ D-IR8을 승인했습니다. 무맥락 감사와 고침 확인(`review_docs/261209_1700_ir_fresh_eyes_audit.md`, `review_docs/261209_ir_fresh_eyes_raw/round2_disposition.md`)에서 생긴 다음 설계 선택도 함께 승인했습니다. 정의는 괄호 안 위치에 있습니다.

- 플랫폼 고정 모드 `sensor.frame.geometry ∈ {track, fixed}`(REQ-005, IF-03)
- 태양 끄기 키 `solar.enabled`, 대기 표를 쓸 때는 θ_s 최대 행 사용(REQ-004, IF-03)
- 열 표본 seed `thermal.sample_seed`를 run.seed와 분리(REQ-014, REQ-018)
- 분광 적분은 Simpson 합성 규칙, 표본 수 L 홀수(기본 201)(공유 자료형 `SpectralGrid.w_quad`, IF-07)
- irsim 전용 기록 함수 `write_ir_arrays`와 `IrConfigValue`·`IrFileEntry`(D-IR7, IF-01, IF-09)
- 균질 대기의 지수 높이 분포 β·e^{−z/H_s}(REQ-007)
- 위쪽 기준 후보 규칙 ẑ → 수평 속도 방향 → 옆 방향, 실행당 한 번 선택(UF-03-04)
- 원거리 지면은 지면 영역마다 1개 + 배경 1개(D-IR6)
- 기준 기하 GEOM-IR0 첫 프레임 위치 (−3000, 0, 3000) m ENU(`assumptions_and_constraints.md`)
- 태양 적위 검사는 Spencer(1971) 식, 허용 0.1°(REQ-004, UF-10-06)
