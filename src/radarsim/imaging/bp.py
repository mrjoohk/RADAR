"""UF-05-05 azimuth_weights (also reused by IF-06), UF-05-07 backproject_block,
UF-05-10 subaperture_weights (P1-3), UF-05-11 sub-aperture accumulation inside backproject_block (P1-3)."""
from __future__ import annotations

import math

import numpy as np

from ..errors import ImagingError
from ..types import SubapertureSpec, WindowSpec
from .. import windows as win
from ..signal.geometry import two_way_delay
from .interp import gather_lines

_MAX_GATHER = 1 << 21


def squint_angles(pos_m: np.ndarray, u_along: np.ndarray, pix_xyz_m: np.ndarray) -> np.ndarray:
    """ψ [k, n_pix] = asin(d·u_along), d = (x - p)/|x - p| (pixel ahead of the platform: ψ > 0)."""
    p = np.atleast_2d(np.asarray(pos_m, dtype=np.float64))
    x = np.asarray(pix_xyz_m, dtype=np.float64).reshape(-1, 3)
    if x.shape[0] == 0:
        return np.zeros((p.shape[0], 0))
    d = x[None, :, :] - p[:, None, :]
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    s = np.clip(np.einsum("kni,ki->kn", d, np.atleast_2d(u_along)), -1.0, 1.0)
    return np.arcsin(s)


def _window_weights(psi: np.ndarray, az_window: WindowSpec, center_rad: float, width_rad: float) -> np.ndarray:
    xn = (psi - center_rad) / width_rad + 0.5
    inside = np.abs(psi - center_rad) <= width_rad / 2.0
    w = win.window_values(az_window, xn)
    return np.where(inside, w, 0.0)


def azimuth_weights(pos_m: np.ndarray, u_along: np.ndarray, pix_xyz_m: np.ndarray, az_window: WindowSpec,
                    processed_aperture_rad: float, psi: np.ndarray | None = None) -> np.ndarray:
    """w [k, n_pix]: window(ψ/Ψ + 1/2) for |ψ| <= Ψ/2, ψ = asin(d·u_along), d = (x - p)/|x - p|."""
    if psi is None:
        psi = squint_angles(pos_m, u_along, pix_xyz_m)
    if psi.shape[1] == 0:
        return psi
    return _window_weights(psi, az_window, 0.0, processed_aperture_rad)


def subaperture_weights(pos_m: np.ndarray, u_along: np.ndarray, pix_xyz_m: np.ndarray, az_window: WindowSpec,
                        sub: SubapertureSpec, psi: np.ndarray | None = None) -> np.ndarray:
    """UF-05-10: w [k, n_pix] = window((ψ − center)/width + 1/2) for |ψ − center| <= width/2, else 0.
    center = 0, width = Ψ gives the UF-05-05 weights bit for bit."""
    c, wd = float(sub.center_rad), float(sub.width_rad)
    if not (math.isfinite(wd) and wd > 0.0 and math.isfinite(c)):
        raise ImagingError("invalid subaperture width")
    if psi is None:
        psi = squint_angles(pos_m, u_along, pix_xyz_m)
    if psi.shape[1] == 0:
        return psi
    return _window_weights(psi, az_window, c, wd)


def backproject_block(rc_up: np.ndarray, up_axis: tuple, pos_m: np.ndarray, vel_mps: np.ndarray,
                      pix_xyz_m: np.ndarray, processing_delay_model: str, f_c_hz: float,
                      chirp_rate: float | None, w: np.ndarray, acc: np.ndarray, h_taps: int,
                      sub_w: list | None = None, sub_acc: np.ndarray | None = None) -> np.ndarray:
    """acc += Σ_k w·interp(rc_k, τ_q)·exp(+j2π f_c τ0), pulses ascending; τ_q = τ0 (+ f_c τ̇/κ if exact).

    UF-05-11 (P1-3): sub_acc[l] += the same sum with weights sub_w[l]; the interpolated values are shared and
    the full-aperture expression and order are unchanged, so acc does not depend on the sub-apertures."""
    if acc.dtype != np.complex128:
        raise ImagingError("accumulator must be complex128")
    K = rc_up.shape[0]
    n_pix = pix_xyz_m.shape[0]
    L = 0 if sub_w is None else len(sub_w)
    if L and (sub_acc is None or sub_acc.shape != (L, n_pix) or sub_acc.dtype != np.complex128):
        raise ImagingError("subaperture accumulator shape")
    if n_pix == 0 or K == 0:
        return acc
    sub = max(1, _MAX_GATHER // (n_pix * 2 * h_taps))
    for s0 in range(0, K, sub):
        s1 = min(K, s0 + sub)
        ws = w[s0:s1]
        full = bool(np.any(ws))
        live = [l for l in range(L) if np.any(sub_w[l][s0:s1])]
        if not full and not live:
            continue
        tau0, rate = two_way_delay(pos_m[s0:s1], vel_mps[s0:s1], pix_xyz_m, processing_delay_model)
        tq = tau0
        if processing_delay_model == "exact" and chirp_rate:
            tq = tau0 + f_c_hz * rate / chirp_rate
        vals = gather_lines(rc_up[s0:s1], up_axis, tq, h_taps)
        e = np.exp(2j * np.pi * f_c_hz * tau0)
        if full:
            contrib = ws * vals * e
            acc += contrib.sum(axis=0)
            if not np.all(np.isfinite(acc)):
                raise ImagingError(f"non-finite accumulation (pulse block from {s0})")
        for l in live:
            sub_acc[l] += (sub_w[l][s0:s1] * vals * e).sum(axis=0)
            if not np.all(np.isfinite(sub_acc[l])):
                raise ImagingError(f"non-finite sub-aperture accumulation (pulse block from {s0})")
    return acc
