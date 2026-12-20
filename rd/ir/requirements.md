# Requirements — IR 센서 모의기 (irsim) P0·P1

> 입력: `rd/ir/problem_statement.md`, `rd/ir/clarification_log.md`(Q-01 ~ Q-10), `rd/ir/assumptions_and_constraints.md`(A1 ~ A18)
> ID 범위: 이 폴더 전용입니다(RADAR `rd/requirements.md`와 별개).
> 단계: P0(온도 입력 복사 영상기)는 REQ-001 ~ REQ-012이고, P1(열 시그니처)은 REQ-013 ~ REQ-016입니다. 비기능은 REQ-017 ~ REQ-020입니다.
> 표기:
> - λ = 파장, B_λ = 플랑크 분광 복사휘도, ε = 방사율, ρ_DHR = 방향-반구 반사율
> - θ_v = 시선 천정각(지면 점에서 센서를 보는 방향), θ_s = 태양 천정각, θ_i = 면 국부 입사각(태양), θ_r = 면 국부 관측각
> - τ_v = 경로 투과율(지면 → 센서), τ_s = 태양 경로 투과율(대기 상단 → 지면)
> - L_path = 경로 복사, E_sky = 지면 하늘 확산 조도, E_sun = 대기 상단 태양 법선 조도
> - F = F/#, τ_o = 광학 투과율, p = 화소 피치, FF = fill factor, s = 초표본 배수
> 기준 집합: 기준 기하 GEOM-IR0, 기준 센서 SENSSET(SW0, MW0, LW0), 대역 BANDS는 `assumptions_and_constraints.md` 공통 정의에 있습니다.
> 시험 경로: `tests/ir/{unit,integration,e2e}/`. 보고서 `reports/ir/`, 증적 `evidence_pack/ir/`.

## Functional Requirements — P0 온도 입력 복사 영상기

### REQ-001 — 시나리오 config 검증 (단위·범위·키 조합)
- ID: REQ-001
- Title: 장면·소재·플랫폼·센서·대기·실행 파라미터를 SI 단위로 받아, 범위·키 조합·시야 조건을 실행 전에 검증하고 정규화본과 해시를 낸다
- Context: 단위 혼동(μm·mm·deg), 축 규약 누락, 시야가 수평선 위를 향하는 설정은 영상을 조용히 오염시킵니다. 실행 전에 거부해야 합니다.
- Inputs:
    config: YAML/JSON dict 또는 경로. 최상위 키는 {run, scene, platform, sensor, render, atmosphere, solar, thermal(P1), output}이고, 키마다 단위가 이름에 붙습니다(_m, _mm, _um, _urad, _deg, _k, _mk, _c, _s, _h, _hz, _mps, _hpa, _per_km, _pct, _e, _eps, _dn). 내부 SI 변환 규칙은 uf.md UF-01-02의 접미사 표가 정본입니다. _c(섭씨)는 굴절 보정 입력 solar.temp_c에만 씁니다.
    sensor.preset: str ∈ {SW0, MW0, LW0} | 없음. 주면 SENSSET 값으로 기본값을 채우고 개별 키로 덮어씁니다.
- Outputs:
    validated_config: ValidatedIrConfig(값 + 단위 + defaulted 표시, 각도 rad, 길이 m, 파장 m)
    config_hash: str, SHA-256 16진 64자
    derived: 화소 IFOV(rad), 응시점 GSD(m), 시선 천정각 범위 [θ_v,min, θ_v,max](rad), 여유 화소 수, 분광 격자 λ_j(m)
    error: ConfigError(key: str, violated_rule: str, value) — 위반 시
- Constraints:
    YAML·JSON 로더는 `radarsim.config.validate.load_config_source`를 재사용합니다(중복 키 거부).
    알 수 없는 키는 오류이고 조용히 무시하지 않습니다.
    범위는 assumptions_and_constraints.md §Boundary Conditions입니다.
    시야 검사는 시야 네 모서리와 각 변의 중점에서 여유 화소만큼 바깥의 광선이 모두 지면 평면(z = 0)과 센서 앞쪽에서 만나야 통과합니다.
- Acceptance Criteria:
    Given GEOM-IR0과 SENSSET 각 센서로 만든 유효 config 3종,
    When  검증을 실행하면,
    Then  ConfigError 없이 정규화본과 64자리 16진 config_hash가 반환되고, 같은 입력의 해시가 같으며, 키 순서만 바꾼 config의 해시도 같다.
    Given 위반을 하나씩 넣은 config 10종 — 미등록 키, 축 규약(axes) 누락, 응답 대역이 BANDS 두 범위에 걸침(2.0–3.5 μm), F/# = 0.5, s = 20, 온도 100 K, 방사율 1.2, t_int > 1/frame_rate, 응시점 시선 천정각 89.5°(SENSSET 세 센서 모두 시야 위쪽이 수평선 위), time_utc = "2026-06-21 03:00"(시간대 없음),
    When  검증을 실행하면,
    Then  10건 모두 ConfigError가 발생하고, key와 violated_rule이 넣은 위반과 일치한다(차례로 unknown_key, missing_required, band_out_of_range, out_of_range, out_of_range, out_of_range, out_of_range, out_of_range, view_above_horizon, parse_error).
- Tests:
    Unit:        tests/ir/unit/test_ir_config_validation.py, tests/ir/unit/test_spectral_grid.py
    Integration: tests/ir/integration/test_ir_config_to_chain_integration.py
    E2E:         tests/ir/e2e/test_ir_invalid_scenario_rejected_e2e.py
- Evidence:
    reports/ir/config_validation/
    evidence_pack/ir/config_validation/

---

### REQ-002 — 3D 모델 적재와 장면 구성
- ID: REQ-002
- Title: OBJ 메시를 읽어 축 규약·배율·자세·위치를 적용해 ENU 삼각형 집합으로 만들고, 면마다 소재·객체·부품 ID와 P0 온도를 붙인다
- Context: 목적(Q-01)이 피탐지 3D 객체의 영상이라, 메시 면 단위로 소재와 온도를 정확히 대응시켜야 합니다. 축 규약(y_up/z_up) 오류는 흔하고 결과를 조용히 망칩니다.
- Inputs:
    scene.objects[]: {id: str, mesh_path: str(.obj), axes ∈ {z_up, y_up}(필수), scale: float > 0(기본 1), position_m: float[3], yaw_deg, pitch_deg, roll_deg: float(기본 0, ZYX 내재 회전), parts: {usemtl 이름: {material: str, temperature_k: float}}, temperature_k: float(부품 기본값, 선택), temperature_map_path: str(.npy, 선택)}
    scene.ground: {regions: [{polygon_m: float[M,2] (M ≥ 3), material: str, temperature_k: float}], background: {material: str, temperature_k: float}}
- Outputs:
    SceneMesh: vertices float64 [V,3] m(ENU), faces int32 [F,3], normal float64 [F,3](단위 벡터, 꼭짓점 반시계 쪽), area_m2 float64 [F] > 0, material_idx int16 [F], object_idx int16 [F], part_idx int16 [F], temperature_k float64 [F](P0)
    GroundModel: z = 0 무한 평면, 영역 다각형 목록(소재·온도), 배경 소재·온도
- Constraints:
    OBJ의 v, f(정점/텍스처/법선 색인 형식 모두), usemtl, o, g만 읽고 나머지 문장은 무시합니다. 음수 색인을 지원합니다.
    n각형 면은 부채꼴로 삼각분할합니다.
    y_up이면 (x, y, z)_obj → (x, −z, y)_ENU입니다(오른손 좌표계를 유지).
    온도 우선순위는 temperature_map(면별, 길이 = 삼각분할 전 면 수) > parts[usemtl].temperature_k > object.temperature_k입니다.
    면적 < 1e-12 m²인 삼각형은 제거하고 경고 `DEGENERATE_FACES_REMOVED`(개수)를 남깁니다.
- Acceptance Criteria:
    Given 한 변 2 m 정육면체 OBJ(면 6개 사각형, usemtl 2종)를 y_up, scale 1.5, yaw 30°, position (10, 20, 0) m로 둔 장면,
    When  장면을 구성하면,
    Then  삼각형 12개가 나오고, 꼭짓점 좌표가 해석 변환 대비 ≤ 1e-12 m이며, 모든 법선이 바깥을 향하고(중심에서 면 중심으로의 벡터와 내적 > 0), 면적 합이 6·(3 m)² = 54 m² ± 1e-9이고, 부품별 소재·온도 ID가 usemtl 그룹과 일치한다.
    Given 존재하지 않는 mesh_path, 부품 매핑이 없는 usemtl 이름, 범위 밖 정점 색인, 길이가 면 수와 다른 temperature_map, DB에 없는 소재 이름,
    When  장면을 구성하면,
    Then  차례로 SceneError(code="mesh_unreadable"), ConfigError(violated_rule="unmapped_part"), SceneError("mesh_index_out_of_range"), ConfigError("temperature_map_shape"), ConfigError("unknown_material")가 발생한다.
- Tests:
    Unit:        tests/ir/unit/test_mesh_loader.py, tests/ir/unit/test_scene_assembly.py
    Integration: tests/ir/integration/test_scene_to_render_integration.py
    E2E:         N/A — 영상 수준 확인은 REQ-006·REQ-017
- Evidence:
    reports/ir/scene/
    evidence_pack/ir/scene/

---

### REQ-003 — 공통 소재 DB (IR·열 절, P0 대역별 회색체)
- ID: REQ-003
- Title: 소재 하나에 마이크로파·IR·열 특성과 출처를 함께 담는 소재 DB 파일을 읽고, P0 대역별 회색체 방사율을 제공한다
- Context: 소재 조사 결과를 레이더와 IR 모의기가 같은 ID로 공유해야 합니다(검토 문서 §3.3). 값마다 출처와 검증 상태를 남겨야 결과를 해석할 수 있습니다.
- Inputs:
    scene.materials_db: list[str], YAML 파일 경로(기본 [`data/materials/`의 *.yaml])
    material 항목: {id: str, status ∈ {validated, unvalidated}(기본 unvalidated), microwave: dict(선택, irsim은 검증하지 않고 보존), infrared: {model ∈ {band_gray}(P0) ∪ {spectral, spectral_directional, nk}(P1, REQ-013), sw: float, mw: float, lw: float, brdf: dict(P1), source: str | dict}, thermal: dict(P1, REQ-015)}
- Outputs:
    MaterialTable: id → MaterialRecord(index, infrared 모델 객체, thermal 레코드 | None, source, status)
    band_emissivity(material, band ∈ {SW, MW, LW}) → float ∈ [0, 1]
- Constraints:
    `infrared.source`는 필수입니다. 값이 없는 대역을 센서가 요청하면 오류입니다.
    같은 id가 두 파일에 있으면 오류입니다(조용한 덮어쓰기 금지).
    `microwave` 절은 읽어서 보존만 하고 irsim은 해석하지 않습니다.
    status와 source는 metadata에 그대로 기록합니다(REQ-020).
- Acceptance Criteria:
    Given 소재 3종(sw·mw·lw 값과 출처가 있는 소재, microwave 절이 있는 소재, status = validated 소재)을 담은 DB,
    When  읽고 각 대역 방사율을 조회하면,
    Then  값이 파일과 정확히 같고(비트 동일), microwave 절이 원문 dict와 같게 보존되며, status 기본값이 unvalidated이다.
    Given source 없는 소재, ε = 1.2, 두 파일에 같은 id, LW 센서인데 lw 값이 없는 소재,
    When  읽거나 조회하면,
    Then  차례로 ConfigError(violated_rule="missing_source"), ConfigError("out_of_range"), ConfigError("duplicate_material"), ConfigError("missing_band_value")가 발생한다.
- Tests:
    Unit:        tests/ir/unit/test_material_db.py
    Integration: N/A — 소재 값의 영상 반영은 REQ-008 통합 시험이 확인함
    E2E:         N/A
- Evidence:
    reports/ir/materials/
    evidence_pack/ir/materials/

---

### REQ-004 — 태양 위치와 대기 상단 태양 분광 조도
- ID: REQ-004
- Title: UTC 시각과 장면 원점 위경도에서 태양 천정각·방위각을 구하고, 대기 상단 태양 분광 조도를 일-지 거리로 보정해 낸다
- Context: 시각에 따른 영상(Q-01)과 SWIR 반사(Q-02)의 출발점입니다. 태양 방향 오차는 그림자 위치와 반사 세기 오차로 바로 이어집니다.
- Inputs:
    t_utc: datetime(UTC), 1950 ~ 2050
    origin: lat_deg ∈ [−89, 89], lon_deg ∈ [−180, 180], h_m
    atmosphere refraction: pressure_hpa(기본 1013.25), temp_c(기본 15)
    solar.spectrum: {model ∈ {blackbody, table}, table_path: str(model = table일 때, λ_um·E W/(m²·μm) 두 열, 1 AU 기준)}
    solar.enabled: bool(기본 true). false면 모든 프레임을 below_horizon = true로 다뤄 태양 직달·태양 반사·그림자 항을 끄고, 태양 각도는 그대로 기록하며 metadata에 solar_enabled = false를 남깁니다(시험·대기 검증용). table 대기와 함께 쓰면 하늘 조도·경로 복사도 표의 야간 행(θ_s ≥ 90°) 값을 쓰므로, 표에 야간 행이 있어야 합니다.
- Outputs:
    SunState: zenith_rad ∈ [0, π](굴절 보정 후), azimuth_rad ∈ [0, 2π)(북 기준 시계방향), dir_enu float64[3](지면 → 태양 단위 벡터), earth_sun_au: float, below_horizon: bool
    E_sun(λ): float64 [L], W/(m²·m), 대기 상단 법선 조도
- Constraints:
    Michalsky(1988) 알고리즘과 대기 굴절 보정(Sæmundsson)을 씁니다(A10). 상수는 수정판 Fortran(sunae.f)과 대조했고, 방위각 꼴은 수치로 같음을 확인했습니다(reports/ir/sources/source_check.md). 논문 원문 대조는 남았습니다.
    blackbody는 E_sun(λ) = π·B_λ(λ, 5772 K)·(R_sun / 1 AU)² / d²이고, d는 AU 단위 일-지 거리입니다(A11).
    table은 요청 λ 범위를 덮어야 하며 외삽하지 않습니다.
- Acceptance Criteria:
    Given NREL SPA 보고서 예제(2003-10-17 12:30:30 현지시 UTC−7, 위도 39.742476°, 경도 −105.1786°, 고도 1830.14 m, 기압 820 hPa, 기온 11 °C, 보고값 천정각 50.11162°, 방위각 194.340241°; 보고서 NREL/TP-560-34302 표 A5.1 원문(50.11162°, 194.34024°)과 대조함, pvlib tests/test_spa.py도 같음),
    When  태양 위치를 계산하면,
    Then  천정각·방위각 오차가 각각 ≤ 0.02°이다.
    Given 2026년 하지·동지, 경도 0°, 위도 0°·36°·60°, 굴절 끔,
    When  그날 천정각 최솟값을 1분 간격 탐색으로 구하면,
    Then  |위도 − 적위| 대비 ≤ 0.1°이다. 적위 기준은 평가 쪽에 독립 구현한 Spencer(1971) 급수이고(재수록본과 계수 대조, d = 0은 1월 1일 0시; 1950년 자료 기준 최대 오차 0.034°, 2024–2027년에는 Michalsky 적위와 최대 0.34° 차이로 춘·추분 근처에서 크고 지점 근처에서 작음), 남중 시각은 탐색으로 찾으므로 균시차 식에 의존하지 않는다.
    Given blackbody 모델, d = 1 AU,
    When  0.05 ~ 100 μm에서 E_sun을 적분하면,
    Then  1361 W/m² ± 0.5 %이고, d를 1.0167 AU로 바꾸면 적분값이 1/d²배(상대 오차 ≤ 1e-12)가 된다.
- Tests:
    Unit:        tests/ir/unit/test_solar_position.py, tests/ir/unit/test_solar_spectrum.py
    Integration: N/A — 그림자·반사는 REQ-006·REQ-008 통합 시험
    E2E:         N/A
- Evidence:
    reports/ir/solar/
    evidence_pack/ir/solar/

---

### REQ-005 — 플랫폼·프레임 시각·카메라 자세 (응시 모드)
- ID: REQ-005
- Title: 프레임마다 플랫폼 위치를 구하고, 응시점을 보는 카메라 좌표계를 세워 핀홀 투영과 광선을 정의한다
- Context: 영상의 기하(투영, GSD, 시선 천정각)는 이후 모든 단계의 기준입니다. RADAR의 궤적 검사·보간을 재사용해 두 모의기의 비행 기하를 맞춥니다.
- Inputs:
    platform: {start_position_m float[3], speed_mps, heading_deg} 또는 외부 StateVectors(t_s [N], pos_m [N,3], vel_mps [N,3], ≥ 50 Hz)
    sensor.frame: {t0_s ≥ 0(scene.time_utc 기준), frame_rate_hz, n_frames, geometry ∈ {track, fixed}(기본 track)}. fixed면 모든 프레임이 첫 프레임의 플랫폼 위치·자세를 씁니다(시각만 바뀌는 일주기 영상열용).
    sensor.aim_point_m: float[3] ENU
    sensor.optics.focal_mm, sensor.fpa: {nx, ny, pitch_um, fill_factor}
- Outputs:
    FrameSet: t_s float64 [K], t_utc [K], pos_m float64 [K,3]
    CameraPose[k]: origin_m [3], R_cam2enu float64 [3,3](열 = 오른쪽 r̂, 아래쪽 d̂, 앞쪽 f̂, det = +1)
    project(P_enu) → (row, col) float64; pixel_ray(row, col) → 단위 방향 벡터
- Constraints:
    직선 궤적·외부 상태벡터 검사·Hermite 보간은 `radarsim.trajectory`의 함수를 재사용합니다. 그 함수가 낸 TrajectoryError·ConfigError는 IF 경계에서 irsim 오류로 바꿉니다.
    f̂ = (aim − pos)/|aim − pos|입니다. 기준 위쪽 벡터는 실행 전체에서 하나로 고정합니다(프레임 사이 영상 회전 불연속 방지). 후보 ẑ, 첫 프레임 비행 방향의 수평 성분, 옆 방향(ẑ × 비행 수평 방향)을 차례로 보고, 모든 프레임에서 |f̂·위쪽| ≤ 0.99인 첫 후보를 씁니다. 세 후보가 모두 탈락하면 GeometryError(no_stable_up_reference)입니다.
    r̂ = normalize(f̂ × 위쪽), d̂ = f̂ × r̂입니다.
    화소 중심의 초점면 좌표는 assumptions_and_constraints.md §영상 좌표이고, 광선 방향 ∝ focal·f̂ + x_fp·r̂ + y_fp·(−d̂)입니다.
- Acceptance Criteria:
    Given GEOM-IR0, SENSSET 각 센서, 프레임 3장(10 Hz),
    When  자세와 투영을 계산하면,
    Then  응시점이 영상 중심((ny − 1)/2, (nx − 1)/2)에 ≤ 1e-9 화소로 투영되고, R_cam2enu가 직교(‖RᵀR − I‖ ≤ 1e-12)이며 det = +1이고, project(pixel_ray(row, col)) 왕복 오차가 ≤ 1e-9 화소이며, 첫 프레임의 응시점 시선 천정각이 45° ± 1e-9°이다(GEOM-IR0의 첫 프레임 위치 정의).
    Given 같은 config에 geometry = fixed,
    When  3프레임의 자세를 계산하면,
    Then  세 프레임의 pos_m·R_cam2enu가 비트 동일하다.
    Given 같은 비행을 직선 궤적과, 그 궤적에서 100 Hz로 뽑은 외부 상태벡터로 각각 준 config,
    When  프레임 위치를 계산하면,
    Then  두 위치의 차가 ≤ 0.1 mm이다.
- Tests:
    Unit:        tests/ir/unit/test_camera_geometry.py
    Integration: tests/ir/integration/test_trajectory_reuse_integration.py
    E2E:         N/A
- Evidence:
    reports/ir/geometry/
    evidence_pack/ir/geometry/

---

### REQ-006 — 가시성 렌더링 (초표본 래스터화, 그림자, 진실 레이어)
- ID: REQ-006
- Title: 초표본 격자의 각 표본에서 보이는 면(또는 지면 영역)과 교점·법선·거리·일사 여부를 구하고, 화소 해상도 진실 레이어를 만든다
- Context: 복사 계산과 진실 레이어의 기하 입력입니다. 그림자가 없으면 SWIR 영상과 태양 가열이 성립하지 않습니다.
- Inputs:
    SceneMesh, GroundModel, CameraPose[k], SunState[k]
    sensor.supersample s ∈ [1, 16], 여유 화소 M(REQ-001 파생량)
    render.engine: str(기본 builtin), render.shadow_texel_m: float > 0(기본 = 응시점 GSD 두 성분 중 작은 값/(2s))
    초표본 격자 크기 Hs·Ws = (ny + 2M)s·(nx + 2M)s ≤ 6×10⁷(메모리 8 GB 제약)이고 Hs, Ws ≤ 16384(래스터 변 상한)입니다. 넘으면 REQ-001 검증에서 ConfigError(sample_grid_too_large)입니다.
- Outputs:
    SampleField[k]: 크기 [(ny + 2M)·s, (nx + 2M)·s]. 필드는 hit_kind int8 {0 = 객체 면, 1 = 지면 영역, 2 = 배경 지면}, face_idx int32(객체 면, 아니면 −1), region_idx int16, point_m float64 [.,3], range_m float64, normal_eff float64 [.,3](관측자 쪽으로 뒤집은 법선), cos_view float64 > 0, sunlit uint8 {0, 1}입니다.
    TruthLayers[k](화소 해상도, 화소 중심 표본): material_id int16, object_id int16(−1 = 지면), temperature_k float32, range_m float32, sunlit uint8, view_zenith_deg float32
- Constraints:
    초표본 위치는 화소 중심을 포함하는 격자 (col + m/s)·p입니다(m 정수). 화소 중심 표본이 진실 레이어 값입니다.
    지면은 z = 0 평면과의 해석 교차로 구하고, 교점이 들어가는 첫 영역 다각형을 고릅니다(없으면 배경). 객체 면은 깊이 버퍼(경사거리)로 지면과 비교합니다.
    면은 양면입니다. normal_eff는 관측자 쪽으로 뒤집은 법선입니다.
    sunlit은 태양 방향 정사영 그림자 지도(깊이 버퍼)로 판정합니다. 깊이 편향은 1.5 텍셀 × tan(θ_i)입니다. 태양이 수평선 아래면 모두 0입니다.
    엔진은 교체할 수 있습니다(Q-07). builtin은 NumPy(CPU)와 CuPy(GPU) 경로를 가집니다.
- Acceptance Criteria:
    Given GEOM-IR0, MW0, 지면 위에 높이 차를 둔 정사각 평판(한 변 20 m, 투영 면적 ≥ 400 화소), s ∈ {2, 4, 8},
    When  렌더링하고 hit_kind = 0 표본 수 × 표본 면적으로 평판의 영상 면적을 구하면,
    Then  해석 투영 다각형 면적 대비 오차가 s = 4에서 ≤ 0.5 %이고, s = 8에서 s = 2보다 작다.
    Given 높이 H = 10 m 기둥(단면 1 × 1 m), 태양 고도 30°, 평평한 지면,
    When  렌더링하면,
    Then  지면 그림자의 길이가 H / tan 30° = 17.32 m 대비 ±(텍셀 1개 + 지면 표본 간격 1개) 안에 있고, 그림자 방향이 태양 방위 + 180° ± 1°이다.
    Given 가려진 면(정육면체 뒷면)과 정육면체 위 면이 모두 시야에 있는 장면,
    When  렌더링하면,
    Then  가려진 면의 face_idx가 어떤 표본에도 나오지 않고, 진실 레이어 object_id가 정육면체 영역에서 그 객체 ID, 나머지에서 −1이다.
    Given builtin CPU와 GPU 엔진, 같은 장면,
    When  렌더링하면,
    Then  hit_kind·face_idx·sunlit이 ≥ 99.99 % 표본에서 같다(깊이가 같은 가장자리 표본만 다를 수 있음).
- Tests:
    Unit:        tests/ir/unit/test_rasterizer.py, tests/ir/unit/test_shadow_map.py
    Integration: tests/ir/integration/test_render_truth_integration.py
    E2E:         N/A — 영상 수준은 REQ-017
- Evidence:
    reports/ir/render/
    evidence_pack/ir/render/

---

### REQ-007 — 대기 모델 (none, homogeneous, table)
- ID: REQ-007
- Title: 분광 격자에서 경로 투과율·경로 복사·태양 경로 투과율·하늘 확산 조도를 시선 천정각과 태양 천정각의 함수로 제공한다
- Context: MWIR·LWIR는 대기 흡수와 경로 방출이 영상 대비를 크게 바꿉니다. 대기 RT 도구는 미정이라(Q-05), 외부 도구 산출 표를 받는 계약으로 설계합니다.
- Inputs:
    atmosphere.model ∈ {none, homogeneous, table}
    homogeneous: {extinction_per_km: float ≥ 0 또는 {lambda_um[], value[]}, t_air_k ∈ [200, 330], t_air_source ∈ {config, weather}(선택, 없으면 config), scale_height_m > 0(기본 2000), diffuse_sun(REQ-041), humidity_source·water_extinction_per_km·reference_humidity_gm3(REQ-042), mixed_extinction_per_km·mixed_scale_height_m(REQ-043), clouds·cloud_temperature_offset_k·cloud_emissivity(REQ-044)}
    table: {path: .npz} — 배열 lambda_um [L], view_zenith_deg [V], sun_zenith_deg [Z], tau_view [V,L], path_radiance [Z,V,L] W/(m²·sr·μm), tau_sun [Z,L], sky_irradiance [Z,L] W/(m²·μm); 속성 sensor_alt_m, ground_alt_m, source(도구·버전·대기 모델)
- Outputs:
    AtmosphereState(frame): tau_v(θ_v) [·,L], L_path(θ_v) [·,L], tau_s [L], E_sky [L] — 분광 격자 λ_j에서
- Constraints:
    none: τ_v = τ_s = 1, L_path = 0, E_sky = 0입니다.
    homogeneous는 산란이 없는 등온층 근사입니다.
      - β는 지면 소광계수이고, 소광계수는 높이에 따라 β·e^{−z/H_s}로 줄어듭니다. 시선·태양·하늘 경로가 모두 이 한 연직 분포를 씁니다.
      - τ_v = exp(−β·H_s·(1 − e^{−h_sensor/H_s}) / cos θ_v), L_path = (1 − τ_v)·B_λ(λ, T_air)입니다. 센서 고도가 H_s보다 높아도 시선 광학 두께가 전층(β·H_s)을 넘지 않습니다.
      - τ_s = exp(−β·H_s / cos θ_s)입니다(전층). 태양이 수평선 아래면 0입니다.
      - E_sky = π·(1 − exp(−1.66·β·H_s))·B_λ(λ, T_air)입니다(확산 인자 1.66).
      - t_air_source = weather이면 T_air는 프레임 시각의 기상 자료(thermal.weather_path) 기온입니다. 열 모델과 영상의 하늘·경로 복사가 같은 기온을 씁니다. 이때 t_air_k를 주면 ConfigError(conflicting_fields), thermal 절이 없으면 ConfigError(missing_required)입니다. source에는 프레임별 기온 목록을 적습니다.
    table은 θ_v·θ_s에 대해 선형 보간하고, λ는 분광 격자에 대해 선형 보간합니다. 범위를 벗어나면 ConfigError(table_coverage)이고 외삽하지 않습니다. 표의 sensor_alt_m과 플랫폼 평균 고도가 5 %보다 다르면 경고 `ATMOSPHERE_ALTITUDE_MISMATCH`를 남깁니다.
    source 속성은 metadata에 기록합니다(REQ-020).
- Acceptance Criteria:
    Given homogeneous(β = 0.2 /km), T_air = 288 K, 같은 온도의 흑체 지면(ε = 1), 시선 천정각 0°·45°·60°, solar.enabled = false,
    When  센서 입구 분광 복사휘도를 계산하면,
    Then  모든 λ에서 B_λ(λ, 288 K) 대비 상대 오차 ≤ 1e-9이다(등온 키르히호프 항등식).
    Given 표의 격자점과 같은 (θ_v, θ_s, λ),
    When  보간하면,
    Then  표 값과 비트 동일하고, 격자 사이 점은 독립 구현한 이중 선형 보간과 상대 ≤ 1e-12로 같다.
    Given t_air_source = weather인 두 시각 실행과, 같은 시각의 기온을 t_air_k로 고정한 실행,
    When  radiance_ap를 비교하면,
    Then  해당 프레임이 비트 동일하고 다른 프레임은 다르다.
    Given λ 범위가 센서 대역을 덮지 않는 표, 시야 θ_v 범위를 덮지 않는 표, sensor_alt_m = 5000 m인 표(플랫폼 3000 m),
    When  검증·실행하면,
    Then  앞의 둘은 ConfigError(violated_rule="table_coverage")가 나고, 셋째는 경고 `ATMOSPHERE_ALTITUDE_MISMATCH`가 metadata.warnings에 남는다.
- Tests:
    Unit:        tests/ir/unit/test_atmosphere_models.py
    Integration: tests/ir/integration/test_atmosphere_radiometry_integration.py
    E2E:         N/A
- Evidence:
    reports/ir/atmosphere/
    evidence_pack/ir/atmosphere/

---

### REQ-008 — 센서 입구 분광 복사휘도와 대역 적분 (방출 + 반사 + 경로)
- ID: REQ-008
- Title: 표본마다 방출·태양 반사·하늘 반사·경로 복사를 분광으로 계산하고, 응답 가중으로 대역 적분해 복사휘도와 광자 조도를 낸다
- Context: 소재(ε)·온도(T)·시각(태양)이 영상 값으로 바뀌는 핵심 단계입니다. 목적(Q-01)의 세 변수가 모두 여기서 만납니다.
- Inputs:
    SampleField, 면·영역별 T(K)와 소재, SunState, E_sun(λ), AtmosphereState, 분광 격자 λ_j(j = 1..L), 센서 상대 응답 R(λ) ∈ [0, 1], 양자효율 η(λ) 또는 흡수율 α(λ)
- Outputs:
    L_ap_band: float64 [표본], W/(m²·sr) = ∫ R(λ)·L_ap(λ) dλ
    photon_radiance: float64 [표본], photons/(s·m²·sr) = ∫ R(λ)·η(λ)·L_ap(λ)·λ/(hc) dλ(photon 검출기)
    power_radiance: float64 [표본], W/(m²·sr) = ∫ R(λ)·α(λ)·L_ap(λ) dλ(bolometer)
- Constraints:
    L_ap(λ) = τ_v·[ε·B_λ(λ, T) + ρ_DHR/π·(E_sun·τ_s·cos θ_i·sunlit + E_sky)] + L_path입니다(P0, A4·A12).
      - ε는 REQ-003 대역 회색체 값이고, ρ_DHR = 1 − ε입니다.
      - cos θ_i = max(0, normal_eff·sun_dir)입니다.
    R(λ)는 광학·필터의 상대 응답이고, η(λ)·α(λ)는 검출기 응답입니다. 검출기 신호는 R과 η(또는 α)를 함께 곱하고, L_ap_band와 밝기온도는 R만 씁니다.
    분광 적분은 복합 Simpson 공식입니다. 격자는 응답 대역 [λ_min, λ_max]의 균등 L점이고 L은 홀수입니다(기본 201). 사다리꼴(L = 200)은 SW0 200 K에서 상대 오차 6.8e-4로 아래 수락 기준을 넘고, Simpson(L = 201)은 SENSSET 세 평탄 응답·200 ~ 1000 K에서 ≤ 3e-7입니다(설계 중 scipy quad 대조 계산).
    분광 축 × 표본 배열은 표본 묶음 단위로 계산합니다(메모리 제약).
- Acceptance Criteria:
    Given 흑체(ε = 1), T ∈ {200, 300, 500, 1000} K, 대기 none, solar.enabled = false, SENSSET 세 응답,
    When  L_ap_band를 계산하면,
    Then  scipy.integrate.quad로 구한 독립 기준(상대 허용 1e-10) 대비 상대 오차 ≤ 1e-6이다(기본 L = 201).
    Given 같은 조건,
    When  L_ap_band에서 밝기온도를 역산하면,
    Then  |T_b − T| ≤ 1e-3 K이다.
    Given Lambert 판 ε = 0.7(ρ = 0.3), SW0, 대기 none, T = 300 K, 태양 천정각 40°, sunlit = 1,
    When  L_ap_band를 계산하면,
    Then  0.3/π · ∫R·E_sun·cos 40° dλ + 0.7·∫R·B_λ(300 K) dλ의 독립 계산 대비 상대 오차 ≤ 1e-6이고, sunlit = 0이면 방출 항만 남는다.
- Tests:
    Unit:        tests/ir/unit/test_planck_band.py, tests/ir/unit/test_radiance_model.py
    Integration: tests/ir/integration/test_atmosphere_radiometry_integration.py
    E2E:         N/A
- Evidence:
    reports/ir/radiometry/
    evidence_pack/ir/radiometry/

---

### REQ-009 — 광학: 초점면 조도, 시스템 MTF, 화소 표본화
- ID: REQ-009
- Title: 표본별 복사량을 카메라 방정식으로 초점면 조도로 바꾸고, 회절·수차·지터·검출기 개구 MTF를 적용한 뒤 화소 중심에서 표본화한다
- Context: 소형 표적의 겉보기 대비와 가장자리 번짐은 광학 MTF가 정합니다. 분해능과 앨리어싱을 물리적으로 재현해야 탐지 연구에 쓸 수 있습니다.
- Inputs:
    photon_radiance 또는 power_radiance(표본 격자), sensor.optics: {focal_mm, f_number F, tau τ_o, t_optics_k, aberration_sigma_um ≥ 0(기본 0), jitter_urad ≥ 0, cos4: bool(기본 true), optics_emission: bool(기본 true)}, fpa{pitch_um, fill_factor}, s, A8 가중 스펙트럼
- Outputs:
    irradiance_fp_px: float64 [ny, nx](화소 능동 면적 평균 광자 조도 photons/(s·m²) 또는 W/m²)
    MTF_sys(ν): 해석 시스템 MTF 함수(평가 oracle과 metadata 기록용)
- Constraints:
    E_fp = π·τ_o·L/(1 + 4F²)·cos⁴φ입니다(φ = 화소 시선과 광축 사이 각).
    optics_emission이면 π·(1 − τ_o)·L_bb(T_optics)/(1 + 4F²)를 더하고, 이 항에는 cos⁴를 곱하지 않습니다.
    MTF_sys = MTF_diff,poly × exp(−2π²σ_ab²ν²) × exp(−2π²(f·σ_j)²ν²) × |sinc(a·ν_x)·sinc(a·ν_y)|입니다. a = √FF·p는 정사각 능동 영역 한 변입니다.
    MTF_diff,poly = Σ w_j·MTF_circ(ν λ_j F) / Σ w_j이고, MTF_circ(x) = (2/π)(acos x − x√(1 − x²))(x ≤ 1, 그 밖 0)입니다.
    적용은 초표본 격자 FFT 곱입니다. 여유 화소 M을 포함해 렌더링하고, 적용 뒤 잘라냅니다.
    초표본 간격 p/s > λ_min·F/2이면 경고 `SUPERSAMPLING_LOW`를 남깁니다.
- Acceptance Criteria:
    Given 기울어진 날카로운 가장자리(5°, 두 흑체 300 K / 310 K, 대기 none), SENSSET 각 센서, s = 8, 잡음 끔,
    When  irradiance_fp_px에서 독립 구현한 기울어진 가장자리 MTF(IF-10)를 측정하면,
    Then  0 ~ 화소 나이퀴스트에서 해석 MTF_sys 대비 절대 오차 ≤ 0.02이다.
    Given 균일 흑체 장면(300 K), τ_o = 1, optics_emission 끔, cos4 끔,
    When  irradiance_fp_px를 계산하면,
    Then  모든 화소가 π·L/(1 + 4F²)와 상대 ≤ 1e-9로 같다(MTF DC 이득 = 1).
    Given cos4 켬, 시야 모서리 화소,
    When  위와 같이 계산하면,
    Then  중심 대비 비가 cos⁴φ_corner와 상대 ≤ 1e-6으로 같다.
- Tests:
    Unit:        tests/ir/unit/test_optics_mtf.py, tests/ir/unit/test_camera_equation.py
    Integration: tests/ir/integration/test_optics_detector_integration.py
    E2E:         N/A
- Evidence:
    reports/ir/optics/
    evidence_pack/ir/optics/

---

### REQ-010 — 검출기: 신호·잡음·FPN·양자화 (photon, bolometer)
- ID: REQ-010
- Title: 초점면 조도에서 검출기 신호를 만들고 시간 잡음·고정 패턴 잡음·불량 화소·포화·ADC 양자화를 넣어 DN 영상을 만든다
- Context: NETD·동적 범위·포화가 탐지 성능을 정합니다. 잡음 모델이 물리량(전자 수)에 묶여 있어야 센서 비교가 의미 있습니다.
- Inputs:
    irradiance_fp_px, detector:
      photon: {qe 또는 응답 표, t_int_s, well_e, read_noise_e, dark_current_eps, adc_bits ∈ [8, 16], fpn_gain_pct, fpn_offset_e, dead_fraction}
      bolometer: {absorptance, netd_mk, netd_ref_k(기본 300), dn_per_k, adc_bits, fpn_gain_pct, fpn_offset_dn, dead_fraction}
    rng: noise(프레임별), fpn(고정)
- Outputs:
    dn: uint16 [K, ny, nx]
    signal_ideal: float64 [K, ny, nx] — 잡음·FPN·양자화 없는 신호(photon: e⁻, bolometer: 연속 DN)
    saturated: uint8 [K, ny, nx], dead: uint8 [ny, nx]
- Constraints:
    photon 신호는 다음 순서로 만듭니다.
      - N_sig = irradiance·FF·p²·t_int, N_dark = I_dark·t_int입니다.
      - 시간 잡음 전 기댓값은 g_ij·N_sig + N_dark입니다. 여기에 포아송 산탄 잡음, N(0, σ_read), 고정 오프셋 o_ij를 더합니다.
      - [0, well]로 자르고, DN = round(N·(2^b − 1)/well)입니다.
    bolometer 신호는 다음 순서로 만듭니다.
      - P = absorbed power입니다.
      - DN = 2^(b−1) + g_ij·R·(P − P_ref) + o_ij + N(0, NETD·dn_per_k)입니다.
      - R = dn_per_k / (dP/dT)|_{T_ref}입니다. dP/dT는 대기 none에서 T_ref 흑체가 시야를 채울 때의 값입니다.
    FPN(g_ij ~ N(1, σ_g), o_ij)과 불량 화소(DN = 0)는 fpn 난수 흐름으로 한 번만 뽑아 모든 프레임에 같게 씁니다.
    포화 화소가 1개 이상이면 경고 `PIXELS_SATURATED`(비율)를 남깁니다.
- Acceptance Criteria:
    Given 균일 흑체 300 K 장면(대기 none), MW0, FPN 끔, 불량 화소 0, 프레임 64장,
    When  화소별 시간 표준편차(ddof = 1)의 전 화소 RMS를 DN → 전자로 환산하고, 같은 장면 301 K 실행과의 전 화소 평균 신호 차로 나누어 시간 NETD를 측정하면,
    Then  해석 NETD = √(N_sig + N_dark + σ_read² + q²/12) / (dN_sig/dT) 대비 ±5 % 안이다(q = well/(2^b − 1)).
    Given LW0, 같은 측정,
    When  NETD를 측정하면,
    Then  지정값 50 mK 대비 ±5 % 안이고, 300 K → 301 K 평균 DN 차가 dn_per_k 대비 ±2 %이다.
    Given 같은 seed로 n_frames = 4와 8인 실행,
    When  FPN 지도와 처음 4프레임 DN을 비교하면,
    Then  FPN 지도는 비트 동일하고, 처음 4프레임 DN도 비트 동일하다(프레임별 잡음 흐름이 프레임 수와 무관).
    Given 우물을 넘는 고온 표적(MW0, 1000 K),
    When  실행하면,
    Then  해당 화소 dn = 2^b − 1, saturated = 1이고 경고 `PIXELS_SATURATED`가 남는다.
- Tests:
    Unit:        tests/ir/unit/test_detector_photon.py, tests/ir/unit/test_detector_bolometer.py
    Integration: tests/ir/integration/test_optics_detector_integration.py
    E2E:         tests/ir/e2e/test_netd_measurement_e2e.py
- Evidence:
    reports/ir/detector/
    evidence_pack/ir/detector/

---

### REQ-011 — 산출물과 메타데이터
- ID: REQ-011
- Title: DN 영상·센서 입구 복사휘도·이상 신호·진실 레이어를 프레임 축과 함께 쓰고, 해시·단위가 있는 metadata.json을 남긴다
- Context: 객체 영상 생성 목적(Q-01)에서는 영상과 함께 진실 레이어가 있어야 탐지 연구와 검증에 쓸 수 있습니다. 산출물 계층은 RADAR와 같은 방식(npy/HDF5, sha256)을 재사용합니다.
- Inputs:
    dn, signal_ideal, saturated, dead, radiance_ap(화소 영역 [−½, ½]p 평균 L_ap_band, 짝수 s는 경계 표본 반가중, IF-07), brightness_temp_k, TruthLayers, metadata 항목, output.format ∈ {npy, hdf5}, output.truth: list(기본 전체)
- Outputs:
    output_dir/: 배열 파일(npy 또는 products.h5), metadata.json(schema_version, config_hash, input_hash, code_version, frames[t_utc, pos_m, R_cam2enu, sun], 투영 재현값(aim_point_m, focal_m, pitch_m, nx, ny), sensor·광학·검출기 유효값, 배열 목록[name, shape, dtype, unit, sha256], warnings, model_assumptions, material_sources, atmosphere_source)
- Constraints:
    배열 기록은 irsim 전용 함수가 합니다. `radarsim.products.metadata.write_arrays`는 배열 이름을 radarsim 산출물(ARRAY_NAMES)로 제한해 그대로 쓸 수 없습니다. `sha256_file`은 재사용하고, `.partial` 폴더에 쓴 뒤 os.replace로 옮기는 방식을 따릅니다.
    모든 배열은 [K, ny, nx] 프레임 축을 가집니다(dead는 [ny, nx]).
    실패하면 부분 산출물을 지우거나 `.partial`에 남기고, 완성된 것처럼 두지 않습니다.
- Acceptance Criteria:
    Given 유효 config(3프레임),
    When  실행하면,
    Then  metadata.json이 irsim 스키마 검증을 통과하고, 기록된 sha256이 파일(npy) 또는 데이터 바이트(hdf5)와 일치하며, npy와 hdf5 실행의 배열 값이 비트 동일하다.
    Given 기록 중 디스크 쓰기 실패를 흉내 낸 실행,
    When  실행하면,
    Then  ProductError가 나고 output_dir에 완성된 metadata.json이 없다.
- Tests:
    Unit:        tests/ir/unit/test_ir_products.py
    Integration: tests/ir/integration/test_ir_products_integration.py
    E2E:         tests/ir/e2e/test_ir_run_scenario_e2e.py
- Evidence:
    reports/ir/products/
    evidence_pack/ir/products/

---

### REQ-012 — 평가 지표와 독립 기준모델
- ID: REQ-012
- Title: NETD·MTF·밝기온도·투영 기하·태양 위치를 사슬 모듈과 독립인 구현으로 측정·예측해 metrics.json에 쓴다
- Context: 수락 판정이 사슬 자기 참조가 되지 않도록, 지표와 기준값을 사슬 코드를 import하지 않는 독립 구현으로 둡니다(RADAR IF-08과 같은 원칙).
- Inputs:
    산출물 디렉터리(들), 평가 요청 {netd: {hot_run, cold_run}, mtf_edge: {roi}, brightness: {roi, expected_k}, geometry: {points_enu}}
- Outputs:
    metrics.json: {netd_mk, mtf: {nu_cyc_per_px[], value[]}, brightness_temp_k, projection_err_px, sun_err_deg, ...}, 항목마다 predicted, measured, tolerance, pass
- Constraints:
    평가 모듈은 irsim 사슬 모듈(scene, geometry, render, thermal, atmosphere, radiometry, sensor)을 import하지 않습니다. 플랑크 적분, MTF 해석식, 투영, 태양 기준값은 평가 쪽에 독립 구현합니다.
    기울어진 가장자리 MTF의 절차는 다음과 같습니다. 가장자리 각을 맞춤으로 구하고, 4배 binning으로 ESF를 만든 뒤 미분해 LSF를 얻습니다. Hann 창을 씌우고 FFT를 합니다.
    지표가 계산 조건을 못 채우면(ROI 부족, 가장자리 없음) 그 항목은 skipped(사유)로 기록하고 실행 전체를 실패시키지 않습니다.
- Acceptance Criteria:
    Given 해석 ESF(가우시안 MTF σ 알려짐)로 만든 합성 가장자리 영상,
    When  MTF를 측정하면,
    Then  나이퀴스트까지 해석 MTF 대비 절대 ≤ 0.01이다(평가 도구 자체 검증).
    Given 사슬 import를 검사하는 정적 시험,
    When  평가 패키지의 import 그래프를 확인하면,
    Then  irsim.scene·geometry·render·thermal·atmosphere·radiometry·sensor 모듈이 하나도 없다.
    Given ROI가 영상 밖인 요청,
    When  평가하면,
    Then  해당 항목이 skipped(사유 포함)로 기록되고 다른 항목은 계산된다.
- Tests:
    Unit:        tests/ir/unit/test_ir_metrics.py
    Integration: tests/ir/integration/test_ir_evaluation_integration.py
    E2E:         tests/ir/e2e/test_netd_measurement_e2e.py
- Evidence:
    reports/ir/evaluation/
    evidence_pack/ir/evaluation/

---

## Functional Requirements — P1 열 시그니처

### REQ-013 — 분광·방향 방사율과 BRDF (정규화 엽 모델)
- ID: REQ-013
- Title: 소재 IR 특성을 분광 표·분광-방향 표·n·k 표로 받고, 방사율과 키르히호프 일관 BRDF(Lambert + 정규화 정반사 엽)를 계산한다
- Context: 소재 조사 결과(분광 반사율, 방향 의존성, 광택)를 영상에 반영하려면 대역 회색체(P0)를 넘어야 합니다. 금속·도료의 글린트와 방향 방사율은 시그니처를 크게 바꿉니다.
- Inputs:
    infrared.model:
      spectral: {lambda_um[], emissivity[] | reflectance[]}(등방)
      spectral_directional: {lambda_um[], theta_deg[], emissivity[θ, λ]}
      nk: {lambda_um[], n[], k[]}
    infrared.brdf: {model ∈ {lambert, lobe}, specular_fraction s_f ∈ [0, 1], lobe_width_deg σ_l ∈ [0.5, 45]}
- Outputs:
    ε(λ, θ): float64 ∈ [0, 1]
    f_r(λ; ω_i, ω_r): float64 ≥ 0, sr⁻¹
    ρ_DHR(λ, θ) = 1 − ε(λ, θ)
- Constraints:
    reflectance로 주면 ε = 1 − R입니다(불투명, A4).
    spectral_directional은 θ·λ 이중 선형 보간이고, θ > θ_max는 θ_max 값을 쓰며 경고 `EMISSIVITY_ANGLE_CLAMPED`를 남깁니다.
    nk는 ε(θ) = 1 − (|R_h|² + |R_v|²)/2, ε_c = (n − jk)²입니다(A18).
    lobe 모델은 f_r = ρ_DHR(λ, θ_i)·[(1 − s_f)/π + s_f·D(ω_r)/N(θ_i)]입니다.
      - D는 거울 방향과 ω_r 사이 각 ψ의 가우시안 exp(−ψ²/(2σ_l²))입니다.
      - N(θ_i) = ∫_{상반구} D·cos θ_r dΩ_r입니다. θ_i 0 ~ 89.9°에서 표로 미리 계산합니다.
      - 따라서 방향-반구 반사율이 정확히 ρ_DHR입니다(A15).
    분광 표는 센서 분광 격자로 선형 보간합니다. 범위 밖은 ConfigError(table_coverage)입니다.
- Acceptance Criteria:
    Given lobe 모델(s_f ∈ {0, 0.5, 1}, σ_l ∈ {2°, 10°, 30°}), ε = 0.3, θ_i ∈ {0°, 30°, 60°, 80°},
    When  독립 구적법(상반구 2D 적분, IF-10)으로 ∫ f_r cos θ_r dΩ_r를 구하면,
    Then  1 − ε = 0.7 대비 절대 ≤ 1e-4이다. s_f = 0이면 f_r = ρ_DHR/π가 모든 방향에서 상대 ≤ 1e-12이고, s_f > 0의 최댓값 방향이 거울 방향 ± 0.5°이다.
    Given nk 소재 n = 1.5, k = 0,
    When  ε(0°)와 ε(θ_B = arctan 1.5)의 R_v를 계산하면,
    Then  ε(0°) = 1 − 0.04 = 0.96(절대 ≤ 1e-12)이고, |R_v(θ_B)| ≤ 1e-9이다.
    Given 분광 표(반사율 R(λ)로 입력),
    When  ε(λ)를 조회하면,
    Then  격자점에서 1 − R와 비트 동일하다.
- Tests:
    Unit:        tests/ir/unit/test_spectral_emissivity.py, tests/ir/unit/test_brdf_lobe.py
    Integration: tests/ir/integration/test_brdf_radiometry_integration.py
    E2E:         N/A
- Evidence:
    reports/ir/materials_p1/
    evidence_pack/ir/materials_p1/

---

### REQ-014 — 열 면 분할, 하늘 조망 계수, 시간별 일사 비율
- ID: REQ-014
- Title: 열 계산용 면(객체 삼각형과 지면 격자 셀)을 만들고, 면마다 하늘 조망 계수와 시간 단계별 일사 비율을 구한다
- Context: 그림자 진 지면이 식는 "열 그림자"와 골짜기·벽 사이의 복사 냉각 차이는 IR 시그니처의 주된 구조입니다.
- Inputs:
    SceneMesh, GroundModel, thermal.ground_cell_m > 0(기본 0.5), thermal.ground_extent_m: 사각 영역(기본 = 객체 경계 상자 + 각 변 30 m), thermal.max_facet_m(기본 1.0, 큰 객체 삼각형 세분), thermal.svf_directions ≥ 64(기본 256), thermal.sun_samples_per_facet: 제곱수 ≥ 4(기본 16), thermal.sample_seed: int ≥ 0(기본 0), 시간 단계 t_n과 SunState(t_n)
- Outputs:
    ThermalFacets: 객체 면(세분 후)과 지면 셀, 그리고 원거리 지면 면(지면 영역마다 1개 + 배경 1개, 그림자 없음, V_sky = 1)입니다. 필드는 center_m, normal, area_m2, material_idx, kind ∈ {object, ground_cell, far_ground}, 렌더 매핑(객체 face_idx → facet, 지면 점 → 셀)입니다.
    V_sky: float64 [N_f] ∈ [0, 1]
    lit_fraction: float32 [T, N_f] ∈ [0, 1]
- Constraints:
    V_sky는 상반구 Fibonacci 격자 방향 D개(균등 입체각 2π/D, 결정적)마다 정사영 가림 판정을 하고, V = (1/π)·Σ 보임·max(0, n̂·ω)·2π/D로 구합니다. 방향마다 깊이 지도 하나를 쓰고, 래스터 엔진은 REQ-006과 같습니다.
    lit_fraction은 면 위 표본점(층화 표본, thermal.sample_seed에서 뽑고 run.seed와 독립)의 그림자 지도 판정 평균에 max(0, n̂·ŝ) > 0 조건을 더한 값입니다.
    격자 셀 크기가 ground_extent에 비해 작아 셀 수 > 4×10⁶이면 ConfigError(thermal_grid_too_large)입니다. 열 상태 메모리 추정(N_f·J_max·8 B × 8 배열) > 4 GB이거나 프레임 온도 K·N_f·4 B > 1 GB이면 ConfigError(thermal_memory_too_large)입니다(열 면·층 격자 구성 직후, 시간 적분 전).
- Acceptance Criteria:
    Given 열린 수평 지면 셀, 무한 지면 위 수직 벽(길이 ≥ 20배 높이)의 벽면, 폭 W = 10 m·벽 높이 H = 10 m·길이 200 m 협곡의 바닥 중앙 셀(svf_directions = 1024),
    When  V_sky를 계산하면,
    Then  차례로 1.0 ± 0.01, 0.5 ± 0.01, 1/√(1 + (2H/W)²) = 0.447 ± 0.02이다.
    Given 기둥(REQ-006 장면), 태양 고도 30°,
    When  지면 셀의 lit_fraction을 계산하면,
    Then  그림자 다각형 안쪽에 완전히 든 셀은 0, 완전히 밖인 셀은 1이고, 경계 셀은 해석 교차 면적 비 ±0.1이다(표본 16개 기준).
- Tests:
    Unit:        tests/ir/unit/test_sky_view_factor.py, tests/ir/unit/test_thermal_facets.py
    Integration: tests/ir/integration/test_thermal_geometry_integration.py
    E2E:         N/A
- Evidence:
    reports/ir/thermal_geometry/
    evidence_pack/ir/thermal_geometry/

---

### REQ-015 — 열 모델: 기상 입력, 표면 에너지 수지, 1D 다층 전도, 예열
- ID: REQ-015
- Title: 기상 시계열과 일사 비율·조망 계수로 면별 표면 에너지 수지를 세우고, 1D 다층 전도를 시간 적분해 프레임 시각의 면 온도를 낸다
- Context: 시각에 따른 IR 영상(Q-01)의 온도는 일주기 열이력이 정합니다. 온도를 입력으로 받는 P0만으로는 시각 변화를 재현할 수 없습니다.
- Inputs:
    thermal.weather_path: CSV(time_utc, t_air_k, wind_mps, dni_wm2, dhi_wm2, dlw_wm2(선택), q_gkg·p_kpa(선택, REQ-042), cloud_pct(선택, REQ-044)), 시간 오름차순
    thermal: {dt_s ∈ [10, 900](기본 60), spinup_h ≥ 24(기본 48), convection: {a, b}(기본 2.8, 3.0; 대류만 — 장파 복사는 따로 셈, A14), t_env_mode ∈ {scene_mean, air}(기본 scene_mean)}
    material.thermal: {solar_absorptivity α_s ∈ [0, 1], emissivity_lw ε_lw ∈ [0, 1], layers: [{thickness_m, k_wmk, rho_kgm3, cp_jkgk}], back: {type ∈ {adiabatic, fixed_temp, convective, heat_flux, exposed}, value(s)}, source}
    고정 온도 부품: parts[].temperature_k가 있는 면은 풀지 않고 그 값을 씁니다.
    시험용 앞면 경계(config 키 아님, 풀이 함수 인자): front_bc ∈ {energy_balance(기본), dirichlet(t → K)}. dirichlet은 아래 해석해 수락 시험에서만 씁니다.
- Outputs:
    T_surface: float32 [K_frames, N_f] K(프레임 시각, 시간 단계 사이 선형 보간)
    T_env: float64 [K_frames] K
    ThermalReport: 수렴 여부(초기 온도 민감도: 첫 프레임 시각의 탐침 실행과의 최대 차), 에너지 수지 잔차, 단계 수
- Constraints:
    흡수 단파는 α_s·(DNI·max(0, n̂·ŝ)·lit + DHI·V_sky)입니다.
    순장파는 ε_lw·(dlw·V_sky + (1 − V_sky)·σT_env⁴ − σT_s⁴)입니다. dlw가 없으면 Swinbank 식을 쓰고 경고 `SKY_LW_ESTIMATED`를 남깁니다(A14).
    대류는 −(a + b·wind)(T_s − T_air)입니다. a + b·wind는 대류만의 계수여야 합니다(복사를 포함한 합계 계수를 쓰면 장파를 두 번 셉니다, A14).
    내부 전도는 Crank–Nicolson입니다. 표면 복사 항은 시간 단계마다 T⁴를 선형화하고 Newton 1회로 다시 풉니다.
    초기 온도는 예열 시작 시각의 T_air입니다. 예열 구간에서만 초기 온도를 T_air + 10 K로 둔 탐침 실행을 함께 풀고, 첫 프레임 시각에 두 실행의 차가 0.1 K를 넘는 면이 있으면 경고 `THERMAL_NOT_CONVERGED`(면 수, 최대 차)를 남깁니다. 실제 기상은 날마다 달라 "두 날 같은 시각 비교"로는 수렴을 판정할 수 없기 때문입니다.
    기상 표는 [첫 프레임 − spinup, 마지막 프레임]을 덮어야 하고 시간 선형 보간입니다. 덮지 못하면 ConfigError(weather_coverage)입니다.
    back.type = exposed는 뒷면도 바깥에 드러난 얇은 판(덮개, 측면 스커트, 그물)입니다. 그런 면마다 법선이 반대인 뒷면 열 면을 하나 더 만들고(앞면과 같은 소재·면적, 표본점은 뒷면 쪽), 뒷면 표면에도 같은 에너지 수지(일사·하늘·주변 장파·대류·방출)를 세워 층 전도와 함께 풉니다. 영상에서 그 면을 뒤에서 보면 뒷면 온도를 씁니다. 두 면의 소재 IR 값은 같다고 봅니다.
    지면 층 총 두께가 일주기 감쇠 깊이 d = √(2κ/ω)의 3배보다 얕으면 경고 `THERMAL_DEPTH_SHALLOW`를 남깁니다.
- Acceptance Criteria:
    Given 단일층 판(두께 0.1 m, k = 1, ρc_p = 2e6), 앞면 front_bc = dirichlet 350 K·뒷면 fixed_temp 300 K,
    When  정상 상태까지 풀면,
    Then  층 내부 온도가 선형 해석해 대비 ≤ 1e-6 K이다.
    Given 높은 전도율의 얇은 판(back = exposed), 앞면 흡수 단파 480 W/m²·하늘 장파 300 W/m², 뒷면 단파 0·주변 장파 400 W/m², 대류 없음, ε = 0.9,
    When  정상 상태까지 풀면,
    Then  판 온도가 2εσT⁴ = 480 + ε(300 + 400)의 해 대비 ≤ 0.01 K이고, 두꺼운 판(k = 0.5, 0.05 m)에서는 앞뒤 표면 온도 차가 통과 유속 × d/k와 상대 1e-6 안에서 같다.
    Given 뒷면이 센서를 향한 세운 판(back = exposed)과 같은 판(back = adiabatic)의 P1 실행,
    When  영상을 만들면,
    Then  exposed 판 화소의 진실 온도가 뒷면 열 면 온도와 같고 경고 FACES_SEEN_FROM_BEHIND가 없으며, adiabatic 판은 그 경고를 낸다.
    Given 두께 2 m 균질 토양 단일층(κ = 5e-7 m²/s, 절점은 층 절점 규칙 n = ⌈두께/Δz_max⌉로 자동, 69개), 표면 온도를 front_bc = dirichlet T₀ + 10 K·sin(ωt)(주기 24 h)로 강제, 10일 적분,
    When  깊이 0.05·0.1·0.2 m의 진폭과 위상 지연을 측정하면,
    Then  해석 감쇠 진동해 10·e^{−z/d}, 지연 z/d 대비 진폭 ±1 %, 지연 ±2 % 주기(≈ 29 min) 안이다.
    Given 얇은 고전도 판(단열 뒷면), 대류 0, V_sky = 1, 일정 DNI = 800 W/m²(법선 입사), dlw = 300 W/m², α_s = 0.6, ε_lw = 0.9,
    When  평형까지 풀면,
    Then  ε_lw·σT⁴ = α_s·800 + ε_lw·300의 해 대비 ≤ 0.01 K이다.
    Given 하루 주기 정상 상태의 임의 면,
    When  24 h 동안의 표면 순 열유속 적분과 층 저장 에너지 변화를 비교하면,
    Then  상대 잔차 ≤ 1e-6이다.
- Tests:
    Unit:        tests/ir/unit/test_thermal_conduction.py, tests/ir/unit/test_surface_energy_balance.py
    Integration: tests/ir/integration/test_thermal_solver_integration.py
    E2E:         N/A — 영상 결합은 REQ-016
- Evidence:
    reports/ir/thermal/
    evidence_pack/ir/thermal/

---

### REQ-016 — 열-복사 결합과 일주기 영상열
- ID: REQ-016
- Title: 열 모델 온도와 P1 소재(분광 방사율·BRDF)로 영상을 만들고, 주변 복사 반사를 넣으며, 같은 장면의 여러 시각 영상을 한 실행으로 만든다
- Context: "소재·온도·시각에 따른 영상"(Q-01)의 완성 형태입니다. 같은 장면을 시각만 바꿔 비교할 수 있어야 열 교차(thermal crossover) 같은 현상을 볼 수 있습니다.
- Inputs:
    REQ-015 T_surface, REQ-013 소재 모델, REQ-014 매핑·V_sky, sensor.frame.times_utc: list(일주기 영상열, 선택; 주면 t0_s·frame_rate 대신 씀)
- Outputs:
    P0와 같은 산출물(REQ-011). 진실 레이어 temperature_k가 열 모델 값이고, 추가로 v_sky float32 진실 레이어가 있습니다.
- Constraints:
    P1 휘도는 다음 식입니다.
      L_ap(λ) = τ_v·[ε(λ, θ_r)·B_λ(T) + f_r(λ; ω_s, ω_r)·E_sun·τ_s·cos θ_i·sunlit + ρ_DHR(λ, θ_r)·(E_sky/π·V_sky + (1 − V_sky)·B_λ(T_env))] + L_path
    여기서 V_sky와 T는 표본이 속한 열 면의 값입니다. T_env는 REQ-015 출력입니다.
    thermal 절이 없고 모든 소재가 band_gray·lambert이면 P0 경로이고 P0 산출물과 비트 동일해야 합니다. thermal 절 없이 P1 소재(REQ-013)를 쓰면 이 식을 쓰되 V_sky = 1입니다(고정 온도 + 분광 소재 실행).
    times_utc는 오름차순이어야 하고, 프레임마다 태양·자세·대기를 새로 계산합니다. 몇 시간 간격 영상열은 sensor.frame.geometry = fixed와 함께 씁니다. track이면 플랫폼이 시각 차만큼 이동해(12 h면 최소 2160 km) 시야 검사에서 거부됩니다.
- Acceptance Criteria:
    Given P0 장면을 P1 소재 모델 band_gray·brdf lambert·V_sky를 쓰지 않는 설정(thermal 절 없음)으로 실행,
    When  P0 실행과 비교하면,
    Then  dn·radiance_ap·진실 레이어가 비트 동일하다.
    Given 열 모델로 구한 면 온도를 temperature_map으로 넘긴 P0 실행과 같은 시각의 P1 실행. 장면은 지면 위 열린 수평 평판 하나(평판 V_sky = 1, 평판 삼각형 변 ≤ max_facet_m이라 세분 없음)이고, 지면은 두 실행 모두 같은 고정 온도 영역,
    When  평판 화소(진실 object_id = 평판, 가장자리 1화소 제외)의 radiance_ap를 비교하면,
    Then  상대 ≤ 1e-9로 같다(결합 경로가 온도를 바꾸지 않음).
    Given 정오와 자정 두 시각의 times_utc, geometry = fixed, 흑색 도장 금속판과 토양 지면,
    When  실행하면,
    Then  각 프레임의 진실 temperature_k가 그 시각 열 모델 출력과 비트 동일하고, 정오 금속판의 밝기온도가 자정보다 높다.
- Tests:
    Unit:        tests/ir/unit/test_p1_radiance.py
    Integration: tests/ir/integration/test_thermal_radiometry_integration.py
    E2E:         tests/ir/e2e/test_diurnal_sequence_e2e.py
- Evidence:
    reports/ir/p1_chain/
    evidence_pack/ir/p1_chain/

---

## Functional Requirements — 3D 도구 연동 (2026-12-14 추가)

### REQ-021 — USD·glTF 모델 적재와 IR 계수 매핑
- ID: REQ-021
- Title: USD와 glTF 모델을 읽고, 파일 안 태그·매핑 파일·config·별칭에서 면마다 소재 id와 부품 조건(고정 온도, 첫 층 두께, 뒷면 조건)을 정한다
- Context: 대상 모델은 여러 3D 도구에서 만들어집니다(Q-10, 2026-12-14 사용자: USD 먼저, 다음 glTF). 3D 파일에는 소재 이름표만 두고 수치는 소재 DB 한 곳에 둡니다(`reports/ir/design/3d_tool_mapping_proposal.md`).
- Inputs:
    scene.objects[].mesh_path: .obj | .usd | .usda | .usdc | .gltf | .glb
    scene.objects[].mapping_path: str(.yaml, 선택), parts(선택, 이름 → 부품 조건)
    부품 조건: {material: str, temperature_k: float(선택, 고정 온도), thickness_m: float(선택, 소재 첫 층 두께 덮어쓰기), back: {type, …}(선택, 소재 뒷면 조건 덮어쓰기)}
    USD 태그(Material prim 또는 Mesh prim): irsim:material(token), irsim:temperatureK, irsim:thicknessM(float), 별칭용 omni:simready:nonvisual:base·coating(token)
    glTF 태그: materials[].extras.irsim, nodes[].extras.irsim = 부품 조건 dict(2026-12-14부터 평면 키 irsim_material 등도, REQ-025)
    매핑 파일: {irmap_version: 1, model: {sha256: str(선택)}, parts: [{match: {material | node: 이름 또는 * 패턴}, 부품 조건}], unmapped ∈ {error, warn_default}(기본 error), default_material}
- Outputs:
    RawMesh(정점 m, z-up 오른손, 면 int32 [F,3], src_poly, part_key str[F], node_path str[F]) → 기존 SceneMesh. 부품 조건이 소재와 다르면 파생 소재 `<소재>@<부품>`을 만들어 쓰고 metadata material_sources에 base와 덮어쓴 값을 남깁니다.
    해석 보고(metadata.mapping): 객체마다 부품별 {출처 ∈ {node_tag, material_tag, mapping, config, alias, default}, 소재, 면적 m²}, 모델·매핑 파일 sha256
- Constraints:
    USD: 단위 metersPerUnit, 위쪽 upAxis를 파일에서 읽어 m·z-up으로 바꿉니다. UsdGeom.Mesh의 월드 변환(기본 시각)을 적용합니다. 부품 키는 결합된 Material prim 경로(GeomSubset 결합 포함)이고 없으면 Mesh prim 경로입니다.
    glTF: 단위 m, 위쪽 +Y(규격 고정). mode 4(TRIANGLES) 원시만 읽고 다른 mode는 SceneError(unsupported_primitive)입니다. 노드 변환(matrix 또는 TRS)을 누적합니다. 부품 키는 소재 이름(없으면 `material[i]`, 소재 없음은 `default`)입니다. 외부 버퍼는 같은 폴더의 상대 경로만, data URI는 base64만 받습니다.
    USD·glTF에서 config의 axes를 주면 ConfigError(conflicting_fields)입니다. scale·자세·위치는 그대로 적용합니다.
    매핑 우선순위(앞이 이김): node 태그 > material 태그 > 매핑 파일(node > material, 정확 > 패턴) > config parts > 별칭 > default_material. 같은 순위에서 둘이 맞으면 ConfigError(ambiguous_mapping)입니다.
    별칭 표는 소재 DB 옆 `aliases` 목록 {simready_base, simready_coating(선택), material}입니다. 별칭으로 정한 부품은 경고 `MATERIAL_FROM_ALIAS`를 남깁니다.
    매핑 파일의 model.sha256이 모델 파일과 다르면 경고 `MAPPING_MODEL_CHANGED`입니다.
    unmapped = error이면 정해지지 않은 부품이 ConfigError(unmapped_part), warn_default이면 default_material로 두고 경고 `UNMAPPED_PARTS_DEFAULTED`(면적 비율)입니다.
    glTF doubleSided 소재나 USD doubleSided 메시가 열 모델로 풀리면(P1) 경고 `DOUBLE_SIDED_SOLVED`입니다(얇은 판은 한쪽만 풀림).
    OBJ 경로와 기존 parts·axes 방식은 그대로이고, OBJ 실행 산출물은 이 REQ 전후로 비트 동일합니다.
- Acceptance Criteria:
    Given 같은 정육면체(한 변 2 m, 부품 2개)를 OBJ, USD(metersPerUnit 0.01, upAxis Y, 부모 Xform 이동 포함), glTF(노드 TRS 포함)로 저장한 세 모델,
    When  장면을 구성하면,
    Then  세 경우의 ENU 꼭짓점이 1e-9 m 안에서 같고, 면별 소재 id와 면적(상대 1e-12)이 같다.
    Given 부품 6개가 각각 node 태그, material 태그, 매핑 파일 node, 매핑 파일 material 패턴, config parts, 별칭으로만 정해지는 모델,
    When  해석하면,
    Then  각 부품의 출처가 그 순위로 기록되고, 상위 출처를 더하면 그 값으로 바뀐다.
    Given 같은 소재에 thickness_m 0.01과 0.04를 준 두 부품(P1),
    When  열 모델을 풀면,
    Then  파생 소재 둘이 생기고 각 면의 열용량이 두께에 비례한다(상대 1e-12).
    Given 모델 하나에 대해 매핑 파일 초안 만들기(init), 점검(check), 미리보기(preview),
    When  초안을 고치지 않고 점검하면,
    Then  태그·별칭이 없는 부품이 모두 unmapped(UNMAPPED)로 나오고 종료 코드가 1이며, 소재를 채우면 0이 되고, 미리보기 면 색이 매핑된 소재의 대역 값과 같다(8비트 아님, float 1e-6).
    Given .gltf의 외부 .bin 또는 USD 하위 층만 바꾼 모델,
    When  모델 해시를 구하면,
    Then  해시가 바뀐다.
    Given 매핑 안 된 부품(unmapped error), 같은 순위 두 규칙, glTF mode 1 원시, USD에서 axes 지정,
    When  장면을 구성하면,
    Then  ConfigError(unmapped_part), ConfigError(ambiguous_mapping), SceneError(unsupported_primitive), ConfigError(conflicting_fields)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_usd_loader.py, tests/ir/unit/test_gltf_loader.py, tests/ir/unit/test_part_mapping.py
    Integration: tests/ir/integration/test_model_formats_integration.py
    E2E:         N/A — 영상은 통합 시험에서 비트 비교
- Evidence:
    reports/ir/interop/
    evidence_pack/ir/interop/

---

### REQ-022 — 면 온도 산출물과 3D 도구로 내보내기
- ID: REQ-022
- Title: 열 모델이 푼 온도를 원본 모델의 면 단위로 모아 쓰고, USD(시간 표본)와 glTF(프레임별 정점 색)로 돌려준다
- Context: 결과를 모델을 만든 3D 도구에서 겹쳐 보면 매핑 오류와 열 분포를 바로 확인할 수 있습니다.
- Inputs:
    output.face_temperature: bool(기본 false, P1만), 실행 산출물 폴더, 원본 모델 파일
- Outputs:
    face_temperature_k.npy float32 [K, F_src](원본 면 순서, 객체를 config 순서로 이음, 퇴화로 뺀 면은 NaN), metadata.face_temperature {객체별 면 수와 시작 위치, 모델 sha256}
    export_usd(run_dir, out_path): 원본 stage를 참조하는 USD 층, 각 Mesh에 primvar irsim:temperatureK(uniform, 면별)와 displayColor를 프레임 시각의 시간 표본으로 기록(timeCode = 프레임 번호, metadata에 UTC)
    export_gltf(run_dir, frame, out_path): 원본 삼각형을 부품(소재)별 원시로 다시 쓴 .glb(월드 좌표, 면마다 정점 분리, COLOR_0 = 면 색, 부동소수 속성 _TEMPERATURE_K = 면 온도, 값 없음 0 K). 원본 노드 구조는 유지하지 않습니다.
- Constraints:
    원본 면 하나의 값은 세분된 열 면들의 면적 가중 평균입니다. 고정 온도 면은 그 값입니다.
    이 배열은 [K, ny, nx] 규칙(REQ-011)의 예외이고, metadata 배열 목록에 sha256과 함께 남깁니다.
    내보내기는 원본 모델 sha256이 metadata와 다르면 ProductError(model_changed)입니다.
    색 눈금은 전 프레임의 최소·최대 온도이고, 눈금을 extras 또는 customData에 남깁니다.
- Acceptance Criteria:
    Given 판 하나(면 2개, max_facet_m로 각각 8개로 세분)의 P1 실행,
    When  face_temperature_k를 쓰면,
    Then  각 원본 면 값이 세분 면 온도의 면적 가중 평균과 상대 1e-6 안에서 같다.
    Given USD·glTF 모델의 P1 실행과 내보내기,
    When  내보낸 파일을 다시 읽으면,
    Then  USD 시간 표본 K개와 glTF 면 색이 face_temperature_k와 일치하고(색은 8비트 양자화 안), 원본 모델이 바뀌었으면 ProductError(model_changed)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_face_temperature.py
    Integration: tests/ir/integration/test_model_export_integration.py
    E2E:         N/A
- Evidence:
    reports/ir/interop/
    evidence_pack/ir/interop/

---

### REQ-023 — 텍스처 소재 맵 (한 면 안의 소재 변화)
- ID: REQ-023
- Title: 부품에 소재 맵 그림과 값→소재 표를 주면, 모델의 UV로 열 면과 영상 표본마다 소재를 정한다
- Context: 위장 무늬처럼 소재가 텍스처로 칠해진 모델이 흔합니다. 면마다 소재 하나로는 무늬의 방사율·흡수율 차이를 표현하지 못합니다(제안서 S4).
- Inputs:
    부품 조건 material_map: {image: str(.png 등, 회색조·팔레트면 값 = 번호, RGB면 값 = "#rrggbb"), lut: {값: 소재 id}}. 표에 없는 값은 그 부품의 material을 씀. image 상대 경로는 선언한 파일(매핑 파일, 모델) 기준, config는 실행 폴더 기준
    UV: OBJ vt(f v/vt), USD primvars:st(vertex, faceVarying, 색인 primvar 포함), glTF TEXCOORD_0(v를 1 − v로 바꿔 아래가 0인 규약으로 통일)
- Outputs:
    SceneMesh.texture: 면별 맵 번호(−1 없음), 면 꼭짓점 UV [F, 3, 2], 맵마다 텍셀 → 소재 색인 배열. material_idx는 면 중심 UV의 소재(열 모델이 씀)
    표본 소재: 객체 표본은 그 점의 무게중심 좌표로 UV를 보간해 텍셀 소재를 씀(복사 계산과 진실 레이어 material_id가 같은 규칙)
- Constraints:
    텍셀은 최근접, 범위 밖 UV는 반복(wrap)입니다. 그림 첫 행이 v = 1입니다.
    P1 세분 뒤의 열 면은 원본 삼각형 안 무게중심 좌표로 UV를 다시 구해 중심 텍셀 소재를 씁니다. 열 면보다 작은 무늬는 열 면 단위로 뭉개지므로 max_facet_m를 무늬 크기보다 작게 둡니다.
    material_map과 thickness_m·back을 한 부품에 함께 주면 ConfigError(conflicting_fields)입니다.
    UV가 없는 면에 material_map 부품이 걸리면 ConfigError(missing_uv)입니다.
    그림 내용은 config 해시와 metadata scene_models에 들어갑니다.
- Acceptance Criteria:
    Given 가로 2텍셀(값 0, 1) 맵을 붙인 판(0 → blackbody, 1 → gray_0p7, 같은 고정 온도, P0),
    When  영상을 만들면,
    Then  판 화소의 진실 소재가 UV 경계선 한쪽은 모두 blackbody, 다른 쪽은 모두 gray_0p7이고 비율이 면적 비와 ±5 % 안이며, 밝기온도가 소재별로 다르다.
    Given 같은 판의 반쪽을 armor_olive(α 0.89), 반쪽을 armor_carc383(α 0.75)로 칠한 P1 정오 실행,
    When  열 모델을 풀면,
    Then  열 면 소재가 반쪽씩 나뉘고 olive 쪽 평균 온도가 2 K 넘게 높다.
    Given UV 없는 모델, 표 값이 소재 DB에 없는 맵, material_map과 thickness_m을 함께 준 부품,
    When  장면을 구성하면,
    Then  ConfigError(missing_uv), ConfigError(unknown_material), ConfigError(conflicting_fields)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_material_map.py
    Integration: tests/ir/integration/test_material_map_integration.py
    E2E:         N/A
- Evidence:
    reports/ir/interop/
    evidence_pack/ir/interop/

---

### REQ-024 — 게임 엔진(Unity·Unreal) 자산 연동
- ID: REQ-024
- Title: Unity·Unreal 원본 자산(FBX 등)을 irsim 모델로 바꾸고, 면 온도 결과를 엔진이 읽는 FBX·glTF로 돌려준다
- Context: Unity와 Unreal 프로젝트의 3D 모델은 대부분 FBX로 관리됩니다. FBX는 공개 사양이 없어 irsim이 직접 읽지 않고, Blender(GPL, 무료)를 백그라운드로 불러 바꿉니다(사용자 요청 2026-12-14).
- Inputs:
    변환: 원본 파일(.fbx, .glb/.gltf, .usd/.usda/.usdc/.usdz, .obj, .blend), keep_lods, keep_collision, scale(> 0), obj_up(Y|Z), Blender 경로(인자 → IRSIM_BLENDER → PATH → Program Files)
    내보내기: 실행 폴더, 엔진(unity | unreal), frame, 출력(.fbx | .glb), object id
- Outputs:
    변환: irsim GLB(m, +Y up, 소재마다 원시, 소재 이름 = 부품 키), 보고 JSON(<출력>.bridge.json: 버린 객체와 이유, 소재 목록, 태그, 삼각형 수, 크기 m, 경고)
    태그: 객체·소재의 사용자 속성 irsim_material, irsim_temperature_k, irsim_thickness_m, irsim_back(유형 이름 또는 JSON), 또는 JSON 문자열 속성 irsim을 glTF extras.irsim(REQ-021 태그)으로 옮김
    내보내기: FBX 또는 GLB. 정점 색 = (T − lo)/(hi − lo)(엔진에서 8비트), UV 맵 irsim_T(U = 온도 K, V = 값 있으면 1)(GLB에서는 TEXCOORD_0). 곁 파일 <출력 이름>.irsim.json(프레임 UTC, 색 눈금, 부호화 설명, 부품 평균 온도)
- Constraints:
    엔진 전용 보조 메시는 기본으로 버립니다: Unreal 충돌 메시 UCX_·UBX_·USP_·UCP_ 접두사, LOD 1 이상(_LOD1 …). FBX의 단위·축 정보는 Blender 읽기가 처리합니다.
    변환 결과 크기가 0.05 m 미만이거나 2 km 넘으면 단위 오류 경고를 남깁니다.
    Unity FBX: m, Y-up, 변환 굽기(bake_space_transform). Unreal FBX: Z-up, 단위·축 변환은 Unreal 가져오기에 맡김.
    결과 GLB(REQ-022)는 면 온도를 부동소수 속성 _TEMPERATURE_K(값 없음 = 0 K)로도 담습니다. 내보내기는 이 값을 씁니다(색은 8비트라 쓰지 않음).
    Blender 없음은 SceneError(tool_missing), Blender 실패는 SceneError(tool_failed)입니다.
    엔진 프로그램 안의 가져오기·셰이더 설정은 범위 밖입니다(엔진 미설치. 안내만 둠).
- Acceptance Criteria:
    Given Unreal(cm, Z-up)·Unity(m, Y-up) 방식 FBX(LOD0·LOD1, UCX_ 충돌 메시, M_<부품> 소재, 사용자 속성 irsim_thickness_m),
    When  변환하면,
    Then  LOD1과 UCX_가 빠지고, 부품별 면적이 원본과 1e-5 m² 안에서 같고, 경계 상자가 원본과 1e-5 m 안이며, 속성이 노드 태그로 들어온다.
    Given 엔진 FBX에서 바꾼 전차 모델과 원본 OBJ의 P1 실행(LW0, 00시·12시),
    When  부품별 면적 가중 평균 온도를 비교하면,
    Then  차이가 0.2 K 안이다(같은 OBJ를 다른 표본 시드로 돌린 차이와 같은 크기).
    Given 변환 모델의 실행 결과,
    When  Unity FBX, Unreal FBX, GLB로 내보내 Blender로 다시 읽으면,
    Then  삼각형 수와 위치(1e-5 m)가 같고, irsim_T의 U가 면 온도와 1e-3 K 안이며, 값 없는 면만 V = 0이다.
    Given 읽을 수 없는 FBX, 실행 뒤 바뀐 모델, Blender 없음,
    When  변환·내보내기를 하면,
    Then  SceneError(tool_failed), ProductError(model_changed), SceneError(tool_missing)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_engine_bridge.py
    Integration: tests/ir/integration/test_engine_bridge_integration.py (Blender 필요, 없으면 건너뜀 — 통과로 세지 않음)
    E2E:         N/A
- Evidence:
    reports/ir/interop/engine_bridge.md
    evidence_pack/ir/engine_bridge/

---

### REQ-025 — Blender에서 IR 소재 태그 붙이기
- ID: REQ-025
- Title: Blender 안에서 객체·소재에 irsim 소재 id와 부품 조건을 목록에서 골라 붙이고, ε·α 색으로 미리 보며, 빠진 곳을 점검하고, irsim이 읽는 파일로 내보낸다
- Context: 모델을 만드는 사람이 매핑 파일을 따로 쓰지 않고 모델링 도구 안에서 소재를 정하게 합니다(제안서 S3 Blender 애드온, 사용자 요청 "3D 모델링에 적용"). FBX를 거쳐 Unity·Unreal로 가도 태그가 남아야 합니다.
- Inputs:
    소재 목록 irsim_materials.json(irsim-map catalog: id, 상태, 모델, 출처, 대역 ε(sw, mw, lw), 태양 흡수율 α, 열 자료 여부, DB 파일 sha256, back 유형 목록)
    Blender 확장 irsim_tags(4.2 이상 확장 형식, 설정에서 목록 경로 지정)
- Outputs:
    객체·소재 사용자 속성 irsim_material(str), irsim_temperature_k(float), irsim_thickness_m(float), irsim_back(유형 이름 또는 매개변수 JSON)
    irsim glTF 읽기(UF-12-02)는 extras의 이 평면 키도 extras.irsim과 같은 태그로 읽음. FBX·.blend는 UF-12-14 변환이 같은 키를 옮김
    미리 보기: 소재의 뷰포트 색 = 대역 ε 또는 α(회색 0 ~ 1), 태그 없음·목록에 없음·값 없음 = 자홍. 원래 색으로 되돌리기
    점검: (메시 객체, 소재 칸)마다 id, 출처(object | material | none), 상태(ok | untagged | unknown)
- Constraints:
    객체 태그가 그 객체 소재의 태그보다 우선합니다(irsim의 node 태그 > material 태그와 같음).
    목록에 없는 id는 고르는 창에서 고를 수 없고, 손으로 넣은 id는 점검에서 unknown입니다. 고정 온도는 150 ~ 2000 K, 두께는 1e-4 ~ 10 m만 받습니다.
    평면 키와 irsim 묶음이 같은 항목을 다른 값으로 주면 ConfigError(conflicting_fields), JSON이 깨지면 ConfigError(parse_error)입니다.
    확장은 bpy를 쓰므로 그 폴더만 GPL-3.0-or-later로 표시합니다.
- Acceptance Criteria:
    Given 소재 목록과 세 육면체(소재 태그, 객체 태그로 덮은 것, 태그 없음),
    When  연산자로 태그를 붙이고 LWIR 미리 보기·점검을 하면,
    Then  색이 목록의 ε(armor_olive 0.95, armor_cover 0.80)와 1e-6 안에서 같고 태그 없는 소재는 자홍이며, 되돌리면 원래 색이고, 점검은 태그 없음과 목록에 없는 id를 찾는다.
    Given 같은 장면을 확장의 GLB 내보내기, Blender FBX, .blend로 저장,
    When  irsim이 읽으면(FBX·.blend는 UF-12-14 변환 뒤),
    Then  세 경우 모두 소재 태그 2개와 노드 태그 2개가 같은 값으로 나온다.
    Given 평면 키가 깨진 JSON이거나 묶음과 충돌하는 extras,
    When  glTF를 읽으면,
    Then  ConfigError(parse_error / conflicting_fields / invalid_choice)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_tag_props.py
    Integration: tests/ir/integration/test_tags_addon_integration.py (Blender 필요, 없으면 건너뜀 — 통과로 세지 않음)
    E2E:         N/A
- Evidence:
    reports/ir/interop/blender_addon.md

---

### REQ-026 — 게임 엔진 장면용 소재와 이름 힌트
- ID: REQ-026
- Title: Unity·Unreal 장면에 흔한 표면 소재를 출처 있는 값으로 소재 DB에 두고, 소재·부품 이름에서 후보 소재를 제안한다
- Context: 소재 DB가 차량·지면 11종뿐이라 엔진 장면의 콘크리트·벽돌·유리·나무·지붕재·금속·식생·물을 매핑할 수 없었습니다(사용자 요청 "언리얼이나 유니티에 사용되는 3D 모델링에 적용").
- Inputs:
    소재 DB 파일 data/materials/irsim_environment.yaml(materials, name_hints: [{pattern, material}])
    매핑 초안(irsim-map init, --no-hints), Blender 확장 Tag from names
- Outputs:
    소재 18종: concrete_wall, concrete_pavement, brick_wall, glass_window, wood_pine, marble, roof_tile_clay, asphalt_shingle, rubber_black, copper_bare, copper_oxidized, steel_galvanized(열 물성 포함), water, snow, grass_green, grass_dry, foliage_deciduous, foliage_conifer(광학만)
    이름 힌트: 대소문자 무시 fnmatch, 처음 맞는 것. 매핑 초안은 힌트로 채운 줄에 "# name hint: check"를 붙임. Blender는 irsim_material이 없는 소재만 채움
- Constraints:
    대역 ε·α는 ECOSTRESS 스펙트럼에서 기존 방법으로 계산합니다. 열 물성은 확인한 자료([ASH] ASHRAE HoF 2005, [LBNL] WINDOW 4)를 우선하고, 확인하지 못한 자료는 등급 B, 가정은 C로 출처 문자열에 적습니다.
    물·눈·풀·나뭇잎은 thermal 절이 없습니다(증발·증산 미모형). 쓰려면 temperature_k가 필요합니다.
    유리 SW는 흡수 + 투과이므로 SWIR 유리창은 물리적이지 않다고 DB 머리말과 출처에 적습니다.
    힌트는 실행 때 소재를 정하지 않습니다. 힌트의 소재 id는 DB에 있어야 합니다(시험으로 확인).
- Acceptance Criteria:
    Given Unreal Starter Content·Unity 자산식 소재 이름 26개,
    When  힌트를 찾으면,
    Then  모두 정해 둔 소재 id가 나오고, 맞는 패턴이 없는 이름은 후보가 없다.
    Given 새 소재 18종,
    When  DB를 읽고 열 소재를 만들면,
    Then  대역 ε가 모두 (0, 1]이고 출처가 있으며, 열 절이 있는 12종은 열 소재로 만들어지고, 광학만인 6종은 정확히 물·눈·풀 2·잎 2다.
    Given 동네 한 블록 장면(LWIR, 00시·12시),
    When  P1 사슬을 돌리면,
    Then  12시에 위를 향한 맨땅·길·지붕이 기온보다 10 K 넘게 뜨겁고, 00시에 방사율 0.85 미만인 강판 지붕·유리가 기온보다 낮다.
- Tests:
    Unit:        tests/ir/unit/test_name_hints.py
    Integration: tests/ir/integration/test_tags_addon_integration.py::test_tag_from_names (Blender 필요)
    E2E:         evidence_pack/ir/environment/env_scene.py (시연, 자동 시험 아님)
- Evidence:
    reports/ir/p1_chain/material_sources_environment.md
    evidence_pack/ir/environment/
    evidence_pack/ir/material_sources/ecostress_bands.json

---

### REQ-027 — 고정 온도가 기온을 따라감
- ID: REQ-027
- Title: 부품·지면 구역·배경의 고정 온도를 "air"(그 시각 기온) 또는 "air+N"/"air-N"(기온 ± N K)으로 줄 수 있다
- Context: 물·눈·풀·잎은 열 모델이 없어 고정 온도가 필요한데, 하루 여러 시각을 한 번에 돌리면 상수는 밤낮을 구별하지 못합니다(REQ-026 시연에서 드러남).
- Inputs:
    temperature_k: float(K) | "air" | "air+N" | "air-N"(|N| ≤ 50 K): config parts·object·region·background, 매핑 파일, 모델 태그(irsim_temperature_k)
- Outputs:
    프레임마다 그 면의 온도 = 날씨 파일의 그 시각 기온 + N(열 모델 단계마다도 같은 규칙, 주변 복사·T_env에 반영). 진실 온도, 면 온도 산출물, 복사가 모두 이 값을 씀
- Constraints:
    날씨가 있는 P1에서만 됩니다. P0에서 air를 주면 ConfigError(conflicting_fields)입니다.
    내부에서는 고정 온도 배열에 AIR_BASE_K(−10000) + N으로 담고 is_air·resolve_air로만 읽습니다(실제 온도와 겹치지 않음).
    "air+"처럼 숫자가 없거나 다른 글자는 ConfigError(type_mismatch), |N| > 50 K는 ConfigError(out_of_range)입니다.
    기온 따라가기는 1차 대용입니다. 햇빛 아래 잎은 기온보다 높고 물은 하루 변화가 작습니다.
- Acceptance Criteria:
    Given "air+3" 나뭇잎 상자와 "air" 잔디 구역이 있는 P1 실행(두 시각, 합성 날씨),
    When  영상을 만들면,
    Then  각 프레임에서 상자 화소의 진실 온도와 면 온도 산출물이 그 시각 기온 + 3 K와 1 mK 안이고, 잔디 화소가 기온과 1 mK 안이며, 두 프레임 값이 1 K 넘게 다르다.
    Given "hot", "air+80", P0의 "air",
    When  config를 검증하고 장면을 구성하면,
    Then  ConfigError(type_mismatch / out_of_range / conflicting_fields)가 난다.
    Given Blender 확장의 Follow air temperature(차이 +2),
    When  온도를 붙이면,
    Then  사용자 속성이 "air+2"가 되고 매핑·태그 읽기가 같은 값으로 받는다.
- Tests:
    Unit:        tests/ir/unit/test_air_temperature.py
    Integration: tests/ir/integration/test_air_temperature_integration.py, tests/ir/integration/test_tags_addon_integration.py (Blender)
    E2E:         N/A
- Evidence:
    evidence_pack/ir/environment/ (풀·잎이 air)
    reports/ir/p1_chain/material_sources_environment.md

---

### REQ-028 — 인계 자산으로 장면 배치
- ID: REQ-028
- Title: 인계 자산 폴더(assets/<id>/export/<id>.glb + asset.json)의 자산을 배치 파일대로 놓고(고정 위치·회전, 다각형 안 무작위 흩뿌리기) 실행 config를 만든다
- Context: Blender 인계 자산은 하나씩 만들어집니다. config의 scene.objects로 여러 자산을 놓을 수는 있지만, 손으로 위치를 적으면 자산끼리 겹치는지 알 수 없고 나무 수십 그루를 흩뿌릴 방법이 없었습니다.
- Inputs:
    배치 파일(YAML·JSON): assets_root(인계 프로젝트 폴더, 배치 파일 기준 상대 경로 가능), place: [{asset, id?, at_m: [x, y], yaw_deg?}] 또는 [{asset, id?, scatter: {polygon_m, count, seed, min_gap_m?, yaw_deg?: 수 | "random"}}]
    기본 config(YAML·JSON, 선택): 장면·센서·날씨 등. 배치한 자산을 scene.objects 뒤에 붙임
    자산 asset.json의 dimensions_m {x, y, z}(원점 = 바닥 가운데, 인계 규칙)
- Outputs:
    config dict(·YAML 파일): scene.objects에 {id, mesh_path(절대 경로), position_m [x, y, 0], yaw_deg}
    배치 보고: 자산별 위치·회전·발자국 꼭짓점, 흩뿌리기 시도 수, 경고
- Constraints:
    발자국은 dimensions_m의 x·y 직사각형을 yaw만큼 돌린 것입니다. 두 발자국이 min_gap_m(기본 0) 안으로 가까우면 겹침입니다.
    흩뿌리기는 seed로 정해지는 거부 표집(numpy default_rng)입니다. 발자국 전체가 다각형 안이고 다른 모든 발자국과 겹치지 않아야 하며, count × 200번 안에 다 놓지 못하면 오류입니다.
    고정 배치끼리 겹치면 오류입니다(흩뿌리기는 고정 배치를 피합니다). id는 config 전체에서 하나여야 합니다.
    기본 config에 thermal.ground_extent_m가 있고 발자국이 그 밖으로 나가면 경고 LAYOUT_OUTSIDE_GROUND를 남기고, --fit-ground를 주면 모든 발자국 + 5 m를 덮도록 넓힙니다.
    지형 높이는 다루지 않습니다(z = 0, 평평한 땅).
- Acceptance Criteria:
    Given 고정 주택 2채와 다각형 안 침엽수 10그루 흩뿌리기(seed 7, 간격 0.5 m),
    When  배치를 두 번 만들면,
    Then  두 결과가 같고, 모든 나무 발자국이 다각형 안이며, 어떤 두 발자국도 0.5 m 안으로 가깝지 않고(고정 주택끼리는 0 m), 만든 config가 검증을 통과한다.
    Given 발자국이 겹치는 고정 주택 2채,
    When  배치를 만들면,
    Then  ConfigError(conflicting_fields)가 두 id를 적어 난다.
    Given 다각형에 다 들어갈 수 없는 수의 흩뿌리기, 없는 자산, dimensions_m이 없는 asset.json, 겹치는 id,
    When  배치를 만들면,
    Then  각각 ConfigError(out_of_range / source_unreadable / missing_required / conflicting_fields)가 난다.
    Given 발자국이 기본 config의 땅 범위를 벗어나는 배치,
    When  배치를 만들면,
    Then  경고 LAYOUT_OUTSIDE_GROUND가 나고, --fit-ground면 땅 범위가 모든 발자국 + 5 m를 덮는다.
- Tests:
    Unit:        tests/ir/unit/test_layout.py
    Integration: tests/ir/integration/test_layout_integration.py (배치 → P1 실행)
    E2E:         evidence_pack/ir/layout/village.py (시연, 자동 시험 아님)
- Evidence:
    evidence_pack/ir/layout/
    reports/ir/interop/layout.md

---

### REQ-029 — 창유리 투과(SWIR·MWIR)
- ID: REQ-029
- Title: 소재에 대역 투과율 τ를 주면 그 면을 판으로 보고, 판 뒤의 장면을 τ만큼 비춰 보이며 햇빛도 τ만큼 통과시킨다
- Context: 유리는 0.3 ~ 2.7 µm 빛을 통과시킵니다. 지금까지 irsim은 모든 면을 불투명으로 다뤄 SWIR 영상의 창(차량 앞유리, 집 창)이 안을 비추지 않았고, 인계 문서 세 곳에 한계로 적혀 있었습니다.
- Inputs:
    소재 DB band_gray 기록의 transmittance: {sw?, mw?, lw?} ∈ [0, 1](없는 대역은 0). 이때 sw·mw·lw는 흡수율이고 ε + τ ≤ 1
    장면 면마다 소재(면 소재가 이번 실행 대역에서 τ > 0이면 판)
- Outputs:
    화소 복사휘도: 판 앞면 L_g + τ·(판 뒤 표면의 복사휘도), 같은 광선의 대기 τ_v·L_path 한 번
    진실 레이어: 판 화소는 판(소재·객체·거리·온도·sunlit)
    실행 진단 glass_samples, 경고 BACK_FACES_THROUGH_GLASS
- Constraints:
    반사율은 ρ = 1 − ε − τ입니다(투과 없는 소재는 τ = 0으로 이전과 같음). band_gray가 아닌 소재에 transmittance가 있으면 ConfigError(conflicting_fields)입니다.
    판 뒤 표면이 받는 직달 햇빛은 태양 쪽에서 그 점을 가리는 판 소재의 τ를 곱한 값입니다. 판은 불투명 그림자를 만들지 않습니다.
    판 하나만 봅니다(A19). 열 모델은 바꾸지 않습니다: 판은 일사 가림·하늘 조망에서 여전히 불투명합니다.
    투과하는 소재가 없으면 렌더링·복사 결과가 이전과 같습니다.
- Acceptance Criteria:
    Given MW에서 ε 0.25·τ 0.5인 300 K 판이 ε 0.9인 350 K 판을 덮은 밤 장면(대기 없음),
    When  렌더링하고 복사휘도를 계산하면,
    Then  판 안 표본의 복사휘도가 ε_g·B̄(300) + τ·ε_b·B̄(350)과 상대 1e-9 안에서 같고, 그 화소의 진실 소재·객체·온도가 판이다.
    Given 같은 장면의 SW 정오,
    When  렌더링하면,
    Then  판 아래 판 표본 모두 sunlit = 1이고, 태양 쪽 광선이 판을 지나는 표본의 햇빛 계수가 τ(0.7), 나머지는 1이며(경계 어긋남 ≤ 2 %), 중앙 표본이 해석식과 상대 1e-9 안에서 같다.
    Given 대역 투과와 표본 복사휘도가 τ_v·L_path가 있는 대기를 지날 때,
    When  두 층을 합성하면,
    Then  결과가 분광식 τ_v·(L_g + τ·L_b) + L_path의 대역 적분과 상대 1e-12 안에서 같다.
    Given 유리 지붕을 단 속 빈 콘크리트 상자를 P1·SW로 실행하면,
    When  카메라가 지붕 너머 내부를 보면,
    Then  경고 BACK_FACES_THROUGH_GLASS가 나고 FACES_SEEN_FROM_BEHIND는 나지 않는다.
    Given ε + τ > 1, 음수 τ, 모르는 대역 키, band_gray 아닌 모델의 transmittance,
    When  소재를 만들면,
    Then  각각 ConfigError(out_of_range / out_of_range / unknown_key / conflicting_fields)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_glass_transmission.py
    Integration: tests/ir/integration/test_glass_integration.py (밤·낮 해석 대조, 실행 전체, CPU·GPU 같음, 속 빈 집 경고)
    E2E:         evidence_pack/ir/glass/ (6 mm 유리 대역 값 계산)
- Evidence:
    evidence_pack/ir/glass/glass_bands.py, glass_bands.json
    reports/ir/p1_chain/glass_transmission.md

---

### REQ-030 — 유리를 지난 햇빛의 열 효과(P1)
- ID: REQ-030
- Title: 소재 thermal 절의 태양 투과율 τ_s만큼 햇빛이 판을 지나 그 뒤의 면을 데운다
- Context: REQ-029로 영상에서는 유리 너머가 보이지만, 열 모델에서는 유리가 햇빛을 완전히 막아 유리 안의 면(차 안, 온실 바닥)이 햇빛을 받지 않은 온도였습니다.
- Inputs:
    소재 thermal 절의 solar_transmittance ∈ [0, 1](없으면 0), solar_absorptivity + solar_transmittance ≤ 1
    glass_window: 0.775(LBNL CLEAR 6MM 태양광 투과율)
- Outputs:
    면별 일사 비율 lit [N_f]: 판이 가린 표본점은 τ_s만큼 셈
    단파 하늘 조망 V_sky,sw [N_f]: 산란 햇빛(DHI)의 가중, 판은 τ_s만큼 통과
    장파 하늘 조망 V_sky는 그대로(유리는 장파에 불투명)
- Constraints:
    표본점마다 불투명 면이 태양 쪽에 있으면 0, 아니면 그쪽 판마다 τ_s를 곱한 값의 평균이 lit입니다(판 뒤의 판은 REQ-033 이후).
    판이 없으면 열 계산 결과가 이전과 같습니다. 판 안의 공기는 풀지 않습니다(A19).
- Acceptance Criteria:
    Given 불투명 띠가 일부를 덮은 두 판(τ 0.8, 0.5)과 그 아래 지면 셀, 천정의 태양,
    When  판을 지나는 일사 비율을 구하면,
    Then  각 셀이 표본점마다 0(불투명 아래)·τ(판만 위)·1(열림)의 평균과 1e-6 안에서 같고, CPU·GPU가 같다.
    Given 콘크리트 판 위 6 × 6 × 3 m 유리 상자를 정오에 P1로 실행할 때,
    When  유리가 햇빛을 통과시키는 경우(0.775)와 막는 경우를 비교하면,
    Then  유리 안 콘크리트가 5 K 이상 따뜻하고 유리 지붕 온도는 1 K 안에서 같다.
    Given solar_absorptivity + solar_transmittance > 1 또는 음수,
    When  소재를 만들면,
    Then  ConfigError(out_of_range)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_pane_visibility.py
    Integration: tests/ir/integration/test_glass_integration.py::test_sun_through_glass_warms_the_floor_inside
    E2E:         evidence_pack/ir/glass/greenhouse_thermal.py (하루 시연)
- Evidence:
    evidence_pack/ir/glass/greenhouse_thermal.json
    reports/ir/p1_chain/glass_transmission.md

---

### REQ-031 — 닫힌 공간의 공기(P1)
- ID: REQ-031
- Title: thermal.enclosures에 적은 물체 안의 공기를 하나의 온도로 풀어, 안쪽 면이 그 공기와 열을 주고받는다
- Context: REQ-030으로 유리를 지난 햇빛이 실내 면을 데우지만, 실내 면은 바깥 기온과 바람으로 식었습니다. 닫힌 온실이나 차 안처럼 데워진 공기가 갇히는 효과가 없었습니다.
- Inputs:
    thermal.enclosures: [{object: <scene.objects id>, air_changes_per_hour ≥ 0 (필수), h_inside_wm2k ∈ (0, 50] (기본 2.5, ISO 6946 수평 대류)}], 기본 []
    물체 메시: 바깥을 향한 면, 바닥이 없으면 땅(z = 0)이 닫음
- Outputs:
    안쪽 면의 대류: 앞면이 안에 있는 면은 h_inside와 공기 온도 T_a(바람 무관), 뒷면이 convective이고 안을 향하면 뒤쪽 온도 t_k 대신 T_a
    메타데이터 thermal.enclosures.<id>: volume_m3, air_changes_per_hour, inside_fronts, inward_backs, air_k [K]
- Constraints:
    안 = 점에서 위로 쏜 선이 물체 삼각형과 홀수 번 만남. 부피 V = Σ z̄ n_z A (> 0, 아니면 ConfigError enclosure_not_closed).
    공기 노드: ρc V dT_a/dt = Σ hA (T_s − T_a) + ρc V (ACH/3600)(T_out − T_a), ρc = 1.2 × 1005 J/(m³·K), 면 온도를 새 값으로 둔 후진 오일러. 면은 한 걸음 전의 T_a를 씁니다(A20).
    여러 공간 안에 있는 면은 가장 작은 공간에 속합니다. 안쪽 앞면의 하늘 아닌 장파는 공간을 마주한 면의 복사 전도 가중 평균 온도 T_mrt(한 걸음 전)와 주고받고, 안을 향한 convective 뒷면은 대류 몫만 공기와, 복사 몫은 T_mrt와 주고받습니다(A20).
    땅에 놓인 바닥 밑 지면 셀은 공기와 마주하지 않습니다. 마주한 면이 없으면 ENCLOSURE_NO_SURFACES, 바닥 없이 떠 있으면 ENCLOSURE_OPEN_ABOVE_GROUND 경고입니다.
    enclosures가 비면 열 계산 결과가 이전과 같습니다.
- Acceptance Criteria:
    Given 땅 위의 바닥 없는 6 × 6 × 3 m 상자 껍질과 0.5 m 지면 격자,
    When  공간을 찾으면,
    Then  지붕 아래 지면 셀 144개가 안쪽 앞면이고, 껍질의 앞면은 바깥, 뒷면은 안이며, 부피가 108 m³이다.
    Given 100 m³ 공간, 320 K로 고정한 면(ΣhA 200 W/K), 시간당 0.5회, 바깥 300 K,
    When  공기를 계속 진행하면,
    Then  (200·320 + G_v·300)/(200 + G_v)에 1e-9 안에서 수렴한다.
    Given 콘크리트 판 위 6 × 6 × 3 m 유리 껍질을 정오에 P1로 실행할 때,
    When  유리 껍질을 공간(시간당 1회)으로 둔 경우와 두지 않은 경우를 비교하면,
    Then  공기가 바깥보다 3 K 이상 따뜻하고, 콘크리트는 3 K, 유리 지붕은 1 K 이상 따뜻하며, CPU·GPU 면 온도가 1e-4 K 안에서 같다.
    Given 장면에 없는 물체, 두 번 적은 물체, 안쪽을 향한 껍질, air_changes_per_hour 누락,
    When  실행하면,
    Then  ConfigError(unknown_object, duplicate_enclosure, enclosure_not_closed, missing_required)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_enclosure.py
    Integration: tests/ir/integration/test_enclosure_integration.py
    E2E:         evidence_pack/ir/glass/greenhouse_air.py (하루 시연)
- Evidence:
    evidence_pack/ir/glass/greenhouse_air.json
    reports/ir/p1_chain/glass_transmission.md

---

### REQ-032 — 판 뒤의 판(영상)
- ID: REQ-032
- Title: 시선과 햇빛이 여러 장의 판을 지날 때 판마다 보이고 판마다 τ만큼 줄어든다
- Context: REQ-029는 첫 판만 보았습니다. 온실의 지붕 너머 먼 벽, 차의 앞유리 너머 뒷유리는 감쇠 없이 지나가, 시연 그림에서 두 판이 겹치는 띠가 오히려 밝았습니다.
- Inputs:
    render.max_glass_layers: int ∈ [1, 16], 기본 4
- Outputs:
    GlassLayer.behind: 그 뒤의 판 층(GlassLayer | None), mask는 앞 판 mask의 부분집합
    sun_factor: 태양 쪽으로 지나는 판마다 τ를 곱한 값
    진단 glass_deeper_samples, glass_layers_truncated, 경고 GLASS_LAYERS_TRUNCATED
- Constraints:
    판 층 k는 판만의 래스터에서 층 k−1보다 시선으로 max(1 mm, z·2⁻²⁰) 이상 먼 조각만 남겨 구합니다(깊이 벗기기). 태양 쪽은 τ가 같은 판끼리 그림자 지도를 같은 방법(1 mm + 2⁻²⁰|q| 간격)으로 벗기고, 한 장씩 만들어 쓰고 버립니다. 판이 점을 가리는지는 텍셀의 판 평면까지 점에서 잰 거리(> 0.5 mm)로 정합니다. 태양을 등진 점은 계수 1입니다.
    잘림은 시선(glass_layers_truncated)과 햇빛(glass_sun_layers_truncated) 모두 셉니다.
    합성은 뒤에서부터 L ← L_k + τ_k·(L − L_path)입니다. 진실 레이어는 첫 판입니다. max_glass_layers = 1이면 REQ-029와 같습니다.
    열 모델의 판 가림은 REQ-033에서 같은 규칙(판마다 τ)으로 바꿨습니다.
- Acceptance Criteria:
    Given 350 K 판(ε 0.9) 위 판 A(ε 0.25, τ 0.5, 300 K)와 그 위 판 B(ε 0.3, τ 0.4, 310 K)를 밤에 MW로 볼 때,
    When  렌더링·합성하면,
    Then  가운데 표본이 ε_B·B̄(310) + τ_B·(ε_A·B̄(300) + τ_A·ε·B̄(350))와 1e-9 안에서 같고, max_glass_layers = 1이면 A가 빠지며 잘림이 세어진다.
    Given 같은 τ(0.7)의 두 판을 정오에 SW로 볼 때,
    When  렌더링하면,
    Then  햇빛이 두 판을 지나는 판 표본의 sun_factor가 0.49, 한 판이면 0.7, 없으면 1이다(모서리 어긋남 ≤ 2 %). CPU·GPU의 판 층과 sun_factor가 같다.
    Given render.max_glass_layers가 0 또는 17,
    When  config를 검사하면,
    Then  ConfigError(out_of_range)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_rasterizer.py::test_rasterize_below_peels_layers, ::test_rasterize_below_gpu_matches_cpu, tests/ir/unit/test_shadow_map.py::test_shadow_map_below_peels_toward_the_sun
    Integration: tests/ir/integration/test_glass_layers_integration.py
    E2E:         evidence_pack/ir/glass/greenhouse.py (SWIR 시연, 다시 실행)
- Evidence:
    evidence_pack/ir/glass/greenhouse.json, greenhouse_swir.png
    reports/ir/p1_chain/glass_transmission.md

---

### REQ-033 — 판 뒤의 판(열 모델)
- ID: REQ-033
- Title: 열 모델의 햇빛이 지나는 판마다 τ_s만큼 줄어든다
- Context: REQ-030의 판 가림은 τ가 같은 판 무리에서 한 번만 τ를 주어, 복층 유리나 온실 너머의 땅이 받는 햇빛이 많게 나왔습니다. 영상(REQ-032)과 규칙이 달랐습니다.
- Inputs:
    소재 thermal 절의 solar_transmittance(REQ-030), 서로 다른 값 ≤ 8
- Outputs:
    면별 일사 비율 lit [N_f]과 단파 하늘 조망 V_sky,sw [N_f]: 표본점마다 불투명 면이 앞이면 0, 아니면 Π_g τ_g^(n_g)의 평균
- Constraints:
    판 수 n_g는 정수로 세고 곱은 무리 순서대로, 면 값은 표본 순서대로 더합니다. 그래서 CPU·GPU가 비트 단위로 같습니다.
    한 방향의 질의는 판 무리 수와 무관하게 한 번입니다(이전에는 무리 수 + 1번).
    판이 겹치지 않으면 결과가 REQ-030과 같습니다(합의 반올림 차이만).
- Acceptance Criteria:
    Given τ 0.8·0.8·0.5인 판 셋이 일부 겹치고 그 위에 불투명 띠가 있는 장면과 천정의 태양,
    When  지면 셀의 일사 비율을 구하면,
    Then  각 셀이 표본점마다 0(띠 아래) 또는 위에 있는 판 τ의 곱(0.8, 0.64, 0.32, 1)의 평균과 1e-12 안에서 같고, GPU가 CPU와 비트 단위로 같다.
    Given 콘크리트 판 위 glass_window 지붕 한 장 또는 두 장(z 3, 3.1)을 정오에 P1로 실행할 때,
    When  면 온도를 비교하면,
    Then  두 장 아래 콘크리트가 1.5 K 이상 차갑고, 지붕 밖 콘크리트는 0.05 K 안에서 같다.
    Given 서로 다른 τ_s가 9개 이상,
    When  판 가림을 만들면,
    Then  RenderError(too_many_pane_groups)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_pane_visibility.py
    Integration: tests/ir/integration/test_glass_layers_integration.py::test_double_glazing_dims_the_sun_in_the_thermal_model
    E2E:         evidence_pack/ir/glass/greenhouse_air.py (다시 실행)
- Evidence:
    evidence_pack/ir/glass/greenhouse_air.json
    reports/ir/p1_chain/glass_transmission.md

---

### REQ-034 — 판의 입사각 의존 투과·반사(영상)
- ID: REQ-034
- Title: 대역 굴절률이 있는 판은 보는 각도와 햇빛 입사각에 따라 투과가 줄고 반사가 는다
- Context: REQ-029의 τ는 수직 입사 값이라, 비스듬히 보는 차 앞유리나 높은 해가 비스듬히 비추는 수직 창도 같은 τ로 계산했습니다. 6 mm 유리의 SW τ는 60°에서 0.60, 75°에서 약 0.42로 줄고 반사는 0.06에서 0.12, 0.31로 늘어납니다.
- Inputs:
    band_gray 소재의 선택 refractive_index {sw, mw, lw} ∈ (1, 4], 이번 대역 τ > 0일 때만 씀
    glass_window: sw 1.510, mw 1.456(Rubin 1985 n 식의 대역 평균)
- Outputs:
    EmissivityModel.transmittance(cos θ) [N], emissivity(cos θ)가 각도를 따름(소재는 회색 등방 아님 → P1 복사)
    판 합성의 τ = τ(θ_v), 반사 ρ = 1 − ε(θ) − τ(θ), 판 너머 햇빛 계수의 τ = 가린 판 면의 τ(θ_i)
- Constraints:
    slab_angular: s·p 편광 Fresnel 두 면, 비간섭 다중 반사, 내부 통과 t0^(1/cos θ_t)(t0은 τ0에서 풂). R은 R0 + (1 − R0)(R_m(θ) − R_m(0))/(1 − R_m(0))로 맞춰 θ = 0에서 ε0·τ0가 정확합니다.
    반사는 Lambert로 퍼뜨립니다. 열 모델의 태양 투과율 τ_s는 수직 입사 값 그대로입니다(A19).
- Acceptance Criteria:
    Given 흡수 없는 판(ε0 0, τ0 = 2n/(n² + 1), n 1.5),
    When  τ(θ)를 0 ~ 89°에서 구하면,
    Then  s·p 평균 (1 − r)/(1 + r)과 1e-12 안에서 같다.
    Given glass_window의 SW 값(ε0 0.239, τ0 0.698, n 1.51),
    When  τ(60°)를 구하면,
    Then  0.600 ± 0.002이다(파장별 판 계산 0.5998, glass_angles.json, 0 ~ 85°에서 τ 차 ≤ 0.001).
    Given 각도 의존 판(MW τ0 0.5) 너머 350 K 판을 밤에 약 45°로 볼 때,
    When  합성하면,
    Then  ε(θ)·B̄(300) + τ(θ)·0.9·B̄(350)과 1e-9 안에서 같고 τ(θ) < τ0이며, 정오의 판 아래 햇빛 계수는 τ(θ_i)이다.
    Given refractive_index가 (1, 4] 밖이거나 매핑이 아니거나 band_gray가 아닌 소재,
    When  소재를 만들면,
    Then  ConfigError(out_of_range, type_mismatch, conflicting_fields)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_glass_transmission.py
    Integration: tests/ir/integration/test_glass_layers_integration.py::test_angle_dependent_pane_composite_at_night, ::test_sun_through_an_angle_dependent_pane
    E2E:         evidence_pack/ir/glass/greenhouse.py (SWIR 시연, 다시 실행), evidence_pack/ir/glass/glass_angles.py
- Evidence:
    evidence_pack/ir/glass/glass_angles.json, greenhouse.json, greenhouse_swir.png
    reports/ir/p1_chain/glass_transmission.md

---

### REQ-035 — 열 모델의 태양 투과율 입사각 의존(P1)
- ID: REQ-035
- Title: 열 소재에 굴절률이 있는 판은 햇빛 입사각에 따라 태양 투과율이 줄어든다
- Context: REQ-034는 영상만 바꿨고 열 모델의 τ_s는 수직 입사 값이었습니다. 6 mm 유리의 τ_s는 60°에서 0.683, 75°에서 0.481로 줄고, 하늘 산란광의 반구 평균은 0.70입니다(수직 0.775).
- Inputs:
    소재 thermal 절의 선택 refractive_index ∈ (1, 4], solar_transmittance > 0일 때만 씀; glass_window 1.52
- Outputs:
    PaneVisibility.fraction(w): 표본점마다 불투명 면이 앞이면 0, 아니면 앞에 있는 판 면 f마다 τ_s,f(|n_f·w|)의 곱의 평균
- Constraints:
    τ_s(θ) = slab_angular(n, α_s, τ_s, cos θ)의 τ입니다(REQ-034와 같은 판 모델). 직달 햇빛과 단파 하늘 조망 모두 같은 질의를 씁니다.
    각도 의존 판이 있으면 CPU·GPU 차는 1e-13 안이고(곱 순서), 없으면 비트 단위로 같습니다. α_s는 각도와 무관합니다.
- Acceptance Criteria:
    Given τ 0.8·0.8·0.5인 판 셋이 겹치고 τ_s(θ)를 판 모델(n 1.52)로 주며 햇빛이 천정에서 50°일 때,
    When  지면 셀의 일사 비율을 구하면,
    Then  표본점마다 0(띠) 또는 햇빛이 지나는 판의 τ(50°) 곱의 평균과 1e-12 안에서 같고, GPU는 1e-13 안이다.
    Given 콘크리트 판 위 glass_window 껍질을 오후(16:30)에 P1로 실행할 때,
    When  열 굴절률이 있는 경우와 없는 경우를 비교하면,
    Then  판 아래 콘크리트가 0.15 K 이상 차갑고 유리 껍질은 0.05 K 안에서 같다.
    Given refractive_index가 (1, 4] 밖이거나 수가 아니면,
    When  열 소재를 만들면,
    Then  ConfigError(out_of_range, type_mismatch)가 난다.
- Tests:
    Unit:        tests/ir/unit/test_pane_visibility.py
    Integration: tests/ir/integration/test_solar_angle_integration.py
    E2E:         evidence_pack/ir/glass/greenhouse_air.py (다시 실행)
- Evidence:
    evidence_pack/ir/glass/greenhouse_air.json
    reports/ir/p1_chain/glass_transmission.md

---

### REQ-036 — 유리의 거울 반사(햇빛 반짝임)
- ID: REQ-036
- Title: glass_window는 Fresnel 반사율 전부를 좁은 엽으로 반사해, 거울 조건에서 햇빛이 번쩍인다
- Context: REQ-034까지 유리 반사는 Lambert로 퍼져, 차 앞유리·창의 햇빛 반짝임이 나오지 않았습니다. SWIR·MWIR 영상에서 가장 밝은 특징입니다.
- Inputs:
    glass_window infrared brdf {model: lobe, specular_fraction 1.0, lobe_width_deg 0.5}(REQ-013 엽 모델, 가정)
- Outputs:
    판 표본의 f_r = ρ(θ_i)·D(ψ)/N(θ_i), ρ(θ_i) = 1 − ε(θ_i) − τ(θ_i)(REQ-034)
- Constraints:
    코드 변경 없음(소재 값). 엽 정규화 표는 0.5 ~ 2° 엽에서 적분값과 1e-9 안입니다. 하늘·환경 반사는 ρ(θ_r)로 이전과 같습니다.
- Acceptance Criteria:
    Given 법선이 해와 카메라를 이등분하는 유리판(SW ε0 0.239, τ0 0.698, n 1.51, 엽 0.5°)과 3° 기운 판을 정오 SW로 볼 때,
    When  렌더링하면,
    Then  각 화소가 독립 계산(엽 + Fresnel 판 + 판 너머 땅)과 0.1 % 안에서 같고, 거울 화소는 Lambert 판의 100배 넘게, 기운 판은 Lambert 판보다 어둡다.
    Given 소재 DB,
    When  glass_window를 읽으면,
    Then  엽 BRDF(1.0, 0.5°)와 가정을 밝힌 출처가 있다.
- Tests:
    Unit:        N/A (코드 변경 없음, 엽 모델 단위 시험은 REQ-013)
    Integration: tests/ir/integration/test_glass_glint_integration.py
    E2E:         evidence_pack/ir/glass/glass_glint.py
- Evidence:
    evidence_pack/ir/glass/glass_glint.json, glass_glint_swir.png
    reports/ir/p1_chain/glass_transmission.md

---

### REQ-037 — 배치 도구에서 실내 공기 지정, 공간 부품 선택
- ID: REQ-037
- Title: 배치 항목의 enclosure가 놓인 물체마다 thermal.enclosures가 되고, 공간은 고른 부품으로만 이룬다
- Context: 배치 도구(REQ-028)가 만든 물체 id를 사용자가 config에서 다시 찾아 적어야 했고, 본보기 주택처럼 같은 물체에 현관 차양 같은 열린 판이 있으면 부피·안 판정이 틀렸습니다(차양 아래 땅이 실내로 잡힘).
- Inputs:
    배치 항목(고정·흩뿌리기)의 선택 enclosure {air_changes_per_hour (필수), h_inside_wm2k?, parts?}
    thermal.enclosures[i].parts: 선택 부품 이름 목록(자산의 재질 슬롯 이름, 예: M_Walls)
    asset.json의 선택 enclosure_parts: 배치 항목 enclosure에 parts가 없으면 이 목록을 씀
- Outputs:
    config thermal.enclosures += [{object: 놓인 id, …}](흩뿌리기는 사본마다), 기본 config에 thermal 절이 없으면 배치 보고 경고 LAYOUT_ENCLOSURE_WITHOUT_THERMAL
    공간 부피·안 판정은 parts의 면만 씀(없으면 물체 전체)
- Constraints:
    부품 이름이 물체에 없으면 ConfigError(unknown_part). 배치 항목 enclosure의 모르는 키·rate 누락은 ConfigError.
- Acceptance Criteria:
    Given 땅 위 4 × 4 × 3 m 닫힌 상자('walls')와 같은 물체의 차양 판('canopy'),
    When  parts ['walls']로 공간을 찾으면,
    Then  부피가 48 m³이고 차양 아래 지면 셀은 실내가 아니며, 부품을 안 고르면 차양이 부피에 2.45 × 면적을 더하고 그 아래 셀이 실내가 된다.
    Given 고정 배치 하나와 흩뿌리기 셋에 enclosure를 준 배치,
    When  P1 기본 config에 배치하면,
    Then  thermal.enclosures에 놓인 id마다 항목이 붙고 config 검사를 통과하며, P0 기본 config면 경고와 함께 빠진다. parts가 없으면 asset.json의 enclosure_parts를 쓰고, 그 값이 비었거나 목록이 아니면 ConfigError(type_mismatch)이다.
    Given 4 × 3 × 3 m 상자 자산을 enclosure와 함께 배치해 P1로 실행할 때,
    When  끝나면,
    Then  메타데이터에 그 id의 공간이 36 m³로 있다.
- Tests:
    Unit:        tests/ir/unit/test_layout.py::test_layout_enclosures_become_thermal_enclosures, ::test_asset_enclosure_parts_fill_in_missing_parts, tests/ir/unit/test_enclosure.py::test_enclosure_parts_leave_out_a_canopy
    Integration: tests/ir/integration/test_layout_integration.py::test_layout_enclosure_reaches_the_thermal_report
    E2E:         N/A (시연: evidence_pack/ir/layout/village.py, 인계 키트 주택 넷에 enclosure)
- Evidence:
    reports/ir/interop/layout.md
    evidence_pack/ir/layout/village.json

### REQ-038 — 예열 부족을 부품별로 알리고 필요한 예열을 어림
- ID: REQ-038
- Title: 수렴 경고가 덜 가라앉은 면을 물체/부품 이름별로 묶어 알리고, 0.1 K 아래로 들어갈 예열 시간을 어림한다
- Context: 시연마다 THERMAL_NOT_CONVERGED가 났지만(마을 0.278 K, 온실 0.55 K) 면 수와 최대 차만 있어 어느 물체 때문인지, 예열을 얼마나 늘려야 하는지 알 수 없었습니다.
- Inputs:
    예열 탐침(초기 + 10 K 사본)과 본 해의 표면 온도 차 |d|를 두 번 읽음: 첫 프레임 시각 t_b, 그보다 하루의 정수 배 앞이며 t_0와 t_b의 가운데에 가장 가까운 시각 t_a(둘 사이가 이틀보다 짧으면 그 가운데). 시각 원점 t_0는 예열 시작, REQ-039의 리셋이 있으면 마지막 리셋 시각
    면 이름: 물체 면 "<물체>/<부품>"(노출 뒷면은 앞면과 층 열 하나를 같이 써서 앞면 이름), 지면 셀 "ground", 먼 지면 "far ground". 탐침은 풀이 열의 앞 표면 온도를 비교함
- Outputs:
    report.unconverged: [{group, facets, max_k, spinup_needed_h}] (max_k 큰 순서, |d_b| > 0.1 K인 면만), report.spinup_needed_h(묶음 최댓값, 하나라도 어림이 없으면 None)
    경고 THERMAL_NOT_CONVERGED 본문: "<n> facets, max difference <x> K; <묶음 다섯까지> (<k> K)…; a spin-up of about <h> h would bring them under 0.1 K"(REQ-040부터 차는 시작 오차로 키운 값이고 "max remaining start error"로 적음)
- Constraints:
    꼬리는 d ∝ t^(−p), p = ln(d_a/d_b)/ln(t_b/t_a)로 맞춤: 깊은 땅으로 스미는 열은 t^(−1/2)로 줄고, 지수 꼬리는 길게(안전 쪽으로) 어림됨. 면마다 필요한 예열 t_b·(d_b/0.1)^(1/p)의 묶음 최댓값을 시간으로 올림. 줄지 않은 면(p ≤ 0)이나 첫 읽기가 없으면 어림 없음(None). 수렴한 실행은 report에 unconverged를 두지 않음.
- Acceptance Criteria:
    Given t^(−1/2)로 줄어드는 차(1일에 0.6 K)와 시정수 2일의 지수로 줄어드는 차, t_a = 3일, t_b = 7일,
    When  어림하면,
    Then  t^(−1/2)는 정확히 36일(864 h)이고, 지수는 참값(2일·ln 100 = 221 h) 이상 그 3배 이하이며, 0.1 K 아래인 면의 묶음은 없다.
    Given 4 × 1 m 콘크리트 판(concrete_pavement)을 예열 24 h로 P1 실행할 때,
    When  끝나면,
    Then  경고와 report.unconverged에 "plate/slab" 2면과 "ground"가 있고, spinup_needed_h로 다시 실행하면 경고 없이 init_sensitivity_k ≤ 0.1 K이다.
- Tests:
    Unit:        tests/ir/unit/test_thermal_conduction.py::test_not_converged_report_groups_facets_and_estimates_the_spinup, ::test_facet_labels_name_object_parts_backs_and_ground, ::test_spinup_estimate_of_a_barely_shrinking_tail_is_none_without_overflow_warnings
    Integration: tests/ir/integration/test_thermal_solver_integration.py::test_not_converged_warning_names_the_parts_and_a_spinup_that_converges
    E2E:         N/A (시연: evidence_pack/ir/layout/village.json, evidence_pack/ir/glass/greenhouse_air.json)
- Evidence:
    reports/ir/p1_chain/spinup_convergence.md

### REQ-039 — 예열 중 깊은 층의 평균 분포를 정상 분포로 바꿈
- ID: REQ-039
- Title: 예열 앞 절반의 하루마다, 단열·고정 뒷면 층 열의 하루 평균 분포를 정상 분포로 바꾸고 하루 출렁임은 남긴다
- Context: 모든 절점이 예열 시작 시각의 기온에서 출발해, 땅과 축열 바닥은 수백 ~ 수천 시간 예열이 필요했습니다(REQ-038 어림: 마을 1606 h, 유리 온실 안 4326 h). 날씨 자료는 10일뿐입니다.
- Inputs:
    thermal.mean_reset: bool (기본 true)
    예열 길이 tf0, 하루 = 86400 s, D = floor(tf0 / 하루), 리셋 수 n = floor(D / 2)
- Outputs:
    k = 1 … n일 끝(예열 시작부터 k일)에 단열·고정 온도 뒷면 층 열마다 x_j ← x_j − x̄_j + s_j. x̄_j는 그 하루 동안 절점 j의 평균, s_j는 정상 분포: 단열이면 x̄_0(표면 하루 평균)으로 균일, 고정이면 x̄_0에서 뒷면 온도까지 열저항에 따라 직선. 대류·노출 뒷면 열은 그대로
    탐침 사본도 자기 하루 평균으로 같게 바꿈. report.mean_resets = n
    REQ-038의 두 읽기와 꼬리 맞춤의 시각 원점은 마지막 리셋 시각 t_c = n일(리셋이 없으면 예열 시작)
- Constraints:
    주기 정상 상태의 시간 평균은 층 안에서 정상 전도 분포라는 성질에 기댐. 리셋은 한 단계의 에너지 수지 밖이라 energy_residual_rel에 들지 않음. 리셋 수를 앞 절반으로 둔 것은 뒤 절반에서 REQ-038의 감소를 읽기 위해서임. 어림이 예열의 ESTIMATE_MAX_X(100)배를 넘으면 어림 없음(None).
- Acceptance Criteria:
    Given 단열 뒷면 열, 고정 뒷면(280 K) 열, 대류 뒷면 열의 하루 표본,
    When  리셋하면,
    Then  단열 열의 평균은 표면 평균으로 균일, 고정 열의 평균은 열저항에 따른 직선이고, 마지막 표본의 출렁임은 그대로이며, 대류 열은 바뀌지 않는다.
    Given 콘크리트 판과 흙 지면의 P1 장면, 예열 96 h,
    When  리셋 있이·없이 실행하고 리셋 없는 720 h 예열과 비교하면,
    Then  리셋 있는 실행은 리셋 2번, 경고 없음, init_sensitivity_k가 리셋 없는 실행의 0.2배 미만이고, 720 h 영상과의 최대 밝기온도 차가 리셋 없는 실행의 0.7배 미만이다.
    Given 같은 작은 장면을 CPU와 GPU로 48 h 예열할 때,
    When  리셋을 켜면,
    Then  두 백엔드의 프레임 온도가 1e-4 K 안에서 같고 둘 다 리셋 1번이며, 리셋이 결과를 0.01 K 넘게 바꾼다.
- Tests:
    Unit:        tests/ir/unit/test_thermal_conduction.py::test_mean_reset_replaces_the_day_mean_profile_and_keeps_the_swing, tests/ir/unit/test_thermal_gpu.py::test_run_thermal_gpu_matches_cpu
    Integration: tests/ir/integration/test_thermal_solver_integration.py::test_mean_reset_converges_a_short_spinup_towards_a_long_one
    E2E:         N/A (시연: evidence_pack/ir/thermal_spinup/mean_reset.py, greenhouse_air.json, village.json)
- Evidence:
    reports/ir/p1_chain/spinup_convergence.md
    evidence_pack/ir/thermal_spinup/mean_reset.json

### REQ-040 — 탐침의 공기 노드와 시작 오차로 키운 수렴 판정
- ID: REQ-040
- Title: 탐침 사본이 자기 공간 공기를 갖고, 수렴 판정은 탐침 차를 실제 시작 오차의 크기로 키워서 한다
- Context: REQ-039 뒤 유리 온실(예열 168 h)은 경고가 없었지만 긴 예열 기준보다 안 바닥이 0.28 K 낮았습니다. 탐침은 공기 노드를 본 해와 같이 써서 바닥·공기가 함께 데워지는 몫을 못 보았고(탐침 차 0.022 K), 탐침의 10 K 시작 오차는 그 바닥의 실제 시작 오차(기온 대 평형, 약 35 K)보다 작았습니다.
- Inputs:
    thermal.enclosures가 있을 때 탐침 사본의 공간 공기 노드(시작 T_air + 10 K), 탐침 힘은 그 공기와 탐침의 T_mrt로 덮어씀
    첫 프레임 앞 하루(예열이 하루보다 짧으면 예열 전체)의 표면·공기 평균 m, 시작 온도 T_0(예열 시작 시각 기온)
- Outputs:
    비교 값: 풀이 열의 앞 표면과 공간 공기 노드("<공간> (air)" 묶음)
    report.init_sensitivity_k = 탐침 차 d의 최댓값(그대로), report.start_memory_k = max(d·max(1, |m − T_0| / 10 K))
    경고 THERMAL_NOT_CONVERGED와 REQ-038의 묶음·어림은 d·max(1, |m − T_0| / 10 K)로 판정(> 0.1 K), 본문 "<n> facets, max remaining start error <x> K (probe <y> K for a 10 K start offset); …"
- Constraints:
    배율은 1 아래로 내려가지 않아 판정이 REQ-039보다 느슨해지지 않음. m은 아직 덜 가라앉은 값이라 실제 시작 오차를 작게 잡을 수 있음(시연에서 실제 차의 0.5 ~ 0.9배).
- Acceptance Criteria:
    Given 표면 하루 평균 290·310·325 K와 공기 평균 305 K, 시작 290 K,
    When  배율을 구하면,
    Then  1, 2, 3.5, 1.5이고 표본이 없으면 모두 1이다.
    Given 유리 껍질 공간과 콘크리트 판의 P1 장면, 예열 24 h,
    When  실행하면,
    Then  경고와 report.unconverged에 "glasshouse (air)"와 "slab/slab"이 있고 start_memory_k ≥ init_sensitivity_k > 0.1 K이다. 예열 96 h(리셋 2번)이면 판의 남은 시작 오차가 탐침 차의 1.5배를 넘는다.
    Given 같은 장면을 CPU와 GPU로,
    When  실행하면,
    Then  init_sensitivity_k와 start_memory_k가 1e-6 K 안에서 같고 미수렴 묶음이 같다.
- Tests:
    Unit:        tests/ir/unit/test_thermal_conduction.py::test_start_scale_grows_with_the_start_error_and_never_shrinks
    Integration: tests/ir/integration/test_enclosure_integration.py::test_probe_has_its_own_air_and_the_start_error_sizes_the_warning, ::test_enclosed_air_cpu_gpu_identical
    E2E:         N/A (시연: evidence_pack/ir/thermal_spinup/mean_reset.json, greenhouse_air.json)
- Evidence:
    reports/ir/p1_chain/spinup_convergence.md

### REQ-041 — 균질 대기 하늘에 날씨의 산란 햇빛(DHI)
- ID: REQ-041
- Title: atmosphere.homogeneous.diffuse_sun = weather이면 프레임 시각 날씨 DHI를 태양 스펙트럼 모양으로 하늘 조도에 더해, 그늘이 산란 햇빛을 반사한다
- Context: homogeneous 대기의 하늘 조도 E_sky는 기온 흑체 복사뿐이라 SWIR에서 그늘이 거의 0(검정)이었습니다(일주기 시연 보고서의 한계). 열 모델은 이미 날씨의 DHI를 씁니다.
- Inputs:
    atmosphere.homogeneous.diffuse_sun ∈ {none, weather}(기본 none), weather이면 thermal.weather_path의 dhi_wm2를 프레임 시각에 선형 보간
- Outputs:
    E_sky(λ) += DHI · π·B_λ(λ, 5772 K) / (σ·5772⁴)(태양이 위에 있을 때, 전 태양 스펙트럼 적분이 DHI), 반사는 기존 하늘 항 ρ·E_sky/π·V_sky를 그대로 씀
    메타데이터 atmosphere_source에 diffuse_sun: weather와 프레임별 dhi_wm2
- Constraints:
    모양이 회색(직달과 같음)이라, 맑은 하늘의 실제 산란광(더 파람)보다 SWIR·MWIR 몫을 크게 잡음. 직달은 여전히 대기 모델(대기 꼭대기 햇빛 × τ_s)이라 그늘/햇빛 비가 날씨의 DHI/DNI와 정확히 같지 않음. table 대기는 표의 sky_irradiance를 그대로 씀. weather인데 thermal.weather_path가 없으면 ConfigError(missing_required).
- Acceptance Criteria:
    Given SW 격자, DHI 120 W/m²(낮)과 0(밤),
    When  diffuse_sun = weather로 대기 상태를 만들면,
    Then  E_sky의 증가가 120·πB(5772 K)/(σ·5772⁴)와 1e-12 상대 안에서 같고, 0.1 ~ 100 µm 적분이 120 W/m²의 0.2 % 안이며, 밤과 기본(none)은 더하지 않는다.
    Given SW0, 15시(현지) 10 m 기둥 그림자가 진 흙 지면,
    When  diffuse_sun none과 weather로 실행하면,
    Then  none의 그늘 복사휘도 중앙값은 햇빛 받는 흙의 1 % 미만이고, weather의 그늘/햇빛 비는 0.3·DHI/(DNI + DHI)보다 크고 1.5·DHI/DNI보다 작다.
- Tests:
    Unit:        tests/ir/unit/test_atmosphere_models.py::test_homogeneous_diffuse_sun_from_weather_dhi
    Integration: tests/ir/integration/test_atmosphere_radiometry_integration.py::test_diffuse_sun_lights_the_swir_shadow
    E2E:         N/A (시연: evidence_pack/ir/p1_chain/diurnal_demo/)
- Evidence:
    reports/ir/p1_chain/diurnal_demo.md

### REQ-042 — 균질 대기 소광계수가 프레임 시각 습도를 따름
- ID: REQ-042
- Title: atmosphere.homogeneous.humidity_source = weather이면 프레임 시각 날씨의 절대습도로 소광계수의 수증기 몫을 바꿔, 시선 경로와 하늘이 그 시각의 습도를 쓴다
- Context: 균질 대기의 β는 그날 평균 습도 하나로 만든 표라 하루 내내 같았습니다. 그래서 LWIR 하늘의 천정 방사율이 밤(습함)에도 오후(건조)에도 0.37이었습니다(reports/ir/p1_chain/sky_sensitivity.md). 열 모델은 이미 시간별 날씨를 씁니다.
- Inputs:
    atmosphere.homogeneous.humidity_source ∈ {none, weather}(선택, 없으면 none)
    atmosphere.homogeneous.water_extinction_per_km: float ∈ [0, 10] 또는 {lambda_um[], value[]}, 수증기 1 g/m³당 소광계수 1/km(weather일 때 필수)
    atmosphere.homogeneous.reference_humidity_gm3: float ∈ (0, 60] g/m³, extinction_per_km을 만든 습도(weather일 때 필수)
    thermal.weather_path의 q_gkg(비습 g/kg, [0, 40])·p_kpa(기압 kPa, [50, 110])·t_air_k를 프레임 시각에 선형 보간
- Outputs:
    ρ_w = 216.7·e/T, e = p·q/(0.622 + 0.378·q)(hPa, q는 kg/kg), β_frame(λ) = max(0, β_ref(λ) + k_w(λ)·(ρ_w − ρ_ref)). 이 β가 그 프레임의 τ_v, L_path, τ_s, E_sky에 모두 쓰임
    메타데이터 atmosphere_source에 humidity_source: weather, 프레임별 humidity_gm3, reference_humidity_gm3, water_extinction_per_m
- Constraints:
    β를 습도에 대해 선형으로 바꿉니다. LWIR 수증기 표(Passman–Larmore)는 원래 수증기량에 선형이고, SWIR·MWIR(Leckner형)은 기준 습도에서 선형화한 값입니다. 수증기 연속 흡수(습도²에 비례)는 더하지 않습니다. 표의 10–10.5 µm 흡수가 그날 습도의 연속 흡수 식(NASA TP 1357 식 10–11) 값과 같은 크기여서 이미 들어 있는 것으로 보고, 더하면 두 번 세기 때문입니다. 다른 기체와 에어로졸 몫은 그대로입니다. 두 키를 humidity_source = weather 없이 주면 ConfigError(conflicting_fields), weather인데 둘 중 하나나 thermal.weather_path가 없으면 ConfigError(missing_required), 날씨 파일에 q_gkg·p_kpa 열이 없으면 실행 때 ConfigError(thermal.weather_path, missing_required). 표가 센서 격자를 덮지 않으면 ConfigError(table_coverage). 주지 않으면 이전과 같고 config 해시도 같습니다.
- Acceptance Criteria:
    Given T 300 K, q 10 g/kg, p 100 kPa,
    When  절대습도를 구하면,
    Then  216.7·e/T(e = 10·p·q/(0.622 + 0.378·q))와 1e-12 상대 안에서 같고 11.54 ± 0.01 g/m³이다.
    Given LW 격자, β_ref 2e-4 /m, k_w 1.0e-5–1.4e-5 /m/(g/m³), ρ_ref 12 g/m³,
    When  프레임 습도 12, 18 g/m³로 대기 상태를 만들면,
    Then  12는 humidity_source 없는 상태와 비트 단위로 같고, 18은 β_ref + 6·k_w로 만든 상태와 1e-12 상대 안에서 같으며 E_sky가 크고 τ_v가 작다. β_ref − k_w·ρ_ref < 0이면 β = 0(E_sky 0, τ_v 1)이다.
    Given LW P1 장면, 밤(03시)이 오후(15시)보다 3 g/m³ 넘게 습한 날씨, ρ_ref = 밤 프레임 습도,
    When  humidity_source = weather로 실행하면,
    Then  밤 프레임은 humidity_source 없는 실행과 비트 단위로 같고, 오후 프레임은 그 프레임의 β로 고정한 실행과 1e-9 상대 안에서 같으며, q_gkg 열이 없는 날씨는 ConfigError다.
- Tests:
    Unit:        tests/ir/unit/test_atmosphere_models.py::test_absolute_humidity_from_weather_columns
    Unit:        tests/ir/unit/test_atmosphere_models.py::test_homogeneous_beta_follows_weather_humidity
    Unit:        tests/ir/unit/test_ir_config_validation.py::test_humidity_source_rules
    Integration: tests/ir/integration/test_atmosphere_radiometry_integration.py::test_extinction_follows_weather_humidity
    E2E:         N/A (시연: evidence_pack/ir/p1_chain/diurnal_demo/)
- Evidence:
    reports/ir/p1_chain/sky_sensitivity.md
    reports/ir/p1_chain/diurnal_demo.md

---

### REQ-043 — 고루 섞인 기체(CO₂)의 따로 둔 고도 척도
- ID: REQ-043
- Title: atmosphere.homogeneous.mixed_extinction_per_km를 주면 그 소광계수를 고유 고도 척도 mixed_scale_height_m(기본 8000 m)로 따로 쌓아 시선·태양·하늘 경로의 광학 두께에 더한다
- Context: 균질 대기는 모든 기체를 수증기의 2 km 척도로 쌓아 CO₂ 기둥이 실제의 약 1/4이었습니다. Idso 천정 방사율과의 차를 나눠 보니, LWIR 센서 대역(8–12 µm)에서 뚜렷이 모자란 것이 이 CO₂ 기둥(천정 방사율 약 0.02)이었습니다(reports/ir/p1_chain/sky_sensitivity.md, "Idso와의 차 나누기"). CO₂는 고루 섞여 있어서 그 기둥이 공기의 기압 척도(288 K에서 약 8.4 km)를 따릅니다.
- Inputs:
    atmosphere.homogeneous.mixed_extinction_per_km: float ∈ [0, 100] 또는 {lambda_um[], value[]}, 지면에서 고루 섞인 기체의 소광계수 1/km(선택). extinction_per_km에는 이 몫을 넣지 않습니다
    atmosphere.homogeneous.mixed_scale_height_m: float > 0 m(선택, 없으면 8000, mixed_extinction_per_km이 있을 때만)
- Outputs:
    col_v = β·H_s·(1 − e^{−h/H_s}) + β_m·H_m·(1 − e^{−h/H_m}), col = β·H_s + β_m·H_m. τ_v = exp(−col_v/cos θ_v), L_path = (1 − τ_v)·B(T_air), τ_s = exp(−col/cos θ_s), E_sky = π·(1 − exp(−1.66·col))·B(T_air)(+ REQ-041 산란 햇빛)
    메타데이터 atmosphere_source에 mixed_extinction_per_m, mixed_scale_height_m
- Constraints:
    흡수를 CO₂ 양에 비례로 봅니다(약한 선 한계). 높이에 따라 압력이 낮아져 선이 좁아지는 효과는 넣지 않아서, 강한 띠(12.5–13 µm, 15 µm 띠의 날개)의 기둥은 윗값입니다. 습도 몫(REQ-042)은 β만 바꾸고 β_m은 그대로입니다. 두 경로가 같은 T_air의 등온층이라는 근사는 그대로입니다. mixed_scale_height_m만 주면 ConfigError(conflicting_fields), 범위 밖이면 ConfigError(out_of_range), 표가 센서 격자를 덮지 않으면 ConfigError(table_coverage). 주지 않으면 이전과 같고 config 해시도 같습니다.
- Acceptance Criteria:
    Given LW 격자, β 2e-4 /m, β_m 0–1e-4 /m(파장 선형), h 3000 m, T_air 290 K, 태양 천정각 30°,
    When  mixed_extinction_per_km만 주고(H_m 기본) 대기 상태를 만들면,
    Then  τ_v, L_path, τ_s, E_sky가 위 식과 1e-12 상대 안에서 같고, source의 mixed_scale_height_m이 8000이며, β_m > 0인 파장에서 E_sky가 mixed 없는 상태보다 크다. H_m = H_s이면 β + β_m 하나로 만든 상태와 1e-12 상대 안에서 같고, 습도 몫이 β를 0으로 만들어도 E_sky = π·(1 − exp(−1.66·β_m·H_m))·B다.
    Given 균질 대기 설정,
    When  mixed_scale_height_m만 주거나, mixed_extinction_per_km < 0이거나, mixed_scale_height_m = 0이면,
    Then  각각 ConfigError(conflicting_fields), ConfigError(out_of_range), ConfigError(out_of_range)이고, 두 키 없이는 정규화된 설정에 mixed 키가 없다.
    Given LW P1 장면, extinction_per_km 0.3,
    When  0.2와 mixed 0.1(mixed_scale_height_m = scale_height_m)로 나눠 실행하면,
    Then  영상이 나누지 않은 실행과 1e-9 상대 안에서 같고, 기본 8 km로 실행하면 영상이 달라지며 메타데이터에 두 mixed 값이 적힌다.
- Tests:
    Unit:        tests/ir/unit/test_atmosphere_models.py::test_homogeneous_mixed_gas_scale_height
    Unit:        tests/ir/unit/test_ir_config_validation.py::test_mixed_gas_rules
    Integration: tests/ir/integration/test_atmosphere_radiometry_integration.py::test_mixed_gas_scale_height_run
    E2E:         N/A (시연: evidence_pack/ir/p1_chain/diurnal_demo/, LW0의 CO₂를 8 km로)
- Evidence:
    reports/ir/p1_chain/sky_sensitivity.md
    reports/ir/p1_chain/diurnal_demo.md

---

### REQ-044 — 균질 대기 하늘의 구름 몫
- ID: REQ-044
- Title: atmosphere.homogeneous.clouds = weather이면 프레임 시각 날씨의 구름양으로 구름층 하나의 복사를 하늘 조도에 더한다
- Context: homogeneous 대기는 맑은 하늘만 만들고, 열 모델이 받는 하늘 장파(날씨의 POWER all-sky)에는 구름이 들어 있습니다. 같은 날씨의 구름을 창 대역 하늘에 넣어 보니, 저방사 도료의 18시 대비가 1.4–2.1 K 바뀌었습니다(reports/ir/p1_chain/sky_uncertainty.md "구름"). 날씨 자료에 구름양(cloud_pct)이 있습니다.
- Inputs:
    atmosphere.homogeneous.clouds ∈ {none, weather}(선택, 없으면 none)
    atmosphere.homogeneous.cloud_temperature_offset_k: float ∈ [0, 80] K(선택, 없으면 11, clouds = weather일 때만)
    atmosphere.homogeneous.cloud_emissivity: float ∈ (0, 1](선택, 없으면 1, clouds = weather일 때만)
    thermal.weather_path의 cloud_pct(구름양 %, [0, 100])를 프레임 시각에 선형 보간, c = cloud_pct/100
- Outputs:
    E_sky에 π·c·ε_c·exp(−1.66·col)·B(T_air − ΔT_c)를 더함. col은 하늘에 쓰는 전층 광학 두께(REQ-043 몫 포함), ΔT_c = cloud_temperature_offset_k, ε_c = cloud_emissivity. τ_v, L_path, τ_s는 그대로
    메타데이터 atmosphere_source에 clouds: weather, 프레임별 cloud_fraction, cloud_temperature_offset_k, cloud_emissivity
- Constraints:
    Kimball, Idso & Aase 1982를 Flerchinger 외 2009가 줄인 꼴입니다. 구름은 한 층이고, 그 아래 맑은 공기를 지나 하늘에 더해집니다. 구름은 센서보다 높다고 봅니다(시선 경로에 넣지 않음). 직달 햇빛(τ_s)은 구름을 모르는 그대로이고, 열 모델은 날씨의 일사를 씁니다. 구름 높이와 방사율은 날씨 자료에 없어 설정값입니다(권운 같은 얇은 구름은 ε_c 약 0.5). 두 설정 키를 clouds = weather 없이 주면 ConfigError(conflicting_fields), weather인데 thermal.weather_path가 없으면 ConfigError(missing_required), 날씨 파일에 cloud_pct 열이 없으면 실행 때 ConfigError(thermal.weather_path, missing_required), 범위 밖이면 ConfigError(out_of_range). 주지 않으면 이전과 같고 config 해시도 같습니다.
- Acceptance Criteria:
    Given LW 격자, β 2e-4 /m, β_m 0–1e-4 /m, T_air 290 K, 프레임 구름양 0.3과 0,
    When  clouds = weather로 대기 상태를 만들면,
    Then  구름양 0.3 프레임의 E_sky가 구름 없는 상태 + π·0.3·exp(−1.66·col)·B(279 K)와 1e-12 상대 안에서 같고, τ_v·L_path·τ_s와 구름양 0 프레임의 E_sky는 구름 없는 상태와 비트 단위로 같다. ε_c 0.5, ΔT_c 30 K이면 더해지는 몫이 π·0.15·exp(−1.66·col)·B(260 K)이다.
    Given 균질 대기 설정,
    When  cloud_emissivity만 주거나, clouds = weather인데 weather_path가 없거나, cloud_emissivity가 0 또는 1.2이거나, cloud_temperature_offset_k < 0이면,
    Then  각각 ConfigError(conflicting_fields), ConfigError(missing_required), ConfigError(out_of_range), ConfigError(out_of_range)이고, clouds 없이는 정규화된 설정에 구름 키가 없다.
    Given LW P1 장면, 밤(03시) 구름양 0 %, 오후(15시) 40 %인 날씨,
    When  clouds = weather로 실행하면,
    Then  밤 프레임은 clouds 없는 실행과 비트 단위로 같고, 오후 프레임은 모든 화소에서 같거나 밝으며 메타데이터의 cloud_fraction이 [0, 0.4]이고, cloud_pct 열이 없는 날씨는 ConfigError다.
- Tests:
    Unit:        tests/ir/unit/test_atmosphere_models.py::test_homogeneous_cloud_term
    Unit:        tests/ir/unit/test_ir_config_validation.py::test_cloud_rules
    Integration: tests/ir/integration/test_atmosphere_radiometry_integration.py::test_sky_takes_weather_clouds
    E2E:         N/A (시연 대조: evidence_pack/ir/sky_sensitivity/run_cloud_sky.py의 kimball 경우와 같은 결과)
- Evidence:
    reports/ir/p1_chain/sky_uncertainty.md
    reports/ir/p1_chain/thermal_sky_lw.md

---

## Non-Functional Requirements

### REQ-017 — 사슬 방사·기하 정확도 (Accuracy)
- ID: REQ-017
- Title: 장면에서 DN 앞 신호까지 전 사슬이 흑체 평판의 온도와 투영 기하를 허용치 안에서 재현한다
- Context: 단계별 시험만으로는 단계 사이의 단위·규약 오류(sr, μm, π, F/# 정의)를 놓칠 수 있습니다. 해석 진실로 끝에서 끝까지 확인합니다.
- Inputs:
    GEOM-IR0, SENSSET, 시야를 채우는 흑체 지면(ε = 1) T ∈ {250, 300, 400} K, 대기 none, τ_o = 1, optics_emission 끔, cos4 끔, 잡음·FPN 끔
- Outputs:
    signal_ideal에서 역산한 밝기온도, 투영 오차
- Constraints:
    역산은 평가 모듈(IF-10)의 독립 구현으로 합니다. signal_ideal → 초점면 조도 → 센서 입구 대역량 → 플랑크 역산 순서입니다.
- Acceptance Criteria:
    Given 위 입력, SENSSET 세 센서,
    When  실행하고 중앙 100 × 100 화소의 signal_ideal에서 밝기온도를 역산하면,
    Then  |T_b − T| ≤ 0.01 K이다.
    Given 지면 위 표적 9개(30 K 더 뜨거운 정사각, 한 변 = 그 센서 응시점 GSD 큰 성분의 3배, 영상 전역에 분포), s = 8, 해석 MTF가 알려진 광학,
    When  각 표적 응답의 배경 차감 질량 중심을 구하면,
    Then  해석 투영 위치 대비 ≤ 0.1 화소이다.
- Tests:
    Unit:        N/A — 사슬 전체 판정
    Integration: N/A
    E2E:         tests/ir/e2e/test_chain_radiometric_accuracy_e2e.py
- Evidence:
    reports/ir/accuracy/
    evidence_pack/ir/accuracy/

---

### REQ-018 — 재현성과 CPU/GPU 등가 (Reliability)
- ID: REQ-018
- Title: 같은 config·seed의 실행은 비트 단위로 재현되고, GPU 경로는 CPU 경로와 허용 오차 안에서 같다
- Context: 탐지 알고리즘 비교와 회귀 확인에는 재현성이 필요합니다. 가속 경로가 물리 결과를 바꾸지 않아야 합니다.
- Inputs:
    유효 config, run.seed: int ≥ 0, run.backend ∈ {auto, cpu, gpu}
- Outputs:
    산출물 해시, 등가 비교 보고
- Constraints:
    난수는 호스트 `numpy.random.Generator(PCG64)`에서만 뽑습니다. SeedSequence(seed).spawn(2) → (noise, fpn)이고, noise는 다시 프레임 수만큼 spawn합니다.
    GPU 장치 난수는 쓰지 않습니다.
    열 면 표본점은 thermal.sample_seed(기본 0)에서 뽑고 run.seed와 독립입니다. 그래서 seed만 다른 실행의 signal_ideal이 같습니다.
- Acceptance Criteria:
    Given 같은 config·seed로 CPU 두 번 실행,
    When  산출물 sha256을 비교하면,
    Then  모든 배열이 같다.
    Given 같은 config·seed의 CPU 실행과 GPU 실행(CUDA 장치 응답 시),
    When  비교하면,
    Then  radiance_ap·signal_ideal이 상대 ≤ 1e-6으로 같고, dn이 ±1 DN 안이며, ±1 DN 차이가 있는 화소 비율이 ≤ 1e-4이다.
    Given seed만 다른 두 실행,
    When  dn을 비교하면,
    Then  잡음 패턴이 다르고(상관 계수 < 0.05), signal_ideal은 비트 동일하다.
- Tests:
    Unit:        tests/ir/unit/test_ir_rng_streams.py
    Integration: tests/ir/integration/test_ir_gpu_equivalence_integration.py
    E2E:         tests/ir/e2e/test_ir_reproducibility_e2e.py
- Evidence:
    reports/ir/reproducibility/
    evidence_pack/ir/reproducibility/

---

### REQ-019 — 처리 성능 (Performance)
- ID: REQ-019
- Title: 기준 장면의 프레임 생성과 열 모델 실행이 정해진 시간·메모리 상한 안에 끝난다
- Context: 일주기 영상열과 다수 장면 생성에서 실행 시간이 활용 범위를 정합니다. 상한은 사용자가 정했습니다(Q-06, 2026-12-18 제안값 수락). 측정값은 reports/ir/performance/benchmark.md에 있습니다.
- Inputs:
    기준 장면(Q-06: 640 × 512, s = 4, 삼각형 10⁵개, 분광 201점, P1 면 10⁵개 × 층 20개 × 48 h 예열 + 프레임 24장(geometry = fixed)). irsim.scenarios.benchmark_config가 만들며, 층 20개는 절점 20개 열(bench_slab20)입니다.
- Outputs:
    benchmark.json: 단계별 벽시계 시간, 피크 메모리(호스트 RSS, GPU 풀), 하드웨어 사양(CPU, 논리 코어, RAM, GPU 이름·메모리), 사용한 백엔드, 판정
- Constraints:
    호스트 피크 메모리 ≤ 8 GB(A17, 8 × 2³⁰ 바이트로 판정)입니다. 측정은 워밍업 1회 뒤 5회 반복의 중앙값입니다. 다만 P1 CPU는 한 번에 20분이 넘어 워밍업 없이 1회 잽니다.
    "P1 열 모델"은 단계 prepare(장면 준비 + 열 모델: 예열, 프레임 구간 적분, 시작 온도 탐침)입니다. 24프레임의 영상 계산은 넣지 않습니다.
- Acceptance Criteria:
    Given 기준 장면(Q-06),
    When  벤치마크를 실행하면,
    Then  P0 1프레임 GPU ≤ 5 s, CPU 8코어 ≤ 120 s, P1 열 모델(prepare) CPU 8코어 ≤ 10 min이고, 모든 경우의 피크 메모리 ≤ 8 GB이며, benchmark.json의 pass가 true이다.
- Tests:
    Unit:        tests/ir/unit/test_benchmark_scene.py (기준 장면 OBJ·설정·절점 20개 열이 Q-06과 같은지, 하드웨어 기록, 상한 판정)
    Integration: N/A
    E2E:         tests/ir/e2e/test_ir_benchmark_e2e.py
- Evidence:
    reports/ir/performance/
    evidence_pack/ir/performance/

---

### REQ-020 — 물리 추적성 (Maintainability)
- ID: REQ-020
- Title: 모든 산출물에 쓰인 모델 식·가정·자료 출처·검증 상태를 metadata에 기록해, 영상 값이 어디서 왔는지 추적할 수 있게 한다
- Context: 소재 값과 대기 표의 출처가 섞이면 결과를 해석할 수 없습니다. RADAR REQ-025와 같은 원칙입니다.
- Inputs:
    실행 중 호출된 모듈의 가정 ID(A#), 소재 record(source, status), 대기 source, 태양 스펙트럼 source, 열 모델 파라미터
- Outputs:
    metadata.json의 model_assumptions: [{module, assumptions[A#], equation}], material_sources: {id: {source, status}}, atmosphere_source, solar_spectrum_source
- Constraints:
    실제로 호출된 모듈만 기록합니다(설정만 있고 쓰이지 않은 모델은 기록하지 않음).
    status = unvalidated 소재가 하나라도 쓰이면 경고 `UNVALIDATED_MATERIAL`(소재 id 목록)을 남깁니다.
- Acceptance Criteria:
    Given P0 실행(대기 table, 소재 2종 중 1종 unvalidated)과 P1 실행,
    When  metadata.json을 읽으면,
    Then  model_assumptions의 module 집합이 시나리오별 기대 목록(시험 고정값으로 적어 둔 P0 table 실행용·P1 실행용 목록)과 정확히 같고(P0 실행에 열 모델 항목 없음), material_sources가 쓰인 소재만 담으며, 경고 `UNVALIDATED_MATERIAL`이 unvalidated 소재 id를 담는다.
- Tests:
    Unit:        tests/ir/unit/test_ir_traceability.py
    Integration: tests/ir/integration/test_ir_products_integration.py
    E2E:         N/A
- Evidence:
    reports/ir/traceability/
    evidence_pack/ir/traceability/
