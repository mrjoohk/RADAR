# Assumptions and Constraints — P2 (시스템·플랫폼 충실도와 운용 모드)

> P0 가정·제약(`rd/assumptions_and_constraints.md`)과 P1 추가(`rd/assumptions_and_constraints_p1.md`)는 그대로 적용합니다. 이 파일은 P2에서 더하는 항목만 둡니다.

# P2-1 — 지구 곡률, 항공기 기동·난류 궤적, 자세와 안테나 지향 (2026-12-18)

> 근거: `rd/problem_statement.md`의 P2-1 절, `rd/clarification_log.md` Q-56 ~ Q-59, `review_docs/261128_sar_reference_review.md` §5.2 P2-1(L-06, L-07), PROJECT_RULES의 D-E.
> 기호:
> - E = 장면 ENU 좌표(frame의 lat0, lon0, h0에 접함, 지금과 같음).
> - 측지 좌표(φ, λ, h)는 WGS84 위도·경도·타원체 높이입니다.
> - NED(a) = 항공기 위치의 측지 북·동·아래 좌표입니다.
> - 기체 좌표 b: x = 기수, y = 오른쪽 날개, z = 아래.
> - 자세는 ZYX 오일러 각(요 ψ, 피치 θ_p, 롤 φ_r)이고 C_b^n = R_z(ψ) R_y(θ_p) R_x(φ_r)입니다.
> - χ = 대지 항적각(북에서 시계 방향), V_a = 대기 속도, V_g = 대지 속도, W = 바람, β_c = 크랩 각(기수 방향과 대지 항적의 차).
> - L = radar.look_angle_deg(기체 아래축에서 잰 장착 시선각), s_m = 장착 스퀸트(기수 쪽 +), σ = +1(right) / −1(left).
> - Ω = 공간 주파수(rad/m), ω = 시간 각주파수, ω = Ω V_a.
> 출처: Dryden 돌풍 스펙트럼은 MIL-F-8785C(1980)의 길이 규약(L_u = L_v = L_w, 2000 ft 위 1750 ft = 533.4 m)으로 쓴 형식입니다. MIL-HDBK-1797(MIL-STD-1797A) 형식은 L_u = 2L_v = 2L_w이고, 그 Φ_v,w(2L_v/π · (1 + 12(L_vΩ)²)/(1 + 4(L_vΩ)²)²)에 L = 2L_v를 넣으면 아래 식과 같습니다. 1797의 L_v(875 ft)를 아래 식에 그대로 넣으면 안 됩니다. 2차 출처 대조(2026-12-18): Wikipedia "Dryden Wind Turbulence Model"(MIL-STD-1797A 식), MathWorks Dryden 블록 설명, NASA NTRS 20190000875. 원문 대조(2026-12-19, 사용자 승인으로 공개본을 받아 읽음): MIL-F-8785C 3.7.1.2(Dryden 식), 3.7.2·3.7.2.1(2000 ft 위 등방, L = 1750 ft), 3.7.4.1(Ω는 rad/ft 공간 주파수)과 아래 식·L이 일치합니다(`evidence_pack/p2_platform/dryden_source/dryden_source_check_20261219.md`). MIL-HDBK-1797은 공개 여부를 확인하지 못해 읽지 않았고, 위 1797 형식 설명은 2차 출처로만 남습니다. 측지 변환은 지금 코드(`calibration/geodesy.py`, WGS84)를 씁니다.

## Constraints

- **좌표:** 신호·결상 계산은 장면 ENU 직교 좌표에서 합니다. 측지·ECEF 입력과 타원체 지면은 정확한 측지 ↔ ECEF ↔ ENU 변환으로 옮깁니다(Q-59). 근사식(d²/2R 등)은 쓰지 않습니다.
- **Regression:** 새 키를 쓰지 않은 config는 P1-5 구현과 raw·SLC·σ⁰가 비트 동일해야 합니다. 새 키는 플랫폼 측지·자세·비행 계획·바람·난류, 안테나 장착, earth_curvature입니다. 판정 기준은 다음 해시이고, P2-1 코드 변경 전에 기록합니다.
  - P1-5 회귀 기준 16종과 GEOREG0(max_order 1)
  - FOREST0, WATER0
  - REQ-013 외부 곡선 궤적 장면(`tests/e2e/test_curved_trajectory_focus_e2e.py`의 config)과 REQ-015 부개구 장면(`tests/integration/test_subaperture_decorrelation_integration.py`의 config). P2-1이 바꾸는 외부 npz 경로와 처리 개구 경로를 지나는 기존 장면입니다
- **자세 기준(Q-57):** 자세는 항공기 위치의 NED(a) 기준입니다. 펄스 k의 안테나 시선 방향은 d_E = R_{E←ECEF} · R_{ECEF←NED(a_k)} · C_b^n(k) · b_b입니다.
  - 기체 좌표의 시선 단위 벡터는 b_b = (sin s_m, σ cos s_m sin L, cos s_m cos L)입니다.
  - 안테나 길이 방향 a_b = ∂b_b/∂s_m, 높이 방향 e_b = b_b × a_b입니다. A9의 u_el = u_bore × u_along과 같은 규약이라 look_side에 따라 e의 위·아래가 바뀌지만, sinc² 패턴은 v의 부호와 무관합니다.
  - 패턴은 지금의 분리형 sinc입니다. 방향 코사인 u = d·a, v = d·e로 G = G0 sinc²(L_a u/λ) sinc²(H_a v/λ)입니다(REQ-003).
- **안정화(Q-57):** attitude.antenna = stabilized이면 C_b^n 대신 R_z(ψ)를 씁니다. 롤·피치는 완전히 보상되고, 요(크랩·요 섭동)는 빔을 그대로 움직입니다.
- **자세 모드:** platform.attitude.antenna ∈ {velocity, body_fixed, stabilized}이고 기본은 velocity입니다.
  - velocity는 지금의 A9 좌표계를 그대로 씁니다. 외부 자세 열이나 flight_plan의 자세가 있어도 지향에는 쓰지 않고 기록만 합니다.
  - body_fixed·stabilized는 자세 출처(외부 자세 열 또는 flight_plan)가 있어야 합니다.
  - 연속성: body_fixed에 롤 = 피치 = 0, 요 = 속도 방향, s_m = 0을 주면, 안테나 좌표계는 A9 식의 연직축을 항공기 위치의 타원체 법선(NED(a)의 위쪽)으로 바꾼 좌표계와 1e-12 rad 안에서 같습니다.
  - A9는 frame의 ENU 연직축을 쓰므로, 위 좌표계와 A9 자체는 frame 원점에서의 수평 거리 / R만큼 다릅니다(5 km에서 약 7.9e-4 rad). 이 차는 곡률을 넣은 결과이고 결함이 아닙니다.
- **외부 상태 벡터(REQ-050):** 지금의 npz(t_s, pos_m, vel_mps, ENU)는 그대로 둡니다. 선택 필드는 다음과 같습니다.
  - frame ∈ {enu, ecef, geodetic}
  - ecef: pos_m, vel_mps가 ECEF
  - geodetic: lat_deg, lon_deg, h_m, vel_ned_mps(NED(a))
  - 자세 열 roll_deg, pitch_deg, yaw_deg(NED(a), t_s와 같은 시각)
  - 위치·속도는 E로 옮긴 뒤 지금의 3차 Hermite 보간을 씁니다. 자세는 단위 사원수의 구면 선형 보간(SLERP)입니다.
  - 속도·고도 검사는 E로 옮긴 뒤 지금처럼 ENU 속도와 ENU z로 합니다. 그래서 입력 형식과 무관하게 판정이 같고, P1-5 회귀 장면의 판정도 그대로입니다. 고도 범위는 타당성 확인용이고 타원체 높이가 아닙니다. frame에서 수평 50 km 떨어진 곳은 접평면이 타원체보다 약 196 m 높아, 하한 500 m는 그곳에서 타원체 높이 약 700 m에 해당합니다(감사 2026-12-19).
- **비행 계획(REQ-051):** platform.mode = flight_plan입니다. 시작점(측지 또는 E), 초기 항적각 χ0, V_a, 바람(W, 불어오는 방향)과 구간 목록(level, turn, climb)으로 궤적을 만듭니다.
  - 속도는 모두 비행 높이에서 잰 항공기 위치의 3차원 속도입니다(발밑점 속도가 아님). V_a는 대기 기준, V_g는 대지 기준입니다.
  - level: 일정 타원체 높이에서 타원체 측지선을 따릅니다. 측지선의 방위각은 진행하면서 바뀝니다. 바람은 북 기준 방향이 고정입니다. 그래서 표본마다 그 시각 항적 기준 성분 W_⊥(t), W_∥(t)로 크랩 sin β_c(t) = W_⊥(t)/(V_a cos γ)를 잡아 측지선을 지키고, V_g(t) = V_a cos γ cos β_c(t) + W_∥(t)입니다(level은 γ = 0, 감사 2026-12-19).
  - turn: 대기 기준 정상 선회입니다. 경사각 φ_c이고, 선회율은 측지선에 대한 진행 방향 변화율 ψ̇ = g tan φ_c / V_a입니다(지역 북 기준 방위의 변화율이 아님). 무풍 반경은 비행 높이에서 V_a² / (g tan φ_c)입니다. 진입·이탈은 일정 롤 속도(기본 10°/s)로 합니다. 구간 시간은 진입(φ_c / 롤 속도) + 정상 + 이탈(진입과 같은 시간)이고 모두 duration_s 안에 들어갑니다. 판정 창은 진입 끝 ~ 이탈 시작입니다.
  - climb: 경로각을 일정 피치율(기본 1°/s)로 0에서 γ로 올립니다. 정상 구간에서는 타원체 높이 변화율 V_a sin γ, 수평 대기 속도 V_a cos γ로 납니다. 끝에서 같은 피치율로 0으로 돌아옵니다. 진입·이탈은 duration_s 안이고, 판정 창은 진입 끝 ~ 이탈 시작입니다.
  - 공칭 자세는 요 = 대기 속도 방향, 피치 = 그 시각의 경로각, 롤 = 그 시각의 경사각입니다(받음각·옆미끄럼 없음, P2-A2).
  - 생성 표본율은 50 ~ 1000 Hz(기본 100 Hz)입니다. 구간 경계에서 위치·속도는 연속입니다.
  - 기록(사용자 결정 2026-12-18): 펄스별 자세는 선택 산출물 platform_attitude, flight_plan의 생성 표본율 연속 궤적(공칭 위치, 난류 위치 편차, 자세 섭동 성분 포함)은 선택 산출물 platform_flight입니다. 산출물의 요는 연속값입니다. 기준은 궤적 출처(비행 계획의 첫 생성 표본, 외부 npz의 첫 표본)의 요를 [0, 360)에 두는 360° 배수 하나이고, platform_attitude와 platform_flight가 같은 배수를 씁니다(UF 설계 2026-12-18). 그 뒤는 인접 값의 차가 (−180°, 180°]가 되게 펼칩니다(360°를 지나도 튀지 않음). P2-5(항법 오차·MoCo)가 공칭과 난류 성분을 나눠 쓸 수 있게 하려는 것입니다.
  - 각도 기준이 둘입니다. 비행 계획의 χ·풍향은 항공 관례(북에서 시계 방향)이고, straight_line의 platform.heading_deg는 지금처럼 동쪽에서 반시계 방향입니다.
  - 시간 원점은 비행 계획의 시작(t = 0)입니다. flight_plan 모드에서는 platform.position_m·speed_mps·heading_deg를 쓰지 않으며, 주면 ConfigError(conflicting_fields)입니다. 관측 쪽·수신창·펄스 수 검사는 생성한 궤적으로 합니다.
- **난류(REQ-052, Q-58):** flight_plan의 선택 블록입니다. 축(대기 속도 앞 = 공칭 기수 방향의 수평 단위, 오른쪽, 아래)마다 돌풍 속도 w_g가 Dryden 공간 스펙트럼을 따릅니다. 항공기가 얼어붙은 장을 대기 속도로 지나므로(ω = ΩV_a) 세로(u) 축은 대기 속도 방향입니다(크랩이 있으면 대지 항적과 다름, 감사 2026-12-19). 위치 편차 δp도 같은 축으로 적습니다. 세 축은 서로 독립입니다.
  - Φ_u(Ω) = σ_u² (2L_u/π) / (1 + (L_u Ω)²)
  - Φ_v,w(Ω) = σ² (L/π) (1 + 3(LΩ)²) / (1 + (LΩ)²)²(한쪽 스펙트럼, ∫₀^∞ Φ dΩ = σ²)
  - 항공기 응답은 시정수 T_r의 1차 저역 통과입니다. 자동조종의 경로 유지는 시정수 T_ap의 1차 복원입니다. 그래서 위치 편차는 δṗ = H_r * w_g − δp / T_ap(H_r = 1/(1 + T_r s))입니다.
  - 위치 편차의 해석 스펙트럼은 S_δp(ω) = S_w(ω) / ((1 + ω²T_r²)(ω² + T_ap⁻²))입니다. 시간 스펙트럼은 S_w(ω) = Φ(ω/V_a)/V_a입니다(rad/s 당 한쪽). 수락 판정은 Hz 당 한쪽 PSD S(f) = 2π·S(ω = 2πf)로 Welch 추정과 비교합니다(감사 2026-12-19).
  - 자세 섭동은 축마다 1차 Gauss-Markov(표준편차 σ_att, 시정수 τ_att)이고 공칭 자세에 더합니다.
  - 연속계는 정확한 이산화(행렬 지수와 Van Loan 공분산)로 표본화합니다. 난수는 run.seed에서 갈라진 새 난류 전용 스트림(IF-09)에서 뽑습니다. 그래서 장면 seed를 공유하는 반복 촬영 쌍(Q-16)도 난류 실현은 서로 다릅니다.
- **처리 개구와 펄스 범위(REQ-053):** 아래 규칙은 flight_plan 모드이거나 attitude.antenna ≠ velocity일 때만 씁니다. 그 밖(straight_line, external + velocity)은 지금의 펄스별 u_along 경로와 지금의 펄스 기본값(표적 방위 범위 + r_center·Ψ, t = 0 중심) 그대로입니다.
  - 기준 방향 u_ref는 실행 전체 펄스의 수평 속도 방향 평균(단위 벡터)입니다. 개구 각도 ψ는 u_ref에 수직인 면에서 잰 사각입니다. 그래서 난류의 펄스별 속도 흔들림이 개구 범위를 흔들지 않습니다.
  - 빔 중심 통과 펄스 k_c는 화소마다 방위 방향 코사인 |u_k| = |d̂_k(화소)·a_k|가 가장 작은 펄스입니다(같으면 앞 펄스). 그 펄스에서 화소로 가는 시선 d̂_{k_c}(안테나 보어사이트 d가 아님)가 u_ref에 수직인 면과 이루는 사각 ψ_c(u가 k_c와 이웃 펄스 사이에서 부호를 바꾸면 u = 0으로 선형 보간한 값, UF 설계 2026-12-18)를 처리 개구의 중심으로 둡니다. 자세를 써도 u가 여러 번 0을 지나는 경우가 있어, 통과가 아니라 최소로 정합니다.
  - 펄스 기본값(flight_plan만, IF 설계 P21-D5): platform.t0_s·n_pulses를 주지 않으면, 격자 네 모서리·중심과 점 표적마다 빔 중심 처리 개구 [ψ_c − Ψ/2, ψ_c + Ψ/2]를 지나는 시간 구간을 구해 그 합집합을 덮습니다(양 끝 여유 max(1 펄스, 0.01·Ψ)). 하나만 주면 나머지를 같은 규칙으로 정합니다(감사 2026-12-19). external은 자세 지향을 써도 지금 기본값(t = 0 중심)입니다. IF-01은 API로 받은 상태 벡터를 보지 못하므로, 같은 npz를 파일과 API로 줄 때 결과가 같도록 external의 규칙을 하나로 둡니다.
  - 개구 잘림 경고(사용자 결정 2026-12-18): 이 절의 규칙을 쓰는 실행에서, 화소의 처리 개구 [ψ_c − Ψ/2, ψ_c + Ψ/2]가 펄스 범위(첫·끝 펄스의 ψ 사이)에 다 들지 않으면 경고 APERTURE_TRUNCATED를 남깁니다. detail에는 덮이지 않은 화소 비율과 최소 덮임 비율(덮인 각 / Ψ)을 적습니다. 결상은 그대로 계속합니다. 외부 궤적의 시간 원점을 잘못 맞추거나, 요 흔들림으로 화소마다 빔 통과 시각이 달라질 때 이를 알리려는 것입니다.
  - IF-06 보정(K_cal의 이득과 창)도 같은 안테나 좌표계와 처리 개구를 씁니다.
  - 부개구(processing.subaperture)는 자세 지향에서도 씁니다. 부개구 중심 center_deg는 화소별 ψ_c 기준 상대값이고, outside_beam·outside_processed_aperture 검사도 빔 중심 기준입니다(식은 같음). 자세 지향이 아니면 지금처럼 ψ = 0 기준입니다(2026-12-18 사용자 결정).
  - attitude.antenna ≠ velocity와 truth_maps 산출물을 함께 쓰면 ConfigError(conflicting_fields)입니다. 정답 지도는 영 도플러 기하(P1-A35)라 스퀸트가 있으면 높은 점의 위치가 어긋납니다(30 m 건물, 스퀸트 2.1°에서 약 1 m). 스퀸트 정답 지도는 P2-3(스퀸트·ScanSAR 운용 모드)에서 다룹니다(2026-12-18 사용자 결정).
  - flight_plan이면 정답 지도의 궤적 방향 track_dir은 개구 중심 펄스의 순간 속도가 아니라 u_ref의 수평 방향입니다. 난류의 속도 흔들림(최대 약 0.6°)이 정답 기하에 들어가지 않게 하려는 것입니다.
- **타원체 장면(REQ-054, Q-59):** scene.earth_curvature = true이면 합성 표적과 BP 격자의 z를 frame 높이 h0 기준 타원체 높이(h − h0)로 해석합니다.
  - 점 표적과 격자 화소는 수평 ENU 좌표(x, y)를 그대로 두고, 측지 높이가 h0 + z가 되는 ENU z를 구합니다(ENU 연직선 위 Newton 풀이, 잔차 ≤ 1e-6 m).
  - 나머지 표적은 기준점에서 타원체 국부 접평면으로 강체 변환(평행 이동 + 회전)합니다. 기준점은 surface·volume이 꼭짓점 평균(z는 그 표적의 z), building이 바닥 윤곽 꼭짓점 평균(바닥 높이), mesh가 transform.translate_m(없으면 꼭짓점 평균), canonical이 position_m입니다(감사 2026-12-19). canonical의 방향(orientation)도 같은 회전을 받습니다.
  - geo 표적은 이미 정확 변환이므로 건너뜁니다. geo 장면에서도 earth_curvature를 쓸 수 있고, 같은 장면의 합성 표적과 격자만 옮깁니다(2026-12-18 사용자 결정).
  - 격자: grid.z_m(스칼라)을 타원체 높이 − h0로 읽어 화소마다 ENU z 지도로 옮깁니다. frame에서 5 km 떨어진 geo 영역이면 평면 격자가 타원체보다 약 2 m 높은데, 이 오차가 없어집니다.
- **결상:** BP는 참 궤적과 참 자세(PlatformState)를 씁니다. 왕복 지연은 지금의 일정 속도 모델입니다(P2-2에서 다룸).
- **패키지:** 새 패키지를 설치하지 않습니다. numpy·scipy만 씁니다.
- **Accuracy (P2-1 수락 허용치, 가정 P2-A9):**
  - 측지·ECEF 왕복: 표본점 위치 ≤ 1e-8 m, 표본점 속도 ≤ 1e-9 m/s(변환만). 펄스 시각 보간 위치 ≤ 1e-8 m, 속도 ≤ 1e-6 m/s(Hermite 미분이 ECEF 반올림 4.7e-10 m를 1.5/h배 키움). 같은 궤적을 ENU·ECEF·측지 파일로 준 세 실행의 SLC 상대 차 ≤ 1e-5(X 대역에서 위치 1e-8 m의 왕복 위상 4e-6 rad).
  - 자세 보간: 50 Hz 표본 정현 자세에서 시선 방향 오차 ≤ 1e-4 rad.
  - 비행 계획: level 타원체 높이 편차 ≤ 1 mm, 대지 속도 상대 오차 ≤ 1e-6, 무풍 선회 반경(비행 높이의 국부 수평면) 상대 오차 ≤ 1e-4, 크랩 각 오차 ≤ 1e-9 rad(표본별 asin(W_⊥(t)/(V_a cos γ)) 대비), 구간 경계 위치 불연속 ≤ 1e-9 m.
  - 난류: 64 실현 × 600 s의 위치 편차·자세 섭동 스펙트럼이 해석 스펙트럼 대비 1/3 옥타브 대역 평균으로 ±1 dB(0.05 Hz ≤ f ≤ 5 Hz). 표준편차는 해석값 대비 ±5 %.
  - 지향: 펄스별 시선 방향이 독립 회전식 대비 ≤ 1e-12 rad.
  - 점 표적의 펄스별 거리 압축 피크 세기: 예측(레이더 방정식 × 왕복 이득) 대비 ±0.2 dB(예측 왕복 이득이 최댓값 −6 dB 이상인 펄스).
  - 도플러 중심(ACCC): 예측 대비 ±0.02 PRF(PRF로 접은 값).
  - 결상: 피크 위치 오차 ≤ 0.1 화소, 피크 세기 비가 예측 비 대비 ±0.3 dB, IRW 이론값 ±2 %, PSLR 이론값 ±0.3 dB(자세 섭동 없는 난류). 예측 피크 세기 비는 (Σ_k w_k G_k / R_k²)²의 비입니다. G_k는 펄스 k에서 표적 방향의 단방향 전력 이득, w_k는 처리 개구의 방위 창 가중, R_k는 거리입니다.
  - 보정: 균일 면의 σ⁰ 평균이 지향을 바꾼 실행과 기준 실행 사이에서 ±0.3 dB.

## Boundary Conditions

| 항목 | 범위 | 범위 밖 동작 |
|---|---|---|
| 속도·고도 | E로 옮긴 뒤 속도 50 ~ 300 m/s, ENU z 500 ~ 15,000 m(입력 형식과 무관. flight_plan은 생성 궤적에 같은 범위) | TrajectoryError(그 시각, 지금과 같음). flight_plan은 ConfigError(out_of_range) |
| 롤 / 피치 | \|φ_r\| ≤ 60°, \|θ_p\| ≤ 30° | TrajectoryError(그 시각) |
| 장착 스퀸트 s_m | \|s_m\| ≤ 45° | ConfigError(out_of_range) |
| 빔 중심 | 시선의 아래 성분 ≥ sin 5°(지평선 아래) | TrajectoryError(그 시각) |
| 외부 자세 열 | 셋 모두 있거나 모두 없음, 유한, t_s와 같은 길이 | ConfigError(missing_required / type_mismatch) |
| attitude.antenna | {velocity, body_fixed, stabilized}, 기본 velocity. body_fixed·stabilized는 자세 출처(외부 자세 열 또는 flight_plan)가 있어야 함 | ConfigError(invalid_choice / missing_required) |
| 지원하지 않는 조합 | attitude.antenna ≠ velocity와 truth_maps 산출물(P2-3로 미룸). flight_plan과 platform.position_m·speed_mps·heading_deg. attitude.antenna = velocity와 mount_squint_deg ≠ 0 | ConfigError(conflicting_fields) |
| 외부 frame | {enu, ecef, geodetic}. 필요한 필드가 모두 있음 | ConfigError(invalid_choice / missing_required) |
| 선회 경사각 φ_c | 0 < \|φ_c\| ≤ 45° | ConfigError(out_of_range) |
| 롤 속도 | 1 ~ 30 °/s | ConfigError(out_of_range) |
| 비행 경로각 γ | \|γ\| ≤ 10° | ConfigError(out_of_range) |
| 피치율(climb) | 0.1 ~ 5 °/s(기본 1) | ConfigError(out_of_range) |
| turn·climb 진입 + 이탈 시간 | ≤ duration_s | ConfigError(out_of_range) |
| 구간 길이 | > 0 s | ConfigError(out_of_range) |
| 구간 합 | 펄스 시간 범위를 덮음 | TrajectoryError(외삽 없음, 지금과 같음) |
| 바람 W | 0 ≤ W ≤ 40 m/s, 크랩 \|β_c\| ≤ 30° | ConfigError(out_of_range) |
| 난류 σ_u,v,w | 0 ≤ σ ≤ 10 m/s | ConfigError(out_of_range) |
| Dryden L | 10 ~ 2000 m(기본 533.4 m = 1750 ft) | ConfigError(out_of_range) |
| T_r / T_ap | 0.1 ~ 10 s(기본 1 s) / 1 ~ 100 s(기본 10 s) | ConfigError(out_of_range) |
| 자세 섭동 σ_att / τ_att | 0 ~ 5°(기본 0) / 0.1 ~ 100 s(기본 1 s) | ConfigError(out_of_range) |
| 생성 표본율 | 50 ~ 1000 Hz(기본 100 Hz) | ConfigError(out_of_range) |
| earth_curvature | bool. 표적 기준점의 frame 원점 수평 거리 ≤ 50 km | ConfigError(type_mismatch / out_of_range) |

## Assumptions

| ID | 가정 | 근거 | 상태 |
|---|---|---|---|
| P2-A1 | 높이는 모두 WGS84 타원체 높이입니다. 지오이드 높이(정표고)는 다루지 않습니다. 외부 GNSS 기록이 정표고를 주면 사용자가 바꿔서 넣습니다 | Q-59 | Unvalidated |
| P2-A2 | 기동은 질점 운동학입니다. 중력 g = 9.80665 m/s²(상수)를 쓰고, 선회는 대기 기준 정상 선회(옆미끄럼 없음)입니다. 피치는 비행 경로각과 같습니다(받음각 0). 롤 진입·이탈은 일정 롤 속도, 상승 진입·이탈은 일정 피치율이고 6자유도 역학은 없습니다 | Q-58 | Unvalidated |
| P2-A3 | 난류는 얼어붙은 장(Taylor 가설)의 Dryden 스펙트럼입니다. 세 축은 독립이고, L과 σ는 고도와 무관한 config 값입니다(저고도 식 없음). Dryden 식과 L은 MIL-F-8785C 원문과 대조해 일치를 확인했습니다(2026-12-19, `evidence_pack/p2_platform/dryden_source/dryden_source_check_20261219.md`). 축별 σ·L 지정은 원문의 등방 모델을 넘는 일반화입니다 | Q-58 | Unvalidated(모델 가정). Dryden 식·L은 원문 확인 |
| P2-A4 | 항공기의 돌풍 응답은 1차 저역 통과(T_r), 자동조종의 경로 유지는 1차 복원(T_ap)입니다. 기본값 T_r = 1 s, T_ap = 10 s는 실측에서 정한 값이 아닙니다 | Q-58 | Unvalidated |
| P2-A5 | 자세 섭동은 축마다 독립인 1차 Gauss-Markov이고, 돌풍·위치 편차와 동역학으로 엮이지 않습니다 | Q-58 | Unvalidated |
| P2-A6 | 안테나는 강체로 기체에 붙어 있고(휨 없음), 안테나 위상 중심은 플랫폼 위치와 같습니다(레버 암 없음). 레버 암은 P2-5(MoCo)에서 다룹니다 | Q-57 | Unvalidated |
| P2-A7 | 안정화 짐벌은 롤·피치를 완전히 보상합니다(짐벌 오차 없음) | Q-57 | Unvalidated |
| P2-A8 | 타원체 장면에서 다각형·메시 표적은 기준점의 접평면으로 강체 변환합니다. 표적 안의 곡률(새그 d²/8R)은 d = 200 m에서 약 0.8 mm라 무시합니다 | Q-59 | Unvalidated |
| P2-A9 | 위 P2-1 Accuracy 허용치는 제안값입니다. 사용자 확인 전까지 수락 판정에 쓰고, 확인되면 상태를 바꿉니다 | Q-56 ~ Q-59 | Unvalidated |
| P2-A10 | 왕복 지연은 지금의 일정 속도 모델입니다(송신 위치·속도로 수신 위치를 구함). 난류 가속도에 따른 왕복 중 위치 오차는 P2-2에서 다룹니다 | 범위 밖(P2-2) | Unvalidated |

# P2-2 — 대기 지연·감쇠와 stop-and-go 예산 (2026-12-20)

> 근거: `rd/problem_statement.md`의 P2-2 절, `rd/clarification_log.md` Q-61 ~ Q-65, `review_docs/261128_sar_reference_review.md` §5.2 P2-2(L-08, L-09), 가정 A4·P2-A10. 무맥락 감사(`review_docs/261220_1045_fresh_eyes_audit.md`)를 반영했습니다.
> 기호:
> - h = 대기 모델의 높이입니다. 정의는 아래 Constraints "높이"에 있습니다.
> - N(h) = 굴절률 지수(N-unit), n = 1 + 10⁻⁶ N입니다.
> - 한 다리(송신 또는 수신)는 산란체 x에서 안테나 위상 중심 p까지의 직선 선분이고, 길이 R, 양 끝 높이 h_x, h_p, 수평 이격 D_h입니다.
> - ΔL = 한 다리의 초과 광경로 = ∫ 10⁻⁶ N(h(s)) ds (m). A = 한 다리의 감쇠 = ∫ γ(h(s)) ds (dB). γ = 비감쇠(dB/km)입니다.
> - 편파 채널 XY(송신 X, 수신 Y)의 송신 다리는 X, 수신 다리는 Y 편파의 강우 비감쇠를 씁니다.
> 출처(Q-65, 원문 대조 2026-12-20, `evidence_pack/p2_atmosphere/source_check/source_check.md`):
> - 굴절률 기준 대기: ITU-R P.453-14 Annex 1 식 (11), N_0 = 315, h_0 = 7.35 km. config의 N_s·H_m이 원문의 N_0(해수면 외삽값)·h_0입니다. 원문은 이 값이 지상 경로에만 적용된다고 적습니다(P2-A22).
> - 기체 비감쇠: ITU-R P.676-13 Annex 1 §1 식 (1) ~ (9)(산소 44선, 수증기 35선. 마지막 수증기 선은 1780 GHz 의사 선으로 습윤 연속 흡수를 나타냅니다).
> - 기준 대기 프로파일: ITU-R P.835-7 Annex 1 'ITU-R reference atmosphere'(U.S. Standard Atmosphere 1976 기반, 해수면 ~ 100 km).
> - 강우 비감쇠: ITU-R P.838-3 식 (1) ~ (5). 강우 높이: ITU-R P.839-4.

## Constraints

- **대기 구조(Q-62):** 대기는 수평으로 균일한 성층 대기입니다. N, 기체 γ, 강우 γ는 높이 h만의 함수입니다. 경로는 송수신 직선입니다(광선 휨 없음).
- **높이:** 대기 모델의 높이 h는 시뮬레이션 세계의 높이입니다.
  - scene.earth_curvature가 없으면 세계는 frame 접평면이므로 h = h0 + z(ENU)입니다. 다리를 따라 h가 선형이라 아래 닫힌 식이 정확합니다.
  - earth_curvature가 true면 h는 측지(WGS84 타원체) 높이입니다(P2-A1). 타원체 위 직선은 선형 높이에서 약 s(R − s)/(2R_e)·(D_h/R)²만큼 처집니다. ATM0(수평 5 km)에서 최대 약 0.5 m, ATM0F(수평 45 km)에서 약 39 m입니다.
  - h < 0인 점(평균 해수면 아래 지면 등)은 대기 프로파일을 h = 0의 값으로 둡니다(P.835 기준 대기는 해수면부터 정의).
- **초과 지연(Q-62):** 한 다리의 초과 광경로는 양 끝 높이 사이 선형 높이로 닫힌 식 적분합니다. N(h) = N_s exp(−h/H)이고, 기본값은 P.453 기준 대기 N_s = 315, H = 7.35 km입니다.
  - ΔL = 10⁻⁶ N_s H · R/(h_p − h_x) · (e^{−h_x/H} − e^{−h_p/H})이고, |h_p − h_x| → 0이면 10⁻⁶ N(h_x) R입니다.
  - earth_curvature가 true면 처짐 때문에 이 식이 실제 직선 적분보다 짧습니다. ATM0F에서 약 24 mm(0.34 %)입니다. 이 오차는 REQ-060 예산에 기록하고, 허용치는 max(1 mm, 5·10⁻³·ΔL)입니다(REQ-057).
  - 왕복 지연은 τ = τ_vac + (ΔL_tx + ΔL_rx)/c입니다. τ_vac는 지금의 exact 지연(등속 왕복과 펄스 내 이동)입니다. 펄스 내 τ̇는 진공 값을 그대로 씁니다.
  - 대류권은 L·C·X 대역에서 비분산입니다. 초과 지연은 대역 안 주파수와 무관합니다.
- **감쇠(Q-63):** 한 다리의 감쇠는 A = ∫ γ(h(s)) ds입니다. γ = γ_gas(h) + γ_rain(h)이고, 펄스·산란체의 진폭에 10^{−(A_tx + A_rx)/20}를 곱합니다.
  - γ_gas(h) = γ_o + γ_w는 P.676-13 Annex 1(선 목록)을 P.835-7 Annex 1 ITU-R 기준 대기의 높이별 값으로 f_c에서 계산합니다. 기온·기압은 기하 높이를 지오퍼텐셜 높이로 바꿔(식 (1a)) 식 (2)·(3)으로 구하고, 수증기 밀도는 ρ = rho0·exp(−h/2 km)에 혼합비 e/P = 2·10⁻⁶ 하한을 둡니다(식 (6) ~ (8)). P.676 식 (3)의 p는 건조 공기 압력이므로 p = P − e(e = ρT/216.7, P.676 식 (4))로 넣습니다. 사용자는 지표 수증기 밀도 rho0_gm3만 바꿀 수 있습니다. 위도·계절 대기와 디지털 지도는 쓰지 않습니다. 대역 안 변화는 넣지 않습니다.
  - γ_rain = k R_r^α(dB/km, R_r = 강우율 mm/h)입니다. 강우 높이 h_R 아래에서 균일하고, 그 위에서 0입니다. k, α는 P.838-3 식 (2)·(3)(Tables 1 ~ 4의 상수)으로 f_c에서 계산합니다. Table 5는 확인용 값입니다(10 GHz에서 식과 일치).
  - h_R은 필수 설정값(height_m, 측지 높이 또는 h0 + z, 위 "높이"와 같은 정의)입니다. P.839의 h_R = h_0 + 0.36 km는 위경도 디지털 지도(0° 등온선 높이)가 필요해 기본값으로 쓰지 않습니다.
  - P.838의 결합 식은 다리마다 경로 앙각 θ(산란체의 국부 수평면에서 잰 다리 직선의 앙각)와 편파 기울기 τ(H 0°, V 90°)로 씁니다. P1-2 편파 기저가 국부 수평 기준이라 자세 롤은 τ를 바꾸지 않습니다(P2-A20).
  - 강우의 지연, 산란(체적 반사), 탈편파(교차 편파 생성)는 넣지 않습니다. HV·VH 채널은 송신·수신 다리의 서로 다른 편파 감쇠만 받습니다.
  - 감쇠는 열잡음에 적용하지 않습니다(신호만 줄어 SNR이 떨어짐).
- **손실 항(A4):** scene.atmosphere가 있으면 radar.loss_db L에는 대기 손실이 들어 있지 않다고 봅니다(이중 계상 없음). 대기 블록이 없으면 A4 그대로입니다.
- **결상과 보정(Q-61):** 보상 키가 참이면 BP가 각 펄스·화소의 지연에 같은 모델의 ΔL_tx + ΔL_rx를 더하고, IF-06 보정이 화소마다 왕복 감쇠를 되돌립니다. 거짓이면 BP·보정은 지금 그대로(진공)이고, 대기 효과는 영상 이동과 σ⁰ 편향으로 남습니다.
- **다중 반사·체적 행:** P1-1 등가 산란체와 P1-5 체적 행은 등가 위치를 x로 써서 같은 식을 적용합니다. 장면 안 반사 구간(지면 근처, 수십 m)의 대기 효과는 등가 위치의 근사에 포함합니다.
- **stop-and-go(Q-64):** 동작은 그대로입니다(raw는 exact, BP는 REQ-022 예산으로 선택). 예산에 "등속 왕복 대 생성 궤적 왕복"의 위상·이동 차를 더해 P2-1 비행(선회, 난류)에서 기록하고 π/8, 0.1 화소 한계를 판정합니다. 거리 이동은 지거리로 투영해(경사거리 이동 / sin θ_i) 화소로 바꿉니다. 지금 UF-05-09가 경사거리 이동을 지면 격자 간격으로 바로 나누는 것(sin θ_i배 작게 잡음)은 P2-2 구현에서 고칩니다.
- **Regression:** 새 키(대기 블록, 결상 보상 키)를 쓰지 않은 config는 P2-1 구현과 raw·SLC·σ⁰가 비트 동일해야 합니다. 판정 기준은 REQ-056 회귀 장면과 P2-1 기준 장면(ATT0, CRAB0, TURB0A, CURV0)의 해시이고, P2-2 코드 변경 전에 기록합니다. UF-05-09의 화소 환산 수정은 예산 기록만 바꾸고 산출물은 바꾸지 않아야 합니다(BP 지연 모델 선택이 바뀌는 회귀 장면이 있으면 그 장면을 보고합니다).
- **Accuracy(제안, P2-A19):** 초과 지연은 같은 높이 정의의 독립 수치 적분 대비 max(0.1 mm, 10⁻⁵ ΔL)(곡률 없음), max(1 mm, 5·10⁻³ ΔL)(곡률 있음)입니다. 감쇠는 0.001 dB입니다. 보상 영상의 측위는 ≤ 0.1 화소, 미보상 영상의 이동은 예측 대비 ≤ 0.1 화소입니다. σ⁰는 보상 시 대기 없는 실행 대비 ±0.05 dB, 미보상 시 예측 편향 대비 ±0.05 dB입니다.

## Boundary Conditions

| 항목 | 범위 | 범위 밖 동작 |
|---|---|---|
| N_s / H_m | 0 ≤ N_s ≤ 500 N-unit, 1000 ≤ H_m ≤ 20000 m | ConfigError(out_of_range) |
| rho0_gm3 | 0 ≤ rho0_gm3 ≤ 30 g/m³ | ConfigError(out_of_range) |
| 강우율 rate_mm_h / 강우 높이 height_m | 0 < rate_mm_h ≤ 150 mm/h, 0 < height_m ≤ 8000 m | ConfigError(out_of_range). 둘 중 하나가 없으면 ConfigError(missing_required) |
| 주파수 | REQ-001 대역 검사(L·C·X)를 통과한 f_c는 원문 계수 범위(1 GHz 이상) 안이므로 따로 검사하지 않습니다 | (REQ-001의 frequency_out_of_band) |
| 경로 높이 | 산란체·안테나 높이 ≤ 100 km(P.835 정의 범위). h < 0은 h = 0 값 | ConfigError(out_of_range) |
| 결상 보상 키 | bool, scene.atmosphere가 있을 때만. 없는데 주면 | ConfigError(conflicting_fields) |
| 부분 블록 | 하위 블록 refractivity·gases·rain을 생략하면 그 항은 0입니다. 하위 블록을 주고 키를 생략하면 기본값(N_s 315, H_m 7350, rho0_gm3 기준 대기 값)입니다. 하위 블록이 하나도 없는 scene.atmosphere | ConfigError(missing_required) |

## Assumptions

| ID | 가정 | 근거 | 상태 |
|---|---|---|---|
| P2-A11 | 대기는 수평으로 균일한 성층 대기이고 촬영 중 바뀌지 않습니다. 기상 전선, 지역 기후, 계절 변화는 사용자가 매개변수로 넣습니다 | Q-62 | Unvalidated |
| P2-A12 | 경로는 직선입니다. 광선 휨은 Fermat 원리에 따라 광경로를 2차 크기로만 바꾸므로, 고도 ≤ 15 km·경사거리 ≤ 50 km에서 무시합니다. 그 크기는 기준 광선 추적으로 예산에 기록합니다(감사 검산: 고도 500 m·경사거리 50 km에서 약 9 mm) | Q-62 | Unvalidated |
| P2-A13 | 대류권은 비분산입니다(초과 지연이 주파수와 무관). 기체 감쇠는 f_c의 값을 대역 전체에 씁니다 | Q-62, Q-63 | Unvalidated |
| P2-A14 | 강우는 강우 높이 아래에서 균일합니다(수평·수직 구조 없음). 강우 지연·산란·탈편파는 넣지 않습니다 | Q-63 | Unvalidated |
| P2-A15 | 전리층은 다루지 않습니다. 항공기 고도(≤ 15 km)는 전리층 아래입니다 | Q-62 | Unvalidated |
| P2-A16 | 등속 왕복 근사는 P2-1 비행에서도 충분합니다. 최대 경사 45° 선회(가속도 9.81 m/s²)와 경사거리 50 km에서 수신 다리 위치 차는 ½ a τ² ≈ 5.5·10⁻⁷ m, X 대역 위상 2π·δ/λ ≈ 1.1·10⁻⁴ rad로 추정합니다(송신 다리는 오차 없음). REQ-060의 예산으로 확인합니다 | Q-64, P2-A10 | Unvalidated |
| P2-A17 | 결상 보상은 참 대기 모델을 압니다(모델 오차 없음). 대기 추정 오차는 다루지 않습니다 | Q-61 | Unvalidated |
| P2-A18 | 모델 식과 계수를 ITU-R 원문과 대조했습니다(2026-12-20). P.453-14의 N_0·h_0, P.838-3 10 GHz 계수(kH 0.01217, αH 1.2571, kV 0.01129, αV 1.2156), P.839-4의 h_R = h_0 + 0.36 km, P.835-7의 정의 범위(0 ~ 100 km)가 원문과 같습니다. 예상 크기를 원문 식으로 다시 계산해 확인했습니다(ATM0 중앙 한 다리 1.616 m, ATM1 기체 왕복 0.100 dB, 강우 왕복 HH 1.60·VV 1.47·HV 1.53 dB). P.676 원문에는 X 대역 수치표가 없어 그림 1과는 개략 대조(약 ±15 %)만 했고, 이어 ITU-R 제3연구반 검증 예제(`CG-3M3J-13-ValEx-Rev8.3.1.xlsx`)와 대조했습니다. 원문 식을 옮긴 계산이 P.676-13 SpAtt 350행(1 ~ 350 GHz)과 상대 1.2 × 10⁻¹⁴, P.838-3 Sp.Att 16행과 상대 4.6 × 10⁻¹⁵ 안에서 같습니다. 검증 예제의 입력 p는 식 (1) ~ (9)의 건조 기압으로 넣어야 이렇게 맞습니다 | Q-65, Q-66 | Validated |
| P2-A19 | 위 P2-2 Accuracy 허용치는 제안값입니다. 사용자 확인 전까지 수락 판정에 쓰고, 확인되면 상태를 바꿉니다 | Q-61 ~ Q-64 | Unvalidated |
| P2-A20 | 강우 감쇠의 편파 기울기는 국부 수평 기준 H 0°, V 90°입니다. 자세 롤과 경로 기울기에 따른 편파면 회전은 넣지 않습니다 | Q-63 | Unvalidated |
| P2-A21 | 곡률 장면에서 초과 지연은 양 끝 측지 높이 사이 선형 높이의 닫힌 식입니다(Q-62). 처짐에 따른 오차(ATM0F 약 0.34 %)는 raw와 보상 결상이 같은 식을 쓰므로 영상 초점·측위에는 들어가지 않고, 실제 대기 대비 오차로만 남습니다 | Q-62 | Unvalidated |
| P2-A22 | P.453-14 식 (11)의 N_0 = 315, h_0 = 7.35 km는 원문이 지상 경로에만 적용한다고 적은 값입니다. 지구–위성 경로는 P.835 프로파일과 P.453 식 (6)을 쓰라고 합니다. 항공기–지면 경로에 지수 모델을 쓰는 것은 Q-62의 결정입니다. P.835 기준 대기와 식 (6)으로 낸 굴절률과 비교하면 ATM0 중앙 한 다리 ΔL이 1.5 % 크고(1.641 m 대 1.616 m), 0 ~ 12 km 기둥 적분이 5.1 % 큽니다. 이 차이는 실제 대기 대비 모델 오차이고, 같은 모델로 판정하는 수락에는 들어가지 않습니다 | Q-62, Q-65 | Unvalidated |
