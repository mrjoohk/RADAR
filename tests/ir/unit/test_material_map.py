"""UF-12-12 load_material_map, UF-12-13 assign_texture_materials, UV readers (IR:REQ-023)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import write_cube_gltf, write_index_png, write_textured_plate_obj  # noqa: E402

pytest.importorskip("PIL")

from irsim.errors import ConfigError  # noqa: E402
from irsim.interop.texture import assign_texture_materials, load_material_map  # noqa: E402
from irsim.scene.mesh import parse_obj  # noqa: E402

IDX = {"blackbody": 0, "gray_0p7": 1, "soil_dry": 2}


def test_load_map_index_and_rgb(tmp_path):
    from PIL import Image
    m = load_material_map({"image": str(write_index_png(tmp_path / "a.png", [[0, 1, 7]])),
                           "lut": {0: "blackbody", 1: "gray_0p7"}}, "soil_dry", IDX)
    assert m.texel_material.tolist() == [[0, 1, 2]] and len(m.sha256) == 64
    assert m.materials == ("blackbody", "gray_0p7", "soil_dry")
    rgb = tmp_path / "c.png"
    Image.fromarray(np.array([[[255, 0, 0], [0, 128, 255]]], dtype=np.uint8), mode="RGB").save(rgb)
    m2 = load_material_map({"image": str(rgb), "lut": {"#FF0000": "gray_0p7"}}, "blackbody", IDX)
    assert m2.texel_material.tolist() == [[1, 0]]
    for spec, rule in (({"image": str(tmp_path / "missing.png"), "lut": {0: "blackbody"}}, "source_unreadable"),
                       ({"image": str(rgb), "lut": {"red": "blackbody"}}, "type_mismatch"),
                       ({"image": str(rgb), "lut": {-1: "blackbody"}}, "type_mismatch"),
                       ({"image": str(rgb), "lut": {"#ff0000": "nope"}}, "unknown_material"),
                       ({"image": str(rgb)}, "missing_required")):
        with pytest.raises(ConfigError) as ei:
            load_material_map(spec, "blackbody", IDX)
        assert ei.value.violated_rule == rule, spec


def test_lookup_orientation_and_wrap(tmp_path):
    m = load_material_map({"image": str(write_index_png(tmp_path / "q.png", [[0, 1], [2, 3]])),
                           "lut": {0: "blackbody", 1: "gray_0p7", 2: "soil_dry", 3: "blackbody"}}, "blackbody",
                          IDX)
    uv = np.array([[0.25, 0.75], [0.75, 0.75], [0.25, 0.25], [1.25, 0.75], [-0.25, -0.25]])
    assert m.lookup(uv).tolist() == [0, 1, 2, 0, 1]                        # row 0 is v = 1; repeat outside [0, 1)


def test_uv_from_loaders(tmp_path):
    raw = parse_obj(write_textured_plate_obj(tmp_path / "p.obj", half=1.0))
    assert raw.uv.shape == (2, 3, 2)
    v = raw.vertices[raw.faces]
    assert np.allclose(raw.uv[..., 0], (v[..., 1] + 1) / 2) and np.allclose(raw.uv[..., 1], (v[..., 0] + 1) / 2)
    assert parse_obj(write_textured_plate_obj(tmp_path / "n.obj", with_uv=False)).uv is None
    from irsim.interop.gltf_io import read_gltf_mesh
    p = write_cube_gltf(tmp_path / "c.gltf")
    doc = json.loads(p.read_text(encoding="utf-8"))
    import base64
    head, _, payload = doc["buffers"][0]["uri"].partition(",")
    blob = base64.b64decode(payload)
    uv = np.tile(np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 0.25], [0.0, 1.0]], dtype=np.float32), (2, 1))
    off = len(blob)
    blob += uv.tobytes()
    doc["buffers"][0] = {"byteLength": len(blob), "uri": head + "," + base64.b64encode(blob).decode()}
    doc["bufferViews"].append({"buffer": 0, "byteOffset": off, "byteLength": uv.nbytes})
    doc["accessors"].append({"bufferView": len(doc["bufferViews"]) - 1, "componentType": 5126, "count": 8,
                             "type": "VEC2"})
    for prim in doc["meshes"][0]["primitives"]:
        prim["attributes"]["TEXCOORD_0"] = len(doc["accessors"]) - 1
    p.write_text(json.dumps(doc), encoding="utf-8")
    g = read_gltf_mesh(p)
    corner = g.raw.faces[0, 0] % 8                                         # vertex index inside its primitive
    assert np.allclose(g.raw.uv[0, 0], [uv[corner, 0], 1.0 - uv[corner, 1]])   # glTF v runs downwards


def test_usd_st_primvar(tmp_path):
    pytest.importorskip("pxr")
    from pxr import Sdf, Usd, UsdGeom, Vt
    from irsim.interop.usd_io import read_usd_mesh
    for interp in ("vertex", "faceVarying"):
        path = tmp_path / f"{interp}.usda"
        st = Usd.Stage.CreateNew(str(path))
        UsdGeom.SetStageMetersPerUnit(st, 1.0)
        UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.z)
        mesh = UsdGeom.Mesh.Define(st, "/P")
        mesh.CreatePointsAttr(Vt.Vec3fArray([(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0)]))
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray([4]))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray([0, 1, 2, 3]))
        pv = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                     UsdGeom.Tokens.vertex if interp == "vertex"
                                                     else UsdGeom.Tokens.faceVarying)
        pv.Set(Vt.Vec2fArray([(0, 0), (1, 0), (1, 1), (0, 1)]))
        st.GetRootLayer().Save()
        m = read_usd_mesh(path)
        v = m.raw.vertices[m.raw.faces]
        assert np.allclose(m.raw.uv, v[..., :2] / 2.0), interp


def test_subdivided_faces_keep_uv(tmp_path):
    from irsim.scene.thermal_scene import subdivide_mesh
    from irsim.types import SceneMesh
    v = np.array([[0.0, 0, 0], [8, 0, 0], [0, 8, 0]])
    f = np.array([[0, 1, 2]], dtype=np.int32)
    mesh = SceneMesh(v, f, np.array([[0.0, 0, 1]]), np.array([32.0]), np.array([0], np.int16),
                     np.array([0], np.int16), np.array([0], np.int16), np.array([np.nan]), ("a",), (("p",),),
                     src_face=np.array([0], np.int32), n_src=(1,))
    fine = subdivide_mesh(mesh, 2.0)
    mmap = load_material_map({"image": str(write_index_png(tmp_path / "s.png", [[0, 1]])),
                              "lut": {0: "blackbody", 1: "gray_0p7"}}, "soil_dry", IDX)
    src_uv = (v[f] / 8.0)[..., :2]                                          # u = x/8, v = y/8
    out = assign_texture_materials(fine, [v[f]], [src_uv], {(0, 0): 0}, [mmap])
    tex = out.texture
    corners = out.vertices[out.faces]
    assert np.allclose(tex.corner_uv, corners[..., :2] / 8.0) and tex.face_map.tolist() == [0] * out.n_faces
    centre_u = corners[..., 0].mean(axis=1) / 8.0
    assert np.array_equal(out.material_idx, np.where(centre_u < 0.5, 0, 1).astype(np.int16))
    pts = np.array([[1.0, 1.0, 0.0], [5.0, 1.0, 0.0]])
    face = np.array([np.argmin(np.linalg.norm(corners.mean(axis=1) - p, axis=1)) for p in pts])
    assert tex.sample_material(face, pts, out.vertices, out.faces).tolist() == [0, 1]
    with pytest.raises(ConfigError) as ei:
        assign_texture_materials(fine, [v[f]], [np.full((1, 3, 2), np.nan)], {(0, 0): 0}, [mmap])
    assert ei.value.violated_rule == "missing_uv"
