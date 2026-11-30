"""Independent physics for the IF-08 oracles.

Independence rule (uf.md IF-08): this module and the oracle modules import nothing from
radarsim.signal, radarsim.imaging, radarsim.calibration or radarsim.windows. LFM spectrum,
receiver filter, windows, delays, antenna gain and the radar equation are re-implemented here.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.special import fresnel

C = 299_792_458.0
KB = 1.380649e-23
T0 = 290.0


# ---------------------------------------------------------------- windows
def taylor_f(nbar: int, sll_db: float) -> list[float]:
    eta = 10.0 ** (abs(sll_db) / 20.0)
    A = math.acosh(eta) / math.pi
    sig2 = nbar * nbar / (A * A + (nbar - 0.5) ** 2)
    fm = []
    for m in range(1, nbar):
        p = 1.0
        for n in range(1, nbar):
            p *= 1.0 - m * m / (sig2 * (A * A + (n - 0.5) ** 2))
        q = 1.0
        for n in range(1, nbar):
            if n != m:
                q *= 1.0 - (m * m) / (n * n)
        fm.append(((-1.0) ** (m + 1)) * p / (2.0 * q))
    return fm


def window_series(kind: str, nbar=None, sll_db=None) -> list[float]:
    if kind == "uniform":
        return [1.0]
    if kind == "hamming":
        return [0.54, 0.46]
    if kind == "taylor":
        return [1.0] + [2.0 * f for f in taylor_f(int(nbar), float(sll_db))]
    raise ValueError(kind)


def window_on_band(kind: str, u: np.ndarray, nbar=None, sll_db=None) -> np.ndarray:
    """Window on normalised frequency u in [-1/2, 1/2] (0 outside)."""
    a = window_series(kind, nbar, sll_db)
    u = np.asarray(u, dtype=np.float64)
    w = np.zeros_like(u)
    for m, am in enumerate(a):
        w += am * np.cos(2.0 * np.pi * m * u)
    return np.where(np.abs(u) <= 0.5, w, 0.0)


# ---------------------------------------------------------------- waveform
def lfm_spectrum(f: np.ndarray, bandwidth: float, tp: float) -> np.ndarray:
    """Continuous FT of rect(t/tp) exp(j π (B/tp) t²) via Fresnel integrals."""
    k = bandwidth / tp
    a = math.sqrt(2.0 * k)
    f = np.asarray(f, dtype=np.float64)
    s1, c1 = fresnel(a * (-tp / 2 - f / k))
    s2, c2 = fresnel(a * (tp / 2 - f / k))
    return np.exp(-1j * np.pi * f * f / k) / a * ((c2 - c1) + 1j * (s2 - s1))


def rx_filter(f: np.ndarray, f_s: float, kind: str, rolloff) -> np.ndarray:
    af = np.abs(np.asarray(f, dtype=np.float64))
    edge = 0.5 * f_s * (1.0 - 1e-9)
    if kind == "ideal_nyquist":
        return (af < edge).astype(np.float64)
    f1 = (1.0 - rolloff) * f_s / 2.0
    h = np.where(af <= f1, 1.0, 0.0)
    m = (af > f1) & (af < edge)
    return np.where(m, 0.5 * (1.0 + np.cos(np.pi * (af - f1) / (f_s / 2.0 - f1))), h)


# ---------------------------------------------------------------- trigonometric sums
def trig_sum(coef: np.ndarray, modes: np.ndarray, x: np.ndarray, method: str = "gauss", tol_sp: int = 12) -> np.ndarray:
    """g(x_j) = Σ_k coef_k exp(i k x_j) for integer modes k and |x_j| < π.

    method "direct": explicit sum. method "gauss": Greengard–Lee Gaussian-gridding type-2 NUFFT
    (oversampling R = 2, spreading half-width tol_sp grid points; relative error ~ e^{-π·tol_sp·0.75},
    about 1e-12 for tol_sp = 12), numerically equivalent to the explicit sum."""
    coef = np.asarray(coef, dtype=np.complex128)
    modes = np.asarray(modes, dtype=np.int64)
    x = np.asarray(x, dtype=np.float64)
    if method == "direct":
        out = np.empty(x.shape, np.complex128)
        for s in range(0, x.size, 256):
            out.flat[s:s + 256] = np.exp(1j * np.outer(x.flat[s:s + 256], modes)) @ coef
        return out
    kmax = int(np.max(np.abs(modes))) if modes.size else 0
    N = 2 * kmax + 2
    R = 2
    M = R * N
    tau = math.pi * tol_sp / (N * N * R * (R - 0.5))
    H = np.zeros(M, np.complex128)
    H[modes % M] = coef * math.sqrt(math.pi / tau) * np.exp(modes.astype(np.float64) ** 2 * tau)
    h = np.fft.ifft(H) * M                      # h(ξ_m) = Σ_k H_k e^{ikξ_m}, ξ_m = 2πm/M
    xm = np.mod(x, 2 * math.pi)
    base = np.floor(xm * M / (2 * math.pi)).astype(np.int64)
    j = np.arange(-tol_sp + 1, tol_sp + 1)
    idx = base[..., None] + j
    xi = idx * (2 * math.pi / M)
    g = np.exp(-(xm[..., None] - xi) ** 2 / (4 * tau))
    return np.sum(h[idx % M] * g, axis=-1) / M


# ---------------------------------------------------------------- geometry
def delays(p: np.ndarray, v: np.ndarray, x: np.ndarray, model: str):
    """Two-way delay and d tau/du for pulses p,v [k,3] and points x [n,3]."""
    dtx = p[:, None, :] - x[None, :, :]
    rtx = np.linalg.norm(dtx, axis=-1)
    if model == "stop_and_go":
        return 2.0 * rtx / C, np.zeros_like(rtx)
    tau = 2.0 * rtx / C
    for _ in range(10):
        drx = dtx + v[:, None, :] * tau[..., None]
        tau_new = (rtx + np.linalg.norm(drx, axis=-1)) / C
        if np.max(np.abs(tau_new - tau)) <= 1e-15:
            tau = tau_new
            break
        tau = tau_new
    drx = dtx + v[:, None, :] * tau[..., None]
    rrx = np.linalg.norm(drx, axis=-1)
    a = np.sum(dtx * v[:, None, :], axis=-1) / rtx
    b = np.sum(drx * v[:, None, :], axis=-1) / rrx
    return tau, (a + b) / (C - b)


def beam_axes(v: np.ndarray, look_side: str, look_angle: float):
    ua = v / np.linalg.norm(v, axis=1, keepdims=True)
    z = np.array([0.0, 0.0, 1.0])
    side = np.cross(ua, z)
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    if look_side == "left":
        side = -side
    zp = z - (ua @ z)[:, None] * ua
    zp /= np.linalg.norm(zp, axis=1, keepdims=True)
    bore = -math.cos(look_angle) * zp + math.sin(look_angle) * side
    el = np.cross(bore, ua)
    el /= np.linalg.norm(el, axis=1, keepdims=True)
    return ua, el, bore


def one_way_gain(p, v, x, look_side, look_angle, L_a, H_a, lam):
    ua, el, bore = beam_axes(v, look_side, look_angle)
    d = x[None, :, :] - p[:, None, :]
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    u = np.einsum("kni,ki->kn", d, ua)
    w = np.einsum("kni,ki->kn", d, el)
    fwd = np.einsum("kni,ki->kn", d, bore) > 0
    g0 = 4.0 * math.pi * L_a * H_a / lam ** 2
    return np.where(fwd, g0 * np.sinc(L_a * u / lam) ** 2 * np.sinc(H_a * w / lam) ** 2, 0.0)


def az_weights(p, v, x, kind, nbar, sll, psi_ap):
    ua = v / np.linalg.norm(v, axis=1, keepdims=True)
    d = x[None, :, :] - p[:, None, :]
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    psi = np.arcsin(np.clip(np.einsum("kni,ki->kn", d, ua), -1, 1))
    return np.where(np.abs(psi) <= psi_ap / 2, window_on_band(kind, psi / psi_ap, nbar, sll), 0.0)
