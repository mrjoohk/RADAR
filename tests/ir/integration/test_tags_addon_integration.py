"""UF-12-17 irsim_tags Blender extension, driven headless (skipped without Blender; skips are not passes)."""
from __future__ import annotations

import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from irsim.errors import SceneError
from irsim.interop.bridge import find_blender, import_engine_model
from irsim.interop.cli import export_material_catalog
from irsim.scene.materials import load_material_records
from irsim.scene.mesh import load_model

ROOT = Path(__file__).resolve().parents[3]
ADDON = ROOT / "src/irsim/interop/blender/irsim_tags"
DRIVER = Path(__file__).resolve().parents[1] / "blender" / "drive_tags_addon.py"


@pytest.fixture(scope="module")
def blender():
    try:
        return find_blender()
    except SceneError:
        pytest.skip("Blender not installed (set IRSIM_BLENDER)")


@pytest.fixture(scope="module")
def driven(blender, tmp_path_factory):
    out = tmp_path_factory.mktemp("tags")
    cat = export_material_catalog(out / "cat.json", ("data/materials",))
    subprocess.run([str(blender), "-b", "--factory-startup", "--python-exit-code", "3", "-P", str(DRIVER), "--",
                    str(ADDON.parent), str(cat), str(out)], check=True, capture_output=True, timeout=300)
    return out, json.loads((out / "drive.json").read_text(encoding="utf-8"))


def test_operators_write_tags_and_guard_input(driven):
    """Given the catalog, When a user tags with the operators, Then the flat properties hold the choices and
    ids outside the catalog or out-of-range values are refused."""
    _, d = driven
    assert d["catalog_count"] == len(load_material_records(("data/materials",))) and d["catalog_error"] == ""
    assert d["hint_count"] > 20
    assert d["tags"]["Hull"] == {"material": "armor_olive", "thickness_m": 0.012}
    assert d["tags"]["Lid_material"] == {"material": "armor_cover", "back": "exposed"}
    assert d["tags"]["Lid_object"]["material"] == "track" and d["tags"]["Lid_object"]["temperature_k"] == 320.0
    assert json.loads(d["tags"]["Lid_object"]["back"]) == {"type": "convective", "t_k": 300.0, "h_wm2k": 5.0}
    assert "not found" in d["errors"]["unknown_material"]
    assert "thickness_m must be in" in d["errors"]["thickness_out_of_range"]
    assert d["cleared"] == {}
    assert d["air_tag"] == {"temperature_k": "air+2"}                       # REQ-027 follow air


def test_preview_and_check(driven):
    """Preview colours equal the catalog values (magenta when untagged) and are restored; check finds the
    untagged part, the id missing from the catalog and a two-sided part (Backface Culling off, not exposed, no
    fixed temperature; the Lid has a fixed temperature), and the object tag wins over its material."""
    _, d = driven
    assert d["preview_lw"]["M_Hull"][:3] == pytest.approx([0.95] * 3, abs=1e-6)
    assert d["preview_lw"]["M_Lid"][:3] == pytest.approx([0.80] * 3, abs=1e-6)
    assert d["preview_lw"]["M_Spare"] == [1.0, 0.0, 1.0, 1.0]
    assert d["preview_alpha"]["M_Hull"][:3] == pytest.approx([0.89] * 3, abs=1e-6)
    assert all(c == pytest.approx([0.2, 0.4, 0.6, 1.0]) for c in d["restored"].values())
    assert d["leftover_preview_props"] == []
    before = {r["object"]: (r["id"], r["origin"], r["status"]) for r in d["check_before"]}
    assert before == {"Hull": ("armor_olive", "material", "double_sided"), "Lid": ("track", "object", "ok"),
                      "Spare": ("", "none", "untagged")}
    after = {r["object"]: r["status"] for r in d["check_after"]}
    assert after["Spare"] == "unknown" and after["Hull"] == "ok"                  # culling turned on
    assert d["check_panel"]["n"] == 4 and [r["object"] for r in d["check_panel"]["bad"]] == ["Spare"]


def test_tag_from_names(driven):
    """An untagged material named like an engine material gets the hinted id; tagged ones are left alone."""
    _, d = driven
    assert d["named"] == [["M_Brick_Clay_Old", "brick_wall"]]
    assert d["named_tag"] == {"material": "brick_wall"}


@pytest.mark.parametrize("name", ["out.glb", "out.fbx", "out.blend"])
def test_tags_reach_irsim(blender, driven, name):
    """The GLB exported by the extension, and FBX/.blend through the bridge, carry the same tags into irsim."""
    out, _ = driven
    path = out / name
    if name != "out.glb":
        path = Path(import_engine_model(path, out / (name + ".glb"), blender=blender)["output"])
    m = load_model(path)
    assert m.material_tags == {"M_Hull": {"material": "armor_olive", "thickness_m": 0.012},
                               "M_Lid": {"material": "armor_cover", "back": {"type": "exposed"}},
                               "M_Brick_Clay_Old": {"material": "brick_wall"}}
    assert m.node_tags == {"/Lid": {"material": "track", "temperature_k": 320.0,
                                    "back": {"type": "convective", "t_k": 300.0, "h_wm2k": 5.0}},
                           "/Spare": {"material": "old_paint"}}


def test_extension_package(blender, tmp_path):
    """Blender accepts the manifest and builds an installable zip."""
    r = subprocess.run([str(blender), "--command", "extension", "build", "--source-dir", str(ADDON), "--output-dir",
                        str(tmp_path)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    (z,) = tmp_path.glob("irsim_tags-*.zip")
    assert {"__init__.py", "blender_manifest.toml"} <= set(zipfile.ZipFile(z).namelist())
