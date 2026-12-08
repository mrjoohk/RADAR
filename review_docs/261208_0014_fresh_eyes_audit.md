# Fresh-Eyes Audit — P1-2 IF·UF 설계(2026-12-07 ~ 08, 미커밋 변경분)

- 일시: 2026-12-08 00:14 / 모드: A(설계 문서 감사 + 설계가 주장하는 기존 코드 동작 대조) / 성격: 자문(advisory). 처분은 메인이 근거·필수 기준·권한·데이터 위험·범위에 따라 정함
- 감사자: 무맥락 서브에이전트 2기. 매니페스트와 루브릭만 전달했고, 세션 해석은 주입하지 않음
- 원본 보고: `review_docs/261208_fresh_eyes_raw/worker_A.md`, `review_docs/261208_fresh_eyes_raw/worker_B.md`

## 0. 기계 검사 선행 결과 (Step 0.5)
- graph_checks: 이 프로젝트에 설정이 없음(`tools/graph_checks.py`는 있으나 checks 설정 없음). 실행하지 않음 → KNOWN-OPEN 0 / NEW 0
- 대신 실행한 구조 검사(감사 전·수정 후 모두 실행):
  - `validate_uf_design.py`: 106 UF blocks 통과
  - `validate_if_design.py`: 9 IFs, 106 UF candidates 통과
  - `validate_requirements.py`: 30 REQ blocks 통과
  - `validate_contract_fields.py`: rd/contracts.json이 없어 NOT CONFIGURED
  - `validate_uf_views.py`: uf_split이 없어 SKIP

## 1. 범위
| 에이전트 | 담당 | 파일 수 |
|---|---|---|
| A | 물리식·부호 규약·새 UF 블록. 대상은 uf.md UF-01-08, UF-03-12 ~ 18(머리말 규약 포함), UF-08-25 ~ 30. 교차 확인: REQ-026 ~ 030, P1-2 가정, if_list P1-2 | 4 |
| B | 계약·회귀 주장·UF 연결·문서 간 일치·기존 코드 대조. 대상은 if_list, if_decomposition, uf.md 개정 블록 20개, coverage review. 교차 확인: src 11개 + metadata.py | 17 |
- 커버리지 결손: 외부 원문(Hallikainen 1985, Klein·Swift 1977, Meissner·Wentz 2004, Oh 1992, Lee 2000·2002, Ulaby·Long 2014)은 열람 불가 → UNVERIFIABLE로 분류. clarification_log와 직전 감사 보고서는 매니페스트 밖(오염 방지)

## 2. 이전 감사/대장 대조표 (필수)
| 구분 | 건수 | 목록 |
|---|---|---|
| RECURRING | 2 | F-027(앞 회차 F-018, 이름 없는 재질 규칙), F-031(앞 회차 F-003, 방위각 접기 규칙) |
| NEW | 15 | F-026, F-028 ~ F-030, F-032 ~ F-042 |
| RESOLVED | 0 | 이번 범위가 IF·UF 설계라 F-001 ~ F-025(요구사항)의 해소 여부는 따로 확인하지 않음. 미확인 항목은 해소로 집계하지 않음 |
- 재발률: 2/17 = 12 %
- 비교 범위·한계: graph/edges.csv F-001 ~ F-025(2026-12-07 요구사항 감사)와 비교함. 두 재발은 모두 요구사항 단계의 수정이 설계에서 다시 어긋난 경우임
  - F-018: name 누락 규칙이 eps 형식과 충돌
  - F-003: 접기를 추정량에만 적용하고 예측에는 적용하지 않음

## 3. 통계 (병합 후, 채택 17건)
| 축 \ 심각도 | CRITICAL | WARN | INFO |
|---|---|---|---|
| 오류 | 0 | 4 (F-026, F-028, F-029, F-032) | 6 (F-033, F-034, F-035, F-037, F-041, F-042) |
| 모호함 | 0 | 3 (F-027, F-030, F-031) | 3 (F-038, F-039, F-040) |
| 억지 | 0 | 0 | 1 (F-036) |
| 환각 | 0 | 0 | 0 |

## 4. ACCEPTED
인용은 모두 메인이 해당 file:line을 직접 읽어 원문과 대조했다. 코드 인용(`products/metadata.py:121-138` `_jsonable`, `config/schema.py:31·150-164`)도 직접 확인했다.

- **F-026** (B01) / 오류 / WARN / NEW (참고: 앞 회차 F-011 복소 표기와 인접 영역)
  - 위치·인용: rd/uf.md UF-01-02, "복소수 형은 [re, im] 두 실수 목록이고 complex128로 바꿔 넣습니다"
  - 결함: metadata.py의 `config_values`가 `_jsonable`을 거치는데, `_jsonable`에는 complex 분기가 없어 json.dumps가 실패한다(코드 확인). 편파 실행에 rho_hhvv나 scattering_matrix가 있으면 metadata.json을 쓰지 못한다.
  - 수정: UF-07-02에 config_values 복소수의 [re, im] 변환과 시험 `test_metadata_config_values_complex_as_re_im`을 추가함
- **F-027** (B02) / 모호함 / WARN / RECURRING(F-018)
  - 위치: REQ-026 수락 4, if_list 102행, uf.md 801행
  - 결함: REQ-026은 "name 누락 → missing_required"를 요구하는데, 설계는 name 없는 `{eps}` 형식을 유효 입력으로 둔다. 커버리지는 이 판정을 PASS로 적었지만 담당 규칙이 없었다.
  - 수정: "material은 name과 eps 중 정확히 하나"로 정함. 둘 다 없으면 missing_required, 둘 다 있으면 conflicting_fields. if_list, UF-01-04, 분해 문서, REQ-026 수락 문구("name과 eps가 모두 없는 material")를 고침
- **F-028** (A01) / 오류 / WARN / NEW
  - 위치·인용: uf.md UF-03-14, "u_pp = α_pp/|α_pp|"
  - 결함: 허용 입력인 ε = 1에서는 0/0이 되어 NaN이 나오고, 출력 계약 |u| = 1을 어긴다.
  - 수정: Edge Case를 추가함. |α_pp| ≤ 1e-12이면 σ⁰ = 0, u = 1로 둔다.
- **F-029** (A03) / 오류 / WARN / NEW
  - 위치: uf.md UF-03-12의 "원문 대조 전에는 구현에 넣지 않습니다"와 UF-08-25의 "unvalidated를 붙이고"
  - 결함: 원문 대조 전 계수에 대한 정책이 사슬과 기준에서 서로 어긋나고, 가정 문서 67행과도 다르다.
  - 수정: 정책을 하나로 통일함. 두 쪽 모두 원문에서 옮긴 값만 쓰고, 대조 전 값은 unvalidated로 표시해 evidence와 수락 보고서에 남긴다. coverage review의 Gate 문구도 같이 고침
- **F-030** (A04) / 모호함 / WARN / NEW (참고: 앞 회차 F-005 물 기준과 인접)
  - 위치: uf.md UF-08-25 model 인자, UF-08-30 예측 경로
  - 결함: metal과 사용자 ε에 해당하는 model 값이 없고, 예측에서 어떤 model을 쓸지 정하는 규칙도 없다(물이 KS인지 MW인지 포함).
  - 수정: model 집합에 pec과 user를 더하고, 재질 → model 대응 규칙을 정함. meissner_wentz2004는 REQ-026 대조에만 쓴다.
- **F-031** (A05 + A06) / 모호함 / WARN / RECURRING(F-003)
  - 위치·인용: uf.md UF-08-27, "|θ_or| > π/4면 호출자가 접기 비교에서 뺌"과 "그림자"
  - 결함: 분모가 양수여도 예측이 π/4를 넘을 수 있다(ω = 40°에서 49.88°). 또 분모 ≤ 0인 경우는 그림자가 아니라 layover다.
  - 수정: 예측도 추정량과 같이 π/2 주기로 (−π/4, π/4]에 접어 비교하도록 정함. 물리 설명은 layover로 고침
- **F-032** (A02, B04 병합) / 오류 / WARN / NEW
  - 결함: MaterialRecord.model의 값 집합이 if_list에는 pec 없이, uf.md에는 pec 포함으로 적혀 있다. 두 감사자가 각각 WARN·INFO로 평가했고, 기준표의 "문서 간 표류"에 따라 WARN으로 판정함
  - 수정: if_list에 pec을 추가함
- **F-033** (B03) / 오류 / INFO / NEW
  - 결함: 개정 UF 수가 문서마다 20개 또는 19개로 다르다(UF-04-11은 무변경 주석).
  - 수정: uf.md 머리말, coverage review, PROJECT_RULES를 19개(+ 무변경 주석 1)로 통일함
- **F-034** (B05) / 오류 / INFO / NEW
  - 결함: 공통 데이터형 face_incidence_rad에 None 경우가 없다.
  - 수정: `(θ_min, θ_max) | None`으로 고침
- **F-035** (B06) / 오류 / INFO / NEW
  - 결함: 회귀 근거로 "모든 P1-2 키가 omit_when_absent"라고 적었으나, 실제로는 최상위 키에만 해당하는 속성이다(schema.py 확인).
  - 수정: UF-01-02와 UF-01-05의 서술을 실제 메커니즘(TARGET_FIELDS의 선택 하위 필드)으로 고침
- **F-036** (B07) / 억지 / INFO / NEW
  - 결함: "REQ-024 시간 불변"이라는 주장과 달리, 편파 키가 없어도 phase를 브로드캐스트하는 설계였다. 편파 실행의 메모리 추정도 없었다.
  - 수정: ChannelPattern이 없으면 phase_rad = None으로 두고 배열을 만들지 않게 함. 작업자 메모리 추정에 ChannelPattern 임시 배열을 더하는 Edge Case를 추가하고, if_list의 주장은 "구현 뒤 REQ-024 재측정으로 확인"으로 고침
- **F-037** (B08) / 오류 / INFO / NEW
  - 결함: pol_metrics.json 스키마에 zero_peak와 null 비율이 없다.
  - 수정: if_list Output Contract에 추가함
- **F-038** (A07, B09 병합) / 모호함 / INFO / NEW
  - 결함: Hallikainen 식의 "ε′·ε″"와 Oh 식의 "Γ_h·Γ_v"가 곱셈으로 읽힌다.
  - 수정: ε′·ε″는 별도 계수표로 각각 계산한다고 적고, Γ_h = |R_h|²와 Γ_v = |R_v|²로 나눠 적음
- **F-039** (A08) / 모호함 / INFO / NEW
  - 결함: UF-03-17이 "P1-A10의 진폭"과 점 단위로 같다고 적었으나, 실제로 같은 것은 2차 통계뿐이다.
  - 수정: "같은 2차 통계를 가지는 동등 표현"으로 고침
- **F-040** (A09) / 모호함 / INFO / NEW
  - 결함: orientation 지표에 필요한 채널이 적혀 있지 않다(HH·VV 누락 시 처리).
  - 수정: 필요 채널을 HH·VV·(HV 또는 VH)로 명시함
- **F-041** (B10) / 오류 / INFO / NEW
  - 결함: 분해 문서 요약표의 UF-03-17 입력에 k와 normal이 빠져 있다.
  - 수정: 요약표에 추가함
- **F-042** (B11) / 오류 / INFO / NEW
  - 결함: coverage review 머리 판정문의 개수(중복 4건, CHAIN BREAK 2건)가 낡았다.
  - 수정: 중복 9건, CHAIN BREAK 5건으로 고침

## 5. REJECTED
없음. 20건의 원 지적은 모두 인용이 실재했다. 그중 해명이 이미 문서에 적혀 있거나 고쳐도 실질 개선이 없는 지적은 없었다. 중복 3쌍(A02·B04, A07·B09, A05·A06)은 각각 하나로 병합했다.

## 6. UNVERIFIABLE (결함 아님)
| ID | 필요한 정보 | 걸려 있는 발견 |
|---|---|---|
| U-A01, U-B03 | Klein·Swift(1977) 원문의 ε_∞ = 4.9와 적용 주파수 범위 | 없음 (P1-A13 대상) |
| U-A02 | Hallikainen(1985) 계수표, Meissner·Wentz(2004) 계수 | 없음 (P1-A13 대상) |
| U-B01 | Oh(1992) 자료 범위(ks 0.1 ~ 6, kl 2.6 ~ 19.7) | 없음 (P1-A13 대상) |
| U-B02 | SPM gaussian·exponential σ⁰의 W(K) 정규화(계수 4·8) 원문 | 없음. A는 두 식의 정규화 일관성을 자체 확인했음(원문 대조는 아님) |
| U-B04 | Lee 외(2002) 추정량의 식 번호·부호 규약 원문 | 없음. A·B 모두 내부 정합(β = θ_or, 추정량이 부호까지 복원)을 수치로 확인함 |

## 7. 후속 라우팅
| 대상 스킬/담당 | 항목 | 필수 기준·권한·데이터 위험 | 진행/관련 작업 보류/비차단 보류와 근거·해제 조건 |
|---|---|---|---|
| 메인(이번 회차) | F-026 ~ F-042 문서 수정 | REQ-026·REQ-028 수락 판정 가능성(F-027, F-026) | 수정 완료(fixed). 검사기 3종 재통과 |
| 사용자 | P1-A13 원문 확보(U-A01 ~ U-B04) | 계수·범위 수치의 정확성 | 유전율 UF 구현과 해당 수락 판정만 원문 대조에 의존함. 그 밖의 구현은 진행 가능 |
| uf-implementor | F-036 메모리 추정 실측, REQ-024 재측정 | 시간 상한 회귀 | 구현 단계에서 처리 |
- INFO: 모두 이번 회차에 수정함
- WARN: 모두 이번 회차에 수정함. 보류 없음
- 고침 확인(D6, 독립 검토자): 실시하지 않음. 대장 상태는 fixed까지만 기록함

## 8. 대장 갱신 내역
- 메인 작성: F-026 ~ F-042를 신규 등록함(status fixed). 미커밋 문서 개정이라 fix_ref는 "rd/ P1-2 UF 설계 개정 2026-12-08 (미커밋)"
- 검증: 수정 후 로컬에서 validate_uf_design.py(106 UF), validate_if_design.py(9 IF, 106 UF), validate_requirements.py(30 REQ)를 실행해 모두 통과함. 이 검사는 구조 검사이고 내용의 정확성을 증명하지는 않으므로, 대장 상태는 verified가 아니라 fixed로 둠

## 판단 근거
- 심각도: CRITICAL 기준(존재하지 않는 근거 인용, 증적 위조 등)에 해당하는 발견은 없음
- WARN 판정: F-026은 실제 직렬화 실패를 낸다(코드로 확인). F-027과 F-031은 정확한 구현이 수락 시험을 판정할 수 없게 만든다. 나머지 WARN은 계약 위반 또는 문서 간 표류다.
- F-031의 접기 방식: 방위각은 π/2 주기로만 정의된다(회전 π/2는 hh·vv를 바꿔 같은 추정값을 냄). 그래서 예측을 제외하기보다 같은 규칙으로 접어 비교하는 쪽을 택함
