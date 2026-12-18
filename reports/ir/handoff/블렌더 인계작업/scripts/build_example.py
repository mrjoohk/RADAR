"""Example asset build script: a small house and a conifer, made from scratch with bpy.

    blender -b --python-exit-code 3 -P scripts/build_example.py -- assets

Writes, for each asset id, assets/<id>/source/<id>.blend, assets/<id>/export/<id>.glb (through the
irsim_tags extension), assets/<id>/asset.json and, for the house, the Unity and Unreal FBX files.
Copy it as scripts/build_<asset>.py and change the geometry. It shows the handoff rules:
  - one material slot per thermally different part, named M_<Part>, each tagged with irsim_material;
  - a closed wall/roof volume with the window and door as faces of that volume (no overlapping faces);
  - a thin plate (porch canopy) as one face with irsim_back = exposed and its thickness;
  - foliage with irsim_temperature_k = "air" (no thermal data for vegetation);
  - Backface Culling on for every material except the thin plate (glTF doubleSided follows it);
  - origin at the bottom centre, metres, Z up, transforms applied.

--addon-dir DIR loads irsim_tags from DIR (the folder that contains irsim_tags) instead of the installed
extension; RADAR's tests use it.
"""
import json
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(argv[0])
if "--addon-dir" in argv:
    sys.path.insert(0, argv[argv.index("--addon-dir") + 1])
    import irsim_tags  # noqa: E402
    irsim_tags.register()
if not hasattr(bpy.ops.irsim, "export_glb"):
    raise SystemExit("the irsim_tags extension is not enabled; do not use --factory-startup")


def reset():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials):
        for item in list(coll):
            coll.remove(item)


def material(name, irsim_material, **tags):
    m = bpy.data.materials.new(name)
    m["irsim_material"] = irsim_material
    # glTF doubleSided = Backface Culling off. Only a thin plate solved on both sides stays double-sided.
    m.use_backface_culling = tags.get("back") != "exposed"
    for k, v in tags.items():
        m["irsim_" + k] = v
    return m


def mesh_object(name, bm, mats):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def inset_to(bm, face, xs, zs):
    """Inset a vertical wall face; the original face becomes the inner one, moved to the rectangle xs x zs."""
    bmesh.ops.inset_individual(bm, faces=[face], thickness=0.2, depth=0.0)
    c = face.calc_center_median()
    for v in face.verts:
        v.co.x = xs[0] if v.co.x < c.x else xs[1]
        v.co.z = zs[0] if v.co.z < c.z else zs[1]
    return face


def house():
    """8 x 6 m single-storey house, walls 3 m, gable roof ridge at 4.6 m along x."""
    walls = material("M_Walls", "concrete_wall")
    roof = material("M_Roof", "roof_tile_clay")
    window = material("M_Window", "glass_window")
    door = material("M_Door", "wood_pine")
    bm = bmesh.new()
    profile = [(-3.0, 0.0), (3.0, 0.0), (3.0, 3.0), (0.0, 4.6), (-3.0, 3.0)]          # (y, z)
    left = [bm.verts.new((-4.0, y, z)) for y, z in profile]
    right = [bm.verts.new((4.0, y, z)) for y, z in profile]
    bm.faces.new(list(reversed(left)))                                                 # x = -4 end, faces -x
    bm.faces.new(right)                                                                # x = +4 end, faces +x
    sides = {}
    for i in range(5):
        j = (i + 1) % 5
        sides[i] = bm.faces.new((left[i], left[j], right[j], right[i]))
    bm.normal_update()
    for i, f in sides.items():
        f.material_index = 1 if i in (2, 3) else 0                                      # roof slopes
    # window on the +y wall, door on the -y wall (faces 1 and 4 of the profile ring)
    wall_py = next(f for f in bm.faces if f.normal.y > 0.9)
    wall_my = next(f for f in bm.faces if f.normal.y < -0.9)
    inset_to(bm, wall_py, (-1.0, 1.0), (1.0, 2.0)).material_index = 2
    inset_to(bm, wall_my, (1.5, 2.5), (0.15, 2.25)).material_index = 3
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh_object("SM_ExampleHouse_LOD0", bm, [walls, roof, window, door])
    # porch canopy over the door: a thin steel plate, one face, back exposed
    canopy = material("M_Canopy", "steel_galvanized", back="exposed", thickness_m=0.002)
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in ((1.2, -3.0, 2.45), (2.8, -3.0, 2.45), (2.8, -3.8, 2.45), (1.2, -3.8, 2.45))]
    plate = bm.faces.new(list(reversed(vs)))
    bm.normal_update()
    if plate.normal.z < 0:                                   # the plate faces up
        plate.normal_flip()
    mesh_object("SM_ExampleHouse_Canopy_LOD0", bm, [canopy])
    for ob in bpy.context.scene.objects:                     # centre the bounding box (canopy sticks out 0.8 m)
        ob.data.transform(Matrix.Translation((0.0, 0.4, 0.0)))
    return {"title": "Example concrete house", "category": "building",
            "dimensions_m": {"x": 8.0, "y": 6.8, "z": 4.6},
            "hot_parts": [], "assumptions": ["roof tiles modelled as the closed roof surface (no overhang)"],
            "enclosure_parts": ["M_Walls", "M_Roof", "M_Window", "M_Door"]}


def conifer():
    """7 m conifer: pine trunk and a foliage cone that follows the air temperature."""
    trunk = material("M_Trunk", "wood_pine")
    leaves = material("M_Foliage", "foliage_conifer", temperature_k="air")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.15, radius2=0.12, depth=2.0)
    bmesh.ops.translate(bm, verts=bm.verts[:], vec=(0.0, 0.0, 1.0))
    mesh_object("SM_ExampleConifer_Trunk_LOD0", bm, [trunk])
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=1.5, radius2=0.0, depth=5.5)
    bmesh.ops.translate(bm, verts=bm.verts[:], vec=(0.0, 0.0, 1.5 + 2.75))
    mesh_object("SM_ExampleConifer_Foliage_LOD0", bm, [leaves])
    return {"title": "Example conifer", "category": "tree",
            "dimensions_m": {"x": 3.0, "y": 3.0, "z": 7.0},
            "hot_parts": [], "assumptions": ["needles follow the air temperature (no thermal model)"]}


def write(asset_id, spec, engine_fbx=False):
    d = OUT / asset_id
    for sub in ("source", "export", "check"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    tris, parts = 0, []
    for ob in bpy.context.scene.objects:
        tris += sum(len(p.vertices) - 2 for p in ob.data.polygons)
        for m in ob.data.materials:
            parts.append({"material_slot": m.name, "irsim_material": m["irsim_material"],
                          "note": ", ".join(f"{k}={m[k]}" for k in m.keys() if k.startswith("irsim_")
                                            and k != "irsim_material")})
    bpy.ops.wm.save_as_mainfile(filepath=str(d / "source" / f"{asset_id}.blend"))
    bpy.ops.irsim.export_glb(filepath=str(d / "export" / f"{asset_id}.glb"))
    if engine_fbx:
        common = dict(use_custom_props=True, apply_scale_options="FBX_SCALE_UNITS", object_types={"MESH"})
        bpy.ops.export_scene.fbx(filepath=str(d / "export" / f"{asset_id}_unity.fbx"), axis_forward="-Z",
                                 axis_up="Y", bake_space_transform=True, **common)
        bpy.ops.export_scene.fbx(filepath=str(d / "export" / f"{asset_id}_unreal.fbx"), axis_forward="-Y",
                                 axis_up="Z", **common)
    meta = {"id": asset_id, **spec, "triangles_lod0": tris, "parts": parts,
            "made_by": "scripts/build_example.py", "blender": bpy.app.version_string,
            "provenance": "original", "license": "project internal"}
    (d / "asset.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {d}")


reset()
write("example_house_a", house(), engine_fbx=True)
reset()
write("example_conifer_a", conifer())
