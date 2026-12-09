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
