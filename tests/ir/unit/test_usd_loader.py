"""UF-12-01 read_usd_mesh (IR:REQ-021)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import CUBE_VERTS, write_cube_obj, write_cube_usda  # noqa: E402

pytest.importorskip("pxr")

from irsim.errors import ConfigError, SceneError  # noqa: E402
from irsim.interop.usd_io import read_usd_mesh  # noqa: E402
from irsim.scene.mesh import parse_obj  # noqa: E402


def _tri_set(v, f):
    return sorted(tuple(np.round(v[i], 9).tolist() for i in sorted(tri)) for tri in f.tolist())


def test_units_axes_and_transforms(tmp_path):
    ref = parse_obj(write_cube_obj(tmp_path / "c.obj"))
    base = read_usd_mesh(write_cube_usda(tmp_path / "a.usda"))
    assert base.raw.faces.shape == (12, 3) and base.raw.n_poly == 6
    assert _tri_set(base.raw.vertices, base.raw.faces) == _tri_set(ref.vertices, ref.faces)
    moved = read_usd_mesh(write_cube_usda(tmp_path / "b.usda", meters_per_unit=0.01, up_axis="Y",
                                          translate_m=(10.0, 20.0, 3.0)))
    assert np.max(np.abs(moved.raw.vertices - (base.raw.vertices + [10.0, 20.0, 3.0]))) <= 1e-9
    assert np.array_equal(moved.raw.faces, base.raw.faces)
    left = read_usd_mesh(write_cube_usda(tmp_path / "l.usda", left_handed=True))
    v, f = left.raw.vertices, left.raw.faces
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    assert np.all(np.einsum("ij,ij->i", n, v[f].mean(axis=1)) > 0)       # outward after the flip
    assert set(base.raw.usemtl) == {"/World/Looks/paint", "/World/Looks/metal"}
    assert base.raw.usemtl[:8] == ("/World/Looks/paint",) * 8 and set(base.node_path) == {"/World/Cube"}
    assert base.raw.src_poly.tolist() == [0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    assert len(CUBE_VERTS) == 8


def test_bindings_subsets_and_tags(tmp_path):
    p = write_cube_usda(tmp_path / "t.usda", material_tags={"paint": {"irsim:material": "paint_black_metal",
                                                                      "irsim:thicknessM": 0.01}},
                        mesh_tags={"irsim:temperatureK": 320.0}, simready={"metal": {"base": "aluminum"}},
                        double_sided=True)
    m = read_usd_mesh(p)
    assert m.material_tags["/World/Looks/paint"] == {"material": "paint_black_metal", "thickness_m": pytest.approx(0.01)}
    assert m.node_tags["/World/Cube"] == {"temperature_k": 320.0}
    assert m.aliases["/World/Looks/metal"] == ("aluminum", None)
    assert m.double_sided == {"/World/Cube": True}
    whole = read_usd_mesh(write_cube_usda(tmp_path / "w.usda", subsets=False))
    assert set(whole.raw.usemtl) == {"/World/Looks/paint"}


def test_usd_errors(tmp_path, monkeypatch):
    with pytest.raises(SceneError) as ei:
        read_usd_mesh(tmp_path / "missing.usda")
    assert ei.value.code == "mesh_unreadable"
    from pxr import Usd, UsdGeom, Vt
    empty = tmp_path / "empty.usda"
    st = Usd.Stage.CreateNew(str(empty))
    st.GetRootLayer().Save()
    with pytest.raises(SceneError) as ei:
        read_usd_mesh(empty)
    assert ei.value.code == "mesh_empty"
    for name, counts, idx, code in (("bad.usda", [2], [0, 1], "mesh_bad_face"),
                                    ("oor.usda", [3], [0, 1, 9], "mesh_index_out_of_range")):
        stage = Usd.Stage.CreateNew(str(tmp_path / name))
        mesh = UsdGeom.Mesh.Define(stage, "/M")
        mesh.CreatePointsAttr(Vt.Vec3fArray([(0, 0, 0), (1, 0, 0), (0, 1, 0)]))
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray(counts))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray(idx))
        stage.GetRootLayer().Save()
        with pytest.raises(SceneError) as ei:
            read_usd_mesh(tmp_path / name)
        assert ei.value.code == code
    monkeypatch.setitem(sys.modules, "pxr", None)
    with pytest.raises(ConfigError) as ei:
        read_usd_mesh(write_cube_obj(tmp_path / "x.obj").with_suffix(".usda"))
    assert ei.value.violated_rule == "unsupported_format"
