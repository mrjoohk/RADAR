"""UF-08-26 reference_surface_backscatter and UF-08-27 reference_orientation (REQ-027, REQ-030, P12-D8).

Independence rule: no import from radarsim.scattering, radarsim.scene or radarsim.config. Fresnel, first-order
SPM, Oh 1992 and the BSA basis change are written here again from REQ-026/REQ-027 and the IF-03 P1-2 header.
The orientation prediction has two paths that share neither the rotation matrix nor the slope formula:
path 1 rotates the local covariance with a basis built from dot products, path 2 is Lee et al. 2000's slope
formula tan(theta_or) = tan(omega) / (-tan(eta) cos(phi) + sin(phi)).
"""
from __future__ import annotations

import numpy as np

from ..errors import EvaluationError

_Z = np.array([0.0, 0.0, 1.0])
_E = np.array([1.0, 0.0, 0.0])
_TINY = 1e-12
_VERTICAL = 1e-6


def _angles(theta) -> np.ndarray:
    t = np.atleast_1d(np.asarray(theta, dtype=float))
    if t.size and (not np.isfinite(t).all() or (t < 0).any() or (t >= np.pi / 2).any()):
        raise EvaluationError("surface_model", "incidence out of range")
    return t


def _fresnel(eps: complex, t: np.ndarray):
    mu = np.cos(t)
    root = np.sqrt(eps - (1.0 - mu * mu) + 0j)
    return (mu - root) / (mu + root), (eps * mu - root) / (eps * mu + root)


def _bragg(eps, t: np.ndarray):
    sn2 = np.sin(t) ** 2
    if isinstance(eps, str):
        return -np.ones(t.shape, complex), -(1.0 + sn2) / (1.0 - sn2) + 0j
    rs, _ = _fresnel(eps, t)
    root = np.sqrt(eps - sn2 + 0j)
    rp = (eps - 1.0) * (sn2 - eps * (1.0 + sn2)) / (eps * np.cos(t) + root) ** 2
    return rs, rp


def _phasor(z):
    r = np.abs(z)
    return np.where(r > _TINY, z / np.where(r > _TINY, r, 1.0), 1.0 + 0j)


def reference_surface_backscatter(spec, eps, k_rad_per_m: float, theta_loc) -> dict:
    """Reference sigma0_hh, sigma0_vv, sigma0_hv (linear) and co-pol correlation rho (UF-08-26).

    Args:
        spec: ScatteringSpec (spm | oh).
        eps: complex eps' - j eps'' or "pec".
        k_rad_per_m: wavenumber, rad/m.
        theta_loc: rad [n] in [0, pi/2).
    Returns:
        dict sigma0_hh, sigma0_vv, sigma0_hv (float64 [n]) and rho (complex128 [n]).
    Raises:
        EvaluationError: angle out of range, Oh without a dielectric soil.
    """
    t = _angles(theta_loc)
    k, s = float(k_rad_per_m), float(spec.rms_height_m)
    if spec.model == "spm":
        l = float(spec.corr_length_m)
        kl2 = (k * l * np.sin(t)) ** 2
        pref = (k ** 2 * s * l * np.cos(t) ** 2) ** 2
        spectrum = 4.0 * pref * np.exp(-kl2) if spec.correlation == "gaussian" else 8.0 * pref / (1.0 + 4.0 * kl2) ** 1.5
        rs, rp = _bragg(eps, t)
        hh = np.where(np.abs(rs) > _TINY, spectrum * np.abs(rs) ** 2, 0.0)
        vv = np.where(np.abs(rp) > _TINY, spectrum * np.abs(rp) ** 2, 0.0)
        return {"sigma0_hh": hh, "sigma0_vv": vv, "sigma0_hv": np.zeros_like(hh),
                "rho": _phasor(rs) * np.conj(_phasor(rp))}
    if isinstance(eps, str):
        raise EvaluationError("surface_model", "oh requires dielectric soil")
    ks = k * s
    n_eff = np.sqrt(complex(eps))
    gamma0 = abs((1.0 - n_eff) / (1.0 + n_eff)) ** 2
    rh, rv = _fresnel(complex(eps), t)
    root_p = 1.0 - np.power(2.0 * t / np.pi, 1.0 / (3.0 * gamma0)) * np.exp(-ks)
    vv = 0.7 * (1.0 - np.exp(-0.65 * ks ** 1.8)) * np.cos(t) ** 3 * (np.abs(rh) ** 2 + np.abs(rv) ** 2) / root_p
    hh = root_p * root_p * vv
    hv = 0.23 * np.sqrt(gamma0) * (1.0 - np.exp(-ks)) * vv
    if spec.rho_hhvv is not None:
        rho = np.full(t.shape, complex(spec.rho_hhvv))
    else:
        rs, rp = _bragg(complex(eps), t)
        rho = _phasor(rs) * np.conj(_phasor(rp))
    return {"sigma0_hh": hh, "sigma0_vv": vv, "sigma0_hv": hv, "rho": rho}


def reference_basis_rotation(normal, los_unit) -> np.ndarray:
    """Q = [[h.h_l, h.v_l], [v.h_l, v.v_l]] per line of sight, from the basis vectors themselves (path 1)."""
    n = np.asarray(normal, float)
    los = np.atleast_2d(np.asarray(los_unit, float))
    q = np.empty((len(los), 2, 2))
    for i, l in enumerate(los):
        kk = -l
        h = np.cross(_Z, kk)
        h = _E.copy() if np.linalg.norm(h) < _TINY else h / np.linalg.norm(h)
        v = np.cross(h, kk)
        hl = np.cross(n, kk)
        hl = h.copy() if np.linalg.norm(hl) < _TINY else hl / np.linalg.norm(hl)
        vl = np.cross(hl, kk)
        q[i] = [[h @ hl, h @ vl], [v @ hl, v @ vl]]
    return q


def reference_orientation(normal, cells_m, p_center_m, spec, eps, k_rad_per_m: float):
    """Radar-basis channel sigma0 (path 1) and Lee 2000 orientation angle (path 2) per cell (UF-08-27).

    Args:
        normal: [3] unit face normal; cells_m: [n, 3] ENU cell positions; p_center_m: [3] aperture-centre position.
        spec: ScatteringSpec; eps: complex or "pec"; k_rad_per_m: rad/m.
    Returns:
        (sigma0_radar {hh, vv, hv: float64 [n]}, theta_or_pred_rad float64 [n] in (-pi, pi],
         slopes {omega, eta, phi: float64 [n] rad}); back-facing cells are NaN; vertical faces give NaN theta_or.
    """
    n = np.asarray(normal, float)
    cells = np.asarray(cells_m, float).reshape(-1, 3)
    m = len(cells)
    out = {c: np.full(m, np.nan) for c in ("hh", "vv", "hv")}
    theta_or = np.full(m, np.nan)
    slopes = {c: np.full(m, np.nan) for c in ("omega", "eta", "phi")}
    if m == 0:
        return out, theta_or, slopes
    d = np.asarray(p_center_m, float)[None, :] - cells
    los = d / np.linalg.norm(d, axis=1)[:, None]
    cos_loc = los @ n
    ok = cos_loc > 0.0
    if not ok.any():
        return out, theta_or, slopes
    # path 1: rotate the local covariance (hh, hv, vv) linearly into the radar basis
    loc = reference_surface_backscatter(spec, eps, k_rad_per_m, np.arccos(np.minimum(cos_loc[ok], 1.0)))
    q = reference_basis_rotation(n, los[ok])
    for j, i in enumerate(np.flatnonzero(ok)):
        hh, vv, hv = loc["sigma0_hh"][j], loc["sigma0_vv"][j], loc["sigma0_hv"][j]
        x = loc["rho"][j] * np.sqrt(hh * vv)
        cov = np.array([[hh, 0.0, x], [0.0, hv, 0.0], [np.conj(x), 0.0, vv]], dtype=complex)
        Q = q[j]
        rows = {}
        for name, (p, r) in (("hh", (0, 0)), ("hv", (0, 1)), ("vv", (1, 1))):
            rows[name] = np.array([Q[p, 0] * Q[r, 0], Q[p, 0] * Q[r, 1] + Q[p, 1] * Q[r, 0], Q[p, 1] * Q[r, 1]])
        for name, row in rows.items():
            out[name][i] = float(np.real(row @ cov @ np.conj(row)))
    # path 2: Lee et al. 2000 slope formula
    kk = -los
    nz = float(n @ _Z)
    for i in np.flatnonzero(ok):
        a = np.cross(kk[i], _Z)
        a /= np.linalg.norm(a)
        r = np.array([kk[i, 0], kk[i, 1], 0.0])
        r /= np.linalg.norm(r)
        phi = float(np.arccos(np.clip(los[i] @ _Z, -1.0, 1.0)))
        slopes["phi"][i] = phi
        if nz <= _VERTICAL:
            continue
        tw, te = -(n @ a) / nz, -(n @ r) / nz
        slopes["omega"][i], slopes["eta"][i] = np.arctan(tw), np.arctan(te)
        theta_or[i] = np.arctan2(tw, -te * np.cos(phi) + np.sin(phi))
    return out, theta_or, slopes
