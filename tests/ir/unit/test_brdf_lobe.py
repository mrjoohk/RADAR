"""UF-02-06 build_brdf_model (IR:REQ-013); DHR checked by the independent UF-10-07 quadrature."""
from __future__ import annotations

import math

import numpy as np
import pytest

from irsim.config.validate import build_spectral_grid
from irsim.errors import ConfigError, RadiometryError
from irsim.evaluation.brdf_reference import dhr_quadrature_reference
from irsim.scene.materials import build_brdf_model, build_emissivity_model, lobe_norm_table

GRID, _ = build_spectral_grid({"band_um": (8e-6, 12e-6), "n_lambda": 17}, {"kind": "bolometer", "absorptance": 0.9})
EPS = build_emissivity_model("x", {"model": "band_gray", "lw": 0.3, "source": "s"}, "LW", GRID)


def _lobe(sf, sl):
    return build_brdf_model("x", {"model": "lobe", "specular_fraction": sf, "lobe_width_deg": sl}, EPS)


def _dir(theta_deg, phi_deg):
    t, p = math.radians(theta_deg), math.radians(phi_deg)
    return np.array([math.sin(t) * math.cos(p), math.sin(t) * math.sin(p), math.cos(t)])


@pytest.mark.slow
def test_dhr_equals_one_minus_emissivity():
    for sf in (0.0, 0.5, 1.0):
        for sl in (2.0, 10.0, 30.0):
            m = _lobe(sf, sl)
            for ti in (0.0, 30.0, 60.0, 80.0):
                d = dhr_quadrature_reference(m.brdf_eval, math.radians(ti), lobe_hint_rad=math.radians(sl))
                assert np.max(np.abs(d - 0.7)) <= 1e-4, (sf, sl, ti)
    # normalization table vs a dense integral at the width limits
    for sl in (0.5, 45.0):
        a = lobe_norm_table(math.radians(sl))
        d = lobe_norm_table(math.radians(sl), n_psi=1024, n_beta=1024)
        assert np.max(np.abs(a / d - 1.0)) <= 1e-4
        assert np.all(a > 0)


def test_lambert_limit_and_mirror_peak():
    rng = np.random.default_rng(3)
    wi = np.tile(_dir(40.0, 0.0), (200, 1))
    th = np.radians(rng.uniform(0, 89, 200))
    ph = rng.uniform(0, 2 * np.pi, 200)
    wr = np.column_stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)])
    n = np.tile([0.0, 0.0, 1.0], (200, 1))
    f0 = _lobe(0.0, 10.0).brdf_eval(wi, wr, n)
    assert np.max(np.abs(f0 / (0.7 / math.pi) - 1.0)) <= 1e-12
    lam = build_brdf_model("x", None, EPS).brdf_eval(wi, wr, n)
    assert np.array_equal(lam, f0) or np.max(np.abs(lam - f0)) <= 1e-15
    # the maximum of f_r over a fine grid is at the mirror direction (θ = 40°, φ = 180°) ± 0.5°
    m = _lobe(0.5, 2.0)
    tt, pp = np.meshgrid(np.arange(30.0, 50.0, 0.1), np.arange(170.0, 190.0, 0.1), indexing="ij")
    w = np.stack([_dir(a, b) for a, b in zip(tt.ravel(), pp.ravel())])
    f = m.brdf_eval(np.tile(_dir(40.0, 0.0), (w.shape[0], 1)), w, np.tile([0, 0, 1.0], (w.shape[0], 1)))[:, 0]
    k = int(np.argmax(f))
    assert abs(tt.ravel()[k] - 40.0) <= 0.5 and abs(pp.ravel()[k] - 180.0) <= 0.5
    # below-horizon directions give 0
    z = m.brdf_eval(np.array([_dir(40, 0)]), np.array([_dir(100, 180)]), np.array([[0, 0, 1.0]]))
    assert (z == 0).all()
    z = m.brdf_eval(np.array([_dir(95, 0)]), np.array([_dir(40, 180)]), np.array([[0, 0, 1.0]]))
    assert (z == 0).all()


def test_brdf_input_rejections():
    for brdf, rule in (({"model": "lobe", "specular_fraction": 1.5, "lobe_width_deg": 10}, "out_of_range"),
                       ({"model": "lobe", "specular_fraction": 0.5, "lobe_width_deg": 0.2}, "out_of_range"),
                       ({"model": "lobe", "specular_fraction": 0.5, "lobe_width_deg": 50}, "out_of_range"),
                       ({"model": "lobe", "specular_fraction": 0.5}, "missing_required"),
                       ({"model": "phong"}, "invalid_choice"),
                       ({"model": "lobe", "gloss": 1}, "unknown_key")):
        with pytest.raises(ConfigError) as ei:
            build_brdf_model("x", brdf, EPS)
        assert ei.value.violated_rule == rule
    m = _lobe(0.5, 10.0)
    with pytest.raises(RadiometryError) as ei:
        m.brdf_eval(np.array([[0, 0, 1.001]]), np.array([[0, 0, 1.0]]), np.array([[0, 0, 1.0]]))
    assert ei.value.code == "non_unit_direction"
    assert build_brdf_model("x", {"model": "lambert"}, EPS).kind == "lambert"
    # grazing incidence above the table end uses the last value
    g = m.brdf_eval(np.array([_dir(89.95, 0)]), np.array([_dir(89.95, 180)]), np.array([[0, 0, 1.0]]))
    assert np.all(np.isfinite(g)) and np.all(g > 0)
