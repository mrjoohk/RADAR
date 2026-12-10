"""IF-10 analytic references.

UF-10-05 project_points_reference / measure_point_centroids
UF-10-08 svf_analytic_reference        UF-10-09 heat_conduction_reference

No import of irsim chain modules (scene, geometry, render, thermal, atmosphere, radiometry, sensor).
"""
from __future__ import annotations

import math
from typing import Callable

import numpy as np
from scipy import optimize

from ..constants import SIGMA_SB
from ..errors import EvaluationError


# ------------------------------------------------------------------ UF-10-05
def project_points_reference(points_enu, pos_m, r_cam2enu, focal_m: float, pitch_m: float, nx: int, ny: int
                             ) -> tuple[np.ndarray, np.ndarray]:
    """Independent pinhole projection from recorded metadata → (rc [N,2], in_front [N])."""
    p = np.asarray(points_enu, dtype=np.float64).reshape(-1, 3)
    R = np.asarray(r_cam2enu, dtype=np.float64).reshape(3, 3)
    d = p - np.asarray(pos_m, dtype=np.float64).reshape(1, 3)
    xr, yd, zf = d @ R[:, 0], d @ R[:, 1], d @ R[:, 2]
    front = zf > 0
    with np.errstate(divide="ignore", invalid="ignore"):
        col = focal_m * xr / (zf * pitch_m) + (nx - 1) / 2.0
        row = focal_m * yd / (zf * pitch_m) + (ny - 1) / 2.0
    rc = np.column_stack([row, col])
    rc[~front] = np.nan
    return rc, front


def measure_point_centroids(image: np.ndarray, points_enu, frame_meta: dict, projection: dict, roi_half_px: int,
                            background: float | None = None) -> dict:
    """Background-subtracted centroid minus the reference projection for each point (UF-10-05)."""
    if roi_half_px < 3:
        raise EvaluationError("geometry", "bad_request", "roi_half_px must be ≥ 3")
    img = np.asarray(image, dtype=np.float64)
    ny, nx = img.shape
    rc, front = project_points_reference(points_enu, frame_meta["pos_m"], frame_meta["R_cam2enu"],
                                         projection["focal_m"], projection["pitch_m"], projection["nx"],
                                         projection["ny"])
    bg = float(np.median(img)) if background is None else float(background)
    n = rc.shape[0]
    err = np.full(n, np.nan)
    skipped: dict[int, str] = {}
    h = roi_half_px
    for i in range(n):
        r, c = rc[i]
        if not front[i] or not (h <= r <= ny - 1 - h and h <= c <= nx - 1 - h):
            skipped[i] = "projected point outside the image (or its ROI)"
            continue
        for j in range(n):
            if j != i and front[j] and abs(rc[j, 0] - r) <= 2 * h + 1 and abs(rc[j, 1] - c) <= 2 * h + 1:
                skipped[i] = f"ROI overlaps point {j}"
                break
        if i in skipped:
            continue
        r0, c0 = int(round(r)), int(round(c))
        win = img[r0 - h:r0 + h + 1, c0 - h:c0 + h + 1] - bg
        w = np.clip(win, 0.0, None)
        tot = w.sum()
        if tot <= 0:
            skipped[i] = "no positive response in the ROI"
            continue
        rr, cc = np.mgrid[r0 - h:r0 + h + 1, c0 - h:c0 + h + 1]
        err[i] = math.hypot((w * rr).sum() / tot - r, (w * cc).sum() / tot - c)
    ok = np.isfinite(err)
    return {"err_px": err, "max_err_px": float(err[ok].max()) if ok.any() else None, "skipped": skipped,
            "projected_rc": rc}


# ------------------------------------------------------------------ UF-10-08
def svf_analytic_reference(case: str, dims: dict | None = None) -> float:
    """Sky view factor of simple geometries: open 1, vertical wall 0.5, canyon floor centre 1/√(1+(2H/W)²)."""
    if case == "open_horizontal":
        return 1.0
    if case == "vertical_wall":
        return 0.5
    if case == "canyon_floor_center":
        d = dims or {}
        h, w = d.get("H_m", 0.0), d.get("W_m", 0.0)
        if not (h > 0 and w > 0):
            raise EvaluationError("svf", "bad_request", "H_m and W_m must be > 0")
        return 1.0 / math.sqrt(1.0 + (2.0 * h / w) ** 2)
    raise EvaluationError("svf", "bad_request", f"unknown case {case!r}")


# ------------------------------------------------------------------ UF-10-09
def heat_conduction_reference(case: str, params: dict):
    """Analytic heat-conduction references.

    slab_steady: params {t0_k, t1_k, thickness_m} → T(z)
    periodic_semi_infinite: params {kappa_m2s, period_s, amplitude_k} → (z) ↦ (A, lag_s)
    radiative_equilibrium: params {eps, alpha, e_wm2, lw_down_wm2} → T_eq [K]
    """
    if case == "slab_steady":
        t0, t1, L = params["t0_k"], params["t1_k"], params["thickness_m"]
        if not L > 0:
            raise EvaluationError("heat_reference", "bad_request", "thickness_m ≤ 0")

        def temp(z):
            z = np.asarray(z, dtype=np.float64)
            if np.any(z < 0) or np.any(z > L):
                raise EvaluationError("heat_reference", "bad_request", "z outside the slab")
            return t0 + (t1 - t0) * z / L
        return temp
    if case == "periodic_semi_infinite":
        kappa, period, a0 = params["kappa_m2s"], params["period_s"], params["amplitude_k"]
        if not (kappa > 0 and period > 0):
            raise EvaluationError("heat_reference", "bad_request", "kappa and period must be > 0")
        omega = 2.0 * math.pi / period
        d = math.sqrt(2.0 * kappa / omega)

        def amp_lag(z):
            z = np.asarray(z, dtype=np.float64)
            if np.any(z < 0):
                raise EvaluationError("heat_reference", "bad_request", "z < 0")
            return a0 * np.exp(-z / d), z / (d * omega)
        return amp_lag
    if case == "radiative_equilibrium":
        eps, alpha, e, lw = params["eps"], params["alpha"], params["e_wm2"], params["lw_down_wm2"]
        rhs = alpha * e + eps * lw
        if not (eps > 0 and rhs > 0):
            raise EvaluationError("heat_reference", "no_solution", "ε σ T⁴ = α E + ε L↓ has no positive root")
        return float(optimize.brentq(lambda t: eps * SIGMA_SB * t ** 4 - rhs, 1.0, 1e4, xtol=1e-12))
    raise EvaluationError("heat_reference", "bad_request", f"unknown case {case!r}")
