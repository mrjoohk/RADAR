"""irsim IR tags — a Blender extension for tagging models with irsim materials (REQ-025, UF-12-17).

Tags are plain custom properties, so they survive .blend, glTF (extras) and FBX (object user properties):

    irsim_material       material id from the irsim material DB
    irsim_temperature_k  fixed temperature [K]
    irsim_thickness_m    first-layer thickness [m]
    irsim_back           back-face condition: a type name, or JSON with its parameters

A tag on an object wins over a tag on its material (irsim: node tag > material tag). The material list
comes from ``irsim-map catalog`` (irsim_materials.json), chosen in the extension preferences.

Panels: Properties ▸ Material ▸ irsim IR, Properties ▸ Object ▸ irsim IR, 3D View ▸ Sidebar ▸ irsim.
The sidebar previews band emissivity or solar absorptivity as viewport colours, tags untagged materials
from their names (catalog name hints, REQ-026), checks the scene and exports a GLB for irsim.

The check also flags a two-sided part: a material with Backface Culling off (glTF doubleSided) whose part is
neither an exposed thin plate (irsim_back = exposed) nor held at a fixed temperature. irsim solves such a part on
one side only (warning DOUBLE_SIDED_SOLVED); turn Backface Culling on, or tag the plate as exposed.
"""
from __future__ import annotations

import fnmatch
import json
import os

import bpy
from bpy.props import EnumProperty, FloatProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

FLAT = ("irsim_material", "irsim_temperature_k", "irsim_thickness_m", "irsim_back")
BACK_TYPES = ("adiabatic", "fixed_temp", "convective", "heat_flux", "exposed")
BANDS = (("lw", "LWIR ε", "Band emissivity, 8-12 µm"), ("mw", "MWIR ε", "Band emissivity, 3-5 µm"),
         ("sw", "SWIR ε", "Band emissivity, 0.9-1.7 µm"), ("alpha", "Solar α", "Solar absorptivity"))
NO_VALUE = (1.0, 0.0, 1.0, 1.0)            # magenta: untagged, unknown id or no value for the band
ORIG = "irsim_preview_orig_color"

_state = {"path": "", "materials": {}, "error": "", "items": [("NONE", "(load a catalog first)", "")], "check": None,
          "hints": [], "named": None}
LABELS = {"irsim_material": "Material", "irsim_temperature_k": "Fixed temp [K]", "irsim_thickness_m": "Thickness [m]",
          "irsim_back": "Back face"}
CHECK_ROWS_SHOWN = 12


# ------------------------------------------------------------------ catalog
def load_catalog(path: str) -> int:
    """Read irsim_materials.json; returns the number of materials. Errors are kept in _state['error']."""
    _state.update(path=path, materials={}, error="", items=[("NONE", "(load a catalog first)", "")], hints=[])
    if not path:
        _state["error"] = "no catalog file set"
        return 0
    try:
        with open(bpy.path.abspath(path), encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError) as exc:
        _state["error"] = f"cannot read catalog: {exc}"
        return 0
    if doc.get("irsim_catalog") != 1 or not isinstance(doc.get("materials"), list):
        _state["error"] = "not an irsim material catalog (irsim_catalog: 1)"
        return 0
    mats = {m["id"]: m for m in doc["materials"]}
    _state["materials"] = mats
    _state["hints"] = [h for h in doc.get("name_hints", []) if h.get("material") in mats]
    _state["items"] = [(mid, mid, _describe(m)) for mid, m in mats.items()]
    return len(mats)


def _describe(m) -> str:
    e = m.get("epsilon", {})
    a = m.get("alpha")
    return (f"ε SW {e.get('sw', 0):.2f} / MW {e.get('mw', 0):.2f} / LW {e.get('lw', 0):.2f}, "
            f"α {'-' if a is None else f'{a:.2f}'}{'' if m.get('thermal') else ', no thermal data'}. "
            f"{m.get('source', '')}")


def _material_items(self, context):
    return _state["items"]


def hint_for(name: str):
    """Catalog name hint for a material name (first matching pattern, case-insensitive), or None."""
    low = name.lower()
    for h in _state["hints"]:
        if fnmatch.fnmatchcase(low, h["pattern"]):
            return h["material"]
    return None


def band_value(material_id: str, band: str):
    m = _state["materials"].get(material_id)
    if m is None:
        return None
    return m.get("alpha") if band == "alpha" else m.get("epsilon", {}).get(band)


# ------------------------------------------------------------------ tag helpers
def tag_of(idblock) -> dict:
    """The flat irsim properties of an object or material as a dict (key without the irsim_ prefix)."""
    out = {}
    for k in FLAT:
        if k in idblock.keys():
            v = idblock[k]
            out[k[6:]] = v if not hasattr(v, "to_dict") else v.to_dict()
    return out


def _target(context, which: str):
    ob = context.object
    if which == "OBJECT":
        return ob
    return ob.active_material if ob is not None else None


def effective_material(ob, mat) -> tuple[str | None, str]:
    """(material id, origin) for the faces of ob that use mat: object tag > material tag > none."""
    if ob is not None and "irsim_material" in ob.keys():
        return str(ob["irsim_material"]), "object"
    if mat is not None and "irsim_material" in mat.keys():
        return str(mat["irsim_material"]), "material"
    return None, "none"


def _tag_value(key: str, ob, mat):
    """Value of a flat irsim_<key> tag on the object, else on the material (object wins), else None."""
    for idb in (ob, mat):
        if idb is not None and f"irsim_{key}" in idb.keys():
            return idb[f"irsim_{key}"]
    return None


def one_sided_only(ob, mat) -> bool:
    """True when faces of ob using mat are two-sided but irsim would solve them on one side only."""
    if mat is None or mat.use_backface_culling:
        return False
    return "exposed" not in str(_tag_value("back", ob, mat) or "") and _tag_value("temperature_k", ob, mat) is None


def check_scene(scene=None) -> list[dict]:
    """One row per (mesh object, material slot): object, material, id, origin,
    status ok|untagged|unknown|double_sided."""
    scene = scene or bpy.context.scene
    rows = []
    for ob in scene.objects:
        if ob.type != "MESH":
            continue
        slots = [s.material for s in ob.material_slots] or [None]
        for mat in slots:
            mid, origin = effective_material(ob, mat)
            status = "untagged" if mid is None else ("ok" if mid in _state["materials"] or not _state["materials"]
                                                     else "unknown")
            if status == "ok" and one_sided_only(ob, mat):
                status = "double_sided"
            rows.append({"object": ob.name, "material": mat.name if mat else "", "id": mid or "",
                         "origin": origin, "status": status})
    return rows


# ------------------------------------------------------------------ preferences
def _on_path(self, context):
    load_catalog(self.catalog_path)


class IRSIM_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    catalog_path: StringProperty(name="Material catalog", subtype="FILE_PATH", update=_on_path,
                                 description="irsim_materials.json written by 'irsim-map catalog'")

    def draw(self, context):
        self.layout.prop(self, "catalog_path")
        _status(self.layout)


def _status(layout):
    if _state["error"]:
        layout.label(text=_state["error"], icon="ERROR")
    else:
        layout.label(text=f"{len(_state['materials'])} materials from {os.path.basename(_state['path'])}",
                     icon="CHECKMARK")


# ------------------------------------------------------------------ operators
TARGETS = (("MATERIAL", "Material", "Active material of the active object"), ("OBJECT", "Object", "Active object"))


class IRSIM_OT_load_catalog(bpy.types.Operator):
    """Load (or reload) the irsim material catalog"""
    bl_idname = "irsim.load_catalog"
    bl_label = "Load catalog"
    filepath: StringProperty(subtype="FILE_PATH", default="")

    def execute(self, context):
        prefs = context.preferences.addons[__package__].preferences
        if self.filepath:
            prefs.catalog_path = self.filepath          # update() loads it
        else:
            load_catalog(prefs.catalog_path)
        if _state["error"]:
            self.report({"ERROR"}, _state["error"])
            return {"CANCELLED"}
        self.report({"INFO"}, f"{len(_state['materials'])} irsim materials")
        return {"FINISHED"}


class IRSIM_OT_set_material(bpy.types.Operator):
    """Tag with an irsim material id"""
    bl_idname = "irsim.set_material"
    bl_label = "Set IR material"
    bl_options = {"REGISTER", "UNDO"}
    bl_property = "material"
    material: EnumProperty(name="Material", items=_material_items)
    target: EnumProperty(items=TARGETS, default="MATERIAL")

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        idb = _target(context, self.target)
        if idb is None:
            self.report({"ERROR"}, f"no active {self.target.lower()}")
            return {"CANCELLED"}
        if self.material not in _state["materials"]:
            self.report({"ERROR"}, f"{self.material!r} is not in the catalog")
            return {"CANCELLED"}
        idb["irsim_material"] = self.material
        return {"FINISHED"}


class IRSIM_OT_set_value(bpy.types.Operator):
    """Set the fixed temperature or the first-layer thickness"""
    bl_idname = "irsim.set_value"
    bl_label = "Set IR value"
    bl_options = {"REGISTER", "UNDO"}
    field: EnumProperty(items=(("temperature_k", "Fixed temperature [K]", ""), ("thickness_m", "Thickness [m]", "")))
    value: FloatProperty(name="Value", min=0.0, precision=4)
    follow_air: bpy.props.BoolProperty(name="Follow air temperature",
                                       description="Weather air temperature of each time plus the offset (P1 runs)")
    air_offset: FloatProperty(name="Offset [K]", default=0.0, min=-50.0, max=50.0)
    target: EnumProperty(items=TARGETS, default="MATERIAL")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        lay = self.layout
        if self.field == "temperature_k":
            lay.prop(self, "follow_air")
            lay.prop(self, "air_offset" if self.follow_air else "value")
        else:
            lay.prop(self, "value")

    def execute(self, context):
        idb = _target(context, self.target)
        if idb is None:
            self.report({"ERROR"}, f"no active {self.target.lower()}")
            return {"CANCELLED"}
        if self.field == "temperature_k" and self.follow_air:          # REQ-027
            off = round(float(self.air_offset), 3)
            idb["irsim_temperature_k"] = "air" if off == 0.0 else f"air{off:+g}"
            return {"FINISHED"}
        lo, hi = (150.0, 2000.0) if self.field == "temperature_k" else (1e-4, 10.0)
        if not lo <= self.value <= hi:
            self.report({"ERROR"}, f"{self.field} must be in [{lo}, {hi}]")
            return {"CANCELLED"}
        idb["irsim_" + self.field] = round(float(self.value), 6)          # FloatProperty is 32 bit
        return {"FINISHED"}


class IRSIM_OT_set_back(bpy.types.Operator):
    """Set the back-face condition (exposed = thin plate open on both sides)"""
    bl_idname = "irsim.set_back"
    bl_label = "Set back face"
    bl_options = {"REGISTER", "UNDO"}
    back_type: EnumProperty(name="Type", items=[(t, t, "") for t in BACK_TYPES], default="exposed")
    t_k: FloatProperty(name="T [K]", default=293.15, min=150.0, max=2000.0)
    h_wm2k: FloatProperty(name="h [W/m²K]", default=10.0, min=0.0)
    q_wm2: FloatProperty(name="q [W/m²]", default=0.0)
    target: EnumProperty(items=TARGETS, default="MATERIAL")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        lay = self.layout
        lay.prop(self, "back_type")
        if self.back_type in ("fixed_temp", "convective"):
            lay.prop(self, "t_k")
        if self.back_type == "convective":
            lay.prop(self, "h_wm2k")
        if self.back_type == "heat_flux":
            lay.prop(self, "q_wm2")

    def execute(self, context):
        idb = _target(context, self.target)
        if idb is None:
            self.report({"ERROR"}, f"no active {self.target.lower()}")
            return {"CANCELLED"}
        params = {"fixed_temp": {"t_k": self.t_k}, "convective": {"t_k": self.t_k, "h_wm2k": self.h_wm2k},
                  "heat_flux": {"q_wm2": self.q_wm2}}.get(self.back_type)
        idb["irsim_back"] = json.dumps({"type": self.back_type, **params}) if params else self.back_type
        return {"FINISHED"}


class IRSIM_OT_clear(bpy.types.Operator):
    """Remove all irsim tags from the target"""
    bl_idname = "irsim.clear"
    bl_label = "Clear IR tags"
    bl_options = {"REGISTER", "UNDO"}
    target: EnumProperty(items=TARGETS, default="MATERIAL")

    def execute(self, context):
        idb = _target(context, self.target)
        if idb is None:
            return {"CANCELLED"}
        for k in FLAT + ("irsim",):
            if k in idb.keys():
                del idb[k]
        return {"FINISHED"}


class IRSIM_OT_preview(bpy.types.Operator):
    """Colour materials by band emissivity or solar absorptivity (grey 0-1, magenta = none)"""
    bl_idname = "irsim.preview"
    bl_label = "Preview IR values"
    band: EnumProperty(name="Band", items=BANDS, default="lw")

    def execute(self, context):
        if not _state["materials"]:
            self.report({"ERROR"}, _state["error"] or "load a catalog first")
            return {"CANCELLED"}
        shadowed = 0
        for mat in bpy.data.materials:
            if ORIG not in mat.keys():
                mat[ORIG] = list(mat.diffuse_color)
            mid, _ = effective_material(None, mat)
            v = band_value(mid, self.band) if mid else None
            mat.diffuse_color = NO_VALUE if v is None else (v, v, v, 1.0)
        for ob in context.scene.objects:
            if ob.type == "MESH" and "irsim_material" in ob.keys():
                shadowed += 1
        for area in (context.screen.areas if context.screen else []):
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.shading.color_type = "MATERIAL"
        msg = f"{self.band}: materials coloured"
        if shadowed:
            msg += f"; {shadowed} object(s) carry their own tag, which wins over the colour shown"
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class IRSIM_OT_preview_clear(bpy.types.Operator):
    """Restore the viewport colours changed by Preview"""
    bl_idname = "irsim.preview_clear"
    bl_label = "Restore colours"

    def execute(self, context):
        for mat in bpy.data.materials:
            if ORIG in mat.keys():
                mat.diffuse_color = tuple(mat[ORIG])
                del mat[ORIG]
        return {"FINISHED"}


class IRSIM_OT_check(bpy.types.Operator):
    """List mesh parts without an irsim material or with an id missing from the catalog"""
    bl_idname = "irsim.check"
    bl_label = "Check tags"

    def execute(self, context):
        rows = check_scene(context.scene)
        bad = [r for r in rows if r["status"] != "ok"]
        _state["check"] = {"n": len(rows), "bad": bad}
        for r in bad:
            print(f"irsim: {r['object']} / {r['material'] or '(no material)'}: {r['status']} {r['id']}")
        if bad:
            self.report({"WARNING"}, f"{len(bad)} of {len(rows)} parts untagged, unknown or two-sided (listed in the sidebar)")
        else:
            self.report({"INFO"}, f"all {len(rows)} parts tagged")
        return {"FINISHED"}


class IRSIM_OT_tag_from_names(bpy.types.Operator):
    """Tag materials that have no irsim_material from their names (catalog name hints). Check the result"""
    bl_idname = "irsim.tag_from_names"
    bl_label = "Tag from names"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        if not _state["materials"]:
            self.report({"ERROR"}, _state["error"] or "load a catalog first")
            return {"CANCELLED"}
        done = []
        for mat in bpy.data.materials:
            if "irsim_material" in mat.keys() or mat.users == 0:
                continue
            mid = hint_for(mat.name)
            if mid:
                mat["irsim_material"] = mid
                done.append((mat.name, mid))
        _state["named"] = done
        self.report({"INFO"}, f"{len(done)} material(s) tagged from their names; check them")
        return {"FINISHED"}


class IRSIM_OT_export_glb(bpy.types.Operator, ExportHelper):
    """Export the scene as a GLB that irsim reads with its tags (metres, +Y up, extras on)"""
    bl_idname = "irsim.export_glb"
    bl_label = "Export GLB for irsim"
    filename_ext = ".glb"
    filter_glob: StringProperty(default="*.glb", options={"HIDDEN"})

    def execute(self, context):
        bpy.ops.irsim.preview_clear()
        bpy.ops.export_scene.gltf(filepath=self.filepath, export_format="GLB", export_extras=True,
                                  export_apply=True, export_yup=True, export_texcoords=True,
                                  export_normals=False, export_materials="EXPORT", export_image_format="NONE",
                                  export_animations=False, export_cameras=False, export_lights=False,
                                  use_selection=False)
        self.report({"INFO"}, f"wrote {self.filepath}")
        return {"FINISHED"}


# ------------------------------------------------------------------ panels
def _draw_tag(layout, idb, which: str):
    if idb is None:
        layout.label(text=f"no active {which.lower()}")
        return
    col = layout.column(align=True)
    for k in FLAT:
        if k in idb.keys():
            row = col.row(align=True)
            split = row.split(factor=0.4, align=True)
            split.label(text=LABELS[k])
            split.prop(idb, f'["{k}"]', text="")
    if not any(k in idb.keys() for k in FLAT):
        col.label(text="No irsim tags")
    if "irsim_material" in idb.keys():
        mid = str(idb["irsim_material"])
        m = _state["materials"].get(mid)
        if m:
            e = m["epsilon"]
            col.label(text=f"ε LW {e['lw']:.2f}  MW {e['mw']:.2f}  SW {e['sw']:.2f}  α "
                           f"{'-' if m.get('alpha') is None else round(m['alpha'], 2)}")
        elif _state["materials"]:
            col.label(text=f"{mid!r} is not in the catalog", icon="ERROR")
    row = layout.row(align=True)
    op = row.operator("irsim.set_material", text="Material", icon="MATERIAL")
    op.target = which
    op = row.operator("irsim.set_value", text="Temp")
    op.target, op.field = which, "temperature_k"
    op = row.operator("irsim.set_value", text="Thick")
    op.target, op.field = which, "thickness_m"
    op = row.operator("irsim.set_back", text="Back")
    op.target = which
    layout.operator("irsim.clear", icon="X").target = which


class IRSIM_PT_material(bpy.types.Panel):
    bl_label = "irsim IR"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "material"

    def draw(self, context):
        _draw_tag(self.layout, _target(context, "MATERIAL"), "MATERIAL")


class IRSIM_PT_object(bpy.types.Panel):
    bl_label = "irsim IR"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "object"

    def draw(self, context):
        self.layout.label(text="An object tag wins over its materials' tags.")
        _draw_tag(self.layout, context.object, "OBJECT")


class IRSIM_PT_sidebar(bpy.types.Panel):
    bl_label = "irsim"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "irsim"

    def draw(self, context):
        lay = self.layout
        _status(lay)
        lay.operator("irsim.load_catalog", icon="FILE_REFRESH")
        row = lay.row(align=True)
        for band, label, _ in BANDS:
            row.operator("irsim.preview", text=label).band = band
        lay.operator("irsim.preview_clear")
        lay.operator("irsim.tag_from_names", icon="SORTALPHA")
        if _state["named"]:
            box = lay.box()
            box.label(text=f"Tagged from names ({len(_state['named'])}):", icon="INFO")
            for name, mid in _state["named"][:CHECK_ROWS_SHOWN]:
                box.label(text=f"{name} → {mid}")
        lay.operator("irsim.check", icon="VIEWZOOM")
        chk = _state["check"]
        if chk is not None:
            box = lay.box()
            if not chk["bad"]:
                box.label(text=f"All {chk['n']} parts tagged", icon="CHECKMARK")
            else:
                box.label(text=f"{len(chk['bad'])} of {chk['n']} parts need attention", icon="ERROR")
                for r in chk["bad"][:CHECK_ROWS_SHOWN]:
                    what = {"untagged": "untagged",
                            "double_sided": "two-sided: Backface Culling on, or back exposed"}.get(
                                r["status"], f"unknown id {r['id']!r}")
                    box.label(text=f"{r['object']} / {r['material'] or '-'}: {what}")
                if len(chk["bad"]) > CHECK_ROWS_SHOWN:
                    box.label(text=f"... {len(chk['bad']) - CHECK_ROWS_SHOWN} more (console)")
        lay.operator("irsim.export_glb", icon="EXPORT")


CLASSES = (IRSIM_Preferences, IRSIM_OT_load_catalog, IRSIM_OT_set_material, IRSIM_OT_set_value, IRSIM_OT_set_back,
           IRSIM_OT_clear, IRSIM_OT_preview, IRSIM_OT_preview_clear, IRSIM_OT_check, IRSIM_OT_tag_from_names,
           IRSIM_OT_export_glb,
           IRSIM_PT_material, IRSIM_PT_object, IRSIM_PT_sidebar)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    addon = bpy.context.preferences.addons.get(__package__)
    if addon is not None and addon.preferences.catalog_path:
        load_catalog(addon.preferences.catalog_path)


def unregister():
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
