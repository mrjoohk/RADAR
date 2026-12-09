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
