# GPU backprojection (IF-05) — 2026-12-01

## What changed

- `src/radarsim/imaging/bp_gpu.py`: range compression and upsampling on the device (cuFFT, complex128), and
  one fused float64 CUDA kernel for UF-05-05 (azimuth weight), UF-04-05 (stop-and-go / exact delay),
  UF-05-06 (tabulated Kaiser-sinc, same 1024-row table as the CPU) and UF-05-07 (accumulation).
- `form_slc` takes this path when `backend.kind == "gpu"`; grid, delay-model selection, coverage check and
  range gain stay shared. `SLCImage.bp_backend` (new optional field, default `"cpu"`) records the path.
- `upsample_rc` gained an `xp` argument (numpy default) so both paths run the same zero-insertion code.

## Determinism (REQ-023)

One thread owns one pixel and adds pulses in ascending order to its own accumulator, continuing from the
value left by the previous pulse block. No atomics, no cross-thread reduction: GPU runs on the same device
and driver are bit-identical, and the result does not depend on `processing.pulse_block`.
CPU and GPU agree to rounding only (NumPy pairwise sums vs sequential sums).

## Measurements (`bench_bp_gpu.txt`, RTX 5080, median of 3, 1 warmup excluded)

| scene | K | grid | model | CPU s | GPU s | speedup | rel err GPU vs CPU (complex64 slc) | GPU runs identical |
|---|---|---|---|---|---|---|---|---|
| L default | 597 | 24x24 | stop_and_go | 0.276 | 0.019 | 14x | 0 | yes |
| C default | 374 | 40x40 | stop_and_go | 0.492 | 0.021 | 24x | 0 | yes |
| X default | 280 | 40x40 | stop_and_go | 0.452 | 0.022 | 20x | 0 | yes |
| X large grid | 686 | 160x160 | stop_and_go | 9.727 | 0.052 | 188x | 0 | yes |
| X exact+taylor | 415 | 80x80 | exact | 1.605 | 0.027 | 60x | 2.3e-18 | yes |

Small grids are bound by launch/transfer overhead (~0.02 s); the per pixel-pulse cost falls to ~3 ns on the
160x160 grid (CPU ~1.3 µs).

## Tests

- `tests/unit/test_backprojection_gpu.py::test_gpu_form_slc_matches_cpu` (stop_and_go/uniform raw,
  exact/taylor raw, exact/hamming fast rc; rel err <= 1e-9, `bp_backend` CPU vs GPU)
- `tests/unit/test_backprojection_gpu.py::test_gpu_form_slc_bit_identical_across_runs_and_pulse_blocks`
  (pulse blocks 64, 64, 7, 120 -> same bytes)
- `tests/integration/test_gpu_cpu_equivalence_integration.py` now also compares the `rc` product, which the
  GPU path writes.
- RED check: before the change both new unit tests failed (`SLCImage` had no `bp_backend`, and the GPU
  handle silently ran the CPU path).
