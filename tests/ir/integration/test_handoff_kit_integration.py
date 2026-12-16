"""Blender handoff kit (reports/ir/handoff/블렌더 인계작업): the example build passes every completion check and
a deliberately broken asset fails each one it breaks, and the examples render through the irsim thermal chain
(skipped without Blender; skips are not passes)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from irsim.errors import SceneError
from irsim.interop.bridge import find_blender

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "reports" / "ir" / "handoff" / "블렌더 인계작업"
ADDON_PARENT = ROOT / "src" / "irsim" / "interop" / "blender"
BAD = Path(__file__).resolve().parents[1] / "blender" / "make_bad_asset.py"


@pytest.fixture(scope="module")
def blender():
    try:
        return find_blender()
    except SceneError:
        pytest.skip("Blender not installed (set IRSIM_BLENDER)")


@pytest.fixture(scope="module")
def project(blender, tmp_path_factory):
    root = tmp_path_factory.mktemp("kit")
    subprocess.run([str(blender), "-b", "--factory-startup", "--python-exit-code", "3", "-P",
                    str(KIT / "scripts" / "build_example.py"), "--", str(root / "assets"),
                    "--addon-dir", str(ADDON_PARENT)], check=True, capture_output=True, timeout=300)
    subprocess.run([str(blender), "-b", "--factory-startup", "--python-exit-code", "3", "-P", str(BAD), "--",
                    str(root / "assets")], check=True, capture_output=True, timeout=300)
    return root


def check_asset(blender, root, asset_id):
    env = dict(os.environ, IRSIM_BLENDER=str(blender), IRSIM_RADAR=str(ROOT))
    r = subprocess.run([sys.executable, str(KIT / "scripts" / "check_asset.py"), asset_id, "--root", str(root)],
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=600)
    summary = json.loads((root / "assets" / asset_id / "check" / f"{asset_id}.summary.json").read_text("utf-8"))
    return r.returncode, {k[0]: v for k, v in summary["results"].items()}, summary


def test_kit_files_present():
    """Given the kit folder, Then everything the handoff names for the new project is there."""
    for rel in ("AGENTS.md", "README.md", "docs/handoff.md", "scripts/env.ps1", "scripts/build_example.py",
                "scripts/check_mesh.py", "scripts/check_asset.py", "scripts/render_ir.py", "templates/asset.json",
                "reports/material_requests.md"):
        assert (KIT / rel).is_file(), rel
    assert json.loads((KIT / "templates" / "asset.json").read_text("utf-8"))["dimensions_m"]


@pytest.mark.parametrize("asset_id, n_tri, dims", [("example_house_a", 34, (8.0, 6.8, 4.6)),
                                                   ("example_conifer_a", 74, (3.0, 3.0, 7.0))])
def test_example_assets_pass(blender, project, asset_id, n_tri, dims):
    """Given the example build, When check_asset runs, Then criteria 1, 2, 4, 5 (and 6 for the house's two
    FBX files) pass, 3 is left to a person, and the measured size matches asset.json."""
    code, res, summary = check_asset(blender, project, asset_id)
    assert code == 0, res
    assert {k: v["status"] for k, v in res.items()} == {
        "1": "PASS", "2": "PASS", "3": "MANUAL", "4": "PASS", "5": "PASS",
        "6": "PASS" if asset_id == "example_house_a" else "N/A"}
    assert summary["triangles_lod0"] == n_tri and summary["warnings"] == []
    assert tuple(summary["dimensions_m"][a] for a in "xyz") == pytest.approx(dims, abs=1e-3)
    assert (project / "assets" / asset_id / "check" / f"{asset_id}_lw.glb").is_file()


def test_broken_asset_fails_each_check(blender, project):
    """Given touching opposite faces, an inside-out cube, a sliver, an untagged part, a mirrored cube, an open
    plate left double-sided without irsim_back = exposed and wrong dimensions, Then criteria 1, 2, 4 and 5 fail
    and each fault is named."""
    code, res, summary = check_asset(blender, project, "bad_a")
    assert code == 1
    assert {k: res[k]["status"] for k in "1245"} == {"1": "FAIL", "2": "FAIL", "4": "FAIL", "5": "FAIL"}
    assert "M_Untagged" in res["1"]["note"] and "unmapped_part" in res["2"]["note"]
    faces = res["5"]["note"]
    for needle in ("Touch_A/M_TouchA <-> Touch_B/M_TouchB", "Flipped: closed mesh is inside out",
                   "Sliver: 1 face(s)", "Mirror: negative scale", "Plate: part 'M_Plate' is double-sided"):
        assert needle in faces
    assert "x: 9.500 m" in res["4"]["note"] and "y: 7.500 m" in res["4"]["note"]


def test_water_without_temperature_fails(blender, project):
    """Given water with no irsim_temperature_k (irsim-map check prints OK with status no_thermal), Then the kit
    fails criterion 2 and names the part, while the geometry checks pass."""
    code, res, _ = check_asset(blender, project, "bad_b")
    assert code == 1
    assert res["2"]["status"] == "FAIL" and "no_thermal" in res["2"]["note"] and "M_Water" in res["2"]["note"]
    assert {k: res[k]["status"] for k in "145"} == {"1": "PASS", "4": "PASS", "5": "PASS"}


def test_examples_render_in_irsim(blender, project):
    """Given the two example assets, When render_ir.py places them on soil and runs the irsim P1 chain for
    local 00:00 and 12:00, Then every visible part has a temperature, irsim gives no double-sided warning
    (Backface Culling is on except for the exposed canopy), the roof is hotter than the air at noon and
    colder at midnight, and the foliage follows the air temperature."""
    env = dict(os.environ, IRSIM_RADAR=str(ROOT), PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, str(KIT / "scripts" / "render_ir.py"), "example_house_a",
                        "example_conifer_a", "--root", str(project), "--out", "ir_examples"],
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (project / "check" / "ir_examples.png").is_file()
    st = json.loads((project / "check" / "ir_examples.json").read_text("utf-8"))
    assert not [w for w in st["warnings"] if w.startswith("DOUBLE_SIDED_SOLVED")], st["warnings"]
    house, tree = st["assets"]["example_house_a"], st["assets"]["example_conifer_a"]
    base = {k.split("@")[0] for k in house}
    assert {"concrete_wall", "roof_tile_clay", "steel_galvanized", "wood_pine"} <= base     # window faces north
    air, roof = st["air_k"], house["roof_tile_clay"]
    assert roof["12h"]["bt_mean_k"] > air["12h"] + 5.0 and roof["00h"]["bt_mean_k"] < air["00h"]
    for t in ("00h", "12h"):
        assert abs(tree["foliage_conifer"][t]["bt_mean_k"] - air[t]) < 0.5
