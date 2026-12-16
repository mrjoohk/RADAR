"""UF-08-32 measure_shadow, UF-08-35 measure_line, UF-08-37 evaluate_block_update and the P1-1 part of
UF-08-12 / UF-08-30 (REQ-032 ~ REQ-036). Uses products and IF-03 scatterers only (no radarsim.raytracing)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from ..errors import EvaluationError
from .metrics import Skipped
from .pol_eval import reference_eps, scattering_spec
from .raytracing_pred import SPEED_OF_LIGHT, predict_double_bounce, predict_mesh_rcs, shadow_interval

ALIGN_COS = math.cos(math.radians(1.0))
EDGE_SEARCH_M = 5.0
EDGE_DROP_DB = 6.0               # shadow edge: this far below the bright ground or layover beside it (Q-37)
TRIHEDRAL_AXIS_DEG = 5.0
DIFF_LIMIT_DB = -30.0
SHIFT_LIMIT_CELLS = 0.1


def _lin(db):
    return 10.0 ** (np.asarray(db, np.float64) / 10.0)


def _db(v):
    return None if v is None or not v > 0 else 10.0 * math.log10(v)


def _edge(y: np.ndarray, p_db: np.ndarray, level_db: float, start: float, step: int, at: float) -> float | None:
    """First coordinate outward from `start` (step +1 or -1) where the profile rises above level_db; None when there is
    none within EDGE_SEARCH_M of the predicted edge `at`."""
    i = int(np.argmin(np.abs(y - start)))
    while 0 <= i + step < len(y):
        j = i + step
        if p_db[i] < level_db <= p_db[j]:
            yc = float(y[i] + (y[j] - y[i]) * (level_db - p_db[i]) / (p_db[j] - p_db[i]))
            return yc if abs(yc - at) <= EDGE_SEARCH_M else None
        i = j
    return None


# ------------------------------------------------------------------ UF-08-32
def measure_shadow(beta0_db, x, y, x_span, dark_m, layover_m, ground_res_m: float, reference_beta0_db=None,
                   ground_span=None, busy=()) -> dict:
    """Edges, depth and outside change of a box shadow in the ground-range profile (y increases towards the radar).

    Each edge is where the profile, followed outward from the middle of the shadow, first rises to EDGE_DROP_DB below the
    mean of the bright area beside it: the outside ground for the far edge, the layover for the near edge.
    busy: other y-intervals (shadow or layover of other buildings) left out of the outside ground.
    Raises Skipped when the profile has no usable shadow."""
    xc, half = 0.5 * (x_span[0] + x_span[1]), 0.3 * (x_span[1] - x_span[0])
    cols = np.abs(x - xc) <= half
    if not np.any(cols):
        raise Skipped("building outside the grid")
    prof = _lin(beta0_db)[:, cols].mean(axis=1)
    g4, g2 = 4.0 * ground_res_m, 2.0 * ground_res_m
    lo, hi = dark_m
    outside = (y < lo - g4) | (y > layover_m[1] + g4)
    if ground_span is not None:
        outside &= (y > ground_span[0] + g4) & (y < ground_span[1] - g4)
    for a, b in busy:
        outside &= (y < a - g4) | (y > b + g4)
    inner = (y >= lo + g2) & (y <= hi - g2)
    if hi - lo <= g4 or not np.any(inner):
        raise Skipped("shadow too short")
    if not np.any(outside):
        raise Skipped("no ground outside")
    bright, dark = float(prof[outside].mean()), float(prof[inner].mean())
    p_db = 10.0 * np.log10(np.maximum(prof, 1e-30))
    far = _edge(y, p_db, _db(bright) - EDGE_DROP_DB, 0.5 * (lo + hi), -1, lo)
    lay = (y >= layover_m[0] + g2) & (y <= layover_m[1] - g2)
    near = _edge(y, p_db, _db(float(prof[lay].mean())) - EDGE_DROP_DB, 0.5 * (lo + hi), 1, hi) if np.any(lay) else None
    if far is None and near is None:
        raise Skipped("no shadow edge")
    out = {"measured_dark_m": [far, near], "depth_db": _db(bright) - _db(max(dark, 1e-30)), "outside_delta_db": None}
    if reference_beta0_db is not None:
        ref = _lin(reference_beta0_db)[:, cols].mean(axis=1)
        out["outside_delta_db"] = _db(bright) - _db(float(ref[outside].mean()))
    return out


# ------------------------------------------------------------------ UF-08-35
def measure_line(sigma0_db, x, y, line_m: float, x_span, ground_res_m: float, az_res_m: float) -> dict:
    """Position, -6 dB length and integrated energy (m^2) of a double-bounce line; line_pixels is its region."""
    s = _lin(sigma0_db)
    dx, dy = float(x[1] - x[0]), float(y[1] - y[0])
    xc, L = 0.5 * (x_span[0] + x_span[1]), x_span[1] - x_span[0]
    rows = np.abs(y - line_m) <= 2.0 * ground_res_m
    cols = np.abs(x - xc) <= L / 2 + 2.0 * az_res_m
    if line_m - 3.0 * ground_res_m < y[0] or line_m + 3.0 * ground_res_m > y[-1] or not np.any(cols):
        raise Skipped("line outside grid")
    prof = s[:, np.abs(x - xc) <= 0.3 * L].mean(axis=1)
    near = np.flatnonzero(np.abs(y - line_m) <= 3.0 * ground_res_m)
    i = int(near[np.argmax(prof[near])])
    if i in (near[0], near[-1]):
        raise Skipped("no line peak")
    a, b, c = (10.0 * math.log10(max(prof[j], 1e-30)) for j in (i - 1, i, i + 1))
    peak = y[i] + (0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c != 0 else 0.0) * dy
    az = s[rows].sum(axis=0)
    w = max(1, int(round(3.0 * az_res_m / dx)))
    az = np.convolve(az, np.ones(w) / w, mode="same")
    on = az >= 0.25 * az[np.abs(x - xc) <= 0.3 * L].mean()
    edges = np.flatnonzero(np.diff(np.concatenate([[0], on.astype(int), [0]])))
    runs = [(int(p), int(q)) for p, q in zip(edges[::2], edges[1::2])]
    length = max((q - p for p, q in runs), default=0) * dx
    mask = np.zeros(s.shape, bool)
    mask[np.ix_(rows, cols)] = True
    return {"measured_line_m": float(peak), "length_m": float(length), "energy_m2": float(s[mask].sum() * dx * dy),
            "line_pixels": mask}


# ------------------------------------------------------------------ scene description shared by the metrics
def _ground_axis(pos, vel):
    """(towards-radar ground unit vector, along-track unit vector) at the aperture centre."""
    a = np.mean(np.asarray(vel)[:, :2], axis=0)
    return a / np.linalg.norm(a)


def building_geometry(vc, pos, vel) -> list:
    """[{id, x_span, y_front, y_back, height, base_z, wall (face id of the front wall)}] of the box buildings whose walls
    are aligned with the image axes (range along +y, azimuth along x); others carry "reason"."""
    out = []
    a = _ground_axis(pos, vel)
    centre = np.asarray(pos)[len(pos) // 2]
    from ..config.geo import scene_targets
    for t in scene_targets(vc):                        # P1-4: geo buildings are box buildings too
        if t["kind"] != "building":
            continue
        fp = np.asarray(t["footprint_m"], float)
        e = np.roll(fp, -1, axis=0) - fp
        rec = {"id": t["id"], "height": t["height_m"], "base_z": t["base_z_m"], "target": t}
        unit = e / np.linalg.norm(e, axis=1, keepdims=True)
        aligned = np.maximum(np.abs(unit[:, 0]), np.abs(unit[:, 1])) >= ALIGN_COS
        toward = centre[:2] - fp.mean(axis=0)
        if len(fp) != 4 or not np.all(aligned) or abs(a[0]) < ALIGN_COS or toward[1] <= abs(toward[0]):
            rec["reason"] = "prediction premise: not a box aligned with the image axes"
            out.append(rec)
            continue
        normal = np.column_stack([e[:, 1], -e[:, 0]])
        i = int(np.argmax(normal[:, 1] / np.linalg.norm(normal, axis=1)))
        rec.update({"x_span": (float(fp[:, 0].min()), float(fp[:, 0].max())), "y_front": float(fp[:, 1].max()),
                    "y_back": float(fp[:, 1].min()), "wall": f"{t['id']}:wall:{i}", "wall_surface": t["walls"][i]})
        out.append(rec)
    return out


def _ground_target(vc, b):
    """The flat surface target under a building (same height as its base), or None."""
    for t in vc["scene.targets"]:
        if t["kind"] == "surface" and len(t["polygon_m"][0]) == 2 and abs(t.get("z_m", 0.0) - b["base_z"]) <= 1e-6:
            p = np.asarray(t["polygon_m"], float)
            if p[:, 0].min() <= b["x_span"][0] and p[:, 0].max() >= b["x_span"][1] and p[:, 1].min() <= b["y_back"] \
                    and p[:, 1].max() >= b["y_front"]:
                return t, p
    return None


def _incidence_at(pos, q):
    d = np.asarray(pos)[len(pos) // 2] - q
    return math.acos(d[2] / np.linalg.norm(d))


def _surface_part(sc, rec_id, spec, f_c, polygon=None):
    """Prediction inputs of one face: model, permittivity and its sub-scatterers."""
    rec = next((r for t in sc.targets for r in ((t,) + tuple(t.faces or ())) if r.id == rec_id), None)
    if rec is None:
        pts, sig = np.zeros((0, 3)), np.zeros(0)
    else:
        pts, sig = np.asarray(sc.pos_m[rec.index]), np.asarray(sc.sigma_m2[rec.index])
    scat = scattering_spec(spec) if spec.get("scattering") is not None else None
    eps = reference_eps(spec["material"], f_c)[0] if spec.get("material") is not None else None
    return {"scattering": scat, "eps": eps, "points": pts, "sigma_m2": sig, "polygon": polygon}


def _az_window(vc) -> dict:
    return {"kind": vc["processing.az_window.kind"], "nbar": vc["processing.az_window.nbar"],
            "sll_db": vc["processing.az_window.sll_db"],
            "antenna_wavelengths": vc["radar.antenna_length_m"] / vc.derived.wavelength_m}


def double_bounce_prediction(b, vc, md, sc, pos) -> dict:
    g = _ground_target(vc, b)
    if g is None:
        raise Skipped("prediction premise: no flat ground at the building base")
    f_c = vc["radar.f_c_hz"]
    k = 2.0 * math.pi * f_c / SPEED_OF_LIGHT
    d = vc.derived
    x0, x1 = b["x_span"]
    base = np.array([0.5 * (x0 + x1), b["y_front"], b["base_z"]])
    L = x1 - x0

    def region(img):
        return (np.abs(img[:, 1] - b["y_front"]) <= 2.0 * d.ground_res_unit_m) \
            & (np.abs(img[:, 0] - base[0]) <= L / 2 + 2.0 * d.az_res_unit_m)

    rt = md["raytracing"]
    centers = np.asarray(pos)[rt["block_center_pulses"]] if rt["update"] == "block" else None
    ground = _surface_part(sc, g[0]["id"], g[0], f_c, g[1])
    wall = _surface_part(sc, b["wall"], b["wall_surface"], f_c)
    for part in (ground, wall):
        if part["scattering"] is not None and part["scattering"].model != "spm":
            raise Skipped(f"prediction premise: no bistatic prediction for a {part['scattering'].model} face")
    others = []
    rec = next((r for r in sc.targets if r.id == b["id"]), None)
    surfaces = {f"{b['id']}:wall:{i}": s for i, s in enumerate(b["target"]["walls"])}
    surfaces[f"{b['id']}:roof"] = b["target"]["roof"]
    for f in (rec.faces if rec is not None and rec.faces else ()):
        if f.id != b["wall"]:
            others.append({**_surface_part(sc, f.id, surfaces[f.id], f_c), "normal": f.normal})
    pr = predict_double_bounce({"length_m": L, "height_m": b["height"], "base": base, "azimuth": [1.0, 0.0, 0.0],
                                "outward": [0.0, 1.0, 0.0]}, ground, wall,
                               {"center": np.asarray(pos)[len(pos) // 2], "k": k, "psi_rad": d.processed_aperture_rad,
                                "az_window": _az_window(vc), "line_region": region},
                               vc["radar.polarization"] if vc.get("radar.polarization") else "HH", centers,
                               rt["max_order"], others)
    pr["keys"] = {"ground_wall": f"{g[0]['id']}→{b['wall']}", "wall_ground": f"{b['wall']}→{g[0]['id']}"}
    return pr


def _overlap(a, b) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def raytracing_metrics(want: set, md: dict, arr: dict, scatterers, platform_state, vc, eval_spec: dict, grid: tuple,
                       metrics: dict) -> None:
    """UF-08-12 P1-1: shadow, double_bounce and mesh_rcs entries of metrics.json."""
    x, y, _z = grid
    skip = metrics["skipped"]
    if "raytracing" not in md:
        skip.extend({"metric": m, "reason": "no raytracing"} for m in sorted(want))
        return
    pos, vel = np.asarray(platform_state.pos_m), np.asarray(platform_state.vel_mps)
    d = vc.derived
    gr, az = d.ground_res_unit_m, d.az_res_unit_m
    builds = building_geometry(vc, pos, vel)
    for b in builds:
        if "reason" not in b:
            b.update(shadow_interval(b["y_front"], b["y_back"], b["height"],
                                     _incidence_at(pos, np.array([0.5 * sum(b["x_span"]), b["y_front"], b["base_z"]]))))
    ok = [b for b in builds if "reason" not in b]

    def busy_of(b):
        return [(o["dark_m"][0], o["layover_m"][1]) for o in ok if o is not b and _overlap(o["x_span"], b["x_span"])]

    if "shadow" in want:
        metrics["shadow"] = []
        for b in builds:
            try:
                if "reason" in b:
                    raise Skipped(b["reason"])
                g = _ground_target(vc, b)
                if g is None:
                    raise Skipped("prediction premise: no flat ground at the building base")
                if "beta0_db" not in arr:
                    raise Skipped("beta0_db product required")
                busy = busy_of(b)
                lo, hi = b["dark_m"]
                if any(_overlap((lo - EDGE_SEARCH_M, lo + EDGE_SEARCH_M), o) for o in busy):
                    raise Skipped("far edge overlaps the shadow or layover of another building")
                m = measure_shadow(arr["beta0_db"], x, y, b["x_span"], b["dark_m"], b["layover_m"], gr,
                                   eval_spec.get("reference_beta0_db"),
                                   (float(g[1][:, 1].min()), float(g[1][:, 1].max())), busy)
                rec = {"target": b["id"], "predicted_dark_m": list(b["dark_m"]), **m}
                if any(_overlap((hi - EDGE_SEARCH_M, hi + EDGE_SEARCH_M), o) for o in busy):
                    rec["measured_dark_m"][1] = None
                    rec["near_edge"] = "overlaps another building"
                metrics["shadow"].append(rec)
            except Skipped as s:
                skip.append({"target": b["id"], "metric": "shadow", "reason": s.reason})
    if "double_bounce" in want:
        metrics["double_bounce"] = []
        for b in builds:
            try:
                if "reason" in b:
                    raise Skipped(b["reason"])
                if "sigma0_db" not in arr:
                    raise Skipped("sigma0_db product required")
                yf = b["y_front"]
                if any(_overlap((yf - 3 * gr, yf + 3 * gr), o) for o in busy_of(b)):
                    raise Skipped("line overlaps the shadow or layover of another building")
                pr = double_bounce_prediction(b, vc, md, scatterers, pos)
                m = measure_line(arr["sigma0_db"], x, y, yf, b["x_span"], gr, az)
                fam = None if pr["families"] is None else {
                    pr["keys"][q]: {"predicted_sum_abs2_m2": v, "sum_abs2_m2":
                                    md["raytracing"]["families"].get(pr["keys"][q], {}).get("sum_abs2_m2", 0.0)}
                    for q, v in pr["families"].items()}
                metrics["double_bounce"].append({
                    "target": b["id"], "predicted_line_m": yf, "measured_line_m": m["measured_line_m"],
                    "length_m": m["length_m"], "energy_dbsm": _db(m["energy_m2"]),
                    "predicted_energy_dbsm": {q: _db(v) for q, v in pr["energy_m2"].items()}, "families": fam,
                    "noise_enabled": bool(md["noise"]["enabled"])})
            except Skipped as s:
                skip.append({"target": b["id"], "metric": "double_bounce", "reason": s.reason})
    if "mesh_rcs" in want:
        metrics["mesh_rcs"] = []
        for t in eval_spec.get("mesh_targets", []):
            try:
                metrics["mesh_rcs"].append(_mesh_rcs(t, arr, vc, x, y, pos))
            except Skipped as s:
                skip.append({"target": t["target"], "metric": "mesh_rcs", "reason": s.reason})


def mesh_target_off_axis_deg(target_id: str, vc, pos) -> float | None:
    """Angle between the symmetry axis (unit sum of the face normals) of an inline or file mesh target and the line of
    sight at the aperture centre; None for other targets."""
    src = vc.derived.meshes.get(target_id)
    if src is None:
        return None
    v = src.vertices_m[src.triangles]
    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    axis = (n / np.linalg.norm(n, axis=1, keepdims=True)).sum(axis=0)
    los = np.asarray(pos)[len(pos) // 2] - src.vertices_m.mean(axis=0)
    c = axis @ los / (np.linalg.norm(axis) * np.linalg.norm(los))
    return math.degrees(math.acos(max(-1.0, min(1.0, float(c)))))


def _mesh_rcs(t: dict, arr, vc, x, y, pos) -> dict:
    from .metrics import extract_point_chip, point_rcs_integral
    if "sigma0_db" not in arr:
        raise Skipped("sigma0_db product required")
    if t["shape"] == "trihedral" and (mesh_target_off_axis_deg(t["target"], vc, pos) or 0.0) > TRIHEDRAL_AXIS_DEG:
        raise Skipped("trihedral not facing radar")
    d = vc.derived
    eps = "pec" if t.get("material") is None else reference_eps(t["material"], vc["radar.f_c_hz"])[0]
    pr = predict_mesh_rcs(t["shape"], t["dims_m"], d.wavelength_m, d.processed_aperture_rad, _az_window(vc), eps)
    units = (d.ground_res_unit_m, d.az_res_unit_m)
    _chip, _axes, raw, (r0, c0) = extract_point_chip(arr["slc"], x, y, np.asarray(t["position_m"], float), units, 8,
                                                     t["target"])
    h, w = raw.shape
    sig = _lin(arr["sigma0_db"])[r0:r0 + h, c0:c0 + w]
    rcs = point_rcs_integral(sig, 0.0, float((x[1] - x[0]) * (y[1] - y[0])))
    return {"target": t["target"], "shape": t["shape"], "rcs_dbsm": rcs, "predicted_dbsm": _db(pr["rcs_m2"]),
            "pattern_loss_db": pr["pattern_loss_db"]}


# ------------------------------------------------------------------ UF-08-30 (P1-1 part)
def polarimetric_double_bounce(loaded: dict, vcs: dict, scatterers: dict, pos, vel, grid) -> tuple[list, list]:
    """(entries, skipped): HH/VV energy ratio and energy-weighted co-pol phase of every double-bounce line."""
    x, y, _z = grid
    if not {"HH", "VV"} <= set(loaded):
        return [], [{"metric": "double_bounce", "reason": "needs HH and VV"}]
    out, skip = [], []
    vc = vcs["HH"]
    d = vc.derived
    for b in building_geometry(vc, pos, vel):
        try:
            if "reason" in b:
                raise Skipped(b["reason"])
            md, arr = loaded["HH"]
            if "raytracing" not in md:
                raise Skipped("no raytracing")
            pr = double_bounce_prediction(b, vc, md, scatterers["HH"], pos)
            m = measure_line(arr["sigma0_db"], x, y, b["y_front"], b["x_span"], d.ground_res_unit_m, d.az_res_unit_m)
            hh, vv = (np.asarray(loaded[c][1]["slc"])[m["line_pixels"]].astype(np.complex128) for c in ("HH", "VV"))
            out.append({"target": b["id"],
                        "hh_vv_db": _db(float(np.sum(np.abs(hh) ** 2) / np.sum(np.abs(vv) ** 2))),
                        "predicted_hh_vv_db": pr["hh_vv_db"],
                        "phase_hhvv_deg": float(np.degrees(np.angle(np.sum(hh * np.conj(vv))))),
                        "predicted_phase_hhvv_deg": pr["phase_hhvv_deg"]})
        except Skipped as s:
            skip.append({"target": b["id"], "metric": "double_bounce", "reason": s.reason})
    return out, skip


# ------------------------------------------------------------------ UF-08-37
def evaluate_block_update(pulse_bundle, block_bundles: dict, validated_configs: dict, block_spec: dict, output_dir) -> Path:
    """block_error.json: block runs against the pulse-update run of the same scene (REQ-035).

    Args:
        pulse_bundle: ProductBundle of the update = "pulse" run.
        block_bundles: {block_deg: ProductBundle}.
        validated_configs: {"pulse": ValidatedConfig, block_deg: ValidatedConfig, ...}.
        block_spec: {default_block_deg, stage_s {block_deg: s}, pulse_stage_s, platform_state, shadow_bundles (optional:
            {"pulse": bundle, block_deg: bundle} of the same scene at max_order 1, from which the shadow edges are read
            instead, because the sidelobes of the double-bounce line can cover the shadow)}.
    """
    from .evaluate import _grid_axes, load_bundle
    md_p, arr_p = load_bundle(pulse_bundle)
    x, y, _z = _grid_axes(md_p)
    ref = np.asarray(arr_p["slc"]).astype(np.complex128)
    e_ref = float(np.sum(np.abs(ref) ** 2))
    if e_ref == 0.0:
        raise EvaluationError("block_update", "empty reference")
    vc = validated_configs["pulse"]
    d = vc.derived
    pos, vel = (np.asarray(getattr(block_spec["platform_state"], q)) for q in ("pos_m", "vel_mps"))
    builds = [b for b in building_geometry(vc, pos, vel) if "reason" not in b]
    for b in builds:
        b.update(shadow_interval(b["y_front"], b["y_back"], b["height"],
                                 _incidence_at(pos, np.array([0.5 * sum(b["x_span"]), b["y_front"], b["base_z"]]))))

    def positions(arr):
        out = []
        for b in builds:
            rec = {"edges": [None, None], "line": None}
            try:
                rec["edges"] = measure_shadow(arr["beta0_db"], x, y, b["x_span"], b["dark_m"], b["layover_m"],
                                              d.ground_res_unit_m)["measured_dark_m"]
            except (Skipped, KeyError):
                pass
            try:
                rec["line"] = measure_line(arr["sigma0_db"], x, y, b["y_front"], b["x_span"], d.ground_res_unit_m,
                                           d.az_res_unit_m)["measured_line_m"]
            except (Skipped, KeyError):
                pass
            out.append(rec)
        return out

    def difference_db(arr, reference):
        e = float(np.sum(np.abs(np.asarray(arr["slc"]).astype(np.complex128) - reference) ** 2))
        return 10.0 * math.log10(e / float(np.sum(np.abs(reference) ** 2))) if e > 0 else -400.0

    p0 = positions(arr_p)
    dark = block_spec.get("shadow_bundles")
    arr_d = load_bundle(dark["pulse"])[1] if dark else None
    d0 = positions(arr_d) if dark else None

    def shift(pairs):
        v = [abs(a - b) / d.ground_res_unit_m for a, b in pairs if a is not None and b is not None]
        return max(v) if v else None

    def passes(c):
        return c["diff_energy_db"] <= DIFF_LIMIT_DB and all(
            c[q] is None or c[q] <= SHIFT_LIMIT_CELLS for q in ("shadow_edge_shift_cells", "line_shift_cells"))

    cands = []
    for deg in sorted(block_bundles, reverse=True):
        md, arr = load_bundle(block_bundles[deg])
        if md["imaging"]["grid"] != md_p["imaging"]["grid"]:
            raise EvaluationError("block_update", "grid mismatch")
        if validated_configs[deg]["scene.targets"] != vc["scene.targets"]:
            raise EvaluationError("block_update", "scene mismatch")
        q = positions(arr)
        arr_s = load_bundle(dark[deg])[1] if dark else None
        edges, edges0 = (positions(arr_s), d0) if dark else (q, p0)
        cands.append({"block_deg": float(deg), "diff_energy_db": difference_db(arr, ref),
                      "max_order_1_diff_energy_db": difference_db(arr_s, np.asarray(arr_d["slc"]).astype(np.complex128))
                      if dark else None,
                      "shadow_edge_shift_cells": shift([(a, b) for u, v in zip(edges, edges0)
                                                        for a, b in zip(u["edges"], v["edges"])]),
                      "line_shift_cells": shift([(u["line"], v["line"]) for u, v in zip(q, p0)]),
                      "n_blocks": md["raytracing"]["n_blocks"],
                      "scene_stage_s": block_spec.get("stage_s", {}).get(deg)})
    default = float(block_spec["default_block_deg"])
    by = {c["block_deg"]: c for c in cands}
    if default not in by:
        raise EvaluationError("block_update", f"no run with the default block {default}")
    larger = sorted(v for v in by if v > default)
    out = {"candidates": cands, "pulse_scene_stage_s": block_spec.get("pulse_stage_s"), "default_block_deg": default,
           "default_passes": passes(by[default]), "next_larger_violates": (not passes(by[larger[0]])) if larger else None,
           "limits": {"diff_energy_db": DIFF_LIMIT_DB, "shift_cells": SHIFT_LIMIT_CELLS}}
    p = Path(output_dir)
    p.mkdir(parents=True, exist_ok=True)
    path = p / "block_error.json"
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return path
