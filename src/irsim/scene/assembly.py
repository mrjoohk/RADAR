"""IF-02 scene assembly.

UF-02-08 face_attributes   UF-02-09 build_ground_model   UF-02-11 assemble_scene
"""
from __future__ import annotations

import dataclasses
import math
from pathlib import Path

import numpy as np

from radarsim.products.metadata import sha256_file
from radarsim.trace import traced

from ..errors import ConfigError, IrRunLog
from ..types import GroundModel, GroundRegion, SceneMesh, ValidatedIrConfig, is_air, ro
from .materials import (IrMaterialModel, MaterialRecord, build_brdf_model, build_emissivity_model,
                        load_material_records)
from .mesh import MODEL_SUFFIXES, RawMesh, face_geometry, load_model, transform_vertices
from ..interop.digest import mapping_digest, model_digest
from ..interop.texture import assign_texture_materials, load_material_map
from ..interop.mapping import (check_part_condition, derive_part_materials, load_mapping_file,
                               load_material_aliases, resolve_parts)
from .thermal_scene import build_thermal_material, subdivide_mesh



T_MIN_K, T_MAX_K = 150.0, 2000.0


def _load_temperature_map(key: str, path: str) -> np.ndarray:
    try:
        arr = np.load(Path(path), allow_pickle=False)
    except (OSError, ValueError) as exc:
        raise ConfigError(key, "source_unreadable", f"{path}: {exc}") from exc
    return np.asarray(arr)


# ------------------------------------------------------------------ UF-02-08
@traced("irsim.scene.face_attributes")
def face_attributes(obj_i: int, obj: dict, raw: RawMesh, keep: np.ndarray, material_index: dict[str, int],
                    phase: str, temperature_map: np.ndarray | None = None
                    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, tuple[str, ...]]:
    """Material, part index and fixed temperature per kept face (UF-02-08).

    Temperature precedence: temperature_map[src_poly] > parts[usemtl].temperature_k >
    object.temperature_k. NaN means "solve with the thermal model" and is an error in P0.
    Returns (material_idx int16, part_idx int16, fixed_temperature_k float64, part_names).
    """
    where = f"scene.objects[{obj_i}]"
    parts: dict = obj["parts"]
    part_names = tuple(parts)
    names = np.asarray(raw.usemtl, dtype=object)
    for name in dict.fromkeys(raw.usemtl):
        if name not in parts:
            raise ConfigError(f"{where}.parts", "unmapped_part", f"usemtl {name!r} has no parts entry", name)
    for pname, spec in parts.items():
        if spec["material"] not in material_index:
            raise ConfigError(f"{where}.parts.{pname}.material", "unknown_material", spec["material"],
                              spec["material"])
    pidx = {p: i for i, p in enumerate(part_names)}
    part_idx = np.fromiter((pidx[n] for n in names), dtype=np.int16, count=names.size)
    mat_of_part = np.array([material_index[parts[p]["material"]] for p in part_names], dtype=np.int16)
    t_obj = obj.get("temperature_k", math.nan)
    t_part = np.array([parts[p].get("temperature_k", t_obj) for p in part_names], dtype=np.float64)
    temp = t_part[part_idx]
    if temperature_map is not None:
        tm = np.asarray(temperature_map)
        if tm.ndim != 1 or tm.shape[0] != raw.n_poly:
            raise ConfigError(f"{where}.temperature_map_path", "temperature_map_shape",
                              f"shape {tm.shape}, expected ({raw.n_poly},)", tm.shape)
        tm = tm.astype(np.float64)
        if np.any(~np.isfinite(tm)) or np.any(tm < T_MIN_K) or np.any(tm > T_MAX_K):
            raise ConfigError(f"{where}.temperature_map_path", "out_of_range", "values must be finite in [150, 2000] K")
        temp = tm[raw.src_poly]
    temp = temp[keep]
    if phase == "P0" and np.any(np.isnan(temp)):
        bad = names[keep][np.isnan(temp)][0]
        raise ConfigError(f"{where}.parts.{bad}.temperature_k", "missing_temperature",
                          "P0 needs a fixed temperature for every face")
    if phase == "P0" and np.any(is_air(temp)):
        bad = names[keep][is_air(temp)][0]
        raise ConfigError(f"{where}.parts.{bad}.temperature_k", "conflicting_fields",
                          "'air' needs the weather of a P1 run (thermal section)")
    return mat_of_part[part_idx][keep], part_idx[keep], temp, part_names


# ------------------------------------------------------------------ UF-02-09
def _signed_area(p: np.ndarray) -> float:
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def _segments_cross(a, b, c, d) -> bool:
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    def on_seg(p, q, r):
        return min(p[0], q[0]) <= r[0] <= max(p[0], q[0]) and min(p[1], q[1]) <= r[1] <= max(p[1], q[1])

    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    if ((o1 > 0) != (o2 > 0)) and ((o3 > 0) != (o4 > 0)) and o1 != 0 and o2 != 0 and o3 != 0 and o4 != 0:
        return True
    return ((o1 == 0 and on_seg(a, b, c)) or (o2 == 0 and on_seg(a, b, d))
            or (o3 == 0 and on_seg(c, d, a)) or (o4 == 0 and on_seg(c, d, b)))


def is_simple_polygon(p: np.ndarray) -> bool:
    m = p.shape[0]
    for i in range(m):
        a, b = p[i], p[(i + 1) % m]
        for j in range(i + 1, m):
            if j == i or (j + 1) % m == i or j == (i + 1) % m:
                continue
            if _segments_cross(a, b, p[j], p[(j + 1) % m]):
                return False
    return True


@traced("irsim.scene.build_ground_model", assumptions=("A1",))
def build_ground_model(regions, background: dict, material_index: dict[str, int], phase: str) -> GroundModel:
    """Validate ground polygons (≥ 3 vertices, simple, non-zero area), orient them CCW (UF-02-09)."""
    out = []
    for i, reg in enumerate(regions):
        key = f"scene.ground.regions[{i}]"
        poly = np.asarray(reg["polygon_m"], dtype=np.float64).reshape(-1, 2)
        if poly.shape[0] < 3:
            raise ConfigError(key, "invalid_polygon", f"{poly.shape[0]} vertices")
        area = _signed_area(poly)
        if abs(area) < 1e-12 or not is_simple_polygon(poly):
            raise ConfigError(key, "invalid_polygon", "zero area or self-intersecting")
        if area < 0:
            poly = poly[::-1].copy()
        if reg["material"] not in material_index:
            raise ConfigError(f"{key}.material", "unknown_material", reg["material"], reg["material"])
        t = float(reg.get("temperature_k", math.nan))
        if phase == "P0" and math.isnan(t):
            raise ConfigError(f"{key}.temperature_k", "missing_temperature", "P0 needs a region temperature")
        if phase == "P0" and is_air(t):
            raise ConfigError(f"{key}.temperature_k", "conflicting_fields", "'air' needs a P1 run")
        out.append(GroundRegion(ro(poly), material_index[reg["material"]], t))
    if background["material"] not in material_index:
        raise ConfigError("scene.ground.background.material", "unknown_material", background["material"],
                          background["material"])
    tb = float(background.get("temperature_k", math.nan))
    if phase == "P0" and math.isnan(tb):
        raise ConfigError("scene.ground.background.temperature_k", "missing_temperature",
                          "P0 needs a background temperature")
    if phase == "P0" and is_air(tb):
        raise ConfigError("scene.ground.background.temperature_k", "conflicting_fields", "'air' needs a P1 run")
    return GroundModel(tuple(out), material_index[background["material"]], tb)


# ------------------------------------------------------------------ UF-02-11
def used_material_names(objects, regions, background_material: str) -> list[tuple[str, str]]:
    """(material, first config key using it) in order of appearance."""
    seen: dict[str, str] = {}
    for i, obj in enumerate(objects):
        for pname, spec in obj["parts"].items():
            seen.setdefault(spec["material"], f"scene.objects[{i}].parts.{pname}.material")
    for i, reg in enumerate(regions):
        seen.setdefault(reg["material"], f"scene.ground.regions[{i}].material")
    seen.setdefault(background_material, "scene.ground.background.material")
    return list(seen.items())


@traced("irsim.scene.assemble_scene")
def assemble_scene(validated: ValidatedIrConfig, log: IrRunLog | None = None
                   ) -> tuple[SceneMesh, GroundModel, tuple[MaterialRecord, ...]]:
    """Objects, ground and the used materials (UF-02-11).

    OBJ objects without mapping_path keep the config-parts path unchanged. USD, glTF and mapped models go
    through IF-12: part conditions by source precedence (UF-12-04) and derived materials (UF-12-05).
    """
    log = log if log is not None else IrRunLog()
    g = validated.get
    objects = tuple(g("scene.objects", ()))
    regions = tuple(g("scene.ground.regions", ()))
    background = {"material": g("scene.ground.background.material")}
    if validated.has("scene.ground.background.temperature_k"):
        background["temperature_k"] = g("scene.ground.background.temperature_k")
    ids = [o["id"] for o in objects]
    dup = sorted({x for x in ids if ids.count(x) > 1})
    if dup:
        raise ConfigError("scene.objects", "duplicate_object_id", f"{dup[0]!r} appears more than once", dup[0])
    records = load_material_records(g("scene.materials_db"))
    aliases = None
    loaded = []
    used: dict[str, str] = {}
    for i, obj in enumerate(objects):
        where = f"scene.objects[{i}]"
        imp = load_model(obj["mesh_path"], key=f"{where}.mesh_path")
        fmt = MODEL_SUFFIXES[Path(obj["mesh_path"]).suffix.lower()]
        v = transform_vertices(imp.raw.vertices, obj.get("axes", "z_up"), obj["scale"], obj["yaw_deg"],
                               obj["pitch_deg"], obj["roll_deg"], obj["position_m"])
        normal, area, keep = face_geometry(v, imp.raw.faces, obj["id"], log)
        sha = model_digest(obj["mesh_path"], f"{where}.mesh_path")
        cfg_parts = {k: check_part_condition(c, f"{where}.parts.{k}") for k, c in (obj.get("parts") or {}).items()}
        info = {"id": obj["id"], "mesh_path": str(obj["mesh_path"]), "format": fmt, "sha256": sha,
                "n_faces": int(imp.raw.faces.shape[0])}
        if fmt == "obj" and obj.get("mapping_path") is None:
            conds = {k: {**c, "origin": "config"} for k, c in cfg_parts.items()}
            face_keys = imp.raw.usemtl
        else:
            irmap = None
            if obj.get("mapping_path") is not None:
                irmap = load_mapping_file(obj["mapping_path"], sha, log)
                info.update(mapping_path=str(obj["mapping_path"]), mapping_sha256=mapping_digest(obj["mapping_path"]))
            if aliases is None:
                aliases = load_material_aliases(g("scene.materials_db"))
            face_keys, conds, report = resolve_parts(imp, irmap, cfg_parts, aliases, area, log, where)
            info["parts"] = report
        if any("thickness_m" in c or "back" in c for c in conds.values()):
            records, part_mat = derive_part_materials(conds, records, where)
        else:
            part_mat = {k: c["material"] for k, c in conds.items()}
        parts_eff = {k: {"material": part_mat[k], **({"temperature_k": c["temperature_k"]}
                                                     if "temperature_k" in c else {})} for k, c in conds.items()}
        for k in parts_eff:
            used.setdefault(parts_eff[k]["material"], f"{where}.parts.{k}.material")
        for k, c in conds.items():
            if "material_map" in c:
                for name in c["material_map"]["lut"].values():
                    used.setdefault(name, f"{where}.parts.{k}.material_map.lut")
        maps_spec = {k: c["material_map"] for k, c in conds.items() if "material_map" in c}
        loaded.append((obj, imp, dataclasses.replace(imp.raw, usemtl=tuple(face_keys)), v, normal, area, keep,
                       parts_eff, info, maps_spec))
    for i, reg in enumerate(regions):
        used.setdefault(reg["material"], f"scene.ground.regions[{i}].material")
    used.setdefault(background["material"], "scene.ground.background.material")
    band, grid = validated.derived.band, validated.derived.spectral
    materials = []
    for idx, (name, where) in enumerate(used.items()):
        rec = records.get(name)
        if rec is None:
            raise ConfigError(where, "unknown_material", f"{name!r} is not in the material DB", name)
        emis = build_emissivity_model(name, rec["infrared"], band, grid)
        brdf = build_brdf_model(name, rec["infrared"].get("brdf"), emis)
        thermal = None
        if validated.phase == "P1" and rec["thermal"] is not None:
            thermal = build_thermal_material(name, rec["thermal"])
        materials.append(MaterialRecord(id=name, index=idx, ir=IrMaterialModel(emis, brdf), thermal=thermal,
                                        source=rec["infrared"]["source"], status=rec["status"],
                                        microwave=rec["microwave"], path=rec["path"]))
    material_index = {m.id: m.index for m in materials}
    verts, faces, normals, areas, mats, objs, parts, temps, part_names, srcf = ([] for _ in range(10))
    v_off = 0
    maps, part_map, src_xyz, src_uv = [], {}, [], []
    for i, (obj, imp, raw, v, normal, area, keep, parts_eff, info, maps_spec) in enumerate(loaded):
        tmap = None
        if obj.get("temperature_map_path") is not None:
            tmap = _load_temperature_map(f"scene.objects[{i}].temperature_map_path", obj["temperature_map_path"])
        spec = {"parts": parts_eff, **({"temperature_k": obj["temperature_k"]} if "temperature_k" in obj else {})}
        m_idx, p_idx, t_k, pnames = face_attributes(i, spec, raw, keep, material_index, validated.phase, tmap)
        if validated.phase == "P1" and imp.double_sided:
            exposed = {k for k, c in parts_eff.items()
                       if (records[c["material"]].get("thermal") or {}).get("back", {}).get("type") == "exposed"}
            two = np.array([(imp.double_sided.get(n, False) or imp.double_sided.get(k, False)) and k not in exposed
                            for n, k in zip(imp.node_path, raw.usemtl)], dtype=bool)[keep]
            if np.any(two & np.isnan(t_k)):
                log.warn("DOUBLE_SIDED_SOLVED", f"object {obj['id']!r}: {int(np.sum(two & np.isnan(t_k)))} double-sided "
                         "faces are solved on one side only")
        verts.append(v)
        faces.append(raw.faces[keep] + v_off)
        normals.append(normal[keep])
        areas.append(area[keep])
        mats.append(m_idx)
        objs.append(np.full(m_idx.shape, i, dtype=np.int16))
        parts.append(p_idx)
        temps.append(t_k)
        part_names.append(pnames)
        src_xyz.append(v[raw.faces])
        src_uv.append(raw.uv)
        for k, spec in maps_spec.items():
            mm = load_material_map(spec, parts_eff[k]["material"], material_index, f"scene.objects[{i}].parts.{k}.material_map")
            part_map[(i, pnames.index(k))] = len(maps)
            maps.append(mm)
            info.setdefault("material_maps", []).append({"part": k, "image": mm.image, "sha256": mm.sha256})
        srcf.append(np.nonzero(keep)[0])
        v_off += v.shape[0]
    if not objects:
        log.warn("EMPTY_SCENE", "no objects; ground only")

    def cat(lst, shape, dtype):
        return ro(np.concatenate(lst).astype(dtype) if lst else np.empty(shape, dtype=dtype))

    mesh = SceneMesh(vertices=cat(verts, (0, 3), np.float64), faces=cat(faces, (0, 3), np.int32),
                     normal=cat(normals, (0, 3), np.float64), area_m2=cat(areas, (0,), np.float64),
                     material_idx=cat(mats, (0,), np.int16), object_idx=cat(objs, (0,), np.int16),
                     part_idx=cat(parts, (0,), np.int16), fixed_temperature_k=cat(temps, (0,), np.float64),
                     object_ids=tuple(ids), part_names=tuple(part_names), src_face=cat(srcf, (0,), np.int32),
                     n_src=tuple(x[-2]["n_faces"] for x in loaded), models=tuple(x[-2] for x in loaded))
    if validated.phase == "P1":
        mesh = subdivide_mesh(mesh, validated.get("thermal.max_facet_m", 1.0))
    if maps:
        mesh = assign_texture_materials(mesh, src_xyz, src_uv, part_map, maps)
    ground = build_ground_model(regions, background, material_index, validated.phase)
    return mesh, ground, tuple(materials)
