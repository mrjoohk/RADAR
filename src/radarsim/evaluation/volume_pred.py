"""IF-08 P1-5 independent predictors (REQ-044 ~ REQ-047; P15-D8).

UF-08-39 predict_volume_sigma0   UF-08-40 predict_rvog_coherence   UF-08-41 predict_wind_sea_sigma0
UF-08-43 measure_volume_shadow_zones

Independence rule: no import from radarsim.scattering, radarsim.scene, radarsim.signal or radarsim.config. The
Elfouhaily et al. (1997) spectrum is transcribed here a second time from the paper (equation numbers in
`evidence_pack/p1_volume/source_check/elfouhaily1997_check.md`), written as a separate code path from UF-03-24; the
two transcriptions are compared in tests/unit/test_bragg_wind_sea.py. Bragg coefficients come from surface_ref.
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError
from .surface_ref import _bragg

_G = 9.81
_KM = 370.0
_CM = 0.23
_OMEGA_C = 0.84
_W_HV = 1.0 / 3.0


# ------------------------------------------------------------------ UF-08-39
def predict_volume_sigma0(h_v, kappa_np_per_m: float, gamma0_v: float, channel: str, theta_n, alpha, alpha_r,
                          theta_i, sigma0_ground) -> tuple[np.ndarray, np.ndarray]:
    """Sloped-layer canopy sigma0 on the image grid and the two-way transmissivity (UF-08-39).

    sigma0_h = gamma0_v w (cos theta_n / cos alpha)(1 - tau^2) + tau^2 sigma0_ground,
    tau^2 = exp(-2 kappa h_v cos alpha / cos theta_n), w = 1 (HH, VV), 1/3 (HV, VH);
    sigma0_img = sigma0_h F, F = sin theta_i cos alpha_r / sin(theta_i - alpha_r).

    Args:
        h_v: float64 [n] m > 0; kappa_np_per_m > 0; gamma0_v linear > 0; channel HH | HV | VH | VV.
        theta_n, alpha, alpha_r, theta_i: float64 [n] rad (local incidence, slope, its range component, grid incidence).
        sigma0_ground: float64 [n] linear >= 0.
    Returns:
        (sigma0_img float64 [n] linear, tau2 float64 [n]); NaN where theta_n >= pi/2 or theta_i - alpha_r <= 0.
    Raises:
        EvaluationError: shape mismatch, unknown channel, non-positive parameters.
    """
    if channel not in ("HH", "HV", "VH", "VV"):
        raise EvaluationError("volume", f"unknown channel {channel!r}")
    if not (kappa_np_per_m > 0.0 and gamma0_v > 0.0):
        raise EvaluationError("volume", "extinction and reflectivity must be > 0")
    arr = [np.atleast_1d(np.asarray(a, dtype=np.float64)) for a in (h_v, theta_n, alpha, alpha_r, theta_i, sigma0_ground)]
    shape = arr[0].shape
    if any(a.shape != shape for a in arr):
        raise EvaluationError("volume", "shape mismatch")
    hv, tn, al, ar, ti, sg = arr
    w = _W_HV if channel in ("HV", "VH") else 1.0
    ok = (tn < math.pi / 2) & (ti - ar > 0.0)
    ctn = np.where(ok, np.cos(tn), 1.0)
    tau2 = np.exp(-2.0 * kappa_np_per_m * hv * np.cos(al) / ctn)
    s_h = gamma0_v * w * (ctn / np.cos(al)) * (1.0 - tau2) + tau2 * sg
    f = np.sin(ti) * np.cos(ar) / np.where(ok, np.sin(ti - ar), 1.0)
    return np.where(ok, s_h * f, np.nan), np.where(ok, tau2, np.nan)


# ------------------------------------------------------------------ UF-08-40
def predict_rvog_coherence(h_v: float, kappa_np_per_m: float, theta_n: float, alpha: float, k_z: float,
                           mu: float) -> tuple[complex, float]:
    """RVoG volume coherence with ground-to-volume ratio mu and its phase-centre height (UF-08-40).

    gamma_v = int_0^h e^{i kz z} e^{a z} dz / int_0^h e^{a z} dz, a = 2 kappa cos(alpha) / cos(theta_n);
    gamma = (gamma_v + mu) / (1 + mu); h_c = arg(gamma) / k_z (NaN for k_z = 0).
    """
    vals = (h_v, kappa_np_per_m, theta_n, alpha, k_z, mu)
    if not all(math.isfinite(v) for v in vals) or h_v <= 0 or kappa_np_per_m < 0 or k_z < 0 or mu < 0:
        raise EvaluationError("rvog", "invalid RVoG parameters")
    a = 2.0 * kappa_np_per_m * math.cos(alpha) / math.cos(theta_n)
    if k_z == 0.0:
        gv = 1.0 + 0j
    elif a == 0.0:
        gv = (np.exp(1j * k_z * h_v) - 1.0) / (1j * k_z * h_v)
    elif a * h_v > 700.0:                       # divide numerator and denominator by e^{a h}
        gv = a * (np.exp(1j * k_z * h_v) - np.exp(-a * h_v)) / ((a + 1j * k_z) * (1.0 - np.exp(-a * h_v)))
    else:
        gv = a * np.expm1((a + 1j * k_z) * h_v) / ((a + 1j * k_z) * math.expm1(a * h_v))   # small kappa
    g = complex((gv + mu) / (1.0 + mu))
    return g, (float(np.angle(g)) / k_z if k_z > 0.0 else float("nan"))


# ------------------------------------------------------------------ UF-08-41
def _elfouhaily_reference(u10: float, kk: np.ndarray, phi: np.ndarray) -> np.ndarray:
    """Independent transcription of Elfouhaily et al. (1997): Psi(k, phi) [m^4]."""
    ustar = u10 * math.sqrt(1e-3 * (0.8 + 0.065 * u10))                 # eq. (61) with Wu (1982)
    kp = _G * _OMEGA_C ** 2 / (u10 * u10)                                 # eq. (3) list: k_p = k_0 Omega^2
    speed = lambda q: np.sqrt((_G / q) * (1.0 + (q / _KM) ** 2))         # noqa: E731, eq. (24)
    cp = float(speed(np.array([kp]))[0])
    ratio = np.sqrt(kk / kp)
    big_gamma = np.exp(-((ratio - 1.0) ** 2) / (2.0 * (0.08 * (1.0 + 4.0 / _OMEGA_C ** 3)) ** 2))
    jp = 1.7 ** big_gamma                                                 # gamma = 1.7 for Omega_c = 0.84
    lpm = np.exp(-(5.0 / 4.0) * (kp / kk) ** 2)
    c = speed(kk)
    bl = 0.5 * (6e-3 * math.sqrt(_OMEGA_C)) * (cp / c) * lpm * jp * np.exp(-(_OMEGA_C / math.sqrt(10.0)) * (ratio - 1.0))
    am = 1e-2 * (1.0 + (3.0 if ustar > _CM else 1.0) * math.log(ustar / _CM))
    bh = 0.5 * am * (_CM / c) * np.exp(-0.25 * (kk / _KM - 1.0) ** 2)
    delta = np.tanh(math.log(2.0) / 4.0 + 4.0 * (c / cp) ** 2.5 + 0.13 * (ustar / _CM) * (_CM / c) ** 2.5)
    return (bl + bh) / kk ** 4 * (1.0 + delta * np.cos(2.0 * phi)) / (2.0 * math.pi)


def predict_wind_sea_sigma0(u10_m_s: float, eps, k_rad_per_m: float, theta, phi_w, channel: str,
                            spectrum=None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """First-order Bragg sigma0 of a wind sea (UF-08-41): 16 pi k^4 cos^4 |alpha_pq|^2 Psi(2 k sin theta, phi_w).

    Args:
        u10_m_s: wind speed, m/s, in [2, 20]; eps: complex permittivity (UF-08-25) or "pec".
        k_rad_per_m: radar wavenumber; theta, phi_w: float64 [n] rad; channel HH | HV | VH | VV.
        spectrum: test-only override, callable (k [n], phi [n]) -> Psi [n] (the Gaussian convention check).
    Returns:
        (sigma0 float64 [n] linear, k_bragg float64 [n], psi float64 [n]); NaN outside 20-70 deg (unless spectrum).
    Raises:
        EvaluationError: U10 out of range, shape mismatch, unknown channel.
    """
    if not (2.0 <= u10_m_s <= 20.0):
        raise EvaluationError("water", "u10 out of range")
    if channel not in ("HH", "HV", "VH", "VV"):
        raise EvaluationError("water", f"unknown channel {channel!r}")
    th = np.atleast_1d(np.asarray(theta, dtype=np.float64))
    ph = np.atleast_1d(np.asarray(phi_w, dtype=np.float64))
    if th.shape != ph.shape:
        raise EvaluationError("water", "shape mismatch")
    kb = 2.0 * k_rad_per_m * np.sin(th)
    if th.size == 0:
        return th.copy(), kb, th.copy()
    valid = np.ones(th.shape, bool) if spectrum is not None else (th >= np.radians(20.0)) & (th <= np.radians(70.0))
    psi = spectrum(kb, ph) if spectrum is not None else _elfouhaily_reference(u10_m_s, np.where(valid, kb, 1.0), ph)
    rs, rp = _bragg(eps, np.where(valid, th, 0.5))
    if channel in ("HV", "VH"):
        a2 = np.zeros(th.shape)
    else:
        a2 = np.abs(rs if channel == "HH" else rp) ** 2
    s0 = 16.0 * math.pi * k_rad_per_m ** 4 * np.cos(th) ** 4 * a2 * psi
    return np.where(valid, s0, np.nan), kb, np.where(valid, psi, np.nan)


# ------------------------------------------------------------------ UF-08-43
def _lin(db):
    v = np.asarray(db, dtype=np.float64)
    return np.where(v <= -200.0, 1e-20, 10.0 ** (v / 10.0))


def measure_volume_shadow_zones(beta0_db, x_m, y_m, back_y_m: float, x_range_m, height_m: float, volume_far_y_m: float,
                                h_v: float, theta_i: float, ground_res_m: float, az_res_m: float,
                                open_near_m: float = 25.0) -> dict:
    """Mean beta0 of the fully shadowed and the open canopy zones behind a box building (UF-08-43, REQ-047).

    The radar looks towards -y; ground distance behind the back wall d = back_y_m - y. Dark zone
    d in [2 ground cells, (H - h_v / sin^2 theta) tan theta - 2 ground cells]; open zone
    d in [open_near_m, (back_y_m - volume_far_y_m) - (h_v cot theta + 2 ground cells)]; azimuth inside the building
    extent by 2 azimuth cells.
    Returns:
        {dark_mean_db, open_mean_db, n_dark, n_open} or {"skipped": reason}.
    """
    b = np.asarray(beta0_db)
    x = np.asarray(x_m, dtype=np.float64)
    y = np.asarray(y_m, dtype=np.float64)
    if b.shape != (y.size, x.size):
        raise EvaluationError("volume_shadow", "shape mismatch")
    dark_far = (height_m - h_v / math.sin(theta_i) ** 2) * math.tan(theta_i) - 2.0 * ground_res_m
    if dark_far <= 2.0 * ground_res_m:
        return {"skipped": "no fully shadowed zone"}
    open_far = (back_y_m - volume_far_y_m) - (h_v / math.tan(theta_i) + 2.0 * ground_res_m)
    d = back_y_m - y
    ax = (x >= x_range_m[0] + 2.0 * az_res_m) & (x <= x_range_m[1] - 2.0 * az_res_m)
    dark = ((d >= 2.0 * ground_res_m) & (d <= dark_far))[:, None] & ax[None, :]
    opn = ((d >= open_near_m) & (d <= open_far))[:, None] & ax[None, :]
    nd, no = int(dark.sum()), int(opn.sum())
    if nd < 100 or no < 100:
        return {"skipped": "too few zone pixels"}
    lin = _lin(b)
    return {"dark_mean_db": 10.0 * math.log10(float(lin[dark].mean())),
            "open_mean_db": 10.0 * math.log10(float(lin[opn].mean())), "n_dark": nd, "n_open": no}
