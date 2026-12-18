# Assumptions and Constraints — P1 (장면·전자기 충실도)

> 근거: `rd/problem_statement.md`의 P1-3 절, `rd/clarification_log.md` Q-16 ~ Q-21, `review_docs/261128_sar_reference_review.md` §5.2 P1-3(M-06, L-16).
> P0 가정·제약(`rd/assumptions_and_constraints.md`)은 그대로 적용합니다. 이 파일은 P1에서 더하는 항목만 둡니다. P0 파일은 다른 세션이 소유하므로 따로 둡니다.
> 기호: ρ_r = c/(2B) 경사거리 해상도 단위, ρ_az = λ/(2Ψ) 방위 해상도 단위, θ_loc = 국부 입사각, n̂ = 면 법선, n̂_sp = 경사면(LOS와 비행 방향이 펼치는 면)의 법선, B⊥ = 수직 기선, k_z = 4πB⊥/(λ·R·sin θ).

## Constraints

- **Traceability:** 스페클과 탈상관은 부산란체의 위치·위상·σ·변위로만 만듭니다. 결상 후 영상에 곱하거나 더하는 경로는 만들지 않습니다(REQ-025).
- **Regression:** P1-3의 새 설정 키를 쓰지 않은 config는 raw·SLC·σ⁰가 P0 구현과 비트 동일해야 합니다. 새 난수는 키를 쓸 때만 뽑습니다.
- **Reproducibility:** 새 난수(텍스처, 미세 군집, 변위)는 호스트의 seed 고정 난수 스트림에서 만듭니다. 그래서 REQ-023의 CPU·GPU 등가와 실행 간 재현성이 그대로 적용됩니다.
- **Scene identity (IF 설계 결정 P1-D1):** 3D·texture·microstructure 면이나 scene.seed가 있는 config는 부산란체 개수를 궤적과 무관한 셀 ρ_r·ρ_az(c/2B · λ/2Ψ)로 정합니다. 면 위 실제 셀 면적 ρ_r·ρ_az/|n̂·n̂_sp|는 이 값 이상이므로 셀당 density개 이상이 보장됩니다. P0 형식 면만 있고 scene.seed가 없으면 P0 규칙(지상 셀, 궤적 의존)을 유지합니다.
- **Accuracy (P1-3 수락 허용치, 가정 P1-A7):**
  - 상관 크기 |γ|: 예측 대비 ±0.05. 독립 셀 10⁴개면 추정 표준편차가 0.01 이하라서, 남는 여유는 모델 근사에 씁니다.
  - 다중 look ENL: N ± 0.1·N. 단일 look은 REQ-009와 같이 1.0 ± 0.15입니다.
  - 방사량(β⁰ 평균): ±0.5 dB(REQ-021과 같음).
  - K-분포: K-S p ≥ 0.05(독립 표본 ≥ 2000), 모멘트 추정 ν̂는 ±25%입니다. ν̂는 독립 장면 4개(약 2·10⁴ 패치)를 합쳐 판정합니다(Q-23). 장면 하나(약 4900 패치)면 ν = 4에서 ν̂ 표준편차가 약 0.5라서, 사슬이 정상이어도 seed의 5~10%가 범위를 벗어납니다.
  - 간섭 위상의 높이 기울기: k_z 대비 ±5%. 수평면의 평균 위상: |φ̄| ≤ 0.05 rad.
  - 분할 독립성(L-16): ENL 차 ≤ 0.1, 평균 β⁰ 차 ≤ 0.2 dB.
- **Memory:** 부산란체 총수 상한 10⁷개(P0의 `MAX_SUB_SCATTERERS`)는 미세 군집의 미세점까지 셉니다.

## Boundary Conditions

| 항목 | 범위 | 범위 밖 동작 |
|---|---|---|
| 평면 다각형 꼭짓점 | [M, 3] float64 m, M ≥ 3, 동일 평면 오차 ≤ 1 mm, 단순 다각형 | SceneError("non-planar polygon" 또는 "invalid polygon") |
| density | 해상도 셀당 정수 ≥ 10. 스페클 통계 수락(K-S, ν̂)은 density 40에서 판정(Q-22) | SceneError(P0와 같음) |
| 레이더를 등지는 면 | 펄스별로 n̂·LOS ≤ 0이면 그 펄스 기여 0 | 오류 아님 |
| 텍스처 ν | [0.5, 100] | ConfigError(out_of_range) |
| 텍스처 패치 한 변 L | > 0 m. K-분포 수락은 L ≥ 4·ρ_az에서만 판정 | ConfigError(out_of_range) |
| 미세 군집 M | 정수 [2, 64] | ConfigError(out_of_range) |
| 미세 군집 크기 D = (D_u, D_v, D_n) | 각 ≥ 0 m. 분포면: 면 내 두 성분 각 ≤ 0.5·min(ρ_r, ρ_az). 점표적: 세 성분 각 ≤ max(ρ_r, ρ_az)(고립 표적 시험용, IF 설계 결정 P1-D2, Q-22로 개정) | ConfigError(microstructure_too_large) |
| 변위 σ = (σ_x, σ_y, σ_z) | 각 ≥ 0 m, 유한 | ConfigError(out_of_range) |
| 수직 기선 B⊥ | 0 ≤ B⊥ < 임계 기선 B⊥c = B·R·tan θ_loc / f_c | 임계 이상이면 경고 `BASELINE_ABOVE_CRITICAL`(예측 γ = 0) |

## Assumptions

| ID | 가정 | 근거 | 상태 |
|---|---|---|---|
| P1-A1 | 부산란체는 등방성 점입니다. 면의 앞뒤만 법선으로 가립니다(펄스별 halfspace). 다른 물체의 그림자·다중 반사는 없습니다. | Q-18, P1-1을 범위 밖으로 둠 | Unvalidated |
| P1-A2 | σ⁰는 실제 면적(기울어진 면의 참 면적) 1 m²당 값이고 입사각에 무관합니다. | 각도 의존성은 P1-2 | Unvalidated |
| P1-A3 | 두 촬영은 같은 레이더 설정과 평행한 직선 궤적을 씁니다. 두 SLC를 같은 지상 격자에 결상하므로 영상 정합이 필요 없고, 지구 평면 위상은 BP가 화소별로 제거합니다. | Q-16, BP 격자 정의(REQ-006) | Unvalidated |
| P1-A4 | 텍스처는 면 좌표의 한 변 L 정사각 패치마다 독립인 감마 변수 τ(평균 1, 형상 ν)입니다. 패치 안의 부산란체 σ에 τ를 곱합니다. | Q-21 | Unvalidated |
| P1-A5 | 미세 군집은 면 좌표 상자 D 안에 균일하게 뿌린 미세점 M개입니다. 위상은 점마다 독립 균일 난수이고, 부산란체 σ를 M개가 똑같이 나눠 가집니다. | Q-19 | Unvalidated |
| P1-A6 | 촬영 간 변위는 점(미세점 포함)마다 독립인 영평균 가우시안입니다. 위상·σ는 바꾸지 않고, 촬영 안에서는 장면이 정지해 있습니다. | Q-20 | Unvalidated |
| P1-A7 | 위 Accuracy 허용치는 제안값입니다. 사용자 확인 전까지 수락 판정에 쓰되, 활용처가 정해지면 함께 개정합니다. | 이 문서 | Unvalidated |
| P1-A8 | 균질 분포면에서 두 영상의 상관은 공유 파수 영역의 겹침으로만 정해집니다. 미세 군집 구조는 높이 폭이 있을 때만 기선 상관을 바꿉니다. | clarification_log P1-3 해설 | Unvalidated(REQ-019 수락 3이 확인) |

---

# P1-2 추가 — 물리 산란 모델과 편파 (2026-12-07)

> 근거: `rd/problem_statement.md`의 P1-2 절, `rd/clarification_log.md` Q-24 ~ Q-27, `review_docs/261128_sar_reference_review.md` §5.2 P1-2(L-14, L-15, L-19). 독립 감사 반영: `review_docs/261207_2012_fresh_eyes_audit.md`(F-001 ~ F-025).
> 기호: k = 2π/λ(파수), s = 면 높이 rms(m), l = 상관 길이(m), θ_loc = 펄스별 국부 입사각, ε = ε′ − jε″(시간 규약 e^{jωt}, ε″ ≥ 0), m_v = 체적 수분(cm³/cm³), S = 2×2 복소 산란 행렬(BSA 기준), σ⁰_pq = 채널 pq의 후방 산란 계수(선형), k̂ = −LOS(레이더 → 산란체; 기존 계약의 LOS는 산란체 → 레이더). 편파 방위각은 θ_or, 거리·방위 경사는 η·ω, look 각은 φ로 씁니다(상관 γ, 입사각 θ와 구분).
> 출처: SPM 계수 R_s·R_p와 σ⁰식은 Ulaby·Long(2014) 및 Hajnsek 외(2003, X-Bragg 논문의 Bragg 계수), Oh는 Oh·Sarabandi·Ulaby(1992, IEEE TGRS 30(2)), 토양 유전율은 Hallikainen 외(1985, IEEE TGRS GE-23(1)), 물 유전율은 Klein·Swift(1977, IEEE TAP 25(1)), 물 유전율 독립 대조는 Meissner·Wentz(2004, IEEE TGRS 42(9)), 지형 경사와 편파 방위각의 관계는 Lee·Schuler·Ainsworth(2000, IEEE TGRS 38(5)), 원편파 방위각 추정량은 Lee 외(2002, IEEE TGRS 40(1))입니다. 식 번호·쪽은 구현 전에 원문에서 확인해 evidence에 기록합니다(P1-A13).

## Constraints

- **Traceability:** 채널별 세기·위상은 부산란체의 채널별 복소 진폭과 펄스별 국부 입사각에서만 나옵니다. 결상 후 채널에 곱하는 보정 경로는 만들지 않습니다(REQ-025).
- **Regression:** P1-2의 새 설정 키(radar.polarization, 면의 scattering·material, 정준 표적의 orientation_deg, 점표적의 scattering_matrix)를 쓰지 않은 config는 P1-3 구현과 raw·SLC·σ⁰가 비트 동일해야 합니다. 새 난수는 키를 쓸 때만 뽑습니다. 판정 기준은 P0 기준 config 5종 해시와, P1-2 코드 변경 전에 기록하는 P1-3 수락 장면 config 6종 해시입니다(REQ-028).
- **편파 기준:** 후방 산란 정렬(BSA) 기준입니다. h = ẑ × k̂ / |ẑ × k̂|, v = h × k̂입니다. 상호성 S_hv = S_vh를 강제합니다.
- **채널 간섭성:** 부산란체의 채널별 복소 진폭은 장면 seed에서만 정합니다. φ′·φ″는 IF-09가 scene 스트림과 따로 만든 전용 스트림에서 채널과 무관하게 항상 같은 순서·개수로 뽑습니다. 열잡음 스트림은 채널마다 독립으로 유도합니다. 유도식(SeedSequence 경로)은 IF-09 설계에서 고정합니다.
- **모델 선택:** 면은 sigma0_db(편파 무관 상수, P0·P1-3 방식)와 scattering(+material) 중 정확히 하나를 가집니다. scattering 면, 점표적 scattering_matrix, 정준 표적 orientation_deg는 radar.polarization이 있어야 씁니다. 거부 규칙은 아래 경계 조건표에 있습니다.
- **재질 × 모델:** Oh는 맨땅 토양 측정에서 만든 경험식이라 soil에만 씁니다. SPM은 모든 재질에 쓰고, metal은 도체 극한 계수를 씁니다. water는 SPM 면의 재질로만 쓰며, 해면 파랑 스펙트럼은 P1-5입니다.
- **펄스별 평가:** σ⁰_pq와 SPM 위상은 그 펄스의 실제 플랫폼 위치에서 구한 θ_loc로 평가합니다(REQ-008 원칙).
- **평가 독립성:** IF-08의 예측(σ⁰_pq(θ), 유전율, 프레넬, 편파 방위각)은 사슬 모듈을 import하지 않는 독립 기준식으로 계산합니다. 계수표도 IF-08이 원문에서 따로 옮깁니다.
- **출처 기록:** 계수표(Hallikainen 계수, ITU-R P.2040-4 콘크리트·아스팔트 계수)는 출처에서 옮기고, 표 번호·쪽과 함께 evidence에 기록합니다. 출처를 확인하지 못한 재질은 이름 목록에서 뺍니다. 원문 대조 전 값은 Unvalidated로 표시합니다(P1-A13, 대조 결과는 `evidence_pack/p1_scattering/p1a13_source_check/`, 반영 결정은 Q-28).
- **Accuracy (P1-2 수락 허용치, 가정 P1-A14):** REQ-026 ~ REQ-030의 모든 허용치입니다.
  - 프레넬: |R_v(θ_B)| ≤ 1e-9, 격자 최솟값 위치 θ_B ± 0.01°, R(0) 오차 ≤ 1e-12.
  - SPM 도체 극한 비: metal ±1e-9 dB, ε = 10¹⁰ ±0.01 dB. s 두 배: 6.02 ± 0.01 dB.
  - 유전율: 토양은 IF-08 독립 옮김 대비 상대 오차 ≤ 1e-12(측정값 대비 편차는 기록만). 물은 L 대역 Klein-Swift 원문 값 대비 ±2 %, C·X 대역 Meissner·Wentz(2004) 대비 ±10 %. 콘크리트·아스팔트는 출처 값과 일치.
  - 채널 σ⁰ 평균: 모델 예측 대비 ±0.5 dB(REQ-021과 같음). 독립 셀 2000개면 평균의 표준편차가 약 0.1 dB입니다.
  - 채널 세기 비: ±0.3 dB. 동일 편파 비(σ⁰_hh/σ⁰_vv)는 두 채널이 같은 위상 φ에서 나와 상관(|ρ| = 1이면 완전 상관)이므로 평균 오차가 상쇄됩니다. 교차 편파 비(σ⁰_hv/σ⁰_vv)는 HV가 독립 위상 φ″라 상쇄되지 않습니다. 그래서 독립 셀을 10⁴개 이상 쓰고(비의 표준편차 약 0.06 dB), 2000개면 seed의 약 3 %가 ±0.3 dB를 벗어납니다.
  - 동일 편파 위상 arg⟨s_hh s_vv*⟩: 예측 대비 ±5°.
  - 채널 상관: SPM |γ_hhvv| ≥ 0.98. 반사 대칭 면 |γ_hhhv| ≤ 0.05. rho_hhvv = 0.5면 |γ_hhvv| = 0.50 ± 0.05. 잡음 영역 HV·VH |γ| ≤ 0.05. 모두 독립 셀 ≥ 10⁴(무상관 |γ̂| 편향 약 0.009, 표준편차 약 0.005).
  - 정준·점 표적: 삼면각 |s_hh|²/|s_vv|² 0 ± 0.1 dB와 위상 0 ± 5°, 삼면각 HH 피크 canonical_rcs ±0.5 dB, 이면각(ψ = 0°) 위상 180 ± 5°와 HV ≤ HH −40 dB, 이면각(ψ = 22.5°) |s_hv|²/|s_hh|² 0 ± 0.2 dB, 점표적 세기비 ±0.1 dB·위상 ±5°, Pauli 교차 성분 ≤ −30 dB.
  - 편파 방위각: Lee(2000) 예측 대비 ±2°. 기울어진 면 β⁰: 회전 후 예측 대비 ±0.5 dB. 회전 후 HV/VV 비 ±0.5 dB. 수평 SPM 면 σ⁰_hv ≤ σ⁰_vv −40 dB.

## Boundary Conditions

| 항목 | 범위 | 범위 밖 동작 |
|---|---|---|
| radar.polarization | {HH, HV, VH, VV} | ConfigError(invalid_choice) |
| scattering.model | {spm, oh} | ConfigError(invalid_choice) |
| 수치 필드 전반 | 유한 실수 | ConfigError(non_finite) |
| s, l | s > 0, l > 0 | ConfigError(out_of_range) |
| SPM 거칠기 | ks < 0.3. gaussian은 √2·s/l < 0.3도(exponential은 rms 기울기가 정의되지 않아 ks만). correlation ∈ {gaussian, exponential}, 필수 | ConfigError(model_out_of_validity) / ConfigError(invalid_choice) |
| Oh 거칠기 | 0.1 ≤ ks ≤ 6.0. corr_length_m이 있고 kl이 Oh 자료 범위 [2.6, 19.7] 밖이면 경고(Oh는 l을 쓰지 않음). 토양 m_v가 Oh 자료 범위 [0.09, 0.31] 밖이면 경고(Oh 1992 p. 376, Q-28) | ConfigError(model_out_of_validity) / 경고 `OH_KL_OUTSIDE_DATA`, `OH_MV_OUTSIDE_DATA` |
| Oh 재질 | soil만 | ConfigError(model_out_of_validity) |
| 국부 입사각 θ_loc | 면이 레이더를 향하는 펄스(n̂·LOS > 0)만으로 범위를 구함. SPM 0° ~ 70°, Oh 10° ~ 70°. 등지는 펄스는 기여 0(P1-3)이고 검사에서 뺌. Oh는 θ_loc 최솟값이 20° 미만이면 경고(원문: 간섭 성분이 없어 매끈한 면은 20° 미만에 맞지 않음, Q-28) | ConfigError(model_out_of_validity) / 경고 `OH_LOW_INCIDENCE` |
| 면 키 조합 | sigma0_db와 scattering 중 정확히 하나. scattering에는 material 필요 | 둘 다: ConfigError(conflicting_fields) / 둘 다 없음·material 없음: ConfigError(missing_required) |
| material 단독 | scattering 없는 material | ConfigError(missing_required, key = scattering) |
| 편파 전용 키 | scattering 면, scattering_matrix, orientation_deg는 radar.polarization 필요 | ConfigError(missing_required, key = radar.polarization) |
| 토양 m_v | [0, 0.5] cm³/cm³ | ConfigError(out_of_range) |
| 토양 모래·점토 비율 | 각 [0, 100] %, 합 ≤ 100 % | ConfigError(out_of_range) |
| Hallikainen 주파수 | 쓰는 행은 2차 출처 둘 이상이 일치하는 1.4·6·8·10 GHz뿐(Q-28, P1-A17). 1.4 ~ 10 GHz는 이웃 행 사이 계수를 주파수에 대해 선형 보간. 1.0 ≤ f_c < 1.4 GHz면 1.4 GHz 행, 10 < f_c ≤ 12 GHz면 10 GHz 행으로 외삽하고 경고. f_c < 1.0 GHz와 12 GHz 초과는 REQ-001이 먼저 거부(frequency_out_of_band) | 경고 `DIELECTRIC_EXTRAPOLATED` |
| 물 주파수 | Klein-Swift는 1.43 GHz에서 적합했고 X 대역 아래 정확도를 밝힘(원문 p. 111). f_c ≥ 8 GHz면 경고 | 경고 `DIELECTRIC_EXTRAPOLATED` |
| 물 염도·온도 | 입력 범위는 염도 [0, 40] ‰, 온도 [0, 40] °C. S = 0은 증류수 식 (8), S > 0은 해수 식 (13)–(18). 원문 적합 범위(염도 4–35 ‰, 측정 온도 5–30 °C) 밖인 S > 0이나 T는 외삽으로 경고(Q-28) | 범위 밖: ConfigError(out_of_range) / 적합 범위 밖: 경고 `DIELECTRIC_EXTRAPOLATED` |
| 사용자 지정 ε | [ε′, ε″], ε′ ≥ 1, ε″ ≥ 0 | ConfigError(out_of_range) |
| 재질 이름 | {soil, water, concrete, asphalt, metal}(출처를 확인하지 못한 재질은 뺌). name 필드가 없으면 | ConfigError(invalid_choice) / ConfigError(missing_required) |
| 복소수 표기 | [실수부, 허수부] 두 원소 목록 | ConfigError(type_mismatch) |
| rho_hhvv | |ρ| ≤ 1 | ConfigError(out_of_range) |
| 점표적 scattering_matrix | 2×2, 원소마다 [re, im], S_hv = S_vh(상대 오차 ≤ 1e-12), 0이 아닌 원소 하나 이상 | ConfigError(non_reciprocal) / ConfigError(degenerate_parameter) |
| orientation_deg | dihedral만. 유한 실수(시선축 회전 ψ, 도) | 다른 형상: ConfigError(unknown_key) / 비유한: ConfigError(non_finite) |

## Assumptions

| ID | 가정 | 근거 | 상태 |
|---|---|---|---|
| P1-A9 | 안테나 패턴·이득·보정 상수는 H·V 송수신에 같습니다. 편파 순도는 완전하고(누화 0), 채널 간 이득·위상 불균형은 없습니다. | Q-24, 누화·불균형은 P2-3·P2-4 | Unvalidated |
| P1-A10 | 분포면의 채널별 복소 진폭은 부산란체마다 다음과 같이 만듭니다. a_hh = √(σ_hh/N)·e^{jφ}, a_vv = √(σ_vv/N)·(ρ*·e^{jφ} + √(1−|ρ|²)·e^{jφ′}), a_hv = a_vh = √(σ_hv/N)·e^{jφ″}. φ는 P0의 위상, φ′·φ″는 장면 seed의 전용 스트림입니다. 그러면 ⟨a_hh·a_vv*⟩ = ρ·√(σ_hh·σ_vv)/N이고, 많은 부산란체의 합은 HH-VV 상관 ρ, 교차 편파와 동일 편파 상관 0(반사 대칭)인 복소 가우시안이 됩니다. 텍스처 τ와 미세 군집 분할은 모든 채널에 같게 적용합니다. | Q-24, P1-A4·P1-A5 | Unvalidated |
| P1-A11 | SPM의 HH-VV 상관은 ρ = R_s·R_p*/|R_s·R_p|(크기 1, 위상은 Bragg 계수비)입니다. Oh는 세기만 주므로 ρ를 면 설정 `rho_hhvv`(복소, |ρ| ≤ 1, 기본값은 같은 θ_loc·ε의 SPM 위상과 크기 1)로 둡니다. | Q-25, Oh 1992 | Unvalidated |
| P1-A12 | 기울어진 면은 국부 입사면(n̂와 k̂가 펼치는 면) 기준의 산란 행렬을 계산한 뒤, 그 면과 레이더 h/v 기준 사이의 회전각으로 레이더 기준에 옮깁니다. 이 회전이 방위 경사의 편파 방위각 이동(Lee 2000)을 만듭니다. 회전 뒤 VV 세기는 국부 값보다 작아집니다(ω = 20°, look 45°에서 약 1.0 ~ 1.1 dB). | Q-25, Lee 2000 | Unvalidated |
| P1-A13 | 다음은 원문 대조 전에는 Unvalidated입니다. Hallikainen 계수표와 원문 측정값, 콘크리트·아스팔트 고정 유전율과 출처, Oh 유효 범위(ks 0.1 ~ 6.0, kl 2.6 ~ 19.7)와 θ 10° ~ 70°, Klein-Swift 적합 염도·온도 범위, Lee 2000·2002의 식(경사 관계식, 원편파 추정량과 접기 규칙), Ulaby·Long·Hajnsek의 SPM 식 번호. L 대역(1.0 ~ 1.4 GHz)은 Hallikainen 자료 범위 밖이라 1.4 GHz 계수로 외삽합니다. **대조 결과(2026-12-08, `evidence_pack/p1_scattering/p1a13_source_check/`):** 원문으로 확인한 것은 Oh 1992 식(식 4–10, pp. 376–377)과 범위, Klein-Swift ε_∞ = 4.9, Meissner-Wentz 독립 대조(C·X 대역 1–2 % 이내), ITU-R P.2040-4 Table 3(콘크리트 p. 25, 아스팔트 p. 26)입니다. SPM σ⁰ 상수와 R_s·R_p는 유도·Ulaby·Long 동반 코드·Hajnsek 2001 학위논문(식 6.2)으로 확인했습니다. Hallikainen 계수표와 Lee 2000·2002 식은 원문을 열람하지 못해 Unvalidated로 남습니다(2차 출처는 서로 일치, Hallikainen 4·12–18 GHz 행은 단일 출처, 6 GHz ε″ c1 부호 불일치). 원문이 드러낸 설계 차이(Klein-Swift 적합 범위 염도 4–35 ‰·약 5–30 °C·1.43 GHz와 S = 0 별도 식, Oh 적용 범위 m_v 0.09–0.31·매끈한 면 20° 미만 부적용)와 콘크리트·아스팔트 ITU 식 계산, Hallikainen 행 선택은 Q-28로 설계에 반영했습니다. | Q-26, 감사 U-A01 ~ U-A04, U-B01 ~ U-B02 | 부분 확인(Hallikainen·Lee는 Unvalidated) |
| P1-A14 | 위 P1-2 Accuracy 허용치는 제안값입니다. 사용자 확인 전까지 수락 판정에 쓰되, 활용처가 정해지면 함께 개정합니다. | 이 절 | Unvalidated |
| P1-A15 | 정준 표적은 완전 도체이고 이론 산란 행렬(BSA)을 씁니다. 삼면각·평판·구 diag(1, 1), 이면각 [[cos 2ψ, sin 2ψ], [sin 2ψ, −cos 2ψ]]이며, 크기는 기존 canonical_rcs(REQ-009)로 둡니다. 편파 무관 실행(polarization 없음)의 점·정준 표적은 지금처럼 σ만 씁니다. polarization이 있는데 scattering_matrix가 없는 점표적은 diag(1, 1)입니다. | Q-27 | Unvalidated |
| P1-A16 | polarization이 있는 실행에서 sigma0_db 면(편파 무관)은 HH·VV에 같은 σ⁰, HV·VH에 0을 씁니다(ρ = 1). | Q-24, 회귀 호환 | Unvalidated |
| P1-A17 | Hallikainen 1985 계수는 원문을 열람하지 못해 2차 출처에서 옮깁니다. 둘 이상이 일치하는 1.4·6·8·10 GHz 행만 쓰고, 6 GHz ε″ c1은 출처끼리 부호가 갈려 이웃 행 추세에 맞는 +0.452를 씁니다. 콘크리트·아스팔트는 ITU-R P.2040-4 Table 3(p. 25·26)의 식을 f_c에서 계산하며, 아스팔트는 ITU 밖 L·C·X 독립 측정이 없습니다(2.6–3.9 GHz 측정 ε′ 6.2–6.8은 ITU 4.83과 차이, 혼합물 의존). 물 S = 0과 S > 0의 식 경계에서 ε_s 차이는 20 °C에서 약 0.04 %입니다. | Q-28, `evidence_pack/p1_scattering/p1a13_source_check/` | Unvalidated |
| P1-A2(개정) | σ⁰가 입사각과 무관하다는 가정은 sigma0_db 면에만 남습니다. scattering 면은 SPM·Oh로 θ_loc 의존성을 가집니다. | P1-2 | Unvalidated |

# P1-1 추가 — 메시 레이트레이싱: 그림자와 다중 반사 (2026-12-10)

> 근거: `rd/problem_statement.md`의 P1-1 절, `rd/clarification_log.md` Q-29 ~ Q-35, `review_docs/261128_sar_reference_review.md` §5.2 P1-1(L-18, L-21), 전략서 C-3 ADR(`reference/SAR/sar_imaging/output_docs/260729_0847_sar_tech_strategy_v2.html`). 독립 감사 반영: `review_docs/261210_1530_fresh_eyes_audit.md`(F-127 ~ F-157).
> 기호: û = LOS(산란체 → 레이더 단위 벡터), k̂ = −û, n̂ = 삼각형 법선(바깥쪽), 상호작용점 p₁ … p_m(m = 차수, 레이더에서 처음 닿는 점이 p₁), d_int = Σ|p_{i+1} − p_i|(내부 경로 길이), Γ = 면의 결맞음 반사 계수(채널별 2×2 행렬).
> 출처(원문 대조 2026-12-10, 결과는 `evidence_pack/p1_raytracing/source_check/`. 1차 원문 본문은 읽지 못했고 쌍정 SPM식과 PO 정규화는 유도·수치로 확인):
> - SBR 광선관 추적은 Ling·Chou·Lee(1989, IEEE TAP 37(2), 194–205)에서 왔습니다. 원 논문은 공동을 빠져나온 광선을 개구면에서 PO 적분하고, 이 설계는 상호작용점마다 레이더 방향 PO를 더하는 변형을 씁니다.
> - 다중 반사 등가 위치는 RaySAR(Auer·Hinz·Bamler 2010, IEEE TGRS 48(3))의 "첫·마지막 상호작용점 평균" 규약을 지연까지 맞도록 넓힌 것입니다. 원문이 이 규약을 이렇게 정의하는지는 아직 확인하지 않았습니다.
> - 거친 면 결맞음 반사 감쇠 exp(−2(ks cos θ)²)(진폭)는 Kirchhoff 근사의 표준 결과입니다(Ulaby·Long 2014).
> - 1차 SPM 쌍정식은 Ulaby·Moore·Fung(1982, Vol. II)과 Tsang·Kong·Ding(2000) 계열 교과서식이고, 단상 극한이 P1-2 REQ-027 SPM과 같아야 합니다.
> - 광선-삼각형 교차는 Möller·Trumbore(1997)이고, 공유 모서리 틈으로 빠지지 않게 watertight 판정(Woop·Benthin·Wald 2013, JCGT 2(1))을 씁니다.

## Constraints

- **Traceability:** 그림자와 다중 반사는 메시 형상, 면 재질, 블록(또는 펄스)별 시선에서만 나옵니다. 결상 후 영상에 그림자나 밝은 선을 그리는 경로는 만들지 않습니다(REQ-025).
- **Regression:** P1-1의 새 설정 키(building·mesh 표적, raytracing)를 쓰지 않은 config는 P1-2 구현과 raw·SLC·σ⁰가 비트 동일해야 합니다. P0 기준 5종, P1-3 수락 장면 6종, P1-2 수락 장면의 산출물 해시를 P1-1 코드 변경 전에 CPU로 기록하고(P1-2 장면은 이번에 새로 기록), 변경 뒤 같은 해시를 재현합니다(REQ-031).
- **연결성 보존(C-3 ADR):** Scatterers는 부산란체마다 삼각형 번호(tri_id, 메시 밖은 −1)를 가지고, 장면은 메시(꼭짓점, 삼각형, 면 그룹)를 함께 넘깁니다. 가림·반사 판정은 이 메시로만 합니다.
- **면 종류:** 메시 면은 거친 면(rough)과 매끈한 면(smooth) 중 하나입니다. 거친 면은 P1-3 3D 면과 같은 부산란체 생성(slant_cell 밀도, 텍스처)과 P1-2 산란 모델(sigma0_db 또는 scattering + material)을 씁니다. building은 벽·지붕 다각형 단위로, inline·OBJ·STL 메시는 삼각형 단위로 부산란체를 만듭니다. 매끈한 면은 material이 필요하고 부산란체가 없으며, SBR/PO로만 기여합니다. 기존 평면 분포면(2D·3D)은 거친 면으로서 가림·반사에 참여합니다.
- **반사체 자격(Q-35):** 결맞음 정반사(SBR 사슬, 혼합 경로의 반사)는 material이 있는 면에서만 일어납니다. smooth 면은 프레넬, scattering + material인 rough 면은 프레넬 × exp(−2(k s cos θ)²)입니다. sigma0_db 면은 유전율이 없으므로 가림에만 참여하고 반사하지 않습니다.
- **메커니즘(Q-30, Q-35):** 그림자, 재질 면의 결맞음 정반사 사슬(SBR/PO), 결맞음 정반사 + 거친 면 부산란체 쌍정 산란(혼합 경로)만 다룹니다. 거친 면끼리의 확산 상호반사, 회절, 표면파는 다루지 않습니다.
- **차수(Q-31):** 상호작용 수 m ≤ raytracing.max_order ≤ 3입니다. m = 1은 기존 단일 산란(+ smooth 면 PO)입니다. max_order는 필수이고 기본값이 없습니다(편파가 없는 config에서 암묵적으로 실패하지 않게).
- **편파:** 정반사마다 그 면의 국부 입사면 기준 결맞음 반사 행렬을 곱하고, 기준 변환은 P1-2 BSA 규약을 씁니다. smooth 면이 있거나 max_order ≥ 2면 radar.polarization이 필요합니다. 그림자만 쓰는 config(max_order 1, smooth 면 없음)는 편파 없이도 됩니다.
- **합성 경로:** RawSynthesizer·SynthesisRequest 계약은 바꾸지 않습니다. 대신 다음을 선택 필드로 더합니다(IF 설계에서 확정).
  - Scatterers: tri_id.
  - 블록별 가시성 마스크 v[N, 블록]. PulseContributionSource의 CPU 쌍 진폭 경로와 GPU 장치 진폭 경로(UF-04-15)가 펄스의 블록 번호로 이 마스크를 곱합니다.
  - 등가 산란체 집합(p_eq, 채널별 진폭, 블록 번호). 자기 블록 밖 펄스에서는 진폭 0입니다.
  - p_eq = R_c + (L_tot/2)·unit((p₁ + p_m)/2 − R_c)입니다(R_c = 블록 중심 레이더 위치, L_tot = |R_c − p₁| + d_int + |p_m − R_c|, Q-36). 블록 중심 펄스에서 2|R_c − p_eq|가 실제 경로 길이 L_tot와 같습니다. m = 1이면 p_eq = p₁입니다.
- **갱신 블록(Q-33):** 가시성과 경로는 개구를 방위 각도 블록으로 나눠 블록 중심 펄스의 레이더 위치에서 계산합니다. raytracing.update = pulse이면 펄스마다 계산합니다(기준 경로). 두 결과의 차이를 REQ-035로 정량해 기록합니다.
- **엔진(Q-32):** BVH와 교차 커널은 NumPy/CuPy로 직접 구현하고, CPU와 GPU가 같은 알고리즘·같은 판정 순서를 씁니다. 새 패키지는 설치하지 않습니다. 부동소수 연산 차이로 경계 근처 판정이 갈릴 수 있으므로, 백엔드 간 일치는 비율 상한으로 판정합니다(REQ-036).
- **평가 독립성:** IF-08의 예측은 사슬 모듈(가속 구조, SBR, 경로)을 import하지 않는 해석식으로 계산합니다.
  - 대상: 그림자 구간, 이중 반사 위치·세기, 메시 정준 표적 RCS, 쌍정 SPM.
  - 한계: 혼합 경로의 쌍정 근사(P1-A22)는 예측과 사슬이 같은 식을 쓰므로, 시험은 근사 자체의 오차를 잡지 못합니다.
- **Accuracy (P1-1 수락 허용치, 가정 P1-A25):** REQ-031 ~ REQ-036의 모든 허용치입니다.
  - **그림자:**
    - 영상 어두운 구간 [y_b − h·tan θ_i, y_f]의 양 끝: 예측 대비 ±1 지거리 해상도 셀.
    - 어두운 구간 평균 β⁰: 바깥 지면 평균보다 20 dB 이상 낮음(잡음 off, 경계 2셀 제외).
    - 어두운 구간·layover 구간에서 4셀 넘게 떨어진 지면 β⁰: 건물 없는 장면 대비 ±0.5 dB(같은 지면 부산란체).
  - **메시 정준 표적(SBR/PO):**
    - 평판: 4πA²/λ² × 개구 패턴 손실 대비 ±0.5 dB.
    - 이면각·삼면각: REQ-009 해석식(이면각은 개구 패턴 손실 포함) 대비 ±1.0 dB. 이 몫은 모서리 회절을 뺀 PO 오차로 둔 제안값이고, 출처는 원문 대조 대상입니다.
    - 유전체 평판: 도체 평판 × |R(0)|² 대비 ±0.5 dB.
    - 편파: 이면각 HH−VV 위상 180 ± 10°, HV ≤ HH −30 dB. 삼면각·평판 HH/VV 0 ± 0.2 dB, 위상 0 ± 10°.
  - **지면-벽 이중 반사:**
    - 선 위치: 앞벽 밑선 예측 대비 ±0.5 지거리 셀.
    - 방위 길이(−6 dB): 벽 길이 ±2Δaz.
    - 선 적분 에너지: 예측(결맞음 이면각 + 비결맞음 두 가족 + 단일 산란 몫) 대비 ±1.0 dB. 결맞음 몫이 지배하므로(BOX1에서 비결맞음보다 약 54 dB 큼, 근거리 손실 4.2 dB 반영) 스페클 변동이 작습니다.
    - 선 HH/VV: ±0.5 dB. 에너지 가중 HH−VV 위상: ±10°.
    - 혼합 경로 가족별 Σ|a|²: 독립 쌍정 SPM 예측 대비 ±0.5 dB.
    - max_order 1의 선 에너지: 단일 산란 몫 예측 대비 ±1.5 dB.
  - **블록 갱신:**
    - 기본 블록의 SLC와 펄스 단위 SLC의 차 에너지: 펄스 단위 SLC 에너지 −30 dB 이하.
    - 그림자 경계·선 위치 차: 0.1 셀 이하.
  - **CPU/GPU:**
    - slc 상대오차 ‖Δ‖/‖ref‖ ≤ 1e-4(REQ-023과 같은 지표).
    - GPU 반복 실행 비트 동일.
    - 가시성 불일치 쌍 비율과 등가 산란체 수 상대 차: 각각 1e-4 이하.

## Boundary Conditions

| 항목 | 범위 | 범위 밖 동작 |
|---|---|---|
| building.footprint_m | 단순 다각형, 꼭짓점 ≥ 3, 반시계(위에서 볼 때), 유한 | 자기 교차·꼭짓점 부족: ConfigError(degenerate_parameter) / 비유한: ConfigError(non_finite) |
| building.height_m, base_z_m | height_m > 0, base_z_m 유한 | ConfigError(out_of_range) / ConfigError(non_finite) |
| building.walls | surface 하나 또는 밑면 변 수와 같은 길이의 surface 목록 | 길이 불일치: ConfigError(out_of_range) |
| mesh.vertices_m, triangles | 꼭짓점 유한, 삼각형 인덱스 ∈ [0, V), 세 인덱스가 서로 다름 | ConfigError(non_finite) / ConfigError(out_of_range) / ConfigError(degenerate_parameter) |
| 삼각형 넓이 | ≥ 1e-6 m² | ConfigError(degenerate_parameter) |
| 삼각형 수(장면 전체) | ≤ 2·10⁶ | ConfigError(out_of_range) |
| mesh.file | 읽을 수 있는 .obj, .stl(ASCII·binary). units_m > 0 필수 | 없음·읽기 실패: ConfigError(source_unreadable) / 다른 확장자: ConfigError(unsupported_format) / 문법 오류: ConfigError(parse_error) / units_m 없음: ConfigError(missing_required) |
| OBJ 문법 | 읽는 문장: v, f, usemtl. f 꼭짓점은 v, v/vt, v//vn, v/vt/vn 형식이고 음수 인덱스는 뒤에서 센 상대 인덱스. 삼각형보다 큰 다각형은 첫 꼭짓점 기준 부채꼴로 나눔. 경고 없이 무시: 빈 줄, #주석, mtllib, o, g, s, vt, vn | 그 밖의 문장(l, p, vp, curv 등)은 무시하고 개수를 경고(MESH_SKIPPED_STATEMENTS) |
| STL 저장 법선 | 감김 순서로 법선을 정하고 저장 법선은 대조만 함 | 1 % 넘는 삼각형이 90° 넘게 어긋나면 경고(MESH_NORMAL_MISMATCH) |
| 면 그룹 | 모든 삼각형이 surface 정의(rough 또는 smooth)를 가짐 | ConfigError(missing_required) |
| smooth 면 | material 필요, scattering·sigma0_db·density 금지 | ConfigError(missing_required) / ConfigError(conflicting_fields) |
| 메시 rough 면 θ_loc | 레이더를 향하는 펄스에서 모델 상한(SPM·Oh 70°)을 넘으면 그 펄스(블록) 기여 0 | 경고 MESH_FACE_GRAZING(면 id, 펄스 비율). 하한(Oh 10°) 위반은 ConfigError(model_out_of_validity). 메시가 아닌 P1-2 면 규칙은 그대로 |
| raytracing.max_order | {1, 2, 3}, 필수 | 없음: ConfigError(missing_required) / 범위 밖: ConfigError(invalid_choice) |
| raytracing.update | {block, pulse}. block_deg > 0이고 처리 개구 각도 이하 | ConfigError(invalid_choice) / ConfigError(out_of_range) |
| raytracing.ray_spacing_lambda | (0, 2] | ConfigError(out_of_range) |
| raytracing + 편파 | smooth 면이 있거나 max_order ≥ 2면 radar.polarization 필요 | ConfigError(missing_required) |
| building·mesh 없이 raytracing | 메시가 없으면 raytracing 키를 쓸 수 없음 | ConfigError(unknown_key) |
| 메모리 | 가시성·경로 계산은 광선 묶음을 나눠 processing.memory_budget_gb 안에서 처리함. 메모리로 config를 거부하지 않음(메시 크기는 삼각형 수 상한으로 제한) | — |

## Assumptions

| ID | 가정 | 근거 | 상태 |
|---|---|---|---|
| P1-A18 | 그림자는 기하광학의 이진 가림입니다. 산란체에서 블록 중심 레이더 위치까지의 선분이 다른 삼각형과 만나면 그 블록의 기여는 0입니다. 반그림자와 회절은 없습니다. 출발점은 메시 위 산란체면 법선 방향, 법선이 없는 산란체(tri_id = −1)면 û 방향으로 1e-6 m 띄우고, 자기 삼각형과 t ≤ 1e-6 m 교차는 판정에서 뺍니다. | Q-30, 기하광학 | Unvalidated |
| P1-A19 | 재질 면 사슬은 SBR입니다. 광선관을 레이더에서 쏘아 결맞음 정반사로 따라가고, 매 상호작용점에서 레이더 방향 PO 적분을 더합니다(Ling 1989의 개구면 적분과 다른 변형). 모서리 회절(PTD)은 넣지 않으므로 이면각·삼면각 RCS가 해석식과 ±1 dB 안에서 다를 수 있습니다. | Ling·Chou·Lee 1989, 원문 대조 대상 | Unvalidated |
| P1-A20 | 다중 반사 경로는 등가 점 p_eq = R_c + (L_tot/2)·unit((p₁ + p_m)/2 − R_c)에서 나오는 산란체로 합성합니다(R_c = 블록 중심 레이더 위치, L_tot = |R_c − p₁| + d_int + |p_m − R_c|). 블록 중심에서는 구면파 경로 길이와 정확히 같고, 블록 안 다른 펄스에서는 상호작용점을 고정한 오차가 남습니다. 0.8° 블록 가장자리에서 위상 오차 실효값은 무작위 거울 사슬(장면 ±30 m) 기준 0.03 rad 이하입니다(`evidence_pack/p1_raytracing/source_check/`). 이 오차는 펄스 단위 기준 경로와의 차이로 정량합니다(REQ-035). | 경로 길이 유도·수치 확인, Q-33, Q-36 | Unvalidated |
| P1-A21 | 재질 면의 결맞음 반사 계수는 Γ_p = R_p(θ)·exp(−2(k s cos θ)²)입니다(R_p: P1-2 프레넬, s: 그 면의 rms_height_m, smooth 면은 s = 0). SBR 사슬과 혼합 경로가 같은 Γ를 씁니다. | Kirchhoff 결맞음 반사, Ulaby·Long 2014, Q-35 | Unvalidated |
| P1-A22 | 혼합 경로에서 SPM 부산란체의 진폭은 1차 SPM 쌍정식으로 구합니다(들어오는 방향 = 반사면에서 거울 반사한 k̂, 나가는 방향 = û). Oh·sigma0_db 부산란체는 쌍정식이 없어 들어오는 다리의 국부 입사각에서 구한 단상 값으로 근사합니다. 수평 지면 + 수직 벽처럼 정반사 방향에 가까운 배치에서는 HH는 이 근사가 비결맞음 몫을 과소 평가하고(gaussian SPM에서 W(0)/W(2k sin θ) 비, X 대역 l = 10 mm, θ 45°에서 약 9 dB), VV는 정반사 방향 진폭이 작아 콘크리트에서 약 2 dB 과대 평가합니다(원문 대조 발견 3). | Q-35, P1-2 Oh·sigma0_db는 단상뿐 | Unvalidated |
| P1-A23 | 상호 경로 쌍(레이더 → 반사면 → 부산란체 → 레이더와 그 역순)은 길이가 같고 결맞게 더합니다(진폭 2Γ·a_s). 반사면 → 부산란체 → 반사면 경로(3차)는 진폭 Γ²·a_s입니다. | 상호성 | Unvalidated |
| P1-A24 | 매끈한 유전체 면은 반사 계수로 가중한 PO를 쓰고, metal은 완전 도체입니다. 면의 투과·내부 다중 반사는 없습니다. | Q-30 | Unvalidated |
| P1-A25 | 위 P1-1 Accuracy 허용치는 제안값입니다. 사용자 확인 전까지 수락 판정에 쓰되, 활용처가 정해지면 함께 개정합니다. | 이 절 | Unvalidated |
| P1-A26 | 메시 삼각형은 바깥에서 볼 때 반시계 감김이고 법선은 바깥을 향합니다. OBJ의 vn과 STL 저장 법선은 법선 결정에 쓰지 않습니다. | Q-29 | Unvalidated |
| P1-A27 | 기본 block_deg는 후보 {0.8°, 0.4°, 0.2°, 0.1°, 0.05°, 0.025°} 중 REQ-035 기준을 만족하는 가장 큰 값입니다. ray_spacing_lambda 기본값은 REQ-033을 만족하는 값입니다. 둘 다 IF 설계에서 수치로 고정하고 metadata와 evidence에 기록합니다. 기준 장면 하나에서 정한 값이므로 URBAN0의 차이도 기록합니다. IF 설계(2026-12-10, `rd/if_list.md` P11-D7, Q-36으로 개정)의 값은 block_deg = {0.8°, 0.4°, 0.2°, 0.1°, 0.05°, 0.025°} 중 처리 개구 이하인 가장 큰 값, ray_spacing_lambda = 0.5이고, REQ-033·REQ-035 시험이 2026-12-10에 통과했습니다(`evidence_pack/p1_raytracing/block_update/block_error.json`). 이 차이는 밝은 이중 반사 선이 총 에너지를 좌우하는 장면의 값이고, 그 선이 없는 max_order 1 실행에서는 −37.2 dB입니다. | Q-33 | Validated (REQ-035 장면, 2026-12-10) |
| P1-A28 | rough 면의 첫 상호작용(m = 1)은 부산란체가 맡고, SBR은 그 면의 m = 1 PO를 더하지 않습니다(이중 계산과 유한 면 가장자리의 PO 절단 산란 방지). rough 면의 결맞음 성분은 사슬 중간 반사와 m ≥ 2 PO로만 나옵니다. | Q-35 | Unvalidated |
| P1-A29 | 메시 rough 면에서 θ_loc가 모델 상한을 넘는 펄스(옆벽 등 스침각)는 기여 0으로 둡니다. 스침각 후방 산란은 작으므로 영향이 작다고 보고, 경고로 범위를 기록합니다. | 감사 F-131 | Unvalidated |
| P1-A1(개정) | 다른 물체에 의한 그림자와 다중 반사는 building·mesh 표적이 있는 config에서 P1-1이 다룹니다. 메시가 없는 config는 P1-A1 그대로입니다. | Q-30 | Unvalidated |

# P1-4 추가 — 장면 정답 데이터 경로 (2026-12-14)

> 근거: `rd/problem_statement.md`의 P1-4 절, `rd/clarification_log.md` Q-38 ~ Q-45, `review_docs/261128_sar_reference_review.md` §3.5(L-21 ~ L-24)와 §5.2 P1-4.
> 자료(Q-38, Q-45): Copernicus GLO-30 DEM의 UTM 52N 잘라낸 본(`reference/SAR/SAR_TERRAIN/04_processed/dem_clip.tif`, 62열 × 64행 정점, 30 m, float32, 비압축, PixelIsPoint(GeoKey 1025 = 2라 tie 점이 정점, 마지막 정점 열 E 335272.99), nodata −9999)과 OSM 건물(`01_raw/osm/buildings_raw.gpkg`, EPSG 4326, 563동. 같은 563행의 features 표가 둘(`buildings`, `buildings_raw__buildings`)이고 `buildings`를 씀). 시험은 두 파일과 대조 자료(`.aux.xml` 통계, QGIS로 만든 `03_utm/buildings_utm.gpkg`)의 사본(`data/radar_scene/`)을 씁니다.
> 수락 영역(Q-44): 중심 위도 37.60795474°, 경도 127.13075599°(정본, UTM 52N 335008.00, 4163961.00 m), 500 m × 500 m. 윤곽 중심이 영역 안인 건물 89동(OSM 높이 39동, 규칙 높이 50동). 그중 fid 289(OSM 높이 62 m)는 꼭짓점 하나가 DEM보다 7.8 m 동쪽이라 빠지고, 포함 건물은 88동(OSM 높이 38동)입니다. DEM 기복 59.5 m, 가장 높은 건물 72 m, 영역 동쪽 끝과 마지막 정점 열 사이 여유 15 m.
> 기호: (φ, λ, h) = 측지 위도·경도·높이, (E, N) = UTM 좌표, (x, y, z) = 국부 ENU(원점 = config의 frame. GEOREG0 config는 frame을 영역 중심과 그 점의 DEM 높이 38.145 m로 둠). θ_i = 개구 중심 입사각.

## Constraints

- **Traceability:** 지형 높이, 건물 윤곽·높이, 재질은 지리 자료와 기록된 규칙에서만 나옵니다. 영상 밝기에서 높이·형상을 추정하는 경로는 없습니다(L-22). 건물마다 높이 출처를 남깁니다.
- **Regression:** 새 설정 키(지리 자료 표적)를 쓰지 않은 config는 P1-1 구현과 raw·SLC·σ⁰가 비트 동일해야 합니다. P0 기준 5종, P1-2 수락 장면 6종, P1-1 수락 장면(REQ-031 ~ REQ-035마다 첫 장면, P1-4 코드 변경 전에 CPU로 해시 기록)으로 확인합니다. P1-3 6종은 2026-12-10 기록과 대조할 수 있으나 한 장면이 약 2시간이라 IF 설계에서 범위를 정합니다.
- **패키지(Q-40):** 새 패키지를 설치하지 않습니다. GeoTIFF는 PIL, GeoPackage는 sqlite3와 WKB 해석, 좌표 변환은 공식으로 직접 구현합니다. 지원 범위는 경계 조건표의 형식으로 한정합니다.
- **좌표 기준:** 입력 CRS는 EPSG 4326(WGS84 위경도)과 EPSG 326xx·327xx(WGS84 UTM 북·남)입니다. 모든 좌표를 측지 좌표로 바꾼 뒤, 기존 config의 frame(lat0_deg, lon0_deg, h0_m, IF-06이 지오코딩에 쓰는 원점)에 접하는 국부 ENU로 정확 변환합니다(측지 → ECEF → ENU, 지구 곡률 포함). geo 표적이 있으면 frame을 config에 직접 써야 하고, region 중심은 frame 원점에서 5 km 안이어야 합니다. 그래서 x는 진북 기준 동쪽이고, UTM 격자 수렴각(이 영역 약 1.1°)은 변환에 들어 있습니다.
- **연결:** 지형과 건물은 P1-1 메시 표적과 같은 내부 형식(삼각형 메시, 면별 surface)으로 만들고, 그림자·다중 반사·합성·결상은 P1-1 경로를 그대로 씁니다.
- **지형(Q-39, Q-42):** 수락 영역이나 포함 건물 윤곽과 겹치는 DEM 셀의 정점을 국부 좌표로 바꾸고, 셀마다 삼각형 두 개로 나눈 메시를 만듭니다(잘라 내지 않으므로 메시는 영역보다 최대 한 셀 넓음). 지면 전체가 한 surface입니다(Q-42). 건물 윤곽 안의 지형 부산란체는 만들지 않습니다(건물 안이라 보이지 않음). 지형 삼각형은 남겨 가림에 씁니다.
- **건물(Q-43):** 윤곽 중심이 수락 영역 안인 건물만 넣습니다. 여러 조각 건물은 조각마다 건물 하나입니다. 높이는 OSM height, 없으면 building:levels × 2.8 m, 둘 다 없으면 용도별 기본 층수(house 2, apartments 15, 그 밖 3) × 2.8 m입니다. 바닥 높이는 윤곽 변 위 지형 높이의 최솟값(꼭짓점과 지형 삼각형 모서리 교점에서 잼), 지붕 높이는 max(윤곽 중심의 지형 높이, 바닥 높이) + 건물 높이입니다(비탈에서 벽이 지형 아래로 들어가도 되고, 벽 밑에 틈은 생기지 않음). 윤곽 꼭짓점이 DEM 밖이면 그 건물을 빼고 사유를 기록합니다.
- **정답 기록(Q-41):** metadata에 자료 파일 sha256, 입력 CRS, 국부 원점(frame 값), 건물별 {OSM id, 높이, 높이 출처, 바닥·지붕 높이, 넣은 여부와 뺀 사유}를 씁니다. SLC 격자와 같은 크기의 정답 지도(지형 높이, 건물, 그림자, layover, 재질)를 산출물로 씁니다.
- **정답 지도의 독립성:** 정답 지도는 지리 자료에서 만든 기하(지형 메시, 건물 각기둥)와 직선 궤적선(처리 개구 중심 펄스의 위치·속도)만으로 계산합니다. IF-10의 가시성·경로 결과를 쓰지 않습니다. 그래야 정답 지도로 모의 영상을 판정할 수 있습니다.
- **장면 규모(Q-39):** 수락 영역은 장면 산란체 상한 10⁷개와 메모리 8 GB 안에서 실행합니다. AOI 전체와 장면 타일 합성은 후속 과제입니다.
- **Accuracy (P1-4 수락 허용치, 가정 P1-A36):**
  - 좌표: 직접 구현한 위경도 → UTM 변환이 PROJ 결과(QGIS로 만든 `buildings_utm.gpkg` 사본)와 모든 꼭짓점에서 1 mm 이내. 왕복 변환(UTM → 측지 → UTM, 측지 → ENU → 측지)은 1e-6 m 이내.
  - DEM 읽기: 정점 값이 PIL 직접 읽기와 비트 동일하고, 통계(최솟값·최댓값·평균)가 `.aux.xml` 기록과 1e-4 m 이내.
  - 지형 메시: 꼭짓점의 원천 DEM 값이 파일 값과 비트 동일하고, 국부 좌표가 같은 정점을 측지 → ECEF → ENU로 따로 옮긴 값과 1e-9 m 이내(ENU z는 곡률 낙차 때문에 DEM 값 − 원점 높이와 영역 모서리에서 약 1 cm 다름).
  - 정답 지도(합성 장면): 수평 DEM 위 BOX0의 그림자·layover·건물 지도의 끝이 P1-1 해석 구간 대비 ±1 지거리 셀. 기울어진 평면 DEM의 지형 높이 지도가 같은 DEM을 ENU로 옮긴 면에서 따로 푼 값 대비 0.01 m.
  - 정답 지도와 모의 영상(수락 영역, max_order 1 실행): 그림자 지도 안쪽(경계에서 방향별 2 해상도 셀 제외, 건물 윤곽 안 화소 제외) β⁰ 평균이 그림자·layover 밖 지형 β⁰ 평균보다 10 dB 이상 낮음.

## Boundary Conditions

| 항목 | 범위 | 범위 밖 동작 |
|---|---|---|
| DEM 파일 | 단일 밴드 float32 GeoTIFF, 비압축 또는 PIL이 푸는 압축, ModelTiepoint·ModelPixelScale 태그, 회전 없음 | 없음·읽기 실패: ConfigError(source_unreadable) / 다른 형식·밴드 수·회전 변환: ConfigError(unsupported_format) |
| DEM CRS | GeoKey의 EPSG 4326, 326xx, 327xx | ConfigError(unsupported_crs) |
| DEM nodata | 수락 영역과 겹치는 셀에 nodata가 없음 | ConfigError(out_of_range, detail에 셀 위치) |
| 건물 파일 | GeoPackage, 표 하나 이상, Polygon·MultiPolygon(2D) WKB | 없음: ConfigError(source_unreadable) / 다른 도형형: 그 건물을 빼고 사유 기록 |
| 건물 CRS | EPSG 4326, 326xx, 327xx | ConfigError(unsupported_crs) |
| 건물 윤곽 | 단순 다각형, 꼭짓점 ≥ 3(중복·1 cm 미만 간격 꼭짓점 제거 뒤), 반시계로 맞춤 | 자기 교차·꼭짓점 부족: 그 건물을 빼고 사유 기록(설정 오류 아님) |
| 건물 안뜰(내부 고리) | 바깥 고리만 씀 | 내부 고리 수를 건물 기록에 남김 |
| 높이 값 | height: 양의 실수 문자열(m), building:levels: 양의 정수 문자열 | 해석 불가·0 이하: 없는 것으로 보고 다음 규칙 사용, 사유 기록 |
| 수락 영역 | 중심 (φ, λ), 크기 [w, h] m > 0, DEM 범위 안, frame 원점에서 5 km 안 | ConfigError(out_of_range) |
| frame | geo 표적이 있으면 frame.lat0_deg·frame.lon0_deg를 config에 직접 씀 | ConfigError(missing_required) |
| 건물 꼭짓점 위치 | 모든 꼭짓점이 DEM 범위 안 | 그 건물을 빼고 사유 "footprint outside DEM" 기록 |
| 건물 표 | buildings.table이 없으면 GeoPackage의 features 표가 하나 | ConfigError(missing_required) |
| 장면 규모 | 부산란체 ≤ 10⁷, 삼각형 ≤ 2·10⁶ | 기존 규칙(SceneError / ConfigError(out_of_range)) |

## Assumptions

| ID | 가정 | 근거 | 상태 |
|---|---|---|---|
| P1-A30 | COP30은 표면 모델(DSM) 성격이 있어 도심에서 건물 높이 일부가 지형에 섞여 있을 수 있습니다. 30 m 해상도라 그 영향은 넓게 퍼지며, 이 단계는 DEM 값을 지형 높이로 그대로 씁니다. 건물 아래 지형이 높아지는 정도는 기록만 합니다. | Copernicus DEM 제품 설명, Q-38 | Unvalidated |
| P1-A31 | DEM 높이(EGM2008 정표고)를 ENU 변환의 타원체 높이로 그대로 씁니다(지오이드 기복 약 25 m를 원점과 모든 점에서 무시). 500 m 안에서 지오이드 기복 변화는 cm 수준이라 국부 z에 주는 영향도 cm 수준입니다. | 수락 영역 크기 | Unvalidated |
| P1-A32 | 층당 높이 2.8 m는 이 AOI에서 높이·층수가 모두 있는 172동의 중앙값입니다(10 ~ 90 % 범위 2.67 ~ 3.13 m). 용도별 기본 층수(house 2, apartments 15, 그 밖 3)는 제안값입니다. | Q-43 | Unvalidated |
| P1-A33 | 건물은 바닥이 평평한 각기둥(LOD1)입니다. 지붕 형태, 오버행, 벽 개구부는 없습니다(OSM에 지붕 형태 태그 없음). 오버행·교량은 P1-1 메시 파일로만 표현합니다. | Q-38, L-21 | Unvalidated |
| P1-A34 | 지면은 한 재질입니다(Q-42). 도로·물·식생의 차이는 없습니다. 벽과 지붕의 기본 surface는 config로 주고, 용도별 재질은 없습니다. | Q-42 | Unvalidated |
| P1-A35 | 정답 지도의 그림자·layover는 점마다 직선 궤적선 위 영 도플러 위치 한 곳의 기하로 판정합니다(처리 개구 안의 시선 변화는 무시). 처리 개구가 넓으면 그림자 끝이 개구 안의 변화(셀보다 작음)만큼 흐려질 수 있습니다. 외부 궤적은 처리 개구 중심 펄스의 위치·속도로 정한 직선으로 근사합니다. | Q-41 | Unvalidated |
| P1-A36 | 위 P1-4 Accuracy 허용치는 제안값입니다. 사용자 확인 전까지 수락 판정에 쓰고, 활용처가 정해지면 함께 개정합니다. | 이 절 | Unvalidated |
| P1-A37 | truth_consistency의 부엽 보호(Q-47)는 영상 세기를 처리 창 점 응답의 부엽 포락선(널을 덮는 ±0.5 해상도 셀 최댓값, 32 셀 밖은 C/u²)과 비간섭으로 합해 누설을 예측합니다. 결맞음 합은 화소마다 이보다 크거나 작을 수 있고, 스모크 장면에서 예측과 측정은 지면 평균 대비 1.4 dB 안에서 맞았습니다. | Q-47, `evidence_pack/validation/p14_limits/` | Unvalidated |

# P1-5 추가 — 체적 산란(식생)과 수면 산란 (2026-12-17)

> 근거: `rd/problem_statement.md`의 P1-5 절, `rd/clarification_log.md` Q-48 ~ Q-54, `review_docs/261128_sar_reference_review.md` §5.2 P1-5(L-20).
> 자료(Q-50, Q-52, Q-53): `data/radar_scene/worldcover_aoi.tif`(ESA WorldCover 10 m 2021 v200, 263행 × 309열, 1/12000°, EPSG 4326, uint8 분류 코드, nodata 0)와 `data/radar_scene/canopy_height_aoi.tif`(ETH Global Canopy Height 10 m 2020, 같은 격자, uint8 m, nodata 255). 잘라 낸 창(AOI + 약 200 m, 81 267 화소) 안 분류 비율은 나무 63 %, 건물지 32 %, 초지 3 %, 농경지 0.7 %, 맨땅 0.4 %, 물 1 화소입니다. GEOREG0 안(화소 중심 기준 3672 화소)은 건물지 3014, 나무 583, 농경지 53, 맨땅 12, 초지 10 화소입니다. 나무 화소의 수관 높이 중앙값은 잘라 낸 창 23 m, GEOREG0 16 m(nodata 28 화소 제외)입니다. ETH 자료는 건물지에서 nodata입니다(`evidence_pack/p1_volume/source_data/source_data_20261217.txt`).
> 기호: h_v = 수관 높이(m, 지면 위 수직), z = 부산란체의 지면 위 높이, κ_e = 한 방향 전력 소산 계수(config는 dB/m, 식은 Np/m = dB/m ÷ 4.343), θ = 펄스별 입사각(LOS와 연직 사이 각, 수평 지면이면 국부 입사각과 같음), α = 지형 경사(α_r는 그 거리 방향 성분, 레이더를 향해 올라가면 +), θ_n = LOS와 지형 법선 사이 각(경사 지형의 국부 입사각, 수면 Bragg의 θ도 이것), τ² = exp(−2κ_e h_v cos α / cos θ_n)(왕복 투과율, 수평 지면이면 exp(−2κ_e h_v / cos θ)), γ⁰_v = 체적 반사도(동일 편파, 무한히 두꺼운 층의 σ⁰ / cos θ), U10 = 해면 10 m 높이 풍속(m/s), φ_w = 풍향과 레이더 시선 수평 성분 사이 각(0 = 바람을 마주 봄).
> 출처: 체적 σ⁰의 층 적분과 지면 감쇠는 water-cloud 모델(Attema·Ulaby 1978, Radio Science 13(2))과 같은 꼴입니다. 무작위 방향 쌍극자 체적의 편파 성질과 RVoG 결맞음은 Treuhaft·Siqueira(2000, Radio Science 35(1))와 Papathanassiou·Cloude(2001, IEEE TGRS 39(11))입니다. 풍파 스펙트럼은 Elfouhaily 외(1997, JGR 102(C7), 15781–15796)입니다. 요구사항 단계의 실현 가능성 계산(`evidence_pack/p1_volume/feasibility/`)은 이 식들을 기억에서 옮긴 것이고, 식 번호·상수는 구현 전에 원문에서 확인해 evidence에 기록합니다(P1-A43).

## Constraints

- **Traceability:** 체적·수면 산란의 세기·편파·위상은 부산란체의 위치, 쌍극자 방향, 소산 경로, 풍파 스펙트럼에서만 나옵니다. 결상 후 영상에 곱하는 경로는 없습니다(REQ-025).
- **Regression:** 새 설정 키(식생 체적 표적, 수면 Bragg 모델, geo 표적의 land_cover)를 쓰지 않은 config는 P1-4 구현과 raw·SLC·σ⁰가 비트 동일해야 합니다. 판정 기준은 P0 기준 5종, P1-2 수락 장면 6종, P1-1 수락 장면 5종, P1-4 GEOREG0 장면의 해시이고, P1-5 코드 변경 전에 기록합니다. 새 난수는 새 키를 쓸 때만 뽑습니다.
- **패키지:** 새 패키지를 설치하지 않습니다(Q-40과 같은 방침). 토지 피복·수관 높이 GeoTIFF는 PIL로 읽습니다(단일 밴드 uint8, 타일·압축은 PIL이 푸는 형식).
- **식생 체적(Q-48):** 식생 영역의 지면 위 0 ~ h_v 층 안에 부산란체를 둡니다. 수평 위치는 P1-3 밀도 규칙(해상도 셀 ρ_r·ρ_az의 수평 면적당 density개, 정수 ≥ 10, 기본 10, 범위 밖 SceneError), 높이는 지면 위 [0, h_v] 균일 분포입니다. 부산란체마다 무작위 단위 벡터 u(구면 균일)를 장면 seed 전용 스트림에서 뽑아 산란 행렬 S_pq ∝ (p̂·u)(q̂·u)(BSA 기준 h, v)로 둡니다. 세기는 층 평균이 동일 편파 체적 반사도 γ⁰_v에 맞도록 정규화합니다(무작위 쌍극자는 ⟨|S_hh|²⟩ = ⟨|S_vv|²⟩ = 1/5, ⟨|S_hv|²⟩ = 1/15). 펄스마다 부산란체에서 층 위까지 LOS 경로의 왕복 소산 exp(−2κ_e (h_v − z) / cos θ)을 곱합니다. 층 위는 지면을 h_v만큼 수직으로 올린 면이고, 그 국부 평면 근사로 경로를 구합니다. 경사 α인 지형에서 그 경로는 (h_v − z)·cos α / cos θ_n입니다.
- **체적 예측식(독립 기준):** 수평 지면 위 균일 층의 σ⁰_pq = γ⁰_v · w_pq · cos θ · (1 − τ²) + τ² · σ⁰_ground,pq, w_hh = w_vv = 1, w_hv = 1/3. 경사 지형에서는 수평 면적당 σ⁰_h,pq = γ⁰_v · w_pq · (cos θ_n / cos α) · (1 − τ²) + τ² · σ⁰_ground,pq이고, 영상 격자 평면 기준 σ⁰ 산출물(σ⁰ = β⁰·sin θ_i)로 옮길 때 면적 환산 F = sin θ_i cos α_r / sin(θ_i − α_r)를 곱합니다(국부 평면 근사). 교차 편파 비 σ⁰_hv/σ⁰_vv = 1/3(−4.77 dB), 동일 편파 상관 |γ_hhvv| = 1/3입니다(체적만). 지면 감쇠는 식생 영역의 지면 부산란체(P1-2·P1-3 면 모델)에 τ²를 곱합니다.
- **InSAR 체적 결맞음(독립 기준, RVoG):** γ_v = ∫₀^{h_v} e^{i k_z z} e^{2κ_e z / cos θ} dz / ∫₀^{h_v} e^{2κ_e z / cos θ} dz, k_z = 4πB⊥ / (λ R sin θ), 지면이 있으면 γ = (γ_v + μ) / (1 + μ), μ = τ² σ⁰_ground / σ⁰_vol. 모의 |γ|는 여기에 기선 스펙트럼 탈상관(REQ-017의 1 − Δf/B)을 곱한 값과 대조합니다.
- **수면(Q-49):** 수면 Bragg 면의 σ⁰_pq = 16π k⁴ cos⁴θ |α_pq|² Ψ(K_B, φ_w), K_B = 2k sin θ, Ψ(K, φ) = S(K) Φ(K, φ) / K, ∫S dK = ⟨h²⟩, Φ = (1 + Δ(K) cos 2φ) / (2π)입니다. S와 Δ는 Elfouhaily 외(1997)의 완전 발달 바다(역 파령 Ω = 0.84)이고, 마찰 속도는 u* = √C_d · U10, C_d = (0.8 + 0.065 U10)·10⁻³입니다. α_pq와 물 유전율은 P1-2(REQ-026·REQ-027)를 그대로 씁니다. 같은 식에 가우스 스펙트럼 Ψ = s² l² / (4π) · exp(−K² l² / 4)를 넣으면 P1-2 SPM 가우스 식과 같아야 합니다(규약 일치 검사). 수면은 촬영 중 정지이고, 부산란체는 P1-3 면 규칙(완전 발달 스페클)을 따릅니다. 1차 SPM이라 HV는 0입니다.
- **가림(Q-54):** 식생 부산란체는 P1-1 가시성 판정을 받습니다(건물·지형 메시가 LOS를 막으면 기여 0, 부산란체의 3D 위치에서 판정). 식생은 메시가 아니므로 다른 경로를 가리거나 감쇠시키지 않습니다. 체적 표적의 지면 부산란체는 같은 id·surface의 다각형 표적의 것과 비트 동일하고, τ²는 그 단일 반사 기여에만 곱합니다. 다중 반사·혼합 경로의 진폭에는 곱하지 않으므로, 다중 반사 경로는 식생이 있든 없든 같습니다.
- **토지 피복 배정(Q-50, Q-52):** geo 표적의 지면 삼각형 위 부산란체마다, 측지 위치가 든 토지 피복 화소의 분류 코드로 모델을 고릅니다. config의 분류표가 코드마다 {ground(지면 그대로), volume(식생 체적 + 감쇠된 지면), water(수면 Bragg)}와 매개변수를 줍니다. 기본값은 두지 않고, 영역 안에 나오는 코드가 분류표에 없으면 거부합니다. 나무 분류(volume이고 canopy_height가 지정된 코드)의 h_v는 수관 높이 화소 값이고, 그 값이 nodata이거나 config의 최소 높이 미만이면 그 코드의 기본 h_v를 쓰며 출처를 셉니다. 자료 값이 60 m를 넘으면 60 m로 자르고 셉니다. 다른 volume 코드의 h_v는 config 값입니다. 영역에 나오지 않는 코드의 분류는 모델·재질을 만들지 않고 경고도 내지 않습니다. geo 표적의 체적 부산란체는 지형 삼각형마다 수평 투영 면적 × density / (ρ_r·ρ_az)개를 수평 균일 위치로 뽑고 그 위치의 분류가 volume인 것만 남깁니다(건물 윤곽 안 제외, 장면 seed의 체적 전용 스트림, 삼각형 순서).
- **정답 기록:** metadata에 토지 피복·수관 높이 파일 sha256, 영역 안 분류별 화소 수, 분류별 부산란체 수, h_v 출처별(자료·기본값) 화소 수, 분류표를 씁니다. 정답 지도의 재질 값에 식생(4)·물(5)을 더합니다. 값은 지형 점의 분류에서 오고(수관 높이만큼 옮겨 보이는 위치가 아님), 우선순위는 지붕 > 벽 > 식생·물 > 지면입니다. land_cover를 쓸 때만 SLC 격자의 수관 높이 지도(truth_canopy_height_m, 같은 지형 점의 h_v, 식생 밖 0)와 분류 코드 지도(truth_land_cover_code, 지붕·벽·지형 점 없음 0)를 여섯째·일곱째 배열로 더합니다(2026-12-17 UF 설계 개정). 정답 지도는 지리 자료와 분류표만으로 계산합니다(IF-10 결과를 쓰지 않음, P1-4와 같음).
- **장면 규모:** 체적 부산란체를 포함해 장면 부산란체 ≤ 10⁷, 최대 호스트 메모리 ≤ 8 GB입니다. GEOREG0는 max_order 1입니다(Q-46).
- **Accuracy (P1-5 수락 허용치, 가정 P1-A47):**
  - 체적 σ⁰(체적만, 지면 −40 dB): 채널별 평균이 예측식 대비 ±0.5 dB(독립 셀 ≥ 10⁴). 교차 편파 비 −4.77 ± 0.3 dB, HH/VV 0 ± 0.3 dB, |γ_hhvv| 0.33 ± 0.05.
  - 지면 감쇠: 밝은 지면과 어두운 지면 두 실행의 평균 σ⁰ 차로 구한 τ²가 예측 대비 ±0.5 dB.
  - InSAR(L 대역): |γ|가 RVoG × 기선 예측 대비 ±0.05, 위상 중심 높이 arg γ / k_z가 예측 대비 ±1 m.
  - 수면: 채널별 평균 σ⁰가 예측 대비 ±0.5 dB, 풍상/측풍 비가 예측 대비 ±0.3 dB. 가우스 스펙트럼 규약 일치는 상대 오차 1e-12.
  - 가림: 건물 그림자에 완전히 든 식생 구역의 β⁰ 평균이 열린 식생 구역보다 10 dB 이상 낮음.
  - 실제 영역(GEOREG0): 식생 화소 σ⁰ 산출물 평균이 정답 지도(분류, h_v, 경사, 국부 입사각)로 따로 계산한 경사 체적 예측식 평균 대비 ±1 dB.

## Boundary Conditions

| 항목 | 범위 | 범위 밖 동작 |
|---|---|---|
| h_v | 0 < h_v ≤ 60 m | ConfigError(out_of_range) |
| κ_e | 0 < κ_e ≤ 10 dB/m | ConfigError(out_of_range) |
| γ⁰_v | −40 dB ≤ γ⁰_v ≤ 0 dB | ConfigError(out_of_range) |
| 체적 density | 해상도 셀 ρ_r·ρ_az의 수평 면적당 정수 ≥ 10(기본 10, P1-3 규칙) | SceneError(P1-3과 같음) |
| 수관 높이 자료 값 | 0 ~ 60 m(nodata 255 제외) | 60 m 초과: 60 m로 자르고 canopy_height_source.clipped로 셈 |
| 체적 표적 다각형 | 다른 다각형 표적과 겹치지 않음 | ConfigError(conflicting_fields) |
| U10 | 2 ≤ U10 ≤ 20 m/s(Bragg 파가 자라고 쇄파가 지배하지 않는 범위) | ConfigError(out_of_range) |
| 풍향 | 0 ≤ wind_dir_deg < 360(북에서 시계 방향, 바람이 불어오는 방향) | ConfigError(out_of_range) |
| 수면 국부 입사각 | 레이더를 향하는 펄스의 θ가 20° ~ 70°(Bragg 영역) | ConfigError(model_out_of_validity) |
| 수면 재질 | water(REQ-026) | ConfigError(invalid_choice) |
| 토지 피복 파일 | 단일 밴드 uint8 GeoTIFF, EPSG 4326, 회전 없음, 영역을 모두 덮음 | 없음·읽기 실패: ConfigError(source_unreadable) / 다른 형식: ConfigError(unsupported_format) / 다른 CRS: ConfigError(unsupported_crs) / 영역 밖: ConfigError(out_of_range) |
| 수관 높이 파일 | 토지 피복과 같은 격자(원점·화소 크기·행열 수 일치) | ConfigError(conflicting_fields) |
| 분류표 | 영역 안에 나오는 모든 코드(nodata 제외)를 덮음 | ConfigError(missing_required, detail에 빠진 코드) |
| 토지 피복 nodata | 영역 안 지면 부산란체 위치에 없음 | ConfigError(out_of_range, detail에 화소 위치) |
| 장면 규모 | 부산란체 ≤ 10⁷(체적 포함) | 기존 규칙(SceneError / ConfigError(out_of_range)) |

## Assumptions

| ID | 가정 | 근거 | 상태 |
|---|---|---|---|
| P1-A38 | 식생은 무작위 방향 가는 쌍극자의 균일 체적입니다. 실제 수관은 줄기·가지의 방향 분포가 있어 교차 편파 비가 이 모델의 −4.77 dB와 다를 수 있습니다(정량 비교는 출처를 확인한 뒤 합니다). 편파 방향성(oriented volume)은 후속 과제입니다 | Q-48, RVoG 기본 가정 | Unvalidated |
| P1-A39 | 소산은 편파와 무관하고(등방), 층 위가 지면과 나란한 국부 평면이라고 봅니다. 숲 가장자리에서 LOS가 층 옆면으로 드나드는 경로는 다루지 않습니다 | Q-48 | Unvalidated |
| P1-A40 | 체적 반사도의 수직 분포가 균일합니다(RVoG). 수관 밀도의 높이 변화는 없습니다 | Q-48 | Unvalidated |
| P1-A41 | 1차 산란만 씁니다. 줄기-지면 이중 반사와 체적-지면 상호작용 항은 없습니다. 그래서 L 대역 숲의 HH 밝기와 HH-VV 위상차(약 180°)가 실제보다 작게 나올 수 있습니다 | Q-48 | Unvalidated |
| P1-A42 | 수면은 1차 Bragg만 씁니다. 긴 파의 기울기 변조(two-scale), 쇄파·거품, 풍상/풍하 비대칭이 없습니다. 실현 가능성 계산에서 C 대역 VV, 입사각 30°, U10 = 10 m/s 풍상 σ⁰는 −11.0 dB이고, 입사각 45°의 HH/VV는 약 −8 dB입니다. 경험식(CMOD 계열)이나 실측과의 정량 대조는 하지 않았습니다 | Q-49, `evidence_pack/p1_volume/feasibility/bragg_elfouhaily_20261217.txt` | Unvalidated |
| P1-A43 | Elfouhaily 스펙트럼의 식과 상수를 원문과 대조했습니다(2026-12-17). 처음 기억에서 옮긴 식 가운데 단파 측 함수 F_m(식 (41))에 L_PM·J_p를 잘못 곱했던 것을 고쳤고(Bragg σ⁰는 0.1 dB 단위에서 그대로), 나머지 식 (2), (3), (24), (30) ~ (32), (34), (40), (44), (49), (57), (59)는 일치했습니다. 원문이 식을 싣지 않은 마찰 속도의 항력 계수는 Wu(1982)의 C_d = (0.8 + 0.065 U10)·10⁻³을 씁니다. 평균 제곱 기울기는 Cox·Munk 깨끗한 해면 값보다 6.3 ~ 12.2 % 큽니다(U10 15·5·10 m/s) | `evidence_pack/p1_volume/source_check/elfouhaily1997_check.md` | Validated(원문 대조, 항력 계수는 Unvalidated) |
| P1-A44 | WorldCover(2021)와 ETH 수관 높이(2020)는 연도가 다르고, 둘 다 10 m 화소라 가장자리 화소가 섞여 있습니다. 잘라 낸 창(AOI + 약 200 m)의 초지·농경지 화소에서 ETH 높이 중앙값이 14 ~ 17 m로 나와, 키 작은 식생의 h_v는 ETH를 쓰지 않고 config 값을 씁니다 | Q-52, `source_data_20261217.txt` | Unvalidated |
| P1-A45 | 지면 부산란체의 분류는 그 측지 위치가 든 10 m 화소 하나로 정합니다(보간 없음). 분류 경계는 화소 경계를 따라 계단 모양입니다 | Q-50 | Unvalidated |
| P1-A46 | GEOREG0 수락 config의 분류표 값(h_v 기본값, κ_e, γ⁰_v)은 장면 매개변수이고 실측에서 정한 값이 아닙니다. 수락은 모델과 그 매개변수 사이의 일치를 보는 것이고, 실제 숲 밝기와의 일치를 보장하지 않습니다 | Q-51 | Unvalidated |
| P1-A47 | 위 P1-5 Accuracy 허용치는 제안값입니다. 사용자 확인 전까지 수락 판정에 쓰고, 확인되면 상태를 바꿉니다 | Q-51 | Unvalidated |
