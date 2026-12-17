"""UF-04-07 build_shadow_map, UF-04-08 lit_by_shadow_map (IR:REQ-006)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import write_box_obj  # noqa: E402

from irsim.errors import RenderError
from irsim.render.shadow import build_shadow_map, lit_by_shadow_map
from irsim.scene.mesh import face_geometry, parse_obj
from irsim.types import SceneMesh


def _mesh_from_obj(path):
    raw = parse_obj(path)
    n, a, keep = face_geometry(raw.vertices, raw.faces)
    f = raw.faces.shape[0]
    return SceneMesh(vertices=raw.vertices, faces=raw.faces, normal=n, area_m2=a,
                     material_idx=np.zeros(f, np.int16), object_idx=np.zeros(f, np.int16),
                     part_idx=np.zeros(f, np.int16), fixed_temperature_k=np.full(f, 300.0), object_ids=("o",))


def _sun_dir(elev_deg, az_deg):
    z, a = math.radians(90 - elev_deg), math.radians(az_deg)
    return np.array([math.sin(z) * math.sin(a), math.sin(z) * math.cos(a), math.cos(z)])


def test_shadow_map_axes_and_extent(tmp_path):
    mesh = _mesh_from_obj(write_box_obj(tmp_path / "b.obj", 2, 2, 2))
    w = _sun_dir(40, 120)
    pts = np.array([[-30.0, -30.0, 0.0], [30.0, 30.0, 0.0]])
    sm = build_shadow_map(mesh, w, pts, 0.1)
    assert np.allclose([sm.u_axis @ w, sm.v_axis @ w, sm.u_axis @ sm.v_axis], 0, atol=1e-15)
    assert np.allclose(np.cross(sm.u_axis, sm.v_axis), w, atol=1e-15)
    for p in np.concatenate([pts, mesh.vertices]):
        j = (p @ sm.u_axis - sm.origin_uv[0]) / sm.texel_m
        i = (p @ sm.v_axis - sm.origin_uv[1]) / sm.texel_m
        assert 2 <= j <= sm.key.shape[1] - 2 and 2 <= i <= sm.key.shape[0] - 2
    assert not sm.texel_enlarged and sm.texel_m == 0.1 and np.isfinite(sm.key).any()
    zen = build_shadow_map(mesh, [0.0, 0.0, 1.0], pts, 0.1)                     # zenith: x̂ × w axis
    assert np.allclose(np.cross(zen.u_axis, zen.v_axis), [0, 0, 1.0])
    huge = build_shadow_map(mesh, w, np.array([[-1000.0, -1000.0, 0], [1000.0, 1000.0, 0]]), 0.1)
    assert huge.texel_enlarged and huge.texel_m > 0.1 and max(huge.key.shape) <= 8192
    empty = SceneMesh(np.empty((0, 3)), np.empty((0, 3), np.int32), np.empty((0, 3)), np.empty(0),
                      np.empty(0, np.int16), np.empty(0, np.int16), np.empty(0, np.int16), np.empty(0), ())
    assert np.all(build_shadow_map(empty, w, pts, 0.5).key == -np.inf)
    with pytest.raises(RenderError) as ei:
        build_shadow_map(mesh, [0.0, 0.6, -0.8], pts, 0.1)
    assert ei.value.code == "direction_below_horizon"


def test_pole_shadow_length_and_direction(tmp_path):
    mesh = _mesh_from_obj(write_box_obj(tmp_path / "pole.obj", 1, 1, 10))
    for az in (90.0, 215.0):
        w = _sun_dir(30.0, az)
        texel = 0.05
        sm = build_shadow_map(mesh, w, np.array([[-40.0, -40.0, 0], [40.0, 40.0, 0]]), texel)
        if az == 90.0:
            # sun in the east: the shadow runs west from the pole's west face (x = −0.5)
            x = np.arange(-0.5, -40.0, -0.01)
            line = np.column_stack([x, np.zeros_like(x), np.zeros_like(x)])
            lit, _ = lit_by_shadow_map(sm, line, np.tile([0, 0, 1.0], (x.size, 1)), w)
            length = -0.5 - x[np.argmax(lit == 1)]
            assert abs(length - 10.0 / math.tan(math.radians(30.0))) <= texel + 0.01
        # direction: centroid of shadowed ground points
        xx, yy = np.meshgrid(np.arange(-30, 30, 0.25), np.arange(-30, 30, 0.25))
        g = np.column_stack([xx.ravel(), yy.ravel(), np.zeros(xx.size)])
        out = (np.abs(g[:, 0]) > 0.5) | (np.abs(g[:, 1]) > 0.5)
        lg, _ = lit_by_shadow_map(sm, g, np.tile([0, 0, 1.0], (g.shape[0], 1)), w)
        sh = g[(lg == 0) & out]
        ang = math.degrees(math.atan2(sh[:, 0].mean(), sh[:, 1].mean())) % 360
        assert abs((ang - (az + 180.0) + 180) % 360 - 180) <= 1.0


def test_no_self_shadow_acne_on_lit_faces(tmp_path):
    mesh = _mesh_from_obj(write_box_obj(tmp_path / "c.obj", 4, 4, 4, z0=0.0))
    rng = np.random.default_rng(2)
    for w in (np.array([0.0, 0.0, 1.0]), _sun_dir(35.0, 60.0), _sun_dir(10.0, 300.0)):
        sm = build_shadow_map(mesh, w, np.array([[-20.0, -20.0, 0], [20.0, 20.0, 0]]), 0.02)
        for f in range(mesh.n_faces):
            n = mesh.normal[f]
            if n @ w <= 0:
                continue
            v = mesh.vertices[mesh.faces[f]]
            b = rng.dirichlet([1, 1, 1], 300) * 0.98 + 0.02 / 3          # interior points
            pts = b @ v
            lit, _ = lit_by_shadow_map(sm, pts, np.tile(n, (300, 1)), w)
            assert lit.all(), (w, f)
        back = mesh.normal @ w <= 0
        f = int(np.argmax(back))
        pts = mesh.vertices[mesh.faces[f]].mean(axis=0)[None]
        assert lit_by_shadow_map(sm, pts, mesh.normal[f][None], w)[0][0] == 0      # turned away → 0
    lit, n_out = lit_by_shadow_map(sm, np.array([[1e5, 0.0, 0.0]]), np.array([[0, 0, 1.0]]), sm.w_axis)
    assert lit[0] == 1 and n_out == 1
    assert lit_by_shadow_map(sm, np.empty((0, 3)), np.empty((0, 3)), sm.w_axis)[0].shape == (0,)


def test_shadow_map_below_peels_toward_the_sun():
    """UF-04-07 (REQ-032): Given squares at z 6 and z 3 (the lower one wider) and a zenith sun, When the map is
    rebuilt with below = key − 1 mm each time, Then the first layer holds z 6 where both overlap, the second
    z 3 there, a third is empty, and a point at z 0 under the overlap is dark in both layers."""
    def sq(h, z):
        return [(-h, -h, z), (h, -h, z), (h, h, z), (-h, h, z)]
    v = np.array(sq(2.0, 6.0) + sq(4.0, 3.0), dtype=float)
    f = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]], dtype=np.int32)
    tri = v[f]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(cross, axis=1) / 2
    k = np.zeros(4, np.int16)
    mesh = SceneMesh(v, f, cross / (2 * area[:, None]), area, k, k, k, np.full(4, 300.0), ("sq",))
    w = np.array([0.0, 0.0, 1.0])
    box = np.array([[-5, -5, 0], [5, 5, 0]], dtype=float)
    maps, below = [], None
    for _ in range(3):
        m = build_shadow_map(mesh, w, box, 0.25, "cpu", below=below)
        maps.append(m)
        below = (m.key - np.float32(1e-3)).astype(np.float32)

    def key_at(m, x, y):
        p = np.array([[x, y, 0.0]])
        jj = int(np.floor((p @ m.u_axis - m.origin_uv[0]) / m.texel_m)[0])
        ii = int(np.floor((p @ m.v_axis - m.origin_uv[1]) / m.texel_m)[0])
        return float(m.key[ii, jj])
    assert key_at(maps[0], 0.3, 0.3) == pytest.approx(6.0) and key_at(maps[1], 0.3, 0.3) == pytest.approx(3.0)
    assert key_at(maps[0], 3.3, 3.3) == pytest.approx(3.0) and key_at(maps[1], 3.3, 3.3) == -np.inf
    assert not np.any(np.isfinite(maps[2].key))
    pt, up = np.array([[0.3, 0.3, 0.0]]), np.array([[0.0, 0.0, 1.0]])
    assert lit_by_shadow_map(maps[0], pt, up, w)[0][0] == 0 and lit_by_shadow_map(maps[1], pt, up, w)[0][0] == 0
