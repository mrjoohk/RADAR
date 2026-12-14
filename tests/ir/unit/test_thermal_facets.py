"""UF-05-01 build_thermal_facets, UF-04-11 lit_fraction (IR:REQ-014)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import flat_sample_field, write_box_obj  # noqa: E402

from irsim.errors import ConfigError
from irsim.render.thermal_geometry import lit_fraction
from irsim.scene.mesh import face_geometry, parse_obj
from irsim.thermal.facets import build_thermal_facets
from irsim.types import GroundModel, GroundRegion, SceneMesh, SunState, ThermalFacets


def _mesh(path):
    raw = parse_obj(path)
    n, a, _ = face_geometry(raw.vertices, raw.faces)
    f = raw.faces.shape[0]
    return SceneMesh(raw.vertices, raw.faces, n, a, np.zeros(f, np.int16), np.zeros(f, np.int16),
                     np.zeros(f, np.int16), np.full(f, np.nan), ("o",))


EMPTY = SceneMesh(np.empty((0, 3)), np.empty((0, 3), np.int32), np.empty((0, 3)), np.empty(0), np.empty(0, np.int16),
                  np.empty(0, np.int16), np.empty(0, np.int16), np.empty(0), ())


def test_facets_counts_mapping_and_samples(tmp_path):
    mesh = _mesh(write_box_obj(tmp_path / "b.obj", 2, 2, 2))
    reg = GroundRegion(np.array([[-10.0, -10.0], [0.0, -10.0], [0.0, 10.0], [-10.0, 10.0]]), 3, 320.0)
    ground = GroundModel((reg,), 5, np.nan)
    fac, pts = build_thermal_facets(mesh, ground, 1.0, (-4.0, 4.0, -3.0, 3.0), 16, np.random.default_rng(0))
    assert fac.n_object == 12 and fac.ground_grid == (-4.0, -3.0, 1.0, 8, 6)
    assert fac.n == 12 + 48 + 2 and fac.far_index == {0: 60, -1: 61}
    cells = fac.kind == 1
    left = cells & (fac.center_m[:, 0] < 0)
    assert np.all(fac.material_idx[left] == 3) and np.all(fac.fixed_temperature_k[left] == 320.0)
    assert np.all(fac.material_idx[cells & ~left] == 5) and np.all(np.isnan(fac.fixed_temperature_k[cells & ~left]))
    assert fac.area_m2[cells].sum() == pytest.approx(48.0) and pts.shape == (62, 16, 3)
    # object samples lie on their triangles (+1e-3 m along the normal), cell samples inside their cells
    tri = mesh.vertices[mesh.faces]
    for f in range(12):
        q = pts[f] - 1e-3 * fac.normal[f]
        n = fac.normal[f]
        assert np.allclose((q - tri[f, 0]) @ n, 0.0, atol=1e-12)
    c = pts[cells]
    assert np.all(np.abs(c[..., 0] - fac.center_m[cells][:, None, 0]) <= 0.5 + 1e-12)
    assert np.allclose(c[..., 2], 1e-3)
    # stratified: each 4 × 4 stratum of a cell holds one sample
    u = np.floor((c[0, :, 0] - (fac.center_m[cells][0, 0] - 0.5)) * 4).astype(int)
    v = np.floor((c[0, :, 1] - (fac.center_m[cells][0, 1] - 0.5)) * 4).astype(int)
    assert len(set(zip(u.tolist(), v.tolist()))) == 16
    auto, _ = build_thermal_facets(mesh, ground, 2.0, None, 4, np.random.default_rng(0))
    assert auto.ground_grid[:2] == (-31.0, -31.0)
    for args, rule in (((EMPTY, ground, 1.0, None, 16), "missing_required"),
                       ((mesh, ground, 1e-3, (-1000, 1000, -1000, 1000), 16), "thermal_grid_too_large"),
                       ((mesh, ground, 1.0, (-1, 1, -1, 1), 10), "out_of_range")):
        with pytest.raises(ConfigError) as ei:
            build_thermal_facets(*args, np.random.default_rng(0))
        assert ei.value.violated_rule == rule


def test_facet_of_sample_mapping(tmp_path):
    mesh = _mesh(write_box_obj(tmp_path / "b.obj", 2, 2, 2))
    reg = GroundRegion(np.array([[-100.0, -100.0], [0.0, -100.0], [0.0, 100.0], [-100.0, 100.0]]), 3, 320.0)
    fac, _ = build_thermal_facets(mesh, GroundModel((reg,), 5, 300.0), 1.0, (-4.0, 4.0, -3.0, 3.0), 4,
                                  np.random.default_rng(0))
    sf = flat_sample_field(1, 4)
    sf.hit_kind[0] = [0, 1, 1, 2]
    sf.face_idx[0, 0] = 7
    sf.region_idx[0] = [-1, 0, 0, -1]
    sf.point_m[0] = [[0, 0, 1], [-3.5, -2.5, 0], [-50.0, 0, 0], [50.0, 0, 0]]
    assert fac.facet_of(sf).tolist() == [[7, 12, fac.far_index[0], fac.far_index[-1]]]


def _pole(tmp_path):
    return _mesh(write_box_obj(tmp_path / "pole.obj", 1, 1, 10))


def test_lit_fraction_pole_shadow_cells(tmp_path):
    mesh = _pole(tmp_path)
    fac, pts = build_thermal_facets(mesh, GroundModel((), 0, np.nan), 1.0, (-25.0, 5.0, -5.0, 5.0), 16,
                                    np.random.default_rng(1))
    z = math.radians(60.0)
    sun = SunState(z, math.radians(90.0), np.array([math.sin(z), 0.0, math.cos(z)]), 1.0, False)
    lit = lit_fraction(fac, pts, mesh, sun)
    # analytic shadow: convex hull of the base square and the top square shifted by −H/tan(30°) in x
    L = 10.0 / math.tan(math.radians(30.0))
    poly = np.array([[0.5, -0.5], [0.5, 0.5], [-0.5 - L, 0.5], [-0.5 - L, -0.5]])
    cells = np.nonzero(fac.kind == 1)[0]
    g = (np.arange(40) + 0.5) / 40 - 0.5
    gx, gy = np.meshgrid(g, g)
    for f in cells:
        cx, cy = fac.center_m[f, :2]
        px, py = cx + gx.ravel(), cy + gy.ravel()
        inside = (px >= poly[2, 0]) & (px <= poly[0, 0]) & (py >= -0.5) & (py <= 0.5)
        under_pole = (np.abs(px) <= 0.5) & (np.abs(py) <= 0.5)
        shaded = inside.mean()
        if under_pole.any():
            continue
        assert abs(lit[f] - (1.0 - shaded)) <= 0.1 + 1e-9, (cx, cy, lit[f], shaded)
        if shaded == 1.0:
            assert lit[f] == 0.0
        if shaded == 0.0:
            assert lit[f] == 1.0
    assert np.all(lit[fac.kind == 2] == 1.0)
    night = SunState(2.0, 0.0, np.array([0.0, 0.4, -0.9]), 1.0, True)
    assert np.all(lit_fraction(fac, pts, mesh, night) == 0.0)


def test_back_facets_for_exposed_faces():
    from irsim.thermal.facets import add_back_facets
    from irsim.types import SampleField
    fac = ThermalFacets(2, (0.0, 0.0, 1.0, 1, 1), {-1: 3}, np.array([[0.0, 0, 1], [1, 0, 1], [0, 0, 0], [5, 5, 0]]),
                        np.array([[0.0, 1, 0], [0, 0, 1], [0, 0, 1], [0, 0, 1]]), np.array([2.0, 3.0, 1.0, 9.0]),
                        np.array([4, 5, 6, 6], np.int16), np.array([0, 0, 1, 2], np.int8), np.full(4, np.nan))
    pts = np.repeat(fac.center_m[:, None, :], 4, axis=1) + 1e-3 * fac.normal[:, None, :]
    same, p_same = add_back_facets(fac, pts, np.array([False, False]))
    assert same is fac and p_same is pts
    out, p2 = add_back_facets(fac, pts, np.array([True, False]))
    assert out.n == 5 and out.kind[4] == 3 and out.back_of.tolist() == [4, -1, -1, -1, -1]
    assert np.array_equal(out.normal[4], [0.0, -1.0, 0.0]) and out.area_m2[4] == 2.0 and out.material_idx[4] == 4
    assert np.isnan(out.fixed_temperature_k[4]) and np.array_equal(out.center_m[:4], fac.center_m)
    assert np.allclose(p2[4], fac.center_m[0] - 1e-3 * fac.normal[0])     # on the back side
    # samples on face 0: seen from the front → facet 0, from behind → its back facet
    s = flat_sample_field(1, 2, hit_kind=0, face_idx=0, normal=(0.0, 1.0, 0.0))
    s = SampleField(**{**s.__dict__, "normal_eff": np.array([[[0.0, 1.0, 0.0], [0.0, -1.0, 0.0]]])})
    assert out.facet_of(s).tolist() == [[0, 4]]
    assert fac.facet_of(s).tolist() == [[0, 0]]                                # no back facets: unchanged
