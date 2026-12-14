# PROJECT_RULES.md — RADAR 고충실도 모의 모델

## 목적과 환경

- 대상·목적: 항공기 탑재 SAR(L/C/X 대역) 고충실도 신호 사슬 모의 모델. 1단계 범위는 `review_docs/261128_sar_reference_review.md` §5.2의 P0입니다. 후속 단계는 P1(장면·전자기 충실도)과 P2(시스템·플랫폼·운용 모드)입니다.
- 하위 과제 IR 센서 모의기(irsim, 2026-12-09~): 설계 정본은 `rd/ir/`(problem_statement, clarification_log, assumptions_and_constraints, requirements, if_list, if_decomposition, uf, uf_if_coverage_review)입니다. 구현은 `src/irsim/`(예정), 시험은 `tests/ir/`입니다. `rd/ir/`의 REQ·IF·UF·Q·A 번호는 RADAR `rd/`와 별개이고, 다른 문서에서는 `IR:REQ-001`처럼 인용합니다. irsim은 radarsim을 import로만 재사용하고 radarsim 코드를 바꾸지 않습니다. 무맥락 감사 3기(2026-12-09)가 낸 76건을 66건(WARN 39, INFO 27)으로 병합해 모두 설계 문서에 반영했습니다(`review_docs/261209_1700_ir_fresh_eyes_audit.md`, 대장 F-043 ~ F-108 fixed). 고침 확인(비독립, 새 검토자 2기)에서 PARTIAL 5건과 고침이 만든 문제 18건(WARN 8, INFO 10)이 나와 모두 고쳤습니다(대장 F-109 ~ F-126, `review_docs/261209_ir_fresh_eyes_raw/round2_disposition.md`). radarsim `write_arrays`는 배열 이름이 radarsim 산출물로 제한돼 재사용하지 않습니다. 설계 결정 D-IR1 ~ D-IR8과 감사에서 생긴 설계 선택은 2026-12-09 사용자가 승인했습니다(`rd/ir/if_list.md` 설계 결정 절). 성능 상한(Q-06)이 없어 REQ-019는 아직 막혀 있습니다.
- 주요 입력·정본:
  - 설계: `rd/requirements.md`(REQ), `rd/if_list.md`·`rd/if_decomposition.md`(IF), `rd/uf.md`(UF 정본), `rd/clarification_log.md`(결정 기록), `rd/assumptions_and_constraints_p1.md`(P1 추가 가정)
  - 구현: `src/radarsim/`
  - 시험: `tests/{unit,integration,e2e,conformance}/`
  - 결과: `reports/`
  - 증적: `evidence_pack/`
- 실행 환경·검사: Python 3.14, NumPy, SciPy, PyYAML, pytest. 선택 의존성은 CuPy 14.2, finufft 2.6.0, h5py 3.16.0이 설치되어 있습니다(cuFINUFFT·jsonschema 없음). 전체 시험은 `python -m pytest tests`(약 10분)입니다. 빠른 확인은 `python -m pytest tests -m "not slow"`입니다.
- 프로젝트 제약:
  - `reference/`는 수정하거나 git에 추가하지 않습니다.
  - 패키지(CuPy, FINUFFT/cuFINUFFT, h5py 등)는 사용자 확인 전에 설치하지 않습니다.
  - 건너뛴(skip) 시험은 통과로 세지 않습니다.

## 작업 운영

- workflow_mode: lightweight
- 설계 흐름: core-engineering 순서(REQ → IF → UF → 검증 → 구현)를 따릅니다. 요구사항 기준을 바꿀 때는 `rd/clarification_log.md`에 결정 행을 남깁니다.
- 병렬 작업: 같은 파일의 writer는 하나입니다. 피어 세션이 쓰는 `review_docs/261128_raw_synthesis_*`는 그 세션이 소유합니다.
- 승인 경계:
  - 커밋은 사용자가 요청할 때만 합니다.
  - 원격은 `origin`(mrjoohk/RADAR) `main`입니다.
- 계산 자원은 GPU 우선입니다(2026-12-08).
  - 시험·연구 코드는 `radarsim.testing.preferred_backend()`로 백엔드를 고릅니다. CUDA 장치가 응답하면 gpu이고, `RADARSIM_TEST_BACKEND=auto|cpu|gpu`로 바꿀 수 있습니다. `run_chain`도 `backend`를 받습니다.
  - CPU를 고정하는 경우는 CPU 기록과 바이트를 비교하는 시험·기록, GPU·CPU 등가 시험, CPU 성능 판정입니다. `geom0_config`의 `run.backend: cpu`는 config 해시에 들어가므로 바꾸지 않고, 실행 옵션으로 백엔드를 정합니다.
  - REQ-028 회귀는 변경마다 `python evidence_pack/p1_scattering/regression_check.py check`로 GPU 기록과 대조합니다(약 2분, 장치 지문이 다르면 거부). CPU 기록 대조(`--backend cpu`, 약 2시간)는 P1-2를 닫기 전에 한 번 합니다.

## 진척도 보고 지침

사용자가 진척도를 묻거나 단계(마일스톤)를 마쳤을 때, 전체 설계·구현 대비 진척도를 진행 막대로 보고합니다.

1. **형식:** 코드 블록 안에 한 줄씩 씁니다. 형식은 `항목명  [████████░░░░░░░░░░░░]  40%  (4/10)`입니다.
   - 막대는 20칸입니다. 칸 하나가 5%입니다.
   - 백분율 옆에 근거가 되는 개수(완료/전체)를 붙입니다.
2. **보고 축:** 아래 세 축을 따로 보고합니다. 하나로 섞은 단일 수치는 만들지 않습니다.
   - **설계·구현 단계(현재 단계 범위):**
     - REQ 확정, IF 설계, UF 설계(uf.md와 구현의 일치 포함)
     - UF 구현(IMPLEMENTED 수 / 전체 UF 수)
     - 시험(통과 / 수집된 시험 수)
     - 구현 후 3-Gate 검증(통과한 Gate 수 / 3)
   - **요구사항 수락:** 수락 기준을 실측으로 충족한 REQ 수 / 전체 REQ 수. 부분 충족과 GATE-BLOCKED는 미완료로 세고, 이름을 따로 적습니다.
   - **전체 로드맵:** P0·P1·P2 항목별 완료 수 / 항목 수(검토 문서 §5.2 기준). 설계를 시작하지 않은 단계는 0%로 둡니다.
3. **셈 규칙:**
   - 계산 가능한 것만 셉니다. 추정치는 쓰지 않습니다.
   - skip, 미시험, 코드만 있고 실행하지 않은 경로, 문서와 어긋난 구현은 완료로 세지 않습니다.
   - 근거 파일(보고서, 로그)을 함께 적습니다.
4. **함께 쓸 것:** 막대 아래에 다음을 적습니다.
   - 미완료 항목과 그 이유(결정 대기, 설치 대기, 미착수)
   - 다음 단계 제안

## 현재 미해결 사항 (2026-12-05 갱신)

- **D-C (해결 2026-12-01):** CuPy 14.2(CUDA 13.1)를 설치하고 impulse_fft GPU 경로(float64)를 구현했습니다. REQ-023 GPU 등가 시험이 RTX 5080에서 PASS했습니다. GPU 누적을 정수 고정소수점(int64 두 워드)으로 바꿔, 같은 설정·seed의 GPU 실행은 raw·SLC가 실행 간 비트 동일합니다(float64 원자적 덧셈 대비 차이 3e-15 이하, 시간 1.23–1.33배). GPU와 CPU 사이는 비트 동일이 아니라 REQ-023 허용 오차(1e-4) 안에서 같습니다. BP(IF-05)와 보정(IF-06)도 GPU 경로(화소당 스레드 하나의 펄스 오름차순 누적)가 있어 실행 간 비트 동일이고, 기본 장면에서 CPU보다 14–24배, 160×160 격자에서 188배 빠릅니다(`evidence_pack/perf_bp_gpu_20261201/`).
- **D-D (해결 2026-12-05):** 사용자 승인으로 finufft 2.6.0을 설치했고, FINUFFT 엔진과 builtin 엔진의 일치 시험(−100 dB 이하)이 통과했습니다. "미설치 시 거부" 시험은 sys.modules로 미설치를 흉내 내 설치 여부와 관계없이 실행합니다. cuFINUFFT(GPU 엔진)는 설치하지 않았습니다(GPU + engine=finufft는 engine_unavailable로 거부).
- **D-E:** 자세(요) 입력이 없습니다. P2에서 검토합니다.
- **P1-3 (요구사항·IF·UF 설계 2026-12-05):** 원인 수준 스페클과 탈상관을 REQ-014 ~ REQ-019로 정의했습니다(Q-16 ~ Q-21). 범위는 기울어진 평면, 부개구 aspect 탈상관, K-분포 텍스처, 기선(InSAR) 탈상관, 촬영 간 변위, 미세 군집입니다. 수락 허용치는 제안값(P1-A7, Unvalidated)입니다. 회귀 기준 해시는 코드 변경 전에 기록했습니다(`evidence_pack/p1_speckle/p0_regression_hashes_20261205.json`). IF 설계는 새 IF 없이 기존 IF에 선택 필드와 새 UF 20개를 더했습니다(누계 92, 설계 결정 P1-D1 ~ P1-D6은 `rd/if_list.md` 검토 이력). 결정 P1-D1 ~ P1-D6은 사용자가 승인했습니다. UF 설계는 새 UF 20개와 기존 UF 12개 개정(선택 필드·분기만)을 `rd/uf.md`에 쓰고, Stage 7.5 검토(`rd/uf_if_coverage_review.md`)에서 Gate G2 PASS를 받았습니다(CHAIN BREAK 1건 수정). 구현(2026-12-05): 새 UF 20개와 개정 12개를 시험 먼저 작성 방식으로 구현했고 `(PLANNED P1-3)` 표시는 모두 지웠습니다(시험 선언 380건 OK). P0 기준 config 5종의 산출물·config_hash는 변경 전 기록과 같습니다. 수락 기준과 모델이 충돌한 두 건은 사용자가 Q-22로 정했습니다. D-A: REQ-014·REQ-016의 통계 수락은 density 40에서 판정합니다. D-B: 점표적 미세 군집 한계는 max(ρ_r, ρ_az)이고, REQ-019는 처리 개구 0.5 빔에서 판정합니다. 그 뒤 전체 시험은 331 통과, 1 실패, 0 건너뜀입니다. 실패 1건은 F-1(REQ-016 ν = 4의 ν̂ 2.99, 범위 하한 3.0)입니다. 조사(2026-12-06) 결과 사슬 결함은 없었습니다. SLC는 장면 산란체의 직접 합과 일치합니다(|γ| 0.998). 실패 원인은 패치 약 4900개에서 모멘트 추정량이 갖는 표본 퍼짐(sd 약 0.5)입니다. 사용자가 Q-23으로 ν̂를 seed 3~6의 장면 4개(약 2·10⁴ 패치)를 합쳐 판정하도록 정했습니다. 합산 ν̂는 ν = 1에서 0.992, ν = 4에서 3.350이고, 전체 시험은 333 통과, 0 실패, 0 건너뜀입니다(2026-12-06). 편향 여부는 미리 정한 seed 90개(18~47, 101~160)로 조사했습니다(2026-12-07). 장면 자체 위상과 새 위상의 ν̂ 차이는 +0.02~+0.08(표준오차 약 0.08~0.09)이라 편향이 없습니다. seed 3~17이 낮았던 것은 우연이었고, F-1은 닫았습니다. 보고서는 `reports/impl/uf_impl_report_20261205_p13.md`입니다. P1-3 구현 후 3-Gate 검증(2026-12-07)은 PASS입니다(UF 92, REQ 25, 전체 시험 335 통과·0 건너뜀, 커버리지 95%). 이 검증에서 평가기가 IF-08 skipped 계약을 어긴 두 건을 고쳤습니다. sigma0_db 없이 point_rcs·distributed·nesz를 요청하면 기록 없이 빠졌고, speckle 영역이 작으면 실행 전체가 실패했습니다. 보고서는 `reports/validation/uf_chain_validation_post_impl_20261207.md`입니다.
- **P1-2 (요구사항 2026-12-07):** 물리 산란 모델과 편파를 REQ-026 ~ REQ-030으로 정의했습니다(Q-24 ~ Q-27). 편파는 실행당 채널 하나이고, 채널 간 간섭성은 장면 seed로 얻습니다. 분포면은 SPM·Oh, 유전율은 Hallikainen·Klein-Swift와 고정값 표, 정준 표적은 도체 이론 산란 행렬입니다. 가정·허용치는 `rd/assumptions_and_constraints_p1.md` P1-2 절(P1-A9 ~ P1-A16, Unvalidated)에 있습니다. Gate G1 PASS. 시험 경로 11건은 `(PLANNED P1-2)`입니다. 무맥락 감사 2기(2026-12-07)가 낸 31건을 25건(WARN 13, INFO 12)으로 병합해 모두 문서에 반영했습니다. 그중 4건은 올바른 구현도 통과할 수 없는 수락 기준이었습니다(브루스터 격자, 도체 극한 허용치, 원편파 추정량 접기, 회전 후 σ⁰). 원문 대조가 필요한 출처 5건은 P1-A13에 남겼습니다(`review_docs/261207_2012_fresh_eyes_audit.md`, 대장 F-001 ~ F-025 fixed). IF 설계(2026-12-07)는 새 IF 없이 기존 IF에 선택 필드와 새 UF 14개를 더했습니다(누계 106). 채널 복소 계수는 기존 PulseContributions의 쌍별 진폭·위상에 접어 넣어 합성기 계약을 바꾸지 않습니다. 설계 결정 P12-D1 ~ P12-D8(`rd/if_list.md` 검토 이력)은 사용자가 승인했습니다(2026-12-07). UF 설계(Stage 7·7.5, 2026-12-08)는 `rd/uf.md`에 새 UF 14개(UF-01-08, UF-03-12 ~ 18, UF-08-25 ~ 30)와 기존 UF 19개 개정을 더했고(누계 106개, 검사 통과), 편파 기준 회전과 원편파 추정량의 부호 규약을 IF-03 §P1-2 머리말에 고정했습니다. Stage 7.5(`rd/uf_if_coverage_review.md`)는 UNCOVERED 0건, REDUNDANT 0건이고, CHAIN BREAK 1건(UF-03-18 적용 시점을 미세 군집 뒤로)을 고쳐 Gate G2 PASS입니다. IF·UF 설계 변경은 무맥락 감사 2기(2026-12-08)가 검토했고, 17건(WARN 7, INFO 10)을 모두 문서에 반영했습니다(`review_docs/261208_0014_fresh_eyes_audit.md`, 대장 F-026 ~ F-042 fixed, 고침 재확인은 하지 않음). P1-3 수락 장면 6종(REQ-014 ~ REQ-019마다 수락 시험의 첫 장면, 쌍 장면은 P1-3 키를 쓰는 두 번째 촬영)의 산출물 해시를 P1-2 코드 변경 전에 CPU로 기록했습니다(2026-12-08, `evidence_pack/p1_scattering/p13_regression_hashes.json`, config 해시·고정 config·실행 시간은 같은 폴더, 기록 스크립트 `record_p13_regression_hashes.py`). 다시 실행한 5종은 산출물과 config 해시가 모두 같았습니다. REQ-016 텍스처 장면은 CPU 87분이라 재실행하지 않았습니다. 원문 대조(P1-A13, 2026-12-08, `evidence_pack/p1_scattering/p1a13_source_check/`)에서 Oh 1992 식·범위, Klein-Swift ε_∞, Meissner-Wentz 독립 대조, ITU-R P.2040-4 콘크리트·아스팔트(p. 25·26)는 원문으로 확인했고, SPM 상수와 R_s·R_p는 유도·원본 코드·학위논문으로 확인했습니다. Hallikainen 계수표와 Lee 2000·2002 식은 원문(IEEE)을 열람하지 못해 Unvalidated입니다. 원문이 드러낸 설계 차이 넷(물 적합 범위와 S = 0 식, Oh 적용 범위 경고, 콘크리트·아스팔트를 ITU 식으로 계산, Hallikainen은 2차 출처 일치 행만 사용)은 사용자 결정 Q-28로 REQ-026·IF·UF 문서에 반영했습니다(2026-12-08, 가정 P1-A17). 구현 1단계(2026-12-09)로 독립 실행되는 물리 UF 13개(UF-01-08, UF-03-12 ~ 18, UF-08-25 ~ 29)를 시험 먼저 작성해 구현했습니다(`src/radarsim/scattering/`, `config/incidence.py`, `evaluation/{dielectric_ref,surface_ref,polarimetry}.py`, 단위 시험 93개 통과, 보고 `reports/impl/uf_impl_report_20261209_p12_physics.md`). 설정·장면 조립·합성·GPU·산출물·평가 연결은 2단계입니다. 구현 2단계(2026-12-09)로 UF-08-30과 개정 UF를 연결했습니다(설정 규칙·경고, 실궤적 재판정, 장면 조립의 ChannelPattern·채널 이득, CPU 쌍별 위상, GPU 장치 평가(산란 식 모듈에 xp 인자를 두어 CPU와 같은 식), 메타데이터, 면 예측, `evaluate_polarimetric_set`, 채널별 잡음·pol 스트림). P1-2 통합·E2E 시험 15개가 GPU에서 통과했고 수락 여유가 큽니다(σ⁰ ≤ 0.1 dB, 방위각 ≤ 0.03°). REQ-028 회귀는 GPU 사전 검사 11/11 일치이고, CPU 기록 대조(2026-12-09, 장면 실행 합계 97분)도 11/11 일치입니다(로그 `evidence_pack/p1_scattering/regression_check_cpu_20261209.log`, 보고 `reports/impl/uf_impl_report_20261209_p12_chain.md`). P1-2 구현 후 3-Gate 검증(2026-12-09, 커밋 e738d4b 기준)은 PASS입니다. 전체 시험 477 passed, 0 skipped, 커버리지 96%, UF 증적 106/106, REQ 증적 30/30, P1-2 런타임 스모크(4채널, CPU·GPU) PASS입니다(`reports/validation/uf_chain_validation_post_impl_20261209.md`). 이 검증에서 구현 커밋이 CRLF 파일 4개(`scene.py`, `signal/echo.py`, `testing.py`, 시험 1개)를 LF로 바꾼 것을 찾아 되돌렸습니다.
- **P1-1 (요구사항 2026-12-10):** 메시 레이트레이싱으로 그림자와 다중 반사를 REQ-031 ~ REQ-036으로 정의했습니다(Q-29 ~ Q-34). 형상은 상자 건물 기본형, config 안 삼각형 목록, OBJ·STL 파일(자체 파서)이고, Scatterers에 삼각형 번호를 보존합니다(전략서 C-3 ADR). 메커니즘은 다른 물체에 의한 그림자, 매끈한 면 정반사 사슬(SBR/PO), 정반사 + 거친 면 부산란체 혼합 경로(지면-벽 이중 반사)이고 3차까지입니다. 거친 면끼리의 확산 상호반사는 뺐습니다. 교차 엔진은 NumPy/CuPy 자체 구현 BVH(설치 없음), 경로는 방위 각도 블록마다 계산하고 펄스 단위 기준과의 차이를 정량합니다. 성능은 도심 기준 장면 URBAN0의 시간·메모리 기록만 하고 8 GB 초과만 거부합니다. 가정·허용치는 `rd/assumptions_and_constraints_p1.md` P1-1 절(P1-A18 ~ P1-A27, Unvalidated)에 있습니다. Gate G1 PASS. 무맥락 감사 2기(2026-12-10)가 낸 41건을 31건(WARN 20, INFO 11)으로 병합해 모두 문서에 반영했습니다(`review_docs/261210_1530_fresh_eyes_audit.md`, 대장 F-127 ~ F-157 fixed, 고침 재확인은 하지 않음). 그중 7건은 올바른 구현도 통과할 수 없는 수락 기준이었습니다(그림자 가까운 끝, 벽 반사 가족 누락, 옆벽 유효 범위 거부, max_order 기본값과 편파, 평판 패턴 손실, 경고 없음 기준 등). 감사가 드러낸 이중 반사 모델 결함은 사용자 결정 Q-35로 고쳤습니다: 재질이 있는 거친 면도 SBR에서 결맞음 반사(프레넬 × exp(−2(ks cos θ)²))를 하고, 혼합 경로는 쌍정 SPM을 씁니다(가정 P1-A18 ~ P1-A29). SBR(Ling·Chou·Lee 1989), 등가 위치(RaySAR), watertight 교차(Woop 2013), 1차 SPM 쌍정식의 원문 대조는 2026-12-10에 했습니다(`evidence_pack/p1_raytracing/source_check/`). 쌍정 SPM식과 PO 정규화는 유도·수치로 확인했고 1차 원문 본문은 읽지 못했습니다. 등가 위치 식이 15 m 벽 이중 반사를 4.2 dB 과대평가하는 결함을 찾아, 블록 중심의 실제 경로 길이로 정하는 식으로 고쳤습니다(Q-36, P11-D12). **IF 설계(2026-12-10):** 새 IF-10(메시 가시성과 다중 반사 경로)과 기존 IF의 선택 필드, UF 후보 25개(누계 131개)를 더했습니다. 등가 산란체는 Scatterers 뒤 행으로, 펄스별 가시성 계수는 Scatterers.illumination으로 넘겨 합성기 계약을 유지합니다. 기본값은 잠정으로 block_deg 0.8°(처리 개구 이하로 낮춤, Q-36)와 ray_spacing_lambda 0.5이고, REQ-033·REQ-035 시험으로 확정합니다. 설계 결정은 P11-D1 ~ P11-D12이고 사용자가 확인했습니다(`rd/if_list.md` §검토 이력 2026-12-10). **UF 설계(2026-12-10):** `rd/uf.md`에 새 UF 26개(UF-10-11 추가, 누계 132개)와 기존 UF 20개 개정을 썼고 Gate G2 PASS입니다(`rd/uf_if_coverage_review.md`). P11-D13 ~ P11-D16도 확정했습니다. **구현(2026-12-10):** 새 UF 26개와 기존 UF 20개 개정을 구현했습니다(`reports/impl/uf_impl_report_20261210_p11_raytracing.md`). REQ-031 ~ REQ-036을 모두 수락했고 기본값 block_deg 0.8°·ray_spacing_lambda 0.5를 확정했습니다. REQ-032의 장면·그림자 끝 판정과 REQ-036의 뒷줄 그림자 판정 실행은 명세한 대로는 이룰 수 없어 사용자 결정 Q-37(2026-12-11)로 고쳤습니다. 구현 후 3-Gate 검증(2026-12-11)은 PASS입니다(UF 132, REQ 36, 시험 680 통과·0 건너뜀, 커버리지 96%, `reports/validation/uf_chain_validation_post_impl_20261211.md`). 이 검증에서 결함 7건을 고쳤습니다. 가장 큰 것은 한 평면에 놓인 여러 반사면을 처음 닿은 면 하나로 다뤄, 재질이 다르면 혼합 경로 진폭이 틀리고 경로 기록이 한 건물로 합쳐지던 것입니다(URBAN0 영상은 재질이 같아 비트 동일). URBAN0 CPU 실행(106분)과 P1-3 회귀 6장면은 다시 하지 않았습니다.
- **D-F (해결 2026-12-05):** 사용자 승인으로 h5py 3.16.0을 설치하고 `output.format: hdf5`를 구현했습니다. 산출물은 `products.h5` 한 파일에 데이터셋별로 들어가고, sha256은 데이터 바이트 기준입니다. 같은 설정의 npy 실행과 데이터·평가 지표가 같습니다.
- **REQ-024:** Q-05(CPU 8코어, 메모리 8 GB)가 정해져 GATE-BLOCKED가 풀렸습니다. CPU 펄스 병렬화(`processing.workers`)와 작업자 sweep 벤치마크(`reports/performance/benchmark.json`)를 구현했습니다. Q-06 트레이드오프 실험(2026-12-02, `evidence_pack/q06_tradeoff_20261202/`) 뒤 사용자가 기준 장면(X 400 m, 셀 0.35 × 2.26 m, `scenarios.q06_reference_config`)과 상한(전체 사슬 CPU 8코어 ≤ 30분, GPU ≤ 30초)을 정했습니다. 수락 실행(2026-12-03, `evidence_pack/req024_reference_20261203/`)은 GPU 22.9초 PASS, CPU 11.5분 **PASS**입니다(37.8분 FAIL → CPU BP 8스레드 병렬화 뒤 30.8분 FAIL → raw 산란체 묶음 기본값 수정 뒤 692 s PASS). 보정(IF-06)은 GPU 경로와 CPU 스레드를 추가했고, 보정 메모리 폭증·좁은 격자 실패·Windows 메모리 계측 0 버그를 고쳤습니다. 같은 프로세스에서 raw 합성(작업자 8)이 실행마다 느려지던 원인은 Windows 힙 단편화였습니다(8스레드가 16–508 KB 임시 배열을 동시에 할당·해제). `processing.scatterer_chunk` 기본값을 작업자 1이면 4096, 2 이상이면 16384로 정해 고쳤습니다(1 MiB 이상 배열은 힙을 거치지 않음). 산란체 1 000만 개를 넘는 km급 장면은 장면 타일 합성이 필요합니다.
- 구현 후 3-Gate 검증은 2026-12-01에 PASS했고, REQ-024 작업 뒤 2026-12-04에 다시 PASS했습니다(`reports/validation/uf_chain_validation_post_impl_20261204.md`). 이 재검증에서 성공한 실행 뒤 `.partial`에 요청하지 않은 중간 배열(raw 등)이 남던 문제를 고쳤고, GPU 실행 도중 실패 시 CPU 재실행 시험을 추가했습니다. 전체 시험 232 passed, 1 skipped(FINUFFT), REQ 19개 선언 시험 모두 통과. uf.md는 구현과 동기화했습니다.
