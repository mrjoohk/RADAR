"""impulse_fft on the GPU (CuPy, float64) vs CPU workers 1 and 8: wall-clock and raw agreement.

Same scenes as bench_workers.py. One warmup call (CUDA context + kernel compile) is excluded; median of REPS.
Usage: python bench_gpu.py [REPS]
"""
import statistics
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
import cupy as cp  # noqa: E402

from radarsim.scenarios import geom0_config  # noqa: E402
from radarsim.signal.conformance import CPU, ConformanceScene  # noqa: E402
from radarsim.signal.contributions import make_pulse_contributions  # noqa: E402
from radarsim.signal.echo import radar_params, receiver_filter_spec, waveform_from_config  # noqa: E402
from radarsim.signal.registry import resolve_raw_synthesizer  # noqa: E402
from radarsim.signal.request import SynthesisRequest  # noqa: E402
from radarsim.testing import run_chain  # noqa: E402
from radarsim.types import BackendHandle, Scatterers, TimeAxis  # noqa: E402

GPU = BackendHandle("gpu", cp)
REPS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
SCENES = {"medium": (40000, 64, 150.0, 40.0, 7), "wide": (20000, 256, 1000.0, 40.0, 11),
          "large": (400000, 64, 150.0, 40.0, 5)}


def scene(name):
    N, K, xh, yh, seed = SCENES[name]
    corners = [{"id": f"c{i}", "kind": "point", "position_m": [sx * xh, sy * yh, 0.0], "sigma_m2": 1.0}
               for i, (sx, sy) in enumerate([(-1, -1), (-1, 1), (1, -1), (1, 1)])]
    cfg = geom0_config("X", targets=corners, grid_cells=(20, 20), extra={"platform": {"n_pulses": K}})
    ch = run_chain(cfg, "scene")
    rng = np.random.default_rng(seed)
    pos = np.column_stack([rng.uniform(-xh, xh, N), rng.uniform(-yh, yh, N), np.zeros(N)])
    sc = Scatterers(pos, rng.exponential(1.0, N), rng.uniform(0, 2 * np.pi, N), np.full(N, -1, np.int32))
    return ConformanceScene(ch["vc"], ch["ps"], sc, "X")


def run(s, backend, workers=1):
    vc = s.validated_config
    d = vc.derived
    ta = TimeAxis(d.t_win_s, vc["radar.f_s_hz"], d.n_fast)
    wf, rf, rp = waveform_from_config(vc), receiver_filter_spec(vc), radar_params(vc)
    src = make_pulse_contributions(s.platform_state, s.scatterers, rp, ta, vc["radar.pulse_width_s"], None,
                                   workers=workers)
    synth, p = resolve_raw_synthesizer("impulse_fft", {}, backend)
    out = np.zeros((s.platform_state.n_pulses, ta.n_fast), np.complex64)
    if backend.kind == "gpu":
        cp.cuda.Device().synchronize()
    t = time.perf_counter()
    synth.synthesize(SynthesisRequest(s.platform_state, s.scatterers, wf, ta, rp, rf, None, p, backend, src), out)
    if backend.kind == "gpu":
        cp.cuda.Device().synchronize()
    return out, time.perf_counter() - t


if __name__ == "__main__":
    print(f"# GPU {cp.cuda.runtime.getDeviceProperties(0)['name'].decode()}, CuPy {cp.__version__}, "
          f"CUDA runtime {cp.cuda.runtime.runtimeGetVersion()}, driver {cp.cuda.runtime.driverGetVersion()}; "
          f"float64 throughout; reps {REPS} (median), 1 warmup excluded")
    print(f"{'scene':>7} {'N':>7} {'K':>4} {'cpu w1 s':>9} {'cpu w8 s':>9} {'gpu s':>7} {'gpu/w8':>7} {'ns/pair gpu':>11}"
          f" {'rel err gpu vs cpu':>18}")
    run(scene("medium"), GPU)  # warmup: CUDA context, NVRTC compile, cuFFT plans
    for name in SCENES:
        s = scene(name)
        t1 = statistics.median([run(s, CPU, 1)[1] for _ in range(REPS)])
        a, _ = run(s, CPU, 8)
        t8 = statistics.median([run(s, CPU, 8)[1] for _ in range(REPS)])
        res = [run(s, GPU) for _ in range(REPS)]
        tg = statistics.median([r[1] for r in res])
        b = res[-1][0]
        rel = np.linalg.norm(b.astype(complex) - a) / np.linalg.norm(a)
        pairs = s.scatterers.n * s.platform_state.n_pulses
        print(f"{name:>7} {s.scatterers.n:>7} {s.platform_state.n_pulses:>4} {t1:>9.3f} {t8:>9.3f} {tg:>7.3f} "
              f"{t8 / tg:>6.1f}x {1e9 * tg / pairs:>11.1f} {rel:>18.2e}")
