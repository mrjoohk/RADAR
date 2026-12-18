"""IF-03 — scene and target construction.

UF-03-01 canonical_rcs           UF-03-02 point_targets_to_scatterers  UF-03-03 sample_surface
UF-03-04 build_aspect_patterns   UF-03-05 assemble_scatterers (entry point), build_scene (wrapper)
P1-3 (2026-12-05): UF-03-06 .. UF-03-11 live in scene_structure; build_scene calls them per target in the
fixed order face frame -> density rule -> sample -> texture -> microstructure, then the epoch displacement.
"""
from __future__ import annotations

import dataclasses
import math
import time
from dataclasses import dataclass

import numpy as np

from .constants import C0
from .errors import RunLog, SceneError
from .trace import set_flag, traced
from .types import Scatterers, TargetRecord, ValidatedConfig, _ro

MAX_SUB_SCATTERERS = 10_000_000


# ------------------------------------------------------------------ UF-03-01
def canonical_rcs(kind: str, dims_m, f_c_hz: float, target_id: str | None = None) -> float:
    """Peak (specular) optical-region RCS of canonical shapes [m^2]."""
    lam = C0 / f_c_hz
    expected = {"plate": 2, "dihedral": 2, "trihedral": 1, "sphere": 1}
    if kind not in expected:
        raise SceneError("unknown canonical kind", target_id)
    dims = tuple(float(d) for d in dims_m)
    if len(dims) != expected[kind] or not all(math.isfinite(d) and d > 0 for d in dims):
        raise SceneError("invalid dims", target_id)
    if min(dims) < 10.0 * lam:
        raise SceneError("below optical region: min_dim < 10λ", target_id)
    if kind == "plate":
        a, b = dims
        return 4.0 * math.pi * (a * b) ** 2 / lam ** 2
    if kind == "dihedral":
        a, b = dims
        return 8.0 * math.pi * a * a * b * b / lam ** 2
    if kind == "trihedral":
        (a,) = dims
        return 4.0 * math.pi * a ** 4 / (3.0 * lam ** 2)
    (r,) = dims
    return math.pi * r * r


# ------------------------------------------------------------------ UF-03-02
def point_targets_to_scatterers(target_specs: list, f_c_hz: float | None = None) -> Scatterers:
    pos, sig, recs, refs = [], [], [], []
    seen = set()
    for i, t in enumerate(target_specs):
        tid = str(t.get("id", f"target{i}"))
        if tid in seen:
            raise SceneError("duplicate target id", tid)
        seen.add(tid)
        p = np.asarray(t["position_m"], dtype=np.float64)
        if p.shape != (3,) or not np.all(np.isfinite(p)):
            raise SceneError("non-finite position", tid)
        if t["kind"] == "point":
            s = float(t["sigma_m2"])
        elif t["kind"] == "canonical":
            if f_c_hz is None:
                raise SceneError("canonical target needs f_c", tid)
            s = canonical_rcs(t["shape"], t["dims_m"], f_c_hz, tid)
        else:
            raise SceneError(f"kind {t['kind']} is not a point target", tid)
        if not math.isfinite(s) or s < 0:
            raise SceneError("sigma must be >= 0", tid)
        recs.append(TargetRecord(tid, t["kind"], slice(i, i + 1), p.copy(), sigma_m2=s,
                                 pattern=t.get("pattern")))
        refs.append(t.get("pattern"))
        pos.append(p)
        sig.append(s)
    n = len(pos)
    return Scatterers(np.asarray(pos, dtype=np.float64).reshape(n, 3), np.asarray(sig, dtype=np.float64),
                      np.zeros(n), np.full(n, -1, np.int32), (), tuple(recs), tuple(refs))


# ------------------------------------------------------------------ UF-03-03
def _signed_area(poly: np.ndarray) -> float:
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def _segments_intersect(p1, p2, p3, p4) -> bool:
    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2 = orient(p3, p4, p1), orient(p3, p4, p2)
    d3, d4 = orient(p1, p2, p3), orient(p1, p2, p4)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def _is_simple(poly: np.ndarray) -> bool:
    n = len(poly)
    for i in range(n):
        a1, a2 = poly[i], poly[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i or (j + 1) % n == i or j == (i + 1) % n:
                continue
            if _segments_intersect(a1, a2, poly[j], poly[(j + 1) % n]):
                return False
    return True


def _ear_clip(poly: np.ndarray) -> list[tuple[int, int, int]]:
    idx = list(range(len(poly)))
    tris = []

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    guard = 0
    while len(idx) > 3 and guard < 10 * len(poly) ** 2:
        guard += 1
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = poly[i0], poly[i1], poly[i2]
            if cross(a, b, c) <= 0:
                continue
            ear = True
            for j in idx:
                if j in (i0, i1, i2):
                    continue
                p = poly[j]
                if cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0:
                    ear = False
                    break
            if ear:
                tris.append((i0, i1, i2))
                idx.pop(k)
                break
        else:
            raise SceneError("invalid polygon")
    tris.append((idx[0], idx[1], idx[2]))
    return tris


def _sample_polygon_points(poly: np.ndarray, n: int, rng: np.random.Generator, with_triangle: bool = False) -> tuple:
    """n uniform points in a CCW simple 2D polygon and their phases.

    RNG order: triangle selection (N) -> barycentric (2N) -> phase (N) (shared by UF-03-03 and UF-03-08).
    with_triangle adds the selected ear-clip triangle of each point (int32 [N], P1-1 UF-03-08)."""
    tris = np.array(_ear_clip(poly))
    a, b, c = poly[tris[:, 0]], poly[tris[:, 1]], poly[tris[:, 2]]
    tri_area = 0.5 * np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
    cdf = np.cumsum(tri_area / tri_area.sum())
    cdf[-1] = 1.0
    sel = np.searchsorted(cdf, rng.random(n), side="right")
    sel = np.minimum(sel, len(tris) - 1)
    r = rng.random(2 * n).reshape(2, n)
    r1, r2 = r[0], r[1]
    fold = r1 + r2 > 1.0
    r1 = np.where(fold, 1.0 - r1, r1)
    r2 = np.where(fold, 1.0 - r2, r2)
    xy = a[sel] + r1[:, None] * (b[sel] - a[sel]) + r2[:, None] * (c[sel] - a[sel])
    phase = 2.0 * math.pi * rng.random(n)
    phase = np.where(phase >= 2.0 * math.pi, 0.0, phase)
    return (xy, phase, sel.astype(np.int32)) if with_triangle else (xy, phase)


def sample_surface(polygon_m, z_m: float, sigma0_db: float, density: int, cell_area_m2: float,
                   rng: np.random.Generator, target_id: str = "surface") -> Scatterers:
    """Uniform random sub-scatterers in a simple polygon; sum(sigma) = sigma0·A.

    RNG order: triangle selection (N) -> barycentric (2N) -> phase (N).
    """
    poly = np.asarray(polygon_m, dtype=np.float64)
    if poly.ndim != 2 or poly.shape[1] != 2 or poly.shape[0] < 3 or not np.all(np.isfinite(poly)):
        raise SceneError("invalid polygon", target_id)
    area = _signed_area(poly)
    if area == 0.0 or not _is_simple(poly):
        raise SceneError("invalid polygon", target_id)
    if area < 0:
        poly = poly[::-1].copy()
        area = -area
    if not isinstance(density, (int, np.integer)) or density < 10:
        raise SceneError("density below 10 per resolution cell", target_id)
    if not (-60.0 <= sigma0_db <= 10.0):
        raise SceneError("sigma0_db outside [-60, 10]", target_id)
    if not cell_area_m2 > 0:
        raise SceneError("cell area must be > 0", target_id)
    n = int(math.ceil(density * area / cell_area_m2))
    if n > MAX_SUB_SCATTERERS:
        raise SceneError(f"too many sub-scatterers: {n} (~{n * 64 / 1e9:.2f} GB)", target_id)
    xy, phase = _sample_polygon_points(poly, n, rng)
    sigma_each = 10.0 ** (sigma0_db / 10.0) * area / n
    pos = np.column_stack([xy, np.full(n, float(z_m))])
    centroid = np.array([xy[:, 0].mean(), xy[:, 1].mean(), float(z_m)]) if n else np.zeros(3)
    rec = TargetRecord(target_id, "surface", slice(0, n), centroid, sigma0_db=float(sigma0_db),
                       polygon_m=poly.copy())
    return Scatterers(pos, np.full(n, sigma_each), phase, np.full(n, -1, np.int32), (), (rec,), (None,))


# ------------------------------------------------------------------ UF-03-04
@dataclass(frozen=True)
class IsotropicPattern:
    name: str = "isotropic"

    def evaluate(self, los_unit: np.ndarray, sigma_m2: np.ndarray) -> np.ndarray:
        return np.asarray(sigma_m2, dtype=np.float64).copy()


@dataclass(frozen=True)
class HalfspacePattern:
    name: str
    normal: tuple

    def evaluate(self, los_unit: np.ndarray, sigma_m2: np.ndarray) -> np.ndarray:
        n = np.asarray(self.normal, dtype=np.float64)
        return np.where(np.asarray(los_unit) @ n > 0.0, np.asarray(sigma_m2, dtype=np.float64), 0.0)


def build_aspect_patterns(pattern_specs: list) -> tuple[tuple, dict]:
    patterns, name_to_id = [], {}
    for spec in pattern_specs:
        name = spec.get("name")
        kind = spec.get("kind")
        if kind == "isotropic":
            name_to_id[name] = -1
            continue
        if kind != "halfspace":
            raise SceneError("unknown pattern kind", name)
        n = np.asarray(spec.get("normal", [0, 0, 0]), dtype=np.float64)
        nn = np.linalg.norm(n)
        if n.shape != (3,) or not np.all(np.isfinite(n)) or nn == 0.0:
            raise SceneError("invalid pattern normal", name)
        name_to_id[name] = len(patterns)
        patterns.append(HalfspacePattern(name, tuple((n / nn).tolist())))
    return tuple(patterns), name_to_id


# ------------------------------------------------------------------ UF-03-05
@traced("IF-03.assemble_scatterers", assumptions=(
    "scatterer_model: point scatterers (sigma) and sigma0 surfaces of random-phase sub-scatterers (A7, A8)",
))
def assemble_scatterers(partials: list, patterns: tuple, name_to_id: dict,
                        log: RunLog | None = None) -> Scatterers:
    pos, sig, ph, pid, recs = [], [], [], [], []
    off = 0
    for part in partials:
        for arr in (part.pos_m, part.sigma_m2, part.phase0_rad):
            if np.asarray(arr).dtype != np.float64:
                raise SceneError("dtype must be float64")
        ids = np.asarray(part.pattern_id, dtype=np.int32).copy()
        refs = part.pattern_refs or (None,) * len(part.targets)
        for rec, ref in zip(part.targets, refs):
            sl = slice(rec.index.start + off, rec.index.stop + off)
            if ref is not None:
                if ref not in name_to_id:
                    raise SceneError("unknown pattern name", rec.id)
                ids[rec.index] = name_to_id[ref]
            recs.append(dataclasses.replace(rec, index=sl))
        pos.append(part.pos_m)
        sig.append(part.sigma_m2)
        ph.append(part.phase0_rad)
        pid.append(ids)
        off += part.n
    if off == 0:
        if log is not None and not log.has("EMPTY_SCENE"):
            log.warn("EMPTY_SCENE", "scene has no scatterers")
        e = Scatterers.empty()
        return Scatterers(_ro(e.pos_m), _ro(e.sigma_m2), _ro(e.phase0_rad), _ro(e.pattern_id), patterns,
                          tuple(recs))
    ids = np.concatenate(pid).astype(np.int32)
    if np.any(ids >= len(patterns)):
        raise SceneError("unknown pattern id")
    return Scatterers(_ro(np.concatenate(pos)), _ro(np.concatenate(sig)), _ro(np.concatenate(ph)), _ro(ids),
                      patterns, tuple(recs))


def _with_record(part: Scatterers, **fields) -> Scatterers:
    return dataclasses.replace(part, targets=tuple(dataclasses.replace(r, **fields) for r in part.targets))


def _apply_channel_gain(part: Scatterers, gain: float, shift: float) -> Scatterers:
    """P1-2 (UF-03-05 step 2): sigma_i * |S_pq|^2 and phase0_i + arg S_pq on the final points of a target."""
    if gain == 1.0 and shift == 0.0:
        return part
    sig = np.asarray(part.sigma_m2, dtype=np.float64) * gain
    ph = np.mod(np.asarray(part.phase0_rad, dtype=np.float64) + shift, 2.0 * math.pi)
    return dataclasses.replace(part, sigma_m2=sig, phase0_rad=ph)


def _pol_rng(vc: ValidatedConfig) -> np.random.Generator:
    seed = vc.get("scene.seed")
    seed = int(vc["run.seed"] if seed is None else seed)
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed).spawn(4)[3]))


def build_scene(vc: ValidatedConfig, rng_scene: np.random.Generator, log: RunLog | None = None,
                rng_epoch: np.random.Generator | None = None,
                rng_pol: np.random.Generator | None = None,
                rng_volume: np.random.Generator | None = None) -> Scatterers:
    """IF-03: the scatterers of build_scene_and_mesh."""
    return build_scene_and_mesh(vc, rng_scene, log, rng_epoch, rng_pol, rng_volume)[0]


def _face_targets(t: dict) -> list:
    """P1-1: the rough faces of a building as P1-3 3D surface targets (same sampling path, REQ-031)."""
    from .mesh import building_polygons
    out = []
    for p in building_polygons(t, t["id"]):
        if p.surface["surface"] == "rough":
            s = {k: v for k, v in p.surface.items() if k != "surface"}
            out.append({"id": p.face_id, "kind": "surface", "polygon_m": p.vertices_m.tolist(), **s})
    return out


def _mesh_partials(t: dict, src, cell: float, rng, pol, k_rad: float, materials, patterns: tuple, tri_map: dict):
    """P1-1 (UF-03-21): rough groups of an inline/file mesh -> (partials, patterns, tri ids). One partial and one
    record per group, triangles in file order inside a group; triangles with equal normals share a pattern."""
    from . import scene_structure as ss
    from .mesh import SAME_NORMAL_TOL, flat_normal, sample_triangle, scattering_spec, triangle_point_count  # noqa: F401
    from .scattering import ChannelPattern
    parts, tri_ids = [], []
    for gi, g in enumerate(src.group_names):
        s = t["groups"][g]
        if s["surface"] != "rough":
            continue
        fid = f"{t['id']}:{g}"
        sc = scattering_spec(s["scattering"]) if "scattering" in s else None
        mat = materials(s["material"], fid) if sc is not None else None
        pos, sig, ph, pid, tid = [], [], [], [], []
        known: list = []
        area_sum = 0.0
        texture = None
        tris = src.vertices_m[src.triangles[src.tri_group == gi]]
        flat = "texture" in s and flat_normal(tris) is not None      # one patch grid over a flat group (UF-03-21)
        excl = [(np.asarray(q).min(axis=0), np.asarray(q).max(axis=0), np.asarray(q)) for q in t.get("exclude_xy", ())]
        for local, xyz in enumerate(tris):
            p, sg, f = sample_triangle(xyz, s.get("sigma0_db"), s["density"], cell, rng, fid)
            frame = ss.face_frame(xyz, fid)
            if "texture" in s and not flat:
                sg, texture = ss.apply_texture(sg, p, frame, s["texture"], rng)
            if excl:                     # P1-4 (UF-03-21): drop points under building footprints; the stream is unchanged
                p, sg, f = _drop_inside(p, sg, f, xyz, excl)
            area_sum += frame.area_m2
            idx = next((i for n0, i in known if np.all(np.abs(n0 - frame.normal) <= SAME_NORMAL_TOL)), None)
            if idx is None:
                idx = len(patterns)
                name = f"face:{fid}#{len(known)}"
                nrm = tuple(frame.normal.tolist())
                patterns = patterns + ((ChannelPattern(name, pol, sc, mat, k_rad, nrm) if sc is not None
                                        else HalfspacePattern(name, nrm)),)
                known.append((frame.normal, idx))
            pos.append(p)
            sig.append(sg)
            ph.append(f)
            pid.append(np.full(len(p), idx, np.int32))
            tid.append(np.full(len(p), tri_map[fid][local], np.int32))
        pos, sig = np.concatenate(pos), np.concatenate(sig)
        if not len(pos):                 # every point under a footprint (P1-4)
            pos = np.zeros((0, 3))
        if flat:
            frame = ss.face_frame(tris[0], fid)
            corners = frame.to_uv(tris.reshape(-1, 3))
            sig, texture = ss.apply_texture(sig, pos, dataclasses.replace(frame, uv_m=corners), s["texture"], rng)
        if pol in ("HV", "VH") and sc is None:
            sig = sig * 0.0
        rec = TargetRecord(fid, "surface", slice(0, len(pos)), pos.mean(axis=0) if len(pos) else tris.reshape(-1, 3).mean(axis=0),
                           sigma0_db=s.get("sigma0_db"),
                           normal=known[0][0].copy() if len(known) == 1 else None, area_true_m2=area_sum,
                           density_rule="slant_cell", n_points=len(pos), texture=texture, material=mat, scattering=sc,
                           channel=pol)
        parts.append(Scatterers(pos, sig, np.concatenate(ph), np.concatenate(pid), (), (rec,)))
        tri_ids.append(np.concatenate(tid))
    return parts, patterns, tri_ids


def _drop_inside(p, sg, f, xyz, excl):
    """Points of one triangle whose horizontal position is outside every exclusion polygon (bounding boxes first)."""
    from .geo.terrain import point_in_polygon
    lo, hi = xyz[:, :2].min(axis=0), xyz[:, :2].max(axis=0)
    keep = np.ones(len(p), bool)
    for qlo, qhi, q in excl:
        if np.any(qhi < lo) or np.any(qlo > hi):
            continue
        keep &= ~point_in_polygon(p[:, :2], q)
    return p[keep], sg[keep], f[keep]


def _planned_mesh_points(t: dict, derived) -> int:
    from .mesh import triangle_point_count
    src = derived.meshes[t["id"]]
    total = 0
    for gi, g in enumerate(src.group_names):
        s = t["groups"][g]
        if s["surface"] == "rough":
            v = src.vertices_m[src.triangles[src.tri_group == gi]]
            area = 0.5 * np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1)
            total += sum(triangle_point_count(a, s["density"], derived.density_cell_slant_m2) for a in area)
    return total


def _mesh_center(t: dict, meshes: dict) -> np.ndarray:
    """Nominal position of a mesh target without sub-scatterers (all faces smooth)."""
    if t["kind"] == "mesh":
        return meshes[t["id"]].vertices_m.mean(axis=0)
    fp = np.asarray(t["footprint_m"], np.float64).mean(axis=0)
    return np.array([fp[0], fp[1], t["base_z_m"] + t["height_m"] / 2.0])


def _collapse_mesh_records(sc: Scatterers, targets: list, meshes: dict, tri_map: dict) -> Scatterers:
    """P1-1: one TargetRecord per mesh target (kind building | mesh); its per-face records go to `faces`."""
    from .config.mesh import is_mesh, mesh_surfaces
    by_id = {r.id: r for r in sc.targets}
    recs, stop = [], 0
    for t in targets:
        if not is_mesh(t):
            r = by_id[t["id"]]
            recs.append(r)
            stop = r.index.stop
            continue
        ids = [fid for _, fid, _ in mesh_surfaces(t) if fid in tri_map]
        if t["kind"] == "mesh":
            ids = [f"{t['id']}:{g}" for g in meshes[t["id"]].group_names]
        fr = tuple(by_id[f] for f in ids if f in by_id)
        start = fr[0].index.start if fr else stop
        stop = fr[-1].index.stop if fr else stop
        pos = np.asarray(sc.pos_m[start:stop])
        recs.append(TargetRecord(t["id"], t["kind"], slice(start, stop),
                                 pos.mean(axis=0) if len(pos) else _mesh_center(t, meshes), n_points=stop - start,
                                 channel=fr[0].channel if fr else None,
                                 n_triangles=int(sum(len(tri_map[f]) for f in ids)), faces=fr,
                                 source="building" if t["kind"] == "building" else meshes[t["id"]].source_record()))
    return dataclasses.replace(sc, targets=tuple(recs))


def build_scene_and_mesh(vc: ValidatedConfig, rng_scene: np.random.Generator, log: RunLog | None = None,
                         rng_epoch: np.random.Generator | None = None,
                         rng_pol: np.random.Generator | None = None,
                         rng_volume: np.random.Generator | None = None) -> tuple:
    """IF-03 wrapper: config targets -> partials (targets list order) -> (assembled Scatterers, SceneMesh | None).

    P1-1: the rough faces of a building run through the P1-3/P1-2 face path as separate 3D faces; inline and file
    meshes are sampled per triangle; with any mesh target the SceneMesh and tri_id are built.

    P1-3: per target face frame (3D) -> density rule -> sample -> texture -> microstructure (scene stream);
    after assembly the scene.epoch displacement (epoch stream). A config without P1 keys takes the P0 path.
    P1-2: with radar.polarization, scattering faces get a MaterialRecord and a ChannelPattern (unit sigma0),
    point and canonical targets their channel gain and phase after the microstructure, sigma0_db faces sigma = 0
    in HV/VH (P1-A16), and after assembly pol_phase_rad from the pol stream (UF-03-16).
    P1-5: the ground of a volume target is sampled as its polygon surface and gets canopy rows; geo land cover assigns
    the terrain rows (UF-03-27); the volume rows of every source (volume stream, target order) are appended after all
    rows (scene_volume.append_volume_rows)."""
    from . import scene_structure as ss
    from .scattering import ChannelPattern, canonical_scattering, material_record, pol_phases
    from .types import ScatteringSpec
    patterns, name_to_id = build_aspect_patterns(vc["scene.patterns"])
    pol = vc.get("radar.polarization")
    k_rad = 2.0 * math.pi * vc["radar.f_c_hz"] / C0
    materials: dict = {}
    for name in name_to_id:
        if isinstance(name, str) and name.startswith("face:"):
            raise SceneError("reserved pattern name", name)
    from .config.geo import scene_targets
    from .config.mesh import is_mesh
    all_targets = scene_targets(vc)                    # P1-4: a geo target is expanded into terrain + buildings
    has_mesh = any(is_mesh(t) for t in all_targets)
    targets = []
    for t in all_targets:
        targets.extend(_face_targets(t) if t["kind"] == "building" else [t])

    def material(spec, tid):
        key = repr(sorted(spec.items()))
        if key not in materials:
            materials[key] = material_record(spec, vc["radar.f_c_hz"], tid)
        return materials[key]

    mesh = tri_map = None
    if has_mesh:
        from .mesh import build_scene_mesh
        mesh, tri_map = build_scene_mesh(all_targets, vc.derived.meshes, material)
    tri_parts: list = []
    seed_given = vc.get("scene.seed") is not None
    epoch = vc.get("scene.epoch")
    p1 = has_mesh or seed_given or epoch is not None or any(ss.target_uses_p1(t) for t in targets)
    d = vc.derived
    if p1:
        total = sum(ss.planned_points(t, seed_given, d) for t in targets if t["kind"] != "mesh")
        total += sum(_planned_mesh_points(t, vc.derived) for t in targets if t["kind"] == "mesh")
        if total > MAX_SUB_SCATTERERS:
            raise SceneError(f"too many sub-scatterers: {total} in the scene (limit {MAX_SUB_SCATTERERS})")
    partials = []
    canopy_parts: list = []                            # P1-5: canopy rows aligned with the partials
    blocks: list = []                                  # P1-5: volume rows, appended after every target
    from . import scene_volume as sv
    lc = getattr(getattr(vc.derived, "geo_scene", None), "land_cover", None)
    if rng_volume is None and (lc is not None or any("volume" in t for t in targets)):
        rng_volume = sv.volume_rng(vc)
    f_c = vc["radar.f_c_hz"]
    vol_s = 0.0                                          # P1-5: time of the volume and land-cover work
    flat_ids = {t["id"] for t in all_targets}          # flat surface targets keep tri_id -1 (P11-D5)
    for t in targets:
        if t["kind"] == "mesh":
            parts, patterns, tids = _mesh_partials(t, vc.derived.meshes[t["id"]], d.density_cell_slant_m2, rng_scene,
                                                   pol, k_rad, material, patterns, tri_map)
            if t.get("geo") and lc is not None:          # P1-5 (UF-03-27): one rough group "ground"
                gs = vc.derived.geo_scene
                t_v = time.perf_counter()
                part, cp, patterns, bl, rec = sv.assign_land_cover_models(
                    parts[0], tids[0], mesh, lc, gs.frame, d.density_cell_slant_m2, gs.footprints_xy, rng_volume, pol,
                    t["groups"]["ground"], material, k_rad, patterns, t["id"])
                parts[0] = _with_record(part, land_cover=rec)
                canopy_parts.append(cp)
                blocks.extend(bl)
                vol_s += time.perf_counter() - t_v
            else:
                canopy_parts.extend(sv.CanopyPart.none(p.n) for p in parts)
            partials.extend(parts)
            tri_parts.extend(tids)
            continue
        if t["kind"] in ("point", "canonical"):
            part = point_targets_to_scatterers([t], f_c)
            if "microstructure" in t:
                part = ss.make_microclusters(part, ss.ENU_AXES, t["microstructure"], rng_scene, "enu")
            elif p1:
                part = _with_record(part, n_points=part.n)
            if pol is not None:
                smat, gain, shift = canonical_scattering(t, pol)
                part = _with_record(_apply_channel_gain(part, gain, shift), scattering_matrix=smat, channel=pol)
            partials.append(part)
            canopy_parts.append(sv.CanopyPart.none(part.n))
            tri_parts.append(np.full(part.n, -1, np.int32))
            continue
        cell, rule = ss.select_density_rule(t, seed_given, d) if p1 else (d.resolution_cell_area_m2, None)
        poly = np.asarray(t["polygon_m"], dtype=np.float64)
        face = None
        sc_spec = t.get("scattering")
        if sc_spec is not None:          # P1-2: unit sigma0 on the face, channel sigma0 from the ChannelPattern
            if t.get("pattern") is not None:
                raise SceneError("a scattering face carries its own channel pattern", t["id"])
            face = ss.face_frame(poly, t["id"], z_m=t["z_m"] if poly.shape[1] == 2 else None)
            part = ss.sample_face(face, None, t["density"], cell, rng_scene, t["id"])
            mat = material(t["material"], t["id"])
            from .mesh import scattering_spec
            spec = scattering_spec(sc_spec)                # P1-5: bragg_wind too
            name = f"face:{t['id']}"
            name_to_id[name] = len(patterns)
            patterns = patterns + (ChannelPattern(name, pol, spec, mat, k_rad, tuple(face.normal.tolist())),)
            part = _with_record(part, material=mat, scattering=spec, channel=pol)
            if poly.shape[1] == 2:            # P0-format polygon: keep the 2D outline (z in nominal_pos_m)
                part = _with_record(part, polygon_m=poly.copy())
        elif poly.shape[1] == 3:
            if t.get("pattern") is not None:
                raise SceneError("a 3D face carries its own face pattern", t["id"])
            face = ss.face_frame(poly, t["id"])
            part = ss.sample_face(face, t["sigma0_db"], t["density"], cell, rng_scene, t["id"])
            name = f"face:{t['id']}"
            name_to_id[name] = len(patterns)
            patterns = patterns + (HalfspacePattern(name, tuple(face.normal.tolist())),)
        else:
            part = sample_surface(t["polygon_m"], t["z_m"], t["sigma0_db"], t["density"], cell, rng_scene, t["id"])
            if t.get("pattern") is not None:
                part = Scatterers(part.pos_m, part.sigma_m2, part.phase0_rad, part.pattern_id, (),
                                  part.targets, (t["pattern"],))
            if p1:
                face = ss.face_frame(poly, t["id"], z_m=t["z_m"])
        if "texture" in t:
            sig, trec = ss.apply_texture(part.sigma_m2, part.pos_m, face, t["texture"], rng_scene)
            part = _with_record(dataclasses.replace(part, sigma_m2=sig), texture=trec)
        if "microstructure" in t:
            part = ss.make_microclusters(part, (face.u, face.v, face.normal), t["microstructure"], rng_scene, "face")
        if p1:
            part = _with_record(part, normal=face.normal.copy(), area_true_m2=float(face.area_m2), density_rule=rule,
                                n_points=part.n)
        if pol is not None and sc_spec is None:      # sigma0_db face: HH = VV = sigma0, cross-pol zero (P1-A16)
            if pol in ("HV", "VH"):
                part = dataclasses.replace(part, sigma_m2=np.asarray(part.sigma_m2, dtype=np.float64) * 0.0)
            part = _with_record(part, channel=pol)
        partials.append(part)
        if "volume" in t:                                # P1-5: ground under the canopy, then its volume rows
            t_v = time.perf_counter()
            canopy_parts.append(sv.ground_canopy(part.n, t["volume"]))
            blocks.append(sv.polygon_volume_block(t, d.density_cell_slant_m2, rng_volume))
            vol_s += time.perf_counter() - t_v
        else:
            canopy_parts.append(sv.CanopyPart.none(part.n))
        if has_mesh:
            local = part.tri_id if t["id"] in tri_map and t["id"] not in flat_ids else None
            tri_parts.append(np.full(part.n, -1, np.int32) if local is None else tri_map[t["id"]][local])
    ids = [r.id for p in partials for r in p.targets]
    if len(ids) != len(set(ids)):
        raise SceneError("duplicate target id")
    sc = assemble_scatterers(partials, patterns, name_to_id, log)
    if pol is not None:
        faces = [(r.id, r.index) for r in sc.targets if r.scattering is not None]
        pp = pol_phases(faces, sc.n, rng_pol if rng_pol is not None else _pol_rng(vc))
        sc = dataclasses.replace(sc, pol_phase_rad=_ro(pp))
        set_flag("polarization", pol)
        models = [{"target": r.id, "model": r.scattering.model,
                   "validity": {"spm": "ks < 0.3, theta_loc 0-70 deg",
                                "bragg_wind": "first-order Bragg, Elfouhaily 1997 spectrum, theta_loc 20-70 deg, water"
                                }.get(r.scattering.model, "0.1 <= ks <= 6, theta_loc 10-70 deg, soil")}
                  for r in sc.targets if r.scattering is not None]
        if models:
            set_flag("surface_models", models)
            set_flag("dielectric_models", sorted({r.material.model for r in sc.targets if r.material is not None}))
        if any(r.kind == "surface" and r.scattering is None for r in sc.targets):
            set_flag("sigma0_db_polarization_rule", True)
    if p1:   # execution-trace flags for the model_assumptions sentences (UF-07-01)
        set_flag("density_rule", sorted({r.density_rule for p in partials for r in p.targets if r.density_rule}))
        tex = [{"target": r.id, "nu": r.texture["nu"], "patch_m": r.texture["patch_m"]}
               for p in partials for r in p.targets if r.texture]
        mss = [{"target": r.id, **r.microstructure} for p in partials for r in p.targets if r.microstructure]
        if tex:
            set_flag("texture", tex)
        if mss:
            set_flag("microstructure", mss)
        if epoch is not None:
            set_flag("epoch", {"sigma_m": list(epoch["sigma_m"]), "seed": int(epoch["seed"]),
                               "targets": epoch["targets"]})
    if has_mesh:
        tri = np.concatenate(tri_parts).astype(np.int32) if tri_parts else np.zeros(0, np.int32)
        sc = dataclasses.replace(_collapse_mesh_records(sc, all_targets, vc.derived.meshes, tri_map), tri_id=_ro(tri))
        if lc is not None:                               # 3-Gate 2026-12-18: the geo record carries the land-cover record
            sc = dataclasses.replace(sc, targets=tuple(                 # also without volume rows
                dataclasses.replace(r, land_cover=next((f.land_cover for f in r.faces if f.land_cover is not None),
                                                       r.land_cover)) if r.faces else r for r in sc.targets))
    if epoch is not None:
        if rng_epoch is None:
            rng_epoch = np.random.Generator(np.random.PCG64(np.random.SeedSequence(int(epoch["seed"])).spawn(3)[2]))
        sc = ss.apply_epoch_displacement(sc, epoch, rng_epoch)
    if blocks or any(np.any(cp.depth > 0.0) for cp in canopy_parts):        # P1-5 (UF-03-05)
        t_v = time.perf_counter()
        sc = sv.append_volume_rows(sc, canopy_parts, blocks, pol)
        set_flag("volume_s", vol_s + time.perf_counter() - t_v)          # profile stage "volume" (UF-09-02)
        set_flag("volume", [{"target": b.target_id, "pattern": b.pattern_name, "n": b.rows.n} for b in blocks])
    if lc is not None:                                   # 3-Gate 2026-12-18: also without volume or canopy rows
        set_flag("land_cover", sorted(str(k) for k in lc.codes_in_region))
        water = sorted(str(k) for k in lc.codes_in_region if lc.class_table[k]["kind"] == "water")
        if water:
            set_flag("land_cover_water", water)
    return sc, mesh
