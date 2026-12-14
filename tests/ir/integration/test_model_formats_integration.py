"""OBJ / USD (/ glTF) models through scene assembly and mapping (IR:REQ-021; UF-12-01 ~ 05 chain)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config, write_cube_obj, write_cube_usda  # noqa: E402

pytest.importorskip("pxr")

from irsim.config.validate import validate_ir_config  # noqa: E402
from irsim.errors import ConfigError, IrRunLog  # noqa: E402
from irsim.scenarios import geom_ir0_config  # noqa: E402
from irsim.scene.assembly import assemble_scene  # noqa: E402

PARTS = {"paint": {"material": "paint_black_metal", "temperature_k": 310.0},
         "metal": {"material": "aluminum_bare", "temperature_k": 320.0}}


def _scene(obj, phase="P0", tmp_path=None):
    cfg = p1_config(tmp_path, objects=[obj]) if phase == "P1" else geom_ir0_config("LW0", objects=[obj])
    log = IrRunLog()
    return (*assemble_scene(validate_ir_config(cfg), log), log)


def _faces(mesh, mats):
    v = mesh.vertices[mesh.faces]
    key = [tuple(np.round(np.sort(t, axis=0).ravel(), 9)) for t in v]
    order = np.lexsort(np.array(key).T)
    return v[order], [mats[i].id for i in mesh.material_idx[order]], mesh.area_m2[order]


def test_cube_obj_and_usd_give_the_same_scene(tmp_path):
    obj = {"id": "c", "mesh_path": str(write_cube_obj(tmp_path / "c.obj")), "axes": "z_up", "parts": PARTS,
           "position_m": [5.0, 0.0, 1.0], "yaw_deg": 30.0}
    usd = write_cube_usda(tmp_path / "c.usda", meters_per_unit=0.01, up_axis="Y", translate_m=(2.0, -1.0, 0.5))
    usd_obj = {"id": "c", "mesh_path": str(usd), "position_m": [3.0, 1.0, 0.5], "yaw_deg": 30.0,
               "parts": {"/World/Looks/paint": PARTS["paint"], "/World/Looks/metal": PARTS["metal"]}}
    m0, _, mats0, _ = _scene(obj)
    m1, _, mats1, _ = _scene(usd_obj)
    # same world placement: the USD translate (2, −1, 0.5) is applied before the object yaw, so compare centres
    c0, c1 = m0.vertices.mean(axis=0), m1.vertices.mean(axis=0)
    v0, n0, a0 = _faces(m0, mats0)
    v1, n1, a1 = _faces(m1, mats1)
    assert np.max(np.abs((v0 - c0) - (v1 - c1))) <= 1e-9
    assert n0 == n1 and np.max(np.abs(a1 / a0 - 1)) <= 1e-12
    assert m1.models[0]["format"] == "usd" and {p["origin"] for p in m1.models[0]["parts"]} == {"config"}


def test_mapping_sources_and_derived_thickness(tmp_path):
    usd = write_cube_usda(tmp_path / "t.usda", material_tags={"metal": {"irsim:material": "paint_black_metal"}},
                          simready={"paint": {"base": "steel", "coating": "paint"}})
    db = tmp_path / "db.yaml"
    src = yaml.safe_load(Path("data/materials/irsim_reference.yaml").read_text(encoding="utf-8"))
    src["aliases"] = [{"simready_base": "steel", "simready_coating": "paint", "material": "armor_olive"}]
    db.write_text(yaml.safe_dump(src), encoding="utf-8")
    obj = {"id": "t", "mesh_path": str(usd)}
    cfg = p1_config(tmp_path, objects=[obj])
    cfg["scene"]["materials_db"] = [str(db)]
    mesh, _, mats, log = (*assemble_scene(validate_ir_config(cfg), (lg := IrRunLog())), lg)
    origins = {p["part"]: (p["origin"], p["material"]) for p in mesh.models[0]["parts"]}
    assert origins == {"/World/Looks/paint": ("alias", "armor_olive"),
                       "/World/Looks/metal": ("material_tag", "paint_black_metal")}
    assert "MATERIAL_FROM_ALIAS" in log.codes()
    irmap = tmp_path / "m.yaml"
    irmap.write_text(yaml.safe_dump({"irmap_version": 1, "parts": [
        {"match": {"material": "/World/Looks/paint"}, "material": "armor_olive", "thickness_m": 0.01},
        {"match": {"material": "/World/Looks/m*"}, "material": "armor_olive", "thickness_m": 0.04}]}), encoding="utf-8")
    usd2 = write_cube_usda(tmp_path / "u.usda")
    cfg2 = p1_config(tmp_path, objects=[{"id": "u", "mesh_path": str(usd2), "mapping_path": str(irmap)}])
    v2 = validate_ir_config(cfg2)
    mesh2, _, mats2 = assemble_scene(v2, IrRunLog())
    ids = {m.id for m in mats2}
    assert {"armor_olive@thickness_m=0.01", "armor_olive@thickness_m=0.04"} <= ids
    from irsim.thermal.facets import build_thermal_facets
    from irsim.thermal.model import build_layer_grid
    facets, _ = build_thermal_facets(mesh2, assemble_scene(v2, IrRunLog())[1], 1.0, [-3.0, 3.0, -3.0, 3.0], 4,
                                     np.random.default_rng(0))
    grid = build_layer_grid(facets, mats2, 1)
    by_mat = {m.index: m.id for m in mats2}
    cap = {by_mat[int(facets.material_idx[i])]: grid.C[i].sum() for i in range(facets.n_object)}
    assert cap["armor_olive@thickness_m=0.04"] / cap["armor_olive@thickness_m=0.01"] == pytest.approx(4.0, rel=1e-12)


def test_mapping_errors(tmp_path):
    usd = write_cube_usda(tmp_path / "e.usda")
    with pytest.raises(ConfigError) as ei:
        _scene({"id": "e", "mesh_path": str(usd), "parts": {"/World/Looks/paint": PARTS["paint"]}})
    assert ei.value.violated_rule == "unmapped_part"
    irmap = tmp_path / "a.yaml"
    irmap.write_text(yaml.safe_dump({"irmap_version": 1, "parts": [
        {"match": {"material": "*/paint"}, "material": "blackbody"},
        {"match": {"material": "/World/*"}, "material": "blackbody", "temperature_k": 300.0}]}), encoding="utf-8")
    with pytest.raises(ConfigError) as ei:
        _scene({"id": "e", "mesh_path": str(usd), "mapping_path": str(irmap)})
    assert ei.value.violated_rule == "ambiguous_mapping"
    with pytest.raises(ConfigError) as ei:
        validate_ir_config(geom_ir0_config("LW0", objects=[{"id": "e", "mesh_path": str(usd), "axes": "y_up"}]))
    assert ei.value.violated_rule == "conflicting_fields"


def test_cube_gltf_matches_obj_and_tags_resolve(tmp_path):
    from ir_support import write_cube_gltf
    obj = {"id": "c", "mesh_path": str(write_cube_obj(tmp_path / "c.obj")), "axes": "z_up", "parts": PARTS,
           "position_m": [5.0, 0.0, 1.0], "yaw_deg": 30.0}
    glb = write_cube_gltf(tmp_path / "c.glb", translate_m=(2.0, -1.0, 0.5),
                          material_extras={"paint": {"material": "paint_black_metal", "temperature_k": 310.0}})
    g_obj = {"id": "c", "mesh_path": str(glb), "position_m": [3.0, 1.0, 0.5], "yaw_deg": 30.0,
             "parts": {"metal": PARTS["metal"]}}
    m0, _, mats0, _ = _scene(obj)
    m1, _, mats1, _ = _scene(g_obj)
    v0, n0, a0 = _faces(m0, mats0)
    v1, n1, a1 = _faces(m1, mats1)
    assert np.max(np.abs((v0 - m0.vertices.mean(axis=0)) - (v1 - m1.vertices.mean(axis=0)))) <= 1e-9
    assert n0 == n1 and np.max(np.abs(a1 / a0 - 1)) <= 1e-12
    origins = {p["part"]: p["origin"] for p in m1.models[0]["parts"]}
    assert origins == {"paint": "material_tag", "metal": "config"} and m1.models[0]["format"] == "gltf"
    assert np.array_equal(np.sort(m1.fixed_temperature_k), np.sort(m0.fixed_temperature_k))


def test_double_sided_solved_warning(tmp_path):
    from ir_support import write_cube_gltf
    glb = write_cube_gltf(tmp_path / "d.glb", double_sided=True)
    obj = {"id": "d", "mesh_path": str(glb), "parts": {"paint": {"material": "paint_black_metal"},
                                                        "metal": {"material": "paint_black_metal",
                                                                  "temperature_k": 300.0}}}
    _, _, _, log = _scene(obj, "P1", tmp_path)
    assert "DOUBLE_SIDED_SOLVED" in log.codes()
