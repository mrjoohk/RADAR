# IF Decomposition — RADAR 고충실도 모의 모델 1단계 (항공기 SAR)

> 입력: `rd/if_list.md` (IF-01 ~ IF-12. IF-10은 2026-12-10, IF-11·IF-12는 2026-12-14에 더함. P1-5(2026-12-17), P2-1(2026-12-18), P2-2(2026-12-20)는 새 IF 없음). 공통 데이터형·오류 규약은 if_list.md §공통 규약을 따릅니다.
> Verification Owner 범주: `UF-local`(단독 판정 가능), `guard-rail + IF-chain`(조립·합성 노드, 로컬은 방어 시험만), `IF-acceptance`(정확성이 IF 전 구간에서만 드러남).

## 실행 순서 (IF 수준)

```
IF-09 run_scenario
  → IF-01 validate_config          (geo 표적이 있으면 그 안에서 IF-11 build_geo_scene, 2026-12-14)
  → [IF-02 build_platform_state ‖ IF-03 assemble_scatterers]
  → IF-10 assemble_traced_scene    (메시 표적이 있을 때만, 2026-12-10)
  → IF-04 synthesize_echo_data     (펄스 블록 단위 스트리밍 가능)
  → IF-05 form_slc_image           (펄스 블록 누적)
  → IF-12 build_truth_maps         (output.products에 truth_maps가 있을 때만, CPU, 2026-12-14)
  → IF-06 assemble_calibrated_image
  → IF-07 write_product_bundle
  → (evaluate=true) IF-08 evaluate_run
```

공유 UF: `UF-04-05 compute_two_way_delay`는 IF-04(에코 합성)와 IF-05(BP 위상 보상)가 같은 구현을 호출합니다(복제 금지). IF-04는 항상 exact로 호출하고, IF-05는 근사 예산(UF-05-09)에 따라 stop_and_go 또는 exact로 호출합니다. 따라서 결상 근사 오차는 의도한 stop-and-go 선택에서만 생깁니다. `UF-05-05 compute_azimuth_weights`는 IF-06의 보정 지도 도출에서도 재사용합니다.

P1-3(2026-12-05): IF-03 안에서는 표적마다 기본 표본 → 텍스처 → 미세 군집 순서이고, 조립 뒤 촬영 간 변위를 적용합니다. IF-05는 전체 개구와 부개구를 같은 펄스 블록 순회에서 누적합니다. 촬영 쌍은 run_scenario 2회 → IF-08 UF-08-24 evaluate_pair입니다.

P1-2(2026-12-07): polarization이 있으면 IF-03이 표적마다 기본 표본 → 텍스처 → 미세 군집을 마친 뒤, scattering 면의 점에 pol 스트림의 φ′·φ″를 붙이고 ChannelPattern을 만듭니다. 점·정준 표적의 산란 행렬은 조립 시점에 채널 원소로 접습니다. IF-04는 쌍마다 ChannelPattern을 평가해 amp·phase를 채웁니다. 네 채널은 run_scenario를 채널마다 호출한 뒤 IF-08 UF-08-30 evaluate_polarimetric_set입니다. 공유 UF `UF-01-08 compute_face_incidence_range`는 IF-01(공칭 궤적)과 IF-02(실궤적)가 함께 호출합니다.

P1-1(2026-12-10): 메시 표적(building·mesh)이 있으면 IF-01이 메시 파일을 읽어 검증하고(UF-01-09·UF-01-10), IF-03이 SceneMesh와 tri_id를 가진 Scatterers를 만듭니다(UF-03-19 ~ UF-03-21). IF-10은 블록 계획 → BVH → 블록마다 가시성 → 결맞음 사슬 → 혼합 경로 → 조립 순서로 TracedScene을 만들고(UF-10-01 ~ UF-10-11), IF-04는 그 Scatterers의 Illumination 계수를 펄스마다 곱합니다. 산란 계수 도우미 UF-03-22(결맞음 반사)·UF-03-23(쌍정 SPM)은 IF-10이 부르고, IF-08은 같은 식을 따로 구현합니다(UF-08-33·UF-08-34). 블록 크기 비교는 run_scenario를 block_deg마다 부른 뒤 UF-08-37입니다.

P1-4(2026-12-14): geo 표적이 있으면 IF-01이 검증 중에 IF-11을 불러 GeoScene을 만들고(파일 오류는 ConfigError), 그 건물과 지형을 장면 경계 계산에 넣습니다. IF-03은 geo 표적을 그 자리에서 지형 메시 표적 하나와 building 표적들로 펼쳐 P1-1 경로로 표본화하고, 지형 부산란체 중 포함 건물 윤곽 안의 점을 버립니다. 그 뒤 IF-10·IF-04·IF-05는 P1-1과 같습니다. truth_maps가 요청되면 IF-09가 IF-05 다음에 IF-12를 CPU에서 부르고, IF-07이 배열 다섯과 metadata.scene_geo·truth_maps를 씁니다. IF-08의 UF-08-38은 β⁰와 정답 지도 산출물로 대조 지표를 냅니다.


P1-5(2026-12-17): 체적 표적·bragg_wind 면·land_cover가 있으면 IF-01이 규칙을 판정하고(UF-01-12), geo 표적의 land_cover는 IF-11이 읽어 GeoScene.land_cover에 둡니다(UF-11-08·UF-11-09). IF-03은 모든 표적의 행을 만든 뒤 volume 스트림으로 체적 행을 뒤에 붙이고(UF-03-25), geo 지면 점에 분류별 모델과 수관 감쇠 행을 붙입니다(UF-03-27). IF-10은 체적 행을 가시성에만 넣고 혼합 경로에서 뺍니다. IF-04는 펄스마다 감쇠(UF-04-17)와 쌍극자·Bragg 채널 계수를 평가합니다. IF-12는 land_cover로 식생·물 재질과 수관 높이 지도를 더합니다(UF-12-05).

P2-1(2026-12-18): flight_plan이면 IF-01이 검증 중에 IF-02의 UF-02-08(비행 계획)과 UF-02-09(난류, IF-09의 turbulence 스트림)를 불러 FlightStates를 만들고, 그 궤적으로 수신창·PRF·관측 쪽·펄스 수를 정합니다. earth_curvature이면 IF-01·IF-03·IF-05가 같은 UF-03-28로 위치를 옮깁니다. IF-02는 외부 npz를 E로 옮기고(UF-02-07), 위치·속도는 Hermite, 자세는 SLERP(UF-02-10)로 펄스에 보간한 뒤, 자세 지향이면 안테나 축(UF-02-11)과 u_ref를 PlatformState에 둡니다. 빔 중심 UF-02-12는 IF-01(펄스 기본값), IF-05(UF-05-05 창), IF-06(UF-06-02)이 공유합니다. IF-04·IF-05·IF-06은 antenna_axes·aperture_ref가 있으면 그것을, 없으면 지금 식을 씁니다.

P2-2(2026-12-20): scene.atmosphere가 있으면 IF-01이 검증 중에 UF-04-21로 AtmosphereModel을 만들고(f_c의 기체 누적표·강우 계수), 굴절률이 있으면 수신창 먼 끝을 늘립니다. IF-04는 기여 계산(UF-04-14)에서 쌍마다 UF-04-25로 지연을 더하고 진폭을 줄입니다. 보상 키가 true면 IF-05 BP(UF-04-05 선택 인자)와 IF-06 K_g가 같은 UF-04-25로 되돌립니다. IF-07은 metadata.atmosphere와 P2-2 가정 문장을 쓰고, IF-08은 사슬과 따로 구현한 기준식(UF-08-50 ~ UF-08-55)으로 판정합니다. 공유 UF: UF-04-22 ~ UF-04-25는 IF-01·IF-04·IF-05·IF-06·IF-07이 같은 구현을 부릅니다.

---

## IF-01: 시나리오 config 검증과 파생량 산출

Input:  config (dict | YAML/JSON 경로), schema (ConfigSchema)
Output: validated_config (ValidatedConfig), config_usage.json (개발 도구)

[→ sequential]

├── UF-01-01: load_config_source
│     Input:  config (dict | Path) → Output: raw_config (dict)
│     Note: 경로면 YAML/JSON 파싱, dict면 깊은 복사. 구문 오류는 ConfigError(parse_error).
│     Verification Owner: UF-local
│
├── UF-01-02: normalize_with_schema          [depends on UF-01-01]
│     Input:  raw_config, schema → Output: normalized (Mapping[str, ConfigValue])
│     Note: 점 표기 키로 펼치고 미등록 키는 ConfigError, 빠진 키는 기본값 + defaulted=true, deg→rad 등 단위 변환.
│     Verification Owner: UF-local
│
├── UF-01-03: derive_radar_quantities        [depends on UF-01-02]
│     Input:  normalized → Output: derived (DerivedQuantities)
│     Note: λ, 3 dB 빔폭(0.886λ/L_a, 0.886λ/H_a), 도플러 대역, 해상도(윈도우 확폭 포함), R_min/R_max(PSF 여유 ±16 셀), 수신창 t_win·n_fast, n_rep, 해상도 셀 면적.
│     Verification Owner: UF-local
│
├── UF-01-04: check_config_rules             [depends on UF-01-03]
│     Input:  normalized, derived → Output: None | ConfigError, warnings (list)
│     Note: REQ-001의 9종 + fast 모드 raw 금지(REQ-010) 판정, Taylor nbar 부족은 경고.
│     Verification Owner: UF-local
│
├── UF-01-05: hash_config                    [depends on UF-01-02]
│     Input:  normalized → Output: config_hash (str, 64 hex)
│     Note: 정렬 키·고정 부동소수 표기 JSON 직렬화의 SHA-256.
│     Verification Owner: UF-local
│
├── UF-01-06: validate_config                [depends on UF-01-04, UF-01-05]
│     Input:  config, schema → Output: validated_config (ValidatedConfig)
│     Note: UF-01-01~05를 조립하는 공개 진입점.
│     Verification Owner: guard-rail + IF-chain
│
└── UF-01-07: audit_config_usage             [개발 도구, 실행 사슬 밖]
      Input:  schema, source_tree (Path) → Output: config_usage.json (키별 정의·읽기 위치, 단위 선언 여부)
      Note: AST 정적 분석으로 키 문자열 읽기 지점을 수집해 사문 키·단위 누락 키를 보고(REQ-025).
      Verification Owner: UF-local


P1-3 개정 (2026-12-05, 새 UF 없음, 기존 경로 불변)

- UF-01-02 normalize_with_schema: scene.seed, scene.epoch, 분포면 polygon_m [M,3]·texture·microstructure, 점표적 microstructure, processing.subaperture 키를 단위와 함께 등록합니다(deg → rad 변환 포함).
- UF-01-03 derive_radar_quantities: 3D 꼭짓점을 수신창·측면 검사에 넣고, DerivedQuantities에 density_cell_slant_m2와 subapertures를 더합니다.
- UF-01-04 check_config_rules: out_of_range(texture·microstructure·epoch), microstructure_too_large, unknown_target, ambiguous_polygon_height, outside_beam, outside_processed_aperture, missing_subaperture 규칙을 더합니다. GRID_SURFACE_HEIGHT_MISMATCH는 P0 형식 면에만 적용합니다.
- UF-01-05 hash_config: 사용자가 주지 않은 새 최상위 키(scene.seed, scene.epoch, processing.subaperture)는 해시 직렬화에서 빼서 P0 config의 config_hash를 유지합니다.


P1-2 추가 (2026-12-07)

└── UF-01-08: compute_face_incidence_range    [UF-03-06 FaceFrame 사용] (IF-01·IF-02 공유)
      Input:  FaceFrame (origin, normal float64 [3], uv float64 [M,2] m), pos_m float64 [K,3] m (공칭 또는 실궤적) → Output: (θ_min, θ_max) float64 rad | None (앞면 펄스 없음), n_front_pulses int
      Note: 면 위 모든 점에서 cos θ = h_k/|p_k − x|(h_k = n̂·(p_k − origin))라 앞뒤 판정은 면 전체에 같음. 앞면 펄스마다 θ_max는 꼭짓점 최대 거리, θ_min은 면에 내린 발이 다각형 안이면 0, 밖이면 경계 최단거리로 정확히 구함(UF 설계 2026-12-07: 펄스·꼭짓점 표본 근사를 정확 극값으로 바꿈).
      Verification Owner: UF-local

P1-2 개정 (2026-12-07, 기존 경로 불변)

- UF-01-02 normalize_with_schema: radar.polarization(enum, 기본값 없음), 분포면 scattering·material 하위 키, 정준 표적 orientation_deg, 점표적 scattering_matrix를 단위와 함께 등록합니다. 복소수 형 [re, im]을 더합니다. scattering 면에서는 sigma0_db를 필수에서 뺍니다.
- UF-01-03 derive_radar_quantities: DerivedQuantities.polarization과 face_incidence_rad(scattering 면마다 공칭 궤적으로 UF-01-08)를 더합니다.
- UF-01-04 check_config_rules: conflicting_fields(material의 name·eps 공존 포함), missing_required(키 조합·polarization 필요·material의 name과 eps 모두 없음), unknown_key(dihedral 밖 orientation_deg), non_reciprocal, degenerate_parameter, model_out_of_validity(ks·기울기·재질·θ_loc), out_of_range·non_finite(새 수치 키) 규칙과 경고 DIELECTRIC_EXTRAPOLATED·OH_KL_OUTSIDE_DATA·OH_MV_OUTSIDE_DATA·OH_LOW_INCIDENCE(Q-28)를 더합니다.
- UF-01-05 hash_config: P1-2 키는 기본값이 없어 주지 않으면 정규화본에 없으므로 기존 config_hash가 그대로입니다.


P1-1 추가 (2026-12-10)

[→ sequential: UF-01-02 정규화 중 inline·파일 메시 표적마다 UF-01-09, UF-01-04 뒤 UF-01-10]

├── UF-01-09: load_mesh_source
│     Input:  mesh target spec ({vertices_m float64 [V,3] m, triangles int [T,3], triangle_groups?} | {file: str, units_m: float64 > 0, transform?: {translate_m float64 [3] m, yaw_deg float64}}), 기준 디렉터리 Path(config 파일 위치, dict면 작업 디렉터리) → Output: MeshSource | ConfigError
│     Note: OBJ는 v·f·usemtl만 읽음(f는 v, v/vt, v//vn, v/vt/vn와 음수 상대 인덱스, 다각형은 첫 꼭짓점 기준 부채꼴). 빈 줄·#·mtllib·o·g·s·vt·vn은 조용히 무시하고, 그 밖의 문장은 개수를 세어 MESH_SKIPPED_STATEMENTS. STL은 ASCII(solid·facet 문법)와 binary(80바이트 머리 + 삼각형 수 × 50바이트, 파일 길이 일치로 판별). 저장 법선과 감김 법선이 90° 넘게 어긋난 삼각형이 1 %를 넘으면 MESH_NORMAL_MISMATCH. 좌표 × units_m → yaw_deg(z축) → translate_m. 파일 바이트 sha256 기록. 없는 파일 source_unreadable, 다른 확장자 unsupported_format, 문법 오류 parse_error(detail에 줄 번호).
│     Verification Owner: UF-local
│
└── UF-01-10: check_mesh_rules              [depends on UF-01-03, UF-01-09]
      Input:  normalized (Mapping[str, ConfigValue]), DerivedQuantities(meshes, mesh_face_incidence_rad, processed_aperture_rad) → Output: None | ConfigError, warnings list[(code, detail)]
      Note: P1-1 경계 조건표의 규칙을 판정하고 violated_rule 이름은 표 그대로 씀: 밑면 단순 다각형·반시계·꼭짓점 ≥ 3, height > 0, walls 길이, 인덱스 범위·중복, 삼각형 넓이 ≥ 1e-6 m², 장면 삼각형 ≤ 2·10⁶, 그룹 surface, smooth 면의 material·금지 키, raytracing 키 조합(메시 없음 unknown_key, max_order 없음 missing_required), polarization 필요, block_deg ∈ (0, Ψ], ray_spacing_lambda ∈ (0, 2], 메시 rough scattering 면의 θ_loc 하한(Oh 10°).
      Verification Owner: UF-local

P1-1 개정 (2026-12-10, 메시 표적이 없으면 경로 불변)

- UF-01-02 normalize_with_schema: building·mesh 표적, surface(rough·smooth), raytracing 하위 키를 단위와 함께 등록합니다(yaw_deg·block_deg는 deg로 받고 내부 rad). raytracing의 shadow·update·ray_spacing_lambda 기본값은 raytracing이 있을 때만 채웁니다.
- UF-01-03 derive_radar_quantities: DerivedQuantities에 meshes(UF-01-09), raytracing_block_deg(사용자 값, 없으면 {0.8°, 0.4°, 0.2°, 0.1°, 0.05°, 0.025°} 중 처리 개구 Ψ 이하인 가장 큰 값, 그것도 없으면 Ψ. update = pulse면 None), mesh_face_incidence_rad(메시 rough scattering 면마다 공칭 궤적으로 UF-01-08)를 더합니다. 수신창·측면 검사에 메시 꼭짓점을 넣고, max_order ≥ 2면 수신창 먼 끝을 (max_order − 1)·D/2 넓힙니다(D = 메시 경계 상자 대각선).
- UF-01-04 check_config_rules: 메시 rough 면은 face_incidence 검사(상한 포함)에서 빼고 UF-01-10이 하한만 판정합니다. 그 밖의 규칙은 그대로입니다.
- UF-01-08 compute_face_incidence_range: building 벽·지붕 다각형은 그대로 쓰고, inline·파일 메시는 그룹마다 삼각형별 결과의 최솟값·최댓값을 냅니다.


P1-4 추가 (2026-12-14)

[→ sequential: UF-01-03 안에서 geo 표적이면 IF-11(UF-11-07) → DerivedQuantities.geo_scene, UF-01-10 뒤 UF-01-11]

└── UF-01-11: check_geo_rules               [depends on UF-01-03, UF-11-07]
      Input:  normalized (Mapping[str, ConfigValue]), DerivedQuantities(geo_scene) → Output: None | ConfigError
      Note: geo 표적이 하나까지인지(둘 이상이면 conflicting_fields), frame.lat0_deg·lon0_deg가 기본값이 아닌지(missing_required), region 중심이 frame 원점에서 5 km 안인지(out_of_range), ground가 rough인지(conflicting_fields), truth_maps 요청에 geo 표적이 있는지(missing_required)를 판정합니다. 파일·CRS·nodata 오류는 IF-11이 이미 ConfigError로 냈습니다.
      Verification Owner: UF-local

P1-4 개정 (2026-12-14, geo 표적이 없으면 경로 불변)

- UF-01-02 normalize_with_schema: geo 표적(dem·buildings·region·ground·walls·roof·height_rule)을 단위와 함께 정규화합니다. surface의 density 기본값은 10입니다. PRODUCT_NAMES에 truth_maps를 더합니다.
- UF-01-03 derive_radar_quantities: geo 표적이면 IF-11을 불러 DerivedQuantities.geo_scene을 채우고, 그 건물·지형을 장면 경계(수신창, 측면 검사, P11-D11 다중 반사 여유)와 mesh_face_incidence_rad(메시 rough scattering 면)에 building·mesh 표적과 같이 넣습니다.
- UF-01-10 check_mesh_rules: geo 표적을 메시 표적 부류로 셉니다(raytracing.max_order 필수, raytracing 허용). 펼친 건물·지형의 삼각형을 장면 삼각형 상한에 넣습니다.


P1-5 추가 (2026-12-17)

[→ sequential: UF-01-10, UF-01-11 뒤 UF-01-12]

└── UF-01-12: check_volume_water_rules       [depends on UF-01-03, UF-01-08, UF-11-07]
      Input:  normalized (Mapping[str, ConfigValue]), DerivedQuantities(face_incidence_rad, mesh_face_incidence_rad, geo_scene) → Output: None | ConfigError
      Note: 체적 표적 범위(h_v (0, 60] m, κ_e (0, 10] dB/m, γ⁰_v [−40, 0] dB → out_of_range), radar.polarization 필요(missing_required), ground rough(smooth면 conflicting_fields), 다른 다각형 표적과의 겹침(polygons_overlap → conflicting_fields). bragg_wind: material water(invalid_choice), U10 [2, 20] m/s·풍향 [0, 360)(out_of_range), 국부 입사각 [20°, 70°](model_out_of_validity, 메시 rough 면은 하한만). geo land_cover: 영역 안 코드에 water·volume이 있으면 radar.polarization 필요. 영역에 없는 코드의 분류는 판정하지 않음
      Verification Owner: UF-local

P1-5 개정 (2026-12-17, 새 키가 없으면 경로 불변)

- UF-01-02 normalize_with_schema: kind volume 표적(vertices·base_z_m·canopy_height_m·extinction_db_per_m·gamma0_db·density·ground), scattering model bragg_wind(u10_m_s m/s, wind_dir_deg deg), geo.land_cover(file·canopy_height·classes)를 단위와 함께 등록합니다. 체적 density 기본값은 10입니다.
- UF-01-03 derive_radar_quantities: volume_cell_m2를 채우고, 체적 표적의 윗면 꼭짓점(바닥 + h_v)을 장면 경계(수신창, 측면 검사)에 넣습니다. geo land_cover는 IF-11(UF-11-07)이 GeoScene에 채웁니다.
- UF-01-08 compute_face_incidence_range: bragg_wind 면(체적 표적 바닥 포함)의 국부 입사각 범위를 다른 scattering 면과 같이 냅니다.

P2-1 추가 (2026-12-18)

└── UF-01-13: check_platform_p21_rules       [depends on UF-01-03, UF-02-08, UF-02-09, UF-03-28]
      Input:  normalized (Mapping[str, ConfigValue]), DerivedQuantities(flight_states, earth_curvature) → Output: None | ConfigError
      Note: flight_plan·turbulence·attitude.antenna·mount_squint_deg·earth_curvature·platform_attitude 키의 범위와 조합(P2-1 경계 조건표). out_of_range(범위, 진입 + 이탈 > duration_s, 크랩 > 30°, 기준점 50 km 밖), missing_required(자세 출처 없음, platform_attitude에 자세 없음, flight_plan 없는 platform_flight), conflicting_fields(flight_plan과 직선 키, velocity와 mount_squint ≠ 0, 자세 지향과 truth_maps). 자세 지향의 부개구는 center를 ψ_c 기준으로 보고 outside_beam·outside_processed_aperture를 판정합니다(식 불변). 외부 npz 자세 열 유무는 파일을 열어 확인합니다.
      Verification Owner: UF-local

P2-1 개정 (2026-12-18, 새 키가 없으면 경로 불변)

- UF-01-02 normalize_with_schema: platform.mode flight_plan, platform.flight_plan(start·course_deg·airspeed_mps·wind·segments·sample_rate_hz·turbulence), platform.attitude.antenna, radar.mount_squint_deg, scene.earth_curvature, output.products platform_attitude를 단위와 함께 등록합니다. flight_plan이면 platform.position_m·speed_mps·heading_deg를 필수에서 뺍니다. 사용자가 주지 않은 새 키는 정규화본에 넣지 않습니다(config_hash 유지).
- UF-01-03 derive_radar_quantities: flight_plan이면 UF-02-08·UF-02-09(IF-09의 turbulence 스트림)로 FlightStates를 만들어 derived.flight_states에 두고, 수신창·PRF·관측 쪽·펄스 수를 공칭 직선 대신 그 궤적으로 구합니다. pulse_rule = beam_centre면 격자 중심의 UF-02-12 결과로 t0·n_pulses 기본값을 정합니다(P21-D5). earth_curvature면 장면 경계 점을 UF-03-28로 옮겨 씁니다.
- UF-01-04 check_config_rules: PRF·단일 PRI 규칙의 기하를 flight_plan이면 생성 궤적에서 구합니다(규칙 이름 불변).

P2-2 추가 (2026-12-20)

└── UF-01-14: check_atmosphere_rules         [depends on UF-01-03, UF-04-22, UF-04-23]
      Input:  normalized (Mapping[str, ConfigValue]), DerivedQuantities(수신창 경계 점, 궤적) → Output: None | ConfigError
      Note: scene.atmosphere 하위 블록·키의 범위와 조합(P2-2 경계 조건표). out_of_range(surface_n, scale_height_m, rho0_gm3, rate_mm_h, height_m, 안테나·경계 점 높이 > 100 km), missing_required(하위 블록 없음, rain 키 하나 없음, rain인데 radar.polarization 없음), conflicting_fields(scene.atmosphere 없이 processing.atmosphere_compensation). 판정 순서는 REQ-057·REQ-058 수락의 순서를 따릅니다.
      Verification Owner: UF-local

P2-2 개정 (2026-12-20, scene.atmosphere가 없으면 경로 불변)

- UF-01-02 normalize_with_schema: scene.atmosphere(refractivity.surface_n N-unit, refractivity.scale_height_m m, gases.rho0_gm3 g/m³, rain.rate_mm_h mm/h, rain.height_m m)와 processing.atmosphere_compensation(bool)을 단위와 함께 등록합니다. 하위 블록을 주고 키를 생략하면 기본값(315, 7350, 7.5)을 넣고, 보상 키는 scene.atmosphere가 있을 때만 기본 true를 넣습니다. 사용자가 주지 않은 대기 키는 정규화본에 넣지 않습니다(config_hash 유지).
- UF-01-03 derive_radar_quantities: UF-01-14를 통과하면 UF-04-21로 AtmosphereModel을 만들어 derived.atmosphere에 둡니다. refractivity가 있으면 수신창 먼 끝을 ΔL_max·1.01만큼 늘리고 derived.atmosphere_window_m에 기록합니다(P22-D4). t_win_s·n_fast는 늘린 창으로 구합니다.
- UF-01-04 check_config_rules: 단일 PRI 규칙을 늘린 창으로 판정합니다(규칙 이름 불변).

---

## IF-02: 플랫폼 궤적 생성·보간

Input:  validated_config (ValidatedConfig), state_vectors (StateVectors | None)
Output: platform_state (PlatformState)

[→ sequential, 단 UF-02-02와 UF-02-03·04는 mode에 따라 택일]

├── UF-02-01: generate_pulse_times
│     Input:  PRF (Hz), n_pulses (int), t0 (s) → Output: t_s (float64 [K])
│     Note: t_k = t0 + k/PRF, float64로 직접 계산(누적합 금지).
│     Verification Owner: UF-local
│
├── UF-02-02: generate_straight_trajectory   [depends on UF-02-01] (mode=straight_line)
│     Input:  start_pos_m [3], speed_mps, heading_rad, t_s → Output: pos_m [K,3], vel_mps [K,3]
│     Note: 등속 수평 직선, 해석식.
│     Verification Owner: UF-local
│
├── UF-02-03: check_state_vectors            (mode=external)
│     Input:  state_vectors → Output: state_vectors (검증본) | TrajectoryError
│     Note: 단조 증가, 표본율 ≥ 50 Hz, 유한값, 속도 [50, 300] m/s, 고도 [500, 15000] m.
│     Verification Owner: UF-local
│
├── UF-02-04: interpolate_hermite_states     [depends on UF-02-01, UF-02-03]
│     Input:  state_vectors, t_s → Output: pos_m [K,3], vel_mps [K,3] | TrajectoryError
│     Note: 구간별 3차 Hermite(위치·속도 사용), 속도는 다항식 미분. 범위 밖 첫 펄스 시각으로 TrajectoryError.
│     Verification Owner: UF-local
│
├── UF-02-05: check_trajectory_geometry      [depends on UF-02-02 | UF-02-04]
│     Input:  pos_m, vel_mps, validated_config → Output: None | ConfigError
│     Note: 실궤적의 최대 속도·최대 경사거리로 PRF ≥ 1.2·도플러 대역, 2R_max/c + tp ≤ 1/PRF를 재판정(IF-01과 같은 규칙 이름), 모든 펄스에서 장면·격자 경사거리 범위가 고정 수신창 안에 드는지 검사.
│     Verification Owner: UF-local
│
└── UF-02-06: build_platform_state           [depends on UF-02-05]
      Input:  validated_config, state_vectors → Output: platform_state (PlatformState)
      Note: mode 분기와 UF-02-01~05 조립, frame 부착, 입력 출처 모호성 검사.
      Verification Owner: guard-rail + IF-chain

P1-2 개정 (2026-12-07): UF-02-05 check_trajectory_geometry — scattering 면의 θ_loc 범위를 실궤적으로 UF-01-08에서 다시 구해, IF-01과 같은 규칙(model_out_of_validity)으로 재판정합니다.

P1-1 개정 (2026-12-10): UF-02-05 check_trajectory_geometry — 메시 rough scattering 면은 θ_loc 하한만 실궤적으로 재판정합니다(상한은 IF-10의 MESH_FACE_GRAZING). 수신창 재검사에 메시 꼭짓점과 다중 반사 여유를 넣습니다.


P1-4 개정 (2026-12-14): UF-02-05 check_trajectory_geometry — 실궤적 재판정(PRI·수신창, 메시 rough 면 θ_loc 하한)에 GeoScene의 건물·지형을 building·mesh 표적과 같이 넣습니다.


P1-5 개정 (2026-12-17): UF-02-05 check_trajectory_geometry — bragg_wind 면의 국부 입사각 [20°, 70°]를 실궤적으로 재판정하고(model_out_of_validity), 수신창 재검사에 체적 표적 윗면 꼭짓점을 넣습니다.

P2-1 추가 (2026-12-18)

├── UF-02-07: convert_external_frame         (mode=external)
│     Input:  npz 내용(t_s, frame ∈ {enu, ecef, geodetic}, pos/vel 또는 lat·lon·h·vel_ned, 자세 열?), frame(EnuFrame) → Output: state_vectors(E, attitude_rad [M,3] | None) | ConfigError
│     Note: ecef는 R_{E←ECEF}(X − X0)와 속도 회전, geodetic은 측지 → ECEF → E와 NED(a) 속도 회전(UF-06-04와 같은 WGS84 식). 자세 열은 deg → rad. frame 없음·enu·자세 열 없음이면 입력 배열을 그대로 돌려줍니다(비트 동일).
│     Verification Owner: UF-local
│
├── UF-02-08: generate_flight_plan           (IF-01이 호출)
│     Input:  flight_plan spec(정규화본), frame → Output: (state_vectors 공칭 E, nominal_attitude_rad [M,3], segments, crab_rad [M])
│     Note: 비행 높이 3차원 속도 기준. level = 일정 타원체 높이 측지선(표본별 W_⊥(t)로 크랩), turn = 측지선 기준 선회율 g tanφ/V_a와 일정 롤 속도 진입·이탈, climb = 일정 피치율 진입·이탈. 구간 경계에서 위치·속도 연속. 공칭 자세 = (롤 = 경사각, 피치 = 경로각, 요 = 대기 속도 방향).
│     Verification Owner: UF-local
│
├── UF-02-09: generate_turbulence            [depends on UF-02-08] (IF-01이 호출)
│     Input:  turbulence spec, 공칭 states·attitude, V_a, rng(turbulence 스트림) → Output: FlightStates(위치 편차·자세 섭동을 더한 states, 실현 통계)
│     Note: 축(앞, 오른쪽, 아래)마다 Dryden 돌풍(MIL-F-8785C 길이 규약) → H_r(T_r) → 경로 유지 1/T_ap로 δp, 자세는 1차 Gauss-Markov. 연속계 정확 이산화(행렬 지수, Van Loan). 원문 대조(P21-D10)는 2026-12-19에 끝남: MIL-F-8785C 3.7.1.2 식·3.7.2.1 L과 일치.
│     Verification Owner: UF-local
│
├── UF-02-10: interpolate_attitude           [depends on UF-02-01]
│     Input:  attitude_rad [M,3], t_s [M], t_k [K] → Output: attitude_rad [K,3] | TrajectoryError
│     Note: ZYX 오일러 → 단위 사원수 → 구간별 SLERP(짧은 호) → ZYX. 외삽 없음. 롤·피치 한계 밖은 TrajectoryError(첫 시각).
│     Verification Owner: UF-local
│
├── UF-02-11: build_antenna_axes             [depends on UF-02-10]
│     Input:  pos_m [K,3](E), attitude_rad [K,3], frame, mount(L, s_m, look_side), antenna ∈ {body_fixed, stabilized} → Output: antenna_axes [K,3,3] | TrajectoryError
│     Note: d = R_{E←ECEF}·R_{ECEF←NED(a_k)}·C_b^n·b_b(stabilized면 C_b^n = R_z(ψ)), a = ∂b_b/∂s_m 같은 회전, e = d × a. d의 아래 성분 < sin 5°인 펄스는 TrajectoryError.
│     Verification Owner: UF-local
│
└── UF-02-12: find_beam_centre               (IF-01·IF-05·IF-06 공유)
      Input:  pos_m [K,3], vel_mps [K,3], along_axes [K,3](antenna_axes[:, 0], 없으면 A9 u_along = v/|v|. UF 설계 2026-12-18), points [P,3] → Output: (u_ref [3], BeamCentre)
      Note: u_ref = 전체 펄스 수평 속도 방향 평균(단위). 점마다 |d̂_k·a_k| 최소 펄스 k_c(같으면 앞), ψ_c = 그 펄스 시선과 u_ref ⟂ 면 사이 사각. 첫·끝 펄스의 ψ도 돌려줘 개구 덮임 판정에 씁니다. 펄스 블록 × 점 묶음으로 나눠 메모리가 묶음 크기에 묶입니다.
      Verification Owner: UF-local

P2-1 개정 (2026-12-18, 새 키가 없으면 경로 불변)

- UF-02-03 check_state_vectors: UF-02-07로 옮긴 뒤 ENU 값으로 속도·고도를 검사하고, 자세가 있으면 롤·피치 한계를 검사합니다.
- UF-02-04 interpolate_hermite_states: flight_plan이면 derived.flight_states.states를 같은 식으로 보간합니다.
- UF-02-05 check_trajectory_geometry: flight_plan의 실궤적 재판정 규칙은 그대로이고, earth_curvature면 옮긴 장면 점을 씁니다.
- UF-02-06 build_platform_state: mode에 flight_plan을 더하고, 자세가 있으면 UF-02-10, attitude.antenna ≠ velocity면 UF-02-11, flight_plan이거나 자세 지향이면 UF-02-12의 u_ref로 PlatformState 선택 필드를 채웁니다. API 상태 벡터에 자세가 없는데 자세 지향이면 ConfigError(missing_required).

---

## IF-03: 장면·표적 구성

Input:  validated_config (scene.targets, derived.resolution_cell_area_m2), rng_scene (Generator)
Output: scatterers (Scatterers)

[‖ parallel: 표적 종류별 생성은 독립. 단 rng_scene 소비 순서는 targets 목록 순서로 고정]

├── UF-03-01: compute_canonical_rcs
│     Input:  kind ∈ {plate, dihedral, trihedral, sphere}, dims_m, f_c_hz → Output: sigma_m2 (float64) | SceneError
│     Note: 4πA²/λ², 8πa²b²/λ², 4πa⁴/(3λ²), πr²; 최소 치수 < 10λ이면 SceneError.
│     Verification Owner: UF-local
│
├── UF-03-02: build_point_targets            [canonical은 UF-03-01 결과 사용]
│     Input:  point/canonical target specs → Output: partial Scatterers (pos, sigma, phase0=0, pattern_id)
│     Note: 위치·σ 검증, canonical은 피크 RCS를 σ로 쓰는 점산란체로 변환.
│     Verification Owner: UF-local
│
├── UF-03-03: sample_surface_scatterers
│     Input:  polygon_m [P,2], z_m, sigma0_db, density, cell_area_m2, rng_scene → Output: partial Scatterers
│     Note: N = ceil(density·면적/셀 면적), 다각형 안 균일 위치, σ_i = σ⁰·면적/N, phase0 균일 [0, 2π).
│     Verification Owner: UF-local
│
├── UF-03-04: build_aspect_patterns
│     Input:  pattern specs (isotropic | halfspace(normal, sigma)) → Output: tuple[AspectPattern], pattern_id 매핑
│     Note: halfspace는 los·normal > 0일 때 σ, 아니면 0.
│     Verification Owner: UF-local
│
└── UF-03-05: assemble_scatterers            [depends on UF-03-02, UF-03-03, UF-03-04]
      Input:  partial Scatterers 목록, patterns → Output: scatterers (Scatterers, targets 기록 포함)
      Note: 연결·TargetRecord 인덱스 부여, 0개면 EMPTY_SCENE 경고.
      Verification Owner: guard-rail + IF-chain


P1-3 추가 (2026-12-05)

[→ sequential: 표적 목록 순서. 표적 안에서는 면 좌표계 → 개수 규칙 → 기본 표본 → 텍스처 → 미세 군집. 장면 조립 뒤 촬영 간 변위]

├── UF-03-06: build_face_frame
│     Input:  polygon_m float64 [M,3] m (M ≥ 3), 또는 P0 형식 [M,2] + z_m → Output: FaceFrame | SceneError
│     Note: Newell 법선(꼭짓점이 반시계로 보이는 쪽이 앞면), 꼭짓점의 평면 거리 최대 ≤ 1 mm, u = East의 면 투영(|n·East| > 0.9면 North), v = n × u, 면 좌표 꼭짓점과 참 면적. 동일 평면 위반은 "non-planar polygon", 자기교차·면적 0은 "invalid polygon".
│     Verification Owner: UF-local
│
├── UF-03-07: select_density_cell_area
│     Input:  target spec, scene.seed 유무 (bool), DerivedQuantities → Output: cell_area_m2 (float64 > 0), density_rule ∈ {ground_cell_p0, slant_cell}
│     Note: 3D 다각형·texture·microstructure 중 하나를 쓰거나 scene.seed가 있으면 slant_cell(density_cell_slant_m2), 아니면 ground_cell_p0(resolution_cell_area_m2).
│     Verification Owner: UF-local
│
├── UF-03-08: sample_face_scatterers          [depends on UF-03-06, UF-03-07]
│     Input:  FaceFrame, sigma0_db, density, cell_area_m2, rng_scene → Output: partial Scatterers (pos float64 [N,3], σ, phase0, 패턴 참조 face:<id>)
│     Note: N = ceil(density·A/cell), 면 좌표 ear-clip 삼각형을 면적 비례로 고른 뒤 균일 표본, pos = origin + a·u + b·v. σ_i = σ⁰·A/N(합 상대오차 ≤ 1e-12), phase0 균일 [0, 2π). P0 형식 면은 UF-03-03을 그대로 씀.
│     Verification Owner: UF-local
│
├── UF-03-09: apply_gamma_texture             [depends on UF-03-08 또는 UF-03-03]
│     Input:  σ float64 [N], pos float64 [N,3], FaceFrame, texture {nu, patch_m}, rng_scene → Output: σ_tex float64 [N], texture record
│     Note: 면 좌표 bbox를 patch_m 격자로 나누고 패치마다 τ ~ Gamma(ν, 1/ν)를 행 우선으로 뽑아 σ_i·τ(patch(i)). 패치 수 > 10⁷이면 SceneError.
│     Verification Owner: UF-local
│
├── UF-03-10: expand_microclusters            [depends on UF-03-08/09 또는 UF-03-02]
│     Input:  partial Scatterers (N), axes (u, v, n) float64 [3] ×3, microstructure {m, size_m}, rng_scene → Output: partial Scatterers (m·N)
│     Note: 점 i를 m개로 바꿈: pos_i + 축 변환한 U(−D/2, D/2)³, 위상 독립 U[0, 2π), σ_i/m. 부모 i의 미세점은 연속 배치(부모 순서 유지).
│     Verification Owner: UF-local
│
└── UF-03-11: apply_epoch_displacement        [depends on UF-03-05]
      Input:  Scatterers, epoch {sigma_m [3], targets}, rng_epoch → Output: Scatterers (pos만 바뀜)
      Note: 지정 표적의 index slice 순서대로 N(0, diag σ²) [n,3]을 뽑아 더함. sigma_m가 모두 0이면 뽑지 않고 입력과 비트 동일.
      Verification Owner: UF-local

개정: UF-03-05 assemble_scatterers — 3D 면에 halfspace 패턴 `face:<id>`(FaceFrame.normal)를 자동으로 붙이고, TargetRecord 추가 필드를 채우고, P1 키를 쓰면 장면 전체 점 수 ≤ 10⁷를 검사합니다(Verification Owner 그대로).


P1-2 추가 (2026-12-07)

[→ sequential: 유전율은 실행마다 한 번. 면 점의 φ′·φ″는 표적 목록 순서. 채널 진폭은 IF-04가 펄스마다 UF-03-17을 부름]

├── UF-03-12: compute_dielectric_constant
│     Input:  material spec ({name, soil{mv, sand_pct, clay_pct} | water{salinity_ppt, temp_c}} | {eps: [ε′, ε″]}), f_c_hz float64 → Output: MaterialRecord
│     Note: 토양 Hallikainen 1985 다항식(1.4·6·8·10 GHz 행 사이 계수 선형 보간, 1.0 ~ 1.4 GHz는 1.4 GHz 행, 10 GHz 초과는 10 GHz 행 + extrapolated), 물 Klein-Swift 1977 Debye(S = 0 증류수 식, S > 0 해수 식, f_c ≥ 8 GHz나 적합 범위 밖이면 extrapolated), 콘크리트·아스팔트 ITU-R P.2040-4 Table 3 식(model itu_p2040_4), metal → pec, 사용자 ε 그대로. 계수표는 출처 표 번호·쪽과 함께 둠(P1-A13, Q-28).
│     Verification Owner: UF-local
│
├── UF-03-13: compute_fresnel_coefficients
│     Input:  eps complex128 | pec, theta_rad float64 [n] ∈ [0, π/2) → Output: R_h, R_v complex128 [n]
│     Note: R_h = (cos θ − √(ε − sin²θ))/(cos θ + √(ε − sin²θ)), R_v = (ε cos θ − √(ε − sin²θ))/(ε cos θ + √(ε − sin²θ)), 감쇠 쪽 분기의 복소 제곱근. pec면 R_h = −1, R_v = +1.
│     Verification Owner: UF-local
│
├── UF-03-14: compute_surface_backscatter     [depends on UF-03-12, UF-03-13]
│     Input:  ScatteringSpec, MaterialRecord, k_rad_per_m float64, theta_loc float64 [n] → Output: sigma0_hh, sigma0_vv, sigma0_hv float64 [n] ≥ 0, u_hh, u_vv complex128 [n] (|u| = 1, Bragg 위상), rho complex128 [n] (|ρ| ≤ 1)
│     Note: SPM 1차(gaussian·exponential, α_hh = R_s, α_vv = R_p, pec 극한 α_hh = −1, α_vv = −(1 + sin²θ)/cos²θ, σ⁰_hv = 0, ρ = 1), Oh 1992(p, q, g, Γ0, Γ_h, Γ_v; u는 같은 θ·ε의 SPM 위상, ρ = rho_hhvv 또는 1).
│     Verification Owner: UF-local
│
├── UF-03-15: compute_local_polarization_frame
│     Input:  normal float64 [3], los_unit float64 [n,3] (산란체 → 레이더) → Output: theta_loc float64 [n], beta_rad float64 [n], front bool [n]
│     Note: k̂ = −los, θ_loc = arccos(n̂·los), 국부 h_l = n̂ × k̂ / |n̂ × k̂|와 레이더 h = ẑ × k̂ / |ẑ × k̂| 사이의 k̂축 회전각 β(부호 규약은 BSA, UF 설계에서 고정). 수평면이면 β = 0, 법선과 시선이 평행하면 β = 0으로 둠.
│     Verification Owner: UF-local
│
├── UF-03-16: draw_polarimetric_phases
│     Input:  표적별 점 수 (scattering 면만, 미세점 포함, 표적 목록 순서), N int, rng_pol (Generator) → Output: pol_phase_rad float64 [N,2]
│     Note: 표적마다 [n] φ′ → [n] φ″를 U[0, 2π)로 뽑아 그 표적의 index slice에 둠. 나머지 행은 0. 채널과 무관한 순서.
│     Verification Owner: UF-local
│
├── UF-03-17: evaluate_channel_amplitude      [depends on UF-03-14, UF-03-15] (ChannelPattern.evaluate_complex 본체, IF-04가 펄스마다 호출)
│     Input:  channel ∈ {HH, HV, VH, VV}, ScatteringSpec, MaterialRecord, k, normal float64 [3], los_unit float64 [n,3], sigma_m2 float64 [n], phase0_rad float64 [n], pol_phase_rad float64 [n,2] → Output: sigma_eff_m2 float64 [n] ≥ 0, phase_rad float64 [n]
│     Note: 국부 성분 a_hh = √σ⁰_hh·u_hh·e^{jφ}, a_vv = √σ⁰_vv·u_vv·(|ρ|·e^{jφ} + √(1 − |ρ|²)·e^{jφ′})(ρ의 위상은 u에 반영), a_hv = √σ⁰_hv·e^{jφ″}(P1-A10·P1-A11). S_radar = R(β)·S_loc·R(β)ᵀ에서 채널 원소 m을 골라 sigma_eff = sigma_m2·|m|², phase = arg m. front가 아니면 sigma_eff = 0.
│     Verification Owner: UF-local
│
└── UF-03-18: apply_target_scattering_matrix
      Input:  point·canonical spec (shape, orientation_deg | None, scattering_matrix | None), channel → Output: S complex128 [2,2], gain float64 = |S_pq|² ≥ 0, phase_shift_rad float64 = arg S_pq
      Note: 정준 표적은 BSA 이론 행렬(삼면각·평판·구 diag(1, 1), 이면각 [[cos 2ψ, sin 2ψ], [sin 2ψ, −cos 2ψ]]), 점표적은 사용자 행렬 또는 diag(1, 1). S_pq = 0이면 phase_shift = 0. 적용(σ_i·gain, phase0_i + phase_shift)은 UF-03-05가 미세 군집 뒤 최종 점에 함(UF 설계 2026-12-07: 미세점 위상이 기본 위상을 대체하므로 UF-03-02 시점 적용은 미세 군집 표적의 채널 위상을 잃음 — CHAIN BREAK 수정).
      Verification Owner: UF-local

P1-2 개정 (2026-12-07, polarization이 없으면 경로 불변)

- UF-03-02 build_point_targets: polarization이 있으면 점·정준 표적마다 UF-03-18로 S·channel을 정해 TargetRecord에 기록합니다. σ·위상 적용은 UF-03-05가 합니다.
- UF-03-04 build_aspect_patterns: scattering 면마다 ChannelPattern(채널, ScatteringSpec, MaterialRecord, k, 면 법선)을 만듭니다. 그 면에는 halfspace `face:<id>` 대신 이 패턴을 붙입니다.
- UF-03-07 select_density_cell_area: scattering 면은 slant_cell 규칙을 씁니다.
- UF-03-08 sample_face_scatterers: scattering 면이면 σ_i = A_true/N(단위 σ⁰)입니다. P0 형식 수평 다각형도 scattering이면 FaceFrame 경로로 표본화합니다.
- UF-03-05 assemble_scatterers:
  - polarization이 있으면 UF-03-12로 재질마다 MaterialRecord를 만들고, UF-03-16으로 pol_phase_rad를 붙입니다.
  - 점·정준 표적은 미세 군집 뒤 최종 점에 UF-03-18의 σ_i·gain, phase0_i + phase_shift를 적용합니다.
  - sigma0_db 면은 HV·VH면 σ = 0으로 둡니다(P1-A16).
  - TargetRecord에 material·scattering·scattering_matrix·channel을 기록합니다.


P1-1 추가 (2026-12-10)

[→ sequential: 표적 목록 순서. building은 UF-03-19 → 다각형마다 P1-3 면 경로(UF-03-06 ~ UF-03-09), mesh는 삼각형마다 UF-03-21. SceneMesh(UF-03-20)는 표본화 전에 만들어 tri_id 번호를 정함. UF-03-22·UF-03-23은 IF-10이 부르는 도우미]

├── UF-03-19: build_building_polygons
│     Input:  building spec (footprint_m float64 [M,2] m 반시계, base_z_m float64 m, height_m float64 m > 0, walls surface | list[surface] [M], roof surface), target_id str → Output: list[FacePolygon(face_id: str, vertices_m float64 [4 | M, 3], surface spec)] (벽 M개 → 지붕 1개)
│     Note: 벽 i = 밑면 변 (P_i, P_{i+1})의 사각형 [P_i@base, P_{i+1}@base, P_{i+1}@top, P_i@top](바깥에서 반시계라 법선이 바깥), 지붕 = 밑면 다각형 @top(위에서 반시계라 법선 +z). 바닥 없음. face_id `<id>:wall:<i>`, `<id>:roof`.
│     Verification Owner: UF-local
│
├── UF-03-20: build_scene_mesh               [depends on UF-03-19, UF-03-06]
│     Input:  표적 목록 순서의 면 다각형(building, 평면 분포면 2D·3D)과 MeshSource(inline·파일), 면별 surface spec과 MaterialRecord → Output: SceneMesh, poly_tri_map dict[face_id, int32 [n_ear]] (다각형의 ear-clip 삼각형 → SceneMesh 삼각형 번호)
│     Note: 다각형은 UF-03-06·UF-03-08과 같은 ear-clip 삼각분할(같은 삼각형 순서)로 넣어 tri_id가 P1-3 표본화의 삼각형 선택과 맞음. 감김 법선 = 정규화한 (b − a) × (c − a), 넓이 = 그 길이/2. MeshFace.reflector = material is not None. 꼭짓점은 면마다 따로 둠(합치지 않음).
│     Verification Owner: UF-local
│
├── UF-03-21: sample_triangle_scatterers     [depends on UF-03-20]
│     Input:  삼각형 꼭짓점 float64 [3,3] m, tri_id int, surface spec, 셀 넓이 float64 m² (slant_cell), rng_scene (Generator) → Output: partial Scatterers (pos_m, sigma_m2, phase0_rad, tri_id)
│     Note: N = ⌈density·A_tri / 셀 넓이⌉, 무게중심 좌표 균일 표본(√r 변환) → 위상 U[0, 2π). σ_i = σ⁰·A_tri/N(sigma0_db 면) 또는 A_tri/N(scattering 면, 단위 σ⁰). 텍스처는 그룹의 FaceFrame으로 UF-03-09를 그대로 씀.
│     Verification Owner: UF-local
│
├── UF-03-22: compute_coherent_reflection    [UF-03-13 사용] (IF-10이 호출)
│     Input:  MaterialRecord (eps | pec), rms_height_m float64 ≥ 0 (smooth 면 0), k float64 rad/m, normal float64 [3], k_in float64 [n,3] (단위, 면으로 들어가는 방향) → Output: gamma complex128 [n,2,2] (국부 (ŝ, p̂) 기준 diag(R_s, R_p)·exp(−2(k s cos θ)²)), k_out float64 [n,3] = k_in − 2(k_in·n̂)n̂, basis {s_hat, p_in, p_out} float64 [n,3]
│     Note: θ = arccos(−k_in·n̂). ŝ = k_in × n̂ / |…|(수직 입사면 고정 규칙으로 정함), p̂ = ŝ × k̂. 기준 변환 행렬의 누적은 IF-10이 함.
│     Verification Owner: UF-local
│
└── UF-03-23: compute_bistatic_spm           [UF-03-12 ~ UF-03-14 계수 공유]
      Input:  ScatteringSpec (spm), MaterialRecord, k float64, normal float64 [3], k_in float64 [n,3], k_out float64 [n,3] (단위) → Output: f complex128 [n,2,2] (국부 쌍정 h·v 기준 진폭 계수), sigma0_bistatic float64 [n,2,2] ≥ 0
      Note: 1차 SPM 쌍정 산란 진폭 α_pq(θ_i, θ_s, φ_s)와 거칠기 스펙트럼 W(k_sx − k_ix, k_sy − k_iy)(gaussian·exponential). 식은 `evidence_pack/p1_raytracing/source_check/`의 확인한 쌍정 SPM 식(맥스웰 경계조건에서 유도해 확인, 교과서 원문은 미열람). k_out = −k_in(단상 극한)에서 UF-03-17의 SPM 채널 진폭과 같아야 함(√σ⁰_hh 대비 ≤ 1e-9). 부산란체 진폭은 IF-10이 √σ_i와 φ·φ′·φ″로 조립.
      Verification Owner: UF-local

P1-1 개정 (2026-12-10, 메시 표적이 없으면 경로 불변)

- UF-03-05 assemble_scatterers: building 다각형은 P1-3 3D 면 경로(UF-03-06 ~ UF-03-09, P1-2 산란 모델·패턴)로 표본화하고 tri_id를 poly_tri_map으로 옮겨 적습니다. mesh 표적은 UF-03-21로 표본화합니다. smooth 면은 부산란체가 없습니다. 평면 분포면 점은 tri_id = −1입니다. 메시 표적이 하나라도 있으면 Scatterers.tri_id를 채우고 SceneMesh를 함께 돌려줍니다. TargetRecord(메시 표적)에 n_triangles, faces, source를 기록합니다.
- UF-03-08 sample_face_scatterers: 고른 ear-clip 삼각형 번호를 함께 돌려줍니다(tri_id 기록용, 표본 값과 난수 소비는 그대로).
- UF-03-04 build_aspect_patterns: building 면은 face_id 이름으로 halfspace 또는 ChannelPattern을 만듭니다. inline·파일 메시는 같은 그룹에서 법선이 같은(성분 차 ≤ 1e-12) 삼각형끼리 패턴 하나를 씁니다.


P1-4 개정 (2026-12-14, geo 표적이 없으면 경로 불변, 새 UF 없음)

- UF-03-05 assemble_scatterers: geo 표적을 그 자리에서 지형 메시 표적(표적 id = geo id, 면 id `<geo id>:ground`, 그룹 ground)과 GeoScene.buildings의 building 표적들(표 행 순서)로 펼쳐 P1-1 경로로 표본화합니다. scene_truth에 펼친 표적의 기록을 남깁니다.
- UF-03-20 build_scene_mesh: 펼친 지형·건물을 표적 목록 순서로 SceneMesh에 넣습니다(지형 삼각형은 표본화에서 버린 점이 있어도 가림에 남음).
- UF-03-21 sample_triangle_scatterers: 선택 인자 exclude_xy(다각형 목록)를 받아, 표본화한 뒤 수평 투영이 그 다각형 안인 점을 버립니다. 난수 소비와 남은 점의 값은 제외하지 않았을 때와 같습니다. 인자가 없으면 기존과 비트 동일합니다.


P1-5 추가 (2026-12-17)

[→ sequential: 표적 목록 순서로 기존 행을 모두 만든 뒤(geo 지면 점은 UF-03-27로 모델 배정), 체적 행을 volume 스트림으로 표적 순서대로 UF-03-25 → 뒤에 붙임. UF-03-24·UF-03-26은 패턴(IF-04 평가)이 부름]

├── UF-03-24: compute_wind_sea_spectrum
│     Input:  u10_m_s float64 ∈ [2, 20], K float64 [n] rad/m > 0, phi_rad float64 [n](바람이 불어오는 방향 기준 시선 방위 차) → Output: psi float64 [n] m⁴(2D 높이 스펙트럼 Ψ(K, φ)), s_omni float64 [n] m³, delta float64 [n] ∈ (−1, 1)
│     Note: Elfouhaily 외(1997) 완전 발달 바다(Ω = 0.84). S(K) = K⁻³(B_l + B_h), Φ = (1 + Δ cos 2φ)/(2π), Ψ = S·Φ/K, u* = √C_d·U10, C_d = (0.8 + 0.065 U10)·10⁻³. 상수와 식 번호는 원문 대조 뒤 확정(P15-D8, P1-A43)
│     Verification Owner: UF-local
│
├── UF-03-25: sample_volume_scatterers      [depends on UF-03-06]
│     Input:  수평 영역(다각형 FaceFrame 또는 삼각형 꼭짓점 float64 [3,3] m), h_v(float64 m 또는 위치 → float64 함수), κ float64 Np/m, γ⁰_v float64 선형, density int ≥ 10, 셀 넓이 float64 m², 층 법선 float64 [3], 지형 높이 함수(geo) | None, keep 함수(위치 → bool) | None, rng_volume (Generator) → Output: partial Scatterers(pos_m, sigma_m2, phase0_rad, tri_id = −1), dipole_u float64 [n,3], CanopyRows(depth_m, layer_normal, kappa)
│     Note: N = ⌈density·A_h / 셀⌉, 수평 균일 → z = h_v·U[0, 1] → u 구면 균일 → φ U[0, 2π)(이 순서로 [n]씩 뽑음). σ_i = 10·κ·h_v·γ⁰_v·A_h / N. d⊥ = (h_v − z)·cos α. keep이 거짓인 점은 뽑은 뒤 버림(난수 소비 불변)
│     Verification Owner: UF-local
│
├── UF-03-26: evaluate_volume_channel_amplitude
│     Input:  channel ∈ {HH, HV, VH, VV}, dipole_u float64 [n,3] 단위, los float64 [n,3] 단위(산란체 → 레이더) → Output: m float64 [n] ∈ [−1, 1]
│     Note: k̂ = −los, h = ẑ × k̂/|ẑ × k̂|, v = h × k̂(BSA, P1-2). m = (p̂·u)(q̂·u). 상호성으로 HV = VH
│     Verification Owner: UF-local
│
└── UF-03-27: assign_land_cover_models      [depends on UF-03-21, UF-11-09, UF-03-25]
      Input:  geo 지형의 partial Scatterers(pos_m, tri_id), SceneMesh(삼각형 법선·꼭짓점), GeoScene.land_cover, EnuFrame, 분류표, 셀 넓이, footprints_xy, rng_volume → Output: 행별 모델 코드 int16 [n](0 = ground, 그 밖 = 분류 코드), CanopyRows(지면 행), water 행의 패턴 묶음(삼각형 법선 × 분류), 체적 partial Scatterers(삼각형 순서) + dipole_u + CanopyRows
      Note: 지면 점의 위치·위상·scene 난수 소비는 분류와 무관(배정만 바꿈). volume 분류 지면 행은 d⊥ = h_v·cos α. 체적 행은 지형 삼각형마다 UF-03-25를 keep = (분류가 volume) ∧ (윤곽 밖)으로 부름
      Verification Owner: guard-rail + IF-chain — 사슬 동작은 REQ-043 통합 시험(tests/integration/test_land_cover_assignment_integration.py)

P1-5 개정 (2026-12-17, 체적 표적·bragg_wind 면·land_cover가 없으면 경로 불변)

- UF-03-04 build_aspect_patterns: 체적 표적마다 VolumePattern(UF-03-26, 행별 dipole_u)을, bragg_wind 면에는 ChannelPattern(UF-03-14 bragg 분기)을 만듭니다. geo의 water 분류는 삼각형 법선 × 분류마다 패턴 하나입니다.
- UF-03-05 assemble_scatterers: 체적 표적의 바닥을 같은 id의 다각형 분포면과 같은 경로로 표본화하고 CanopyRows(d⊥ = h_v)를 붙입니다. 모든 표적을 마친 뒤 체적 행을 표적 순서로 붙이고 volume_rows, TargetRecord.volume(volume_index 포함)을 기록합니다. 체적 density < 10은 SceneError입니다.
- UF-03-14 compute_surface_backscatter: model bragg_wind 분기를 더합니다. 입력에 시선 방위 차 φ_w float64 [n](선택)를 받고, σ⁰_pq = 16π k⁴ cos⁴θ |α_pq|² Ψ(2k sin θ, φ_w)(UF-03-24), HV = 0, 위상은 SPM과 같은 arg α입니다.
- UF-03-17 evaluate_channel_amplitude: bragg_wind 면이면 펄스별 시선의 수평 방위와 풍향으로 φ_w를 구해 UF-03-14에 넘깁니다.
- UF-03-21 sample_triangle_scatterers: 바뀌지 않습니다(geo의 분류 배정은 표본화 뒤 UF-03-27이 함).

P2-1 추가 (2026-12-18)

└── UF-03-28: apply_earth_curvature          (IF-01·IF-03·IF-05 공유)
      Input:  target dict 목록 또는 points [P,3](z = 타원체 높이 − h0), frame → Output: 옮긴 target dict 목록 또는 points [P,3](E)
      Note: 점·격자는 수평 E 좌표를 두고 측지 높이가 h0 + z가 되는 ENU z(연직선 Newton, 잔차 ≤ 1e-6 m). surface·volume·building·mesh·canonical은 기준점(꼭짓점 평균, 바닥 윤곽 평균, 메시 원점, position_m)에서 국부 타원체 접평면으로 강체 변환(canonical 방향 포함). geo 표적은 건너뜁니다(이미 정확 변환). 기준점이 50 km 밖이면 ConfigError(out_of_range).
      Verification Owner: UF-local

P2-1 개정 (2026-12-18): UF-03-05 assemble_scatterers — earth_curvature이면 표적 목록을 UF-03-28로 옮긴 뒤 지금 경로로 조립합니다. false면 부르지 않습니다.

---

## IF-04: 신호 합성 (파형 → 에코 → 잡음)

Input:  validated_config, platform_state, scatterers, rng_noise, backend, array_store
Output: echo (EchoData)

[→ sequential: UF-04-01·02는 1회 → 합성 방식(UF-04-09 | UF-04-15 | 등록된 새 방식)이 raw 전체를 기록 → UF-04-11 잡음을 펄스 블록 순서로 추가]
[교체 경계: UF-04-02가 고른 `RawSynthesizer`만 바뀝니다. UF-04-03~08·13·14(공통 기여 계산)는 방식이 선택해 쓰는 도우미이고, UF-04-11 잡음과 UF-04-12 조립은 방식과 무관합니다.]
[UF-04-03~08은 CPU 기준 구현입니다. GPU 방식은 이 식들을 커널 안에 융합할 수 있으며, CPU 결과와 등가시험으로 묶습니다. 반복은 펄스 블록(k) × 산란체 청크(n_c ≤ 2²⁰) 단위입니다.]

├── UF-04-01: generate_lfm_waveform
│     Input:  B_hz, tp_s, f_s_hz, receiver_filter → Output: waveform (WaveformSpec + evaluate(t: float64[]) → complex128[] + spectrum(n_fft) → S(f)·H_rx(f))
│     Note: s(t) = rect(t/tp)·exp(jπ·(B/tp)·t²)의 해석 평가, replica = f_s 표본화본(길이 ceil(tp·f_s)), 수신기 필터를 곱한 스펙트럼 제공.
│     Verification Owner: UF-local
│
├── UF-04-02: resolve_raw_synthesizer
│     Input:  synthesis.method (str), synthesis.params (dict), backend → Output: synthesizer (RawSynthesizer), params (검증본)
│     Note: 레지스트리 조회, params_schema 검증(direct os_factor, impulse_fft engine·taps·oversample·kaiser_beta·nufft_tol·max_intrapulse_phase_rad, 단위 포함), supported_backends·엔진 가용성 확인. 레지스트리는 이름 → 구현 사상만 갖고 사슬의 다른 부분은 이름을 모름.
│     Verification Owner: UF-local
│
├── UF-04-03: compute_antenna_frame
│     Input:  vel_mps [k,3], look_side, look_angle_rad → Output: u_along, u_cross, u_bore (float64 [k,3])
│     Note: 속도 방향 기준 broadside, boresight off-nadir = look angle.
│     Verification Owner: UF-local
│
├── UF-04-04: compute_pulse_geometry         [depends on UF-04-03]
│     Input:  pos_m [k,3], antenna frame, scat_pos_m [n_c,3] → Output: R_m [k,n_c], los_unit [k,n_c,3], phi_rad·theta_rad [k,n_c]
│     Note: 시선 벡터와 boresight 기준 방위·고각 이탈각, 펄스별 실제 위치 사용.
│     Verification Owner: UF-local
│
├── UF-04-05: compute_two_way_delay          [입력은 PlatformState·산란체 좌표, UF-04-04와 독립] (IF-05와 공유)
│     Input:  pos_m, vel_mps, t_s, scat_pos_m, delay_model (IF-04는 항상 exact) → Output: tau0_s, tau_rate (float64 [k,n_c])
│     Note: stop_and_go는 τ0 = 2R/c, τ̇ = 0. exact는 송신·수신 시각의 플랫폼 위치로 고정점 반복(수렴 ≤ 1e-15 s)한 τ0와 펄스 내 이동에 의한 τ̇ = dτ/dt.
│     Verification Owner: UF-local
│
├── UF-04-06: compute_antenna_gain           [depends on UF-04-04]
│     Input:  phi_rad, theta_rad, L_a, H_a, λ → Output: G (float64 [k,n_c], 단방향 선형)
│     Note: G0·sinc²(L_a·sinφ/λ)·sinc²(H_a·sinθ'/λ), G0 = 4π·L_a·H_a/λ².
│     Verification Owner: UF-local
│
├── UF-04-07: evaluate_aspect_sigma          [depends on UF-04-04]
│     Input:  scatterers, los_unit → Output: sigma_eff_m2 (float64 [k,n_c])
│     Note: pattern_id별 AspectPattern.evaluate, 등방은 sigma 그대로.
│     Verification Owner: UF-local
│
├── UF-04-08: compute_echo_amplitude         [depends on UF-04-06, UF-04-07]
│     Input:  Pt_w, G, λ, sigma_eff, R_m, L_db → Output: A (float64 [k,n_c], √W)
│     Note: √(Pt·G²·λ²·σ/((4π)³·R⁴·L)).
│     Verification Owner: UF-local
│
├── UF-04-13: gate_illumination              [depends on UF-04-06]
│     Input:  G (float64 [k,n_c]), G0, gate_db (float ≤ 0 | None) → Output: keep_mask (bool [k,n_c]), n_gated (int)
│     Note: 양방향 이득 G²/G0² < 10^(gate_db/10)인 쌍 제외, None이면 전부 유지.
│     Verification Owner: UF-local
│
├── UF-04-14: build_pulse_contributions      [depends on UF-04-03 ~ UF-04-08, UF-04-13]
│     Input:  platform_state, scatterers, radar, t_axis, gate_db → Output: contributions (PulseContributionSource)
│     Note: 펄스 블록 × 산란체 청크마다 기하·exact 지연·이득·aspect·진폭·게이트·수신창 판정을 묶어 PulseContributions를 순서대로 내보냄. 방식들이 공유하는 공통 도우미.
│     Verification Owner: guard-rail + IF-chain
│
├── UF-04-09: synthesize_raw_direct          [depends on UF-04-01, UF-04-14] (방식 "direct", 기준)
│     Input:  SynthesisRequest, out (complex64 [K, n_fast]) → Output: SynthesisReport
│     Note: 쌍마다 Σ A·s(t−τ(t))·exp(−j2πf_cτ(t) + j·phase0)를 os_factor(≥ 16)·f_s 격자에서 해석식으로 직접 평가 → H_rx 적용 → 데시메이션, τ(t) = τ0 + τ̇·(t − t_k − τ0), 청크 순서 고정 누적. 비용이 커서 적합성 시험·소규모 교차검증 전용. CPU 기준 + GPU 융합 커널.
│     Verification Owner: UF-local
│
├── UF-04-15: synthesize_raw_impulse_fft     [depends on UF-04-01, UF-04-14] (방식 "impulse_fft", 기본)
│     Input:  SynthesisRequest, out (complex64 [K, n_fast]) → Output: SynthesisReport
│     Note: 쌍마다 복소 가중 A·exp(−j2πf_cτ0 + j·phase0)를 대역 제한 분수 지연 커널(params: 탭 수, 과표본 배율)로 과표본 격자에 배치 → 펄스별 FFT로 파형 스펙트럼 S(f)·H_rx(f) 곱 → 다운샘플(type-1 NUFFT와 같은 계산, params.engine ∈ {builtin, finufft}). τ̇에 의한 펄스 내 도플러는 params에 정한 방식으로 반영. 적합성 기준(대역 제한 direct 대비 raw ≤ −60 dB, 대역 내 ≤ −70 dB).
│     Verification Owner: UF-local
│
├── UF-04-10: synthesize_ideal_rc           [depends on UF-04-14] (mode=fast)
│     Input:  A, tau0_s, phase0, B, f_s, range_window, t_axis, f_c → Output: rc_block (complex128 [k, N_rc]), rc_gain (RangeGain)
│     Note: 윈도우 반영 이상적 압축 응답(지지 폭 ≥ ±16 해상도 셀)을 직접 합성.
│     Verification Owner: UF-local
│
├── UF-04-11: inject_thermal_noise           [depends on UF-04-09 | UF-04-15 | 등록 방식 | UF-04-10]
│     Input:  block (raw 또는 rc), kind, F_db, f_s, rng_noise, enable, (rc일 때) S(f)·W(f) → Output: block_noisy (complex128), noise_power_w (float64)
│     Note: 분산 k·T0·F·f_s 원형 복소 가우시안, 펄스 행 순서로 호스트 생성(합성 방식과 무관하게 같은 표본). rc(fast)면 같은 백색 잡음을 |S(f)·W(f)|로 정형해 더함. enable=false면 입력 그대로.
│     Verification Owner: UF-local
│
├── UF-04-12: synthesize_echo_data           [depends on UF-04-01, UF-04-02, UF-04-10, UF-04-11, 선택된 방식]
│     Input:  validated_config, platform_state, scatterers, rng_noise, backend, array_store → Output: echo (EchoData)
│     Note: mode 분기, SynthesisRequest 구성 → synthesizer.synthesize(out=ArrayStore raw) → 방식 불변식 검사 → 잡음 블록 패스 → SynthesisInfo·stats·경고 조립.
│     Verification Owner: guard-rail + IF-chain
│
└── UF-04-16: check_synthesizer_conformance  [시험 자산, 등록 방식 전체로 매개변수화]
      Input:  synthesizer (RawSynthesizer), reference = direct, 적합성 장면(BANDSET × GEOM0, 점표적 + 분포 산란체 400개) → Output: conformance report (json)
      Note: REQ-003의 방식 적합성 기준(direct os_factor 16 대비 raw 오차 에너지 ≤ −60 dB, 대역 내 ≤ −70 dB, 피크 위상 ≤ 0.01 rad, 시각 ≤ 0.01 표본, 레이더 방정식 3개 Acceptance)과 불변식(CPU 비트 재현, 난수 미사용, GPU 등가 1e-4)을 판정. 새 방식은 이것을 통과해야 레지스트리에 기본값 후보로 오름.
      Verification Owner: IF-acceptance — 방식의 정확성은 같은 입력에서 기준 방식과의 대조로만 판정


P1-3 (2026-12-05): 변경 없음. 레이더를 등진 면은 UF-04-07 evaluate_aspect_sigma가 halfspace로 σ_eff = 0을 내고, UF-04-14가 amp > 0인 쌍만 남기므로 누적에서 빠집니다. REQ-014 수락 2(비트 동일)는 IF-chain 시험 tests/integration/test_tilted_surface_radiometry_integration.py가 판정합니다.


P1-2 개정 (2026-12-07, 새 UF 없음, RawSynthesizer·PulseContributions 계약 불변)

- UF-04-07 evaluate_aspect_sigma: ChannelPattern인 패턴은 evaluate_complex(los, σ, phase0, pol_phase)를 불러 (sigma_eff, phase)를 돌려줍니다. 다른 패턴은 phase = 산란체 phase0입니다. 출력에 쌍별 phase float64 [k, n_c]를 더합니다.
- UF-04-14 build_pulse_contributions: PulseContributions.phase0_rad를 UF-04-07의 쌍별 phase로 채웁니다. ChannelPattern이 없으면 지금처럼 산란체 phase0를 모읍니다(비트 동일).
- UF-04-15 synthesize_raw_impulse_fft(GPU 경로): 장치 진폭 계산에 ChannelPattern을 장치 식으로 넣습니다. 식은 UF-03-13 ~ UF-03-17과 같고, CPU 기준과의 등가는 채널마다 REQ-023으로 판정합니다.
- UF-04-11 inject_thermal_noise: 변경 없음. 채널별 noise 스트림은 IF-09가 넘깁니다.

P1-1 개정 (2026-12-10, 새 UF 없음, illumination이 없으면 경로 불변)

- UF-04-07 evaluate_aspect_sigma: Scatterers.illumination이 있으면 sigma_eff에 펄스별 계수 f(n, k)(공통 데이터형 Illumination)를 곱합니다. 등가 산란체 행은 pattern_id −1이라 sigma_eff = |amp|², phase = arg amp입니다.
- UF-04-14 build_pulse_contributions: 그 작업의 펄스에서 켜지는 등가 산란체 행만 평가합니다(결과는 전체 평가와 같음, P11-D14).
- UF-04-15 synthesize_raw_impulse_fft(GPU 경로): 가시성 비트·block_of_pulse를 장치로 올려 같은 계수를 곱하고, 등가 산란체 행은 펄스 묶음마다 켜지는 행만 올립니다. CPU 기준과의 등가는 REQ-036으로 판정합니다.
- UF-04-02 resolve_raw_synthesizer: RawSynthesizer 선택 속성 capabilities(기본 빈 집합)를 읽습니다. direct·impulse_fft는 {"illumination"}을 선언합니다.
- UF-04-12 synthesize_echo_data: Scatterers.illumination이 있는데 방식이 "illumination"을 선언하지 않으면 SignalError(code="synthesizer_contract")입니다. fast 모드(UF-04-10)는 UF-04-14를 쓰므로 계수가 그대로 적용됩니다.


P1-5 추가 (2026-12-17)

└── UF-04-17: compute_canopy_attenuation
      Input:  depth_m float64 [n] ≥ 0, layer_normal float64 [n,3] 단위, kappa_np_per_m float64 [n] ≥ 0, los float64 [n,3] 단위 → Output: factor float64 [n] ∈ [0, 1]
      Note: factor = exp(−2κ·d⊥ / (n̂·û)), n̂·û ≤ 0이면 0, d⊥ = 0이면 1(정확히)
      Verification Owner: UF-local

P1-5 개정 (2026-12-17, canopy·체적·bragg가 없으면 경로 불변)

- UF-04-07 evaluate_aspect_sigma: Scatterers.canopy가 있으면 sigma_eff에 UF-04-17 계수를 곱하고, VolumePattern 행은 sigma_eff = σ·m², phase = phase0 + (m < 0이면 π)를 냅니다. 등가 산란체 행(n ≥ n_base)에는 감쇠를 곱하지 않습니다.
- UF-04-15 synthesize_raw_impulse_fft: GPU 장치 식에 감쇠, VolumePattern, bragg_wind ChannelPattern을 CPU와 같은 식으로 더합니다(REQ-049).

P2-1 개정 (2026-12-18, antenna_axes가 없으면 경로 불변)

- UF-04-03 antenna_frame: PlatformState.antenna_axes가 있으면 그 펄스의 (a, e, d)를 돌려주고, 없으면 지금의 A9 식입니다.
- UF-04-14 build_pulse_contributions(감사 2026-12-19: 이름은 맞았으나 ID를 UF-04-07로 잘못 적었음): UF-04-03을 부를 때 PlatformState.antenna_axes의 펄스 블록 축을 넘깁니다(식·순서 불변).
- UF-04-15 GPU impulse_fft: 펄스별 축을 장치로 올려 같은 방향 코사인을 구합니다(REQ-056 등가).

P2-2 추가 (2026-12-20) — 모듈 `radarsim/atmosphere.py`. 함수는 xp(numpy | cupy) 공용이고, IF-01·IF-04·IF-05·IF-06·IF-07이 같은 구현을 부릅니다(UF-04-05와 같은 복제 금지 원칙)

├── UF-04-18: itu_reference_profile
│     Input:  h_m float64 [n](기하 높이, 0 ~ 100 km), rho0_gm3 → Output: T_K, P_hPa(전체 기압), rho_gm3, e_hPa (float64 [n])
│     Note: P.835-7 Annex 1 ITU-R 기준 대기. 기하 높이 → 지오퍼텐셜 높이(식 (1a)), 구간별 식 (2)·(3), ρ = rho0·exp(−h/2 km), 혼합비 e/P ≥ 2·10⁻⁶ 하한(식 (6) ~ (8)), e = ρT/216.7.
│     Verification Owner: UF-local
│
├── UF-04-19: gas_specific_attenuation
│     Input:  f_hz, p_dry_hPa, e_hPa, T_K (float64 [n]) → Output: gamma_o, gamma_w (float64 [n], dB/km)
│     Note: P.676-13 Annex 1 식 (1) ~ (9). 선 목록(산소 44, 수증기 35, 마지막은 1780 GHz 의사 선)은 원문 PDF에서 생성한 상수 모듈입니다(P22-D8, 원문 sha256·쪽·표 번호 기록). p는 건조 기압 P − e입니다.
│     Verification Owner: UF-local
│
├── UF-04-20: rain_specific_coefficients
│     Input:  f_hz → Output: k_h, alpha_h, k_v, alpha_v (float64); combine(계수, elevation_rad, tau_rad) → k, α
│     Note: P.838-3 식 (2)·(3)(Tables 1 ~ 4 상수)과 결합 식 (4)·(5). γ_R = k R_r^α dB/km.
│     Verification Owner: UF-local
│
├── UF-04-21: build_atmosphere_model         [depends on UF-04-18 ~ UF-04-20]
│     Input:  scene.atmosphere 정규화본, f_c_hz, frame, earth_curvature → Output: AtmosphereModel
│     Note: 기체 누적표 Γ_gas(h)(0 ~ 100 km, 10 m 간격, 노드 사이 Simpson 누적)와 강우 계수(P22-D3). IF-01(UF-01-03)이 한 번 부릅니다.
│     Verification Owner: UF-local
│
├── UF-04-22: compute_point_heights
│     Input:  points_m float64 [n,3] E, AtmosphereModel(frame, earth_curvature) → Output: h_m float64 [n], up float64 [n,3](단위벡터)
│     Note: earth_curvature false면 h = h0 + z, up = (0, 0, 1). true면 UF-06-04로 측지 높이, up = 타원체 법선(E). h < 0은 그대로 돌려주고, 프로파일 쪽(UF-04-23·UF-04-24)이 h = 0 값을 씁니다.
│     Verification Owner: UF-local
│
├── UF-04-23: compute_leg_excess_path        [depends on UF-04-22]
│     Input:  h_a_m, h_x_m, R_m (float64 [k, n_c]), refractivity → Output: dL_m float64 [k, n_c] ≥ 0
│     Note: ΔL = 10⁻⁶·R·(F(h_a) − F(h_x))/(h_a − h_x), F(h) = N_s H(1 − e^{−h/H})(h ≥ 0), N_s·h(h < 0). 차는 expm1로 계산하고, |h_a − h_x| < 1 mm면 10⁻⁶ N(max(h̄, 0)) R입니다(P22-D3).
│     Verification Owner: UF-local
│
├── UF-04-24: compute_leg_attenuation        [depends on UF-04-20, UF-04-22]
│     Input:  h_a_m, h_x_m, R_m, sin_elev (float64 [k, n_c]), AtmosphereModel, pol ∈ {H, V} → Output: A_db float64 [k, n_c] ≥ 0
│     Note: 기체 A = R·(Γ(h_a) − Γ(h_x))/(h_a − h_x)(누적표 선형 보간, h < 0은 γ(0)으로 선형 연장, |Δh| < 1 mm면 γ(h̄)·R). 강우 A = γ_R(θ, τ)·R·(min(h_a, h_R) − min(h_x, h_R))/(h_a − h_x)(|Δh| < 1 mm면 h̄ < h_R일 때 γ_R·R). τ = 0°(H), 90°(V).
│     Verification Owner: UF-local
│
└── UF-04-25: compute_pair_atmosphere        [depends on UF-04-22 ~ UF-04-24]
      Input:  pos_m [k,3], vel_mps [k,3], scat_pos_m [n_c,3], tau_vac_s·R_tx_m [k, n_c], AtmosphereModel, channel (HH | HV | VH | VV | None), delay_model ∈ {exact, stop_and_go}, xp → Output: LegAtmosphere
      Note: 다리 기하 P22-D2(송신 p_k, 수신 p_k + v_k τ_vac, R_rx = cτ_vac − R_tx, 수신 안테나 높이 h_k + (v_k·up_k)τ_vac; stop_and_go면 수신 = 송신). 경로 앙각 sin θ = (p − x)·up_x / R. 채널 S_pq의 q가 송신, p가 수신 다리입니다(P22-D6). 채널이 None이면 강우 항이 없어야 합니다(IF-01이 보장). 산란체 높이·상향 벡터는 청크마다 한 번 구하고, 곡률 장면은 호출자가 미리 구한 배열을 넘길 수 있습니다(GPU, P22-D11).
      Verification Owner: guard-rail + IF-chain

P2-2 개정 (2026-12-20, DerivedQuantities.atmosphere가 없으면 경로 불변)

- UF-04-05 compute_two_way_delay: 선택 인자 atmosphere(AtmosphereModel | None, 기본 None)와 channel을 더합니다. 있으면 UF-04-25의 delta_tau_s를 τ0에 더하고 τ̇는 진공 값 그대로입니다. IF-05 BP가 보상할 때만 넘깁니다.
- UF-04-14 build_pulse_contributions: 청크마다 UF-04-25를 불러 tau0_s += delta_tau_s, amp_sqrt_w ×= amp_factor를 적용합니다. 게이트(UF-04-13)는 안테나 이득만으로 판정하고, 수신창 판정은 대기 지연을 더한 τ0로 합니다.
- UF-04-15 synthesize_raw_impulse_fft(GPU 경로): 같은 UF-04-22 ~ UF-04-25를 cupy 배열로 평가합니다(P22-D11).

---

## IF-05: SAR 결상 (거리 압축 → 백프로젝션)

Input:  echo (EchoData), platform_state, validated_config, backend
Output: slc_image (SLCImage)

[→ sequential: UF-05-01·02는 펄스 행마다(kind=raw일 때만), UF-05-03 → UF-05-07은 펄스 블록 × 화소 타일]

├── UF-05-01: build_range_window
│     Input:  kind ∈ {uniform, hamming, taylor(nbar, sll_db)}, B_hz, f_s_hz, n_fft → Output: W_f (float64 [n_fft]), broadening, loss_db
│     Note: 대역 B 위 주파수 영역 윈도우, 밖은 0.
│     Verification Owner: UF-local
│
├── UF-05-02: compress_range                 [depends on UF-05-01] (kind=raw)
│     Input:  raw_block (complex64 [k, n_fast]), replica, W_f → Output: rc_block (complex128 [k, N_rc]), range_gain (RangeGain)
│     Note: n_fft ≥ n_fast + N_rep − 1 영채움, IFFT(FFT(raw)·conj(S(f)·H_rx(f))·W_f), 압축 지연 축 정렬.
│     Verification Owner: UF-local
│
├── UF-05-03: upsample_range_lines           [depends on UF-05-02 | echo kind=rc]
│     Input:  rc_block, factor (int ≥ 8) → Output: rc_up (complex128 [k, factor·N_rc]), axis (t0, f_s·factor)
│     Note: FFT 영채움 대역 제한 업샘플(주파수 중심 정렬 유지).
│     Verification Owner: UF-local
│
├── UF-05-04: build_bp_grid
│     Input:  grid spec (origin, spacing ≤ 해상도/2, size, z), frame → Output: grid (BPGrid), tiles (list[slice])
│     Note: 등간격 float64 축 생성과 메모리 상한 기반 타일 분할.
│     Verification Owner: UF-local
│
├── UF-05-05: compute_azimuth_weights        [depends on UF-05-04] (IF-06 재사용)
│     Input:  platform_state, tile 화소 좌표, az_window, processed_aperture_rad → Output: w (float64 [k, n_pix])
│     Note: 펄스-화소 aspect 각을 처리 개구 각으로 정규화해 윈도우 값 산출, 개구 밖 0.
│     Verification Owner: UF-local
│
├── UF-05-06: interpolate_range_samples      [depends on UF-05-03]
│     Input:  rc_up line, query_tau_s (float64 [n_pix]), kernel spec (지지 폭 = 해상도 셀 수) → Output: values (complex128 [n_pix])
│     Note: 업샘플 격자에서 윈도우 sinc 보간, 지지 폭은 해상도 셀 단위로 환산.
│     Verification Owner: UF-local
│
├── UF-05-09: select_processing_delay_model  [depends on UF-05-04]
│     Input:  platform_state, grid, derived (R_max), band → Output: processing_delay_model ∈ {stop_and_go, exact}, delay_budget (residual_rad, shift_px)
│     Note: stop-and-go로 결상할 때의 위상 잔차(상수·선형 제거 후)와 방위 이동을 해석 추정, π/8 또는 0.1 px 초과 시 exact + DELAY_MODEL_EXACT 경고.
│     Verification Owner: IF-acceptance — 추정의 타당성은 IF-08 지연 예산 기준모델(UF-08-04)과의 대조로만 판정(REQ-022)
│
├── UF-05-07: backproject_tile               [depends on UF-04-05, UF-05-05, UF-05-06, UF-05-09]
│     Input:  rc_up block, axis, platform_state block, tile 좌표, delay_model, f_c, w, backend → Output: tile_acc (complex128 [n_pix]) 누적
│     Note: 화소마다 τ0 계산(UF-04-05) → 보간 → exp(+j2πf_cτ0)·w 누적, 펄스 오름차순. exact 모델이면 τ̇에 의한 거리-도플러 결합 지연 이동도 보상. CPU 기준 + GPU 커널.
│     Verification Owner: UF-local
│
└── UF-05-08: form_slc_image                 [depends on UF-05-01 ~ UF-05-07, UF-05-09]
      Input:  echo, platform_state, validated_config, backend → Output: slc_image (SLCImage)
      Note: kind 분기, 펄스 블록 × 타일 스트리밍 조립, complex64 변환, 이득 기록.
      Verification Owner: guard-rail + IF-chain


P1-3 추가 (2026-12-05)

├── UF-05-10: compute_subaperture_weights
│     Input:  pos_m float64 [k,3], u_along float64 [k,3], pix_xyz_m float64 [n_pix,3], az_window, SubapertureSpec → Output: w float64 [k, n_pix] ≥ 0
│     Note: ψ = asin(d·u_along)(UF-05-05와 같은 정의), w = window((ψ − center)/width + 1/2), |ψ − center| > width/2이면 0.
│     Verification Owner: UF-local
│
└── UF-05-11: form_subaperture_slcs           [depends on UF-05-10, UF-05-07]
      Input:  rc_up 펄스 블록, PlatformState, BPGrid 타일, subapertures tuple[SubapertureSpec], backend, ArrayStore → Output: slc_subaperture complex64 [L, Ny, Nx]
      Note: 전체 개구와 같은 펄스 블록·화소 타일 순회에서 부개구 누산기(complex128)를 함께 갱신, 펄스 오름차순. GPU 커널은 창 중심·폭 인자. 전체 개구 누산 순서는 바꾸지 않음.
      Verification Owner: guard-rail + IF-chain — 부개구 상관·다중 look(REQ-015)은 tests/integration/test_subaperture_decorrelation_integration.py

개정: UF-05-08 form_slc_image — processing.subaperture가 있으면 UF-05-11을 같은 순회에 넣고 slc_subaperture를 함께 돌려줍니다(없으면 기존 경로 그대로).

P2-1 개정 (2026-12-18, aperture_ref·earth_curvature가 없으면 경로 불변)

- UF-05-04 build_bp_grid: earth_curvature면 격자 화소를 UF-03-28로 옮겨 z 지도([Ny, Nx])를 만듭니다.
- UF-05-05 compute_azimuth_weights: aperture_ref가 있으면 ψ를 u_ref ⟂ 면에서 재고, 창 중심을 화소별 ψ_c(UF-02-12)로 둡니다(IF-06이 같은 함수를 씀).
- UF-05-07 backproject_tile / UF-05-08 form_slc_image: 화소 타일마다 ψ_c를 구해 창에 넘깁니다. GPU BP 커널은 화소별 창 중심 배열과 u_ref를 받습니다. UF-05-08은 [ψ_c − Ψ/2, ψ_c + Ψ/2]가 첫·끝 펄스 ψ 사이에 다 들지 않는 화소가 있으면 경고 APERTURE_TRUNCATED(덮이지 않은 화소 비율, 최소 덮임 비율)를 남깁니다(P21-D5).
- UF-05-10 compute_subaperture_weights: aperture_ref가 있으면 부개구 l의 창 중심을 ψ_c + center_l로 둡니다(ψ는 u_ref 기준). 없으면 지금 식입니다.

P2-2 개정 (2026-12-20, 보상 false이거나 대기 블록이 없으면 경로 불변)

- UF-05-07 backproject_tile: 보상 true면 UF-04-05에 atmosphere를 넘겨 τ = τ_vac + Δτ로 위상 보상과 보간 시각을 정합니다. GPU BP 커널은 화소 높이 지도, 펄스 안테나 높이·상향 벡터, surface_n·scale_height_m를 받아 같은 닫힌 식(UF-04-23)을 장치에서 평가합니다.
- UF-05-08 form_slc_image: SLCImage.atmosphere_compensated를 채웁니다. 보상 true면 UF-04-22로 화소 높이·상향 벡터를 한 번 구해 타일에 넘기고, 격자 커버 판정을 대기 지연을 더한 시각으로 합니다.
- UF-05-09 select_processing_delay_model: 거리 이동(평균 지연 차)과 결합 이동을 판정 점의 처리 개구 중심 펄스 입사각 θ_i로 지거리에 투영(/ sin θ_i)한 뒤 지거리 격자 간격으로 나눕니다(F-284, P22-D9). 방위 이동은 그대로입니다. 대기 항은 넣지 않습니다(두 지연 모델에 같게 더해짐).

---

## IF-06: 방사 보정과 지리좌표 부여

Input:  slc_image, platform_state, validated_config
Output: calibrated (CalibratedImage)

[→ sequential, 단 UF-06-01·UF-06-02·UF-06-04는 서로 독립(‖)]

├── UF-06-01: compute_incidence_angle
│     Input:  grid (BPGrid), platform_state (개구 중심) → Output: incidence_rad (float32 [Ny,Nx])
│     Note: 평면 지면 법선과 개구 중심 시선 사이 각.
│     Verification Owner: UF-local
│
├── UF-06-02: derive_calibration_map         [UF-05-05 재사용]
│     Input:  validated_config (Pt, L_a, H_a, L, λ), platform_state, grid, range_gain, az_window → Output: cal_map (float64 [Ny,Nx]), cal_derivation (dict)
│     Note: 화소별 Σ_k w_k²·(레이더 방정식 단위 σ 수신전력)·정합필터 이득·화소 면적 환산을 해석적으로 계산, 타일 단위, 결합점 보간 시 오차 ≤ 0.01 dB, 항별 수치 기록.
│     Verification Owner: guard-rail + IF-chain — 로컬은 방어 시험(좁은 격자, 묶음 크기 불변)만 두고, 보정 정확성은 점표적 RCS·분포면 σ⁰ ±0.5 dB 재현(REQ-007, REQ-021)으로 판정(uf.md와 맞춤, 2026-12-16 3-Gate)
│
├── UF-06-03: apply_radiometric_calibration  [depends on UF-06-01, UF-06-02]
│     Input:  slc (complex64), cal_map, incidence_rad → Output: beta0_db, sigma0_db (float32 [Ny,Nx]), n_floored (int)
│     Note: β⁰ = |slc|²/cal_map, σ⁰ = β⁰·sinθ_i, dB 변환, 0 전력은 −200 dB 하한.
│     Verification Owner: UF-local
│
├── UF-06-04: convert_enu_geodetic
│     Input:  enu_m (float64 [n,3]) 또는 llh, frame (EnuFrame), direction ∈ {to_geodetic, to_enu} → Output: llh (lat_deg, lon_deg, h_m) 또는 enu_m
│     Note: ENU ↔ ECEF(회전) ↔ WGS84 측지좌표(반복법, 수렴 ≤ 1e-6 m).
│     Verification Owner: UF-local
│
└── UF-06-05: assemble_calibrated_image      [depends on UF-06-03, UF-06-04]
      Input:  slc_image, platform_state, validated_config → Output: calibrated (CalibratedImage)
      Note: 결합점 격자(기본 32 화소 간격) 지리 변환(UF-06-04), 결과 조립, DB_FLOOR_APPLIED 경고.
      Verification Owner: guard-rail + IF-chain

P2-1 개정 (2026-12-18, antenna_axes·aperture_ref·earth_curvature가 없으면 경로 불변)

- UF-06-01 compute_incidence_angle: earth_curvature면 화소 위치의 타원체 법선 기준 입사각입니다.
- UF-06-02 derive_calibration_map: 이득은 antenna_axes(UF-04-03)로, 방위 창은 UF-05-05(u_ref, ψ_c)로 구합니다.

P2-2 개정 (2026-12-20, 보상 false이거나 대기 블록이 없으면 경로 불변)

- UF-06-02 derive_calibration_map: 보상 true면 K_g의 펄스 항 P_k에 결합점·펄스의 왕복 감쇠 amp_factor²(UF-04-25, exact 다리 기하, 실행 채널)를 곱합니다. GPU K_g 커널은 같은 누적표와 식을 장치에서 평가합니다. cal_derivation에 atmosphere {compensated, round_trip_db_min, round_trip_db_max}를 더합니다.

---

## IF-07: 산출물과 메타데이터 기록

Input:  products, execution_trace, run_info, output_dir, format
Output: bundle (ProductBundle), metadata.json

[→ sequential]

├── UF-07-01: build_model_assumptions
│     Input:  execution_trace (ExecutionTrace) → Output: model_assumptions (dict[str, str])
│     Note: 호출된 모듈 id·mode·noise·window·range_compression·delay_model에서 항목을 규칙 테이블로 생성.
│     Verification Owner: UF-local
│
├── UF-07-02: build_run_metadata             [depends on UF-07-01]
│     Input:  validated_config, platform_state, echo 메타, slc_image 메타, calibrated.cal_derivation, scatterers.targets, run_info → Output: metadata (dict)
│     Note: 스키마 필드 채우기와 산출물 shape·dtype 기재.
│     Verification Owner: guard-rail + IF-chain
│
├── UF-07-03: validate_metadata_schema       [depends on UF-07-02]
│     Input:  metadata, schema (schemas/metadata.schema.json) → Output: None | ProductError
│     Note: JSON Schema draft 2020-12 검증, 첫 오류 경로 보고.
│     Verification Owner: UF-local
│
├── UF-07-04: write_product_arrays
│     Input:  arrays (dict[name, ndarray | memmap]), output_dir, format ∈ {npy, hdf5} → Output: files (list[FileEntry])
│     Note: 임시 파일에 쓴 뒤 원자적 이름 변경, sha256 계산, 실패 시 부분 파일 삭제.
│     Verification Owner: UF-local
│
└── UF-07-05: write_product_bundle           [depends on UF-07-03, UF-07-04]
      Input:  products, execution_trace, run_info, output_dir, format → Output: bundle (ProductBundle)
      Note: 배열 기록 → 메타데이터 생성·검증 → metadata.json 기록, 파일 shape·dtype과 메타데이터 대조.
      Verification Owner: IF-acceptance — shape·dtype·스키마 일치와 model_assumptions 정확성은 실제 조합 실행(REQ-011 E2E)으로 판정


P1-3 개정 (2026-12-05, 새 UF 없음, 선택 필드 추가만)

- UF-07-01 build_model_assumptions: 실행 추적 플래그(density_rule, texture, microstructure, epoch, subaperture)에서 가정 문장을 자동으로 만듭니다.
- UF-07-02 build_run_metadata: subapertures, scene_seed, epoch, TargetRecord 추가 필드를 기록합니다. 스키마는 선택 필드만 더합니다.
- UF-07-04 write_product_arrays: 산출물 이름 slc_subaperture(complex64 [L, Ny, Nx])를 등록합니다. npy·hdf5 모두 같은 규칙입니다.

P1-2 개정 (2026-12-07, 새 UF 없음, 선택 필드 추가만)

- UF-07-01 build_model_assumptions: 실행 추적 플래그(polarization, scattering 모델, 유전율 모델, sigma0_db 면의 편파 규칙)에서 가정 문장을 자동으로 만듭니다.
- UF-07-02 build_run_metadata: polarization {channel, basis "BSA"}(없으면 키 생략), TargetRecord의 material·scattering·scattering_matrix·channel을 기록합니다.
- UF-07-03 validate_metadata_schema: 스키마에 선택 속성(polarization, scene_truth 추가 필드)만 더합니다.

P1-1 개정 (2026-12-10, 새 UF 없음, 선택 필드 추가만)

- UF-07-01 build_model_assumptions: 실행 추적 플래그(raytracing의 shadow·max_order·update·block_deg·ray_spacing_lambda, 메시 면 종류)에서 P1-A18 ~ P1-A29 가정 문장을 자동으로 만듭니다.
- UF-07-02 build_run_metadata: 최상위 `raytracing`(RaytracingSummary)과 scene_truth 메시 표적 필드(n_triangles, faces, source)를 기록합니다. 메시가 없으면 키를 생략합니다.
- UF-07-03 validate_metadata_schema: 스키마에 선택 속성(raytracing, 메시 scene_truth 필드)만 더합니다.


P1-4 개정 (2026-12-14, 새 UF 없음, 선택 필드 추가만)

- UF-07-01 build_model_assumptions: 실행 추적 플래그(geo, truth_maps)에서 P1-A30 ~ P1-A35 가정 문장을 자동으로 만듭니다.
- UF-07-02 build_run_metadata: 최상위 `scene_geo`(GeoScene의 source·region·terrain_info·records, origin = frame)와 `truth_maps`(legend, track_origin_m, track_dir, terrain_foldover_pixels)를 기록합니다. geo 표적이 없으면 두 키를 생략합니다.
- UF-07-03 validate_metadata_schema: 스키마에 선택 속성(scene_geo, truth_maps)만 더합니다.
- UF-07-04 write_product_arrays: truth_maps 산출물이면 배열 다섯(truth_terrain_height_m float32, truth_building int32, truth_shadow·truth_layover·truth_material uint8)을 쓰고 sha256을 목록에 넣습니다.


P1-5 개정 (2026-12-17, 새 UF 없음, 선택 필드 추가만)

- UF-07-01 build_model_assumptions: 체적 행·수관 감쇠·bragg 면·land_cover 실행 플래그에서 P1-A38 ~ P1-A46 항목을 만듭니다.
- UF-07-02 build_run_metadata: scene_truth의 volume·land_cover 기록, bragg 매개변수, scene_geo.land_cover {files, class_pixels, class_sub_scatterers, canopy_height_source, classes}, truth_maps.legend의 4·5를 더합니다.
- UF-07-03 validate_metadata_schema: 위 키를 선택 속성으로 더합니다.
- UF-07-04 write_product_arrays: land_cover가 있으면 truth_maps 산출물에 여섯째·일곱째 배열 truth_canopy_height_m(float32 [Ny, Nx])·truth_land_cover_code(uint8 [Ny, Nx])를 씁니다.

P2-1 개정 (2026-12-18, 새 UF 없음, 선택 필드 추가만)

- UF-07-01 build_model_assumptions: P2-A1 ~ P2-A8, P2-A10 문장을 실행 추적 플래그(flight_plan, turbulence, attitude, stabilized, earth_curvature)에서 만듭니다.
- UF-07-02 build_run_metadata: 최상위 선택 객체 platform(mode, frame_in, attitude, flight_plan, turbulence, aperture, earth_curvature)을 기록합니다.
- UF-07-03 validate_metadata_schema: 스키마에 platform 선택 속성을 더합니다.
- UF-07-04 write_product_arrays: platform_attitude_deg(float64 [K, 3])와, flight_plan이면 platform_flight 배열 일곱을 씁니다. 요는 연속값으로 펼쳐 씁니다(첫 값 [0, 360)).

P2-2 개정 (2026-12-20, 새 UF 없음, 선택 필드 추가만)

- UF-07-01 build_model_assumptions: P2-A11 ~ P2-A17, P2-A20 문장을 실행 추적 플래그(refractivity, gases, rain, compensation)에서 만듭니다.
- UF-07-02 build_run_metadata: 최상위 선택 객체 atmosphere(model, params, compensation, f_c_hz, reference)를 기록합니다. reference는 격자 중심 화소와 그 화소의 처리 개구 중심 펄스 사이의 다리별 초과 광경로·감쇠(실행 채널, rain이면 H·V도)·경로 앙각이고 UF-04-25로 구합니다.
- UF-07-03 validate_metadata_schema: 스키마에 atmosphere 선택 속성을 더합니다.

---

## IF-08: 영상 품질 평가와 독립 기준모델

Input:  bundle, scatterers, platform_state, validated_config, eval_spec
Output: metrics.json, comparison.json, approximation_budget.json

[‖ parallel: 기준모델 UF-08-01~04와 지표 UF-08-05~10은 서로 독립, UF-08-11·12가 합류]

├── UF-08-01: compute_theoretical_psf
│     Input:  validated_config, derived, range_window, az_window → Output: theory (IRW_m·PSLR_db·ISLR_db, 축별)
│     Note: IRW = 0.886·확폭계수·c/(2B)(지상 환산), 방위는 L_eff = min(처리 개구, λR/L_a), 윈도우 이론 PSLR·ISLR(±16 셀 규약).
│     Verification Owner: UF-local
│
├── UF-08-02: reference_backprojection_direct
│     Input:  raw (산출물, N ≤ 10³ 장면), platform_state, validated_config, grid (≤ 256×256) → Output: slc_ref (complex128 [Ny,Nx])
│     Note: 펄스마다 압축 스펙트럼 RAW(f)·conj(S(f)·H_rx(f))·W(f)를 만들고, 화소의 연속 지연 τ_p에서 역 DFT를 직접 합산(무한 업샘플과 동등, 보간 없음). LFM·윈도우는 자체 구현, 결상 사슬 모듈 import 금지.
│     Verification Owner: UF-local
│
├── UF-08-03: predict_nesz
│     Input:  validated_config (Pt, F, L, 안테나, 기하), grid → Output: nesz_db (float64 [Ny,Nx]), derivation (str)
│     Note: 레이더 방정식으로 독립 유도한 NESZ, 결상 사슬 모듈 import 금지.
│     Verification Owner: UF-local
│
├── UF-08-04: compute_delay_budget
│     Input:  parameter extremes (고도·속도·look·R·BANDSET) → Output: approximation_budget.json
│     Note: 정밀 지연(펄스 내·왕복 중 이동)과 stop-and-go 위상 이력 차, 상수·선형 성분 제거 잔차와 선형 성분의 방위 이동.
│     Verification Owner: UF-local
│
├── UF-08-05: extract_target_chip
│     Input:  slc (complex64), grid, target_pos_m, resolution_m → Output: chip (complex128, ≥ 8배 보간, ±16 셀), chip_axes
│     Note: 피크 주변 칩 절단 후 2D FFT 영채움 보간, 격자 밖이면 EvaluationError.
│     Verification Owner: UF-local
│
├── UF-08-06: measure_psf_cuts               [depends on UF-08-05]
│     Input:  chip, chip_axes → Output: IRW_m, PSLR_db, ISLR_db (range·azimuth 각각)
│     Note: 피크를 지나는 축별 1D 절단, −3 dB 폭, 첫 영점 경계 주엽, 칩 전체 적분.
│     Verification Owner: UF-local
│
├── UF-08-07: measure_peak_position          [depends on UF-08-05]
│     Input:  chip, chip_axes, target_pos_m, grid → Output: offset_px (range, azimuth)
│     Note: 보간 칩 최대점과 진실 위치의 격자 투영 차.
│     Verification Owner: UF-local
│
├── UF-08-08: measure_point_rcs
│     Input:  beta0 선형 칩, 배경 영역, pixel_area_m2 → Output: rcs_dbsm
│     Note: 적분 에너지법(칩 에너지 − 배경 평균 × 화소 수) × 화소 면적.
│     Verification Owner: UF-local
│
├── UF-08-09: measure_distributed_stats
│     Input:  sigma0 선형 영상, polygon, resolution cell spacing → Output: mean_db, ENL, ks_p, n_cells
│     Note: 해상도 셀 간격 추출로 독립 표본 확보(≥ 1000), 지수분포 K-S.
│     Verification Owner: UF-local
│
├── UF-08-10: measure_nesz
│     Input:  sigma0 선형 영상 (표적 없는 영역), noise_enabled → Output: nesz_db | skipped
│     Note: ≥ 10⁴ 화소 선형 평균, noise_enabled=false면 키 생략.
│     Verification Owner: UF-local
│
├── UF-08-11: compare_images                 [depends on UF-08-02]
│     Input:  slc, slc_ref, target 위치 → Output: error_energy_db, peak_loss_db
│     Note: 10·log10(‖slc − slc_ref‖²/‖slc_ref‖²), 점표적 피크 비.
│     Verification Owner: UF-local
│
└── UF-08-12: evaluate_run                   [depends on UF-08-01 ~ UF-08-11]
      Input:  bundle, scatterers, platform_state, validated_config, eval_spec → Output: metrics.json, comparison.json, approximation_budget.json
      Note: eval_spec에 따른 지표 선택, 성립 조건 판정·skipped 기록, 보고서 기록.
      Verification Owner: IF-acceptance — 전 대역 PSF·방사·기하 수락(REQ-020, REQ-021, REQ-022)과 fast/truth 차이 보고(REQ-010)는 사슬 전체 실행에서만 판정


P1-3 추가 (2026-12-05)

[‖ parallel: 측정 UF-08-13 ~ 15·20 ~ 23과 예측 UF-08-16 ~ 19는 서로 독립. 단일 실행은 UF-08-12, 촬영 쌍은 UF-08-24가 합류. 모두 사슬 모듈 import 금지]

├── UF-08-13: estimate_complex_coherence
│     Input:  s1, s2 complex (같은 shape), mask bool (같은 shape), step_px (int, int) → Output: CoherenceEstimate
│     Note: 마스크 안 해상도 단위 간격 점에서 |Σ s1·s2*| / √(Σ|s1|²·Σ|s2|²), 평균 위상 arg(Σ s1·s2*). shape가 다르면 EvaluationError.
│     Verification Owner: UF-local
│
├── UF-08-14: estimate_multilook_enl
│     Input:  looks complex64 [L,Ny,Nx], mask bool [Ny,Nx], step_px → Output: enl (float64), n_cells (int)
│     Note: look마다 마스크 평균 강도로 정규화한 뒤 평균, ENL = ⟨I⟩²/var(I).
│     Verification Owner: UF-local
│
├── UF-08-15: estimate_intensity_autocovariance
│     Input:  slc complex64 [Ny,Nx], mask, lags_px list[(int, int)] → Output: C_I float64 [n_lag]
│     Note: C_I(Δ) = (⟨I(x)I(x+Δ)⟩ − ⟨I⟩²)/(⟨I²⟩ − ⟨I⟩²), 두 화소가 모두 마스크 안인 쌍만 씀.
│     Verification Owner: UF-local
│
├── UF-08-16: predict_subaperture_coherence
│     Input:  validated_config (L_a, λ, 방위 윈도우), SubapertureSpec ×2 → Output: gamma_pred float64 ∈ [0, 1]
│     Note: H_l(ψ) = 왕복 방위 진폭 패턴 sinc²(L_a·sinψ/λ) × 윈도우 × 부개구 지시함수, γ = |∫H₁H₂| / √(∫H₁²·∫H₂²) 수치 적분(ψ 표본 ≥ 4096).
│     Verification Owner: UF-local
│
├── UF-08-17: predict_speckle_autocovariance
│     Input:  validated_config, 격자 간격 (m, m), lags_px → Output: |R_h(Δ)|² float64 [n_lag]
│     Note: 거리는 대역 B·거리 윈도우 스펙트럼, 방위는 H(ψ) 스펙트럼(파수 2k·sinψ)의 정규화 자기상관, 두 축 곱.
│     Verification Owner: UF-local
│
├── UF-08-18: predict_pair_coherence
│     Input:  B, f_c, R, θ_loc, B⊥ (float64), D_n, SNR_a, SNR_b, σ_LOS → Output: {geo, volume, snr, temporal, total, k_z, critical_b_perp_m}
│     Note: γ_geo = max(0, 1 − f_c·B⊥/(R·tanθ_loc·B)), γ_vol = |sinc(k_z·D_n/2)|, k_z = 4πB⊥/(λR sinθ), γ_snr = 1/√((1+1/SNR_a)(1+1/SNR_b)), γ_tmp = exp(−½(4π/λ)²σ_LOS²). B⊥ ≥ B⊥c이면 geo = 0과 경고.
│     Verification Owner: UF-local
│
├── UF-08-19: predict_microcluster_aspect_coherence
│     Input:  size_m float64 [3], λ, 축 단위벡터, SubapertureSpec ×2, 방위 윈도우 → Output: gamma_pred float64
│     Note: 미세점 쌍의 기댓값이 상자 특성함수 Π sinc(Δq_i·D_i/2)(Δq = 2k(ℓ(ψ₁) − ℓ(ψ₂)))이므로 두 부개구 가중으로 이중 적분 후 정규화.
│     Verification Owner: UF-local
│
├── UF-08-20: project_face_to_grid
│     Input:  polygon_m float64 [M,3], platform_state (직선 궤적), BPGrid, inset_res float = 3 → Output: mask bool [Ny,Nx], h_m float64 [Ny,Nx] (마스크 밖 NaN)
│     Note: 화소와 방위 좌표·궤적선 거리가 같은 면 위 점(면과 원의 교점 중 레이더 쪽)을 구해 면 안이면 마스크에 넣고, 경계에서 3 해상도 단위 안쪽만 남김. 직선 궤적이 아니면 EvaluationError(metric="face_projection").
│     Verification Owner: UF-local
│
├── UF-08-21: fit_k_distribution
│     Input:  intensity float64 [n] (패치당 1개), mean_pred float64 > 0, nu float64 > 0 → Output: {ks_p, nu_hat, n}
│     Note: CDF F(I) = 1 − (2/Γ(ν))·(νI/μ)^{ν/2}·K_ν(2√(νI/μ)) (scipy.special.kv), ν̂ = 1/(⟨I²⟩/(2⟨I⟩²) − 1). 분모 ≤ 0이면 ν̂ = inf.
│     Verification Owner: UF-local
│
├── UF-08-22: fit_phase_height_slope
│     Input:  interferogram complex128 [n], h_m float64 [n], k_z_hint float64 → Output: {slope_rad_per_m, n_bins}
│     Note: 폭 ≤ π/(2|k_z|) 높이 구간별 평균 복소값을 구하고, 인접 구간 위상차 / 구간 간격을 가중 평균(위상 펼침 없음).
│     Verification Owner: UF-local
│
├── UF-08-23: sample_target_values
│     Input:  slc complex64 [Ny,Nx] 또는 [L,Ny,Nx], BPGrid, positions_m float64 [n,3] → Output: complex128 [n] 또는 [L,n]
│     Note: 표적이 격자 절점 위(간격의 1e-3 이내)이면 그 화소 값, 아니면 EvaluationError(metric="target_values").
│     Verification Owner: UF-local
│
└── UF-08-24: evaluate_pair                  [depends on UF-08-13, UF-08-18, UF-08-20, UF-08-22]
      Input:  bundle_a, bundle_b, 각 실행의 scatterers·platform_state·validated_config, pair_spec → Output: pair_metrics.json
      Note: 격자 동일 확인, 두 궤적에서 B⊥·R·θ_loc 계산, 영역별 측정 |γ|·평균 위상과 예측 요인 기록, 기울어진 면은 위상-높이 기울기.
      Verification Owner: IF-acceptance — 기선·시간·높이 폭 탈상관(REQ-017, REQ-018, REQ-019)은 두 실행의 전 사슬에서만 판정(tests/e2e/test_insar_pair_e2e.py)

개정: UF-08-12 evaluate_run — eval_spec.metrics의 face_radiometry(UF-08-20 + UF-08-09), speckle(UF-08-13 ~ 17), texture(UF-08-21), target_aspect(UF-08-23 + UF-08-13 + UF-08-19)를 처리해 metrics.json 선택 키로 기록합니다(기존 키 불변).


P1-2 추가 (2026-12-07) — 독립 기준식(UF-08-25 ~ UF-08-29)은 IF-03 모듈을 import하지 않음

├── UF-08-25: reference_dielectric_constant
│     Input:  material spec, f_c_hz float64, model ∈ {hallikainen1985, klein_swift1977, meissner_wentz2004, itu_p2040_4} → Output: eps complex128 | pec
│     Note: IF-08이 원문에서 따로 옮긴 계수로 계산. Meissner·Wentz 2004는 물의 C·X 대역 대조 전용. 측정값 편차 기록용 원문 측정값 표도 함께 둠.
│     Verification Owner: UF-local
│
├── UF-08-26: predict_surface_backscatter
│     Input:  ScatteringSpec, eps | pec, k float64, theta_loc float64 [n] → Output: sigma0_hh, sigma0_vv, sigma0_hv float64 [n], copol_phase_rad float64 [n]
│     Note: 프레넬·SPM(gaussian·exponential, pec 극한)·Oh 1992를 따로 구현.
│     Verification Owner: UF-local
│
├── UF-08-27: predict_tilted_face_polarimetry  [depends on UF-08-26]
│     Input:  face normal float64 [3], 셀 위치 float64 [n,3], 개구 중심 플랫폼 위치 float64 [3], ScatteringSpec, eps, k → Output: sigma0_radar{hh, vv, hv} float64 [n], theta_or_pred_rad float64 [n] (Lee 2000, 셀별), slopes {omega, eta, phi} rad [n]
│     Note: 채널 σ⁰는 국부 산란 행렬을 회전해 구하고, 방위각은 면 법선에서 구한 방위·거리 경사로 tan θ_or = tan ω/(−tan η·cos φ + sin φ)에서 구함(두 경로가 독립).
│     Verification Owner: UF-local
│
├── UF-08-28: estimate_orientation_angle
│     Input:  s_hh, s_hv, s_vv complex [n] (같은 셀) → Output: theta_or_rad float64 ∈ (−π/4, π/4], n int
│     Note: s_RR = (s_hh − s_vv + 2j·s_hv)/2, s_LL = (s_vv − s_hh + 2j·s_hv)/2, θ̂ = ¼[arg⟨s_RR·s_LL*⟩ + π], θ̂ > π/4이면 θ̂ − π/2(Lee 외 2002, P1-A13 확인 대상).
│     Verification Owner: UF-local
│
├── UF-08-29: compute_pauli_components
│     Input:  s_hh, s_hv, s_vv complex [n] → Output: odd float64 [n] = |s_hh + s_vv|², even float64 [n] = |s_hh − s_vv|², cross float64 [n] = 4|s_hv|²
│     Note: 정준 표적 피크와 분포면 평균 모두에 씀.
│     Verification Owner: UF-local
│
└── UF-08-30: evaluate_polarimetric_set      [depends on UF-08-05, UF-08-13, UF-08-20, UF-08-25 ~ UF-08-29]
      Input:  PolarimetricSet, pol_spec → Output: pol_metrics.json
      Note: 묶음의 config가 polarization 외 같은지 확인한 뒤 다음을 계산하고, 필요한 채널이 없으면 skipped에 기록.
        영역별: 채널 σ⁰·비, HH-VV 상관과 위상, HH-HV 상관, 편파 방위각
        표적별: 칩 보간 복소 피크로 채널 비·위상·Pauli
        잡음 영역: HV·VH 상관
      Verification Owner: IF-acceptance — 채널 간 간섭성·편파 분해·방위각(REQ-028 ~ REQ-030)은 채널 실행 여러 개의 전 사슬에서만 판정(tests/integration/test_polarimetric_coherence_integration.py, tests/integration/test_canonical_polarimetry_integration.py, tests/integration/test_orientation_angle_integration.py, tests/e2e/test_quad_pol_scene_e2e.py)

개정: UF-08-12 evaluate_run — scattering 면의 distributed·faces 예측(predicted_sigma0_db·predicted_beta0_db)을 셀별 θ_loc에서 UF-08-25 ~ UF-08-27로 구합니다. 실행의 채널을 쓰고, 기울어진 면은 회전 후 값입니다. 기존 키는 그대로입니다.


P1-1 추가 (2026-12-10) — 독립 기준식(UF-08-31, UF-08-33, UF-08-34, UF-08-36)은 IF-10과 UF-03-19 ~ UF-03-23을 import하지 않음

├── UF-08-31: predict_shadow_interval
│     Input:  상자 건물(y_f·y_b float64 m, h float64 m > 0), 지면 높이 float64 m, θ_i float64 rad (개구 중심) → Output: dark_m float64 [2] = [y_b − h·tan θ_i, y_f], layover_m float64 [2] = [y_f, y_f + h·cot θ_i]
│     Note: 영상 좌표(지면 격자) 기준. GEOM0처럼 레이더가 +y 쪽에서 −y를 볼 때의 식이고, 다른 시선 방향은 지거리 축 단위 벡터로 회전해 씀.
│     Verification Owner: UF-local
│
├── UF-08-32: measure_shadow_profile          [depends on UF-08-31]
│     Input:  beta0_db float32 [Ny,Nx], BPGrid, 건물 방위 구간 float64 [2] m, 예측 dark_m·layover_m, 지거리 해상도 float64 m, 건물 없는 장면의 beta0_db | None → Output: measured_dark_m float64 [2], depth_db float64, outside_delta_db float64 | None
│     Note: 방위 가운데 60 %를 선형 평균한 거리 단면에서 바깥 지면 평균(어두운·layover 구간에서 4셀 넘게 떨어진 곳), layover 구간 평균을 각각 먼 끝·가까운 끝의 밝은 쪽으로 두고, 그보다 6 dB 낮은 위치를 그림자 한가운데에서 바깥으로 훑어 선형 보간으로 찾음(Q-37). 어두운 구간 평균(양 끝 2셀 제외)은 깊이에 씀.
│     Verification Owner: UF-local
│
├── UF-08-33: predict_bistatic_spm
│     Input:  ScatteringSpec, eps | pec (UF-08-25), k float64, normal float64 [3], k_in·k_out float64 [n,3] → Output: f complex128 [n,2,2], sigma0_bistatic float64 [n,2,2]
│     Note: 1차 SPM 쌍정식을 원문에서 따로 옮겨 구현(UF-03-23과 독립). 단상 극한은 UF-08-26과 같아야 함.
│     Verification Owner: UF-local
│
├── UF-08-34: predict_double_bounce           [depends on UF-08-25, UF-08-26, UF-08-33]
│     Input:  지면·앞벽 기하(벽 길이 L, 높이 h, 밑선 위치), 지면·벽의 재질·거칠기, PlatformState(처리 개구 펄스), 방위 창, 채널, Scatterers(IF-03, 위치·σ·소속 면), 블록 중심 펄스 목록(metadata.raytracing) → Output: line_m float64 (앞벽 밑선의 영상 위치), energy_m2 {coherent, incoherent, single, total} float64, families {key: sum_abs2_m2 float64}, hh_vv_db float64, phase_hhvv_deg float64
│     Note: ① 8πL²h²|Γ_g·Γ_w|²/λ²·F(h)·sinc²(kL sin φ)의 창 가중 펄스 평균(F(h) = |∫₀¹ exp(j·c·t²)dt|², c = k·h²·sin²θ_i/R, 벽 높이 방향 근거리 손실, Q-36. θ_i가 45°가 아니면 8π 대신 16π sin²θ_i)(Γ는 UF-08-26의 프레넬 × exp(−2(ks cos θ)²), 채널 행렬은 BSA 이면각 규약) ② 가족별 Σ|a|²를 부산란체마다 블록 중심 기하의 쌍정 SPM(UF-08-33)과 반사 계수로 구해 합산(경로 성립은 해석 기하: 반사점이 반사면 안, 두 다리가 건물에 막히지 않음) ③ 선 영역에 결상되는 단일 산란 부산란체의 σ 합(P1-2 σ⁰, layover 투영).
│     Verification Owner: UF-local
│
├── UF-08-35: measure_double_bounce_line
│     Input:  sigma0_db float32 [Ny,Nx], BPGrid, 예측 line_m, 벽 방위 구간 float64 [2] m, 해상도(지거리·Δaz) float64 m → Output: measured_line_m float64, length_m float64, energy_m2 float64 (REQ-012 점표적 적분 RCS 정규화), line_pixels bool [Ny,Nx]
│     Note: 거리 단면 최대 위치(포물선 보간), 방위 단면(거리 ±2셀 합, 3셀 이동 평균)이 가운데 60 % 평균의 −6 dB 이상인 길이, 선 영역 Σσ⁰·A_pix의 적분 RCS(UF-08-08과 같은 정규화). 채널 비·위상은 UF-08-30이 두 채널의 line_pixels로 구함.
│     Verification Owner: UF-local
│
├── UF-08-36: predict_mesh_canonical_rcs
│     Input:  shape ∈ {plate, dihedral, trihedral}, 치수 float64 m, λ float64 m, 시선과 형상 축의 기하, PlatformState(처리 개구 펄스), 방위 창, 평판 재질 eps | pec → Output: rcs_m2 float64, pattern_loss_db float64 ≤ 0
│     Note: REQ-009 해석식(평판 4πA²/λ², 이면각 8πa²b²/λ², 삼면각 4πa⁴/(3λ²)) × 평판·이면각 PO 방위 패턴 sinc²(k a sin φ)의 창 가중 펄스 평균. 유전체 평판은 |R(0)|²(UF-08-26의 프레넬). UF-03-01을 import하지 않고 따로 구현.
│     Verification Owner: UF-local
│
└── UF-08-37: evaluate_block_update           [depends on UF-08-11, UF-08-32, UF-08-35]
      Input:  pulse 실행 bundle, block 실행 bundle 목록(block_deg별), 각 실행의 validated_config, block_spec {targets, stage_s} → Output: block_error.json
      Note: 후보마다 차 에너지 Σ|SLC_b − SLC_p|²/Σ|SLC_p|²(dB), 그림자 경계·이중 반사 선 위치 차(셀), 장면 단계 시간을 기록하고 기본값 판정(기본값 통과, 한 단계 큰 후보 위반)을 적음. 격자·장면이 다르면 EvaluationError(metric="block_update").
      Verification Owner: IF-acceptance — 블록 근사의 오차는 같은 config의 pulse·block 실행 전 사슬 비교에서만 판정(tests/integration/test_block_vs_pulse_integration.py)

P1-1 개정 (2026-12-10)

- UF-08-12 evaluate_run: eval_spec.metrics의 shadow(UF-08-31·32), double_bounce(UF-08-34·35, families는 metadata.raytracing.families와 비교), mesh_rcs(UF-08-36 + UF-08-05·08)를 처리해 metrics.json 선택 키로 기록합니다. 예측 전제가 깨진 표적(수평 지면 위 상자 건물이 아님, 다른 건물·그림자와 겹침)은 skipped에 사유를 적습니다.
- UF-08-30 evaluate_polarimetric_set: 이중 반사 선 영역과 메시 정준 표적 피크의 HH/VV 비·HH−VV 위상을 예측(UF-08-34·36과 BSA 행렬)과 함께 pol_metrics.json의 double_bounce·targets에 기록합니다.


P1-4 추가 (2026-12-14) — 정답 지도 산출물만 읽고 IF-12를 import하지 않음

└── UF-08-38: measure_truth_consistency
      Input:  beta0_db float32 [Ny,Nx], truth_shadow·truth_layover·truth_material uint8 [Ny,Nx], truth_building int32 [Ny,Nx], BPGrid, 해상도(지거리·방위) float64 m → Output: {shadow_mean_db, ground_mean_db, depth_db, n_shadow_pixels, n_ground_pixels}
      Note: 그림자 화소(shadow = 1, layover = 0, building = 0)와 지면 화소(material = 1, shadow = layover = 0)를 각 영역 경계에서 거리 방향 2 지거리 셀, 방위 방향 2 방위 셀 넘게 떨어진 것만 남기고(직사각 구조 요소 침식), β⁰ 선형 평균의 dB 차를 냅니다. 화소가 없으면 skipped.
      Verification Owner: UF-local

P1-4 개정 (2026-12-14): UF-08-12 evaluate_run — eval_spec.metrics의 truth_consistency를 UF-08-38로 처리합니다. 정답 지도 산출물이 없으면 skipped(reason "truth_maps product required").


P1-5 추가 (2026-12-17) — 독립 기준식은 IF-03(UF-03-24 ~ UF-03-27)과 IF-04를 import하지 않음

├── UF-08-39: predict_volume_sigma0
│     Input:  h_v float64 [n] m, κ float64 Np/m, γ⁰_v float64, channel, θ_n·α·α_r·θ_i float64 [n] rad, sigma0_ground float64 [n] 선형 → Output: sigma0_img float64 [n] 선형, tau2 float64 [n]
│     Note: σ⁰_h = γ⁰_v·w_pq·(cos θ_n / cos α)·(1 − τ²) + τ²·σ⁰_ground, τ² = exp(−2κ h_v cos α / cos θ_n), w_hh = w_vv = 1, w_hv = 1/3, F = sin θ_i cos α_r / sin(θ_i − α_r). 수평이면 γ⁰_v·w·cos θ·(1 − τ²) + τ²σ⁰_g
│     Verification Owner: UF-local
│
├── UF-08-40: predict_rvog_coherence
│     Input:  h_v float64 m, κ float64 Np/m, θ_n·α float64 rad, k_z float64 rad/m, mu float64 ≥ 0 → Output: gamma complex128, phase_center_height_m float64
│     Note: γ_v 적분은 해석식(지수 × 복소 지수의 닫힌 꼴)으로, μ = 0·k_z = 0 극한 포함. h_c = arg γ / k_z(k_z = 0이면 NaN)
│     Verification Owner: UF-local
│
├── UF-08-41: predict_wind_sea_sigma0
│     Input:  u10_m_s float64, wind_dir_rad float64, eps complex128(UF-08-25), k float64 rad/m, θ float64 [n] rad, φ_w float64 [n] rad, channel → Output: sigma0 float64 [n] 선형, k_bragg float64 [n], psi float64 [n]
│     Note: Elfouhaily 스펙트럼을 IF-03과 따로 원문에서 옮김(P15-D8). Bragg 계수는 UF-08-26의 독립 식
│     Verification Owner: UF-local
│
├── UF-08-42: measure_vegetation_consistency
│     Input:  sigma0_db float32 [Ny,Nx], truth_material·truth_shadow·truth_layover·truth_land_cover_code uint8 [Ny,Nx], truth_canopy_height_m·truth_terrain_height_m float32 [Ny,Nx], BPGrid, 분류표(κ, γ⁰_v), 지면 surface 모델, θ_i float32 [Ny,Nx], 해상도(지거리·방위) float64 m, az_dir, 처리 창 2개 → Output: {measured_mean_db, predicted_mean_db, diff_db, n_pixels, n_sidelobe_excluded}
│     Note: 판정 화소는 REQ-048 정의(material 4, 그림자·layover 0, 거리 방향 max h_v·cot θ_i + 2 지거리 셀, 방위 2 셀 여백, 부엽 보호의 기준은 식생 예측 평균). 화소별 경사·국부 입사각은 정답 지형 높이 지도의 기울기에서 구하고 UF-08-39로 예측. 판정 화소 < 10³이면 skipped
│     Verification Owner: UF-local
│
└── UF-08-43: measure_volume_shadow_zones
      Input:  beta0_db float32 [Ny,Nx], BPGrid, 건물(뒷벽 y, 방위 범위 [x0, x1], 높이 H m), 체적 영역 끝 y, h_v float64 m, θ_i float64 rad, 해상도 float64 m ×2 → Output: {dark_mean_db, open_mean_db, n_dark, n_open}
      Note: 어두운 구역 d ∈ [2 지거리 셀, (H − h_v/sin²θ)·tan θ − 2 지거리 셀], 열린 구역 d ∈ [25 m, 영역 끝 − (h_v cot θ + 2 셀)], 방위는 건물 끝에서 2 방위 셀 안쪽(REQ-047)
      Verification Owner: UF-local

P1-5 개정 (2026-12-17)

- UF-08-12 evaluate_run: eval_spec.metrics에 volume(UF-08-39), water(UF-08-41), vegetation_consistency(UF-08-42), volume_shadow(UF-08-43)를 더합니다. 성립 조건이 안 되면 skipped에 사유를 씁니다.
- UF-08-18 predict_pair_coherence: 체적 표적이 있는 영역은 γ_vol을 UF-08-40의 RVoG로 바꾸고 phase_center_height_m을 냅니다. 체적이 없는 영역은 기존 미세 군집 식 그대로입니다.
- UF-08-24 evaluate_pair: 체적 영역의 regions 항목에 phase_center_height_m(측정 = 평균 위상 / k_z)과 predicted.phase_center_height_m을 더합니다.
- UF-08-30 evaluate_polarimetric_set: 체적 표적 영역의 predicted_ratio_db(hv_vv −4.77 dB, hh_vv 0 dB)와 copol predicted |γ| 1/3을 더합니다.

P2-1 추가 (2026-12-18) — 독립 기준식은 IF-02(UF-02-07 ~ UF-02-12)와 IF-04·IF-05를 import하지 않음

├── UF-08-44: predict_antenna_pointing
│     Input:  펄스 위치 E [K,3], 자세 [K,3](metadata·platform_attitude), 장착(L, s_m, side), antenna 모드, frame, 표적 위치, 레이더 매개변수, 방위 창 → Output: 축 [K,3,3], G_k [K], 펄스별 거리 압축 피크 세기 예측 [K], 결상 피크 예측 (Σ_k w_k G_k / R_k²)²
│     Note: 독립 회전식(측지 NED, ZYX, b_b, 안정화), REQ-003 이득식, 정합필터 피크 이득.
│     Verification Owner: UF-local
│
├── UF-08-45: measure_pulse_peak_profile
│     Input:  raw [K, n_fast], waveform → Output: 펄스별 피크 세기 [K] W
│     Note: IF-08 안의 정합 압축과 8배 업샘플, 피크 이웃 포물선 보정.
│     Verification Owner: UF-local
│
├── UF-08-46: estimate_doppler_centroid
│     Input:  raw 또는 rc [K, n], PRF → Output: f_dc Hz(PRF로 접은 값)
│     Note: ACCC: f_dc = PRF/(2π)·arg Σ s(k+1)·s*(k)(거리 표본 전체 합).
│     Verification Owner: UF-local
│
├── UF-08-47: geodesy_reference
│     Input:  측지·E 점들 → Output: Vincenty 역해(거리, 출발·도착 방위), 타원체 높이, 연직선 위 높이 풀이
│     Note: UF-06-04와 독립 구현.
│     Verification Owner: UF-local
│
├── UF-08-48: turbulence_reference
│     Input:  turbulence spec, V_a, 실현 [R, M, 3] → Output: 해석 S_δp(f)·Gauss-Markov 스펙트럼, Welch 평균의 1/3 옥타브 대역 차 dB, 분산 비
│     Note: 원문 대조(P21-D10) 뒤 구현.
│     Verification Owner: UF-local
│
└── UF-08-49: evaluate_p21_metrics           [depends on UF-08-44 ~ UF-08-48, UF-08-06, UF-08-07]
      Input:  ProductBundle(metadata.platform 포함), 기준 실행 묶음(선택), 표적 목록 → Output: metrics.json 선택 블록 p21(펄스 피크 프로파일 차, 도플러 중심 차, 피크 위치·세기 비, PSF 축 IRW·PSLR, 곡률 대조)
      Verification Owner: guard-rail + IF-chain

P2-1 개정 (2026-12-18)

- UF-08-06 measure_psf_cuts: ψ_c ≠ 0이면 표적의 k_c 펄스 시선 수평 투영(거리)과 그 수직(방위)을 따라 절단합니다(P21-D8). ψ_c = 0이면 지금과 같습니다.
- UF-08-12 evaluate_run: metadata.platform이 있으면 UF-08-49를 부릅니다.

P2-2 추가 (2026-12-20) — 독립 기준식은 사슬의 대기 모듈(UF-04-18 ~ UF-04-25)과 IF-04·IF-05·IF-06을 import하지 않음

├── UF-08-50: itu_atmosphere_reference
│     Input:  h_m, rho0_gm3, f_hz, (강우) rate_mm_h·elevation_rad·tau_rad → Output: T, P, ρ, e; γ_o, γ_w dB/km; k, α, γ_R dB/km
│     Note: P.835-7, P.676-13(사슬과 다른 추출 경로로 옮긴 선 목록, P22-D8), P.838-3을 따로 구현합니다. 검증 예제 기준값(source_check.json의 itu_validation_examples: P.676 29개 주파수, P.838 16행)과 상대 10⁻⁶로 대조합니다(REQ-058).
│     Verification Owner: UF-local
│
├── UF-08-51: integrate_leg_reference        [depends on UF-08-47, UF-08-50]
│     Input:  안테나 점·산란체 점 E, frame, 높이 정의 ∈ {flat, geodetic}, 대기 매개변수, 편파 → Output: ΔL m, A dB(기체, 강우)
│     Note: 직선을 따라 적응 Gauss–Kronrod 적분(상대 허용 10⁻¹⁰). geodetic은 적분점마다 UF-08-47의 타원체 높이를 씁니다. 강우 높이 경계와 h = 0에서 구간을 나눕니다.
│     Verification Owner: UF-local
│
├── UF-08-52: predict_atmosphere_image_effects [depends on UF-08-51]
│     Input:  metadata(펄스 위치·속도), 표적·격자, 대기 매개변수, 채널, 면 마스크 → Output: 펄스별 위상 이력 예측 rad [K], 미보상 이동 예측(거리·방위 화소), 피크 세기 비 dB, σ⁰ 편향 dB
│     Note: 처리 개구 중심 펄스에서 "진공 거리 = 참 거리 + (ΔL_tx + ΔL_rx)/2"와 "진공 거리 변화율 = 참 거리 변화율 + d/dt((ΔL_tx + ΔL_rx)/2)"를 격자 면 위 점으로 풉니다(뉴턴 반복, 변화율은 중앙 차분). σ⁰ 편향은 면 마스크 안 화소별 −(A_tx + A_rx)의 평균입니다.
│     Verification Owner: UF-local
│
├── UF-08-53: stop_and_go_trajectory_budget
│     Input:  생성 궤적 표본(platform_flight 산출물 또는 FlightStates), 펄스 상태, 판정 점, f_c, 격자 간격 → Output: 판정 점별 위상 차 최대 rad, 선형 맞춤 뒤 잔류 rad, 이동 화소, 해석 추정 rad
│     Note: 생성 궤적 왕복은 수신 위치를 생성 표본의 3차 Hermite 보간으로 두고 cτ = |p(t_k) − x| + |p(t_k + τ) − x|를 고정점 반복으로 풉니다. 이동 화소는 지거리 투영 뒤 지거리 격자 간격입니다(P22-D9). 해석 추정은 2π/λ·|û·½aτ²|입니다.
│     Verification Owner: UF-local
│
├── UF-08-54: ray_bending_budget             [depends on UF-08-51]
│     Input:  안테나·산란체 점(고도 500 ~ 15,000 m, 경사거리 ≤ 50 km), refractivity → Output: 직선 대 휨 광선 광경로 차 m와 경사거리 화소, 닫힌 식 대 타원체 직선 적분 차 m
│     Note: 구면 성층 매질(국부 곡률 반경)의 Snell 불변량 n r sin z = 상수로 두 점을 잇는 광선을 사격법으로 찾고 광경로 ∫n ds를 적분합니다. 직선 광경로도 같은 구면 성층 높이로 구해, 같은 매질 안의 휨 효과만 남깁니다.
│     Verification Owner: UF-local
│
└── UF-08-55: evaluate_p22_metrics           [depends on UF-08-50 ~ UF-08-54, UF-08-05, UF-08-07, UF-08-09]
      Input:  ProductBundle(metadata.atmosphere 포함), 대기 없는 짝 실행 묶음(선택), 표적·면 목록 → Output: metrics.json 선택 블록 atmosphere, approximation_budget.json 선택 배열 p22
      Verification Owner: guard-rail + IF-chain

P2-2 개정 (2026-12-20)

- UF-08-04 compute_delay_budget: 거리 이동 dr를 지거리 화소로 바꿀 때 sin θ로 나눕니다(F-284와 같은 잘못, 결합 이동은 이미 나눔, P22-D9). UF-08-53·UF-08-54의 행을 approximation_budget.json의 p22 배열로 씁니다.
- UF-08-12 evaluate_run: metadata.atmosphere가 있으면 UF-08-55를 부릅니다.

---

## IF-09: 실행 조정 (공개 API)

Input:  config, state_vectors, output_dir, options
Output: result (RunResult), benchmark.json (profile=true)

[→ sequential]

├── UF-09-01: derive_rng_streams
│     Input:  seed (int ≥ 0) → Output: rng_scene, rng_noise (numpy.random.Generator, PCG64)
│     Note: SeedSequence(seed).spawn(2), 백엔드와 무관.
│     Verification Owner: UF-local
│
├── UF-09-02: select_backend
│     Input:  options.backend, options.gpu_fallback, 장치 탐지 결과 → Output: BackendHandle, backend_used, fallback_reason | BackendError
│     Note: auto는 GPU 가용 시 gpu, 실패 시 정책에 따라 CPU 재실행 또는 오류, 폴백은 경고로 기록.
│     Verification Owner: UF-local
│
├── UF-09-03: record_execution_trace
│     Input:  (컨텍스트 관리자) 모듈 호출 이벤트 → Output: execution_trace (ExecutionTrace)
│     Note: 공개 UF에 데코레이터로 모듈 id 기록, mode·noise·window·delay_model 등 플래그 수집.
│     Verification Owner: UF-local
│
├── UF-09-04: profile_stage
│     Input:  stage name, 호출 대상 → Output: StageRecord (wall_s, peak_mem_b, backend_used)
│     Note: 단계별 시간(GPU는 동기화 후 측정)과 피크 메모리 수집.
│     Verification Owner: UF-local
│
├── UF-09-07: allocate_array_store
│     Input:  output_dir, 배열 명세 (name, shape, dtype) → Output: array_store (ArrayStore, np.memmap 핸들)
│     Note: output_dir/.partial/에 1회 할당, 디스크 여유 사전 확인, IF-07이 이름 변경으로 확정, 실패 시 일괄 삭제.
│     Verification Owner: UF-local
│
├── UF-09-05: run_scenario                   [depends on UF-09-01 ~ UF-09-04, UF-09-07, IF-01 ~ IF-08]
│     Input:  config, state_vectors, output_dir, options → Output: result (RunResult)
│     Note: IF-01 → (IF-02 ‖ IF-03) → IF-04 → IF-05 → IF-06 → IF-07 → (IF-08) 조립, input_hash 계산, 오류 시 .partial 정리.
│     Verification Owner: IF-acceptance — CPU 비트 재현성과 CPU/GPU 등가(REQ-023), truth 모드 금지 함수 부재(REQ-025)는 전체 실행으로 판정
│
└── UF-09-06: run_benchmark                  [depends on UF-09-05]
      Input:  config, output_dir, n_warmup=1, n_repeat ≥ 5 → Output: benchmark.json
      Note: 반복 실행 중앙값과 측정 조건·HW 사양, 작업자 수 sweep별 시간·피크 메모리·raw sha256, 비용 모델 기록. 실행별 벽시계 시간 중앙값을 시간 상한과 비교(Q-06 기준 장면: CPU 8코어 ≤ 30분, GPU ≤ 30초).
      Verification Owner: IF-acceptance — 성능은 실제 기준 HW·장면에서만 의미가 있음(REQ-024)


P1-3 개정 (2026-12-05, 새 UF 없음)

- UF-09-01 derive_rng_streams: (run_seed, scene_seed = None, epoch_seed = None) → rng_scene, rng_noise, rng_epoch | None. scene = SeedSequence(scene_seed 또는 run_seed).spawn(2)[0], noise = SeedSequence(run_seed).spawn(2)[1], epoch = SeedSequence(epoch_seed).spawn(3)[2]. 선택 인자를 주지 않으면 P0와 같은 두 스트림입니다.
- UF-09-05 run_scenario: rng_epoch를 IF-03에 넘기고 slc_subaperture를 ArrayStore에 할당합니다. 촬영 쌍 API는 두지 않습니다(run_scenario 2회 + UF-08-24).

P1-2 개정 (2026-12-07, 새 UF 없음)

- UF-09-01 derive_rng_streams: polarization 인자를 더합니다. 있으면 rng_pol = SeedSequence(scene_seed 또는 run_seed).spawn(4)[3]이고, noise = SeedSequence(run_seed).spawn(2)[1].spawn(4)[c]입니다(c = HH 0, HV 1, VH 2, VV 3). 없으면 기존 스트림 그대로입니다.
- UF-09-05 run_scenario: rng_pol을 IF-03에 넘깁니다. 편파 전용 공개 API는 두지 않습니다(run_scenario 채널마다 + UF-08-30). 채널 config는 `scenarios.polarimetric_channel_configs`가 만듭니다.

P1-1 추가·개정 (2026-12-10)

└── UF-09-08: run_raytracing_benchmark       [depends on UF-09-05]
      Input:  config (URBAN0, scenarios.urban0_config), output_dir Path, backends ⊆ {cpu, gpu} → Output: reports/performance/p1_raytracing_urban0.json
      Note: 백엔드마다 run_scenario(profile=true, gpu_fallback=forbid)를 실행해 측정 환경, BVH 구축 시간, 차수별 광선 수, 등가 산란체 수, 단계별 시간(장면·가시성·경로·합성·결상), 최대 호스트·GPU 메모리, 경고 목록을 기록하고, update = pulse 실행과의 차 에너지(UF-08-37)를 덧붙임.
      Verification Owner: IF-acceptance — 성능과 CPU/GPU 등가는 실제 장면의 전 사슬에서만 의미가 있음(tests/e2e/test_urban_scene_e2e.py, REQ-036)

- UF-09-05 run_scenario: 메시 표적이 있으면 IF-03 다음에 IF-10(UF-10-10)을 부르고 TracedScene.scatterers를 IF-04에, summary를 IF-07에 넘깁니다. IF-08에는 IF-03의 Scatterers를 넘깁니다. 메시 표적이 없으면 IF-10을 부르지 않습니다. input_hash = SHA-256(config_hash ‖ state_vectors 바이트 ‖ 메시 파일 sha256(표적 순서))이고, 메시 파일이 없으면 기존과 같습니다. profile 단계에 bvh·visibility·chains·mixed를 더합니다.
- UF-09-04 profile_stage: GPU 단계는 동기화 뒤 시간을 재고, 최대 GPU 메모리(CuPy 메모리 풀 최대 사용량)를 함께 기록합니다.


P1-4 개정 (2026-12-14, 새 UF 없음)

- UF-09-05 run_scenario: truth_maps가 요청되면 IF-05 다음에 IF-12(UF-12-04)를 CPU에서 부르고 결과를 IF-07에 넘깁니다. input_hash에 geo 파일 sha256(DEM, 건물, 표적 순서)을 넣습니다. profile 단계에 geo·truth_maps를 더합니다.
- UF-09-08 run_raytracing_benchmark: 기록 파일 이름과 추가 필드(geo 단계 시간, 부산란체 수, 삼각형 수, 정답 지도 시간)를 인자로 받아 GEOREG0 기록 `reports/performance/p1_geo_georeg0.json`도 같은 방식(백엔드별 별도 프로세스)으로 남깁니다(REQ-042). URBAN0 기록 형식은 그대로입니다.


P1-5 개정 (2026-12-17, 새 UF 없음)

- UF-09-01 derive_rng_streams: 체적 행이 있으면 volume 스트림 SeedSequence(scene.seed 또는 run.seed).spawn(5)[4]를 더합니다. 없으면 만들지 않습니다.
- UF-09-05 run_scenario: input_hash에 land_cover 파일 sha256(분류, 수관 높이)을 더하고, profile 단계에 land_cover·volume을 더합니다. IF-12에 GeoScene.land_cover를 그대로 넘깁니다.
- UF-09-08 run_raytracing_benchmark: 기록 파일 p1_volume_georeg0.json과 추가 필드(land_cover 단계 시간, 체적·수면 부산란체 수)를 더합니다(REQ-049).

P2-1 개정 (2026-12-18, 새 UF 없음)

- UF-09-01 derive_rng_streams: turbulence가 있으면 turbulence = SeedSequence(run.seed).spawn(6)[5]를 만들고, IF-01에 넘길 함수로도 제공합니다.
- UF-09-05 run_scenario: IF-01 호출에 turbulence 스트림 함수를 넘기고, profile 단계에 trajectory·attitude를 더합니다.
- UF-09-08 run_raytracing_benchmark: 같은 별도 프로세스 방식으로 reports/performance/p2_platform.json(장면, 백엔드, 단계별 시간, 최대 메모리)을 남깁니다.

P2-2 개정 (2026-12-20, 새 UF 없음)

- UF-09-04 profile_stage: atmosphere 단계(모델 생성, 기여·BP·K_g의 대기 항)를 더합니다.
- UF-09-05 run_scenario: 대기 블록이 있으면 DerivedQuantities.atmosphere를 IF-04·IF-05·IF-06·IF-07에 넘깁니다(보상 키는 IF-05·IF-06만 읽음). 새 난수 스트림은 없습니다.
- UF-09-08 run_raytracing_benchmark: 같은 별도 프로세스 방식으로 reports/performance/p2_atmosphere.json(장면, backend, 측정 환경, 단계별 시간 s(대기 경로 계산·합성·결상·보정), 최대 호스트·GPU 메모리 B)을 남깁니다(REQ-061).

---

## IF-10: 메시 가시성과 다중 반사 경로 (레이트레이싱, 2026-12-10)

Input:  validated_config, platform_state, scatterers (tri_id), scene_mesh, backend
Output: traced (TracedScene), warnings

[→ sequential: UF-10-01 블록 계획 → UF-10-02 BVH(호스트 1회) → 블록마다 UF-10-04 가시성 → UF-10-06 → UF-10-07 → UF-10-08 → UF-10-11 결맞음 사슬 → UF-10-09 혼합 경로 → UF-10-10 조립]
[블록끼리는 독립이라 processing.workers로 나눌 수 있고, 결과는 블록 오름차순으로 합칩니다. 광선과 (산란체, 블록) 쌍은 memory_budget_gb 안의 묶음으로 처리합니다. UF-10-03은 CPU(NumPy)와 GPU(CuPy)가 같은 식·같은 판정 순서입니다.]

├── UF-10-01: plan_update_blocks
│     Input:  PlatformState (pos_m float64 [K,3], vel_mps float64 [K,3]), ref_point_m float64 [3] (영상 격자 중심), update ∈ {block, pulse}, block_deg float64 deg | None → Output: BlockPlan
│     Note: ψ_k = 기준점에서 펄스 위치로의 시선이 정지 도플러 면과 이루는 각(UF-05-05 부호). 누적 각 a_k = Σ_{j≤k} |ψ_j − ψ_{j−1}|, block_of_pulse = ⌊a_k / block_deg⌋(마지막 블록은 남은 펄스, 빈 번호 없이 0부터 연속). 블록 중심 펄스 = 블록 펄스 번호의 가운데(짝수 개면 작은 쪽). pulse면 블록 = 펄스.
│     Verification Owner: UF-local
│
├── UF-10-02: build_bvh
│     Input:  SceneMesh (vertices_m float64 [V,3], triangles int32 [T,3]) → Output: BVH (node_bbox float64 [n_nodes,2,3], node_child int32 [n_nodes,2], node_range int32 [n_nodes,2], tri_order int32 [T], depth int)
│     Note: 호스트에서 결정적 분할(삼각형 중심의 가장 긴 축 중앙값, 같은 값은 삼각형 번호 순, 잎 ≤ 4개). 배열만으로 된 평탄한 트리라 CuPy로 그대로 올림. 경계 상자는 바깥쪽으로 1 ulp 넓힘.
│     Verification Owner: UF-local
│
├── UF-10-03: intersect_rays                 [depends on UF-10-02]
│     Input:  BVH, SceneMesh, origins float64 [n,3] m, dirs float64 [n,3] (단위), t_min float64 m, t_max float64 [n] m, exclude_tri·exclude_face int32 [n] (−1 = 없음), mode ∈ {any, closest}, backend → Output: hit_tri int32 [n] (−1 = 없음), t float64 [n] m
│     Note: 스택 기반 BVH 순회 + watertight 광선-삼각형 판정(Woop·Benthin·Wald 2013: 광선 축 정렬 전단 변환, 모서리 함수 부호, 0인 모서리는 고정밀 재계산), 양면 판정. closest에서 t가 같으면 작은 삼각형 번호. 논문 본문은 미열람(Embree 변형 구현만 확인).
│     Verification Owner: UF-local
│
├── UF-10-04: compute_visibility             [depends on UF-10-01, UF-10-03]
│     Input:  Scatterers (pos_m float64 [N,3], tri_id int32 [N]), 점별 법선 원천(SceneMesh.tri_normal, TargetRecord.normal), SceneMesh.faces, BlockPlan, shadow bool, 메시 rough scattering 면의 θ_loc 상한 float64 rad (70°) → Output: VisibilityMask, grazing {face_id: 블록 비율 float64}, n_occluded_pairs int
│     Note: 출발점 p + 1e-6·n̂(tri_id ≥ 0) 또는 p + 1e-6·û(tri_id = −1)에서 블록 중심 레이더까지 any 교차(자기 삼각형과 자기 평면 면 제외(P11-D15), t ∈ (1e-6, |R − p|)). shadow = false면 교차 판정을 건너뜀. 메시 rough scattering 면 점은 θ_loc > 70°인 블록을 0으로 둠(shadow와 무관). 결과는 비트로 묶어 저장.
│     Verification Owner: UF-local
│
├── UF-10-05: compute_equivalent_position
│     Input:  p_first float64 [n,3] m, p_last float64 [n,3] m, d_int float64 [n] m ≥ 0, radar_pos_m float64 [3] (블록 중심) → Output: p_eq float64 [n,3] m
│     Note: p_eq = R_c + (L_tot/2)·unit((p_first + p_last)/2 − R_c), L_tot = |R_c − p_first| + d_int + |p_last − R_c|(P1-A20, P11-D12). 2|R_c − p_eq| = L_tot가 정확히 성립함. m = 1이면 p_eq = p₁. 3차 혼합 경로(반사점 → 부산란체 → 같은 반사점)는 p_first = p_last = 반사점, d_int = 2|s − p_r|.
│     Verification Owner: UF-local
│
├── UF-10-06: launch_ray_tubes               [depends on UF-10-01]
│     Input:  블록 중심 레이더 위치 float64 [3] m, SceneMesh(reflector 삼각형), 간격 s = ray_spacing_lambda·λ float64 m → Output: origins float64 [n,3], dirs float64 [n,3], tube_area_m2 float64 [n] (시선에 수직인 단면), tube_id int64 [n]
│     Note: 블록 중심 시선 축에 수직인 평면에 간격 s의 정사각 격자를 두고 reflector 삼각형의 투영과 만나는 칸만 쏨. dirs는 레이더 위치에서 칸 중심을 향함(구면파, P11-D12). 격자 원점은 장면 고정점 기준(블록마다 같은 규칙). smooth 면은 전부, rough reflector는 정반사 방향으로 다른 삼각형이 투영되는 영역만 쏨(결과를 바꾸지 않는 축소).
│     Verification Owner: UF-local
│
├── UF-10-07: propagate_specular_rays        [depends on UF-10-03, UF-10-06, UF-03-22]
│     Input:  광선관(UF-10-06), BVH, SceneMesh, max_order int ∈ {1, 2, 3}, k float64 rad/m → Output: interactions {tube_id int64, order int8, tri int32, point float64 [3], k_in float64 [3], e_refl complex128 [3,2] (송신 h·v에 대한 반사장 벡터), d_path float64 m, p_first float64 [3], return_blocked bool}
│     Note: closest 교차로 닿는 삼각형을 찾고, reflector면 Γ(UF-03-22)를 곱해 거울 방향으로 이어감. sigma0_db 면에 닿거나 아무것도 닿지 않거나 차수가 max_order에 이르면 멈춤. 상호작용점마다 레이더로 가는 다리를 any 교차로 검사.
│     Verification Owner: UF-local
│
├── UF-10-08: compute_po_contribution        [depends on UF-10-05, UF-10-07]
│     Input:  interactions, 블록 중심 û float64 [3], k float64, channel ∈ {HH, HV, VH, VV}, 면 종류(rough·smooth) → Output: EquivalentScatterers 행(관마다 하나: pos_m, amp_m complex128, order, kind 0, block_range, path_tri)
│     Note: 관 단면의 PO 레이더 방향 기여(관 발자국 위의 위상 기울기에 따른 sinc 가중 포함), 채널 원소는 레이더 h·v 벡터(BSA)와 반사장의 내적. rough 면의 m = 1과 귀환 다리가 막힌 상호작용은 내지 않음(P1-A28). 정반사 귀환에서 관 하나의 진폭은 2√π·A_관/λ(`evidence_pack/p1_raytracing/source_check/`에서 유도·수치 확인, Ling 1989 본문은 미열람).
│     Verification Owner: UF-local
│
├── UF-10-09: trace_mixed_paths              [depends on UF-10-03, UF-10-05, UF-03-22, UF-03-23]
│     Input:  Scatterers 앞 N행 중 면 부산란체(pos_m, sigma_m2, phase0_rad, pol_phase_rad, tri_id, 면 spec·MaterialRecord, 법선), SceneMesh reflector 면 법선 목록, BVH, 블록 중심 레이더 위치 float64 [3], max_order int, k float64, channel → Output: EquivalentScatterers 행(kind 1, order 2·3, scat_index, path_tri)
│     Note: 부산란체마다 reflector 법선별로 û를 거울 반사한 방향의 closest 교차가 그 법선의 reflector 면이면, 두 다리(부산란체 → 반사점, 반사점 → 레이더)를 any 교차로 검사. 2차 진폭 2Γ·a_s(P1-A23), 3차 Γ²·a_s. a_s는 SPM이면 쌍정 SPM(UF-03-23), Oh·sigma0_db면 들어오는 다리 θ_loc의 단상 값(P1-A22)에 √σ_i와 φ·φ′·φ″를 곱함. p_eq는 UF-10-05.
│     Verification Owner: UF-local
│
├── UF-10-11: aggregate_equivalents          [depends on UF-10-08]
│     Input:  EquivalentScatterers(관마다 한 행, 한 블록), 블록 중심 레이더 위치 float64 [3], k float64, cell_m float64 = 0.4·min(c/2B, λ/2Ψ) → Output: EquivalentScatterers(합친 행)
│     Note: 관마다 등가 산란체를 두면 BOX1에서 블록당 약 5×10⁶행이라 합성이 불가능함. 차수와 칸이 같은 관을 블록 중심 위상을 맞춰 하나로 합쳐 약 10³행으로 줄임(P11-D13).
│     Verification Owner: UF-local
│
└── UF-10-10: assemble_traced_scene          [depends on UF-10-01 ~ UF-10-09, UF-10-11]
      Input:  validated_config, platform_state, scatterers, scene_mesh, backend → Output: traced (TracedScene), warnings list[(code, detail)]
      Note: 블록 계획·BVH·블록별 가시성·사슬·혼합 경로를 조립하고, 등가 산란체를 Scatterers 뒤에 덧붙임(pattern_id −1, σ = |amp|², phase0 = arg amp, tri_id −1, pol_phase 0). Illumination과 RaytracingSummary(families Σ|a|², 차수별 수, 단계 시간)를 채우고 MESH_FACE_GRAZING 경고를 냄. 방어 시험: 앞 N행이 입력과 바이트 동일, 비유한 값 없음, row_blocks 범위.
      Verification Owner: guard-rail + IF-chain — 사슬 동작은 REQ-032 ~ REQ-035 통합 시험(tests/integration/test_building_shadow_integration.py, tests/integration/test_mesh_canonical_rcs_integration.py, tests/integration/test_double_bounce_integration.py, tests/integration/test_block_vs_pulse_integration.py)


P1-5 개정 (2026-12-17, 새 UF 없음, 체적 행이 없으면 경로 불변)

- UF-10-04 compute_visibility: 체적 행은 tri_id = −1 규칙(출발점 p + 1e-6 m·û, 속한 면 제외 없음)으로 단일 산란 가시성을 판정합니다. 바뀌는 식은 없습니다.
- UF-10-09 trace_mixed_paths: 후보 부산란체에서 Scatterers.volume_rows를 뺍니다. 감쇠(CanopyRows)는 a_s에 곱하지 않습니다(Q-54, P15-D3).

---

## IF-11: 지리 자료 → 장면 메시 표적 (2026-12-14)

Input:  geo target spec (정규화본), frame (EnuFrame), base_dir
Output: geo_scene (GeoScene)

[→ sequential: UF-11-01 ‖ UF-11-02 → UF-11-04 지형(UF-11-03·UF-06-04로 좌표 변환) → UF-11-05 높이 → UF-11-06 건물 각기둥 → UF-11-04 지형 확장(포함 건물 윤곽과 겹치는 셀) → UF-11-07 조립]
[공유 UF: UF-06-04 convert_enu_geodetic(측지 ↔ ENU 정확 변환)을 그대로 부릅니다(복제 금지).]

├── UF-11-01: read_geotiff_dem
│     Input:  file Path, base_dir Path | None → Output: GeoRaster
│     Note: PIL로 단일 밴드 float32를 읽고, ModelTiepoint(33922)·ModelPixelScale(33550)·GeoKeyDirectory(34735)·GDAL_NODATA(42113)를 해석합니다. GeoKey 1025(GTRasterType) = 2(PixelIsPoint)면 tie 점이 정점, 1(PixelIsArea)이면 반 셀 옮긴 셀 중심이 정점입니다. EPSG는 3072(투영) 또는 2048(지리)에서 읽습니다. ModelTransformation(34264)이 있거나 밴드가 여럿이면 unsupported_format. 파일 바이트 sha256을 기록합니다.
│     Verification Owner: UF-local
│
├── UF-11-02: read_geopackage_buildings
│     Input:  file Path, table str | None → Output: list[GeoBuildingRow], crs int, table str
│     Note: sqlite3 읽기 전용으로 gpkg_contents(data_type = features)와 gpkg_spatial_ref_sys를 읽습니다. 도형은 GPKG 바이너리 머리(magic "GP", 플래그의 envelope 길이) 뒤 WKB(바이트 순서 따름, Polygon·MultiPolygon, Z·M 없음)를 직접 풉니다. 속성 height·building:levels·building·osm_id(없으면 None)를 문자열 그대로 둡니다. 다른 도형형은 행을 남기되 geom_type에 적습니다.
│     Verification Owner: UF-local
│
├── UF-11-03: convert_utm_geodetic
│     Input:  E·N float64 [n] m, zone int ∈ [1, 60], north bool  ↔  φ·λ float64 [n] deg → Output: 반대쪽 좌표 float64 [n]
│     Note: WGS84 Krüger 급수 6차(Karney 2011 식 (35) ~ (36)의 α_j·β_j 계수). 역변환은 β 급수 뒤 등각 위도에서 위도로 Newton 반복(수렴 1e-15 rad). k0 = 0.9996, 가짜 동향 500 km, 남반구 가짜 북향 10⁷ m.
│     Verification Owner: UF-local
│
├── UF-11-04: build_terrain_mesh             [depends on UF-11-01, UF-11-03, UF-06-04]
│     Input:  GeoRaster, region {center φ·λ deg, size_m [2]}, 덮을 다각형 목록 float64 [n,2] (ENU, 포함 건물 윤곽), frame → Output: terrain MeshSource(kind "geo_dem", 그룹 ground), terrain_dem_index int32 [V,2], terrain_info
│     Note: region 사각형(ENU)이나 덮을 다각형과 겹치는 셀을 고르고(셀의 네 정점을 ENU로 옮긴 사각형과의 교차), 네 정점을 UTM → 측지 → ENU로 옮겨 대각선 (i, j)–(i+1, j+1)로 삼각형 둘(위에서 반시계)을 만듭니다. 고른 셀에 nodata가 있거나 region이 DEM 밖이면 ConfigError(out_of_range).
│     Verification Owner: UF-local
│
├── UF-11-05: resolve_building_heights
│     Input:  GeoBuildingRow, height_rule {floor_m, default_levels} → Output: height_m float64 > 0, height_source ∈ {osm_height, levels, default}, levels int | None, reason str | None
│     Note: height가 양의 실수면 그 값, 아니면 building:levels가 양의 정수면 × floor_m, 아니면 default_levels[building](없으면 other) × floor_m. 해석할 수 없는 값은 reason에 남깁니다.
│     Verification Owner: UF-local
│
├── UF-11-06: build_building_prisms          [depends on UF-11-03, UF-11-04, UF-11-05, UF-06-04]
│     Input:  GeoBuildingRow, 규칙 높이, 지형 메시(삼각형 ENU), region, frame, geo id → Output: list[(building target dict | None, BuildingRecord)] (조각마다 하나)
│     Note: 바깥 고리를 ENU로 옮기고(입력 CRS가 UTM이면 UF-11-03 역변환 뒤 UF-06-04) 넓이 중심이 region 밖인 행은 건너뜁니다. 닫는 꼭짓점·1 cm 미만 간격 꼭짓점을 빼고 반시계로 맞춘 뒤, 자기 교차·꼭짓점 < 3·DEM 밖 꼭짓점·다른 도형형은 included = false와 reason을 남깁니다. base_z = 윤곽 변 위 지형 최솟값(꼭짓점과 지형 삼각형 모서리 교점), roof_z = max(중심 지형, base_z) + 규칙 높이, building height_m = roof_z − base_z. walls는 밑면 변 수만큼 같은 surface, roof는 주어진 surface입니다.
│     Verification Owner: UF-local
│
└── UF-11-07: assemble_geo_scene             [depends on UF-11-01 ~ UF-11-06]
      Input:  geo target spec, frame, base_dir → Output: GeoScene
      Note: DEM·건물 읽기 → region 영역의 지형 메시 → 건물(포함 건물 윤곽과 겹치는 셀까지 지형 확장) → GeoScene 조립(records는 표 행 순서, 조각마다 한 항목, source에 sha256·crs·table). 방어 시험: 같은 입력 두 번이면 비트 동일, 포함 건물의 꼭짓점이 모두 지형 메시 수평 투영 안.
      Verification Owner: guard-rail + IF-chain — 사슬 동작은 REQ-038·REQ-039 통합 시험(tests/integration/test_geo_scene_integration.py)


P1-5 추가 (2026-12-17)

[→ sequential: UF-11-07 안에서 land_cover가 있으면 UF-11-08 → 영역 화소 수·분류표 확인 → GeoScene.land_cover. UF-11-09는 IF-03·IF-12가 부름]

├── UF-11-08: read_land_cover_rasters
│     Input:  land_cover spec {file, canopy_height {file, codes, min_height_m} | None, classes}, base_dir Path | None → Output: LandCover(classes, canopy_m, lon0_deg, lat0_deg, step_deg, files, class_table, canopy_codes, min_height_m) | ConfigError
│     Note: PIL로 단일 밴드 uint8, EPSG 4326, 회전 없음, ModelTiepoint·ModelPixelScale을 확인(source_unreadable, unsupported_format, unsupported_crs). 두 파일의 원점·화소 크기·행열 수가 다르면 conflicting_fields
│     Verification Owner: UF-local
│
└── UF-11-09: lookup_land_cover              [UF-06-04 사용]
      Input:  LandCover, points_enu float64 [n,3] m, EnuFrame → Output: codes uint8 [n], canopy_h_m float64 [n](volume이 아니면 0), source int8 [n](0 없음, 1 data, 2 default, 3 clipped)
      Note: ENU → 측지(UF-06-04) → 화소 (⌊(lat0 − lat)/step⌋, ⌊(lon − lon0)/step⌋). canopy_codes 분류는 화소 값(nodata 255·min_height_m 미만 → 분류 기본값, 60 m 초과 → 60 m). 영역 밖 화소는 호출하지 않음(UF-11-07이 덮임을 보장)
      Verification Owner: UF-local

P1-5 개정 (2026-12-17)

- UF-11-07 assemble_geo_scene: land_cover가 있으면 UF-11-08로 읽고, region 사각형의 측지 범위를 덮는지(out_of_range), 화소 중심 기준 영역 안 분류별 화소 수(class_pixels), 그 코드가 모두 분류표에 있는지(missing_required, detail에 코드), 지면 표본 위치의 nodata(out_of_range)를 확인해 GeoScene.land_cover에 둡니다. land_cover가 없으면 경로 불변입니다.

---

## IF-12: 장면 정답 지도 (2026-12-14)

Input:  geo_scene (GeoScene), grid (BPGrid), track_origin_m float64 [3], track_dir float64 [3] (직선 궤적선)
Output: truth (TruthMaps)

[→ sequential: UF-12-01 지형점 → UF-12-02 그림자(가림 판정) → UF-12-03 layover → UF-12-04 조립. CPU NumPy, IF-10·IF-03 산란 경로 import 금지(import 그래프 검사 대상)]

├── UF-12-01: locate_terrain_points
│     Input:  지형 메시 삼각형 float64 [T,3,3] m, BPGrid(x_m [Nx], y_m [Ny], z_m), track_origin_m float64 [3], track_dir float64 [3] → Output: point float64 [Ny,Nx,3] (NaN = 없음), n_points int16 [Ny,Nx], foldover_pixels int
│     Note: 화소마다 영 도플러면(track_dir에 수직, 화소 중심을 지남)에서 궤적선까지 거리가 r_p인 원호와 지형 삼각형의 교점을 구합니다. 삼각형을 그 면으로 자른 선분마다 원과의 교점을 해석적으로 풀고, 여럿이면 z가 가장 큰 점을 고릅니다.
│     Verification Owner: UF-local
│
├── UF-12-02: test_segment_occlusion
│     Input:  시작점 float64 [n,3], 끝점(점마다 영 도플러 레이더 위치) float64 [n,3], 건물 각기둥 목록(윤곽 float64 [m,2], base_z, roof_z), 지형 메시 삼각형, 제외할 건물 번호 int32 [n] (−1 = 없음) → Output: blocked bool [n]
│     Note: 각기둥은 벽 사각형·지붕 다각형과의 선분 교차(수평 투영으로 건너는 변과 높이 구간)로, 지형은 삼각형과의 선분 교차(시작점 1e-6 m 위로 띄움)로 판정합니다. IF-10의 교차 커널과 독립 구현입니다.
│     Verification Owner: UF-local
│
├── UF-12-03: rasterize_building_layover     [depends on UF-12-02]
│     Input:  건물 각기둥 목록, 지형 메시, BPGrid, track_origin_m, track_dir, track 방향(표본 간격은 한 걸음이 영상에서 0.5 화소 이하가 되게 축마다 정함, 3-Gate 2026-12-16) → Output: layover uint8 [Ny,Nx], material_building uint8 [Ny,Nx] (0, 2 지붕, 3 벽)
│     Note: 레이더를 향하는 벽·지붕(n̂·û > 0)을 간격 이하로 표본화하고, 각 점에서 레이더까지 UF-12-02로 다른 각기둥·지형 가림을 본 뒤, 보이는 점을 영 도플러·같은 거리 조건으로 화소에 떨어뜨립니다(지붕 > 벽 우선).
│     Verification Owner: UF-local
│
└── UF-12-04: assemble_truth_maps            [depends on UF-12-01 ~ UF-12-03]
      Input:  geo_scene, grid, track_origin_m, track_dir → Output: TruthMaps
      Note: terrain_height = 지형점 z, building = 지형점을 담는 포함 건물의 records 순번(1부터), shadow = 윤곽 밖 지형점에서 UF-12-02(자기 건물 제외 없음)가 막힘, material = 지붕·벽(UF-12-03) > 지면(윤곽 밖 지형점) > 0. 방어 시험: 지도 크기가 격자와 같고, building ≠ 0인 화소는 shadow = 0, 같은 입력이면 비트 동일.
      Verification Owner: guard-rail + IF-chain — 사슬 동작은 REQ-040 통합 시험(tests/integration/test_truth_maps_integration.py)


P1-5 추가 (2026-12-17)

└── UF-12-05: rasterize_land_cover_truth     [depends on UF-12-01, UF-11-09]
      Input:  지형 점 float64 [Ny,Nx,3](UF-12-01, NaN = 없음), LandCover, EnuFrame, material uint8 [Ny,Nx](지붕·벽·지면을 채운 것) → Output: material uint8 [Ny,Nx](4 식생·5 물 추가), canopy_height_m float32 [Ny,Nx], land_cover_code uint8 [Ny,Nx]
      Note: 지형 점마다 UF-11-09로 분류를 구해, material이 1(지면)인 화소만 volume이면 4, water면 5로 바꿈(지붕 > 벽 > 식생·물 > 지면). canopy_height_m은 volume 화소의 h_v, 그 밖 0. land_cover_code는 material이 1·4·5인 화소의 분류 코드, 그 밖 0
      Verification Owner: UF-local

P1-5 개정 (2026-12-17): UF-12-04 assemble_truth_maps — GeoScene.land_cover가 있으면 UF-12-05를 불러 material과 TruthMaps.canopy_height_m을 채웁니다. 없으면 canopy_height_m = None이고 경로 불변입니다.

P2-1 개정 (2026-12-18): UF-12-04 assemble_truth_maps — flight_plan이면 track_dir을 PlatformState.aperture_ref의 수평 방향으로 둡니다(난류의 개구 중심 순간 속도 대신). flight_plan이 아니면 지금 그대로입니다. 자세 지향과 truth_maps는 IF-01이 거부합니다.

P2-2 (2026-12-20): 변경 없음. 정답 지도는 진공 기하(참 위치)입니다. 보상 영상은 지도와 맞고, 미보상 영상의 어긋남은 metadata.atmosphere와 IF-08 예측으로 알 수 있습니다(P22-D10).

---

## UF Candidate Summary

| UF-ID | Parent IF | Verb-Noun Name | Input Type | Output Type | Verification Owner |
|-------|-----------|---------------|------------|-------------|--------------------|
| UF-01-01 | IF-01 | load_config_source | dict \| Path | dict | UF-local |
| UF-01-02 | IF-01 | normalize_with_schema | dict, ConfigSchema | Mapping[str, ConfigValue] | UF-local |
| UF-01-03 | IF-01 | derive_radar_quantities | Mapping | DerivedQuantities | UF-local |
| UF-01-04 | IF-01 | check_config_rules | Mapping, DerivedQuantities | None \| ConfigError | UF-local |
| UF-01-05 | IF-01 | hash_config | Mapping | str (64 hex) | UF-local |
| UF-01-06 | IF-01 | validate_config | dict \| Path | ValidatedConfig | guard-rail + IF-chain |
| UF-01-07 | IF-01 | audit_config_usage | ConfigSchema, Path | config_usage.json | UF-local |
| UF-02-01 | IF-02 | generate_pulse_times | float, int, float | float64 [K] | UF-local |
| UF-02-02 | IF-02 | generate_straight_trajectory | float64 [3], float, float, float64 [K] | float64 [K,3] ×2 | UF-local |
| UF-02-03 | IF-02 | check_state_vectors | StateVectors | StateVectors | UF-local |
| UF-02-04 | IF-02 | interpolate_hermite_states | StateVectors, float64 [K] | float64 [K,3] ×2 | UF-local |
| UF-02-05 | IF-02 | check_trajectory_geometry | float64 [K,3] ×2, ValidatedConfig | None \| ConfigError | UF-local |
| UF-02-06 | IF-02 | build_platform_state | ValidatedConfig, StateVectors \| None | PlatformState | guard-rail + IF-chain |
| UF-03-01 | IF-03 | compute_canonical_rcs | str, float64[], float | float64 m² | UF-local |
| UF-03-02 | IF-03 | build_point_targets | target specs | partial Scatterers | UF-local |
| UF-03-03 | IF-03 | sample_surface_scatterers | polygon, σ⁰, density, Generator | partial Scatterers | UF-local |
| UF-03-04 | IF-03 | build_aspect_patterns | pattern specs | tuple[AspectPattern] | UF-local |
| UF-03-05 | IF-03 | assemble_scatterers | partial Scatterers 목록 | Scatterers | guard-rail + IF-chain |
| UF-04-01 | IF-04 | generate_lfm_waveform | float ×3 | WaveformSpec | UF-local |
| UF-04-02 | IF-04 | resolve_raw_synthesizer | str, dict, BackendHandle | RawSynthesizer, params | UF-local |
| UF-04-03 | IF-04 | compute_antenna_frame | float64 [k,3], enum, float | float64 [k,3] ×3 | UF-local |
| UF-04-04 | IF-04 | compute_pulse_geometry | float64 [k,3], frame, float64 [n_c,3] | R, los, φ, θ' | UF-local |
| UF-04-05 | IF-04 | compute_two_way_delay | 위치·속도·시각, float64 [n_c,3], enum | τ0, τ̇ float64 [k,n_c] | UF-local |
| UF-04-06 | IF-04 | compute_antenna_gain | φ, θ', L_a, H_a, λ | float64 [k,n_c] | UF-local |
| UF-04-07 | IF-04 | evaluate_aspect_sigma | Scatterers, los | float64 [k,n_c] m² | UF-local |
| UF-04-08 | IF-04 | compute_echo_amplitude | Pt, G, λ, σ, R, L | float64 [k,n_c] √W | UF-local |
| UF-04-09 | IF-04 | synthesize_raw_direct | SynthesisRequest, out | SynthesisReport (+ raw 기록) | UF-local |
| UF-04-10 | IF-04 | synthesize_ideal_rc | A, τ, phase0, B, window, t_axis | complex128 [k, N_rc], RangeGain | UF-local |
| UF-04-11 | IF-04 | inject_thermal_noise | complex128 raw·rc block, F, Generator | complex128 block, float | UF-local |
| UF-04-12 | IF-04 | synthesize_echo_data | ValidatedConfig, PlatformState, Scatterers | EchoData | guard-rail + IF-chain |
| UF-04-13 | IF-04 | gate_illumination | float64 [k,n_c], float, float \| None | bool [k,n_c], int | UF-local |
| UF-04-14 | IF-04 | build_pulse_contributions | PlatformState, Scatterers, radar, t_axis | PulseContributionSource | guard-rail + IF-chain |
| UF-04-15 | IF-04 | synthesize_raw_impulse_fft | SynthesisRequest, out | SynthesisReport (+ raw 기록) | UF-local |
| UF-04-16 | IF-04 | check_synthesizer_conformance | RawSynthesizer, 적합성 장면 | conformance report | IF-acceptance |
| UF-05-01 | IF-05 | build_range_window | enum, B, f_s, n_fft | float64 [n_fft] | UF-local |
| UF-05-02 | IF-05 | compress_range | complex64 [k, n_fast], replica, W | complex128 [k, N_rc], RangeGain | UF-local |
| UF-05-03 | IF-05 | upsample_range_lines | complex128 [k, N_rc], int | complex128 [k, 8·N_rc+] | UF-local |
| UF-05-04 | IF-05 | build_bp_grid | grid spec, EnuFrame | BPGrid, tiles | UF-local |
| UF-05-05 | IF-05 | compute_azimuth_weights | PlatformState, 화소 좌표, window | float64 [k, n_pix] | UF-local |
| UF-05-06 | IF-05 | interpolate_range_samples | complex128 line, float64 τ | complex128 [n_pix] | UF-local |
| UF-05-07 | IF-05 | backproject_tile | rc_up, PlatformState, tile, w | complex128 [n_pix] | UF-local |
| UF-05-08 | IF-05 | form_slc_image | EchoData, PlatformState, ValidatedConfig | SLCImage | guard-rail + IF-chain |
| UF-05-09 | IF-05 | select_processing_delay_model | PlatformState, BPGrid, DerivedQuantities | enum, budget | IF-acceptance |
| UF-06-01 | IF-06 | compute_incidence_angle | BPGrid, PlatformState | float32 [Ny,Nx] rad | UF-local |
| UF-06-02 | IF-06 | derive_calibration_map | ValidatedConfig, PlatformState, BPGrid, RangeGain | float64 [Ny,Nx], dict | guard-rail+chain |
| UF-06-03 | IF-06 | apply_radiometric_calibration | complex64, float64, float32 [Ny,Nx] | float32 [Ny,Nx] ×2 | UF-local |
| UF-06-04 | IF-06 | convert_enu_geodetic | float64 [n,3], EnuFrame | float64 [n,3] | UF-local |
| UF-06-05 | IF-06 | assemble_calibrated_image | SLCImage, PlatformState, ValidatedConfig | CalibratedImage | guard-rail + IF-chain |
| UF-07-01 | IF-07 | build_model_assumptions | ExecutionTrace | dict[str, str] | UF-local |
| UF-07-02 | IF-07 | build_run_metadata | 각 IF 메타 | dict | guard-rail + IF-chain |
| UF-07-03 | IF-07 | validate_metadata_schema | dict, JSON Schema | None \| ProductError | UF-local |
| UF-07-04 | IF-07 | write_product_arrays | dict[name, array], Path | list[FileEntry] | UF-local |
| UF-07-05 | IF-07 | write_product_bundle | products, trace, run_info | ProductBundle | IF-acceptance |
| UF-08-01 | IF-08 | compute_theoretical_psf | ValidatedConfig, windows | theory dict | UF-local |
| UF-08-02 | IF-08 | reference_backprojection_direct | raw, PlatformState, BPGrid | complex128 [Ny,Nx] | UF-local |
| UF-08-03 | IF-08 | predict_nesz | ValidatedConfig, BPGrid | float64 [Ny,Nx] dB | UF-local |
| UF-08-04 | IF-08 | compute_delay_budget | parameter extremes | approximation_budget.json | UF-local |
| UF-08-05 | IF-08 | extract_target_chip | complex64, BPGrid, float64 [3] | complex128 chip | UF-local |
| UF-08-06 | IF-08 | measure_psf_cuts | chip | IRW, PSLR, ISLR | UF-local |
| UF-08-07 | IF-08 | measure_peak_position | chip, target_pos | offset px | UF-local |
| UF-08-08 | IF-08 | measure_point_rcs | β⁰ chip, 배경 | dBsm | UF-local |
| UF-08-09 | IF-08 | measure_distributed_stats | σ⁰ image, polygon | mean_db, ENL, ks_p | UF-local |
| UF-08-10 | IF-08 | measure_nesz | σ⁰ image, bool | dB \| skipped | UF-local |
| UF-08-11 | IF-08 | compare_images | complex64, complex128 | dB ×2 | UF-local |
| UF-08-12 | IF-08 | evaluate_run | ProductBundle, Scatterers, eval_spec | json ×3 | IF-acceptance |
| UF-09-01 | IF-09 | derive_rng_streams | int | Generator ×2 | UF-local |
| UF-09-02 | IF-09 | select_backend | options, 장치 정보 | BackendHandle | UF-local |
| UF-09-03 | IF-09 | record_execution_trace | 호출 이벤트 | ExecutionTrace | UF-local |
| UF-09-04 | IF-09 | profile_stage | stage, callable | StageRecord | UF-local |
| UF-09-05 | IF-09 | run_scenario | config, StateVectors, Path, options | RunResult | IF-acceptance |
| UF-09-06 | IF-09 | run_benchmark | config, Path, int ×2 | benchmark.json | IF-acceptance |
| UF-09-07 | IF-09 | allocate_array_store | Path, 배열 명세 | ArrayStore | UF-local |
| UF-03-06 | IF-03 | build_face_frame | float64 [M,3] | FaceFrame | UF-local |
| UF-03-07 | IF-03 | select_density_cell_area | target spec, bool, DerivedQuantities | float64, enum | UF-local |
| UF-03-08 | IF-03 | sample_face_scatterers | FaceFrame, σ⁰, density, Generator | partial Scatterers | UF-local |
| UF-03-09 | IF-03 | apply_gamma_texture | float64 [N], float64 [N,3], FaceFrame, texture, Generator | float64 [N] | UF-local |
| UF-03-10 | IF-03 | expand_microclusters | partial Scatterers, axes, spec, Generator | partial Scatterers | UF-local |
| UF-03-11 | IF-03 | apply_epoch_displacement | Scatterers, epoch, Generator | Scatterers | UF-local |
| UF-05-10 | IF-05 | compute_subaperture_weights | float64 [k,3] ×2, float64 [n_pix,3], SubapertureSpec | float64 [k, n_pix] | UF-local |
| UF-05-11 | IF-05 | form_subaperture_slcs | rc_up, PlatformState, BPGrid, SubapertureSpec[] | complex64 [L,Ny,Nx] | guard-rail + IF-chain |
| UF-08-13 | IF-08 | estimate_complex_coherence | complex ×2, bool, step | CoherenceEstimate | UF-local |
| UF-08-14 | IF-08 | estimate_multilook_enl | complex64 [L,Ny,Nx], bool, step | float64, int | UF-local |
| UF-08-15 | IF-08 | estimate_intensity_autocovariance | complex64, bool, lags | float64 [n_lag] | UF-local |
| UF-08-16 | IF-08 | predict_subaperture_coherence | ValidatedConfig, SubapertureSpec ×2 | float64 | UF-local |
| UF-08-17 | IF-08 | predict_speckle_autocovariance | ValidatedConfig, spacing, lags | float64 [n_lag] | UF-local |
| UF-08-18 | IF-08 | predict_pair_coherence | float64 parameters | dict (geo, volume, snr, temporal, total) | UF-local |
| UF-08-19 | IF-08 | predict_microcluster_aspect_coherence | float64 [3], λ, SubapertureSpec ×2 | float64 | UF-local |
| UF-08-20 | IF-08 | project_face_to_grid | float64 [M,3], PlatformState, BPGrid | bool, float64 [Ny,Nx] | UF-local |
| UF-08-21 | IF-08 | fit_k_distribution | float64 [n], float64 ×2 | ks_p, nu_hat | UF-local |
| UF-08-22 | IF-08 | fit_phase_height_slope | complex128 [n], float64 [n], float64 | slope | UF-local |
| UF-08-23 | IF-08 | sample_target_values | complex64, BPGrid, float64 [n,3] | complex128 [n] | UF-local |
| UF-08-24 | IF-08 | evaluate_pair | ProductBundle ×2, pair_spec | pair_metrics.json | IF-acceptance |
| UF-01-08 | IF-01 | compute_face_incidence_range | FaceFrame, float64 [K,3] | (float64, float64) \| None, int | UF-local |
| UF-03-12 | IF-03 | compute_dielectric_constant | material spec, float64 | MaterialRecord | UF-local |
| UF-03-13 | IF-03 | compute_fresnel_coefficients | complex128 \| pec, float64 [n] | complex128 [n] ×2 | UF-local |
| UF-03-14 | IF-03 | compute_surface_backscatter | ScatteringSpec, MaterialRecord, float64, float64 [n] | float64 [n] ×3, complex128 [n] ×3 | UF-local |
| UF-03-15 | IF-03 | compute_local_polarization_frame | float64 [3], float64 [n,3] | float64 [n] ×2, bool [n] | UF-local |
| UF-03-16 | IF-03 | draw_polarimetric_phases | 표적별 점 수, int, Generator | float64 [N,2] | UF-local |
| UF-03-17 | IF-03 | evaluate_channel_amplitude | channel, spec, material, float64 (k), float64 [3] (normal), float64 [n,3], float64 [n] ×2, float64 [n,2] | float64 [n] ×2 | UF-local |
| UF-03-18 | IF-03 | apply_target_scattering_matrix | target spec, channel | complex128 [2,2], float64 ×2 | UF-local |
| UF-08-25 | IF-08 | reference_dielectric_constant | material spec, float64, str | complex128 \| pec | UF-local |
| UF-08-26 | IF-08 | predict_surface_backscatter | ScatteringSpec, complex128, float64, float64 [n] | float64 [n] ×4 | UF-local |
| UF-08-27 | IF-08 | predict_tilted_face_polarimetry | float64 [3], float64 [n,3], float64 [3], spec | float64 [n] ×4 | UF-local |
| UF-08-28 | IF-08 | estimate_orientation_angle | complex [n] ×3 | float64, int | UF-local |
| UF-08-29 | IF-08 | compute_pauli_components | complex [n] ×3 | float64 [n] ×3 | UF-local |
| UF-08-30 | IF-08 | evaluate_polarimetric_set | PolarimetricSet, pol_spec | pol_metrics.json | IF-acceptance |
| UF-01-09 | IF-01 | load_mesh_source | mesh spec, Path | MeshSource | UF-local |
| UF-01-10 | IF-01 | check_mesh_rules | Mapping, DerivedQuantities | None \| ConfigError, warnings | UF-local |
| UF-03-19 | IF-03 | build_building_polygons | building spec, str | list[FacePolygon] | UF-local |
| UF-03-20 | IF-03 | build_scene_mesh | 면 다각형, MeshSource, surface spec | SceneMesh, dict | UF-local |
| UF-03-21 | IF-03 | sample_triangle_scatterers | float64 [3,3], int, surface spec, float64, Generator | partial Scatterers | UF-local |
| UF-03-22 | IF-03 | compute_coherent_reflection | MaterialRecord, float64 ×2, float64 [3], float64 [n,3] | complex128 [n,2,2], float64 [n,3] | UF-local |
| UF-03-23 | IF-03 | compute_bistatic_spm | ScatteringSpec, MaterialRecord, float64, float64 [3], float64 [n,3] ×2 | complex128 [n,2,2], float64 [n,2,2] | UF-local |
| UF-10-01 | IF-10 | plan_update_blocks | PlatformState, float64 [3], enum, float64 \| None | BlockPlan | UF-local |
| UF-10-02 | IF-10 | build_bvh | SceneMesh | BVH | UF-local |
| UF-10-03 | IF-10 | intersect_rays | BVH, SceneMesh, float64 [n,3] ×2, float64, float64 [n], int32 [n], enum | int32 [n], float64 [n] | UF-local |
| UF-10-04 | IF-10 | compute_visibility | Scatterers, SceneMesh, BlockPlan, bool, float64 | VisibilityMask, dict, int | UF-local |
| UF-10-05 | IF-10 | compute_equivalent_position | float64 [n,3] ×2, float64 [n], float64 [3] | float64 [n,3] | UF-local |
| UF-10-06 | IF-10 | launch_ray_tubes | float64 [3], SceneMesh, float64 | float64 [n,3] ×2, float64 [n], int64 [n] | UF-local |
| UF-10-07 | IF-10 | propagate_specular_rays | 광선관, BVH, SceneMesh, int, float64 | interactions | UF-local |
| UF-10-08 | IF-10 | compute_po_contribution | interactions, float64 [3], float64, channel | EquivalentScatterers | UF-local |
| UF-10-09 | IF-10 | trace_mixed_paths | Scatterers, SceneMesh, BVH, float64 [3], int, float64, channel | EquivalentScatterers | UF-local |
| UF-10-11 | IF-10 | aggregate_equivalents | EquivalentScatterers, float64 [3], float64 ×2 | EquivalentScatterers | UF-local |
| UF-10-10 | IF-10 | assemble_traced_scene | ValidatedConfig, PlatformState, Scatterers, SceneMesh, BackendHandle | TracedScene, warnings | guard-rail + IF-chain |
| UF-08-31 | IF-08 | predict_shadow_interval | float64 ×4 | float64 [2] ×2 | UF-local |
| UF-08-32 | IF-08 | measure_shadow_profile | float32 [Ny,Nx], BPGrid, float64 [2] ×3 | float64 [2], float64 ×2 | UF-local |
| UF-08-33 | IF-08 | predict_bistatic_spm | ScatteringSpec, complex128, float64, float64 [3], float64 [n,3] ×2 | complex128 [n,2,2], float64 [n,2,2] | UF-local |
| UF-08-34 | IF-08 | predict_double_bounce | 벽·지면 기하·재질, PlatformState, window, channel, Scatterers | dict (line, energy, families, ratio, phase) | UF-local |
| UF-08-35 | IF-08 | measure_double_bounce_line | float32 [Ny,Nx] (σ⁰ dB), BPGrid, float64, float64 [2] | float64 ×3, bool [Ny,Nx] | UF-local |
| UF-08-36 | IF-08 | predict_mesh_canonical_rcs | enum, float64[], float64, PlatformState, window | float64 ×2 | UF-local |
| UF-08-37 | IF-08 | evaluate_block_update | ProductBundle, list[ProductBundle], block_spec | block_error.json | IF-acceptance |
| UF-09-08 | IF-09 | run_raytracing_benchmark | config, Path, set[backend] | p1_raytracing_urban0.json | IF-acceptance |
| UF-01-11 | IF-01 | check_geo_rules | Mapping, DerivedQuantities | None \| ConfigError | UF-local |
| UF-11-01 | IF-11 | read_geotiff_dem | Path | GeoRaster | UF-local |
| UF-11-02 | IF-11 | read_geopackage_buildings | Path, str \| None | list[GeoBuildingRow], int, str | UF-local |
| UF-11-03 | IF-11 | convert_utm_geodetic | float64 [n] ×2, int, bool | float64 [n] ×2 | UF-local |
| UF-11-04 | IF-11 | build_terrain_mesh | GeoRaster, region, list[float64 [n,2]], EnuFrame | MeshSource, int32 [V,2], dict | UF-local |
| UF-11-05 | IF-11 | resolve_building_heights | GeoBuildingRow, height_rule | float64, enum, int \| None, str \| None | UF-local |
| UF-11-06 | IF-11 | build_building_prisms | GeoBuildingRow, float64, 지형 메시, region, EnuFrame | list[(dict \| None, BuildingRecord)] | UF-local |
| UF-11-07 | IF-11 | assemble_geo_scene | geo spec, EnuFrame, Path | GeoScene | guard-rail + IF-chain |
| UF-12-01 | IF-12 | locate_terrain_points | float64 [T,3,3], BPGrid, float64 [3] ×2 | float64 [Ny,Nx,3], int16 [Ny,Nx], int | UF-local |
| UF-12-02 | IF-12 | test_segment_occlusion | float64 [n,3], float64 [3], 각기둥, 지형, int32 [n] | bool [n] | UF-local |
| UF-12-03 | IF-12 | rasterize_building_layover | 각기둥, 지형, BPGrid, float64 [3] ×2, float64 | uint8 [Ny,Nx] ×2 | UF-local |
| UF-12-04 | IF-12 | assemble_truth_maps | GeoScene, BPGrid, float64 [3] ×2 | TruthMaps | guard-rail + IF-chain |
| UF-08-38 | IF-08 | measure_truth_consistency | float32 [Ny,Nx], uint8 [Ny,Nx] ×3, int32 [Ny,Nx], BPGrid, float64 ×2, 처리 창 2개(선택, 부엽 보호 2026-12-16) | dict | UF-local |
| UF-01-12 | IF-01 | check_volume_water_rules | Mapping[str, ConfigValue], DerivedQuantities | None \| ConfigError | UF-local |
| UF-03-24 | IF-03 | compute_wind_sea_spectrum | float64, float64 [n] ×2 | float64 [n] ×3 | UF-local |
| UF-03-25 | IF-03 | sample_volume_scatterers | 수평 영역, h_v, float64 ×2, int, float64, float64 [3], Generator | partial Scatterers, float64 [n,3], CanopyRows | UF-local |
| UF-03-26 | IF-03 | evaluate_volume_channel_amplitude | channel, float64 [n,3] ×2 | float64 [n] | UF-local |
| UF-03-27 | IF-03 | assign_land_cover_models | partial Scatterers, SceneMesh, LandCover, EnuFrame, 분류표, Generator | int16 [n], CanopyRows, 패턴 묶음, partial Scatterers | guard-rail + IF-chain |
| UF-04-17 | IF-04 | compute_canopy_attenuation | float64 [n], float64 [n,3], float64 [n], float64 [n,3] | float64 [n] | UF-local |
| UF-08-39 | IF-08 | predict_volume_sigma0 | float64 [n], float64 ×2, channel, float64 [n] ×5 | float64 [n] ×2 | UF-local |
| UF-08-40 | IF-08 | predict_rvog_coherence | float64 ×6 | complex128, float64 | UF-local |
| UF-08-41 | IF-08 | predict_wind_sea_sigma0 | float64 ×2, complex128, float64, float64 [n] ×2, channel | float64 [n] ×3 | UF-local |
| UF-08-42 | IF-08 | measure_vegetation_consistency | float32 [Ny,Nx], 정답 지도, BPGrid, 분류표, 지면 모델, float64 ×2, 처리 창 | dict | UF-local |
| UF-08-43 | IF-08 | measure_volume_shadow_zones | float32 [Ny,Nx], BPGrid, 건물 기하, float64 ×4 | dict | UF-local |
| UF-11-08 | IF-11 | read_land_cover_rasters | land_cover spec, Path \| None | LandCover | UF-local |
| UF-11-09 | IF-11 | lookup_land_cover | LandCover, float64 [n,3], EnuFrame | uint8 [n], float64 [n], int8 [n] | UF-local |
| UF-12-05 | IF-12 | rasterize_land_cover_truth | float64 [Ny,Nx,3], LandCover, EnuFrame, uint8 [Ny,Nx] | uint8 [Ny,Nx] ×2, float32 [Ny,Nx] | UF-local |
| UF-01-13 | IF-01 | check_platform_p21_rules | Mapping, DerivedQuantities | None \| ConfigError | UF-local |
| UF-02-07 | IF-02 | convert_external_frame | npz 내용, EnuFrame | StateVectors | UF-local |
| UF-02-08 | IF-02 | generate_flight_plan | flight_plan spec, EnuFrame | StateVectors, nominal attitude, segments | UF-local |
| UF-02-09 | IF-02 | generate_turbulence | turbulence spec, 공칭 states, Generator | FlightStates | UF-local |
| UF-02-10 | IF-02 | interpolate_attitude | float64 [M,3], t_s, t_k | float64 [K,3] | UF-local |
| UF-02-11 | IF-02 | build_antenna_axes | pos [K,3], attitude [K,3], mount | float64 [K,3,3] | UF-local |
| UF-02-12 | IF-02 | find_beam_centre | pos, vel, axes, points [P,3] | u_ref [3], BeamCentre | UF-local |
| UF-03-28 | IF-03 | apply_earth_curvature | target dicts \| points, EnuFrame | target dicts \| points | UF-local |
| UF-08-44 | IF-08 | predict_antenna_pointing | 펄스 위치·자세, 장착, 표적 | 축, G_k, 피크 예측 | UF-local |
| UF-08-45 | IF-08 | measure_pulse_peak_profile | raw [K, n_fast], waveform | float64 [K] | UF-local |
| UF-08-46 | IF-08 | estimate_doppler_centroid | raw \| rc [K, n], PRF | float64 Hz | UF-local |
| UF-08-47 | IF-08 | geodesy_reference | 측지·E 점 | 거리·방위·높이 | UF-local |
| UF-08-48 | IF-08 | turbulence_reference | turbulence spec, 실현 | 스펙트럼, 대역 차 | UF-local |
| UF-08-49 | IF-08 | evaluate_p21_metrics | ProductBundle, 기준 묶음 | metrics.p21 | guard-rail + IF-chain |
| UF-01-14 | IF-01 | check_atmosphere_rules | normalized, DerivedQuantities | None \| ConfigError | UF-local |
| UF-04-18 | IF-04 | itu_reference_profile | h, rho0 | T, P, ρ, e | UF-local |
| UF-04-19 | IF-04 | gas_specific_attenuation | f, p_dry, e, T | γ_o, γ_w | UF-local |
| UF-04-20 | IF-04 | rain_specific_coefficients | f | k, α (H·V, 결합) | UF-local |
| UF-04-21 | IF-04 | build_atmosphere_model | scene.atmosphere, f_c | AtmosphereModel | UF-local |
| UF-04-22 | IF-04 | compute_point_heights | 점 E, 모델 | h, up | UF-local |
| UF-04-23 | IF-04 | compute_leg_excess_path | h_a, h_x, R | ΔL | UF-local |
| UF-04-24 | IF-04 | compute_leg_attenuation | h_a, h_x, R, sin θ, pol | A dB | UF-local |
| UF-04-25 | IF-04 | compute_pair_atmosphere | 펄스·산란체, τ_vac, 채널 | LegAtmosphere | guard-rail + IF-chain |
| UF-08-50 | IF-08 | itu_atmosphere_reference | h, f, 강우 | 프로파일, γ, k·α | UF-local |
| UF-08-51 | IF-08 | integrate_leg_reference | 두 점, 높이 정의 | ΔL, A | UF-local |
| UF-08-52 | IF-08 | predict_atmosphere_image_effects | metadata, 표적·격자 | 위상·이동·세기 비·σ⁰ 편향 | UF-local |
| UF-08-53 | IF-08 | stop_and_go_trajectory_budget | 생성 궤적, 판정 점 | 위상 차·잔류·이동 | UF-local |
| UF-08-54 | IF-08 | ray_bending_budget | 두 점, 굴절률 | 휨 차, 닫힌 식 차 | UF-local |
| UF-08-55 | IF-08 | evaluate_p22_metrics | ProductBundle, 짝 묶음 | metrics.atmosphere, budget p22 | guard-rail + IF-chain |

**Verification Owner 분포:** UF-local 57, guard-rail + IF-chain 8, IF-acceptance 7 (총 72). 조립 노드(UF-xx 마지막 composition)는 모두 UF-local이 아닙니다.

**P1-3 추가(2026-12-05):** 20개(UF-local 18, guard-rail + IF-chain 1, IF-acceptance 1), 누계 92개. 개정한 기존 UF는 UF-01-02, UF-01-03, UF-01-04, UF-01-05, UF-03-05, UF-05-08, UF-07-01, UF-07-02, UF-07-04, UF-08-12, UF-09-01, UF-09-05입니다. 모두 선택 필드나 분기를 더한 것이고 기존 경로는 바뀌지 않습니다.

**P1-2 추가(2026-12-07):** 14개(UF-local 13, IF-acceptance 1), 누계 106개.

- 개정한 기존 UF는 다음과 같습니다: UF-01-02, UF-01-03, UF-01-04, UF-01-05, UF-02-05, UF-03-02, UF-03-04, UF-03-05, UF-03-07, UF-03-08, UF-04-07, UF-04-14, UF-04-15(GPU 경로), UF-07-01, UF-07-02, UF-07-03, UF-08-12, UF-09-01, UF-09-05.
- polarization이 없으면 모두 기존 경로 그대로입니다.
- UF-03-17은 펄스별 수학식이라 단독 판정이 가능하므로 UF-local입니다. 사슬 판정은 UF-08-30과 REQ-027·REQ-030 통합 시험이 합니다.

**P1-1 추가(2026-12-10):** 26개(UF-local 23, guard-rail + IF-chain 1, IF-acceptance 2), 누계 132개. 새 IF-10에 11개가 있습니다(UF-10-11은 UF 설계에서 추가).

- 개정한 기존 UF는 다음과 같습니다: UF-01-02, UF-01-03, UF-01-04, UF-01-08, UF-02-05, UF-03-04, UF-03-05, UF-03-08, UF-04-02, UF-04-07, UF-04-12, UF-04-14, UF-04-15(GPU 경로), UF-07-01, UF-07-02, UF-07-03, UF-08-12, UF-08-30, UF-09-04, UF-09-05.
- 메시 표적이 없으면 모두 기존 경로 그대로입니다.
- UF-10-04·UF-10-07·UF-10-09는 블록 하나의 기하에서 결과가 정해지므로(점표적 가림, 평판 반사, 거울 반사점) 단독 판정이 가능해 UF-local입니다. 영상 수준 판정은 UF-10-10의 IF-chain 시험과 UF-08-37·UF-09-08이 합니다.

**P1-4 추가(2026-12-14):** 13개(UF-local 11, guard-rail + IF-chain 2), 누계 145개. 새 IF-11에 7개, IF-12에 4개가 있습니다.

- 개정한 기존 UF는 다음과 같습니다: UF-01-02, UF-01-03, UF-01-10, UF-02-05, UF-03-05, UF-03-20, UF-03-21, UF-07-01, UF-07-02, UF-07-03, UF-07-04, UF-08-12, UF-09-05, UF-09-08.
- geo 표적이 없으면 모두 기존 경로 그대로입니다.
- UF-12-01 ~ UF-12-03은 작은 합성 기하(평탄·경사 지형, 상자 건물)에서 해석값과 단독으로 대조할 수 있어 UF-local입니다. 실제 장면 판정은 UF-12-04의 IF-chain 시험과 REQ-041 E2E가 합니다.
- 공유 UF: IF-11은 UF-06-04 convert_enu_geodetic을 그대로 부릅니다.
**P1-5 추가(2026-12-17):** 14개(UF-local 13, guard-rail + IF-chain 1), 누계 159개. 새 IF는 없습니다.

- 개정한 기존 UF는 다음과 같습니다: UF-01-02, UF-01-03, UF-01-08, UF-02-05, UF-03-04, UF-03-05, UF-03-14, UF-03-17, UF-04-07, UF-04-15, UF-07-01 ~ UF-07-04, UF-08-12, UF-08-18, UF-08-24, UF-08-30, UF-09-01, UF-09-05, UF-09-08, UF-10-04, UF-10-09, UF-11-07, UF-12-04.
- 체적 표적·bragg_wind 면·land_cover가 없으면 모두 기존 경로 그대로입니다.
- UF-03-25·UF-03-26·UF-04-17은 작은 합성 입력(평판 층, 고정 쌍극자, 해석 감쇠)에서 해석값과 대조할 수 있어 UF-local입니다. 영상 수준 판정은 REQ-044 ~ REQ-047 통합 시험입니다.
- 공유 UF: UF-11-09는 IF-03(UF-03-27)과 IF-12(UF-12-05)가 부르고, UF-06-04를 씁니다.

**P2-1 추가(2026-12-18):** 14개(UF-local 13, guard-rail + IF-chain 1), 누계 173개. 새 IF는 없습니다.

- 개정한 기존 UF는 다음과 같습니다: UF-01-02, UF-01-03, UF-01-04, UF-02-03 ~ UF-02-06, UF-03-05, UF-04-03, UF-04-07, UF-04-15, UF-05-04, UF-05-05, UF-05-07, UF-05-08, UF-05-10, UF-06-01, UF-06-02, UF-07-01 ~ UF-07-04, UF-08-06, UF-08-12, UF-09-01, UF-09-05, UF-09-08, UF-12-04.
- 새 키가 없거나 attitude.antenna = velocity인 straight_line·external config는 모두 기존 경로 그대로입니다.
- UF-02-08 ~ UF-02-12와 UF-03-28은 해석식(측지선, 선회 반경, 크랩, Dryden 스펙트럼, 회전식, 타원체 높이)과 단독으로 대조할 수 있어 UF-local입니다. 영상 수준 판정은 REQ-053·REQ-054 통합 시험과 REQ-055 E2E입니다.
- 공유 UF: UF-02-12는 IF-01·IF-05·IF-06이, UF-03-28은 IF-01·IF-03·IF-05가, UF-02-08·UF-02-09는 IF-01이 부릅니다. UF-05-05는 지금처럼 IF-06이 재사용합니다.

**P2-2 추가(2026-12-20):** 15개(UF-local 13, guard-rail + IF-chain 2), 누계 188개. 새 IF는 없습니다.

- 개정한 기존 UF는 다음과 같습니다: UF-01-02, UF-01-03, UF-01-04, UF-04-05, UF-04-14, UF-04-15(GPU 경로), UF-05-07, UF-05-08, UF-05-09, UF-06-02, UF-07-01 ~ UF-07-03, UF-08-04, UF-08-12, UF-09-04, UF-09-05, UF-09-08.
- scene.atmosphere가 없으면 모두 기존 경로 그대로입니다. 예외는 UF-05-09·UF-08-04의 화소 환산 수정(F-284)이고, 예산 기록이 바뀌며 지연 모델 선택이 바뀌는 장면만 SLC가 바뀝니다(P22-D9).
- UF-04-18 ~ UF-04-24는 원문 식과 작은 입력(해석 적분, 검증 예제)으로 단독 대조할 수 있어 UF-local입니다. UF-04-25는 다리 기하를 묶는 조립 노드라 guard-rail + IF-chain이고, 사슬 판정은 REQ-057 ~ REQ-059 통합 시험입니다.
- 공유 UF: UF-04-21은 IF-01이, UF-04-22 ~ UF-04-25는 IF-04·IF-05·IF-06·IF-07이 부릅니다. UF-04-05는 지금처럼 IF-04·IF-05가 공유합니다.

## REQ → UF 추적 (요약)

| REQ | 주 UF |
|---|---|
| REQ-001 | UF-01-02, UF-01-04, UF-02-05 |
| REQ-002 | UF-04-01 |
| REQ-003 | UF-04-02 ~ UF-04-09, UF-04-13 ~ UF-04-16 |
| REQ-004 | UF-04-11, UF-09-01 |
| REQ-005 | UF-05-01, UF-05-02 |
| REQ-006 | UF-05-03 ~ UF-05-08 |
| REQ-007 | UF-06-01 ~ UF-06-03, UF-08-08 |
| REQ-008 | UF-03-04, UF-04-04, UF-04-07 |
| REQ-009 | UF-03-01 ~ UF-03-03, UF-08-09 |
| REQ-010 | UF-01-04, UF-04-10, UF-08-12 |
| REQ-011 | UF-07-01 ~ UF-07-05 |
| REQ-012 | UF-08-05 ~ UF-08-07, UF-08-10 |
| REQ-013 | UF-02-01 ~ UF-02-06 |
| REQ-020 | UF-08-01, UF-08-02, UF-08-11, UF-08-12 |
| REQ-021 | UF-06-02, UF-08-03, UF-08-08 ~ UF-08-10 |
| REQ-022 | UF-04-05, UF-05-09, UF-06-04, UF-08-04, UF-08-07 |
| REQ-023 | UF-09-01, UF-09-02, UF-09-05 |
| REQ-024 | UF-04-12, UF-04-14, UF-04-15, UF-09-04, UF-09-06 (기준 장면 시간 상한 포함) |
| REQ-025 | UF-01-07, UF-09-03 |
| REQ-014 | UF-01-03, UF-01-04, UF-03-05 ~ UF-03-08, UF-08-09, UF-08-20 |
| REQ-015 | UF-01-04, UF-05-10, UF-05-11, UF-08-13 ~ UF-08-17 |
| REQ-016 | UF-01-04, UF-03-09, UF-08-21 |
| REQ-017 | UF-09-01, UF-03-07, UF-08-13, UF-08-18, UF-08-20, UF-08-22, UF-08-24 |
| REQ-018 | UF-01-04, UF-09-01, UF-03-11, UF-08-18, UF-08-24 |
| REQ-019 | UF-01-04, UF-03-10, UF-05-11, UF-08-18, UF-08-19, UF-08-23, UF-08-24 |
| REQ-026 | UF-01-04, UF-03-12, UF-03-13, UF-08-25 |
| REQ-027 | UF-01-04, UF-01-08, UF-02-05, UF-03-07, UF-03-08, UF-03-14, UF-03-17, UF-04-07, UF-04-14, UF-08-12, UF-08-26 |
| REQ-028 | UF-01-02, UF-03-16, UF-03-17, UF-04-14, UF-04-15, UF-07-02, UF-08-13, UF-08-30, UF-09-01 |
| REQ-029 | UF-03-02, UF-03-18, UF-08-05, UF-08-29, UF-08-30 |
| REQ-030 | UF-03-15, UF-03-17, UF-08-27, UF-08-28, UF-08-30 |
| REQ-031 | UF-01-02, UF-01-03, UF-01-09, UF-01-10, UF-03-04, UF-03-05, UF-03-08, UF-03-19 ~ UF-03-21, UF-07-02, UF-09-05 |
| REQ-032 | UF-10-01 ~ UF-10-04, UF-10-10, UF-04-07, UF-08-31, UF-08-32 |
| REQ-033 | UF-03-22, UF-10-05 ~ UF-10-08, UF-10-10, UF-10-11, UF-04-07, UF-08-30, UF-08-36 |
| REQ-034 | UF-03-22, UF-03-23, UF-10-05, UF-10-09, UF-10-10, UF-08-30, UF-08-33 ~ UF-08-35 |
| REQ-035 | UF-01-03, UF-10-01, UF-07-02, UF-08-37 |
| REQ-036 | UF-10-02, UF-10-03, UF-04-15, UF-09-04, UF-09-05, UF-09-08 |
| REQ-037 | UF-01-02, UF-01-03, UF-01-11, UF-11-01 ~ UF-11-03, UF-06-04, UF-07-02, UF-09-05 |
| REQ-038 | UF-11-04, UF-11-07, UF-03-05, UF-03-20, UF-03-21 |
| REQ-039 | UF-11-05, UF-11-06, UF-11-07, UF-03-05, UF-07-02 |
| REQ-040 | UF-12-01 ~ UF-12-04, UF-07-02 ~ UF-07-04, UF-09-05 |
| REQ-041 | UF-08-38, UF-08-12, UF-12-04 |
| REQ-042 | UF-09-08, UF-09-05 |
| REQ-043 | UF-01-02, UF-01-12, UF-11-07 ~ UF-11-09, UF-03-27, UF-07-02, UF-09-05 |
| REQ-044 | UF-01-12, UF-03-05, UF-03-25, UF-03-26, UF-04-07, UF-04-17, UF-08-39, UF-08-12 |
| REQ-045 | UF-03-26, UF-09-01, UF-08-18, UF-08-24, UF-08-30, UF-08-40 |
| REQ-046 | UF-01-08, UF-01-12, UF-02-05, UF-03-14, UF-03-17, UF-03-24, UF-08-41, UF-08-12 |
| REQ-047 | UF-01-12, UF-03-05, UF-10-04, UF-10-09, UF-08-43 |
| REQ-048 | UF-11-09, UF-12-04, UF-12-05, UF-07-04, UF-08-42, UF-09-05 |
| REQ-049 | UF-04-15, UF-09-05, UF-09-08 |
| REQ-050 | UF-01-02, UF-01-13, UF-02-03, UF-02-04, UF-02-06, UF-02-07, UF-02-10, UF-07-02, UF-07-04, UF-08-47 |
| REQ-051 | UF-01-02, UF-01-03, UF-01-13, UF-02-04, UF-02-06, UF-02-08, UF-07-02, UF-07-04, UF-08-47, UF-12-04 |
| REQ-052 | UF-01-13, UF-02-09, UF-09-01, UF-07-02, UF-07-04, UF-08-48 |
| REQ-053 | UF-01-13, UF-02-11, UF-02-12, UF-04-03, UF-04-14, UF-04-15, UF-05-05, UF-05-07, UF-05-08, UF-05-10, UF-06-02, UF-08-06, UF-08-44 ~ UF-08-46, UF-08-49 |
| REQ-054 | UF-01-13, UF-03-28, UF-03-05, UF-05-04, UF-06-01, UF-08-47, UF-08-49 |
| REQ-055 | UF-02-09, UF-02-11, UF-02-12, UF-05-05, UF-08-06, UF-08-44, UF-08-49 |
| REQ-056 | UF-04-15, UF-05-07, UF-09-05, UF-09-08 |
| REQ-057 | UF-01-02, UF-01-03, UF-01-14, UF-04-21 ~ UF-04-23, UF-04-25, UF-04-05, UF-04-14, UF-07-02, UF-08-51, UF-08-52 |
| REQ-058 | UF-01-02, UF-01-14, UF-04-18 ~ UF-04-22, UF-04-24, UF-04-25, UF-04-14, UF-04-15, UF-07-02, UF-08-50 ~ UF-08-52, UF-08-55 |
| REQ-059 | UF-04-05, UF-05-07, UF-05-08, UF-06-02, UF-07-01 ~ UF-07-03, UF-08-52, UF-08-55 |
| REQ-060 | UF-05-09, UF-08-04, UF-08-53, UF-08-54 |
| REQ-061 | UF-04-15, UF-05-07, UF-06-02, UF-09-04, UF-09-05, UF-09-08 |
