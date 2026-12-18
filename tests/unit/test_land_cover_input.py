"""REQ-043 unit tests: land-cover reader (UF-11-08), lookup (UF-11-09), region summary of UF-11-07 and the model
assignment guard rails of UF-03-27."""
import math

import numpy as np
import pytest
from PIL import Image

from p15_support import CANOPY, GEOREG0_CLASS_PIXELS, STEP, WORLDCOVER, landcover_tif
from p14_support import GEOREG0_H0, GEOREG0_LAT, GEOREG0_LON
from radarsim.calibration.geodesy import convert_enu_geodetic
from radarsim.errors import ConfigError
from radarsim.geo.landcover import lookup_land_cover, read_land_cover_rasters, summarize_region
from radarsim.geo.terrain import region_enu
from radarsim.types import EnuFrame

TREE = {"kind": "volume", "canopy_height_m": 15.0, "extinction_db_per_m": 0.8, "gamma0_db": -7.0}
CLASSES = {10: TREE, 30: {"kind": "volume", "canopy_height_m": 0.5, "extinction_db_per_m": 3.0, "gamma0_db": -13.0},
           40: {"kind": "volume", "canopy_height_m": 1.0, "extinction_db_per_m": 2.5, "gamma0_db": -11.0},
           50: {"kind": "ground"}, 60: {"kind": "ground"},
           80: {"kind": "water", "u10_m_s": 5.0, "wind_dir_deg": 0.0, "material": {"name": "water"}}}


def _spec(canopy=True, classes=CLASSES):
    s = {"file": str(WORLDCOVER), "classes": classes}
    if canopy:
        s["canopy_height"] = {"file": str(CANOPY), "codes": [10], "min_height_m": 2.0}
    return s


def test_land_cover_reader_matches_pil_and_tie_point():
    lc = read_land_cover_rasters(_spec())
    np.testing.assert_array_equal(lc.classes, np.asarray(Image.open(WORLDCOVER)))
    np.testing.assert_array_equal(lc.canopy_m, np.asarray(Image.open(CANOPY)))
    assert lc.classes.dtype == np.uint8 and lc.classes.shape == (263, 309)
    assert abs(lc.lon0_deg - 127.1105) <= 1e-9
    assert abs(lc.lat0_deg - (39.0 - 16552 / 12000)) <= 1e-9
    assert abs(lc.step_deg - 1 / 12000) <= 1e-15
    assert [f["sha256"][:8] for f in lc.files] == ["ab688263", "7d105791"]


def test_land_cover_reader_rejects_crs_grid_and_format(tmp_path):
    codes = np.full((4, 4), 10, np.uint8)
    utm = landcover_tif(tmp_path / "utm.tif", codes, 335000.0, 4164000.0, 10.0, epsg=32652)
    with pytest.raises(ConfigError) as e:
        read_land_cover_rasters({"file": str(utm), "classes": CLASSES})
    assert e.value.violated_rule == "unsupported_crs"
    a = landcover_tif(tmp_path / "a.tif", codes, 127.0, 37.0)
    b = landcover_tif(tmp_path / "b.tif", codes, 127.0 + STEP, 37.0)
    with pytest.raises(ConfigError) as e:
        read_land_cover_rasters({"file": str(a), "classes": CLASSES,
                                 "canopy_height": {"file": str(b), "codes": [10], "min_height_m": 2.0}})
    assert e.value.violated_rule == "conflicting_fields"
    from p14_support import geotiff_bytes
    (tmp_path / "f.tif").write_bytes(geotiff_bytes(codes.astype(np.float32), (127.0, 37.0), (STEP, STEP), epsg=4326,
                                                   raster_type=1))
    with pytest.raises(ConfigError) as e:
        read_land_cover_rasters({"file": str(tmp_path / "f.tif"), "classes": CLASSES})
    assert e.value.violated_rule == "unsupported_format"
    with pytest.raises(ConfigError) as e:
        read_land_cover_rasters({"file": str(tmp_path / "none.tif"), "classes": CLASSES})
    assert e.value.violated_rule == "source_unreadable"
    with pytest.raises(ConfigError) as e:
        read_land_cover_rasters({"file": str(a), "classes": {50: {"kind": "ground"}},
                                 "canopy_height": {"file": str(a), "codes": [10], "min_height_m": 2.0}})
    assert e.value.violated_rule == "missing_required"


def _synthetic(tmp_path, frame):
    """4 x 4 pixels: classes 10 | 30 over 50 | 80 in 2 x 2 blocks; canopy 20 m, one nodata pixel in block 10."""
    codes = np.array([[10, 10, 30, 30], [10, 10, 30, 30], [50, 50, 80, 80], [50, 50, 80, 80]], np.uint8)
    canopy = np.full((4, 4), 20, np.uint8)
    canopy[1, 1] = 255
    lat0 = frame.lat0_deg + 2 * STEP
    lon0 = frame.lon0_deg - 2 * STEP
    f = landcover_tif(tmp_path / "lc.tif", codes, lon0, lat0)
    g = landcover_tif(tmp_path / "ch.tif", canopy, lon0, lat0)
    return read_land_cover_rasters({"file": str(f), "classes": CLASSES,
                                    "canopy_height": {"file": str(g), "codes": [10], "min_height_m": 2.0}}), codes, lat0, lon0


def test_lookup_codes_on_synthetic_raster(tmp_path):
    frame = EnuFrame(37.6, 127.13, 40.0)
    lc, codes, lat0, lon0 = _synthetic(tmp_path, frame)
    r, c = np.mgrid[0:4, 0:4]
    lat = lat0 - (r.ravel() + 0.5) * STEP
    lon = lon0 + (c.ravel() + 0.5) * STEP
    enu = convert_enu_geodetic(np.column_stack([lat, lon, np.full(16, 40.0)]), frame, "to_enu")
    got, h, src = lookup_land_cover(lc, enu, frame)
    np.testing.assert_array_equal(got, codes.ravel())
    with pytest.raises(ValueError):
        lookup_land_cover(lc, enu + np.array([500.0, 0.0, 0.0]), frame)
    assert lookup_land_cover(lc, np.zeros((0, 3)), frame)[0].shape == (0,)


def test_lookup_canopy_height_sources_default_and_clip(tmp_path):
    frame = EnuFrame(37.6, 127.13, 40.0)
    lc, codes, lat0, lon0 = _synthetic(tmp_path, frame)
    r, c = np.mgrid[0:4, 0:4]
    enu = convert_enu_geodetic(np.column_stack([lat0 - (r.ravel() + 0.5) * STEP, lon0 + (c.ravel() + 0.5) * STEP,
                                                np.full(16, 40.0)]), frame, "to_enu")
    _, h, src = lookup_land_cover(lc, enu, frame)
    h, src = h.reshape(4, 4), src.reshape(4, 4)
    assert h[0, 0] == 20.0 and src[0, 0] == 1                     # tree from the canopy file
    assert h[1, 1] == 15.0 and src[1, 1] == 2                     # nodata -> class default
    assert h[0, 2] == 0.5 and src[0, 2] == 2                      # grass: class value
    assert h[2, 0] == 0.0 and src[2, 0] == 0 and h[3, 3] == 0.0   # ground, water
    tall = lc.canopy_m.copy()
    tall[0, 0] = 80
    import dataclasses
    _, h2, s2 = lookup_land_cover(dataclasses.replace(lc, canopy_m=tall), enu[:1], frame)
    assert h2[0] == 60.0 and s2[0] == 3


def test_georeg0_region_class_counts():
    frame = EnuFrame(GEOREG0_LAT, GEOREG0_LON, GEOREG0_H0)
    _, _, sq = region_enu({"center_lat_deg": GEOREG0_LAT, "center_lon_deg": GEOREG0_LON, "size_m": [500.0, 500.0]}, frame)
    lc = summarize_region(read_land_cover_rasters(_spec()), sq, frame, "land_cover")
    assert lc.class_pixels == GEOREG0_CLASS_PIXELS
    assert lc.codes_in_region == (10, 30, 40, 50, 60)
    assert lc.canopy_height_source["data"] + lc.canopy_height_source["default"] == 583
    assert lc.canopy_height_source["default"] == 28 and lc.canopy_height_source["clipped"] == 0
    with pytest.raises(ConfigError) as e:
        summarize_region(read_land_cover_rasters(_spec(classes={k: v for k, v in CLASSES.items() if k != 40})), sq,
                         frame, "land_cover")
    assert e.value.violated_rule == "missing_required" and "40" in str(e.value)
    with pytest.raises(ConfigError) as e:
        summarize_region(read_land_cover_rasters(_spec()), sq * 20.0, frame, "land_cover")
    assert e.value.violated_rule == "out_of_range"


def test_geo_scene_land_cover_coverage_and_table_checks(tmp_path):
    """UF-11-07 P1-5: GeoScene.land_cover summary, region coverage and class-table coverage (ConfigError)."""
    import copy
    from p14_support import geo_config
    from p15_support import tiny_land_cover_geo
    from radarsim.config import validate_config
    from radarsim.scenarios import grid_cells_for
    geo = tiny_land_cover_geo(tmp_path)
    kw = dict(aperture_fraction=0.25, h0=40.0, polarization="HH", grid_cells=grid_cells_for(25.0, 25.0, 0.25))
    vc = validate_config(geo_config(geo, **kw))
    lc = vc.derived.geo_scene.land_cover
    assert lc.codes_in_region == (10, 50) and sum(lc.class_pixels.values()) > 10
    assert vc.derived.geo_scene.frame is not None and vc.derived.volume_cell_m2 == vc.derived.density_cell_slant_m2
    g2 = copy.deepcopy(geo)
    del g2["land_cover"]["classes"]["50"]
    with pytest.raises(ConfigError) as e:
        validate_config(geo_config(g2, **kw))
    assert e.value.violated_rule == "missing_required" and "land_cover.classes" in e.value.key
    g3 = copy.deepcopy(geo)
    g3["region"]["size_m"] = [4000.0, 4000.0]
    with pytest.raises(ConfigError) as e:
        validate_config(geo_config(g3, **kw))
    assert e.value.violated_rule == "out_of_range"


def test_assign_models_keeps_ground_rows_unchanged(tmp_path):
    """UF-03-27: land cover changes only the model of the terrain rows, not their positions, sigma or phases; tree rows
    get d = h_v (flat), the nodata pixel the class default."""
    import copy
    from p11_support import scene_of
    from p14_support import geo_config
    from p15_support import tiny_land_cover_geo
    from radarsim.scenarios import grid_cells_for
    kw = dict(aperture_fraction=0.25, h0=40.0, polarization="HH", grid_cells=grid_cells_for(25.0, 25.0, 0.25))
    geo = tiny_land_cover_geo(tmp_path)
    sc, _ = scene_of(geo_config(geo, **kw))
    plain = copy.deepcopy(geo)
    del plain["land_cover"]
    sc0, _ = scene_of(geo_config(plain, **kw))
    n0 = sc0.n
    assert sc.volume_rows.start == n0
    for a in ("pos_m", "sigma_m2", "phase0_rad", "pattern_id"):
        np.testing.assert_array_equal(getattr(sc, a)[:n0], getattr(sc0, a))
    depth = np.asarray(sc.canopy.depth_m[:n0])
    tree = depth > 0
    assert tree.any() and set(np.round(np.unique(depth[tree]), 9)) <= {12.0, 15.0}
    assert np.all(sc.pos_m[:n0][tree][:, 0] < 1.0)                 # tree class is west of the origin


def test_assign_models_rejects_unknown_code(tmp_path):
    import dataclasses
    from p11_support import scene_of
    from p14_support import geo_config
    from p15_support import tiny_land_cover_geo
    from radarsim.errors import SceneError
    from radarsim.scene_volume import assign_land_cover_models
    from radarsim.scenarios import grid_cells_for
    from radarsim.config import validate_config
    kw = dict(aperture_fraction=0.25, h0=40.0, polarization="HH", grid_cells=grid_cells_for(25.0, 25.0, 0.25))
    cfg = geo_config(tiny_land_cover_geo(tmp_path), **kw)
    vc = validate_config(cfg)
    sc, mesh = scene_of(cfg)
    gs = vc.derived.geo_scene
    lc = dataclasses.replace(gs.land_cover, class_table={50: {"kind": "ground"}})
    rec = next(r for r in sc.targets if r.id == "g")
    part = dataclasses.replace(sc, pos_m=sc.pos_m[rec.index], targets=())
    with pytest.raises(SceneError):
        assign_land_cover_models(part, np.asarray(sc.tri_id[rec.index]), mesh, lc, gs.frame, 1.0, (),
                                 np.random.default_rng(0), "HH", {"sigma0_db": -10.0}, None, 1.0, sc.patterns, "g")


# ---------------------------------------------------------------- 3-Gate 2026-12-18 (UF-11-07, UF-03-27)
def _relabel(tmp_path, inside_code, outside_code, drop_outside=False):
    """The tiny land-cover geo with its class raster rewritten: inside_code where the pixel centre is within the
    40 m region square, outside_code elsewhere (the terrain mesh reaches about 30 m from the centre)."""
    from p14_support import geo_config
    from p15_support import landcover_tif, tiny_land_cover_geo
    from radarsim.calibration.geodesy import convert_enu_geodetic
    from radarsim.config import validate_config
    from radarsim.scenarios import grid_cells_for
    tmp_path.mkdir(parents=True, exist_ok=True)
    geo = tiny_land_cover_geo(tmp_path)
    kw = dict(aperture_fraction=0.25, h0=40.0, products=("slc",), polarization="HH",
              grid_cells=grid_cells_for(25.0, 25.0, 0.25))
    gs = validate_config(geo_config(geo, **kw)).derived.geo_scene
    lc, fr = gs.land_cover, gs.frame
    n = lc.classes.shape[0]
    rr, cc = np.mgrid[0:n, 0:n]
    lat = lc.lat0_deg - (rr + 0.5) * lc.step_deg
    lon = lc.lon0_deg + (cc + 0.5) * lc.step_deg
    enu = convert_enu_geodetic(np.column_stack([lat.ravel(), lon.ravel(), np.full(lat.size, fr.h0_m)]), fr, "to_enu")
    ins = ((np.abs(enu[:, 0]) <= 20.0) & (np.abs(enu[:, 1]) <= 20.0)).reshape(n, n)
    landcover_tif(tmp_path / "lc.tif", np.where(ins, inside_code, outside_code).astype(np.uint8), lc.lon0_deg,
                  lc.lat0_deg)
    return geo_config(geo, **kw)


def test_terrain_vertices_outside_the_region_are_checked(tmp_path):
    """UF-11-07 (3-Gate 2026-12-18): nodata at a terrain vertex outside the region square is out_of_range at validation
    (not a SceneError later); a volume class met only outside the region joins codes_in_region, so a run without a
    channel is rejected (UF-01-12)."""
    from radarsim.config import validate_config
    with pytest.raises(ConfigError) as e:
        validate_config(_relabel(tmp_path / "a", 50, 0))
    assert e.value.violated_rule == "out_of_range" and e.value.key.endswith("land_cover.file")
    cfg = _relabel(tmp_path / "b", 50, 10)
    assert validate_config(cfg).derived.geo_scene.land_cover.codes_in_region == (10, 50)
    del cfg["radar"]["polarization"]
    with pytest.raises(ConfigError) as e:
        validate_config(cfg)
    assert e.value.key == "radar.polarization" and e.value.violated_rule == "missing_required"


def test_raster_must_cover_the_terrain_mesh(tmp_path):
    """UF-11-07 (3-Gate 2026-12-18): a raster that covers the region square but not the whole terrain mesh is
    out_of_range at validation (it was an uncaught ValueError in the scene)."""
    from p14_support import geo_config
    from p15_support import STEP, landcover_tif, tiny_land_cover_geo
    from p14_support import GEOREG0_LAT, GEOREG0_LON
    from radarsim.config import validate_config
    from radarsim.scenarios import grid_cells_for
    geo = tiny_land_cover_geo(tmp_path)
    landcover_tif(tmp_path / "lc.tif", np.full((6, 6), 50, np.uint8), GEOREG0_LON - 3 * STEP, GEOREG0_LAT + 3 * STEP)
    geo["land_cover"]["canopy_height"] = None
    del geo["land_cover"]["canopy_height"]
    with pytest.raises(ConfigError) as e:
        validate_config(geo_config(geo, aperture_fraction=0.25, h0=40.0, polarization="HH",
                                   grid_cells=grid_cells_for(25.0, 25.0, 0.25)))
    assert e.value.violated_rule == "out_of_range" and "terrain" in str(e.value)


def test_assign_models_rejects_rows_outside_the_checked_codes(tmp_path):
    """UF-03-27 (3-Gate 2026-12-18): a terrain row whose class is not in codes_in_region is a SceneError instead of a
    canopy-attenuated row without volume rows."""
    import dataclasses
    from p11_support import scene_of
    from p14_support import geo_config
    from p15_support import tiny_land_cover_geo
    from radarsim.config import validate_config
    from radarsim.errors import SceneError
    from radarsim.scene_volume import assign_land_cover_models
    from radarsim.scenarios import grid_cells_for
    cfg = geo_config(tiny_land_cover_geo(tmp_path), aperture_fraction=0.25, h0=40.0, polarization="HH",
                     grid_cells=grid_cells_for(25.0, 25.0, 0.25))
    gs = validate_config(cfg).derived.geo_scene
    sc, mesh = scene_of(cfg)
    lc = dataclasses.replace(gs.land_cover, codes_in_region=(50,))
    rec = next(r for r in sc.targets if r.id == "g")
    part = dataclasses.replace(sc, pos_m=sc.pos_m[rec.index], targets=())
    with pytest.raises(SceneError, match="neither in the region"):
        assign_land_cover_models(part, np.asarray(sc.tri_id[rec.index]), mesh, lc, gs.frame, 1.0, (),
                                 np.random.default_rng(0), "HH", {"sigma0_db": -10.0}, None, 1.0, sc.patterns, "g")


def test_land_cover_water_rows_are_bragg_surfaces_in_mixed_paths(tmp_path):
    """UF-10-09 (3-Gate 2026-12-18): land-cover water rows enter mixed paths with their bragg_wind model and water
    material; the other terrain rows keep the ground model, and every terrain row is in exactly one surface."""
    from p11_support import scene_of
    from radarsim.raytracing.mixed import _surfaces
    cfg = _relabel(tmp_path, 80, 80)
    cfg["scene"]["targets"][0]["land_cover"]["classes"]["80"] = {
        "kind": "water", "u10_m_s": 6.0, "wind_dir_deg": 0.0,
        "material": {"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}}}
    sc, mesh = scene_of(cfg)
    rec = next(r for r in sc.targets if r.id == "g")
    terr = [f for f in rec.faces if f.id.endswith(":ground")][0]
    sfs = [s for s in _surfaces(sc, mesh) if s.face_id == terr.id]
    water = [s for s in sfs if s.scattering is not None and s.scattering.model == "bragg_wind"]
    assert water and all(s.material.name == "water" for s in water)
    rows = np.concatenate([s.rows for s in sfs])
    assert np.array_equal(np.sort(rows), np.arange(terr.index.start, terr.index.stop))
    assert sum(len(s.rows) for s in water) > 0.9 * (terr.index.stop - terr.index.start)
