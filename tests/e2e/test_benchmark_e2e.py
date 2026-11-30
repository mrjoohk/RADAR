"""REQ-024 E2E (measurement only; the time limit is GATE-BLOCKED on Q-05/Q-06)."""
import json

import pytest

from radarsim.errors import ConfigError
from radarsim.runner import run_benchmark
from radarsim.scenarios import geom0_config


def test_benchmark_json_fields_complete(tmp_path):
    cfg = geom0_config("C", grid_cells=(6, 6), extra={"platform": {"n_pulses": 150}})
    path = run_benchmark(cfg, tmp_path / "bench", n_warmup=1, n_repeat=5)
    b = json.loads(path.read_text(encoding="utf-8"))
    for stage in ("config", "trajectory", "scene", "raw", "bp", "calibration", "products"):
        assert b["stages_median_s"][stage] >= 0 and len(b["stages_all_s"][stage]) == 5
        assert b["peak_host_mem_b"][stage] >= 0
    assert b["n_repeat"] == 5 and b["warmup"] is True and b["n_warmup"] == 1
    assert b["backend_used"] == "cpu" and b["valid"] is True
    hw = b["hardware"]
    for k in ("cpu_model", "cpu_cores", "ram_bytes", "gpu_model", "gpu_vram_mib", "gpu_driver", "numpy", "python"):
        assert k in hw
    assert "GATE-BLOCKED" in b["time_limit"]
    with pytest.raises(ConfigError) as ei:
        run_benchmark(cfg, tmp_path / "b2", n_repeat=4)
    assert ei.value.violated_rule == "min_repeat_5"
