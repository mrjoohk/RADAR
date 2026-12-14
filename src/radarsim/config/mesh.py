"""IF-01 mesh targets (P1-1, REQ-031): normalization, UF-01-09 load_mesh_source, UF-01-10 check_mesh_rules.

A mesh target is a `building` (footprint + height, one surface per wall and one for the roof) or a `mesh`
(inline vertices/triangles or an OBJ/STL file, one surface per group). A surface is
{surface: rough, sigma0_db | scattering + material, density, texture} or {surface: smooth, material}.
"""
from __future__ import annotations

import copy
import hashlib
import math
import struct
from pathlib import Path

import numpy as np

from ..errors import ConfigError
from ..types import DerivedQuantities, MeshSource

MESH_KINDS = ("building", "mesh")
MAX_TRIANGLES = 2_000_000
MIN_TRIANGLE_AREA_M2 = 1e-6
BLOCK_DEG_CANDIDATES = (0.8, 0.4, 0.2, 0.1, 0.05, 0.025)
DEFAULT_RAY_SPACING_LAMBDA = 0.5
NORMAL_MISMATCH_WARN = 0.01
OBJ_SILENT = frozenset({"mtllib", "o", "g", "s", "vt", "vn"})
SURFACE_FIELDS = ("surface", "sigma0_db", "scattering", "material", "density", "texture")
BUILDING_FIELDS = {"id": True, "kind": True, "footprint_m": True, "base_z_m": True, "height_m": True, "walls": True,
                   "roof": True}
MESH_FIELDS = {"id": True, "kind": True, "vertices_m": False, "triangles": False, "triangle_groups": False,
               "file": False, "units_m": False, "transform": False, "groups": True}
TRANSFORM_FIELDS = ("translate_m", "yaw_deg")


def is_mesh(t: dict) -> bool:
    return t.get("kind") in MESH_KINDS


# ------------------------------------------------------------------ UF-01-02 (mesh targets)
def _num(v, key: str) -> float:
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, float, np.integer, np.floating)):
        raise ConfigError(key, "type_mismatch", f"expected number, got {type(v).__name__}", v)
    f = float(v)
    if not math.isfinite(f):
        raise ConfigError(key, "non_finite", str(v), v)
    return f


def _rows(v, n: int, key: str, kind=float) -> list:
    if isinstance(v, np.ndarray):
        v = v.tolist()
    if not isinstance(v, (list, tuple)):
        raise ConfigError(key, "type_mismatch", "expected list", v)
    out = []
    for i, r in enumerate(v):
        if not isinstance(r, (list, tuple)) or len(r) != n:
            raise ConfigError(f"{key}[{i}]", "type_mismatch", f"expected {n} numbers", r)
        if kind is int:
            if not all(isinstance(x, (int, np.integer)) and not isinstance(x, bool) for x in r):
                raise ConfigError(f"{key}[{i}]", "type_mismatch", "expected integers", r)
            out.append([int(x) for x in r])
        else:
            out.append([_num(x, f"{key}[{i}]") for x in r])
    return out


def _fields(t: dict, fields: dict, where: str) -> None:
    for name in t:
        if name not in fields:
            raise ConfigError(f"{where}.{name}", "unknown_key", "", t[name])
    for name, req in fields.items():
        if req and name not in t:
            raise ConfigError(f"{where}.{name}", "missing_required", "")


def _normalize_surface(obj, where: str) -> dict:
    from .schema import TEXTURE_FIELDS
    from .validate import _normalize_material, _normalize_scattering, _normalize_sub
    if not isinstance(obj, dict):
        raise ConfigError(where, "type_mismatch", "expected surface mapping", obj)
    for name in obj:
        if name not in SURFACE_FIELDS:
            raise ConfigError(f"{where}.{name}", "unknown_key", "", obj[name])
    kind = obj.get("surface")
    if kind is None:
        raise ConfigError(f"{where}.surface", "missing_required", "rough or smooth")
    if kind not in ("rough", "smooth"):
        raise ConfigError(f"{where}.surface", "invalid_choice", f"{kind!r} not in ('rough', 'smooth')", kind)
    out = {"surface": kind}
    if "sigma0_db" in obj:
        out["sigma0_db"] = _num(obj["sigma0_db"], f"{where}.sigma0_db")
    if "scattering" in obj:
        out["scattering"] = _normalize_scattering(obj["scattering"], f"{where}.scattering")
    if "material" in obj:
        out["material"] = _normalize_material(obj["material"], f"{where}.material")
    if "density" in obj:
        d = obj["density"]
        if not isinstance(d, (int, np.integer)) or isinstance(d, bool):
            raise ConfigError(f"{where}.density", "type_mismatch", "expected int", d)
        out["density"] = int(d)
    elif kind == "rough":
        out["density"] = 10
    if "texture" in obj:
        tx = _normalize_sub(obj["texture"], TEXTURE_FIELDS, f"{where}.texture")
        tx.setdefault("model", "gamma")
        if tx["model"] != "gamma":
            raise ConfigError(f"{where}.texture.model", "invalid_choice", "only 'gamma'", tx["model"])
        out["texture"] = tx
    return out


def normalize_mesh_target(t: dict, where: str) -> dict:
    """Normalized building / mesh target (UF-01-02)."""
    t = copy.deepcopy(t)
    if not isinstance(t.get("id"), str):
        raise ConfigError(f"{where}.id", "missing_required" if "id" not in t else "type_mismatch", "")
    if t["kind"] == "building":
        _fields(t, BUILDING_FIELDS, where)
        fp = _rows(t["footprint_m"], 2, f"{where}.footprint_m")
        walls = t["walls"]
        if isinstance(walls, dict):
            walls = [walls] * max(len(fp), 1)
        if not isinstance(walls, (list, tuple)):
            raise ConfigError(f"{where}.walls", "type_mismatch", "surface or list of surfaces", walls)
        return {"id": t["id"], "kind": "building", "footprint_m": fp,
                "base_z_m": _num(t["base_z_m"], f"{where}.base_z_m"),
                "height_m": _num(t["height_m"], f"{where}.height_m"),
                "walls": [_normalize_surface(w, f"{where}.walls[{i}]") for i, w in enumerate(walls)],
                "roof": _normalize_surface(t["roof"], f"{where}.roof")}
    _fields(t, MESH_FIELDS, where)
    out = {"id": t["id"], "kind": "mesh"}
    if "file" in t and ("vertices_m" in t or "triangles" in t):
        raise ConfigError(f"{where}.file", "conflicting_fields", "file and inline geometry", t["file"])
    if "file" in t:
        if not isinstance(t["file"], str):
            raise ConfigError(f"{where}.file", "type_mismatch", "expected path", t["file"])
        out["file"] = t["file"]
        if "units_m" not in t:
            raise ConfigError(f"{where}.units_m", "missing_required", "metres per file unit")
        out["units_m"] = _num(t["units_m"], f"{where}.units_m")
        if out["units_m"] <= 0.0:
            raise ConfigError(f"{where}.units_m", "out_of_range", "must be > 0", out["units_m"])
        tr = t.get("transform") or {}
        if not isinstance(tr, dict):
            raise ConfigError(f"{where}.transform", "type_mismatch", "expected mapping", tr)
        for name in tr:
            if name not in TRANSFORM_FIELDS:
                raise ConfigError(f"{where}.transform.{name}", "unknown_key", "", tr[name])
        mv = _rows([tr.get("translate_m", [0.0, 0.0, 0.0])], 3, f"{where}.transform.translate_m")[0]
        out["transform"] = {"translate_m": mv, "yaw_rad": math.radians(_num(tr.get("yaw_deg", 0.0),
                                                                          f"{where}.transform.yaw_deg"))}
    else:
        for name in ("vertices_m", "triangles"):
            if name not in t:
                raise ConfigError(f"{where}.{name}", "missing_required", "inline mesh or file")
        out["vertices_m"] = _rows(t["vertices_m"], 3, f"{where}.vertices_m")
        out["triangles"] = _rows(t["triangles"], 3, f"{where}.triangles", int)
        if "triangle_groups" in t:
            tg = t["triangle_groups"]
            if not isinstance(tg, (list, tuple)) or len(tg) != len(out["triangles"]) \
                    or not all(isinstance(x, str) for x in tg):
                raise ConfigError(f"{where}.triangle_groups", "type_mismatch", "one group name per triangle", tg)
            out["triangle_groups"] = list(tg)
    if not isinstance(t["groups"], dict):
        raise ConfigError(f"{where}.groups", "type_mismatch", "expected mapping", t["groups"])
    out["groups"] = {str(k): _normalize_surface(v, f"{where}.groups.{k}") for k, v in t["groups"].items()}
    return out


# ------------------------------------------------------------------ UF-01-09
def _parse_obj(data: bytes, path: str):
    text = data.decode("utf-8", errors="replace")
    verts, tris, tgroup, names, skipped = [], [], [], {}, 0
    cur = "default"
    for ln, line in enumerate(text.splitlines(), 1):
        s = line.split("#", 1)[0].split()
        if not s:
            continue
        op = s[0]
        try:
            if op == "v":
                if len(s) < 4:
                    raise ValueError("v needs 3 numbers")
                verts.append([float(s[1]), float(s[2]), float(s[3])])
            elif op == "f":
                idx = []
                for tok in s[1:]:
                    i = int(tok.split("/", 1)[0])
                    if i == 0:
                        raise ValueError("index 0")
                    idx.append(i - 1 if i > 0 else len(verts) + i)
                if len(idx) < 3:
                    raise ValueError("f needs 3 or more vertices")
                g = names.setdefault(cur, len(names))
                for k in range(1, len(idx) - 1):
                    tris.append([idx[0], idx[k], idx[k + 1]])
                    tgroup.append(g)
            elif op == "usemtl":
                cur = " ".join(s[1:]) or "default"
            elif op not in OBJ_SILENT:
                skipped += 1
        except ValueError as exc:
            raise ConfigError(None, "parse_error", f"{path} line {ln}: {exc}") from exc
    return verts, tris, tgroup, tuple(names), skipped


def _merge_vertices(tri_xyz: np.ndarray):
    """Triangles [T, 3, 3] -> (vertices, indices); bit-identical coordinates share a vertex, first-seen order."""
    flat = np.ascontiguousarray(tri_xyz.reshape(-1, 3) + 0.0)        # + 0.0 turns -0.0 into 0.0
    _, first, inv = np.unique(flat.view(f"V{flat.dtype.itemsize * 3}").reshape(-1), return_index=True,
                              return_inverse=True)
    order = np.argsort(first, kind="stable")
    rank = np.empty_like(order)
    rank[order] = np.arange(order.size)
    return flat[first[order]], rank[inv].reshape(-1, 3)


def _parse_stl(data: bytes, path: str):
    if len(data) >= 84:
        n = struct.unpack("<I", data[80:84])[0]
        if 84 + 50 * n == len(data):
            rec = np.frombuffer(data, dtype=np.dtype([("f", "<f4", 12), ("a", "<u2")]), count=n, offset=84)
            f = rec["f"].astype(np.float64).reshape(n, 4, 3)
            return f[:, 1:], f[:, 0]
    if not data[:512].lstrip().lower().startswith(b"solid"):
        raise ConfigError(None, "parse_error", f"{path}: binary STL length does not match its triangle count "
                                               f"({len(data)} bytes)")
    tris, normals, cur, nrm = [], [], [], None
    for ln, line in enumerate(data.decode("ascii", errors="replace").splitlines(), 1):
        s = line.split()
        if not s:
            continue
        try:
            if s[0] == "facet":
                nrm = [float(x) for x in s[2:5]]
                cur = []
                if len(nrm) != 3:
                    raise ValueError("facet normal needs 3 numbers")
            elif s[0] == "vertex":
                cur.append([float(x) for x in s[1:4]])
                if len(cur[-1]) != 3:
                    raise ValueError("vertex needs 3 numbers")
            elif s[0] == "endfacet":
                if len(cur) != 3 or nrm is None:
                    raise ValueError("facet needs 3 vertices")
                tris.append(cur)
                normals.append(nrm)
                cur, nrm = [], None
            elif s[0] not in ("solid", "endsolid", "outer", "endloop"):
                raise ValueError(f"unexpected {s[0]!r}")
        except ValueError as exc:
            raise ConfigError(None, "parse_error", f"{path} line {ln}: {exc}") from exc
    return np.asarray(tris, np.float64).reshape(-1, 3, 3), np.asarray(normals, np.float64).reshape(-1, 3)


def load_mesh_source(spec: dict, base_dir: Path | str | None = None) -> tuple[MeshSource, list]:
    """UF-01-09: normalized mesh target -> (MeshSource in ENU metres, warnings)."""
    warnings: list[tuple[str, str]] = []
    if "file" not in spec:
        tg = spec.get("triangle_groups") or ["default"] * len(spec["triangles"])
        names = tuple(dict.fromkeys(tg))
        return MeshSource("inline", np.asarray(spec["vertices_m"], np.float64).reshape(-1, 3),
                          np.asarray(spec["triangles"], np.int64).reshape(-1, 3),
                          np.asarray([names.index(g) for g in tg], np.int32), names), warnings
    path = Path(spec["file"])
    ext = path.suffix.lower()
    if ext not in (".obj", ".stl"):
        raise ConfigError("file", "unsupported_format", str(path), spec["file"])
    full = path if path.is_absolute() else Path(base_dir or ".") / path
    try:
        data = full.read_bytes()
    except OSError as exc:
        raise ConfigError("file", "source_unreadable", f"{full}: {exc}", spec["file"]) from exc
    skipped, mismatch = 0, None
    if ext == ".obj":
        v, tri, tg, names, skipped = _parse_obj(data, str(path))
        verts = np.asarray(v, np.float64).reshape(-1, 3)
        tri = np.asarray(tri, np.int64).reshape(-1, 3)
        tg = np.asarray(tg, np.int32)
        if skipped:
            warnings.append(("MESH_SKIPPED_STATEMENTS", f"target {spec['id']}: {skipped} OBJ statements not read"))
    else:
        xyz, nrm = _parse_stl(data, str(path))
        verts, tri = _merge_vertices(xyz) if len(xyz) else (np.zeros((0, 3)), np.zeros((0, 3), np.int64))
        tg, names = np.zeros(len(tri), np.int32), ("default",)
        mismatch = 0.0
        if len(xyz):
            wind = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
            given = np.any(nrm != 0.0, axis=1)
            mismatch = float(np.mean(given & (np.einsum("ij,ij->i", wind, nrm) < 0.0)))
        if mismatch > NORMAL_MISMATCH_WARN:
            warnings.append(("MESH_NORMAL_MISMATCH", f"target {spec['id']}: {100 * mismatch:.1f} % of the stored STL "
                                                     f"normals disagree with the winding"))
    tr = spec["transform"]
    c, s = math.cos(tr["yaw_rad"]), math.sin(tr["yaw_rad"])
    verts = verts * spec["units_m"]
    verts = np.column_stack([c * verts[:, 0] - s * verts[:, 1], s * verts[:, 0] + c * verts[:, 1], verts[:, 2]]) \
        + np.asarray(tr["translate_m"])
    return MeshSource(ext[1:], verts, tri, tg, names, hashlib.sha256(data).hexdigest(), str(spec["file"]),
                      float(spec["units_m"]),
                      {"translate_m": list(tr["translate_m"]), "yaw_deg": math.degrees(tr["yaw_rad"])}, skipped,
                      mismatch), warnings


def load_mesh_sources(targets, base_dir=None) -> tuple[dict, list]:
    """{target_id: MeshSource} of the inline and file meshes, and their warnings in target order."""
    out, warnings = {}, []
    for i, t in enumerate(targets):
        if t["kind"] == "mesh":
            try:
                out[t["id"]], w = load_mesh_source(t, base_dir)
            except ConfigError as exc:
                key = f"scene.targets[{i}]" + (f".{exc.key}" if exc.key else "")
                raise ConfigError(key, exc.violated_rule, exc.detail.split("] ", 1)[-1], exc.value) from exc
            warnings.extend(w)
    return out, warnings


# ------------------------------------------------------------------ UF-01-10
def mesh_surfaces(t: dict) -> list:
    """[(where suffix, face_id, surface)] of a normalized mesh target, in face order."""
    if t["kind"] == "building":
        return [(f".walls[{i}]", f"{t['id']}:wall:{i}", w) for i, w in enumerate(t["walls"])] \
            + [(".roof", f"{t['id']}:roof", t["roof"])]
    return [(f".groups.{g}", f"{t['id']}:{g}", s) for g, s in t["groups"].items()]


def _value(V, key: str):
    cv = V.get(key)
    return None if cv is None else cv.value


def _check_building(t: dict, w: str) -> int:
    from ..scene import _is_simple, _signed_area
    fp = np.asarray(t["footprint_m"], np.float64)
    if len(fp) < 3 or not _is_simple(fp) or _signed_area(fp) < MIN_TRIANGLE_AREA_M2:
        raise ConfigError(f"{w}.footprint_m", "degenerate_parameter",
                          "simple counter-clockwise polygon of 3 or more vertices", t["footprint_m"])
    if not t["height_m"] > 0.0:
        raise ConfigError(f"{w}.height_m", "out_of_range", "must be > 0", t["height_m"])
    if len(t["walls"]) != len(fp):
        raise ConfigError(f"{w}.walls", "out_of_range", f"{len(t['walls'])} surfaces for {len(fp)} edges")
    return 3 * len(fp) - 2


def _check_triangles(t: dict, src: MeshSource, w: str) -> int:
    tri, v = src.triangles, src.vertices_m
    if len(tri) == 0:
        raise ConfigError(f"{w}.triangles", "degenerate_parameter", "mesh without triangles")
    if not np.all(np.isfinite(v)):
        raise ConfigError(f"{w}.vertices_m", "non_finite", "")
    if tri.min() < 0 or tri.max() >= len(v):
        raise ConfigError(f"{w}.triangles", "out_of_range", f"index outside [0, {len(v)})")
    if np.any((tri[:, 0] == tri[:, 1]) | (tri[:, 1] == tri[:, 2]) | (tri[:, 0] == tri[:, 2])):
        raise ConfigError(f"{w}.triangles", "degenerate_parameter", "repeated vertex index")
    area = 0.5 * np.linalg.norm(np.cross(v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]]), axis=1)
    if area.min() < MIN_TRIANGLE_AREA_M2:
        raise ConfigError(f"{w}.triangles", "degenerate_parameter",
                          f"triangle {int(area.argmin())}: area {area.min():.3g} m^2 < {MIN_TRIANGLE_AREA_M2}")
    missing = [g for g in src.group_names if g not in t["groups"]]
    if missing:
        raise ConfigError(f"{w}.groups.{missing[0]}", "missing_required", "group without a surface")
    return len(tri)


def check_mesh_structure(V, meshes: dict) -> None:
    """Rules that need no derived quantities: raytracing keys, shape, surfaces, polarization (fixed order)."""
    targets = V["scene.targets"].value
    mesh = [(i, t) for i, t in enumerate(targets) if is_mesh(t)]
    given = [k for k in V if k.startswith("raytracing.")]
    if not mesh:
        if given:
            raise ConfigError("raytracing", "unknown_key", "raytracing needs a building or mesh target", given)
        return
    order = _value(V, "raytracing.max_order")
    if order is None:
        raise ConfigError("raytracing.max_order", "missing_required", "mesh targets need it")
    if order not in (1, 2, 3):
        raise ConfigError("raytracing.max_order", "invalid_choice", "1, 2 or 3", order)
    total = 0
    for i, t in mesh:
        w = f"scene.targets[{i}]"
        total += _check_building(t, w) if t["kind"] == "building" else _check_triangles(t, meshes[t["id"]], w)
    if total > MAX_TRIANGLES:
        raise ConfigError("scene.targets", "out_of_range", f"{total} triangles > {MAX_TRIANGLES}", total)
    names = [t["id"] for t in targets] + [f for _, t in mesh for _, f, _ in mesh_surfaces(t)]
    if len(set(names)) != len(names):
        raise ConfigError("scene.targets", "conflicting_fields", "target and face ids must be distinct")
    smooth = False
    for i, t in mesh:
        for suffix, _fid, s in mesh_surfaces(t):
            if s["surface"] != "smooth":
                continue
            w = f"scene.targets[{i}]{suffix}"
            smooth = True
            bad = [k for k in ("sigma0_db", "scattering", "density", "texture") if k in s]
            if bad:
                raise ConfigError(f"{w}.{bad[0]}", "conflicting_fields", "a smooth surface takes only material")
            if "material" not in s:
                raise ConfigError(f"{w}.material", "missing_required", "a smooth surface needs material")
    if (smooth or order >= 2) and _value(V, "radar.polarization") is None:
        raise ConfigError("radar.polarization", "missing_required", "smooth faces and max_order >= 2 need a channel")


def default_block_deg(psi_rad: float) -> float:
    """P11-D7 (Q-36): the largest candidate not above the processed aperture, else the aperture itself."""
    psi = math.degrees(psi_rad)
    return next((c for c in BLOCK_DEG_CANDIDATES if c <= psi * (1 + 1e-12)), psi)


def check_mesh_rules(V, derived: DerivedQuantities) -> None:
    """UF-01-10 rules that need derived quantities: block size, P1-2 validity of the faces, theta_loc lower limit."""
    from .validate import INCIDENCE_DEG, _p12_rule_violations
    targets = V["scene.targets"].value
    if not any(is_mesh(t) for t in targets):
        return
    psi = math.degrees(derived.processed_aperture_rad)
    b = _value(V, "raytracing.block_deg")
    if b is not None and not 0.0 < b <= psi * (1 + 1e-12):
        raise ConfigError("raytracing.block_deg", "out_of_range", f"not in (0, {psi:.6g}] deg", b)
    items = []
    for i, t in enumerate(targets):
        if not is_mesh(t):
            continue
        for suffix, fid, s in mesh_surfaces(t):
            w = f"scene.targets[{i}]{suffix}"
            items.append((w, {**s, "id": fid, "kind": "surface" if s["surface"] == "rough" else "smooth"}))
            tex = s.get("texture")
            if tex is not None:
                if not (math.isfinite(tex["nu"]) and 0.5 <= tex["nu"] <= 100.0):
                    raise ConfigError(f"{w}.texture.nu", "out_of_range", "nu not in [0.5, 100]", tex["nu"])
                if not (math.isfinite(tex["patch_m"]) and tex["patch_m"] > 0.0):
                    raise ConfigError(f"{w}.texture.patch_m", "out_of_range", "patch_m must be > 0", tex["patch_m"])
    viol = _p12_rule_violations(V, derived, items)
    if viol:
        raise viol[0]
    for w, s in items:
        rng = derived.mesh_face_incidence_rad.get(s["id"])
        if rng is None or "scattering" not in s:
            continue
        lo = INCIDENCE_DEG[s["scattering"]["model"]][0]
        if rng[0] < math.radians(lo) * (1 - 1e-12):
            raise ConfigError(f"{w}.scattering", "model_out_of_validity",
                              f"face {s['id']}: theta_loc min {math.degrees(rng[0]):.3f} deg < {lo}", rng)


def mesh_face_incidence(targets, meshes: dict, positions: np.ndarray) -> dict:
    """theta_loc range (rad) of every rough scattering face of the mesh targets over the given pulses."""
    from ..mesh import building_polygons
    from ..scene_structure import face_frame
    from .incidence import face_incidence_range
    out = {}
    for t in targets:
        if not is_mesh(t):
            continue
        if t["kind"] == "building":
            for p in building_polygons(t, t["id"]):
                if "scattering" in p.surface:
                    out[p.face_id] = face_incidence_range(face_frame(p.vertices_m, p.face_id), positions)[0]
            continue
        src = meshes[t["id"]]
        for gi, g in enumerate(src.group_names):
            if "scattering" not in t["groups"].get(g, {}):
                continue
            lo, hi = math.inf, -math.inf
            for tri in src.triangles[src.tri_group == gi]:
                r = face_incidence_range(face_frame(src.vertices_m[tri], g), positions)[0]
                if r is not None:
                    lo, hi = min(lo, r[0]), max(hi, r[1])
            out[f"{t['id']}:{g}"] = (lo, hi) if hi >= 0.0 else None
    return out
