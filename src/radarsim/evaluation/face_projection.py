"""IF-08 P1-3 (2026-12-05) UF-08-20 project_face: radar-geometry projection of a planar face onto the image grid.

Independence rule: no IF-03/04/05/06 imports; the straight-track geometry is recomputed here.
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError

STRAIGHT_TOL_M = 1e-3
PLANAR_TOL_M = 1e-3


def _fit_line(pos: np.ndarray) -> tuple:
    p0 = pos.mean(axis=0)
    _u, _s, vt = np.linalg.svd(pos - p0, full_matrices=False)
    u = vt[0] / np.linalg.norm(vt[0])
    d = pos - p0
    resid = d - np.outer(d @ u, u)
    return p0, u, float(np.max(np.linalg.norm(resid, axis=1)))


def _plane(poly: np.ndarray) -> tuple:
    n = np.cross(poly, np.roll(poly, -1, axis=0)).sum(axis=0)
    nn = np.linalg.norm(n)
    if nn == 0.0:
        raise EvaluationError("face_projection", "degenerate polygon")
    n /= nn
    o = poly.mean(axis=0)
    if np.max(np.abs((poly - o) @ n)) > PLANAR_TOL_M:
        raise EvaluationError("face_projection", "polygon not planar within 1 mm")
    ref = np.array([1.0, 0.0, 0.0]) if abs(n[0]) <= 0.9 else np.array([0.0, 1.0, 0.0])
    e1 = ref - (ref @ n) * n
    e1 /= np.linalg.norm(e1)
    return o, n, e1, np.cross(n, e1)


def _inside(px: np.ndarray, py: np.ndarray, poly: np.ndarray) -> np.ndarray:
    ins = np.zeros(px.shape, bool)
    m = len(poly)
    for i in range(m):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % m]
        cond = (y1 > py) != (y2 > py)
        with np.errstate(divide="ignore", invalid="ignore"):
            xc = (x2 - x1) * (py - y1) / (y2 - y1) + x1
        ins ^= cond & (px < xc)
    return ins


def project_face(polygon_m: np.ndarray, platform_pos_m: np.ndarray, x_m: np.ndarray, y_m: np.ndarray, z_m: float,
                 res_m: tuple, inset_res: float = 3.0) -> tuple:
    """(mask bool [Ny, Nx], h_m float64 [Ny, Nx] (NaN outside)): pixel g images the face point q with the same
    along-track coordinate and the same distance to the (straight) track line, the intersection nearest to g;
    the mask is eroded by ceil(inset·ρ/Δ) pixels per axis (rows: ρ_ground, columns: ρ_az)."""
    poly = np.asarray(polygon_m, dtype=np.float64)
    pos = np.asarray(platform_pos_m, dtype=np.float64)
    x = np.asarray(x_m, dtype=np.float64)
    y = np.asarray(y_m, dtype=np.float64)
    if poly.ndim != 2 or poly.shape[1] != 3 or poly.shape[0] < 3 or not np.all(np.isfinite(poly)):
        raise EvaluationError("face_projection", "polygon must be [M >= 3, 3] finite")
    rho_g, rho_a = (float(r) for r in res_m)
    if not (rho_g > 0 and rho_a > 0 and inset_res >= 0):
        raise EvaluationError("face_projection", "resolution must be > 0 and inset >= 0")
    p0, ua, resid = _fit_line(pos)
    if resid > STRAIGHT_TOL_M:
        raise EvaluationError("face_projection", "trajectory not straight")
    o, n, e1, e2 = _plane(poly)
    uv_poly = np.column_stack([(poly - o) @ e1, (poly - o) @ e2])
    yy, xx = np.meshgrid(y, x, indexing="ij")
    g = np.stack([xx, yy, np.full(xx.shape, float(z_m))], axis=-1).reshape(-1, 3)
    d = g - p0
    s = d @ ua
    c = p0 + s[:, None] * ua                                   # foot on the track line
    rvec = g - c
    rho = np.linalg.norm(rvec, axis=1)
    # cross-section plane through c with normal ua: q = c + a·e + b·f, |q − c| = rho, (q − o)·n = 0
    e = rvec / rho[:, None]
    f = np.cross(ua, e)
    f /= np.linalg.norm(f, axis=1, keepdims=True)
    ne, nf = e @ n, f @ n
    nc = (c - o) @ n                                           # a·ne + b·nf = −nc
    nn2 = ne * ne + nf * nf
    mask = np.zeros(g.shape[0], bool)
    h = np.full(g.shape[0], np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        dist = np.abs(nc) / np.sqrt(nn2)                       # distance from c to the face line in the section
        ok = (nn2 > 0) & (dist <= rho)
        foot_a = -nc * ne / nn2
        foot_b = -nc * nf / nn2
        t = np.sqrt(np.maximum(rho * rho - dist * dist, 0.0) / nn2)
        cands = []
        for sign in (1.0, -1.0):
            a = foot_a + sign * t * nf
            b = foot_b - sign * t * ne
            q = c + a[:, None] * e + b[:, None] * f
            cands.append(q)
    q1, q2 = cands
    pick = np.where((np.linalg.norm(q1 - g, axis=1) <= np.linalg.norm(q2 - g, axis=1))[:, None], q1, q2)
    rel = pick - o
    inside = ok & _inside(rel @ e1, rel @ e2, uv_poly)
    mask[inside] = True
    h[inside] = pick[inside, 2] - float(z_m)
    mask = mask.reshape(xx.shape)
    if inset_res > 0 and mask.any():
        from scipy.ndimage import binary_erosion
        ry = int(math.ceil(inset_res * rho_g / abs(float(y[1] - y[0])))) if y.size > 1 else 0
        rx = int(math.ceil(inset_res * rho_a / abs(float(x[1] - x[0])))) if x.size > 1 else 0
        mask = binary_erosion(mask, structure=np.ones((2 * ry + 1, 2 * rx + 1), bool), border_value=0)
    h = h.reshape(xx.shape)
    h[~mask] = np.nan
    return mask, h


def ground_pixel_indices(points_m: np.ndarray, platform_pos_m: np.ndarray, x_m: np.ndarray, y_m: np.ndarray,
                         z_m: float) -> tuple:
    """(iy, ix, valid) of the grid pixels imaging 3D points (same along-track coordinate and distance to the
    straight, level track line, on the point's side, at the grid height)."""
    pos = np.asarray(platform_pos_m, dtype=np.float64)
    q = np.asarray(points_m, dtype=np.float64).reshape(-1, 3)
    p0, ua, resid = _fit_line(pos)
    if resid > STRAIGHT_TOL_M:
        raise EvaluationError("face_projection", "trajectory not straight")
    s = (q - p0) @ ua
    c = p0 + s[:, None] * ua
    rho = np.linalg.norm(q - c, axis=1)
    zhat = np.array([0.0, 0.0, 1.0])
    side = np.cross(zhat, ua)
    side /= np.linalg.norm(side)
    sgn = np.sign((q - c) @ side)
    dz = float(z_m) - c[:, 2]
    a2 = rho * rho - dz * dz
    valid = a2 >= 0
    g = c + (sgn * np.sqrt(np.maximum(a2, 0.0)))[:, None] * side + dz[:, None] * zhat
    x = np.asarray(x_m, dtype=np.float64)
    y = np.asarray(y_m, dtype=np.float64)
    ix = np.rint((g[:, 0] - x[0]) / (x[1] - x[0])).astype(np.int64)
    iy = np.rint((g[:, 1] - y[0]) / (y[1] - y[0])).astype(np.int64)
    valid &= (ix >= 0) & (ix < x.size) & (iy >= 0) & (iy < y.size)
    return iy, ix, valid
