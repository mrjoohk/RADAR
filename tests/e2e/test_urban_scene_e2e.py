"""REQ-036 E2E: urban reference scene URBAN0 on the CPU and the GPU (equivalence, memory, warnings, metrics).

The CPU run takes more than an hour. RADAR_URBAN0_WORK = folder of a finished run_raytracing_benchmark (its work_dir, with
p1_raytracing_urban0.json beside the run folders) makes the test judge that run instead of repeating it; the caller is
responsible for the run being of the current code."""
import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import ROOT, gpu_or_skip, record, scene_of  # noqa: E402

from radarsim.runner import run_raytracing_benchmark, run_scenario  # noqa: E402
from radarsim.scenarios import urban0_config  # noqa: E402

pytestmark = pytest.mark.slow
METRICS = {"metrics": ["shadow", "double_bounce"]}
ALLOWED = {"WORKERS_CAPPED", "MESH_FACE_GRAZING"}
FINE_BLOCK_DEG = 0.2            # the pulse update of URBAN0 needs about 70 million rows (more than 8 GB)


def _sha(d):
    return json.loads((d / "metadata.json").read_text(encoding="utf-8"))["products"]["slc"]["sha256"]


def _metrics(d):
    return json.loads(next(Path(d).rglob("metrics.json")).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def bench(tmp_path_factory):
    """URBAN0 on both backends; the JSON record goes to reports/performance."""
    gpu_or_skip()
    if os.environ.get("RADAR_URBAN0_WORK"):
        work = Path(os.environ["RADAR_URBAN0_WORK"])
        return json.loads((work / "p1_raytracing_urban0.json").read_text(encoding="utf-8")), work
    work = tmp_path_factory.mktemp("u")
    path = run_raytracing_benchmark(urban0_config(), ROOT / "reports" / "performance", ("cpu", "gpu"), FINE_BLOCK_DEG,
                                    work, {"evaluate": True, "eval_spec": METRICS})
    shutil.rmtree(work / "gpu_reference", ignore_errors=True)
    return json.loads(path.read_text(encoding="utf-8")), work


def test_urban_scene_cpu_gpu_performance_and_metrics(bench, tmp_path):
    """REQ-036: allowed warnings only, every field recorded, at most 8 GB host memory, SLC within 1e-4 of each other,
    repeatable GPU run, and the line metrics of the front row within half a ground cell."""
    from radarsim.config import validate_config
    from radarsim.raytracing import Intersector, compute_visibility, plan_blocks
    from radarsim.testing import CPU, backend_handle
    from radarsim.trajectory import build_platform_state
    data, work = bench
    cpu, gpu = data["backends"]["cpu"], data["backends"]["gpu"]
    for b, e in (("cpu", cpu), ("gpu", gpu)):
        assert e["backend_used"] == b
        assert {w[0] for w in e["warnings"]} <= ALLOWED, e["warnings"]
        assert e["hardware"]["cpu_model"] and e["hardware"]["gpu_model"] and e["bvh_build_s"] > 0
        assert set(e["stage_s"]) == {"scene", "visibility", "paths", "raw", "bp", "total"}
        assert set(e["rays_by_order"]) == {"1", "2", "3"} and sum(e["n_equivalents"].values()) > 0
        assert 0 < e["peak_host_mem_b"] <= 8 * 2 ** 30
    assert gpu["peak_device_mem_b"] > 0 and data["block_vs_reference"]["diff_energy_db"] < 0
    a, b = (np.load(work / k / "slc.npy", mmap_mode="r") for k in ("cpu", "gpu"))
    rel = float(np.sqrt(sum(np.sum(np.abs(np.asarray(p, complex) - q) ** 2) for p, q in zip(b, a))
                        / sum(np.sum(np.abs(np.asarray(q, complex)) ** 2) for q in a)))
    n_cpu, n_gpu = (sum(e["n_equivalents"].values()) for e in (cpu, gpu))
    assert rel <= 1e-4
    assert abs(n_cpu - n_gpu) <= 1e-4 * n_cpu
    vc = validate_config(urban0_config())
    sc, mesh = scene_of(urban0_config())
    plan = plan_blocks(build_platform_state(vc, None), np.zeros(3), "block", vc.derived.raytracing_block_deg)
    bits = [compute_visibility(sc, mesh, Intersector(mesh, h), plan, True)[0].unpack() for h in (CPU, backend_handle("gpu"))]
    differ = float(np.mean(bits[0] != bits[1]))
    assert differ <= 1e-4
    r = run_scenario(urban0_config(products=("slc",)), output_dir=tmp_path / "again",
                     options={"backend": "gpu", "gpu_fallback": "forbid"})
    assert _sha(Path(r.bundle.output_dir)) == _sha(work / "gpu")
    m = _metrics(work / "gpu")
    seen = {q["target"] for k in ("shadow", "double_bounce") for q in m[k]} | {q["target"] for q in m["skipped"]}
    assert seen == {f"b{i}{j}" for i in range(3) for j in range(3)}
    line = {q["target"]: q for q in m["double_bounce"]}
    for t in ("b02", "b12", "b22"):
        assert abs(line[t]["measured_line_m"] - line[t]["predicted_line_m"]) <= 0.5 * vc.derived.ground_res_unit_m, line[t]
    record("urban0", "equivalence", {"slc_relative_error": rel, "n_equivalents": [n_cpu, n_gpu],
                                     "visibility_difference": differ, "metrics": m,
                                     "block_vs_reference": data["block_vs_reference"]})


def test_back_row_shadow_without_multibounce(tmp_path):
    """REQ-036 (Q-37): in the max_order 1 run of URBAN0 the far shadow edges of the back row are within one ground cell.
    At max_order 3 the range sidelobes of the coherent wall-ground lines fill those shadows."""
    gpu_or_skip()
    run_scenario(urban0_config(raytracing={"max_order": 1}), output_dir=tmp_path / "o1",
                 options={"backend": "gpu", "evaluate": True, "eval_spec": METRICS})
    m = _metrics(tmp_path / "o1")
    _check_back_row(m)
    record("urban0", "shadow_max_order_1", m["shadow"])


def _check_back_row(m):
    sh = {q["target"]: q for q in m["shadow"]}
    for t in ("b00", "b10", "b20"):
        far = sh[t]["measured_dark_m"][0]
        assert far is not None and abs(far - sh[t]["predicted_dark_m"][0]) <= 0.3533, sh[t]
