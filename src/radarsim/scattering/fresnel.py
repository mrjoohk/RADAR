"""UF-03-13 fresnel_coefficients: H and V Fresnel reflection coefficients (REQ-026)."""
from __future__ import annotations

import numpy as np

from ..errors import SceneError


def check_incidence(theta_rad, xp=np):
    """Return theta as float64 [n]; raise SceneError unless every value is finite and in [0, pi/2)."""
    th = xp.asarray(theta_rad, dtype=xp.float64).reshape(-1)
    if th.size and (not bool(xp.all(xp.isfinite(th))) or float(th.min()) < 0.0 or float(th.max()) >= np.pi / 2):
        raise SceneError("incidence angle out of range")
    return th


def fresnel_coefficients(eps, theta_rad, pec: bool = False, xp=np) -> tuple[np.ndarray, np.ndarray]:
    """R_h and R_v for permittivity eps = eps' - j eps'' at incidence angles theta (UF-03-13).

    w = sqrt(eps - sin^2 theta) (principal root), R_h = (cos - w)/(cos + w), R_v = (eps cos - w)/(eps cos + w).
    A perfect conductor gives R_h = -1, R_v = +1.

    Args:
        eps: complex permittivity (Im <= 0, Re >= 1); ignored when pec is true.
        theta_rad: float64 [n], rad, in [0, pi/2).
        pec: perfect-conductor flag (MaterialRecord.pec).
        xp: array module (numpy, or cupy for the GPU synthesizer; same formula).
    Returns:
        (R_h, R_v): complex128 [n], |R| <= 1.
    Raises:
        SceneError: angle outside [0, pi/2) or non-finite.
    """
    th = check_incidence(theta_rad, xp)
    if pec:
        return xp.full(th.shape, -1.0 + 0j), xp.full(th.shape, 1.0 + 0j)
    e = complex(eps)
    c = xp.cos(th)
    w = xp.sqrt(e - xp.sin(th) ** 2 + 0j)
    rh = (c - w) / (c + w)
    rv = (e * c - w) / (e * c + w)
    return rh.astype(xp.complex128), rv.astype(xp.complex128)
