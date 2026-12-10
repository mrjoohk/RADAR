"""metrics.json from real runs (IR:REQ-012; UF-10-10 chain verification)."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import small_run_config  # noqa: E402

from irsim.evaluation.evaluate import evaluate_products
from irsim.geometry.solar import solar_position
from irsim.runner.run import run_ir_scenario


def _sun_fn(t, lat, lon, h, p, tc, refr):
    s = solar_position(t, math.radians(lat), math.radians(lon), p, tc, refraction=refr)
    return math.degrees(s.zenith_rad), math.degrees(s.azimuth_rad)


def test_metrics_json_from_real_run(tmp_path):
    def cfg(t, seed):
        c = small_run_config(tmp_path, preset="LW0", n_frames=16, seed=seed, nx=48, ny=40,
                             background_material="blackbody", background_temperature_k=t)
        c["sensor"]["optics"] = {"tau": 1.0, "optics_emission": False, "cos4": False}
        c["sensor"]["detector"] = {"fpn_gain_pct": 0.0, "fpn_offset_dn": 0.0, "dead_fraction": 0.0}
        return c
    cold = run_ir_scenario(cfg(300.0, 1), tmp_path / "cold", backend="cpu").bundle.output_dir
    hot = run_ir_scenario(cfg(301.0, 2), tmp_path / "hot", backend="cpu").bundle.output_dir
    request = {
        "brightness": {"bundle": cold, "roi": (0, 8, 0, 8), "expected_k": 300.0},       # ground corner
        "geometry": {"bundle": cold, "points_enu": [[0.0, 0.0, 4.0]], "roi_half_px": 6},  # box top centre
        "netd": {"hot": hot, "cold": cold, "roi": (0, 12, 0, 48)},                          # above the box
        "mtf_edge": {"bundle": cold, "roi": (0, 40, 40, 200)},                           # outside → skipped
        "solar": {"sun_fn": _sun_fn, "solstices": ()},
    }
    m = evaluate_products(request, tmp_path / "metrics.json")
    items = m["items"]
    assert items["brightness"]["pass"] and abs(items["brightness"]["measured"] - 300.0) < 0.01
    assert "outside the image" in items["mtf_edge"]["skipped"]
    assert items["solar"]["pass"] and items["solar"]["cases"][0]["status"] == "unvalidated"
    assert items["netd"]["n_pixels"] >= 100 and abs(items["netd"]["rel_err"]) < 0.25
    assert "measured" in items["geometry"] or "skipped" in items["geometry"]
    doc = json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8"))
    assert set(doc["items"]) == set(request) and doc["tolerances"]["brightness_k"] == 0.01


def test_hdf5_edge_photon_and_skips(tmp_path):
    import math as _m

    import numpy as np
    import pytest

    from irsim.errors import EvaluationError

    def cfg(t_bg, seed, fmt="hdf5"):
        c = small_run_config(tmp_path, preset="MW0", n_frames=16, seed=seed, nx=96, ny=96,
                             background_material="blackbody", background_temperature_k=t_bg)
        c["scene"]["objects"] = []
        tan = _m.tan(_m.radians(5.0))
        c["scene"]["ground"]["regions"] = [{"polygon_m": [[-500, -500 * tan], [500, 500 * tan], [500, 500], [-500, 500]],
                                            "material": "blackbody", "temperature_k": t_bg + 10.0}]
        c["sensor"]["detector"] = {"fpn_gain_pct": 0.0, "fpn_offset_e": 0.0, "dead_fraction": 0.0}
        c["output"] = {"format": fmt}
        return c
    cold = run_ir_scenario(cfg(300.0, 3), tmp_path / "c", backend="cpu").bundle.output_dir
    hot = run_ir_scenario(cfg(301.0, 4), tmp_path / "h", backend="cpu").bundle.output_dir
    m = evaluate_products({
        "mtf_edge": {"bundle": cold, "roi": (4, 92, 4, 92), "angle_hint_deg": 7.0},
        "netd": {"hot": hot, "cold": cold, "roi": (0, 96, 0, 30)},
        "brightness": {"bundle": cold, "roi": (0, 10, 0, 10), "expected_k": 300.0},
    }, tmp_path / "m.json")
    it = m["items"]
    assert it["mtf_edge"]["max_abs_dev"] < 0.1 and len(it["mtf_edge"]["nu_cyc_per_px"]) > 10
    assert it["netd"]["n_pixels"] >= 100 and it["netd"]["predicted"] > 0
    assert "optics emission" in it["brightness"]["skipped"]                    # MW0 preset τ_o < 1, emission on
    assert m["all_pass"] in (True, False)
    with pytest.raises(EvaluationError) as ei:
        evaluate_products({"geometry": {"bundle": tmp_path / "nope", "points_enu": [[0, 0, 0]]}}, tmp_path / "x.json")
    assert ei.value.code == "product_integrity"
    import h5py
    with h5py.File(cold / "products.h5", "r+") as f:
        f["dn"][0, 0, 0] = f["dn"][0, 0, 0] + 1
    with pytest.raises(EvaluationError) as ei:
        evaluate_products({"brightness": {"bundle": cold, "roi": (0, 4, 0, 4), "expected_k": 300.0}}, tmp_path / "y.json")
    assert ei.value.code == "product_integrity"
    assert np.isfinite(it["netd"]["measured"])
