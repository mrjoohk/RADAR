# CPU 펄스 병렬화 증적 (2026-12-01)

기준 커밋 9a863a8(M4). 이 PC는 논리 코어 16개이므로, 기준 하드웨어(CPU 8코어, 메모리 8 GB, Q-05)는 작업자 8로 근사했습니다.

## 설계 결정

| 항목 | 결정 | 근거 |
|---|---|---|
| 병렬 단위 | 고정 8펄스 작업(`TASK_PULSES`), 작업마다 기여 계산 + 해당 펄스 합성 | 펄스 행이 독립. 작업 경계가 작업자 수와 무관하므로 출력이 작업자 수와 무관 |
| 스레드 vs 프로세스 | 스레드(`ThreadPoolExecutor`) | 같은 연산을 8 스레드와 8 프로세스로 재면 확장률이 같음(kernel_weights 2.2× vs 2.3×, bincount 1.9× vs 2.1×). 병목은 GIL이 아니라 메모리 대역폭이므로 spawn·pickle 비용이 없는 스레드를 택함 |
| 과다 구독 | 추가 조치 불필요 | 핫 루프의 FFT(numpy pocketfft)는 단일 스레드. BLAS는 커널 FT 표 1회(lru_cache)에만 쓰임 |
| 캐시 블로킹 | `_spread`를 8192쌍씩, 실수·허수부를 따로 bincount(`SPREAD_BATCH`); 산란체 청크 기본 65536 → 4096 | 단일 작업자 1.17 → 0.71 s(중간 장면). 청크 크기는 출력에 영향 없음(시험 `test_contributions_identical_for_any_chunking`) |
| 작업자 수 | `processing.workers`(None = min(코어 수, 8), 1..256), `processing.memory_budget_gb`(기본 8) | 1 GiB 예약 + 작업자 × (64 MB + 800 B × 산란체 수) ≤ 예산이 되도록 줄이고 WORKERS_CAPPED 경고. 계수는 N 400k, K 64에서 측정(작업자당 ~660 B/산란체) + 20% 여유 |
| 합계 | n_outside_window·n_gated_pairs는 작업 결과를 펄스 순으로 합산 | 결정적 |

## 결과

`bench_workers.txt`(impulse_fft 합성 단독, 무프로파일, 3회 중앙값, 경우마다 새 프로세스):

| 장면 | 작업자 1 | 2 | 4 | 8 | 이전 단일 스레드(9a863a8) |
|---|---|---|---|---|---|
| 중간 N 40000, K 64 | 0.740 s | 0.405 | 0.288 | 0.304 | 1.22 s |
| 넓은 방위 N 20000, K 256 | 1.976 s | 1.287 | 0.908 | 0.818 | 2.86 s |

- raw는 장면마다 작업자 1·2·4·8에서 sha256 동일.
- 피크 working set 279–308 MB.
- 확장 효율(작업자 8)은 0.30입니다. 메모리 대역폭 한계이고, 중간 장면은 작업이 8개뿐이라 작업자 8에서 부하 불균형도 있습니다.

`req024_benchmark.txt` + `reports/performance/benchmark.json`(REQ-024 수락 실행: truth 전체 사슬, warmup 1 + 5회, X GEOM0 면 120 m × 30 m + 점표적, 산란체 45 140개, 펄스 128개, 잡음 on). 단계 시간에는 tracemalloc 프로파일링 비용이 들어 있어 확장률이 무프로파일보다 낮습니다.

| 작업자 | raw s | ns/쌍 | ms/펄스 | 확장 효율 | 피크(tracemalloc, 모든 작업자 합) |
|---|---|---|---|---|---|
| 1 | 1.738 | 300.8 | 13.58 | 1.00 | 157 MB |
| 2 | 1.365 | 236.3 | 10.67 | 0.64 | 157 MB |
| 4 | 0.912 | 157.9 | 7.13 | 0.48 | 157 MB |
| 8 | 0.946 | 163.7 | 7.39 | 0.23 | 230 MB |

- 작업자 간 raw 비트 동일: True. 메모리 ≤ 8 GB: True. valid: True.
- 큰 장면(N 400 000, K 64): 작업자 1은 8.24 s·피크 383 MB, 작업자 8은 4.45 s·2231 MB입니다. raw sha256은 같습니다.

## 수치 변화 (캐시 블로킹)

`spread_batch_diff.txt`: 중간 장면은 9a863a8과 비트 동일합니다. 넓은 방위 장면은 509 952표본 중 4개가 complex64 1 ulp 다릅니다(max|d| 1.8e-15, 상대 L2 −261 dB). 적합성 4장면의 오차 변화는 ≤ 2.2e-5 dB이고 PASS입니다.

## 시험

전체 203 passed, 2 skipped(GPU·FINUFFT), 0 failed. strict 시험 경로 246/246.

# 2단계 — GPU 경로 (2026-12-01, 확장 하드웨어 참고값)

설치(사용자 승인): `cupy-cuda13x[ctk]==14.2.0`, `cuda-toolkit==13.1.*`(드라이버 591.86이 지원하는 CUDA 13.1에 맞춤). 장치는 NVIDIA GeForce RTX 5080 16 GB(compute capability 12.0)입니다. FINUFFT/cuFINUFFT는 설치하지 않았습니다.

## 설계

- `src/radarsim/signal/synth_impulse_fft_gpu.py`가 impulse_fft의 backend=gpu 경로입니다. supported_backends는 {cpu, gpu}입니다.
- 펄스 32개 × 산란체 청크(≤ 2²¹쌍) 단위로 기하, 닫힌 해 지연, 이득, 게이트, aspect, 진폭, 수신창을 장치에서 [P, C] 배열로 계산합니다.
- 선택된 쌍은 CUDA 원자적 덧셈 커널이 표 Kaiser-sinc 커널로 (도플러 묶음, 모멘트 차수)별 격자에 배치합니다. 그 뒤 펄스별 FFT, deconvolution, 모멘트 스펙트럼 결합을 CPU와 같은 식으로 합니다.
- **정밀도는 전부 float64입니다(M5의 fp32 차분은 쓰지 않음).**
  - 조사서 §3.7.5의 fp32 차분 방식은 타일 200 m에서 위상 오차가 0.0078 rad입니다. REQ-023의 slc 상대오차 ≤ 1e-4는 위상 오차 약 1e-4 rad 이하를 요구하므로 그 방식으로는 통과할 수 없습니다.
  - RTX 5080의 FP64 성능은 FP32의 1/64이지만, 이 작업은 메모리·원자 연산이 지배해서 float64로도 아래 속도가 나왔습니다.
- **재현성:** GPU raw는 실행마다 비트 동일하지 않습니다. 원자적 덧셈 순서가 바뀌기 때문입니다. 넓은 방위 장면을 5회 실행하면 509 952표본 중 최대 6개가 complex64 1 ulp 다릅니다. 중간 장면은 5회 모두 같았습니다. REQ-023의 비트 동일 요구는 CPU 실행에 적용되므로 요구 위반은 아닙니다.

## 결과 (`bench_gpu.txt`, 3회 중앙값, warmup 1회 제외)

| 장면 | CPU 작업자 1 | CPU 작업자 8 | GPU | GPU/작업자 8 | GPU ns/쌍 | GPU vs CPU 상대오차 |
|---|---|---|---|---|---|---|
| 중간 N 40000, K 64 | 0.625 s | 0.319 s | 0.024 s | 13.2× | 9.4 | 1.2e-10 |
| 넓은 방위 N 20000, K 256 | 1.535 s | 0.793 s | 0.066 s | 12.1× | 12.8 | 3.0e-10 |
| 큰 장면 N 400 000, K 64 | 6.577 s | 4.251 s | 0.161 s | 26.4× | 6.3 | 7.2e-11 |

- 처음 단일 스레드 기본값(중간 1.22 s, 넓은 방위 2.86 s)과 비교하면 약 50배와 43배입니다.
- 첫 호출에는 CUDA 초기화와 커널 컴파일로 약 24 s가 걸립니다(프로세스당 1회).

## REQ-023 판정

- `tests/integration/test_gpu_cpu_equivalence_integration.py`는 L·C·X 밴드 각각 점표적 + 분포면, 잡음 on 장면입니다. backend_used = "gpu", GPU_FALLBACK 경고 없음, raw·slc 상대오차 ≤ 1e-4로 PASS했습니다(이전에는 skip).
- 적합성 보고서(`reports/raw_echo/conformance_impulse_fft.json`)의 GPU 항목은 4장면에서 rel_err 0, 0, 0, 1.8e-10입니다.
- 전체 시험: 205 passed, 1 skipped(FINUFFT), 0 failed. strict 시험 경로 248/248.

# 3단계 — GPU 누적 결정화 (2026-12-01, REQ-023 추가 기준)

요구 변경(피어 세션, `rd/requirements.md`): 같은 config·seed로 같은 장치·드라이버에서 GPU를 2회 실행하면 raw·slc가 비트 동일해야 합니다(비결정적 누적 금지).

## 원인과 범위

- 사슬에서 GPU로 도는 단계는 raw 합성(impulse_fft)뿐입니다. BP·압축·잡음·보정은 numpy CPU라 원래 결정적입니다.
- GPU 모듈 안의 다른 연산(max·unique·nonzero 리덕션, cuFFT)도 순서와 무관합니다. 비결정성의 원인은 float64 `atomicAdd` 배치 하나였습니다.

## 설계

- **정수 고정소수점 누적:** 청크마다 int64 격자에 정수 `atomicAdd`를 합니다. 정수 덧셈은 결합법칙이 성립하므로 순서와 무관합니다.
- **척도:** (펄스, 가중 집합)마다 2의 거듭제곱 2^e로 정하고, max|커널|·상한·2^e ≤ 2^61로 둡니다. 상한은 고정 순서 행 리덕션으로 계산합니다.
  - Taylor 차수 m: Σ|w|·(π·bin_w)^m/m! (|δ| ≤ bin_w/2이므로)
  - 포락선 항: 2πκ·Σ|w||τ̇|
  - 부분합이 2^61을 넘지 않으므로 넘침이 없습니다.
- **두 워드:** 각 항을 상위 정수와 하위 정수(잔차 × 2^31)로 나눠 따로 누적합니다. 하위 합은 칸당 항 2^23개 미만이면 float64로 정확히 변환됩니다.
- **청크 합산:** 청크별 정수 격자를 float64로 바꿔(2의 거듭제곱 척도) 청크 오름차순으로 더합니다.
- **작업 경계:** 펄스 32개(`GPU_PULSE_BLOCK`)와 청크 2²¹쌍(`PAIRS_PER_CHUNK`)은 상수입니다. 장치나 메모리 크기에 따라 바뀌지 않습니다.

## 결과 (`gpu_determinism.txt`: 5회 실행, complex128로 비교; 시간은 complex64 출력, 3회 중앙값)

| 장면 | 결정화 후 5회 비트 동일 | float64 원자 5회 비트 동일 | 상대오차(결정화 vs float64 원자) | float64 원자 | 결정화 | 비율 |
|---|---|---|---|---|---|---|
| 중간 | True | False | 9.6e-16 | 0.023 s | 0.028 s | 1.23 |
| 넓은 방위 | True | False | 6.0e-16 | 0.059 s | 0.073 s | 1.24 |
| 큰 장면 | True | False | 3.0e-15 | 0.160 s | 0.213 s | 1.33 |

- 검토했던 단일 워드(상위 정수만) 변형은 정밀도 3.2e-14 / 5.4e-15 / 6.4e-14, 시간 비율 1.04 / 1.05 / 1.04였습니다. 정밀도 목표 예시(≤ 1e-14)를 넘는 장면이 있어 두 워드를 택했습니다.
- 두 워드여도 GPU는 CPU 작업자 8보다 약 10–20배 빠릅니다.

## 시험

- `tests/unit/test_raw_synthesizer_impulse_fft.py::test_gpu_raw_bit_identical_over_five_runs`: 넓은 방위, 산란체 2만 개, 4 µs, 도플러 묶음 ≥ 2, 5회 raw 동일
- `tests/integration/test_gpu_cpu_equivalence_integration.py::test_gpu_runs_bit_identical_raw_and_slc`: 분포면 + 점, 잡음 on, 전체 사슬 3회 raw·slc sha256 동일
- 두 시험 모두 이전 float64 원자 모듈(8051f62)로 바꾸면 실패합니다(5회에서 raw 해시 4종, 전체 사슬 raw 해시 2종).
