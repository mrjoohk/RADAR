"""Gate 1 runtime smoke (post-implementation re-validation): run_scenario end to end on GEOM0 X band with one
point target, truth mode, evaluation on. Runs the CPU backend and, when a CuPy device is present, the GPU backend
with gpu_fallback=forbid. Usage: python runtime_smoke.py <out_dir>"""
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from radarsim.runner import probe_gpu, run_scenario  # noqa: E402
from radarsim.scenarios import geom0_config  # noqa: E402

backends = ["cpu"] + (["gpu"] if probe_gpu() else [])
print("runtime smoke: GEOM0 X-band, 1 point target (10 m^2), truth mode, impulse_fft defaults, evaluate on")
print("python", sys.version.split()[0], "numpy", np.__version__, "| backends", backends)
ok = True
for be in backends:
    cfg = geom0_config("X", targets=[{"id": "p0", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 10.0}])
    cfg["run"]["backend"] = be
    with tempfile.TemporaryDirectory() as td:
        t0 = time.perf_counter()
        r = run_scenario(cfg, output_dir=Path(td) / "out",
                         options={"evaluate": True, "gpu_fallback": "forbid" if be == "gpu" else "allow"})
        dt = time.perf_counter() - t0
        f = r.bundle.file("slc")
        p = Path(f.path)
        slc = np.load(p) if p.suffix == ".npy" else np.fromfile(p, dtype=f.dtype).reshape(tuple(f.shape))
        peak = np.unravel_index(int(np.argmax(np.abs(slc))), slc.shape)
        fin = bool(np.isfinite(np.abs(np.asarray(slc))).all())
        names = [(x.name, tuple(x.shape), str(x.dtype)) for x in r.bundle.files]
        m = json.loads(Path(r.metrics_path).read_text(encoding="utf-8")) if r.metrics_path else {}
        good = (r.backend_used == be and not r.warnings and fin and len(names) == 5
                and abs(peak[0] - (slc.shape[0] - 1) / 2) <= 1 and abs(peak[1] - (slc.shape[1] - 1) / 2) <= 1)
        ok &= good
        print(f"[{be}] backend_used {r.backend_used} | warnings {r.warnings}")
        print(f"[{be}] files {names}")
        print(f"[{be}] slc peak index {peak} of {slc.shape} finite {fin}; metrics keys {sorted(m)}")
        print(f"[{be}] elapsed {dt:.1f} s -> {'PASS' if good else 'FAIL'}")
        del slc
print("runtime smoke:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
