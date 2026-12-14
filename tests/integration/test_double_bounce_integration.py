"""REQ-034: double-bounce line of BOX1 on GROUND0 against the independent prediction (X GEOM0, 45 deg)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import record  # noqa: E402
from p12_support import backend, metrics, pol_metrics, run_channels  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import box1_config, rough_sigma0  # noqa: E402

SPEC = {"metrics": ["double_bounce"]}


def _raytracing(res):
    return json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))["raytracing"]


@pytest.fixture(scope="module")
def order2(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("box1")
    cfg = box1_config(extra={"run": {"backend": backend()}})
    runs = run_channels(cfg, ("HH", "VV"), tmp, SPEC)
    pol = pol_metrics(runs, SPEC, tmp / "pol")["double_bounce"]
    d = validate_config(cfg).derived
    out = {"line": {c: metrics(r)["double_bounce"][0] for c, (r, _) in runs.items()}, "pol": pol[0],
           "ground_res_m": d.ground_res_unit_m, "az_res_m": d.az_res_unit_m}
    record("double_bounce", "box1_order2", out)
    return out


def test_double_bounce_line_matches_prediction(order2):
    """REQ-034: line position 0.5 cell, length 60 m +- 2 azimuth cells, energy 1.0 dB, HH/VV 0.5 dB, phase 10 deg."""
    for c, v in order2["line"].items():
        assert abs(v["measured_line_m"] - v["predicted_line_m"]) <= 0.5 * order2["ground_res_m"], c
        assert abs(v["length_m"] - 60.0) <= 2 * order2["az_res_m"], c
        assert abs(v["energy_dbsm"] - v["predicted_energy_dbsm"]["total"]) <= 1.0, (c, v)
    p = order2["pol"]
    assert abs(p["hh_vv_db"] - p["predicted_hh_vv_db"]) <= 0.5
    assert abs((p["phase_hhvv_deg"] - p["predicted_phase_hhvv_deg"] + 180) % 360 - 180) <= 10.0


def test_family_sums_match_bistatic_prediction(order2):
    """REQ-034: sum |a|^2 of each mixed-path family is within 0.5 dB of the independent bistatic SPM sum."""
    from math import log10
    for c, v in order2["line"].items():
        assert set(v["families"]) == {"ground→box1:wall:0", "box1:wall:0→ground"}
        for k, f in v["families"].items():
            assert abs(10 * log10(f["sum_abs2_m2"] / f["predicted_sum_abs2_m2"])) <= 0.5, (c, k, f)


def test_max_order_1_leaves_single_bounce_only(tmp_path):
    """REQ-034: no equivalent scatterer of order 2 or more, line energy within 1.5 dB of the single-bounce prediction."""
    r = run_scenario(box1_config(max_order=1), output_dir=tmp_path / "o1",
                     options={"backend": backend(), "evaluate": True, "eval_spec": SPEC})
    assert all(int(o) < 2 for o in _raytracing(r)["equivalents_by_order"])
    v = metrics(r)["double_bounce"][0]
    assert abs(v["energy_dbsm"] - v["predicted_energy_dbsm"]["total"]) <= 1.5, v
    record("double_bounce", "box1_order1", v)


def test_reflectors_need_a_material():
    """REQ-034: a sigma0 ground keeps only wall -> ground; a sigma0 ground and wall leave no multi-bounce at all."""
    from p11_support import traced_of
    kw = dict(aperture_fraction=0.25, raytracing={"ray_spacing_lambda": 2.0})
    a = traced_of(box1_config(ground_sigma0_db=-15.0, **kw), backend())[4].summary
    assert list(a.families) == ["box1:wall:0→ground"] and a.rays_by_order.get(2, 0) == 0
    b = traced_of(box1_config(ground_sigma0_db=-15.0, front=rough_sigma0(-15.0), **kw), backend())[4].summary
    assert b.families == {} and not any(o >= 2 for o in b.equivalents_by_order)
