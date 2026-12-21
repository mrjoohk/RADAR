"""UF-08-12 evaluate_products: IF-08 public entry point (metrics.json, comparison.json,
approximation_budget.json)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from ..errors import EvaluationError
from ..products.metadata import load_product_array
from ..trace import traced
from ..types import ProductBundle
from . import _physics as ph
from .metrics import (Skipped, compare_to_reference, distributed_stats, extract_point_chip, measure_nesz,
                      measure_peak_offset, measure_psf_cuts, point_rcs_integral, subpixel_peak)
from .oracles import predict_nesz, reference_bp, stop_and_go_budget_extremes, theoretical_psf

DEFAULT_EXTREMES = [{"band": b, "alt_m": a, "speed_mps": v, "look_deg": l}
                    for b in ("L", "C", "X") for a in (500.0, 15000.0) for v in (50.0, 300.0) for l in (15.0, 75.0)]


def load_bundle(bundle: ProductBundle) -> tuple[dict, dict]:
    md = json.loads(Path(bundle.metadata_path).read_text(encoding="utf-8"))
    arrays = {}
    for name, ent in md["products"].items():
        arrays[name] = load_product_array(bundle.output_dir, ent)
    arrays["platform_state"] = load_product_array(bundle.output_dir, md["platform"])
    return md, arrays


def _grid_axes(md: dict):
    g = md["imaging"]["grid"]
    nx, ny = g["size"]
    x = g["origin_m"][0] + np.arange(nx) * g["spacing_m"][0]
    y = g["origin_m"][1] + np.arange(ny) * g["spacing_m"][1]
    return x, y, float(g["z_m"]) if not isinstance(g["z_m"], str) else 0.0


def _axes_dirs(vel: np.ndarray, look_side: str):
    vh = np.mean(vel[:, :2], axis=0)
    a = vh / np.linalg.norm(vh)
    r = np.array([a[1], -a[0]]) if look_side == "right" else np.array([-a[1], a[0]])
    return r, a  # range direction points away from the radar track (increasing ground range)


def _incidence(pos, x):
    d = pos - x
    R = np.linalg.norm(d, axis=1)
    i = int(np.argmin(R))
    return math.acos(d[i, 2] / R[i]), float(R[i])


def _scattering_prediction(t, vc, pos, x, y, z, eval_spec, n_sp=None) -> dict:
    """UF-08-12 P1-2: predicted_sigma0_db (and predicted_beta0_db) over the face's independent cells."""
    from .face_projection import project_face
    from .pol_eval import face_polygon3, face_prediction, target_spec
    from .speckle import _cell_mask
    d = vc.derived
    dx, dy = float(x[1] - x[0]), float(y[1] - y[0])
    step = (max(1, math.ceil(d.ground_res_unit_m / dy - 1e-9)), max(1, math.ceil(d.az_res_unit_m / dx - 1e-9)))
    spec = target_spec(vc, t.id)
    mask, h = project_face(face_polygon3(spec), pos, x, y, z, (d.ground_res_unit_m, d.az_res_unit_m),
                           eval_spec.get("inset_res", 3.0))
    return face_prediction(spec, vc["radar.polarization"], _cell_mask(mask, step), h, x, y, z, pos,
                           vc["radar.f_c_hz"], n_sp)


def _beam_centre_cut_axes(md: dict, arr: dict, points: list, vc) -> dict:
    """P2-1 (UF-08-06, P21-D8): {target id: (range_dir, azimuth_dir)} along the horizontal line of sight of the
    target's beam-centre pulse when its beam-centre squint is not zero; empty without a P2-1 aperture record."""
    if "aperture" not in md.get("platform", {}) or not points:
        return {}
    from .p21_eval import _attitude_record, los_axes
    from .platform_ref import beam_centre_ref, pointing_axes
    ant, mount = _attitude_record(md)
    att = arr.get("platform_attitude_deg")
    if ant != "velocity" and att is None:
        return {}
    ps = np.asarray(arr["platform_state"], dtype=np.float64)
    pos, vel = ps[:, 1:4], ps[:, 4:7]
    axes = pointing_axes(pos, vel, att, mount, ant, md["platform"]["frame"])
    tgt = np.array([t.nominal_pos_m for t in points], dtype=np.float64)
    _u, kc, psi_c, _p = beam_centre_ref(pos, vel, axes, tgt)
    _r, adir = _axes_dirs(vel, vc["radar.look_side"])
    return {t.id: los_axes(pos, int(kc[j]), t.nominal_pos_m, adir) for j, t in enumerate(points)
            if abs(psi_c[j]) > 1e-9}


@traced("IF-08.evaluate_products")
def evaluate_products(bundle: ProductBundle, scatterers, platform_state, validated_config, eval_spec: dict,
                      report_dir: Path | str | None = None) -> dict:
    vc = validated_config
    rep = Path(report_dir) if report_dir is not None else Path(bundle.output_dir) / "evaluation"
    names = {"metrics": rep / "metrics.json", "comparison": rep / "comparison.json",
             "approximation_budget": rep / "approximation_budget.json"}
    for p in names.values():
        if p.exists():
            raise EvaluationError("report", f"exists: {p}")
    rep.mkdir(parents=True, exist_ok=True)
    md, arr = load_bundle(bundle)
    want = set(eval_spec.get("metrics", []))
    metrics: dict = {"targets": {}, "skipped": []}
    comparison: dict = {"skipped": []}
    budget: dict = {"skipped": []}
    pos = np.asarray(platform_state.pos_m)
    vel = np.asarray(platform_state.vel_mps)
    lam = ph.C / vc["radar.f_c_hz"]
    B = vc["radar.bandwidth_hz"]
    psi_eff = min(vc.derived.processed_aperture_rad, lam / vc["radar.antenna_length_m"])
    rdir, adir = _axes_dirs(vel, vc["radar.look_side"])
    have_img = "imaging" in md and "slc" in arr
    noise_on = bool(md["noise"]["enabled"])
    rw = {"kind": vc["processing.range_window.kind"], "nbar": vc["processing.range_window.nbar"],
          "sll_db": vc["processing.range_window.sll_db"]}
    aw = {"kind": vc["processing.az_window.kind"], "nbar": vc["processing.az_window.nbar"],
          "sll_db": vc["processing.az_window.sll_db"]}
    points = [t for t in scatterers.targets if t.kind in ("point", "canonical")]
    surfaces = [t for t in scatterers.targets if t.kind == "surface"]
    if have_img:
        x, y, z = _grid_axes(md)
        slc = arr["slc"]
        sig = 10.0 ** (np.asarray(arr["sigma0_db"], np.float64) / 10.0) if "sigma0_db" in arr else None
        dx, dy = float(x[1] - x[0]), float(y[1] - y[0])
        height_mm = any(c == "GRID_SURFACE_HEIGHT_MISMATCH" for c, _ in md["warnings"])
        bc_axes = _beam_centre_cut_axes(md, arr, points, vc) if want & {"psf"} else {}    # P2-1 (UF-08-06)
        for t in (points if want & {"psf", "position", "point_rcs"} else []):   # chips only when asked for
            rec = {}
            th, R = _incidence(pos, t.nominal_pos_m)
            theory = theoretical_psf(vc, rw, aw, th)
            units = (ph.C / (2 * B) / math.sin(th), lam / (2 * psi_eff))
            near = [o for o in points if o is not t and np.linalg.norm(o.nominal_pos_m[:2] - t.nominal_pos_m[:2])
                    < 16 * max(units)]
            try:
                chip, axes, raw_chip, off = extract_point_chip(slc, x, y, t.nominal_pos_m, units, 8, t.id)
                pr, pc, _, _ = subpixel_peak(chip)
                peak_rc = (pr / 8.0, pc / 8.0)
                if want & {"psf"}:
                    cut_dirs = bc_axes.get(t.id, (rdir, adir))
                    cuts = measure_psf_cuts(raw_chip, peak_rc, cut_dirs, (dx, dy), (16 * units[0], 16 * units[1]))
                    rec["psf"] = cuts
                    rec["theory"] = theory
                if "position" in want:
                    try:
                        o_r, o_a = measure_peak_offset(chip, axes, t.nominal_pos_m, (dx, dy), (rdir, adir), height_mm)
                        rec["position_offset_px"] = {"range": o_r, "azimuth": o_a}
                    except Skipped as s:
                        metrics["skipped"].append({"target": t.id, "metric": "position", "reason": s.reason})
                if "point_rcs" in want and sig is None:
                    metrics["skipped"].append({"target": t.id, "metric": "point_rcs",
                                               "reason": "sigma0_db product required"})
                elif "point_rcs" in want:
                    if near:
                        metrics["skipped"].append({"target": t.id, "metric": "point_rcs",
                                                   "reason": "neighbor target in chip"})
                    else:
                        r0, c0 = off
                        h, w = raw_chip.shape
                        chip_s = sig[r0:r0 + h, c0:c0 + w]
                        R0, R1 = max(0, r0 - h // 4), min(sig.shape[0], r0 + h + h // 4)
                        C0_, C1 = max(0, c0 - w // 4), min(sig.shape[1], c0 + w + w // 4)
                        ring = sig[R0:R1, C0_:C1].copy()
                        mask = np.ones(ring.shape, bool)
                        mask[r0 - R0:r0 - R0 + h, c0 - C0_:c0 - C0_ + w] = False
                        bg = float(np.mean(ring[mask])) if np.any(mask) else 0.0
                        if not noise_on and not surfaces:
                            bg = 0.0
                        rec["peak_rcs_dbsm"] = point_rcs_integral(chip_s, bg, dx * dy)
                        rec["rcs_background_lin"] = bg
            except Skipped as s:
                metrics["skipped"].append({"target": t.id, "metric": "psf", "reason": s.reason})
            metrics["targets"][t.id] = rec
        if "distributed" in want and sig is None:     # IF-08: unmet condition -> skipped with reason (2026-12-07)
            metrics["skipped"] += [{"target": t.id, "metric": "distributed", "reason": "sigma0_db product required"}
                                   for t in surfaces]
        elif "distributed" in want:
            pol = vc.get("radar.polarization")
            for t in surfaces:
                if pol in ("HV", "VH") and t.scattering is None:     # P1-2: sigma0_db faces have no cross-pol
                    metrics["skipped"].append({"target": t.id, "metric": "distributed",
                                               "reason": "zero cross-pol by P1-A16"})
                    continue
                if np.asarray(t.polygon_m).shape[1] == 3:
                    metrics["skipped"].append({"target": t.id, "metric": "distributed",
                                               "reason": "3D face: see face_radiometry"})
                    continue
                if t.scattering is not None and t.scattering.model == "bragg_wind":     # P1-5
                    metrics["skipped"].append({"target": t.id, "metric": "distributed", "reason": "bragg face: see water"})
                    continue
                if t.volume is not None:                                                # P1-5
                    metrics["skipped"].append({"target": t.id, "metric": "distributed", "reason": "canopy: see volume"})
                    continue
                th, _ = _incidence(pos, t.nominal_pos_m)
                theory = theoretical_psf(vc, rw, aw, th)
                try:
                    st = distributed_stats(sig, x, y, t.polygon_m,
                                           (theory["range"]["irw_m"], theory["azimuth"]["irw_m"]),
                                           noise_included=noise_on)
                    if t.scattering is not None:   # P1-2: channel sigma0 predicted from the independent models
                        st.update(_scattering_prediction(t, vc, pos, x, y, z, eval_spec))
                    metrics["targets"][t.id] = {"distributed": st}
                except EvaluationError as e:
                    metrics["skipped"].append({"target": t.id, "metric": "distributed", "reason": e.detail})
        if "nesz" in want and sig is None:
            metrics["skipped"].append({"metric": "nesz", "reason": "sigma0_db product required"})
        elif "nesz" in want:
            yy, xx = np.meshgrid(y, x, indexing="ij")
            mask = np.ones(sig.shape, bool)
            for t in points:
                th, _ = _incidence(pos, t.nominal_pos_m)
                rad = 16 * max(ph.C / (2 * B) / math.sin(th), lam / (2 * psi_eff))
                mask &= np.hypot(xx - t.nominal_pos_m[0], yy - t.nominal_pos_m[1]) > rad
            for t in surfaces:
                from .metrics import _edge_dist, _inside
                p = np.asarray(t.polygon_m)[:, :2]
                mask &= ~(_inside(xx, yy, p) | (_edge_dist(xx, yy, p) < 2.0))
            val, reason = measure_nesz(sig, mask, noise_on)
            if val is None:
                metrics["skipped"].append({"metric": "nesz", "reason": reason})
            else:
                metrics["nesz_db"] = val
                pred, deriv = predict_nesz(vc, x, y, z, pos, vel)
                comparison["nesz_predicted_db"] = float(10 * np.log10(np.nanmean(10 ** (pred[mask] / 10))))
                comparison["nesz_derivation"] = deriv
        if "reference_bp" in want:
            if "raw" not in arr:
                comparison["skipped"].append({"metric": "reference_bp", "reason": "raw required"})
            elif x.size * y.size > 256 * 256 or scatterers.n > 1000:
                comparison["skipped"].append({"metric": "reference_bp", "reason": "size limit"})
            else:
                ref = reference_bp(np.asarray(arr["raw"]), pos, vel, vc, x, y, z,
                                   md["imaging"]["processing_delay_model"], md["fast_time"]["t0_s"], scatterers.n)
                tpx = []
                for t in points:
                    a = np.abs(slc)
                    ci = int(round((t.nominal_pos_m[0] - x[0]) / dx))
                    ri = int(round((t.nominal_pos_m[1] - y[0]) / dy))
                    if 0 <= ri < a.shape[0] and 0 <= ci < a.shape[1]:
                        tpx.append((ri, ci))
                comparison.update(compare_to_reference(np.asarray(slc), ref, tpx))
        p1_want = want & {"face_radiometry", "speckle", "texture", "target_aspect"}
        if p1_want:   # P1-3 (2026-12-05): optional keys faces / speckle / texture / target_aspect
            from .p1_eval import p1_metrics
            try:
                p1_metrics(p1_want, md, arr, scatterers, platform_state, vc, eval_spec, (x, y, z), metrics)
            except EvaluationError as e:
                if e.detail != "trajectory not straight":
                    raise
                metrics["skipped"].append({"metric": sorted(p1_want), "reason": "trajectory not straight"})
        rt_want = want & {"shadow", "double_bounce", "mesh_rcs"}
        if rt_want:   # P1-1 (2026-12-10): optional keys shadow / double_bounce / mesh_rcs
            from .raytracing_eval import raytracing_metrics
            raytracing_metrics(rt_want, md, arr, scatterers, platform_state, vc, eval_spec, (x, y, z), metrics)
        if "truth_consistency" in want:   # P1-4 (2026-12-14, UF-08-38)
            from .metrics import Skipped as _Sk
            from .truth_eval import measure_truth_consistency
            need = ("beta0_db", "truth_shadow", "truth_layover", "truth_material", "truth_building")
            try:
                if any(k not in arr for k in need):
                    raise _Sk("truth_maps product required" if "truth_shadow" not in arr else "beta0_db product required")
                metrics["truth_consistency"] = measure_truth_consistency(
                    arr["beta0_db"], arr["truth_shadow"], arr["truth_layover"], arr["truth_material"], arr["truth_building"],
                    x, y, vc.derived.ground_res_unit_m, vc.derived.az_res_unit_m, adir, windows=(rw, aw))
            except _Sk as s:
                metrics["skipped"].append({"metric": "truth_consistency", "reason": s.reason})
        if "p21" in want:   # P2-1 (2026-12-18, UF-08-49)
            if "mode" not in md["platform"]:
                metrics["skipped"].append({"metric": "p21", "reason": "no P2-1 platform record"})
            else:
                from .p21_eval import check_items, p21_metrics
                check_items(eval_spec.get("p21"))
                th_c = vc.derived.incidence_center_rad
                units_c = (ph.C / (2 * B) / math.sin(th_c), lam / (2 * psi_eff))
                metrics["p21"] = p21_metrics(eval_spec.get("p21"), md, arr, points, vc, units_c, rdir, adir)
        if "atmosphere" in want:   # P2-2 (2026-12-21, UF-08-12 -> UF-08-55)
            if "atmosphere" not in md:
                metrics["skipped"].append({"metric": "atmosphere", "reason": "no atmosphere metadata"})
            else:
                from .atmosphere_eval import p22_metrics
                pb = eval_spec.get("atmosphere_pair")          # ProductBundle of the run without the atmosphere
                units_g = (vc.derived.ground_res_unit_m, vc.derived.az_res_unit_m)
                metrics["atmosphere"] = p22_metrics(md, arr, points, pos, vel, units_g, rdir[:2], adir[:2],
                                                    load_bundle(pb) if pb is not None else None)
                if pb is None:
                    metrics["skipped"].append({"metric": "atmosphere.peak_ratio_db", "reason": "pair run required"})
        p15_want = want & {"volume", "water", "volume_shadow", "vegetation_consistency"}
        if p15_want:   # P1-5 (2026-12-17): optional keys volume / water / volume_shadow / vegetation_consistency
            _p15_metrics(p15_want, arr, scatterers, vc, pos, x, y, z, adir, (rw, aw), eval_spec, metrics)
    else:
        metrics["skipped"].append({"metric": "image", "reason": "no slc product"})
    if "delay_budget" in want:
        budget.update(stop_and_go_budget_extremes(eval_spec.get("extremes", DEFAULT_EXTREMES)))
    if not noise_on and "nesz_db" in metrics:
        raise EvaluationError("nesz", "internal: NESZ reported with noise disabled")
    for key, obj in (("metrics", metrics), ("comparison", comparison), ("approximation_budget", budget)):
        names[key].write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")
    return names


def _p15_metrics(want: set, arr: dict, scatterers, vc, pos, x, y, z, adir, windows, eval_spec: dict, metrics: dict):
    """UF-08-12 P1-5 keys (UF-08-39 ~ UF-08-43)."""
    from .metrics import Skipped as _Sk
    from . import volume_eval as ve
    s0 = arr.get("sigma0_db")
    for key in ("volume", "water"):
        if key not in want:
            continue
        if s0 is None:
            metrics["skipped"].append({"metric": key, "reason": "sigma0_db product required"})
            continue
        for r in scatterers.targets:
            pick = (r.volume is not None and r.polygon_m is not None) if key == "volume" else (
                r.scattering is not None and r.scattering.model == "bragg_wind" and r.polygon_m is not None)
            if not pick:
                continue
            try:
                fn = ve.volume_metric if key == "volume" else ve.water_metric
                metrics.setdefault(key, []).append(fn(r, vc, np.asarray(s0), pos, x, y, z, adir))
            except _Sk as e:
                metrics["skipped"].append({"target": r.id, "metric": key, "reason": e.reason})
    if "volume_shadow" in want:
        if "beta0_db" not in arr:
            metrics["skipped"].append({"metric": "volume_shadow", "reason": "beta0_db product required"})
        else:
            for spec in eval_spec.get("volume_shadow", ()):
                out = ve.volume_shadow_metric(spec, np.asarray(arr["beta0_db"]), x, y, vc, pos)
                if "skipped" in out:
                    metrics["skipped"].append({"target": spec["target"], "metric": "volume_shadow",
                                               "reason": out["skipped"]})
                else:
                    metrics.setdefault("volume_shadow", []).append(out)
    if "vegetation_consistency" in want:
        need = ("sigma0_db", "truth_material", "truth_shadow", "truth_layover", "truth_land_cover_code",
                "truth_canopy_height_m", "truth_terrain_height_m")
        geo = next((t for t in vc["scene.targets"] if t.get("kind") == "geo"), None)
        try:
            if any(k not in arr for k in need) or geo is None or "land_cover" not in geo:
                raise _Sk("land-cover truth maps required")
            metrics["vegetation_consistency"] = ve.measure_vegetation_consistency(
                *(np.asarray(arr[k]) for k in need), x, y, z, pos[len(pos) // 2], geo["land_cover"]["classes"],
                {k: v for k, v in geo["ground"].items() if k != "surface"}, vc.get("radar.polarization"),
                vc["radar.f_c_hz"], vc.derived.ground_res_unit_m, vc.derived.az_res_unit_m, adir, windows)
        except _Sk as e:
            metrics["skipped"].append({"metric": "vegetation_consistency", "reason": e.reason})


def fast_vs_truth_report(truth_metrics: dict, fast_metrics: dict, path: Path | str) -> dict:
    """reports/fast_mode/: per-target IRW/PSLR/ISLR/RCS differences (fast - truth)."""
    out = {}
    for tid, tm in truth_metrics["targets"].items():
        fm = fast_metrics["targets"].get(tid, {})
        if "psf" not in tm or "psf" not in fm:
            continue
        d = {}
        for ax in ("range", "azimuth"):
            a, b = tm["psf"][ax], fm["psf"][ax]
            d[ax] = {"irw_rel_diff": (b["irw_m"] - a["irw_m"]) / a["irw_m"],
                     "pslr_diff_db": b.get("pslr_db", math.nan) - a.get("pslr_db", math.nan),
                     "islr_diff_db": b.get("islr_db", math.nan) - a.get("islr_db", math.nan)}
        if "peak_rcs_dbsm" in tm and "peak_rcs_dbsm" in fm:
            d["rcs_diff_db"] = fm["peak_rcs_dbsm"] - tm["peak_rcs_dbsm"]
        out[tid] = d
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out
