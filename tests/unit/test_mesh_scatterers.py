"""UF-03-04/05/08 (P1-1), UF-03-19 building_polygons, UF-03-20 build_scene_mesh, UF-03-21 sample_triangle (REQ-031)."""
import copy
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import BOX0_TRIS, BOX0_VERTS, GROUPS_ROUGH, METAL, scene_of  # noqa: E402

from radarsim.errors import SceneError  # noqa: E402
from radarsim.mesh import building_polygons, sample_triangle  # noqa: E402
from radarsim.scenarios import (box0_building, box1_building, box_building, ground0, mesh_config, rough_sigma0)  # noqa: E402

RT1 = {"max_order": 1, "shadow": False}


def _normal(v):
    return np.cross(v[1] - v[0], v[2] - v[0]) / np.linalg.norm(np.cross(v[1] - v[0], v[2] - v[0]))


def test_box0_polygons_order_and_outward_normals():
    """Walls follow the footprint edges, then the roof; every normal points away from the box centre."""
    ps = building_polygons(box0_building("b"), "b")
    assert [p.face_id for p in ps] == ["b:wall:0", "b:wall:1", "b:wall:2", "b:wall:3", "b:roof"]
    for p in ps:
        assert _normal(p.vertices_m) @ (p.vertices_m.mean(axis=0) - [0, 0, 5.0]) > 0
    np.testing.assert_allclose(_normal(ps[0].vertices_m), [0, 1, 0], atol=1e-12)      # wall 0 faces the GEOM0 radar
    np.testing.assert_allclose(_normal(ps[-1].vertices_m), [0, 0, 1], atol=1e-12)


def test_concave_footprint_walls_and_roof():
    """An L-shaped footprint gives six walls and one roof whose area is the footprint area."""
    b = box0_building("b")
    b["footprint_m"] = [[0, 0], [20, 0], [20, 10], [10, 10], [10, 20], [0, 20]]
    b["walls"] = [rough_sigma0(-10.0)] * 6
    assert len(building_polygons(b, "b")) == 7
    _, mesh = scene_of(mesh_config([b], RT1))
    up = mesh.tri_normal[:, 2] > 0.5
    assert abs(mesh.tri_area_m2[up].sum() - 300.0) < 1e-9 and mesh.n_triangles == 12 + 4


def test_wall_surface_list_maps_to_edges():
    """Wall i takes surface i; a list of the wrong length is refused."""
    b = box0_building("b")
    b["walls"] = [rough_sigma0(-10.0 - i) for i in range(4)]
    assert [p.surface["sigma0_db"] for p in building_polygons(b, "b")[:4]] == [-10.0, -11.0, -12.0, -13.0]
    b["walls"] = b["walls"][:3]
    with pytest.raises(SceneError, match="walls length"):
        building_polygons(b, "b")


def test_box0_mesh_has_ten_triangles_with_outward_normals():
    """BOX0 has ten triangles, unit outward normals and the face areas of a 20 x 10 x 10 m box."""
    _, mesh = scene_of(mesh_config([box0_building("b")], RT1))
    assert mesh.n_triangles == 10 and len(mesh.faces) == 5
    np.testing.assert_allclose(np.linalg.norm(mesh.tri_normal, axis=1), 1.0, atol=1e-14)
    c = mesh.vertices_m[mesh.triangles].mean(axis=1) - [0, 0, 5.0]
    assert np.all(np.einsum("ij,ij->i", c, mesh.tri_normal) > 0)
    assert abs(mesh.tri_area_m2.sum() - 800.0) < 1e-9


def test_poly_tri_map_matches_ear_clip_sampling():
    """Every point lies in the triangle named by tri_id (plane distance and barycentric coordinates)."""
    sc, mesh = scene_of(mesh_config([box0_building("b")], RT1))
    v = mesh.vertices_m[mesh.triangles[sc.tri_id]]
    a, e1, e2 = v[:, 0], v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]
    d = sc.pos_m - a
    assert np.max(np.abs(np.einsum("ij,ij->i", d, mesh.tri_normal[sc.tri_id]))) <= 1e-9
    n2 = np.einsum("ij,ij->i", np.cross(e1, e2), np.cross(e1, e2))
    b1 = np.einsum("ij,ij->i", np.cross(d, e2), np.cross(e1, e2)) / n2
    b2 = np.einsum("ij,ij->i", np.cross(e1, d), np.cross(e1, e2)) / n2
    for b in (b1, b2, 1 - b1 - b2):
        assert b.min() >= -1e-12 and b.max() <= 1 + 1e-12


def test_every_mesh_point_lies_in_its_triangle():
    """In a scene of several targets tri_id still names the triangle of each point: -1 on the flat ground, a building, an
    inline mesh and a second building after it."""
    inline = {"id": "m", "kind": "mesh", "vertices_m": (np.array(BOX0_VERTS) * 0.2 + [0, 12.0, 0]).tolist(),
              "triangles": BOX0_TRIS, "groups": GROUPS_ROUGH}
    b2 = box_building("c", (25.0, 0.0), (6.0, 4.0), 5.0, *[rough_sigma0(-10.0)] * 3)
    sc, mesh = scene_of(mesh_config([ground0((20.0, 4.0), sigma0_db=-15.0), box0_building("b"), inline, b2], RT1))
    assert np.all(sc.tri_id[sc.targets[0].index] == -1)
    for rec, name in zip(sc.targets[1:], ("b", "m", "c")):
        tri = sc.tri_id[rec.index]
        assert rec.id == name and tri.min() >= 0
        assert {mesh.faces[i].target_id for i in np.unique(mesh.tri_face[tri])} == {name}
    on = sc.tri_id >= 0
    v = mesh.vertices_m[mesh.triangles[sc.tri_id[on]]]
    q = np.einsum("nij,ni->nj", np.linalg.pinv(np.stack([v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]], axis=2)).transpose(0, 2, 1),
                  sc.pos_m[on] - v[:, 0])
    back = v[:, 0] + q[:, :1] * (v[:, 1] - v[:, 0]) + q[:, 1:] * (v[:, 2] - v[:, 0])
    np.testing.assert_allclose(back, sc.pos_m[on], atol=1e-9)
    assert q.min() >= -1e-9 and q.sum(axis=1).max() <= 1 + 1e-9


def test_flat_ground_is_included_as_reflector_when_material_given():
    """The flat ground is part of the mesh; with a material it reflects; its points keep tri_id -1."""
    sc, mesh = scene_of(mesh_config([ground0((40.0, 40.0)), box1_building("b")], {"max_order": 2}, polarization="HH"))
    g = next(f for f in mesh.faces if f.face_id == "ground")
    assert g.reflector and np.allclose(g.normal, [0, 0, 1])
    sl = sc.targets[0].index
    assert np.all(sc.tri_id[sl] == -1) and np.all(sc.tri_id[sc.targets[1].index] >= 0)
    assert next(f for f in mesh.faces if f.face_id == "b:wall:0").reflector


def test_sigma0_face_is_not_reflector():
    """Faces without a material do not reflect (Q-35)."""
    _, mesh = scene_of(mesh_config([box0_building("b")], RT1))
    assert not any(f.reflector for f in mesh.faces)


def test_triangle_samples_inside_and_on_plane():
    """Points of a triangle lie on its plane and inside it."""
    v = np.array([[0.0, 0, 0], [3.0, 0, 1.0], [0, 4.0, 2.0]])
    p, s, ph = sample_triangle(v, -10.0, 10, 0.05, np.random.default_rng(1))
    n = _normal(v)
    assert np.max(np.abs((p - v[0]) @ n)) <= 1e-12
    b = np.linalg.lstsq(np.column_stack([v[1] - v[0], v[2] - v[0]]), (p - v[0]).T, rcond=None)[0]
    assert b.min() >= -1e-12 and b.sum(axis=0).max() <= 1 + 1e-12
    assert ph.min() >= 0 and ph.max() < 2 * np.pi


def test_triangle_sigma_sum_equals_sigma0_area():
    """Sum of sigma equals sigma0 times the area; a scattering face uses unit sigma0."""
    v = np.array([[0.0, 0, 0], [3.0, 0, 0], [0, 4.0, 0]])
    _, s, _ = sample_triangle(v, -10.0, 10, 0.05, np.random.default_rng(1))
    assert abs(s.sum() / 0.6 - 1) <= 1e-12
    _, s, _ = sample_triangle(v, None, 10, 0.05, np.random.default_rng(1))
    assert abs(s.sum() / 6.0 - 1) <= 1e-12


def test_triangle_count_follows_slant_cell_rule():
    """N = ceil(density A / cell); a density below 10 is refused."""
    v = np.array([[0.0, 0, 0], [3.0, 0, 0], [0, 4.0, 0]])
    assert len(sample_triangle(v, -10.0, 12, 0.07, np.random.default_rng(1))[1]) == int(np.ceil(12 * 6.0 / 0.07))
    with pytest.raises(SceneError, match="density"):
        sample_triangle(v, -10.0, 9, 0.07, np.random.default_rng(1))


def test_mesh_patterns_shared_by_equal_normals():
    """The ten BOX0 triangles need five patterns; smooth groups get no points."""
    t = {"id": "m", "kind": "mesh", "vertices_m": BOX0_VERTS, "triangles": BOX0_TRIS, "groups": GROUPS_ROUGH}
    sc, _ = scene_of(mesh_config([t], RT1))
    assert len(sc.patterns) == 5
    t = copy.deepcopy(t)
    t["groups"] = {"default": METAL}
    sc, mesh = scene_of(mesh_config([t], {"max_order": 1}, polarization="HH"))
    assert sc.n == 0 and mesh.faces[0].reflector


def test_texture_of_a_flat_group_spans_its_triangles():
    """UF-03-21: the texture patches of a flat group are laid over the whole group, so a patch cut by the triangles'
    common edge has one value; a group that is not flat gets patches per triangle."""
    s = {**GROUPS_ROUGH["default"], "texture": {"nu": 1.0, "patch_m": 3.0}}
    t = {"id": "m", "kind": "mesh", "vertices_m": [[0, 0, 0], [12, 0, 0], [12, 9, 0], [0, 9, 0]],
         "triangles": [[0, 1, 2], [0, 2, 3]], "groups": {"default": s}}
    sc, mesh = scene_of(mesh_config([t], RT1))
    tex = sc.targets[0].faces[0].texture
    assert tuple(tex["n_patches"]) == (4, 3)
    d = sc.pos_m - np.asarray(tex["origin_m"])
    patch = np.floor(d @ tex["u"] / 3.0).astype(int) * 100 + np.floor(d @ tex["v"] / 3.0).astype(int)
    for p in np.unique(patch):
        assert np.ptp(sc.sigma_m2[patch == p]) <= 1e-12 * sc.sigma_m2.max()
    assert len(np.unique(np.round(sc.sigma_m2, 15))) == 12


def _p13_faces(b):
    return [{"id": f"q{i}", "kind": "surface", "polygon_m": p.vertices_m.tolist(), "sigma0_db": -10.0, "density": 10}
            for i, p in enumerate(building_polygons(b, "b"))]


def test_building_scatterers_equal_p13_faces():
    """The building and its five polygons given as P1-3 faces produce bit-identical scatterers."""
    b = box0_building("b")
    s1, _ = scene_of(mesh_config([b], RT1))
    cfg = mesh_config(_p13_faces(b), RT1)
    del cfg["raytracing"]
    s2, mesh2 = scene_of(cfg)
    assert mesh2 is None and s2.tri_id is None
    for f in ("pos_m", "sigma_m2", "phase0_rad", "pattern_id"):
        assert np.array_equal(getattr(s1, f), getattr(s2, f)), f
    assert s1.targets[0].kind == "building" and s1.targets[0].index == slice(0, s1.n) and len(s1.targets[0].faces) == 5


def test_face_sampling_unchanged_with_triangle_index():
    """Asking for the triangle index changes neither the points nor the random stream."""
    from radarsim.scene import _sample_polygon_points
    poly = np.array([[0.0, 0], [4, 0], [4, 3], [2, 1], [0, 3]])
    r1, r2 = np.random.default_rng(3), np.random.default_rng(3)
    a = _sample_polygon_points(poly, 500, r1)
    b = _sample_polygon_points(poly, 500, r2, with_triangle=True)
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]) and r1.random() == r2.random()
    assert b[2].min() >= 0 and b[2].max() == 2


# ---------------------------------------------------------------- P1-4 (2026-12-14)
def _geo_scene(tmp_path, **kw):
    from p14_support import geo_config, small_geo
    cfg = geo_config(small_geo(tmp_path, **kw), aperture_fraction=0.25, h0=40.0)
    return cfg, scene_of(cfg)


def test_geo_target_expands_into_ground_and_buildings(tmp_path):
    """The geo target becomes the terrain mesh target g (face g:ground) and building g:b1; no terrain point lies under the
    building footprint."""
    _cfg, (sc, mesh) = _geo_scene(tmp_path)
    assert [r.id for r in sc.targets] == ["g", "g:b1"] and sc.targets[0].kind == "mesh"
    assert sc.targets[1].kind == "building" and [f.id for f in sc.targets[0].faces] == ["g:ground"]
    ground = sc.pos_m[sc.targets[0].index]
    inside = (np.abs(ground[:, 0]) < 10.0) & (np.abs(ground[:, 1]) < 5.0)
    assert ground.shape[0] > 1000 and not inside.any()
    assert {f.face_id for f in mesh.faces} >= {"g:ground", "g:b1:roof", "g:b1:wall:0"}


def test_geo_terrain_triangles_stay_in_scene_mesh(tmp_path):
    """Terrain triangles under the building stay in the scene mesh (they occlude), and terrain points keep tri_id."""
    _cfg, (sc, mesh) = _geo_scene(tmp_path)
    g = [i for i, f in enumerate(mesh.faces) if f.face_id == "g:ground"][0]
    tri = mesh.vertices_m[mesh.triangles[mesh.tri_face == g]]
    c = tri.mean(axis=1)
    assert np.any((np.abs(c[:, 0]) < 15) & (np.abs(c[:, 1]) < 15))
    t_ground = sc.tri_id[sc.targets[0].index]
    assert t_ground.min() >= 0 and np.all(mesh.tri_face[t_ground] == g)


def test_exclude_xy_drops_points_and_keeps_stream(tmp_path):
    """Dropping points under the footprints leaves the other points and the random stream as without the exclusion."""
    import radarsim.config.geo as cg
    cfg, (sc, _m) = _geo_scene(tmp_path)
    real = cg.expand_targets

    def no_exclusion(targets, geo_scene):
        out = real(targets, geo_scene)
        for t in out:
            t.pop("exclude_xy", None)
        return out
    cg.expand_targets = no_exclusion
    try:
        full, _m2 = scene_of(cfg)
    finally:
        cg.expand_targets = real
    a, b = sc.pos_m[sc.targets[0].index], full.pos_m[full.targets[0].index]
    keep = ~((np.abs(b[:, 0]) < 10.0) & (np.abs(b[:, 1]) < 5.0))
    assert np.array_equal(a, b[keep]) and np.array_equal(sc.phase0_rad[sc.targets[0].index], full.phase0_rad[full.targets[0].index][keep])
    nb = sc.targets[1].index
    assert np.array_equal(sc.pos_m[nb], full.pos_m[full.targets[1].index])          # buildings after the terrain unchanged
