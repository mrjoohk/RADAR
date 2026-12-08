### 발견
- ID: F-A01 / 축: 오류 / 심각도: WARN
  위치: rd/uf.md:872 / 인용: "u_pp = α_pp/|α_pp|, ρ = u_hh·conj(u_vv)입니다." / 설명: UF-03-12 입력이 허용하는 사용자 ε = [1, 0](uf.md:801 "ε′ ≥ 1, ε″ ≥ 0")이면 R_p의 인자 (ε − 1)이 0이고 R_s ≈ 6e-17(python 확인)이라 u_vv = 0/0이 NaN이 되어 출력 계약 "|u| = 1"(uf.md:870)을 어긴다. UF-03-14 Edge Cases에는 |α_pp| = 0인 경우의 처리가 없다. / 제안: |α_pp| = 0(ε = 1)일 때 u와 ρ의 처리(SceneError로 거부 또는 u = 1로 정의)를 Edge Case로 고정하라.
  의존: 없음
- ID: F-A02 / 축: 오류 / 심각도: WARN
  위치: rd/uf.md:805 / 인용: "model str ∈ {hallikainen1985, klein_swift1977, table:<출처 키>, pec, user}" / 설명: 공통 데이터형 표 rd/if_list.md:63은 "`model: str`(hallikainen1985, klein_swift1977, table:<출처 키>, user)"로 pec 값이 없어 두 문서의 MaterialRecord.model 값 집합이 다르다. / 제안: 두 문서의 model 값 집합을 하나로 맞춰라(pec 포함 여부 결정).
  의존: 없음
- ID: F-A03 / 축: 오류 / 심각도: WARN
  위치: rd/uf.md:2834 / 인용: "원문 대조(P1-A13) 전 계수: source에 \"unvalidated\"를 붙이고, 수락 판정 보고서에 그 사실을 기록" / 설명: UF-03-12는 "계수표·고정값은 원문 대조(P1-A13) 전에는 구현에 넣지 않습니다."(uf.md:808)라고 해 대조 전에는 사슬에 계수가 없는데, 기준 쪽만 미대조 계수로 계산하는 경로를 두어 대조 전 수락 판정이 가능한지가 서로 어긋난다. assumptions_and_constraints_p1.md:67은 "원문 대조 전 값은 Unvalidated로 표시"라고 해 UF-03-12의 '넣지 않음'과도 다르다. / 제안: 원문 대조 전 계수를 사슬과 기준 양쪽에서 쓸지(Unvalidated 표시) 쓰지 않을지 하나의 정책으로 통일하라.
  의존: 없음
- ID: F-A04 / 축: 모호함 / 심각도: WARN
  위치: rd/uf.md:2823 / 인용: "model: str, ∈ {hallikainen1985, klein_swift1977, meissner_wentz2004, table}" / 설명: 입력은 "UF-03-12와 같은 형식"(metal, 사용자 eps 포함)이고 출력에 "pec"가 있는데, metal과 사용자 eps에 해당하는 model 값이 없어 이 두 재질을 어떤 model로 부르는지 정의되지 않는다. UF-08-30도 "예측은 UF-08-25 → 26 → 27입니다."(uf.md:2971)라고만 해 영역마다 model 인자를 어떻게 고르는지(물: klein_swift1977인지 meissner_wentz2004인지 포함) 정하지 않는다. / 제안: model 집합에 pec·user를 더하거나 재질 이름에서 model을 정하는 규칙을 UF-08-25/UF-08-30에 명시하라.
  의존: 없음
- ID: F-A05 / 축: 모호함 / 심각도: WARN
  위치: rd/uf.md:2895 / 인용: "−tan η·cos φ + sin φ ≤ 0(거리 경사가 시선보다 가팔라 그림자): atan2 그대로 계산하되 |θ_or| > π/4면 호출자가 접기 비교에서 뺌" / 설명: 분모 > 0이어도 Lee 예측이 π/4를 넘을 수 있는데(ω = 40°, φ = 45°에서 49.88°, python 확인) 추정량(UF-08-28)은 (−π/4, π/4]로 접혀 비교가 어긋나며, 제외 규칙은 분모 ≤ 0 분기에만 걸려 있다. 반대로 분모 ≤ 0이고 ω ≠ 0이면 atan2 결과가 항상 |θ_or| > π/2라서 "|θ_or| > π/4면"이라는 조건은 사실상 그 분기 전체를 뜻한다. / 제안: 분모 부호와 무관하게 예측값을 추정량과 같은 규칙으로 접거나 |θ_or| > π/4를 일괄 제외하도록 규칙을 하나로 정하라.
  의존: 없음
- ID: F-A06 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:2895 / 인용: "(거리 경사가 시선보다 가팔라 그림자)" / 설명: 분모 ≤ 0은 tan η ≥ tan φ, 즉 레이더 쪽으로 가파르게 기운 면이다. η = 50°, φ = 45°에서 n̂·los = 0.996 > 0(앞면, layover 영역)이고, 그림자인 η = −50°는 분모가 1.55 > 0이다(python 확인). 그러므로 '그림자'라는 물리 설명은 틀렸다. / 제안: 사유를 '레이더 쪽 경사가 look각 이상(layover)'으로 고쳐라.
  의존: 없음
- ID: F-A07 / 축: 모호함 / 심각도: INFO
  위치: rd/uf.md:873 / 인용: "Γ_h·Γ_v = |R_h|²·|R_v|²" / 설명: REQ-027(requirements.md:694)은 "Γ_h = |R_h|², Γ_v = |R_v|²"로 따로 정의한다. UF의 표기는 곱셈 등식으로 읽힐 수 있어, 같은 줄의 σ⁰_vv 식 "(Γ_v + Γ_h)"에 쓸 개별 정의가 모호하다. / 제안: "Γ_h = |R_h|², Γ_v = |R_v|²"로 분리해 적어라.
  의존: 없음
- ID: F-A08 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:968 / 인용: "e^{jφ}를 곱한 값이 P1-A10의 진폭입니다." / 설명: UF 식은 a_hh = √σ_hh·u_hh·e^{jφ}이고 φ′ 항에도 u_vv가 곱해진다. P1-A10(assumptions_and_constraints_p1.md:111)은 a_hh = √(σ_hh/N)·e^{jφ}, a_vv = √(σ_vv/N)·(ρ*·e^{jφ} + √(1−|ρ|²)·e^{jφ′})라서 점 단위로는 같은 값이 아니고 분포(공분산 ρ, 세기)만 같다(⟨s_hh·s_vv*⟩ = ρ·√(σ_hh·σ_vv)는 해석적으로 성립 확인). / 제안: "P1-A10과 같은 2차 통계(공분산)를 가진다"로 표현을 고치거나 P1-A10 식을 UF 형태로 맞춰라.
  의존: 없음
- ID: F-A09 / 축: 모호함 / 심각도: INFO
  위치: rd/uf.md:2976 / 인용: "orientation인데 HV·VH가 모두 없음, copol인데 HH 또는 VV 없음: 해당 지표 skipped(reason=\"channel <x> missing\")" / 설명: UF-08-28의 orientation 추정량은 s_hh·s_vv도 입력으로 요구하는데(uf.md:2912), HH 또는 VV가 없을 때 orientation을 처리하는 규칙이 Edge Case에 없다. / 제안: orientation의 필요 채널을 {HH, VV, HV 또는 VH}로 명시하라.
  의존: 없음

### UNVERIFIABLE
- ID: U-A01 / 위치: rd/uf.md:808 ("ε_∞ = 4.9") / 확인에 필요한 정보: Klein·Swift(1977) 원문의 ε_∞ 값. 웹 검색으로 논문 실재(IEEE TAP 25(1):104-111, https://ieeexplore.ieee.org/document/1141539)와 'X 대역 아래' 적용 범위는 확인했으나 4.9 수치는 원문으로 확인하지 못함.
- ID: U-A02 / 위치: rd/uf.md:807, rd/uf.md:2829 (Hallikainen 표 주파수 행·1.4 GHz 하한, Meissner·Wentz 이중 Debye 식의 계수) / 확인에 필요한 정보: Hallikainen 외(1985) Table 및 Meissner·Wentz(2004) 원문 계수표. 식의 형태는 공개 형태와 일치하지만, 계수값은 문서에 없어 감사할 수 없다(문서 스스로 P1-A13 대조 대상으로 둠).

### 감사 커버리지
- 읽은 파일: rd/uf.md 230-266, 790-1021, 2810-2999행; rd/requirements.md 630-819행; rd/assumptions_and_constraints_p1.md 48-119행; rd/if_list.md의 P1-2/2026-12-07 표시 행(7, 28-29, 61-67, 100-394 중 IF-03·IF-08 관련 부분, 427-431, 516-540).
- 수치 확인(python, 스크래치패드에서 실행, 프로젝트 파일 미수정): 기저 변환 Q = [[cos β, −sin β], [sin β, cos β]]의 오차 ≤ 2.2e-16. β = θ_or(Lee 2000)가 부호를 포함해 일치(φ = 45°에서 ω = 10° → 14.0019°, ω = 20° → 27.2363°, (10°, ±15°) → 18.81°·11.13°, ω = −10° → −14.0019°, 좌·우 관측 모두). 원편파 추정량이 Q(β)·diag(a, b)·Q(β)ᵀ에서 β를 부호까지 복원(실수·복소 a, b). SPM 도체 극한 비 오차는 ε = 10¹⁰에서 ≤ 2.6e-4 dB. 이면각 행렬이 Q(ψ)·diag(1, −1)·Q(ψ)ᵀ와 일치. ω = 20°에서 회전 후 VV 감소는 ε = 8−2j ~ 12−4j에서 1.03 ~ 1.11 dB로 P1-A12와 일치. UF-03-17 진폭식이 ⟨s_hh·s_vv*⟩ = ρ·√(σ_hh·σ_vv), ⟨|s_vv|²⟩ = σ_vv, 교차·동일 편파 무상관을 재현함을 해석적으로 확인.
- 공식 대조(결함 없음): 프레넬 R_h·R_v, 브루스터각 arctan 2, R_v(0) = −R_h(0) = (√ε − 1)/(√ε + 1); SPM R_s·R_p(Hajnsek 2003 형태), gaussian·exponential σ⁰의 정규화 일관성; Oh 1992의 √p·q·g·σ⁰_vv 식; Hallikainen 다항식 형태; Klein·Swift Debye 형태와 e^{jωt} 부호; Meissner·Wentz 이중 Debye 형태; Lee 2002 원편파 추정량과 접기 규칙; UF-01-08의 θ_min·θ_max 극값 논리.
- 웹 확인: Lee 외(2002), IEEE TGRS 40(1):30-41 실재(https://researchr.org/publication/LeeSAKDB02). Klein·Swift(1977), IEEE TAP 25(1):104-111 실재(https://ieeexplore.ieee.org/document/1141539).
- 못 읽은 파일과 사유: Hallikainen 1985, Klein·Swift 1977, Meissner·Wentz 2004, Oh 1992, Lee 2000, Hajnsek 2003의 원문(열람 불가, 외부 문서). rd/if_decomposition.md와 rd/clarification_log.md는 매니페스트 밖이라 읽지 않음.
