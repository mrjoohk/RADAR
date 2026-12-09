# IF Decomposition — RADAR 고충실도 모의 모델 1단계 (항공기 SAR)

> 입력: `rd/if_list.md` (IF-01 ~ IF-09). 공통 데이터형·오류 규약은 if_list.md §공통 규약을 따릅니다.
> Verification Owner 범주: `UF-local`(단독 판정 가능), `guard-rail + IF-chain`(조립·합성 노드, 로컬은 방어 시험만), `IF-acceptance`(정확성이 IF 전 구간에서만 드러남).

## 실행 순서 (IF 수준)

```
IF-09 run_scenario
  → IF-01 validate_config
  → [IF-02 build_platform_state ‖ IF-03 assemble_scatterers]
  → IF-04 synthesize_echo_data     (펄스 블록 단위 스트리밍 가능)
  → IF-05 form_slc_image           (펄스 블록 누적)
  → IF-06 assemble_calibrated_image
  → IF-07 write_product_bundle
  → (evaluate=true) IF-08 evaluate_run
```

공유 UF: `UF-04-05 compute_two_way_delay`는 IF-04(에코 합성)와 IF-05(BP 위상 보상)가 같은 구현을 호출합니다(복제 금지). IF-04는 항상 exact로 호출하고, IF-05는 근사 예산(UF-05-09)에 따라 stop_and_go 또는 exact로 호출합니다. 따라서 결상 근사 오차는 의도한 stop-and-go 선택에서만 생깁니다. `UF-05-05 compute_azimuth_weights`는 IF-06의 보정 지도 도출에서도 재사용합니다.

P1-3(2026-12-05): IF-03 안에서는 표적마다 기본 표본 → 텍스처 → 미세 군집 순서이고, 조립 뒤 촬영 간 변위를 적용합니다. IF-05는 전체 개구와 부개구를 같은 펄스 블록 순회에서 누적합니다. 촬영 쌍은 run_scenario 2회 → IF-08 UF-08-24 evaluate_pair입니다.

P1-2(2026-12-07): polarization이 있으면 IF-03이 표적마다 기본 표본 → 텍스처 → 미세 군집을 마친 뒤, scattering 면의 점에 pol 스트림의 φ′·φ″를 붙이고 ChannelPattern을 만듭니다. 점·정준 표적의 산란 행렬은 조립 시점에 채널 원소로 접습니다. IF-04는 쌍마다 ChannelPattern을 평가해 amp·phase를 채웁니다. 네 채널은 run_scenario를 채널마다 호출한 뒤 IF-08 UF-08-30 evaluate_polarimetric_set입니다. 공유 UF `UF-01-08 compute_face_incidence_range`는 IF-01(공칭 궤적)과 IF-02(실궤적)가 함께 호출합니다.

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
│     Verification Owner: IF-acceptance — 보정 정확성은 점표적 RCS·분포면 σ⁰ ±0.5 dB 재현(REQ-007, REQ-021)으로만 판정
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

**Verification Owner 분포:** UF-local 57, guard-rail + IF-chain 8, IF-acceptance 7 (총 72). 조립 노드(UF-xx 마지막 composition)는 모두 UF-local이 아닙니다.

**P1-3 추가(2026-12-05):** 20개(UF-local 18, guard-rail + IF-chain 1, IF-acceptance 1), 누계 92개. 개정한 기존 UF는 UF-01-02, UF-01-03, UF-01-04, UF-01-05, UF-03-05, UF-05-08, UF-07-01, UF-07-02, UF-07-04, UF-08-12, UF-09-01, UF-09-05입니다. 모두 선택 필드나 분기를 더한 것이고 기존 경로는 바뀌지 않습니다.

**P1-2 추가(2026-12-07):** 14개(UF-local 13, IF-acceptance 1), 누계 106개.

- 개정한 기존 UF는 다음과 같습니다: UF-01-02, UF-01-03, UF-01-04, UF-01-05, UF-02-05, UF-03-02, UF-03-04, UF-03-05, UF-03-07, UF-03-08, UF-04-07, UF-04-14, UF-04-15(GPU 경로), UF-07-01, UF-07-02, UF-07-03, UF-08-12, UF-09-01, UF-09-05.
- polarization이 없으면 모두 기존 경로 그대로입니다.
- UF-03-17은 펄스별 수학식이라 단독 판정이 가능하므로 UF-local입니다. 사슬 판정은 UF-08-30과 REQ-027·REQ-030 통합 시험이 합니다.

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
