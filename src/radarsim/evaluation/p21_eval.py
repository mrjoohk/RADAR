"""UF-08-49 (P2-1, 2026-12-18): the p21 block of metrics.json — pulse peak profile, Doppler centroid, peak
positions and intensity ratios, sub-aperture peaks, PSF along the beam-centre line of sight, curvature check.

Inputs are the product bundle (metadata.json, raw, slc, slc_subaperture, platform_state, platform_attitude_deg) and
the run config; predictions come from platform_ref (UF-08-44 .. UF-08-47). Same independence rule as platform_ref.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from ..errors import EvaluationError
from . import platform_ref as pr
from ._physics import C

ITEMS = ("pulse_profile", "doppler", "peaks", "subapertures", "psf", "curvature")
GATE_SAMPLES = 16


def _spec_items(spec) -> tuple[set, str | None]:
    if spec is None:
        return set(ITEMS), None
    if isinstance(spec, (list, tuple, set)):
        return set(spec), None
    return set(spec.get("items", ITEMS)), spec.get("reference_dir")


def _attitude_record(md: dict) -> tuple[str, dict]:
    p = md["platform"]
    att = p.get("attitude", {})
    r = md["radar"]
    mount = {"look_angle_deg": math.degrees(r["look_angle_rad"]), "look_side": r["look_side"],
             "mount_squint_deg": float(att.get("mount_squint_deg", 0.0))}
    return att.get("antenna", "velocity"), mount


def _radar(md: dict, sigma: np.ndarray) -> dict:
    r = md["radar"]
    return {"wavelength_m": r["wavelength_m"], "L_a_m": r["antenna_length_m"], "H_a_m": r["antenna_height_m"],
            "pt_w": r["pt_w"], "loss_db": r["loss_db"], "sigma_m2": sigma,
            "waveform": {"f_s_hz": r["f_s_hz"], "bandwidth_hz": r["bandwidth_hz"], "pulse_width_s": r["pulse_width_s"]},
            "receiver_filter": md["receiver_filter"]}


def _subs(md: dict) -> list:
    return [(float(s["center_rad"]), float(s["width_rad"])) for s in md.get("subapertures", [])]


def _predict(md, arr, targets, psi_ap, antenna=None):
    ant, mount = _attitude_record(md)
    ant = ant if antenna is None else antenna
    ps = np.asarray(arr["platform_state"], dtype=np.float64)
    att = arr.get("platform_attitude_deg")
    tgt = np.array([t.nominal_pos_m for t in targets], dtype=np.float64).reshape(-1, 3)
    sig = np.array([t.sigma_m2 if t.sigma_m2 is not None else 1.0 for t in targets], dtype=np.float64)
    aw = md["imaging"]["az_window"] if "imaging" in md else {"kind": "uniform"}
    return pr.predict_pointing(ps[:, 1:4], ps[:, 4:7], None if att is None else np.asarray(att), mount, ant,
                               md["platform"]["frame"], tgt, _radar(md, sig), aw, psi_ap, _subs(md))


def _grid(md):
    g = md["imaging"]["grid"]
    nx, ny = g["size"]
    return (g["origin_m"][0] + np.arange(nx) * g["spacing_m"][0], g["origin_m"][1] + np.arange(ny) * g["spacing_m"][1])


def _chip_skip(skipped: list, metric: str, tid: str, fn):
    """fn() or None, with a chip Skipped/EvaluationError recorded in skipped (3-Gate 2026-12-19, B4)."""
    from .metrics import Skipped
    try:
        return fn()
    except Skipped as e:
        skipped.append({"metric": metric, "target": tid, "reason": e.reason})
    except EvaluationError as e:
        skipped.append({"metric": metric, "target": tid, "reason": e.detail.split("] ", 1)[-1]})
    return None


def _true_curved(p_cfg, frame: dict) -> np.ndarray:
    """True E position of a config point on the ellipsoid from the independent geodesy (UF-08-47): keep (x, y), solve
    z' with ellipsoid height h0 + z (fixed point on height_above; d h / d z' = 1 - O(1e-6))."""
    p = np.asarray(p_cfg, dtype=np.float64)
    q = p.copy()
    for _ in range(50):
        res = float(pr.height_above(q[None], frame)[0]) - p[2]
        q[2] -= res
        if abs(res) <= 1e-9:
            break
    return q


def _peak(slc, x, y, pos, units, tid):
    """(offset (range, azimuth) px, peak |slc|^2 at the band-limited sub-pixel peak, chip info)."""
    from .metrics import extract_point_chip, subpixel_peak, trig_line
    chip, axes, raw, off = extract_point_chip(slc, x, y, pos, units, 8, tid)
    r8, c8, _, _ = subpixel_peak(chip)
    val = float(np.abs(trig_line(raw, np.array([r8 / 8.0]), np.array([c8 / 8.0])))[0] ** 2)
    cx, cy = axes
    px = cx[0] + c8 * (cx[1] - cx[0])
    py = cy[0] + r8 * (cy[1] - cy[0])
    return np.array([px - pos[0], py - pos[1]]), val, (raw, (r8 / 8.0, c8 / 8.0))


def _offset_px(dxy, rdir, adir, dx, dy):
    pix_r = abs(rdir[0]) * dx + abs(rdir[1]) * dy
    pix_a = abs(adir[0]) * dx + abs(adir[1]) * dy
    return {"range": float(dxy @ rdir / pix_r), "azimuth": float(dxy @ adir / pix_a)}


def los_axes(pos: np.ndarray, kc: int, target: np.ndarray, track_adir: np.ndarray):
    """(range_dir, azimuth_dir) in (x, y): the horizontal line of sight of pulse k_c to the target and its
    perpendicular (oriented like the track) — the PSF cut axes of P21-D8."""
    los = np.asarray(target[:2]) - np.asarray(pos[kc, :2])
    r = los / np.linalg.norm(los)
    a = np.array([-r[1], r[0]])
    if a @ track_adir < 0:
        a = -a
    return r, a


def _load_reference(ref_dir):
    from .evaluate import load_bundle
    from ..types import ProductBundle
    d = Path(ref_dir)
    return load_bundle(ProductBundle(d, (), d / "metadata.json"))


def p21_metrics(spec, md: dict, arr: dict, targets: list, vc, units: tuple, rdir, adir) -> dict:
    """UF-08-49: the p21 block. targets: point TargetRecords; units: (ground range, azimuth) resolution units."""
    items, ref_dir = _spec_items(spec)
    out: dict = {"skipped": []}
    ant, _mount = _attitude_record(md)
    need_att = ant != "velocity" and "platform_attitude_deg" not in arr
    psi_ap = vc.derived.processed_aperture_rad
    pred = None
    if not need_att and targets:
        pred = _predict(md, arr, targets, psi_ap)
    r = md["radar"]
    lam = r["wavelength_m"]
    ps = np.asarray(arr["platform_state"], dtype=np.float64)
    pos, vel = ps[:, 1:4], ps[:, 4:7]
    # pulse peak profile (UF-08-44 vs UF-08-45)
    if "pulse_profile" in items:
        if "raw" not in arr:
            out["skipped"].append({"metric": "pulse_profile", "reason": "raw product required"})
        elif need_att:
            out["skipped"].append({"metric": "pulse_profile", "reason": "platform_attitude product required"})
        else:
            raw = np.asarray(arr["raw"])
            fs, t0 = r["f_s_hz"], md["fast_time"]["t0_s"]
            wf = {"f_s_hz": fs, "bandwidth_hz": r["bandwidth_hz"], "pulse_width_s": r["pulse_width_s"]}
            rows = []
            contrast = None
            if ant == "stabilized":
                contrast = _predict(md, arr, targets, psi_ap, antenna="body_fixed")
            for j, t in enumerate(targets):
                R = np.linalg.norm(pos - t.nominal_pos_m, axis=1)
                idx = (2.0 * R / C - t0) * fs
                gate = np.column_stack([idx - GATE_SAMPLES, idx + GATE_SAMPLES])
                g2 = pred["gain_one_way"][j] ** 2
                if g2.size == 0 or float(g2.max()) < 1e-24:          # G < 1e-12 on every pulse (B3)
                    out["skipped"].append({"metric": "pulse_profile", "target": t.id, "reason": "target outside beam"})
                    continue
                meas = pr.pulse_peak_profile(raw, wf, md["receiver_filter"], gate)
                sel = (g2 >= g2.max() / 10 ** 0.6) & (meas > 0)
                if not np.any(sel):                                   # no measured peak in the beam (B2)
                    out["skipped"].append({"metric": "pulse_profile", "target": t.id,
                                           "reason": "no pulse with a measured peak within 6 dB of the beam peak"})
                    continue
                d = 10 * np.log10(meas[sel] / pred["pulse_peak_w"][j][sel])
                row = {"target": t.id, "max_abs_diff_db": float(np.max(np.abs(d))),
                       "n_pulses": int(np.count_nonzero(sel)), "contrast": None}
                if contrast is not None:
                    dc = 10 * np.log10(meas[sel] / contrast["pulse_peak_w"][j][sel])
                    row["contrast"] = {"mode": "body_fixed", "max_abs_diff_db": float(np.max(np.abs(dc)))}
                rows.append(row)
            out["pulse_profile"] = rows
    # Doppler centroid (UF-08-46) against the mean 2 v . d / lambda of the antenna boresight
    if "doppler" in items:
        if "raw" not in arr:
            out["skipped"].append({"metric": "doppler", "reason": "raw product required"})
        elif need_att:
            out["skipped"].append({"metric": "doppler", "reason": "platform_attitude product required"})
        else:
            prf = r["prf_hz"]
            meas = pr.accc_doppler_centroid(np.asarray(arr["raw"]), prf)
            ax = pr.pointing_axes(pos, vel, arr.get("platform_attitude_deg"), _mount, ant, md["platform"]["frame"])
            f = float(np.mean(2.0 * np.einsum("ki,ki->k", vel, ax[:, 2]) / lam))
            pred_f = _fold(f, prf)
            out["doppler"] = {"measured_hz": meas, "predicted_hz": pred_f, "diff_prf": _fold(meas - pred_f, prf) / prf}
    have_slc = "slc" in arr and "imaging" in md
    x = y = None
    if have_slc:
        x, y = _grid(md)
        dx, dy = float(x[1] - x[0]), float(y[1] - y[0])
    # peaks, intensity ratios and the beam-centre PSF
    if ("peaks" in items or "psf" in items) and targets:
        name = "peaks" if "peaks" in items else "psf"                  # skip named after the request (B10)
        if not have_slc:
            out["skipped"].append({"metric": name, "reason": "slc product required"})
        elif need_att:
            out["skipped"].append({"metric": name, "reason": "platform_attitude product required"})
        else:
            ref = ref_pred = None
            if ref_dir is not None:
                ref_md, ref_arr = _load_reference(ref_dir)
                ref = (ref_md, ref_arr)
                ref_pred = _predict(ref_md, ref_arr, targets, psi_ap)
            elif "peaks" in items:
                out["skipped"].append({"metric": "peaks.intensity_ratio", "reason": "no reference run"})
            peaks, psfs = [], []
            for j, t in enumerate(targets):
                got = _chip_skip(out["skipped"], name, t.id,
                                 lambda: _peak(np.asarray(arr["slc"]), x, y, t.nominal_pos_m, units, t.id))
                if got is None:
                    continue
                dxy, val, (raw_chip, peak_rc) = got
                row = {"target": t.id, "offset_px": _offset_px(dxy, rdir, adir, dx, dy)}
                if ref is not None:
                    rx, ry = _grid(ref[0])
                    rgot = _chip_skip(out["skipped"], "peaks.intensity_ratio", t.id,
                                      lambda: _peak(np.asarray(ref[1]["slc"]), rx, ry, t.nominal_pos_m, units, t.id))
                    pa, pb = float(pred["image_peak_pred"][j]), float(ref_pred["image_peak_pred"][j])
                    if rgot is not None and min(val, rgot[1], pa, pb) <= 0.0:          # B3: nothing to take a log of
                        out["skipped"].append({"metric": "peaks.intensity_ratio", "target": t.id,
                                               "reason": "zero measured or predicted peak (target outside beam)"})
                    elif rgot is not None:
                        row["intensity_ratio_db"] = 10 * math.log10(val / rgot[1])
                        row["predicted_ratio_db"] = 10 * math.log10(pa / pb)
                peaks.append(row)
                if "psf" in items:
                    from .metrics import measure_psf_cuts
                    _u, kc, psi_c, _p = pr.beam_centre_ref(pos, vel, pred["axes"], t.nominal_pos_m[None])
                    rd, ad = los_axes(pos, int(kc[0]), t.nominal_pos_m, adir)
                    cuts = measure_psf_cuts(raw_chip, peak_rc, (rd, ad), (dx, dy), (16 * units[0], 16 * units[1]))
                    psfs.append({"target": t.id, "axis_rad": float(math.atan2(rd[1], rd[0])),
                                 "psi_c_rad": float(psi_c[0]), "irw_range_m": cuts["range"]["irw_m"],
                                 "irw_az_m": cuts["azimuth"]["irw_m"], "pslr_range_db": cuts["range"]["pslr_db"],
                                 "pslr_db": cuts["azimuth"]["pslr_db"]})
            if "peaks" in items:
                out["peaks"] = peaks
            if "psf" in items:
                out["psf"] = psfs
    # sub-aperture peaks (slc_subaperture), ratio between looks against the window-weighted prediction
    if "subapertures" in items and targets:
        subs = _subs(md)
        if "slc_subaperture" not in arr or not subs:
            out["skipped"].append({"metric": "subapertures", "reason": "slc_subaperture product required"})
        elif need_att:
            out["skipped"].append({"metric": "subapertures", "reason": "platform_attitude product required"})
        else:
            rows = []
            ss = np.asarray(arr["slc_subaperture"])
            for j, t in enumerate(targets):
                p = pred["image_peak_pred_sub"][j]
                first = None
                for l, (_c, wl) in enumerate(subs):
                    unit = (units[0], units[1] * psi_ap / wl)            # look resolution from its width (B7)
                    got = _chip_skip(out["skipped"], "subapertures", t.id,
                                     lambda: _peak(ss[l], x, y, t.nominal_pos_m, unit, t.id))
                    if got is None:
                        continue
                    dxy, val, _ = got
                    row = {"target": t.id, "l": l, "offset_px": _offset_px(dxy, rdir, adir, dx, dy), "peak": val}
                    if first is None:
                        first = (val, p[l])
                    elif min(val, first[0], p[l], first[1]) > 0.0:        # one row per (target, l) (B7)
                        row["ratio_db"] = 10 * math.log10(val / first[0])
                        row["predicted_ratio_db"] = 10 * math.log10(p[l] / first[1])
                    rows.append(row)
            out["subapertures"] = rows
    # curvature: peak against the true E position from the independent geodesy (UF-08-47)
    if "curvature" in items:
        ec = md["platform"].get("earth_curvature")
        if ec is None:
            out["skipped"].append({"metric": "curvature", "reason": "no earth_curvature record"})
        elif not have_slc:
            out["skipped"].append({"metric": "curvature", "reason": "slc product required"})
        else:
            rows = []
            fr = md["platform"]["frame"]
            cfg = {t["id"]: t for t in vc["scene.targets"] if t.get("kind") in ("point", "canonical")}
            for rec in ec["targets"]:
                tr = next((t for t in targets if t.id == rec["id"]), None)
                if tr is None or rec["id"] not in cfg:
                    continue
                # true place from the config target and the independent geodesy, not from the chain's record (B5)
                true_e = _true_curved(cfg[rec["id"]]["position_m"], fr)
                xyz = pr.geodetic_to_ecef_ref(math.radians(rec["lat_deg"]), math.radians(rec["lon_deg"]), rec["h_m"])
                rec_e = pr.ecef_to_enu_ref(xyz[None], fr)[0]
                got = _chip_skip(out["skipped"], "curvature", tr.id,
                                 lambda: _peak(np.asarray(arr["slc"]), x, y, true_e, units, tr.id))
                if got is None:
                    continue
                rows.append({"target": tr.id, "offset_px": _offset_px(got[0], rdir, adir, dx, dy),
                             "true_position_m": [float(v) for v in true_e],
                             "record_error_m": float(np.linalg.norm(rec_e - true_e))})
            out["curvature"] = rows
    return out


def _fold(f: float, prf: float) -> float:
    g = (f + prf / 2.0) % prf - prf / 2.0
    return prf / 2.0 if g == -prf / 2.0 else float(g)


def check_items(spec) -> None:
    items, _ = _spec_items(spec)
    bad = items - set(ITEMS)
    if bad:
        raise EvaluationError("p21", f"unknown p21 items {sorted(bad)}")
