"""IF-08 P2-2 (2026-12-21): atmosphere image-effect predictions (UF-08-52) and the metrics block (UF-08-55).

Independent of the chain's atmosphere module: legs are integrated with UF-08-51 (atmosphere_ref.leg_integral) and
heights come from UF-08-47. Inputs are the run's metadata (atmosphere.params, frame) and pulse states.
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError
from .atmosphere_ref import leg_integral
from .platform_ref import height_above

C_LIGHT = 299_792_458.0


def params_of(md: dict) -> dict:
    """{refractivity, rho0_gm3, rain, f_ghz, frame, height_def} from metadata.atmosphere and metadata.platform.

    Curved scenes predict along the true straight line over the ellipsoid: with the Q-67 sag term the chain's delay
    model is within about 3e-5 of it (the remaining difference is recorded by the REQ-060 budget, UF-08-54)."""
    a = md.get("atmosphere")
    if a is None:
        raise EvaluationError("atmosphere", "no atmosphere metadata")
    p = a["params"]
    frame = dict(md["platform"]["frame"])
    curved = bool(md.get("config_values", {}).get("scene.earth_curvature"))
    return {"refractivity": p.get("refractivity"), "rho0_gm3": None if "gases" not in p else p["gases"]["rho0_gm3"],
            "rain": p.get("rain"), "f_ghz": a["f_c_hz"] / 1e9, "frame": frame,
            "height_def": "geodetic" if curved else "flat", "channel": (md.get("polarization") or {}).get("channel")}


def aperture_centre(pos: np.ndarray, vel: np.ndarray, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Zero-Doppler pulse state for point x: (p - x) . v / |v| changes sign; linear interpolation between pulses."""
    s = np.einsum("ki,ki->k", pos - x, vel) / np.linalg.norm(vel, axis=1)
    k = np.nonzero(np.sign(s[:-1]) != np.sign(s[1:]))[0]
    if k.size == 0:
        raise EvaluationError("atmosphere", "no zero-Doppler crossing for the point")
    k = int(k[0])
    f = s[k] / (s[k] - s[k + 1])
    return pos[k] + f * (pos[k + 1] - pos[k]), vel[k] + f * (vel[k + 1] - vel[k])


def legs(p: np.ndarray, v: np.ndarray, x: np.ndarray, prm: dict, channel: str | None = None) -> dict:
    """Transmit leg p -> x and receive leg (p + v tau) -> x of point x [n, 3] at pulse states p, v [n, 3]."""
    p, v, x = (np.atleast_2d(np.asarray(a, dtype=np.float64)) for a in (p, v, x))
    tau = 2.0 * np.linalg.norm(p - x, axis=1) / C_LIGHT
    q = p + v * tau[:, None]
    ch = channel if channel is not None else prm.get("channel")
    pol_tx, pol_rx = (ch[1], ch[0]) if ch else (None, None)
    out = {}
    for name, ant, pol in (("tx", p, pol_tx), ("rx", q, pol_rx)):
        r = leg_integral(ant, x, prm["frame"], prm["height_def"], prm["refractivity"], prm["rho0_gm3"],
                         prm["rain"], prm["f_ghz"], pol if prm["rain"] else None)
        out[name] = r
    return {"dL_tx": out["tx"]["dL_m"], "dL_rx": out["rx"]["dL_m"],
            "A_tx": out["tx"]["A_gas_db"] + out["tx"]["A_rain_db"], "A_rx": out["rx"]["A_gas_db"] + out["rx"]["A_rain_db"]}


def phase_history(pos: np.ndarray, vel: np.ndarray, x: np.ndarray, prm: dict) -> np.ndarray:
    """Per-pulse -2 pi f_c (dL_tx + dL_rx)/c of point x (REQ-057 acceptance 3)."""
    n = pos.shape[0]
    L = legs(pos, vel, np.tile(np.asarray(x, float), (n, 1)), prm)
    return -2.0 * math.pi * prm["f_ghz"] * 1e9 * (L["dL_tx"] + L["dL_rx"]) / C_LIGHT


def _surface_z(xy: np.ndarray, z_grid: float, prm: dict) -> float:
    """z of the grid surface at horizontal xy: z_grid (flat) or the ENU z whose ellipsoid height - h0 is z_grid."""
    if prm["height_def"] == "flat":
        return float(z_grid)
    z = float(z_grid)
    for _ in range(20):
        h = float(height_above(np.array([[xy[0], xy[1], z]]), prm["frame"])[0])
        dz = z_grid - h
        z += dz
        if abs(dz) < 1e-9:
            break
    return z


def predict_shift(pos: np.ndarray, vel: np.ndarray, x: np.ndarray, z_grid: float, prm: dict,
                  dt_s: float = 0.05) -> np.ndarray:
    """Image point y on the grid surface of an uncompensated image of the point target x (UF-08-52).

    At the zero-Doppler pulse: |p - y| = |p - x| + (dL_tx + dL_rx)/2 and
    d/dt |p - y| = d/dt |p - x| + d/dt (dL_tx + dL_rx)/2 (p(t) = p_c + v_c t, central differences)."""
    x = np.asarray(x, dtype=np.float64)
    pc, vc = aperture_centre(pos, vel, x)

    def half_dl(t):
        L = legs(pc + vc * t, vc, x, prm)
        return 0.5 * float(L["dL_tx"][0] + L["dL_rx"][0])

    d0 = half_dl(0.0)
    dd = (half_dl(dt_s) - half_dl(-dt_s)) / (2 * dt_s)
    r_true = float(np.linalg.norm(pc - x))
    rr_true = float((pc - x) @ vc) / r_true

    def F(xy):
        y = np.array([xy[0], xy[1], _surface_z(xy, z_grid, prm)])
        r = float(np.linalg.norm(pc - y))
        return np.array([r - r_true - d0, float((pc - y) @ vc) / r - rr_true - dd]), y

    xy = x[:2].copy()
    for _ in range(20):
        f0, y = F(xy)
        J = np.empty((2, 2))
        for j in range(2):
            e = np.zeros(2)
            e[j] = 1e-3
            J[:, j] = (F(xy + e)[0] - F(xy - e)[0]) / 2e-3
        step = np.linalg.solve(J, -f0)
        xy = xy + step
        if np.max(np.abs(step)) < 1e-6:
            return F(xy)[1]
    raise EvaluationError("atmosphere", "image-shift Newton iteration did not converge")


def peak_ratio_db(pos, vel, x, prm, channel: str | None = None) -> float:
    """-(A_tx + A_rx) at the zero-Doppler pulse of x (REQ-058 acceptance 4)."""
    pc, vc = aperture_centre(pos, vel, np.asarray(x, float))
    L = legs(pc, vc, np.asarray(x, float), prm, channel)
    return -float(L["A_tx"][0] + L["A_rx"][0])


def sigma0_bias_db(pos, vel, cells_m: np.ndarray, prm: dict) -> float:
    """Mean over cells of -(A_tx + A_rx) at each cell's zero-Doppler pulse (REQ-059 acceptance 4)."""
    cells = np.asarray(cells_m, dtype=np.float64).reshape(-1, 3)
    if cells.shape[0] < 100:
        raise EvaluationError("atmosphere", f"too few cells for the sigma0 bias: {cells.shape[0]}")
    ps, vs = zip(*(aperture_centre(pos, vel, c) for c in cells))
    L = legs(np.array(ps), np.array(vs), cells, prm)
    return float(np.mean(-(L["A_tx"] + L["A_rx"])))


def p22_metrics(md: dict, arr: dict, points: list, pos, vel, units: tuple, rdir, adir, pair: tuple | None = None
                ) -> dict:
    """UF-08-55: metrics.json block atmosphere for point targets (shift, peak offset, peak ratio vs pair run)."""
    from .metrics import extract_point_chip, measure_peak_offset
    prm = params_of(md)
    g = md["imaging"]["grid"]
    x_m = np.asarray(g["origin_m"][0] + np.arange(g["size"][0]) * g["spacing_m"][0])
    y_m = np.asarray(g["origin_m"][1] + np.arange(g["size"][1]) * g["spacing_m"][1])
    # curved grids store a z map ("map"): the configured grid height (ellipsoid height - h0) defines the surface
    z_grid = float(g["z_m"]) if not isinstance(g["z_m"], str) else float(md["config_values"]["grid.z_m"])
    comp = bool(md["atmosphere"]["compensation"])
    spacing = (float(x_m[1] - x_m[0]), float(y_m[1] - y_m[0]))
    out = {"compensation": comp, "targets": []}
    for t in points:
        x = np.asarray(t.nominal_pos_m, float)
        pred = x if comp or prm["refractivity"] is None else predict_shift(pos, vel, x, z_grid, prm)
        chip, axes, _raw, _o = extract_point_chip(arr["slc"], x_m, y_m, pred, units, target_id=t.id)
        off_pred = measure_peak_offset(chip, axes, pred, spacing, (rdir, adir))
        off_true = measure_peak_offset(chip, axes, x, spacing, (rdir, adir))
        pr = (np.asarray(pred) - x)[:2]
        dx, dy = spacing
        pix_r = abs(rdir[0]) * dx + abs(rdir[1]) * dy
        pix_a = abs(adir[0]) * dx + abs(adir[1]) * dy
        rec = {"id": t.id, "predicted_shift_px": {"range": float(pr @ np.asarray(rdir)[:2] / pix_r),
                                                  "azimuth": float(pr @ np.asarray(adir)[:2] / pix_a)},
               "measured_shift_px": {"range": off_true[0], "azimuth": off_true[1]},
               "peak_offset_px": {"range": off_pred[0], "azimuth": off_pred[1]}}
        if pair is not None:
            p_md, p_arr = pair
            chip0, _a0, _r0, _o0 = extract_point_chip(p_arr["slc"], x_m, y_m, x, units, target_id=t.id)
            rec["peak_ratio_db"] = {"measured": float(20 * math.log10(np.max(np.abs(chip)) / np.max(np.abs(chip0)))),
                                    "predicted": peak_ratio_db(pos, vel, x, prm)}
        out["targets"].append(rec)
    return out
