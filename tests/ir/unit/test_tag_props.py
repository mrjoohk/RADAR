"""REQ-025: flat irsim_* custom properties as tags (collect_tag_props, glTF extras) and the material catalog
(UF-12-16)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import write_cube_gltf  # noqa: E402

from irsim.errors import ConfigError  # noqa: E402
from irsim.interop.cli import _band_value, export_material_catalog, main  # noqa: E402
from irsim.interop.gltf_io import read_gltf_mesh  # noqa: E402
from irsim.interop.mapping import collect_tag_props  # noqa: E402
from irsim.scene.materials import load_material_records  # noqa: E402

DB = ("data/materials",)


def test_collect_tag_props_forms():
    """Given the ways Blender and FBX carry tags, When collected, Then one part condition comes out."""
    assert collect_tag_props({"name": "x"}, "w") is None
    assert collect_tag_props("not a dict", "w") is None
    assert collect_tag_props({"irsim_material": "track", "irsim_thickness_m": 0.004, "irsim_back": "exposed"},
                             "w") == {"material": "track", "thickness_m": 0.004, "back": {"type": "exposed"}}
    assert collect_tag_props({"irsim_back": '{"type": "fixed_temp", "t_k": 300}'}, "w") == \
        {"back": {"type": "fixed_temp", "t_k": 300}}
    assert collect_tag_props({"irsim": '{"material": "track"}', "irsim_temperature_k": 320.0}, "w") == \
        {"material": "track", "temperature_k": 320.0}
    assert collect_tag_props({"irsim": {"material": "track"}, "irsim_material": "track"}, "w") == {"material": "track"}


@pytest.mark.parametrize("props,rule", [({"irsim": "{bad json"}, "parse_error"),
                                        ({"irsim": "[1, 2]"}, "type_mismatch"),
                                        ({"irsim_back": "{bad"}, "parse_error"),
                                        ({"irsim": {"material": "a"}, "irsim_material": "b"}, "conflicting_fields")])
def test_collect_tag_props_errors(props, rule):
    with pytest.raises(ConfigError) as e:
        collect_tag_props(props, "m.glb:materials[0].extras")
    assert e.value.violated_rule == rule


def test_gltf_reads_flat_extras(tmp_path):
    """Given a glTF whose material and node extras hold flat irsim_* keys (Blender's own glTF export),
    When it is read, Then they are the same tags as extras.irsim."""
    path = write_cube_gltf(tmp_path / "c.gltf")
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["materials"][0]["extras"] = {"irsim_material": "armor_olive", "irsim_thickness_m": 0.01}
    doc["nodes"][1]["extras"] = {"irsim_material": "track", "irsim_back": "exposed"}
    path.write_text(json.dumps(doc), encoding="utf-8")
    m = read_gltf_mesh(path)
    assert m.material_tags == {"paint": {"material": "armor_olive", "thickness_m": 0.01}}
    assert list(m.node_tags.values()) == [{"material": "track", "back": {"type": "exposed"}}]
    doc["materials"][0]["extras"] = {"irsim_back": "sideways"}
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ConfigError) as e:
        read_gltf_mesh(path)
    assert e.value.violated_rule == "invalid_choice"


def test_material_catalog(tmp_path):
    """Given the material DB, When the catalog is written, Then every id is listed with the preview values."""
    out = export_material_catalog(tmp_path / "cat.json", DB)
    doc = json.loads(out.read_text(encoding="utf-8"))
    recs = load_material_records(DB)
    assert doc["irsim_catalog"] == 1 and [m["id"] for m in doc["materials"]] == sorted(recs)
    assert doc["back_types"][-1] == "exposed"
    assert len(doc["db_sha256"]) == len(list(Path(DB[0]).glob("*.yaml")))
    by_id = {m["id"]: m for m in doc["materials"]}
    for mid in ("armor_olive", "aluminum_bare"):
        for q in ("sw", "mw", "lw"):
            assert by_id[mid]["epsilon"][q] == pytest.approx(_band_value(recs[mid], q), abs=5e-5)
    assert by_id["armor_olive"]["alpha"] == pytest.approx(0.89) and by_id["armor_olive"]["thermal"] is True
    assert by_id["aluminum_bare"]["alpha"] is None and by_id["aluminum_bare"]["thermal"] is False
    assert main(["catalog", "-o", str(tmp_path / "c2.json")]) == 0
    assert main(["catalog", "-o", str(tmp_path / "c3.json"), "--materials-db", str(tmp_path / "none")]) == 1
