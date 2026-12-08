# GPU 우선 할당 (2026-12-08)

CPU에서 오래 걸리는 작업을 찾아 GPU를 먼저 쓰도록 바꿨습니다. 장비는 RTX 5080, CuPy 14.2.0(드라이버 13010, 런타임 13020)입니다.

## 무엇이 CPU에서 오래 걸렸나

- **라이브러리 경로는 이미 GPU 우선이었습니다.** `run.backend` 기본값은 `auto`입니다. raw 합성(impulse_fft), 후방투영, 보정에는 GPU 경로가 있습니다.
- **P1-3 수락 장면 6종을 GPU로 돌리면 시간 대부분이 raw 합성입니다**(`p13_stage_profile_gpu.json`). 텍스처 장면은 122 s 중 120 s가 raw 합성이었고, 장면 구성·후방투영·보정·산출물 쓰기는 각각 2 s 이하였습니다. GPU 커널이 빠진 단계는 없었습니다.
- **CPU로 간 원인은 실행 경로 지정이었습니다.**
  1. 시험 도우미 `geom0_config`가 `run.backend: cpu`를 고정합니다. 그래서 `backend()`를 거치지 않는 시험 13개 파일이 CPU로 돌았습니다. band-set E2E, fast-vs-truth, 회전 불변 등이고, 이전 전체 실행에서 271 s였습니다.
  2. 시험용 `radarsim.testing.run_chain`은 CPU만 썼습니다.
  3. REQ-028 회귀 해시는 CPU 기록뿐이라, P1-3 6종 대조에만 약 2시간이 걸립니다. 텍스처 장면 하나가 CPU로 87분입니다.

## 바꾼 것

- **백엔드 선택 함수:** `radarsim.testing.preferred_backend()`를 추가했습니다.
  - 장치가 응답하면 gpu, 아니면 cpu입니다.
  - `RADARSIM_TEST_BACKEND=auto|cpu|gpu`로 바꿀 수 있습니다. gpu를 요구했는데 장치가 없으면 CPU로 조용히 넘어가지 않고 RuntimeError를 냅니다.
  - `tests/p1_support.backend()`는 이 함수를 부릅니다.
- **`run_chain(..., backend=)`:** 백엔드를 받습니다.
  - 기본값은 cpu로 두어 기존 호출의 동작이 그대로입니다.
  - fast 모드와 CPU 전용 합성기는 실행기와 같은 규칙으로 CPU에 남습니다.
  - 사용한 백엔드를 `out["backend"]`에 남깁니다.
- **시험 13개 파일을 GPU 우선으로 바꿨습니다.** 허용오차로 판정하는 시험만 골랐습니다.
  - 바꾸지 않은 시험: CPU 기록과 바이트를 비교하는 시험(P0 회귀 해시), GPU·CPU 등가 시험, CPU 합성기 적합성 시험, 벤치마크 시험입니다.
  - `geom0_config`의 `run.backend: cpu`는 config 해시에 들어가므로 바꾸지 않았습니다. 대신 실행 옵션 `backend`로 정합니다. 그래서 config 해시는 그대로입니다.
- **회귀 대조 도구** `evidence_pack/p1_scattering/regression_check.py`를 추가했습니다.
  - `record-gpu`: P0 5종과 P1-3 6종을 GPU로 돌려 `regression_hashes_gpu.json`에 장치 지문과 함께 기록합니다.
  - `check [--backend gpu|cpu]`: 다시 실행해 기록과 비교합니다.
    - GPU 대조는 장치 지문이 다르면 대조하지 않고 거부합니다(exit 2).
    - 실행 백엔드가 기록과 다르면 차이로 보고합니다. 조용한 CPU 대체를 잡기 위해서입니다.

## 결과

| 항목 | 이전 | 이후 |
|---|---|---|
| 전환한 시험 14개 | CPU 271 s | GPU 107 s, 14 통과 (`junit_switched_tests_gpu.xml`) |
| REQ-028 회귀 대조 (P0 5 + P1-3 6) | CPU 약 2시간 | GPU 137 s(기록)·113 s(재실행) |
| GPU 기록 재현성 | — | 재실행 11/11 해시 일치 (`regression_record_and_check_gpu.log`) |
| 단위·적합성 시험 | — | 283 통과, 0 건너뜀 |

## 확인한 것

- **새 단위 시험이 실제로 판정합니다.** `tests/unit/test_backend_policy.py` 8개는 바꾸기 전 `testing.py`에서 8개 모두 실패했고, 바꾼 뒤 통과합니다.
- **대조 도구가 차이를 잡습니다.**
  - CPU 대조 2종(P0 X_point_truth, P1-3 REQ-018)은 CPU 기록과 같았습니다.
  - 해시 하나를 바꾼 가짜 기록으로 대조하면 `DIFF ... slc`를 보고하고 exit 1로 끝났습니다.

## 남은 한계

- **GPU 기록은 이 장비 전용입니다.** 드라이버나 CuPy를 바꾸면 지문이 달라지므로 다시 기록해야 합니다. 다시 기록하려면 P1-2 코드 변경 전의 커밋(`ec75ae6` 기준)에서 해야 합니다.
- **REQ-028의 정식 기준은 CPU 기록입니다.** P1-2를 닫기 전에 `check --backend cpu`를 한 번 돌려야 합니다.
- **텍스처 장면은 GPU에서도 약 80 s입니다.** 거의 모두 raw 합성이고, 부산란체가 약 9·10⁶개이기 때문입니다. 커널 자체의 가속은 이번 범위가 아닙니다.
- **CPU 고정(`RADARSIM_TEST_BACKEND=cpu`)으로 전체 시험을 돌려 보지는 않았습니다.**
