# REQ-024 기준 장면 시간 상한 수락 (2026-12-03)

Q-06 결정(2026-12-02)에 따라 기준 장면과 처리 시간 상한을 REQ-024에 넣고 판정했습니다.

## 결정과 구현

- **기준 장면** (`radarsim.scenarios.q06_reference_config`):
  - X 대역 GEOM0(고도 5 km, 관측각 45°, 100 m/s, PRF 300 Hz)에서 σ⁰ −10 dB 400 m × 400 m 면입니다.
  - 처리 개구는 방위 3 dB 빔폭의 0.25이고, 셀은 0.35 × 2.26 m입니다.
  - 셀당 산란체는 10개(2 006 178개), 펄스는 1350개입니다.
  - 잡음 on, truth 모드, impulse_fft 합성이고, 산출물은 raw·slc·beta0_db·sigma0_db입니다.
- **시간 상한** (`Q06_TIME_LIMIT_S`): CPU 작업자 8 ≤ 1800 s, GPU ≤ 30 s. 성능 퇴행 판정선이고, "빠를수록 좋음" 원칙은 그대로입니다.
- **판정 방법** (`run_benchmark(time_limit_s=...)`):
  - warmup 1회 후 5회 실행하고, 실행별 `run_scenario` 벽시계 시간(산출물 쓰기 포함)의 중앙값을 상한과 비교합니다.
  - 시간 판정 실행은 `profile=false`입니다. tracemalloc이 시간을 늘리기 때문입니다.
  - 이때 메모리는 프로세스 피크 working set으로 판정합니다.
  - GPU 실행은 `gpu_fallback=forbid`라서, GPU가 없으면 통과가 아니라 실패합니다.
- **고친 버그 1 — 메모리 계측:** `runner.core._peak_rss()`가 Windows에서 항상 0을 돌려줬습니다.
  - 원인: `GetCurrentProcess`의 64비트 의사 핸들을 기본 반환형(32비트 int)으로 받아 호출이 실패했습니다.
  - 지금은 반환형과 인자형을 지정합니다.
  - 시험: `tests/unit/test_profiling.py::test_peak_process_memory_is_measured`. 고치기 전에는 실패했습니다.
- **고친 버그 2 — 보정 메모리 폭증:** 첫 GPU 수락 실행의 메모리가 41 GB까지 올라가서 실행을 멈췄습니다.
  - 원인: 균일 윈도우에서는 펄스가 처리 개구에 드나들어 K_g에 약 0.03 dB 잔물결이 생깁니다. 그래서 결합점 스플라인이 0.01 dB 기준을 못 맞추고 화소별 계산으로 넘어가는데(Hamming은 0.0006 dB라 결합점 32화소로 끝남), 이 계산이 화소 × 펄스 전체를 한 배열로 만들었습니다.
  - 수정: K_g를 펄스 × 점 ≤ 2²¹쌍 묶음으로 계산합니다. 결과는 묶음 크기와 관계없이 비트 동일합니다.
  - 시험: `test_kg_at_points_chunking_is_bit_identical`.
- **고친 버그 3 — 좁은 격자에서 보정 실패:** 스플라인의 행·열 차수가 뒤바뀌어, 한 축의 결합점이 4개 미만이면 실패했습니다(예: 50 m 장면).
  - 시험: `test_calibration_map_on_grid_with_few_tie_columns`.
- **보정 가속 (사용자 결정 2026-12-03: 보정을 GPU로):**
  - 메모리를 고친 뒤에도 기준 장면 보정은 CPU 단일 스레드로 215 s 걸렸습니다(입사각 11.5 s, K_g 약 200 s).
  - Q-06 실험의 24.6분·20초는 raw와 BP만 잰 값이라 보정이 빠져 있었습니다.
  - GPU 경로(`calibration/calib_gpu.py`): 입사각과 K_g를 화소당 CUDA 스레드 하나가 펄스 오름차순으로 계산합니다(원자적 덧셈 없음).
    - CPU 대비 cal_map 상대오차 1.5e-14–4.4e-14, σ⁰ 차이 0 dB입니다.
    - 반복 실행은 비트 동일합니다.
  - CPU 경로: `processing.workers` 스레드로 K_g 점 묶음과 입사각 행 타일을 나눕니다. 결과는 스레드 수와 무관하게 비트 동일합니다.
  - 100 m 장면 보정 시간: CPU 단일 스레드 4.4 s → CPU 8 스레드 1.8 s, GPU 0.2–0.4 s.
  - 시험: `tests/unit/test_calibration_gpu.py`(3개), `test_kg_and_incidence_threads_are_bit_identical`. 모두 바꾸기 전 코드에서 실패했습니다.

## 결과

### GPU (RTX 5080, 확장 하드웨어)

| 항목 | 값 |
|---|---|
| backend_used | gpu |
| 실행별 벽시계 시간 | 22.9, 22.9, 22.8, 23.1, 22.8 s |
| 중앙값 / 상한 | 22.9 s / 30 s → **PASS** |
| 프로세스 피크 working set | 0.87 GiB (≤ 8 GB) |

### CPU (작업자 8)

세 번 쟀습니다. 2차는 CPU BP를 8스레드로 병렬화한 뒤, 3차는 산란체 묶음 기본값을 고친 뒤(아래 느려짐 원인)입니다.

| 항목 | 1차 (BP 단일 스레드) | 2차 (BP 8스레드) | 3차 (묶음 16384) |
|---|---|---|---|
| backend_used | cpu | cpu | cpu |
| raw 합성 작업자 | 4 (메모리 예산 상한) | 4 | 4 |
| 실행별 벽시계 시간 | 2054, 2123, 2330, 2375, 2268 s | 1646, 1776, 1848, 1974, 1900 s | 751, 747, 677, 679, 692 s |
| 중앙값 / 상한 | 2268 s (37.8분) / 1800 s → **FAIL** | 1848 s (30.8분) / 1800 s → **FAIL** (48 s 초과) | 692 s (11.5분) / 1800 s → **PASS** |
| 프로세스 피크 working set | 5.66 GiB (PASS) | 5.63 GiB (PASS) | 5.46 GiB (PASS) |

- **CPU BP 병렬화(2026-12-03):** 펄스 블록마다 화소 타일(겹치지 않는 행 묶음)을 `processing.workers` 스레드에 나눕니다. 각 타일의 펄스 누적 순서는 그대로라 slc는 스레드 수와 무관하게 비트 동일합니다.
  - 200 m 장면 BP: 81.5 s → 34.4 s(2.4배). 전체 사슬: 183.7 s → 136.6 s.
  - 시험: `test_form_slc_threads_over_tiles_bit_identical`, `test_form_slc_uses_worker_threads`(바꾸기 전 실패).
- **같은 프로세스 안에서 느려짐 — 원인과 수정 (`drift_check.py`, `drift_check.txt`):**
  - 1·2차 모두 실행마다 시간이 늘었습니다(2차 첫 실행 27.4분 → 넷째 32.9분).
  - 100 m 장면 raw 합성을 따로 재 보면, 새 프로세스에서 6번은 6.93–7.06 s로 일정합니다. 한 프로세스에서 6번 반복하면 6.86 → 8.13 s(+18%)로 늘었습니다. 작업자 1에서는 늘지 않습니다.
  - **원인: Windows 프로세스 힙 단편화.** raw 합성은 산란체 묶음마다 [펄스 8 × 묶음] float64 임시 배열(16–508 KB)을 많이 만들고 지웁니다. 8스레드가 이 크기의 배열을 동시에 할당·해제하면 힙이 단편화되어 실행마다 느려집니다. 1 MiB 이상 배열은 힙을 거치지 않아(VirtualAlloc) 영향이 없습니다.
  - 묶음 크기별 200 m 장면 raw 합성(8스레드, 한 프로세스, 3회): 4096 → 71.4, 88.9, 103.8 s / 8192 → 52.2, 64.1, 77.9 s / **16384 → 51.5, 51.3, 51.5 s**. 16384는 첫 실행부터 빠르고 늘지 않습니다.
  - 작업자 1에서는 4096이 캐시에 맞아 더 빠릅니다(100 m: 15.6–16.0 s vs 19.3–20.1 s).
  - **수정:** `processing.scatterer_chunk`의 기본값을 None으로 바꾸고, 작업자 1이면 4096, 2 이상이면 16384를 씁니다(`signal.contributions.resolve_chunk`). 사용자가 값을 주면 그 값을 씁니다. 묶음 크기는 raw 바이트에 영향이 없습니다(기존 묶음 무관 비트 동일 시험).
  - 수정 뒤 100 m, 8스레드, 한 프로세스 6회: 7.85, 7.77, 7.72, 7.78, 7.76, 7.69 s로 일정합니다.
  - 시험: `tests/unit/test_raw_echo_radar_equation.py::test_scatterer_chunk_default_follows_worker_count`(바꾸기 전 실패).
  - 3차 수락 실행도 실행마다 늘지 않았습니다(751 → 692 s). 기준 장면 시간은 2차 대비 63% 줄었습니다. 1·2차는 첫 실행부터 단편화가 쌓이는 4096 묶음으로 돌았습니다.
- **200 m 장면 단계별 비교 (메모리 안 사슬 vs run_scenario):**

  | 단계 | 메모리 안 사슬 (Q-06 실험 방식) | run_scenario, BP 단일 스레드 | run_scenario, BP 8스레드 |
  |---|---|---|---|
  | raw | 73.1 s | 90.0 s | 89.4 s |
  | BP | 81.5 s | 81.1 s | 34.8 s |
  | 보정 | 측정 안 함 | 11.9 s | 11.9 s |
  | 산출물 | 측정 안 함 | 0.1 s | 0.1 s |
  | 합계 | 154.6 s | 183.7 s | 136.6 s |

  - Q-06 실험은 raw와 BP만 쟀고, 보정은 빠져 있었습니다.
  - run_scenario의 raw가 더 긴 것은 같은 프로세스에서 메모리 안 사슬 다음에 돌았기 때문일 수 있습니다(위 느려짐). 100 m에서 ArrayStore·trace 유무는 실행 간 흔들림보다 작은 차이였습니다.
- 1차 결과는 `cpu_before_bp_threads.txt`, `req024_reference_cpu_before_bp_threads.json`에, 2차 결과는 `cpu_bp_threads.txt`, `req024_reference_cpu_bp_threads.json`에 남겼습니다.

## 파일

- `run_req024_reference.py`: 수락 실행 스크립트입니다. 사용법은 `python run_req024_reference.py cpu|gpu`입니다.
- `cpu.txt`, `gpu.txt`: 실행 출력입니다(cpu.txt는 3차).
- `drift_check.py`, `drift_check.txt`: 같은 프로세스 안 느려짐 확인입니다.
- `reports/performance/req024_reference_cpu.json`, `req024_reference_gpu.json`: benchmark.json 전체입니다.
