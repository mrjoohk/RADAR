### 발견
- ID: B-01 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:789 / 인용: "원편파 추정량 θ̂ = ¼[arg⟨s_RR·s_LL*⟩ + π](s_RR = (s_hh − s_vv + 2j·s_hv)/2, s_LL = (s_vv − s_hh + 2j·s_hv)/2, 부호 규약은 IF 설계에서 고정)" / 설명: 이 식에는 Lee(2000) 원편파 방법의 접힘 단계(θ̂ > π/4이면 θ̂ − π/2)가 없어서 값이 [0, π/2]에 갇힙니다. 수평면(ω = 0)은 s_LL = −s_RR이라 arg가 +π이면 90°, −π이면 0°가 나오므로(직접 계산) 0° 예측과 맞지 않고, 부호 규약에서 방위각이 음수로 나오면 |θ̂|가 90° − 14°처럼 나옵니다.
  제안: 추정량에 "θ̂ > π/4이면 θ̂ − π/2"(값을 (−π/4, π/4]로 접기)를 명시하세요.
  의존: 없음

- ID: B-02 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:689-691 / 인용: "Given ε = 10⁶(도체 근사)인 SPM, θ ∈ {20°, 40°, 60°}, ... Then  σ⁰_vv/σ⁰_hh가 [(1 + sin²θ)/cos²θ]² 대비 ±0.01 dB" / 설명: 같은 문서의 R_s·R_p 식(:685)에 ε = 10⁶을 넣고 계산하면 극한값과의 차이가 20°에서 −0.002 dB, 40°에서 −0.009 dB, 60°에서 −0.026 dB입니다. 유한 ε로 생기는 O(1/√ε) 항 때문이라 정확한 구현도 60°에서 ±0.01 dB를 넘고, 40°는 허용치에 거의 붙어 있습니다.
  제안: ε를 10¹⁰ 이상으로 올리거나, 비교 기준을 같은 ε에서 계산한 유한 ε 해석값으로 바꾸세요.
  의존: 없음

- ID: B-03 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:655-656 / 인용: "θ ∈ [0°, 89°]를 0.01° 간격으로 R_h, R_v를 계산하면, Then  |R_v|가 θ_B = arctan 2(63.43°)에서 최소이고 |R_v(θ_B)| ≤ 1e-9" / 설명: θ_B = 63.43495°는 0.01° 격자 위에 없습니다. 격자 최소는 63.43°에서 |R_v| = 8.1e-5라서(직접 계산) 격자 위 값으로 판정하면 1e-9 기준이 반드시 실패하고, 정확한 θ_B에서 따로 평가해야 통과합니다.
  제안: "|R_v(θ_B)|는 해석 θ_B에서 따로 평가하고, 격자 최솟값 위치는 θ_B에서 ±0.01° 안"처럼 두 판정을 나눠 쓰세요.
  의존: 없음

- ID: B-04 / 축: 억지 / 심각도: WARN
  위치: rd/requirements.md:657-659 / 인용: "순수한 물·바닷물(35 ‰, 20 °C, BANDSET 세 주파수), When  유전율을 계산하면, Then  ε′·ε″가 각각 원문에서 옮긴 기준값(...) 대비 ±2 %이다." / 설명: Klein-Swift(1977)는 L·S 대역 실험실 측정에 기반하고, IEEE 초록은 X 대역보다 낮은 주파수에서의 정확도를 밝힙니다. 그래서 5.4·9.65 GHz에서 "원문에서 옮긴" 기준값은 측정값이 아니라 같은 식의 계산값이 되기 쉽고(자기 대조), X 대역 적용은 원문 유효 범위 밖일 수 있습니다. 그런데도 토양과 달리 물에는 외삽 경고가 없습니다(assumptions_and_constraints_p1.md:87-88).
  제안: 물 기준값의 출처(측정표, 다른 독립 모델)를 대역별로 정하고, 원문 유효 범위 밖 주파수에는 외삽 경고를 붙이세요.
  의존: 없음 (웹 확인: https://ieeexplore.ieee.org/document/1141539 , https://ntrs.nasa.gov/api/citations/20220017165/downloads/Status_of_the_Dielectric_Constant_of_Sea_Water_at_L-Band_for_Remote_Sensing_of_Salinity-2.pdf)

- ID: B-05 / 축: 억지 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p1.md:69 / 인용: "채널 세기 비(σ⁰_hh/σ⁰_vv, σ⁰_hv/σ⁰_vv): ±0.3 dB. 두 채널이 같은 셀을 쓰므로 평균 오차가 상당 부분 상쇄됩니다." / 설명: P1-A10(:99)은 a_hv의 위상을 독립 스트림 φ″에서 뽑으므로, HV와 VV의 스페클은 독립이고 오차가 상쇄되지 않습니다. 셀 2000개(REQ-027 수락 2, requirements.md:692)에서 독립 평균 두 개의 비는 표준편차가 약 0.137 dB이고, ±0.3 dB를 벗어날 확률이 비 하나에 약 2.9%, look 3개를 합치면 약 8.4%입니다. 이는 Q-23이 ν̂에서 고친 것과 같은 종류의 seed 의존 실패입니다.
  제안: σ⁰_hv/σ⁰_vv의 독립 셀 수를 늘리거나(예: ≥ 10⁴) 허용치를 통계 표준편차에 맞춰 다시 정하고, "상쇄" 근거는 동일 편파 비에만 쓰세요.
  의존: 없음

- ID: B-06 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:729-730 / 인용: "HV와 VH를 잡음 off로 각각 실행하고, 잡음 on으로 다시 각각 실행하면, Then  잡음 off의 두 SLC는 비트 동일하고, 잡음 on에서 표적이 없는 영역의 두 SLC 상관은 |γ| ≤ 0.05이다." / 설명: 잡음 영역의 독립 셀 수가 정해져 있지 않습니다. 참 상관이 0이면 P(|γ| > 0.05) ≈ exp(−N·0.05²)라서, IF-08 최소 셀 수 N = 1000(if_list.md:311)에서도 약 8%의 정상 실행이 실패합니다. 또 "같은 장면"이 정해져 있지 않아, SPM 면만 있는 장면이면 HV 진폭이 0이라 잡음 off 비트 동일 판정이 무의미해집니다.
  제안: 잡음 영역 독립 셀 수(≥ 10⁴)를 명시하고, 교차 편파가 0이 아닌 장면(Oh 면 또는 ψ = 22.5° 이면각)을 지정하세요.
  의존: 없음

- ID: B-07 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:756-758 / 인용: "삼면각(a = 1 m), 이면각(1 m × 1 m, ψ = 0°), 이면각(ψ = 22.5°)을 서로 떨어뜨린 X 대역 GEOM0 장면 ... 이면각 ψ = 0°는 ... HV 피크 ≤ HH 피크 −40 dB" / 설명: ψ = 22.5° 이면각은 HV 채널에서 강한 표적이라, 그 사이드로브가 ψ = 0° 이면각 위치의 HV 값을 정합니다. 균일 윈도우 sinc 사이드로브가 −40 dB 아래로 내려가려면 한 축으로 약 35 해상도 셀이 떨어져야 하는데, 간격("서로 떨어뜨린")과 "피크"를 읽는 방법이 정해져 있지 않습니다.
  제안: 표적 간 최소 간격(해상도 단위)과 윈도우를 명시하고, 피크를 화소 최댓값으로 읽는지 칩 보간 값으로 읽는지 정하세요.
  의존: 없음

- ID: B-08 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:789 / 인용: "각 면의 평균 σ⁰_vv가 θ_loc 예측 대비 ±0.5 dB이다." / 설명: σ⁰ 산출물은 평면 지면 입사각으로 구한 σ⁰ = β⁰·sin θ_i인데(REQ-007, requirements.md:222-225), 기울어진 면의 참 면적 σ⁰는 β⁰·|n̂·n̂_sp|입니다(REQ-014, :438). 방위 경사 ω에서는 둘이 cos ω만큼 다르고, ω = 20°에서 약 0.27 dB로 허용치의 절반을 차지합니다. REQ-014는 이 혼동을 피하려고 β⁰로 판정했지만, REQ-030은 어느 σ⁰를 쓰는지 정하지 않았습니다.
  제안: REQ-030 판정량을 "β⁰ 평균 vs σ⁰_vv(θ_loc)/|n̂·n̂_sp|"처럼 REQ-014와 같은 면적 정규화로 정의하세요.
  의존: 없음

- ID: B-09 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:731-733 / 인용: "P0 기준 config 5종과 P1-3 증적 config(polarization 키 없음), When  실행하면, Then  산출물 해시가 변경 전 기록(`evidence_pack/p1_speckle/p0_regression_hashes_20261205.json` 등)과 같고" / 설명: 인용한 파일에는 P0 config 5종(C_surface_taylor, L_point_noise, X_point_fast, X_point_truth, X_surface_noise)만 있습니다. evidence_pack/p1_speckle 아래에도 P1-3 증적 config의 해시 기록은 없고, "P1-3 증적 config"가 어느 config를 가리키는지 정의되지 않았습니다. 그래서 P1-3 회귀 판정은 기준 없이 "등"에 기대고 있습니다.
  제안: P1-2 작업 전에 기록할 P1-3 config 목록과 해시 파일 경로를 명시하세요.
  의존: 없음

- ID: B-10 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p1.md:63 / 인용: "면은 sigma0_db(편파 무관 상수, P0·P1-3 방식)와 scattering(+material) 중 정확히 하나를 가집니다. scattering 면이 있는 config는 radar.polarization이 있어야 합니다." / 설명: 다음 경우의 동작과 violated_rule이 경계 조건표(:78-92)에 없습니다. 둘 다 있거나 둘 다 없는 면, scattering 없이 material만 있는 면, material 없는 scattering 면, polarization 없이 준 orientation_deg·scattering_matrix(P1-A15 :104에 따르면 "지금처럼 σ만 씁니다"라서 조용히 무시됨). REQ-001·REQ-025는 조용히 무시되거나 읽히지 않는 키를 금지합니다(requirements.md:22, :976). 또한 기존 계약은 sigma0_db를 필수 필드로 둡니다(src/radarsim/config/schema.py:161 "sigma0_db": ("float", "dB", True)).
  제안: 키 조합별 거부 규칙(violated_rule 이름 포함)과 material 필수 여부를 경계 조건표에 추가하세요.
  의존: 없음

- ID: B-11 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:678 / 인용: "rho_hhvv complex |ρ| ≤ 1(oh, 선택)" (같은 문제: :750 "scattering_matrix [[hh, hv], [vh, vv]] complex(선택)", :759 "[[1, 0.5j], [0.5j, −0.5]]") / 설명: config는 YAML/JSON(REQ-001)인데 두 형식 모두 복소수 리터럴이 없고, 복소수 표기 규약(예: [re, im])이 정의되지 않았습니다. 기존 config 해시는 복소수를 받으면 unhashable_value로 거부합니다(src/radarsim/config/validate.py:760). 그리고 |ρ| > 1 행은 경계 조건표에 없습니다.
  제안: 복소 config 값의 직렬화 형식과 |ρ| > 1의 violated_rule을 정의하세요.
  의존: 없음

- ID: B-12 / 축: 억지 / 심각도: WARN
  위치: rd/requirements.md:643 / 인용: "surface.material: {name ∈ {soil, water, concrete, asphalt, metal}} 또는 {eps: [ε′ float ≥ 1, ε″ float ≥ 0]}" / 설명: SPM·Oh 식(:685-686)에 metal(완전 도체, ε 무한)을 넣는 극한 규칙이 없습니다. 또 Oh는 맨땅 토양 측정에서 만든 경험식인데, water·concrete·metal에 쓰는 것을 막거나 경고하는 규칙이 없습니다. water는 problem_statement.md:61이 범위 밖으로 둔 "수면 산란"과도 겹칩니다.
  제안: 재질 × 모델 허용 조합(Oh는 soil만, metal은 SPM 극한식 또는 거부)과 water 사용 범위를 명시하세요.
  의존: 없음 (웹 확인: https://dblp1.uni-trier.de/rec/journals/tgrs/OhSU92.html — 맨땅 토양 측정 기반 경험 모델)

- ID: B-13 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:651 / 인용: "콘크리트·아스팔트는 대역별 고정값 표입니다. 계수표와 고정값에는 원문 표 번호·쪽을 함께 기록합니다(P1-A13)." / 설명: P1-2 출처 목록(assumptions_and_constraints_p1.md:55)에는 콘크리트·아스팔트 값의 원문이 없고, REQ-026 수락 기준(:654-662)에도 두 재질의 판정이 없습니다. 그래서 "원문 표 번호·쪽" 기록 의무를 지킬 근거와 검증 경로가 모두 없습니다.
  제안: 콘크리트·아스팔트 값의 출처를 지정하고, 대역별 기준값 대조 수락 기준을 추가하세요.
  의존: 없음

- ID: B-14 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:678 / 인용: "{model ∈ {spm, oh}, rms_height_m float > 0, corr_length_m float > 0, correlation ∈ {gaussian, exponential}(spm), ...}" / 설명: corr_length_m에는 (spm) 한정이 없어 Oh에서도 필수로 읽힙니다. 그런데 Oh 수락(:692 "Oh(s = 5 mm, ks ≈ 1.0)")은 l을 주지 않고, 경계 조건표는 l을 써야 하는 kl 경고를 둡니다(assumptions_and_constraints_p1.md:83). 또 correlation의 기본값과, soil·water 파라미터가 놓이는 키 경로(:644-645)도 정해져 있지 않습니다.
  제안: 모델별 필수·선택 필드, 기본값, 중첩 키 경로를 표로 고정하세요.
  의존: 없음

- ID: B-15 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:660-662 / 인용: "이름이 없는 재질 ... 셋째는 ConfigError(violated_rule="invalid_choice")가 발생한다." / 설명: 기존 규약에서 필드가 없으면 missing_required(src/radarsim/config/validate.py:182)이고, 등록되지 않은 값이면 invalid_choice(:135)입니다. "이름이 없는"이 둘 중 어느 경우인지 모호합니다.
  제안: "등록되지 않은 재질 이름"으로 바꿔 쓰세요(이름 필드가 빠진 경우는 missing_required로 따로 두세요).
  의존: 없음

- ID: B-16 / 축: 오류 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:92 / 인용: "| 이면각 orientation_deg | 유한 실수(시선축 회전 ψ, 도) | ConfigError(type_mismatch) |" (같은 문제: :82 "s > 0, l > 0, ... | ConfigError(model_out_of_validity)") / 설명: 기존 규약에서 비유한 수는 non_finite(validate.py:121, :151) 또는 P1-3 하위 필드의 out_of_range(requirements.md:586-588)이고, "> 0" 위반은 out_of_range(validate.py:682)입니다. P1-2는 같은 종류의 위반에 다른 규칙 이름을 붙였습니다.
  제안: 비유한은 non_finite 또는 out_of_range로, s·l ≤ 0은 out_of_range로 맞추고, ks·kl 유효 범위만 model_out_of_validity로 두세요.
  의존: 없음

- ID: B-17 / 축: 모호함 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:84 / 인용: "장면의 모든 scattering 면에서 SPM 0° ~ 70°, Oh 10° ~ 70°(config 단계에서 궤적·면 법선으로 범위 계산) | ConfigError(model_out_of_validity)" / 설명: P1-3은 레이더를 등지는 면을 "오류 아님, 그 펄스 기여 0"으로 정했습니다(:28, P1-A1). 이 규칙대로면 일부 펄스나 모든 펄스에서 등지는 scattering 면(θ_loc > 90°)은 거부됩니다. 두 규칙의 우선순위가 정해져 있지 않습니다.
  제안: θ_loc 범위 검사를 앞면(n̂·LOS > 0) 펄스에만 적용할지 명시하세요.
  의존: 없음

- ID: B-18 / 축: 모호함 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:99 / 인용: "φ는 P0의 위상, φ′·φ″는 장면 seed의 새 스트림입니다." / 설명: 공통 난수 규약은 scene·noise 두 스트림과 epoch 세 번째 스트림만 두고, 텍스처·미세 군집은 scene 스트림에서 순서대로 뽑습니다(rd/if_list.md:28). "새 스트림"의 spawn 식별이 없고, φ′·φ″를 채널과 무관하게 항상 같은 순서로 뽑아야 한다는 조건도 없습니다. 이 조건이 없으면 채널 간 간섭성이 구현에 따라 깨질 수 있습니다. 잡음 스트림에 "채널을 넣는" 방식(:62)도 정의되지 않았습니다.
  제안: φ′·φ″ 스트림의 SeedSequence 경로와 채널 무관 추출 규칙, 채널별 잡음 스트림 유도식을 명시하세요.
  의존: 없음

- ID: B-19 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:717 / 인용: "metadata.polarization: {channel str, basis "BSA"}" / 설명: 메타데이터 스키마는 최상위 additionalProperties가 false라(src/radarsim/schemas/metadata.schema.json:6) 스키마를 바꿔야 하는데, 편파 없는 실행에서 키를 빼는지 null로 두는지 정해지지 않았습니다. REQ-011이 요구하는 model_assumptions 자동 항목(산란 모델, 유전율 모델, 편파 기준)도 P1-2에 추가되지 않았습니다.
  제안: 편파 없는 실행에서는 키를 생략한다고 명시하고, model_assumptions에 추가할 항목을 적으세요.
  의존: 없음

- ID: B-20 / 축: 모호함 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:61 / 인용: "k̂는 레이더에서 산란체로 가는 시선 단위 벡터" / 설명: 기존 계약의 LOS는 산란체에서 레이더 쪽입니다(rd/if_list.md:42 "los는 산란체 → 레이더 단위벡터"). P1-2의 k̂는 그 반대라 θ_loc = arccos(−n̂·k̂)(requirements.md:785)의 부호를 섞어 쓰기 쉽습니다. REQ-030의 γ(거리 경사)와 θ(편파 방위각)도 상관 |γ|, 입사각 θ와 기호가 겹칩니다.
  제안: k̂ = −LOS 관계를 명시하고, Lee 식의 기호를 다른 문자로 바꾸세요.
  의존: 없음

- ID: B-21 / 축: 오류 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:87 / 인용: "f_c > 18 GHz면 오류" / 설명: 대역 범위가 X 상한 12 GHz라(assumptions_and_constraints.md:32) 18 GHz를 넘는 f_c는 frequency_out_of_band에서 먼저 거부되므로, 이 규칙은 도달할 수 없는 사문입니다.
  제안: 삭제하거나 "대역 확장 시 적용"으로 표시하세요.
  의존: 없음

- ID: B-22 / 축: 오류 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:67-74 / 인용: "**Accuracy (P1-2 수락 허용치, 가정 P1-A14):**" / 설명: 이 허용치 목록에는 REQ에서 쓰는 다음 허용치가 빠져 있습니다. |γ_hhvv| = 0.50 ± 0.05(requirements.md:727), Pauli ≤ −30 dB(:764), 점표적 세기비 ±0.1 dB·위상 ±5°(:761), 삼면각 HH 피크 ±0.5 dB(:758), 수평면 σ⁰_hv ≤ σ⁰_vv −40 dB(:792). 그래서 P1-A14(Unvalidated) 관리 대상과 실제 수락 수치가 맞지 않습니다.
  제안: REQ-026~030의 모든 허용치를 목록에 올리세요.
  의존: 없음

- ID: B-23 / 축: 오류 / 심각도: INFO
  위치: rd/problem_statement.md:51 / 인용: "System: IF-03(장면·표적 구성: 재질, 거칠기, 산란 행렬), IF-04(raw 합성: 편파별 진폭), IF-07(산출물·메타데이터: 편파 채널 표시), IF-08(평가: 입사각별 σ⁰, 편파 지표). IF-01(config 검증)에 새 키가 더해집니다." / 설명: 채널별 잡음 스트림과 새 장면 스트림(φ′·φ″)은 난수 스트림을 소유한 IF-09의 계약을 바꾸는데(rd/if_list.md:28, :335), 영향 범위에 IF-09가 없습니다.
  제안: 영향 범위에 IF-09(난수 스트림)를 추가하세요.
  의존: 없음

### UNVERIFIABLE
- ID: U-B01 / 위치: rd/requirements.md:657-659 ("토양(Hallikainen 표 주파수 1.4, 4, 6, 8, 10, 12, 14, 16, 18 GHz 중 원문 표가 주는 조합, m_v ∈ {0.1, 0.3}) ... 원문에서 옮긴 기준값 ... ±2 %") / 확인에 필요한 정보: Hallikainen 외(1985) Part I 원문에 다항식 계수표 말고 (주파수, m_v, 토양 조직)별 ε′·ε″ 수치표가 있는지 확인해야 합니다. 계수표뿐이면 기준값은 같은 다항식의 계산값이라 대조가 자기 참조가 됩니다. 시험할 모래·점토 조합도 원문 표 구성에 달려 있습니다.
- ID: U-B02 / 위치: rd/assumptions_and_constraints_p1.md:55 ("SPM 계수 R_s·R_p와 σ⁰식은 Ulaby·Long(2014) 및 Hajnsek 외(2003, X-Bragg 논문의 Bragg 계수)") / 확인에 필요한 정보: 두 원문의 식 번호·쪽이 필요합니다. 식 자체(가우스·지수 상관 σ⁰, Bragg α_hh·α_vv)는 표준형과 일치함을 유도로 확인했고, Oh(1992), Hallikainen(1985), Klein-Swift(1977), Lee 외(2000)의 서지는 웹으로 실재를 확인했습니다. Lee 식 tan θ = tan ω/(−tan γ cos φ + sin φ)의 예측값 14.0°·27.2°는 재계산으로 맞습니다.

### 감사 커버리지
- 읽은 파일: rd/requirements.md(전체 987행), rd/assumptions_and_constraints_p1.md(전체), rd/assumptions_and_constraints.md(전체), rd/clarification_log.md(전체), rd/problem_statement.md(전체), rd/if_list.md(1-60, 275-344행), src/radarsim/config/schema.py(전체), src/radarsim/config/validate.py(170-289, 360-784행과 규칙 이름 grep), src/radarsim/types.py(150-249행과 grep), src/radarsim/schemas/metadata.schema.json(전체), evidence_pack/p1_speckle/p0_regression_hashes_20261205.json(키 목록), evidence_pack/p1_speckle 파일 목록. 수치 재계산(Brewster 격자, SPM 도체 극한, Lee 예측, 추정량 수평면 값, 통계 실패 확률)은 scratchpad 스크립트로 했습니다.
- 못 읽은 파일과 사유: rd/if_list.md의 61-274·345-455행과 validate.py의 1-169·290-359행은 감사 초점(P1-2 대조)과 직접 관련이 적어 읽지 않았습니다. review_docs/261128_sar_reference_review.md(L-14·L-15·L-19 원문)는 매니페스트에 없습니다. 외부 원문(Hallikainen 표, Ulaby·Long, Hajnsek)은 열람할 수 없습니다.
- 웹 검증 URL: https://dblp1.uni-trier.de/rec/journals/tgrs/OhSU92.html , https://www.scilit.net/publications/37ef72fb2c481c22d5b3e468ef9949be , https://scilit.com/publications/6340d526779cee5f9bd11418a76d8878 , https://ieeexplore.ieee.org/document/1141539 , https://ntrs.nasa.gov/api/citations/20220017165/downloads/Status_of_the_Dielectric_Constant_of_Sea_Water_at_L-Band_for_Remote_Sensing_of_Salinity-2.pdf
