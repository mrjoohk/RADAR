"""REQ-048 / REQ-049 E2E: GEOREG0 with WorldCover land cover and ETH canopy height -> scene (volume rows) -> raw -> SLC
-> seven truth maps -> vegetation consistency, on the CPU and the GPU (UF-11-08, UF-11-09, UF-03-27, UF-12-05, UF-08-42,
UF-09-08).

RADAR_GEOREG0_LC_WORK = folder of a finished run (its work_dir, with p1_volume_georeg0.json beside the run folders)
makes the tests judge that run instead of repeating it; the caller is responsible for the run being of the current
code."""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import ROOT, gpu_or_skip  # noqa: E402
from p15_support import area_shares, georeg0_land_cover_config, record, vegetation_share_vs_lookup  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.runner import run_raytracing_benchmark, run_scenario  # noqa: E402
from radarsim.runner.raytracing_benchmark import VOLUME_RESULT_NAME  # noqa: E402

pytestmark = pytest.mark.slow
ALLOWED = {"WORKERS_CAPPED", "MESH_FACE_GRAZING"}
SPEC = {"metrics": ["truth_consistency", "vegetation_consistency"]}
TRUTH7 = ("truth_terrain_height_m", "truth_building", "truth_shadow", "truth_layover", "truth_material",
          "truth_canopy_height_m", "truth_land_cover_code")
VOLUME_CODES = (10, 20, 30, 40)


def _md(d):
    return json.loads((Path(d) / "metadata.json").read_text(encoding="utf-8"))


def _metrics(d):
    return json.loads(next(Path(d).rglob("metrics.json")).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def bench(tmp_path_factory):
    """REQ-048 config on both backends (separate processes); the JSON record goes to reports/performance."""
    gpu_or_skip()
    if os.environ.get("RADAR_GEOREG0_LC_WORK"):
        work = Path(os.environ["RADAR_GEOREG0_LC_WORK"])
        return json.loads((work / VOLUME_RESULT_NAME).read_text(encoding="utf-8")), work
    work = tmp_path_factory.mktemp("glc")
    path = run_raytracing_benchmark(georeg0_land_cover_config(), ROOT / "reports" / "performance", ("cpu", "gpu"), None,
                                    work, {"evaluate": True, "eval_spec": SPEC}, record_name=VOLUME_RESULT_NAME,
                                    geo_fields=True)
    return json.loads(path.read_text(encoding="utf-8")), work


def test_georeg0_land_cover_run_maps_and_vegetation_consistency(bench):
    """REQ-048: the CPU run ends with allowed warnings only, at most 1e7 scene sub-scatterers (volume included), seven
    truth maps and metadata.scene_geo.land_cover; among the {1, 4, 5} pixels whose terrain point is inside the region,
    the share of 4 is within 2 %p of the volume share of an independent land-cover lookup at the same points (Q-55);
    vegetation sigma0 within 1 dB of the prediction over >= 1e3 pixels."""
    data, work = bench
    cpu = data["backends"]["cpu"]
    assert {w[0] for w in cpu["warnings"]} <= ALLOWED, cpu["warnings"]
    assert 0 < cpu["n_subscatterers"] + cpu["n_volume_subscatterers"] <= 10 ** 7
    md = _md(work / "cpu")
    assert set(TRUTH7) <= set(md["products"]) and md["scene_geo"]["land_cover"]["class_pixels"]
    mat = np.load(work / "cpu" / "truth_material.npy")
    code = np.load(work / "cpu" / "truth_land_cover_code.npy")
    h = np.load(work / "cpu" / "truth_canopy_height_m.npy")
    assert np.all(np.isin(code[mat == 4], VOLUME_CODES)) and np.all(h[mat == 4] > 0) and np.all(h[mat == 1] == 0)
    assert not np.any(mat == 5)                                  # no water class in GEOREG0
    cfg = georeg0_land_cover_config()
    share = vegetation_share_vs_lookup(work / "cpu", cfg)
    gs = validate_config(cfg).derived.geo_scene
    area = area_shares(gs, gs.frame)                             # for the record: ground set differs (roofs, walls)
    ve = _metrics(work / "cpu")["vegetation_consistency"]
    record("georeg0", "land_cover_run", {"vegetation_share": share, "class_area_shares": area,
                                         "vegetation_area_share": float(sum(v for k, v in area.items()
                                                                            if k in VOLUME_CODES)),
                                         "vegetation_consistency": ve, "n_subscatterers": cpu["n_subscatterers"],
                                         "n_volume_subscatterers": cpu["n_volume_subscatterers"]})
    assert share["n_pixels"] >= 10 ** 5 and abs(share["share_truth_map"] - share["share_lookup"]) <= 0.02, share
    assert ve["n_pixels"] >= 1000 and abs(ve["diff_db"]) <= 1.0, ve


def test_georeg0_land_cover_cpu_gpu_record_and_equivalence(bench, tmp_path):
    """REQ-049: both runs with allowed warnings and every record field, at most 8 GB host memory; SLC within 1e-4, a
    repeated GPU run with the same SLC sha256, the seven truth maps bit identical on both backends."""
    data, work = bench
    for b in ("cpu", "gpu"):
        e = data["backends"][b]
        assert e["backend_used"] == b and {w[0] for w in e["warnings"]} <= ALLOWED, e["warnings"]
        assert e["hardware"]["cpu_model"] and set(e["geo_s"]) == {"read", "terrain", "buildings", "land_cover"}
        assert set(e["stage_s"]) >= {"geo", "land_cover", "scene", "volume", "visibility", "raw", "bp", "total"}
        assert e["truth_maps_s"] > 0 and e["n_volume_subscatterers"] > 0 and e["n_water_subscatterers"] == 0
        assert 0 < e["peak_host_mem_b"] <= 8 * 2 ** 30
    assert data["backends"]["gpu"]["peak_device_mem_b"] > 0
    a, b = (np.load(work / k / "slc.npy", mmap_mode="r") for k in ("cpu", "gpu"))
    rel = float(np.sqrt(sum(np.sum(np.abs(np.asarray(p, complex) - q) ** 2) for p, q in zip(b, a))
                        / sum(np.sum(np.abs(np.asarray(q, complex)) ** 2) for q in a)))
    mc, mg = _md(work / "cpu"), _md(work / "gpu")
    same = {k: mc["products"][k]["sha256"] == mg["products"][k]["sha256"] for k in TRUTH7}
    r = run_scenario(georeg0_land_cover_config(products=("slc",)), output_dir=tmp_path / "again",
                     options={"backend": "gpu", "gpu_fallback": "forbid"})
    again = _md(r.bundle.output_dir)["products"]["slc"]["sha256"] == mg["products"]["slc"]["sha256"]
    record("georeg0", "land_cover_equivalence", {"slc_relative_error": rel, "truth_maps_identical": same,
                                                 "gpu_repeat_identical": again})
    assert rel <= 1e-4 and all(same.values()) and again
