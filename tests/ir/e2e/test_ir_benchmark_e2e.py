"""UF-11-06 benchmark.json (IR:REQ-019 measurement contract; limits pend Q-06)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import small_run_config  # noqa: E402

from irsim.runner.run import run_benchmark


def test_benchmark_json_fields_and_null_verdict(tmp_path):
    cfg = small_run_config(tmp_path, n_frames=1, nx=32, ny=32)
    p = run_benchmark(cfg, tmp_path / "bench", n_warmup=0, n_repeat=2, device_probe=lambda: False)
    doc = json.loads(p.read_text(encoding="utf-8"))
    assert doc["pass"] is None and doc["limits"] is None and doc["n_repeat"] == 2
    assert {"prepare", "render", "radiometry", "sensor", "write", "total"} <= set(doc["stages"])
    assert all(v >= 0 for v in doc["stages"].values()) and doc["total_s"] == doc["stages"]["total"]
    assert doc["peak_rss_bytes"] is None or doc["peak_rss_bytes"] > 0
    p2 = run_benchmark(cfg, tmp_path / "bench2", n_warmup=0, n_repeat=1, limits={"total": 1e9},
                       device_probe=lambda: False)
    assert json.loads(p2.read_text(encoding="utf-8"))["pass"] is True
