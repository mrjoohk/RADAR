"""IF-08 P1-3 (2026-12-05) speckle and coherence measurements on images.

UF-08-13 coherence             UF-08-14 multilook_enl          UF-08-15 intensity_autocovariance
UF-08-21 k_distribution_fit    UF-08-22 phase_height_slope     UF-08-23 target_values

Independence rule: nothing here imports IF-04/05/06 modules.
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError
from ..types import CoherenceEstimate


def _cell_mask(mask: np.ndarray, step_px: tuple) -> np.ndarray:
    """Cells on a step grid starting at the mask bounding box, kept where the mask is True."""
    m = np.asarray(mask, bool)
    steps = tuple(int(s) for s in step_px)
    if len(steps) != m.ndim or any(s < 1 for s in steps):
        raise EvaluationError("coherence", f"step_px {step_px} must have one entry >= 1 per axis")
    sel = np.zeros_like(m)
    if not m.any():
        return sel
    idx = []
    for ax, s in enumerate(steps):
        nz = np.nonzero(m.any(axis=tuple(a for a in range(m.ndim) if a != ax)))[0]
        idx.append(np.arange(nz[0], m.shape[ax], s))
    grid = np.ix_(*idx)
    sel[grid] = m[grid]
    return sel


# ------------------------------------------------------------------ UF-08-13
def coherence(s1: np.ndarray, s2: np.ndarray, mask: np.ndarray, step_px: tuple) -> CoherenceEstimate:
    """|γ| = |Σ s1 s2*| / √(Σ|s1|² Σ|s2|²) and arg Σ s1 s2* over independent cells of the mask."""
    a = np.asarray(s1)
    b = np.asarray(s2)
    if a.shape != b.shape or np.shape(mask) != a.shape:
        raise EvaluationError("coherence", "shape mismatch")
    try:
        sel = _cell_mask(mask, step_px)
    except EvaluationError as exc:
        raise EvaluationError("coherence", exc.detail) from exc
    x = a[sel].astype(np.complex128)
    y = b[sel].astype(np.complex128)
    den = math.sqrt(float(np.sum(np.abs(x) ** 2)) * float(np.sum(np.abs(y) ** 2)))
    if x.size == 0 or den == 0.0:
        raise EvaluationError("coherence", "no valid cells")
    num = complex(np.sum(x * np.conj(y)))
    ph = math.atan2(num.imag, num.real)
    if ph <= -math.pi:
        ph = math.pi
    return CoherenceEstimate(min(1.0, abs(num) / den), ph, int(x.size), tuple(int(s) for s in step_px))


# ------------------------------------------------------------------ UF-08-14
def multilook_enl(looks: np.ndarray, mask: np.ndarray, step_px: tuple) -> tuple:
    """ENL = ⟨I⟩²/var(I) of the mean of look intensities, each normalised by its own masked mean."""
    lk = np.asarray(looks)
    if lk.ndim != 3 or lk.shape[1:] != np.shape(mask):
        raise EvaluationError("enl", "looks must be [L, Ny, Nx] with the mask shape")
    sel = _cell_mask(mask, step_px)
    if not sel.any():
        raise EvaluationError("enl", "no valid cells")
    m = np.asarray(mask, bool)
    acc = np.zeros(int(np.count_nonzero(sel)))
    for l in range(lk.shape[0]):
        inten = np.abs(lk[l].astype(np.complex128)) ** 2
        mu = float(np.mean(inten[m]))
        if mu == 0.0:
            raise EvaluationError("enl", "zero-power look")
        acc += inten[sel] / mu
    acc /= lk.shape[0]
    var = float(np.var(acc))
    return (math.inf if var == 0.0 else float(np.mean(acc)) ** 2 / var), int(acc.size)


# ------------------------------------------------------------------ UF-08-15
def intensity_autocovariance(slc: np.ndarray, mask: np.ndarray, lags_px: list) -> np.ndarray:
    """C_I(Δ) = (⟨I(x)I(x+Δ)⟩ − ⟨I⟩²)/(⟨I²⟩ − ⟨I⟩²) over pairs with both pixels in the mask."""
    inten = np.abs(np.asarray(slc).astype(np.complex128)) ** 2
    m = np.asarray(mask, bool)
    if inten.shape != m.shape or inten.ndim != 2:
        raise EvaluationError("autocovariance", "shape mismatch")
    v = inten[m]
    mu, mu2 = float(np.mean(v)), float(np.mean(v * v))
    var = mu2 - mu * mu
    if not var > 0.0:
        raise EvaluationError("autocovariance", "zero variance")
    ny, nx = inten.shape
    out = []
    for dr, dc in lags_px:
        dr, dc = int(dr), int(dc)
        if dr < 0 or dc < 0:
            raise EvaluationError("autocovariance", f"negative lag {(dr, dc)}")
        if dr >= ny or dc >= nx:
            raise EvaluationError("autocovariance", "no pairs for lag")
        a = (slice(0, ny - dr), slice(0, nx - dc))
        b = (slice(dr, ny), slice(dc, nx))
        both = m[a] & m[b]
        if not both.any():
            raise EvaluationError("autocovariance", "no pairs for lag")
        out.append((float(np.mean(inten[a][both] * inten[b][both])) - mu * mu) / var)
    return np.asarray(out)


# ------------------------------------------------------------------ UF-08-21
def k_cdf(i: np.ndarray, mean: float, nu: float) -> np.ndarray:
    """K-distribution intensity CDF F = 1 − (2/Γ(ν)) x^(ν/2) K_ν(2√x), x = νI/μ (log domain, kve)."""
    from scipy.special import gammaln, kve
    i = np.asarray(i, dtype=np.float64)
    x = nu * np.maximum(i, 0.0) / mean
    out = np.zeros_like(x)
    pos = x > 0
    z = 2.0 * np.sqrt(x[pos])
    with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
        log_tail = math.log(2.0) - gammaln(nu) + 0.5 * nu * np.log(x[pos]) + np.log(kve(nu, z)) - z
    out[pos] = 1.0 - np.exp(np.minimum(log_tail, 0.0))
    return np.clip(out, 0.0, 1.0)


def k_distribution_fit(intensity: np.ndarray, mean_pred: float, nu: float) -> dict:
    """One-sample K-S against K(ν, mean_pred) and the moment estimate ν̂ = 1/(⟨I²⟩/(2⟨I⟩²) − 1).

    m1 = ⟨I⟩ and m2 = ⟨I²⟩ are returned so ν̂ can be pooled over independent scenes (Σn·m / Σn)."""
    from scipy import stats
    v = np.asarray(intensity, dtype=np.float64).ravel()
    if v.size < 2 or not np.all(np.isfinite(v)) or np.any(v < 0):
        raise EvaluationError("k_distribution", "need >= 2 finite non-negative samples")
    if not (mean_pred > 0 and math.isfinite(mean_pred) and 0 < nu and math.isfinite(nu)):
        raise EvaluationError("k_distribution", "invalid mean or shape")
    p = float(stats.kstest(v, lambda t: k_cdf(t, mean_pred, nu)).pvalue)
    m1 = float(np.mean(v))
    m2 = float(np.mean(v * v))
    r = m2 / (2.0 * m1 * m1) - 1.0 if m1 > 0 else 0.0
    return {"ks_p": p, "nu_hat": (1.0 / r) if r > 0 else math.inf, "n": int(v.size), "m1": m1, "m2": m2}


# ------------------------------------------------------------------ UF-08-22
def phase_height_slope(interferogram: np.ndarray, h_m: np.ndarray, k_z_hint: float) -> dict:
    """dφ/dh without unwrapping: complex sums c_b per height bin of width π/(2|k_z_hint|); slope =
    Σ w·arg(c_b+1 c_b*) / Σ w·(h̄_b+1 − h̄_b), w = |c_b+1||c_b|, h̄_b = mean height in bin b (heights quantised
    by image rows do not sit at the bin centres, so the bin width would bias the slope)."""
    z = np.asarray(interferogram, dtype=np.complex128).ravel()
    h = np.asarray(h_m, dtype=np.float64).ravel()
    if z.shape != h.shape or not np.all(np.isfinite(h)):
        raise EvaluationError("phase_height", "interferogram and finite heights must match")
    if not (math.isfinite(k_z_hint) and k_z_hint != 0.0):
        raise EvaluationError("phase_height", "k_z_hint must be non-zero")
    dh = math.pi / (2.0 * abs(k_z_hint))
    idx = np.floor((h - h.min()) / dh).astype(np.int64)
    nb = int(idx.max()) + 1 if idx.size else 0
    c = np.bincount(idx, weights=z.real, minlength=nb) + 1j * np.bincount(idx, weights=z.imag, minlength=nb)
    cnt = np.bincount(idx, minlength=nb)
    filled = cnt > 0
    if np.count_nonzero(filled) < 3:
        raise EvaluationError("phase_height", "height range too small")
    hbar = np.bincount(idx, weights=h, minlength=nb) / np.maximum(cnt, 1)
    pair = filled[:-1] & filled[1:]
    prod = c[1:][pair] * np.conj(c[:-1][pair])
    w = np.abs(prod)
    dhb = (hbar[1:] - hbar[:-1])[pair]
    if not pair.any() or w.sum() == 0 or np.sum(w * dhb) <= 0:
        raise EvaluationError("phase_height", "height range too small")
    slope = float(np.sum(w * np.angle(prod)) / np.sum(w * dhb))
    return {"slope_rad_per_m": slope, "n_bins": int(np.count_nonzero(filled))}


# ------------------------------------------------------------------ UF-08-23
def target_values(slc: np.ndarray, x_m: np.ndarray, y_m: np.ndarray, positions_m: np.ndarray,
                  tol_frac: float = 1e-3) -> np.ndarray:
    """Complex pixel values at grid nodes holding the target positions ([n] or [L, n], complex128)."""
    a = np.asarray(slc)
    p = np.asarray(positions_m, dtype=np.float64).reshape(-1, 3)
    x = np.asarray(x_m, dtype=np.float64)
    y = np.asarray(y_m, dtype=np.float64)
    if p.shape[0] == 0:
        return np.zeros(a.shape[:-2] + (0,), np.complex128)
    dx, dy = float(x[1] - x[0]), float(y[1] - y[0])
    fx = (p[:, 0] - x[0]) / dx
    fy = (p[:, 1] - y[0]) / dy
    ix, iy = np.rint(fx).astype(np.int64), np.rint(fy).astype(np.int64)
    out = (ix < 0) | (ix >= x.size) | (iy < 0) | (iy >= y.size)
    if out.any():
        raise EvaluationError("target_values", f"target(s) outside the grid: {np.nonzero(out)[0].tolist()}")
    off = (np.abs(fx - ix) > tol_frac) | (np.abs(fy - iy) > tol_frac)
    if off.any():
        raise EvaluationError("target_values", "off grid node")
    return a[..., iy, ix].astype(np.complex128)
