"""BP (IF-05 form_slc) on CPU vs GPU: wall-clock, agreement and GPU run-to-run bit identity.

Scenes: GEOM0 L/C/X at the default grid, X with a 4x larger grid, X with the exact delay model and a
Taylor window. One GPU warmup call (CUDA context, NVRTC compile, cuFFT plans) is excluded; median of REPS.
Usage: python bench_bp_gpu.py [REPS]
"""
import statistics
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
import cupy as cp  # noqa: E402

from radarsim.imaging import form_slc  # noqa: E402
from radarsim.scenarios import geom0_config  # noqa: E402
from radarsim.testing import CPU, run_chain  # noqa: E402
from radarsim.types import BackendHandle  # noqa: E402

GPU = BackendHandle("gpu", cp)
REPS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
PTS = [{"id": f"p{i}", "kind": "point", "position_m": [x, y, 0.0], "sigma_m2": 1.0}
       for i, (x, y) in enumerate([(0.0, 0.0), (-3.0, 1.5), (4.0, -2.0)])]
SCENES = {
    "L default": dict(band="L", grid_cells=(12, 12)),
    "C default": dict(band="C", grid_cells=(20, 20)),
    "X default": dict(band="X", grid_cells=(20, 20)),
    "X large grid": dict(band="X", grid_cells=(80, 80)),
    "X exact+taylor": dict(band="X", grid_cells=(40, 40), az_window="taylor", range_window="taylor",
                           extra={"processing": {"delay_model": "exact"}}),
}


def timed(ch, backend):
    cp.cuda.Device().synchronize()
    t = time.perf_counter()
    img = form_slc(ch["echo"], ch["ps"], ch["vc"], backend)
    cp.cuda.Device().synchronize()
    return img, time.perf_counter() - t


if __name__ == "__main__":
    print(f"# GPU {cp.cuda.runtime.getDeviceProperties(0)['name'].decode()}, CuPy {cp.__version__}, "
          f"driver {cp.cuda.runtime.driverGetVersion()}; float64; reps {REPS} (median), 1 warmup excluded")
    print(f"{'scene':>15} {'K':>4} {'grid':>9} {'model':>11} {'cpu s':>7} {'gpu s':>7} {'speedup':>7} "
          f"{'ns/pix-pulse gpu':>16} {'rel err gpu vs cpu':>18} {'gpu runs identical':>18}")
    first = True
    for name, kw in SCENES.items():
        kw = dict(kw)
        band = kw.pop("band")
        ch = run_chain(geom0_config(band, targets=PTS, **kw), "echo")
        if first:
            timed(ch, GPU)
            first = False
        cpu = [timed(ch, CPU) for _ in range(REPS)]
        gpu = [timed(ch, GPU) for _ in range(REPS)]
        a, b = cpu[0][0], gpu[0][0]
        tc = statistics.median(r[1] for r in cpu)
        tg = statistics.median(r[1] for r in gpu)
        rel = np.linalg.norm(b.slc.astype(complex) - a.slc) / np.linalg.norm(a.slc.astype(complex))
        same = len({r[0].slc.tobytes() for r in gpu}) == 1
        K = ch["ps"].n_pulses
        ny, nx = a.slc.shape
        print(f"{name:>15} {K:>4} {f'{ny}x{nx}':>9} {a.processing_delay_model:>11} {tc:>7.3f} {tg:>7.3f} "
              f"{tc / tg:>6.1f}x {1e9 * tg / (K * ny * nx):>16.2f} {rel:>18.2e} {str(same):>18}")
