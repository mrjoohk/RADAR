# IF Decomposition — IR 센서 모의기 (irsim) P0·P1

> 입력: `rd/ir/if_list.md`(IF-01 ~ IF-11). ID 범위는 이 폴더 전용입니다.
> 검증 책임(Verification Owner): `UF-local` = 단독 기능 시험, `guard-rail + IF-chain` = 조립 노드(입력 방어 시험만 두고 동작은 IF 사슬 시험), `IF-acceptance` = IF 범위에서만 판정. uf.md의 Ownership 값 `guard-rail+chain`은 여기의 `guard-rail + IF-chain`과 같은 뜻입니다(두 검사 도구의 표기 차이).
> (P1) 표시 UF는 thermal 절이나 P1 소재 모델이 있을 때만 호출됩니다(D-IR8).
> 모듈 배치(제안): `src/irsim/{config, scene, geometry, render, thermal, atmosphere, radiometry, sensor, products, evaluation, runner}/`.

## IF-01: 시나리오 config 검증과 파생량 산출

Input:  config (dict | Path)
Output: validated (ValidatedIrConfig), config_hash (str)

[→ sequential]

├── UF-01-01: load_ir_config
│     Input:  config → Output: raw_config (dict, 깊은 복사)
│     Note: radarsim load_config_source 재사용, RadarSimError → irsim ConfigError
│     Verification Owner: UF-local
│
├── UF-01-02: normalize_ir_config          [depends on UF-01-01]
│     Input:  raw_config, IrConfigSchema → Output: normalized (Mapping[str, IrConfigValue])
│     Note: 점 표기 펼침, preset 채움(source 표시), 접미사 단위 변환(_um, _mm, _deg, _urad, _mk, _pct, _per_km, _hpa, _h 등, 표는 UF-01-02), 범위·형식 검사, 미등록 키 거부
│     Verification Owner: UF-local
│
├── UF-01-03: check_key_combinations       [depends on UF-01-02]
│     Input:  normalized → Output: phase ∈ {P0, P1} (오류는 예외)
│     Note: P0 온도 필수, 검출기 종류별 필수 키, 대기 모델별 필수 키, thermal 절 필수 키
│     Verification Owner: UF-local
│
├── UF-01-04: build_spectral_grid          [depends on UF-01-02]
│     Input:  sensor.spectral, detector → Output: SpectralGrid, band
│     Note: 응답 표 또는 [λ1, λ2]·평탄 값, BANDS 판정, 균등 L점(L 홀수), 복합 Simpson 가중
│     Verification Owner: UF-local
│
├── UF-01-05: derive_view_quantities       [depends on UF-01-02, UF-01-04]
│     Input:  normalized, SpectralGrid → Output: IrDerived
│     Note: 모든 프레임 자세에서 IFOV, GSD(첫 프레임), 초표본 격자 메모리 상한, θ_v 범위, 여유 M = max(4, ⌈(2.44·λ_max·F + 3σ_tot)/p⌉), 시야 수평선 검사(UF-03-04 ~ 06 순수 함수 사용)
│     Verification Owner: UF-local
│
├── UF-01-06: hash_ir_config               [depends on UF-01-02]
│     Input:  normalized → Output: config_hash (str 64 hex)
│     Note: 키 정렬 JSON + float repr의 SHA-256
│     Verification Owner: UF-local
│
├── UF-01-07: validate_ir_config           [depends on UF-01-01 ~ 06, UF-03-03, UF-03-07]
│     Input:  config → Output: ValidatedIrConfig
│     Note: 조립
│     Verification Owner: guard-rail + IF-chain
│
└── UF-01-08: parse_temperature_value      [UF-01-02 temp 형, UF-12-03/04가 씀]
      Input:  float | "air[+-N]" → Output: float(K 또는 AIR_BASE_K + N)
      Verification Owner: UF-local

---

## IF-02: 장면 구성 (메시·지면·소재 DB·온도 지정)

Input:  validated (ValidatedIrConfig)
Output: mesh (SceneMesh), ground (GroundModel), materials (tuple[MaterialRecord])

[‖ parallel: 메시 갈래(UF-02-01 → 02 → 03) ‖ 소재 갈래(UF-02-04 → 05 → 06 → 07) ‖ 지면(UF-02-09)] → UF-02-08 → (P1) UF-02-10 → UF-02-11

├── UF-02-01: parse_obj_mesh
│     Input:  mesh_path → Output: RawMesh(vertices float64 [V,3], faces int32 [F,3], src_poly int32 [F], usemtl str[F])
│     Note: v·f·usemtl·o·g만 해석, 음수 색인, n각형 부채꼴 삼각분할, 확장자별 로더 등록 구조
│     Verification Owner: UF-local
│
├── UF-02-02: transform_mesh_to_enu        [depends on UF-02-01]
│     Input:  RawMesh, axes, scale, ypr, position → Output: vertices_enu float64 [V,3]
│     Note: y_up 축 교환 → 배율 → ZYX 회전 → 평행 이동
│     Verification Owner: UF-local
│
├── UF-02-03: compute_face_geometry        [depends on UF-02-02]
│     Input:  vertices_enu, faces → Output: normal [F,3], area [F], keep mask
│     Note: 외적 법선(반시계 쪽), 면적 < 1e-12 m² 제거 + 경고
│     Verification Owner: UF-local
│
├── UF-02-04: load_material_db
│     Input:  materials_db paths → Output: dict[id, raw record]
│     Note: YAML 로드, id 중복·출처 누락·status 형식 검사, microwave 절 보존
│     Verification Owner: UF-local
│
├── UF-02-05: build_emissivity_model       [depends on UF-02-04]
│     Input:  record.infrared, band, SpectralGrid → Output: EmissivityModel(emissivity(lam, cos θ) → [N, L])
│     Note: band_gray(P0) / spectral·spectral_directional·nk(P1), 격자 보간, 범위 검사
│     Verification Owner: UF-local
│
├── UF-02-06: build_brdf_model             [depends on UF-02-05]
│     Input:  record.infrared.brdf, EmissivityModel → Output: BrdfModel(brdf_eval)
│     Note: lambert, (P1) lobe — 정규화 표 N(θ_i) 사전 계산(θ_i 0 ~ 89.9°, 0.1° 간격)
│     Verification Owner: UF-local
│
├── UF-02-07: build_thermal_material       [depends on UF-02-04]  (P1)
│     Input:  record.thermal → Output: ThermalMaterial(alpha_s, eps_lw, layers, back)
│     Note: 범위·필수 키 검사
│     Verification Owner: UF-local
│
├── UF-02-08: assign_face_attributes       [depends on UF-02-03, UF-02-04]
│     Input:  objects, RawMesh usemtl, keep mask, material index(UF-02-11이 먼저 정한 소재 이름 → 색인) → Output: material_idx, object_idx, part_idx, fixed_temperature_k [F]
│     Note: 온도 우선순위 temperature_map > parts > object, P0 누락 거부
│     Verification Owner: UF-local
│
├── UF-02-09: build_ground_model
│     Input:  scene.ground, material index → Output: GroundModel
│     Note: 다각형 단순성·면적 > 0 검사, 반시계 정렬
│     Verification Owner: UF-local
│
├── UF-02-10: subdivide_mesh               [depends on UF-02-08]  (P1)
│     Input:  SceneMesh, max_facet_m → Output: SceneMesh(세분)
│     Note: 최장 변 중점 이분 반복, 속성 상속
│     Verification Owner: UF-local
│
└── UF-02-11: assemble_scene               [depends on UF-02-01 ~ 10]
      Input:  validated → Output: (SceneMesh, GroundModel, materials)
      Note: 쓰인 소재 이름의 색인을 먼저 정함(UF-02-08·09 입력), 객체 병합, 빈 장면 경고, 소재 레코드 조립
      Verification Owner: guard-rail + IF-chain

(삼각분할은 UF-02-01에 합쳤습니다.)

---

## IF-03: 천문·센서 기하

Input:  validated, state_vectors (선택)
Output: frames (FrameSet), solar (SolarSpectrum), sun_at, project, pixel_ray

[→ sequential] UF-03-03 → UF-03-07 → (UF-03-01 ‖ UF-03-04) → UF-03-08

├── UF-03-01: compute_sun_position
│     Input:  t_utc, lat, lon, h, pressure, temp → Output: SunState
│     Note: Michalsky 1988 + 굴절 보정, 방위 북 기준 시계방향
│     Verification Owner: UF-local
│
├── UF-03-02: build_solar_spectrum
│     Input:  solar.spectrum, SpectralGrid → Output: SolarSpectrum
│     Note: 5772 K 흑체 × (R_sun/AU)² 또는 표(1 AU 기준, μm → m 변환), /d²
│     Verification Owner: UF-local
│
├── UF-03-03: compute_frame_times
│     Input:  time_utc, frame{t0_s, frame_rate_hz, n_frames | times_utc} → Output: t_s [K], t_utc [K]
│     Note: times_utc 오름차순 검사
│     Verification Owner: UF-local
│
├── UF-03-04: camera_pose_from_aim
│     Input:  pos [3], aim [3], up_ref [3], focal, pitch, nx, ny → Output: CameraPose (+ select_up_reference: f̂ [K,3], 첫 속도 → up_ref)
│     Note: up_ref는 실행당 하나(후보 ẑ → 비행 수평 방향 → 옆 방향, 모든 프레임 |f̂·u| ≤ 0.99인 첫 후보), r̂ = f̂ × up, d̂ = f̂ × r̂
│     Verification Owner: UF-local
│
├── UF-03-05: pinhole_project              [depends on UF-03-04]
│     Input:  pose, P_enu [N,3] → Output: rc [N,2], in_front mask
│     Note: 카메라 좌표 변환 → 초점면 → 화소 좌표
│     Verification Owner: UF-local
│
├── UF-03-06: pixel_rays                   [depends on UF-03-04]
│     Input:  pose, rc [N,2] (분수 화소 허용) → Output: dir [N,3] 단위
│     Note: UF-03-05의 역
│     Verification Owner: UF-local
│
├── UF-03-07: build_platform_positions     [depends on UF-03-03]
│     Input:  platform 절 | StateVectors, t_s → Output: pos [K,3], vel [K,3]
│     Note: radarsim straight_line_trajectory / check_state_vectors / hermite_interpolate 재사용 + 오류 변환
│     Verification Owner: guard-rail + IF-chain
│
└── UF-03-08: build_frame_set              [depends on UF-03-01, 04, 07]
      Input:  validated, state_vectors → Output: FrameSet
      Note: 조립
      Verification Owner: guard-rail + IF-chain

---

## IF-04: 가시성 렌더링 엔진

Input:  mesh, ground, pose, sun, s, M, backend
Output: SampleField, TruthGeom, shadow_query, sky_view_factor, lit_fraction

[→ sequential] UF-04-04 → UF-04-03 → UF-04-01/02 → UF-04-05 → UF-04-06 → (판이 있으면 [UF-04-01/02(below) → UF-04-13] × 판 층 수) → UF-04-07(범위가 렌더 표본점에 의존) → UF-04-08 → UF-04-09 → UF-04-12

├── UF-04-01: raster_triangles_cpu
│     Input:  tris float64 [F,3,3] (화면 x, y, q), W, H → Output: key float32 [H,W](빈 −inf), tri_id int32 [H,W](빈 −1)
│     Note: 경계 상자 + 모서리 함수, 표본 중심 판정, 상단-왼쪽 규칙, q 최대(float32 키) + 같은 키는 작은 tri_id, 선택 below로 q < below만(깊이 벗기기, REQ-032)
│     Verification Owner: UF-local
│
├── UF-04-02: raster_triangles_gpu
│     Input:  같은 계약 → Output: 같은 계약
│     Note: CuPy RawKernel, 64비트 (float32 키 비트, tri_id) 결합 atomicMax, CPU와 같은 규칙
│     Verification Owner: UF-local
│
├── UF-04-03: clip_near_plane
│     Input:  tris_cam float64 [F,3,3] (카메라 좌표), z_near → Output: tris_cam_clipped, src_face int32
│     Note: Sutherland–Hodgman 한 평면, 사각형 → 삼각형 둘
│     Verification Owner: UF-local
│
├── UF-04-04: build_sample_rays
│     Input:  pose, s, M → Output: dir float64 [Hs,Ws,3], offaxis_cos [Hs,Ws]
│     Note: D-IR1 격자, UF-03-06 사용
│     Verification Owner: UF-local
│
├── UF-04-05: intersect_ground_plane       [depends on UF-04-04]
│     Input:  origin, dir, ground → Output: t_ground [Hs,Ws], point [Hs,Ws,3], region_idx int16
│     Note: z = 0 해석 교차, 영역 다각형 포함 판정(첫 영역 우선)
│     Verification Owner: UF-local
│
├── UF-04-06: resolve_visibility           [depends on UF-04-01/02, UF-04-05]
│     Input:  객체 key·tri_id, ground 교차, mesh → Output: SampleField
│     Note: 깊이 비교, 교점·normal_eff·cos_view·view_zenith 계산
│     Verification Owner: guard-rail + IF-chain
│
├── UF-04-07: build_shadow_map             [depends on UF-04-06]
│     Input:  mesh, 방향 w(태양 또는 하늘), 범위 상자, texel → Output: ShadowMap(axes, origin, texel, key [Hm,Wm], tri_id)
│     Note: 방향 정사영 + UF-04-01/02, 범위는 렌더 표본점 + 객체 경계 상자, 면 부분집합·below(판 층 벗기기, REQ-032)
│     Verification Owner: UF-local
│
├── UF-04-08: query_shadow                 [depends on UF-04-07]
│     Input:  ShadowMap, points [N,3], normals [N,3] → Output: sunlit uint8 [N]
│     Note: 텍셀 최근접 깊이 비교 + 편향 1.5 텍셀·tan θ_i, n·ŝ ≤ 0이면 0, 태양 아래 0
│     Verification Owner: UF-local
│
├── UF-04-09: extract_truth_geometry       [depends on UF-04-06]
│     Input:  SampleField, mesh, ground → Output: TruthGeom(material_id, object_id, range_m, view_zenith_deg, sunlit)
│     Note: 중심 표본 추출
│     Verification Owner: UF-local
│
├── UF-04-10: compute_sky_view_factor      (P1)
│     Input:  facets, mesh, directions [D,3](Fibonacci 균등 입체각) → Output: v_sky [N_f]
│     Note: 방향마다 정사영 깊이 지도, 면 표본점 가림 판정, max(0, n·ω) 가중 합
│     Verification Owner: UF-local
│
├── UF-04-11: compute_lit_fraction         (P1)
│     Input:  facets 표본점 [N_f,S,3], normals, sun, ShadowMap → Output: lit [N_f]
│     Note: UF-04-08을 표본점에 적용해 평균
│     Verification Owner: UF-local
│
├── UF-04-12: render_view                  [depends on UF-04-03 ~ 09, 13]
│     Input:  mesh, ground, pose, sun, s, M, backend, tau_face?, max_glass_layers → Output: (SampleField, TruthGeom, GlassLayer | None(.behind 사슬))
│     Note: 조립, 엔진 선택, 판은 불투명 패스에서 빼고 판별 그림자 지도로 sun_factor(REQ-029), 판 층·판 그림자 지도를 max_glass_layers장까지 벗김(REQ-032)
│     Verification Owner: guard-rail + IF-chain
│
├── UF-04-13: glass_layer                  [depends on UF-04-01/02, UF-04-06]  (REQ-029)
│     Input:  판만 래스터한 tri_id, 불투명 SampleField, mesh → Output: GlassLayer(mask [Hs,Ws], 1-D SampleField)
│     Note: UF-04-06의 정확 교차를 불투명 거리를 땅 거리 대신 넣어 재사용, 더 가까운 판만 남김
│     Verification Owner: guard-rail + IF-chain
│
└── UF-04-14: pane_visibility              (P1, REQ-030, REQ-033)
      Input:  facets, 표본점, mesh, tau_s_face [F] → Output: fraction(w) float64 [N_f]
      Note: 표본점마다 앞의 불투명 면이면 0, 아니면 판 무리별 판 수 n_g로 Π τ_g^(n_g), 표본 평균
      Verification Owner: UF-local

---

## IF-05: 열 모델 (P1)

Input:  mesh, ground, materials, sun_at, IF-04 질의, weather, frames
Output: facets (ThermalFacets), result (ThermalResult)

[→ sequential] UF-05-01 → (UF-05-02 ‖ UF-05-03) → (enclosures가 있으면 UF-05-09) → UF-05-07[UF-05-04 → UF-05-05 → UF-05-06 → (UF-05-10) 반복]

├── UF-05-01: build_thermal_facets
│     Input:  mesh(세분), ground, thermal{ground_cell_m, ground_extent_m}, sun_samples_per_facet, rng → Output: ThermalFacets, 표본점 [N_f,S,3]
│     Note: 객체 면 1:1 + 지면 셀(영역 판정은 셀 중심) + 원거리 면(지면 영역마다 1개 + 배경 1개), 층화 표본점(thermal.sample_seed)
│     Verification Owner: UF-local
│
├── UF-05-02: load_weather_series
│     Input:  weather_path, 필요 구간 → Output: WeatherSeries(t_s, t_air, wind, dni, dhi, dlw | None)
│     Note: CSV 파싱, 오름차순·범위·피복 검사
│     Verification Owner: UF-local
│
├── UF-05-03: build_layer_grids           [depends on UF-05-01]
│     Input:  facets, ThermalMaterial → Output: LayerGrid(절점 간격, 열용량 [N_f, J], 전도도 [N_f, J−1], back BC)
│     Note: 층마다 절점 ≥ 3, 지면 깊이 < 3d 경고
│     Verification Owner: UF-local
│
├── UF-05-04: compute_surface_forcing
│     Input:  t, SunState, lit [N_f], v_sky [N_f], weather(t), facets, materials → Output: q_abs_sw [N_f], lw_in [N_f], t_air, h_c
│     Note: α_s(DNI·cos·lit + DHI·V), ε_lw(dlw·V + (1−V)σT_env⁴), dlw 없으면 Swinbank + 경고
│     Verification Owner: UF-local
│
├── UF-05-05: step_conduction_cn           [depends on UF-05-03, UF-05-04]
│     Input:  T [N_f, J], LayerGrid, forcing, dt → Output: T_next [N_f, J]
│     Note: Crank–Nicolson 일괄 삼중대각(Thomas), 표면 T⁴ 선형화 + Newton 1회, 고정 온도 면 건너뜀, (REQ-031) 면별 h_c·t_air·뒤쪽 온도 덮어쓰기
│     Verification Owner: UF-local
│
├── UF-05-06: compute_env_temperature
│     Input:  T_surface [N_f], facets, mode, t_air → Output: T_env (float)
│     Note: 객체·지면 셀 면적 가중 평균 또는 t_air
│     Verification Owner: UF-local
│
├── UF-05-07: run_thermal_simulation       [depends on UF-05-01 ~ 06, 08, 10]
│     Input:  facets, layer grids, weather, sun_at, IF-04 질의, frames, dt, spinup → Output: ThermalResult
│     Note: 시간 루프, 일사 질의 재사용(태양 변화 < 0.25°), 수렴 판정, 프레임 보간, 에너지 잔차
│     Verification Owner: guard-rail + IF-chain
│
├── UF-05-08: add_back_facets              [depends on UF-05-01]
│     Input:  ThermalFacets, points, exposed → Output: ThermalFacets(뒷면 열 면 kind 3, back_of)
│     Note: (P1) back = exposed 객체 면마다 법선이 반대인 뒷면 열 면
│     Verification Owner: UF-local
│
├── UF-05-09: locate_enclosures            [depends on UF-05-01, UF-05-08]
│     Input:  ThermalFacets, SceneMesh, thermal.enclosures, back_convective [N_f] → Output: Enclosures(부피, front·back 소속 [N_f])
│     Note: (REQ-031) 위로 쏜 선의 홀짝, 부피 Σ z̄ n_z A, 겹치면 가장 작은 공간
│     Verification Owner: UF-local
│
└── UF-05-10: step_enclosure_air
      Input:  T_a [E], T_out, dt, V, ACH, ΣhA [E], ΣhA·T_s [E] → Output: T_a' [E]
      Note: (REQ-031) 공기 노드 후진 오일러
      Verification Owner: UF-local

---

## IF-06: 대기·조명 모델

Input:  atmosphere 절, SpectralGrid, h_sensor_m, θ_v 범위
Output: AtmosphereModel

[→ sequential]

├── UF-06-01: load_atmosphere_table
│     Input:  path → Output: AtmTable(배열·속성, SI 단위)
│     Note: npz 필수 배열·형상·단조 격자·값 범위 검사, μm → m 변환
│     Verification Owner: UF-local
│
├── UF-06-02: resample_table_spectral      [depends on UF-06-01]
│     Input:  AtmTable, SpectralGrid → Output: AtmTable(λ = 격자)
│     Note: λ 선형 보간, 피복 검사
│     Verification Owner: UF-local
│
├── UF-06-03: homogeneous_frame_state
│     Input:  β(λ), T_air, H_s, h_sensor, sun → Output: AtmosphereState
│     Note: REQ-007 식
│     Verification Owner: UF-local
│
├── UF-06-04: table_frame_state            [depends on UF-06-02]
│     Input:  AtmTable, sun, θ_v 범위 → Output: AtmosphereState
│     Note: θ_s 선형 보간 1회, θ_v 질의 선형 보간
│     Verification Owner: UF-local
│
└── UF-06-05: build_atmosphere_model       [depends on UF-06-01 ~ 04]
      Input:  atmosphere 절, SpectralGrid, h_sensor, θ_v 범위 → Output: AtmosphereModel
      Note: none / homogeneous / table 분기, 고도 불일치 경고, source 정리
      Verification Owner: guard-rail + IF-chain

---

## IF-07: 복사 계산

Input:  SampleField, materials, temperatures, sun, e_sun, atm, SpectralGrid, detector_kind
Output: SampleRadiance, radiance_ap, brightness_temp_k, truth temperature

[→ sequential] UF-07-03 → (UF-07-04 | UF-07-05) → (판이 있으면 UF-07-08) → UF-07-06 → UF-07-07

├── UF-07-01: planck_spectral_radiance
│     Input:  lam_m [L], T [N] → Output: B [N, L] W/(m²·sr·m)
│     Note: expm1 사용, 오버플로 영역 0 처리
│     Verification Owner: UF-local
│
├── UF-07-02: band_planck_inverse          [depends on UF-07-01]
│     Input:  SpectralGrid, L_band [N] → Output: T_b [N]
│     Note: 표(100 ~ 3000 K, 1 K) + 해석 미분 Newton 3회, 범위 밖 NaN
│     Verification Owner: UF-local
│
├── UF-07-03: resolve_sample_temperatures
│     Input:  SampleField, mesh·ground 고정 온도 | (P1) ThermalResult[k]·facet_of → Output: mat_idx int16 [Hs,Ws], T [Hs,Ws], (P1) v_sky [Hs,Ws]
│     Note: hit_kind별 조회
│     Verification Owner: UF-local
│
├── UF-07-04: compute_sample_radiance_p0   [depends on UF-07-01, UF-07-03]
│     Input:  SampleField, T, band ε, sun, e_sun, atm, spectral, detector_kind → Output: SampleRadiance
│     Note: REQ-008 식, 묶음 단위 분광 적분(Simpson 가중 × R / R·η·λ/hc / R·α, λ 고정 순서 누적)
│     Verification Owner: UF-local
│
├── UF-07-05: compute_sample_radiance_p1   [depends on UF-07-01, UF-07-03]  (P1)
│     Input:  + EmissivityModel·BrdfModel, v_sky, T_env → Output: SampleRadiance
│     Note: REQ-016 식(방향 방사율, lobe BRDF, 주변 반사)
│     Verification Owner: UF-local
│
├── UF-07-06: aggregate_pixel_radiance     [depends on UF-07-04/05, UF-07-02]
│     Input:  l_band [Hs,Ws], s, M → Output: radiance_ap [ny,nx], brightness_temp_k [ny,nx]
│     Note: 여유 제외, 화소 영역 평균(홀수 s는 s × s 블록, 짝수 s는 (s + 1)² 사다리꼴 가중)
│     Verification Owner: UF-local
│
├── UF-07-08: composite_glass              [depends on UF-07-04/05]  (REQ-029)
│     Input:  뒤 SampleRadiance [Hs,Ws], 판 SampleRadiance [n], mask, τ [n], θ_v [n], atm → Output: SampleRadiance
│     Note: L = L_g + τ·(L_b − L_path) 대역 공간 합성, 판 화소 온도는 판
│     Verification Owner: UF-local
│
└── UF-07-07: compute_radiometry           [depends on UF-07-03 ~ 06, 08]
      Input:  frame 입력, GlassLayer? → Output: (SampleRadiance, radiance_ap, brightness_temp_k, truth temperature/v_sky)
      Note: phase 분기, backend 전달, 판 층을 같은 경로로 계산해 UF-07-08로 합성
      Verification Owner: guard-rail + IF-chain

---

## IF-08: 센서 (광학 → 검출기)

Input:  l_det [Hs,Ws], offaxis_cos, optics, fpa, detector, s, M, rng_noise, fpn
Output: FocalPlaneImage, DetectorOutput

[→ sequential] UF-08-01 → UF-08-02 → UF-08-03 → (UF-08-05 | UF-08-06) → UF-08-08; UF-08-04·UF-08-07은 실행당 1회

├── UF-08-01: compute_focal_plane_irradiance
│     Input:  l_det, offaxis_cos, F, τ_o, cos4, optics_emission, T_optics, spectral → Output: e_fp [Hs,Ws]
│     Note: π·τ_o·L/(1 + 4F²)·cos⁴ + 광학 방출 항(검출기 가중 대역 적분)
│     Verification Owner: UF-local
│
├── UF-08-02: build_system_mtf
│     Input:  optics, fpa, spectral, weight_spectrum → Output: SystemMtf
│     Note: 다색 회절 × 가우시안 수차 × 지터 × 검출기 sinc
│     Verification Owner: UF-local
│
├── UF-08-03: apply_mtf_and_sample         [depends on UF-08-01, UF-08-02]
│     Input:  e_fp [Hs,Ws], SystemMtf, s, M → Output: irr_px [ny,nx]
│     Note: rfft2 곱 → irfft2 → 여유 제거 → 중심 표본 선택
│     Verification Owner: UF-local
│
├── UF-08-04: generate_fpn_maps
│     Input:  detector, (ny, nx), rng_fpn → Output: FpnMaps(gain, offset), dead
│     Note: 실행당 1회, 뽑는 순서 고정(gain → offset → dead)
│     Verification Owner: UF-local
│
├── UF-08-05: detect_photon                [depends on UF-08-03, UF-08-04]
│     Input:  irr_px, detector, fpn, dead, rng_noise → Output: DetectorOutput
│     Note: N_sig·암전류·포아송·읽기·오프셋·자르기·양자화·불량 화소
│     Verification Owner: UF-local
│
├── UF-08-06: detect_bolometer             [depends on UF-08-03, UF-08-04, UF-08-07]
│     Input:  irr_px, detector, BolometerRef, fpn, dead, rng_noise → Output: DetectorOutput
│     Note: DN = 2^(b−1) + g·R·(P − P_ref) + o + N(0, NETD·dn_per_k)
│     Verification Owner: UF-local
│
├── UF-08-07: compute_bolometer_reference
│     Input:  optics, fpa, detector, spectral → Output: BolometerRef(P_ref, dPdT, R)
│     Note: T_ref 흑체·대기 none 해석 계산, 미분은 해석식(∂B/∂T)
│     Verification Owner: UF-local
│
└── UF-08-08: run_sensor                   [depends on UF-08-01 ~ 07]
      Input:  frame 입력 → Output: (FocalPlaneImage, DetectorOutput)
      Note: 조립(경고는 하위 UF가 남김: SUPERSAMPLING_LOW는 UF-08-03, PIXELS_SATURATED는 UF-08-05·06)
      Verification Owner: guard-rail + IF-chain

---

## IF-09: 산출물과 메타데이터 기록

Input:  frame products, dead, run_info, FrameSet, sources, output 절, output_dir
Output: IrProductBundle

[→ sequential]

├── UF-09-01: init_partial_output
│     Input:  output_dir, 배열 명세 [(name, shape [K,ny,nx], dtype)] → Output: PartialOutput(ArrayStore)
│     Note: 출력 디렉터리 검사, radarsim allocate_array_store 재사용(.partial 안 메모리 사상)
│     Verification Owner: UF-local
│
├── UF-09-02: write_frame_arrays           [depends on UF-09-01]
│     Input:  PartialOutput, k, frame products → Output: None (ArrayStore k행 기록)
│     Note: 진실 레이어 선택(output.truth)
│     Verification Owner: UF-local
│
├── UF-09-03: build_ir_metadata
│     Input:  run_info, FrameSet, sensor 유효값, sources, ExecutionTrace, IrRunLog, files → Output: metadata dict
│     Note: model_assumptions는 trace 기록 모듈만, material_sources는 쓰인 소재만, UNVALIDATED_MATERIAL 경고
│     Verification Owner: UF-local
│
├── UF-09-04: validate_ir_metadata         [depends on UF-09-03]
│     Input:  metadata, schema_path → Output: True (실패는 ProductError)
│     Note: radarsim validate_metadata(schema_path 인자) 재사용, irsim 스키마 파일
│     Verification Owner: UF-local
│
└── UF-09-05: finalize_products            [depends on UF-09-01 ~ 04]
      Input:  PartialOutput, metadata, format → Output: IrProductBundle
      Note: irsim 전용 write_ir_arrays(npy·hdf5, radarsim sha256_file·ArrayStore 재사용), .partial → 최종 이름, 실패 시 정리
      Verification Owner: guard-rail + IF-chain

---

## IF-10: 평가와 독립 기준모델

Input:  bundles, request
Output: metrics.json, 독립 기준 함수

[‖ parallel] 기준 함수(UF-10-01, 04, 06 ~ 09)는 서로 독립, 측정(UF-10-02, 03, 05)은 산출물 의존 → UF-10-10

├── UF-10-01: planck_band_reference
│     Input:  λ 범위·응답, T → Output: L_band (scipy quad), T_b 역산(brentq)
│     Note: 사슬 코드와 독립 구현
│     Verification Owner: UF-local
│
├── UF-10-02: measure_temporal_netd
│     Input:  hot·cold 실행 dn, roi, 환산(전자/DN 또는 DN/K) → Output: netd_k, predicted
│     Note: 화소별 시간 표준편차의 RMS / 평균 차 × ΔT
│     Verification Owner: UF-local
│
├── UF-10-03: measure_edge_mtf
│     Input:  영상 roi, 각도 힌트 → Output: (nu [cyc/px], mtf)
│     Note: 가장자리 맞춤, 4배 binning ESF, 미분, Hann, FFT, 정규화
│     Verification Owner: UF-local
│
├── UF-10-04: mtf_reference
│     Input:  광학·fpa·응답 매개변수 → Output: MTF(ν) 해석값
│     Note: UF-08-02와 독립 구현(같은 식, 다른 코드)
│     Verification Owner: UF-local
│
├── UF-10-05: measure_projection_error
│     Input:  영상, 기준 점 ENU, 기록된 자세 → Output: 중심 오차 [px]
│     Note: 독립 핀홀 투영 + 국소 질량 중심
│     Verification Owner: UF-local
│
├── UF-10-06: sun_position_reference
│     Input:  기준 예제 목록 → Output: 비교 결과
│     Note: 기준값은 출처 표기 상수(2차 자료와 대조, reports/ir/sources/source_check.md), Spencer(1971) 적위 급수 + 천정각 최솟값 탐색
│     Verification Owner: UF-local
│
├── UF-10-07: dhr_quadrature_reference
│     Input:  BRDF 함수, θ_i, λ → Output: ∫ f_r cos θ_r dΩ_r
│     Note: θ_r Gauss–Legendre × φ_r 균등(적응 세분), 엽 근처 세분
│     Verification Owner: UF-local
│
├── UF-10-08: svf_analytic_reference
│     Input:  기하 종류(open, wall, canyon), 치수 → Output: V_sky 해석값
│     Note: 1, 0.5, 1/√(1 + (2H/W)²)
│     Verification Owner: UF-local
│
├── UF-10-09: heat_conduction_reference
│     Input:  사례 종류(slab_steady, periodic_semi_infinite, radiative_equilibrium) → Output: 해석해
│     Note: 선형, 감쇠 진동, 4차 방정식 근
│     Verification Owner: UF-local
│
└── UF-10-10: evaluate_ir_products         [depends on UF-10-01 ~ 09]
      Input:  bundles, request → Output: metrics.json
      Note: 무결성 검사(sha256), 항목별 판정, skipped 처리, import 격리 시험 포함
      Verification Owner: guard-rail + IF-chain

---

## IF-11: 실행 조정 (공개 API)

Input:  config, output_dir, state_vectors, backend, benchmark
Output: IrRunResult

[→ sequential]

├── UF-11-01: make_ir_rng_streams
│     Input:  seed, n_frames → Output: (noise_rngs [K], fpn_rng, facet_rng)
│     Note: SeedSequence spawn, 프레임 수와 무관한 프레임별 흐름
│     Verification Owner: UF-local
│
├── UF-11-02: select_ir_backend
│     Input:  requested, gpu_fallback → Output: (BackendHandle, backend_used, reason)
│     Note: radarsim select_backend 재사용 + 오류 변환
│     Verification Owner: UF-local
│
├── UF-11-03: compute_ir_input_hash
│     Input:  config_hash, state_vectors → Output: input_hash, code_version
│     Note: SHA-256(config_hash ‖ 상태벡터 바이트), irsim 버전 + git sha
│     Verification Owner: UF-local
│
├── UF-11-04: run_frame                    [depends on UF-11-01, 02]
│     Input:  k, 장면·기하·대기·(열) 상태, backend, rng_noise[k], fpn → Output: FrameProducts
│     Note: IF-04 → IF-07 → IF-08
│     Verification Owner: guard-rail + IF-chain
│
├── UF-11-05: run_ir_scenario              [depends on UF-11-01 ~ 04]
│     Input:  공개 API 인자 → Output: IrRunResult
│     Note: trace_context, 단계 순서, GPU 실패 시 전체 CPU 재실행, .partial 정리
│     Verification Owner: IF-acceptance
│
└── UF-11-06: run_ir_benchmark             [depends on UF-11-05]
      Input:  config, output_dir, n_warmup, n_repeat → Output: benchmark.json
      Note: 단계별 시간·피크 RSS·하드웨어, 판정 필드(상한 없이 부르면 null)
      Verification Owner: IF-acceptance

---

## IF-12: 3D 모델 교환

Input:  mesh_path, mapping_path, parts, 소재 DB 별칭 / (내보내기) run_dir, 원본 모델
Output: ImportedMesh, PartTable(→ IF-02) / 내보낸 USD·glTF

[UF-12-01 ‖ UF-12-02] → UF-12-03 → UF-12-04 → UF-12-05 → (IF-02 조립) … (P1 실행 뒤) UF-12-06 → [UF-12-07 ‖ UF-12-08]

├── UF-12-01: read_usd_mesh
│     Input:  .usd/.usda/.usdc → Output: ImportedMesh
│     Note: metersPerUnit·upAxis 변환, 월드 변환, GeomSubset 결합 소재, irsim:*·simready 태그, doubleSided
│     Verification Owner: UF-local
│
├── UF-12-02: read_gltf_mesh
│     Input:  .gltf/.glb → Output: ImportedMesh
│     Note: GLB 청크, 버퍼·뷰·접근자, 노드 TRS·행렬 누적, TRIANGLES만, extras.irsim, Y-up → Z-up
│     Verification Owner: UF-local
│
├── UF-12-03: load_mapping_file
│     Input:  mapping_path, 모델 sha256 → Output: IrMap(규칙 목록, unmapped 정책, default_material)
│     Note: 스키마 검사, 모델 해시 비교 경고
│     Verification Owner: UF-local
│
├── UF-12-04: resolve_parts                [depends on UF-12-01|02, UF-12-03]
│     Input:  ImportedMesh, IrMap, config parts, 별칭 표 → Output: PartTable, 해석 보고
│     Note: 우선순위 node 태그 > material 태그 > 매핑 > config > 별칭 > default, 모호성 검사
│     Verification Owner: UF-local
│
├── UF-12-05: derive_part_materials        [depends on UF-12-04]
│     Input:  PartTable, 소재 레코드 → Output: 파생 소재 레코드 `<소재>@<부품>`, 부품 → 소재 이름
│     Note: thickness_m는 첫 층 두께, back은 뒷면 조건 덮어쓰기
│     Verification Owner: UF-local
│
├── UF-12-06: aggregate_face_temperature
│     Input:  ThermalResult, SceneMesh(src_face) → Output: float32 [K, F_src]
│     Note: 세분 면의 면적 가중 평균, 퇴화 면 NaN
│     Verification Owner: UF-local
│
├── UF-12-07: export_usd_results           [depends on UF-12-06]
│     Input:  run_dir, 원본 USD → Output: USD 층(primvar irsim:temperatureK, displayColor 시간 표본)
│     Verification Owner: guard-rail + IF-chain
│
├── UF-12-08: export_gltf_results          [depends on UF-12-06]
│     Input:  run_dir, 원본 glTF, frame → Output: .glb(COLOR_0, 면별 정점 분리)
│     Verification Owner: guard-rail + IF-chain
│
├── UF-12-09: model_digest
│     Input:  mesh_path → Output: sha256(모델 + .gltf 버퍼·USD 의존 층)
│     Verification Owner: UF-local
│
├── UF-12-10: mapping_cli_init_check      [depends on UF-12-01|02, 03, 04]
│     Input:  모델, 매핑 파일, 소재 DB → Output: 매핑 파일 초안 / 점검 표·종료 코드
│     Verification Owner: UF-local
│
├── UF-12-11: export_material_preview      [depends on UF-12-04, UF-02-05]
│     Input:  모델, 매핑, quantity → Output: .glb(소재 값 색)
│     Verification Owner: UF-local
│
├── UF-12-12: load_material_map
│     Input:  그림, 값→소재 표 → Output: MaterialMap(텍셀 → 소재 색인)
│     Verification Owner: UF-local
│
├── UF-12-13: assign_texture_materials     [depends on UF-12-12, UF-02-10]
│     Input:  SceneMesh, 원본 삼각형·UV → Output: SceneMesh(면 소재, TextureMaps)
│     Verification Owner: UF-local
│
├── UF-12-14: import_engine_model          [Blender 외부 도구 → UF-12-02가 읽음]
│     Input:  Unity·Unreal 원본(.fbx 등) → Output: irsim .glb, 변환 보고
│     Note: UCX_ 등 충돌 메시·LOD1+ 제거, 사용자 속성 irsim_* → extras.irsim
│     Verification Owner: guard-rail + IF-chain
│
├── UF-12-15: export_engine_results        [depends on UF-12-08]
│     Input:  run_dir, engine, frame → Output: .fbx/.glb(정점 색, UV irsim_T), .irsim.json
│     Verification Owner: guard-rail + IF-chain
│
├── UF-12-16: export_material_catalog      [depends on UF-02-04, UF-12-11 대역 값]
│     Input:  소재 DB → Output: irsim_materials.json
│     Verification Owner: UF-local
│
├── UF-12-17: tag_in_blender (irsim_tags 확장)  [depends on UF-12-16 → UF-12-02/14가 읽음]
│     Input:  소재 목록, Blender 장면 → Output: 사용자 속성 irsim_*, 미리 보기 색, 점검 표, GLB
│     Verification Owner: guard-rail + IF-chain
│
├── UF-12-18: suggest_material_from_name    [UF-12-10 init, UF-12-16, UF-12-17이 씀]
│     Input:  이름, DB name_hints → Output: 소재 id | None
│     Verification Owner: UF-local
│
└── UF-12-19: place_assets                  [만든 config는 UF-01-01·02-11이 읽음]
      Input:  배치 파일, 인계 자산 폴더, 기본 config → Output: config(scene.objects), 배치 보고
      Verification Owner: UF-local

(UF-02-01은 확장자별 로더 등록 구조로 UF-12-01·02를 부르고, UF-02-08은 PartTable을 받습니다.)

---

## UF Candidate Summary

| UF-ID | Parent IF | Verb-Noun Name | Input Type | Output Type |
|-------|-----------|---------------|------------|-------------|
| UF-01-01 | IF-01 | load_ir_config | dict \| Path | dict |
| UF-01-02 | IF-01 | normalize_ir_config | dict | Mapping[str, IrConfigValue] |
| UF-01-03 | IF-01 | check_key_combinations | Mapping | phase |
| UF-01-04 | IF-01 | build_spectral_grid | sensor 절 | SpectralGrid |
| UF-01-05 | IF-01 | derive_view_quantities | Mapping, SpectralGrid | IrDerived |
| UF-01-06 | IF-01 | hash_ir_config | Mapping | str |
| UF-01-07 | IF-01 | validate_ir_config | dict \| Path | ValidatedIrConfig |
| UF-01-08 | IF-01 | parse_temperature_value | float \| str | float |
| UF-02-01 | IF-02 | parse_obj_mesh | Path | RawMesh |
| UF-02-02 | IF-02 | transform_mesh_to_enu | RawMesh | float64 [V,3] |
| UF-02-03 | IF-02 | compute_face_geometry | vertices, faces | normal, area, keep |
| UF-02-04 | IF-02 | load_material_db | list[Path] | dict |
| UF-02-05 | IF-02 | build_emissivity_model | record, band, grid | EmissivityModel |
| UF-02-06 | IF-02 | build_brdf_model | record, EmissivityModel | BrdfModel |
| UF-02-07 | IF-02 | build_thermal_material | record | ThermalMaterial |
| UF-02-08 | IF-02 | assign_face_attributes | objects, mesh | 면 속성 배열 |
| UF-02-09 | IF-02 | build_ground_model | ground 절 | GroundModel |
| UF-02-10 | IF-02 | subdivide_mesh | SceneMesh | SceneMesh |
| UF-02-11 | IF-02 | assemble_scene | ValidatedIrConfig | SceneMesh, GroundModel, materials |
| UF-03-01 | IF-03 | compute_sun_position | datetime, 위치 | SunState |
| UF-03-02 | IF-03 | build_solar_spectrum | solar 절 | SolarSpectrum |
| UF-03-03 | IF-03 | compute_frame_times | frame 절 | t_s, t_utc |
| UF-03-04 | IF-03 | camera_pose_from_aim | pos, aim, vel | CameraPose |
| UF-03-05 | IF-03 | pinhole_project | pose, points | rc, mask |
| UF-03-06 | IF-03 | pixel_rays | pose, rc | dir |
| UF-03-07 | IF-03 | build_platform_positions | platform \| StateVectors | pos, vel |
| UF-03-08 | IF-03 | build_frame_set | ValidatedIrConfig | FrameSet |
| UF-04-01 | IF-04 | raster_triangles_cpu | tris (x, y, q) | key, tri_id |
| UF-04-02 | IF-04 | raster_triangles_gpu | tris (x, y, q) | key, tri_id |
| UF-04-03 | IF-04 | clip_near_plane | tris_cam | tris_cam, src_face |
| UF-04-04 | IF-04 | build_sample_rays | pose, s, M | dir, offaxis_cos |
| UF-04-05 | IF-04 | intersect_ground_plane | rays, ground | t, point, region |
| UF-04-06 | IF-04 | resolve_visibility | key, ground hit | SampleField |
| UF-04-07 | IF-04 | build_shadow_map | mesh, sun | ShadowMap |
| UF-04-08 | IF-04 | query_shadow | ShadowMap, points | uint8 [N] |
| UF-04-09 | IF-04 | extract_truth_geometry | SampleField | TruthGeom |
| UF-04-10 | IF-04 | compute_sky_view_factor | facets, directions | float64 [N_f] |
| UF-04-11 | IF-04 | compute_lit_fraction | facets, sun | float32 [N_f] |
| UF-04-12 | IF-04 | render_view | mesh, pose, sun | SampleField, TruthGeom |
| UF-04-13 | IF-04 | glass_layer | 판 tri_id, SampleField | GlassLayer |
| UF-04-14 | IF-04 | pane_visibility | facets, mesh, τ_s | float64 [N_f] |
| UF-05-01 | IF-05 | build_thermal_facets | mesh, ground | ThermalFacets |
| UF-05-02 | IF-05 | load_weather_series | Path | WeatherSeries |
| UF-05-03 | IF-05 | build_layer_grids | facets, materials | LayerGrid |
| UF-05-04 | IF-05 | compute_surface_forcing | t, sun, lit, weather | forcing |
| UF-05-05 | IF-05 | step_conduction_cn | T, grid, forcing | T_next |
| UF-05-06 | IF-05 | compute_env_temperature | T_surface | float |
| UF-05-07 | IF-05 | run_thermal_simulation | facets, weather | ThermalResult |
| UF-05-08 | IF-05 | add_back_facets | ThermalFacets, exposed | ThermalFacets |
| UF-05-09 | IF-05 | locate_enclosures | facets, mesh, enclosures | Enclosures |
| UF-05-10 | IF-05 | step_enclosure_air | T_a, ΣhA, ΣhA·T_s | T_a' |
| UF-06-01 | IF-06 | load_atmosphere_table | Path | AtmTable |
| UF-06-02 | IF-06 | resample_table_spectral | AtmTable, grid | AtmTable |
| UF-06-03 | IF-06 | homogeneous_frame_state | 매개변수, sun | AtmosphereState |
| UF-06-04 | IF-06 | table_frame_state | AtmTable, sun | AtmosphereState |
| UF-06-05 | IF-06 | build_atmosphere_model | atmosphere 절 | AtmosphereModel |
| UF-07-01 | IF-07 | planck_spectral_radiance | lam, T | B [N, L] |
| UF-07-02 | IF-07 | band_planck_inverse | grid, L_band | T_b |
| UF-07-03 | IF-07 | resolve_sample_temperatures | SampleField | T, v_sky |
| UF-07-04 | IF-07 | compute_sample_radiance_p0 | SampleField, T, atm | SampleRadiance |
| UF-07-05 | IF-07 | compute_sample_radiance_p1 | SampleField, T, models | SampleRadiance |
| UF-07-06 | IF-07 | aggregate_pixel_radiance | l_band | radiance_ap, T_b |
| UF-07-07 | IF-07 | compute_radiometry | frame 입력 | 복사 결과 |
| UF-07-08 | IF-07 | composite_glass | 두 층 복사휘도, τ | SampleRadiance |
| UF-08-01 | IF-08 | compute_focal_plane_irradiance | l_det | e_fp |
| UF-08-02 | IF-08 | build_system_mtf | optics, fpa | SystemMtf |
| UF-08-03 | IF-08 | apply_mtf_and_sample | e_fp, MTF | irr_px |
| UF-08-04 | IF-08 | generate_fpn_maps | detector, rng | FpnMaps, dead |
| UF-08-05 | IF-08 | detect_photon | irr_px | DetectorOutput |
| UF-08-06 | IF-08 | detect_bolometer | irr_px | DetectorOutput |
| UF-08-07 | IF-08 | compute_bolometer_reference | optics, detector | BolometerRef |
| UF-08-08 | IF-08 | run_sensor | frame 입력 | FocalPlaneImage, DetectorOutput |
| UF-09-01 | IF-09 | init_partial_output | output_dir, 명세 | PartialOutput |
| UF-09-02 | IF-09 | write_frame_arrays | PartialOutput, k | None |
| UF-09-03 | IF-09 | build_ir_metadata | run_info, trace | dict |
| UF-09-04 | IF-09 | validate_ir_metadata | dict | True |
| UF-09-05 | IF-09 | finalize_products | PartialOutput | IrProductBundle |
| UF-10-01 | IF-10 | planck_band_reference | λ, T | L_band, T_b |
| UF-10-02 | IF-10 | measure_temporal_netd | dn 영상열 | netd |
| UF-10-03 | IF-10 | measure_edge_mtf | 영상 roi | mtf |
| UF-10-04 | IF-10 | mtf_reference | 매개변수 | mtf |
| UF-10-05 | IF-10 | measure_projection_error | 영상, 점 | 오차 px |
| UF-10-06 | IF-10 | sun_position_reference | 예제 | 비교 |
| UF-10-07 | IF-10 | dhr_quadrature_reference | BRDF | float |
| UF-10-08 | IF-10 | svf_analytic_reference | 기하 | float |
| UF-10-09 | IF-10 | heat_conduction_reference | 사례 | 해석해 |
| UF-10-10 | IF-10 | evaluate_ir_products | bundles, request | metrics.json |
| UF-11-01 | IF-11 | make_ir_rng_streams | seed, K | Generators |
| UF-11-02 | IF-11 | select_ir_backend | requested | BackendHandle |
| UF-11-03 | IF-11 | compute_ir_input_hash | config_hash, sv | str |
| UF-11-04 | IF-11 | run_frame | k, 상태 | FrameProducts |
| UF-11-05 | IF-11 | run_ir_scenario | API 인자 | IrRunResult |
| UF-11-06 | IF-11 | run_ir_benchmark | config | benchmark.json |

| UF-12-01 | IF-12 | read_usd_mesh | Path | ImportedMesh |
| UF-12-02 | IF-12 | read_gltf_mesh | Path | ImportedMesh |
| UF-12-03 | IF-12 | load_mapping_file | Path | IrMap |
| UF-12-04 | IF-12 | resolve_parts | ImportedMesh, IrMap | PartTable |
| UF-12-05 | IF-12 | derive_part_materials | PartTable | 소재 레코드 |
| UF-12-06 | IF-12 | aggregate_face_temperature | ThermalResult | float32 [K, F_src] |
| UF-12-07 | IF-12 | export_usd_results | run_dir | USD |
| UF-12-08 | IF-12 | export_gltf_results | run_dir | .glb |
| UF-12-09 | IF-12 | model_digest | Path | str |
| UF-12-10 | IF-12 | mapping_cli_init_check | 모델, 매핑 | .yaml / 표 |
| UF-12-11 | IF-12 | export_material_preview | 모델, 매핑 | .glb |
| UF-12-12 | IF-12 | load_material_map | 그림, 표 | MaterialMap |
| UF-12-13 | IF-12 | assign_texture_materials | SceneMesh, UV | SceneMesh |
| UF-12-14 | IF-12 | import_engine_model | 엔진 원본 자산 | .glb, 보고 |
| UF-12-15 | IF-12 | export_engine_results | run_dir, engine | .fbx/.glb, .irsim.json |
| UF-12-16 | IF-12 | export_material_catalog | 소재 DB | .json |
| UF-12-17 | IF-12 | tag_in_blender | 소재 목록, Blender 장면 | 사용자 속성, .glb |
| UF-12-18 | IF-12 | suggest_material_from_name | 이름, 힌트 | 소재 id |
| UF-12-19 | IF-12 | place_assets | 배치 파일, 자산 폴더, config | config, 보고 |

UF 후보 112개. 검증 책임: UF-local 91, guard-rail + IF-chain 19, IF-acceptance 2.
