"""UF-03-18 canonical_scattering: BSA scattering matrices of point and canonical targets (REQ-029, P1-A15)."""
from __future__ import annotations

import math

import numpy as np

from ..errors import SceneError
from .channel import CHANNELS

RECIPROCITY_REL = 1e-12
_ELEMENT = {"HH": (0, 0), "HV": (0, 1), "VH": (0, 1), "VV": (1, 1)}


def _user_matrix(m, target_id):
    a = np.asarray(m)
    if a.shape == (2, 2, 2) and not np.iscomplexobj(a):
        a = a[..., 0].astype(np.float64) + 1j * a[..., 1].astype(np.float64)
    a = np.asarray(a, dtype=np.complex128)
    if a.shape != (2, 2) or not np.all(np.isfinite(a)):
        raise SceneError("invalid scattering matrix", target_id)
    peak = np.max(np.abs(a))
    if peak == 0.0 or abs(a[0, 1] - a[1, 0]) > RECIPROCITY_REL * peak:
        raise SceneError("invalid scattering matrix", target_id)
    a[1, 0] = a[0, 1]
    return a


def canonical_scattering(target_spec: dict, channel: str) -> tuple[np.ndarray, float, float]:
    """BSA scattering matrix and the requested channel's intensity gain and phase shift (UF-03-18).

    plate, trihedral, sphere: diag(1, 1); dihedral with psi = orientation: [[cos 2psi, sin 2psi], [sin 2psi, -cos 2psi]];
    point: user matrix (reciprocal) or diag(1, 1).

    Args:
        target_spec: validated target dict (kind point | canonical).
        channel: HH | HV | VH | VV.
    Returns:
        (S complex128 [2, 2] symmetric, gain = |S_pq|^2, phase_shift_rad = arg S_pq, 0 when S_pq = 0).
    Raises:
        SceneError: unknown channel, invalid matrix, orientation on a non-dihedral target.
    """
    if channel not in CHANNELS:
        raise SceneError("unknown polarization channel")
    tid = target_spec.get("id")
    kind = target_spec.get("kind")
    if kind == "point":
        m = target_spec.get("scattering_matrix")
        s = np.eye(2, dtype=np.complex128) if m is None else _user_matrix(m, tid)
    else:
        shape = target_spec.get("shape")
        orient = target_spec.get("orientation_deg")
        if shape == "dihedral":
            if "orientation_rad" in target_spec and target_spec["orientation_rad"] is not None:
                psi = float(target_spec["orientation_rad"])
            else:
                psi = math.radians(float(orient)) if orient is not None else 0.0
            c, sn = math.cos(2.0 * psi), math.sin(2.0 * psi)
            s = np.array([[c, sn], [sn, -c]], dtype=np.complex128)
        else:
            if orient is not None or target_spec.get("orientation_rad") is not None:
                raise SceneError("orientation only for dihedral", tid)
            s = np.eye(2, dtype=np.complex128)
    e = s[_ELEMENT[channel]]
    gain = float(abs(e) ** 2)
    return s, gain, (float(np.angle(e)) if gain > 0.0 else 0.0)
