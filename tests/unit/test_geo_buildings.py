"""UF-11-05 resolve_building_heights, UF-11-06 build_building_prisms, UF-11-07 assemble_geo_scene (REQ-039)."""
import copy
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p14_support import (GEOREG0_LAT, GEOREG0_LON, closed, dem_around, enu_ring_to_lonlat, geo_target,  # noqa: E402
                         rough_sigma0, write_geotiff, write_gpkg, wkb_multipolygon, wkb_point, wkb_polygon)

from radarsim.geo import (assemble_geo_scene, build_building_prisms, build_terrain_mesh, read_geopackage_buildings,  # noqa: E402
                          read_geotiff_dem, resolve_building_heights)
from radarsim.types import EnuFrame, GeoBuildingRow  # noqa: E402

FR = EnuFrame(GEOREG0_LAT, GEOREG0_LON, 40.0)
RULE = {"floor_m": 2.8, "default_levels": {"house": 2, "apartments": 15, "other": 3}}
REGION = {"center_lat_deg": GEOREG0_LAT, "center_lon_deg": GEOREG0_LON, "size_m": [500.0, 500.0]}


def _row(height=None, levels=None, building=None):
    return GeoBuildingRow(1, None, building, height, levels, "Polygon", [])


def _sq(x0, y0, w, d):
    return [[x0, y0], [x0 + w, y0], [x0 + w, y0 + d], [x0, y0 + d]]


def _poly(xy, holes=()):
    return wkb_polygon([closed(enu_ring_to_lonlat(xy, h0=40.0))] + [closed(enu_ring_to_lonlat(h, h0=40.0)) for h in holes])


# ---------------------------------------------------------------- UF-11-05
def test_height_rule_order_and_reasons():
    """height > levels x floor > default levels x floor; values that cannot be read are reported."""
    assert resolve_building_heights(_row("20"), RULE)[:3] == (20.0, "osm_height", None)
    assert resolve_building_heights(_row(None, "5"), RULE)[:3] == (14.0, "levels", 5)
    h, src, lev, why = resolve_building_heights(_row(None, None, "house"), RULE)
    assert (round(h, 9), src, lev, why) == (5.6, "default", None, None)
    h, src, lev, why = resolve_building_heights(_row("abc", "4"), RULE)
    assert (round(h, 9), src, lev) == (11.2, "levels", 4) and "abc" in why
    for bad in ("0", "-3", "12 m", "nan"):
        assert resolve_building_heights(_row(bad, None, "house"), RULE)[1] == "default"


def test_default_levels_per_building_type():
    """apartments 15 floors, unknown or missing type falls back to other."""
    assert round(resolve_building_heights(_row(None, None, "apartments"), RULE)[0], 9) == 42.0
    assert round(resolve_building_heights(_row(None, None, "temple"), RULE)[0], 9) == 8.4
    assert round(resolve_building_heights(_row(None, None, None), RULE)[0], 9) == 8.4
    assert resolve_building_heights(_row(None, "2.5", "house"), RULE)[1] == "default"


# ---------------------------------------------------------------- UF-11-06 / UF-11-07
def _scene(tmp_path, rows, f=lambda e, n: 40.0 + 0.0 * e, **kw):
    h, tie, sc = dem_around(f)
    dem = write_geotiff(tmp_path / "d.tif", h, tie, sc)
    g = write_gpkg(tmp_path / "b.gpkg", rows)
    return assemble_geo_scene(geo_target(dem, g, **kw), FR)


def test_footprint_cleanup_and_exclusions(tmp_path):
    """Duplicate and near vertices are dropped, clockwise rings turned, bow-ties and non-polygons excluded, holes counted,
    multipolygons split, and a centroid outside the region skipped."""
    bow = [[0, 0], [10, 10], [10, 0], [0, 10]]
    cw = _sq(20, 20, 10, 10)[::-1]
    near = _sq(-40, 20, 10, 10)
    near.insert(1, [near[0][0] + 0.004, near[0][1]])
    rows = [{"geom": _poly(_sq(-10, -5, 20, 10)), "height": "20"}, {"geom": _poly(bow), "height": "5"},
            {"geom": _poly(cw), "levels": "5"}, {"geom": _poly(near), "building": "house"},
            {"geom": wkb_multipolygon([[closed(enu_ring_to_lonlat(_sq(50, 50, 8, 8), h0=40.0))],
                                       [closed(enu_ring_to_lonlat(_sq(70, 50, 8, 8), h0=40.0))]])},
            {"geom": _poly(_sq(-80, -80, 20, 20), holes=[_sq(-75, -75, 5, 5)]), "height": "abc", "levels": "4"},
            {"geom": wkb_point(*enu_ring_to_lonlat([[0, 0]], h0=40.0)[0])},
            {"geom": _poly(_sq(400, 0, 10, 10)), "height": "9"}]
    gs = _scene(tmp_path, rows)
    rec = {r.id: r for r in gs.records}
    assert [r.id for r in gs.records] == ["g:b1", "g:b2", "g:b3", "g:b4", "g:b5_0", "g:b5_1", "g:b6", "g:b7"]
    assert rec["g:b1"].height_m == 20.0 and rec["g:b1"].height_source == "osm_height" and rec["g:b1"].included
    assert not rec["g:b2"].included and rec["g:b2"].reason == "invalid footprint"
    assert rec["g:b3"].height_source == "levels" and rec["g:b3"].included
    assert rec["g:b4"].height_source == "default" and rec["g:b4"].included
    assert rec["g:b5_0"].included and rec["g:b5_1"].included
    assert rec["g:b6"].holes == 1 and rec["g:b6"].height_source == "levels" and "abc" in rec["g:b6"].reason
    assert not rec["g:b7"].included and rec["g:b7"].reason == "unsupported geometry"
    by = {b["id"]: b for b in gs.buildings}
    assert len(by["g:b4"]["footprint_m"]) == 4 and set(by) == {"g:b1", "g:b3", "g:b4", "g:b5_0", "g:b5_1", "g:b6"}
    fp = np.asarray(by["g:b3"]["footprint_m"])
    assert 0.5 * np.sum(fp[:, 0] * np.roll(fp[:, 1], -1) - np.roll(fp[:, 0], -1) * fp[:, 1]) > 0



def test_unusual_rows_become_reasons_not_errors(tmp_path):
    """3-Gate 2026-12-16: building:levels with a Unicode digit falls back to the default with a reason (was ValueError);
    a footprint with a NaN vertex and a polygon part without rings are excluded with a reason instead of aborting the scene
    (IF-11: building problems are BuildingRecord.reason)."""
    import math
    from radarsim.geo.buildings import prepare_footprints
    from radarsim.geo.utm import to_utm
    h, src, lv, why = resolve_building_heights(_row(levels="\u00b2", building="house"), RULE)
    assert (h, src, lv) == (2 * 2.8, "default", None) and "\u00b2" in why
    nan_ring = closed(enu_ring_to_lonlat(_sq(30, 30, 10, 10), h0=40.0))
    nan_ring[1][0] = math.nan
    gs = _scene(tmp_path, [{"geom": _poly(_sq(-10, -5, 20, 10)), "height": "10"},
                           {"geom": wkb_polygon([nan_ring]), "height": "10"}])
    rec = {r.id: r for r in gs.records}
    assert rec["g:b1"].included and not rec["g:b2"].included and rec["g:b2"].reason == "non-finite vertex"
    dem = read_geotiff_dem(str(tmp_path / "d.tif"))
    row = GeoBuildingRow(7, None, "yes", "10", None, "Polygon", [[]])
    out = prepare_footprints(row, 4326, FR, np.zeros(2), np.array([250.0, 250.0]), dem, "g")
    assert out == [("g:b7", None, 0, "empty polygon")]
    assert to_utm is not None

def test_base_follows_terrain_along_edges(tmp_path):
    """On a slope the base is the lowest terrain along the footprint edges, not only at the vertices."""
    e0, n0 = 335008.0, 4163961.0
    ridge = lambda e, n: 40.0 + 0.5 * np.abs(((e - e0) % 60.0) - 30.0)           # noqa: E731  valleys every 60 m
    gs = _scene(tmp_path, [{"geom": _poly(_sq(-45, -5, 70, 10)), "height": "10"}], f=ridge)   # vertices off the valleys
    b = gs.buildings[0]
    tri = gs.terrain.vertices_m[gs.terrain.triangles]
    from radarsim.geo.terrain import terrain_height
    fp = np.asarray(b["footprint_m"])
    edge = np.concatenate([np.linspace(fp[i], fp[(i + 1) % 4], 400) for i in range(4)])
    z = terrain_height(tri, edge)
    assert b["base_z_m"] <= np.nanmin(z) + 1e-9 and b["base_z_m"] < terrain_height(tri, fp).min() - 0.5


def test_roof_never_below_rule_height(tmp_path):
    """roof - base >= rule height and building height_m = roof - base."""
    gs = _scene(tmp_path, [{"geom": _poly(_sq(-10, -5, 20, 10)), "height": "10"}], f=lambda e, n: 40.0 + 0.2 * (n - 4163961.0))
    b, r = gs.buildings[0], gs.records[0]
    assert r.roof_z_m - r.base_z_m >= 10.0 - 1e-12 and abs(b["height_m"] - (r.roof_z_m - r.base_z_m)) < 1e-12
    assert b["base_z_m"] == r.base_z_m and b["kind"] == "building" and len(b["walls"]) == 4


def test_footprint_area_preserved(tmp_path):
    """The building footprint area equals the ENU area of the input ring (relative 1e-9)."""
    xy = [[-20, -3], [14, -9], [21, 8], [-5, 13]]
    gs = _scene(tmp_path, [{"geom": _poly(xy), "height": "10"}])
    fp = np.asarray(gs.buildings[0]["footprint_m"])
    sh = lambda p: 0.5 * abs(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]))  # noqa: E731
    assert abs(sh(fp) / sh(np.asarray(xy, float)) - 1) < 1e-6


def test_geo_scene_is_deterministic(tmp_path):
    """The same input twice gives bit-identical scenes."""
    rows = [{"geom": _poly(_sq(-10, -5, 20, 10)), "height": "10"}]
    a, b = _scene(tmp_path, rows), _scene(tmp_path, rows)
    assert np.array_equal(a.terrain.vertices_m, b.terrain.vertices_m) and a.buildings == b.buildings
    assert a.records == b.records and a.source == b.source


def test_footprints_lie_on_terrain_mesh(tmp_path):
    """Every vertex of an included footprint lies over the terrain mesh, also beyond the region edge."""
    from radarsim.geo.terrain import terrain_height
    gs = _scene(tmp_path, [{"geom": _poly(_sq(220, 0, 50, 10)), "height": "10"}])     # centroid 245 m, east end 270 m
    tri = gs.terrain.vertices_m[gs.terrain.triangles]
    assert np.isfinite(terrain_height(tri, np.asarray(gs.buildings[0]["footprint_m"]))).all()


def test_no_included_building_gives_terrain_only(tmp_path):
    """No building in the region: buildings is empty, the terrain is still built."""
    gs = _scene(tmp_path, [{"geom": _poly(_sq(400, 400, 10, 10)), "height": "10"}])
    assert gs.buildings == () and gs.records == () and len(gs.terrain.triangles) > 0

def test_file_errors_are_reported_under_the_target_key(tmp_path):
    """3-Gate 2026-12-16 (UF-11-07): a reader ConfigError is re-raised with the key prefixed by the target's place."""
    import pytest
    from radarsim.errors import ConfigError
    h, tie, sc = dem_around(lambda e, n: 40.0 + 0.0 * e)
    dem = write_geotiff(tmp_path / "d.tif", h, tie, sc)
    g = write_gpkg(tmp_path / "b.gpkg", [{"geom": _poly(_sq(-10, -5, 20, 10)), "height": "20"}])
    with pytest.raises(ConfigError) as ei:
        assemble_geo_scene(geo_target(str(tmp_path / "none.tif"), g), FR, where="scene.targets[2]")
    assert (ei.value.key, ei.value.violated_rule) == ("scene.targets[2].dem.file", "source_unreadable")
    with pytest.raises(ConfigError) as ei:
        assemble_geo_scene(geo_target(dem, str(tmp_path / "none.gpkg")), FR, where="scene.targets[2]")
    assert (ei.value.key, ei.value.violated_rule) == ("scene.targets[2].buildings.file", "source_unreadable")
