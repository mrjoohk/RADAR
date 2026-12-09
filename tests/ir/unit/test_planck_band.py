"""UF-07-01 planck_radiance (IR:REQ-008)."""
from __future__ import annotations

import math
import warnings

import numpy as np
import pytest
from scipy import integrate

from irsim.constants import C_LIGHT, H_PLANCK, K_BOLTZMANN, SIGMA_SB
from irsim.errors import RadiometryError
from irsim.radiometry.planck import planck_radiance


def _b(lam, t):
    return 2 * H_PLANCK * C_LIGHT ** 2 / lam ** 5 / math.expm1(H_PLANCK * C_LIGHT / (lam * K_BOLTZMANN * t))


def test_planck_against_quad_and_stefan_boltzmann():
    lam = np.linspace(3.7e-6, 4.8e-6, 201)
    t = np.array([200.0, 300.0, 1000.0])
    b = planck_radiance(lam, t)
    assert b.shape == (3, 201)
    ref = np.array([[_b(x, ti) for x in lam] for ti in t])
    assert np.allclose(b, ref, rtol=1e-13, atol=0)
    for ti in (300.0, 1000.0):
        total, _ = integrate.quad(lambda x: planck_radiance(np.array([x]), np.array([ti]))[0, 0],
                                  1e-8, 1e-2, points=[2.898e-3 / ti], limit=500)
        assert math.pi * total == pytest.approx(SIGMA_SB * ti ** 4, rel=1e-6)
    assert planck_radiance(lam, np.array([])).shape == (0, 201)
    # long wavelength / high temperature keeps precision (x small)
    assert planck_radiance(np.array([1e-3]), np.array([3000.0]))[0, 0] == pytest.approx(_b(1e-3, 3000.0), rel=1e-14)


def test_planck_overflow_and_bad_inputs():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        v = planck_radiance(np.array([1e-6]), np.array([1.0]))
    assert v[0, 0] == 0.0
    for t in ([0.0], [-1.0], [np.nan], [np.inf]):
        with pytest.raises(RadiometryError) as ei:
            planck_radiance(np.array([1e-6]), np.array(t))
        assert ei.value.code == "bad_temperature"
    with pytest.raises(RadiometryError) as ei:
        planck_radiance(np.array([0.0]), np.array([300.0]))
    assert ei.value.code == "bad_wavelength"
