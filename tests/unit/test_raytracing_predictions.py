"""UF-08-31, UF-08-33, UF-08-34, UF-08-36 independent predictions (REQ-032 ~ REQ-034)."""
import ast
import math
from pathlib import Path

import numpy as np
import pytest

import radarsim.evaluation.raytracing_pred as rp
from radarsim.errors import EvaluationError
from radarsim.evaluation.surface_ref import reference_surface_backscatter
from radarsim.types import MaterialRecord, ScatteringSpec

K = 2 * np.pi * 9.65e9 / 299792458.0
LAM = 2 * np.pi / K
UNI = {"kind": "uniform"}
TAY = {"kind": "taylor", "nbar": 5, "sll_db": -35.0}
SPM = ScatteringSpec("spm", 1e-3, 1e-2, "gaussian")
EPS = 5.24 - 0.51j


# ---------------------------------------------------------------- UF-08-31
def test_shadow_interval_for_box0():
    """BOX0 at 45 deg: dark (-15, 5) m, layover (5, 15) m."""
    s = rp.shadow_interval(5.0, -5.0, 10.0, math.radians(45.0))
    np.testing.assert_allclose(s["dark_m"], (-15.0, 5.0), atol=1e-12)
    np.testing.assert_allclose(s["layover_m"], (5.0, 15.0), atol=1e-12)


def test_shadow_interval_scales_with_incidence():
    """The far end follows h tan(theta); an impossible box raises."""
    s = rp.shadow_interval(5.0, -5.0, 10.0, math.radians(60.0))
    assert abs(s["dark_m"][0] + 5 + 10 * math.sqrt(3)) < 1e-9 and abs(s["layover_m"][1] - 5 - 10 / math.sqrt(3)) < 1e-9
    with pytest.raises(EvaluationError):
        rp.shadow_interval(5.0, -5.0, 0.0, 0.5)


# ---------------------------------------------------------------- UF-08-33
def test_bistatic_prediction_backscatter_limit():
    """k_out = -k_in gives the reference SPM sigma0 of HH and VV."""
    th = np.radians([15.0, 30.0, 45.0, 60.0])
    k = np.stack([np.sin(th), 0 * th, -np.cos(th)], axis=1)
    for spec in (SPM, ScatteringSpec("spm", 1e-3, 1e-2, "exponential")):
        f, _ = rp.reference_bistatic_spm(spec, EPS, K, [0, 0, 1.0], k, -k)
        ref = reference_surface_backscatter(spec, EPS, K, th)
        np.testing.assert_allclose(np.abs(f[:, 0, 0]) ** 2, ref["sigma0_hh"], rtol=1e-9)
        np.testing.assert_allclose(np.abs(f[:, 1, 1]) ** 2, ref["sigma0_vv"], rtol=1e-9)


def test_bistatic_prediction_matches_chain_formula():
    """The linear solve and the chain's closed form agree for random directions and a tilted normal."""
    from radarsim.scattering import bistatic_spm
    rng = np.random.default_rng(4)
    n = np.array([0.2, -0.3, 1.0])
    n /= np.linalg.norm(n)
    a, b = (v / np.linalg.norm(v, axis=1, keepdims=True) for v in rng.normal(size=(2, 300, 3)))
    a *= -np.sign(a @ n)[:, None]
    b *= np.sign(b @ n)[:, None]
    f, _ = rp.reference_bistatic_spm(SPM, EPS, K, n, a, b)
    g, _ = bistatic_spm(SPM, MaterialRecord("user", EPS, False, "user"), K, n, a, b)
    np.testing.assert_allclose(f, g, rtol=1e-7, atol=1e-9 * np.abs(g).max())


def _imports(path):
    out = set()
    for node in ast.walk(ast.parse(Path(path).read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            out.add(("." * node.level) + (node.module or ""))
        elif isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
    return out


def test_bistatic_prediction_imports_no_chain_module():
    """The prediction module imports only errors and IF-08 physics."""
    assert _imports(rp.__file__) <= {"__future__", "math", "numpy", "..errors", "._physics", ".surface_ref"}



# ---------------------------------------------------------------- UF-08-34
def _wall(eps="pec", scat=SPM):
    return {"scattering": scat, "eps": eps, "points": np.zeros((0, 3)), "sigma_m2": np.zeros(0)}


def _predict(L=60.0, h=15.0, ground="pec", wall="pec", channel="HH", psi=1e-6, max_order=2, scat=None):
    g = {**_wall(ground, scat), "polygon": [[-80, -40], [80, -40], [80, 40], [-80, 40]]}
    return rp.predict_double_bounce({"length_m": L, "height_m": h, "base": [0.0, 5.0, 0.0], "azimuth": [1.0, 0, 0],
                                     "outward": [0.0, 1.0, 0]}, g, _wall(wall, scat),
                                    {"center": [0.0, 5000.0, 5000.0], "k": K, "psi_rad": psi, "az_window": UNI,
                                     "line_region": lambda p: np.zeros(len(p), bool)}, channel, None, max_order)


def test_coherent_energy_matches_direct_path_sum():
    """PEC wall at broadside: the prediction equals a direct sum of exact path phases over the wall."""
    R = np.array([0.0, 5000.0, 5000.0])
    z = (np.arange(3000) + 0.5) * 15.0 / 3000
    p = np.column_stack([np.zeros(3000), np.full(3000, 5.0), z])
    path = np.linalg.norm(R * [1, 1, -1] - p, axis=1) + np.linalg.norm(R - p, axis=1)
    th = math.acos(5000.0 / np.linalg.norm(R - [0, 5.0, 0]))
    s = 2 * (2 * math.sqrt(math.pi) / LAM) * 60.0 * np.sum(np.exp(-1j * K * path)) * (15.0 / 3000) * math.sin(th)
    e = _predict(h=15.0)["energy_m2"]["coherent"]
    assert abs(10 * np.log10(e / abs(s) ** 2)) < 0.05


def test_near_field_loss_for_tall_wall():
    """Spherical-wave loss at 7 km: 0.8, 4.2 and 12.8 dB for 10, 15 and 30 m walls (Q-36)."""
    for h, want in ((10.0, 0.80), (15.0, 4.24), (30.0, 12.75)):
        assert abs(-10 * np.log10(rp.near_field_loss(K, h, math.radians(45), 5000 * 2 ** 0.5)) - want) < 0.02


def test_family_prediction_zero_without_reflector():
    """No material on the ground or wall, or max_order 1: no coherent term."""
    assert _predict(ground=None)["energy_m2"]["coherent"] == 0.0 and _predict(wall=None)["energy_m2"]["coherent"] == 0.0
    assert _predict(max_order=1)["energy_m2"]["coherent"] == 0.0
    assert _predict(channel="HV")["energy_m2"]["coherent"] == 0.0


def test_copol_phase_is_180_for_pec():
    """PEC ground and wall: HH/VV 0 dB and 180 deg; a rough dielectric pair lowers VV."""
    p = _predict()
    assert abs(p["hh_vv_db"]) < 1e-9 and abs(abs(p["phase_hhvv_deg"]) - 180) < 1e-9
    assert _predict(ground=9.04 - 2.61j, wall=EPS, scat=SPM)["hh_vv_db"] > 5.0


# ---------------------------------------------------------------- UF-08-36
def test_plate_prediction_with_aperture_loss():
    """1 m plate, X band: 4 pi / lambda^2 with a loss between 0 and the aperture-edge value."""
    psi = 0.25 * 0.886 * LAM
    r = rp.predict_mesh_rcs("plate", (1.0, 1.0), LAM, psi, TAY)
    assert -0.71 < r["pattern_loss_db"] < -0.02
    assert abs(10 * np.log10(r["rcs_m2"] * LAM ** 2 / (4 * np.pi)) - r["pattern_loss_db"]) < 1e-9


def test_antenna_pattern_weights_the_aperture():
    """A long flat wall returns only near broadside, where the antenna gain is highest: so the mean over the beam rises by 1 / <G^2>."""
    psi = 0.886 * LAM / 1.0
    a, b = (rp.aperture_mean_sinc2(K, 20.0, psi, {**UNI, **w}) for w in ({}, {"antenna_wavelengths": 1.0 / LAM}))
    mean_gain2 = np.mean(np.sinc(0.886 * np.linspace(-0.5, 0.5, 100001)) ** 4)
    assert abs(10 * np.log10(b / a * mean_gain2)) < 0.05


def test_dihedral_and_trihedral_predictions():
    """Dihedral 8 pi a^2 b^2 / lambda^2, trihedral 4 pi a^4 / (3 lambda^2); an unknown shape raises."""
    assert abs(rp.predict_mesh_rcs("dihedral", (1.0, 2.0), LAM, 1e-9, UNI)["rcs_m2"] * LAM ** 2 / (32 * np.pi) - 1) < 1e-9
    assert abs(rp.predict_mesh_rcs("trihedral", (1.0,), LAM, 0.01, UNI)["rcs_m2"] * 3 * LAM ** 2 / (4 * np.pi) - 1) < 1e-12
    with pytest.raises(EvaluationError):
        rp.predict_mesh_rcs("cube", (1.0,), LAM, 0.01, UNI)


def test_dielectric_plate_prediction():
    """A dielectric plate is scaled by |R(0)|^2."""
    a, b = (rp.predict_mesh_rcs("plate", (1.0, 1.0), LAM, 1e-9, UNI, e)["rcs_m2"] for e in ("pec", EPS))
    n = np.sqrt(EPS)
    assert abs(b / a / abs((1 - n) / (1 + n)) ** 2 - 1) < 1e-12
