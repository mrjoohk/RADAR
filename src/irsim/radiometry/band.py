"""IF-07 band quantities.

UF-07-02 BrightnessInverter (band radiance → brightness temperature)
UF-07-06 pixel_average_radiance (radiance_ap and its brightness temperature)
"""
from __future__ import annotations

import math

import numpy as np

from radarsim.trace import traced

from ..constants import C_LIGHT, H_PLANCK
from ..types import SpectralGrid
from .planck import C1, C2, planck_radiance

T_TABLE_K = np.arange(100.0, 3001.0, 1.0)
_CHUNK = 1 << 14


def detector_weight(grid: SpectralGrid, kind: str) -> np.ndarray:
    """D_j = η_j·λ_j/(hc) (photon) or α_j (bolometer)."""
    if kind == "photon":
        return grid.qe * grid.lam_m / (H_PLANCK * C_LIGHT)
    return np.asarray(grid.absorptance, dtype=np.float64)


def band_coefficients(grid: SpectralGrid, weight: str = "resp", kind: str | None = None) -> np.ndarray:
    """c_j = w_j·R_j ('resp') or w_j·R_j·D_j ('det')."""
    c = grid.w_quad * grid.resp_rel
    if weight == "det":
        c = c * detector_weight(grid, kind)
    return c


class BrightnessInverter:
    """Invert L_band(T) = Σ c_j B(λ_j, T) with the forward rule (UF-07-02).

    A 1 K table on 100–3000 K gives the start value (monotone interpolation); three Newton
    steps with the analytic ∂B/∂T follow. Out-of-range or non-positive values give NaN.
    """

    def __init__(self, grid: SpectralGrid, weight: str = "resp", kind: str | None = None) -> None:
        self.lam = grid.lam_m
        self.c = band_coefficients(grid, weight, kind)
        self.table = planck_radiance(self.lam, T_TABLE_K) @ self.c

    def band(self, t_k, xp=np):
        """(Σ c_j B(λ_j, T), Σ c_j ∂B/∂T) from one expm1 per (T, λ); terms with x > 700 are 0."""
        lam = xp.asarray(self.lam)
        x = C2 / (lam[None, :] * t_k[:, None])
        big = x > 700.0
        em1 = xp.expm1(xp.where(big, 1.0, x))
        b = xp.where(big, 0.0, C1 / lam[None, :] ** 5 / em1)
        dbdt = xp.where(big, 0.0, b * x * (em1 + 1.0) / em1 / t_k[:, None])
        c = xp.asarray(self.c)
        return b @ c, dbdt @ c

    @traced("irsim.radiometry.brightness_temperature")
    def __call__(self, l_band, xp=np) -> np.ndarray:
        """Brightness temperature (host float64 array, NaN out of range). xp selects the device."""
        lb = np.asarray(l_band, dtype=np.float64)
        flat = lb.reshape(-1)
        out = np.full(flat.shape, np.nan)
        ok = np.isfinite(flat) & (flat > 0) & (flat >= self.table[0]) & (flat <= self.table[-1])
        idx = np.nonzero(ok)[0]
        chunk = _CHUNK if xp is np else _CHUNK * 16
        for s in range(0, idx.size, chunk):
            sel = idx[s:s + chunk]
            y = flat[sel]
            t = xp.asarray(np.interp(y, self.table, T_TABLE_K))
            yd = xp.asarray(y)
            for _ in range(3):
                f, d = self.band(t, xp)
                t = t - (f - yd) / d
            out[sel] = t.get() if xp is not np else t
        return out.reshape(lb.shape)

    def n_out_of_range(self, l_band) -> int:
        return int(np.count_nonzero(np.isnan(self(l_band)) & np.isfinite(np.asarray(l_band))))


def _axis_weights(s: int) -> np.ndarray:
    if s % 2 == 1:
        return np.ones(s)
    w = np.ones(s + 1)
    w[0] = w[-1] = 0.5
    return w


def _axis_average(a: np.ndarray, axis: int, s: int, margin: int, n: int) -> np.ndarray:
    """Weighted average along one axis of the supersample grid for n pixels."""
    w = _axis_weights(s)
    start = margin * s + s // 2 - (w.size - 1) // 2 if s % 2 == 1 else margin * s
    acc = None
    for k, wk in enumerate(w):
        sl = [slice(None)] * a.ndim
        sl[axis] = slice(start + k, start + k + (n - 1) * s + 1, s)
        part = wk * a[tuple(sl)]
        acc = part if acc is None else acc + part
    return acc / s


@traced("irsim.radiometry.pixel_average_radiance")
def pixel_average_radiance(l_band: np.ndarray, s: int, margin: int, ny: int, nx: int,
                           inverter: BrightnessInverter, xp=np) -> tuple[np.ndarray, np.ndarray]:
    """radiance_ap (float32 [ny,nx]) and its brightness temperature (UF-07-06).

    Odd s: mean over the pixel's s × s block. Even s: (s+1) × (s+1) block centred on the pixel
    centre with trapezoid end weights ½, covering [−½, ½]·p symmetrically.
    """
    hs, ws = l_band.shape
    assert hs == (ny + 2 * margin) * s and ws == (nx + 2 * margin) * s
    rows = _axis_average(np.asarray(l_band, dtype=np.float64), 0, s, margin, ny)
    ap = _axis_average(rows, 1, s, margin, nx)
    tb = inverter(ap, xp=xp)
    return ap.astype(np.float32), tb.astype(np.float32)
