"""UF-05-05 azimuth_weights (also reused by IF-06), UF-05-07 backproject_block."""
from __future__ import annotations

import numpy as np

from ..errors import ImagingError
from ..types import WindowSpec
from .. import windows as win
from ..signal.geometry import two_way_delay
from .interp import gather_lines

_MAX_GATHER = 1 << 21


def azimuth_weights(pos_m: np.ndarray, u_along: np.ndarray, pix_xyz_m: np.ndarray, az_window: WindowSpec,
                    processed_aperture_rad: float) -> np.ndarray:
    """w [k, n_pix]: window(ψ/Ψ + 1/2) for |ψ| <= Ψ/2, ψ = asin(d·u_along), d = (x - p)/|x - p|."""
    p = np.atleast_2d(np.asarray(pos_m, dtype=np.float64))
    x = np.asarray(pix_xyz_m, dtype=np.float64).reshape(-1, 3)
    if x.shape[0] == 0:
        return np.zeros((p.shape[0], 0))
    d = x[None, :, :] - p[:, None, :]
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    s = np.clip(np.einsum("kni,ki->kn", d, np.atleast_2d(u_along)), -1.0, 1.0)
    psi = np.arcsin(s)
    xn = psi / processed_aperture_rad + 0.5
    inside = np.abs(psi) <= processed_aperture_rad / 2.0
    w = win.window_values(az_window, xn)
    return np.where(inside, w, 0.0)


def backproject_block(rc_up: np.ndarray, up_axis: tuple, pos_m: np.ndarray, vel_mps: np.ndarray,
                      pix_xyz_m: np.ndarray, processing_delay_model: str, f_c_hz: float,
                      chirp_rate: float | None, w: np.ndarray, acc: np.ndarray, h_taps: int) -> np.ndarray:
    """acc += Σ_k w·interp(rc_k, τ_q)·exp(+j2π f_c τ0), pulses ascending; τ_q = τ0 (+ f_c τ̇/κ if exact)."""
    if acc.dtype != np.complex128:
        raise ImagingError("accumulator must be complex128")
    K = rc_up.shape[0]
    n_pix = pix_xyz_m.shape[0]
    if n_pix == 0 or K == 0:
        return acc
    sub = max(1, _MAX_GATHER // (n_pix * 2 * h_taps))
    for s0 in range(0, K, sub):
        s1 = min(K, s0 + sub)
        ws = w[s0:s1]
        if not np.any(ws):
            continue
        tau0, rate = two_way_delay(pos_m[s0:s1], vel_mps[s0:s1], pix_xyz_m, processing_delay_model)
        tq = tau0
        if processing_delay_model == "exact" and chirp_rate:
            tq = tau0 + f_c_hz * rate / chirp_rate
        vals = gather_lines(rc_up[s0:s1], up_axis, tq, h_taps)
        contrib = ws * vals * np.exp(2j * np.pi * f_c_hz * tau0)
        acc += contrib.sum(axis=0)
        if not np.all(np.isfinite(acc)):
            raise ImagingError(f"non-finite accumulation (pulse block from {s0})")
    return acc
