"""UF-12-14 / UF-12-15 through a real Blender (skipped when no Blender is found; skips are not passes)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from irsim.errors import ProductError, SceneError
from irsim.interop.bridge import export_engine_results, find_blender, import_engine_model, inspect_engine_file
from irsim.interop.digest import model_digest
from irsim.scene.mesh import load_model

HELPERS = Path(__file__).resolve().parents[1] / "blender"


@pytest.fixture(scope="module")
def blender():
    try:
        return find_blender()
    except SceneError:
        pytest.skip("Blender not installed (set IRSIM_BLENDER)")


def _blender_script(blender, script, *args):
    subprocess.run([str(blender), "-b", "--factory-startup", "--python-exit-code", "3", "-P", str(HELPERS / script),
                    "--", *map(str, args)], check=True, capture_output=True, timeout=300)


def _two_part_obj(path: Path):
    """A 4 x 2 x 1 m box (part hull) with a 1 m square plate on top (part hatch, normal +z). z-up metres."""
    v = [(0, 0, 0), (4, 0, 0), (4, 2, 0), (0, 2, 0), (0, 0, 1), (4, 0, 1), (4, 2, 1), (0, 2, 1),
         (1, 0.5, 1.01), (2, 0.5, 1.01), (2, 1.5, 1.01), (1, 1.5, 1.01)]
    hull = [(1, 4, 3, 2), (5, 6, 7, 8), (1, 2, 6, 5), (2, 3, 7, 6), (3, 4, 8, 7), (4, 1, 5, 8)]
    lines = [f"v {x} {y} {z}" for x, y, z in v] + ["usemtl hull"] + [f"f {a} {b} {c} {d}" for a, b, c, d in hull]
    lines += ["usemtl hatch", "f 9 10 11 12"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _areas(m):
    v = m.raw.vertices[m.raw.faces]
    a = 0.5 * np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1)
    keys = np.asarray(m.raw.usemtl, dtype=object)
    return {k: round(float(a[keys == k].sum()), 6) for k in dict.fromkeys(keys.tolist())}


@pytest.mark.parametrize("engine", ["unreal", "unity"])
def test_engine_fbx_becomes_irsim_glb(blender, tmp_path, engine):
    """Given an Unreal (cm, Z-up) or Unity (m, Y-up) FBX with LOD1, UCX_ hull and a user property, When it is
    converted, Then LOD1 and UCX_ are dropped, part areas and bounds equal the source, the property is a
    node tag, and only the hatch, tagged as an exposed thin plate, stays two-sided."""
    _two_part_obj(tmp_path / "m.obj")
    _blender_script(blender, "make_engine_asset.py", tmp_path / "m.obj", tmp_path / "m.fbx", engine, "tag", "plate")
    rep = import_engine_model(tmp_path / "m.fbx", blender=blender)
    assert {d["reason"] for d in rep["dropped"]} == {"lod", "collision"}
    assert rep["double_sided"] == ["M_hatch"]
    assert rep["materials"] == ["M_hatch", "M_hull"] and rep["warnings"] == []
    out = Path(rep["output"])
    assert out.name == "m.irsim.glb" and Path(str(out) + ".bridge.json").is_file()
    g, o = load_model(out), load_model(tmp_path / "m.obj")
    assert _areas(g) == pytest.approx({"M_" + k: v for k, v in _areas(o).items()}, abs=1e-5)
    np.testing.assert_allclose(g.raw.vertices.min(0), [0, 0, 0], atol=1e-5)
    np.testing.assert_allclose(g.raw.vertices.max(0), [4, 2, 1.01], atol=1e-5)
    hatch = np.asarray(g.raw.usemtl, dtype=object) == "M_hatch"
    v = g.raw.vertices[g.raw.faces[hatch]]
    assert np.all(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])[:, 2] > 0)          # still faces up
    assert g.node_tags == {"/SM_Model_LOD0": {"thickness_m": 0.02}}
    assert g.material_tags["M_hatch"] == {"back": {"type": "exposed"}}
    assert {k: v for k, v in g.double_sided.items() if k.startswith("M_")} == {"M_hatch": True, "M_hull": False}


def test_engine_fbx_parts_are_one_sided(blender, tmp_path):
    """Given an engine FBX whose materials were left two-sided in Blender (FBX has no culling flag), When it is
    converted, Then every part is one-sided, as Unity and Unreal draw it, so irsim gives no DOUBLE_SIDED_SOLVED
    warning for its closed hull."""
    _two_part_obj(tmp_path / "m.obj")
    _blender_script(blender, "make_engine_asset.py", tmp_path / "m.obj", tmp_path / "m.fbx", "unity")
    rep = import_engine_model(tmp_path / "m.fbx", blender=blender)
    assert rep["double_sided"] == []
    g = load_model(rep["output"])
    assert g.double_sided and not any(g.double_sided.values())


def test_blend_tags_and_options(blender, tmp_path):
    """Tags written as flat or JSON custom properties in Blender reach irsim; keep/scale options apply."""
    _blender_script(blender, "make_tagged_blend.py", tmp_path / "t.blend")
    rep = import_engine_model(tmp_path / "t.blend", tmp_path / "t.glb", blender=blender)
    g = load_model(tmp_path / "t.glb")
    assert g.material_tags == {"M_Hull": {"material": "armor_olive"},
                               "M_Lid": {"material": "track", "back": {"type": "exposed"}, "thickness_m": 0.004}}
    assert g.node_tags == {"/Lid": {"back": {"type": "adiabatic"}, "temperature_k": 300.0}}
    assert rep["tags"]["materials"]["M_Hull"] == {"material": "armor_olive"}
    small = import_engine_model(tmp_path / "t.blend", tmp_path / "s.glb", scale=0.001, blender=blender)
    assert max(small["extent_m"]) == pytest.approx(0.006, rel=1e-4)
    assert any("check the source unit" in w for w in small["warnings"])
    np.testing.assert_allclose(load_model(tmp_path / "s.glb").raw.vertices.max(0), [0.005, 0.001, 0.002], atol=1e-7)


def test_keep_lods_and_collision(blender, tmp_path):
    _two_part_obj(tmp_path / "m.obj")
    _blender_script(blender, "make_engine_asset.py", tmp_path / "m.obj", tmp_path / "m.fbx", "unity")
    rep = import_engine_model(tmp_path / "m.fbx", keep_lods=True, keep_collision=True, blender=blender)
    assert rep["dropped"] == []
    assert rep["mesh_objects"] == ["SM_Model_LOD0", "SM_Model_LOD1", "UCX_SM_Model_00"]


def test_unreadable_source_is_tool_failed(blender, tmp_path):
    bad = tmp_path / "bad.fbx"
    bad.write_bytes(b"not an fbx at all")
    with pytest.raises(SceneError) as e:
        import_engine_model(bad, blender=blender)
    assert e.value.code == "tool_failed"


def _fake_run(tmp_path, glb: Path, face: np.ndarray):
    run = tmp_path / "run"
    run.mkdir()
    meta = {"config_hash": "test", "frames": [{"t_utc": "2026-06-12T03:00:00+00:00"}, {"t_utc": "2026-06-12T06:00:00Z"}],
            "scene_models": [{"id": "veh", "format": "gltf", "mesh_path": str(glb), "sha256": model_digest(glb),
                              "n_faces": int(face.shape[1])}]}
    (run / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    np.save(run / "face_temperature_k.npy", face.astype(np.float32))
    return run


@pytest.mark.parametrize("name,engine", [("r.fbx", "unity"), ("r.fbx", "unreal"), ("r.glb", "unreal")])
def test_results_go_back_to_the_engine(blender, tmp_path, name, engine):
    """Given a run on a converted model, When one frame is exported for an engine, Then the file read back has
    the model's geometry and its irsim_T UV equals the face temperature (V = 0 where there is none)."""
    _two_part_obj(tmp_path / "m.obj")
    _blender_script(blender, "make_engine_asset.py", tmp_path / "m.obj", tmp_path / "m.fbx", "unreal")
    glb = Path(import_engine_model(tmp_path / "m.fbx", blender=blender)["output"])
    g = load_model(glb)
    n = g.raw.faces.shape[0]
    rng = np.random.default_rng(1)
    face = np.vstack([np.full(n, 280.0), 290.0 + 40.0 * rng.random(n)])
    face[1, 3] = np.nan
    run = _fake_run(tmp_path, glb, face)
    rep = export_engine_results(run, tmp_path / "out" / name, engine, frame=1, blender=blender)
    side = json.loads(Path(rep["sidecar"]).read_text(encoding="utf-8"))
    assert side["frame_utc"] == "2026-06-12T06:00:00Z" and side["encoding"]["scale_k"][0] < side["encoding"]["scale_k"][1]
    assert not (tmp_path / "out" / "r.irsim_result.glb").exists()
    back = inspect_engine_file(tmp_path / "out" / name, faces=True, blender=blender)
    assert back["triangles"] == n
    tri = np.asarray([f["corners"] for f in back["faces"]])
    uv = np.asarray([f["uv"] for f in back["faces"]])
    cg = g.raw.vertices[g.raw.faces].mean(axis=1)
    j = np.argmin(np.linalg.norm(tri.mean(axis=1)[:, None, :] - cg[None, :, :], axis=2), axis=1)
    np.testing.assert_allclose(tri.mean(axis=1), cg[j], atol=1e-5)
    ref = face[1, j]
    has = np.isfinite(ref)
    assert (~has).sum() == 1
    np.testing.assert_allclose(uv[has, :, 0], np.repeat(ref[has, None], 3, axis=1), atol=1e-3)
    assert np.all(uv[has, :, 1] == 1.0) and np.all(uv[~has, :, 1] == 0.0)


def test_export_refuses_a_changed_model(blender, tmp_path):
    _two_part_obj(tmp_path / "m.obj")
    _blender_script(blender, "make_engine_asset.py", tmp_path / "m.obj", tmp_path / "m.fbx", "unity")
    glb = Path(import_engine_model(tmp_path / "m.fbx", blender=blender)["output"])
    run = _fake_run(tmp_path, glb, np.full((2, load_model(glb).raw.faces.shape[0]), 300.0))
    import_engine_model(tmp_path / "m.fbx", glb, scale=2.0, blender=blender)              # model edited after the run
    with pytest.raises(ProductError) as e:
        export_engine_results(run, tmp_path / "r.fbx", "unity", frame=1, blender=blender)
    assert e.value.code == "model_changed"
