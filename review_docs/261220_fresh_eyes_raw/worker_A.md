### 발견
- ID: A-F-01 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:133 / 인용: "earth_curvature가 없으면 h = h0 + z(ENU)입니다." / 설명: 기호 정의대로 h = h0 + z로 닫힌 식을 구현하면, REQ-057 기준(rd/requirements.md:1602 "타원체 위 실제 직선을 따른 IF-08 독립 수치 적분(측지 높이는 IF-08 측지 변환) 대비 오차가 max(1 mm, 10⁻³·ΔL) 이하")과 맞지 않습니다. 검산 결과 수평 50 km·안테나 z 500 m에서 차가 132 mm(허용 15 mm)이고, ATM0F에서 32 mm(허용 7.2 mm)이며, ATM0에서도 두 다리 위상 0.048 rad로 0.05 rad 허용치의 경계에 있습니다. / 제안: 곡률 키가 없을 때 대기 높이를 h0 + z로 볼지 실제 측지 높이로 볼지 하나로 정하고, 기준 적분이 같은 정의를 쓰게 맞추십시오.
  의존: 없음(검산 스크립트 scratchpad/audit_A/atm.py, atm2.py, WGS84 정확 변환)
- ID: A-F-02 / 축: 억지 / 심각도: WARN
  위치: rd/requirements.md:1586 / 인용: "초과 경사거리 약 7.2 m입니다(직선 높이 근사 검사용, 선형 높이 닫힌 식의 오차 약 25 mm)" / 설명: Q-62의 사용자 결정(rd/clarification_log.md:68 "송수신 직선 경로로 닫힌 식 적분합니다")과 "IF 설계에서 근사 여부를 정합니다"(rd/assumptions_and_constraints_p2.md:145)가 열어 둔 선형 닫힌 식은, ATM0F에서 25 mm(검산 24.3 mm) 틀려 허용치 max(1 mm, 10⁻³ΔL) = 7.2 mm를 넘습니다. 따라서 수락 기준이 이미 근사를 금지하고 있어서, 문서가 미결로 남긴 설계 결정과 사용자 결정 문구가 서로 맞지 않습니다. / 제안: 닫힌 식은 직선 높이 예산용 비교값으로만 두고, 사슬은 타원체 직선 적분을 쓴다고 명시하십시오(또는 허용치를 고치십시오).
  의존: 없음
- ID: A-F-03 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1605 / 인용: "원점 표적 응답의 펄스별 위상 이력이 진공 raw 대비 −2π f_c (ΔL_tx + ΔL_rx)/c(IF-08 예측)와 0.05 rad 안에서 같고" / 설명: 9.65 GHz에서 0.05 rad는 두 다리 합 0.247 mm인데, 다리별 허용치는 ATM0F에서 7.2 mm라서 두 기준의 엄격도가 약 30배 다릅니다. 이 시험의 "IF-08 예측"이 독립 수치 적분인지 사슬과 같은 닫힌 식인지 정의되어 있지 않아, 이 시험이 무엇을 검증하는지 정해지지 않습니다. / 제안: 위상 시험의 예측 모델을 명시하고, 다리별 허용치와 일관된 위상 허용치를 정하십시오.
  의존: 없음
- ID: A-F-04 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1585 / 인용: "근거리·원거리 차는 약 0.3 m입니다." / 설명: 같은 식으로 검산하면 근거리·원거리의 한 다리 초과 경사거리는 1.5526 m와 1.6818 m로 차가 0.129 m이고, 지거리 이동은 2.293 m와 2.292 m(중앙 2.285 m)로 차가 약 0.008 m(< 0.05 화소)입니다. 0.3 m는 왕복 합(0.26 m)으로만 맞는데, 같은 줄의 중앙값 1.6 m는 한 다리 값이라 정의가 섞여 있습니다. 또 rd/problem_statement.md:170의 "영상을 거리 방향으로 늘이기도 합니다"는 지거리 격자에서는 거의 성립하지 않습니다. / 제안: 차이를 경사·지거리, 한 다리·왕복 중 어느 것으로 쓰는지 정하고 수치를 다시 계산하십시오.
  의존: 없음
- ID: A-F-05 / 축: 환각 / 심각도: WARN
  위치: rd/requirements.md:1587 / 인용: "예상 왕복 감쇠는 HH 약 1.9 dB, VV 약 1.6 dB입니다." / 설명: P.838-3 Table 5의 9·10 GHz 행을 9.65 GHz로 로그 보간하고, 문서가 요구하는 결합 식(앙각 45°, τ = 0°/90°)을 강우 높이 3 km 경로(4.24 km)에 쓰면 강우 왕복 감쇠는 HH 1.59 dB, VV 1.46 dB입니다. 결합 식 없이 순수 H/V로 계산해도 1.66/1.40 dB이고 기체 약 0.1 dB를 더해도 HH는 약 1.7 dB이므로, 1.9 dB와 HH−VV 차 0.3 dB(결합 식에서는 0.13 dB)는 공개 계수와 맞지 않습니다. rd/requirements.md:1619의 "왕복 약 1.6 ~ 1.9 dB"도 같습니다. / 제안: 원문 대조(Q-65) 때 결합 식을 넣어 예상값을 다시 계산하십시오.
  의존: P.838-3 Table 5 값(9 GHz: kH 0.007535, αH 1.3155, kV 0.006691, αV 1.2895, 10 GHz: kH 0.01217, αH 1.2571, kV 0.01129, αV 1.2156)은 웹 검색으로 ITU 스페인어·프랑스어판과 제3자 사본에서 확인한 값이고, 영문 원문 PDF는 직접 열지 않았습니다(https://itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.838-3-200503-I!!PDF-S.pdf, https://www.scribd.com/document/487694066/R-REC-P-838-3-200503-I-PDF-E).
- ID: A-F-06 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:150 / 인용: "경로 경사와 편파 기울기에 따른 P.838의 결합 식을 다리마다 씁니다." / 설명: 다리마다 쓸 앙각 θ를 어느 점(산란체, 안테나, 경로 평균)에서 재는지와, 편파 기울기 τ를 어떻게 정의하는지가 없습니다. 곡률이 있으면 앙각이 경로를 따라 바뀌고, P2-1 body_fixed 자세(롤 ≤ 60°)에서는 H 편파가 수평이 아니어서 τ ≠ 0입니다. / 제안: θ·τ의 정의 위치와 자세·곡률을 어떻게 반영하는지 명시하십시오.
  의존: 없음
- ID: A-F-07 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:166 / 인용: "| 경로 높이 | 산란체·안테나 높이가 기준 대기 프로파일의 정의 범위(P.835) 안 | ConfigError(out_of_range) |" / 설명: REQ-058의 다리 감쇠 시험은 "쌍 10⁴ 표본(REQ-057과 같은 범위)과 ATM1의 대기"(rd/requirements.md:1633)를 쓰는데, 그 범위가 "산란체 z −100 ~ 3000 m"(rd/requirements.md:1600)이고 h0 = 0이면 h = −100 m입니다. P.835-7 Annex 1은 평균 해수면부터 100 km까지 정의되므로, 이 표본은 경계 조건에 따르면 거부되어야 합니다. 또한 frame.h0_m과 grid.z_m은 schema에 범위가 없습니다(src/radarsim/config/schema.py:112, 139). / 제안: 음의 높이에서 기체 프로파일을 외삽할지 거부할지 정하고, 시험 표본 범위를 경계 조건과 맞추십시오.
  의존: P.835-7의 정의 높이 범위(웹 검색 결과 https://www.itu.int/rec/R-REC-P.835-7-202408-I/en)
- ID: A-F-08 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1581 / 인용: "gases(기준 대기 P.835, 선택)" / 설명: P.835-7에는 연평균 전 지구 기준 대기, 위도대별 계절 대기, 디지털 지도가 함께 있습니다. 어느 프로파일을 쓰는지(frame 위도 37.5°에서 보간하는지 등)가 rd/assumptions_and_constraints_p2.md:149에도 정의되어 있지 않아, REQ-058의 2 % 판정 대상이 정해지지 않습니다. / 제안: 기본 프로파일과 선택 키(위도·계절)를 명시하십시오.
  의존: P.835-7 Annex 구성(웹 검색 결과, 원문 미열람)
- ID: A-F-09 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1629 / 인용: "ITU-R P.676 원문의 같은 조건 값(원문 대조 기록 `evidence_pack/p2_atmosphere/source_check/`의 표)과 2 % 안이다." / 설명: 높이 0, 2, 5, 10 km와 1.25, 5.4, 9.6 GHz의 기준값을 누가 어떤 독립 방법(원문 그림 판독, ITU 검증 예제, 별도 구현)으로 만드는지 정의되어 있지 않습니다. 사슬과 같은 Annex 1 구현으로 표를 만들면 순환 판정이 됩니다. / 제안: 기준값의 출처와 생성 방법을 수락 기준에 적으십시오.
  의존: 없음
- ID: A-F-10 / 축: 환각 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:150 / 인용: "높이 h_R(강우 높이, 기본 P.839 식 또는 설정값) 아래에서 균일하고" / 설명: P.839-4는 h_R = h0 + 0.36 km이고, h0는 위경도 디지털 지도(ZIP 자료)를 쌍선형 보간해서 얻습니다. 그래서 "식"만으로는 기본값을 정할 수 없고, 자료 파일·보간 방법·해수면 기준 높이를 타원체 높이로 바꾸는 방법(rd/assumptions_and_constraints_p2.md:164 "(타원체 높이)", P2-A1)이 정해져 있지 않습니다. / 제안: 기본 강우 높이를 자료 지도로 구할지 필수 설정값으로 둘지 정하고, 높이 기준을 명시하십시오.
  의존: P.839-4의 내용(웹 검색 결과 https://www.itu.int/rec/R-REC-P.839-4-201309-I, https://itu-rpy.readthedocs.io/en/latest/_modules/itur/models/itu839.html, 원문 미열람)
- ID: A-F-11 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1639 / 인용: "Given 강우율 −1, 강우 높이 9 km, 원문 계수 표 밖의 f_c," / 설명: REQ-001 대역 검사(src/radarsim/constants.py:12-14 L 1.0 ~ 2.0 GHz, C 4 ~ 8, X 8 ~ 12)를 통과한 f_c는 모두 P.838·P.676의 1 ~ 1000 GHz 범위 안에 있습니다. 그러므로 "표 밖 f_c"는 먼저 ConfigError("frequency_out_of_band")(src/radarsim/config/validate.py:777)로 거부되어, 기대하는 out_of_range에 도달할 수 없거나 규칙명이 충돌합니다. / 제안: 이 경우를 기존 대역 규칙으로 판정하도록 바꾸거나, 도달할 수 있는 입력으로 다시 정의하십시오.
  의존: P.838-3의 주파수 범위 1 ~ 1000 GHz(웹 검색 결과)
- ID: A-F-12 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:168 / 인용: "| 부분 블록 | 굴절률·기체·강우 각각 생략 가능(생략한 항은 0) | — |" / 설명: rd/requirements.md:1581의 "refractivity {N_s, H}(기본 P.453 기준 대기)"와 rd/assumptions_and_constraints_p2.md:143의 "기본값은 P.453 기준 대기 N_s = 315, H = 7.35 km"는, 굴절률을 생략하면 0인지 P.453 기본값인지에 대해 서로 다릅니다(예: 강우만 준 대기 블록). / 제안: 하위 블록을 생략한 경우와, 하위 블록 안의 필드를 생략한 경우의 기본값을 구분해서 적으십시오.
  의존: 없음
- ID: A-F-13 / 축: 오류 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p2.md:145 / 인용: "타원체 위 실제 직선의 높이는 선형에서 s(R − s)/(2R_e)만큼 처집니다. R = 7 km에서 약 1 m" / 설명: 처짐은 수평 이격으로 정해집니다(≈ s(R − s)/(2R_e)·(D_h/R)²). 그래서 경사 경로에서는 이 식이 과대이고, 검산하면 ATM0(수평 5 km)의 최대 처짐은 0.49 m, ATM0F는 39.2 m(식 42.2 m)입니다. / 제안: 식을 수평 이격 기준으로 고치고 예시 수치를 바꾸십시오.
  의존: 없음
- ID: A-F-14 / 축: 오류 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p2.md:179 / 인용: "경사 60° 선회(가속도 약 17 m/s²)와 경사거리 50 km에서 왕복 중 위치 차는 약 1·10⁻⁶ m, X 대역 위상 약 4·10⁻⁴ rad로 추정합니다" / 설명: 수신 위치 오차는 수신 다리에만 들어가므로 위상은 2πδ/λ = 1.9·10⁻⁴ rad이고, 4·10⁻⁴는 4πδ/λ입니다. 또한 60°는 P2-1 선회 경사각 범위(rd/assumptions_and_constraints_p2.md:99 "0 < \|φ_c\| ≤ 45°")를 넘습니다. 두 가지 모두 보수적인 방향이라 결론은 바뀌지 않습니다. / 제안: 위상 계수와 대표 기동 범위를 고치십시오.
  의존: 없음
- ID: A-F-15 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1596 / 인용: "metadata.atmosphere(모델·매개변수·장면 중심 표적의 초과 경사거리 m)" / 설명: 초과 경사거리가 펄스마다 다른데, 어느 펄스의 값인지(개구 중심 등)와 한 다리 ΔL인지 (ΔL_tx + ΔL_rx)/2인지가 정의되어 있지 않습니다. 장면 중심에 표적이 없을 때의 값도 정의되어 있지 않은데, 1605행은 이 값을 1 mm로 판정합니다. / 제안: 기준 펄스, 정의식, 기준점(표적 또는 격자 중심)을 명시하십시오.
  의존: 없음
- ID: A-F-16 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1587 / 인용: "원점 점 표적의 scattering_matrix는 [[1, 0.5], [0.5, 1]]이고" / 설명: config 계약은 원소마다 [re, im]입니다(src/radarsim/config/schema.py:189 "each element [re, im]", validate.py:311-312는 그 밖의 형식에 type_mismatch를 냅니다). 그래서 이 표기를 그대로 config로 쓰면 거부됩니다. / 제안: 기준 장면 정의를 [[[1,0],[0.5,0]],[[0.5,0],[1,0]]] 형식으로 적거나, 약식 표기라고 밝히십시오.
  의존: 없음
- ID: A-F-17 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1621 / 인용: "scene.atmosphere.rain {rate_mm_h 0 ~ 150, height_m 0 ~ 8 km}" / 설명: 경계 조건은 "0 < R_r ≤ 150 mm/h, 0 < h_R ≤ 8 km"(rd/assumptions_and_constraints_p2.md:164)로 0을 제외하므로 끝점 포함 여부가 다릅니다. rd/requirements.md:1594의 "H m(1 ~ 20 km)"도 단위(m)와 범위 표기(km)가 섞여 있습니다. / 제안: 열린·닫힌 구간과 키 단위를 한 표기로 통일하십시오.
  의존: 없음
- ID: A-F-18 / 축: 오류 / 심각도: INFO
  위치: rd/problem_statement.md:170 / 인용: "기체(산소·수증기) 감쇠는 L·C·X 대역에서 왕복 1 dB 안팎이지만, X 대역 강우(10 mm/h)는 왕복 수 dB이고" / 설명: rd/requirements.md:1619는 같은 조건을 "X 대역 기체 감쇠는 GEOM0에서 왕복 약 0.1 dB, 강우 10 mm/h(강우 높이 3 km)는 왕복 약 1.6 ~ 1.9 dB"로 적어, 기체는 10배 차이가 나고 강우는 "수 dB" 대 2 dB 미만으로 다릅니다. / 제안: 문제 정의의 수치를 기하 조건과 함께 REQ 값에 맞추십시오.
  의존: 없음

### UNVERIFIABLE
- ID: A-U-01 / 위치: rd/requirements.md:1619 ("X 대역 기체 감쇠는 GEOM0에서 왕복 약 0.1 dB") / 확인에 필요한 정보: ITU-R P.676-13 Annex 1 선 목록과 P.835-7 프로파일 원문. 개략 추정(해면 약 0.017 dB/km, 산소·수증기 규모 높이 적용)으로는 왕복 약 0.11 dB로 타당하지만, 원문 대조는 하지 못했습니다.
- ID: A-U-02 / 위치: rd/assumptions_and_constraints_p2.md:138 ("굴절률 기준 대기 ITU-R P.453-14(N_s = 315, H = 7.35 km)") / 확인에 필요한 정보: P.453-14 원문. 웹 검색으로는 P.453-10, 12, 13의 N0 = 315, h0 = 7.35 km만 확인했고(https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.453-12-201609-S!!PDF-E.pdf), -14에서 바뀌었는지와 "지상 경로에만 적용" 단서가 이 용도에 맞는지는 확인하지 못했습니다.
- ID: A-U-03 / 위치: rd/assumptions_and_constraints_p2.md:175 ("광선 휨은 Fermat 원리에 따라 광경로를 2차 크기로만 바꾸므로, 고도 ≤ 15 km·경사거리 ≤ 50 km에서 무시합니다") / 확인에 필요한 정보: 기준 광선 추적 결과(문서상 앞으로 기록할 예산). 크기 주장은 계산 없이 판정할 수 없습니다.
- ID: A-U-04 / 위치: rd/requirements.md:1587 ("방위 빔 자국을 덮는 균일 거친 면(sigma0_db −10 dB, density 10)을 따로 둡니다") / 확인에 필요한 정보: 편파 실행(HV·VH)에서 sigma0_db만 준 면의 채널별 세기 규칙(P1-2 키 조합 규칙)과 이 면의 용도·위치(원점 표적과 겹치는지). 매니페스트 밖이라 판정하지 못했습니다.

### 감사 커버리지
- 읽은 파일: rd/assumptions_and_constraints_p2.md 1 ~ 183행, rd/requirements.md 1 ~ 120행, 1570 ~ 1654행, 1760 ~ 1795행(그리고 REQ-056·059·060·061, ATT0·CRAB0·TURB0A·CURV0 ID가 있는지 grep으로만 확인), rd/problem_statement.md 165 ~ 198행, rd/clarification_log.md 60 ~ 133행, rd/assumptions_and_constraints.md 40 ~ 68행, src/radarsim/config/schema.py 55 ~ 204행, src/radarsim/signal/geometry.py 70 ~ 129행, src/radarsim/config/validate.py 307 ~ 321행과 grep 결과(대역·scattering_matrix 규칙), src/radarsim/constants.py 11 ~ 22행, review_docs/261128_sar_reference_review.md(L-08, L-09, §5.2만 grep으로 확인). 검산 스크립트: scratchpad/audit_A/atm.py, atm2.py, rain.py.
- 못 읽은 파일과 사유: ITU-R P.453-14, P.676-13, P.835-7, P.838-3, P.839-4 원문(itu.int PDF는 열지 못했고 웹 검색 요약에만 의존했습니다. 받은 P.838-3 PDF 사본은 텍스트를 추출할 도구가 없어 읽지 못했습니다). rd/requirements.md의 REQ-059 ~ REQ-061 본문은 매니페스트 밖이라 읽지 않았습니다. evidence_pack/p2_atmosphere/는 앞으로 만들 경로라 확인 대상이 아닙니다.
