"""IF-08 independent atmosphere reference (UF-08-50, UF-08-51)."""
import ast
import json
import math
from pathlib import Path

import numpy as np
import pytest

from radarsim.errors import EvaluationError
from radarsim.evaluation import atmosphere_ref as R

ROOT = Path(__file__).resolve().parents[2]
SC = json.loads((ROOT / "evidence_pack" / "p2_atmosphere" / "source_check" / "source_check.json").read_text(
    encoding="utf-8"))["itu_validation_examples"]
FRAME = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
REF = {"surface_n": 315.0, "scale_height_m": 7350.0}


# ------------------------------------------------------------------ UF-08-50
def test_reference_matches_validation_examples_p676():
    v = SC["p676_spatt"]
    c = v["condition"]
    for f, ref in v["reference_dB_per_km"].items():
        go, gw = R.p676_ref(float(f), c["p_dry_hPa"], c["e_hPa"], c["T_K"])
        assert go[0] == pytest.approx(ref["oxygen"], rel=1e-6) and gw[0] == pytest.approx(ref["water"], rel=1e-6), f
    with pytest.raises(EvaluationError):
        R.p676_ref(0.9, 1013.25, 0.0, 288.15)


def test_reference_matches_validation_examples_p838():
    for r in SC["p838_spatt"]["reference"]:
        k, a, g = R.p838_ref(r["f_GHz"], math.radians(r["elev_deg"]), math.radians(r["tau_deg"]), r["R_mm_h"])
        assert k == pytest.approx(r["k"], rel=1e-6) and a == pytest.approx(r["alpha"], rel=1e-6)
        assert g == pytest.approx(r["gamma_dB_per_km"], rel=1e-6)


def test_reference_profile_matches_p835_values():
    """Layer temperatures at 11, 20, 47 km' and the printed base pressures within 1e-4 (layers integrated here)."""
    def zg(hp):
        return 1000.0 * 6356.766 * hp / (6356.766 - hp)
    z = np.array([0.0, zg(11.0), zg(20.0), zg(32.0), zg(47.0)])
    T, P, rho, e = R.p835_ref(z)
    assert list(np.round(T, 6)) == [288.15, 216.65, 216.65, 228.65, 270.65]
    assert np.allclose(P, [1013.25, 226.3226, 54.74980, 8.680422, 1.109106], rtol=1e-4)
    assert rho[0] == 7.5 and e[0] == pytest.approx(7.5 * 288.15 / 216.7, rel=1e-14)
    with pytest.raises(EvaluationError):
        R.p835_ref(np.array([100_500.0]))


def test_reference_does_not_import_chain_atmosphere():
    """The IF-08 atmosphere modules import neither the chain atmosphere nor IF-04 / IF-05 / IF-06."""
    banned = ("radarsim.atmosphere", "radarsim.itu_tables", "radarsim.signal", "radarsim.imaging",
              "radarsim.calibration")
    for name in ("atmosphere_ref.py", "atmosphere_eval.py", "itu_tables_ref.py"):
        tree = ast.parse((ROOT / "src" / "radarsim" / "evaluation" / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                mod = ("radarsim." if node.level == 2 else "radarsim.evaluation." if node.level == 1 else "") + (
                    node.module or "")
                assert not mod.startswith(banned), (name, mod)
                if node.level == 2:
                    assert not any(a.name in ("atmosphere", "itu_tables") for a in node.names), (name, node.names)
            elif isinstance(node, ast.Import):
                assert not any(a.name.startswith(banned) for a in node.names), name


# ------------------------------------------------------------------ UF-08-51
def test_leg_integral_flat_matches_exponential_closed_form():
    rng = np.random.default_rng(5)
    n = 200
    sc = np.column_stack([rng.uniform(-100, 100, n), rng.uniform(-100, 100, n), rng.uniform(0.0, 3000.0, n)])
    an = sc + np.column_stack([rng.uniform(-40e3, 40e3, n), rng.uniform(-40e3, 40e3, n), np.zeros(n)])
    an[:, 2] = rng.uniform(500.0, 15_000.0, n)
    R_ = np.linalg.norm(an - sc, axis=1)
    want = 1e-6 * 315.0 * 7350.0 * R_ / (an[:, 2] - sc[:, 2]) * (np.exp(-sc[:, 2] / 7350.0) - np.exp(-an[:, 2] / 7350.0))
    got = R.leg_integral(an, sc, FRAME, "flat", REF)["dL_m"]
    assert np.max(np.abs(got / want - 1)) <= 1e-9


def test_leg_integral_geodetic_sag_matches_estimate():
    """ATM0F leg (12 km, 44.8 km horizontal): the integral along the line over the ellipsoid is about 0.34 % (about
    24 mm) longer than the closed form on the endpoint heights; geodetic_linear reproduces the closed form."""
    an = np.array([[0.0, 44800.0, 12000.0]])
    sc = np.zeros((1, 3))
    g = R.leg_integral(an, sc, FRAME, "geodetic", REF)["dL_m"][0]
    lin = R.leg_integral(an, sc, FRAME, "geodetic_linear", REF)["dL_m"][0]
    hp, _ = R._up_and_height(an, FRAME, "geodetic")
    cf = R.closed_form_excess_path(hp, np.zeros(1), np.linalg.norm(an - sc, axis=1), REF)[0]
    assert lin == pytest.approx(cf, rel=1e-9)
    assert 0.0030 < g / cf - 1 < 0.0038 and 0.020 < g - cf < 0.029
    # Q-67: the first-order sag term closes the gap to the line over the ellipsoid
    cs = R.closed_form_excess_path(hp, np.zeros(1), np.linalg.norm(an - sc, axis=1), REF, R.gaussian_radius(FRAME))[0]
    assert abs(g - cs) <= 5e-4


def test_leg_integral_splits_at_rain_height():
    """A leg from 0 to 4 km at 30 deg elevation has 3/4 of its length below a 3 km rain height."""
    L = 8000.0
    an = np.array([[0.0, -L * math.cos(math.radians(30.0)), 4000.0]])
    sc = np.zeros((1, 3))
    rain = {"rate_mm_h": 10.0, "height_m": 3000.0}
    r = R.leg_integral(an, sc, FRAME, "flat", None, None, rain, 9.65, "H")
    _k, _a, g = R.p838_ref(9.65, math.radians(30.0), 0.0, 10.0)
    assert r["A_rain_db"][0] == pytest.approx(float(g) / 1000.0 * L * 0.75, rel=1e-10)
    with pytest.raises(EvaluationError, match="polarization"):
        R.leg_integral(an, sc, FRAME, "flat", None, None, rain, 9.65, None)
