"""IF-08 P1-3 (2026-12-05) metric block of UF-08-12 evaluate_products: face_radiometry, speckle, texture,
target_aspect. Uses UF-08-13 .. UF-08-23; nothing here imports IF-04/05/06 modules.

Geometry is evaluated at the aperture centre (middle pulse) of a straight, level track; grid rows run along
ground range and columns along azimuth (GEOM0, heading 0)."""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError
from ..types import SubapertureSpec
from . import _physics as ph
from .coherence_pred import (predict_intensity_autocovariance, predict_microcluster_coherence,
                             predict_subaperture_coherence)
from .face_projection import _inside, ground_pixel_indices, project_face
from .speckle import coherence, intensity_autocovariance, k_distribution_fit, multilook_enl, target_values

MIN_CELLS = 1000
MIN_PATCHES = 200
ENU = (np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0]))


def face_polygon(rec) -> np.ndarray:
    poly = np.asarray(rec.polygon_m, dtype=np.float64)
    if poly.shape[1] == 2:
        poly = np.column_stack([poly, np.full(len(poly), float(rec.nominal_pos_m[2]))])
    return poly


def face_normal(poly: np.ndarray) -> np.ndarray:
    n = np.cross(poly, np.roll(poly, -1, axis=0)).sum(axis=0)
    return n / np.linalg.norm(n)


def aperture_geometry(platform_pos: np.ndarray, platform_vel: np.ndarray, point: np.ndarray) -> dict:
    pc = np.asarray(platform_pos)[len(platform_pos) // 2]
    ua = np.mean(np.asarray(platform_vel), axis=0)
    ua = ua / np.linalg.norm(ua)
    d = pc - np.asarray(point, dtype=np.float64)
    R = float(np.linalg.norm(d))
    los = d / R
    nsp = np.cross(ua, los)
    return {"pc": pc, "u_along": ua, "los": los, "R": R, "n_sp": nsp / np.linalg.norm(nsp),
            "incidence": math.acos(max(-1.0, min(1.0, float(los[2]))))}


def _expon_ks(v: np.ndarray) -> float:
    from scipy import stats
    res = stats.goodness_of_fit(stats.expon, v, known_params={"loc": 0.0}, statistic="ks", n_mc_samples=999,
                                rng=np.random.default_rng(12345))
    return float(res.pvalue)


def _windows(vc) -> tuple:
    rw = {"kind": vc["processing.range_window.kind"], "nbar": vc["processing.range_window.nbar"],
          "sll_db": vc["processing.range_window.sll_db"]}
    aw = {"kind": vc["processing.az_window.kind"], "nbar": vc["processing.az_window.nbar"],
          "sll_db": vc["processing.az_window.sll_db"]}
    return rw, aw


def p1_metrics(want: set, md: dict, arr: dict, scatterers, platform_state, vc, eval_spec: dict, grid: tuple,
               metrics: dict) -> None:
    """Adds the optional keys faces / speckle / texture / target_aspect to metrics (skipped entries on failure)."""
    x, y, z = grid
    dx, dy = float(x[1] - x[0]), float(y[1] - y[0])
    d = vc.derived
    rho_g, rho_a = d.ground_res_unit_m, d.az_res_unit_m
    step = (max(1, math.ceil(rho_g / dy - 1e-9)), max(1, math.ceil(rho_a / dx - 1e-9)))
    pos = np.asarray(platform_state.pos_m)
    vel = np.asarray(platform_state.vel_mps)
    lam = ph.C / vc["radar.f_c_hz"]
    L_a = vc["radar.antenna_length_m"]
    rw, aw = _windows(vc)
    surfaces = [t for t in scatterers.targets if t.kind == "surface"]
    skipped = metrics["skipped"]
    beta = 10.0 ** (np.asarray(arr["beta0_db"], np.float64) / 10.0) if "beta0_db" in arr else None
    slc = np.asarray(arr["slc"])
    masks: dict = {}

    def region(t):
        if t.id not in masks:
            masks[t.id] = project_face(face_polygon(t), pos, x, y, z, (rho_g, rho_a), eval_spec.get("inset_res", 3.0))
        return masks[t.id]

    pred_cache: dict = {}

    def scattering_pred(t) -> dict:      # P1-2: channel sigma0 / beta0 predictions of a scattering face
        if t.id not in pred_cache:
            from .evaluate import _scattering_prediction
            g = aperture_geometry(pos, vel, face_polygon(t).mean(axis=0))
            pred_cache[t.id] = _scattering_prediction(t, vc, pos, x, y, z, eval_spec, g["n_sp"])
        return pred_cache[t.id]

    def predicted_beta0(t) -> float:
        if t.scattering is not None:
            b = scattering_pred(t)["predicted_beta0_db"]
            return math.nan if b is None else 10.0 ** (b / 10.0)
        poly = face_polygon(t)
        g = aperture_geometry(pos, vel, poly.mean(axis=0))
        n = np.asarray(t.normal) if t.normal is not None else face_normal(poly)
        return 10.0 ** (t.sigma0_db / 10.0) / abs(float(n @ g["n_sp"]))

    if "face_radiometry" in want:
        faces = {}
        for t in surfaces:
            if beta is None:
                skipped.append({"target": t.id, "metric": "face_radiometry", "reason": "beta0_db product required"})
                continue
            try:
                mask, _h = region(t)
            except EvaluationError as e:
                skipped.append({"target": t.id, "metric": "face_radiometry", "reason": e.detail})
                continue
            sel = np.zeros_like(mask)
            sel[::step[0], ::step[1]] = True
            v = beta[mask & sel]
            if v.size < MIN_CELLS:
                skipped.append({"target": t.id, "metric": "face_radiometry",
                                "reason": f"insufficient independent cells: {v.size} < {MIN_CELLS}"})
                continue
            mean = float(np.mean(v))
            faces[t.id] = {"beta0_mean_db": 10 * math.log10(mean),
                           "predicted_beta0_db": 10 * math.log10(predicted_beta0(t)),
                           "enl": mean * mean / float(np.var(v)), "ks_p": _expon_ks(v), "n_cells": int(v.size)}
            if t.scattering is not None:
                faces[t.id]["predicted_sigma0_db"] = scattering_pred(t)["predicted_sigma0_db"]
        metrics["faces"] = faces

    subs = tuple(SubapertureSpec(**s) for s in md.get("subapertures", ()))
    if "speckle" in want:
        sp: dict = {}
        rid = eval_spec.get("speckle_region", surfaces[0].id if surfaces else None)
        rec = next((t for t in surfaces if t.id == rid), None)
        if rec is None:
            skipped.append({"metric": "speckle", "reason": "no surface region"})
        else:
            try:
                mask, _h = region(rec)
            except EvaluationError as e:
                mask = None
                skipped.append({"metric": "speckle", "reason": e.detail})
            if mask is not None and mask.any():
                geo = aperture_geometry(pos, vel, face_polygon(rec).mean(axis=0))
                if "slc_subaperture" not in arr or not subs:
                    skipped.append({"metric": "speckle.subaperture", "reason": "slc_subaperture not available"})
                else:
                    try:     # IF-08: an estimator whose condition is not met is skipped with its reason (2026-12-07)
                        looks = np.asarray(arr["slc_subaperture"])
                        pairs = eval_spec.get("subaperture_pairs", [(l, l + 1) for l in range(len(subs) - 1)])
                        out = []
                        for l1, l2 in pairs:
                            w = min(subs[l1].width_rad, subs[l2].width_rad)
                            st = (step[0], max(1, math.ceil(lam / (2 * w) / dx - 1e-9)))
                            est = coherence(looks[l1], looks[l2], mask, st)
                            pred = predict_subaperture_coherence(L_a, lam, aw, subs[l1], subs[l2])
                            out.append({"pair": [int(l1), int(l2)], "abs_gamma": est.abs_gamma, "predicted": pred,
                                        "n_cells": est.n_cells})
                        sp["subaperture_coherence"] = out
                        ml = list(eval_spec.get("multilook", range(len(subs))))
                        w = min(subs[l].width_rad for l in ml)
                        st = (step[0], max(1, math.ceil(lam / (2 * w) / dx - 1e-9)))
                        enl, n = multilook_enl(looks[ml], mask, st)
                        sp["enl_multilook"] = {"n_looks": len(ml), "enl": enl, "n_cells": n}
                    except EvaluationError as e:
                        sp.pop("subaperture_coherence", None)
                        skipped.append({"metric": "speckle.subaperture", "reason": e.detail})
                lags_res = eval_spec.get("autocov_lags_res", [(0, 0)] + [(k / 2, 0) for k in range(1, 7)]
                                         + [(0, k / 2) for k in range(1, 7)])
                lags_px = [(int(round(a * rho_g / dy)), int(round(b * rho_a / dx))) for a, b in lags_res]
                try:
                    meas = intensity_autocovariance(slc, mask, lags_px)
                except EvaluationError as e:
                    skipped.append({"metric": "speckle.autocovariance", "reason": e.detail})
                else:
                    pred = predict_intensity_autocovariance(vc["radar.bandwidth_hz"], vc["radar.f_c_hz"],
                                                            geo["incidence"], L_a, d.processed_aperture_rad, rw, aw,
                                                            (dy, dx), lags_px)
                    sp["autocovariance"] = {"lags_res": [list(map(float, l)) for l in lags_res],
                                            "lags_px": [list(l) for l in lags_px], "measured": meas.tolist(),
                                            "predicted": pred.tolist()}
            elif mask is not None:
                skipped.append({"metric": "speckle", "reason": "empty region mask"})
        metrics["speckle"] = sp

    if "texture" in want:
        tex = {}
        for t in surfaces:
            if t.texture is None:
                continue
            if beta is None:
                skipped.append({"target": t.id, "metric": "texture", "reason": "beta0_db product required"})
                continue
            tr = t.texture
            L = float(tr["patch_m"])
            n_u, n_v = tr["n_patches"]
            iu, iv = np.meshgrid(np.arange(n_u), np.arange(n_v))
            cen = (np.asarray(tr["origin_m"])[None, :] + ((iu.ravel() + 0.5) * L)[:, None] * np.asarray(tr["u"])
                   + ((iv.ravel() + 0.5) * L)[:, None] * np.asarray(tr["v"]))
            try:
                mask, _h = region(t)
                ry, rx, ok = ground_pixel_indices(cen, pos, x, y, z)
            except EvaluationError as e:
                skipped.append({"target": t.id, "metric": "texture", "reason": e.detail})
                continue
            ok &= mask[np.clip(ry, 0, mask.shape[0] - 1), np.clip(rx, 0, mask.shape[1] - 1)]
            v = beta[ry[ok], rx[ok]]
            if v.size < MIN_PATCHES:
                skipped.append({"target": t.id, "metric": "texture",
                                "reason": f"insufficient patches: {v.size} < {MIN_PATCHES}"})
                continue
            fit = k_distribution_fit(v, predicted_beta0(t), float(tr["nu"]))
            tex[t.id] = {"ks_p": fit["ks_p"], "nu_hat": fit["nu_hat"], "n_patches": fit["n"],
                        "mean_intensity": fit["m1"], "mean_intensity_sq": fit["m2"]}
        metrics["texture"] = tex

    if "target_aspect" in want:
        pts = [t for t in scatterers.targets if t.kind in ("point", "canonical") and t.microstructure is not None]
        l1, l2 = eval_spec.get("aspect_pair", (0, 1))
        if not pts:
            skipped.append({"metric": "target_aspect", "reason": "no micro-cluster point targets"})
        elif "slc_subaperture" not in arr or len(subs) <= max(l1, l2):
            skipped.append({"metric": "target_aspect", "reason": "slc_subaperture not available"})
        else:
            looks = np.asarray(arr["slc_subaperture"])
            p = np.array([t.nominal_pos_m for t in pts])
            vals = target_values(looks[[l1, l2]], x, y, p)
            est = coherence(vals[0], vals[1], np.ones(len(pts), bool), (1,))
            sizes = {tuple(t.microstructure["size_m"]) for t in pts}
            D = np.asarray(sizes.pop()) if len(sizes) == 1 else None
            geo = aperture_geometry(pos, vel, p.mean(axis=0))
            pred = (predict_microcluster_coherence(D, ENU, lam, geo["los"], geo["u_along"], subs[l1], subs[l2], L_a,
                                                   aw) if D is not None else None)
            metrics["target_aspect"] = {"abs_gamma": est.abs_gamma, "predicted": pred, "n_targets": len(pts),
                                        "pair": [int(l1), int(l2)]}
