"""UF-05-01 make_range_window, UF-05-02 compress_range (FFT matched filter with S·H_rx)."""
from __future__ import annotations

import math

import numpy as np

from ..errors import ImagingError
from ..types import RangeGain, WindowSpec
from .. import windows as win
from ..signal.fast import compute_range_gain


def make_range_window(window: WindowSpec, bandwidth_hz: float, f_s_hz: float, n_fft: int):
    """W_f [n_fft] (FFT order, 0 outside |f| <= B/2), broadening, loss_db, coherent_gain."""
    if bandwidth_hz > f_s_hz:
        raise ImagingError("bandwidth exceeds sampling rate")
    W = win.band_window(window, bandwidth_hz, f_s_hz, n_fft)
    inb = W > 0
    nb = int(np.count_nonzero(np.abs(np.fft.fftfreq(n_fft, 1.0 / f_s_hz)) <= bandwidth_hz / 2))
    if nb < 16:
        raise ImagingError("too few in-band bins")
    # numeric broadening: -3 dB width of the 64x zero-padded inverse transform vs uniform
    def width(Wf):
        big = np.zeros(64 * n_fft)
        f = np.fft.fftfreq(n_fft)
        idx = np.round(f * n_fft).astype(int) % (64 * n_fft)
        big[idx] = Wf
        p = np.abs(np.fft.ifft(big)) ** 2
        p /= p[0]
        i = int(np.argmax(p < 0.5))
        x0, x1 = i - 1, i
        frac = (0.5 - p[x0]) / (p[x1] - p[x0])
        return 2.0 * (x0 + frac)
    uni = win.band_window(WindowSpec("uniform"), bandwidth_hz, f_s_hz, n_fft)
    broadening = width(W) / width(uni)
    loss = 10.0 * math.log10(np.sum(W[inb]) ** 2 / (np.count_nonzero(inb) * np.sum(W[inb] ** 2)))
    return W, float(broadening), float(loss), float(np.mean(W[inb]))


def compress_range(raw_block: np.ndarray, S_rx: np.ndarray, n_rep: int, W_f: np.ndarray, t_win_s: float,
                   f_s_hz: float, window: WindowSpec | None = None, bandwidth_hz: float | None = None):
    """rc = full linear correlation lags [-(N_rep-1), n_fast-1] of IFFT(FFT(raw)·conj(S_rx)·W_f).

    Returns rc_block complex128 [k, N_rc], rc_axis (t0 = t_win - (N_rep-1)/(2 f_s), f_s, N_rc),
    range_gain (convention matched_filter_fft_rx)."""
    raw = np.atleast_2d(np.asarray(raw_block))
    k, n_fast = raw.shape
    n_fft = S_rx.shape[0]
    n_rc = n_fast + n_rep - 1
    if n_fft < n_rc:
        raise ImagingError("circular wrap risk: n_fft < n_fast + N_rep - 1")
    if W_f.shape != S_rx.shape:
        raise ImagingError("W_f/S_rx length mismatch")
    H = np.conj(S_rx) * W_f
    y = np.fft.ifft(np.fft.fft(raw.astype(np.complex128), n_fft, axis=1) * H[None, :], axis=1)
    rc = np.roll(y, n_rep - 1, axis=1)[:, :n_rc]
    axis = (t_win_s - (n_rep - 1) / (2.0 * f_s_hz), f_s_hz, n_rc)
    gain = None
    if window is not None and bandwidth_hz is not None:
        gain = compute_range_gain(S_rx, W_f, f_s_hz, window, "matched_filter_fft_rx", bandwidth_hz)
    return rc, axis, gain
