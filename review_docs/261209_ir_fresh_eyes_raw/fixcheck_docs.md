# Delta round 2 — 고침 확인(비독립) 보고: 요구사항·IF 문서

> 고침 확인(비독립). 범위: 대장 F-043 ~ F-108 중 수정 위치가 rd/ir/requirements.md, assumptions_and_constraints.md, clarification_log.md, if_list.md, if_decomposition.md, uf_if_coverage_review.md인 것. uf.md는 교차 일관성 확인에만 읽었다.
> 탐침 폴더: C:/Users/user/AppData/Local/Temp/claude/s/644421472886/scratchpad/fixcheck_docs/

### 지적별 고침 판정

diff 적용 확인: `apply_check.py`로 fix_diff.md의 여섯 파일 치환 97건을 현재 파일과 대조했다. 93건은 새 문자열이 있고 이전 문자열이 없다. 나머지 4건(requirements #25, if_list #15·#16·#21)은 뒤의 치환(requirements #36, if_list 후속 3건)이 다시 덮어쓴 것이고, 최종 문장이 파일에 있다.

- F-044 (C-02, A-07) / FIXED / requirements.md:245-247 "β·e^{−z/H_s} … τ_v = exp(−β·H_s·(1 − e^{−h_sensor/H_s}) / cos θ_v)", uf.md:1255와 같다. ∫₀ʰ β e^{−z/H} dz = βH(1 − e^{−h/H}) 확인.
- F-045 (C-03, A-17) / FIXED / requirements.md:22 "(_m, _mm, _um, _urad, _deg, _k, _mk, _c, _s, _h, _hz, _mps, _hpa, _per_km, _pct, _e, _eps, _dn) … 정본은 uf.md UF-01-02". uf.md:66 표와 18개 접미사가 같다. uf.md 설정 표의 키 접미사도 모두 이 목록에 들어 있다.
- F-046 (C-04) / FIXED / assumptions_and_constraints.md:123 "5772 K 흑체 × 상대 응답 R × 검출기 가중 D … T_ref 흑체(optics.weight_t_ref_k …) × R × D", uf.md:1533과 같다.
- F-047 (C-05) / FIXED(이 범위) / requirements.md:279-280 "∫ R(λ)·η(λ)·L_ap(λ)·λ/(hc) dλ", :285 "검출기 신호는 R과 η(또는 α)를 함께 곱하고", if_list.md IrSpectral l_det "(R·η·λ/(hc) 가중)". uf.md UF-08-01의 광학 방출 항에는 R이 아직 빠져 있다(D2-D-02).
- F-048 (C-06) / FIXED / if_list.md:95 "검사는 모든 프레임의 플랫폼 위치·자세에서 합니다(UF-03-07로 위치 계산)". if_decomposition #4도 적용됐다.
- F-053 (C-11) / FIXED / if_list.md:246 "기본 2¹⁶ 표본 × L", uf.md:1405와 같다.
- F-054 (C-12) / FIXED / if_list.md:247 "1 K 간격, 실행당 1회 … Newton 3회", uf.md:1359-1360과 같다.
- F-055 (C-13, B-06) / PARTIAL / if_list.md IF-04 계약과 if_decomposition UF-04-01·02 줄은 고쳐졌다. 그러나 if_decomposition.md:200·205·569·570·574에 아직 "depth"가 남아 있다(D2-D-03).
- F-056 (C-14, A-20) / FIXED / requirements.md:508 "상반구 Fibonacci 격자 방향 D개(균등 입체각 2π/D) … V = (1/π)·Σ 보임·max(0, n̂·ω)·2π/D", if_list.md:166. 수평 평판은 V = 1, 수직 벽은 V = 0.5가 나와 맞다.
- F-057 (C-15) / FIXED / requirements.md:504 "지면 영역마다 1개 + 배경 1개", if_list far_ground "region_idx → facet", D-IR6, if_decomposition:245.
- F-058 (C-16, B-16) / FIXED / if_list.md:58 "gsd_aim_m: (float64, float64) … 첫 프레임 기준". requirements.md:198 "GSD 두 성분 중 작은 값/(2s)"는 uf.md:20 "min(gsd_aim_m 두 성분)/(2s)"와 같다.
- F-059 (C-17, A-11, B-12) / FIXED / if_list.md:242 "s가 홀수면 s × s 블록 평균, 짝수면 … (s + 1) × (s + 1) 블록의 사다리꼴 가중(끝 ½)", requirements REQ-011, if_decomposition:348. s = 4일 때 1차원 가중은 (½, 1, 1, 1, ½)/4이고, 합이 1이며 중심에 대칭이다.
- F-060 (C-20) / FIXED / if_list.md:246 "j = 0 … L − 1 순서의 고정 누적 루프이고 행렬곱(BLAS)을 쓰지 않습니다", uf.md:1410과 같다.
- F-061 (C-19) / FIXED(REQ 쪽) / requirements.md:502 "thermal.sun_samples_per_facet: 제곱수 ≥ 4(기본 16)", uf.md:23·102와 같다.
- F-062 (A-01) / FIXED / requirements.md:554 "두께 2 m 균질 토양 단일층(… 절점은 층 절점 규칙으로 자동, 약 68개)". 이제 50층 경계 안이다. 절점 수 추정값은 사소하게 어긋난다(D2-D-07).
- F-063 (A-02) / FIXED / requirements.md:22 "{run, scene, platform, sensor, render, atmosphere, solar, thermal(P1), output}". 같은 종류의 누락이 solar.enabled에서 새로 생겼다(D2-D-01).
- F-064 (A-03) / FIXED / assumptions_and_constraints.md:28 "첫 프레임(t = 0) 플랫폼 위치 (−3000, 0, 3000) m ENU", requirements.md:174 "첫 프레임의 응시점 시선 천정각이 45° ± 1e-9°". 첫 프레임은 45.000000°, 경사거리 4242.64 m이고, 둘째 프레임은 45.00016°다(numeric_probe).
- F-065 (A-04, B-03) / FIXED / requirements.md:159 "geometry ∈ {track, fixed}(기본 track)", :586 "12 h면 최소 2160 km"(50 m/s × 43200 s = 2160 km 확인), :594, if_list IF-03, clarification_log Q-06, requirements.md:673이 모두 fixed를 쓴다. uf.md:17·147·677과도 같다.
- F-066 (A-05) / FIXED / requirements.md:509·647, if_list.md:45 "SeedSequence(thermal.sample_seed, spawn_key=(7,))", uf.md:2073과 같다. 지터는 MTF 모델이라 run.seed에 묶이지 않는다.
- F-067 (A-06, B-09) / FIXED / requirements.md:429 "(scene, geometry, render, thermal, atmosphere, radiometry, sensor)", if_list.md:315, uf.md:1824의 7개 모듈이 같다.
- F-068 (A-08) / FIXED / requirements.md:623 "한 변 = 그 센서 응시점 GSD 큰 성분의 3배 … s = 8". 표적 한 변은 SW0·MW0 1.35 m, LW0 4.32 m이다. s = 8에서 Hs·Ws = 2.16e7 ≤ 6e7이라 sample_grid_too_large에 걸리지 않는다(numeric_probe).
- F-069 (A-09) / FIXED / requirements.md:591 "지면 위 열린 수평 평판 하나(평판 V_sky = 1, … 세분 없음) … 지면은 두 실행 모두 같은 고정 온도 영역".
- F-070 (A-10) / FIXED / requirements.md:199, assumptions_and_constraints.md:102, if_list.md:102, uf.md:159가 같은 식 "Hs·Ws = (ny + 2M)s·(nx + 2M)s ≤ 6×10⁷"과 sample_grid_too_large를 쓴다.
- F-071 (A-12) / FIXED / assumptions_and_constraints.md:24 "실제 센서 응답의 끝단(InGaAs 0.9 μm 시작, …)을 받도록 넓혔습니다".
- F-072 (A-13) / FIXED / requirements.md:370 "화소별 시간 표준편차(ddof = 1)의 전 화소 RMS", uf.md:1858과 같다.
- F-073 (A-14) / FIXED / requirements.md:139 "Spencer(1971) 급수 … 남중 시각은 탐색으로", assumptions_and_constraints.md:71, if_decomposition:475, uf.md:1951이 같다. Spencer 적위의 최대 오차 0.0006 rad ≈ 0.034°는 문서의 "약 0.035°"와 맞고, 허용치 0.1°에 여유가 있다.
- F-074 (B-01) / FIXED / requirements.md:400 "irsim 전용 함수가 합니다", if_list.md:291 `write_ir_arrays`, if_decomposition:436, uf.md:1805, D-IR7이 같다.
- F-075 (B-02) / FIXED / if_list.md:57 "IrConfigValue(value, unit, defaulted: bool, source: str | None)", uf.md:62, if_decomposition:21·544가 같다.
- F-076 (B-04) / FIXED / requirements.md:286 "사다리꼴(L = 200)은 SW0 200 K에서 상대 오차 6.8e-4 … Simpson(L = 201)은 … ≤ 3e-7". 재계산하면 사다리꼴은 6.85e-4, Simpson 최대는 2.90e-7(SW0 200 K)이고 Σw = λ_max − λ_min이다. assumptions:98 "17 ~ 4001, 홀수"는 uf.md:118·130과 같다(numeric_probe).
- F-077 (B-05) / FIXED / requirements.md:38 "천정각 89.5°(SENSSET 세 센서 모두 시야 위쪽이 수평선 위)". 4화소 여유를 넣은 위쪽 가장자리 천정각은 SW0·MW0 90.62°, LW0 93.07°이고, 모두 90°를 넘는다(numeric_probe).
- F-078 (B-08) / FIXED / requirements.md:398 "frames[t_utc, pos_m, R_cam2enu, sun], 투영 재현값(aim_point_m, focal_m, pitch_m, nx, ny)", if_list.md:292, uf.md:1758·1924의 키 이름이 같다. 커버리지 검토 :115에 CB-4가 있다.
- F-079 (B-10) / FIXED / if_list.md:60 "clamp_count(cos_theta [N]) → int", :248, uf.md:335·338·1441이 같다.
- F-080 (B-11) / FIXED / if_decomposition.md:45 "[depends on UF-01-01 ~ 06, UF-03-03, UF-03-07]", :95·111, UF-07-03 출력 mat_idx. 설계 메모 N03 참고.
- F-081 (B-13) / FIXED / if_list.md:88 "state_vectors: StateVectors | None", :104 GeometryError, 오류 표 "GeometryError | IF-01(궤적·응시 사전 검사), IF-03".
- F-082 (B-14) / FIXED / requirements.md:510, assumptions_and_constraints.md:109, if_list.md:97·203, uf.md:1031의 식("N_f·J_max·8 B × 8 > 4 GB", "K·N_f·4 B > 1 GB")과 위치("열 면 구성 직후")가 같다. IF-01에는 sample_grid만 남았다.
- F-083 (C-18) / FIXED / if_list.md:60 "분광 격자를 생성 때 묶음. emissivity(cos_theta [N])", SolarSpectrum "e_sun(earth_sun_au)".
- F-084 (C-21) / FIXED(assumptions 쪽) / assumptions_and_constraints.md:123 "optics.weight_t_ref_k", uf.md:1661 "T_ref(= detector.netd_ref_k)".
- F-090 (C-27) / FIXED(REQ 쪽) / requirements.md:167 "기준 위쪽 벡터는 실행 전체에서 하나로 고정합니다", uf.md:602와 같다. if_decomposition.md:142 요약은 옛 표현이다(D2-D-04).
- F-092 (C-29) / FIXED / assumptions_and_constraints.md:90 "ISO 8601 UTC(`Z` 또는 `+00:00`)", uf.md:14·66과 같다.
- F-094 (A-15) / FIXED / assumptions_and_constraints.md:51 "약 4.9e5 e⁻(우물의 82 %)". 재계산하면 태양 천정각 14.46°이고, 설계의 카메라 방정식 π/(1 + 4F²)(uf.md:1513)로 4.90e5 e⁻(81.7 %)다. π/(4F²)로 계산하면 5.20e5가 나온다(numeric_probe).
- F-095 (A-16) / FIXED / assumptions_and_constraints.md:55-58 "북 기준 시계방향 … π/2 − heading … R = Rz(yaw)·Ry(pitch)·Rx(roll)", uf.md:261·678과 같다.
- F-096 (A-18) / PARTIAL / requirements.md:125 "solar.enabled: bool(기본 true)", :252·:289, if_list IF-03, uf.md:701·1310·1758에는 있다. 그러나 uf.md:22 "config 키 정본" 표에 없다(D2-D-01).
- F-097 (A-19) / FIXED / requirements.md:537 "front_bc ∈ {energy_balance(기본), dirichlet(t → K)}", :551·:554, uf.md:1123과 같다.
- F-098 (A-21) / FIXED / requirements.md:706 "시나리오별 기대 목록(시험 고정값으로 적어 둔 …)".
- F-099 (A-22) / FIXED / assumptions_and_constraints.md:127 "P0와 thermal 절 없는 실행에서는 V_sky = 1입니다", D-IR8과 맞다.
- F-100 (B-17) / FIXED / if_list.md:37 "violated_rule을 그대로 옮깁니다 … ProductError → ProductError(path 유지) … IrSimError 기반형(code 유지)".
- F-101 (B-18) / FIXED / if_list.md 공통 규약 "IF-02(소재 분광 표의 λ), IF-03(태양 분광 조도 표), IF-06(대기 표). 산출물에는 분광 배열이 없고".
- F-102 (B-19) / FIXED / if_list.md:95 "UF-03-04(자세)와 UF-03-06(광선)".
- F-103 (B-20) / FIXED(순서 줄) / if_decomposition.md:172 "UF-04-06 → UF-04-07(범위가 렌더 표본점에 의존)". 트리 노드의 의존 표기는 빠졌다(D2-D-05).
- F-104 (B-21) / FIXED / if_decomposition #17 "SUPERSAMPLING_LOW는 UF-08-03, PIXELS_SATURATED는 UF-08-05·06".
- F-105 (B-22) / FIXED / if_list.md:26 "IF-01, IF-02(…), IF-03(…), IF-04(…), IF-05(…), IF-06(…), IF-11(seed)". 괄호 설명은 일부 불완전하다(D2-D-08).
- F-106 (B-23) / FIXED / if_decomposition 범례 "uf.md의 Ownership 값 `guard-rail+chain`은 … 같은 뜻".
- F-107 (B-24) / FIXED / if_list.md IF-10 "planck_band_reference … heat_conduction_reference". if_decomposition:448-488의 UF 이름과 같다.
- F-108 (BU-01) / FIXED / uf_if_coverage_review.md:9 "일회성 셸 명령으로 확인했고, 그 스크립트는 저장하지 않았습니다". 머리말의 건수는 갱신되지 않았다(D2-D-06).
- 범위 밖(수정 위치가 uf.md뿐): F-043, F-049, F-050, F-051, F-052, F-085, F-086, F-087, F-088, F-089, F-091, F-093. 판정하지 않았다.

### 발견

- ID: D2-D-01 / 심각도: MEDIUM (WARN) / CONFIRMED
  위치: rd/ir/uf.md:22 / 인용: "| solar | spectrum{model ∈ {blackbody, table} (blackbody), table_path}, pressure_hpa (1013.25), temp_c (15) |"
  재현: 고침 F-096이 requirements.md:125에 `solar.enabled: bool(기본 true)`를 넣었고, REQ-007 수락(:252)과 REQ-008 수락(:289)이 `solar.enabled = false`를 쓴다. 그런데 uf.md "config 키 정본" 표(구현 정본 schema.py의 근거)의 solar 행에는 enabled가 없다. UF-01-02는 "미등록 키 … ConfigError(… unknown_key)"(uf.md:69)로 거부한다. 따라서 표대로 구현하면 두 수락 시험의 config가 unknown_key로 거부된다. 기대 동작은 키가 받아들여지는 것이다. F-063(render 누락)과 같은 종류이며 이번 고침이 새로 만들었다. (탐침: consistency_probe.py [P1])
  제안: uf.md:22 solar 행에 `enabled (true)`를 넣는다(uf.md 담당 검토자와 공유).

- ID: D2-D-02 / 심각도: MEDIUM (WARN) / CONFIRMED(문서 불일치), 영향 크기 PLAUSIBLE
  위치: rd/ir/uf.md:1513 / 인용: "optics_emission이면 π·(1 − τ_o)·Σ w D B(λ, T_optics)/(1 + 4F²)를 더합니다"
  재현: F-047 고침 뒤 REQ-008(requirements.md:285)은 "검출기 신호는 R과 η(또는 α)를 함께 곱하고"이고, uf.md:1661 UF-08-07의 기준 P(T)는 "(1 − τ_o)·Σ w R α B(λ, T_optics)"로 R을 곱한다. 반면 실제 신호를 만드는 UF-08-01은 광학 방출 항에서 R을 곱하지 않는다. 평탄하지 않은 응답(R < 1인 구간이 있는 response 표)이 들어오면 볼로미터 NETD 기준 P(T)와 실제 e_fp의 광학 방출 성분이 달라진다. SENSSET(평탄 R = 1)에서는 차이가 없다. 계산으로 재현하지는 않았다. (탐침: consistency_probe.py [P2])
  제안: UF-08-01과 UF-08-07 중 하나로 광학 방출 가중(R 포함 여부)을 통일하고, requirements.md:319의 "L_bb(T_optics)" 가중도 함께 명시한다. 이것은 uf.md 담당 범위다.

- ID: D2-D-03 / 심각도: LOW (INFO) / CONFIRMED
  위치: rd/ir/if_decomposition.md:200·205·569·570·574 / 인용: "객체 depth·tri_id", "ShadowMap(axes, origin, texel, depth [Hm,Wm])", "| UF-04-01 | IF-04 | raster_triangles_cpu | tris_proj | depth, tri_id |"
  재현: F-055는 래스터 반환을 "key float32 (q 최대)"로 통일했다. if_decomposition 트리의 UF-04-01·02 줄(#9·#10)만 고쳐졌고, 같은 문서의 UF-04-06·07 입출력과 요약 표에는 "depth"·"tris_proj"가 남아 있다. uf.md:871 ShadowMap은 `key float32 [Hm,Wm]`이다. "depth"라는 이름은 최소 깊이 의미로 읽힐 수 있다. (탐침: consistency_probe.py [P3])
  제안: 다섯 곳을 key·tris로 바꾼다.

- ID: D2-D-04 / 심각도: LOW (INFO) / CONFIRMED
  위치: rd/ir/if_decomposition.md:142 / 인용: "Note: f̂, 기준 위쪽 ẑ(|f̂·ẑ| > 0.99면 비행 방향)"
  재현: F-090 고침으로 REQ-005(requirements.md:167)와 uf.md:602는 "실행 전체에서 하나로 고정, 첫 프레임 비행 방향"이 됐다. 그러나 decomposition 요약은 프레임별 전환으로 읽히는 옛 표현이다. (탐침: consistency_probe.py [P4])
  제안: "실행당 1회 고정(모든 프레임 |f̂·ẑ| ≤ 0.99면 ẑ, 아니면 첫 프레임 비행 방향)"으로 바꾼다.

- ID: D2-D-05 / 심각도: LOW (INFO) / CONFIRMED
  위치: rd/ir/if_decomposition.md:204-205 / 인용: "├── UF-04-07: build_shadow_map" / "Input:  mesh, sun, 범위 상자, texel"
  재현: F-103 고침으로 :172 순서 줄은 "UF-04-06 → UF-04-07(범위가 렌더 표본점에 의존)"이 됐다. 그러나 노드에는 `[depends on UF-04-06]` 표기가 없고, 범위 상자의 출처도 적혀 있지 않다. 의존 그래프를 노드 표기에서 읽는 도구라면 이전 순서를 허용하게 된다. 입력 "sun"도 uf.md:869의 방향 벡터 w로 일반화된 것과 다르다(F-091, uf 담당). (탐침: consistency_probe.py [P7])
  제안: 노드에 `[depends on UF-04-06]`을 달고, 입력을 "w(태양 또는 하늘 방향), bbox_points(UF-04-06 표본점 + 객체)"로 고친다.

- ID: D2-D-06 / 심각도: LOW (INFO) / CONFIRMED
  위치: rd/ir/uf_if_coverage_review.md:7 / 인용: "> - CHAIN BREAK 3건 발견 → 모두 수정"
  재현: §3 표에는 CB-1 ~ CB-4의 4행이 있고(:111-115), :10 개정 문단도 CB-4를 말한다. 그런데 결과 요약은 3건이다. (탐침: consistency_probe.py [P5])
  제안: "4건(CB-4는 감사 후 추가)"으로 고친다.

- ID: D2-D-07 / 심각도: LOW (INFO) / CONFIRMED
  위치: rd/ir/requirements.md:554 / 인용: "절점은 층 절점 규칙으로 자동, 약 68개"
  재현: uf.md:1077 규칙 n = max(3, ⌈두께/Δz_max⌉), Δz_max = 0.25·√(2κ/ω)에 κ = 5e-7, 두께 2 m를 넣으면 Δz_max = 0.029316 m이고 n = ⌈68.22⌉ = 69이다. 절점 69개의 간격 2/68 = 0.02941 m는 Δz_max보다 조금 크다. 규칙이 구간 수와 절점 수를 섞어 쓰고 있다(이 부분은 uf 담당). 문장이 "약"이라 수락 판정에는 영향이 없다. (탐침: numeric_probe.py, numeric_probe.out "F-062")
  제안: "약 69개"로 고치거나 개수를 빼고, uf.md:1077을 "구간 수 ⌈d/Δz_max⌉, 절점 수 = 구간 + 1"로 명확히 한다.

- ID: D2-D-08 / 심각도: LOW (INFO) / CONFIRMED
  위치: rd/ir/if_list.md:26 / 인용: "IF-05(기상 범위)"
  재현: 같은 파일 :203의 IF-05 실패 모드는 thermal_grid_too_large와 thermal_memory_too_large도 ConfigError로 낸다. 오류 표의 괄호 설명이 이 두 규칙을 빠뜨렸다. 발생 IF 목록 자체는 맞다.
  제안: "IF-05(기상 범위·열 격자·열 메모리)"로 고친다.

### 설계 메모 (결함 아님 — 그러나 처분 대상)

- ID: D2-D-N01 / 메모리 상한을 따로따로만 검사한다. 열 상태 ≤ 4 GB + 프레임 온도 ≤ 1 GB(IF-05)와 초표본 격자 ≤ 6×10⁷(SampleField 약 88 B/표본이면 약 5.3 GB, A-10 근거)는 각각 8 GB 아래다. 그러나 둘이 동시에 상한 가까이 있으면 합이 8 GB를 넘을 수 있다. 열 상태 배열을 렌더 전에 풀어 주면 문제가 없으므로, 수명 규칙이 정해지기 전까지는 PLAUSIBLE이다. 근거: requirements.md:510, assumptions_and_constraints.md:102·109. 한계: 실제 메모리 수명은 구현 전이라 확인할 수 없다.
- ID: D2-D-N02 / 경계 표 "초표본 s 1 ~ 16"은 그대로인데, SENSSET 640 × 512(M = 4)에서는 s ≥ 14면 언제나 sample_grid_too_large다(s = 13은 5.69e7, s = 14는 6.60e7, numeric_probe). 이것은 의도된 보호이고(uf.md:159 예시 "640 × 512, s = 16"), 범위 표와 격자 상한이 함께 적용된다는 점을 표가 행으로 보여 준다. 결함은 아니다.
- ID: D2-D-N03 / if_decomposition.md:95 "material index(UF-02-11이 먼저 정한 …)"와 :109 "UF-02-11 [depends on UF-02-01 ~ 10]"은 순환 의존처럼 보인다. 그러나 uf.md:497에서 UF-02-11은 색인을 먼저 정한 뒤 UF-02-08을 부르는 조립 UF(guard-rail+chain)이므로 실제 순환은 아니다. 근거: uf.md:497 "먼저 config(…)에서 쓰인 소재 이름을 모아 등장 순서로 색인을 정하고 … 객체마다 UF-02-01 → 02 → 03 → 08".
- ID: D2-D-N04 / solar.enabled = false에 table 대기를 함께 쓰면, uf.md:1310에 따라 야간 행(θ_s ≥ 90°)이 있어야 하고 하늘·경로 복사도 야간 행 값을 쓴다. REQ-004 문장(requirements.md:125)은 "태양 직달·태양 반사·그림자 항을 끄고"까지만 말하고, 하늘·경로가 야간 값으로 바뀐다는 점은 적지 않았다. 수락 시험(REQ-007·008)은 homogeneous/none 대기라 영향이 없다. table 대기와 함께 쓸 때의 의미를 REQ에 한 줄 적을지 처분이 필요하다.
- ID: D2-D-N05 / `extinction_per_km`의 표 형식 {lambda_um[], value[]}에서 value[]에는 접미사가 없다. 그러나 uf.md:1253 UF-06-03 입력이 "config _per_km에서 ×1e-3 변환"이라고 적어, 변환 책임이 정해져 있다. 결함은 아니다.

### 확인한 것 (문제없음)

- 형식 검사: validate_requirements.py는 PASS(20 REQ), validate_if_design.py는 PASS(11 IF, 86 UF 후보)다.
- fix_diff.md 여섯 파일 치환 97건이 모두 현재 파일에 반영됐다(apply_check.py: 93건 직접 일치, 4건은 뒤 치환으로 대체됐고 최종문이 있음).
- clarification_log.md #1·#2("분광 201점", "24장(geometry = fixed)")가 requirements.md:673과 같다.
- 수식·수치: τ_v 적분식, Simpson 가중 합, 사다리꼴과 Simpson 오차, GEOM-IR0 첫 프레임 45°와 경사거리, 89.5° 시야 위쪽 끝, s = 8 격자 크기와 표적 크기, SW0 4.9e5 e⁻(태양 천정각 14.46°), 12 h × 50 m/s = 2160 km, V_sky 정규화(평판 1, 수직 벽 0.5).
- 교차 키 이름: IrConfigValue, IrFileEntry, write_ir_arrays, w_quad, clamp_count, sample_seed, geometry, R_cam2enu와 투영 재현값, thermal_memory_too_large와 sample_grid_too_large의 식·위치·violated_rule, 7개 import 금지 모듈, 기준 함수 이름, 2¹⁶·1 K·Newton 3회가 requirements, assumptions, if_list, if_decomposition, uf.md 사이에서 같다.
- 오류 규칙: radarsim ConfigError의 violated_rule 이전, ProductError, 기타 RadarSimError 대응이 uf.md:678의 TrajectoryError → GeometryError와 어긋나지 않는다.

### 커버리지

- 읽은 파일: review_docs/261209_1700_ir_fresh_eyes_audit.md §4, review_docs/261209_ir_fresh_eyes_raw/worker_A.md, worker_B.md, worker_C.md(발견 부분), fix_diff.md(여섯 파일 절 전체, uf.md 절은 읽지 않음). rd/ir/requirements.md·assumptions_and_constraints.md·if_list.md·if_decomposition.md·uf_if_coverage_review.md는 해당 구간과 grep으로, clarification_log.md는 grep으로 확인했다. uf.md는 교차 확인 구간만 읽었다(1-24, 60-80, 412-425, 489-505, 1230-1262, 1503-1516, 그 밖 grep).
- 돌린 탐침(모두 C:/Users/user/AppData/Local/Temp/claude/s/644421472886/scratchpad/fixcheck_docs/):
  - apply_check.py: diff 적용 대조
  - numeric_probe.py → numeric_probe.out: Simpson·사다리꼴 대 quad, 절점 수, GEOM-IR0, 89.5° 시야, s·GSD, SW0 신호
  - consistency_probe.py → consistency_probe.out: P1 ~ P7 문서 간 불일치
- 못 본 것:
  - uf.md 단독 수정 12건(F-043 등): 범위 밖이다.
  - Spencer(1971) 원문과 0.035° 수치: 2차 지식으로만 대조했다.
  - D2-D-02의 실제 수치 영향: 평탄하지 않은 응답 표로 계산하지 않았다.
  - problem_statement.md: 범위 밖이라 읽지 않았다.
