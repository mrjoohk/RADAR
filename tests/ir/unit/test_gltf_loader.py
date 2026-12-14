"""UF-12-02 read_gltf_mesh (IR:REQ-021)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import write_cube_gltf, write_cube_obj  # noqa: E402

from irsim.errors import SceneError  # noqa: E402
from irsim.interop.gltf_io import read_gltf_mesh  # noqa: E402
from irsim.scene.mesh import parse_obj  # noqa: E402


def _tri_set(v, f):
    return sorted(tuple(np.round(v[i], 9).tolist() for i in sorted(tri)) for tri in f.tolist())


def _outward(v, f):
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    return bool(np.all(np.einsum("ij,ij->i", n, v[f].mean(axis=1) - v.mean(axis=0)) > 0))


def test_glb_and_gltf_same_mesh(tmp_path):
    ref = parse_obj(write_cube_obj(tmp_path / "c.obj"))
    glb = read_gltf_mesh(write_cube_gltf(tmp_path / "c.glb"))
    b64 = read_gltf_mesh(write_cube_gltf(tmp_path / "b.gltf"))
    ext = read_gltf_mesh(write_cube_gltf(tmp_path / "e.gltf", external_bin=True))
    assert _tri_set(glb.raw.vertices, glb.raw.faces) == _tri_set(ref.vertices, ref.faces)
    for m in (b64, ext):
        assert np.array_equal(m.raw.vertices, glb.raw.vertices) and np.array_equal(m.raw.faces, glb.raw.faces)
    assert glb.raw.usemtl == ("paint",) * 8 + ("metal",) * 4 and set(glb.node_path) == {"/World/Cube"}
    assert glb.native_metric and _outward(glb.raw.vertices, glb.raw.faces)
    assert glb.raw.n_poly == 12 and glb.raw.src_poly.tolist() == list(range(12))


def test_node_transforms_and_winding(tmp_path):
    base = read_gltf_mesh(write_cube_gltf(tmp_path / "a.glb"))
    moved = read_gltf_mesh(write_cube_gltf(tmp_path / "m.glb", translate_m=(10.0, 20.0, 3.0)))
    assert np.max(np.abs(moved.raw.vertices - (base.raw.vertices + [10.0, 20.0, 3.0]))) <= 1e-9
    mat = read_gltf_mesh(write_cube_gltf(tmp_path / "x.glb", translate_m=(10.0, 20.0, 3.0), use_matrix=True))
    assert np.max(np.abs(mat.raw.vertices - moved.raw.vertices)) <= 1e-9
    mirrored = read_gltf_mesh(write_cube_gltf(tmp_path / "r.glb", child_scale=(-1.0, 1.0, 2.0)))
    assert _outward(mirrored.raw.vertices, mirrored.raw.faces)                 # winding flipped with the mirror
    assert np.ptp(mirrored.raw.vertices[:, 2]) == pytest.approx(4.0)
    tagged = read_gltf_mesh(write_cube_gltf(tmp_path / "t.glb", material_extras={"paint": {"material": "armor_olive",
                                                                                             "thickness_m": 0.02}},
                                            node_extras={"temperature_k": 330.0}, double_sided=True))
    assert tagged.material_tags == {"paint": {"material": "armor_olive", "thickness_m": 0.02}}
    assert tagged.node_tags == {"/World/Cube": {"temperature_k": 330.0}}
    assert tagged.double_sided == {"paint": True, "metal": True}


def test_gltf_errors(tmp_path):
    with pytest.raises(SceneError) as ei:
        read_gltf_mesh(write_cube_gltf(tmp_path / "p.glb", mode=1))
    assert ei.value.code == "unsupported_primitive"
    bad = tmp_path / "bad.glb"
    bad.write_bytes(b"nope" + b"\0" * 20)
    with pytest.raises(SceneError) as ei:
        read_gltf_mesh(bad)
    assert ei.value.code == "mesh_unreadable"
    p = write_cube_gltf(tmp_path / "u.gltf")
    doc = json.loads(p.read_text(encoding="utf-8"))
    for change, code in ((lambda d: d["buffers"][0].__setitem__("uri", "../outside.bin"), "mesh_unreadable"),
                         (lambda d: d["buffers"][0].__setitem__("uri", "http://x/y.bin"), "mesh_unreadable"),
                         (lambda d: d.__setitem__("extensionsRequired", ["KHR_draco_mesh_compression"]),
                          "mesh_unreadable"),
                         (lambda d: d["accessors"][1].__setitem__("count", 999), "mesh_index_out_of_range")):
        d = json.loads(json.dumps(doc))
        change(d)
        q = tmp_path / "v.gltf"
        q.write_text(json.dumps(d), encoding="utf-8")
        with pytest.raises(SceneError) as ei:
            read_gltf_mesh(q)
        assert ei.value.code == code
    with pytest.raises(SceneError) as ei:
        read_gltf_mesh(tmp_path / "missing.glb")
    assert ei.value.code == "mesh_unreadable"
