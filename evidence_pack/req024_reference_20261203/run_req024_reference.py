"""REQ-024 time-limit acceptance on the Q-06 reference scene.

run_benchmark(q06_reference_config(backend)): truth full chain via run_scenario (products written),
warmup 1 + 5 repeats, per-stage memory profiling off (tracemalloc would slow the timed runs), median
wall time judged against Q06_TIME_LIMIT_S[backend] (CPU 8 workers 1800 s, GPU 30 s). The memory check uses
the process peak working set. GPU runs forbid the CPU fallback, so a missing GPU fails instead of passing.
Run outputs go to a temporary directory; the JSON is copied to reports/performance/req024_reference_<backend>.json.

Usage: python run_req024_reference.py cpu|gpu      (CPU takes about 2.5 hours)
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from radarsim.runner import run_benchmark  # noqa: E402
from radarsim.scenarios import Q06_TIME_LIMIT_S, q06_reference_config  # noqa: E402

backend = sys.argv[1] if len(sys.argv) > 1 else "cpu"
if backend not in Q06_TIME_LIMIT_S:
    sys.exit(f"backend must be one of {sorted(Q06_TIME_LIMIT_S)}")
opts = {"backend": backend, "profile": False}
if backend == "gpu":
    opts["gpu_fallback"] = "forbid"
tmp = Path(tempfile.mkdtemp(prefix=f"radarsim_req024_{backend}_"))
try:
    path = run_benchmark(q06_reference_config(backend), tmp / "bench", n_warmup=1, n_repeat=5, options=opts,
                         time_limit_s=Q06_TIME_LIMIT_S[backend])
    dst = ROOT / "reports" / "performance"
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy(path, dst / f"req024_reference_{backend}.json")
    b = json.loads(path.read_text(encoding="utf-8"))
finally:
    shutil.rmtree(tmp, ignore_errors=True)
cm, tl = b["cost_model"], b["time_limit"]
print(f"backend_used {b['backend_used']}; workers {b['workers']}; N {cm['n_scatterers']}, K {cm['n_pulses']}; "
      f"valid {b['valid']}")
print("wall per run s: " + ", ".join(f"{t:.1f}" for t in b["total_wall_all_s"]))
print(f"median {tl['total_wall_median_s']:.1f} s, limit {tl['limit_s']:.0f} s, within {tl['within_limit']}")
print(f"peak process working set {b['peak_process_rss_b'] / 2**30:.2f} GiB, within {b['memory_budget_gb']} GB "
      f"{b['peak_host_mem_within_budget']}")
ok = b["valid"] and b["backend_used"] == backend and tl["within_limit"] and b["peak_host_mem_within_budget"]
print("REQ-024 time-limit acceptance:", "PASS" if ok else "FAIL")
