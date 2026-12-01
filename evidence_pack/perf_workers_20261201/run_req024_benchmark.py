"""REQ-024 acceptance run: run_benchmark (truth full chain, warmup 1 + 5 repeats) for workers 1, 2, 4, 8.

Scene: GEOM0 X, surface 120 m x 30 m at sigma0 -10 dB + one 10 m^2 point (45 140 scatterers), 128 pulses, noise on.
Run outputs go to a temporary directory; benchmark.json is copied to reports/performance/.
Per-stage times include tracemalloc profiling overhead (profile=true), which grows with threads.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from radarsim.runner import run_benchmark  # noqa: E402
from radarsim.scenarios import geom0_config  # noqa: E402

cfg = geom0_config("X", noise=True, grid_cells=(20, 20), seed=3,
                   targets=[{"id": "s", "kind": "surface", "polygon_m": [[-60, -15], [60, -15], [60, 15], [-60, 15]],
                             "sigma0_db": -10.0},
                            {"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 10.0}],
                   extra={"platform": {"n_pulses": 128}})
tmp = Path(tempfile.mkdtemp(prefix="radarsim_bench_"))
try:
    path = run_benchmark(cfg, tmp / "bench", n_warmup=1, n_repeat=5, options={"backend": "cpu"}, workers=(1, 2, 4, 8))
    dst = ROOT / "reports" / "performance"
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy(path, dst / "benchmark.json")
    b = json.loads(path.read_text(encoding="utf-8"))
finally:
    shutil.rmtree(tmp, ignore_errors=True)
cm = b["cost_model"]
print(f"N {cm['n_scatterers']}, K {cm['n_pulses']}, pairs {cm['pulse_scatterer_pairs']}; "
      f"raw bit-identical across workers {b['raw_bit_identical_across_workers']}; valid {b['valid']}; "
      f"peak within {b['memory_budget_gb']} GB {b['peak_host_mem_within_budget']}")
print(f"{'workers':>7} {'raw s':>7} {'bp s':>6} {'total s':>7} {'ns/pair':>8} {'ms/pulse':>8} {'speedup':>7} {'eff':>5} {'peak MB':>8}")
for w, r in b["by_workers"].items():
    s = r["stages_median_s"]
    c = cm["by_workers"][w]
    print(f"{w:>7} {s['raw']:>7.3f} {s['bp']:>6.3f} {sum(s.values()):>7.3f} {c['raw_ns_per_pair']:>8.1f} "
          f"{c['raw_ms_per_pulse']:>8.2f} {c['raw_speedup_vs_1']:>7.2f} {c['raw_scaling_efficiency']:>5.2f} "
          f"{r['peak_host_mem_total_b'] / 2**20:>8.0f}")
