### 발견
- ID: A-01 / 축: 오류 / 심각도: WARN
  위치: rd/ir/requirements.md:546 / 인용: "Given 두께 2 m 균질 토양(κ = 5e-7 m²/s, 층 100개)" / REQ-015 수락 시험은 층 100개를 쓰지만, assumptions_and_constraints.md:101 "| 열 층(P1) | 1 ~ 50층"은 50층을 넘으면 ConfigError(out_of_range)로 거부합니다. 수락 시험 입력이 선언된 경계 조건에 걸립니다. / 제안: 층 상한을 올리거나, 시험을 "층 ≤ 50, 층당 절점 N개"처럼 층과 절점을 나눠 다시 쓴다.
  의존: 없음

- ID: A-02 / 축: 오류 / 심각도: WARN
  위치: rd/ir/requirements.md:22 / 인용: "최상위 키는 {run, scene, platform, sensor, atmosphere, solar, thermal(P1), output}" / REQ-006(requirements.md:194 "render.engine: str(기본 builtin), render.shadow_texel_m")이 쓰는 `render` 절이 최상위 키 목록에 없습니다. 그런데 requirements.md:31은 "알 수 없는 키는 오류"라고 하므로 REQ 문서만 따르면 render 설정이 unknown_key로 거부됩니다(uf.md:20에는 render가 있어 하위 문서와도 어긋남). / 제안: REQ-001 최상위 키 목록에 render를 넣는다.
  의존: 없음

- ID: A-03 / 축: 오류 / 심각도: WARN
  위치: rd/ir/requirements.md:173 / 인용: "응시점 시선 천정각이 45° ± 1e-9°이다" / 같은 AC(:171 "프레임 3장(10 Hz)")에서 플랫폼은 100 m/s로 움직이므로(assumptions_and_constraints.md:26) 프레임마다 10 m 이동합니다. 따라서 응시점 시선 천정각은 한 시각에서만 45°입니다. 독립 계산으로 보면 다음 프레임에서 바뀌는 양은 진행 방향 배치일 때 약 0.095°, 측방 배치일 때 약 1.6e-4°이고, 둘 다 1e-9°보다 훨씬 큽니다. GEOM-IR0(assumptions_and_constraints.md:27)도 시작 위치나 응시 방향(전방/측방)과 45°가 성립하는 시각을 정하지 않습니다. / 제안: GEOM-IR0에 시작 위치와 기준 시각을 넣고, 45° 판정은 그 기준 프레임에만 건다.
  의존: 없음

- ID: A-04 / 축: 오류 / 심각도: WARN
  위치: rd/ir/requirements.md:586 / 인용: "Given 정오와 자정 두 시각의 times_utc, 흑색 도장 금속판과 토양 지면," / if_list.md:141 "times_utc가 주어지면 플랫폼 시각은 첫 times_utc를 기준으로 상대 초입니다"와 경계 조건 "속도 50 ~ 300 m/s"(assumptions_and_constraints.md:86)를 함께 적용하면, 12 h 뒤 플랫폼은 최소 약 2160 km 떨어져 있습니다. 그러면 응시·시야 조건(view_above_horizon)과 궤적 범위가 깨지므로 일주기 영상열 AC를 정의된 기하로 실행할 수 없습니다. / 제안: times_utc 영상열에서는 프레임마다 같은 플랫폼 기하를 재사용(시각별 재배치)하는 규칙을 REQ-016에 명시한다.
  의존: 없음

- ID: A-05 / 축: 오류 / 심각도: WARN
  위치: rd/ir/requirements.md:648 / 인용: "잡음 패턴이 다르고(상관 계수 < 0.05), signal_ideal은 비트 동일하다." / P1에서 lit_fraction은 표본점으로 구하고(:502 "면 위 표본점(층화 표본, seed 고정)"), 그 표본점은 run.seed에서 뽑습니다(if_list.md:45 "열 면 표본점은 `SeedSequence(run.seed, spawn_key=(7,))`에서 뽑습니다"). 그래서 seed가 다르면 열 모델 온도와 signal_ideal이 달라지고, P1 config에서는 이 AC가 성립하지 않습니다. / 제안: AC를 P0로 한정하거나, 열 표본점 seed를 run.seed와 분리된 고정값으로 정한다.
  의존: 없음

- ID: A-06 / 축: 오류 / 심각도: WARN
  위치: rd/ir/requirements.md:422 / 인용: "평가 모듈은 irsim 사슬 모듈(scene, render, radiometry, sensor)을 import하지 않습니다." / IF-10(if_list.md:306)은 금지 집합을 "irsim.scene·render·thermal·atmosphere·radiometry·sensor"로 정의합니다. REQ-012의 AC(:431)는 4개만 검사하므로, 열 해석해 기준(heat_conduction_ref)의 독립성이 REQ 수준에서 보장되지 않습니다. / 제안: REQ-012 제약과 AC의 금지 모듈에 thermal·atmosphere를 넣는다.
  의존: 없음

- ID: A-07 / 축: 오류 / 심각도: WARN
  위치: rd/ir/requirements.md:240 / 인용: "시선 경로 길이 R_v = h_sensor / cos θ_v이고, τ_v = exp(−β·R_v)" / homogeneous 모델에서 시선 경로는 센서 고도 전체를 균일 β로 보고, 태양 경로는 등가 두께 H_s를 씁니다(:241 "τ_s = exp(−β·H_s / cos θ_s)", 기본 2000 m, :233). 기준 고도 3000 m에서는 지면→센서 수직 광학 깊이(β·3000)가 대기 전층 광학 깊이(β·2000)보다 커져 물리적으로 모순입니다. / 제안: 시선 경로를 β·H_s·(1 − e^{−h/H_s})/cos θ_v처럼 같은 층 모델로 통일하거나, 두 경로가 다른 근거를 기록한다.
  의존: 없음

- ID: A-08 / 축: 오류 / 심각도: WARN
  위치: rd/ir/requirements.md:615 / 인용: "Given 지면 위 점표적 9개(30 K 더 뜨거운 0.2 m 정사각, 영상 전역에 분포)" / LW0(피치 12 μm, f 50 mm)는 GEOM-IR0에서 응시점 GSD가 약 1.02 × 1.44 m이고, 기본 s = 4의 초표본 간격은 약 0.25 × 0.36 m로 표적(0.2 m)보다 큽니다. 점 표본화(:199)에서는 표적이 표본 0~1개에만 걸리므로, :617 "≤ 0.1 화소"의 질량 중심 정확도를 보장할 수 없습니다(누락 또는 1/s 화소 양자화). / 제안: 표적 크기를 센서별 GSD에 맞추거나(예: ≥ 수 초표본) s를 AC에 명시한다.
  의존: 없음

- ID: A-09 / 축: 모호함 / 심각도: WARN
  위치: rd/ir/requirements.md:583 / 인용: "Given 열 모델로 구한 면 온도를 temperature_map으로 넘긴 P0 실행" / temperature_map은 객체 면 전용이고 길이가 "삼각분할 전 면 수"(:65)입니다. 반면 P1 열 면에는 세분된 삼각형(:497, max_facet_m)과 지면 격자 셀이 있어 P0 입력으로 표현할 수 없습니다(P0 지면은 영역 상수 온도, :57). 따라서 "상대 ≤ 1e-9" 비교를 어떻게 구성하는지 정의되지 않았습니다. / 제안: 비교 대상을 세분 없는 객체 면으로 한정하고 지면 온도 처리 방식을 AC에 명시한다.
  의존: 없음

- ID: A-10 / 축: 억지 / 심각도: WARN
  위치: rd/ir/assumptions_and_constraints.md:60 / 인용: "호스트 피크 메모리 ≤ 8 GB" / 경계 조건은 "| 초표본 s | 1 ~ 16(기본 4) |"(:95)와 "nx, ny ∈ [16, 4096]"(:93)을 허용합니다. 그런데 REQ-006 SampleField(필드 약 88 B/표본)와 REQ-009의 전체 초표본 격자 FFT는 640 × 512, s = 16에서 표본이 약 8.6e7개입니다. 이 경우 SampleField만 약 7.6 GB로 8 GB 제약과 충돌하고, 이를 거부하는 메모리 추정 실패 모드도 없습니다. / 제안: Hs·Ws 상한이나 메모리 추정 검사(ConfigError)를 경계 조건에 넣는다.
  의존: 없음

- ID: A-11 / 축: 오류 / 심각도: WARN
  위치: rd/ir/requirements.md:199 / 인용: "초표본 위치는 화소 중심을 포함하는 격자 (col + m/s)·p입니다(m 정수)." / 짝수 s에서는 화소 안 s × s 표본이 중심에 대해 비대칭입니다(예: s = 4이면 −0.5, −0.25, 0, +0.25 화소; if_list.md:66 "중심 표본은 [(r + M)s + ⌊s/2⌋, …]"). 그래서 radiance_ap "화소 평균 L_ap_band"(:389, if_list.md:235)는 dn·진실 레이어 대비 1/(2s) 화소(s = 4에서 0.125 화소) 치우칩니다. / 제안: 화소 평균 블록을 경계 표본 반가중(사다리꼴)이나 대칭 창으로 정의한다.
  의존: 없음

- ID: A-12 / 축: 억지 / 심각도: WARN
  위치: rd/ir/assumptions_and_constraints.md:19 / 인용: "| SW | 0.9 ~ 2.5 μm |" / 사용자 답 Q-02(clarification_log.md:10 "SWIR(1–2.5 μm), MWIR(3–5 μm), LWIR(8–12 μm) 모두")보다 BANDS가 넓습니다(MW 3.0~5.5, LW 7.0~14.0 :20-21). 넓힌 근거가 기록되어 있지 않고, SW0 응답(0.9–1.7 μm)도 사용자 정의 SWIR 밖에서 시작합니다. / 제안: 범위 확장의 근거를 기록하거나 사용자 확인 항목(Q)으로 올린다.
  의존: 없음

- ID: A-13 / 축: 모호함 / 심각도: WARN
  위치: rd/ir/requirements.md:363 / 인용: "화소별 시간 표준편차를 DN → 전자로 환산하고, 같은 장면 301 K 실행과의 평균 차로 나누어 시간 NETD를 측정하면," / 화소별 값을 어떻게 집계하는지(화소 평균, 중앙값, 화소별 판정)가 정의되지 않았습니다. 프레임 64장(:362)으로는 화소별 표준편차 추정의 상대 오차가 약 1/√(2·63) ≈ 9 %여서 화소별 판정이면 ±5 %를 통계적으로 맞출 수 없습니다. / 제안: "전 화소 분산 평균의 제곱근" 같은 집계 방식을 AC에 명시한다.
  의존: 없음

- ID: A-14 / 축: 모호함 / 심각도: WARN
  위치: rd/ir/requirements.md:138 / 인용: "|위도 − 적위| 기준값 대비 ≤ 0.05°이다(적위는 같은 날 독립 근사식, 굴절 끈 상태로 비교)." / 기준(oracle)인 "독립 근사식"이 무엇인지, 그 정확도가 얼마인지 정의되지 않았습니다. 허용치 0.05°는 근사식 자체 오차와 같은 크기일 수 있어 판정 결과가 식 선택에 따라 달라집니다. / 제안: 적위 기준식과 그 출처·오차 한계를 명시한다.
  의존: 없음

- ID: A-15 / 축: 오류 / 심각도: INFO
  위치: rd/ir/assumptions_and_constraints.md:49 / 인용: "SW0에서 태양을 받는 반사율 0.3 면의 신호는 약 4e5 e⁻(우물의 67 %)입니다." / GEOM-IR0 시각·위치(태양 천정각 약 14.5°, d ≈ 1.016 AU, 대기 none)와 SENSSET SW0 값으로 독립 계산하면 약 4.9e5 e⁻(우물의 82 %)이 나와 표시값과 약 22 % 다릅니다. 계산 조건(천정각, 대기)이 적혀 있지 않습니다. 같은 방식으로 계산한 MW0 값 3.5e5 e⁻(:48)는 일치합니다. / 제안: 점검값의 계산 조건을 기록하거나 값을 고친다.
  의존: 없음

- ID: A-16 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/requirements.md:157 / 인용: "platform: {start_position_m float[3], speed_mps, heading_deg}" / REQ와 A&C 어디에도 heading_deg의 기준축·방향 규약이 없고, yaw_deg(:56 "yaw_deg, pitch_deg, roll_deg: float(기본 0, ZYX 내재 회전)")의 부호 규약도 없습니다. 재사용하는 radarsim.trajectory.straight_line_trajectory는 x축 기준 반시계(u = (cos h, sin h, 0))입니다. 하위 문서 uf.md:259·673에서는 정했지만 REQ의 AC(yaw 30°, "북향")가 그 규약에 의존합니다. / 제안: REQ-002·REQ-005 또는 A&C 좌표계 절에 각도 규약을 명시한다.
  의존: 없음

- ID: A-17 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/requirements.md:22 / 인용: "키마다 단위가 이름에 붙습니다(_m, _mm, _um, _deg, _k, _s, _hz, _mps)." / 같은 문서의 키 가운데 접미사 목록에 없는 단위가 있습니다(pressure_hpa·temp_c(:123, 섭씨), netd_mk(:344), jitter_urad(:306), spinup_h(:527), extinction_per_km(:233)). 특히 temp_c는 "온도 K" 원칙과 다른 섭씨입니다. / 제안: 접미사 목록을 실제 키 집합에 맞춰 넓히거나 키 이름을 통일한다.
  의존: 없음

- ID: A-18 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/requirements.md:246 / 인용: "시선 천정각 0°·45°·60°, 태양 끔" / "태양 끔"(:282에도 있음)을 지정하는 config 키가 REQ-001·REQ-004에 정의되어 있지 않습니다. 미등록 키는 오류이므로(:31) 시험 설정을 어떻게 구성하는지 모호합니다. / 제안: solar 절에 끄기 키를 정의하거나, 시험에서 "태양 고도 ≤ 0인 시각"처럼 구성 방법을 명시한다.
  의존: 없음

- ID: A-19 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/requirements.md:543 / 인용: "앞면 고정 온도 350 K·뒷면 고정 300 K" / 입력 계약(:528-529)에는 뒷면 fixed_temp만 있고, 앞면은 표면 에너지 수지이거나 "풀지 않는" 고정 온도 부품뿐입니다. 그래서 앞면 디리클레·정현 강제(:546) 경계를 주는 경로가 정의되지 않았습니다. / 제안: 전도 해석해 시험용 앞면 경계 유형을 UF 수준 입력으로 명시한다.
  의존: 없음

- ID: A-20 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/requirements.md:501 / 인용: "V_sky는 코사인 가중 반구 방향 집합에 대한 정사영 가림 판정으로 구합니다." / 방향 집합을 무작위로 만드는지 결정적으로 만드는지 정하지 않았습니다. 무작위 1024개이면 표준편차가 √(0.25/1024) ≈ 0.016으로 AC 허용치 ±0.01(:507)을 넘습니다. 하위 uf.md:939는 균등 입체각 Fibonacci 격자로 정해 "코사인 가중"이라는 표현과도 어긋납니다. / 제안: 방향 집합 생성법과 가중 방식을 REQ에 명시한다.
  의존: 없음

- ID: A-21 / 축: 억지 / 심각도: INFO
  위치: rd/ir/requirements.md:697 / 인용: "model_assumptions가 각 실행에서 실제로 호출된 모듈 집합과 정확히 같고" / "실제로 호출된 모듈 집합"을 독립적으로 정하는 기준이 없습니다. 비교 대상이 같은 trace에서 나오면 자기 참조 판정이 됩니다. / 제안: 시나리오별 기대 모듈 목록을 시험 고정값으로 명시한다.
  의존: 없음

- ID: A-22 / 축: 오류 / 심각도: INFO
  위치: rd/ir/assumptions_and_constraints.md:119 / 인용: "반사된 하늘 복사는 ρ_DHR(θ_r) · L_sky · V_sky입니다." / A12는 V_sky를 포함하지만, P0 식(requirements.md:276)은 A12를 근거로 들면서 V_sky 없이 "ρ_DHR/π·(… + E_sky)"를 씁니다(P0에는 V_sky가 없음). / 제안: A12에 "P0에서 V_sky = 1"을 명시한다.
  의존: 없음

### UNVERIFIABLE
- ID: AU-01 / 위치: rd/ir/requirements.md:133 ("보고값 천정각 50.11162°, 방위각 194.34024°; 값은 원문 대조 후 확정") / NREL/TP-560-34302 Table A4.1·A5.1 원문이 필요합니다. 웹 검색으로 보고서의 실재는 확인했습니다(https://midcdmz.nrel.gov/spa, https://research-hub.nrel.gov/en/publications/solar-position-algorithm-for-solar-radiation-applications-2/). 그러나 nrel.gov PDF는 접속이 실패했고 미러 PDF는 텍스트 추출 도구(pypdf, poppler)가 없어 수치를 대조하지 못했습니다.
- ID: AU-02 / 위치: rd/ir/assumptions_and_constraints.md:121 ("a = 5.7, b = 3.8 W/(m²·K)입니다(McAdams형, 출처 대조 필요)") / McAdams 원전(Heat Transmission)이나 인용 교과서 원문이 필요합니다. 문서도 출처 대조 필요로 표시했습니다.
- ID: AU-03 / 위치: rd/ir/assumptions_and_constraints.md:118 ("SW 대역에서 흑체 근사의 차이는 수 % ~ 10 %로 추정합니다") / ASTM E-490 등 실측 태양 스펙트럼 표와의 대역 적분 비교 자료가 필요합니다.

### 감사 커버리지
- 읽은 파일: rd/ir/problem_statement.md(전체), rd/ir/clarification_log.md(전체), rd/ir/assumptions_and_constraints.md(전체), rd/ir/requirements.md(전체 1–705행), rd/ir/if_list.md(전체, 교차 확인), PROJECT_RULES.md(관련 행 grep).
- 참조 실재 확인: review_docs/261208_ir_sensor_sim_feasibility_review.md(§3.3 있음), evidence_pack/p1_scattering/regression_check.py, src/radarsim/calibration/geodesy.py, src/radarsim/trace.py, radarsim의 load_config_source·straight_line_trajectory·check_state_vectors·hermite_interpolate·write_arrays·sha256_file·select_backend·traced·trace_context·EnuFrame·BackendHandle·ConfigValue·ConfigError·TrajectoryError·BackendError(모두 있음). RADAR rd/requirements.md REQ-025·REQ-026, rd/if_list.md IF-08, rd/ir/uf.md UF-02-01·UF-03-04도 있습니다. data/materials/ 디렉터리는 아직 없습니다(기본 경로, 구현 전이라 결함으로 보지 않음).
- 웹 대조(일치): Michalsky 1988, Solar Energy 40(3):227–235(https://scilit.com/publications/6ecc862534d5e80196db6ed0119c9fa6). Swinbank 1963, QJRMS 89:339–348, 5.31e-13·T⁶ W/m²(https://zendy.io/title/10.1002/qj.49708938105, https://repository.rothamsted.ac.uk/id/eprint/23729).
- 독립 수치 계산(일치): σT_sun⁴(R_sun/AU)² = 1361.16 W/m², 경사거리 4243 m, MW0 300 K 신호 3.48e5 e⁻(5.0 %), 협곡 1/√5 = 0.447, 감쇠 깊이 d = 0.117 m, 평형 온도 348.18 K, n = 1.5 수직 반사율 0.04.
- 교차 확인 중 부분적으로만 본 파일: rd/ir/uf.md(grep으로 해당 행만 확인). 매니페스트 밖이라 결함 판정에는 쓰지 않았습니다.
- 못 읽은 파일: NREL SPA 보고서 원문(PDF 텍스트 추출 불가, AU-01).
