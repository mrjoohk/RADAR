"""Mesh and tag check for one irsim asset (handoff completion criteria 1, 4 and 5).

Run on the .blend source:
    blender -b --factory-startup assets/<id>/source/<id>.blend -P scripts/check_mesh.py -- \
        --asset assets/<id>/asset.json --out assets/<id>/check/<id>.mesh.json
or on an exported/converted GLB:
    blender -b --factory-startup -P scripts/check_mesh.py -- --glb FILE.glb --asset ... --out ...

Only LOD0 meshes are checked: objects named UCX_/UBX_/USP_/UCP_* (collision) and *_LOD1.. are skipped,
as irsim-map convert does.

FAIL (exit code 1):
  tags      a mesh part (material slot used by faces) without irsim_material on the object, mesh or material
  faces     mirrored object (negative scale); faces with area < 1 mm^2; inconsistent normals on a closed
            mesh; a closed mesh that is inside out; opposite-facing faces closer than 5 mm (touching parts);
            a part whose material has Backface Culling off (glTF doubleSided) without irsim_back = exposed
            or a fixed irsim_temperature_k (irsim would solve it on one side only: DOUBLE_SIDED_SOLVED)
  size      a bounding-box size more than 1 % from asset.json dimensions_m
WARN (exit code 0): scale not applied, origin not at the bottom centre, triangle count different from
asset.json or above the budget of its category.

The touching-face test looks from each face centre, so a small overlap that covers neither centre is missed.
"""
import argparse
import json
import re
import sys

import bmesh
import bpy
from mathutils.bvhtree import BVHTree

COLLISION = re.compile(r"^(UCX|UBX|USP|UCP)_", re.IGNORECASE)
LOD = re.compile(r"_LOD(\d+)$", re.IGNORECASE)
BUDGET = {"vehicle": 20000, "building": 10000, "tree": 5000}
AREA_MIN = 1e-6      # m^2
GAP = 0.005          # m
DIM_TOL = 0.01       # relative
TAG_KEYS = ("irsim_material", "irsim")


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(prog="check_mesh.py")
    ap.add_argument("--glb", help="import this GLB into an empty scene instead of using the open .blend")
    ap.add_argument("--asset", help="asset.json with dimensions_m, triangles_lod0 and category")
    ap.add_argument("--out", help="write the report as JSON here")
    return ap.parse_args(argv)


def base_name(name):
    return re.sub(r"\.\d{3}$", "", name)


def lod0_meshes():
    out = []
    for ob in bpy.context.scene.objects:
        name = base_name(ob.name)
        lod = LOD.search(name)
        if ob.type == "MESH" and not COLLISION.match(name) and not (lod and int(lod.group(1)) > 0):
            out.append(ob)
    return out


def tagged(*ids):
    return any(i is not None and any(k in i for k in TAG_KEYS) for i in ids)


def tag_text(key, *ids):
    """First value of irsim_<key> (or the key inside an 'irsim' JSON tag) on object, mesh or material."""
    for i in ids:
        if i is None:
            continue
        if f"irsim_{key}" in i:
            return str(i[f"irsim_{key}"])
        if "irsim" in i:
            try:
                v = json.loads(str(i["irsim"])).get(key)
            except (ValueError, AttributeError):
                v = None
            if v is not None:
                return json.dumps(v)
    return None


def one_sided_only(ob, mat):
    """True when the part is double-sided but irsim would solve only one side of it."""
    if mat is None or mat.use_backface_culling:
        return False
    back = tag_text("back", ob, ob.data, mat) or ""
    return "exposed" not in back and tag_text("temperature_k", ob, ob.data, mat) is None


def check(asset):
    fails, warns = {"tags": [], "faces": [], "size": []}, []
    deps = bpy.context.evaluated_depsgraph_get()
    verts, polys, normals, centres, owner = [], [], [], [], []
    lo, hi = [float("inf")] * 3, [float("-inf")] * 3
    tris = 0
    obs = lod0_meshes()
    if not obs:
        fails["faces"].append("no LOD0 mesh in the scene")
    for ob in obs:
        mw = ob.matrix_world
        if mw.to_3x3().determinant() < 0:
            fails["faces"].append(f"{ob.name}: negative scale (mirrored); apply transforms")
        elif any(abs(s - 1.0) > 1e-6 for s in mw.to_scale()):
            warns.append(f"{ob.name}: scale {tuple(round(s, 4) for s in mw.to_scale())} not applied")
        bm = bmesh.new()
        bm.from_object(ob, deps)
        bm.transform(mw)
        bm.normal_update()
        if not bm.faces:
            warns.append(f"{ob.name}: no faces")
        slots = [s.material for s in ob.material_slots]
        missing, double = set(), set()
        small = 0
        for f in bm.faces:
            tris += len(f.verts) - 2
            mat = slots[f.material_index] if f.material_index < len(slots) else None
            if not tagged(ob, ob.data, mat):
                missing.add(mat.name if mat else "(no material)")
            if one_sided_only(ob, mat):
                double.add(mat.name)
            if f.calc_area() < AREA_MIN:
                small += 1
            base = len(verts)
            verts.extend(v.co.copy() for v in f.verts)
            polys.append(list(range(base, base + len(f.verts))))
            normals.append(f.normal.copy())
            centres.append(f.calc_center_median())
            owner.append(f"{ob.name}/{mat.name if mat else '-'}")
        for v in bm.verts:
            for k in range(3):
                lo[k], hi[k] = min(lo[k], v.co[k]), max(hi[k], v.co[k])
        for m in sorted(missing):
            fails["tags"].append(f"{ob.name}: part '{m}' has no irsim_material")
        if small:
            fails["faces"].append(f"{ob.name}: {small} face(s) with area < 1 mm^2")
        for m in sorted(double):
            fails["faces"].append(f"{ob.name}: part '{m}' is double-sided (Backface Culling off) without "
                                  "irsim_back = exposed; turn Backface Culling on, or tag it as a thin plate")
        closed = bool(bm.edges) and all(e.is_manifold for e in bm.edges)
        flipped_edges = sum(1 for e in bm.edges if e.is_manifold and not e.is_contiguous)
        if flipped_edges:
            fails["faces"].append(f"{ob.name}: {flipped_edges} edge(s) between faces with opposite winding")
        elif closed and bm.calc_volume(signed=True) < 0:
            fails["faces"].append(f"{ob.name}: closed mesh is inside out (normals point in)")
        bm.free()

    pairs = set()
    if polys:
        bvh = BVHTree.FromPolygons(verts, polys)
        for i, (c, n) in enumerate(zip(centres, normals)):
            for loc, _nrm, j, _d in bvh.find_nearest_range(c, GAP):
                if j is None or j == i or normals[j].dot(n) > -0.9:
                    continue
                v = loc - c
                if (v - v.dot(n) * n).length < 1e-4:
                    pairs.add((min(i, j), max(i, j)))
    if pairs:
        names = sorted({f"{owner[i]} <-> {owner[j]}" for i, j in pairs})
        fails["faces"].append(f"{len(pairs)} pair(s) of opposite faces closer than 5 mm: " + "; ".join(names[:10])
                              + (" ..." if len(names) > 10 else ""))

    dims = [hi[k] - lo[k] for k in range(3)] if obs and verts else [0.0, 0.0, 0.0]
    if verts:
        if abs(lo[2]) > 0.01:
            warns.append(f"origin: lowest point is z = {lo[2]:.3f} m, not 0")
        cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
        if abs(cx) > 0.01 * max(dims[0], 1.0) or abs(cy) > 0.01 * max(dims[1], 1.0):
            warns.append(f"origin: bounding-box centre is at x = {cx:.3f}, y = {cy:.3f} m, not 0")
    if asset:
        spec = asset.get("dimensions_m", {})
        for k, axis in enumerate("xyz"):
            s = spec.get(axis)
            if s and abs(dims[k] - s) > DIM_TOL * s:
                fails["size"].append(f"{axis}: {dims[k]:.3f} m, asset.json {s} m ({100 * (dims[k] - s) / s:+.1f} %)")
        if asset.get("triangles_lod0") not in (None, tris):
            warns.append(f"triangles: {tris}, asset.json says {asset['triangles_lod0']}")
        budget = BUDGET.get(asset.get("category", ""))
        if budget and tris > budget:
            warns.append(f"triangles: {tris} above the {asset['category']} budget {budget}; give the reason")
    return {"objects": [ob.name for ob in obs], "triangles_lod0": tris,
            "dimensions_m": {a: round(d, 4) for a, d in zip("xyz", dims)},
            "fails": fails, "warnings": warns,
            "pass": {k: not v for k, v in fails.items()}}


def main():
    a = parse_args()
    if a.glb:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=a.glb)
    asset = None
    if a.asset:
        with open(a.asset, encoding="utf-8") as fh:
            asset = json.load(fh)
    rep = check(asset)
    rep["source"] = a.glb or bpy.data.filepath
    for k, msgs in rep["fails"].items():
        for m in msgs:
            print(f"FAIL [{k}] {m}")
    for m in rep["warnings"]:
        print(f"WARN {m}")
    d = rep["dimensions_m"]
    print(f"size {d['x']} x {d['y']} x {d['z']} m, {rep['triangles_lod0']} triangles, "
          f"{len(rep['objects'])} LOD0 object(s)")
    ok = all(rep["pass"].values())
    print("RESULT: PASS" if ok else "RESULT: FAIL")
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, indent=1, ensure_ascii=False)
    sys.exit(0 if ok else 1)


main()
