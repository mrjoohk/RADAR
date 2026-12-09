"""UF-08-28 orientation_estimator and UF-08-29 pauli_components (REQ-029, REQ-030).

Independence rule: no import from radarsim.scattering, radarsim.scene or radarsim.config.
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError


def _stack(metric: str, *arrays):
    a = [np.asarray(x).astype(np.complex128).reshape(-1) for x in arrays]
    if len({len(x) for x in a}) != 1 or not all(np.all(np.isfinite(x)) for x in a):
        raise EvaluationError(metric, "input mismatch")
    return a


def orientation_estimator(s_hh, s_hv, s_vv) -> tuple[float, int]:
    """Polarization orientation angle from the circular-basis correlation (Lee et al. 2002; UF-08-28).

    s_RR = (s_hh - s_vv + 2j s_hv)/2, s_LL = (s_vv - s_hh + 2j s_hv)/2,
    theta = (arg<s_RR s_LL*> + pi)/4, folded by -pi/2 when > pi/4, so theta is in (-pi/4, pi/4].
    With the IF-03 basis convention, S = Q(t) diag(a, b) Q(t)^T (a != b) returns t with its sign.

    Returns:
        (theta_or_rad float or NaN when <s_RR s_LL*> = 0, number of cells used).
    Raises:
        EvaluationError: no cells, length mismatch or non-finite input.
    """
    hh, hv, vv = _stack("orientation", s_hh, s_hv, s_vv)
    if len(hh) == 0:
        raise EvaluationError("orientation", "no cells")
    rr = (hh - vv + 2j * hv) / 2.0
    ll = (vv - hh + 2j * hv) / 2.0
    c = np.mean(rr * np.conj(ll))
    if c == 0:
        return math.nan, len(hh)
    theta = (math.atan2(c.imag, c.real) + math.pi) / 4.0
    if theta > math.pi / 4.0:
        theta -= math.pi / 2.0
    return theta, len(hh)


def pauli_components(s_hh, s_hv, s_vv) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Pauli odd |hh + vv|^2, even |hh - vv|^2 and cross 4|hv|^2 (float64, element-wise; UF-08-29)."""
    hh, hv, vv = _stack("pauli", s_hh, s_hv, s_vv)
    return np.abs(hh + vv) ** 2, np.abs(hh - vv) ** 2, 4.0 * np.abs(hv) ** 2
