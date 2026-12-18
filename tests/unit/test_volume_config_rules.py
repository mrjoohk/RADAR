"""REQ-044 / REQ-046 / REQ-043 unit tests of UF-01-12 check_volume_water_rules (and the P1-5 normalization)."""
import copy

import pytest

from p15_support import look_config, square, volume_target
from radarsim.config import validate_config
from radarsim.errors import ConfigError

WATER = {"id": "sea", "kind": "surface", "polygon_m": square(20.0), "density": 10,
         "scattering": {"model": "bragg_wind", "u10_m_s": 10.0, "wind_dir_deg": 0.0},
         "material": {"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}}}


def _rule(cfg):
    with pytest.raises(ConfigError) as e:
        validate_config(cfg)
    return e.value.violated_rule, e.value.key


def test_volume_target_ranges_and_polarization():
    ok = look_config(45.0, [volume_target(half=10.0)], 10.0)
    validate_config(ok)
    for field, bad in (("canopy_height_m", 0.0), ("canopy_height_m", 60.001), ("extinction_db_per_m", 0.0),
                       ("extinction_db_per_m", 10.1), ("gamma0_db", 3.0), ("gamma0_db", -40.1)):
        t = volume_target(half=10.0)
        t[field] = bad
        rule, key = _rule(look_config(45.0, [t], 10.0))
        assert rule == "out_of_range" and key.endswith(field), (field, bad, rule, key)
    edge = volume_target(half=10.0, h_v=60.0, g0_db=0.0)
    validate_config(look_config(45.0, [edge], 10.0))
    cfg = look_config(45.0, [volume_target(half=10.0)], 10.0)
    del cfg["radar"]["polarization"]
    assert _rule(cfg) == ("missing_required", "radar.polarization")


def test_volume_target_overlap_and_smooth_ground_rejected():
    plain = {"id": "g", "kind": "surface", "polygon_m": [[10.0, -10.0], [30.0, -10.0], [30.0, 10.0], [10.0, 10.0]],
             "sigma0_db": -15.0}
    validate_config(look_config(45.0, [volume_target(half=10.0), plain], 30.0))       # shares an edge: passes
    over = copy.deepcopy(plain)
    over["polygon_m"] = [[5.0, -10.0], [30.0, -10.0], [30.0, 10.0], [5.0, 10.0]]
    rule, key = _rule(look_config(45.0, [volume_target(half=10.0), over], 30.0))
    assert rule == "conflicting_fields" and key.endswith("vertices")
    smooth = volume_target(half=10.0, ground={"surface": "smooth", "material": {"name": "metal"}})
    rule, key = _rule(look_config(45.0, [smooth], 10.0))
    assert rule == "conflicting_fields" and key.endswith("ground.surface")


def test_bragg_wind_material_wind_and_incidence_rules():
    validate_config(look_config(45.0, [WATER], 20.0))
    for path, val, want in ((("scattering", "u10_m_s"), 1.0, "out_of_range"), (("scattering", "wind_dir_deg"), 360.0,
                                                                                "out_of_range")):
        w = copy.deepcopy(WATER)
        w[path[0]][path[1]] = val
        assert _rule(look_config(45.0, [w], 20.0))[0] == want
    w = copy.deepcopy(WATER)
    w["material"] = {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}
    assert _rule(look_config(45.0, [w], 20.0))[0] == "invalid_choice"
    assert _rule(look_config(15.0, [WATER], 20.0))[0] == "model_out_of_validity"


def test_land_cover_classes_outside_region_are_not_checked(tmp_path):
    """A water class whose code does not occur in the region needs no channel and is not range-checked."""
    import numpy as np
    from p14_support import GEOREG0_LAT, GEOREG0_LON, small_geo, geo_config
    from p15_support import STEP, landcover_tif
    from radarsim.types import EnuFrame
    frame = EnuFrame(GEOREG0_LAT, GEOREG0_LON, 40.0)
    lc = landcover_tif(tmp_path / "lc.tif", np.full((40, 40), 50, np.uint8), frame.lon0_deg - 20 * STEP,
                       frame.lat0_deg + 20 * STEP)
    geo = small_geo(tmp_path, size=(40.0, 40.0))
    geo["land_cover"] = {"file": str(lc), "classes": {"50": {"kind": "ground"},
                                                      "80": {"kind": "water", "u10_m_s": 99.0, "wind_dir_deg": 0.0,
                                                             "material": {"name": "water"}}}}
    from radarsim.scenarios import grid_cells_for
    cfg = geo_config(geo, aperture_fraction=0.25, h0=40.0, grid_cells=grid_cells_for(25.0, 25.0, 0.25))
    vc = validate_config(cfg)
    assert vc.derived.geo_scene.land_cover.codes_in_region == (50,)


def test_config_without_p15_keys_skips_rules():
    from radarsim.scenarios import geom0_config
    vc = validate_config(geom0_config("X"))
    assert vc.derived.geo_scene is None
    assert not any(t.get("kind") == "volume" for t in vc["scene.targets"])


# ---------------------------------------------------------------- 3-Gate 2026-12-18
def test_overlap_rule_includes_3d_polygon_surfaces():
    """UF-01-12: a distributed surface given as a 3D polygon overlapping a volume target is conflicting_fields too."""
    import copy
    from p15_support import look_config, volume_target
    from radarsim.config import validate_config
    s = {"id": "s", "kind": "surface", "polygon_m": [[-5.0, -5.0, 0.0], [5.0, -5.0, 0.0], [5.0, 5.0, 0.0],
                                                     [-5.0, 5.0, 0.0]], "sigma0_db": -15.0, "density": 10}
    with pytest.raises(ConfigError) as e:
        validate_config(look_config(45.0, [volume_target(half=20.0), copy.deepcopy(s)], 30.0))
    assert e.value.violated_rule == "conflicting_fields"


def test_land_cover_class_keys_and_water_parameters():
    """UF-01-02 / UF-01-12: a non-integer class key is type_mismatch (no truncation of 10.7); a land-cover water class
    without water parameters is missing_required at validation; land-cover keys carry the target path."""
    from radarsim.config.volume import normalize_land_cover, _check_bragg
    base = {"file": "lc.tif", "classes": {"50": {"kind": "ground"}}}
    for bad in (10.7, "1e1", True):
        with pytest.raises(ConfigError) as e:
            normalize_land_cover({**base, "classes": {bad: {"kind": "ground"}}}, "scene.targets[0].land_cover")
        assert e.value.violated_rule == "type_mismatch"
    assert set(normalize_land_cover({**base, "classes": {10: {"kind": "ground"}, " 20 ": {"kind": "ground"}}},
                                    "w")["classes"]) == {10, 20}
    with pytest.raises(ConfigError) as e:
        _check_bragg({"u10_m_s": 5.0, "wind_dir_deg": 0.0}, {"name": "water"}, "scene.targets[0].land_cover.classes.80")
    assert e.value.violated_rule == "missing_required" and e.value.key.endswith("classes.80.material.water")
