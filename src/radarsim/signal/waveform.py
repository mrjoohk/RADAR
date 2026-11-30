"""UF-04-01 make_lfm_waveform: baseband LFM waveform with analytic evaluation and the
band-limited spectrum S(f)·H_rx(f).

S(f) is the continuous-time Fourier transform of rect(t/tp)·exp(j pi kappa t^2), evaluated in
closed form with Fresnel integrals (exact; equivalent to the oversample -> infinity limit of
"evaluate replica oversampled, then FFT"). Moments M_m(f) = ∫ t^m s(t) e^{-j2πft} dt are
provided for the intra-pulse Doppler expansion used by impulse_fft.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.special import fresnel

from ..errors import SignalError
from ..types import ReceiverFilterSpec


def receiver_response(f: np.ndarray, f_s: float, spec: ReceiverFilterSpec) -> np.ndarray:
    """H_rx(f): ideal_nyquist passes |f| < f_s/2; raised_cosine tapers from (1-r) f_s/2 to f_s/2."""
    af = np.abs(np.asarray(f, dtype=np.float64))
    nyq = f_s / 2.0
    if spec.kind == "ideal_nyquist":
        # tolerance: fftfreq may place the Nyquist bin a few ulp below f_s/2
        return (af < nyq * (1.0 - 1e-9)).astype(np.float64)
    if spec.kind == "raised_cosine":
        r = float(spec.rolloff)
        f1 = (1.0 - r) * nyq
        h = np.zeros_like(af)
        h[af <= f1] = 1.0
        mid = (af > f1) & (af < nyq * (1.0 - 1e-9))
        h[mid] = 0.5 * (1.0 + np.cos(np.pi * (af[mid] - f1) / (nyq - f1)))
        return h
    raise SignalError(f"unknown receiver filter {spec.kind}")


@dataclass(frozen=True)
class WaveformSpec:
    kind: str
    bandwidth_hz: float
    pulse_width_s: float
    chirp_rate_hz_per_s: float
    f_s_hz: float
    replica: np.ndarray = field(repr=False)
    receiver_filter: ReceiverFilterSpec = ReceiverFilterSpec()

    @property
    def n_rep(self) -> int:
        return int(self.replica.shape[0])

    def evaluate(self, t: np.ndarray) -> np.ndarray:
        """s(t) = rect(t/tp) exp(j pi kappa t^2); |t| = tp/2 is inside (value 1 magnitude)."""
        t = np.asarray(t, dtype=np.float64)
        if not np.all(np.isfinite(t)):
            raise SignalError("non-finite time")
        inside = np.abs(t) <= self.pulse_width_s / 2.0
        return np.where(inside, np.exp(1j * np.pi * self.chirp_rate_hz_per_s * t * t), 0.0 + 0.0j)

    # -- spectra ----------------------------------------------------------------
    def continuous_spectrum(self, f: np.ndarray) -> np.ndarray:
        """S(f) = ∫_{-tp/2}^{tp/2} exp(j pi kappa t^2 - j 2 pi f t) dt (closed form)."""
        return self.moment_spectra(f, 0)[0]

    def moment_spectra(self, f: np.ndarray, order: int) -> list[np.ndarray]:
        """[M_0 .. M_order], M_m(f) = ∫ t^m s(t) e^{-j2πft} dt (recursion via integration by parts)."""
        f = np.asarray(f, dtype=np.float64)
        k = self.chirp_rate_hz_per_s
        T = self.pulse_width_s / 2.0
        a = math.sqrt(2.0 * k)
        x1 = a * (-T - f / k)
        x2 = a * (T - f / k)
        s1, c1 = fresnel(x1)
        s2, c2 = fresnel(x2)
        m0 = np.exp(-1j * np.pi * f * f / k) / a * ((c2 - c1) + 1j * (s2 - s1))
        out = [m0]
        if order >= 1:
            e_hi = np.exp(1j * np.pi * k * T * T - 2j * np.pi * f * T)
            e_lo = np.exp(1j * np.pi * k * T * T + 2j * np.pi * f * T)
            jk = 2j * np.pi * k
            for m in range(1, order + 1):
                bnd = (T ** (m - 1)) * e_hi - ((-T) ** (m - 1)) * e_lo
                prev2 = out[m - 2] if m >= 2 else 0.0
                mm = (bnd - (m - 1) * prev2 + 2j * np.pi * f * out[m - 1]) / jk
                out.append(mm)
        return out

    def receiver_response(self, f: np.ndarray) -> np.ndarray:
        return receiver_response(f, self.f_s_hz, self.receiver_filter)

    def spectrum(self, n_fft: int, oversample: int = 1) -> np.ndarray:
        """S(f)·H_rx(f) on fftfreq(oversample·n_fft, 1/(oversample·f_s)), DFT-scaled for the
        stored replica convention (sample 0 at t = -(N_rep-1)/(2 f_s)):
        value = (oversample·f_s)·S(f)·H_rx(f)·exp(-j2πf (N_rep-1)/(2 f_s)).
        """
        if n_fft < 1 or oversample < 1:
            raise SignalError("spectrum length must be >= 1")
        rate = oversample * self.f_s_hz
        f = np.fft.fftfreq(oversample * n_fft, 1.0 / rate)
        d = (self.n_rep - 1) / (2.0 * self.f_s_hz)
        return rate * self.continuous_spectrum(f) * self.receiver_response(f) * np.exp(-2j * np.pi * f * d)


def make_lfm_waveform(bandwidth_hz: float, pulse_width_s: float, f_s_hz: float,
                      receiver_filter: ReceiverFilterSpec | None = None) -> WaveformSpec:
    """UF-04-01: replica t_m = (m - (N_rep-1)/2)/f_s, chirp rate kappa = B/tp."""
    rf = receiver_filter or ReceiverFilterSpec()
    if not (bandwidth_hz > 0 and pulse_width_s > 0 and f_s_hz > 0):
        raise SignalError("waveform parameters must be > 0")
    n_rep = int(math.ceil(pulse_width_s * f_s_hz))
    if n_rep < 2:
        raise SignalError("replica too short")
    kappa = bandwidth_hz / pulse_width_s
    t = (np.arange(n_rep) - (n_rep - 1) / 2.0) / f_s_hz
    inside = np.abs(t) <= pulse_width_s / 2.0
    replica = np.where(inside, np.exp(1j * np.pi * kappa * t * t), 0.0).astype(np.complex128)
    replica.flags.writeable = False
    return WaveformSpec("lfm", float(bandwidth_hz), float(pulse_width_s), kappa, float(f_s_hz), replica, rf)
