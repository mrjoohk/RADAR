"""IF-08 P1-2 (2026-12-07): channel sigma0 predictions for scattering faces (UF-08-12 revision) and
UF-08-30 evaluate_polarimetric_set (pol_metrics.json).

Independence rule: nothing here imports radarsim.scattering, radarsim.scene, radarsim.config or IF-04/05/06;
predictions use UF-08-25 (dielectric_ref), UF-08-26/27 (surface_ref) and UF-08-28/29 (polarimetry).
Geometry is evaluated at the aperture centre (middle pulse) of a straight, level track (as p1_eval).
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np

from ..errors import EvaluationError
from ..types import ScatteringSpec
from .dielectric_ref import reference_dielectric
from .face_projection import _fit_line, project_face
from .polarimetry import orientation_estimator, pauli_components
from .speckle import _cell_mask, coherence
from .surface_ref import reference_orientation

CHANNELS = ("HH", "HV", "VH", "VV")
MIN_CELLS = 1000
_MODEL_FOR = {"soil": "hallikainen1985", "water": "klein_swift1977", "concrete": "itu_p2040_4",
              "asphalt": "itu_p2040_4", "metal": "pec"}
_ELEM = {"HH": "hh", "VV": "vv", "HV": "hv", "VH": "hv"}


def target_spec(vc, target_id: str) -> dict:
    for t in vc["scene.targets"]:
        if t["id"] == target_id:
            return t
    raise EvaluationError("polarimetric", f"unknown target {target_id}")


def scattering_spec(t: dict) -> ScatteringSpec:
    sc = t["scattering"]
    return ScatteringSpec(sc["model"], sc["rms_height_m"], sc.get("corr_length_m"), sc.get("correlation"),
                          sc.get("rho_hhvv"))


def reference_eps(material: dict, f_c_hz: float):
    """UF-08-25 with the model decided by the material (soil Hallikainen, water Klein-Swift, ITU, pec, user)."""
    model = "user" if material.get("name") is None else _MODEL_FOR[material["name"]]
    eps, _measured, source = reference_dielectric(material, f_c_hz, model)
    return eps, source


def face_polygon3(t: dict) -> np.ndarray:
    poly = np.asarray(t["polygon_m"], dtype=np.float64)
    if poly.shape[1] == 2:
        poly = np.column_stack([poly, np.full(len(poly), float(t.get("z_m", 0.0)))])
    return poly


def face_normal3(poly: np.ndarray) -> np.ndarray:
    n = np.cross(poly, np.roll(poly, -1, axis=0)).sum(axis=0)
    return n / np.linalg.norm(n)


def face_points(mask_cells: np.ndarray, h_m: np.ndarray, x, y, z: float, pos: np.ndarray) -> np.ndarray:
    """Face point imaged by each selected pixel: same along-track coordinate and distance to the track line,
    height z + h (inverse of the UF-08-20 projection)."""
    iy, ix = np.nonzero(mask_cells)
    g = np.column_stack([np.asarray(x)[ix], np.asarray(y)[iy], np.full(ix.size, float(z))])
    p0, ua, _ = _fit_line(np.asarray(pos, dtype=np.float64))
    s = (g - p0) @ ua
    c = p0 + s[:, None] * ua
    rho = np.linalg.norm(g - c, axis=1)
    zhat = np.array([0.0, 0.0, 1.0])
    side = np.cross(zhat, ua)
    side /= np.linalg.norm(side)
    sgn = np.sign((g - c) @ side)
    qz = float(z) + h_m[iy, ix]
    dz = qz - c[:, 2]
    horiz = np.sqrt(np.maximum(rho * rho - dz * dz, 0.0))
    return c + (sgn * horiz)[:, None] * side + dz[:, None] * zhat


def predict_cells(t: dict, cells_m: np.ndarray, p_center: np.ndarray, f_c_hz: float) -> dict:
    """Per-cell radar-basis sigma0 (hh, vv, hv), co-pol rho and Lee orientation for a scattering face."""
    poly = face_polygon3(t)
    n = face_normal3(poly)
    spec = scattering_spec(t)
    eps, source = reference_eps(t["material"], f_c_hz)
    k = 2.0 * math.pi * f_c_hz / 299_792_458.0
    sig, theta_or, slopes = reference_orientation(n, cells_m, p_center, spec, eps, k)
    return {"sigma0": sig, "theta_or": theta_or, "slopes": slopes, "normal": n, "eps_source": source,
            "flat": abs(float(n[2])) >= 1.0 - 1e-12}


def _db(v: float) -> float | None:
    return None if not (v > 0 and math.isfinite(v)) else 10.0 * math.log10(v)


def fold_quarter(theta: np.ndarray) -> np.ndarray:
    """Fold angles with period pi/2 into (-pi/4, pi/4] (same rule as the UF-08-28 estimator)."""
    t = np.mod(np.asarray(theta, dtype=np.float64) + math.pi / 4, math.pi / 2) - math.pi / 4
    return np.where(t == -math.pi / 4, math.pi / 4, t)


def face_prediction(t: dict, channel: str, mask_cells, h_m, x, y, z, pos, f_c_hz: float, n_sp=None) -> dict:
    """UF-08-12 P1-2 keys: predicted_sigma0_db (mean over cells of the channel sigma0) and predicted_beta0_db."""
    q = face_points(mask_cells, h_m, x, y, z, pos)
    pc = np.asarray(pos)[len(pos) // 2]
    pr = predict_cells(t, q, pc, f_c_hz)
    s = pr["sigma0"][_ELEM[channel]]
    s = s[np.isfinite(s)]
    out = {"predicted_sigma0_db": _db(float(np.mean(s))) if s.size else None,
           "prediction_model": f"{t['scattering']['model']} + {pr['eps_source']}"}
    if n_sp is not None:
        out["predicted_beta0_db"] = (_db(float(np.mean(s)) / abs(float(pr["normal"] @ n_sp))) if s.size else None)
    return out


# ------------------------------------------------------------------ UF-08-30
def _strip_pol(values: dict) -> str:
    items = {k: v for k, v in values.items() if k != "radar.polarization"}
    return hashlib.sha256(json.dumps(items, sort_keys=True, default=_jsonable).encode()).hexdigest()


def _jsonable(o):
    if isinstance(o, complex):
        return [o.real, o.imag]
    if isinstance(o, np.ndarray):
        return o.tolist()
    if hasattr(o, "value") and hasattr(o, "unit"):
        return [o.value, o.unit]
    return str(o)


def _theory_matrix(t: dict) -> np.ndarray:
    """Independent BSA matrices of canonical targets (P1-A15) and the configured point matrix."""
    if t["kind"] == "point":
        m = t.get("scattering_matrix")
        return np.eye(2, dtype=complex) if m is None else np.array(m, dtype=complex)
    if t.get("shape") == "dihedral":
        psi = float(t.get("orientation_rad", 0.0) or 0.0)
        return np.array([[math.cos(2 * psi), math.sin(2 * psi)], [math.sin(2 * psi), -math.cos(2 * psi)]], complex)
    return np.eye(2, dtype=complex)


def _peak_values(slcs: dict, x, y, pos_m, units) -> dict:
    """Complex value of every channel at the strongest channel's interpolated peak (UF-08-05 chip, factor 8)."""
    from .metrics import Skipped, extract_point_chip, fft_interpolate_2d, subpixel_peak
    chips = {}
    for ch, s in slcs.items():
        try:
            chips[ch] = extract_point_chip(s, x, y, pos_m, units, 8, "pol", cells=4.0)
        except Skipped as e:
            raise EvaluationError("polarimetric", e.reason) from None
    shapes = {c[0].shape for c in chips.values()}
    if len(shapes) != 1:
        raise EvaluationError("polarimetric", "chip shape differs between channels")
    best = max(chips, key=lambda c: float(np.max(np.abs(chips[c][0]))))
    _pr, _pc, r, c = subpixel_peak(chips[best][0])
    # every channel is read in the window of the strongest one: chips are cut around each channel's own peak pixel, and a
    # target midway between two pixels can be cut one pixel apart (found with P1-1 mesh targets)
    r0, c0 = chips[best][3]
    h, w = chips[best][2].shape
    out = {}
    for ch, s in slcs.items():
        chip = chips[ch][0] if chips[ch][3] == (r0, c0) else fft_interpolate_2d(
            np.asarray(s[r0:r0 + h, c0:c0 + w], dtype=np.complex128), 8)
        out[ch] = complex(chip[r, c])
    return out


def _volume_region(t, rid, want, chans, slc, sig0, pos, pc, x, y, z, res, step, f_c, pol_spec, need, result, skipped):
    """Channel ratios and HH-VV coherence of a canopy region against the random-volume prediction (REQ-045):
    sigma0_pq = V w_pq + tau^2 G_pq (UF-08-39), |gamma_hhvv| = (V/3 + tau^2 sqrt(G_hh G_vv)) / sqrt(S_hh S_vv)."""
    from .volume_eval import _reference_ground
    from .volume_pred import predict_volume_sigma0
    hv = float(t["canopy_height_m"])
    poly = np.asarray(t["vertices"], np.float64)
    poly3 = np.column_stack([poly, np.full(len(poly), float(t["base_z_m"]))])
    d0 = pc - poly3.mean(axis=0)
    th0 = math.acos(d0[2] / float(np.linalg.norm(d0)))
    inset = max(pol_spec.get("inset_res", 3.0), (hv / math.tan(th0)) / res[0] + 2.0)
    mask, h = project_face(poly3, pos, x, y, z, res, inset)
    cells = _cell_mask(mask, step)
    n = int(np.count_nonzero(cells))
    reg: dict = {"n_cells": n, "kind": "volume"}
    result["regions"][rid] = reg
    if n < MIN_CELLS:
        skipped.append({"target": rid, "metric": "region", "reason": f"insufficient independent cells: {n} < {MIN_CELLS}"})
        return
    q = face_points(cells, h, x, y, z, pos)
    dd = pc - q
    th = np.arccos(np.clip(dd[:, 2] / np.linalg.norm(dd, axis=1), -1.0, 1.0))
    kap = t["extinction_db_per_m"] / (10.0 * math.log10(math.e))
    g0 = 10.0 ** (t["gamma0_db"] / 10.0)
    zeros = np.zeros(th.shape)
    pred, grd = {}, {}
    for c, e in (("HH", "hh"), ("VV", "vv"), ("HV", "hv")):
        grd[e] = _reference_ground(t["ground"], c, th, f_c)
        pred[e] = float(np.mean(predict_volume_sigma0(np.full(th.shape, hv), kap, g0, c, th, zeros, zeros, th,
                                                      grd[e])[0]))
    tau2 = np.exp(-2.0 * kap * hv / np.cos(th))
    vol = g0 * np.cos(th) * (1.0 - tau2)
    if "channel_ratio" in want:
        meas = {c: float(np.mean(sig0[c][cells])) for c in chans if c in sig0}
        reg["sigma0_db"] = {c: _db(v) for c, v in meas.items()}
        reg["predicted_sigma0_db"] = {c: _db(pred[_ELEM[c]]) for c in chans}
        ratios, pratios = {}, {}
        for a, b in (("HH", "VV"), ("HV", "VV"), ("VH", "VV"), ("HV", "HH")):
            if a in meas and b in meas and meas[b] > 0:
                ratios[f"{a}/{b}"] = _db(meas[a] / meas[b])
                pratios[f"{a}/{b}"] = _db(pred[_ELEM[a]] / pred[_ELEM[b]]) if pred[_ELEM[b]] > 0 else None
        reg["ratio_db"], reg["predicted_ratio_db"] = ratios, pratios
    if "copol_coherence" in want and need("copol_coherence", "HH", "VV", target=rid):
        est = coherence(slc["HH"], slc["VV"], cells, (1, 1))
        reg["copol_coherence"] = {"abs_gamma": est.abs_gamma, "phase_rad": est.mean_phase_rad, "n_cells": est.n_cells}
        cross = np.mean(vol / 3.0 + tau2 * np.sqrt(grd["hh"] * grd["vv"]))
        s_hh = np.mean(vol + tau2 * grd["hh"])
        s_vv = np.mean(vol + tau2 * grd["vv"])
        reg["predicted_copol"] = {"abs_rho": float(cross / math.sqrt(s_hh * s_vv)), "phase_rad": 0.0, "flat": True}


def evaluate_polarimetric_set(pol_set, pol_spec: dict, output_dir) -> Path:
    """UF-08-30: polarimetric metrics of one scene's channel runs and their independent predictions.

    Args:
        pol_set: PolarimetricSet (bundles, scatterers, validated_config per channel; platform_state).
        pol_spec: {regions, targets, metrics, noise_region}.
        output_dir: folder for pol_metrics.json.
    Returns:
        Path of pol_metrics.json.
    Raises:
        EvaluationError: set mismatch, duplicate channel, existing report.
    """
    from .evaluate import _grid_axes, load_bundle
    out_dir = Path(output_dir)
    path = out_dir / "pol_metrics.json"
    if path.exists():
        raise EvaluationError("report", f"exists: {path}")
    chans = list(pol_set.bundles)
    vcs = pol_set.validated_config
    if len(chans) < 2 or len(chans) > 4:
        raise EvaluationError("polarimetric", "set needs 2 to 4 channels")
    pols = [vcs[c].get("radar.polarization") for c in chans]
    if len(set(pols)) != len(pols) or any(p != c for p, c in zip(pols, chans)):
        raise EvaluationError("polarimetric", "duplicate channel")
    loaded = {c: load_bundle(pol_set.bundles[c]) for c in chans}
    ref = chans[0]
    h0 = _strip_pol(dict(vcs[ref].values))
    g0 = loaded[ref][0].get("imaging", {}).get("grid")
    p0 = np.asarray(loaded[ref][1]["platform_state"])
    for c in chans[1:]:
        if (_strip_pol(dict(vcs[c].values)) != h0 or loaded[c][0].get("imaging", {}).get("grid") != g0
                or not np.array_equal(np.asarray(loaded[c][1]["platform_state"]), p0)):
            raise EvaluationError("polarimetric", "set mismatch")
    vc = vcs[ref]
    md = loaded[ref][0]
    x, y, z = _grid_axes(md)
    ps = pol_set.platform_state
    pos = np.asarray(ps.pos_m)
    vel = np.asarray(ps.vel_mps)
    pc = pos[len(pos) // 2]
    f_c = vc["radar.f_c_hz"]
    d = vc.derived
    rho_g, rho_a = d.ground_res_unit_m, d.az_res_unit_m
    dx, dy = float(x[1] - x[0]), float(y[1] - y[0])
    step = (max(1, math.ceil(rho_g / dy - 1e-9)), max(1, math.ceil(rho_a / dx - 1e-9)))
    slc = {c: np.asarray(loaded[c][1]["slc"]) for c in chans}
    sig0 = {c: 10.0 ** (np.asarray(loaded[c][1]["sigma0_db"], np.float64) / 10.0)
            for c in chans if "sigma0_db" in loaded[c][1]}
    want = set(pol_spec.get("metrics", ()))
    skipped: list = []
    result = {"channels": chans, "regions": {}, "targets": {}, "noise_region": None, "skipped": skipped}

    def need(metric, *chs, target=None):
        for ch in chs:
            if isinstance(ch, tuple):
                if not any(c in slc for c in ch):
                    skipped.append({"target": target, "metric": metric, "reason": f"channel {'/'.join(ch)} missing"})
                    return False
            elif ch not in slc:
                skipped.append({"target": target, "metric": metric, "reason": f"channel {ch} missing"})
                return False
        return True

    for rid in pol_spec.get("regions", ()):
        t = target_spec(vc, rid)
        if t.get("kind") == "volume":                   # P1-5 (UF-08-30 revision): canopy region
            _volume_region(t, rid, want, chans, slc, sig0, pos, pc, x, y, z, (rho_g, rho_a), step, f_c, pol_spec,
                           need, result, skipped)
            continue
        if t.get("scattering") is None:
            skipped.append({"target": rid, "metric": "region", "reason": "not a scattering face"})
            continue
        mask, h = project_face(face_polygon3(t), pos, x, y, z, (rho_g, rho_a), pol_spec.get("inset_res", 3.0))
        cells = _cell_mask(mask, step)
        n = int(np.count_nonzero(cells))
        reg: dict = {"n_cells": n}
        result["regions"][rid] = reg
        if n < MIN_CELLS:
            skipped.append({"target": rid, "metric": "region", "reason": f"insufficient independent cells: "
                                                                         f"{n} < {MIN_CELLS}"})
            continue
        q = face_points(cells, h, x, y, z, pos)
        pr = predict_cells(t, q, pc, f_c)
        ok = np.isfinite(pr["sigma0"]["vv"])
        pred = {k: float(np.mean(v[ok])) for k, v in pr["sigma0"].items()}
        reg["prediction_source"] = pr["eps_source"]
        if "channel_ratio" in want:
            meas = {c: float(np.mean(sig0[c][cells])) for c in chans if c in sig0}
            reg["sigma0_db"] = {c: _db(v) for c, v in meas.items()}
            reg["predicted_sigma0_db"] = {c: _db(pred[_ELEM[c]]) for c in chans}
            ratios, pratios = {}, {}
            for a, b in (("HH", "VV"), ("HV", "VV"), ("VH", "VV"), ("HV", "HH")):
                if a in meas and b in meas and meas[b] > 0:
                    ratios[f"{a}/{b}"] = _db(meas[a] / meas[b])
                    pratios[f"{a}/{b}"] = _db(pred[_ELEM[a]] / pred[_ELEM[b]]) if pred[_ELEM[b]] > 0 else None
            reg["ratio_db"], reg["predicted_ratio_db"] = ratios, pratios
        if "copol_coherence" in want and need("copol_coherence", "HH", "VV", target=rid):
            est = coherence(slc["HH"], slc["VV"], cells, (1, 1))
            loc = pr["sigma0"]
            reg["copol_coherence"] = {"abs_gamma": est.abs_gamma, "phase_rad": est.mean_phase_rad,
                                      "n_cells": est.n_cells}
            from .surface_ref import reference_surface_backscatter
            eps, _ = reference_eps(t["material"], f_c)
            th = np.arccos(np.clip((pc - q) @ pr["normal"] / np.linalg.norm(pc - q, axis=1), -1, 1))
            rho = reference_surface_backscatter(scattering_spec(t), eps, 2 * math.pi * f_c / 299_792_458.0,
                                                th[th < math.pi / 2])["rho"]
            reg["predicted_copol"] = {"abs_rho": float(np.mean(np.abs(rho))),
                                      "phase_rad": float(np.angle(np.mean(rho))), "flat": pr["flat"]}
            del loc
        if "cross_coherence" in want and need("cross_coherence", "HH", ("HV", "VH"), target=rid):
            xc = "HV" if "HV" in slc else "VH"
            est = coherence(slc["HH"], slc[xc], cells, (1, 1))
            reg["cross_coherence"] = {"channel": xc, "abs_gamma": est.abs_gamma, "n_cells": est.n_cells}
        if "orientation" in want and need("orientation", "HH", "VV", ("HV", "VH"), target=rid):
            hv = (slc["HV"] + slc["VH"]) / 2 if "HV" in slc and "VH" in slc else slc["HV" if "HV" in slc else "VH"]
            if not np.isfinite(pr["theta_or"]).any():
                skipped.append({"target": rid, "metric": "orientation", "reason": "vertical face"})
            else:
                th_hat, used = orientation_estimator(slc["HH"][cells], hv[cells], slc["VV"][cells])
                if math.isnan(th_hat):
                    skipped.append({"target": rid, "metric": "orientation",
                                    "reason": "degenerate circular correlation"})
                else:
                    tp = fold_quarter(pr["theta_or"][np.isfinite(pr["theta_or"])])
                    reg["orientation"] = {"theta_or_deg": math.degrees(th_hat),
                                          "predicted_theta_or_deg": math.degrees(float(np.mean(tp))),
                                          "n_cells": used,
                                          "slopes_deg": {k: math.degrees(float(np.nanmean(v)))
                                                         for k, v in pr["slopes"].items()}}
        if "pauli" in want and need("pauli", "HH", "VV", target=rid):
            hv = slc.get("HV", slc.get("VH", np.zeros_like(slc["HH"])))
            odd, even, cross = pauli_components(slc["HH"][cells], hv[cells], slc["VV"][cells])
            reg["pauli"] = {"odd": float(np.mean(odd)), "even": float(np.mean(even)), "cross": float(np.mean(cross))}

    units = (d.ground_res_unit_m, d.az_res_unit_m)
    # P1-1: smooth mesh targets given as {target, shape, position_m}; read like canonical targets (P1-A15 matrices)
    mesh_targets = {t["target"]: {"kind": "canonical", "shape": t["shape"], "position_m": t["position_m"]}
                    for t in pol_spec.get("mesh_targets", ())}
    for tid in list(pol_spec.get("targets", ())) + list(mesh_targets):
        t = mesh_targets[tid] if tid in mesh_targets else target_spec(vc, tid)
        try:
            vals = _peak_values(slc, x, y, t["position_m"], units)
        except EvaluationError as e:
            skipped.append({"target": tid, "metric": "target", "reason": e.detail})
            continue
        S = _theory_matrix(t)
        th = {"HH": S[0, 0], "HV": S[0, 1], "VH": S[1, 0], "VV": S[1, 1]}
        ent: dict = {"peak": {c: [v.real, v.imag] for c, v in vals.items()}}
        ref_ch = "HH" if "HH" in vals else chans[0]
        ratios, zero = {}, {}
        for c, v in vals.items():
            p = abs(v) ** 2
            zero[c] = p == 0.0
            ratios[c] = None if (p == 0.0 or abs(vals[ref_ch]) == 0.0) else 10 * math.log10(p / abs(vals[ref_ch]) ** 2)
        ent["reference_channel"] = ref_ch
        ent["ratio_db"] = ratios
        ent["zero_peak"] = zero
        ent["predicted_ratio_db"] = {c: (None if abs(th[c]) == 0 or abs(th[ref_ch]) == 0
                                         else 10 * math.log10(abs(th[c]) ** 2 / abs(th[ref_ch]) ** 2)) for c in vals}
        if "HH" in vals and "VV" in vals:
            ent["copol_phase_deg"] = math.degrees(math.atan2((vals["HH"] * np.conj(vals["VV"])).imag,
                                                             (vals["HH"] * np.conj(vals["VV"])).real))
            pv = th["HH"] * np.conj(th["VV"])
            ent["predicted_copol_phase_deg"] = None if pv == 0 else math.degrees(math.atan2(pv.imag, pv.real))
            hv = vals.get("HV", vals.get("VH", 0j))
            odd, even, cross = pauli_components([vals["HH"]], [hv], [vals["VV"]])
            ent["pauli"] = {"odd": float(odd[0]), "even": float(even[0]), "cross": float(cross[0])}
        ent["phase_deg_vs_reference"] = {c: (None if zero[c] or zero[ref_ch] else
                                             math.degrees(np.angle(vals[c] * np.conj(vals[ref_ch])))) for c in vals}
        result["targets"][tid] = ent

    if "double_bounce" in want:                                  # P1-1 (REQ-034)
        from .raytracing_eval import polarimetric_double_bounce
        result["double_bounce"], sk = polarimetric_double_bounce(loaded, vcs, pol_set.scatterers, pos,
                                                                 np.asarray(ps.vel_mps), (x, y, z))
        skipped.extend(sk)
    nr = pol_spec.get("noise_region")
    if nr is not None and need("noise_region", "HV", "VH"):
        (x0, x1), (y0, y1) = nr
        yy, xx = np.meshgrid(y, x, indexing="ij")
        m = (xx >= x0) & (xx <= x1) & (yy >= y0) & (yy <= y1)
        cells = _cell_mask(m, step)
        try:
            est = coherence(slc["HV"], slc["VH"], cells, (1, 1))
            result["noise_region"] = {"abs_gamma": est.abs_gamma, "n_cells": est.n_cells}
        except EvaluationError as e:
            skipped.append({"metric": "noise_region", "reason": e.detail})
    out_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
    return path
