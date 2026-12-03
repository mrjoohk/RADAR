"""In-process raw slowdown check: X 100 m Q-06 sweep scene, raw synthesis only, processing.workers N.
Usage: python drift_check.py WORKERS [REPEATS]   (one process; run with REPEATS 1 several times for fresh processes)"""
import sys, time, gc
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "evidence_pack" / "q06_tradeoff_20261202"))
import numpy as np
from sweep import config
from radarsim.config import validate_config
from radarsim.errors import RunLog
from radarsim.runner.core import make_rng_streams, _peak_rss
from radarsim.scene import build_scene
from radarsim.signal import synthesize_echo
from radarsim.trajectory import build_platform_state
from radarsim.types import BackendHandle
CPU = BackendHandle("cpu", np)
cfg = config({"band":"X","side_m":100.0,"ap":0.25,"density":10}, "cpu")
cfg["processing"]["workers"] = int(sys.argv[1])
vc = validate_config(cfg); ps = build_platform_state(vc, None)
out = []
for rep in range(int(sys.argv[2]) if len(sys.argv) > 2 else 6):
    rs, rn = make_rng_streams(vc["run.seed"]); sc = build_scene(vc, rs, RunLog())
    t = time.perf_counter(); e = synthesize_echo(vc, ps, sc, rn, CPU, None, RunLog()); out.append(round(time.perf_counter() - t, 2))
    del e, sc; gc.collect()
print("workers", sys.argv[1], out, "peak GiB", round(_peak_rss() / 2**30, 2))
