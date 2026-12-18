"""IF-08 P1-3 (2026-12-05) UF-08-24 evaluate_pair: coherence and interferometric phase of two passes over the
same scene, with the independent predictions (UF-08-18), written to pair_metrics.json.

A pass pair is two run_scenario calls on configs sharing the scene definition and scene.seed (P1-D6); both
SLCs are focused on the same ground grid, so no co-registration is done (P1-A3)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from ..errors import EvaluationError
from ..trace import traced
from ..types import ProductBundle
from . import _physics as ph
from .coherence_pred import predict_pair_coherence
from .face_projection import project_face
from .p1_eval import aperture_geometry, face_normal, face_polygon
from .speckle import coherence, phase_height_slope


def _grid(md: dict) -> tuple:
    g = md["imaging"]["grid"]
    nx, ny = g["size"]
    x = g["origin_m"][0] + np.arange(nx) * g["spacing_m"][0]
    y = g["origin_m"][1] + np.arange(ny) * g["spacing_m"][1]
    return x, y, float(g["z_m"])


def _b_perp(pa: np.ndarray, pb: np.ndarray, los: np.ndarray, ua: np.ndarray) -> float:
    b = pb - pa
    b = b - (b @ ua) * ua
    return float(np.linalg.norm(b - (b @ los) * los))


def _sigma_los2(rec_a, rec_b, md_a: dict, md_b: dict, los: np.ndarray) -> float:
    if md_a.get("epoch") == md_b.get("epoch"):
        return 0.0                                  # same (or no) displacement on both passes
    out = 0.0
    for rec in (rec_a, rec_b):
        if rec is not None and rec.epoch_sigma_m is not None:
            out += float(np.sum((los * np.asarray(rec.epoch_sigma_m)) ** 2))
    return out


def _canopy_mu(rec, vc, h_v: float, theta: float) -> dict:
    """{h_v, kappa_np_per_m, mu} of a volume region: mu = tau^2 sigma0_ground / sigma0_volume at the region centre."""
    from .volume_eval import _config_target, _reference_ground
    t = _config_target(vc, rec.id)
    v = rec.volume
    kap = v["extinction_db_per_m"] / (10.0 * math.log10(math.e))
    ch = vc.get("radar.polarization")
    tau2 = math.exp(-2.0 * kap * h_v / math.cos(theta))
    w = 1.0 / 3.0 if ch in ("HV", "VH") else 1.0
    vol = 10.0 ** (v["gamma0_db"] / 10.0) * w * math.cos(theta) * (1.0 - tau2)
    g = float(_reference_ground(t["ground"], ch, np.array([theta]), vc["radar.f_c_hz"])[0])
    return {"h_v": h_v, "kappa_np_per_m": kap, "mu": tau2 * g / vol}


@traced("IF-08.evaluate_pair")
def evaluate_pair(bundle_a: ProductBundle, bundle_b: ProductBundle, scatterers_a, scatterers_b, platform_a,
                  platform_b, config_a, config_b, pair_spec: dict, out_dir: Path | str) -> Path:
    from .evaluate import load_bundle
    out = Path(out_dir) / "pair_metrics.json"
    if out.exists():
        raise EvaluationError("report", f"exists: {out}")
    md_a, arr_a = load_bundle(bundle_a)
    md_b, arr_b = load_bundle(bundle_b)
    if "slc" not in arr_a or "slc" not in arr_b:
        raise EvaluationError("pair", "slc product required in both bundles")
    if md_a["imaging"]["grid"] != md_b["imaging"]["grid"] or arr_a["slc"].shape != arr_b["slc"].shape:
        raise EvaluationError("pair", "grid mismatch")
    x, y, z = _grid(md_a)
    dx, dy = float(x[1] - x[0]), float(y[1] - y[0])
    vc = config_a
    d = vc.derived
    lam = ph.C / vc["radar.f_c_hz"]
    B, f_c = vc["radar.bandwidth_hz"], vc["radar.f_c_hz"]
    rho_g, rho_a = d.ground_res_unit_m, d.az_res_unit_m
    step = (max(1, math.ceil(rho_g / dy - 1e-9)), max(1, math.ceil(rho_a / dx - 1e-9)))
    pos_a, pos_b = np.asarray(platform_a.pos_m), np.asarray(platform_b.pos_m)
    snr = pair_spec.get("snr")
    snr = math.inf if snr is None else float(snr)
    metrics = set(pair_spec.get("metrics", ["coherence"]))
    slc_a, slc_b = np.asarray(arr_a["slc"]), np.asarray(arr_b["slc"])
    centre = np.array([x.mean(), y.mean(), z])
    g0 = aperture_geometry(pos_a, platform_a.vel_mps, centre)
    bp0 = _b_perp(g0["pc"], pos_b[len(pos_b) // 2], g0["los"], g0["u_along"])
    p0 = predict_pair_coherence(B, f_c, g0["R"], g0["incidence"], g0["incidence"], bp0, 0.0, snr, snr, 0.0)
    report = {"b_perp_m": bp0, "critical_b_perp_m": p0["critical_b_perp_m"], "k_z_rad_per_m": p0["k_z_rad_per_m"],
              "regions": {}, "warnings": []}
    ids_b = {t.id: t for t in scatterers_b.targets}
    for rid in pair_spec.get("regions", []):
        rec = next((t for t in scatterers_a.targets if t.id == rid), None)
        if rec is None or rid not in ids_b or rec.polygon_m is None:
            raise EvaluationError("pair", f"unknown region {rid!r}")
        poly = face_polygon(rec)
        inset = pair_spec.get("inset_res", 3.0)
        canopy = None
        if rec.volume is not None:                  # P1-5: margin of the canopy layover, RVoG prediction (UF-08-18)
            g_c = aperture_geometry(pos_a, platform_a.vel_mps, poly.mean(axis=0))
            hv = float(rec.volume["canopy_height_m"])
            inset = max(inset, (hv / math.tan(g_c["incidence"])) / rho_g + 2.0)
            canopy = _canopy_mu(rec, vc, hv, g_c["incidence"])
        mask, h = project_face(poly, pos_a, x, y, z, (rho_g, rho_a), inset)
        if not mask.any():
            report["regions"][rid] = {"skipped": "empty region mask"}
            continue
        g = aperture_geometry(pos_a, platform_a.vel_mps, poly.mean(axis=0))
        n = np.asarray(rec.normal) if rec.normal is not None else face_normal(poly)
        loc = math.acos(min(1.0, abs(float(n @ g["los"]))))
        bp = _b_perp(g["pc"], pos_b[len(pos_b) // 2], g["los"], g["u_along"])
        d_n = float(rec.microstructure["size_m"][2]) if rec.microstructure is not None else 0.0
        s_los = math.sqrt(_sigma_los2(rec, ids_b[rid], md_a, md_b, g["los"]))
        pred = predict_pair_coherence(B, f_c, g["R"], g["incidence"], loc, bp, d_n, snr, snr, s_los, canopy)
        sel = np.zeros_like(mask)
        sel[::step[0], ::step[1]] = True
        sel &= mask
        # a face with height spread carries topographic fringes k_z·h: flatten the interferogram with the
        # fitted phase-height slope (UF-08-22) before |γ|, otherwise the fringes cancel the sum
        slope = None
        if pred["k_z_rad_per_m"] > 0 and np.ptp(h[sel]) >= 3 * math.pi / (2 * pred["k_z_rad_per_m"]):
            ifg = slc_a[sel].astype(np.complex128) * np.conj(slc_b[sel].astype(np.complex128))
            try:
                fit = phase_height_slope(ifg, h[sel], pred["k_z_rad_per_m"])
                slope = fit["slope_rad_per_m"]
            except EvaluationError:
                slope = None
        if slope is not None:
            s_b = slc_b.astype(np.complex128).copy()
            s_b[mask] = s_b[mask] * np.exp(1j * slope * h[mask])
            est = coherence(slc_a, s_b, mask, step)
        else:
            est = coherence(slc_a, slc_b, mask, step)
        entry = {**est.as_dict(), "b_perp_m": bp, "local_incidence_rad": loc, "flattened": slope is not None,
                 "power_a": float(np.mean(np.abs(slc_a[sel].astype(np.complex128)) ** 2)),
                 "power_b": float(np.mean(np.abs(slc_b[sel].astype(np.complex128)) ** 2)),
                 "predicted": {k: pred[k] for k in ("geo", "volume", "snr", "temporal", "total")},
                 "k_z_rad_per_m": pred["k_z_rad_per_m"]}
        if canopy is not None:                      # P1-5: phase-centre height (flat ground phase 0, REQ-017)
            kz = pred["k_z_rad_per_m"]
            # the echo carries exp(-j 4 pi R / lambda), so arg(s_a s_b*) of a point raised by h along n is
            # (4 pi / lambda) h n.(l_a - l_b) (l = unit vector point -> antenna): its sign is the sign of the phase per
            # height (negative when track b looks from higher up)
            c0 = poly.mean(axis=0)
            la, lb = g["pc"] - c0, pos_b[len(pos_b) // 2] - c0
            sgn = 1.0 if float(n @ (la / np.linalg.norm(la) - lb / np.linalg.norm(lb))) >= 0.0 else -1.0
            entry["phase_per_height_sign"] = sgn
            entry["phase_center_height_m"] = est.mean_phase_rad / (sgn * kz) if kz > 0 else None
            entry["predicted"]["phase_center_height_m"] = pred["phase_center_height_m"] if kz > 0 else None
            entry["predicted"]["volume_complex"] = pred["volume_complex"]
            entry["canopy"] = canopy
        if pred["above_critical"] and "BASELINE_ABOVE_CRITICAL" not in [w[0] for w in report["warnings"]]:
            report["warnings"].append(["BASELINE_ABOVE_CRITICAL",
                                       f"region {rid}: B_perp {bp:.3f} m >= {pred['critical_b_perp_m']:.3f} m"])
        if "phase_height" in metrics:
            ifg = slc_a[sel].astype(np.complex128) * np.conj(slc_b[sel].astype(np.complex128))
            try:
                fit = phase_height_slope(ifg, h[sel], pred["k_z_rad_per_m"] or 1.0)
                entry["phase_height_slope_rad_per_m"] = fit["slope_rad_per_m"]
                entry["phase_height_bins"] = fit["n_bins"]
            except EvaluationError as e:
                entry["phase_height_skipped"] = e.detail
        report["regions"][rid] = entry
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, default=float), encoding="utf-8")
    return out
