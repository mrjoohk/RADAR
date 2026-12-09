"""UF-03-15 polarization_frame: local incidence angle and radar-to-local basis rotation (REQ-030).

Convention (uf.md IF-03 P1-2 header): k = -los (radar -> scatterer), h = z x k / |z x k|, v = h x k,
h_l = n x k / |n x k|, v_l = h_l x k, BSA on transmit and receive. S_radar = Q S_loc Q^T with
Q = [[h.h_l, h.v_l], [v.h_l, v.v_l]] = [[cos b, -sin b], [sin b, cos b]], b = atan2(k.(h_l x h), h.h_l).
"""
from __future__ import annotations

import numpy as np

from ..errors import SignalError

PARALLEL_EPS = 1e-12
EAST = (1.0, 0.0, 0.0)
UP = (0.0, 0.0, 1.0)


def _unit_rows(a, fallback, xp):
    mag = xp.linalg.norm(a, axis=1)
    ok = (mag >= PARALLEL_EPS)[:, None]
    return xp.where(ok, a / xp.where(ok, mag[:, None], 1.0), fallback)


def polarization_frame(normal, los_unit, xp=np):
    """theta_loc, rotation angle beta and front-facing mask for each line of sight (UF-03-15).

    Args:
        normal: float64 [3], unit face normal (front side).
        los_unit: float64 [n, 3], scatterer -> radar unit vectors.
        xp: array module (numpy or cupy).
    Returns:
        theta_loc float64 [n] rad (pi/2 for back-facing pairs), beta_rad float64 [n] in (-pi, pi]
        (0 for back-facing pairs), front bool [n] (n . los > 0).
    Raises:
        SignalError: shape mismatch or non-finite input.
    """
    n = np.asarray(normal, dtype=np.float64)
    los = xp.asarray(los_unit, dtype=xp.float64)
    if n.shape != (3,) or los.ndim != 2 or los.shape[1] != 3 or not (np.all(np.isfinite(n))
                                                                       and bool(xp.all(xp.isfinite(los)))):
        raise SignalError("polarization frame input shape mismatch")
    nd = xp.asarray(n)
    cos_t = los @ nd
    front = cos_t > 0.0
    theta = xp.full(cos_t.shape, np.pi / 2)
    beta = xp.zeros(cos_t.shape)
    if not bool(xp.any(front)):
        return theta, beta, front
    lf = los[front]
    theta[front] = xp.arccos(xp.minimum(cos_t[front], 1.0))
    k = -lf
    h = _unit_rows(xp.cross(xp.asarray(UP), k), xp.asarray(EAST), xp)        # nadir line of sight: h = East
    hl = _unit_rows(xp.cross(nd, k), h, xp)                                   # normal incidence: h_l = h
    beta[front] = xp.arctan2(xp.sum(k * xp.cross(hl, h), axis=1), xp.sum(h * hl, axis=1))
    return theta, beta, front
