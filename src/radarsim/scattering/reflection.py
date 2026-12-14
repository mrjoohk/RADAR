"""UF-03-22 coherent_reflection: specular reflection of a material face with roughness loss (REQ-033, P1-A21)."""
from __future__ import annotations

import numpy as np

from ..errors import SignalError
from ..types import MaterialRecord
from .fresnel import fresnel_coefficients

TANGENT_EPS = 1e-9
THETA_MAX = np.pi / 2 - 1e-9


def tangent_fallback(n, xp=np):
    """Unit tangent n x East (n x North where |n . East| > 0.9) for a direction along the normal."""
    east = xp.asarray([1.0, 0.0, 0.0])
    north = xp.asarray([0.0, 1.0, 0.0])
    ref = xp.where(xp.abs(n[:, :1]) > 0.9, north[None], east[None])
    t = xp.cross(n, ref)
    return t / xp.linalg.norm(t, axis=1, keepdims=True)


def as_rows(v, n: int, xp=np):
    """float64 [n, 3] view of a [3] or [n, 3] vector."""
    a = xp.asarray(v, dtype=xp.float64)
    return xp.broadcast_to(a[None], (n, 3)) if a.ndim == 1 else a


def coherent_reflection(material: MaterialRecord, rms_height_m: float, k_rad_per_m: float, normal, k_in, xp=np):
    """Gamma_s, Gamma_p, reflected direction and the local basis of a specular reflection.

    E_r = Gamma_s (s.E) s + Gamma_p (p_in.E) p_out with s = k_in x n / |.|, p = s x k,
    Gamma = R(theta) exp(-2 (k s cos theta)^2).

    Args:
        material: MaterialRecord (eps or pec); rms_height_m >= 0 (0 for a smooth face).
        normal: [3] or [n, 3] unit; k_in: [n, 3] unit propagation directions with k_in . n < 0.
    Returns:
        (gamma_s, gamma_p, k_out, s_hat, p_in, p_out).
    Raises:
        SignalError: reflection from the back side.
    """
    kin = xp.asarray(k_in, dtype=xp.float64)
    m = kin.shape[0]
    n = as_rows(normal, m, xp)
    c = -xp.sum(kin * n, axis=1)
    if m and float(c.min()) <= 0.0:
        raise SignalError("reflection from back side")
    th = xp.minimum(xp.arccos(xp.minimum(c, 1.0)), THETA_MAX)
    rs, rp = fresnel_coefficients(1.0 if material.eps is None else material.eps, th, pec=material.pec, xp=xp)
    f = xp.exp(-2.0 * (k_rad_per_m * rms_height_m * c) ** 2)
    s = xp.cross(kin, n)
    mag = xp.linalg.norm(s, axis=1, keepdims=True)
    ok = mag > TANGENT_EPS
    s = xp.where(ok, s / xp.where(ok, mag, 1.0), tangent_fallback(n, xp) if m else s)
    kout = kin + 2.0 * c[:, None] * n
    return f * rs, f * rp, kout, s, xp.cross(s, kin), xp.cross(s, kout)


def reflect_field(E, gamma_s, gamma_p, s_hat, p_in, p_out, xp=np):
    """Reflected field [n, 3, q] of incident field columns E [n, 3, q]."""
    es = xp.einsum("ni,niq->nq", s_hat, E)
    ep = xp.einsum("ni,niq->nq", p_in, E)
    return (gamma_s[:, None] * es)[:, None, :] * s_hat[:, :, None] + (gamma_p[:, None] * ep)[:, None, :] * p_out[:, :, None]
