"""UF-03-13 fresnel_coefficients (REQ-026 acceptance 1)."""
import math

import numpy as np
import pytest

from radarsim.errors import SceneError
from radarsim.scattering.fresnel import fresnel_coefficients


def test_brewster_angle_grid_minimum_and_analytic_value():
    eps = complex(4.0, 0.0)
    grid_deg = np.round(np.arange(0, 8901) * 0.01, 2)
    rh, rv = fresnel_coefficients(eps, np.radians(grid_deg))
    theta_b = math.atan(math.sqrt(4.0))
    assert math.degrees(theta_b) == pytest.approx(63.435, abs=1e-3)
    assert abs(grid_deg[np.argmin(np.abs(rv))] - math.degrees(theta_b)) <= 0.01
    _, rv_b = fresnel_coefficients(eps, np.array([theta_b]))
    assert abs(rv_b[0]) <= 1e-9
    assert np.all(np.abs(rh) <= 1.0) and np.all(np.abs(rv) <= 1.0)


def test_normal_incidence_values():
    rh, rv = fresnel_coefficients(complex(4.0, 0.0), np.array([0.0]))
    assert abs(rv[0] - 1.0 / 3.0) <= 1e-12
    assert abs(rh[0] + 1.0 / 3.0) <= 1e-12
    eps = complex(15.0, -3.0)
    rh, rv = fresnel_coefficients(eps, np.array([0.0]))
    se = np.sqrt(eps)
    assert abs(rv[0] - (se - 1) / (se + 1)) <= 1e-14
    assert abs(rv[0] + rh[0]) <= 1e-14


@pytest.mark.parametrize("eps", [complex(4.0, 0.0), complex(10.0, -2.0), complex(70.0, -40.0),
                                 complex(1.0, 0.0), complex(3.0, -0.001)])
def test_magnitude_le_one_for_lossless_and_lossy_media(eps):
    th = np.radians(np.linspace(0.0, 89.99, 2001))
    rh, rv = fresnel_coefficients(eps, th)
    assert rh.dtype == np.complex128 and rv.dtype == np.complex128
    assert np.all(np.abs(rh) <= 1.0 + 1e-15) and np.all(np.abs(rv) <= 1.0 + 1e-15)
    # explicit formula with the principal square root
    w = np.sqrt(eps - np.sin(th) ** 2)
    assert np.allclose(rh, (np.cos(th) - w) / (np.cos(th) + w), rtol=0, atol=1e-14)
    assert np.allclose(rv, (eps * np.cos(th) - w) / (eps * np.cos(th) + w), rtol=0, atol=1e-14)


def test_pec_coefficients():
    th = np.radians([0.0, 30.0, 60.0])
    rh, rv = fresnel_coefficients(None, th, pec=True)
    assert np.all(rh == -1.0) and np.all(rv == 1.0)


def test_fresnel_rejects_out_of_range_angles_and_accepts_empty():
    with pytest.raises(SceneError, match="incidence angle out of range"):
        fresnel_coefficients(complex(4, 0), np.array([math.pi / 2]))
    with pytest.raises(SceneError, match="incidence angle out of range"):
        fresnel_coefficients(complex(4, 0), np.array([-0.1]))
    with pytest.raises(SceneError, match="incidence angle out of range"):
        fresnel_coefficients(complex(4, 0), np.array([np.nan]))
    rh, rv = fresnel_coefficients(complex(4, 0), np.array([], dtype=float))
    assert rh.shape == (0,) and rv.shape == (0,)
