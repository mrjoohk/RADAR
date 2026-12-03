# UF Chain Validation Report — 구현 후 3-Gate 재검증

- Project:   RADAR 고충실도 모의 모델 1단계 (항공기 SAR, P0 범위)
- Date:      2026-12-04
- Commit:    기준 커밋 050108c 이후의 작업 트리입니다(REQ-024 작업과 이 검증의 수정 사항은 아직 커밋하지 않음).
- Validator: uf-chain-validator(공유 스킬)와 프로젝트 검사 스크립트(`evidence_pack/validation/`)
- Scope:     UF-01-01 .. UF-09-07(72개), IF-01 .. IF-09, REQ 19개
- 이전 판정: `uf_chain_validation_post_impl_20261201.md`(2026-12-01, PASS). 그 뒤 바뀐 것은 아래와 같습니다.
  - GPU BP(IF-05)와 GPU 보정(IF-06)
  - CPU BP 스레드 병렬화, 보정 CPU 스레드
  - 시간 상한 판정(UF-09-06), Q-06 기준 장면
  - raw 산란체 묶음 기본값(`resolve_chunk`, Windows 힙 단편화 수정)

## Summary

| Gate | Result | Issues |
|------|--------|--------|
| Gate 1 — Implementation / Runtime | **PASS** | 1건 발견(성공한 실행 뒤 `.partial`에 중간 배열이 남음), 수정함 |
| Gate 2 — Document-to-Test-Plan    | **PASS (WARN 1)** | 선언한 동작에 시험 없음 1건 보강. 커버리지 90% 미만 모듈 2개(이전과 같은 사유) |
| Gate 3 — Evidence Pack            | **PASS (WARN 1)** | 건너뛴 경로 1건(FINUFFT, D-D)은 증적 없음으로 분리 |

Overall: **PASS**.

- 2026-12-01에 제외했던 두 경로 중 **UF-09-05 GPU 등가(D-C)는 이번에 실장치(RTX 5080)에서 실행해 통과**했습니다.
- 남은 제외 경로는 **UF-04-15 FINUFFT 엔진(D-D)** 하나입니다. 라이브러리가 설치되지 않아 시험하지 못했습니다. 건너뛴 시험은 통과로 세지 않습니다.

### 실행한 검사

| 검사 | 결과 | 증적 |
|---|---|---|
| `uf-designer/scripts/validate_uf_design.py rd/uf.md` | 72 UF 통과 | — |
| `if-designer/scripts/validate_if_design.py` | 9 IF / 72 UF 통과 | — |
| `uf-chain-validator/scripts/validate_test_paths.py --root . --strict` | 선언 270건: OK 270 / MISSING 0 / GHOST_FUNC 0 | `evidence_pack/validation/test_paths_strict_20261204.txt` |
| `uf-chain-validator/scripts/validate_uf_views.py --root .` | SKIP(선택 보기 없음, 요구되지 않음) | — |
| 공통 데이터형 필드 검사(`check_contract_fields.py`) | 17/17 형 일치 | `evidence_pack/validation/contract_fields_20261204.txt` |
| 런타임 스모크(`runtime_smoke.py`, 이번에 스크립트로 만듦): GEOM0 X 대역 점표적 1개, truth 모드, 평가 포함, CPU와 GPU(`gpu_fallback=forbid`) | 둘 다 PASS. 산출물 5개, SLC 피크 (39, 39)/(80, 80), 경고 0건 | `evidence_pack/validation/runtime_smoke_20261204.txt` |
| 전체 시험 `pytest tests --cov=radarsim` | 232 passed, 1 skipped, 0 failed, 360 s, 라인 커버리지 95% | `pytest_full_20261204.log`, `junit_full_20261204.xml`, `coverage_full_20261204.json`, `coverage_by_module_20261204.txt` |
| UF별 증적 대응(junit 기준, `check_uf_evidence.py`) | 71 PASS, 1 PASS*(건너뛴 경로 제외 통과) | `evidence_pack/validation/uf_evidence_20261204.txt` |
| REQ별 증적 대응(junit 기준, `check_req_evidence.py`, 이번에 추가) | 19/19 PASS | `evidence_pack/validation/req_evidence_20261204.txt` |

## Gate 1 Findings

| 위치 | Status | 문제 | 수정 (적용함) |
|---|:---:|---|---|
| `runner/core.py::_run_once` (UF-09-05, UF-09-07) | FAIL→FIXED | 실행이 성공해도, 산출물로 요청하지 않은 ArrayStore 중간 배열이 `output_dir/.partial/`에 남았습니다. 예: `slc`만 요청하면 raw가 남고, `sigma0_db`만 요청하면 raw·slc·beta0_db가 남습니다. 기준 장면에서는 raw만 수 GB입니다. 원인: `write_products`는 요청된 산출물만 finalize하고, `.partial`은 비어 있을 때만 지웠습니다. | 평가까지 끝난 뒤 `store.discard_all()`을 호출해 finalize되지 않은 배열과 빈 `.partial`을 지웁니다. 시험을 먼저 쓰고, 고치기 전에 4건이 실패하는 것을 확인했습니다. 고친 뒤 통과합니다. |

- 시험: `tests/integration/test_output_dir_cleanup_integration.py`
  - `test_successful_run_leaves_only_requested_products`(4가지 산출물 조합)
  - `test_evaluation_still_runs_when_intermediates_are_removed`
- uf.md 반영(2026-12-04):
  - UF-09-05 알고리즘 요약: 성공 시 중간 배열을 삭제합니다.
  - UF-09-07 Edge Case: finalize되지 않은 배열은 성공 후 삭제합니다.

**공통 데이터형:** 17개 형이 모두 일치합니다. 이번 변경은 `BackendHandle`을 보정 함수 인자로 넘기도록 늘렸을 뿐이고, 공통 형의 필드는 바꾸지 않았습니다.

**사슬 연속성:** 통합 시험과 E2E 시험이 모두 통과했습니다. 바뀐 경계는 두 곳입니다.
- IF-06 보정에 backend 입력 추가
- IF-09 benchmark에 선택 필드 `time_limit_s`·`time_limit` 추가

둘 다 선택 필드를 더하는 방식이라 기존 호출자는 그대로 동작합니다.

## Gate 2 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| 소유자 선언 | PASS | 72개 모두 선언했습니다(UF-local 57 / guard-rail+chain 9 / IF-acceptance 6). UF-06-02는 2026-12-03에 IF-acceptance에서 guard-rail+chain으로 바꿨습니다. 이유는 화소별 계산 묶음과 스레드 결과가 비트 동일한지 단독 시험으로 확인할 수 있기 때문입니다. `if_decomposition.md`와도 일치합니다. |
| 시험 경로 존재(`--strict`) | PASS | 270/270 |
| guard-rail+chain·IF-acceptance 사슬 시험 | PASS | 15개 모두 통과했습니다. GPU 등가 시험도 이번에는 실제로 실행했습니다. |
| 선언한 동작의 시험 | WARN→FIXED | UF-09-05와 IF-09는 실행 도중 GPU가 실패할 때의 처리를 선언했지만, 이를 실행하는 시험이 없었습니다. 2026-12-01에는 장치가 없어 실행할 수 없는 분기였습니다. 선언한 처리는 다음과 같습니다. ① allow면 CPU로 재실행하고 `GPU_FALLBACK` 경고를 남깁니다. ② 재실행도 실패하면 두 예외를 함께 보고합니다. ③ forbid면 BackendError를 냅니다. 이번에 BP 단계에 GPU 전용 고장을 주입하는 시험 3개를 추가했습니다. |
| UF-local 커버리지 ≥ 90% | WARN | 아래 참조 |
| Beyonce 규칙 | PASS | 시험을 지우거나 약하게 바꾸지 않았습니다. 이번 검증에서 시험 8개를 추가했습니다. |
| 시험 이름 품질 | PASS | 동작과 조건을 설명하는 이름입니다. |

추가한 고장 주입 시험은 `tests/integration/test_gpu_fallback_rerun_integration.py`에 있습니다.
- `test_gpu_failure_mid_run_reruns_on_cpu_with_warning`: CPU 재실행 산출물이 CPU 단독 실행과 바이트 단위로 같습니다.
- `test_gpu_failure_then_cpu_rerun_failure_reports_both`
- `test_gpu_failure_mid_run_with_forbid_raises`

이 시험은 이미 있던 동작을 덮는 것이라 처음부터 통과합니다. 그래서 변이 시험으로 검출력을 확인했습니다. 재실행 분기를 임시로 끄면 앞의 두 시험이 실패했고, 원래 코드로 되돌리면 통과했습니다.

**커버리지 (전체 시험 기준):**

| 모듈 | 2026-12-01 | 2026-12-04 |
|---|---|---|
| 전체 라인 | 94.7% | 95% |
| 51개 중 ≥ 90%인 모듈 | 48개 중 45개 | 51개 중 49개 |
| `runner/core.py` | 84.7% | 90% (GPU 재실행 시험 추가) |
| `evaluation/evaluate.py` | 87.3% | 88% (UF-08-12, IF-acceptance라 90% 대상 아님) |
| `products/metadata.py` | 88.3% | 88% |

- 새로 만들거나 크게 바꾼 모듈의 커버리지: `calibration/calib_gpu.py` 95%, `calibration/calibrate.py` 96%, `imaging/form_slc.py` 98%, `signal/contributions.py` 98%
- `metadata.py`와 `core.py`에서 실행되지 않은 줄은 이 PC에서 실행할 수 없는 환경 의존 분기입니다. 2026-12-01 보고서와 같습니다.
  - jsonschema·h5py 분기
  - POSIX 전용 `resource`·`os.sysconf` 분기
  - 디스크 OSError 분기

## Gate 3 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| UF-local 증적 | PASS | 57개 중 56개는 선언한 시험이 이번 junit에서 모두 통과했습니다. UF-04-15는 FINUFFT 엔진 시험 1개만 SKIP입니다. |
| 사슬 시험 증적 | PASS | guard-rail+chain 9개와 IF-acceptance 6개의 사슬 시험이 모두 통과했습니다. SKIP은 없습니다. |
| REQ 수락 증적 | PASS | REQ 19개의 선언 시험이 모두 통과했습니다. REQ-024의 기준 장면 수락은 시험 묶음 밖에서 실행했습니다. 증적은 `evidence_pack/req024_reference_20261203/`에 있고, 결과는 CPU 692 s ≤ 1800 s, GPU 22.9 s ≤ 30 s, 피크 5.46 GiB입니다. |
| 증적 신선도 | PASS | 마지막 코드 수정(`.partial` 정리, 시험 추가) 뒤에 전체 시험·스모크·증적 대응을 다시 돌렸습니다. |
| uf_split 보기 | SKIP | 선택 보기가 없고, 요구되지도 않습니다. |

WARN: FINUFFT 엔진 경로(D-D)는 증적이 없습니다. 설치를 결정하기 전까지 1단계 완료 판정에서 제외 항목으로 둡니다.

## Proposed Fixes / 후속

1. **D-D:** FINUFFT 설치를 결정하면 `test_builtin_and_finufft_engines_agree`를 실행합니다. 설치 전에 피어 세션의 확인이 필요합니다.
2. **D-F:** h5py 설치를 결정한 뒤 UF-07-04의 hdf5 출력을 구현합니다.
3. **`rd/assumptions_and_constraints.md` 9행:** "장면당 시간 상한은 … 트레이드오프 실험 뒤 정합니다"라는 문장이 Q-06 결정 뒤에도 그대로 남아 있습니다. 이 파일은 피어 세션 소유라 수정하지 않았습니다.
4. **공유 스킬 개선 제안(이전과 같음):** `validate_contract_fields.py`에 Python dataclass 지원을 넣는 것입니다. 공유 라이브러리는 수정하지 않았습니다.
