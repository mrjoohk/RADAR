"""REQ-032: shadow of BOX0 on flat ground (X GEOM0, 45 deg)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import record  # noqa: E402
from p12_support import backend, metrics  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.evaluation import load_bundle  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import box0_shadow_building, geom0_config, ground0, grid_cells_for, mesh_config  # noqa: E402

KW = dict(aperture_fraction=0.5, range_window="taylor", az_window="taylor", products=("slc", "beta0_db"),
          grid_cells=grid_cells_for(40.0, 30.0, 0.5))
GROUND = ground0((80.0, 80.0), sigma0_db=-15.0)


@pytest.fixture(scope="module")
def ground_only(tmp_path_factory):
    r = run_scenario(geom0_config("X", targets=[GROUND], extra={"radar": {"polarization": "HH"}}, **KW), output_dir=tmp_path_factory.mktemp("g") / "g",
                     options={"backend": backend()})
    md, arr = load_bundle(r.bundle)
    g = md["imaging"]["grid"]
    x, y = (g["origin_m"][i] + g["spacing_m"][i] * np.arange(g["size"][i]) for i in (0, 1))
    return np.array(arr["beta0_db"]), x, y


def _shadow(cfg, out, ref):
    r = run_scenario(cfg, output_dir=out, options={"backend": backend(), "evaluate": True, "eval_spec": {
        "metrics": ["shadow"], "reference_beta0_db": ref}})
    m = metrics(r)
    assert not m["skipped"], m["skipped"]
    return m["shadow"][0], r


@pytest.fixture(scope="module")
def box0(tmp_path_factory, ground_only):
    cfg = mesh_config([GROUND, box0_shadow_building()], {"max_order": 1}, polarization="HH", **KW)
    v, _ = _shadow(cfg, tmp_path_factory.mktemp("b") / "b", ground_only[0])
    v["ground_res_m"] = validate_config(cfg).derived.ground_res_unit_m
    record("shadow", "box0", v)
    return v


def test_box0_shadow_edges_and_depth(box0):
    """REQ-032: both edges within one ground cell of [-15, 5] m, the dark interval at least 20 dB below the outside ground
    and the outside ground unchanged within 0.5 dB."""
    for p, m in zip(box0["predicted_dark_m"], box0["measured_dark_m"]):
        assert m is not None and abs(m - p) <= box0["ground_res_m"], box0
    assert abs(box0["predicted_dark_m"][0] + 15.0) < 0.05 and abs(box0["predicted_dark_m"][1] - 5.0) < 1e-9
    assert box0["depth_db"] >= 20.0
    assert abs(box0["outside_delta_db"]) <= 0.5


def test_shadow_off_keeps_the_ground_behind(ground_only, tmp_path):
    """REQ-032: with shadow = false the ground behind the building is unchanged within 0.5 dB."""
    ref, x, y = ground_only
    r = run_scenario(mesh_config([GROUND, box0_shadow_building()], {"max_order": 1, "shadow": False}, polarization="HH", **KW),
                     output_dir=tmp_path / "off", options={"backend": backend()})
    b = np.asarray(load_bundle(r.bundle)[1]["beta0_db"])
    gr = 0.353
    sel = np.ix_((y >= -15.0 + 2 * gr) & (y <= -5.0 - 2 * gr), np.abs(x) <= 6.0)
    d = 10 * np.log10((10 ** (b[sel] / 10)).mean() / (10 ** (ref[sel] / 10)).mean())
    assert abs(d) <= 0.5, d
    record("shadow", "shadow_off", {"delta_db": d})
