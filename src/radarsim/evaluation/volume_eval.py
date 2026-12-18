"""IF-08 P1-5 metrics (REQ-044 ~ REQ-048): volume, water, volume_shadow and vegetation_consistency (UF-08-42).

Independence rule: no import from radarsim.scattering, radarsim.scene, radarsim.signal or radarsim.config; predictions
come from volume_pred (UF-08-39 ~ UF-08-41, UF-08-43), surface_ref (UF-08-26) and dielectric_ref (UF-08-25). Inputs are
the products, the IF-03 TargetRecords (geometry) and the normalized config (model parameters).
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError
from .metrics import Skipped
from .truth_eval import GUARD_DB, _erode, _leakage, _lin
from .volume_pred import measure_volume_shadow_zones, predict_volume_sigma0, predict_wind_sea_sigma0

DB_PER_NP = 10.0 * math.log10(math.e)
MIN_PIXELS_VEGETATION = 1000


def _inside(x, y, poly):
    from .metrics import _inside as inside
    xx, yy = np.meshgrid(x, y)
    return inside(xx, yy, np.asarray(poly, np.float64)[:, :2])


def _erosion(az_dir, margin_az_m: float, margin_rg_m: float, dx: float, dy: float) -> tuple[int, int]:
    a = np.asarray(az_dir, np.float64)[:2]
    ax, ay = np.abs(a / np.linalg.norm(a))
    wx = margin_az_m * ax + margin_rg_m * ay
    wy = margin_az_m * ay + margin_rg_m * ax
    return max(1, int(math.ceil(wy / dy))), max(1, int(math.ceil(wx / dx)))


def _pixel_angles(pc, x, y, z):
    """Grid incidence theta_i [Ny, Nx] of the grid points from the aperture-centre position pc."""
    xx, yy = np.meshgrid(x, y)
    d = np.stack([pc[0] - xx, pc[1] - yy, np.full(xx.shape, pc[2] - z)], axis=-1)
    r = np.linalg.norm(d, axis=-1)
    return np.arccos(np.clip(d[..., 2] / r, -1.0, 1.0)), d / r[..., None]


def _db(v):
    return 10.0 * math.log10(v) if v > 0 else None


def _reference_ground(spec: dict, channel: str, theta, f_c_hz: float):
    """Independent single-bounce sigma0 of a ground surface spec (sigma0_db or SPM/Oh scattering) at theta [n]."""
    if "sigma0_db" in spec:
        return np.full(np.shape(theta), 0.0 if channel in ("HV", "VH") else 10.0 ** (spec["sigma0_db"] / 10.0))
    from .pol_eval import reference_eps
    from .surface_ref import reference_surface_backscatter
    from ..types import ScatteringSpec
    sc = spec["scattering"]
    eps, _ = reference_eps(spec["material"], f_c_hz)
    ref = reference_surface_backscatter(ScatteringSpec(sc["model"], sc["rms_height_m"], sc.get("corr_length_m"),
                                                       sc.get("correlation"), sc.get("rho_hhvv")),
                                        eps, 2 * math.pi * f_c_hz / 299_792_458.0, np.minimum(theta, 1.5))
    return ref[{"HH": "sigma0_hh", "VV": "sigma0_vv", "HV": "sigma0_hv", "VH": "sigma0_hv"}[channel]]


def _config_target(vc, tid: str) -> dict:
    for t in vc["scene.targets"]:
        if t["id"] == tid:
            return t
    raise EvaluationError("volume", f"unknown target {tid}")


def volume_region_mask(poly, h_v: float, theta_c: float, x, y, ground_res_m: float, az_res_m: float, az_dir):
    """Evaluation pixels of a volume target: inside the polygon by (h_v cot theta + 2 ground cells) in range and two
    azimuth cells (REQ-044 common conditions)."""
    m = _inside(x, y, poly)
    dx, dy = float(abs(x[1] - x[0])), float(abs(y[1] - y[0]))
    ry, rx = _erosion(az_dir, 2.0 * az_res_m, h_v / math.tan(theta_c) + 2.0 * ground_res_m, dx, dy)
    return _erode(m, ry, rx)


def volume_metric(rec, vc, sig0_db, pos, x, y, z, az_dir) -> dict:
    """metrics.json `volume` entry of one volume target (UF-08-12 P1-5, UF-08-39)."""
    t = _config_target(vc, rec.id)
    v = rec.volume
    d = vc.derived
    pc = pos[len(pos) // 2]
    th, _ = _pixel_angles(pc, x, y, z)
    poly = np.asarray(t["vertices"], np.float64)
    c = poly.mean(axis=0)
    theta_c = float(th[np.argmin(np.abs(y - c[1])), np.argmin(np.abs(x - c[0]))])
    mask = volume_region_mask(poly, v["canopy_height_m"], theta_c, x, y, d.ground_res_unit_m, d.az_res_unit_m, az_dir)
    n_pix = int(mask.sum())
    dx, dy = float(abs(x[1] - x[0])), float(abs(y[1] - y[0]))
    n_cells = int(n_pix * dx * dy / (d.ground_res_unit_m * d.az_res_unit_m))
    if n_pix == 0:
        raise Skipped("empty volume region")
    ch = vc.get("radar.polarization")
    meas = float(np.mean(_lin(sig0_db)[mask]))
    thm = th[mask]
    sg = _reference_ground(t["ground"], ch, thm, vc["radar.f_c_hz"])
    pred, tau2 = predict_volume_sigma0(np.full(thm.shape, v["canopy_height_m"]), v["extinction_db_per_m"] / DB_PER_NP,
                                       10.0 ** (v["gamma0_db"] / 10.0), ch, thm, np.zeros(thm.shape), np.zeros(thm.shape),
                                       thm, sg)
    return {"target": rec.id, "channel": ch, "sigma0_mean_db": _db(meas), "predicted_sigma0_db": _db(float(np.mean(pred))),
            "tau2_mean_db": _db(float(np.mean(tau2))), "ground_sigma0_mean_db": _db(float(np.mean(sg))) if np.mean(sg) > 0 else None,
            "n_pixels": n_pix, "n_cells": n_cells}


def water_metric(rec, vc, sig0_db, pos, x, y, z, az_dir) -> dict:
    """metrics.json `water` entry of one bragg_wind face (UF-08-12 P1-5, UF-08-41)."""
    from .pol_eval import reference_eps
    t = _config_target(vc, rec.id)
    sc = t["scattering"]
    d = vc.derived
    pc = pos[len(pos) // 2]
    th, los = _pixel_angles(pc, x, y, z)
    poly = np.asarray(t["polygon_m"], np.float64)[:, :2]
    m = _inside(x, y, poly)
    dx, dy = float(abs(x[1] - x[0])), float(abs(y[1] - y[0]))
    ry, rx = _erosion(az_dir, 2.0 * d.az_res_unit_m, 2.0 * d.ground_res_unit_m, dx, dy)
    mask = _erode(m, ry, rx)
    n_pix = int(mask.sum())
    if n_pix == 0:
        raise Skipped("empty water region")
    ch = vc.get("radar.polarization")
    wd = math.radians(sc["wind_dir_deg"])
    w = np.array([math.sin(wd), math.cos(wd)])
    lh = los[..., :2][mask]
    phi = np.arccos(np.clip(lh @ w / np.linalg.norm(lh, axis=1), -1.0, 1.0))
    eps, _ = reference_eps(t["material"], vc["radar.f_c_hz"])
    pred, kb, _psi = predict_wind_sea_sigma0(sc["u10_m_s"], eps, 2 * math.pi * vc["radar.f_c_hz"] / 299_792_458.0,
                                            th[mask], phi, ch)
    ok = np.isfinite(pred)                          # outside 20-70 deg: left out of both means (3-Gate 2026-12-18)
    n_nan = int(n_pix - ok.sum())
    n_pix = int(ok.sum())
    if n_pix == 0:
        raise Skipped("no water pixel inside the model range")
    meas = float(np.mean(_lin(sig0_db)[mask][ok]))
    return {"target": rec.id, "channel": ch, "sigma0_mean_db": _db(meas),
            "predicted_sigma0_db": _db(float(np.mean(pred[ok]))),
            "k_bragg_rad_per_m": float(np.mean(kb[ok])), "phi_w_deg": math.degrees(float(np.mean(phi[ok]))),
            "n_pixels": n_pix, "n_nan_excluded": n_nan,
            "n_cells": int(n_pix * dx * dy / (d.ground_res_unit_m * d.az_res_unit_m))}


def volume_shadow_metric(spec: dict, beta0_db, x, y, vc, pos) -> dict:
    """metrics.json `volume_shadow` entry (UF-08-43); spec = {target, back_y_m, x_range_m, height_m, volume_far_y_m}."""
    t = _config_target(vc, spec["target"])
    pc = pos[len(pos) // 2]
    th = math.acos((pc[2] - 0.0) / float(np.linalg.norm(pc - np.array([0.0, spec["back_y_m"], 0.0]))))
    out = measure_volume_shadow_zones(beta0_db, x, y, spec["back_y_m"], spec["x_range_m"], spec["height_m"],
                                      spec["volume_far_y_m"], t["canopy_height_m"], th, vc.derived.ground_res_unit_m,
                                      vc.derived.az_res_unit_m)
    return {"target": spec["target"], **out}


# ------------------------------------------------------------------ UF-08-42
def measure_vegetation_consistency(sigma0_db, truth_material, truth_shadow, truth_layover, truth_land_cover_code,
                                   truth_canopy_height_m, truth_terrain_height_m, x_m, y_m, grid_z_m: float, pc,
                                   classes: dict, ground_spec: dict, channel: str, f_c_hz: float, ground_res_m: float,
                                   az_res_m: float, az_dir, windows=None) -> dict:
    """Vegetation sigma0 mean against the sloped-layer prediction from the truth maps (UF-08-42, REQ-048).

    Returns:
        {measured_mean_db, predicted_mean_db, diff_db, n_pixels, n_sidelobe_excluded, n_nan_excluded}.
    Raises:
        Skipped: fewer than 1000 pixels. EvaluationError: shape mismatch, a vegetation pixel whose code is not a volume
            class.
    """
    s = np.asarray(sigma0_db)
    arrs = [np.asarray(a) for a in (truth_material, truth_shadow, truth_layover, truth_land_cover_code,
                                    truth_canopy_height_m, truth_terrain_height_m)]
    if any(a.shape != s.shape for a in arrs):
        raise EvaluationError("vegetation_consistency", "shape mismatch")
    mat, sh, lay, code, hv, hgt = arrs
    x, y = np.asarray(x_m, np.float64), np.asarray(y_m, np.float64)
    dx, dy = float(abs(x[1] - x[0])), float(abs(y[1] - y[0]))
    veg = (mat == 4) & (sh == 0) & (lay == 0)
    vol_codes = {int(k) for k, c in classes.items() if c["kind"] == "volume"}
    bad = set(np.unique(code[mat == 4]).tolist()) - vol_codes      # every vegetation pixel (3-Gate 2026-12-18)
    if not veg.any():
        raise Skipped(f"too few vegetation pixels: 0 < {MIN_PIXELS_VEGETATION}")
    if bad:
        raise EvaluationError("vegetation_consistency", f"class mismatch: codes {sorted(bad)} are not volume classes")
    th_i, _ = _pixel_angles(np.asarray(pc, np.float64), x, y, grid_z_m)
    lay_m = float(np.max(hv[veg] / np.tan(th_i[veg])))   # max h_v cot(theta_i) over the pixels (3-Gate 2026-12-18)
    ry, rx = _erosion(az_dir, 2.0 * az_res_m, lay_m + 2.0 * ground_res_m, dx, dy)
    sel = _erode(veg, ry, rx)
    # local geometry from the truth terrain. The truth maps hold each terrain point where it images, shifted towards the
    # radar by z cot(theta_i) along ground range r (away from the radar): the map gradient along r is g = s / (1 - s cot),
    # s the true range slope, so s = g / (1 + g cot). The map's azimuth gradient is s_a / (1 - s cot) too, so
    # s_a = g_a / (1 + g cot) (3-Gate 2026-12-18). g cot <= -1 is a foldover.
    h = np.where(np.isfinite(hgt), hgt, np.nanmean(hgt))
    gy, gx = np.gradient(h.astype(np.float64), dy, dx)
    xx, yy = np.meshgrid(x, y)
    p = np.stack([xx, yy, h], axis=-1)
    d = np.asarray(pc, np.float64) - p
    u = d / np.linalg.norm(d, axis=-1)[..., None]
    rdir = -u[..., :2] / np.linalg.norm(u[..., :2], axis=-1)[..., None]          # ground range away from the radar
    adir_xy = np.stack([-rdir[..., 1], rdir[..., 0]], axis=-1)
    g_r = gx * rdir[..., 0] + gy * rdir[..., 1]
    g_a = gx * adir_xy[..., 0] + gy * adir_xy[..., 1]
    den = 1.0 + g_r / np.tan(th_i)
    s_r = np.where(den > 0.0, g_r / np.where(den > 0.0, den, 1.0), np.nan)
    s_a = np.where(den > 0.0, g_a / np.where(den > 0.0, den, 1.0), np.nan)
    tgx = s_r * rdir[..., 0] + s_a * adir_xy[..., 0]
    tgy = s_r * rdir[..., 1] + s_a * adir_xy[..., 1]
    nrm = np.stack([-tgx, -tgy, np.ones_like(tgx)], axis=-1)
    nrm /= np.linalg.norm(nrm, axis=-1)[..., None]
    theta_n = np.arccos(np.clip(np.sum(nrm * u, axis=-1), -1.0, 1.0))
    alpha = np.arccos(np.clip(nrm[..., 2], -1.0, 1.0))
    alpha_r = np.arctan(s_r)                     # > 0 when the terrain faces the radar (UF-08-39 F factor)
    pred = np.full(s.shape, np.nan)
    idx = np.flatnonzero(sel)
    for c in sorted(vol_codes):
        k = idx[code.ravel()[idx] == c]
        if not k.size:
            continue
        cs = classes[c] if c in classes else classes[str(c)]
        tn, al, ar, ti = (a.ravel()[k] for a in (theta_n, alpha, alpha_r, th_i))
        sg = _reference_ground(ground_spec, channel, tn, f_c_hz)
        pv, _ = predict_volume_sigma0(hv.ravel()[k].astype(np.float64), cs["extinction_db_per_m"] / DB_PER_NP,
                                      10.0 ** (cs["gamma0_db"] / 10.0), channel, tn, al, ar, ti, sg)
        pred.ravel()[k] = pv
    finite = sel & np.isfinite(pred)
    n_nan = int(sel.sum() - finite.sum())
    sel = finite
    excluded = 0
    if windows is not None and sel.any():
        # sources: the pixels outside the vegetation (buildings, bright lines); a homogeneous canopy's own sidelobes
        # do not bias its mean, so the vegetation pixels are left out of the leakage sources
        lin = np.where(mat == 4, 0.0, _lin(s))
        a = np.asarray(az_dir, np.float64)[:2]
        leak = _leakage(lin, dx, dy, a / np.linalg.norm(a), ground_res_m, az_res_m, windows)
        keep = sel & (leak < float(np.mean(pred[sel])) * 10.0 ** (-GUARD_DB / 10.0))
        excluded = int(sel.sum() - keep.sum())
        sel = keep
    n = int(sel.sum())
    if n < MIN_PIXELS_VEGETATION:
        raise Skipped(f"too few vegetation pixels: {n} < {MIN_PIXELS_VEGETATION}")
    meas = 10.0 * math.log10(float(np.mean(_lin(s)[sel])))
    prd = 10.0 * math.log10(float(np.mean(pred[sel])))
    return {"measured_mean_db": meas, "predicted_mean_db": prd, "diff_db": meas - prd, "n_pixels": n,
            "n_sidelobe_excluded": excluded, "n_nan_excluded": n_nan}
