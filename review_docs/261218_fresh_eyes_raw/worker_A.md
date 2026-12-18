# Worker A 원 보고 (P2-1 요구사항 감사, 2026-12-18) — 문서 내부 정합성과 물리

감사자 보고를 그대로 옮겼습니다(메인 처분 전).

### 발견
- ID: A-01 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1404 (그리고 rd/assumptions_and_constraints_p2.md:59) / 인용: "펄스 위치가 서로 1e-6 m 안, 속도가 1e-9 m/s 안에서 같고" / ECEF 좌표(크기 약 4e6 m)의 float64 ULP는 4.66e-10 m입니다. ENU→ECEF→ENU 왕복 뒤 100 Hz 표본에 3차 Hermite를 쓰고 300 Hz 펄스 시각에서 미분하면, 위치 차는 3.2e-10 m이지만 속도 차는 5.4e-8 m/s로 허용치의 약 50배입니다. Hermite 미분은 표본 위치 차(round-off)를 1.5/h배로 키우므로, 위치 경로를 어떻게 구현하든 1e-9 m/s는 배정밀도 한계 밑입니다(재현: scratchpad/audit_p21_a/chk1.py).
  제안: 펄스 속도 허용치를 round-off 증폭(~1e-7 m/s)보다 높게 다시 정하거나, 1e-9 m/s는 표본점에서 속도를 변환할 때만 판정하도록 범위를 좁히십시오.
  의존: 없음
- ID: A-02 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1437 (A&C:61) / 인용: "level 구간의 요와 항적의 차가 asin(5.234/100) 대비 1e-9 rad 안이고, 항적이 χ0를 지키며(측지선에서 벗어남 ≤ 1 mm)" / 위도 37.5°에서 동쪽으로 출발한 측지선은 방위각이 1.20e-7 rad/m씩 변합니다(120 s에 1.44e-3 rad). 그래서 북 기준 방향이 고정된 바람의 W_⊥가 줄어들고, 크랩과 asin(5.234/100)의 차가 30 s에 3.4e-9 rad, 120 s에 5.5e-8 rad로 1e-9 rad를 넘습니다(약 16 s 이후). level 구간 길이도 정해져 있지 않고, "항적이 χ0를 지키며"는 측지선 추종(방위각이 변함)과 문자 그대로 모순됩니다.
  제안: 기준값을 표본별 asin(W_⊥(t)/V_a)로 바꾸고 level 구간 길이를 명시하십시오.
  의존: 없음
- ID: A-03 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:40, :42 / 인용: "climb: 비행 경로각 γ로 타원체 높이 변화율 V_a sin γ, 수평 대기 속도 V_a cos γ입니다." / "구간 경계에서 위치·속도는 연속입니다." / turn에는 롤 진입·이탈 전이가 있지만 climb에는 γ 전이(당김 기동)가 없습니다. 그래서 REQ-051 AC3(rd/requirements.md:1435, level→climb 3°)의 경계에서 수직 속도가 0에서 5.23 m/s로, 피치가 0°에서 3°로 계단처럼 뛰어 속도 연속 조건과 모순됩니다.
  제안: climb 진입·이탈 전이(예: 일정 피치율)를 정의하거나, 속도 연속 조건에서 climb 경계를 제외하십시오.
  의존: 없음
- ID: A-04 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:39; rd/requirements.md:1434 / 인용: "진입·이탈은 일정 롤 속도(기본 10°/s)로 합니다." / "롤 진입이 끝난 뒤 비행 높이의 국부 수평면에서 잰 선회 반경이 … 상대 1e-4 안이고, 공칭 자세의 롤이 20°" / roll-in과 roll-out이 duration_s 안에 들어가는지, 마지막 구간에서도 이탈하는지가 정해져 있지 않습니다. 판정 창도 "진입 뒤"만 있고 "이탈 전"이 없어, 구현에 따라 이탈 구간이 반경·롤 판정에 섞입니다.
  제안: turn 구간의 시간 구성(진입·정상·이탈)과 판정 창(진입 종료 ~ 이탈 시작)을 명시하십시오.
  의존: 없음
- ID: A-05 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:51 / 인용: "화소마다 빔 중심이 그 화소를 지나는 때의 빔 스퀸트를 처리 개구의 중심으로 둡니다 … 개구 각도의 기준 방향은 개구 평균 진행 방향입니다." / 빔 중심은 한 광선이라 대부분의 화소를 정확히 "지나지" 않습니다(방위 중심면을 뜻하는지 불명). ATT0의 요 흔들림이나 TURB0A의 요 섭동(σ 0.3°, τ 2 s)에서는 한 화소를 여러 번 지나거나 한 번도 지나지 않을 수 있는데, 이때 규칙이 없습니다. 또 기준 방향(개구 평균 진행 방향)이 개구 자신에 의존해 정의가 순환합니다.
  제안: "방위 빔 중심면(u = 0) 통과 시각"으로 정의하고, 복수 통과·무통과 처리와 기준 방향의 결정 순서(반복 또는 고정 기준)를 명시하십시오.
  의존: 없음
- ID: A-06 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1489-1491 vs rd/assumptions_and_constraints_p2.md:75 / 인용: "무작위 자세 10⁴ 표본(롤 ±60°, 피치 ±30°, 요 0 ~ 360°) … 안테나 좌표계를 구하면" / "빔 중심 | 시선의 아래 성분 ≥ sin 5°(지평선 아래) | TrajectoryError(그 시각)" / look 45°에서 이 표본 영역의 약 17 %(s_m ∈ {0, 10}, 좌우 모두 0.167 ~ 0.172, chk2.py)는 빔 중심이 경계를 벗어납니다. 같은 계산 경로라면 TrajectoryError가 나야 하므로, AC1을 실행할 수 없거나 경계 검사가 우회되어야 합니다.
  제안: AC1의 표본 영역을 경계 안으로 제한하거나, 좌표계 계산과 경계 검사의 층(UF)을 분리해 명시하십시오.
  의존: 없음
- ID: A-07 / 축: 오류 / 심각도: WARN
  위치: evidence_pack/p2_platform/feasibility/p21_numbers.py:64 (출력 p21_numbers_20261218.txt:12), 같은 계열로 :62-63 / 인용: "print(\"Doppler centroid at 3 deg crab, V_g ~ 99.86:\", round(2 * 99.86 * math.sin(math.radians(3)) / lam, 1)" → "336.5 Hz (PRF 300)" / 기체 고정 안테나를 요 3°로 돌리면 시선의 항적 방향 성분은 sin β·sin L입니다(b_b 정의, A&C:26). 그래서 look 45°의 도플러 중심은 2·99.86·sin3°·sin45°/λ ≈ 237.9 Hz로, 근거 수치가 √2배 과대입니다. 방위 이득 줄도 sin3° 대신 sin3°·sin45°(x = 1.19)를 써야 합니다(−16.4 dB, 기록은 −16.0 dB).
  제안: 근거 스크립트에 sin L 인자를 넣어 다시 계산하고 기록을 갱신하십시오.
  의존: 없음
- ID: A-08 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1497 vs rd/assumptions_and_constraints_p2.md:66 / 인용: "피크 세기 비가 예측 비(처리 개구 안 창 가중 왕복 이득 합의 비) 대비 ±0.2 dB이다." / "결상: 피크 위치 오차 ≤ 0.1 화소, 피크 세기가 예측 대비 ±0.3 dB" / 결상 피크 세기의 허용치가 REQ-053(±0.2 dB)과 Accuracy 절(±0.3 dB)에서 다릅니다. ±0.2 dB는 Accuracy에서 펄스별 거리 압축 피크(A&C:64)에만 정의되어 있습니다.
  제안: 두 문서 중 하나로 수치를 맞추십시오.
  의존: 없음
- ID: A-09 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1554 (그리고 :1497) / 인용: "피크 세기가 TURB0 대비 예측 비(펄스별 왕복 이득의 창 가중 합의 비) ±0.3 dB이다." / 결맞음 피크 세기는 (Σ w_k·G_k)²(진폭 ∝ 단방향 전력 이득 G)의 비입니다. 문구는 "왕복 이득 합의 비"를 세기 비와 동일시해, 왕복 이득을 G²로 읽는지, 비를 제곱하는지가 정해져 있지 않습니다. 해석에 따라 dB 값이 2배 가까이 갈려 ±0.3 dB 판정이 뒤바뀔 수 있습니다.
  제안: 예측 식을 "(Σ w_k G_k / Σ w_k G'_k)², G_k = 펄스 k의 단방향 전력 이득(왕복 진폭)"처럼 명시하십시오.
  의존: 없음
- ID: A-10 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1527 (CURV0 정의 :1386) / 인용: "같은 raw를 z = 0 접평면 격자에 결상하면 피크가 지거리 방향으로 ≥ 5 화소 옮겨진다" / 예측 이동량은 약 5.03 m입니다(표적 z −5.03 m, 기하로 재계산). CURV0의 BP 격자 간격이 정의되어 있지 않아, 간격이 1.006 m를 넘으면 곡률이 제대로 들어가도 대조가 실패합니다. 이 판별력은 미정인 화소 크기에 달려 있습니다.
  제안: CURV0의 격자 간격(예: 지거리 0.35 m 이하)을 명시하거나, 대조 기준을 미터(예: ≥ 4 m)로 주십시오.
  의존: 없음
- ID: A-11 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1431 / 인용: "시작점에서 각 표본 발밑점까지 Vincenty 역해의 도착 방위각이 그 표본의 항적각과 1e-6 rad 안" / "각 표본"에 시작 표본(거리 0)이 들어가는데, 이 점의 역해 방위각은 정의되지 않습니다. 시작 직후 표본도 거리가 짧아 방위각이 round-off에 민감합니다.
  제안: 시작점에서 일정 거리 이상인 표본으로 판정 범위를 한정하십시오.
  의존: 없음
- ID: A-12 / 축: 모호함 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p2.md:17, :45-46 / 인용: "Dryden 돌풍 스펙트럼은 MIL-HDBK-1797(1997)과 MIL-F-8785C(1980)의 Dryden 형식입니다." / 적힌 식(1 + 3(LΩ)², 세 축 공통 L = 1750 ft)은 MIL-F-8785C 규약입니다. MIL-HDBK-1797은 L_u = 2L_v = 2L_w = 1750 ft와 이에 맞게 조정한 식을 씁니다(검증 URL: https://www.mathworks.com/help/aeroblks/drydenwindturbulencemodelcontinuous.html, https://ntrs.nasa.gov/api/citations/20190000875/downloads/20190000875.pdf). 1797의 L_v(875 ft)를 이 식에 넣으면 스펙트럼이 틀어지므로, 어느 길이 규약인지 명시가 필요합니다.
  제안: "길이 규약은 MIL-F-8785C(L_u = L_v = L_w)"라고 적으십시오.
  의존: 없음

### UNVERIFIABLE
- ID: U-01 / 위치: rd/assumptions_and_constraints_p2.md:27, :30; rd/requirements.md:1491 / 확인에 필요한 정보: 가정 A9 좌표계의 정의(rd/assumptions_and_constraints.md, 매니페스트 밖). (1) e_b = b_b × a_b는 right일 때 (0, cos L, −sin L)로 위쪽, left일 때 (0, cos L, +sin L)로 아래쪽을 향해 부호가 좌우로 뒤집힙니다. (2) A9의 "아래"가 ENU −z이면, frame에서 50 km 떨어진 위치에서는 NED(a)와 최대 약 7.8 mrad 어긋납니다. 두 점 모두 "A9 좌표계와 1e-12 rad 안에서 같다"가 성립하는지는 A9 정의를 봐야 판정할 수 있습니다.
- ID: U-02 / 위치: rd/assumptions_and_constraints_p2.md:7 / 확인에 필요한 정보: review_docs/261128_sar_reference_review.md §5.2(L-06, L-07)와 PROJECT_RULES의 D-E 원문(매니페스트 밖).

### 감사 커버리지
- 읽은 파일: rd/requirements.md 1–10, 1369–1563, 1830–1864행; rd/assumptions_and_constraints_p2.md 전체; rd/clarification_log.md 60–116행; rd/problem_statement.md 134–166행; evidence_pack/p2_platform/feasibility/p21_numbers.py, p21_numbers_20261218.txt. src/radarsim/calibration/geodesy.py는 존재만 확인.
- 수치 재현: scratchpad/audit_p21_a/chk1.py ~ chk3.py.
- 결함이 아니라고 확인한 항목: b_b·a_b 단위·직교와 (a, e, d) 오른손; Dryden ∫Φ = σ²와 S_δp 유도(Lyapunov 분산과 해석 적분이 51.52 m²로 일치); 64 × 600 s 모의의 1/3 옥타브 최대 편차 0.32 dB, 표준편차 편차 ≤ 3 %; SLERP 시선 오차 4.7e-5 rad < 1e-4; 0.31 m, 2802 m, 3.0°, 5.03 m, 4998 m, 1.58°; 각 ConfigError 경계; REQ-056 회귀·등가 목록과 A&C 일치; 선회 반경의 곡면 보정 1e-7 수준.
- 못 읽은 파일과 사유: rd/assumptions_and_constraints.md(A9), review_docs/261128_sar_reference_review.md, PROJECT_RULES.md(D-E) — 매니페스트 밖. MIL-HDBK-1797, MIL-F-8785C 원문 — 열람 불가, 2차 출처로만 대조.
