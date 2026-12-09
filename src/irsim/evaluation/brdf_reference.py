"""UF-10-07 dhr_quadrature_reference — independent hemisphere quadrature of a BRDF.

Takes the BRDF as a callable, so it imports no irsim chain module.
"""
from __future__ import annotations

import math
from typing import Callable

import numpy as np

from ..errors import EvaluationError

_CHUNK = 1 << 17


def _gl(a: float, b: float, n: int) -> tuple[np.ndarray, np.ndarray]:
    x, w = np.polynomial.legendre.leggauss(n)
    return 0.5 * (b - a) * x + 0.5 * (b + a), 0.5 * (b - a) * w


def _block(brdf: Callable, wi: np.ndarray, th: tuple, ph: tuple, n_t: int, n_p: int) -> np.ndarray:
    t, wt = _gl(th[0], th[1], n_t)
    p, wp = _gl(ph[0], ph[1], n_p)
    tt, pp = np.meshgrid(t, p, indexing="ij")
    ww = (wt[:, None] * wp[None, :] * np.cos(tt) * np.sin(tt)).ravel()
    st = np.sin(tt).ravel()
    wr = np.column_stack([st * np.cos(pp).ravel(), st * np.sin(pp).ravel(), np.cos(tt).ravel()])
    total = None
    for s in range(0, wr.shape[0], _CHUNK):
        e = slice(s, s + _CHUNK)
        n = wr[e].shape[0]
        f = np.asarray(brdf(np.repeat(wi[None, :], n, 0), wr[e], np.tile([0.0, 0.0, 1.0], (n, 1))))
        if np.any(f < 0):
            raise EvaluationError("dhr", "negative_brdf", "BRDF returned a negative value")
        part = ww[e] @ f
        total = part if total is None else total + part
    return total


def dhr_quadrature_reference(brdf: Callable, theta_i: float, n_theta: int = 512, n_phi: int = 1024,
                             lobe_hint_rad: float | None = None) -> np.ndarray:
    """∫ f_r cos θ_r dΩ_r over the upper hemisphere for incidence θ_i [rad] → float64 [L].

    θ_r and φ_r use Gauss–Legendre blocks. The block around the mirror direction (± 3σ, σ =
    lobe_hint_rad, default 5°) is integrated again at 4× density; the difference is the error
    estimate. Above 1e-5 the node counts double once; still above → not_converged.
    """
    if not (0.0 <= theta_i < math.radians(89.9)):
        raise EvaluationError("dhr", "bad_request", f"theta_i = {math.degrees(theta_i):.3f} deg")
    sig = lobe_hint_rad if lobe_hint_rad is not None else math.radians(5.0)
    wi = np.array([math.sin(theta_i), 0.0, math.cos(theta_i)])         # mirror at φ = π
    a, b = max(0.0, theta_i - 3 * sig), min(math.pi / 2, theta_i + 3 * sig)
    dphi = math.pi if a == 0.0 else min(math.pi, 3 * sig / math.sin(a))
    th_blocks = [x for x in ((0.0, a), (a, b), (b, math.pi / 2)) if x[1] > x[0]]
    ph_blocks = [(math.pi - dphi, math.pi + dphi)]
    if dphi < math.pi:
        ph_blocks.append((math.pi + dphi, 3 * math.pi - dphi))
    for attempt in range(2):
        n_t, n_p = (n_theta // 2) * 2 ** attempt, (n_phi // 2) * 2 ** attempt
        coarse = fine = 0.0
        for th in th_blocks:
            for ph in ph_blocks:
                v = _block(brdf, wi, th, ph, n_t, n_p)
                coarse = coarse + v
                is_mirror = th == (a, b) or (a == 0.0 and th[0] == 0.0 and th[1] == b)
                fine = fine + (_block(brdf, wi, th, ph, 4 * n_t, 4 * n_p)
                               if is_mirror and ph == ph_blocks[0] else v)
        err = float(np.max(np.abs(np.asarray(fine) - np.asarray(coarse))))
        if err <= 1e-5:
            return np.asarray(fine, dtype=np.float64)
    raise EvaluationError("dhr", "not_converged", f"error estimate {err:.3g} > 1e-5")
