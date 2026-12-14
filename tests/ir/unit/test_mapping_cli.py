"""UF-12-10 init / check, UF-12-11 preview (IR:REQ-021)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import write_cube_gltf  # noqa: E402

from irsim.errors import ConfigError  # noqa: E402
from irsim.interop.cli import check_mapping, init_mapping, main, preview_materials  # noqa: E402
from irsim.interop.digest import model_digest  # noqa: E402

DB = ["data/materials"]


def test_init_writes_a_loadable_draft(tmp_path):
    glb = write_cube_gltf(tmp_path / "c.glb", material_extras={"metal": {"material": "aluminum_bare"}})
    out = init_mapping(glb, materials_db=DB)
    assert out == tmp_path / "c.irmap.yaml"
    text = out.read_text(encoding="utf-8")
    doc = yaml.safe_load(text)
    assert doc["irmap_version"] == 1 and doc["model"]["sha256"] == model_digest(glb)
    rules = {r["match"]["material"]: r["material"] for r in doc["parts"]}
    assert rules == {"paint": "UNMAPPED", "metal": "aluminum_bare"}
    assert "# 8 faces" in text and "16.0 m2" in text                     # sides: 8 triangles, 4 × 4 m²
    with pytest.raises(ConfigError) as ei:
        init_mapping(glb, materials_db=DB)
    assert ei.value.violated_rule == "output_exists"
    init_mapping(glb, materials_db=DB, force=True)


def test_check_reports_status_and_exit_code(tmp_path, capsys):
    glb = write_cube_gltf(tmp_path / "c.glb")
    draft = init_mapping(glb, materials_db=DB)
    rows, ok = check_mapping(glb, draft, materials_db=DB)
    assert not ok and {r["status"] for r in rows} == {"unmapped"}
    assert main(["check", str(glb), "--mapping", str(draft)]) == 1
    assert "UNMAPPED" in capsys.readouterr().out
    draft.write_text(draft.read_text(encoding="utf-8").replace('material: "UNMAPPED"', 'material: "armor_olive"', 1)
                     .replace('material: "UNMAPPED"', 'material: "no_such"'), encoding="utf-8")
    rows, ok = check_mapping(glb, draft, materials_db=DB)
    status = {r["part"]: r["status"] for r in rows}
    assert status == {"paint": "ok", "metal": "unknown_material"} and not ok
    assert sum(r["area_pct"] for r in rows) == pytest.approx(100.0)
    draft.write_text(draft.read_text(encoding="utf-8").replace('"no_such"', '"aluminum_bare"'), encoding="utf-8")
    rows, ok = check_mapping(glb, draft, materials_db=DB)
    assert ok and {r["part"]: r["status"] for r in rows} == {"paint": "ok", "metal": "no_thermal"}
    assert main(["check", str(glb), "--mapping", str(draft)]) == 0              # no_thermal is a note, not a failure
    bad = tmp_path / "bad.yaml"
    bad.write_text("irmap_version: 1\nparts: [{match: {material: paint}}]\n", encoding="utf-8")
    assert main(["check", str(glb), "--mapping", str(bad)]) == 1
    assert "missing_required" in capsys.readouterr().out


def test_preview_colours_match_material_values(tmp_path):
    from irsim.interop.gltf_io import _accessor, _load_doc
    glb = write_cube_gltf(tmp_path / "c.glb", material_extras={"paint": {"material": "armor_olive"},
                                                               "metal": {"material": "aluminum_bare"}})
    out = preview_materials(glb, None, "lw", tmp_path / "lw.glb", materials_db=DB)
    doc, bufs = _load_doc(out)
    vals = doc["asset"]["extras"]["irsim"]["parts"]
    assert vals["paint"]["material"] == "armor_olive" and vals["paint"]["value"] == pytest.approx(0.95)
    assert vals["metal"]["value"] == pytest.approx(0.05)
    cols = [_accessor(doc, bufs, p["attributes"]["COLOR_0"], "t")[0] for p in doc["meshes"][0]["primitives"]]
    assert np.allclose(cols[0], 0.95, atol=1e-6) and np.allclose(cols[1], 0.05, atol=1e-6)
    alpha = preview_materials(glb, None, "alpha", tmp_path / "a.glb", materials_db=DB)
    doc, bufs = _load_doc(alpha)
    assert doc["asset"]["extras"]["irsim"]["parts"]["metal"]["value"] is None          # no thermal section
    col = _accessor(doc, bufs, doc["meshes"][0]["primitives"][1]["attributes"]["COLOR_0"], "t")[0]
    assert col.tolist() == pytest.approx([1.0, 0.0, 1.0])
    with pytest.raises(ConfigError) as ei:
        preview_materials(glb, None, "xx", tmp_path / "x.glb", materials_db=DB)
    assert ei.value.violated_rule == "invalid_choice"
    assert main(["preview", str(glb), "--quantity", "mw", "-o", str(tmp_path / "m.glb")]) == 0
