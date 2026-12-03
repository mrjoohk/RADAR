"""Q-06 trade-off sweep: scene size, azimuth resolution, band and scatterer density vs full-chain time and memory.

Each case runs in a fresh subprocess (peak working set is per process). Chain in memory, no product files:
config -> trajectory -> scene -> raw (truth, impulse_fft, noise on) -> BP. One tiny warmup chain runs first in
the same process (CUDA context, NVRTC compile, cuFFT plans, lru caches) and is excluded from the times.
CPU = processing.workers 8 (Q-05 reference: 8 cores); BP on CPU is single-threaded NumPy.

Usage: python sweep.py [cpu|gpu|both] > sweep.jsonl      (one JSON object per case)
       python sweep.py --case '<json>'                     (internal)
"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

BASE = {"band": "X", "side_m": 100.0, "ap": 0.25, "density": 10}
AXES = {
    "side_m": [50.0, 100.0, 200.0, 400.0],
    "ap": [0.125, 0.25, 0.5, 1.0],
    "band": ["L", "C", "X"],
    "density": [10, 20, 40],
}


def cases():
    seen = set()
    for axis, values in AXES.items():
        for v in values:
            c = dict(BASE, **{axis: v})
            key = tuple(sorted(c.items()))
            if key in seen:
                continue
            seen.add(key)
            yield axis, c


def config(c, backend):
    from radarsim.scenarios import geom0_config, resolution_units
    _slant, ground, az = resolution_units(c["band"], c["ap"])
    h = c["side_m"] / 2
    surface = [{"id": "s", "kind": "surface", "polygon_m": [[-h, -h], [h, -h], [h, h], [-h, h]],
                "sigma0_db": -10.0, "density": int(c["density"])}]
    return geom0_config(c["band"], targets=surface, aperture_fraction=c["ap"], noise=True, seed=7,
                        grid_cells=(c["side_m"] / ground, c["side_m"] / az), products=("raw", "slc"),
                        extra={"run": {"backend": backend}, "processing": {"workers": 8}})


def chain(cfg, backend):
    import numpy as np
    from radarsim.config import validate_config
    from radarsim.errors import RunLog
    from radarsim.imaging import form_slc
    from radarsim.runner.core import make_rng_streams
    from radarsim.scene import build_scene
    from radarsim.signal import synthesize_echo
    from radarsim.trajectory import build_platform_state

    def sync():
        if backend.kind == "gpu":
            backend.xp.cuda.Device().synchronize()

    t = {}
    log = RunLog()
    t0 = time.perf_counter()
    vc = validate_config(cfg)
    rs, rn = make_rng_streams(vc["run.seed"])
    ps = build_platform_state(vc, None)
    sc = build_scene(vc, rs, log)
    t["setup_s"] = time.perf_counter() - t0
    sync()
    t0 = time.perf_counter()
    echo = synthesize_echo(vc, ps, sc, rn, backend, None, log)
    sync()
    t["raw_s"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    slc = form_slc(echo, ps, vc, backend, None, log)
    sync()
    t["bp_s"] = time.perf_counter() - t0
    d = vc.derived
    n_pix = int(slc.slc.size)
    info = {"N": int(sc.n), "K": int(ps.n_pulses), "n_fast": int(d.n_fast), "n_pix": n_pix,
            "grid": list(slc.slc.shape), "gated_pairs": int(echo.stats.n_gated_pairs),
            "outside_pairs": int(echo.stats.n_outside_window),
            "ground_res_unit_m": d.ground_res_unit_m, "az_res_unit_m": d.az_res_unit_m,
            "raw_bytes": int(echo.data.nbytes), "bp_backend": slc.bp_backend,
            "finite": bool(np.isfinite(slc.slc).all())}
    return t, info


def _peak_rss():
    """Peak working set of this process (Windows; ru_maxrss elsewhere)."""
    if sys.platform != "win32":
        import resource
        return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
    import ctypes
    from ctypes import wintypes

    class PMC(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    get = ctypes.WinDLL("psapi").GetProcessMemoryInfo
    get.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    get.restype = wintypes.BOOL
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    if not get(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        raise OSError("GetProcessMemoryInfo failed")
    return int(pmc.PeakWorkingSetSize)


def run_case(c, kind):
    import numpy as np
    from radarsim.types import BackendHandle
    if kind == "gpu":
        import cupy as cp
        backend = BackendHandle("gpu", cp)
    else:
        backend = BackendHandle("cpu", np)
    chain(config(dict(BASE, side_m=20.0), kind), backend)  # warmup, excluded
    if kind == "gpu":
        cp.get_default_memory_pool().free_all_blocks()
    t, info = chain(config(c, kind), backend)
    out = {"backend": kind, **c, **t, "total_s": t["setup_s"] + t["raw_s"] + t["bp_s"], **info,
           "peak_ws_b": _peak_rss()}
    if kind == "gpu":
        out["gpu_pool_b"] = int(cp.get_default_memory_pool().total_bytes())
    return out


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--case":
        spec = json.loads(sys.argv[2])
        print(json.dumps(run_case(spec["case"], spec["backend"])))
        sys.exit(0)
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    kinds = ["cpu", "gpu"] if which == "both" else [which]
    for kind in kinds:
        for axis, c in cases():
            p = subprocess.run([sys.executable, __file__, "--case", json.dumps({"case": c, "backend": kind})],
                               capture_output=True, text=True)
            if p.returncode != 0:
                print(json.dumps({"backend": kind, "axis": axis, **c, "error": p.stderr.strip()[-400:]}), flush=True)
                continue
            r = json.loads(p.stdout.strip().splitlines()[-1])
            r["axis"] = axis
            print(json.dumps(r), flush=True)
