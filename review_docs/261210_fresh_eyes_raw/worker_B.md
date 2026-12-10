### 발견
- ID: B-01 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:884 / 인용: "그림자 양 끝(β⁰가 지면 평균과 그림자 안 평균의 dB 중간을 지나는 위치)이 예측(뒷벽 밑선 y = −5 m와 그보다 h·tan θ_i ≈ 10 m 먼 y ≈ −15 m) 대비 각각 ±1 지거리 셀 안에 있고" / 설명: 지면(z = 0) 격자에 결상하면 높이 z인 점은 레이더 쪽으로 z·cot θ_i(45°에서 z)만큼 옮겨지므로, BOX0 지붕(y ∈ [−5, 5], z = 10)은 y′ ∈ [5, 15]에 놓이고 건물 바닥 영역 y′ ∈ [−5, 5]는 앞벽에 가린 지면뿐이라 어둡습니다. 그래서 영상의 어두운 구간은 y′ ≈ −15 ~ +5이고 레이더 쪽 끝은 y = −5가 아니라 앞벽 밑선 +5(약 28 지거리 셀 차이)에서 측정되므로, 올바른 구현도 이 수락 기준을 통과할 수 없습니다. / 제안: 레이더 쪽 경계의 예측을 영상 좌표(지붕 뒷모서리의 layover 위치 y′ = −w/2 + h·cot θ_i)로 다시 유도하거나, 판정을 먼 쪽 경계와 지면 좌표로 투영한 가시성 판정으로 한정하라.
  의존: 없음

- ID: B-02 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:884 / 인용: "그림자에서 4셀 넘게 떨어진 지면의 β⁰가 건물 없는 같은 장면 대비 ±0.5 dB이다." / 설명: "그림자 밖 지면"의 범위에 건물 바닥 영역과 지붕·앞벽 layover 영역(y′ ∈ [5, 15], 지붕 −10 dB가 지면 −15 dB에 겹침)을 빼라는 규정이 없습니다. 이 영역을 넣으면 +0.5 dB를 넘으므로 판정 영역이 정의되지 않은 상태입니다. / 제안: 비교 영역을 건물 바닥, layover(h·cot θ_i), 그림자 구간 밖으로 명시하라.
  의존: 없음

- ID: B-03 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:952-954 / 인용: "Given 같은 장면에서 지면을 sigma0_db −15 dB 면으로 바꾼 config, When 실행하면, Then 혼합 경로 등가 산란체가 0개이다(반사면 자격 없음)." / 설명: 같은 장면의 벽은 "rough concrete SPM"으로 material이 있어 반사면 자격이 있습니다(assumptions_and_constraints_p1.md:133 "정반사(SBR 사슬, 혼합 경로의 반사)는 material이 있는 면에서만 일어납니다", requirements.md:945 "반사면 법선별로 û를 그 면에서 거울 반사한 방향으로 광선을 쏘아"). 따라서 앞벽 앞 지면 부산란체(45°에서 벽까지 거리 < h = 10 m)는 벽 반사 경로를 만들므로 "0개"는 설계 규칙과 모순됩니다. / 제안: 기대값을 "지면 반사 경로 0개(벽 반사 경로는 존재)"로 고치거나, 벽을 sigma0_db 면으로 함께 바꾸라.
  의존: 없음

- ID: B-04 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:947 / 인용: "선 적분 에너지는 4|Γ_g(θ_i)|²·σ⁰_wall(θ_loc)·h·L(L = 벽 길이)입니다. HH/VV 예측은 |Γ_h,g|²σ⁰_hh,wall / (|Γ_v,g|²σ⁰_vv,wall)" / 설명: B-03과 같은 이유로 "벽 정반사 → 지면 부산란체" 경로도 생기고, 그 p_eq도 거울 대칭으로 벽 밑선에 모입니다. 그런데 예측식은 "지면 정반사 → 벽 산란" 한 갈래만 셉니다. SPM에서 σ⁰_hh ∝ |R_h|²이고 θ_loc = θ_i = 45°라서 HH에서는 두 갈래의 에너지가 같습니다(|R_h,w|²·|R_h,g|²로 서로 같음). 그러면 측정 에너지가 예측보다 약 3 dB 커져 ±1.5 dB(requirements.md:951)를 벗어나고, HH/VV 비와 위상 예측도 한 갈래만 반영합니다. / 제안: 예측식에 4|Γ_wall|²·σ⁰_ground·(L·h·cot θ_i) 갈래를 더하거나, 한 갈래만 시험하도록 장면(벽 반사 자격)을 바꾸라.
  의존: 없음

- ID: B-05 / 축: 억지 / 심각도: WARN
  위치: rd/requirements.md:951 / 인용: "max_order 1 실행의 같은 적분 에너지가 max_order 2 대비 10 dB 이상 낮다." / 설명: BOX0는 지붕 깊이 w = 10 m = h·cot 45°라서 지붕 뒷모서리(sigma0_db −10 dB) 띠가 정확히 앞벽 밑선(±2셀) 위로 layover됩니다. ±2셀(±0.7 m) 안의 단일 산란 에너지(지붕 0.1 × 0.7 m × 20 m ≈ 1.4 m²)는 예측 이중 반사 에너지(4·|Γ_h,g|²≈0.39·σ⁰_hh,wall≈0.006·200 m² ≈ 1.8 m², VV는 더 작음)와 같은 차수로 추정되어, 10 dB 여유를 뒷받침할 근거가 없습니다(assumptions_and_constraints_p1.md:144도 근거 없이 같은 수치를 둠). / 제안: 지붕을 더 어둡게 하거나 h ≠ w·tan θ_i인 형상으로 바꾸고, 기준 수치를 독립 예측으로 계산해 적으라.
  의존: 없음(SOIL0 ε ≈ 11.5 − j3.5, 콘크리트 ε ≈ 5는 감사자의 근사)

- ID: B-06 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:949, rd/requirements.md:1187 / 인용: "벽이 rough concrete SPM(s = 1 mm, l = 10 mm, density 10)" / "벽 rough concrete SPM s = 1 mm, l = 10 mm" / 설명: 기존 P1-2 규칙은 레이더를 향한 펄스로 구한 θ_loc가 SPM 0°~70°를 벗어나면 거부합니다(assumptions_and_constraints_p1.md:90 "SPM 0° ~ 70° … ConfigError(model_out_of_validity)", 구현 src/radarsim/config/validate.py:943-949). BOX0·URBAN0의 측벽(법선 ±x)은 squint가 있는 펄스에서만 앞면이 되고 θ_loc ≈ 89°대이므로, P1-1 문서가 예외를 두지 않으면 REQ-034와 REQ-036 수락 장면이 config 단계에서 거부됩니다. / 제안: 메시 rough 면의 유효 입사각 검사 규칙(예외 또는 grazing 펄스 기여 0)을 P1-1 경계 조건표에 명시하라.
  의존: 없음

- ID: B-07 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:834, rd/requirements.md:846-848 / 인용: "max_order int ∈ {1, 2, 3}(기본 3)" / "Given BOX0를 네 가지로 준 config(building 기본형, …), When 장면을 만들면" / 설명: max_order 기본값이 3이고 "max_order ≥ 2면 radar.polarization 필요"(assumptions_and_constraints_p1.md:165)라서, raytracing이나 편파를 지정하지 않은 REQ-031 수락 1의 config는 ConfigError(missing_required)로 거부됩니다. "그림자만 쓰는 config는 편파 없이도 됩니다"(assumptions_and_constraints_p1.md:136)도 max_order 1을 명시해야만 성립합니다. / 제안: 수락 1 Given에 max_order 1 또는 polarization을 적거나, 편파가 없을 때의 기본 max_order 규칙을 정하라.
  의존: 없음

- ID: B-08 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:842, rd/requirements.md:849-851 / 인용: "rough 삼각형은 P1-3 3D 면과 같은 경로로 부산란체를 만듭니다" / "두 실행의 부산란체 위치·위상·σ와 SLC가 비트 동일하고" / 설명: P1-3 면은 다각형 하나에 N = ceil(density·A/cell)을 정하고, ear-clip 삼각형 선택 → 무게중심 → 위상 순으로 난수를 씁니다(src/radarsim/scene.py:140-159, scene_structure.py:125-128). 메시는 삼각형 단위(벽 하나 = 삼각형 2개, 지붕은 부채꼴 분할)이고 그룹은 평면이 아니라 재질 이름 단위입니다. 표본화 단위(삼각형, 동일 평면 그룹, 원 다각형)와 꼭짓점 순서·FaceFrame 원점을 어떻게 재구성할지 정하지 않으면 개수와 난수 소비가 달라 비트 동일을 만족할 수 없습니다. / 제안: 메시 rough 면의 표본화 단위와 다각형 복원·순서 규칙을 IF 설계 전에 요구사항에 고정하라.
  의존: 없음

- ID: B-09 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:913, rd/assumptions_and_constraints_p1.md:137 / 인용: "각 기여는 p_eq에 놓인 산란체로 PulseContributions에 넘깁니다(P1-A20). 블록 안의 진폭은 블록 중심 값이고" / "합성기 계약 유지: … 기존 PulseContributions에 넘깁니다." / 설명: 기존 PulseContributions는 고정된 Scatterers의 scat_index 쌍을 펄스별 기하·안테나 이득·패턴에서 계산해 만듭니다(src/radarsim/signal/contributions.py:73-104). 블록마다 바뀌는 등가 산란체, 블록 고정 진폭, 가시성 v[N, 블록]을 넣을 필드나 경로는 없습니다(AspectPattern.evaluate도 펄스 번호를 받지 않음). GPU impulse_fft는 진폭을 장치에서 직접 계산합니다(rd/if_list.md:212). 따라서 "계약 유지"라는 주장은 근거가 없고, 실제로는 PulseContributionSource와 GPU 경로를 바꿔야 합니다. / 제안: 등가 산란체·가시성이 합성기에 들어가는 경로(블록별 산란체 집합 또는 쌍별 마스크)를 명시하고, 바뀌는 계약을 나열하라.
  의존: 없음

- ID: B-10 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:839, rd/requirements.md:984 / 인용: "metadata.model_assumptions.raytracing: {shadow, max_order, update, block_deg, ray_spacing_lambda}" / "model_assumptions.raytracing에 update와 실제 block_deg(pulse는 null)가 기록된다." / 설명: 현재 스키마는 model_assumptions의 모든 추가 항목을 문자열로 제한합니다(src/radarsim/schemas/metadata.schema.json:67-70 "additionalProperties": {"type": "string"}). 객체와 null 값은 스키마 검증(REQ-011)에서 실패하고, 이에 필요한 스키마 변경이 문서에 없습니다. / 제안: raytracing 항목을 문자열로 기록하거나, 스키마에 model_assumptions.properties.raytracing(객체)을 선택 속성으로 더한다고 명시하라.
  의존: 없음

- ID: B-11 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:916 / 인용: "aperture_fraction 0.25(평판·이면각 방위 패턴 손실 < 0.1 dB)" / 설명: 1 m 평판의 방위 패턴은 sinc²(k·a·sin φ)입니다. 처리 개구 Ψ = 0.25·0.886·λ/L_a(L_a = 1 m, ρ_az 2.26 m에서 역산) = 6.88 mrad이면 끝 각에서 x = 0.696이고, 끝 손실 −0.71 dB, 개구 평균 손실 −0.23 dB입니다(감사자 계산). 수치 주장이 실제의 약 2배 이상 낙관적이고, 평판 ±0.5 dB 허용치 여유의 절반 가까이를 씁니다. / 제안: 패턴 손실을 독립 예측(IF-08)에 넣거나 처리 개구를 줄이고, 괄호 안 수치를 계산값으로 고치라.
  의존: 없음

- ID: B-12 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1199, rd/assumptions_and_constraints_p1.md:146 / 인용: "max |SLC_gpu − SLC_cpu| / max |SLC_cpu| ≤ 1e-4이고(REQ-023)" / "CPU/GPU: REQ-023(max |ΔSLC|/max |SLC| ≤ 1e-4)" / 설명: REQ-023의 지표는 "slc 상대오차 ‖Δ‖/‖ref‖ ≤ 1e-4"(requirements.md:1098)로 L2 노름 비입니다. P1-1은 REQ-023을 인용하면서 다른 지표(최대 절댓값 비)를 씁니다. / 제안: REQ-023과 같은 ‖Δ‖/‖ref‖로 맞추거나, 다른 지표를 쓴다면 REQ-023 인용을 빼고 근거를 적으라.
  의존: 없음

- ID: B-13 / 축: 억지 / 심각도: WARN
  위치: rd/requirements.md:1199 / 인용: "두 백엔드의 가시성 배열과 등가 산란체 수가 같다." / 설명: 기존 계약은 CPU·GPU 사이의 비트 동일을 요구하지 않습니다(rd/if_list.md:384 "GPU와 CPU 사이 비트 동일은 요구하지 않음"). 광선-삼각형 교차의 이진 판정은 모서리·접선 근처에서 부동소수 연산 차이(FMA 등)로 뒤집힐 수 있는데, 약 10⁶개 산란체에서 완전 일치를 보장하는 근거가 없습니다. "같은 알고리즘·같은 판정 순서"(assumptions_and_constraints_p1.md:139)는 같은 산술을 보장하지 않습니다. / 제안: 정확 일치를 요구하려면 판정 산술(FMA 금지, 정밀도)을 계약에 고정하고, 아니면 불일치 비율 상한으로 바꾸라.
  의존: 없음

- ID: B-14 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1196 / 인용: "두 실행 모두 경고 없이 끝나고" / 설명: URBAN0는 aperture_fraction 1.0(셀 약 0.25 × 0.565 m)에서 지면만 약 1.8·10⁶개, 벽·지붕을 합치면 약 3·10⁶개의 scattering 면 부산란체가 나옵니다(감사자 추정). 작업자당 메모리 추정(64 MiB + 928 B/산란체, src/radarsim/signal/contributions.py:24-29, 207-223)이 예산 8 GB를 넘겨 기본 작업자 8을 2~4로 줄이므로, 기존 경로가 WORKERS_CAPPED 경고를 남깁니다(src/radarsim/signal/echo.py:70-72). 그래서 "경고 없이"는 기본 설정에서 성립하지 않습니다. / 제안: 수락 config에 processing.workers를 명시하거나, 허용 경고 목록으로 기준을 바꾸라.
  의존: 없음(산란체 수는 requirements.md:822·1117의 해상도 값과 1187의 장면 치수에서 추정)

- ID: B-15 / 축: 억지 / 심각도: WARN
  위치: rd/requirements.md:977-981, rd/assumptions_and_constraints_p1.md:182 / 인용: "기본 block_deg는 아래 수락 조건을 만족하는 가장 큰 값입니다(P1-A27)." / "기본 block_deg에서 차 에너지 … ≤ −30 dB이고" / 설명: 기본값을 "수락을 통과하는 가장 큰 값"으로 정의하고 수락은 그 기본값이 통과하는지만 보므로, 기준이 동어반복입니다. 또 시험하는 {기본값 × 2, × 4}가 불합격해야 한다는 조건이 없어 "가장 큰 값"을 검증할 수 없습니다. 한 장면(aperture 1.0, BOX0)에서 정한 값을 모든 장면의 기본값으로 쓰는 근거도 없습니다. / 제안: 기본값을 수치로 고정하고, 수락에 "× 2에서 기준 위반" 같은 반증 조건이나 장면 독립적인 오차 한계식을 두라.
  의존: 없음

- ID: B-16 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:879, rd/requirements.md:885-887 / 인용: "산란체 위치 p에서 법선 방향으로 1e-6 m 띄운 점부터 레이더 위치 R까지의 선분이 자기 삼각형이 아닌 삼각형과 0 < t < |R − p|에서 만나면 v = 0입니다" / "그림자 한가운데와 그림자 밖 지면에 둔 점표적(σ 10 m²)" / 설명: 가림 판정의 입력에 점·정준 표적이 포함되는데(requirements.md:873), 이들은 법선도 자기 삼각형(tri_id = −1)도 없습니다. 지면(z = 0) 위 점표적은 시작점이 rough 면이 된 평면 지면 위에 놓여 t ≈ 0 교차의 처리가 정의되지 않으므로, 수락 2의 "그림자 밖 v = 1"이 구현에 따라 달라집니다. / 제안: tri_id = −1 산란체의 띄움 방향(예: +z 또는 û)과 자기 교차 허용 거리를 정하라.
  의존: 없음

- ID: B-17 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:979 / 인용: "Given REQ-032 장면과 REQ-034 장면을 합친 장면(BOX0, 그림자, 이중 반사, max_order 2), aperture_fraction 1.0" / 설명: REQ-032 지면은 sigma0_db −15 dB(반사면 자격 없음), REQ-034 지면은 SOIL0 SPM입니다. 그래서 "합친 장면"의 지면, 벽 재질, 편파 채널(max_order 2는 polarization 필수)이 정해지지 않습니다. / 제안: REQ-035 수락 장면의 지면·벽·채널을 명시하라.
  의존: 없음

- ID: B-18 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1187, rd/requirements.md:1202 / 인용: "3 × 3 상자 건물(밑면 20 m × 20 m, 간격 40 m, 높이 10·20·30 m 순환" / "각 건물의 그림자와 앞벽 이중 반사 선이 측정되거나 사유가 있는 skipped로 기록된다" / 설명: "간격"이 중심 간격인지 건물 사이 틈인지 정의되지 않았습니다. 틈이면 배치 폭이 140 m라 30 m 건물 그림자(45°에서 30 m)가 160 m 지면 밖으로 나갈 수 있습니다. 또 수락 3은 모두 skipped여도 통과하므로 반증할 수 없습니다. / 제안: 간격 정의와 높이 배치 순서를 적고, 측정해야 하는 최소 건물 수를 정하라.
  의존: 없음

- ID: B-19 / 축: 모호함 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:167 / 인용: "블록을 나눠도 넘으면 ConfigError(out_of_range)" / 설명: 메모리 초과를 판정할 key와 추정식이 없습니다. 기존 메모리 추정 거부는 별도 규칙 이름을 씁니다(src/radarsim/config/validate.py:598 "window_too_large"). / 제안: 메모리 거부의 key·violated_rule·추정식을 기존 규칙명과 맞춰 명시하라.
  의존: 없음

- ID: B-20 / 축: 모호함 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:158, rd/requirements.md:844 / 인용: "v, f(삼각형 이상의 다각형은 부채꼴 분할), usemtl, o·g(무시), vt·vn(무시) | 그 밖의 문장은 무시하고 개수를 경고(MESH_SKIPPED_STATEMENTS)" / 설명: 일반 OBJ에 거의 항상 있는 mtllib·s·주석과 f의 "v/vt/vn"·음수 인덱스 형식을 어떻게 처리할지 정의되지 않았습니다. 그래서 정상 파일에서도 경고가 나는지가 구현마다 달라집니다. / 제안: 경고에서 빼는 문장 목록과 f 인덱스 문법을 명시하라.
  의존: 없음

- ID: B-21 / 축: 모호함 / 심각도: INFO
  위치: rd/clarification_log.md:72, rd/problem_statement.md:77 / 인용: "그림자와 다중 반사는 메시 형상과 펄스별 시선에서 구하고" / "그림자와 다중 반사는 원인(메시 형상, 면 재질, 펄스별 시선)에서 구합니다." / 설명: 기본 동작은 블록 중심 펄스 기준 계산(update 기본 block, assumptions_and_constraints_p1.md:138)이라 "펄스별 시선"과 다릅니다. / 제안: "블록(또는 펄스)별 시선"으로 표기를 맞추라.
  의존: 없음

- ID: B-22 / 축: 오류 / 심각도: INFO
  위치: rd/if_list.md:28 / 인용: "`DIELECTRIC_EXTRAPOLATED`(유전율 모델을 자료 범위 밖 주파수에 씀: 토양 f_c < 1.4 GHz, 물 f_c ≥ 8 GHz), `OH_KL_OUTSIDE_DATA`(Oh 면의 kl이 자료 범위 [2.6, 19.7] 밖, 2026-12-07 추가)." / 설명: 공통 경고 코드 목록에는 OH_MV_OUTSIDE_DATA·OH_LOW_INCIDENCE가 없지만, 코드는 이 둘을 등록해 둡니다(src/radarsim/errors.py:24-25). P1-1 새 코드(MESH_SKIPPED_STATEMENTS, MESH_NORMAL_MISMATCH)도 두 곳에 함께 등록하지 않으면 RunLog.warn이 unknown_warning_code로 실패합니다(errors.py:108-109). / 제안: if_list 공통 경고 목록을 errors.WARNING_CODES와 맞추고, P1-1 코드를 함께 등록하라.
  의존: 없음

### UNVERIFIABLE
- ID: U-01 / 위치: rd/assumptions_and_constraints_p1.md:125 ("다중 반사 등가 위치는 RaySAR(Auer 외 2010, IEEE TGRS 48(3))의 "첫·마지막 점 평균" 규약") / 확인에 필요한 정보: 서지(Auer·Hinz·Bamler, IEEE TGRS 48(3), 1445–1456, 2010)는 실재를 확인했습니다(https://elib.dlr.de/66195/). 본문이 "첫·마지막 점 평균" 규약을 정의하는지는 원문 열람이 필요합니다.
- ID: U-02 / 위치: rd/assumptions_and_constraints_p1.md:143 ("±1.0 dB(모서리 회절을 뺀 PO의 알려진 오차 몫)") / 확인에 필요한 정보: 3D SBR/PO가 이면각·삼면각에서 보이는 오차 크기의 출처(문헌·식). 문서에 출처가 없습니다.

### 감사 커버리지
- 읽은 파일: rd/requirements.md(1–1210 전체, P1-1 819–994·1182–1209 포함), rd/assumptions_and_constraints_p1.md(1–184 전체), rd/assumptions_and_constraints.md(전체), rd/clarification_log.md(전체), rd/problem_statement.md(55–86), rd/if_list.md(1–230, 280–540: 공통 데이터형, IF-01·IF-03·IF-04·IF-07·IF-08·IF-09, 검토 이력), src/radarsim/errors.py, src/radarsim/config/schema.py, src/radarsim/config/validate.py(30–450, 920–980과 ConfigError 호출 전 줄 grep), src/radarsim/types.py(50–390), src/radarsim/scene_structure.py(전체), src/radarsim/scene.py(140–180과 함수 목록 grep), src/radarsim/signal/contributions.py(전체), src/radarsim/schemas/metadata.schema.json(전체). 보조로 읽은 파일: src/radarsim/signal/echo.py:60–79(WORKERS_CAPPED 발생 경로), review_docs/261128_sar_reference_review.md(L-18·L-21·P0-5 줄 grep), reference/SAR/sar_imaging/output_docs/260729_0847_sar_tech_strategy_v2.html(C-3 절). 이 두 참조 문서에서 인용한 ID(L-18, L-21, P0-5, C-3)가 실재하고 내용이 일치함을 확인했습니다.
- 웹 검증: Ling·Chou·Lee 1989 IEEE TAP 37(2) pp. 194–205(https://ntrs.nasa.gov/citations/19890046871), Auer 외 2010 IEEE TGRS 48(3)(https://elib.dlr.de/66195/), Woop 외 2013 JCGT 2(1)(https://jcgt.org/published/0002/01/05/paper.pdf)의 서지가 일치합니다. 결맞음 반사 감쇠 exp(−2(ks cos θ)²)(진폭)는 표준 Kirchhoff 결과와 맞고, Möller·Trumbore 1997은 별도로 검색하지 않았습니다.
- 못 읽은 파일과 사유: rd/if_list.md 231–279(IF-05·IF-06, 초점 밖), src/radarsim/config/validate.py 450–920 일부(초점 규칙은 grep으로 확인), src/radarsim/scene.py 나머지(build_scene 조립 세부, 초점 밖). P1-1 코드는 아직 없어 설계↔코드 대조는 기존 계약 코드에 대해서만 했습니다.
