"""Blender-side helper for tests: a .blend with irsim tags written the ways a Blender user would.

    blender -b --factory-startup -P make_tagged_blend.py -- OUT.blend

Two 2 m cubes 4 m apart: Hull with material M_Hull (flat property irsim_material = armor_olive) and Lid with
material M_Lid (JSON string property irsim = {"material": "track", "back": {"type": "exposed"},
"thickness_m": 0.004}). The Lid object has a flat property irsim_back = "adiabatic" and irsim_temperature_k.
"""
import json
import sys

import bpy

out = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
for name, x in (("Hull", 0.0), ("Lid", 4.0)):
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(x, 0.0, 1.0))
    ob = bpy.context.active_object
    ob.name = name
    m = bpy.data.materials.new("M_" + name)
    ob.data.materials.append(m)
bpy.data.materials["M_Hull"]["irsim_material"] = "armor_olive"
bpy.data.materials["M_Lid"]["irsim"] = json.dumps({"material": "track", "back": {"type": "exposed"},
                                                   "thickness_m": 0.004})
bpy.data.objects["Lid"]["irsim_back"] = "adiabatic"
bpy.data.objects["Lid"]["irsim_temperature_k"] = 300.0
bpy.ops.wm.save_as_mainfile(filepath=out)
