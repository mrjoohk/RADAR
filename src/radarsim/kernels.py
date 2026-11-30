"""Tabulated Kaiser-windowed sinc kernels (shared by the impulse_fft synthesizer and BP interpolation).

The kernel is evaluated once on a table of fractional offsets (n_frac + 1 rows, one per 1/n_frac sample)
and linearly interpolated in the fraction. With n_frac = 1024 the interpolation error is below 1e-7 of
the kernel peak (second derivative of a band-limited kernel x (1/1024)^2/8), far below the accuracy
budgets (-60 dB raw, -50 dB interpolation).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.special import i0


def kaiser_sinc_exact(x: np.ndarray, half: float, beta: float) -> np.ndarray:
    r = np.clip(1.0 - (x / half) ** 2, 0.0, None)
    w = i0(beta * np.sqrt(r)) / i0(beta)
    return np.where(np.abs(x) <= half, np.sinc(x) * w, 0.0)


@lru_cache(maxsize=32)
def _table(taps: int, beta: float, lo: int, n_frac: int) -> np.ndarray:
    """T[i, j] = kernel(lo + j - i/n_frac), i = 0..n_frac, j = 0..taps-1 (half width = taps/2)."""
    fr = np.arange(n_frac + 1) / n_frac
    j = np.arange(taps)
    x = lo + j[None, :] - fr[:, None]
    return kaiser_sinc_exact(x, taps / 2.0, beta)


def kernel_weights(pos: np.ndarray, taps: int, beta: float, n_frac: int = 1024):
    """Tap indices [..., taps] and weights for fractional positions pos (taps even, offsets -taps/2+1..taps/2)."""
    base = np.floor(pos).astype(np.int64)
    frac = pos - base
    lo = -taps // 2 + 1
    T = _table(int(taps), float(beta), lo, int(n_frac))
    q = frac * n_frac
    i = np.minimum(q.astype(np.int64), n_frac - 1)
    t = (q - i)[..., None]
    w = T[i] * (1.0 - t) + T[i + 1] * t
    idx = base[..., None] + (lo + np.arange(taps))
    return idx, w
