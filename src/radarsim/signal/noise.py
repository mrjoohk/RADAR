"""UF-04-11 add_thermal_noise: circular complex Gaussian receiver noise, pulse-row order.

Variance per raw sample P = k·T0·F·f_s. Each pulse row draws standard_normal(2·n_draw)
(first half real, second half imaginary) from the host noise generator.
rc mode: n_draw = n_fft white samples shaped by filt = conj(S·H_rx)·W in the frequency domain,
first N_rc samples added.
"""
from __future__ import annotations

import math

import numpy as np

from ..constants import K_BOLTZMANN, T0_K
from ..errors import SignalError


def noise_power_w(F_db: float, f_s_hz: float) -> float:
    return K_BOLTZMANN * T0_K * 10.0 ** (F_db / 10.0) * f_s_hz


class ThermalNoise:
    def __init__(self, kind: str, F_db: float, f_s_hz: float, rng: np.random.Generator, enable: bool,
                 filt: np.ndarray | None = None) -> None:
        if kind not in ("raw", "rc"):
            raise SignalError(f"invalid noise kind {kind!r}")
        if kind == "rc" and enable and filt is None:
            raise SignalError("rc noise requires filter")
        self.kind = kind
        self.enable = bool(enable)
        self.rng = rng
        self.filt = None if filt is None else np.asarray(filt, dtype=np.complex128)
        self.power_w = noise_power_w(F_db, f_s_hz) if enable else 0.0
        self.next_k = 0

    def add(self, block: np.ndarray, k0: int) -> np.ndarray:
        if not self.enable:
            return block
        if k0 != self.next_k:
            raise SignalError(f"noise blocks out of order (expected k0={self.next_k}, got {k0})", k0)
        k, n = block.shape
        sd = math.sqrt(self.power_w / 2.0)
        out = np.array(block, copy=True)
        for r in range(k):
            if self.kind == "raw":
                z = self.rng.standard_normal(2 * n)
                out[r] += (sd * (z[:n] + 1j * z[n:])).astype(out.dtype)
            else:
                nf = self.filt.shape[0]
                z = self.rng.standard_normal(2 * nf)
                w = sd * (z[:nf] + 1j * z[nf:])
                shaped = np.fft.ifft(np.fft.fft(w) * self.filt)
                if n > nf:
                    raise SignalError("rc row longer than noise FFT length")
                out[r] += shaped[:n].astype(out.dtype)
        self.next_k = k0 + k
        return out


def add_thermal_noise(block: np.ndarray, kind: str, F_db: float, f_s_hz: float, rng: np.random.Generator,
                      enable: bool, filt: np.ndarray | None = None, k0: int = 0,
                      state: ThermalNoise | None = None):
    """Functional form of UF-04-11. Returns (block_noisy, noise_power_w)."""
    st = state or ThermalNoise(kind, F_db, f_s_hz, rng, enable, filt)
    if state is None:
        st.next_k = k0
    return st.add(block, k0), st.power_w
