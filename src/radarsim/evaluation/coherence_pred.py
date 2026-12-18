"""IF-08 P1-3 (2026-12-05) independent predictions of speckle correlation and pair coherence.

UF-08-16 predict_subaperture_coherence     UF-08-17 predict_intensity_autocovariance
UF-08-18 predict_pair_coherence            UF-08-19 predict_microcluster_coherence

Independence rule: windows come from evaluation._physics (own re-implementation); nothing here imports
IF-04/05/06 modules or radarsim.windows. The azimuth spectrum of a pixel is H(ψ) = sinc²(L_a sinψ/λ)
(two-way amplitude pattern, sinc x = sin πx/πx) × window × sub-aperture indicator.
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError
from . import _physics as ph

C = ph.C


def _finite(*vals) -> bool:
    return all(math.isfinite(float(v)) for v in vals)


def _window(spec: dict, u: np.ndarray) -> np.ndarray:
    return ph.window_on_band(spec.get("kind", "uniform"), u, spec.get("nbar"), spec.get("sll_db"))


def _h_az(psi: np.ndarray, antenna_length_m: float, wavelength_m: float, az_window: dict, center: float,
          width: float) -> np.ndarray:
    g = np.sinc(antenna_length_m * np.sin(psi) / wavelength_m) ** 2
    return g * _window(az_window, (psi - center) / width)


def _check_sub(sub, metric: str) -> tuple:
    c, w = float(sub.center_rad), float(sub.width_rad)
    if not (_finite(c, w) and w > 0):
        raise EvaluationError(metric, "sub-aperture width must be > 0 and finite")
    return c, w


# ------------------------------------------------------------------ UF-08-16
def predict_subaperture_coherence(antenna_length_m: float, wavelength_m: float, az_window: dict, sub1, sub2,
                                  n_samples: int = 8192) -> float:
    """γ = |∫H₁H₂ dψ| / √(∫H₁² dψ ∫H₂² dψ) on the union of the two sub-apertures (trapezoid)."""
    metric = "subaperture_prediction"
    if not (_finite(antenna_length_m, wavelength_m) and antenna_length_m > 0 and wavelength_m > 0):
        raise EvaluationError(metric, "antenna length and wavelength must be > 0")
    c1, w1 = _check_sub(sub1, metric)
    c2, w2 = _check_sub(sub2, metric)
    lo = min(c1 - w1 / 2, c2 - w2 / 2)
    hi = max(c1 + w1 / 2, c2 + w2 / 2)
    psi = np.linspace(lo, hi, max(4096, int(n_samples)))
    h1 = _h_az(psi, antenna_length_m, wavelength_m, az_window, c1, w1)
    h2 = _h_az(psi, antenna_length_m, wavelength_m, az_window, c2, w2)
    num = abs(float(np.trapezoid(h1 * h2, psi)))
    den = math.sqrt(float(np.trapezoid(h1 * h1, psi)) * float(np.trapezoid(h2 * h2, psi)))
    if den == 0.0:
        raise EvaluationError(metric, "empty sub-aperture spectrum")
    g = num / den
    return 0.0 if g <= 1e-12 else min(1.0, g)


# ------------------------------------------------------------------ UF-08-17
def _norm_autocorr(k: np.ndarray, p: np.ndarray, delta: np.ndarray) -> np.ndarray:
    """R(Δ) = Σ p(K) e^{jKΔ} / Σ p(K) for midpoint samples K."""
    return (np.exp(1j * np.outer(delta, k)) @ p) / p.sum()


def predict_intensity_autocovariance(bandwidth_hz: float, f_c_hz: float, incidence_rad: float,
                                     antenna_length_m: float, processed_aperture_rad: float, range_window: dict,
                                     az_window: dict, spacing_m: tuple, lags_px: list,
                                     n_samples: int = 20_000) -> np.ndarray:
    """|R_h(Δ)|² = |R_r(Δ_row) R_a(Δ_col)|²; rows = ground range (K = 4πf sinθ/c, |W_r|²), columns =
    azimuth (K = 2k sinψ, |H(ψ)|² inside the processed aperture). Grid rows/columns along range/azimuth."""
    metric = "autocovariance_prediction"
    sr, sa = (float(s) for s in spacing_m)
    if not (_finite(bandwidth_hz, f_c_hz, incidence_rad, antenna_length_m, processed_aperture_rad, sr, sa)
            and sr > 0 and sa > 0 and bandwidth_hz > 0 and f_c_hz > 0 and processed_aperture_rad > 0
            and 0 < incidence_rad < math.pi / 2):
        raise EvaluationError(metric, "invalid geometry or spacing")
    n = int(n_samples)
    u = (np.arange(n) + 0.5) / n - 0.5                    # midpoints of the normalised band
    k_r = 4.0 * math.pi * (u * bandwidth_hz) * math.sin(incidence_rad) / C
    p_r = _window(range_window, u) ** 2
    lam = C / f_c_hz
    psi = u * processed_aperture_rad
    k_a = 2.0 * (2.0 * math.pi / lam) * np.sin(psi)
    p_a = _h_az(psi, antenna_length_m, lam, az_window, 0.0, processed_aperture_rad) ** 2
    lags = np.asarray(lags_px, dtype=np.float64).reshape(-1, 2)
    rr = _norm_autocorr(k_r, p_r, lags[:, 0] * sr)
    ra = _norm_autocorr(k_a, p_a, lags[:, 1] * sa)
    return np.clip(np.abs(rr * ra) ** 2, 0.0, 1.0)


# ------------------------------------------------------------------ UF-08-18
def predict_pair_coherence(bandwidth_hz: float, f_c_hz: float, slant_range_m: float, look_rad: float,
                           local_incidence_rad: float, b_perp_m: float, d_n_m: float, snr_a: float, snr_b: float,
                           sigma_los_m: float, canopy: dict | None = None) -> dict:
    """γ = γ_geo·γ_vol·γ_snr·γ_tmp (uniform range window, spectral-shift model).

    P1-5 (UF-08-18 revision): canopy = {h_v, kappa_np_per_m, mu} of a volume region replaces γ_vol by the RVoG
    coherence |γ| (UF-08-40) and adds volume_complex and phase_center_height_m."""
    metric = "pair_prediction"
    vals = (bandwidth_hz, f_c_hz, slant_range_m, look_rad, local_incidence_rad, b_perp_m, d_n_m, sigma_los_m)
    if not _finite(*vals) or any(v < 0 for v in vals) or bandwidth_hz <= 0 or f_c_hz <= 0 or slant_range_m <= 0:
        raise EvaluationError(metric, "inputs must be finite and non-negative")
    if not (0 < look_rad < math.pi / 2 and 0 < local_incidence_rad < math.pi / 2):
        raise EvaluationError(metric, "angles must be in (0, pi/2)")
    for s in (snr_a, snr_b):
        if math.isnan(s) or s <= 0:
            raise EvaluationError(metric, "SNR must be > 0 or inf")
    lam = C / f_c_hz
    tan_t = math.tan(local_incidence_rad)
    b_crit = bandwidth_hz * slant_range_m * tan_t / f_c_hz
    above = b_perp_m >= b_crit
    geo = 0.0 if above else max(0.0, 1.0 - f_c_hz * b_perp_m / (slant_range_m * tan_t * bandwidth_hz))
    k_z = 4.0 * math.pi * b_perp_m / (lam * slant_range_m * math.sin(look_rad))
    x = k_z * d_n_m / 2.0
    vol = 1.0 if x == 0.0 else abs(math.sin(x) / x)
    extra = {}
    if canopy is not None:
        from .volume_pred import predict_rvog_coherence
        g, hc = predict_rvog_coherence(canopy["h_v"], canopy["kappa_np_per_m"], local_incidence_rad, 0.0, k_z,
                                       canopy["mu"])
        vol = abs(g)
        extra = {"volume_complex": [g.real, g.imag], "phase_center_height_m": hc}
    snr = 1.0 / math.sqrt((1.0 + 1.0 / snr_a) * (1.0 + 1.0 / snr_b))
    tmp = math.exp(-0.5 * (4.0 * math.pi / lam) ** 2 * sigma_los_m ** 2)
    return {"geo": geo, "volume": vol, "snr": snr, "temporal": tmp, "total": geo * vol * snr * tmp,
            "k_z_rad_per_m": k_z, "critical_b_perp_m": b_crit, "above_critical": bool(above), **extra}


# ------------------------------------------------------------------ UF-08-19
def predict_microcluster_coherence(size_m, axes, wavelength_m: float, los_center, u_along, sub1, sub2,
                                   antenna_length_m: float, az_window: dict, n_grid: int = 512) -> float:
    """|γ| of the two sub-aperture peaks of a micro-cluster (independent phases, uniform box positions):
    E[P₁P₂*] ∝ ∬ H₁(ψ₁)H₂(ψ₂) χ(Δq), χ = Π sinc(Δq·a_i D_i/2), Δq = 2k(ℓ(ψ₁) − ℓ(ψ₂))."""
    metric = "microcluster_prediction"
    D = np.asarray(size_m, dtype=np.float64)
    A = np.vstack([np.asarray(a, dtype=np.float64) for a in axes])
    los = np.asarray(los_center, dtype=np.float64)
    ua = np.asarray(u_along, dtype=np.float64)
    if (D.shape != (3,) or A.shape != (3, 3) or not np.all(np.isfinite(D)) or np.any(D < 0)
            or not np.all(np.isfinite(A)) or not np.all(np.isfinite(los)) or not np.all(np.isfinite(ua))
            or not _finite(wavelength_m, antenna_length_m) or wavelength_m <= 0):
        raise EvaluationError(metric, "inputs must be finite")
    c1, w1 = _check_sub(sub1, metric)
    c2, w2 = _check_sub(sub2, metric)
    ua = ua / np.linalg.norm(ua)
    lp = los - (los @ ua) * ua
    lp /= np.linalg.norm(lp)
    k = 2.0 * math.pi / wavelength_m
    n = max(512, int(n_grid))

    def samples(c, w):
        psi = c + ((np.arange(n) + 0.5) / n - 0.5) * w
        h = _h_az(psi, antenna_length_m, wavelength_m, az_window, c, w) * (w / n)
        ell = np.cos(psi)[:, None] * lp[None, :] - np.sin(psi)[:, None] * ua[None, :]
        return h, (ell @ A.T) * (2.0 * k)                   # [n], [n, 3] wavenumber in the box axes

    def corr(sa, sb):
        (ha, qa), (hb, qb) = sa, sb
        chi = np.ones((n, n))
        for i in range(3):
            x = (qa[:, i][:, None] - qb[:, i][None, :]) * D[i] / 2.0
            chi *= np.sinc(x / math.pi)
        return float(ha @ chi @ hb)

    s1, s2 = samples(c1, w1), samples(c2, w2)
    den = math.sqrt(corr(s1, s1) * corr(s2, s2))
    if den == 0.0:
        raise EvaluationError(metric, "empty sub-aperture spectrum")
    return min(1.0, abs(corr(s1, s2)) / den)
