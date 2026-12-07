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
