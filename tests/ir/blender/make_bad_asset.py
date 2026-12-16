"""Blender-side builder of a deliberately broken asset for the handoff-kit checks (negative control).

    blender -b --factory-startup -P make_bad_asset.py -- ASSETS_DIR

Writes ASSETS_DIR/bad_a/{source/bad_a.blend, export/bad_a.glb, asset.json} with one fault per object:
two cubes whose faces touch back to back, an inside-out cube, a sliver face, an untagged part, a mirrored
cube, water without a temperature, an open plate left double-sided (Backface Culling off) without
irsim_back = exposed, and asset.json dimensions that do not match. Also writes bad_b, a
valid cube next to water without a temperature (irsim-map check passes it as no_thermal; the kit must not).
"""
import json
import sys
from pathlib import Path

import bmesh
import bpy

ROOT = Path(sys.argv[sys.argv.index("--") + 1])


def mat(name, irsim_material=None, culling=True):
    m = bpy.data.materials.new(name)
    m.use_backface_culling = culling
    if irsim_material:
        m["irsim_material"] = irsim_material
    return m


def obj(name, bm, m, scale=(1.0, 1.0, 1.0)):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    ob.scale = scale
    bpy.context.scene.collection.objects.link(ob)
    return ob


def cube(centre):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.translate(bm, verts=bm.verts[:], vec=centre)
    return bm


def save(asset_id, dims):
    d = ROOT / asset_id
    for sub in ("source", "export", "check"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(d / "source" / f"{asset_id}.blend"))
    bpy.ops.export_scene.gltf(filepath=str(d / "export" / f"{asset_id}.glb"), export_format="GLB",
                              export_extras=True, export_apply=True, export_yup=True)
    (d / "asset.json").write_text(json.dumps({"id": asset_id, "category": "building", "dimensions_m": dims}),
                                  encoding="utf-8")


def pond():
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in ((-1.0, 2.0, 0.0), (1.0, 2.0, 0.0), (1.0, 4.0, 0.0), (-1.0, 4.0, 0.0))]
    bm.faces.new(vs)
    obj("Pond", bm, mat("M_Water", "water"))


bpy.ops.wm.read_factory_settings(use_empty=True)
obj("Touch_A", cube((0.0, 0.0, 0.5)), mat("M_TouchA", "concrete_wall"))
obj("Touch_B", cube((0.0, 0.0, 1.5)), mat("M_TouchB", "concrete_wall"))
bm = cube((3.0, 0.0, 0.5))
bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
obj("Flipped", bm, mat("M_Flipped", "brick_wall"))
bm = bmesh.new()
vs = [bm.verts.new(p) for p in ((5.0, 0.0, 0.0), (6.0, 0.0, 0.0), (5.5, 0.0, 1e-7))]
bm.faces.new(vs)
obj("Sliver", bm, mat("M_Sliver", "concrete_wall"))
obj("Untagged", cube((-3.0, 0.0, 0.5)), mat("M_Untagged"))
obj("Mirror", cube((0.0, -3.0, 0.5)), mat("M_Mirror", "concrete_wall"), scale=(-1.0, 1.0, 1.0))
bm = bmesh.new()
vs = [bm.verts.new(p) for p in ((1.0, 1.0, 0.0), (2.0, 1.0, 0.0), (2.0, 1.0, 1.0), (1.0, 1.0, 1.0))]
bm.faces.new(vs)
obj("Plate", bm, mat("M_Plate", "steel_galvanized", culling=False))
pond()
save("bad_a", {"x": 20.0, "y": 7.0, "z": 2.0})

bpy.ops.wm.read_factory_settings(use_empty=True)
obj("Block", cube((0.0, 0.0, 0.5)), mat("M_Block", "concrete_wall"))
pond()
save("bad_b", {"x": 2.0, "y": 4.5, "z": 1.0})
