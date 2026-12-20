### 발견
- ID: B-F-01 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:133 (대조 rd/requirements.md:1602) / 인용: "h = 측지(WGS84 타원체) 높이. earth_curvature가 없으면 h = h0 + z(ENU)입니다." / 설명: ATM0·ATM0F는 earth_curvature를 켜지 않습니다. 기호 정의대로 h = h0 + z를 쓰면 REQ-057이 기준으로 삼는 "측지 높이는 IF-08 측지 변환"의 실제 직선 적분과 ATM0F에서 +32.2 mm 어긋납니다. 이는 허용치 max(1 mm, 10⁻³·7.17 m) = 7.2 mm를 넘으므로, 정의를 그대로 따른 올바른 구현이 수락 기준에 떨어집니다(scratchpad audit_B/atm_check.py, ATM0는 +0.12 mm로 통과). / 제안: h를 늘 측지 변환으로 구할지, earth_curvature off에서는 h0 + z로 둘지 하나로 정하고, REQ-057 기준식도 같은 정의를 쓰게 맞추십시오.
  의존: 없음
- ID: B-F-02 / 축: 억지 / 심각도: WARN
  위치: rd/requirements.md:1602 (대조 rd/clarification_log.md:68, rd/assumptions_and_constraints_p2.md:145) / 인용: "대비 오차가 max(1 mm, 10⁻³·ΔL) 이하이다." / 설명: Q-62의 사용자 결정은 "송수신 직선 경로로 닫힌 식 적분합니다"이고, A&C는 "IF 설계에서 근사 여부를 정합니다"라고 결정을 미뤘습니다. 그런데 이 허용치에서는 선형 높이 닫힌 식이 ATM0F에서 −24.4 mm(재계산, 문서 값 약 25 mm와 일치)로 탈락하므로, 요구사항이 사용자 결정과 IF 설계 판단을 근거 없이 앞서 뒤집습니다. / 제안: 닫힌 식을 버리고 수치 적분이나 처짐 보정을 쓰기로 했다면 그 결정과 근거를 Q-62·A&C에 기록하고, 아니면 허용치를 다시 정하십시오.
  의존: 없음
- ID: B-F-03 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1605 / 인용: "진공 raw 대비 −2π f_c (ΔL_tx + ΔL_rx)/c(IF-08 예측)와 0.05 rad 안에서 같고, metadata.atmosphere의 장면 중심 초과 경사거리가 예측과 1 mm 안이다." / 설명: X 대역에서 0.05 rad는 ΔL_tx + ΔL_rx 기준 0.247 mm입니다. 같은 REQ의 경로 허용치(다리당 1 mm, ATM0F는 7.2 mm)를 위상으로 바꾸면 0.40 rad, ATM0F에서는 2.9 rad입니다. 그래서 첫 기준을 허용 한계에서 통과한 구현이 위상 기준(과 ATM0F의 1 mm metadata 기준)에서 떨어지는 상호 모순입니다. / 제안: 위상 허용치와 경로 허용치 가운데 하나를 다른 쪽에서 유도해 서로 맞추십시오.
  의존: 없음
- ID: B-F-04 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1664-1666 (대조 rd/if_list.md:476, 518) / 인용: "표적마다 피크 이동(거리·방위)이 IF-08 예측(빔 중심 펄스의 거리·거리 변화율 식을 초과 지연으로 푼 위치)과 0.1 화소 안이고" / 설명: ATM0F 미보상 영상의 지거리 이동은 7.42 m입니다. 이는 57 화소, 28.7 해상도 셀로 IF-08 규약 "점표적 칩 ±16 해상도 셀"을 벗어나므로, 참 위치 중심의 칩으로는 피크를 잴 수 없거나 "표적 칩이 격자 밖" 오류가 납니다. 칩을 예측 위치에 둘지와 격자를 넓힐지가 정의되어 있지 않습니다(ATM0는 6.5 셀이라 문제없음). / 제안: 미보상 측정의 칩 중심(예측 위치)과 격자 여유를 기준 장면 정의에 적으십시오.
  의존: 없음
- ID: B-F-05 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1670-1672 (대조 rd/if_list.md:484) / 인용: "Then  면 안 평균 σ⁰ 편향이 IF-08 예측(화소별 −(A_tx + A_rx)의 면 평균)과 ±0.05 dB 안이다." / 설명: ATM1에는 굴절률 기본값이 포함되어 미보상 영상이 지거리 약 2.29 m(6.5 해상도 셀) 밀립니다. IF-08의 면 마스크는 참 위치에서 "경계에서 3 해상도 단위 안쪽"만 깎으므로 마스크 한쪽 끝에 면이 없는 띠(약 1.2 m)가 들어갑니다. 면의 거리 폭이 정의되지 않아(ATM1 정의는 "방위 빔 자국을 덮는"만 적음) 이 편향이 0.05 dB를 넘는지 판정할 수 없습니다(폭 100 m면 약 0.05 dB). / 제안: 면의 거리 폭을 정하고, 미보상 측정의 마스크를 예측 이동만큼 옮기거나 이동보다 크게 깎도록 정의하십시오.
  의존: 없음
- ID: B-F-06 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1688 / 인용: "선회 비행(LEVEL0의 가운데에 경사 30° 선회 구간, 처리 개구가 선회 안), 5 판정 점(격자 네 모서리·중심)" / 설명: 선회 방향, 구간 길이, 표적, 격자가 정의되어 있지 않습니다. LEVEL0은 body_fixed이므로 경사 30°이면 right look 45°의 빔이 15° 또는 75°로 바뀌는데, 어느 쪽인지에 따라 기하가 크게 다르고 "격자 네 모서리"도 정할 수 없어 장면을 실행할 수 없습니다. / 제안: 선회 방향·구간 시간·롤 속도·표적·격자를 다른 기준 장면처럼 명시적으로 정의하십시오.
  의존: 없음
- ID: B-F-07 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1694-1696 / 인용: "Then  잔류 위상이 π/8 rad 이하이고 이동이 0.1 화소 이하이며, 값이 approximation_budget.json에 기록된다." / 설명: 예상값은 30° 선회·50 km에서도 약 6·10⁻⁵ rad(재계산)로 한계보다 약 6000배 작습니다. 그래서 0을 돌려주는 구현이나 Hermite 보간이 등속과 같아지는 결함도 이 기준을 통과하고, 예산 계산이 맞는지 판정하는 독립 기준값(예: ½·a·τ²의 시선 투영)이 없습니다. / 제안: 기록값을 해석 추정치와 비교하는 기준(예: 해석식 대비 ±50 %)을 더하십시오.
  의존: 없음
- ID: B-F-08 / 축: 오류 / 심각도: WARN
  위치: src/radarsim/imaging/delay_model.py:59-60 / 인용: "dr_m = abs(float(np.mean(tau_e[sel, j] - tau_s[sel, j]))) * C0 / 2.0" / "shift_max = max(shift_max, dx_m / az_dx, dr_m / rg_dy)" / 설명: dr_m은 경사거리 이동인데 지면 격자 간격(rg_dy = min(dx, dy))으로 나눕니다. 그래서 지거리 화소 이동 dr_m/(sin θ_i·rg_dy)를 sin θ_i 배(look 45°에서 0.71, 15°에서 0.26) 작게 잡고, 주석의 "conservative"와 반대입니다. REQ-060은 이 예산을 넓히는 것이라 같은 단위 혼용이 옮겨질 수 있습니다. / 제안: 거리 이동은 지거리로 투영한 뒤 화소로 바꾸거나, 경사거리 화소로 일관되게 나누십시오.
  의존: 없음
- ID: B-F-09 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:2025 (대조 rd/requirements.md:1813, rd/if_list.md:381) / 인용: "Then  ‖SLC_gpu − SLC_cpu‖ / ‖SLC_cpu‖ ≤ 1e-4이고, GPU 두 실행의 SLC sha256이 같다." / 설명: P2-2는 IF-04 raw 지연·진폭과 IF-06 화소별 감쇠 복원(IF-06에는 GPU 경로가 있음)을 바꿉니다. 그런데 REQ-061은 SLC만 비교하므로, REQ-023의 GPU 반복 "raw·slc 비트 동일"과 보상 σ⁰(cal_map)의 CPU/GPU 등가가 대기 장면에서 확인되지 않습니다. / 제안: 등가 기준에 raw 비트 동일과 보상 true 실행의 σ⁰(또는 cal_map) 등가를 더하십시오.
  의존: 없음
- ID: B-F-10 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p2.md:168 (대조 rd/requirements.md:1581, 1585) / 인용: "| 부분 블록 | 굴절률·기체·강우 각각 생략 가능(생략한 항은 0) | — |" / 설명: 요구사항은 "refractivity {N_s, H}(기본 P.453 기준 대기)"이고 ATM0는 "굴절률 기본값"을 쓰지만, A&C는 생략한 항을 0으로 둡니다. 굴절률을 생략한 ATM0가 대기 지연 0인지 P.453 기본값인지가 갈리고, 0이면 "≥ 5 화소" 대조가 실패합니다. 기체(gases "선택")의 기본도 같은 문제입니다. / 제안: 블록 생략(0)과 블록 안 키 생략(기본값)을 구분해 적고, ATM0 config의 키를 명시하십시오.
  의존: 없음
- ID: B-F-11 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1585 / 인용: "근거리·원거리 차는 약 0.3 m입니다." / 설명: 같은 식(N_s 315, H 7.35 km)으로 재계산하면 지거리 −400/+400 m 표적의 ΔL은 1.5525 m / 1.6817 m라 차가 0.13 m입니다. 지거리 이동은 2.293 / 2.292 m로 거의 같고, 0.3 m는 왕복 합(0.26 m)을 한 다리 값 1.6 m와 섞은 것으로 보입니다. / 제안: 값을 한 다리 기준 0.13 m로 고치거나 어떤 기준인지 밝히십시오.
  의존: 없음
- ID: B-F-12 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1587 (대조 rd/assumptions_and_constraints_p2.md:150) / 인용: "예상 왕복 감쇠는 HH 약 1.9 dB, VV 약 1.6 dB입니다." / 설명: 이 값은 P.838-3의 10 GHz 계수(kH 0.01217, αH 1.2571, kV 0.01129, αV 1.2156)를 경로 경사 0°로 쓴 강우 왕복 값 1.87 / 1.57 dB와 같습니다. A&C가 정한 경사 결합 식을 45° 경로에 쓰면 1.79 / 1.65 dB로 HH−VV 차가 0.29에서 0.15 dB로 줄어듭니다(9.65 GHz에서는 더 작음). / 제안: 예상값을 문서의 결합 식과 f_c 9.65 GHz로 다시 계산하십시오(Unvalidated 표기는 유지).
  의존: 없음(계수 확인: https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.838-3-200503-I!!MSW-E.docx, https://propagation.ece.gatech.edu/ECE6390/project/Fall2012/Team09/Team9GeoSatTech_website_FINAL/SatCom%20website/refrences/SpecificAttenuationModel.pdf 검색 결과 대조)
- ID: B-F-13 / 축: 오류 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p2.md:179 / 인용: "왕복 중 위치 차는 약 1·10⁻⁶ m, X 대역 위상 약 4·10⁻⁴ rad로 추정합니다" / 설명: 위치 차 ½·a·τ² = 9.45·10⁻⁷ m는 수신 다리 하나에만 생기므로 위상은 2π·δ/λ = 1.9·10⁻⁴ rad입니다. 4·10⁻⁴ rad는 4π를 써서 2배 크게 잡은 값입니다(보수적이지만 식이 틀림). / 제안: 위상 추정을 1.9·10⁻⁴ rad(시선 투영 ≤ 1)로 고치십시오.
  의존: 없음
- ID: B-F-14 / 축: 억지 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p2.md:179 (대조 rd/assumptions_and_constraints_p2.md:99) / 인용: "경사 60° 선회(가속도 약 17 m/s²)와 경사거리 50 km에서" / 설명: 선회 경사각 경계는 "0 < |φ_c| ≤ 45°"라 60° 선회는 생성할 수 없는 조건이고, REQ-060은 30°로 판정합니다. 가정의 상한 추정 조건이 지원 범위나 시험 조건과 맞지 않습니다. / 제안: 추정 조건을 지원 상한 45°(가속도 9.81 m/s²)로 맞추십시오.
  의존: 없음
- ID: B-F-15 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1699 / 인용: "Then  차가 경사거리 화소의 0.1 이하이고 approximation_budget.json에 기록된다." / 설명: BP 격자는 지면 격자라 "경사거리 화소"(해상도/2, 표본 간격 c/2f_s 등)가 정의되어 있지 않습니다. 재계산한 휨 광선 대 직선의 광경로 차는 최대 약 9 mm(고도 500 m·경사거리 50 km)입니다. 해상도/2(12.5 mm)이면 0.72로 통과하지만, 정의에 따라 판정 여유가 달라집니다. / 제안: 화소 단위를 식으로 정의하십시오.
  의존: 없음
- ID: B-F-16 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1675 (대조 src/radarsim/schemas/metadata.schema.json:77) / 인용: "metadata.assumptions에 P2-2 문장이 있으며" / 설명: metadata 스키마와 IF-07의 키 이름은 model_assumptions이고 assumptions 키는 없습니다. 요구사항 문구대로 시험을 쓰면 없는 키를 찾습니다. / 제안: metadata.model_assumptions로 고치십시오.
  의존: 없음
- ID: B-F-17 / 축: 오류 / 심각도: INFO
  위치: rd/if_list.md:299 (대조 src/radarsim/signal/geometry.py:88, rd/assumptions_and_constraints_p2.md:127) / 인용: "왕복 중 이동(송신·수신 시각의 플랫폼 위치)과 펄스 내 이동을 함께 포함하고" / 설명: 코드는 "receive at p_k + v_k tau (constant velocity over the echo)"이고 P2-A10도 등속 모델이라고 적습니다. 가속이 있는 P2-1 궤적에서는 IF-04 계약의 "수신 시각의 플랫폼 위치"가 실제 동작과 다릅니다. / 제안: IF-04 문구를 "등속 외삽한 수신 위치(P2-A10)"로 고치십시오.
  의존: 없음
- ID: B-F-18 / 축: 모호함 / 심각도: INFO
  위치: rd/assumptions_and_constraints.md:61 / 인용: "감쇠는 레이더 방정식 손실 항 L의 상수로만 반영" / 설명: P2-2에서 경로 감쇠를 더한 뒤 radar.loss_db L에 대기 손실이 포함되어 있다고 볼지(이중 계상)와 A4의 상태가 어느 문서에도 갱신되어 있지 않습니다. / 제안: 대기 블록이 있으면 L에 대기 손실을 넣지 않는다는 규약을 P2-2 Constraints에 적고 A4 상태를 갱신하십시오.
  의존: 없음
- ID: B-F-19 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1621 (대조 rd/assumptions_and_constraints_p2.md:164) / 인용: "scene.atmosphere.rain {rate_mm_h 0 ~ 150, height_m 0 ~ 8 km}" / 설명: A&C 경계는 "0 < R_r ≤ 150 mm/h, 0 < h_R ≤ 8 km"로 0을 뺍니다. 강우율 0과 높이 0의 허용 여부가 문서 사이에서 다릅니다. / 제안: 한쪽에 맞추십시오.
  의존: 없음
- ID: B-F-20 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:2022 (대조 rd/requirements.md:1381) / 인용: "Then  raw(있으면)·SLC·σ⁰ sha256과 GEOREG0 정답 지도 다섯의 sha256이 변경 전 기록과 모두 같다." / 설명: 회귀 대상 ATT0의 산출물은 "raw, slc, platform_attitude"라 σ⁰가 없는데, σ⁰ 해시에는 "있으면" 조건이 없습니다. / 제안: "σ⁰(있으면)"으로 적거나 회귀 config의 산출물을 고정하십시오.
  의존: 없음

### UNVERIFIABLE
- ID: B-U-01 / 위치: rd/assumptions_and_constraints_p2.md:166, rd/requirements.md:1600·1633 / 확인에 필요한 정보: 경계는 "산란체·안테나 높이가 기준 대기 프로파일의 정의 범위(P.835) 안"인데, REQ-057·058 표본은 "산란체 z −100 ~ 3000 m"입니다. P.835-7 기준 대기의 높이 정의 범위(0 km부터인지)를 알아야 ATM1 대기로 이 표본을 쓰는 REQ-058이 out_of_range와 충돌하는지 판정할 수 있습니다.
- ID: B-U-02 / 위치: rd/requirements.md:1629 / 확인에 필요한 정보: "ITU-R P.676 원문의 같은 조건 값"이 P.835 기준 대기 높이 2·5·10 km와 1.25·5.4·9.6 GHz에서 원문 표로 실제 있는지. 원문에 표가 없으면 기준값의 출처가 독립 계산이어야 합니다(`evidence_pack/p2_atmosphere/source_check/`는 아직 없을 수 있고 열람하지 않음).
- ID: B-U-03 / 위치: rd/assumptions_and_constraints_p2.md:138 / 확인에 필요한 정보: P.453-14 기준 대기(N_s 315, H 7.35 km), P.676-13, P.835-7, P.838-3, P.839-4의 판·식 번호와 기체 감쇠 "GEOM0에서 왕복 약 0.1 dB"(rd/requirements.md:1619). 원문을 열람할 수 없어 판정을 보류합니다(P.838-3의 10 GHz 계수만 B-F-12에서 대조함).

### 감사 커버리지
- 읽은 파일: rd/requirements.md 1369 ~ 1712, 1764 ~ 1831, 1979 ~ 2036행; rd/assumptions_and_constraints_p2.md 전체(1 ~ 183행); rd/problem_statement.md 160 ~ 198행; rd/clarification_log.md 55 ~ 133행; rd/assumptions_and_constraints.md A1 ~ A10행(58 ~ 67행, 검색); rd/if_list.md 282 ~ 527행(IF-04 ~ IF-08); src/radarsim/imaging/delay_model.py 전체; src/radarsim/signal/geometry.py 84 ~ 117행(two_way_delay); src/radarsim/config/schema.py 55 ~ 174행; src/radarsim/schemas/metadata.schema.json(model_assumptions 검색).
- 계산 확인: scratchpad audit_B/atm_check.py(타원체 직선 ΔL 수치 적분, 닫힌 식·h0 + z 오차, 이동 화소, 위상 환산, 선회 가속 위상, 구면 성층 Snell 광선 추적), audit_B/rain_check.py(P.838 결합 식).
- 못 읽은 파일과 사유: ITU-R P.453/P.676/P.835/P.839 원문(열람 불가, UNVERIFIABLE로 분류). evidence_pack/p2_atmosphere/·reports/geometry/approximation_budget.json(매니페스트 밖). rd/if_list.md IF-01·IF-02·IF-09 이후 절(매니페스트의 IF-04 ~ IF-08 범위 밖).
