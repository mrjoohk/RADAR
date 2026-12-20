"""IF-01 config validation (IR:REQ-001; UF-01-01 ~ UF-01-03, UF-01-05 ~ UF-01-07)."""
from __future__ import annotations

import copy
import json
import math
from types import MappingProxyType

import numpy as np
import pytest

from irsim.config.validate import (check_ir_key_rules, compute_ir_config_hash, load_ir_config_source,
                                   margin_pixels, normalize_ir_config, validate_ir_config)
from irsim.errors import ConfigError, GeometryError
from irsim.scenarios import geom_ir0_config

PRESETS = ("SW0", "MW0", "LW0")


def _rule(exc_info):
    return exc_info.value.key, exc_info.value.violated_rule


# ------------------------------------------------------------------ UF-01-01
def test_load_ir_config_sources_and_error_mapping(tmp_path):
    cfg = geom_ir0_config("MW0")
    loaded = load_ir_config_source(cfg)
    assert loaded == cfg and loaded is not cfg
    loaded["scene"]["origin"]["lat_deg"] = 0.0
    assert cfg["scene"]["origin"]["lat_deg"] == 36.0          # deep copy

    p = tmp_path / "c.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    assert load_ir_config_source(p) == cfg
    y = tmp_path / "c.yaml"
    y.write_text("run: {seed: 1}\nscene: {time_utc: '2026-06-21T03:00:00Z'}\n", encoding="utf-8")
    assert load_ir_config_source(str(y))["run"]["seed"] == 1

    cases = [
        (tmp_path / "missing.yaml", "source_unreadable"),
        (tmp_path / "c.toml", "unsupported_format"),
    ]
    dup = tmp_path / "dup.yaml"
    dup.write_text("a: 1\na: 2\n", encoding="utf-8")
    cases.append((dup, "parse_error"))
    lst = tmp_path / "list.yaml"
    lst.write_text("- 1\n- 2\n", encoding="utf-8")
    cases.append((lst, "root_not_mapping"))
    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")
    cases.append((empty, "root_not_mapping"))
    for path, rule in cases:
        with pytest.raises(ConfigError) as ei:
            load_ir_config_source(path)
        assert ei.value.violated_rule == rule
        assert ei.value.__cause__ is not None            # radarsim error kept as cause


# ------------------------------------------------------------------ UF-01-02
def test_normalize_units_defaults_and_preset():
    cfg = geom_ir0_config("MW0")
    cfg["sensor"]["optics"] = {"f_number": 3.5}                       # user override of a preset key
    n = normalize_ir_config(cfg)
    assert n["sensor.optics.focal_mm"].value == pytest.approx(0.2) and n["sensor.optics.focal_mm"].unit == "m"
    assert n["sensor.optics.focal_mm"].defaulted and n["sensor.optics.focal_mm"].source == "preset:MW0"
    assert n["sensor.optics.f_number"].value == 3.5 and not n["sensor.optics.f_number"].defaulted
    assert n["sensor.optics.f_number"].source is None
    assert n["sensor.fpa.pitch_um"].value == pytest.approx(15e-6)
    assert n["sensor.optics.jitter_urad"].value == pytest.approx(1e-5) and n["sensor.optics.jitter_urad"].unit == "rad"
    assert n["sensor.spectral.band_um"].value == pytest.approx((3.7e-6, 4.8e-6))
    assert n["sensor.detector.fpn_gain_pct"].value == pytest.approx(0.02)
    assert n["scene.origin.lat_deg"].value == pytest.approx(math.radians(36.0))
    assert n["platform.heading_deg"].value == 0.0 and n["platform.heading_deg"].unit == "rad"
    assert n["solar.temp_c"].value == 15.0 and n["solar.temp_c"].unit == "degC"   # °C kept
    assert n["sensor.supersample"].value == 4 and n["sensor.supersample"].defaulted
    assert n["sensor.spectral.n_lambda"].value == 201
    t = n["scene.time_utc"].value
    assert (t.year, t.month, t.day, t.hour) == (2026, 6, 21, 3) and t.utcoffset().total_seconds() == 0
    lw = normalize_ir_config(geom_ir0_config("LW0"))
    assert lw["sensor.detector.netd_mk"].value == pytest.approx(0.05) and lw["sensor.detector.netd_mk"].unit == "K"
    assert "sensor.detector.qe" not in lw and lw["sensor.detector.fpn_offset_dn"].value == 20.0
    cfg2 = geom_ir0_config("MW0")
    cfg2["scene"]["time_utc"] = "2026-06-21T03:00:00+00:00"
    assert normalize_ir_config(cfg2)["scene.time_utc"].value == t
    cfg3 = geom_ir0_config("LW0")
    cfg3["atmosphere"] = {"model": "homogeneous",
                          "homogeneous": {"extinction_per_km": 0.2, "t_air_k": 288.0}}
    h = normalize_ir_config(cfg3)
    assert h["atmosphere.homogeneous.extinction_per_km"].value == pytest.approx(2e-4)
    assert h["atmosphere.homogeneous.scale_height_m"].value == 2000.0


def _violate(mutate):
    cfg = geom_ir0_config("MW0")
    mutate(cfg)
    with pytest.raises(ConfigError) as ei:
        normalize_ir_config(cfg)
    return _rule(ei)


def test_normalize_rejects_each_violation():
    obj = {"id": "box", "mesh_path": "box.obj", "parts": {"m": {"material": "blackbody", "temperature_k": 300}}}
    cases = [
        (lambda c: c["sensor"].__setitem__("bogus", 1), ("sensor.bogus", "unknown_key")),
        (lambda c: c["sensor"].__setitem__("optics", {"f_number": 0.5}), ("sensor.optics.f_number", "out_of_range")),
        (lambda c: c["sensor"].__setitem__("supersample", 20), ("sensor.supersample", "out_of_range")),
        (lambda c: c["scene"]["ground"]["background"].__setitem__("temperature_k", 100.0),
         ("scene.ground.background.temperature_k", "out_of_range")),
        (lambda c: c["scene"].__setitem__("time_utc", "2026-06-21 03:00"), ("scene.time_utc", "parse_error")),
        (lambda c: c["scene"].__setitem__("time_utc", "2026-06-21T03:00:00+09:00"), ("scene.time_utc", "parse_error")),
        (lambda c: c["scene"].__setitem__("time_utc", "2051-01-01T00:00:00Z"), ("scene.time_utc", "out_of_range")),
        (lambda c: c["sensor"].__setitem__("optics", {"focal_mm": "200"}), ("sensor.optics.focal_mm", "type_mismatch")),
        (lambda c: c["sensor"].__setitem__("optics", {"focal_mm": True}), ("sensor.optics.focal_mm", "type_mismatch")),
        (lambda c: c["sensor"].__setitem__("supersample", 4.0), ("sensor.supersample", "type_mismatch")),
        (lambda c: c["sensor"].__setitem__("optics", {"tau": float("nan")}), ("sensor.optics.tau", "non_finite")),
        (lambda c: c["sensor"].__setitem__("preset", "XW9"), ("sensor.preset", "invalid_choice")),
        (lambda c: c["sensor"]["spectral"].__setitem__("n_lambda", 200) if "spectral" in c["sensor"]
         else c["sensor"].__setitem__("spectral", {"n_lambda": 200}), ("sensor.spectral.n_lambda", "out_of_range")),
        (lambda c: c.pop("atmosphere"), ("atmosphere", "missing_required")),
        (lambda c: c["atmosphere"].pop("model"), ("atmosphere.model", "missing_required")),
        (lambda c: c["scene"]["ground"].pop("background"), ("scene.ground.background.material", "missing_required")),
        (lambda c: c["scene"]["ground"].__setitem__("regions", [{"polygon_m": [[0, 0], [1, 0]], "material": "x"}]),
         ("scene.ground.regions[0].polygon_m", "out_of_range")),
    ]
    for mutate, expected in cases:
        assert _violate(mutate) == expected


# ------------------------------------------------------------------ UF-01-03
def _rules(mutate=None, has_sv=False):
    cfg = geom_ir0_config("MW0", n_frames=3, frame_rate_hz=10.0)
    if mutate:
        mutate(cfg)
    return check_ir_key_rules(normalize_ir_config(cfg), has_sv)


def test_key_combination_rules():
    assert _rules() == "P0"
    cases = [
        (None, True, ("platform", "conflicting_fields")),
        (lambda c: c.pop("platform"), False, ("platform", "missing_required")),
        (lambda c: c["sensor"]["frame"].pop("frame_rate_hz"), False, ("sensor.frame.frame_rate_hz", "missing_required")),
        (lambda c: c["sensor"]["frame"].__setitem__("times_utc", ["2026-06-21T03:00:00Z"]), False,
         ("sensor.frame.times_utc", "conflicting_fields")),
        (lambda c: c["sensor"].__setitem__("spectral", {"band_um": [3.7, 4.8],
                                                       "response": {"lambda_um": [3.7, 4.8], "value": [1, 1]}}),
         False, ("sensor.spectral", "conflicting_fields")),
        (lambda c: c["sensor"].__setitem__("detector", {"netd_mk": 50.0}), False,
         ("sensor.detector.netd_mk", "conflicting_fields")),
        (lambda c: c["sensor"].__setitem__("detector", {"qe": 0.8, "qe_table": {"lambda_um": [3, 5], "value": [1, 1]}}),
         False,
         ("sensor.detector.qe_table", "conflicting_fields")),
        (lambda c: c["sensor"].__setitem__("detector", {"t_int_s": 0.2}), False,
         ("sensor.detector.t_int_s", "out_of_range")),
        (lambda c: c["scene"].__setitem__("objects", [{"id": "box", "mesh_path": "box.obj",
                                                         "parts": {"m": {"material": "blackbody"}}}]), False,
         ("scene.objects[0].axes", "missing_required")),
        (lambda c: c["scene"].__setitem__("objects", [{"id": "box", "mesh_path": "box.obj", "axes": "z_up"}]), False,
         ("scene.objects[0].parts", "missing_required")),
        (lambda c: c["scene"].__setitem__("objects", [{"id": "t", "mesh_path": "t.usda", "axes": "z_up"}]), False,
         ("scene.objects[0].axes", "conflicting_fields")),
        (lambda c: c["output"].__setitem__("face_temperature", True) if "output" in c else
         c.__setitem__("output", {"face_temperature": True}), False, ("output.face_temperature", "conflicting_fields")),
        (lambda c: c.__setitem__("atmosphere", {"model": "table"}), False, ("atmosphere.table.path", "missing_required")),
        (lambda c: c.__setitem__("atmosphere", {"model": "homogeneous"}), False,
         ("atmosphere.homogeneous.extinction_per_km", "missing_required")),
        (lambda c: c.__setitem__("atmosphere", {"model": "none", "table": {"path": "x.npz"}}), False,
         ("atmosphere", "conflicting_fields")),
        (lambda c: c.__setitem__("solar", {"spectrum": {"model": "table"}}), False,
         ("solar.spectrum.table_path", "missing_required")),
        (lambda c: c.__setitem__("thermal", {"weather_path": "w.csv", "sun_samples_per_facet": 10}), False,
         ("thermal.sun_samples_per_facet", "out_of_range")),
    ]
    for mutate, has_sv, expected in cases:
        with pytest.raises(ConfigError) as ei:
            _rules(mutate, has_sv)
        assert _rule(ei) == expected, expected
    # photon detector without well_e (preset replaced by explicit kind override)
    cfg = geom_ir0_config("LW0")
    cfg["sensor"]["detector"] = {"kind": "photon", "qe": 0.8, "t_int_s": 1e-3, "read_noise_e": 1.0,
                                 "dark_current_eps": 0.0}
    with pytest.raises(ConfigError) as ei:
        check_ir_key_rules(normalize_ir_config(cfg), False)
    assert _rule(ei) == ("sensor.detector.well_e", "missing_required")
    cfg = geom_ir0_config("MW0")
    cfg["sensor"]["detector"] = {"kind": "bolometer", "absorptance": 0.9, "netd_mk": 50.0}
    with pytest.raises(ConfigError) as ei:
        check_ir_key_rules(normalize_ir_config(cfg), False)
    assert _rule(ei) == ("sensor.detector.dn_per_k", "missing_required")
    # thermal section → P1, perfect square accepted
    assert _rules(lambda c: c.__setitem__("thermal", {"weather_path": "w.csv", "sun_samples_per_facet": 9})) == "P1"
    # times_utc: the minimum interval bounds t_int
    with pytest.raises(ConfigError) as ei:
        _rules(lambda c: (c["sensor"].__setitem__("frame", {"times_utc": ["2026-06-21T03:00:00Z",
                                                                          "2026-06-21T03:00:00.001Z"]}),
                          c["sensor"].__setitem__("detector", {"t_int_s": 0.002})))
    assert _rule(ei) == ("sensor.detector.t_int_s", "out_of_range")
    # a single frame has no interval bound
    assert check_ir_key_rules(normalize_ir_config(geom_ir0_config("MW0")), False) == "P0"


# ------------------------------------------------------------------ UF-01-05
def test_derive_view_quantities_geom_ir0():
    for p in PRESETS:
        v = validate_ir_config(geom_ir0_config(p, n_frames=3))
        d = v.derived
        f = v.get("sensor.optics.focal_mm")
        pitch = v.get("sensor.fpa.pitch_um")
        r = 3000.0 * math.sqrt(2.0)
        assert d.ifov_rad == pytest.approx(pitch / f, rel=1e-15)
        assert d.gsd_aim_m[0] == pytest.approx(r * pitch / f, rel=1e-12)
        assert d.gsd_aim_m[1] == pytest.approx(r * pitch / f * math.sqrt(2.0), rel=1e-12)
        lo, hi = d.view_zenith_range_rad
        assert lo < math.radians(45.0) < hi < math.radians(89.9)
        assert d.margin_px >= 4
    # margin grows with blur: λ 12 um, F/8, σ_ab 30 um, jitter 100 urad, f 50 mm, p 12 um
    assert margin_pixels(12e-6, 8.0, 30e-6, 100e-6, 0.05, 12e-6) == math.ceil(
        (2.44 * 12e-6 * 8 + 3 * math.hypot(30e-6, 0.05 * 100e-6)) / 12e-6)
    assert margin_pixels(4.8e-6, 4.0, 0.0, 1e-5, 0.2, 15e-6) == 4


def _aim_for_zenith(deg):
    return [-3000.0 + 3000.0 * math.tan(math.radians(deg)), 0.0, 0.0]


def test_view_above_horizon_rejected():
    for p in PRESETS:
        cfg = geom_ir0_config(p)
        cfg["sensor"]["aim_point_m"] = _aim_for_zenith(89.5)
        with pytest.raises(ConfigError) as ei:
            validate_ir_config(cfg)
        assert _rule(ei) == ("sensor.aim_point_m", "view_above_horizon")
    cfg = geom_ir0_config("MW0")
    cfg["sensor"]["aim_point_m"] = [0.0, 0.0, 3500.0]          # aim above the platform
    with pytest.raises(ConfigError) as ei:
        validate_ir_config(cfg)
    assert _rule(ei) == ("sensor.aim_point_m", "view_above_horizon")
    cfg = geom_ir0_config("MW0")
    cfg["sensor"]["aim_point_m"] = [-3000.0, 0.0, 2999.5]     # |aim − pos| < 1 m
    with pytest.raises(GeometryError) as ei:
        validate_ir_config(cfg)
    assert ei.value.code == "degenerate_pointing"
    # grid limits: 640×512 at s = 16 (product) and 4096×16 at s = 4 (side)
    cfg = geom_ir0_config("MW0")
    cfg["sensor"]["supersample"] = 16
    with pytest.raises(ConfigError) as ei:
        validate_ir_config(cfg)
    assert _rule(ei) == ("sensor.supersample", "sample_grid_too_large")
    cfg = geom_ir0_config("LW0")
    cfg["sensor"]["fpa"] = {"nx": 4096, "ny": 16}
    with pytest.raises(ConfigError) as ei:
        validate_ir_config(cfg)
    assert _rule(ei) == ("sensor.supersample", "sample_grid_too_large")
    cfg = geom_ir0_config("MW0")
    cfg["sensor"]["supersample"] = 13                          # s ≤ 13 passes for 640×512, M = 4
    assert validate_ir_config(cfg).derived.margin_px == 4


# ------------------------------------------------------------------ UF-01-06
def _reorder(d):
    if isinstance(d, dict):
        return {k: _reorder(d[k]) for k in reversed(list(d))}
    if isinstance(d, list):
        return [_reorder(x) for x in d]
    return d


def test_config_hash_order_independent_and_content_sensitive(tmp_path):
    mat = tmp_path / "mats"
    mat.mkdir()
    (mat / "a.yaml").write_text("materials: []\n", encoding="utf-8")
    (mat / "notes.txt").write_text("ignored", encoding="utf-8")
    cfg = geom_ir0_config("MW0", materials_db=[str(mat)])
    h1 = compute_ir_config_hash(normalize_ir_config(cfg))
    h2 = compute_ir_config_hash(normalize_ir_config(_reorder(copy.deepcopy(cfg))))
    assert h1 == h2 and len(h1) == 64 and int(h1, 16) >= 0
    (mat / "notes.txt").write_text("changed", encoding="utf-8")
    assert compute_ir_config_hash(normalize_ir_config(cfg)) == h1      # non-YAML files are not hashed
    (mat / "a.yaml").write_text("materials: []  # edited\n", encoding="utf-8")
    assert compute_ir_config_hash(normalize_ir_config(cfg)) != h1
    cfg["scene"]["materials_db"] = [str(tmp_path / "nope")]
    with pytest.raises(ConfigError) as ei:
        compute_ir_config_hash(normalize_ir_config(cfg))
    assert _rule(ei) == ("scene.materials_db", "source_unreadable")
    obj_cfg = geom_ir0_config("MW0")
    mesh = tmp_path / "m.obj"
    mesh.write_text("v 0 0 0\n", encoding="utf-8")
    obj_cfg["scene"]["objects"] = [{"id": "b", "mesh_path": str(mesh), "axes": "z_up",
                                    "parts": {"m": {"material": "blackbody", "temperature_k": 300.0}}}]
    ha = compute_ir_config_hash(normalize_ir_config(obj_cfg))
    mesh.write_text("v 0 0 1\n", encoding="utf-8")
    assert compute_ir_config_hash(normalize_ir_config(obj_cfg)) != ha


# ------------------------------------------------------------------ UF-01-07
def test_validate_ir_config_returns_frozen_result():
    cfg = geom_ir0_config("SW0", n_frames=3)
    v1 = validate_ir_config(cfg)
    v2 = validate_ir_config(copy.deepcopy(cfg))
    assert v1.config_hash == v2.config_hash and v1.phase == "P0"
    assert isinstance(v1.values, MappingProxyType)
    with pytest.raises(TypeError):
        v1.values["run.seed"] = None
    with pytest.raises(AttributeError):
        v1.config_hash = "x"
    assert not v1.derived.spectral.lam_m.flags.writeable
    # a middle-stage exception propagates unwrapped
    cfg["platform"]["speed_mps"] = 20.0
    with pytest.raises(ConfigError) as ei:
        validate_ir_config(cfg)
    assert _rule(ei) == ("platform.speed_mps", "out_of_range")


def test_air_temperature_source_rules():
    def hom(**kw):
        return {"model": "homogeneous", "homogeneous": {"extinction_per_km": 0.2, **kw}}

    def run(atm, thermal=True):
        def mutate(c):
            c["atmosphere"] = atm
            if thermal:
                c["thermal"] = {"weather_path": "w.csv"}
        return _rules(mutate)

    assert run(hom(t_air_k=288.0), thermal=False) == "P0" and run(hom(t_air_source="weather")) == "P1"
    assert run(hom(t_air_k=288.0, t_air_source="config")) == "P1"
    key = "atmosphere.homogeneous."
    for atm, thermal, expected in (
            (hom(), True, (key + "t_air_k", "missing_required")),
            (hom(t_air_source="config"), True, (key + "t_air_k", "missing_required")),
            (hom(t_air_source="weather"), False, ("thermal.weather_path", "missing_required")),
            (hom(t_air_source="weather", t_air_k=288.0), True, (key + "t_air_k", "conflicting_fields")),
            (hom(t_air_source="radiosonde"), True, (key + "t_air_source", "invalid_choice"))):
        with pytest.raises(ConfigError) as ei:
            run(atm, thermal)
        assert _rule(ei) == expected, expected


def test_humidity_source_rules():
    """REQ-042: humidity_source = weather needs the weather file, the water extinction table and the reference
    humidity; those two keys without it conflict; the default (absent) behaves as before."""
    def hom(**kw):
        return {"model": "homogeneous", "homogeneous": {"extinction_per_km": 0.2, "t_air_k": 288.0, **kw}}

    def run(atm, thermal=True):
        def mutate(c):
            c["atmosphere"] = atm
            if thermal:
                c["thermal"] = {"weather_path": "w.csv"}
        return _rules(mutate)

    water = {"water_extinction_per_km": 0.012, "reference_humidity_gm3": 12.4}
    assert run(hom(humidity_source="weather", **water)) == "P1"
    assert run(hom(humidity_source="none"), thermal=False) == "P0"
    key = "atmosphere.homogeneous."
    for atm, thermal, expected in (
            (hom(humidity_source="weather", **water), False, ("thermal.weather_path", "missing_required")),
            (hom(humidity_source="weather", reference_humidity_gm3=12.4), True,
             (key + "water_extinction_per_km", "missing_required")),
            (hom(humidity_source="weather", water_extinction_per_km=0.012), True,
             (key + "reference_humidity_gm3", "missing_required")),
            (hom(**water), True, (key + "water_extinction_per_km", "conflicting_fields")),
            (hom(humidity_source="none", reference_humidity_gm3=12.4), True,
             (key + "reference_humidity_gm3", "conflicting_fields")),
            (hom(humidity_source="weather", water_extinction_per_km=-0.01, reference_humidity_gm3=12.4), True,
             (key + "water_extinction_per_km", "out_of_range")),
            (hom(humidity_source="weather", water_extinction_per_km=0.012, reference_humidity_gm3=0.0), True,
             (key + "reference_humidity_gm3", "out_of_range")),
            (hom(humidity_source="radiosonde"), True, (key + "humidity_source", "invalid_choice"))):
        with pytest.raises(ConfigError) as ei:
            run(atm, thermal)
        assert _rule(ei) == expected, expected


def test_mixed_gas_rules():
    """REQ-043: mixed_extinction_per_km is optional (P0), in [0, 100] per km; mixed_scale_height_m > 0 only with it;
    without either the normalized config carries neither key."""
    def run(**kw):
        def mutate(c):
            c["atmosphere"] = {"model": "homogeneous", "homogeneous": {"extinction_per_km": 0.2, "t_air_k": 288.0, **kw}}
        return _rules(mutate)

    assert run(mixed_extinction_per_km=0.05) == "P0"
    assert run(mixed_extinction_per_km={"lambda_um": [7.5, 13.0], "value": [0.0, 0.07]},
               mixed_scale_height_m=8400.0) == "P0"
    cfg = geom_ir0_config("MW0", n_frames=3, frame_rate_hz=10.0)
    cfg["atmosphere"] = {"model": "homogeneous", "homogeneous": {"extinction_per_km": 0.2, "t_air_k": 288.0}}
    n = normalize_ir_config(cfg)
    assert not any(k.startswith("atmosphere.homogeneous.mixed") for k in n)
    key = "atmosphere.homogeneous."
    for kw, expected in (
            (dict(mixed_scale_height_m=8000.0), (key + "mixed_scale_height_m", "conflicting_fields")),
            (dict(mixed_extinction_per_km=-0.01), (key + "mixed_extinction_per_km", "out_of_range")),
            (dict(mixed_extinction_per_km=0.05, mixed_scale_height_m=0.0), (key + "mixed_scale_height_m", "out_of_range"))):
        with pytest.raises(ConfigError) as ei:
            run(**kw)
        assert _rule(ei) == expected, expected


def test_cloud_rules():
    """REQ-044: clouds = weather needs the weather file; cloud_temperature_offset_k in [0, 80] K and cloud_emissivity in
    (0, 1] only with it; without clouds the normalized config carries no cloud key."""
    def hom(**kw):
        return {"model": "homogeneous", "homogeneous": {"extinction_per_km": 0.2, "t_air_k": 288.0, **kw}}

    def run(atm, thermal=True):
        def mutate(c):
            c["atmosphere"] = atm
            if thermal:
                c["thermal"] = {"weather_path": "w.csv"}
        return _rules(mutate)

    assert run(hom(clouds="weather")) == "P1"
    assert run(hom(clouds="weather", cloud_temperature_offset_k=20.0, cloud_emissivity=0.5)) == "P1"
    assert run(hom(clouds="none"), thermal=False) == "P0"
    cfg = geom_ir0_config("MW0", n_frames=3, frame_rate_hz=10.0)
    cfg["atmosphere"] = hom()
    assert not any("cloud" in k for k in normalize_ir_config(cfg))
    key = "atmosphere.homogeneous."
    for atm, thermal, expected in (
            (hom(clouds="weather"), False, ("thermal.weather_path", "missing_required")),
            (hom(cloud_emissivity=0.5), True, (key + "cloud_emissivity", "conflicting_fields")),
            (hom(clouds="none", cloud_temperature_offset_k=11.0), True,
             (key + "cloud_temperature_offset_k", "conflicting_fields")),
            (hom(clouds="weather", cloud_emissivity=0.0), True, (key + "cloud_emissivity", "out_of_range")),
            (hom(clouds="weather", cloud_emissivity=1.2), True, (key + "cloud_emissivity", "out_of_range")),
            (hom(clouds="weather", cloud_temperature_offset_k=-1.0), True,
             (key + "cloud_temperature_offset_k", "out_of_range")),
            (hom(clouds="satellite"), True, (key + "clouds", "invalid_choice"))):
        with pytest.raises(ConfigError) as ei:
            run(atm, thermal)
        assert _rule(ei) == expected, expected
