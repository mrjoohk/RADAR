"""IF-10 independent references and measurements (partial).

UF-10-01 planck_band_reference / brightness_reference   UF-10-02 measure_netd
UF-10-03 measure_edge_mtf                                UF-10-04 mtf_reference

Independent of the chain: no import of irsim.scene, geometry, render, thermal, atmosphere,
radiometry or sensor. Measurement conditions that are not met return {"skipped": reason}.
"""
from __future__ import annotations

import math
import warnings
from typing import Callable

import numpy as np
from scipy import integrate, optimize

from ..constants import C_LIGHT, H_PLANCK, K_BOLTZMANN
from ..errors import EvaluationError


# ------------------------------------------------------------------ UF-10-01
def _planck(lam: float, t: float) -> float:
    x = H_PLANCK * C_LIGHT / (lam * K_BOLTZMANN * t)
    if x > 700:
        return 0.0
    return 2.0 * H_PLANCK * C_LIGHT ** 2 / lam ** 5 / math.expm1(x)


def planck_band_reference(lam_lo_m: float, lam_hi_m: float, response: Callable[[float], float] | None,
                          t_k: float) -> float:
    """∫ R·B_λ dλ by scipy quad (epsrel 1e-12) in W/(m²·sr)."""
    if not lam_lo_m < lam_hi_m:
        raise EvaluationError("planck_reference", "bad_request", "lam_lo ≥ lam_hi")
    r = response or (lambda lam: 1.0)
    with warnings.catch_warnings():
        warnings.simplefilter("error", integrate.IntegrationWarning)
        try:
            val, _ = integrate.quad(lambda lam: r(lam) * _planck(lam, t_k), lam_lo_m, lam_hi_m,
                                    epsabs=0.0, epsrel=1e-12, limit=200)
        except integrate.IntegrationWarning as exc:
            raise EvaluationError("planck_reference", "quad_not_converged", str(exc)) from exc
    return float(val)


def brightness_reference(lam_lo_m: float, lam_hi_m: float, response: Callable[[float], float] | None,
                         l_band: float) -> float:
    """Temperature whose band integral equals l_band, brentq on [100, 3000] K (tol 1e-9 K)."""
    lo = planck_band_reference(lam_lo_m, lam_hi_m, response, 100.0)
    hi = planck_band_reference(lam_lo_m, lam_hi_m, response, 3000.0)
    if not lo <= l_band <= hi:
        raise EvaluationError("planck_reference", "out_of_range", f"{l_band} outside [{lo}, {hi}]")
    return float(optimize.brentq(lambda t: planck_band_reference(lam_lo_m, lam_hi_m, response, t) - l_band,
                                 100.0, 3000.0, xtol=1e-9))


# ------------------------------------------------------------------ UF-10-02
def measure_netd(dn_hot: np.ndarray, dn_cold: np.ndarray, roi: tuple[int, int, int, int], delta_t_k: float,
                 to_signal: Callable[[np.ndarray], np.ndarray], predicted_k: float,
                 exclude: np.ndarray | None = None) -> dict:
    """Temporal NETD: RMS over pixels of the per-pixel temporal std (cold run) / mean signal step per K."""
    r0, r1, c0, c1 = roi
    hot = to_signal(np.asarray(dn_hot, dtype=np.float64)[:, r0:r1, c0:c1])
    cold = to_signal(np.asarray(dn_cold, dtype=np.float64)[:, r0:r1, c0:c1])
    if cold.shape[0] < 16 or hot.shape[0] < 16:
        return {"skipped": f"too_few_frames ({cold.shape[0]})"}
    keep = np.ones(cold.shape[1:], dtype=bool)
    if exclude is not None:
        keep &= ~np.asarray(exclude, dtype=bool)[r0:r1, c0:c1]
    n = int(keep.sum())
    if n < 100:
        return {"skipped": f"only {n} usable pixels"}
    sigma = math.sqrt(float(np.mean(np.var(cold[:, keep], axis=0, ddof=1))))
    resp = float(np.mean(hot[:, keep]) - np.mean(cold[:, keep])) / delta_t_k
    if resp <= 0:
        raise EvaluationError("netd", "non_positive_responsivity", f"{resp}")
    netd = sigma / resp
    return {"netd_k": netd, "predicted_k": predicted_k, "rel_err": netd / predicted_k - 1.0, "n_pixels": n,
            "excluded": int((~keep).sum())}


# ------------------------------------------------------------------ UF-10-03
def measure_edge_mtf(image: np.ndarray, angle_hint_deg: float, bin_px: float = 0.25) -> dict:
    """Slanted-edge MTF along the edge normal: {'nu': cyc/px, 'mtf': …, 'angle_deg': …} or skipped.

    Row-wise LSF centroids give the edge line; pixels are binned by perpendicular distance at
    1/4 px; the ESF is differentiated by central differences, Hann-windowed, Fourier-transformed,
    DC-normalized and divided by sinc(νΔ)·sinc(2νΔ) (bin averaging and central difference).
    """
    img = np.asarray(image, dtype=np.float64)
    h, w = img.shape
    d = np.abs(np.diff(img, axis=1))
    contrast = abs(float(np.median(img[:, -3:]) - np.median(img[:, :3])))
    noise = float(np.std(img[:, :3])) + 1e-300
    if contrast < 10 * noise:
        return {"skipped": "edge contrast below 10 sigma"}
    cols = np.arange(w - 1) + 0.5
    cent = (d * cols).sum(axis=1) / np.maximum(d.sum(axis=1), 1e-300)
    rows = np.arange(h, dtype=np.float64)
    a, b = np.polyfit(rows, cent, 1)
    angle = math.degrees(math.atan(a))
    if abs(abs(angle) - abs(angle_hint_deg)) > 3.0:
        return {"skipped": f"fitted angle {angle:.2f} deg differs from hint {angle_hint_deg} deg"}
    cos_t = 1.0 / math.sqrt(1.0 + a * a)
    rr, cc = np.meshgrid(rows, np.arange(w, dtype=np.float64), indexing="ij")
    dist = (cc - (a * rr + b)) * cos_t
    lo, hi = dist.min(), dist.max()
    nb = int(math.floor((hi - lo) / bin_px)) + 1
    idx = np.floor((dist - lo) / bin_px).astype(np.int64).ravel()
    sums = np.bincount(idx, weights=img.ravel(), minlength=nb)
    cnt = np.bincount(idx, minlength=nb).astype(np.float64)
    # keep the central part fully covered by every row
    centre = int(round((0 - lo) / bin_px))
    half = int(min(centre, nb - 1 - centre, (w / 2 - 2) / bin_px))
    sl = slice(centre - half, centre + half)
    sums, cnt = sums[sl], cnt[sl]
    empty = cnt == 0
    if empty.mean() > 0.05:
        return {"skipped": f"{empty.mean():.1%} empty bins"}
    esf = np.where(empty, np.nan, sums / np.where(empty, 1, cnt))
    if empty.any():
        k = np.arange(esf.size)
        esf[empty] = np.interp(k[empty], k[~empty], esf[~empty])
    lsf = np.zeros_like(esf)
    lsf[1:-1] = 0.5 * (esf[2:] - esf[:-2])
    lsf *= np.hanning(lsf.size)
    spec = np.abs(np.fft.rfft(lsf))
    nu = np.fft.rfftfreq(lsf.size, d=bin_px)
    mtf = spec / spec[0]
    corr = np.sinc(nu * bin_px) * np.sinc(2 * nu * bin_px)
    mtf = mtf / corr
    keep = nu <= 1.0
    return {"nu": nu[keep], "mtf": mtf[keep], "angle_deg": angle}


# ------------------------------------------------------------------ UF-10-04
def _mtf_circ(x: np.ndarray) -> np.ndarray:
    out = np.zeros_like(x)
    m = x < 1.0
    xm = x[m]
    out[m] = (2.0 / math.pi) * (np.arccos(xm) - xm * np.sqrt(1.0 - xm * xm))
    return out


def mtf_reference(params: dict, nu_cyc_per_px: np.ndarray, theta_rad: float) -> np.ndarray:
    """Analytic |OTF| along direction θ (independent of irsim.sensor)."""
    for k in ("f_number", "focal_m", "aberration_sigma_m", "jitter_rad", "pitch_m", "fill_factor"):
        if params[k] < 0:
            raise EvaluationError("mtf_reference", "bad_request", f"{k} < 0")
    lam = np.asarray(params["lam_m"], dtype=np.float64)
    wt = np.asarray(params["weight"], dtype=np.float64)
    if not wt.sum() > 0:
        raise EvaluationError("mtf_reference", "zero_weight", "")
    p = params["pitch_m"]
    nu = np.asarray(nu_cyc_per_px, dtype=np.float64) / p                     # cyc/m
    diff = np.zeros_like(nu)
    for l, w in zip(lam, wt):
        diff += w * _mtf_circ(nu * l * params["f_number"])
    diff /= wt.sum()
    a = math.sqrt(params["fill_factor"]) * p
    nx, ny = nu * math.cos(theta_rad), nu * math.sin(theta_rad)
    out = diff * np.sinc(a * nx) * np.sinc(a * ny)
    out *= np.exp(-2 * math.pi ** 2 * params["aberration_sigma_m"] ** 2 * nu ** 2)
    out *= np.exp(-2 * math.pi ** 2 * (params["focal_m"] * params["jitter_rad"]) ** 2 * nu ** 2)
    out = np.abs(out)
    out[nu == 0] = 1.0
    return out
