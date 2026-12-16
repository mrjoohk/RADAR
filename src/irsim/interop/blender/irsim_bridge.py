"""irsim ↔ game-engine asset bridge. Runs inside Blender (bpy), not in irsim's Python.

    blender -b --factory-startup --python-exit-code 3 -P irsim_bridge.py -- to-gltf SRC OUT.glb REPORT.json \
        '{"keep_lods": false, "keep_collision": false, "scale": 1.0, "obj_up": "Z"}'
    blender -b --factory-startup --python-exit-code 3 -P irsim_bridge.py -- to-engine RESULT.glb OUT REPORT.json \
        '{"engine": "unity"|"unreal", "scale_k": [LO, HI]}'
    blender ... -- inspect FILE UNUSED REPORT.json '{"faces": true}'

to-gltf reads what Unity and Unreal projects keep as source assets (FBX, glTF/GLB, USD, OBJ, .blend), drops
engine-only helper meshes (Unreal UCX_/UBX_/USP_/UCP_ collision hulls, *_LOD1.. levels) and writes a GLB in
metres, +Y up, one primitive per material, that irsim reads (UF-12-02). Flat custom properties irsim_material,
irsim_temperature_k, irsim_thickness_m, irsim_back (a type name or JSON) or a JSON string property irsim on an
object or material become the glTF extras.irsim tag irsim reads as node and material tags (REQ-021).
FBX and OBJ carry no face-culling flag and Blender imports them two-sided, while Unity and Unreal materials are
one-sided unless set otherwise; so parts from FBX and OBJ are written one-sided (glTF doubleSided false), except
a part tagged as an exposed thin plate (irsim_back = exposed), which irsim solves on both sides. Other sources
keep their own flag (glTF doubleSided, Blender Backface Culling). The report lists the two-sided parts.

to-engine reads an irsim result GLB (UF-12-08: COLOR_0 = (T - lo) / (hi - lo), magenta = no value, and the float
attribute _TEMPERATURE_K) and writes FBX for Unity or Unreal, or GLB. The colour stays as vertex colour (8 bit in
both engines) and the temperature itself goes to a UV map irsim_T (U = T in kelvin, V = 1 if the face has a value)
so an engine material can read it at float precision. glTF keeps no UV map names: in a GLB output irsim_T is
TEXCOORD_0, the only UV set.

Only the Python standard library and bpy are used. The report is JSON; exit code 3 marks a failure.
"""
from __future__ import annotations

import json
import re
import sys
import traceback
from pathlib import Path

import bpy

COLLISION = re.compile(r"^(UCX|UBX|USP|UCP)_", re.IGNORECASE)        # Unreal FBX collision naming
LOD = re.compile(r"_LOD(\d+)$", re.IGNORECASE)                         # Unreal and Unity LOD naming
FLAT = {"irsim_material": "material", "irsim_temperature_k": "temperature_k", "irsim_thickness_m": "thickness_m",
        "irsim_back": "back"}
IMPORT_SUFFIXES = (".fbx", ".glb", ".gltf", ".usd", ".usda", ".usdc", ".usdz", ".obj", ".blend")
NO_CULLING_FLAG = (".fbx", ".obj")                                     # formats without a two-sided flag
NAN_COLOR = (0.5, 0.0, 0.5)


def _strip_dup_suffix(name: str) -> str:
    """Blender renames clashes as name.001; LOD and collision rules look at the name without it."""
    return re.sub(r"\.\d{3}$", "", name)


def _reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _import(src: Path, obj_up: str):
    s = src.suffix.lower()
    if s == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(src), use_custom_props=True, use_custom_props_enum_as_string=True,
                                 use_image_search=False)
    elif s in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(src))
    elif s in (".usd", ".usda", ".usdc", ".usdz"):
        bpy.ops.wm.usd_import(filepath=str(src))
    elif s == ".obj":
        bpy.ops.wm.obj_import(filepath=str(src), up_axis=obj_up, forward_axis="Y" if obj_up == "Z" else "NEGATIVE_Z")
    elif s == ".blend":
        bpy.ops.wm.open_mainfile(filepath=str(src))
    else:
        raise ValueError(f"unsupported input {src.suffix!r}; expected one of {IMPORT_SUFFIXES}")


def _tag_of(idblock) -> dict | None:
    """Collect irsim tag properties of an object or material into one dict; remove the flat ones."""
    tag = {}
    keys = list(idblock.keys())
    if "irsim" in keys:
        raw = idblock["irsim"]
        if isinstance(raw, str):
            tag.update(json.loads(raw))
        elif hasattr(raw, "to_dict"):
            tag.update(raw.to_dict())
        else:
            raise ValueError(f"{idblock.name}: property irsim must be a JSON string or a group")
        del idblock["irsim"]
    for k in keys:
        if k in FLAT:
            v = idblock[k]
            if FLAT[k] == "back" and isinstance(v, str):
                v = json.loads(v) if v.strip().startswith("{") else {"type": v}
            tag[FLAT[k]] = v
            del idblock[k]
    return tag or None


def _exposed(tag: dict | None) -> bool:
    back = (tag or {}).get("back")
    return isinstance(back, dict) and back.get("type") == "exposed"


def _one_sided_by_default(meshes, tags: dict) -> None:
    """Turn Backface Culling on (glTF doubleSided false) except for materials of exposed thin plates."""
    keep = {m for m, t in tags["materials"].items() if _exposed(t)}
    for ob in meshes:
        if _exposed(tags["objects"].get(ob.name)):
            keep |= {s.material.name for s in ob.material_slots if s.material}
    for m in bpy.data.materials:
        m.use_backface_culling = m.name not in keep


def _drop(keep_lods: bool, keep_collision: bool):
    dropped = []
    for ob in list(bpy.data.objects):
        name = _strip_dup_suffix(ob.name)
        reason = None
        if ob.type == "MESH" and not keep_collision and COLLISION.match(name):
            reason = "collision"
        elif ob.type == "MESH" and not keep_lods and LOD.search(name) and int(LOD.search(name).group(1)) > 0:
            reason = "lod"
        if reason:
            dropped.append({"object": ob.name, "reason": reason})
            bpy.data.objects.remove(ob, do_unlink=True)
    return dropped


def _world_bbox():
    import mathutils
    lo, hi = [float("inf")] * 3, [float("-inf")] * 3
    dg = bpy.context.evaluated_depsgraph_get()
    n_tri = 0
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH":
            continue
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        n_tri += len(me.loop_triangles)
        for v in me.vertices:
            w = ev.matrix_world @ mathutils.Vector(v.co)
            for i in range(3):
                lo[i], hi[i] = min(lo[i], w[i]), max(hi[i], w[i])
        ev.to_mesh_clear()
    return lo, hi, n_tri


def to_gltf(src: Path, out: Path, args: dict) -> dict:
    _reset()
    _import(src, args.get("obj_up", "Z"))
    dropped = _drop(args.get("keep_lods", False), args.get("keep_collision", False))
    scale = float(args.get("scale", 1.0))
    if scale != 1.0:
        for ob in bpy.context.scene.objects:
            if ob.parent is None:
                ob.scale = [c * scale for c in ob.scale]
                ob.location = [c * scale for c in ob.location]
        bpy.context.view_layer.update()
    tags = {"objects": {}, "materials": {}}
    for ob in bpy.data.objects:
        t = _tag_of(ob)
        if t:
            ob["irsim"] = t
            tags["objects"][ob.name] = t
    for m in bpy.data.materials:
        t = _tag_of(m)
        if t:
            m["irsim"] = t
            tags["materials"][m.name] = t
    meshes = [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]
    if not meshes:
        raise ValueError(f"{src.name}: no mesh objects left (dropped {len(dropped)})")
    if src.suffix.lower() in NO_CULLING_FLAG:
        _one_sided_by_default(meshes, tags)
    lo, hi, n_tri = _world_bbox()
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_extras=True, export_apply=True,
                              export_yup=True, export_texcoords=True, export_normals=False,
                              export_materials="EXPORT", export_image_format="NONE", export_animations=False,
                              export_skins=False, export_morph=False, export_cameras=False, export_lights=False,
                              use_selection=False)
    mats = sorted({s.material.name for ob in meshes for s in ob.material_slots if s.material})
    return {"command": "to-gltf", "source": str(src), "output": str(out), "dropped": dropped,
            "mesh_objects": sorted(ob.name for ob in meshes), "materials": mats, "tags": tags,
            "double_sided": sorted({s.material.name for ob in meshes for s in ob.material_slots
                                    if s.material and not s.material.use_backface_culling}),
            "triangles": n_tri, "scale_applied": scale,
            "bbox_min_m_zup": lo, "bbox_max_m_zup": hi,        # Blender world = metres, +Z up
            "extent_m": [hi[i] - lo[i] for i in range(3)]}


def _temperature_uv(me, lo: float, hi: float) -> dict:
    """UV map irsim_T: U = T [K], V = 1 where a value exists.

    T comes from the float attribute _TEMPERATURE_K irsim writes; older result files only have the colour,
    which Blender keeps at 8 bit, so T from it is good to (hi - lo) / 255.
    """
    uv = me.uv_layers.new(name="irsim_T")
    att = me.attributes.get("_TEMPERATURE_K")
    col = me.color_attributes.get("Color") or (me.color_attributes[0] if len(me.color_attributes) else None)
    if att is None and col is None:
        raise ValueError(f"{me.name}: no _TEMPERATURE_K or colour (not an irsim result GLB?)")
    n_nan = 0
    for poly in me.polygons:
        for li in poly.loop_indices:
            if att is not None:
                t = float(att.data[li if att.domain == "CORNER" else me.loops[li].vertex_index].value)
                ok = t > 0.0                                     # irsim writes 0 K for "no value"
            else:
                c = col.data[li if col.domain == "CORNER" else me.loops[li].vertex_index].color
                ok = not (abs(c[0] - NAN_COLOR[0]) < 0.01 and c[1] < 0.01 and abs(c[2] - NAN_COLOR[2]) < 0.01)
                t = lo + float(c[0]) * (hi - lo)
            uv.data[li].uv = (t, 1.0) if ok else (0.0, 0.0)
            n_nan += not ok
    return {"mesh": me.name, "corners": len(me.loops), "corners_without_value": n_nan,
            "source": "_TEMPERATURE_K" if att is not None else "colour (8 bit)"}


def to_engine(src: Path, out: Path, args: dict) -> dict:
    engine = args["engine"]
    lo, hi = args["scale_k"]
    _reset()
    bpy.ops.import_scene.gltf(filepath=str(src))
    meshes = [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]
    if not meshes:
        raise ValueError(f"{src.name}: no meshes")
    uv_info = [_temperature_uv(ob.data, lo, hi) for ob in meshes]
    for ob in meshes:
        ob.data.uv_layers.active = ob.data.uv_layers["irsim_T"]
    out.parent.mkdir(parents=True, exist_ok=True)
    s = out.suffix.lower()
    if s == ".fbx":
        common = dict(filepath=str(out), use_selection=False, object_types={"EMPTY", "MESH"}, use_mesh_modifiers=True,
                      mesh_smooth_type="FACE", colors_type="LINEAR", add_leaf_bones=False, bake_anim=False,
                      use_custom_props=True, apply_unit_scale=True)
        if engine == "unity":           # Unity: metres, +Y up, no extra root rotation (Apply Transform)
            bpy.ops.export_scene.fbx(**common, global_scale=1.0, apply_scale_options="FBX_SCALE_UNITS",
                                     axis_forward="-Z", axis_up="Y", bake_space_transform=True)
        elif engine == "unreal":        # Unreal: the importer converts axes and centimetres itself
            bpy.ops.export_scene.fbx(**common, global_scale=1.0, apply_scale_options="FBX_SCALE_NONE",
                                     axis_forward="-Y", axis_up="Z", bake_space_transform=False)
        else:
            raise ValueError(f"engine {engine!r}; expected unity or unreal")
    elif s == ".glb":
        bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_extras=True, export_yup=True,
                                  export_texcoords=True, export_vertex_color="ACTIVE", export_all_vertex_colors=True,
                                  export_image_format="NONE", export_animations=False, use_selection=False)
    else:
        raise ValueError(f"unsupported output {out.suffix!r}; expected .fbx or .glb")
    lo_b, hi_b, n_tri = _world_bbox()
    return {"command": "to-engine", "source": str(src), "output": str(out), "engine": engine,
            "scale_k": [lo, hi], "meshes": uv_info, "triangles": n_tri,
            "bbox_min_m_zup": lo_b, "bbox_max_m_zup": hi_b}


def inspect(src: Path, out: Path, args: dict) -> dict:
    """Import any supported file; world bounding box (metres, +Z up), UV map names and, with faces, every
    polygon's world corners and the temperature UV (irsim_T, or the only UV map: glTF drops UV names)."""
    _reset()
    _import(src, args.get("obj_up", "Z"))
    lo, hi, n_tri = _world_bbox()
    meshes = [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]
    rep = {"command": "inspect", "source": str(src), "bbox_min_m_zup": lo, "bbox_max_m_zup": hi,
           "triangles": n_tri, "mesh_objects": sorted(ob.name for ob in meshes),
           "uv_maps": sorted({uv.name for ob in meshes for uv in ob.data.uv_layers}),
           "materials": sorted({s.material.name for ob in meshes for s in ob.material_slots if s.material})}
    if args.get("faces"):
        faces = []
        for ob in meshes:
            me = ob.data
            uv = me.uv_layers.get("irsim_T") or (me.uv_layers[0] if len(me.uv_layers) == 1 else None)
            for poly in me.polygons:
                corners = [list(ob.matrix_world @ me.vertices[me.loops[li].vertex_index].co)
                           for li in poly.loop_indices]
                faces.append({"corners": corners,
                              "uv": [list(uv.data[li].uv) for li in poly.loop_indices] if uv else None})
        rep["faces"] = faces
    return rep


def main(argv):
    cmd, src, out, report = argv[0], Path(argv[1]), Path(argv[2]), Path(argv[3])
    args = json.loads(argv[4]) if len(argv) > 4 else {}
    result = {"ok": False, "blender": bpy.app.version_string}
    try:
        fn = {"to-gltf": to_gltf, "to-engine": to_engine, "inspect": inspect}[cmd]
        result.update(fn(src, out, args))
        result["ok"] = True
    except Exception as exc:                       # reported to irsim as a JSON error, exit code 3
        result.update({"error": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()})
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=1), encoding="utf-8")
    if not result["ok"]:
        sys.exit(3)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
