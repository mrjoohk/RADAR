# UF Chain Validation Report — P1-1 구현 후 3-Gate 검증

- Project:   RADAR 고충실도 모의 모델 (항공기 SAR, P0 + P1-3 + P1-2 + P1-1 메시 레이트레이싱)
- Date:      2026-12-11
- Commit:    기준 커밋 03bfe0e 뒤의 작업 트리입니다(P1-1 구현과 이 검증에서 고친 것은 아직 커밋하지 않음).
- Validator: uf-chain-validator(공유 스킬)와 프로젝트 검사 스크립트(`evidence_pack/validation/`)
- Scope:     UF 132개(P0 72 + P1-3 20 + P1-2 14 + P1-1 신규 26, P1-1 개정 20 포함), IF-01 .. IF-10, REQ 36개. `tests/ir`와 `src/irsim`은 다른 세션의 작업이라 뺐습니다.
- 이전 판정: `uf_chain_validation_post_impl_20261209.md`(P1-2 범위 106 UF, PASS). P1-1 구현 뒤 첫 검증입니다.

## Summary

| Gate | Result | Issues |
|------|--------|--------|
| Gate 1 — Implementation / Runtime | **PASS** | 결함 7건 발견, 모두 고침 |
| Gate 2 — Document-to-Test-Plan    | **PASS** | 4건 발견(시험 별칭 2개, 커버리지 미달 모듈 1개, 시험 없는 skip 경로, 실행되지 않은 벤치마크), 모두 고침 |
| Gate 3 — Evidence Pack            | **PASS** | 0. 건너뛴 시험 없음 |

Overall: **PASS**. 다시 실행하지 않은 것은 "남은 사항"에 적었습니다.

## 실행한 검사

| 검사 | 결과 | 증적 (`evidence_pack/validation/`) |
|---|---|---|
| `validate_requirements.py` / `validate_if_design.py` / `validate_uf_design.py` | REQ 36 / IF 10·UF 132 / UF 132 통과 | — |
| `validate_test_paths.py --root . --strict` | 선언 661건: OK 661 / PLANNED 0 / MISSING 0 / GHOST_FUNC 0 | `test_paths_strict_20261211.txt` |
| `validate_uf_views.py --root .` | SKIP(선택 보기 없음, 요구되지 않음) | — |
| 공통 데이터형 필드 검사 | 40/40 일치 | `contract_fields_20261211.txt` |
| UF → 코드 대응(P1-1 신규 26, 개정 20) | 46/46 존재 | `check_p11_uf_code_map.py`, `p11_uf_code_map_20261211.txt` |
| 소유자 선언 대조 | 132/132가 `if_decomposition.md` 요약표와 일치 | — |
| 런타임 스모크 P0 / P1-3 / P1-2 | 모두 PASS | `runtime_smoke{,_p13,_p12}_20261211.txt` |
| 런타임 스모크 P1-1(이번에 추가, 아래) | CPU, GPU×2, GPU 펄스 갱신 PASS | `runtime_smoke_p11.py`, `runtime_smoke_p11_20261211.txt` |
| 전체 시험 `coverage run -m pytest tests --ignore=tests/ir` | **630 passed, 0 skipped, 0 failed**, 3671 s(GPU 호스트) | `pytest_full_20261211.log` |
| 시험 보강 뒤 단위 시험 전체와 벤치마크 통합 시험 | 591 passed, 0 skipped, 0 failed. 새 시험 50건을 더해 **680건 모두 통과** | `junit_full_20261211.xml`(합본) |
| 라인 커버리지 | 96% | `coverage_full_20261211.json`, `coverage_by_module_20261211.txt` |
| UF별 증적 대응 | **132 PASS**(UF-local 111, guard-rail+chain 11, IF-acceptance 10) | `uf_evidence_20261211.txt` |
| REQ별 증적 대응 | 36/36 PASS | `req_evidence_20261211.txt` |
| REQ-031 회귀 | P1-2 6/6 장면의 CPU sha256 일치(다시 실행), P0 5종은 전체 시험에서 일치 | `p11_regression_p12_20261211.txt` |
| URBAN0 GPU 재실행(고친 코드) | SLC가 2026-12-10 실행과 비트 동일 | `urban0_gpu_rerun_20261211.txt` |

## Gate 1 Findings

uf.md의 P1-1 블록(계약, Edge Case)을 코드와 하나씩 대조했습니다. 고친 것마다 시험을 먼저 쓰고 실패를 확인했습니다.

| 위치 | Status | 문제 | 수정 (적용함) |
|---|:---:|---|---|
| `raytracing/mixed.py` (UF-10-09) | FAIL→FIXED | 한 평면에 놓인 여러 반사면(예: 한 줄로 선 건물의 앞벽)을 처음 닿은 면 하나로 다뤘습니다. 재질이 다르면 진폭이 틀리고, 경로 기록(`families`)이 한 건물 이름으로 합쳐졌습니다. URBAN0 기록에서 `b02`·`b22` 앞벽의 경로가 없고 `b12:wall:0`에 합쳐져 있었습니다. | 경로마다 실제로 닿은 면의 재질과 이름을 씁니다. URBAN0은 앞벽 재질이 모두 같아 SLC는 비트 동일하고, 기록의 합계(5,263,680 경로, 1847.44 m²)도 같습니다. |
| `evaluation/raytracing_eval.py` (UF-08-12, UF-08-34) | FAIL→FIXED | 벽이나 지면이 Oh 모델이면 이중 반사 예측식이 없는데, skipped가 아니라 EvaluationError로 실행 전체가 실패했습니다(IF-08 계약 위반). | 사유와 함께 skipped로 기록합니다. |
| `scene.py` (UF-03-21) | FAIL→FIXED | 한 평면인 메시 그룹의 텍스처를 삼각형마다 따로 뽑아, 이웃 삼각형 경계에서 무늬가 끊겼습니다. 계약은 그룹 전체에 한 격자입니다. | 한 평면인 그룹은 격자 하나로 뽑습니다. |
| `evaluation/raytracing_eval.py` (UF-08-36) | FAIL→FIXED | 삼면각 축이 시선에서 5° 넘게 벗어나면 skipped한다는 Edge Case가 구현되지 않았습니다. | 메시 법선과 궤적으로 축 각도를 재서 판정합니다. |
| `evaluation/raytracing_eval.py` (UF-08-37) | FAIL→FIXED | 블록 실행과 펄스 실행의 장면이 다른지 보지 않았습니다(격자만 봄). | scene.targets가 다르면 EvaluationError("scene mismatch")입니다. |
| `raytracing/scene.py`, `chains.py` (UF-10-06 ~ UF-10-08) | WARN→FIXED | 블록 안에서 난 오류에 블록 번호가 없고, 비유한 반사장을 바로 검사하지 않았습니다(뒤의 진폭 검사가 잡기는 함). | 블록 번호를 붙이고, 반사장에서 바로 검사합니다. |
| `evaluation/raytracing_pred.py` (UF-08-34) | WARN→FIXED | HV·VH 실행에서도 HH/VV 비와 위상을 예측값으로 냈습니다. | 계약대로 None입니다. |

**런타임 스모크 P1-1(`runtime_smoke_p11.py`):** 한 장면에 P1-1 장면 키를 모두 씁니다. SPM 지면, 앞벽이 한 평면에 놓인 건물 두 동(콘크리트, 금속, 금속 지붕), 삼면각 메시, 단위·회전·이동과 텍스처를 준 OBJ 파일, STL 파일이고 max_order 3입니다.
- 네 실행 모두 허용된 경고만 내고, 산출물은 유한하며, 요청한 지표 5개를 모두 쟀습니다.
- GPU 두 실행의 SLC는 비트 동일하고, CPU 대비 최대 |ΔSLC|/max|SLC| = 6.0·10⁻⁹입니다(REQ-023 ≤ 10⁻⁴). 등가 산란체·광선·가림 개수는 CPU와 GPU가 같습니다.

**사슬 연속성:** 통합·E2E 시험이 모두 통과했습니다. P1-1에서 바뀐 경계는 모두 선택 필드 추가입니다. 수정 파일의 줄바꿈 형식은 모두 그대로입니다.

## Gate 2 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| 소유자 선언 | PASS | 132개 모두 선언했습니다(UF-local 111 / guard-rail+chain 11 / IF-acceptance 10). |
| 시험 경로 존재 | FAIL→FIXED | 선언한 시험 두 개가 다른 시험의 별칭(`test_a = test_b`)이었습니다. `test_every_mesh_point_lies_in_its_triangle`은 표적이 여러 개인 장면의 삼각형 번호를 보는 시험으로 새로 썼고, 다른 하나는 선언을 실제 이름으로 바꿨습니다. 구현 보고서의 "134/134"는 이 별칭을 센 값이라 바로잡았습니다. |
| UF-local 커버리지 ≥ 90% | FAIL→FIXED | `config/mesh.py`가 88%였습니다. 잘못된 입력 32종, 파일 문법 오류 7종, 이름 충돌과 삼각형 상한 시험을 더해 98%입니다. |
| 선언한 동작의 시험 | WARN→FIXED | UF-08-12의 P1-1 skip 경로(raytracing 기록 없음, 산출물 없음, 전제 불성립, 다른 건물과 겹침)를 실행하는 시험이 없었습니다. 시험 5개를 더했습니다. |
| 벤치마크 실행기(UF-09-08) | WARN→FIXED | URBAN0 시험이 저장된 결과를 다시 쓰므로 `raytracing_benchmark.py`가 전체 시험에서 실행되지 않았습니다(커버리지 23%). 작은 장면으로 실제 실행하는 통합 시험을 더했습니다(87%. 남은 줄은 별도 프로세스에서 실행되어 세지 않음). |
| Beyonce 규칙 | PASS | 시험을 지우거나 약하게 바꾸지 않았습니다. |
| 시험 이름 품질 | PASS | 새 시험은 동작과 조건을 이름에 씁니다. |

## Gate 3 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| UF-local·사슬 증적 | PASS | 132/132, junit에 통과 기록이 있습니다. |
| REQ 증적 | PASS | 36/36. P1-1 수락 실측값은 `reports/impl/uf_impl_report_20261210_p11_raytracing.md`와 `evidence_pack/p1_raytracing/<주제>/`에 있습니다. |
| 건너뛴 시험 | PASS | 0건 |
| 증적 시점 | PASS | 전체 시험은 소스의 마지막 수정 뒤에 실행했습니다. 그 뒤에는 시험 파일과 문서만 바뀌었고, 새 시험은 따로 실행해 junit과 커버리지에 합쳤습니다. 예외는 아래 URBAN0 CPU 실행입니다. |

## 남은 사항

- **URBAN0 CPU 실행(106분)은 다시 하지 않았습니다.** REQ-036은 2026-12-10 CPU 결과로 판정했습니다. 고친 코드의 GPU 영상이 그때의 GPU 영상과 비트 동일하므로 CPU-GPU 차(3.0·10⁻⁹) 판정은 그대로입니다. 저장된 CPU 기록의 `families`는 고치기 전 값입니다.
- **P1-3 회귀 6장면은 다시 하지 않았습니다**(한 장면이 약 2시간). 이번 수정은 메시 표적이 있을 때만 타는 코드이고, 2026-12-10에 6/6 일치했습니다.
- `cupyx.scatter_add`가 폐기 예정이라 경고가 나옵니다(동작은 정상). CuPy를 올릴 때 바꿔야 합니다.
- P1-1 수락 허용치 P1-A25를 비롯한 가정은 Unvalidated입니다.
