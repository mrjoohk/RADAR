"""REQ-038 / REQ-039 integration: GEOREG0 terrain mesh, terrain sub-scatterers and LOD1 buildings from the real data."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import scene_of  # noqa: E402
from p14_support import DATA, GEOREG0_H0, GEOREG0_LAT, GEOREG0_LON, georeg0_config  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.geo.readers import read_geopackage_buildings, read_geotiff_dem  # noqa: E402
from radarsim.geo.terrain import point_in_polygon, posts_to_enu, terrain_height  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402


def _frame():
    return EnuFrame(GEOREG0_LAT, GEOREG0_LON, GEOREG0_H0)


def _outside_area(tri, footprints, n=40):
    """3D area of the terrain triangles outside the footprints (barycentric sampling of each triangle)."""
    i, j = np.meshgrid(np.arange(n), np.arange(n))
    keep = i + j < n
    u, v = (i[keep] + 1 / 3) / n, (j[keep] + 1 / 3) / n
    total = 0.0
    for t in tri:
        a3 = 0.5 * np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0]))
        p = t[0, :2] + u[:, None] * (t[1, :2] - t[0, :2]) + v[:, None] * (t[2, :2] - t[0, :2])
        inside = np.zeros(len(p), bool)
        for fp in footprints:
            lo, hi = fp.min(axis=0), fp.max(axis=0)
            m = np.all((p >= lo) & (p <= hi), axis=1)
            if m.any():
                inside[m] |= point_in_polygon(p[m], fp)
        total += a3 * (1.0 - inside.mean())
    return total


@pytest.fixture(scope="module")
def georeg0():
    cfg = georeg0_config(products=("slc",))
    return validate_config(cfg).derived.geo_scene, scene_of(cfg)


def test_georeg0_terrain_and_buildings(georeg0):
    """REQ-038: 2 triangles per cell, DEM values of the vertices bit identical, no terrain point inside an included
    footprint, terrain sigma sum = outside 3D area x 1 (SPM unit sigma0) within 1 %. REQ-039: 89 rows recorded, fid 289
    excluded (footprint outside DEM), 88 included (38 osm_height, 50 default, 0 levels), OSM heights kept, base below the
    terrain along the edges and roof - base >= rule height."""
    gs, (sc, _mesh) = georeg0
    info = gs.terrain_info
    assert info["n_triangles"] == 2 * info["n_cells"] == gs.terrain.triangles.shape[0]
    raster = read_geotiff_dem(str(DATA / "dem_clip.tif"))
    frame = _frame()
    r, c = gs.terrain_dem_index[:, 0], gs.terrain_dem_index[:, 1]
    assert np.array_equal(gs.terrain.vertices_m, posts_to_enu(raster, r, c, frame))   # DEM post values used as stored
    ground = sc.targets[0]
    assert ground.id == "geo" and ground.kind == "mesh"
    pts = sc.pos_m[ground.index]
    for fp in gs.footprints_xy:
        lo, hi = fp.min(axis=0), fp.max(axis=0)
        m = np.all((pts[:, :2] >= lo) & (pts[:, :2] <= hi), axis=1)
        assert not point_in_polygon(pts[m, :2], fp).any()
    tri = gs.terrain.vertices_m[gs.terrain.triangles]
    want = _outside_area(tri, gs.footprints_xy)
    got = float(np.sum(sc.sigma_m2[ground.index]))
    assert abs(got / want - 1.0) <= 0.01, (got, want)
    recs = gs.records
    assert len(recs) == 89 and sum(x.included for x in recs) == 88 == len(gs.buildings)
    out = [x for x in recs if not x.included]
    assert [x.id for x in out] == ["geo:b289"] and out[0].reason == "footprint outside DEM"
    src = [x.height_source for x in recs if x.included]
    assert src.count("osm_height") == 38 and src.count("default") == 50 and src.count("levels") == 0
    by_id = {x.id: x for x in recs}
    rows, _crs, _t = read_geopackage_buildings(str(DATA / "buildings_raw.gpkg"), "buildings")
    osm = {row.fid: row.height_raw for row in rows}
    for b, fp in zip(gs.buildings, gs.footprints_xy):
        x = by_id[b["id"]]
        if x.height_source == "osm_height":
            assert x.height_m == float(osm[int(x.id.split(":b")[1].split("_")[0])])
        k = np.linspace(0.0, 1.0, 21)[:, None]
        edge = np.concatenate([a + k * (q - a) for a, q in zip(fp, np.roll(fp, -1, axis=0))])
        assert b["base_z_m"] <= float(np.min(terrain_height(tri, edge))) + 1e-9
        assert x.roof_z_m - x.base_z_m >= x.height_m - 1e-9
