"""UF-03-23 bistatic_spm: first-order SPM bistatic scattering amplitudes (REQ-034, P1-A22).

Local bases: h_i = n x k_in, v_i = h_i x k_in, h_s = n x k_out, v_s = h_s x k_out (unit); the scattered field is
E_s = [h_s v_s] f [h_i.E, v_i.E]^T. The amplitudes are checked against the Maxwell perturbation solution
(evidence_pack/p1_raytracing/source_check/); the sign makes the backscatter limit equal the P1-2 channel amplitude.
"""
from __future__ import annotations

import numpy as np

from ..errors import SceneError
from ..types import MaterialRecord, ScatteringSpec
from .reflection import TANGENT_EPS, as_rows, tangent_fallback


def _unit_cross(n, k, xp):
    h = xp.cross(n, k)
    mag = xp.linalg.norm(h, axis=1, keepdims=True)
    ok = mag > TANGENT_EPS
    return xp.where(ok, h / xp.where(ok, mag, 1.0), tangent_fallback(n, xp))


def local_bases(normal, k_in, k_out, xp=np):
    """(h_i, v_i, h_s, v_s), each [n, 3]."""
    m = k_in.shape[0]
    n = as_rows(normal, m, xp)
    hi = _unit_cross(n, k_in, xp)
    hs = _unit_cross(n, k_out, xp)
    return hi, xp.cross(hi, k_in), hs, xp.cross(hs, k_out)


def spectrum(spec: ScatteringSpec, q, xp=np):
    """2-D roughness spectrum S(q) with integral S d2q = s^2."""
    s2, l = float(spec.rms_height_m) ** 2, float(spec.corr_length_m)
    if spec.correlation == "gaussian":
        return s2 * l * l / (4.0 * np.pi) * xp.exp(-(q * l) ** 2 / 4.0)
    if spec.correlation == "exponential":
        return s2 * l * l / (2.0 * np.pi) * (1.0 + (q * l) ** 2) ** -1.5
    raise SceneError("spm requires corr_length_m and correlation")


def bistatic_spm(spec: ScatteringSpec, material: MaterialRecord, k_rad_per_m: float, normal, k_in, k_out, xp=np):
    """First-order SPM amplitude matrix f [n, 2, 2] (rows h_s, v_s; columns h_i, v_i), |f|^2 = sigma0, and the bases.

    Pairs on the shadowed side (k_in . n >= 0 or k_out . n <= 0) give 0."""
    if spec.model != "spm" or spec.corr_length_m is None:
        raise SceneError("bistatic_spm needs an spm surface")
    ki = xp.asarray(k_in, dtype=xp.float64)
    ko = xp.asarray(k_out, dtype=xp.float64)
    m = ki.shape[0]
    n = as_rows(normal, m, xp)
    hi, vi, hs, vs = local_bases(n, ki, ko, xp)
    ci = -xp.sum(ki * n, axis=1)
    cs = xp.sum(ko * n, axis=1)
    ok = (ci > 0.0) & (cs > 0.0)
    ci = xp.clip(ci, 1e-12, 1.0)
    cs = xp.clip(cs, 1e-12, 1.0)
    ti = ki + ci[:, None] * n                              # tangential parts
    ts = ko - cs[:, None] * n
    si = xp.sqrt(xp.maximum(1.0 - ci * ci, 0.0))
    ss = xp.sqrt(xp.maximum(1.0 - cs * cs, 0.0))
    # azimuth between incidence and scattering planes; h = n x t / |t| is the tangent turned by 90 degrees
    cphi = xp.sum(hi * hs, axis=1)
    sphi = xp.sum(xp.cross(hi, hs) * n, axis=1)
    if material.pec:
        ahh, avh, ahv, avv = cphi, sphi / cs, sphi / ci, (si * ss - cphi) / (ci * cs)
    else:
        e = complex(material.eps)
        wi = xp.sqrt(e - si * si + 0j)
        ws = xp.sqrt(e - ss * ss + 0j)
        ahh = (e - 1.0) * cphi / ((cs + ws) * (ci + wi))
        avh = (e - 1.0) * sphi * ws / ((e * cs + ws) * (ci + wi))
        ahv = (e - 1.0) * sphi * wi / ((cs + ws) * (e * ci + wi))
        avv = (e - 1.0) * (e * si * ss - wi * ws * cphi) / ((e * cs + ws) * (e * ci + wi))
    q = k_rad_per_m * xp.linalg.norm(ts - ti, axis=1)
    g = xp.sqrt(16.0 * np.pi * k_rad_per_m ** 4 * ci ** 2 * cs ** 2 * spectrum(spec, q, xp))
    g = -xp.where(ok, g, 0.0)
    f = xp.empty((m, 2, 2), dtype=xp.complex128)
    f[:, 0, 0], f[:, 0, 1], f[:, 1, 0], f[:, 1, 1] = g * ahh, g * ahv, g * avh, g * avv
    return f, (hi, vi, hs, vs)
