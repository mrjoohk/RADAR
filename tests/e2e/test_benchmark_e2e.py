"""REQ-024 E2E: benchmark.json fields, worker sweep, cost model, raw bit-identity across workers."""
import json

import pytest

from radarsim.errors import ConfigError
from radarsim.runner import run_benchmark
from radarsim.scenarios import geom0_config


def test_benchmark_json_fields_complete(tmp_path):
    cfg = geom0_config("C", grid_cells=(6, 6), extra={"platform": {"n_pulses": 150}})
    path = run_benchmark(cfg, tmp_path / "bench", n_warmup=1, n_repeat=5, workers=(1, 8))
    b = json.loads(path.read_text(encoding="utf-8"))
    for stage in ("config", "trajectory", "scene", "raw", "bp", "calibration", "products"):
        assert b["stages_median_s"][stage] >= 0 and len(b["stages_all_s"][stage]) == 5
        assert b["peak_host_mem_b"][stage] >= 0
    assert b["n_repeat"] == 5 and b["warmup"] is True and b["n_warmup"] == 1
    assert b["backend_used"] == "cpu" and b["valid"] is True
    hw = b["hardware"]
    for k in ("cpu_model", "cpu_cores", "ram_bytes", "gpu_model", "gpu_vram_mib", "gpu_driver", "numpy", "python"):
        assert k in hw
    assert "Q-06" in b["time_limit"]
    assert b["workers"] == [1, 8] and b["raw_bit_identical_across_workers"] is True
    for w in ("1", "8"):
        r = b["by_workers"][w]
        assert r["workers_used"] == int(w) and len(r["raw_sha256"]) == 1 and r["valid"] is True
        assert len(r["stages_all_s"]["raw"]) == 5 and r["peak_host_mem_total_b"] > 0
        c = b["cost_model"]["by_workers"][w]
        assert c["raw_ns_per_pair"] > 0 and c["raw_ms_per_pulse"] > 0 and c["raw_scaling_efficiency"] > 0
    assert b["cost_model"]["by_workers"]["1"]["raw_speedup_vs_1"] == 1.0
    assert b["cost_model"]["pulse_scatterer_pairs"] == 150 * b["cost_model"]["n_scatterers"] > 0
    assert b["memory_budget_gb"] == 8.0 and b["peak_host_mem_within_budget"] is True
    with pytest.raises(ConfigError) as ei:
        run_benchmark(cfg, tmp_path / "b2", n_repeat=4)
    assert ei.value.violated_rule == "min_repeat_5"
