"""UF-05-09 select_processing_delay_model: stop-and-go budget at 5 grid points -> model choice."""
from __future__ import annotations

import math

import numpy as np

from ..constants import C0
from ..errors import ConfigError, RunLog
from ..types import BPGrid, DelayBudget, DerivedQuantities, PlatformState, WindowSpec
from ..signal.geometry import antenna_frame, two_way_delay
from .bp import azimuth_weights

RESIDUAL_LIMIT_RAD = math.pi / 8.0
SHIFT_LIMIT_PX = 0.1


def stop_and_go_budget(platform_state: PlatformState, grid: BPGrid, derived: DerivedQuantities,
                       f_c_hz: float, chirp_rate: float | None, look_side: str, look_angle_rad: float) -> DelayBudget:
    ps = platform_state
    nx, ny = grid.x_m.size, grid.y_m.size
    pts_rc = [(0, 0), (0, nx - 1), (ny - 1, 0), (ny - 1, nx - 1), (ny // 2, nx // 2)]
    pts = np.array([[grid.x_m[c], grid.y_m[r], float(grid.z_at(slice(r, r + 1), slice(c, c + 1))[0, 0])]
                    for r, c in pts_rc])
    if ps.aperture_ref is None:
        u_along = antenna_frame(ps.vel_mps, look_side, look_angle_rad)[0]
        w = azimuth_weights(ps.pos_m, u_along, pts, WindowSpec("uniform"), derived.processed_aperture_rad)
    else:                       # P2-1: the beam-centre processed aperture of the image (UF-05-05 with u_ref, psi_c)
        from ..attitude import find_beam_centre
        from .form_slc import pulse_along_axes
        _u, bc = find_beam_centre(ps.pos_m, ps.vel_mps, pulse_along_axes(ps), pts, u_ref=ps.aperture_ref)
        w = azimuth_weights(ps.pos_m, None, pts, WindowSpec("uniform"), derived.processed_aperture_rad,
                            u_ref=ps.aperture_ref, psi_c=bc.squint_rad)
    tau_e, rate = two_way_delay(ps.pos_m, ps.vel_mps, pts, "exact")
    tau_s, _ = two_way_delay(ps.pos_m, ps.vel_mps, pts, "stop_and_go")
    lam = C0 / f_c_hz
    res_max = 0.0
    shift_max = 0.0
    coup_max = 0.0
    detail = ""
    t = ps.t_s
    # pixel unit: the finer grid spacing (conservative for rotated flight directions)
    az_dx = rg_dy = min(abs(grid.dx), abs(grid.dy))
    # P2-2 (F-284, P22-D9): slant-range shifts are projected to the ground (/ sin theta_i at the aperture-centre
    # pulse) before dividing by the ground grid spacing; up = ellipsoid normal on curved scenes
    if getattr(derived, "earth_curvature", False):
        from ..curvature import ellipsoid_normal_e
        ups = ellipsoid_normal_e(pts, platform_state.frame)
    else:
        ups = np.tile([0.0, 0.0, 1.0], (pts.shape[0], 1))
    for j in range(pts.shape[0]):
        sel = w[:, j] > 0
        if np.count_nonzero(sel) < 3:
            return DelayBudget(math.inf, math.inf, math.inf, "fewer than 3 pulses in processed aperture")
        dphi = 2.0 * math.pi * f_c_hz * (tau_e[sel, j] - tau_s[sel, j])
        tt = t[sel] - t[sel].mean()
        A = np.column_stack([np.ones_like(tt), tt])
        coef, *_ = np.linalg.lstsq(A, dphi, rcond=None)
        res = dphi - A @ coef
        res_max = max(res_max, float(np.max(np.abs(res))))
        # linear phase b·t = Doppler offset b/(2π) -> azimuth shift Δx = (b/2π)·λR/(2v)
        R = float(np.min(np.linalg.norm(ps.pos_m[sel] - pts[j], axis=1)))
        v = float(np.mean(np.linalg.norm(ps.vel_mps[sel], axis=1)))
        dx_m = abs(coef[1]) / (2.0 * math.pi) * lam * R / (2.0 * v)
        # mean delay offset -> slant shift -> ground shift (F-284)
        kc = np.nonzero(sel)[0][np.argmin(np.linalg.norm(ps.pos_m[sel] - pts[j], axis=1))]
        dvec = ps.pos_m[kc] - pts[j]
        cos_i = float(dvec @ ups[j]) / float(np.linalg.norm(dvec))
        sin_i = math.sqrt(max(1.0 - cos_i * cos_i, 1e-12))
        dr_m = abs(float(np.mean(tau_e[sel, j] - tau_s[sel, j]))) * C0 / 2.0 / sin_i
        shift_max = max(shift_max, dx_m / az_dx, dr_m / rg_dy)
        if chirp_rate:
            cs = np.max(np.abs(f_c_hz * rate[sel, j] / chirp_rate)) * C0 / 2.0 / sin_i
            coup_max = max(coup_max, cs / rg_dy)
    return DelayBudget(res_max, shift_max, coup_max, detail)


def select_processing_delay_model(platform_state: PlatformState, grid: BPGrid, derived: DerivedQuantities,
                                  f_c_hz: float, chirp_rate: float | None, look_side: str, look_angle_rad: float,
                                  requested: str = "auto", log: RunLog | None = None):
    budget = stop_and_go_budget(platform_state, grid, derived, f_c_hz, chirp_rate, look_side, look_angle_rad)
    exceeds = (budget.residual_rad > RESIDUAL_LIMIT_RAD or budget.shift_px > SHIFT_LIMIT_PX
               or budget.coupling_shift_px > SHIFT_LIMIT_PX)
    if requested == "exact":
        return "exact", budget
    if requested == "stop_and_go":
        if exceeds:
            raise ConfigError("processing.delay_model", "stop_and_go_budget_exceeded",
                              f"residual={budget.residual_rad:.3g} rad shift={budget.shift_px:.3g} px "
                              f"coupling={budget.coupling_shift_px:.3g} px")
        return "stop_and_go", budget
    if exceeds:
        if log is not None:
            log.warn("DELAY_MODEL_EXACT", f"stop-and-go budget exceeded: residual={budget.residual_rad:.3g} rad, "
                                          f"shift={budget.shift_px:.3g} px, coupling={budget.coupling_shift_px:.3g} px"
                                          + (f" ({budget.detail})" if budget.detail else ""))
        return "exact", budget
    return "stop_and_go", budget
