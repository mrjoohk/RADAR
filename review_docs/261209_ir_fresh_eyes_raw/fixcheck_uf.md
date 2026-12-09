# Delta round 2 — 고침 확인(비독립) 보고: uf.md

고침 확인(비독립). 대상: review_docs/261209_1700_ir_fresh_eyes_audit.md §4 가운데 수정 위치가 rd/ir/uf.md인 항목, fix_diff.md 'uf.md' 절 66건. 형식 검사 `validate_uf_design.py rd/ir/uf.md` → "UF design passed all checks (86 UF blocks validated)".
탐침: C:/Users/user/AppData/Local/Temp/claude/s/644421472886/scratchpad/fixcheck_uf/probe_math.py(.out), probe_geom.py(.out)

### 지적별 고침 판정
- F-043 (C-01, B-07) / FIXED(새 불일치 D2-U-04) / 근거: rd/ir/uf.md:735 "W > 16384 또는 H > 16384: RenderError(\"raster_too_large\")(면적 상한은 UF-04-04의 6×10⁷)". 기준 격자 2080 × 2592 통과(probe_geom)
- F-044 (C-02, A-07) / FIXED / 근거: uf.md:1255 "τ_v(θ) = exp(−β·H_s·(1 − e^{−h_sensor/H_s})/cos θ)", requirements.md:246과 일치. 수치 적분과 식이 같음(h = 3000 m: 0.31075 = 0.31075, 전층 0.4, 옛 식 0.6)
- F-045 (C-03, A-17) / FIXED / 근거: uf.md:66 "_mk ×1e-3 K, _pct ×1e-2, _per_km ×1e-3 m⁻¹, _h ×3600 s", uf.md:1251 "config _per_km에서 ×1e-3 변환". 표기 문제 하나는 D2-U-11
- F-046 (C-04) / FIXED / 근거: uf.md:1533 "A8 가중 스펙트럼 B × R × D", uf.md:1539 "B(λ, 5772 K)·R·D, MW·LW면 B(λ, T_ref)·R·D", assumptions A8(:123)과 일치
- F-047 (C-05) / FIXED / 근거: uf.md:1324 "l_det = Σ_j w_j R_j D_j L_j", UF-07-04 루프(uf.md:1407), UF-08-07 "Σ w R α B"(uf.md:1661), if_list.md:70(R·η·λ/(hc), R·α)와 일치
- F-048 (C-06) / FIXED(새 문제 D2-U-02, D2-U-03) / 근거: uf.md:143 "모든 프레임 기하에서", uf.md:147 "positions: float64 [K,3]", uf.md:151 "모든 프레임 자세에서"
- F-049 (C-07) / FIXED / 근거: uf.md:898 "bias = 1.5·texel·min(tan θ_i, 10) + 2⁻²¹·max(|K|, 1 m)", 시험 uf.md:910 test_no_self_shadow_acne_on_lit_faces. 탐침: q ∈ ±20 km 10⁶개 + ±1 m 10⁶개에서 float32 반올림 (K − q)/여유 최대 0.125, 위반 0. 여유는 4 ~ 8 ulp("약 4 ulp"는 하한)
- F-050 (C-08) / FIXED(구적 자체) / 근거: uf.md:369 "거울 방향을 극으로 둔 좌표(ψ, β)에서 ψ ∈ [0, min(π, 8σ_l)] 128점 Gauss–Legendre × β 256점", uf.md:374 "ψ 1024점과 비교해 상대 ≤ 1e-5". 탐침: σ_l = 0.5°에서 θ_i 0 ~ 89.9° 최대 6.5e-6. 설계 메모 N01·N02 참조
- F-051 (C-09) / PARTIAL / 근거: uf.md:1179 "Σ(q_surf + q_back)·dt − Σ C ΔT(J/m², 유입 +)"로 차원은 맞음. 그러나 q_back을 내는 UF가 없음(D2-U-05)
- F-052 (C-10) / PARTIAL / 근거: uf.md:1281 "e_sky·l_path는 θ_s를 표의 최대 행으로 잘라 그 행 값을 씁니다", uf.md:1285·1310 야간 행 검사. 실제 야간은 해소. solar.enabled = false + 주간 각도에서는 '잘라'의 해석이 갈림(D2-U-07)
- F-053 (C-11) / FIXED(uf 정본 2¹⁶ 유지) / 근거: if_list.md:246 "기본 2¹⁶ 표본 × L"이 uf UF-07-04 "chunk: int(기본 2¹⁶)"와 일치
- F-054 (C-12) / FIXED(uf 정본 유지) / 근거: if_list.md:247 "1 K 간격 … Newton 3회"가 uf와 일치
- F-058 (C-16, B-16) / FIXED / 근거: uf.md:20 "shadow_texel_m (= min(gsd_aim_m 두 성분)/(2s))", if_list.md:58 튜플
- F-060 (C-20) / FIXED / 근거: uf.md:1407 "j = 0 … L − 1 순서의 고정 누적 루프로 줄입니다(행렬곱·BLAS를 쓰지 않아 …)", uf.md:1410 "(같은 백엔드)", if_list.md:246과 일치
- F-055·F-056·F-057·F-059 / uf 정본이라 uf 변경 없음. if_list 쪽은 다른 검토자 담당(교차 확인만: if_list.md:246 ~ 247은 일치)
- F-061 (C-19) / FIXED / 근거: uf.md:1030 "S가 제곱수가 아님: UF-01-03이 거부", uf.md:102 "sun_samples_per_facet이 제곱수가 아님(예: 10): ConfigError(… \"out_of_range\")", uf.md:23 "(16, 제곱수)"
- F-063 / FIXED(uf 쪽) / 근거: uf.md:20 render 행 있음
- F-065 (A-04, B-03) / FIXED / 근거: uf.md:17 "geometry ∈ {track, fixed} (track)", uf.md:1332 "geometry = fixed면 t_s[0] 한 시각으로 구해 K행으로 복제합니다". fixed 전용 시험 경로는 없음(D2-U-08)
- F-066 (A-05) / FIXED / 근거: uf.md:2073 "facet = Generator(PCG64(SeedSequence(sample_seed, spawn_key = (7,))))이고 run.seed와 독립", uf.md:23 "sample_seed (0)"
- F-067 (A-06, B-09) / FIXED(uf 쪽) / 근거: uf.md:1824 "irsim.scene·geometry·render·thermal·atmosphere·radiometry·sensor", if_list.md:315와 같음
- F-070 (A-10) / FIXED(새 불일치 D2-U-04) / 근거: uf.md:159 "Hs·Ws = (ny + 2M)s·(nx + 2M)s > 6×10⁷ … sample_grid_too_large". 640 × 512, s = 16 → 8.63e7, 거부(probe_geom)
- F-073 (A-14) / FIXED / 근거: uf.md:1951 "sun_fn으로 그날 천정각 최솟값을 1분 간격 탐색 … ≤ 0.1°". 1분 격자 오차는 REQ-004 사례(|φ − δ| ≥ 12.56°)에서 약 5e-4°로 무시할 만함(손계산)
- F-074 (B-01) / FIXED / 근거: uf.md:1805 "irsim `write_ir_arrays(arrays, format, array_store)` … radarsim write_arrays는 ARRAY_NAMES 밖 이름을 거부해 쓰지 않습니다", if_list.md:291과 일치
- F-075 (B-02) / FIXED / 근거: uf.md:62 "IrConfigValue(value, unit, defaulted: bool, source: str | None)", uf.md:90·146·176
- F-076 (B-04) / FIXED / 근거: uf.md:124 "w_quad는 복합 Simpson 가중 Δλ/3·(1, 4, 2, 4, …, 2, 4, 1)", uf.md:118 "[17, 4001] 홀수", uf.md:130. 탐침: L = 201 Simpson 최대 상대 오차는 l_band 2.90e-7(SW0 200 K), photon 가중 3.24e-7. 1e-6 기준 안이지만 requirements.md:286의 "≤ 3e-7"은 photon 가중에서 아주 조금 넘음(표기, 영향 없음)
- F-078 (B-08) / FIXED / 근거: uf.md:1758 "t_utc·pos_m·R_cam2enu·태양 … 투영 재현값(aim_point_m, focal_m, pitch_m, nx, ny)", uf.md:1924 "metadata frames[k]: pos_m, R_cam2enu …; UF-09-03이 기록", if_list.md:292·398과 일치
- F-079 (B-10) / FIXED / 근거: uf.md:335 "clamp_count(cos_theta [N]) → int … — 상태 없는 순수 함수", uf.md:338, uf.md:1441 "실행당 1회 경고 EMISSIVITY_ANGLE_CLAMPED(개수)"
- F-082 (B-14) / PARTIAL / 근거: uf.md:1031 "열 상태 메모리 추정(N_f·J_max·8 B × 8 배열) > 4 GB 또는 K·N_f·4 B > 1 GB: ConfigError(…thermal_memory_too_large)". 검사는 들어갔지만 UF-05-01 입력에 K·층 정보가 없음(D2-U-06)
- F-083 (C-18) / FIXED(uf 서명 유지, if_list 맞춤) / 근거: if_list.md:69 "`e_sun(earth_sun_au) → float64 [L]`", if_list.md:60 "분광 격자를 생성 때 묶음"
- F-084 (C-21) / FIXED / 근거: uf.md:1539 "(T_ref = optics.weight_t_ref_k, A8)", uf.md:1661 "T_ref(= detector.netd_ref_k)", uf.md:17 "weight_t_ref_k (300)"
- F-085 (C-22) / FIXED / 근거: uf.md:1178 "본 해는 모든 절점을 t_start의 T_air로 두고 시작합니다(고정 온도 면 제외)"
- F-086 (C-23) / FIXED / 근거: uf.md:1078 "κ_eff = k_eff/(ρc)_eff, k_eff = Σd_i / Σ(d_i/k_i)(직렬), (ρc)_eff = Σ(ρc)_i d_i / Σd_i"(설계 메모 N03)
- F-087 (C-24) / FIXED / 근거: uf.md:527 "(h는 굴절 전 참고도), 참고도 h > −1°에서만 더합니다". Sæmundsson 식이 참고도 입력이라는 점과 맞음
- F-088 (C-25) / FIXED / 근거: uf.md:1882 "sinc(ν·Δ)·sinc(2ν·Δ)(Δ = 1/4 화소 …)". bin 상자 평균 sinc(νΔ), 중앙 차분 (f(x+Δ) − f(x−Δ))/(2Δ)의 정규화 응답 sin(2πνΔ)/(2πνΔ) = sinc(2νΔ)로 맞음. ν ∈ [0, 1] cyc/px에서 최솟값 sinc(0.5) = 0.637이라 0으로 나누는 일 없음
- F-089 (C-26) / FIXED / 근거: uf.md:684 "두 radarsim 함수 모두 길이 1 배열을 그대로 받습니다". 소스 확인: src/radarsim/trajectory.py:39 "(t - t[0])", :79 "np.clip(np.searchsorted(t, tq, side=\"right\") - 1, 0, t.shape[0] - 2)"
- F-090 (C-27) / FIXED(새 문제 D2-U-02, D2-U-03) / 근거: uf.md:602 "up_ref는 호출자(UF-01-05, UF-03-08)가 실행당 한 번 정합니다", uf.md:700
- F-091 (C-28) / FIXED(입력 누락 하나 D2-U-09) / 근거: uf.md:870 "w: float64 [3] 단위 방향(w_z > 0; 태양이면 SunState.dir_enu, SVF면 하늘 방향 ω) … texel_m(그림자·SVF 모두 render.shadow_texel_m)", uf.md:893, uf.md:946
- F-092 (C-29) / FIXED / 근거: uf.md:14 "`Z` 또는 `+00:00` (필수)", uf.md:66
- F-093 (C-30) / FIXED / 근거: uf.md:96 "t_int_s ≤ 프레임 간격(frame_rate_hz면 1/frame_rate_hz, times_utc면 최소 간격, 프레임 1장이면 검사 없음)", uf.md:101
- F-096 (A-18) / PARTIAL / 근거: uf.md:701·1310에서 solar.enabled를 쓰지만 config 키 정본 표 solar 행(uf.md:22)에 enabled 키가 없음(D2-U-01)
- F-097 (A-19) / FIXED / 근거: uf.md:1123 "front_bc: \"energy_balance\"(기본) | (\"dirichlet\", T₀(t) → K)(시험용 인자, config 키 아님 …)"

### 발견
- ID: D2-U-01 / 심각도: MEDIUM / CONFIRMED
  위치: rd/ir/uf.md:22 / 인용: "| solar | spectrum{model ∈ {blackbody, table} (blackbody), table_path}, pressure_hpa (1013.25), temp_c (15) |"
  재현: uf.md:8 "## config 키 정본"의 solar 행에 enabled가 없음 → UF-01-03 규칙 uf.md:68 "미등록 키 … ConfigError(… \"unknown_key\")"를 따르면 REQ-007(requirements.md:252)·REQ-008(:289) 수락 config의 `solar.enabled = false`가 거부됨. 기대: requirements.md:125 "solar.enabled: bool(기본 true)"처럼 정본 표에 있어야 함. uf.md:701·1310·1758은 이 키를 이미 씀. (탐침: 문서 대조, grep) / 제안: solar 행에 `enabled (true)`를 넣는다.

- ID: D2-U-02 / 심각도: MEDIUM / CONFIRMED
  위치: rd/ir/uf.md:602, 607 / 인용: "모든 프레임에서 |f̂·ẑ| ≤ 0.99면 ẑ, 아니면 첫 프레임 속도의 수평 성분(정규화)입니다." / "|f̂·up_ref| > 0.99인 프레임(고정 위쪽과 시선이 거의 평행): GeometryError(\"degenerate_pointing\")"
  재현: 고도 3000 m, 응시점 원점, 직선 궤적 x = −30000 → +3000 m(응시점 위를 지남), 401프레임 → 천저 근처 프레임이 있어 up_ref = v_h. 그런데 첫 109프레임의 시선이 진행 방향과 거의 평행해 |f̂·v_h| 최대 0.995로 degenerate_pointing으로 거부됨. 첫 프레임 시선 천정각은 84.3°로 89.9° 상한 안의 정상 입력임. 옛 규칙(프레임별 ẑ)은 이 프레임들을 받았음. x0 = −10000 m에서는 최대 0.958로 통과함. (탐침: scratchpad/fixcheck_uf/probe_geom.py) / 제안: up_ref = v_h일 때 거의 평행한 프레임을 어떻게 다룰지 정한다(예: 그 프레임만 ẑ를 쓰고 roll 불연속을 경고하거나, 정상 입력 범위를 문서에 명시).

- ID: D2-U-03 / 심각도: MEDIUM / CONFIRMED
  위치: rd/ir/uf.md:606, 154–160, 697–705 / 인용: "up_ref를 속도로 정해야 하는데 첫 프레임 속도 수평 성분 < 1e-6 m/s: GeometryError(\"undefined_roll\")(호출자 단계)"
  재현: 이 오류는 UF-03-04 Edge Case에 있지만 UF-03-04 입력(uf.md:598)에는 속도가 없어 낼 수 없음. 실제로 up_ref를 정하는 UF-01-05(Edge Cases 154–160)와 UF-03-08(704–705)에는 undefined_roll도, |f̂·up_ref| > 0.99 거부도 없음. 같은 규칙을 두 호출자가 따로 구현하는데 담당 UF와 단위 시험이 없음. 두 구현이 어긋나면 IF-01이 검사한 자세와 IF-03이 만든 자세가 달라질 수 있음. (탐침: 문서 대조) / 제안: up_ref 선택을 한 UF(또는 UF-03-04의 보조 함수)로 정하고, 입력(f̂ [K,3], 첫 프레임 속도), 오류, 시험 경로를 적는다. UF-01-05·03-08 Edge Cases에 이 오류 전파를 넣는다.

- ID: D2-U-04 / 심각도: MEDIUM / CONFIRMED
  위치: rd/ir/uf.md:159 vs 735 / 인용: "Hs·Ws = (ny + 2M)s·(nx + 2M)s > 6×10⁷ …: ConfigError(…\"sample_grid_too_large\")" / "W > 16384 또는 H > 16384: RenderError(\"raster_too_large\")"
  재현: nx = 4096, ny = 16, s = 4(경계 조건 nx, ny ∈ [16, 4096] 안) → Hs = 96, Ws = 16416, 면적 1.58e6. IF-01 면적 검사는 통과하지만, 렌더(UF-04-01, uf.md:993 경로)에서 W > 16384로 RenderError가 남. (2048, 16, 8)과 (4096, 64, 4)도 같음. 기대: IF-01이 미리 거부하거나 렌더가 받아야 함. (탐침: probe_geom.py) / 제안: UF-01-05 사전 검사에 변 상한(Hs, Ws ≤ 16384)을 더한다.

- ID: D2-U-05 / 심각도: MEDIUM / CONFIRMED
  위치: rd/ir/uf.md:1179 vs 1125 / 인용: "에너지 잔차는 Σ(q_surf + q_back)·dt − Σ C ΔT(J/m², 유입 +)" / UF-05-05 Output "T_next: float64 [N_f, J_max] K, q_surf_mean: float64 [N_f] W/m²(단계 평균 표면 순유속, 에너지 잔차용)"
  재현: 고친 식에 q_back이 들어갔지만, 단계 UF-05-05는 q_surf_mean만 내고 뒷면 유속(고정·대류·유속 경계)의 단계 평균은 내지 않음. CN 이산식과 맞는 ½(qⁿ + qⁿ⁺¹) 뒷면 유속이 없으면 REQ-015 잔차 ≤ 1e-6(requirements.md:562)을 판정할 입력이 없음. (탐침: 문서 대조) / 제안: UF-05-05 출력에 q_back_mean [N_f](단계 평균, 유입 +)을 더한다.

- ID: D2-U-06 / 심각도: MEDIUM / CONFIRMED
  위치: rd/ir/uf.md:1031 vs 1020 / 인용: "열 상태 메모리 추정(N_f·J_max·8 B × 8 배열) > 4 GB 또는 K·N_f·4 B > 1 GB: ConfigError(…)(J_max는 층 구성에서 미리 셈)"
  재현: UF-05-01 입력은 "mesh, ground, thermal{ground_cell_m, ground_extent_m}, S, rng"뿐이라 K(프레임 수)와 소재 층(J_max)이 없어 이 검사를 계산할 수 없음. 층 격자는 뒤 UF(uf.md:1078 근처)에서 만듦. (탐침: 문서 대조) / 제안: UF-05-01 입력에 n_frames K와 소재 thermal 층 정의(또는 J_max)를 더하거나, 검사를 층 구성 UF 직후로 옮긴다.

- ID: D2-U-07 / 심각도: MEDIUM / PLAUSIBLE
  위치: rd/ir/uf.md:1281, 701 / 인용: "태양 아래면 tau_s = 0이고, e_sky·l_path는 θ_s를 표의 최대 행으로 잘라 그 행 값을 씁니다" / "solar.enabled = false면 모든 SunState … below_horizon = true로 바꾸고 각도는 그대로 둡니다."
  재현: table 대기, solar.enabled = false, 실제 θ_s = 30° → below_horizon = true. '잘라'를 min(θ_s, 최대 행)으로 읽으면 30° 주간 행(태양 산란이 든 l_path·e_sky)을 써서 '태양 끔'과 어긋남. 표가 야간 행(≥ 90°)만 가지면 30°가 범위 아래라 동작이 정의되지 않음. UF-06-05는 below_horizon 프레임의 태양 위 피복 검사를 건너뜀(uf.md:1310). '최대 행 값으로 대체'로 읽으면 문제없음. (탐침: 문서 대조) / 제안: "태양 아래(solar.enabled = false 포함)면 θ_s 대신 표의 최대 행 값을 씁니다"처럼 한쪽으로 적는다(실제 야간 92° 같은 중간 행 보간을 원하면 그 규칙도 따로 적는다).

- ID: D2-U-08 / 심각도: LOW / CONFIRMED
  위치: rd/ir/uf.md:1259, 1332 / 인용: "h_sensor ≫ H_s(15 km, H_s 2 km): 시선 광학 두께가 전층 β·H_s/cos θ에 다가가고 넘지 않음(시험)" / "geometry = fixed면 t_s[0] 한 시각으로 구해 K행으로 복제합니다."
  재현: 새 Edge Case에 '(시험)'이라고 적었지만 UF-06-03 Verification Plan(1265–1266)에 맞는 시험 이름이 없음. UF-03-07 Verification(test_platform_error_translation_and_heading_convention, test_straight_vs_state_vectors_within_0p1mm)에도 fixed 경로 시험이 없음. / 제안: 시험 경로를 하나씩 추가한다(예: test_homogeneous_high_sensor_bounded_by_column, test_fixed_geometry_replicates_first_time).

- ID: D2-U-09 / 심각도: LOW / CONFIRMED
  위치: rd/ir/uf.md:942 vs 946 / 인용: Input "facets: ThermalFacets, points …, mesh: SceneMesh, D: int ≥ 64" / Algorithm "texel = render.shadow_texel_m"
  재현: UF-04-10이 shadow_texel_m를 쓰지만 입력 계약에는 없음. 기본값이 IrDerived(gsd_aim_m, s)에서 나와 config만으로는 정해지지 않음. / 제안: 입력에 texel_m: float > 0를 더한다.

- ID: D2-U-10 / 심각도: LOW / CONFIRMED
  위치: rd/ir/uf.md:595, 613 / 인용: "Goal: 플랫폼 위치·응시점·속도에서 카메라 회전 행렬 …" / "test_pose_nadir_uses_velocity_and_errors"
  재현: 고친 뒤 UF-03-04 입력에서 속도가 빠지고 up_ref를 받는데, Goal과 시험 이름은 옛 동작(천저면 속도 사용)을 가리킴. / 제안: Goal을 "위치·응시점·up_ref에서"로, 시험을 up_ref 계약(고정 up_ref, |f̂·up_ref| > 0.99 거부)에 맞게 바꾼다.

- ID: D2-U-11 / 심각도: LOW / PLAUSIBLE
  위치: rd/ir/uf.md:62 vs 66 / 인용: "… 온도 K, 비율 무차원 …" / "_hpa·_c·… 는 그대로입니다"
  재현: 정규화 출력 설명은 온도를 K라 하지만 solar.temp_c는 °C로 남음. UF-03-01 굴절식(uf.md:527 "283/(273 + T)")은 °C를 전제하므로, temp_c를 K로 바꾸는 구현은 굴절을 약 2배 틀리게 냄. / 제안: 62행에 "temp_c는 °C 유지(굴절식 입력)"라는 예외를 적는다.

### 설계 메모 (결함 아님 — 그러나 처분 대상)
- ID: D2-U-N01 / 요지: N(θ_i) 표 구적(ψ 128 GL × β 256)의 최악 오차는 σ_l = 0.5°가 아니라 넓은 엽에서 나옴 / 관측: 탐침(ψ 4096 × β 8192 기준)에서 σ_l = 0.5°는 θ_i ≤ 89.9° 최대 6.5e-6이라 계획된 1e-5 시험을 통과함. σ_l = 45°는 θ_i = 0°에서 2.8e-5, 89.9°에서 2.3e-5이고, 5°는 89.9°에서 1.3e-5임(max(0, cos θ_r) 꺾임 때문). ρ_DHR 오차는 ρ·s_f·(N 오차) ≤ 0.7 × 2.8e-5 ≈ 2e-5라 REQ-013 ±1e-4(requirements.md:480) 안 / 한계: 같은 좌표의 고밀도 적분이라 독립 대조는 아님. 단위 시험 σ_l = 0.5° 하나로는 최악 경우를 덮지 못함(시험에 45° 추가 권장)
- ID: D2-U-N02 / 요지: 고친 범위 밖. N 표 0.1° 선형 보간 오차가 지평선 가까이에서 큼 / 관측: σ_l = 0.5°에서 θ_i 89.05° 1.7e-4, 89.55° 1.3e-3, 89.85° 3.4e-3(상대). 80 ~ 88°는 ≤ 4e-7 / 한계: REQ-013 수락 θ_i ∈ {0, 30, 60, 80}°는 영향 없음. 스치는 입사에서 거울 성분 에너지만 0.3 % 수준으로 어긋남. 깊이 보지 않음
- ID: D2-U-N03 / 요지: κ_eff(직렬 k, 두께 가중 ρc)는 다층 침투 깊이의 근사 / 근거: 경고 THERMAL_DEPTH_SHALLOW 판정에만 쓰고 해에는 들어가지 않음(uf.md:1078). 차원은 m²/s로 맞음 / 한계: 층 순서(전도 큰 층이 위인지)에 따른 실제 침투 깊이와는 다를 수 있음
- ID: D2-U-N04 / 요지: up_ref = v_h이면 응시점을 지난 뒤 후방 응시 영상이 ẑ 기준 대비 180° 뒤집힘 / 근거: 손계산에서 전방 응시는 v_h와 ẑ 투영이 같은 방향이고 후방 응시는 반대 방향임. 실행 안에서는 연속이라 C-27의 의도(불연속 제거)와 맞음 / 한계: 결과 영상 방향 규약을 metadata(R_cam2enu)로만 알 수 있음

### 확인한 것 (문제없음)
- 형식 검사: validate_uf_design.py로 86 UF 통과
- 대기 시선 광학 두께 β·H_s·(1 − e^{−h/H_s})/cos θ를 수치 적분과 비교해 h = 500·3000·15000 m에서 일치하고, 전층 β·H_s를 넘지 않음. requirements.md:245–248과 같은 문장(probe_math)
- 그림자 bias 2⁻²¹·max(|K|, 1 m)가 float32 반올림 오차(≤ 2⁻²⁴|q|)의 8배 이상이고, 빈 텍셀(−inf)은 |K| = inf로 bias가 inf가 되어 '가림 없음'으로 떨어짐(probe_math)
- BRDF 정규화의 좌표: dΩ = sin ψ dψ dβ, cos θ_r = cos ψ cos θ_i − sin ψ cos β sin θ_i로 구현해 1024점 대조와 1e-5 이내(σ_l = 0.5°)
- ESF 보정 sinc(νΔ)·sinc(2νΔ): bin 평균과 중앙 차분 전달 함수로 유도가 맞음
- Simpson 가중 패턴 (1, 4, 2, …, 2, 4, 1)·Δλ/3, L = 201에서 세 SENSSET 대역 200 ~ 1000 K 최대 상대 3.2e-7(probe_math)
- 열 에너지 잔차 차원(J/m²)과 부호(유입 +)
- 굴절 적용 조건이 참고도 기준이고 Sæmundsson 입력 규약과 맞음
- K = 1 radarsim 동작 주장(trajectory.py:39, :79)
- REQ-004 하지·동지 1분 탐색 오차가 ≤ 5e-4°로 허용치 0.1°보다 충분히 작음
- uf.md와 if_list.md 사이 chunk 2¹⁶, 밝기온도 1 K·Newton 3회, gsd_aim_m 튜플, write_ir_arrays, 격리 7모듈, metadata R_cam2enu 일치
- GEOM-IR0형 3프레임(첫 위치 (−3000, 0, 3000))은 up_ref = ẑ로 고친 규칙의 영향을 받지 않음(probe_geom)

### 커버리지
- 읽은 파일: fix_diff.md uf.md 절(1042–1723) 전체와 if_list 후속 치환 절. worker_C.md 전체. worker_A·B.md의 해당 ID(A-04 ~ 07, A-10·11·14·17 ~ 20, B-01 ~ 14, 16, 21, 24). 감사 리포트 §4 ~ 7. rd/ir/uf.md의 고친 블록과 이웃(1–30, 84–210, 355–385, 590–712, 716–740, 796–812, 862–972, 1012–1036, 1078, 1117–1190, 1244–1320, 1324, 1395–1445, 1533–1539, 1657–1665, 1748–1766, 1805, 1824, 1872–1890, 1924, 1951, 2069–2073). requirements.md(125, 238–252, 284–291, 476–480, 555–566, 137–139), if_list.md(grep 행), assumptions(33–40, 99, 123), src/radarsim/trajectory.py(39, 79)
- 돌린 탐침: probe_math.py(Simpson·대기·bias·BRDF N 구적·보간), probe_geom.py(up_ref 규칙·래스터 변/면적)
- 못 본 것과 사유: 다른 파일 절(requirements·assumptions·if_list·if_decomposition)의 고침 자체는 다른 검토자 담당이라 교차 일관성만 확인함. UF-10-07 독립 DHR 구적의 정확도, UF-08 MTF 다색 가중의 수치 영향은 고친 범위 밖이라 보지 않음. if_decomposition.md:575 "UF-04-07 | … | mesh, sun"은 UF-04-07 새 입력(w)과 어긋날 수 있음(한 줄 메모, 담당 검토자 확인 필요)
