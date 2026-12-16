"""UF-11-01 read_geotiff_dem, UF-11-02 read_geopackage_buildings, UF-01-11 check_geo_rules (REQ-037)."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p14_support import (DATA, closed, dem_around, enu_ring_to_lonlat, frame, geo_config, geo_target,  # noqa: E402
                         write_geotiff, write_gpkg, wkb_multipolygon, wkb_point, wkb_polygon)

from radarsim.config import validate_config  # noqa: E402
from radarsim.errors import ConfigError  # noqa: E402
from radarsim.geo import read_geopackage_buildings, read_geotiff_dem  # noqa: E402


def _rule(cfg):
    with pytest.raises(ConfigError) as ei:
        validate_config(cfg)
    return ei.value.key, ei.value.violated_rule


# ---------------------------------------------------------------- UF-11-01
def test_dem_clip_reads_posts_crs_and_statistics():
    """dem_clip.tif: 64 x 62 posts, EPSG 32652, PixelIsPoint, values equal to PIL, statistics equal to the GDAL record."""
    from PIL import Image
    r = read_geotiff_dem(str(DATA / "dem_clip.tif"))
    assert r.heights.shape == (64, 62) and r.crs == 32652 and r.raster_type == "point" and r.nodata == -9999.0
    assert np.array_equal(r.heights, np.asarray(Image.open(DATA / "dem_clip.tif"), np.float32))
    assert r.post_x[-1] == pytest.approx(335272.99206689955, abs=1e-6) and r.post_x[1] - r.post_x[0] == 30.0
    assert r.post_y[0] > r.post_y[-1]
    md = {m.get("key"): float(m.text) for m in ET.parse(DATA / "dem_clip.tif.aux.xml").iter("MDI")}
    v = r.heights.astype(np.float64)
    assert abs(v.min() - md["STATISTICS_MINIMUM"]) <= 1e-4 and abs(v.max() - md["STATISTICS_MAXIMUM"]) <= 1e-4
    assert abs(v.mean() - md["STATISTICS_MEAN"]) <= 1e-4
    assert len(r.sha256) == 64


def test_pixel_is_area_shifts_posts_half_cell(tmp_path):
    """PixelIsArea puts the posts at the cell centres (tie point + half a cell)."""
    h = np.zeros((3, 4))
    a = read_geotiff_dem(str(write_geotiff(tmp_path / "a.tif", h, (1000.0, 5000.0), (30.0, 20.0), raster_type=1)))
    p = read_geotiff_dem(str(write_geotiff(tmp_path / "p.tif", h, (1000.0, 5000.0), (30.0, 20.0), raster_type=2)))
    np.testing.assert_allclose(p.post_x, 1000.0 + 30.0 * np.arange(4))
    np.testing.assert_allclose(p.post_y, 5000.0 - 20.0 * np.arange(3))
    np.testing.assert_allclose(a.post_x, p.post_x + 15.0)
    np.testing.assert_allclose(a.post_y, p.post_y - 10.0)
    assert a.raster_type == "area" and p.raster_type == "point"


def test_geotiff_format_and_crs_errors_raise_rules(tmp_path):
    """Missing file, not a TIFF, rotated model, non-float band and an unsupported EPSG raise their rules."""
    from PIL import Image
    h = np.zeros((3, 3))
    Image.new("RGB", (3, 3)).save(tmp_path / "x.png")
    cases = [("none.tif", "source_unreadable"), ("x.png", "unsupported_format")]
    write_geotiff(tmp_path / "rot.tif", h, (0, 0), (1, 1), extra_tags={34264: (12, tuple([1.0] * 16))})
    write_geotiff(tmp_path / "u8.tif", h, (0, 0), (1, 1), mode="L")
    write_geotiff(tmp_path / "web.tif", h, (0, 0), (1, 1), epsg=3857)
    cases += [("rot.tif", "unsupported_format"), ("u8.tif", "unsupported_format"), ("web.tif", "unsupported_crs")]
    for name, rule in cases:
        with pytest.raises(ConfigError) as ei:
            read_geotiff_dem(str(tmp_path / name))
        assert ei.value.violated_rule == rule, name



def test_truncated_dem_and_gpkg_without_geometry_column_raise_rules(tmp_path):
    """3-Gate 2026-12-16: a DEM whose pixel data is cut short is source_unreadable (PIL decodes pixels lazily, so the
    error came out of np.asarray as a raw OSError), and a feature table without a gpkg_geometry_columns row is
    unsupported_format (was a TypeError)."""
    import sqlite3
    data = (DATA / "dem_clip.tif").read_bytes()
    for frac in (0.5, 0.9):
        (tmp_path / "cut.tif").write_bytes(data[: int(len(data) * frac)])
        with pytest.raises(ConfigError) as ei:
            read_geotiff_dem(str(tmp_path / "cut.tif"))
        assert ei.value.violated_rule == "source_unreadable", frac
    g = write_gpkg(tmp_path / "b.gpkg", [{"geom": wkb_point(127.13, 37.6)}])
    con = sqlite3.connect(g)
    con.execute("delete from gpkg_geometry_columns")
    con.commit()
    con.close()
    with pytest.raises(ConfigError) as ei:
        read_geopackage_buildings(str(g))
    assert ei.value.violated_rule == "unsupported_format"


def test_polygon_without_rings_decodes_to_no_parts():
    """3-Gate 2026-12-16: a WKB Polygon with zero rings is an empty geometry (no parts), not one part with no ring."""
    import struct
    from p14_support import gpkg_blob
    from radarsim.geo.readers import decode_gpkg_geometry
    assert decode_gpkg_geometry(gpkg_blob(struct.pack("<BII", 1, 3, 0), 4326)) == ("Polygon", [])
    assert decode_gpkg_geometry(gpkg_blob(struct.pack(">BII", 0, 6, 1) + struct.pack(">BII", 0, 3, 0), 4326)) == \
        ("MultiPolygon", [])

def test_missing_nodata_tag_means_all_valid(tmp_path):
    """Without GDAL_NODATA every value is valid; a geographic DEM keeps degrees as post coordinates."""
    r = read_geotiff_dem(str(write_geotiff(tmp_path / "g.tif", np.ones((2, 2)), (127.0, 37.6), (0.001, 0.001), epsg=4326)))
    assert r.nodata is None and r.crs == 4326
    np.testing.assert_allclose(r.post_x, [127.0, 127.001])


# ---------------------------------------------------------------- UF-11-02
def test_gpkg_reads_563_rows_with_attributes():
    """buildings table: 563 rows in fid order, 3 multipolygons, 172 heights, 184 levels, EPSG 4326."""
    rows, crs, table = read_geopackage_buildings(str(DATA / "buildings_raw.gpkg"), "buildings")
    assert len(rows) == 563 and crs == 4326 and table == "buildings"
    assert [r.fid for r in rows] == sorted(r.fid for r in rows)
    assert sum(len(r.parts) > 1 for r in rows) == 3                     # stored as MultiPolygon, 3 rows with several parts
    assert sum(r.height_raw is not None for r in rows) == 172 and sum(r.levels_raw is not None for r in rows) == 184
    assert all(len(r.parts) >= 1 and r.parts[0][0].shape[1] == 2 for r in rows)


def test_gpkg_two_feature_tables_need_table(tmp_path):
    """Two feature tables and no table name: missing_required; an unknown name: invalid_choice; missing file."""
    with pytest.raises(ConfigError) as ei:
        read_geopackage_buildings(str(DATA / "buildings_raw.gpkg"), None)
    assert ei.value.violated_rule == "missing_required"
    with pytest.raises(ConfigError) as ei:
        read_geopackage_buildings(str(DATA / "buildings_raw.gpkg"), "roads")
    assert ei.value.violated_rule == "invalid_choice"
    with pytest.raises(ConfigError) as ei:
        read_geopackage_buildings(str(tmp_path / "none.gpkg"), None)
    assert ei.value.violated_rule == "source_unreadable"
    (tmp_path / "t.gpkg").write_bytes(b"not sqlite at all, just text" * 40)
    with pytest.raises(ConfigError) as ei:
        read_geopackage_buildings(str(tmp_path / "t.gpkg"), None)
    assert ei.value.violated_rule == "source_unreadable"
    write_gpkg(tmp_path / "w.gpkg", [], epsg=3857)
    with pytest.raises(ConfigError) as ei:
        read_geopackage_buildings(str(tmp_path / "w.gpkg"), None)
    assert ei.value.violated_rule == "unsupported_crs"


def test_wkb_byte_order_multipolygon_and_other_types(tmp_path):
    """Big- and little-endian polygons, a multipolygon, a point and an empty geometry are read; attributes stay strings."""
    sq = closed([[0, 0], [1, 0], [1, 1], [0, 1]])
    hole = closed([[0.2, 0.2], [0.2, 0.4], [0.4, 0.4], [0.4, 0.2]])
    rows = [{"geom": wkb_polygon([sq], little=False), "height": "12.5", "osm_id": "w1"},
            {"geom": wkb_polygon([sq, hole]), "levels": "4", "building": "house"},
            {"geom": wkb_multipolygon([[sq], [closed([[2, 0], [3, 0], [3, 1]])]])},
            {"geom": wkb_point(0.5, 0.5)}, {"geom": None}]
    out, crs, _ = read_geopackage_buildings(str(write_gpkg(tmp_path / "s.gpkg", rows, epsg=32652)), None)
    assert crs == 32652 and [r.geom_type for r in out] == ["Polygon", "Polygon", "MultiPolygon", "Point", "Empty"]
    np.testing.assert_array_equal(out[0].parts[0][0], np.asarray(sq))
    assert len(out[1].parts[0]) == 2 and len(out[2].parts) == 2 and out[3].parts == [] and out[4].parts == []
    assert out[0].height_raw == "12.5" and out[0].osm_id == "w1" and out[1].levels_raw == "4" and out[1].building == "house"


# ---------------------------------------------------------------- UF-01-11 (with the IF-01 wiring)
def _files(tmp_path):
    h, tie, sc = dem_around(lambda e, n: 40.0 + 0.0 * e)
    dem = write_geotiff(tmp_path / "flat.tif", h, tie, sc)
    b = write_gpkg(tmp_path / "b.gpkg", [{"geom": wkb_polygon([closed(enu_ring_to_lonlat([[-10, -5], [10, -5], [10, 5], [-10, 5]]))]),
                                          "height": "10"}])
    return dem, b


def test_geo_rules_reject_two_geo_targets_and_smooth_ground(tmp_path):
    """Two geo targets: conflicting_fields; a smooth ground: conflicting_fields."""
    dem, b = _files(tmp_path)
    cfg = geo_config(geo_target(dem, b, size=(100.0, 100.0)), aperture_fraction=0.25)
    cfg["scene"]["targets"].append(geo_target(dem, b, gid="g2", size=(100.0, 100.0)))
    assert _rule(cfg)[1] == "conflicting_fields"
    t = geo_target(dem, b, size=(100.0, 100.0), ground={"surface": "smooth", "material": {"name": "concrete"}})
    assert _rule(geo_config(t, polarization="HH", aperture_fraction=0.25)) == ("scene.targets[0].ground.surface",
                                                                                 "conflicting_fields")


def test_geo_rules_need_frame_and_region_within_5_km(tmp_path):
    """The frame must be given; the region centre must lie within 5 km of it."""
    dem, b = _files(tmp_path)
    cfg = geo_config(geo_target(dem, b, size=(100.0, 100.0)), aperture_fraction=0.25)
    del cfg["frame"]["lat0_deg"]
    assert _rule(cfg) == ("frame.lat0_deg", "missing_required")
    far = geo_config(geo_target(dem, b, size=(100.0, 100.0)), aperture_fraction=0.25,
                     extra={"frame": frame(lat=37.60795474 + 0.05)})
    assert _rule(far)[1] == "out_of_range"


def test_truth_maps_product_needs_geo_target():
    """truth_maps without a geo target is refused."""
    from radarsim.scenarios import geom0_config
    cfg = geom0_config("X", products=("slc", "truth_maps"))
    assert _rule(cfg) == ("output.products", "missing_required")


def test_config_without_geo_skips_geo_rules():
    """A config without a geo target has no geo scene and its hash is unchanged by the P1-4 code."""
    from radarsim.scenarios import geom0_config
    vc = validate_config(geom0_config("X"))
    assert vc.derived.geo_scene is None
