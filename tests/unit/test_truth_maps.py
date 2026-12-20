"""UF-12-01 locate_terrain_points, UF-12-02 test_segment_occlusion, UF-12-03 rasterize_building_layover,
UF-12-04 assemble_truth_maps (REQ-040). Track along +x at y = z = 5000 m (GEOM0-like, 45 deg at the origin)."""
import ast
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p14_support import GEOREG0_LAT, GEOREG0_LON, small_geo  # noqa: E402

from radarsim.errors import TruthMapError  # noqa: E402
from radarsim.truth import (assemble_truth_maps, locate_terrain_points, rasterize_building_layover,  # noqa: E402
                            test_segment_occlusion as occluded)
from radarsim.types import BPGrid, EnuFrame  # noqa: E402

O = np.array([0.0, 5000.0, 5000.0])
D = np.array([1.0, 0.0, 0.0])
FR = EnuFrame(GEOREG0_LAT, GEOREG0_LON, 40.0)
BOX = (np.array([[10.0, 5.0], [-10.0, 5.0], [-10.0, -5.0], [10.0, -5.0]]), 0.0, 10.0)


def terrain(f, half=60.0, step=5.0):
    g = np.arange(-half, half + step / 2, step)
    out = []
    for x0, x1 in zip(g[:-1], g[1:]):
        for y0, y1 in zip(g[:-1], g[1:]):
            q = [np.array([x, y, f(x, y)]) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            out += [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]
    return np.asarray(out)


def grid(dx=2.0, dy=0.25, half=40.0):
    return BPGrid(np.arange(-half, half + 1e-9, dx), np.arange(-half, half + 1e-9, dy), 0.0, FR)


# ---------------------------------------------------------------- UF-12-01
def test_flat_terrain_points_lie_under_pixels():
    """Flat terrain at the grid height: the terrain point of each pixel is the pixel centre, one point per pixel."""
    g = grid()
    p, n, fold = locate_terrain_points(terrain(lambda x, y: 0.0), g, O, D)
    X, Y = np.meshgrid(g.x_m, g.y_m)
    np.testing.assert_allclose(p[..., 0], X, atol=1e-9)
    np.testing.assert_allclose(p[..., 1], Y, atol=1e-9)
    np.testing.assert_allclose(p[..., 2], 0.0, atol=1e-9)
    assert (n == 1).all() and fold == 0


def test_tilted_plane_height_matches_bisection():
    """On z = 0.1 y the terrain height equals a bisection of the same range condition along the zero-Doppler plane."""
    g = grid(dx=8.0, dy=1.0)
    p, n, _f = locate_terrain_points(terrain(lambda x, y: 0.1 * y), g, O, D)
    for i in range(0, len(g.y_m), 7):
        rho = np.hypot(g.y_m[i] - O[1], 0.0 - O[2])
        lo, hi = -60.0, 60.0
        f = lambda y: np.hypot(y - O[1], 0.1 * y - O[2]) - rho                   # noqa: E731
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
        if abs(lo) < 55:
            assert abs(p[i, 3, 2] - 0.1 * lo) <= 0.01 and n[i, 3] == 1


def test_foldover_keeps_highest_point_and_counts():
    """A slope facing the radar steeper than 90 deg - incidence folds over: several points, the highest one is kept."""
    step = lambda x, y: np.clip(-y * 5.0, 0.0, 20.0)                             # noqa: E731  rises away from the radar
    p, n, fold = locate_terrain_points(terrain(step, step=1.0), grid(dy=0.25, half=30.0), O, D)
    assert fold > 0 and n.max() >= 2
    i, j = np.argwhere(n >= 2)[0]
    assert p[i, j, 2] > 0.0



def test_terrain_across_the_track_keeps_look_side_points():
    """3-Gate 2026-12-16: terrain that also lies on the far side of the track (mirror of the pixel's zero-Doppler circle)
    adds no second point; one point per pixel on the look side and no fold-over (was n_points 2 everywhere)."""
    near = terrain(lambda x, y: 0.0)
    far = near.copy()
    far[..., 1] += 10000.0                                   # y = 9940 .. 10060: the mirror side of the track y = 5000
    g = grid(dx=8.0, dy=4.0)
    pt, n, fold = locate_terrain_points(np.concatenate([near, far]), g, O, D)
    assert fold == 0 and n.max() == 1 and (n == 1).all()
    assert np.nanmax(np.abs(pt[..., 1])) < 61.0


def test_nonfinite_grid_raises_geometry():
    """IF-12 failure mode: a NaN in grid x, y or z raises TruthMapError(map="geometry") (was a ValueError from int())."""
    tri = terrain(lambda x, y: 0.0)
    for bad in (BPGrid(np.array([0.0, np.nan, 4.0]), np.arange(-4.0, 4.1, 1.0), 0.0, FR),
                BPGrid(np.arange(-4.0, 4.1, 2.0), np.array([0.0, 1.0, np.nan]), 0.0, FR),
                BPGrid(np.arange(-4.0, 4.1, 2.0), np.arange(-4.0, 4.1, 1.0), np.nan, FR)):
        with pytest.raises(TruthMapError) as ei:
            locate_terrain_points(tri, bad, O, D)
        assert ei.value.map == "geometry"
        with pytest.raises(TruthMapError) as ei:
            rasterize_building_layover([BOX], tri, bad, O, D)
        assert ei.value.map == "geometry"

def test_pixels_outside_terrain_are_nan():
    """Pixels whose range circle misses the terrain are NaN with no point."""
    p, n, _f = locate_terrain_points(terrain(lambda x, y: 0.0, half=10.0), grid(), O, D)
    out = np.abs(grid().y_m) > 12
    assert np.isnan(p[out, :, 0]).all() and (n[out] == 0).all()


# ---------------------------------------------------------------- UF-12-02
def _ends(pts):
    pts = np.asarray(pts, float)
    return O + ((pts - O) @ D)[:, None] * D


def test_segment_blocked_by_box_prism_walls_and_roof():
    """Behind the box within h tan(theta) is blocked, beyond it and beside the box is not."""
    pts = np.array([[0.0, -10.0, 0.0], [0.0, -14.0, 0.0], [0.0, -16.0, 0.0], [0.0, 8.0, 0.0], [15.0, -10.0, 0.0]])
    b = occluded(pts, _ends(pts), [BOX], np.zeros((0, 3, 3)), np.full(len(pts), -1))
    assert b.tolist() == [True, True, False, False, False]


def test_segment_blocked_by_terrain_ridge():
    """A 20 m ridge at y = 0 hides the terrain behind it."""
    ridge = terrain(lambda x, y: max(0.0, 20.0 - 4.0 * abs(y)), step=1.0)
    pts = np.array([[0.0, -8.0, 0.0], [0.0, 8.0, 0.0]])
    assert occluded(pts, _ends(pts), [], ridge, np.full(2, -1)).tolist() == [True, False]


def test_skip_prism_and_start_on_terrain():
    """A back-wall point is hidden by its own box unless the box is skipped; a terrain point is not hidden by itself."""
    pts = np.array([[0.0, -5.0, 5.0]])
    assert occluded(pts, _ends(pts), [BOX], np.zeros((0, 3, 3)), np.array([-1])).tolist() == [True]
    assert occluded(pts, _ends(pts), [BOX], np.zeros((0, 3, 3)), np.array([0])).tolist() == [False]
    flat = terrain(lambda x, y: 0.0)
    q = np.array([[3.0, 7.0, 0.0]])
    assert occluded(q, _ends(q), [], flat, np.array([-1])).tolist() == [False]


# ---------------------------------------------------------------- UF-12-03
def _column(a, g, x=0.0):
    return a[:, int(np.argmin(np.abs(g.x_m - x)))]


def test_box_layover_interval_and_roof_priority():
    """The box roof and front wall image into [y_f, y_f + h cot(theta)] = [5, 15] within a cell; the roof wins."""
    g = grid(dy=0.1)
    lay, mat = rasterize_building_layover([BOX], terrain(lambda x, y: 0.0), g, O, D)
    on = g.y_m[_column(lay, g) == 1]
    assert abs(on.min() - 5.0) <= 0.35 and abs(on.max() - 15.0) <= 0.35
    assert (_column(mat, g)[_column(lay, g) == 1] == 2).all()


def test_back_and_side_walls_not_imaged():
    """Walls facing away image nothing: no layover over [y_b, y_f]; wall pixels lie only in the front-wall image."""
    g = grid(dy=0.1)
    lay, mat = rasterize_building_layover([BOX], terrain(lambda x, y: 0.0), g, O, D)
    mid = (g.y_m > -4.5) & (g.y_m < 4.5)
    wall_rows = g.y_m[np.any(mat == 3, axis=1)]
    assert (_column(lay, g)[mid] == 0).all() and (wall_rows.size == 0 or (wall_rows.min() > 4.5 and wall_rows.max() < 15.5))


def test_occluded_wall_points_not_marked():
    """A low box right behind a 30 m box is hidden: its front wall and roof image nowhere."""
    tall = (np.array([[10.0, 15.0], [-10.0, 15.0], [-10.0, 5.0], [10.0, 5.0]]), 0.0, 30.0)
    low = (np.array([[10.0, -5.0], [-10.0, -5.0], [-10.0, -10.0], [10.0, -10.0]]), 0.0, 10.0)
    g = grid(dy=0.1, half=50.0)
    lay, _m = rasterize_building_layover([tall, low], terrain(lambda x, y: 0.0), g, O, D)
    col = _column(lay, g)
    assert not col[(g.y_m > -4.0) & (g.y_m < 4.0)].any() and col[(g.y_m > 16) & (g.y_m < 44)].all()


# ---------------------------------------------------------------- UF-12-04
def _geo(tmp_path):
    from radarsim.geo import assemble_geo_scene
    t = small_geo(tmp_path)
    return assemble_geo_scene(t, FR)


def test_truth_maps_shapes_and_building_shadow_exclusive(tmp_path):
    """Five maps of the grid shape; pixels with a building have no shadow; the box shadow, building and layover
    intervals of REQ-040 within a cell."""
    gs = _geo(tmp_path)
    g = grid(dy=0.1)
    tm = assemble_truth_maps(gs, g, O, D)
    for a in tm.arrays().values():
        assert a.shape == g.shape
    assert not (tm.shadow[tm.building > 0]).any()
    col = lambda a: _column(a, g)                                              # noqa: E731
    sh, bd, lay = g.y_m[col(tm.shadow) == 1], g.y_m[col(tm.building) > 0], g.y_m[col(tm.layover) == 1]
    assert abs(sh.min() + 15.0) <= 0.35 and abs(sh.max() + 5.0) <= 0.35
    assert abs(bd.min() + 5.0) <= 0.35 and abs(bd.max() - 5.0) <= 0.35
    assert abs(lay.min() - 5.0) <= 0.35 and abs(lay.max() - 15.0) <= 0.35
    m = col(tm.material)
    assert (m[col(tm.layover) == 1] == 2).all() and (m[(col(tm.building) > 0) & (col(tm.layover) == 0)] == 0).all()
    assert (m[(g.y_m < -20) | (g.y_m > 20)] == 1).all()
    assert tm.legend == {"0": "none", "1": "ground", "2": "roof", "3": "wall"}


def test_truth_maps_deterministic(tmp_path):
    """The same input twice gives identical maps."""
    gs = _geo(tmp_path)
    a, b = assemble_truth_maps(gs, grid(), O, D), assemble_truth_maps(gs, grid(), O, D)
    for k in a.arrays():
        assert np.array_equal(a.arrays()[k], b.arrays()[k], equal_nan=True)


def test_missing_geo_scene_raises():
    """No geo scene, a non-unit or non-finite track: TruthMapError."""
    with pytest.raises(TruthMapError):
        assemble_truth_maps(None, grid(), O, D)
    with pytest.raises(TruthMapError):
        locate_terrain_points(terrain(lambda x, y: 0.0), grid(), O, 2 * D)
    with pytest.raises(TruthMapError):
        locate_terrain_points(terrain(lambda x, y: 0.0), grid(), O + np.nan, D)


def test_truth_maps_import_no_chain_module():
    """IF-12 does not import IF-10, the scattering models or the synthesis (independent truth)."""
    import radarsim.truth.maps as m
    names = set()
    for node in ast.walk(ast.parse(Path(m.__file__).read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            names.add(("." * node.level) + (node.module or ""))
        elif isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
    assert not any(n.startswith(("..raytracing", "..scattering", "..signal", "..scene", "..mesh")) for n in names), names


# ------------------------------------------------------------------ P1-5 (UF-12-05, REQ-048)
def _lc_fixture(tmp_path):
    from p15_support import STEP, landcover_tif
    from radarsim.geo.landcover import read_land_cover_rasters
    from radarsim.types import EnuFrame
    frame = EnuFrame(37.6, 127.13, 40.0)
    codes = np.array([[10, 80], [50, 30]], np.uint8)
    canopy = np.array([[18, 255], [255, 255]], np.uint8)
    lat0, lon0 = frame.lat0_deg + STEP, frame.lon0_deg - STEP
    f = landcover_tif(tmp_path / "lc.tif", codes, lon0, lat0)
    g = landcover_tif(tmp_path / "ch.tif", canopy, lon0, lat0)
    classes = {10: {"kind": "volume", "canopy_height_m": 15.0, "extinction_db_per_m": 0.8, "gamma0_db": -7.0},
               30: {"kind": "volume", "canopy_height_m": 0.5, "extinction_db_per_m": 3.0, "gamma0_db": -13.0},
               50: {"kind": "ground"}, 80: {"kind": "water", "u10_m_s": 5.0, "wind_dir_deg": 0.0, "material": {"name": "water"}}}
    lc = read_land_cover_rasters({"file": str(f), "classes": classes,
                                  "canopy_height": {"file": str(g), "codes": [10], "min_height_m": 2.0}})
    from radarsim.calibration.geodesy import convert_enu_geodetic
    centres = [[lat0 - (r + 0.5) * STEP, lon0 + (c + 0.5) * STEP, 40.0] for r in range(2) for c in range(2)]
    pts = convert_enu_geodetic(np.array(centres), frame, "to_enu")
    return lc, frame, pts


def test_land_cover_truth_sets_vegetation_water_and_height(tmp_path):
    from radarsim.truth.maps import rasterize_land_cover_truth
    lc, frame, pts = _lc_fixture(tmp_path)
    points = np.full((2, 3, 3), np.nan)
    points[0, :2] = pts[:2]
    points[1, :2] = pts[2:]
    material = np.array([[1, 1, 0], [1, 1, 0]], np.uint8)
    mat, canopy, code = rasterize_land_cover_truth(points, lc, frame, material)
    assert mat.tolist() == [[4, 5, 0], [1, 4, 0]]
    assert canopy.dtype == np.float32 and canopy.tolist() == [[18.0, 0.0, 0.0], [0.0, 0.5, 0.0]]
    assert code.tolist() == [[10, 80, 0], [50, 30, 0]]


def test_land_cover_truth_keeps_roof_and_wall_priority(tmp_path):
    from radarsim.errors import TruthMapError
    from radarsim.truth.maps import rasterize_land_cover_truth
    lc, frame, pts = _lc_fixture(tmp_path)
    points = np.stack([pts[:2], pts[2:]])
    material = np.array([[2, 3], [1, 2]], np.uint8)
    mat, canopy, code = rasterize_land_cover_truth(points, lc, frame, material)
    assert mat.tolist() == [[2, 3], [1, 2]] and code.tolist() == [[0, 0], [50, 0]] and not canopy.any()
    with pytest.raises(TruthMapError):
        rasterize_land_cover_truth(points[:1], lc, frame, material)


def test_truth_maps_without_land_cover_unchanged():
    from radarsim.types import TruthMaps
    t = TruthMaps(np.zeros((1, 1), np.float32), np.zeros((1, 1), np.int32), np.zeros((1, 1), np.uint8),
                  np.zeros((1, 1), np.uint8), np.ones((1, 1), np.uint8), {}, np.zeros(3), np.array([1.0, 0, 0]), 0)
    assert list(t.arrays()) == list(TruthMaps.ARRAYS)


def test_flight_plan_track_dir_from_aperture_ref():
    """P2-1 (UF-12-04): Given a flight-plan PlatformState whose aperture-centre pulse velocity is 0.6 deg off u_ref
    (turbulent sway), When the truth track is chosen, Then track_dir = u_ref and the origin is that pulse; a
    straight-line state keeps the pulse velocity."""
    import math
    from radarsim.runner.core import truth_track
    from radarsim.types import PlatformState
    K = 11
    a = math.radians(0.6)
    vel = np.tile([100.0, 0.0, 0.0], (K, 1))
    vel[K // 2] = [100.0 * math.cos(a), 100.0 * math.sin(a), 0.0]
    pos = np.column_stack([np.arange(K) * 0.3, np.full(K, 5000.0), np.full(K, 5000.0)])
    fp = PlatformState(np.arange(K) / 300.0, pos, vel, EnuFrame(), "flight_plan", aperture_ref=np.array([1.0, 0, 0]))
    o, d = truth_track(fp)
    assert np.array_equal(o, pos[K // 2]) and np.array_equal(d, [1.0, 0.0, 0.0])
    sl = PlatformState(np.arange(K) / 300.0, pos, vel, EnuFrame(), "straight_line")
    _o, d2 = truth_track(sl)
    assert d2 == pytest.approx([math.cos(a), math.sin(a), 0.0])
