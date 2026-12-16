"""UF-11-04 build_terrain_mesh (REQ-038)."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p14_support import DATA, GEOREG0_LAT, GEOREG0_LON, dem_around, write_geotiff  # noqa: E402

from radarsim.calibration.geodesy import convert_enu_geodetic  # noqa: E402
from radarsim.errors import ConfigError  # noqa: E402
from radarsim.geo import build_terrain_mesh, read_geotiff_dem  # noqa: E402
from radarsim.geo.utm import from_utm  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402

FR = EnuFrame(GEOREG0_LAT, GEOREG0_LON, 40.0)
REGION = {"center_lat_deg": GEOREG0_LAT, "center_lon_deg": GEOREG0_LON, "size_m": [500.0, 500.0]}


def _normals(src):
    t = src.vertices_m[src.triangles]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    return n / np.linalg.norm(n, axis=1, keepdims=True)


def _inside_any(xy, src):
    t = src.vertices_m[src.triangles][:, :, :2]
    a, b, c = t[:, 0], t[:, 1], t[:, 2]

    def cr(p, q, r):
        return (q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0])
    out = []
    for p in xy:
        p = p[None]
        d1, d2, d3 = cr(a, b, p), cr(b, c, p), cr(c, a, p)
        out.append(bool(np.any((d1 >= -1e-9) & (d2 >= -1e-9) & (d3 >= -1e-9))))
    return np.array(out)


def test_flat_dem_normals_within_1e4_rad_and_region_covered(tmp_path):
    """Flat DEM: normals within 1e-4 rad of the local zenith, the region square covered, vertices exact."""
    h, tie, sc = dem_around(lambda e, n: 40.0 + 0.0 * e)
    r = read_geotiff_dem(str(write_geotiff(tmp_path / "f.tif", h, tie, sc)))
    src, idx, info = build_terrain_mesh(r, REGION, [], FR)
    ang = np.arccos(np.clip(_normals(src)[:, 2], -1, 1))
    assert ang.max() <= 1e-4 and src.kind == "geo_dem" and src.group_names == ("ground",)
    g = np.linspace(-250, 250, 21)
    X, Y = np.meshgrid(g, g)
    assert _inside_any(np.column_stack([X.ravel(), Y.ravel()]), src).all()
    lon, lat = from_utm(r.post_x[idx[:, 1]], r.post_y[idx[:, 0]], 52)
    enu = convert_enu_geodetic(np.column_stack([lat, lon, r.heights[idx[:, 0], idx[:, 1]]]), FR, "to_enu")
    assert np.max(np.abs(enu - src.vertices_m)) <= 1e-9
    assert info["n_triangles"] == len(src.triangles) == 2 * info["n_cells"]


def test_tilted_dem_normal_rotated_by_convergence(tmp_path):
    """A DEM rising 10 % to UTM grid east has normals equal to the plane normal turned by the grid convergence."""
    e0 = 335008.0
    h, tie, sc = dem_around(lambda e, n: 40.0 + 0.1 * (e - e0))
    r = read_geotiff_dem(str(write_geotiff(tmp_path / "t.tif", h, tie, sc)))
    src, _i, _f = build_terrain_mesh(r, REGION, [], FR)
    lon0 = math.radians(GEOREG0_LON - 129.0)
    gamma = math.atan(math.tan(lon0) * math.sin(math.radians(GEOREG0_LAT)))      # grid convergence (east of true north)
    nu = np.array([-0.1, 0.0, 1.0]) / math.hypot(0.1, 1.0)                        # plane normal in grid axes
    rot = np.array([[math.cos(gamma), math.sin(gamma), 0], [-math.sin(gamma), math.cos(gamma), 0], [0, 0, 1]])
    want = rot @ nu
    ang = np.arccos(np.clip(_normals(src) @ want, -1, 1))
    assert ang.max() <= 2e-4, (math.degrees(gamma), ang.max())


def test_cells_cover_region_and_building_footprints(tmp_path):
    """Cells overlapping the region or a cover polygon are taken; a polygon outside the region adds cells."""
    h, tie, sc = dem_around(lambda e, n: 40.0 + 0.0 * e, half_m=450.0)
    r = read_geotiff_dem(str(write_geotiff(tmp_path / "f.tif", h, tie, sc)))
    a, _i, ia = build_terrain_mesh(r, REGION, [], FR)
    poly = np.array([[240.0, 0.0], [300.0, 0.0], [300.0, 40.0], [240.0, 40.0]])
    b, _j, ib = build_terrain_mesh(r, REGION, [poly], FR)
    assert ib["n_cells"] > ia["n_cells"] and ib["dem_cells_with_buildings"] >= 2
    assert _inside_any(poly, b).all() and not _inside_any(poly[1:3], a).all()
    xs = a.vertices_m[:, 0]
    assert xs.min() >= -250 - 31 and xs.max() <= 250 + 31        # at most one cell beyond the region


def test_nodata_and_region_outside_dem_raise(tmp_path):
    """A nodata post in a used cell and a region beyond the posts raise out_of_range."""
    h, tie, sc = dem_around(lambda e, n: 40.0 + 0.0 * e)
    h[h.shape[0] // 2, h.shape[1] // 2] = -9999.0
    r = read_geotiff_dem(str(write_geotiff(tmp_path / "n.tif", h, tie, sc, nodata=-9999)))
    with pytest.raises(ConfigError) as ei:
        build_terrain_mesh(r, REGION, [], FR)
    assert ei.value.violated_rule == "out_of_range" and "nodata" in str(ei.value)
    h2, tie2, sc2 = dem_around(lambda e, n: 40.0 + 0.0 * e, half_m=120.0)
    r2 = read_geotiff_dem(str(write_geotiff(tmp_path / "s.tif", h2, tie2, sc2)))
    with pytest.raises(ConfigError) as ei:
        build_terrain_mesh(r2, REGION, [], FR)
    assert ei.value.violated_rule == "out_of_range"


def test_vertex_dem_values_bit_identical_and_enu_exact():
    """Real DEM over GEOREG0: two triangles per cell, the source DEM value of every vertex equals the file value."""
    r = read_geotiff_dem(str(DATA / "dem_clip.tif"))
    src, idx, info = build_terrain_mesh(r, REGION, [], EnuFrame(GEOREG0_LAT, GEOREG0_LON, 38.145))
    assert len(src.triangles) == 2 * info["n_cells"] and info["n_cells"] > 0
    assert idx.dtype == np.int32 and idx[:, 0].max() < 64 and idx[:, 1].max() < 62
    from PIL import Image
    file_vals = np.asarray(Image.open(DATA / "dem_clip.tif"), np.float32)[idx[:, 0], idx[:, 1]]
    assert np.array_equal(r.heights[idx[:, 0], idx[:, 1]], file_vals)
    assert info["height_range_m"][0] == float(file_vals.min()) and info["height_range_m"][1] == float(file_vals.max())
    assert (_normals(src)[:, 2] > 0).all()
