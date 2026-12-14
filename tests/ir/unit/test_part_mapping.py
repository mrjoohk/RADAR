"""UF-12-03 load_mapping_file, UF-12-04 resolve_parts, UF-12-05 derive_part_materials (IR:REQ-021)."""
from __future__ import annotations

import numpy as np
import pytest
import yaml

from irsim.errors import ConfigError, IrRunLog
from irsim.interop.mapping import derive_part_materials, load_mapping_file, resolve_parts
from irsim.scene.mesh import ImportedMesh, RawMesh


def _mesh(pairs):
    """One triangle per (node_path, part_key) pair."""
    n = len(pairs)
    v = np.zeros((3 * n, 3))
    f = np.arange(3 * n, dtype=np.int32).reshape(n, 3)
    raw = RawMesh(v, f, np.arange(n, dtype=np.int32), tuple(p for _, p in pairs), n)
    return ImportedMesh(raw, tuple(nd for nd, _ in pairs))


def _irmap(tmp_path, doc, name="m.yaml"):
    p = tmp_path / name
    p.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return p


def test_load_mapping_file(tmp_path):
    p = _irmap(tmp_path, {"irmap_version": 1, "model": {"sha256": "a" * 64},
                          "parts": [{"match": {"material": "Hull_*"}, "material": "armor_olive", "thickness_m": 0.02},
                                    {"match": {"node": "/T/Deck"}, "material": "armor_olive", "temperature_k": 335.0}],
                          "unmapped": "warn_default", "default_material": "soil_dry"})
    log = IrRunLog()
    m = load_mapping_file(p, "a" * 64, log)
    assert [(r.kind, r.pattern, r.exact) for r in m.rules] == [("material", "Hull_*", False), ("node", "/T/Deck", True)]
    assert m.rules[0].condition == {"material": "armor_olive", "thickness_m": 0.02}
    assert m.unmapped == "warn_default" and m.default_material == "soil_dry" and log.codes() == []
    load_mapping_file(p, "b" * 64, log)
    assert log.codes() == ["MAPPING_MODEL_CHANGED"]
    for doc, rule in (({"irmap_version": 1, "parts": [], "extra": 1}, "unknown_key"),
                      ({"irmap_version": 2, "parts": []}, "out_of_range"),
                      ({"irmap_version": 1, "parts": [{"match": {}, "material": "x"}]}, "shape_mismatch"),
                      ({"irmap_version": 1, "parts": [{"match": {"node": "a", "material": "b"}, "material": "x"}]},
                       "shape_mismatch"),
                      ({"irmap_version": 1, "parts": [{"match": {"node": "a"}}]}, "missing_required"),
                      ({"irmap_version": 1, "parts": [], "unmapped": "warn_default"}, "missing_required"),
                      ({"irmap_version": 1, "parts": [{"match": {"node": "a"}, "material": "x", "thickness_m": 0.0}]},
                       "out_of_range")):
        with pytest.raises(ConfigError) as ei:
            load_mapping_file(_irmap(tmp_path, doc, "bad.yaml"), None, IrRunLog())
        assert ei.value.violated_rule == rule, doc
    with pytest.raises(ConfigError) as ei:
        load_mapping_file(tmp_path / "missing.yaml", None, IrRunLog())
    assert ei.value.violated_rule == "source_unreadable"


def test_precedence_and_origin(tmp_path):
    pairs = [("/n1", "m1"), ("/n2", "m2"), ("/n3", "m3"), ("/n4", "Hull_a"), ("/n5", "m5"), ("/n6", "m6")]
    mesh = _mesh(pairs)
    mesh = ImportedMesh(mesh.raw, mesh.node_path, node_tags={"/n1": {"material": "A"}},
                        material_tags={"m2": {"material": "B"}}, aliases={"m6": ("steel", "paint")})
    irmap = load_mapping_file(_irmap(tmp_path, {"irmap_version": 1, "parts": [
        {"match": {"node": "/n3"}, "material": "C"}, {"match": {"material": "Hull_*"}, "material": "D"}]}), None,
        IrRunLog())
    aliases = [{"simready_base": "steel", "simready_coating": "paint", "material": "F"},
               {"simready_base": "steel", "material": "G"}]
    log = IrRunLog()
    keys, parts, report = resolve_parts(mesh, irmap, {"m5": {"material": "E"}}, aliases, np.ones(6), log)
    got = {k: (parts[k]["material"], parts[k]["origin"]) for k in keys.tolist()}
    assert got == {"/n1": ("A", "node_tag"), "m2": ("B", "material_tag"), "/n3": ("C", "mapping"),
                   "Hull_a": ("D", "mapping"), "m5": ("E", "config"), "m6": ("F", "alias")}
    assert log.codes() == ["MATERIAL_FROM_ALIAS"]
    assert sum(r["area_m2"] for r in report) == pytest.approx(6.0)
    # a higher source wins over a lower one for the same faces
    mesh2 = ImportedMesh(mesh.raw, mesh.node_path, node_tags={"/n1": {"material": "A"}, "/n5": {"material": "Z"}},
                         material_tags={"m2": {"material": "B"}, "Hull_a": {"material": "Y"}},
                         aliases=mesh.aliases)
    keys2, parts2, _ = resolve_parts(mesh2, irmap, {"m5": {"material": "E"}}, aliases, np.ones(6), IrRunLog())
    assert parts2[keys2[4]]["material"] == "Z" and parts2[keys2[3]]["material"] == "Y"


def test_ambiguous_and_unmapped(tmp_path):
    mesh = _mesh([("/a", "Hull_1"), ("/b", "other")])
    amb = load_mapping_file(_irmap(tmp_path, {"irmap_version": 1, "parts": [
        {"match": {"material": "Hull_*"}, "material": "X"}, {"match": {"material": "H*"}, "material": "Y"},
        {"match": {"material": "other"}, "material": "Z"}]}), None, IrRunLog())
    with pytest.raises(ConfigError) as ei:
        resolve_parts(mesh, amb, None, [], np.ones(2), IrRunLog())
    assert ei.value.violated_rule == "ambiguous_mapping"
    exact = load_mapping_file(_irmap(tmp_path, {"irmap_version": 1, "parts": [
        {"match": {"material": "Hull_*"}, "material": "X"}, {"match": {"material": "Hull_1"}, "material": "Y"}]},
        "e.yaml"), None, IrRunLog())
    with pytest.raises(ConfigError) as ei:                         # Hull_1 exact beats the pattern; other is unmapped
        resolve_parts(mesh, exact, None, [], np.ones(2), IrRunLog())
    assert ei.value.violated_rule == "unmapped_part" and "other" in str(ei.value)
    dflt = load_mapping_file(_irmap(tmp_path, {"irmap_version": 1, "parts": [
        {"match": {"material": "Hull_1"}, "material": "Y"}], "unmapped": "warn_default",
        "default_material": "D"}, "d.yaml"), None, IrRunLog())
    log = IrRunLog()
    keys, parts, _ = resolve_parts(mesh, dflt, None, [], np.array([3.0, 1.0]), log)
    assert parts[keys[1]] == {"material": "D", "origin": "default"} and log.codes() == ["UNMAPPED_PARTS_DEFAULTED"]
    assert "25.0%" in log.entries[0][1]


def test_derived_materials():
    base = {"id": "armor", "status": "unvalidated", "infrared": {"source": "s"}, "microwave": None, "path": "db",
            "thermal": {"solar_absorptivity": 0.9, "emissivity_lw": 0.9, "source": "t", "back": {"type": "adiabatic"},
                        "layers": [{"thickness_m": 0.02, "k_wmk": 45, "rho_kgm3": 7850, "cp_jkgk": 475}]}}
    records = {"armor": base, "soil": {**base, "id": "soil", "thermal": None}}
    parts = {"thin": {"material": "armor", "thickness_m": 0.01, "origin": "mapping"},
             "thick": {"material": "armor", "thickness_m": 0.04, "origin": "mapping"},
             "thin2": {"material": "armor", "thickness_m": 0.01, "origin": "config"},
             "hot": {"material": "armor", "back": {"type": "fixed_temp", "t_k": 335.0}, "origin": "mapping"},
             "plain": {"material": "armor", "temperature_k": 300.0, "origin": "mapping"}}
    out, part_mat = derive_part_materials(parts, records)
    assert part_mat["plain"] == "armor" and part_mat["thin"] == part_mat["thin2"] != part_mat["thick"]
    assert out[part_mat["thin"]]["thermal"]["layers"][0]["thickness_m"] == 0.01
    assert out[part_mat["thick"]]["thermal"]["layers"][0]["thickness_m"] == 0.04
    assert out[part_mat["hot"]]["thermal"]["back"] == {"type": "fixed_temp", "t_k": 335.0}
    assert base["thermal"]["layers"][0]["thickness_m"] == 0.02                  # original untouched
    assert part_mat["thin"].startswith("armor@") and "thickness_m=0.01" in out[part_mat["thin"]]["thermal"]["source"]
    with pytest.raises(ConfigError) as ei:
        derive_part_materials({"x": {"material": "soil", "thickness_m": 0.01, "origin": "mapping"}}, records)
    assert ei.value.violated_rule == "missing_required"
    with pytest.raises(ConfigError) as ei:
        derive_part_materials({"x": {"material": "nope", "origin": "mapping"}}, records)
    assert ei.value.violated_rule == "unknown_material"
