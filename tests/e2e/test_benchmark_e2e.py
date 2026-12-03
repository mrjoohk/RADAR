"""REQ-024 E2E: benchmark.json fields, worker sweep, cost model, raw bit-identity across workers, time limit."""
import json
import math

import pytest

from radarsim.errors import ConfigError
from radarsim.runner import run_benchmark
from radarsim.scenarios import Q06_TIME_LIMIT_S, geom0_config, q06_reference_config


def test_benchmark_json_fields_complete(tmp_path):
    cfg = geom0_config("C", grid_cells=(6, 6), extra={"platform": {"n_pulses": 150}})
    path = run_benchmark(cfg, tmp_path / "bench", n_warmup=1, n_repeat=5, workers=(1, 8), time_limit_s=3600.0)
    b = json.loads(path.read_text(encoding="utf-8"))
    for stage in ("config", "trajectory", "scene", "raw", "bp", "calibration", "products"):
        assert b["stages_median_s"][stage] >= 0 and len(b["stages_all_s"][stage]) == 5
        assert b["peak_host_mem_b"][stage] >= 0
    assert b["n_repeat"] == 5 and b["warmup"] is True and b["n_warmup"] == 1
    assert b["backend_used"] == "cpu" and b["valid"] is True
    hw = b["hardware"]
    for k in ("cpu_model", "cpu_cores", "ram_bytes", "gpu_model", "gpu_vram_mib", "gpu_driver", "numpy", "python"):
        assert k in hw
    tl = b["time_limit"]
    assert tl["limit_s"] == 3600.0 and tl["within_limit"] is True
    assert 0 < tl["total_wall_median_s"] <= 3600.0 and len(b["total_wall_all_s"]) == 5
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


def test_benchmark_time_limit_violation_and_unprofiled_memory(tmp_path):
    """Given a time limit below the measured wall time and profiling off, When run_benchmark runs,
    Then within_limit is False and the memory check falls back to the process peak working set."""
    cfg = geom0_config("C", grid_cells=(6, 6), extra={"platform": {"n_pulses": 150}})
    path = run_benchmark(cfg, tmp_path / "bench", n_repeat=5, options={"profile": False}, time_limit_s=1e-6)
    b = json.loads(path.read_text(encoding="utf-8"))
    assert b["time_limit"]["within_limit"] is False and b["time_limit"]["limit_s"] == 1e-6
    assert b["time_limit"]["total_wall_median_s"] > 1e-6
    assert b["stages_median_s"] == {} and b["peak_process_rss_b"] > 0
    assert b["peak_host_mem_within_budget"] is (b["peak_process_rss_b"] <= 8 * 2 ** 30)
    b0 = json.loads(run_benchmark(cfg, tmp_path / "b0", n_repeat=5).read_text(encoding="utf-8"))
    assert b0["time_limit"] == {"limit_s": None, "within_limit": None,
                                "total_wall_median_s": b0["time_limit"]["total_wall_median_s"]}


def test_q06_reference_scene_geometry():
    """Q-06 reference scene: X GEOM0 400 m x 400 m surface, cell 0.35 x 2.26 m, density 10, noise on."""
    from radarsim.config import validate_config
    vc = validate_config(q06_reference_config())
    d = vc.derived
    assert vc["radar.f_c_hz"] == 9.65e9 and vc["noise.enable"] is True and vc["run.mode"] == "truth"
    assert d.n_pulses == 1350 and abs(d.ground_res_unit_m - 0.3533) < 1e-3 and abs(d.az_res_unit_m - 2.2573) < 1e-3
    assert math.ceil(10 * 400.0 * 400.0 / d.resolution_cell_area_m2) == 2006178  # sample_surface: ceil(density*A/cell)
    assert vc["processing.workers"] == 8 and vc["run.backend"] == "cpu"
    assert validate_config(q06_reference_config("gpu"))["run.backend"] == "gpu"
    assert Q06_TIME_LIMIT_S == {"cpu": 1800.0, "gpu": 30.0}
