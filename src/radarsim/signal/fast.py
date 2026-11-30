"""UF-04-10 synthesize_ideal_rc (fast mode) and the shared range-gain convention.

Range-gain convention (truth "matched_filter_fft_rx", fast "fast_ideal"):
  peak_gain  = Σ|S_rx|²W / n_fft    (compressed peak amplitude of a unit-amplitude echo)
  noise_gain = Σ|S_rx|²W² / n_fft   (rc noise power per unit raw noise power)
  S_rx = waveform.spectrum(n_fft) = S(f)·H_rx(f) (DFT-scaled)
"""
from __future__ import annotations

import math

import numpy as np
from scipy.fft import next_fast_len

from ..types import RangeGain, WindowSpec
from .. import windows as win
from .contributions import split_by_pulse


def mf_fft_length(n_fast: int, n_rep: int) -> int:
    return next_fast_len(int(n_fast) + int(n_rep) - 1)


def rc_axis(t_win_s: float, f_s_hz: float, n_fast: int, n_rep: int) -> tuple[float, float, int]:
    return t_win_s - (n_rep - 1) / (2.0 * f_s_hz), f_s_hz, int(n_fast + n_rep - 1)


def compute_range_gain(S_rx: np.ndarray, W_f: np.ndarray, f_s_hz: float, window: WindowSpec,
                       convention: str, bandwidth_hz: float) -> RangeGain:
    n_fft = S_rx.shape[0]
    p2 = np.abs(S_rx) ** 2
    peak = float(np.sum(p2 * W_f) / n_fft)
    noise = float(np.sum(p2 * W_f * W_f) / n_fft)
    inb = W_f > 0
    nb = int(np.count_nonzero(inb))
    loss = 10.0 * math.log10(np.sum(W_f[inb]) ** 2 / (nb * np.sum(W_f[inb] ** 2))) if nb else 0.0
    f = np.fft.fftfreq(n_fft, 1.0 / f_s_hz)
    if convention == "fast_ideal":
        a0 = win.cosine_series(window)[0]
        dens = (peak / (bandwidth_hz * a0)) * win.window_values(window, (f + bandwidth_hz / 2) / bandwidth_hz)
    else:
        dens = p2 * W_f / f_s_hz
    order = np.argsort(f)
    return RangeGain(window, peak, noise, win.broadening(window), loss, convention,
                     spectrum_f_hz=f[order], spectrum_density=dens[order])


def synthesize_ideal_rc(contributions, bandwidth_hz: float, f_s_hz: float, f_c_hz: float,
                        range_window: WindowSpec, rc_ax: tuple, S_rx: np.ndarray, W_f: np.ndarray,
                        k_block=None):
    """Yield (k0, rc_block complex128 [k, N_rc]) per pulse block, plus return rc_gain via .gain.

    Each pair adds A·G_c·chi_w(Δ)·exp(-j2π f_c tau0 + j phi0) on |Δ| <= 16/B (truncated at the axis
    ends), chi_w(Δ) = B Σ a_m [sinc(BΔ - m) + sinc(BΔ + m)]/2, G_c = peak_gain/(B a_0).
    """
    gain = compute_range_gain(S_rx, W_f, f_s_hz, range_window, "fast_ideal", bandwidth_hz)
    a = win.cosine_series(range_window)
    g_c = gain.peak_gain / (bandwidth_hz * a[0])
    t0, fs, n_rc = rc_ax
    half = int(math.ceil(16.0 * fs / bandwidth_hz)) + 1
    return _ideal_rc_blocks(contributions, a, g_c, t0, fs, n_rc, half, bandwidth_hz, f_c_hz), gain


def _ideal_rc_blocks(contributions, a, g_c, t0, fs, n_rc, half, bandwidth_hz, f_c_hz):
    for pc in contributions.iter_blocks():
        nk = pc.k.stop - pc.k.start
        rc = np.zeros((nk, n_rc), np.complex128)
        for k, sl in split_by_pulse(pc):
            m = sl.stop - sl.start
            if not m:
                continue
            tau = pc.tau0_s[sl]
            w = pc.amp_sqrt_w[sl] * g_c * np.exp(1j * (pc.phase0_rad[sl] - 2.0 * np.pi * f_c_hz * tau))
            centre = np.round((tau - t0) * fs).astype(np.int64)
            idx = centre[:, None] + np.arange(-half, half + 1)[None, :]
            delta = t0 + idx / fs - tau[:, None]
            bd = bandwidth_hz * delta
            chi = np.zeros_like(bd)
            for mm, am in enumerate(a):
                chi += am * 0.5 * (np.sinc(bd - mm) + np.sinc(bd + mm))
            chi *= bandwidth_hz
            ok = (idx >= 0) & (idx < n_rc) & (np.abs(delta) <= 16.0 / bandwidth_hz)
            val = np.where(ok, chi * w[:, None], 0.0)
            ii = np.where(ok, idx, 0).ravel()
            row = rc[k - pc.k.start]
            row += np.bincount(ii, weights=val.real.ravel(), minlength=n_rc)
            row += 1j * np.bincount(ii, weights=val.imag.ravel(), minlength=n_rc)
        yield pc.k.start, rc
