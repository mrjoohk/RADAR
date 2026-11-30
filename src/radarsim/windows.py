"""Window functions shared by the processing chain (IF-01 derived resolution, IF-04 fast mode,
IF-05 range/azimuth weighting, IF-06 calibration).

All windows are written as a cosine series over the normalised band position
x in [0, 1]:  W(x) = sum_m a_m cos(2 pi m (x - 1/2)).
Equivalently over baseband frequency f in [-B/2, B/2]:  W(f) = sum_m a_m cos(2 pi m f / B).
The IF-08 oracles do NOT import this module (independence rule); they carry their own copy.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from .errors import ConfigError
from .types import WindowSpec


def taylor_coefficients(nbar: int, sll_db: float) -> np.ndarray:
    """Standard Taylor coefficients F_1..F_{nbar-1} (sll_db negative, e.g. -35)."""
    if nbar < 2:
        raise ConfigError("window.nbar", "taylor_nbar_below_2", f"nbar={nbar}", nbar)
    r = 10.0 ** (abs(sll_db) / 20.0)
    a = math.acosh(r) / math.pi
    s2 = nbar ** 2 / (a ** 2 + (nbar - 0.5) ** 2)
    out = np.zeros(nbar - 1)
    for m in range(1, nbar):
        num = 1.0
        for n in range(1, nbar):
            num *= 1.0 - m ** 2 / (s2 * (a ** 2 + (n - 0.5) ** 2))
        den = 1.0
        for n in range(1, nbar):
            if n != m:
                den *= 1.0 - m ** 2 / n ** 2
        out[m - 1] = ((-1) ** (m + 1)) * num / (2.0 * den)
    return out


def taylor_nbar_min(sll_db: float) -> float:
    a = math.acosh(10.0 ** (abs(sll_db) / 20.0)) / math.pi
    return 2.0 * a * a + 0.5


def cosine_series(spec: WindowSpec) -> np.ndarray:
    """Coefficients a_m of W(f) = sum a_m cos(2 pi m f/B)."""
    if spec.kind == "uniform":
        return np.array([1.0])
    if spec.kind == "hamming":
        return np.array([0.54, 0.46])
    if spec.kind == "taylor":
        f = taylor_coefficients(int(spec.nbar), float(spec.sll_db))
        return np.concatenate([[1.0], 2.0 * f])
    raise ConfigError("window.kind", "unknown_window", spec.kind, spec.kind)


def window_values(spec: WindowSpec, x: np.ndarray) -> np.ndarray:
    """Window at normalised position x in [0,1] (0 outside)."""
    x = np.asarray(x, dtype=np.float64)
    a = cosine_series(spec)
    w = np.zeros_like(x)
    for m, am in enumerate(a):
        w += am * np.cos(2.0 * np.pi * m * (x - 0.5))
    inside = (x >= 0.0) & (x <= 1.0)
    return np.where(inside, w, 0.0)


def psf_cut(spec: WindowSpec, delta: np.ndarray) -> np.ndarray:
    """Normalised 1D impulse response vs delta in resolution units (value 1 at 0).

    chi(delta) = sum a_m [sinc(delta - m) + sinc(delta + m)] / 2 / a_0
    """
    a = cosine_series(spec)
    d = np.asarray(delta, dtype=np.float64)
    out = np.zeros_like(d)
    for m, am in enumerate(a):
        out += am * 0.5 * (np.sinc(d - m) + np.sinc(d + m))
    return out / a[0]


@lru_cache(maxsize=64)
def _irw_units(kind: str, nbar, sll_db) -> float:
    spec = WindowSpec(kind, nbar, sll_db)
    d = np.linspace(0.0, 2.0, 200001)
    p = np.abs(psf_cut(spec, d)) ** 2
    i = int(np.argmax(p < 0.5))
    # linear interpolation of the -3 dB crossing
    d0, d1, p0, p1 = d[i - 1], d[i], p[i - 1], p[i]
    half = d0 + (0.5 - p0) * (d1 - d0) / (p1 - p0)
    return 2.0 * half


def irw_units(spec: WindowSpec) -> float:
    """-3 dB width of the window's impulse response in resolution units (uniform: 0.886)."""
    return _irw_units(spec.kind, spec.nbar, spec.sll_db)


def broadening(spec: WindowSpec) -> float:
    return irw_units(spec) / irw_units(WindowSpec("uniform"))


def band_window(spec: WindowSpec, bandwidth_hz: float, f_s_hz: float, n_fft: int) -> np.ndarray:
    """Frequency-domain window W_f [n_fft] in FFT order: W(x), x = (f + B/2)/B on |f| <= B/2, else 0."""
    f = np.fft.fftfreq(int(n_fft), 1.0 / f_s_hz)
    x = (f + bandwidth_hz / 2.0) / bandwidth_hz
    return window_values(spec, x)


def window_from_values(kind: str, nbar, sll_db) -> WindowSpec:
    if kind == "taylor":
        return WindowSpec("taylor", int(nbar), float(sll_db))
    return WindowSpec(kind)
