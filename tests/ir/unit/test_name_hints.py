"""REQ-026: environment materials in the DB and name hints that suggest a material from a part name."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import write_cube_gltf  # noqa: E402

from irsim.errors import ConfigError  # noqa: E402
from irsim.interop.cli import check_mapping, export_material_catalog, init_mapping, main  # noqa: E402
from irsim.interop.mapping import hint_for, load_name_hints  # noqa: E402
from irsim.scene.materials import load_material_records  # noqa: E402

DB = ("data/materials",)

# Names as Unreal Starter Content, Unity sample assets and common asset packs spell them.
ENGINE_NAMES = {
    "M_Concrete_Tiles": "concrete_wall", "M_Concrete_Poured": "concrete_wall", "MI_Sidewalk_01": "concrete_pavement",
    "M_Brick_Clay_New": "brick_wall", "M_Glass": "glass_window", "Window_Glass_Mat": "glass_window",
    "M_Wood_Pine": "wood_pine", "WoodPlanks": "wood_pine", "M_Rock_Marble_Polished": "marble",
    "M_Roof_Tile": "roof_tile_clay", "RoofShingles": "asphalt_shingle", "M_Metal_Copper": "copper_oxidized",
    "M_Metal_Steel": "steel_galvanized", "Corrugated_Iron": "steel_galvanized", "M_Aluminium": "aluminum_bare",
    "Tire_Rubber": "rubber_black", "M_Asphalt": "asphalt", "Road_Surface": "asphalt", "M_Ground_Dirt": "soil_dry",
    "M_Grass": "grass_green", "DryGrass": "grass_dry", "Leaves_Oak": "foliage_deciduous",
    "M_Spruce_Needles": "foliage_conifer", "M_Water_Lake": "water", "M_Snow": "snow", "M_Bark": "wood_pine",
}


def test_db_hints_suggest_engine_names():
    """Given typical engine material names, When a hint is looked up, Then the expected DB id comes back and
    every hint points at a material that exists."""
    hints = load_name_hints(DB)
    recs = load_material_records(DB)
    assert hints and all(h["material"] in recs for h in hints)
    got = {n: hint_for(n, hints) for n in ENGINE_NAMES}
    assert got == ENGINE_NAMES
    assert hint_for("M_Hologram", hints) is None


def test_environment_materials_are_complete():
    """Every new environment material has band emissivities in [0, 1] and a source; the ones without a
    thermal section say why (they need a fixed temperature)."""
    recs = load_material_records(DB)
    new = {"concrete_wall", "concrete_pavement", "brick_wall", "glass_window", "wood_pine", "marble",
           "roof_tile_clay", "asphalt_shingle", "rubber_black", "copper_bare", "copper_oxidized",
           "steel_galvanized", "water", "snow", "grass_green", "grass_dry", "foliage_deciduous", "foliage_conifer"}
    assert new <= set(recs)
    for mid in new:
        ir = recs[mid]["infrared"]
        assert all(0.0 < ir[b] <= 1.0 for b in ("sw", "mw", "lw")) and ir["source"], mid
    optical_only = {m for m in new if recs[m]["thermal"] is None}
    assert optical_only == {"water", "snow", "grass_green", "grass_dry", "foliage_deciduous", "foliage_conifer"}
    assert recs["copper_bare"]["infrared"]["lw"] < 0.05 < 0.9 < recs["copper_oxidized"]["infrared"]["lw"]


def test_init_uses_hints_and_marks_them(tmp_path):
    glb = write_cube_gltf(tmp_path / "c.glb")
    doc_path = tmp_path / "c.gltf"
    gltf = write_cube_gltf(doc_path)
    d = json.loads(gltf.read_text(encoding="utf-8"))
    d["materials"][0]["name"], d["materials"][1]["name"] = "M_Concrete_Poured", "M_Hologram"
    gltf.write_text(json.dumps(d), encoding="utf-8")
    out = init_mapping(gltf, materials_db=DB)
    text = out.read_text(encoding="utf-8")
    rules = {r["match"]["material"]: r["material"] for r in yaml.safe_load(text)["parts"]}
    assert rules == {"M_Concrete_Poured": "concrete_wall", "M_Hologram": "UNMAPPED"}
    assert 'material: "concrete_wall"  # name hint: check' in text
    rows, ok = check_mapping(gltf, out, DB)
    assert not ok and {r["part"]: r["status"] for r in rows}["M_Hologram"] == "unmapped"
    plain = init_mapping(gltf, tmp_path / "plain.yaml", materials_db=DB, use_hints=False)
    assert "concrete_wall" not in plain.read_text(encoding="utf-8")
    assert main(["init", str(glb), "-o", str(tmp_path / "x.yaml"), "--no-hints"]) == 0


def test_bad_hint_and_catalog(tmp_path):
    db = tmp_path / "db"
    db.mkdir()
    src = Path("data/materials")
    for f in src.glob("*.yaml"):
        (db / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    (db / "bad.yaml").write_text("materials: []\nname_hints:\n  - {pattern: '*x*'}\n", encoding="utf-8")
    with pytest.raises(ConfigError) as e:
        load_name_hints([str(db)])
    assert e.value.violated_rule == "missing_required"
    cat = json.loads(export_material_catalog(tmp_path / "cat.json", DB).read_text(encoding="utf-8"))
    assert cat["name_hints"] == load_name_hints(DB)
