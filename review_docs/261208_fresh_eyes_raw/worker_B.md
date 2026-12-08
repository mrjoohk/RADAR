### 발견
- ID: F-B01 / 축: 오류 / 심각도: WARN
  위치: rd/uf.md:49 / 인용: "복소수 형은 [re, im] 두 실수 목록이고 complex128로 바꿔 넣습니다" / 정규화본에 complex128을 넣으면, 기존 IF-07 코드 src/radarsim/products/metadata.py:181 `"config_values": {k: _jsonable(v.value) for k, v in vc.values.items()}`가 그 값을 처리하지 못합니다. `_jsonable`에는 complex 분기가 없으므로 rho_hhvv나 scattering_matrix를 쓴 편파 실행은 metadata.json 직렬화(json.dumps, metadata.py:461)에서 실패합니다. UF-07-02 P1-2 개정(uf.md:2014)은 scene_truth와 polarization만 [re, im]으로 다루고 config_values는 다루지 않습니다(UF-01-05는 해시 직렬화만 다룸). / 제안: UF-07-02 개정에 config_values의 complex → [re, im] 변환과, 이를 확인하는 시험을 넣을 것.
  의존: 없음
- ID: F-B02 / 축: 모호함 / 심각도: WARN
  위치: rd/uf_if_coverage_review.md:159 / 인용: "1.3 GHz 토양 경고, m_v 0.6·granite·name 누락 오류 (REQ-026) | UF-01-02(invalid_choice), 01-04, 07-02 | PASS" / REQ-026 수락 4는 "name 필드가 없는 material → missing_required"를 요구합니다. 그런데 if_list.md:102와 uf.md:801은 name이 없는 `{eps: [ε′, ε″]}` 형식을 유효 입력으로 둡니다. UF-01-02와 UF-01-04의 Edge Case 및 규칙 목록(uf.md:58-59, 122) 어디에도 name 누락을 missing_required로 판정하는 규칙이 없는데, 커버리지는 PASS로 판정했습니다. / 제안: name이 없을 때 eps가 있으면 user, 없으면 missing_required(key=material.name)로 규칙을 정하고 UF-01-04 Edge Case에 추가할 것.
  의존: 없음
- ID: F-B03 / 축: 오류 / 심각도: INFO
  위치: rd/uf_if_coverage_review.md:325 / 인용: "P1-2 UF 14개와 개정 20개도 PASS입니다(2026-12-07)" / if_decomposition.md:856은 개정 UF를 19개만 열거하고, UF-04-11은 같은 문서 356행에서 "변경 없음"입니다. 반면 uf.md에는 UF-04-11에도 "P1-2(2026-12-07): 변경 없음" 줄(uf.md:1340)이 있어 20개로 셌습니다. 문서 사이에서 개수가 다릅니다. / 제안: 개정 개수를 19(UF-04-11은 무변경 주석)로 통일하거나, 분해 문서 목록에 UF-04-11을 넣을 것.
  의존: 없음
- ID: F-B04 / 축: 오류 / 심각도: INFO
  위치: rd/if_list.md:63 / 인용: "`model: str`(hallikainen1985, klein_swift1977, table:<출처 키>, user)" / uf.md:805의 UF-03-12 출력은 model ∈ {hallikainen1985, klein_swift1977, table:<출처 키>, pec, user}로 "pec"을 포함합니다. 공통 데이터형 정의와 UF 계약의 값 집합이 다릅니다. / 제안: if_list 공통 데이터형에 pec을 추가할 것.
  의존: 없음
- ID: F-B05 / 축: 오류 / 심각도: INFO
  위치: rd/if_list.md:66 / 인용: "`face_incidence_rad: dict[target_id, (θ_min, θ_max)]`" / uf.md:87(UF-01-03)과 UF-01-08 출력은 앞면 펄스가 없는 면에 대해 `(θ_min, θ_max) | None`을 냅니다. UF-01-04도 None인 면을 판정에서 뺍니다. 공통 데이터형에는 None 경우가 없습니다. / 제안: 공통 데이터형의 값 형을 `(θ_min, θ_max) | None`으로 고칠 것.
  의존: 없음
- ID: F-B06 / 축: 오류 / 심각도: INFO
  위치: rd/uf.md:49 / 인용: "모두 기본값이 없는 `omit_when_absent` 키입니다" / omit_when_absent는 최상위 KeySpec 속성입니다(src/radarsim/config/schema.py:31). scattering·material·orientation_deg·scattering_matrix는 TARGET_FIELDS의 표적 하위 필드이고(schema.py:154-164), 해시 불변은 `_normalize_targets`가 없는 하위 키를 추가하지 않기 때문에 성립합니다. 회귀 결론은 맞지만 근거로 든 메커니즘이 실제 코드와 다릅니다(uf.md:164도 같은 서술). / 제안: radar.polarization만 omit_when_absent이고, 나머지는 선택 하위 필드(TARGET_FIELDS required=False)라고 구분해 적을 것.
  의존: 없음
- ID: F-B07 / 축: 억지 / 심각도: INFO
  위치: rd/if_list.md:537 / 인용: "REQ-024 기준 장면(편파 키 없음)의 시간은 바뀌지 않습니다" / UF-04-07 개정(uf.md:1215)은 ChannelPattern이 없어도 phase를 [k, n_c]로 브로드캐스트해 출력합니다. 그러면 편파 키가 없는 실행에서도 청크마다 배열 할당과 gather가 늘어납니다. 출력 비트 동일은 유지되지만, 시간이 바뀌지 않는다는 주장에는 측정 근거가 없습니다. 실측으로 정한 작업자 메모리 모델(contributions.py:23 WORKER_BYTES_PER_SCATTERER = 800)을 편파 실행의 쌍별 ChannelPattern 임시 배열에 맞춰 다시 보는 방안도 설계에 없습니다. / 제안: ChannelPattern이 없으면 phase 배열을 만들지 않는 분기를 명시하고, 편파 실행의 작업자당 메모리 추정을 UF-04-14에 추가할 것.
  의존: 없음
- ID: F-B08 / 축: 오류 / 심각도: INFO
  위치: rd/if_list.md:334 / 인용: "regions{target_id: {sigma0_db{채널}, ratio_db{hh_vv, hv_vv}, predicted_ratio_db, copol{abs_gamma, phase_deg, predicted_phase_deg, n_cells}, hh_hv_abs_gamma, orientation{theta_or_deg, predicted_deg, n_cells}?, pauli_mean{odd, even}}}" / UF-08-30(uf.md:2979)은 피크 세기가 0이면 `ratio_db = null, zero_peak = true`를 기록하고, 커버리지 표(uf_if_coverage_review.md:168)는 REQ-029 판정을 이 "zero_peak 규약"에 기댑니다. 그러나 IF-08 Output Contract의 pol_metrics.json 스키마에는 zero_peak 키가 없습니다. / 제안: pol_metrics.json의 targets 스키마에 zero_peak와 ratio_db null 허용을 추가할 것.
  의존: 없음
- ID: F-B09 / 축: 모호함 / 심각도: INFO
  위치: rd/uf.md:807 / 인용: "soil: Hallikainen 1985 다항식 ε′·ε″ = (a0 + a1·S + a2·C) + (b0 + b1·S + b2·C)·m_v + (c0 + c1·S + c2·C)·m_v²" / 문서 전체에서 "·"를 곱과 나열에 함께 써서, 이 줄은 ε′와 ε″의 곱 하나에 계수 한 벌을 쓰는 식으로 읽힙니다. Hallikainen식은 ε′와 ε″가 서로 다른 계수표를 씁니다. 같은 혼용이 uf.md:873 "Γ_h·Γ_v = |R_h|²·|R_v|²"에도 있습니다(의도는 Γ_h = |R_h|², Γ_v = |R_v|²). / 제안: "ε′와 ε″ 각각 별도 계수(a_i′, a_i″ …)"로, Γ_h·Γ_v는 두 식으로 나눠 적을 것.
  의존: 없음
- ID: F-B10 / 축: 오류 / 심각도: INFO
  위치: rd/if_decomposition.md:841 / 인용: "| UF-03-17 | IF-03 | evaluate_channel_amplitude | channel, spec, material, float64 [n,3], float64 [n] ×2, float64 [n,2] | float64 [n] ×2 | UF-local |" / uf.md:957-963과 분해 트리(같은 문서의 UF-03-17 Input)에는 k_rad_per_m float64와 normal float64 [3]이 입력으로 있는데, 요약 표에는 둘 다 빠져 있습니다. / 제안: 요약 표 입력에 float64(k)와 float64 [3](normal)을 추가할 것.
  의존: 없음
- ID: F-B11 / 축: 오류 / 심각도: INFO
  위치: rd/uf_if_coverage_review.md:4 / 인용: "의도적 독립 중복 4건은 사유를 기록했습니다. 연결 간선 검사에서 CHAIN BREAK 2건을 찾았고 둘 다 고쳤습니다." / 같은 문서 §4(P1-2 개정본)는 의도적 독립 중복 9건과 CHAIN BREAK 5건으로 판정합니다. P1-2 개정 때 머리 판정문을 갱신하지 않았습니다. / 제안: 머리 판정문의 개수를 §4와 맞출 것.
  의존: 없음

### UNVERIFIABLE
- ID: U-B01 / 위치: rd/if_list.md:48 (Oh 유효 범위 "0.1 ≤ ks ≤ 6, ... kl이 [2.6, 19.7] 밖이면 OH_KL_OUTSIDE_DATA") / 확인에 필요한 정보: Oh·Sarabandi·Ulaby(1992) 원문의 자료 범위 표. 서지 정보(IEEE TGRS 30(2), 370-381)는 웹에서 확인했습니다(https://dblp1.uni-trier.de/rec/journals/tgrs/OhSU92.html). 범위 수치는 검색 결과로 확인하지 못했고, 문서 스스로도 P1-A13 Unvalidated로 표시합니다.
- ID: U-B02 / 위치: rd/uf.md:872 (SPM σ⁰ 정규화 "4k⁴s²l²cos⁴θ … (gaussian), 8k⁴s²l²cos⁴θ … /(1 + 4k²l²sin²θ)^{3/2}(exponential)") / 확인에 필요한 정보: Ulaby·Long(2014) 또는 Fung의 SPM식과 상관 스펙트럼 W(K) 정규화 원문. 두 상관 함수의 계수 4와 8이 같은 정규화를 따르는지는 원문 대조가 필요합니다.
- ID: U-B03 / 위치: rd/uf.md:808 (Klein-Swift "ε_∞ = 4.9", f_c ≥ 8 GHz 외삽 기준) / 확인에 필요한 정보: Klein·Swift(1977, IEEE TAP 25(1)) 원문의 ε_∞ 값과 적용 주파수 범위 서술.
- ID: U-B04 / 위치: rd/uf.md:794, rd/uf.md:2917 (원편파 추정량 θ̂ = ¼[arg⟨s_RR·s_LL*⟩ + π]와 접기 규칙, "Lee 외 2002") / 확인에 필요한 정보: Lee 외(2002, IEEE TGRS 40(1)) 원문의 식 번호와 부호 규약. 내부 정합은 수치로 확인했습니다. 머리말 규약의 β가 Lee 2000 식과 (45°,10°,0) 14.0019°, (45°,20°,0) 27.2363°, (45°,10°,±15°) 18.81°·11.13°에서 일치하고, S = Q(θ)diag(a,b)Q(θ)ᵀ에 대해 추정량이 θ를 부호까지 돌려줍니다. 원문 일치 여부는 확인하지 못했습니다.

### 감사 커버리지
- 읽은 파일: rd/if_list.md(git diff HEAD 전체 P1-2 변경분), rd/if_decomposition.md(diff 전체), rd/uf.md(P1-2 새 블록 236-266, 792-1019, 2812-2996 / 개정 블록 UF-01-02·03·04·05, UF-02-05, UF-03-02·04·05·07·08, UF-04-07·11·14·15, UF-07-01·02·03, UF-08-12, UF-09-01·05의 P1-2 줄), rd/uf_if_coverage_review.md(diff 전체와 §3·§4), rd/requirements.md 633-818, rd/assumptions_and_constraints_p1.md 51-118, src/radarsim/types.py, scene.py, scene_structure.py, signal/contributions.py, synth_impulse_fft.py, synth_impulse_fft_gpu.py, synth_direct.py, fast.py, runner/core.py, config/schema.py, config/validate.py(관련 부분), 보조로 signal/geometry.py(aspect_sigma), signal/echo.py(grep), signal/conformance.py(195-225), products/metadata.py(120-215).
- 지시 항목별 확인 결과(결함 없음):
  - 난수 스트림 spawn 키는 scene (0,), noise (1,) 또는 채널별 (1,c), epoch (2,), pol (3,)로 서로 겹치지 않습니다.
  - polarization이 없을 때 config 정규화와 해시, scene 스트림, 쌍별 phase(산란체 phase0 그대로)는 현재 코드 기준으로 비트 동일 주장과 모순이 없습니다.
  - direct, impulse_fft CPU(builtin·finufft), fast는 모두 PulseContributions.phase0_rad를 쌍별로 읽습니다(synth_direct.py:59, synth_impulse_fft.py:167, fast.py:73).
  - GPU 경로만 Scatterers에서 쌍을 직접 만듭니다(synth_impulse_fft_gpu.py:216·237). P12-D1 주장과 일치합니다.
  - 커버리지 개수(새 UF 14, 수락 항목 23, 새 간선 24, 공유 UF 3, 중복 후보 6)는 표와 일치합니다.
  - validate_uf_design.py로 rd/uf.md를 실행해 "UF design passed all checks (106 UF blocks)" 직전까지 도달했습니다. 콘솔 인코딩(cp949) 때문에 출력 단계에서 UnicodeEncodeError가 났지만, 검사는 실패 없이 통과했습니다.
- 못 읽은 파일과 사유: rd/clarification_log.md Q-24 ~ Q-27과 review_docs/261207_2012_fresh_eyes_audit.md는 매니페스트 밖이라 읽지 않았습니다. 인용 원문(Hallikainen 1985, Klein-Swift 1977, Meissner-Wentz 2004, Oh 1992, Lee 2000·2002, Ulaby-Long 2014)은 열람할 수 없습니다. 웹 검증은 Oh 1992 서지 1건만 했습니다(https://dblp1.uni-trier.de/rec/journals/tgrs/OhSU92.html).
