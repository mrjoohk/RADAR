"""UF-01-08 face_incidence_range: exact local-incidence extremes of a planar face over front-facing pulses.

Used by IF-01 (nominal straight trajectory) and IF-02 (actual trajectory) for the surface-model validity check
(REQ-027: SPM [0, 70] deg, Oh [10, 70] deg). For a pulse at p with height h = n.(p - origin) above the plane,
every point x of the face sees cos theta = h / |p - x|, so front/back is the same for the whole face.
"""
from __future__ import annotations

import numpy as np

from ..errors import RadarSimError
from ..types import FaceFrame

NORMAL_TOL = 1e-9


def _inside(poly: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Even-odd point-in-polygon test (any simple polygon)."""
    x, y = pts[:, 0][:, None], pts[:, 1][:, None]
    x0, y0 = poly[:, 0][None, :], poly[:, 1][None, :]
    x1, y1 = np.roll(poly[:, 0], -1)[None, :], np.roll(poly[:, 1], -1)[None, :]
    straddle = (y0 > y) != (y1 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xc = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
    return np.count_nonzero(straddle & (x < xc), axis=1) % 2 == 1


def _boundary_distance(poly: np.ndarray, pts: np.ndarray) -> np.ndarray:
    a = poly[None, :, :]
    b = np.roll(poly, -1, axis=0)[None, :, :]
    ab = b - a
    ap = pts[:, None, :] - a
    L2 = np.einsum("...i,...i->...", ab, ab)
    t = np.clip(np.einsum("...i,...i->...", ap, ab) / np.where(L2 > 0, L2, 1.0), 0.0, 1.0)
    d = ap - t[..., None] * ab
    return np.sqrt(np.min(np.einsum("...i,...i->...", d, d), axis=1))


def face_incidence_range(face: FaceFrame, pos_m) -> tuple[tuple[float, float] | None, int]:
    """(theta_min, theta_max) of the local incidence angle over all front-facing pulses (UF-01-08).

    theta_max uses the farthest vertex; theta_min is 0 when the foot of the perpendicular lies in the polygon,
    otherwise arctan(e / h) with e the distance from the foot to the polygon boundary.

    Args:
        face: FaceFrame (UF-03-06).
        pos_m: float64 [K, 3] ENU platform positions, K >= 1.
    Returns:
        ((theta_min, theta_max) rad, or None when no pulse is in front, n_front_pulses).
    Raises:
        RadarSimError: invalid input (internal invariant).
    """
    p = np.asarray(pos_m, dtype=np.float64)
    n = np.asarray(face.normal, dtype=np.float64)
    if (p.ndim != 2 or p.shape[0] < 1 or p.shape[1] != 3 or not np.all(np.isfinite(p)) or n.shape != (3,)
            or abs(np.linalg.norm(n) - 1.0) > NORMAL_TOL):
        raise RadarSimError("internal_invariant", None, "invalid incidence-range input")
    d = p - face.origin_m
    h = d @ n
    front = h > 0.0
    nf = int(np.count_nonzero(front))
    if nf == 0:
        return None, 0
    pf, hf = p[front], h[front]
    verts = face.to_xyz(face.uv_m)
    dist = np.linalg.norm(pf[:, None, :] - verts[None, :, :], axis=2).max(axis=1)
    theta_max = np.arctan2(np.sqrt(np.maximum(dist * dist - hf * hf, 0.0)), hf)
    foot = np.column_stack([d[front] @ face.u, d[front] @ face.v])
    poly = np.asarray(face.uv_m, dtype=np.float64)
    e = _boundary_distance(poly, foot)
    e[_inside(poly, foot)] = 0.0
    theta_min = np.arctan2(e, hf)
    return (float(theta_min.min()), float(theta_max.max())), nf
