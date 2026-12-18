"""UF-03-14 surface_backscatter: channel sigma0 and co-pol correlation from SPM or Oh 1992 (REQ-027, P1-A11)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..errors import SceneError
from ..types import MaterialRecord, ScatteringSpec
from .fresnel import check_incidence, fresnel_coefficients

ALPHA_EPS = 1e-12            # |alpha_pp| at or below this: no dielectric contrast, sigma0 = 0 and u = 1


@dataclass(frozen=True)
class SurfaceBackscatter:
    """Per-angle local-frame backscatter (UF-03-14 output)."""
    sigma0_hh: np.ndarray
    sigma0_vv: np.ndarray
    sigma0_hv: np.ndarray
    u_hh: np.ndarray
    u_vv: np.ndarray
    rho: np.ndarray


def bragg_coefficients(material: MaterialRecord, theta, xp=np) -> tuple[np.ndarray, np.ndarray]:
    """First-order SPM Bragg coefficients alpha_hh = R_s, alpha_vv = R_p (Hajnsek 2001 eq. 6.2)."""
    s2 = xp.sin(theta) ** 2
    if material.pec:
        return xp.full(theta.shape, -1.0 + 0j), (-(1.0 + s2) / xp.cos(theta) ** 2).astype(xp.complex128)
    e = complex(material.eps)
    c = xp.cos(theta)
    w = xp.sqrt(e - s2 + 0j)
    rs = (c - w) / (c + w)
    rp = (e - 1.0) * (s2 - e * (1.0 + s2)) / (e * c + w) ** 2
    return rs.astype(xp.complex128), rp.astype(xp.complex128)


def _unit(a, xp=np):
    mag = xp.abs(a)
    ok = mag > ALPHA_EPS
    return xp.where(ok, a / xp.where(ok, mag, 1.0), 1.0 + 0j).astype(xp.complex128)


def surface_backscatter(spec: ScatteringSpec, material: MaterialRecord, k_rad_per_m: float,
                        theta_loc, xp=np, phi_w=None) -> SurfaceBackscatter:
    """Local-frame sigma0_pq, unit phasors and co-pol correlation at local incidence angles (UF-03-14).

    SPM (1st order): sigma0_pp = 4 k^4 s^2 l^2 cos^4 |alpha_pp|^2 exp(-k^2 l^2 sin^2) (gaussian) or
    8 k^4 s^2 l^2 cos^4 |alpha_pp|^2 / (1 + 4 k^2 l^2 sin^2)^1.5 (exponential), sigma0_hv = 0, rho = u_hh conj(u_vv).
    Oh 1992: sqrt(p) = 1 - (2 theta/pi)^(1/(3 G0)) e^-ks, q = 0.23 sqrt(G0)(1 - e^-ks),
    g = 0.7 [1 - exp(-0.65 (ks)^1.8)], sigma0_vv = g cos^3 (G_v + G_h)/sqrt(p), hh = p vv, hv = q vv.

    Args:
        spec: ScatteringSpec (model spm | oh).
        material: MaterialRecord (UF-03-12).
        k_rad_per_m: wavenumber 2 pi f_c / c, rad/m.
        theta_loc: float64 [n], rad, in [0, pi/2).
        xp: array module (numpy or cupy).
        phi_w: float64 [n] rad, wind angle of each pair (bragg_wind only, P1-5; UF-03-17 computes it).
    Returns:
        SurfaceBackscatter with float64 sigma0 arrays (linear, >= 0) and complex128 u_hh, u_vv, rho.
    Raises:
        SceneError: angle out of range, Oh on a non-soil material, SPM without a correlation spectrum.
    """
    th = check_incidence(theta_loc, xp)
    k = float(k_rad_per_m)
    s = float(spec.rms_height_m)
    if spec.model == "bragg_wind":                  # P1-5 (REQ-046): 16 pi k^4 cos^4 |alpha|^2 Psi(2 k sin, phi_w)
        from .wind_sea import wind_sea_spectrum
        if phi_w is None:
            raise SceneError("bragg_wind needs the wind angle of each pair")
        a_hh, a_vv = bragg_coefficients(material, th, xp)
        kb = 2.0 * k * xp.sin(th)
        ok = kb > 0.0
        psi, _s, _d = wind_sea_spectrum(spec.u10_m_s, xp.where(ok, kb, 1.0), xp.asarray(phi_w, dtype=xp.float64), xp)
        base = 16.0 * np.pi * k ** 4 * xp.cos(th) ** 4 * xp.where(ok, psi, 0.0)
        m_hh, m_vv = xp.abs(a_hh), xp.abs(a_vv)
        hh = xp.where(m_hh > ALPHA_EPS, base * m_hh ** 2, 0.0)
        vv = xp.where(m_vv > ALPHA_EPS, base * m_vv ** 2, 0.0)
        u_hh, u_vv = _unit(a_hh, xp), _unit(a_vv, xp)
        return SurfaceBackscatter(hh.astype(xp.float64), vv.astype(xp.float64), xp.zeros(th.shape),
                                  u_hh, u_vv, u_hh * xp.conj(u_vv))
    if spec.model == "spm":
        if spec.corr_length_m is None or spec.correlation not in ("gaussian", "exponential"):
            raise SceneError("spm requires corr_length_m and correlation")
        l = float(spec.corr_length_m)
        a_hh, a_vv = bragg_coefficients(material, th, xp)
        sin2 = xp.sin(th) ** 2
        base = k ** 4 * s * s * l * l * xp.cos(th) ** 4
        if spec.correlation == "gaussian":
            wk = 4.0 * base * xp.exp(-(k * l) ** 2 * sin2)
        else:
            wk = 8.0 * base / (1.0 + 4.0 * (k * l) ** 2 * sin2) ** 1.5
        m_hh, m_vv = xp.abs(a_hh), xp.abs(a_vv)
        hh = xp.where(m_hh > ALPHA_EPS, wk * m_hh ** 2, 0.0)
        vv = xp.where(m_vv > ALPHA_EPS, wk * m_vv ** 2, 0.0)
        u_hh, u_vv = _unit(a_hh, xp), _unit(a_vv, xp)
        return SurfaceBackscatter(hh.astype(xp.float64), vv.astype(xp.float64), xp.zeros(th.shape),
                                  u_hh, u_vv, u_hh * xp.conj(u_vv))
    if spec.model != "oh":
        raise SceneError(f"unknown scattering model {spec.model!r}")
    if material.pec or material.name != "soil" or material.eps is None:
        raise SceneError("oh model requires soil")
    e = complex(material.eps)
    ks = k * s
    se = np.sqrt(e)
    g0 = abs((1.0 - se) / (1.0 + se)) ** 2
    rh, rv = fresnel_coefficients(e, th, xp=xp)
    sqrt_p = 1.0 - (2.0 * th / np.pi) ** (1.0 / (3.0 * g0)) * xp.exp(-ks)
    q = 0.23 * np.sqrt(g0) * (1.0 - xp.exp(-ks))
    g = 0.7 * (1.0 - xp.exp(-0.65 * ks ** 1.8))
    vv = g * xp.cos(th) ** 3 * (xp.abs(rv) ** 2 + xp.abs(rh) ** 2) / sqrt_p
    hh = sqrt_p ** 2 * vv
    hv = q * vv
    if spec.rho_hhvv is not None:
        rho0 = complex(spec.rho_hhvv)
        u_hh = xp.ones(th.shape, dtype=xp.complex128)
        u_vv = xp.full(th.shape, 1.0 + 0j if rho0 == 0 else (rho0 / abs(rho0)).conjugate(), dtype=xp.complex128)
        rho = xp.full(th.shape, rho0, dtype=xp.complex128)
    else:                                                    # SPM Bragg phase, |rho| = 1 (P1-A11)
        a_hh, a_vv = bragg_coefficients(material, th, xp)
        u_hh, u_vv = _unit(a_hh, xp), _unit(a_vv, xp)
        rho = u_hh * xp.conj(u_vv)
    return SurfaceBackscatter(hh.astype(xp.float64), vv.astype(xp.float64), hv.astype(xp.float64), u_hh, u_vv, rho)
