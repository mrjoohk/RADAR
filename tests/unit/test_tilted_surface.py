"""UF-03-06 face_frame, UF-03-07 select_density_rule, UF-03-08 sample_face (REQ-014, P1-D1)."""
import copy
import math

import numpy as np
import pytest

from radarsim.config import validate_config
from radarsim.errors import SceneError
from radarsim.scenarios import geom0_config, resolution_units
from radarsim.scene_structure import face_frame, sample_face, select_density_rule


def tilted_polygon(deg, half=10.0, center=(0.0, 0.0, 0.0)):
    """Square tilted about the x axis; normal = (0, sin deg, cos deg) (towards the radar at +y for deg > 0)."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    q = np.array([[-half, -half * c, half * s], [half, -half * c, half * s],
                  [half, half * c, -half * s], [-half, half * c, -half * s]])
    return q + np.asarray(center, float)


# ---------------------------------------------------------------- UF-03-06
def test_face_frame_normal_follows_vertex_order():
    poly = tilted_polygon(20.0)
    f = face_frame(poly, "t")
    expected = np.array([0.0, math.sin(math.radians(20)), math.cos(math.radians(20))])
    assert np.allclose(f.normal, expected, atol=1e-15)
    assert f.area_m2 == pytest.approx(400.0, rel=1e-12)
    # reversed order (clockwise seen from that side): the normal flips, same area
    r = face_frame(poly[::-1], "t")
    assert np.allclose(r.normal, -expected, atol=1e-15) and r.area_m2 == pytest.approx(f.area_m2, rel=1e-12)
    # uv vertices are counter-clockwise (positive signed area)
    uv = f.uv_m
    sa = 0.5 * np.sum(uv[:, 0] * np.roll(uv[:, 1], -1) - np.roll(uv[:, 0], -1) * uv[:, 1])
    assert sa == pytest.approx(f.area_m2, rel=1e-12)
    assert np.allclose(f.to_xyz(f.uv_m), poly, atol=1e-12)


def test_face_frame_axes_orthonormal_and_trajectory_free():
    rng = np.random.default_rng(3)
    for _ in range(20):
        n = rng.normal(size=3)
        n /= np.linalg.norm(n)
        a = np.cross(n, [0.3, 0.5, 0.8])
        a /= np.linalg.norm(a)
        b = np.cross(n, a)
        poly = np.array([5 * a + 0 * b, 2 * a + 6 * b, -4 * a + 1 * b, -1 * a - 5 * b]) + rng.normal(size=3) * 50
        f = face_frame(poly, "t")
        A = np.vstack([f.u, f.v, f.normal])
        assert np.allclose(A @ A.T, np.eye(3), atol=1e-12)
        assert np.allclose(np.cross(f.u, f.v), f.normal, atol=1e-12)
        east = np.array([1.0, 0.0, 0.0])
        ref = east if abs(f.normal @ east) <= 0.9 else np.array([0.0, 1.0, 0.0])
        proj = ref - (ref @ f.normal) * f.normal
        assert np.allclose(f.u, proj / np.linalg.norm(proj), atol=1e-12)
    # wall facing East: u switches to the North projection
    wall = np.array([[0.0, -5.0, 0.0], [0.0, 5.0, 0.0], [0.0, 5.0, 4.0], [0.0, -5.0, 4.0]])
    fw = face_frame(wall, "w")
    assert np.allclose(fw.normal, [1.0, 0.0, 0.0]) and np.allclose(fw.u, [0.0, 1.0, 0.0])
    # P0 format: n = Up, u = East, v = North, also for a clockwise polygon
    p0 = face_frame(np.array([[0.0, 0.0], [0.0, 4.0], [3.0, 4.0], [3.0, 0.0]]), "p", z_m=2.0)
    assert np.array_equal(p0.normal, [0.0, 0.0, 1.0]) and np.array_equal(p0.u, [1.0, 0.0, 0.0])
    assert np.array_equal(p0.v, [0.0, 1.0, 0.0]) and p0.area_m2 == 12.0 and p0.origin_m[2] == 2.0


def test_face_frame_rejects_non_planar_over_1mm():
    poly = tilted_polygon(20.0)
    ok = poly.copy()
    ok[0] += 0.0009 * np.array([0.0, math.sin(math.radians(20)), math.cos(math.radians(20))])
    assert face_frame(ok, "t").planarity_m <= 1e-3
    bad = poly.copy()
    bad[0, 2] += 0.004
    with pytest.raises(SceneError) as ei:
        face_frame(bad, "t")
    assert ei.value.detail == "non-planar polygon" and ei.value.target_id == "t"


def test_face_frame_rejects_self_intersecting():
    bow = np.array([[0.0, 0.0, 0.0], [4.0, 4.0, 0.0], [4.0, 0.0, 0.0], [0.0, 4.0, 0.0]])
    for bad in (bow, bow[:2], np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0]]),
                np.array([[0.0, 0.0, 0.0], [1.0, 0.0, np.nan], [0.0, 1.0, 0.0]])):
        with pytest.raises(SceneError) as ei:
            face_frame(bad, "b")
        assert ei.value.detail == "invalid polygon"


# ---------------------------------------------------------------- UF-03-07
def test_density_rule_selection_matrix():
    p0 = {"id": "s", "kind": "surface", "polygon_m": [[-5.0, -5.0], [5.0, -5.0], [5.0, 5.0], [-5.0, 5.0]],
          "sigma0_db": -10.0, "density": 10, "z_m": 0.0}
    d = validate_config(geom0_config("X", targets=[p0])).derived
    cases = [
        (p0, False, (d.resolution_cell_area_m2, "ground_cell_p0")),
        (p0, True, (d.density_cell_slant_m2, "slant_cell")),
        ({**p0, "texture": {"model": "gamma", "nu": 4.0, "patch_m": 10.0}}, False,
         (d.density_cell_slant_m2, "slant_cell")),
        ({**p0, "microstructure": {"m": 2, "size_m": [0.0, 0.0, 0.0]}}, False,
         (d.density_cell_slant_m2, "slant_cell")),
        ({**{k: v for k, v in p0.items() if k != "z_m"}, "polygon_m": tilted_polygon(10.0).tolist()}, False,
         (d.density_cell_slant_m2, "slant_cell")),
    ]
    for spec, seed_given, expected in cases:
        assert select_density_rule(spec, seed_given, d) == expected
    with pytest.raises(SceneError):
        select_density_rule({"id": "p", "kind": "point"}, False, d)
    with pytest.raises(SceneError):
        select_density_rule(p0, True, type(d)(**{**d.__dict__, "density_cell_slant_m2": 0.0}))


def test_slant_cell_independent_of_trajectory():
    sp = {"id": "s", "kind": "surface", "polygon_m": [[-5.0, -5.0], [5.0, -5.0], [5.0, 5.0], [-5.0, 5.0]],
          "sigma0_db": -10.0, "density": 10, "z_m": 0.0}
    a = geom0_config("X", targets=[sp])
    b = copy.deepcopy(a)
    b["platform"]["position_m"] = [0.0, 3000.0, 7000.0]        # steeper look: ground cell changes
    da, db = validate_config(a).derived, validate_config(b).derived
    assert select_density_rule(sp, True, da) == select_density_rule(sp, True, db)
    assert select_density_rule(sp, False, da)[0] != select_density_rule(sp, False, db)[0]
    slant, _g, az = resolution_units("X", 0.25)
    assert select_density_rule(sp, True, da)[0] == pytest.approx(slant * az, rel=1e-12)


# ---------------------------------------------------------------- UF-03-08
def test_face_sigma_sum_equals_sigma0_true_area():
    f = face_frame(tilted_polygon(35.0, half=20.0), "t")
    sc = sample_face(f, -10.0, 10, 0.5, np.random.default_rng(1), "t")
    assert sc.n == math.ceil(10 * f.area_m2 / 0.5)
    assert abs(sc.sigma_m2.sum() - 0.1 * f.area_m2) <= 1e-12 * 0.1 * f.area_m2
    assert sc.pattern_refs == ("face:t",)
    assert sc.targets[0].id == "t" and sc.targets[0].kind == "surface"
    assert np.all((sc.phase0_rad >= 0) & (sc.phase0_rad < 2 * np.pi))
    for bad in ((-10.0, 9, 0.5), (11.0, 10, 0.5), (-10.0, 10, 1e-12)):
        with pytest.raises(SceneError):
            sample_face(f, *bad, np.random.default_rng(1), "t")


def test_face_points_on_plane_and_inside_polygon():
    poly = tilted_polygon(-25.0, half=15.0, center=(3.0, -2.0, 1.0))
    f = face_frame(poly, "t")
    sc = sample_face(f, -10.0, 10, 0.3, np.random.default_rng(2), "t")
    d = (sc.pos_m - f.origin_m) @ f.normal
    assert np.max(np.abs(d)) <= 1e-9
    uv = f.to_uv(sc.pos_m)
    assert np.allclose(np.abs(f.uv_m), 15.0, atol=1e-9)              # axis-aligned square in face coordinates
    assert np.all(np.abs(uv) <= 15.0 + 1e-9)
    # uniform: quadrant counts of the square agree within 5 sigma
    q = (uv[:, 0] > 0).astype(int) * 2 + (uv[:, 1] > 0)
    cnt = np.bincount(q, minlength=4)
    assert np.all(np.abs(cnt - sc.n / 4) <= 5 * math.sqrt(sc.n / 4))


def test_face_sampling_deterministic_for_seed():
    f = face_frame(tilted_polygon(15.0), "t")
    a = sample_face(f, -10.0, 10, 0.5, np.random.default_rng(5), "t")
    b = sample_face(f, -10.0, 10, 0.5, np.random.default_rng(5), "t")
    c = sample_face(f, -10.0, 10, 0.5, np.random.default_rng(6), "t")
    for name in ("pos_m", "sigma_m2", "phase0_rad"):
        assert np.array_equal(getattr(a, name), getattr(b, name))
    assert not np.array_equal(a.pos_m, c.pos_m)
    # RNG consumption: N (triangles) + 2N (barycentric) + N (phase), as UF-03-03
    r = np.random.default_rng(5)
    sample_face(f, -10.0, 10, 0.5, r, "t")
    r2 = np.random.default_rng(5)
    r2.random(4 * a.n)
    assert r.random() == r2.random()


# ---------------------------------------------------------------- P1-2 (2026-12-07): scattering faces
_SC = {"scattering": {"model": "spm", "rms_height_m": 1e-3, "corr_length_m": 10e-3, "correlation": "gaussian"},
       "material": {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}}


def test_density_rule_slant_cell_for_scattering_faces():
    cfg = geom0_config("X", targets=[{"id": "f", "kind": "surface", "polygon_m": [[-5, -5], [5, -5], [5, 5], [-5, 5]],
                                      "density": 10, **copy.deepcopy(_SC)}],
                       extra={"radar": {"polarization": "VV"}})
    vc = validate_config(cfg)
    t = vc["scene.targets"][0]
    cell, rule = select_density_rule(t, False, vc.derived)
    assert rule == "slant_cell" and cell == vc.derived.density_cell_slant_m2
    # the same P0-format polygon with sigma0_db keeps the P0 ground cell
    t0 = {k: v for k, v in t.items() if k not in ("scattering", "material")}
    assert select_density_rule({**t0, "sigma0_db": -10.0}, False, vc.derived)[1] == "ground_cell_p0"


def test_scattering_face_unit_sigma0_sum_equals_true_area():
    from radarsim.testing import run_chain
    for poly in ([[-5, -5], [5, -5], [5, 5], [-5, 5]], tilted_polygon(15.0, half=5.0).tolist()):
        cfg = geom0_config("X", targets=[{"id": "f", "kind": "surface", "polygon_m": poly, "density": 10,
                                          **copy.deepcopy(_SC)}],
                           extra={"radar": {"polarization": "HH"}, "platform": {"n_pulses": 24}})
        sc = run_chain(cfg, "scene")["sc"]
        r = sc.targets[0]
        assert r.sigma0_db is None and r.density_rule == "slant_cell" and r.scattering is not None
        assert abs(sc.sigma_m2.sum() - r.area_true_m2) <= 1e-12 * r.area_true_m2
        assert r.area_true_m2 == pytest.approx(100.0, rel=1e-12)
        assert sc.patterns[sc.pattern_id[0]].name == "face:f"
        assert type(sc.patterns[sc.pattern_id[0]]).__name__ == "ChannelPattern"
