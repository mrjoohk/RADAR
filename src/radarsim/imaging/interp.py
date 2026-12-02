"""UF-05-03 upsample_rc (FFT zero insertion), UF-05-06 interpolate_range (Kaiser-windowed sinc with
support defined in resolution cells)."""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from scipy.special import i0

from ..errors import ConfigError, ImagingError
from ..kernels import kernel_weights

KAISER_BETA = 8.0


def upsample_rc(rc_block: np.ndarray, rc_axis: tuple, factor: int, xp=np):
    """FFT zero insertion by `factor` (>= 8); xp = numpy or cupy (GPU path of UF-05-08, same operations)."""
    if factor < 8:
        raise ImagingError("upsample factor below 8")
    x = xp.atleast_2d(xp.asarray(rc_block, dtype=xp.complex128))
    k, n = x.shape
    t0, fs, _ = rc_axis
    X = xp.fft.fft(x, axis=1)
    m = factor * n
    Y = xp.zeros((k, m), xp.complex128)
    if n == 1:
        Y[:, 0] = X[:, 0]
    elif n % 2:
        h = (n + 1) // 2
        Y[:, :h] = X[:, :h]
        Y[:, m - (n - h):] = X[:, h:]
    else:
        h = n // 2
        Y[:, :h] = X[:, :h]
        Y[:, m - h + 1:] = X[:, h + 1:]
        Y[:, h] = X[:, h] / 2.0
        Y[:, m - h] = X[:, h] / 2.0
    up = xp.fft.ifft(Y, axis=1) * factor
    return up, (t0, factor * fs, m)


def half_taps(half_width_cells: float, f_up_hz: float, bandwidth_hz: float) -> int:
    if not (0.5 <= half_width_cells <= 8.0):
        raise ConfigError("processing.interp_half_width_cells", "out_of_range", f"{half_width_cells}",
                          half_width_cells)
    return int(math.ceil(half_width_cells * f_up_hz / bandwidth_hz))


def _kernel(x: np.ndarray, h: int) -> np.ndarray:
    r = np.clip(1.0 - (x / h) ** 2, 0.0, None)
    return np.sinc(x) * i0(KAISER_BETA * np.sqrt(r)) / i0(KAISER_BETA)


def interp_weights(q: np.ndarray, h: int):
    """Tap indices [..., 2h] and normalised weights for fractional sample positions q (tabulated kernel)."""
    idx, w = kernel_weights(np.asarray(q, dtype=np.float64), 2 * h, KAISER_BETA)
    w = w / np.sum(w, axis=-1, keepdims=True)
    return idx, w


def interpolate_range(line: np.ndarray, up_axis: tuple, query_tau_s: np.ndarray, half_width_cells: float,
                      bandwidth_hz: float) -> np.ndarray:
    """Values of one upsampled range line at arbitrary delays; outside the axis -> 0."""
    q_tau = np.asarray(query_tau_s, dtype=np.float64)
    if not np.all(np.isfinite(q_tau)):
        raise ImagingError("non-finite delay query")
    t0, f_up, n_up = up_axis
    h = half_taps(half_width_cells, f_up, bandwidth_hz)
    q = (q_tau - t0) * f_up
    idx, w = interp_weights(q, h)
    ok = (idx >= 0) & (idx < n_up)
    vals = np.asarray(line)[np.clip(idx, 0, n_up - 1)]
    return np.sum(np.where(ok, vals * w, 0.0), axis=-1)


def gather_lines(lines: np.ndarray, up_axis: tuple, query_tau_s: np.ndarray, h: int) -> np.ndarray:
    """Batched interpolation: lines [k, N_up], queries [k, n_pix] -> [k, n_pix]."""
    t0, f_up, n_up = up_axis
    q = (query_tau_s - t0) * f_up
    idx, w = interp_weights(q, h)
    ok = (idx >= 0) & (idx < n_up)
    rows = np.arange(lines.shape[0])[:, None, None]
    vals = lines[rows, np.clip(idx, 0, n_up - 1)]
    return np.sum(np.where(ok, vals * w, 0.0), axis=-1)


@lru_cache(maxsize=32)
def _resp_cache(h: int, n: int, f_rel_max: float):
    fr = np.linspace(-f_rel_max, f_rel_max, n)
    acc = np.zeros(n)
    for frac in (np.arange(64) + 0.5) / 64.0:
        idx, w = interp_weights(np.array([frac]), h)
        x = idx[0] - frac
        Hf = (w[0][None, :] * np.exp(-2j * np.pi * fr[:, None] * x[None, :])).sum(axis=1)
        acc += np.abs(Hf) ** 2
    return fr, acc / 64.0


def interp_power_response(f_hz: np.ndarray, f_up_hz: float, h: int) -> np.ndarray:
    """|H_interp(f)|^2 averaged over fractional query offsets (used by IF-06 calibration)."""
    fr, resp = _resp_cache(int(h), 2049, 0.5)
    return np.interp(np.asarray(f_hz) / f_up_hz, fr, resp)
