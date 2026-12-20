"""REQ-054 / UF-03-28 curvature moves, UF-02-05 recheck on moved points, UF-03-05 assembly (P2-1)."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import FRAME, point  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.curvature import ellipsoid_normal_e, move_points, move_targets  # noqa: E402
from radarsim.errors import ConfigError  # noqa: E402
from radarsim.evaluation.platform_ref import height_above  # noqa: E402
from radarsim.scenarios import geom0_config  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402

FR = EnuFrame(FRAME["lat0_deg"], FRAME["lon0_deg"], FRAME["h0_m"])


def test_points_height_matches_geodetic_1e_6():
    """Given 10^4 points within 50 km horizontally and z in [-100, 3000] m, When moved, Then the independent
    ellipsoid height (UF-08-47) equals h0 + z to 1e-6 m and x, y are unchanged."""
    rng = np.random.default_rng(4)
    r = 50e3 * np.sqrt(rng.uniform(0, 1, 10_000))
    a = rng.uniform(0, 2 * np.pi, 10_000)
    p = np.column_stack([r * np.cos(a), r * np.sin(a), rng.uniform(-100, 3000, 10_000)])
    q = move_points(p, FR)
    assert np.max(np.abs(height_above(q, FRAME) - p[:, 2])) <= 1e-6
    assert np.array_equal(q[:, :2], p[:, :2])
    assert move_points(np.zeros((0, 3)), FR).shape == (0, 3)


def _square(cx, cy, half=100.0, z=0.0):
    return {"id": "sq", "kind": "surface", "polygon_m": [[cx - half, cy - half], [cx + half, cy - half],
                                                         [cx + half, cy + half], [cx - half, cy + half]],
            "z_m": z, "sigma0_db": -10.0, "density": 10}


def test_rigid_polygon_normal_and_distances():
    """Given a 200 m square at E (0, 8000) and a box building, When moved, Then the reference point's ellipsoid height
    is h0 + z (1e-6 m), the polygon normal is the ellipsoid normal there (1e-9 rad) and vertex distances are kept
    (1e-9 m); the building keeps its footprint shape and moves its base by the reference shift."""
    sq = _square(0.0, 8000.0)
    bld = {"id": "b", "kind": "building", "footprint_m": [[-10, 7990], [10, 7990], [10, 8010], [-10, 8010]],
           "base_z_m": 0.0, "height_m": 20.0, "walls": {}, "roof": {}}
    m_sq, m_b = move_targets([sq, bld], FR)
    v0 = np.column_stack([np.asarray(sq["polygon_m"]), np.zeros(4)])
    v1 = np.asarray(m_sq["polygon_m"])
    ref = v1.mean(axis=0)
    assert abs(height_above(ref[None], FRAME)[0]) <= 1e-6
    nrm = np.cross(v1[1] - v1[0], v1[2] - v1[1])
    nrm /= np.linalg.norm(nrm)
    n_e = ellipsoid_normal_e(ref[None], FR)[0]
    assert math.acos(min(1.0, float(nrm @ n_e))) <= 1e-9
    d0 = np.linalg.norm(v0[:, None] - v0[None], axis=2)
    d1 = np.linalg.norm(v1[:, None] - v1[None], axis=2)
    assert np.max(np.abs(d1 - d0)) <= 1e-9
    assert "z_m" not in m_sq and sq["polygon_m"][0] == [-100.0, 7900.0]          # input dict unchanged
    fp0, fp1 = np.asarray(bld["footprint_m"]), np.asarray(m_b["footprint_m"])
    assert np.allclose(fp1 - fp0, (fp1 - fp0)[0], atol=1e-12)
    assert m_b["base_z_m"] == pytest.approx(move_points(np.array([[0.0, 8000.0, 0.0]]), FR)[0, 2], abs=1e-6)


def test_canonical_orientation_and_mesh_reference_point():
    """Given a canonical target and an inline mesh, When moved, Then the canonical position follows the point rule
    and the mesh moves rigidly about its vertex mean (vertex distances kept). Inline meshes carry no transform after
    normalisation; the file-mesh reference is test_file_mesh_reference_is_its_loaded_vertex_mean (3-Gate
    2026-12-19, A12)."""
    can = {"id": "c", "kind": "canonical", "position_m": [0.0, 6000.0, 0.0], "shape": "trihedral", "dims_m": [1.0]}
    verts = [[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]]
    m2 = {"id": "m2", "kind": "mesh", "vertices_m": [[x + 50, y + 9000, z] for x, y, z in verts],
          "triangles": [[0, 1, 2]], "groups": {}}
    c, b = move_targets([can, m2], FR)
    assert c["position_m"] == pytest.approx(list(move_points(np.array([can["position_m"]]), FR)[0]), abs=1e-9)
    vb = np.asarray(b["vertices_m"])
    vb0 = np.asarray(m2["vertices_m"])
    assert np.allclose(vb.mean(axis=0), move_points(vb0.mean(axis=0)[None], FR)[0], atol=1e-9)
    assert np.allclose(np.linalg.norm(vb[1] - vb[0]), 10.0, atol=1e-9)


def test_geo_targets_skipped():
    """Given a geo target among synthetic ones, When moved, Then the geo dict is returned as it is (same object)."""
    geo = {"id": "g", "kind": "geo", "region": {}}
    out = move_targets([geo, point("p", 0.0, 3000.0)], FR)
    assert out[0] is geo and out[1]["position_m"][2] < 0.0


def test_reference_beyond_50km_rejected():
    """Given reference points exactly 50 km and 60 km from the frame origin, When moved, Then the first passes and
    the second raises ConfigError(scene.targets[1], out_of_range) with the distance in km."""
    move_targets([point("a", 0.0, 50_000.0)], FR)
    with pytest.raises(ConfigError) as e:
        move_targets([point("a", 0.0, 50_000.0), point("b", 60_000.0, 0.0)], FR)
    assert e.value.key == "scene.targets[1]" and e.value.violated_rule == "out_of_range"
    assert "60.000 km" in e.value.detail


def _curv_cfg(y=8000.0, z_m=0.0):
    cfg = geom0_config("X", targets=[point("p0", 0.0, y)], grid_center=(0.0, y), grid_cells=(20, 20),
                       extra={"platform": {"position_m": [0.0, y + 5000.0, 5000.0]}, "frame": dict(FRAME)})
    cfg["grid"]["z_m"] = z_m
    return cfg


def test_trajectory_recheck_uses_moved_points():
    """Given a curvature scene whose receive window is computed on the moved points, When IF-02 rechecks the
    trajectory, Then it passes with the moved points and the same window rejects the flat (unmoved) scene points:
    the flat scene lies about 5 m higher (8 km from the origin), outside the window built for the moved scene."""
    from radarsim.trajectory import recheck_geometry
    cfg = _curv_cfg()
    cfg["scene"]["earth_curvature"] = True
    vc = validate_config(cfg)
    from radarsim.trajectory import build_platform_state
    ps = build_platform_state(vc)
    assert recheck_geometry(ps.pos_m, ps.vel_mps, vc)
    import dataclasses
    flat = dataclasses.replace(vc, derived=dataclasses.replace(vc.derived, earth_curvature=False))
    # a window shrunk to the moved scene: the flat points (~5 m closer to the radar in range) fall outside it
    later = vc.derived.t_win_s + 2 * 3.0 / 299792458.0
    tight = dataclasses.replace(flat, derived=dataclasses.replace(flat.derived, t_win_s=later))
    with pytest.raises(ConfigError) as e:
        recheck_geometry(ps.pos_m, ps.vel_mps, tight)
    assert e.value.violated_rule == "scene_outside_window"
    curved_tight = dataclasses.replace(vc, derived=dataclasses.replace(vc.derived, t_win_s=later))
    assert recheck_geometry(ps.pos_m, ps.vel_mps, curved_tight)       # moved points: still inside (4 m PSF margin)


def test_assembly_without_curvature_bitwise_unchanged():
    """Given the same scene with earth_curvature absent and false, When the scatterers are built, Then positions are
    bit identical (UF-03-28 not called); with true the point target is lowered by about 5.0 m at 8 km."""
    from radarsim.runner.core import make_rng_streams
    from radarsim.scene import build_scene
    out = {}
    for tag, val in (("absent", None), ("false", False), ("true", True)):
        cfg = _curv_cfg()
        if val is not None:
            cfg["scene"]["earth_curvature"] = val
        vc = validate_config(cfg)
        sc = build_scene(vc, make_rng_streams(1)[0])
        out[tag] = np.asarray(sc.pos_m)
    assert out["absent"].tobytes() == out["false"].tobytes()
    assert -5.2 < out["true"][0, 2] < -4.8


# ---------------------------------------------------------------- 3-Gate review 2026-12-19 (A3, A4, A6)
def _file_mesh_config(tmp_path, y0):
    from p11_support import GROUPS_ROUGH
    obj = tmp_path / f"tri{int(y0)}.obj"
    obj.write_text(f"v 0 {y0} 0\nv 10 {y0} 0\nv 0 {y0 + 10} 0\nf 1 2 3\n")
    tg = [{"id": "m", "kind": "mesh", "file": str(obj), "units_m": 1.0, "groups": GROUPS_ROUGH}]
    cfg = geom0_config("X", targets=tg, extra={"frame": dict(FRAME)})
    cfg["scene"]["earth_curvature"] = True
    return cfg


def test_file_mesh_reference_is_its_loaded_vertex_mean(tmp_path):
    """Given a file mesh (no translate) whose triangle lies at y = 8000 m and one at y = 60 km, When the curvature
    view is built from its loaded vertices, Then the 8 km mesh is lowered by the point rule at its vertex mean
    (-5.03 m, to 1e-6 m) and the 60 km mesh is refused with out_of_range on scene.targets[0]."""
    from radarsim.config import mesh
    from radarsim.config.platform import curvature_view, file_mesh_refs, frame_of
    from radarsim.config.validate import normalize_config
    n = normalize_config(_file_mesh_config(tmp_path, 8000.0))
    refs = file_mesh_refs(n, None)
    v0 = mesh.load_mesh_sources(n["scene.targets"].value)[0]["m"].vertices_m
    assert np.allclose(refs["m"], v0.mean(axis=0), atol=1e-12)
    W = curvature_view(n, frame_of(n), refs)
    v1 = mesh.load_mesh_sources(W["scene.targets"].value)[0]["m"].vertices_m
    want = move_points(v0.mean(axis=0)[None], FR)[0]
    assert np.allclose(v1.mean(axis=0), want, atol=1e-6) and want[2] < -5.0
    n2 = normalize_config(_file_mesh_config(tmp_path, 60000.0))
    with pytest.raises(ConfigError) as e:
        curvature_view(n2, frame_of(n2), file_mesh_refs(n2, None))
    assert (e.value.key, e.value.violated_rule) == ("scene.targets[0]", "out_of_range")


def test_flat_surface_at_origin_keeps_its_form():
    """Given a 2-D surface polygon centred on the frame origin (R = I), When moved, Then the dict keeps polygon_m
    [n, 2] and z_m within 1e-12 m (the P0 sampling path is unchanged); off the origin it becomes the rotated 3-D
    polygon."""
    sq = {"id": "s", "kind": "surface", "polygon_m": [[-3.0, -3.0], [3.0, -3.0], [3.0, 3.0], [-3.0, 3.0]],
          "z_m": 0.0, "sigma0_db": -10.0, "density": 10}
    (m,) = move_targets([sq], FR)
    assert np.asarray(m["polygon_m"]).shape == (4, 2)
    assert np.allclose(m["polygon_m"], sq["polygon_m"], atol=1e-12) and abs(m["z_m"] - sq["z_m"]) <= 1e-12
    far = dict(sq, polygon_m=[[x, y + 8000.0] for x, y in sq["polygon_m"]])
    (mf,) = move_targets([far], FR)
    assert np.asarray(mf["polygon_m"]).shape == (4, 3) and "z_m" not in mf


def test_receive_window_regions_bracket_the_curved_grid():
    """Given a 4 km x 4 km grid centred at (0, 8000) and a radar at (0, 3000, 5000) between the frame origin and the
    grid, When the curvature grid view is used for the receive-window regions, Then the range extent of the regions
    covers every moved grid lattice point (min and max to 1e-6 m)."""
    from radarsim.config.platform import curvature_grid_view, frame_of
    from radarsim.config.validate import normalize_config, range_extent, scene_regions
    cfg = geom0_config("X", extra={"frame": dict(FRAME)})
    cfg["grid"] = {"origin_m": [-2000.0, 6000.0], "spacing_m": [10.0, 10.0], "size": [401, 401], "z_m": 0.0}
    cfg["scene"]["earth_curvature"] = True
    n = normalize_config(cfg)
    W = curvature_grid_view(dict(n), n, frame_of(n))
    pts, regions = scene_regions(W, {})
    radar = np.array([[0.0, 3000.0, 5000.0]])
    rmin, rmax = range_extent(radar, pts, regions)
    xs, ys = np.meshgrid(np.linspace(-2000, 2000, 41), np.linspace(6000, 10000, 41))
    lat = move_points(np.column_stack([xs.ravel(), ys.ravel(), np.zeros(xs.size)]), FR)
    r = np.linalg.norm(lat - radar, axis=1)
    assert rmin <= r.min() + 1e-6 and rmax >= r.max() - 1e-6


# ---------------------------------------------------------------- 3-Gate (2026-12-20): UF-03-28 branch coverage
def test_volume_moves_rigidly_with_its_reference_point():
    """Given a 2-D and a 3-D volume footprint 20 km out, When moved, Then every vertex shifts by the reference point's
    move (2-D: x, y and base_z_m; 3-D: x, y, z) and the moved reference lies at ellipsoid height h0 + base."""
    from radarsim.curvature import reference_point
    xy = [[-50.0, 19950.0], [50.0, 19950.0], [50.0, 20050.0], [-50.0, 20050.0]]
    v2 = {"id": "v2", "kind": "volume", "vertices": xy, "base_z_m": 5.0, "canopy_height_m": 10.0}
    v3 = {"id": "v3", "kind": "volume", "vertices": [p + [5.0] for p in xy], "canopy_height_m": 10.0}
    r2, r3 = reference_point(v2), reference_point(v3)
    assert np.allclose(r2, [0.0, 20000.0, 5.0]) and np.allclose(r3, [0.0, 20000.0, 5.0])
    m2, m3 = move_targets([v2, v3], FR)
    shift = move_points(r2[None], FR)[0] - r2
    assert np.allclose(np.asarray(m2["vertices"]), np.asarray(xy) + shift[:2], atol=1e-9)
    assert m2["base_z_m"] == pytest.approx(5.0 + shift[2], abs=1e-9) and shift[2] < -20.0
    assert np.allclose(np.asarray(m3["vertices"]), np.asarray(v3["vertices"]) + shift, atol=1e-9)
    assert abs(height_above(reference_point(m2)[None], FRAME)[0] - 5.0) <= 1e-6


def test_three_d_polygon_reference_is_its_vertex_mean():
    """Given a 3-D polygon, Then its reference point is the vertex mean and the moved mean lies at h0 + z."""
    from radarsim.curvature import reference_point
    poly = [[-100.0, 9900.0, 2.0], [100.0, 9900.0, 2.0], [100.0, 10100.0, 4.0], [-100.0, 10100.0, 4.0]]
    t = {"id": "s3", "kind": "surface", "polygon_m": poly, "sigma0_db": -10.0, "density": 10}
    assert np.allclose(reference_point(t), np.mean(poly, axis=0))
    m = move_targets([t], FR)[0]
    assert abs(height_above(np.mean(m["polygon_m"], axis=0)[None], FRAME)[0] - 3.0) <= 1e-6


def test_file_mesh_without_loaded_reference_is_refused():
    """Given a file mesh and no loaded reference point, Then it has no reference point and the move is refused with
    missing_required on scene.earth_curvature (never moved from a guessed point)."""
    from radarsim.curvature import reference_geodetic, reference_point
    t = {"id": "f", "kind": "mesh", "file": "m.obj"}
    assert reference_point(t) is None and reference_point(t, {"other": [0.0, 0.0, 0.0]}) is None
    with pytest.raises(ConfigError) as e:
        move_targets([t], FR)
    assert e.value.key == "scene.earth_curvature" and e.value.violated_rule == "missing_required"
    geo = {"id": "g", "kind": "geo", "region": {}}
    rows = reference_geodetic([geo, point("p", 0.0, 3000.0)], FR)
    assert [r["id"] for r in rows] == ["p"]


def test_empty_normals_and_non_convergence(monkeypatch):
    """Given no points, Then the normal array is [0, 3]; given a solve allowed one step only, Then a point 50 km out
    does not reach 1e-6 m and the run stops with out_of_range (no silent half-moved point)."""
    import radarsim.curvature as cv
    assert ellipsoid_normal_e(np.zeros((0, 3)), FR).shape == (0, 3)
    monkeypatch.setattr(cv, "MAX_ITER", 0)
    with pytest.raises(ConfigError) as e:
        cv.move_points(np.array([[0.0, 50e3, 0.0]]), FR)
    assert e.value.violated_rule == "out_of_range"
