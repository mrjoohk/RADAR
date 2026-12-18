# Worker B 원 보고 (P2-1 요구사항 감사, 2026-12-18) — 기존 계약·코드와의 정합성

감사자 보고를 그대로 옮겼습니다(메인 처분 전).

### 발견
- ID: B-01 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:30, rd/requirements.md:1491 / 인용: "attitude.antenna = body_fixed이고 롤 = 피치 = 0, 요 = 속도 방향, s_m = 0이면, 안테나 좌표계가 A9 좌표계와 1e-12 rad 안에서 같아야 합니다(연속성)" / 설명: 현재 A9 좌표계(src/radarsim/signal/geometry.py:39-41)는 frame의 ENU 상방축 `_Z`를 기준으로 삼습니다. 새 정의는 항공기 위치의 NED(a)를 기준으로 삼으므로, 롤 = 피치 = 0이어도 두 좌표계는 frame 원점에서 떨어진 수평 거리 / R만큼 기울어집니다. 실제 코드로 계산하니 시선 방향 차가 LEVEL0 시작점 E(−300, 5000)에서 7.9e-4 rad, 50 km에서 7.9e-3 rad였고, 1e-12 rad 기준은 원점 바로 위가 아니면 성립하지 않습니다. / 제안: 연속성 기준을 "자세 미지정이면 A9 경로를 그대로 쓴다"로 한정하거나, 비교 대상을 롤·피치를 frame ENU 기준으로 준 경우로 다시 정의하십시오.
  의존: 없음
- ID: B-02 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1404 (rd/assumptions_and_constraints_p2.md:59와 같은 내용) / 인용: "펄스 위치가 서로 1e-6 m 안, 속도가 1e-9 m/s 안에서 같고, 세 SLC의 ‖ΔSLC‖/‖SLC‖가 ≤ 1e-6이다" / 설명: X 대역에서 위치 차 1e-6 m는 왕복 위상 4π·δ/λ = 4.0e-4 rad를 만들고, 그러면 SLC 상대 차도 약 4e-4가 됩니다. 위치 허용치를 꽉 채우는 결과는 SLC 기준(1e-6)을 약 400배 넘으므로 두 허용치가 서로 맞지 않습니다. SLC 1e-6을 지키려면 위치가 약 2.5e-9 m(ECEF 좌표 몇 ulp) 안에서 같아야 합니다. / 제안: 위치 허용치를 SLC 기준에서 거꾸로 유도한 값으로 줄이거나, SLC 기준을 위치 허용치에 맞게 완화하십시오.
  의존: 없음
- ID: B-03 / 축: 억지 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:51 / 인용: "개구 각도의 기준 방향은 개구 평균 진행 방향입니다. 그래서 난류의 펄스별 속도 흔들림이 개구 범위를 흔들지 않습니다." / 설명: 지금 결상(src/radarsim/imaging/form_slc.py:88, 117)과 K_cal(src/radarsim/calibration/calibrate.py:141)은 펄스별 속도 방향 `u_along`으로 사각 ψ를 구합니다. 이 문장은 자세 유무 조건 없이 기준 방향을 바꾸므로, 새 키가 없는 외부 곡선 궤적(REQ-013) config의 결과도 조용히 바뀝니다. 직선 궤적에서도 평균 벡터를 다시 계산하면 비트 동일하다는 보장이 없어 Regression 제약(:22)과 충돌합니다. / 제안: 새 기준 방향은 자세·비행 계획 config에만 적용하고, 그 밖에서는 지금의 펄스별 `u_along` 경로를 그대로 쓴다고 명시하십시오.
  의존: 없음
- ID: B-04 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1841 / 인용: "회귀: P1-5 회귀 기준 16종, GEOREG0(max_order 1), FOREST0(VV), WATER0(U10 10 m/s, VV)" / 설명: 회귀 config 16종은 모두 straight_line입니다(evidence_pack/p1_speckle/record_p0_regression_hashes.py:16-24, p12_configs.json, p11_configs.json). 외부 궤적 config와 processing.subaperture config는 하나도 없습니다. P2-1이 바꾸는 IF-02 외부 npz 경로와 IF-05 개구 기준(B-03)은 이 목록으로는 회귀 불변을 확인할 수 없습니다. / 제안: 외부 곡선 궤적 장면(REQ-013 E2E)과 부개구 장면을 변경 전 해시 기록 대상에 넣으십시오.
  의존: 없음
- ID: B-05 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:51 / 인용: "펄스 범위 기본값은 격자 중심의 처리 개구를 모두 덮습니다." / 설명: 지금 기본값(src/radarsim/config/validate.py:519, 626)은 격자가 아니라 표적의 방위 범위 + r_center·Ψ로 펄스 수를 정하고, platform.position_m 기준 t = 0에 개구 중심을 둡니다. 새 문장은 적용 범위가 없어서 모든 config에 적용하면 기존 n_pulses가 바뀌고 회귀가 깨집니다. 새 모드에만 적용한다면 그 경계가 적혀 있지 않습니다. / 제안: 새 기본값을 쓰는 모드를 명시하고, 기존 모드의 기본값은 바뀌지 않는다고 적으십시오.
  의존: 없음
- ID: B-06 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1379, :1381 / 인용: "기준 비행 **LEVEL0** = flight_plan level, 시작점은 E (−300, 5000) m 위 타원체 높이 5000 m, χ0 = 90°(동쪽), V_a = 100 m/s, 무풍, body_fixed" / "펄스는 원점 표적의 3 dB 빔 통과 전체(3 s, 900 펄스)를 덮습니다" / 설명: LEVEL0에는 구간 duration_s(필수, REQ-051 :1423)와, 비행 계획 시간 원점과 펄스 시각의 관계가 없습니다. 기존 기본 t0 = −(K−1)/(2·PRF)(validate.py:519)를 쓰면 펄스가 비행 시작 전 시각에 놓여 외삽 오류가 납니다. 또 schema에서 platform.position_m·speed_mps는 필수 키이고(src/radarsim/config/schema.py:86-88), 수신창·펄스 수·관측 쪽 검사는 이 키와 heading_rad(동쪽에서 반시계 방향)로 공칭 직선을 만들어 계산합니다(validate.py:609-627). flight_plan 모드에서 이 키들을 어떻게 채우는지 정해지지 않아, 수락 장면을 기존 키로 구성할 수 있는지 판단할 수 없습니다. / 제안: 기준 장면마다 구간 길이, t0(또는 platform.t0_s), 펄스 수, 그리고 flight_plan 모드의 파생량 산출 규칙(필수 직선 키 처리 포함)을 명시하십시오.
  의존: 없음
- ID: B-07 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:50 vs rd/requirements.md:1453 / 인용: "난수는 장면 seed의 새 난류 전용 스트림(IF-09)에서 뽑습니다" vs "attitude_tau_s [3](기본 1); run.seed" / 설명: 두 문서가 난류 시드의 출처를 다르게 정합니다. 장면 seed는 촬영 쌍이 공유하도록 설계되어 있습니다(Q-16, src/radarsim/scenarios.py:104-107은 scene.seed를 유지하고 run.seed만 바꿈). 장면 seed를 쓰면 두 촬영의 난류 실현이 같아집니다. / 제안: 난류 스트림의 seed 출처(run.seed 권장)와 spawn 키를 한 곳에 정해 두 문서를 맞추십시오.
  의존: 없음
- ID: B-08 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:72 / 인용: "V_g 50 ~ 300 m/s, 타원체 높이(측지 입력)·ENU z(ENU 입력) 500 ~ 15,000 m | TrajectoryError(그 시각, 지금과 같음)" / 설명: 고도 검사량이 입력 형식에 따라 달라집니다. 50 km 거리에서 두 값은 약 196 m 차이 나므로, 같은 궤적이 측지 npz로는 통과하고 ENU npz로는 거부될 수 있습니다. 이는 REQ-050 Title("좌표 형식과 무관하게 같은 PlatformState")과 모순되고, ECEF 입력의 기준도 정의되지 않았습니다(problem_statement.md:155 "그대로입니다"와도 다름). / 제안: 검사를 E로 옮긴 뒤 한 가지 양(ENU z 또는 타원체 높이)으로 통일하십시오.
  의존: 없음
- ID: B-09 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:30, :77 / 인용: "attitude를 주지 않으면 안테나 좌표계는 지금처럼 속도를 따릅니다(A9)" / "attitude.antenna | {body_fixed, stabilized}. 자세 출처(외부 자세 열 또는 flight_plan)가 있어야 함" / 설명: flight_plan은 항상 공칭 자세를 만들고(REQ-051 Outputs), 외부 npz에도 자세 열이 있을 수 있습니다. 그런데 platform.attitude.antenna 키가 없을 때 A9를 쓰는지 body_fixed를 쓰는지가 정해져 있지 않습니다. 경사각 20° 선회 같은 경우 두 선택의 빔 지향이 크게 다릅니다. / 제안: attitude.antenna의 기본값과 "attitude를 주지 않으면"의 판정 조건(키 유무인지, 자세 출처 유무인지)을 명시하십시오.
  의존: 없음
- ID: B-10 / 축: 오류 / 심각도: WARN
  위치: rd/problem_statement.md:146-147, rd/requirements.md:1487 / 인용: "IF-05: 결상. 처리 개구가 빔 중심을 따르게 합니다." / "IF-03·IF-06: 장면과 보정. 타원체를 따르는 합성 지면을 다룹니다." / 설명: K_cal(src/radarsim/calibration/calibrate.py:137-141)은 A9 `antenna_frame`과 broadside 기준 `azimuth_weights`로 이득과 개구를 다시 계산합니다. REQ-053이 지향과 개구 중심을 바꾸는데도 IF-06의 보정 갱신과 σ⁰ 수락 기준이 없어, 자세·크랩 장면의 σ⁰가 결상과 다른 개구·이득으로 보정됩니다. 부개구 검사("outside_beam", if_list.md:128)와 정답 지도의 영 도플러 가정(P1-A35)도 broadside 기준으로 남습니다. / 제안: IF-06 보정, 부개구 검사, IF-12가 새 지향과 개구를 따르도록 범위와 요구사항에 넣거나, 해당 장면의 σ⁰·부개구를 미지원으로 명시하십시오.
  의존: 없음
- ID: B-11 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:54, rd/requirements.md:1513 / 인용: "다각형·상자·메시·체적 표적은 기준점(다각형은 꼭짓점 평균, 메시는 원점)에서 타원체 국부 접평면으로 강체 변환" / "합성 표적(점, 다각형, 상자, 메시, 체적)" / 설명: 기존 표적 종류 canonical(src/radarsim/config/schema.py:174)이 earth_curvature 처리 대상에서 빠져 있습니다. 상자와 체적 표적의 기준점도 정의되지 않아, 50 km 검사와 변환 결과가 정해지지 않습니다. / 제안: canonical의 처리 방법과 상자·체적의 기준점 정의를 추가하십시오.
  의존: 없음
- ID: B-12 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1431 / 인용: "모든 표본의 타원체 높이가 5000 m ± 1 mm이고, 대지 속도가 100 m/s 대비 상대 1e-6 안이며" / 설명: "대지 속도"가 비행 높이에서의 항공기 속도인지, 측지선을 따라가는 발밑점의 속도인지 정의되어 있지 않습니다. 두 값은 (R+h)/R ≈ 1 + 7.8e-4만큼 달라 허용치 1e-6보다 훨씬 큽니다. 어느 쪽을 택하느냐에 따라 같은 구현이 통과하기도 하고 실패하기도 합니다. / 제안: V_a·V_g를 비행 높이에서의 3차원 속도로 정의한다고 제약에 명시하십시오.
  의존: 없음
- ID: B-13 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1398 / 인용: "자세가 있으면 attitude_deg [K,3](롤, 피치, 요)" / 설명: IF 공통 규약(rd/if_list.md:14 "config의 각도는 deg로 받고 내부에서는 rad로 씁니다")은 내부 각도를 rad로 정하는데, 내부 데이터형 PlatformState 필드를 deg로 정의했습니다. / 제안: PlatformState 필드는 rad(attitude_rad)로 두고, deg는 산출물에만 쓰십시오.
  의존: 없음
- ID: B-14 / 축: 오류 / 심각도: INFO
  위치: rd/clarification_log.md:68 / 인용: "위성용 ECEF·궤도·지구 곡률은 범위 밖입니다." / 설명: P2-1(같은 파일 :110-116)은 ECEF 입력과 지구 곡률을 범위에 넣었는데, 1단계의 해소 항목이 갱신 표시 없이 그대로 남아 있어 두 문장이 충돌하는 것처럼 읽힙니다. / 제안: 해당 항목에 "P2-1에서 항공기용 ECEF·곡률을 범위에 넣음(Q-59)"이라는 갱신 주석을 다십시오.
  의존: 없음
- ID: B-15 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1489 / 인용: "무작위 자세 10⁴ 표본(롤 ±60°, 피치 ±30°, 요 0 ~ 360°)과 항공기 위치(frame에서 50 km 안), s_m ∈ {0°, 10°}, look_side ∈ {right, left}" / 설명: 장착 시선각 L이 주어지지 않았습니다. 그리고 이 표본 범위에는 빔 중심이 지평선 위로 가는 자세(경계 :75에 따라 TrajectoryError)가 들어 있어, 단위 시험에서 그런 표본을 오류로 처리할지 비교에 넣을지가 정해지지 않습니다. / 제안: L 값(또는 범위)과 지평선 위 표본의 처리 방법을 명시하십시오.
  의존: 없음

### UNVERIFIABLE
- ID: U-01 / 위치: rd/assumptions_and_constraints_p2.md:17, :45-46 (Dryden 식, MIL-HDBK-1797 / MIL-F-8785C) / 확인에 필요한 정보: 웹 검증으로 1750 ft 척도 길이와 MIL-HDBK-1797이 Lu = 2Lv = 2Lw 규약을 쓴다는 점을 확인했습니다(NASA NTRS 20190000875, https://ntrs.nasa.gov/api/citations/20190000875/downloads/20190000875.pdf; https://www.Wikipedia.org/wiki/Dryden_Wind_Turbulence_Model). 문서의 Φ_v,w 식 원문은 확인하지 못했습니다. L = 2L_v로 놓으면 1797 형식과 같아지는 것으로 보이며, 단측 정규화(∫Φ = σ²)는 직접 계산해 맞음을 확인했습니다. 최종 판정에는 MIL-HDBK-1797 원문이 필요합니다(문서도 P2-A3에서 원문 대조를 예정함).

### 감사 커버리지
- 읽은 파일: rd/requirements.md 1–430, 1369–1864행. P1-3 ~ P1-5 본문(430–1368)은 REQ 제목 목록만 봤고, REQ-020 ~ REQ-049 비기능 요구사항은 모두 읽었습니다. rd/assumptions_and_constraints_p2.md 전체, rd/assumptions_and_constraints.md 전체, rd/assumptions_and_constraints_p1.md(관련 키워드 grep: P1-A35, 처리 개구, 곡률 등), rd/clarification_log.md 55–119행, rd/problem_statement.md 130–166행, rd/if_list.md(공통 규약·데이터형 12–51행, IF-02, IF-05, IF-06 본문, IF-01·IF-09 해당 행 grep). 코드: src/radarsim/trajectory.py, signal/geometry.py, imaging/bp.py, calibration/geodesy.py, config/schema.py, scenarios.py 전체와 보조로 imaging/form_slc.py 60–139, calibration/calibrate.py 95–150, config/validate.py 512–630. 근거 자료: evidence_pack/p2_platform/feasibility/p21_numbers.py와 그 출력, 회귀 config 목록(record_p0_regression_hashes.py, p12_configs.json, p11_configs.json, regression_check_p14.py, test_p15_regression_integration.py).
- 계산 확인: scratchpad의 audit_p21_b/a9_cont.py로 A9와 NED 기체 고정 좌표계의 차(7.9e-4 / 7.9e-3 rad)와 1e-6 m 위치 차의 왕복 위상(4.0e-4 rad)을 계산했습니다. 측지 수치(4998 m, 5.0 m, 0.31 m, 2802 m, 3.0°, 1.58°, 1750 ft = 533.4 m)는 맞았습니다.
- 못 읽은 파일과 사유: if_list.md의 IF-04, IF-07, IF-08 본문 전체(관련 행만 grep으로 확인, 시간 제약). review_docs/261128_sar_reference_review.md(매니페스트 밖). MIL-HDBK-1797 원문(열람 불가).
