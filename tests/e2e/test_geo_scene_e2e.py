"""REQ-041 / REQ-042 E2E: GEOREG0 (real DEM and OSM buildings) -> scene -> raw -> SLC -> truth maps -> truth consistency,
on the CPU and the GPU.

The CPU run of GEOREG0 takes hours. RADAR_GEOREG0_WORK = folder of a finished run_raytracing_benchmark (its work_dir, with
p1_geo_georeg0.json beside the run folders) makes the tests judge that run instead of repeating it; the caller is
responsible for the run being of the current code."""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import ROOT, gpu_or_skip  # noqa: E402
from p14_support import georeg0_config, record  # noqa: E402

from radarsim.runner import run_raytracing_benchmark, run_scenario  # noqa: E402
from radarsim.runner.raytracing_benchmark import GEO_RESULT_NAME  # noqa: E402

pytestmark = pytest.mark.slow
ALLOWED = {"WORKERS_CAPPED", "MESH_FACE_GRAZING"}
TC = {"metrics": ["truth_consistency"]}
TRUTH = ("truth_terrain_height_m", "truth_building", "truth_shadow", "truth_layover", "truth_material")


def _md(d):
    return json.loads((Path(d) / "metadata.json").read_text(encoding="utf-8"))


def _metrics(d):
    return json.loads(next(Path(d).rglob("metrics.json")).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def bench(tmp_path_factory):
    """GEOREG0 (max_order 1, Q-46) on both backends; the JSON record goes to reports/performance."""
    gpu_or_skip()
    if os.environ.get("RADAR_GEOREG0_WORK"):
        work = Path(os.environ["RADAR_GEOREG0_WORK"])
        return json.loads((work / GEO_RESULT_NAME).read_text(encoding="utf-8")), work
    work = tmp_path_factory.mktemp("g")
    path = run_raytracing_benchmark(georeg0_config(), ROOT / "reports" / "performance", ("cpu", "gpu"), None, work,
                                    {"evaluate": True, "eval_spec": TC}, record_name=GEO_RESULT_NAME, geo_fields=True)
    return json.loads(path.read_text(encoding="utf-8")), work


def test_georeg0_cpu_run_writes_maps_and_scene(bench):
    """REQ-041: the CPU run ends with allowed warnings only, at most 1e7 scene sub-scatterers, the five truth maps and
    metadata.scene_geo."""
    data, work = bench
    cpu = data["backends"]["cpu"]
    assert {w[0] for w in cpu["warnings"]} <= ALLOWED, cpu["warnings"]
    assert 0 < cpu["n_subscatterers"] <= 10 ** 7 and cpu["n_buildings"] == 88
    md = _md(work / "cpu")
    assert set(TRUTH) <= set(md["products"]) and len(md["scene_geo"]["buildings"]) == 89


def test_georeg0_cpu_gpu_record_and_equivalence(bench, tmp_path):
    """REQ-042: both runs with allowed warnings, every field recorded, at most 8 GB host memory; SLC within 1e-4 of each
    other, a repeated GPU run with the same SLC sha256, the five truth maps bit identical on both backends."""
    data, work = bench
    for b in ("cpu", "gpu"):
        e = data["backends"][b]
        assert e["backend_used"] == b and {w[0] for w in e["warnings"]} <= ALLOWED, e["warnings"]
        assert e["hardware"]["cpu_model"] and set(e["geo_s"]) == {"read", "terrain", "buildings"}
        assert e["truth_maps_s"] > 0 and e["n_triangles"] > 0 and sum(e["n_equivalents"].values()) == 0  # max_order 1
        assert set(e["stage_s"]) >= {"scene", "visibility", "paths", "raw", "bp", "total", "geo"}
        assert 0 < e["peak_host_mem_b"] <= 8 * 2 ** 30
    assert data["backends"]["gpu"]["peak_device_mem_b"] > 0
    a, b = (np.load(work / k / "slc.npy", mmap_mode="r") for k in ("cpu", "gpu"))
    rel = float(np.sqrt(sum(np.sum(np.abs(np.asarray(p, complex) - q) ** 2) for p, q in zip(b, a))
                        / sum(np.sum(np.abs(np.asarray(q, complex)) ** 2) for q in a)))
    assert rel <= 1e-4
    mc, mg = _md(work / "cpu"), _md(work / "gpu")
    assert all(mc["products"][k]["sha256"] == mg["products"][k]["sha256"] for k in TRUTH)
    r = run_scenario(georeg0_config(products=("slc",)), output_dir=tmp_path / "again",
                     options={"backend": "gpu", "gpu_fallback": "forbid"})
    assert _md(r.bundle.output_dir)["products"]["slc"]["sha256"] == mg["products"]["slc"]["sha256"]
    record("georeg0", "equivalence", {"slc_relative_error": rel, "truth_maps_identical": True})


def test_georeg0_shadow_depth(bench):
    """REQ-041: in the CPU run the shadow pixels are at least 10 dB darker than the ground pixels and each set has at
    least 1e3 pixels."""
    data, work = bench
    tc = _metrics(work / "cpu")["truth_consistency"]
    assert tc["n_shadow_pixels"] >= 1000 and tc["n_ground_pixels"] >= 1000, tc
    assert tc["depth_db"] >= 10.0, tc
    record("georeg0", "truth_consistency", {b: _metrics(work / b)["truth_consistency"] for b in ("cpu", "gpu")})


def test_georeg0_shadow_off_control(bench, tmp_path):
    """REQ-041: with raytracing.shadow = false the same shadow pixels are within 3 dB of the ground (GPU run, compared
    with the GPU run of the bench). The pixels, sidelobe guard included (2026-12-16), are those of the shadow-on run:
    the control image is judged with the leakage of the shadow-on image."""
    from radarsim.config import validate_config
    from radarsim.evaluation.truth_eval import measure_truth_consistency
    gpu_or_skip()
    data, work = bench
    on = _metrics(work / "gpu")["truth_consistency"]
    cfg = georeg0_config(shadow=False, products=("slc", "beta0_db", "truth_maps"))
    r = run_scenario(cfg, output_dir=tmp_path / "noshadow", options={"backend": "gpu", "gpu_fallback": "forbid",
                                                                     "evaluate": True, "eval_spec": TC})
    vc, md = validate_config(cfg), _md(r.bundle.output_dir)
    g = md["imaging"]["grid"]
    x = g["origin_m"][0] + np.arange(g["size"][0]) * g["spacing_m"][0]
    y = g["origin_m"][1] + np.arange(g["size"][1]) * g["spacing_m"][1]
    win = tuple({"kind": vc[f"processing.{w}.kind"], "nbar": vc[f"processing.{w}.nbar"],
                 "sll_db": vc[f"processing.{w}.sll_db"]} for w in ("range_window", "az_window"))
    maps = [np.load(Path(r.bundle.output_dir) / f"{k}.npy") for k in ("truth_shadow", "truth_layover", "truth_material",
                                                                        "truth_building")]
    off = measure_truth_consistency(np.load(Path(r.bundle.output_dir) / "beta0_db.npy"), *maps, x, y,
                                    vc.derived.ground_res_unit_m, vc.derived.az_res_unit_m,
                                    md["truth_maps"]["track_dir"][:2], windows=win,
                                    leakage_beta0_db=np.load(work / "gpu" / "beta0_db.npy"))
    assert off["n_shadow_pixels"] == on["n_shadow_pixels"] and abs(off["depth_db"]) <= 3.0, off
    record("georeg0", "truth_consistency_shadow_off", {"shadow_on_gpu": on, "shadow_off_gpu": off,
                                                       "shadow_off_gpu_own_pixels": _metrics(r.bundle.output_dir)
                                                       .get("truth_consistency")})
