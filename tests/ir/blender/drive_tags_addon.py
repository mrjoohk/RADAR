"""Blender-side test driver for the irsim_tags extension (UF-12-17).

    blender -b --factory-startup -P drive_tags_addon.py -- ADDON_PARENT_DIR CATALOG.json OUT_DIR

Registers the extension from its source folder, tags a three-cube scene the way a user would with the
operators (one object keeps a hand-typed id missing from the catalog), previews LWIR emissivity and solar
absorptivity, checks the scene, exports out.glb, out.fbx and out.blend, and writes OUT_DIR/drive.json.
"""
import json
import sys
from pathlib import Path

import bpy

addon_parent, catalog, out_dir = sys.argv[sys.argv.index("--") + 1:][:3]
out = Path(out_dir)
sys.path.insert(0, addon_parent)
import irsim_tags  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
irsim_tags.register()
report = {"catalog_count": irsim_tags.load_catalog(catalog), "catalog_error": irsim_tags._state["error"]}


def cube(name, x, mat_name):
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(x, 0.0, 1.0))
    ob = bpy.context.active_object
    ob.name = name
    m = bpy.data.materials.new(mat_name)
    m.diffuse_color = (0.2, 0.4, 0.6, 1.0)
    ob.data.materials.append(m)
    return ob


hull = cube("Hull", 0.0, "M_Hull")
lid = cube("Lid", 4.0, "M_Lid")
spare = cube("Spare", 8.0, "M_Spare")                      # left untagged on purpose
vl = bpy.context.view_layer


def errors(fn):
    try:
        fn()
        return None
    except (RuntimeError, TypeError) as exc:               # operator ERROR report, or enum not in catalog
        return str(exc).strip().splitlines()[-1]


vl.objects.active = hull
bpy.ops.irsim.set_material(material="armor_olive", target="MATERIAL")
bpy.ops.irsim.set_value(field="thickness_m", value=0.012, target="MATERIAL")
vl.objects.active = lid
bpy.ops.irsim.set_material(material="armor_cover", target="MATERIAL")
bpy.ops.irsim.set_back(back_type="exposed", target="MATERIAL")
bpy.ops.irsim.set_material(material="track", target="OBJECT")               # object tag wins
bpy.ops.irsim.set_back(back_type="convective", t_k=300.0, h_wm2k=5.0, target="OBJECT")
bpy.ops.irsim.set_value(field="temperature_k", value=320.0, target="OBJECT")
report["errors"] = {
    "unknown_material": errors(lambda: bpy.ops.irsim.set_material(material="NONE", target="MATERIAL")),
    "thickness_out_of_range": errors(lambda: bpy.ops.irsim.set_value(field="thickness_m", value=50.0)),
}
report["hint_count"] = len(irsim_tags._state["hints"])
vl.objects.active = spare
bpy.ops.irsim.set_value(field="temperature_k", follow_air=True, air_offset=2.0, target="MATERIAL")
report["air_tag"] = irsim_tags.tag_of(spare.active_material)
bpy.ops.irsim.clear(target="MATERIAL")
report["check_before"] = irsim_tags.check_scene()
bpy.ops.irsim.preview(band="lw")
report["preview_lw"] = {m.name: list(m.diffuse_color) for m in bpy.data.materials}
bpy.ops.irsim.preview(band="alpha")
report["preview_alpha"] = {m.name: list(m.diffuse_color) for m in bpy.data.materials}
bpy.ops.irsim.preview_clear()
report["restored"] = {m.name: list(m.diffuse_color) for m in bpy.data.materials}
report["leftover_preview_props"] = [m.name for m in bpy.data.materials if irsim_tags.ORIG in m.keys()]
vl.objects.active = spare
bpy.ops.irsim.set_material(material="armor_olive", target="MATERIAL")
bpy.ops.irsim.clear(target="MATERIAL")
report["cleared"] = irsim_tags.tag_of(spare.active_material)
spare["irsim_material"] = "old_paint"                      # typed by hand, not in the catalog
brick = cube("Wall", 12.0, "M_Brick_Clay_Old")             # untagged, named like an Unreal material
bpy.ops.irsim.tag_from_names()
report["named"] = irsim_tags._state["named"]
report["named_tag"] = irsim_tags.tag_of(brick.active_material)
for m in bpy.data.materials:                               # Blender's default is off: two-sided in glTF
    m.use_backface_culling = True
report["check_after"] = irsim_tags.check_scene()
bpy.ops.irsim.check()
report["check_panel"] = irsim_tags._state["check"]
bpy.ops.irsim.export_glb(filepath=str(out / "out.glb"))
bpy.ops.export_scene.fbx(filepath=str(out / "out.fbx"), use_custom_props=True, add_leaf_bones=False,
                         bake_anim=False)
bpy.ops.wm.save_as_mainfile(filepath=str(out / "out.blend"))
report["tags"] = {"Hull": irsim_tags.tag_of(hull.active_material),
                  "Lid_material": irsim_tags.tag_of(lid.active_material), "Lid_object": irsim_tags.tag_of(lid)}
irsim_tags.unregister()
(out / "drive.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
