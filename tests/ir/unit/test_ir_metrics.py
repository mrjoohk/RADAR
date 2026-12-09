"""IF-10 independent references (partial: UF-10-07 dhr_quadrature_reference)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from irsim.errors import EvaluationError
from irsim.evaluation.brdf_reference import dhr_quadrature_reference


def _lambert(rho):
    def f(wi, wr, n):
        ok = (np.einsum("ij,ij->i", n, wi) > 0) & (np.einsum("ij,ij->i", n, wr) > 0)
        return np.where(ok[:, None], np.array(rho)[None, :] / math.pi, 0.0)
    return f


def test_dhr_quadrature_on_lambert_and_known_lobe():
    for ti in (0.0, 45.0, 85.0):
        d = dhr_quadrature_reference(_lambert([0.2, 0.7]), math.radians(ti), n_theta=64, n_phi=64)
        assert np.max(np.abs(d - [0.2, 0.7])) <= 1e-12
    # a normalized cosine lobe about the normal, ∫ (n+1)/(2π) cos^n θ · cos θ dΩ = (n+1)/(n+2)

    def phong(wi, wr, n):
        c = np.clip(wr[:, 2], 0, None)
        return ((6.0 / (2 * math.pi)) * c ** 5)[:, None]
    d = dhr_quadrature_reference(phong, 0.3, n_theta=128, n_phi=128, lobe_hint_rad=0.3)
    assert d[0] == pytest.approx(6.0 / 7.0, abs=1e-6)
    with pytest.raises(EvaluationError) as ei:
        dhr_quadrature_reference(_lambert([0.5]), math.radians(89.95))
    assert ei.value.code == "bad_request"
    with pytest.raises(EvaluationError) as ei:
        dhr_quadrature_reference(lambda wi, wr, n: -np.ones((wi.shape[0], 1)), 0.2, n_theta=8, n_phi=8)
    assert ei.value.code == "negative_brdf"

    def spike(wi, wr, n):                       # a narrow discontinuous strip the grids resolve differently
        return np.where(np.abs(wr[:, 0] + math.sin(0.5)) < 2e-3, 1e3, 0.0)[:, None]
    with pytest.raises(EvaluationError) as ei:
        dhr_quadrature_reference(spike, 0.5, n_theta=16, n_phi=16, lobe_hint_rad=0.01)
    assert ei.value.code in ("not_converged",)


def test_planck_reference_stefan_boltzmann():
    from irsim.constants import SIGMA_SB
    from irsim.evaluation.metrics import brightness_reference, planck_band_reference

    total = planck_band_reference(1e-7, 1e-3, None, 500.0)
    assert math.pi * total == pytest.approx(SIGMA_SB * 500.0 ** 4, rel=1e-5)
    l = planck_band_reference(8e-6, 12e-6, lambda x: 0.5, 300.0)
    assert brightness_reference(8e-6, 12e-6, lambda x: 0.5, l) == pytest.approx(300.0, abs=1e-6)
    with pytest.raises(EvaluationError) as ei:
        brightness_reference(8e-6, 12e-6, None, 1e9)
    assert ei.value.code == "out_of_range"
    with pytest.raises(EvaluationError) as ei:
        planck_band_reference(12e-6, 8e-6, None, 300.0)
    assert ei.value.code == "bad_request"


def test_netd_on_synthetic_gaussian_frames():
    from irsim.evaluation.metrics import measure_netd

    rng = np.random.default_rng(0)
    cold = rng.normal(1000.0, 5.0, (64, 30, 30))
    hot = rng.normal(1100.0, 5.0, (64, 30, 30))
    r = measure_netd(hot, cold, (0, 30, 0, 30), 1.0, lambda d: d, 0.05)
    assert r["netd_k"] == pytest.approx(0.05, rel=0.03) and r["n_pixels"] == 900
    excl = np.zeros((30, 30), bool)
    excl[:, :27] = True
    assert "skipped" in measure_netd(hot, cold, (0, 30, 0, 30), 1.0, lambda d: d, 0.05, exclude=excl)
    assert "skipped" in measure_netd(hot[:8], cold[:8], (0, 30, 0, 30), 1.0, lambda d: d, 0.05)
    with pytest.raises(EvaluationError) as ei:
        measure_netd(cold, hot, (0, 30, 0, 30), 1.0, lambda d: d, 0.05)
    assert ei.value.code == "non_positive_responsivity"


def test_edge_mtf_on_analytic_gaussian_edge():
    from scipy.special import erf

    from irsim.evaluation.metrics import measure_edge_mtf

    sigma, ang = 0.6, math.radians(5.0)
    rr, cc = np.meshgrid(np.arange(120.0), np.arange(120.0), indexing="ij")
    d = ((cc - 60.0) - math.tan(ang) * (rr - 60.0)) * math.cos(ang)
    img = 100.0 + 10.0 * 0.5 * (1 + erf(d / (math.sqrt(2) * sigma)))
    r = measure_edge_mtf(img, 5.0)
    ref = np.exp(-2 * math.pi ** 2 * sigma ** 2 * r["nu"] ** 2)
    k = r["nu"] <= 0.5
    assert abs(r["angle_deg"] - 5.0) < 0.1
    assert np.max(np.abs(r["mtf"][k] - ref[k])) <= 0.01
    assert "skipped" in measure_edge_mtf(np.full((40, 40), 5.0), 5.0)
    assert "skipped" in measure_edge_mtf(img, 12.0)


def test_mtf_reference_limits():
    from irsim.evaluation.metrics import mtf_reference

    p = {"f_number": 2.0, "focal_m": 0.2, "aberration_sigma_m": 0.0, "jitter_rad": 0.0, "pitch_m": 15e-6,
         "fill_factor": 1.0, "lam_m": np.array([1e-6, 1.5e-6]), "weight": np.array([1.0, 1.0])}
    nu = np.array([0.0, 0.25, 0.5])
    m = mtf_reference(p, nu, 0.0)
    assert m[0] == 1.0 and np.all(np.diff(m) < 0)
    assert m[2] < np.sinc(0.5) + 1e-12
    with pytest.raises(EvaluationError):
        mtf_reference({**p, "weight": np.zeros(2)}, nu, 0.0)
    with pytest.raises(EvaluationError):
        mtf_reference({**p, "pitch_m": -1.0}, nu, 0.0)
