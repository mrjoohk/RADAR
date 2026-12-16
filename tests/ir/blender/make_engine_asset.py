"""Blender-side helper for tests: an OBJ part model → an FBX laid out like a Unity or Unreal source asset.

    blender -b --factory-startup -P make_engine_asset.py -- MODEL.obj OUT.fbx unreal|unity [tag] [plate]

The OBJ is z-up metres with usemtl part names. The FBX gets engine naming: static mesh SM_Model_LOD0 and a
coarser SM_Model_LOD1, Unreal collision hull UCX_SM_Model_00, materials M_<part>, Unreal units (centimetres,
Z-up) or Unity units (metres, Y-up). With tag, the object also gets irsim_thickness_m = 0.02 as a flat user
property (Maya/Max style). With plate, material M_hatch gets irsim_back = exposed (a thin plate). Materials
keep Blender's default Backface Culling (off); FBX carries no culling flag either way.
"""
import sys

import bpy

args = sys.argv[sys.argv.index("--") + 1:]
obj_path, out_path, engine = args[:3]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=obj_path, up_axis="Z", forward_axis="Y")
src = [o for o in bpy.context.scene.objects if o.type == "MESH"]
bpy.context.view_layer.objects.active = src[0]
for o in src:
    o.select_set(True)
if len(src) > 1:
    bpy.ops.object.join()
lod0 = bpy.context.view_layer.objects.active
lod0.name = "SM_Model_LOD0"
for m in lod0.data.materials:
    m.name = "M_" + m.name
lod1 = lod0.copy()
lod1.data = lod0.data.copy()
lod1.name = "SM_Model_LOD1"
bpy.context.collection.objects.link(lod1)
mod = lod1.modifiers.new("decimate", "DECIMATE")
mod.ratio = 0.5
lo = [min(v.co[i] for v in lod0.data.vertices) for i in range(3)]
hi = [max(v.co[i] for v in lod0.data.vertices) for i in range(3)]
bpy.ops.mesh.primitive_cube_add(location=[(a + b) / 2 for a, b in zip(lo, hi)])
ucx = bpy.context.active_object
ucx.name = "UCX_SM_Model_00"
ucx.scale = [(b - a) / 2 for a, b in zip(lo, hi)]
if "tag" in args[3:]:
    lod0["irsim_thickness_m"] = 0.02        # flat user property, as Maya/Max write them into FBX
if "plate" in args[3:]:
    bpy.data.materials["M_hatch"]["irsim_back"] = "exposed"
if engine == "unreal":
    bpy.context.scene.unit_settings.scale_length = 0.01            # centimetres
    for o in bpy.context.scene.objects:
        o.scale = [c * 100 for c in o.scale]
        o.location = [c * 100 for c in o.location]
    bpy.ops.export_scene.fbx(filepath=out_path, use_selection=False, use_custom_props=True,
                             apply_scale_options="FBX_SCALE_UNITS", axis_forward="-Y", axis_up="Z",
                             mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=False)
elif engine == "unity":
    bpy.ops.export_scene.fbx(filepath=out_path, use_selection=False, use_custom_props=True,
                             apply_scale_options="FBX_SCALE_UNITS", axis_forward="-Z", axis_up="Y",
                             bake_space_transform=True, mesh_smooth_type="FACE", add_leaf_bones=False,
                             bake_anim=False)
else:
    raise SystemExit(f"engine {engine!r}")
