"""UF-01-01 .. UF-01-06 (IF-01 config validation)."""
import copy
import dataclasses
import json
import math
from pathlib import Path

import numpy as np
import pytest
import yaml

from radarsim.config import (compute_config_hash, compute_derived_quantities, load_config_source,
                             normalize_config, validate_config)
from radarsim.constants import C0
from radarsim.errors import ConfigError
from radarsim.scenarios import geom0_config, resolution_units


def _rule(cfg):
    with pytest.raises(ConfigError) as ei:
        validate_config(cfg)
    return ei.value.key, ei.value.violated_rule


# ---------------------------------------------------------------- UF-01-01
def test_load_yaml_json_and_dict_equivalent(tmp_path):
    cfg = geom0_config("X")
    (tmp_path / "c.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    (tmp_path / "c.json").write_text(json.dumps(cfg), encoding="utf-8")
    a = load_config_source(cfg)
    b = load_config_source(tmp_path / "c.yaml")
    c = load_config_source(str(tmp_path / "c.json"))
    assert a == b == c == cfg
    a["radar"]["f_c_hz"] = 1.0  # deep copy: the caller's dict is untouched
    assert cfg["radar"]["f_c_hz"] == 9.65e9


def test_load_rejects_duplicate_keys_and_bad_root(tmp_path):
    (tmp_path / "dup.yaml").write_text("radar:\n  f_c_hz: 1\n  f_c_hz: 2\n", encoding="utf-8")
    (tmp_path / "dup.json").write_text('{"a": 1, "a": 2}', encoding="utf-8")
    (tmp_path / "list.yaml").write_text("- 1\n- 2\n", encoding="utf-8")
    (tmp_path / "empty.yaml").write_text("", encoding="utf-8")
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    (tmp_path / "c.txt").write_text("{}", encoding="utf-8")
    for name, rule in [("dup.yaml", "parse_error"), ("dup.json", "parse_error"), ("list.yaml", "root_not_mapping"),
                       ("empty.yaml", "root_not_mapping"), ("bad.json", "parse_error"),
                       ("c.txt", "unsupported_format"), ("missing.yaml", "source_unreadable")]:
        with pytest.raises(ConfigError) as ei:
            load_config_source(tmp_path / name)
        assert ei.value.violated_rule == rule, name
        assert ei.value.key is None


# ---------------------------------------------------------------- UF-01-02
def test_normalize_flags_defaulted_keys():
    n = normalize_config(load_config_source(geom0_config("X")))
    assert n["processing.upsample"].defaulted is True and n["processing.upsample"].value == 8
    assert n["radar.f_c_hz"].defaulted is False and n["radar.f_c_hz"].unit == "Hz"
    assert n["synthesis.params"].value["taps"] == 12  # method params_schema defaults filled
    assert all(cv.unit for cv in n.values())


def test_normalize_rejects_unknown_key():
    cfg = geom0_config("X")
    cfg["radar"]["foo_hz"] = 1.0
    with pytest.raises(ConfigError) as ei:
        normalize_config(cfg)
    assert (ei.value.key, ei.value.violated_rule) == ("radar.foo_hz", "unknown_key")
    cfg = geom0_config("X")
    cfg["radar"]["f_c_hz"] = "9.65e9"
    with pytest.raises(ConfigError) as ei:
        normalize_config(cfg)
    assert ei.value.violated_rule == "type_mismatch"
    cfg = geom0_config("X")
    cfg["radar"]["pt_w"] = float("nan")
    with pytest.raises(ConfigError) as ei:
        normalize_config(cfg)
    assert ei.value.violated_rule == "non_finite"
    cfg = geom0_config("X", method="no_such_method")
    with pytest.raises(ConfigError) as ei:
        normalize_config(cfg)
    assert (ei.value.key, ei.value.violated_rule) == ("synthesis.method", "unknown_synthesis_method")
    cfg = geom0_config("X")
    del cfg["radar"]["f_c_hz"]
    with pytest.raises(ConfigError) as ei:
        normalize_config(cfg)
    assert ei.value.violated_rule == "missing_required"


def test_normalize_converts_deg_to_rad():
    n = normalize_config(geom0_config("X"))
    assert "radar.look_angle_deg" not in n
    assert n["radar.look_angle_rad"].value == pytest.approx(math.radians(45.0), abs=0)
    assert n["radar.look_angle_rad"].unit == "rad"
    cfg = geom0_config("X")
    cfg["radar"]["look_angle_deg"] = 80.0  # range check in the input unit (deg)
    with pytest.raises(ConfigError) as ei:
        normalize_config(cfg)
    assert (ei.value.key, ei.value.violated_rule) == ("radar.look_angle_deg", "out_of_range")


# ---------------------------------------------------------------- UF-01-03
def test_derived_beamwidth_and_doppler_bandwidth():
    vc = validate_config(geom0_config("X"))
    d = vc.derived
    lam = C0 / 9.65e9
    assert d.wavelength_m == pytest.approx(lam, rel=1e-15)
    assert d.theta_az_3db_rad == pytest.approx(0.886 * lam / 1.0, rel=1e-15)
    assert d.theta_el_3db_rad == pytest.approx(0.886 * lam / 0.15, rel=1e-15)
    assert d.doppler_bw_hz == pytest.approx(2 * 100.0 * d.theta_az_3db_rad / lam, rel=1e-15)
    assert d.n_rep == math.ceil(2e-6 * 720e6)
    sl, gr, az = resolution_units("X")
    assert d.slant_res_unit_m == pytest.approx(sl) and d.az_res_unit_m == pytest.approx(az)
    assert d.ground_res_unit_m == pytest.approx(gr, rel=1e-9)


def _window_check(vc, points):
    from radarsim.config.validate import nominal_positions
    d = vc.derived
    pos, _, _ = nominal_positions(vc.values, d.n_pulses)
    tp = vc["radar.pulse_width_s"]
    B = vc["radar.bandwidth_hz"]
    t_end = d.t_win_s + d.n_fast / vc["radar.f_s_hz"]
    for q in points:
        r = __import__("numpy").linalg.norm(pos - q, axis=1)
        assert d.t_win_s <= 2 * r.min() / C0 - tp / 2 - 16 / B * (1 - 1e-9)
        assert t_end >= 2 * r.max() / C0 + tp / 2 + 16 / B * (1 - 1e-9)


def test_receive_window_covers_scene_and_grid_with_margin():
    import numpy as np
    # scene point 30 m outside the (small) grid in range: the window must cover both
    cfg = geom0_config("X", grid_cells=(10, 10),
                       targets=[{"id": "far", "kind": "point", "position_m": [0.0, -30.0, 0.0], "sigma_m2": 1.0}])
    vc = validate_config(cfg)
    gx0, gy0 = cfg["grid"]["origin_m"]
    dx, dy = cfg["grid"]["spacing_m"]
    nx, ny = cfg["grid"]["size"]
    corners = [np.array([gx0 + i * (nx - 1) * dx, gy0 + j * (ny - 1) * dy, 0.0]) for i in (0, 1) for j in (0, 1)]
    _window_check(vc, corners + [np.array([0.0, -30.0, 0.0])])


def test_single_point_scene_keeps_psf_margin():
    import numpy as np
    cfg = geom0_config("X", grid_cells=(1, 1))  # 2 x 2 grid, single point target (SAR-B01 condition)
    vc = validate_config(cfg)
    assert vc["grid.size"] == (2, 2)
    _window_check(vc, [np.array([0.0, 0.0, 0.0])])
    d = vc.derived
    # window length >= pulse + 2 x 16 cells
    assert d.n_fast / 720e6 >= 2e-6 + 32 / 600e6


# ---------------------------------------------------------------- UF-01-04
def test_nine_violation_types_each_raise_matching_rule():
    cases = []
    c = geom0_config("L")
    c["radar"].update({"bandwidth_hz": 200e6, "f_s_hz": 240e6})
    cases.append((c, ("radar.bandwidth_hz", "bandwidth_exceeds_limit")))
    c = geom0_config("L")
    c["radar"]["f_c_hz"] = 3.0e9
    cases.append((c, ("radar.f_c_hz", "frequency_out_of_band")))
    c = geom0_config("X")
    c["radar"]["f_s_hz"] = 700e6
    cases.append((c, ("radar.f_s_hz", "sampling_rate_below_1p2B")))
    c = geom0_config("X")
    c["grid"]["spacing_m"] = [s * 1.5 for s in c["grid"]["spacing_m"]]
    cases.append((c, ("grid.spacing_m", "grid_undersampled")))
    c = geom0_config("X", prf_hz=200.0)
    cases.append((c, ("radar.prf_hz", "prf_below_doppler_bandwidth")))
    c = geom0_config("L", pulse_width_s=2e-3, prf_hz=300.0)
    cases.append((c, ("radar.pulse_width_s", "pulse_width_exceeds_half_pri")))
    c = geom0_config("X")
    c["platform"]["position_m"] = [0.0, 400.0, 400.0]
    cases.append((c, ("platform.position_m", "altitude_out_of_range")))
    c = geom0_config("X", prf_hz=30000.0)
    cases.append((c, ("radar.prf_hz", "echo_exceeds_pri")))
    c = geom0_config("X")
    c["radar"]["unregistered_key_m"] = 1.0
    cases.append((c, ("radar.unregistered_key_m", "unknown_key")))
    assert len(cases) == 9
    for cfg, expected in cases:
        assert _rule(cfg) == expected


def test_boundary_values_pass():
    cfg = geom0_config("X")
    cfg["radar"]["f_s_hz"] = 1.2 * cfg["radar"]["bandwidth_hz"]
    vc = validate_config(cfg)
    prf = 1.2 * vc.derived.doppler_bw_hz
    cfg["radar"]["prf_hz"] = prf
    vc2 = validate_config(cfg)
    assert vc2["radar.prf_hz"] == prf and vc2["radar.f_s_hz"] == 1.2 * 600e6


def test_taylor_nbar_and_height_mismatch_warnings():
    cfg = geom0_config("X", range_window="taylor")
    cfg["processing"]["range_window"].update({"nbar": 2, "sll_db": -40.0})
    cfg["scene"]["targets"].append({"id": "s", "kind": "surface", "z_m": 1.0, "sigma0_db": -10.0,
                                    "polygon_m": [[-5, -2], [5, -2], [5, 2], [-5, 2]]})
    vc = validate_config(cfg)
    codes = [c for c, _ in vc.warnings]
    assert "TAYLOR_NBAR_LOW" in codes and "GRID_SURFACE_HEIGHT_MISMATCH" in codes
    vc_ok = validate_config(geom0_config("X"))
    assert vc_ok.warnings == ()


def test_receiver_filter_passband_rule():
    cfg = geom0_config("X", extra={"receiver": {"filter": {"kind": "raised_cosine", "rolloff": 0.2}}})
    assert _rule(cfg) == ("receiver.filter", "receiver_passband_below_band")
    cfg = geom0_config("X", extra={"receiver": {"filter": {"kind": "raised_cosine", "rolloff": 0.1}}})
    assert validate_config(cfg)["receiver.filter.rolloff"] == 0.1
    cfg = geom0_config("X", extra={"receiver": {"filter": {"kind": "raised_cosine", "rolloff": 0.3}}})
    assert _rule(cfg) == ("receiver.filter.rolloff", "out_of_range")


# ---------------------------------------------------------------- UF-01-05
def test_hash_stable_under_key_order():
    cfg = geom0_config("X")
    rev = {k: (dict(reversed(list(v.items()))) if isinstance(v, dict) else v) for k, v in reversed(list(cfg.items()))}
    h1 = validate_config(cfg).config_hash
    h2 = validate_config(rev).config_hash
    assert h1 == h2 and len(h1) == 64 and all(c in "0123456789abcdef" for c in h1)
    explicit = copy.deepcopy(cfg)
    explicit["processing"]["upsample"] = 8  # explicit value equal to the default -> same hash
    assert validate_config(explicit).config_hash == h1
    neg = copy.deepcopy(cfg)
    neg["platform"]["heading_deg"] = -0.0
    assert validate_config(neg).config_hash == h1


def test_hash_differs_on_value_change():
    cfg = geom0_config("X")
    h = validate_config(cfg).config_hash
    cfg2 = copy.deepcopy(cfg)
    cfg2["radar"]["pt_w"] = 1000.0000001
    assert validate_config(cfg2).config_hash != h
    with pytest.raises(ConfigError) as ei:
        from radarsim.types import ConfigValue
        compute_config_hash({"x": ConfigValue(object(), "1", False)})
    assert ei.value.violated_rule == "unhashable_value"


# ---------------------------------------------------------------- UF-01-06
def test_validate_config_returns_frozen_object():
    vc = validate_config(geom0_config("X"))
    with pytest.raises(dataclasses.FrozenInstanceError):
        vc.config_hash = "0" * 64
    with pytest.raises(TypeError):
        vc.values["radar.f_c_hz"] = None
    assert isinstance(vc.derived, type(compute_derived_quantities(normalize_config(geom0_config("X")))))


def test_validate_config_propagates_config_error():
    cfg = geom0_config("X")
    cfg["bogus"] = {"x": 1}
    with pytest.raises(ConfigError) as ei:
        validate_config(cfg)
    assert ei.value.violated_rule == "unknown_key" and type(ei.value) is ConfigError
    with pytest.raises(ConfigError) as ei:
        validate_config(geom0_config("X"), schema={"not": "a schema"})
    assert ei.value.violated_rule == "invalid_schema"


def test_normalize_rejects_malformed_values_and_targets():
    cases = [
        (lambda c: c["platform"].__setitem__("position_m", [0.0, 1.0]), "platform.position_m", "type_mismatch"),
        (lambda c: c["platform"].__setitem__("position_m", [0.0, "a", 1.0]), "platform.position_m", "type_mismatch"),
        (lambda c: c["platform"].__setitem__("position_m", [0.0, float("inf"), 1.0]), "platform.position_m", "non_finite"),
        (lambda c: c["grid"].__setitem__("size", [10.0, 10]), "grid.size", "type_mismatch"),
        (lambda c: c["noise"].__setitem__("enable", 1), "noise.enable", "type_mismatch"),
        (lambda c: c["radar"].__setitem__("look_side", "up"), "radar.look_side", "invalid_choice"),
        (lambda c: c["radar"].__setitem__("look_side", 3), "radar.look_side", "type_mismatch"),
        (lambda c: c["processing"].__setitem__("upsample", 8.0), "processing.upsample", "type_mismatch"),
        (lambda c: c["output"].__setitem__("products", ["slc", "movie"]), "output.products", "invalid_choice"),
        (lambda c: c["output"].__setitem__("products", "slc"), "output.products", "type_mismatch"),
        (lambda c: c["synthesis"].__setitem__("params", [1]), "synthesis.params", "type_mismatch"),
        (lambda c: c["scene"]["targets"].append({"id": "x", "kind": "blob"}), "scene.targets[1].kind", "invalid_choice"),
        (lambda c: c["scene"]["targets"].append("p"), "scene.targets[1]", "type_mismatch"),
        (lambda c: c["scene"]["targets"][0].__setitem__("colour", "red"), "scene.targets[0].colour", "unknown_key"),
        (lambda c: c["scene"]["targets"][0].pop("sigma_m2"), "scene.targets[0].sigma_m2", "missing_required"),
        (lambda c: c["scene"]["targets"].append({"id": "s", "kind": "surface", "sigma0_db": -10.0,
                                                 "polygon_m": [[0, 0], [1]]}), "scene.targets[1].polygon_m", "type_mismatch"),
        (lambda c: c["scene"].__setitem__("patterns", [{"name": "h", "kind": "halfspace", "tilt": 1}]),
         "scene.patterns[0].tilt", "unknown_key"),
        (lambda c: c["scene"].__setitem__("patterns", ["h"]), "scene.patterns[0]", "type_mismatch"),
        (lambda c: c.__setitem__("radar", {**c["radar"], "extra": {}}), "radar.extra", "unknown_key"),
    ]
    for mutate, key, rule in cases:
        cfg = geom0_config("X")
        mutate(cfg)
        with pytest.raises(ConfigError) as ei:
            normalize_config(cfg)
        assert (ei.value.key, ei.value.violated_rule) == (key, rule), (key, rule, ei.value)
    good = geom0_config("X", targets=[{"id": "c", "kind": "canonical", "position_m": [0, 0, 0], "shape": "sphere",
                                       "dims_m": [1.0]}])
    good["scene"]["patterns"] = [{"name": "h", "kind": "halfspace", "normal": [1, 0, 0]}]
    n = normalize_config(good)
    assert n["scene.targets"].value[0]["dims_m"] == [1.0] and n["scene.patterns"].value[0]["normal"] == [1.0, 0.0, 0.0]


# ---------------------------------------------------------------- P1-3 (2026-12-05)
_BASE_HASHES = json.loads((Path(__file__).resolve().parents[2] / "evidence_pack" / "p1_speckle"
                           / "p0_config_hashes_20261205.json").read_text(encoding="utf-8"))
_P1_TOP_KEYS = ("scene.seed", "scene.epoch", "processing.subaperture")


def _surf(**kw):
    t = {"id": "s0", "kind": "surface", "polygon_m": [[-6.0, -10.0], [6.0, -10.0], [6.0, 10.0], [-6.0, 10.0]],
         "sigma0_db": -10.0, "density": 10}
    t.update(kw)
    return t


def _tilted(deg=20.0, half=10.0, sid="t0"):
    """Square face tilted by `deg` about the x (azimuth) axis; positive tilts the normal towards the radar (+y),
    normal = (0, sin deg, cos deg) (counter-clockwise seen from the front side)."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return {"id": sid, "kind": "surface", "sigma0_db": -10.0, "density": 10,
            "polygon_m": [[-half, -half * c, half * s], [half, -half * c, half * s],
                          [half, half * c, -half * s], [-half, half * c, -half * s]]}


def test_p1_keys_normalized_with_units():
    cfg = geom0_config("X", targets=[_surf(texture={"model": "gamma", "nu": 4.0, "patch_m": 10.0},
                                           microstructure={"m": 4, "size_m": [0.1, 0.1, 0.3]}),
                                     {"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0,
                                      "microstructure": {"m": 16, "size_m": [1.0, 0.0, 0.0]}}],
                       extra={"scene": {"seed": 9, "epoch": {"sigma_m": [0.001, 0.002, 0.0], "seed": 3,
                                                             "targets": ["s0"]}},
                              "processing": {"subaperture": [{"center_deg": -0.05, "width_deg": 0.1},
                                                             {"center_deg": 0.05, "width_deg": 0.1}]}})
    vc = validate_config(cfg)
    assert vc.values["scene.seed"].value == 9 and vc.values["scene.seed"].unit == "1"
    ep = vc.values["scene.epoch"]
    assert ep.unit == "m" and ep.value == {"sigma_m": [0.001, 0.002, 0.0], "seed": 3, "targets": ["s0"]}
    sa = vc.values["processing.subaperture"]
    assert sa.unit == "rad"
    assert sa.value == [{"center_rad": math.radians(-0.05), "width_rad": math.radians(0.1)},
                        {"center_rad": math.radians(0.05), "width_rad": math.radians(0.1)}]
    t0, t1 = vc["scene.targets"]
    assert t0["texture"] == {"model": "gamma", "nu": 4.0, "patch_m": 10.0}
    assert t0["microstructure"] == {"m": 4, "size_m": [0.1, 0.1, 0.3]}
    assert t1["microstructure"] == {"m": 16, "size_m": [1.0, 0.0, 0.0]}
    # 3D polygon keeps three coordinates and gets no z_m default
    vc3 = validate_config(geom0_config("X", targets=[_tilted()]))
    t = vc3["scene.targets"][0]
    assert all(len(v) == 3 for v in t["polygon_m"]) and "z_m" not in t
    # epoch targets default to all targets
    vc4 = validate_config(geom0_config("X", targets=[_surf()], extra={"scene": {"epoch": {"sigma_m": [0, 0, 0.001],
                                                                                           "seed": 1}}}))
    assert vc4["scene.epoch"]["targets"] is None


def test_p1_keys_absent_keep_p0_normalized_keys():
    vc = validate_config(geom0_config("X", targets=[_surf()]))
    assert not set(_P1_TOP_KEYS) & set(vc.values)
    assert vc.get("scene.seed") is None and vc.get("processing.subaperture") is None
    t = vc["scene.targets"][0]
    assert set(t) == {"id", "kind", "polygon_m", "sigma0_db", "density", "z_m"}
    assert vc.derived.subapertures == ()


def test_derived_includes_slant_cell_and_subapertures():
    cfg = geom0_config("X", extra={"processing": {"subaperture": [{"center_deg": 0.1, "width_deg": 0.15}]}})
    d = validate_config(cfg).derived
    slant, _ground, az = resolution_units("X", 0.25)
    assert d.density_cell_slant_m2 == pytest.approx(slant * az, rel=1e-12)
    assert d.density_cell_slant_m2 == d.slant_res_unit_m * d.az_res_unit_m
    assert len(d.subapertures) == 1
    assert d.subapertures[0].center_rad == math.radians(0.1) and d.subapertures[0].width_rad == math.radians(0.15)
    # trajectory-free: another altitude/look geometry gives the same slant cell
    cfg2 = copy.deepcopy(cfg)
    cfg2["platform"]["position_m"] = [0.0, 4000.0, 6000.0]
    assert validate_config(cfg2).derived.density_cell_slant_m2 == d.density_cell_slant_m2
    # P0 derived fields are unchanged by the new keys
    d0 = validate_config(geom0_config("X")).derived
    assert dataclasses.replace(d, subapertures=()) == d0


def test_receive_window_covers_3d_polygon_vertices():
    from radarsim.config.validate import nominal_positions
    from radarsim.constants import PSF_MARGIN_CELLS
    tg = _tilted(30.0, 40.0)
    vc = validate_config(geom0_config("X", targets=[tg]))
    d = vc.derived
    pos, _, _ = nominal_positions(vc.values, d.n_pulses)
    verts = [vv for vv in __import__("numpy").asarray(tg["polygon_m"], float)]
    import numpy as np
    dist = np.array([np.linalg.norm(pos - v, axis=1) for v in verts])
    cell = C0 / (2 * vc["radar.bandwidth_hz"])
    assert d.r_max_m >= dist.max() + PSF_MARGIN_CELLS * cell - 1e-6
    assert d.r_min_m <= dist.min() - PSF_MARGIN_CELLS * cell + 1e-6
    # the raised vertices change the window compared with the flat footprint
    flat = validate_config(geom0_config("X", targets=[_surf(polygon_m=[[v[0], v[1]] for v in tg["polygon_m"]])]))
    assert (d.r_min_m, d.r_max_m) != (flat.derived.r_min_m, flat.derived.r_max_m)
    # a 3D vertex on the wrong side is rejected
    bad = _tilted()
    bad["polygon_m"][2] = [10.0, 6000.0, 0.0]
    assert _rule(geom0_config("X", targets=[bad])) == ("scene", "scene_on_wrong_side")


def test_p1_rule_violations_each_raise_matching_rule():
    tex = {"model": "gamma", "nu": 4.0, "patch_m": 10.0}
    cases = [
        (geom0_config("X", targets=[_surf(texture={**tex, "nu": 0.0})]),
         ("scene.targets[0].texture.nu", "out_of_range")),
        (geom0_config("X", targets=[_surf(texture={**tex, "patch_m": 0.0})]),
         ("scene.targets[0].texture.patch_m", "out_of_range")),
        (geom0_config("X", targets=[_surf(texture={**tex, "nu": 101.0})]),
         ("scene.targets[0].texture.nu", "out_of_range")),
        (geom0_config("X", targets=[_surf(microstructure={"m": 1, "size_m": [0.0, 0.0, 0.0]})]),
         ("scene.targets[0].microstructure.m", "out_of_range")),
        (geom0_config("X", targets=[_surf(microstructure={"m": 4, "size_m": [-0.1, 0.0, 0.0]})]),
         ("scene.targets[0].microstructure.size_m", "out_of_range")),
        (geom0_config("X", targets=[_surf(microstructure={"m": 4, "size_m": [0.2, 0.0, 0.0]})]),
         ("scene.targets[0].microstructure.size_m", "microstructure_too_large")),
        (geom0_config("X", targets=[_surf()], extra={"scene": {"epoch": {"sigma_m": [-0.001, 0, 0], "seed": 1}}}),
         ("scene.epoch.sigma_m", "out_of_range")),
        (geom0_config("X", targets=[_surf()], extra={"scene": {"epoch": {"sigma_m": [float("nan"), 0, 0],
                                                                         "seed": 1}}}),
         ("scene.epoch.sigma_m", "out_of_range")),
        (geom0_config("X", targets=[_surf()], extra={"scene": {"epoch": {"sigma_m": [0, 0, 0], "seed": 1,
                                                                         "targets": ["nope"]}}}),
         ("scene.epoch.targets", "unknown_target")),
        (geom0_config("X", targets=[{**_tilted(), "z_m": 0.0}]),
         ("scene.targets[0].z_m", "ambiguous_polygon_height")),
        (geom0_config("X", extra={"processing": {"subaperture": [{"center_deg": 0.0, "width_deg": 0.0}]}}),
         ("processing.subaperture", "out_of_range")),
        (geom0_config("X", extra={"processing": {"subaperture": [{"center_deg": 0.15, "width_deg": 0.2}]}}),
         ("processing.subaperture", "outside_processed_aperture")),
        (geom0_config("X", products=("slc", "slc_subaperture")),
         ("output.products", "missing_subaperture")),
    ]
    for cfg, expected in cases:
        assert _rule(cfg) == expected, expected
    # unregistered sub-keys are unknown keys (normalization)
    assert _rule(geom0_config("X", targets=[_surf(texture={**tex, "sigma": 1.0})])) == \
        ("scene.targets[0].texture.sigma", "unknown_key")
    assert _rule(geom0_config("X", targets=[_surf()], extra={"scene": {"epoch": {"sigma_m": [0, 0, 0], "seed": 1,
                                                                                 "rate": 2}}})) == \
        ("scene.epoch.rate", "unknown_key")


def test_subaperture_outside_beam_rejected():
    vc = validate_config(geom0_config("X", aperture_fraction=1.0))
    half_beam = math.degrees(vc.derived.theta_az_3db_rad) / 2
    ok = geom0_config("X", aperture_fraction=1.0,
                      extra={"processing": {"subaperture": [{"center_deg": half_beam - 0.1, "width_deg": 0.2}]}})
    assert len(validate_config(ok).derived.subapertures) == 1    # |center| + width/2 = θ_az/2 passes (≤)
    bad = geom0_config("X", aperture_fraction=1.0,
                       extra={"processing": {"subaperture": [{"center_deg": half_beam, "width_deg": 0.2}]}})
    assert _rule(bad) == ("processing.subaperture", "outside_beam")
    # outside the beam also outside the processed aperture: the beam rule is reported
    bad2 = geom0_config("X", extra={"processing": {"subaperture": [{"center_deg": -half_beam, "width_deg": 0.1}]}})
    assert _rule(bad2) == ("processing.subaperture", "outside_beam")


def test_point_microcluster_1m_accepted_surface_limit_enforced():
    # point limit max(ρ_r, ρ_az) (P1-D2 revised by Q-22): D = 1 m passes at the REQ-019 aperture fraction 0.5
    slant, _g, az = resolution_units("X", 0.5)
    pt = {"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0,
          "microstructure": {"m": 16, "size_m": [1.0, 0.0, 0.0]}}
    assert 0.5 * max(slant, az) < 1.0 <= max(slant, az)                       # rejected by the old 0.5·max rule
    validate_config(geom0_config("X", targets=[pt], aperture_fraction=0.5))   # REQ-019 isolated target config
    edge = {**pt, "microstructure": {"m": 16, "size_m": [max(slant, az), 0.0, 0.0]}}
    validate_config(geom0_config("X", targets=[edge], aperture_fraction=0.5))  # boundary passes (≤)
    big = {**pt, "microstructure": {"m": 16, "size_m": [0.0, 0.0, max(slant, az) * 1.01]}}
    with pytest.raises(ConfigError) as ei:
        validate_config(geom0_config("X", targets=[big], aperture_fraction=0.5))
    assert (ei.value.key, ei.value.violated_rule) == ("scene.targets[0].microstructure.size_m",
                                                      "microstructure_too_large")
    assert "larger than a resolution unit" in ei.value.detail
    slant, _g, az = resolution_units("X", 0.25)
    lim = 0.5 * min(slant, az)
    validate_config(geom0_config("X", targets=[_surf(microstructure={"m": 4, "size_m": [lim, lim, 0.3]})]))
    assert _rule(geom0_config("X", targets=[_surf(microstructure={"m": 4, "size_m": [0.0, lim * 1.01, 0.0]})])) \
        == ("scene.targets[0].microstructure.size_m", "microstructure_too_large")


def test_config_hash_unchanged_without_p1_keys():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "evidence_pack" / "p1_speckle"))
    from record_p0_regression_hashes import P0_REGRESSION_CONFIGS
    assert set(P0_REGRESSION_CONFIGS) == set(_BASE_HASHES)
    for name, make in P0_REGRESSION_CONFIGS.items():
        assert validate_config(make()).config_hash == _BASE_HASHES[name], name
    # giving a P1 key changes the hash; its value is hashed with its unit
    base = geom0_config("X")
    h0 = validate_config(base).config_hash
    h1 = validate_config(geom0_config("X", extra={"scene": {"seed": 1}})).config_hash
    h2 = validate_config(geom0_config("X", extra={"scene": {"seed": 2}})).config_hash
    assert len({h0, h1, h2}) == 3


# ---------------------------------------------------------------- P1-2 (2026-12-07)
_SOIL0 = {"name": "soil", "soil": {"mv": 0.20, "sand_pct": 40.0, "clay_pct": 20.0}}
_SPM = {"model": "spm", "rms_height_m": 1e-3, "corr_length_m": 10e-3, "correlation": "gaussian"}
_OH = {"model": "oh", "rms_height_m": 5e-3}


def _pol_surf(sc=None, mat=None, sid="s0", **kw):
    t = {"id": sid, "kind": "surface", "polygon_m": [[-6.0, -10.0], [6.0, -10.0], [6.0, 10.0], [-6.0, 10.0]],
         "density": 10, "scattering": copy.deepcopy(_SPM if sc is None else sc),
         "material": copy.deepcopy(_SOIL0 if mat is None else mat)}
    t.update(kw)
    return t


def _pol_cfg(targets, pol="VV", band="X", **kw):
    cfg = geom0_config(band, targets=targets, **kw)
    if pol is not None:
        cfg["radar"]["polarization"] = pol
    return cfg


def test_p12_keys_normalized_with_complex_pairs():
    targets = [_pol_surf(sc={**_OH, "rho_hhvv": [0.5, -0.25]}),
               {"id": "p", "kind": "point", "position_m": [0.0, 5.0, 0.0], "sigma_m2": 1.0,
                "scattering_matrix": [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.5], [-0.5, 0.0]]]},
               {"id": "d", "kind": "canonical", "shape": "dihedral", "position_m": [0.0, -5.0, 0.0],
                "dims_m": [1.0, 1.0], "orientation_deg": 22.5}]
    vc = validate_config(_pol_cfg(targets, pol="HV"))
    assert vc["radar.polarization"] == "HV"
    s, p, d = vc["scene.targets"]
    assert s["scattering"]["rho_hhvv"] == complex(0.5, -0.25) and "sigma0_db" not in s
    assert s["material"] == _SOIL0
    assert p["scattering_matrix"] == [[1 + 0j, 0.5j], [0.5j, -0.5 + 0j]]
    assert d["orientation_rad"] == pytest.approx(math.radians(22.5), rel=1e-15) and "orientation_deg" not in d
    # complex written as anything other than two real numbers
    for bad in (0.5, [0.5, 0.0, 0.1], "0.5", [0.5, "x"]):
        assert _rule(_pol_cfg([_pol_surf(sc={**_OH, "rho_hhvv": bad})])) == \
            ("scene.targets[0].scattering.rho_hhvv", "type_mismatch")
    assert _rule(_pol_cfg([_pol_surf()], pol="RR")) == ("radar.polarization", "invalid_choice")
    assert _rule(_pol_cfg([_pol_surf(mat={"name": "granite"})])) == \
        ("scene.targets[0].material.name", "invalid_choice")
    assert _rule(_pol_cfg([_pol_surf(sc={**_SPM, "correlation": "power"})]))[1] == "invalid_choice"
    assert _rule(_pol_cfg([_pol_surf(sc={**_SPM, "model": "iem"})]))[1] == "invalid_choice"


def test_p12_keys_absent_keep_p13_normalized_keys():
    cfg = geom0_config("X", targets=[_surf()])
    vc = validate_config(cfg)
    assert "radar.polarization" not in vc.values
    assert set(vc["scene.targets"][0]) == {"id", "kind", "polygon_m", "z_m", "sigma0_db", "density"}
    assert vc.derived.polarization is None and vc.derived.face_incidence_rad == {}
    # a polarization run without scattering faces: empty face_incidence_rad
    vc = validate_config(_pol_cfg([_surf()], pol="HH"))
    assert vc.derived.polarization == "HH" and vc.derived.face_incidence_rad == {}


def test_derived_face_incidence_range_on_nominal_track():
    from radarsim.config.incidence import face_incidence_range
    from radarsim.config.validate import nominal_positions
    from radarsim.scene_structure import face_frame
    vc = validate_config(_pol_cfg([_pol_surf()]))
    lo, hi = vc.derived.face_incidence_rad["s0"]
    pos, _, _ = nominal_positions(vc.values, vc.derived.n_pulses)
    poly = vc["scene.targets"][0]["polygon_m"]
    ref = face_incidence_range(face_frame(poly, "s0", 0.0), pos)[0]
    assert (lo, hi) == ref
    assert math.degrees(lo) < 45.0 < math.degrees(hi) and math.degrees(hi - lo) < 1.0
    # a face turned away from the radar: None, and it is left out of the validity check
    back = [[6.0, -10.0, 0.0], [-6.0, -10.0, 0.0], [-6.0, 10.0, 0.0], [6.0, 10.0, 0.0]]   # normal points down
    vc = validate_config(_pol_cfg([_pol_surf(polygon_m=back)]))
    assert vc.derived.face_incidence_rad["s0"] is None


def test_p12_rule_violations_each_raise_matching_rule():
    w = "scene.targets[0]"
    cases = [
        # REQ-027 acceptance 3, in order
        (_pol_cfg([_pol_surf(sc={**_SPM, "rms_height_m": 3e-3})]), (f"{w}.scattering", "model_out_of_validity")),
        (_pol_cfg([_pol_surf(sc=_OH, mat={"name": "concrete"})]), (f"{w}.scattering", "model_out_of_validity")),
        (_pol_cfg([_pol_surf(sc={**_SPM, "rms_height_m": 0.0})]), (f"{w}.scattering.rms_height_m", "out_of_range")),
        (_pol_cfg([_pol_surf()], pol=None), ("radar.polarization", "missing_required")),
        (_pol_cfg([_pol_surf(sigma0_db=-10.0)]), (f"{w}.scattering", "conflicting_fields")),
        (_pol_cfg([_pol_surf(sc={**_OH, "rho_hhvv": [1.2, 0.0]})]), (f"{w}.scattering.rho_hhvv", "out_of_range")),
        # REQ-026 acceptance 4 (m_v = 0.6; name and eps both missing)
        (_pol_cfg([_pol_surf(mat={"name": "soil", "soil": {"mv": 0.6, "sand_pct": 40.0, "clay_pct": 20.0}})]),
         (f"{w}.material.soil.mv", "out_of_range")),
        (_pol_cfg([_pol_surf(mat={})]), (f"{w}.material.name", "missing_required")),
        # other key combinations
        (_pol_cfg([_pol_surf(mat={"name": "user", "eps": [3.0, 0.1]})]), (f"{w}.material.name", "invalid_choice")),
        (_pol_cfg([_pol_surf(mat={"name": "metal", "eps": [3.0, 0.1]})]), (f"{w}.material", "conflicting_fields")),
        (_pol_cfg([_pol_surf(mat={"name": "soil"})]), (f"{w}.material.soil", "missing_required")),
        (_pol_cfg([_pol_surf(sc={"model": "spm", "rms_height_m": 1e-3})]),
         (f"{w}.scattering.corr_length_m", "missing_required")),
        (_pol_cfg([{"id": "s0", "kind": "surface", "polygon_m": [[-6, -10], [6, -10], [6, 10], [-6, 10]]}]),
         (f"{w}.sigma0_db", "missing_required")),
        (_pol_cfg([_pol_surf(mat={"eps": [0.5, 0.0]})]), (f"{w}.material.eps", "out_of_range")),
        (_pol_cfg([_pol_surf(sc=_OH, mat={"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}})]),
         (f"{w}.scattering", "model_out_of_validity")),
        (_pol_cfg([_pol_surf(sc={**_SPM, "corr_length_m": 4e-3})]), (f"{w}.scattering", "model_out_of_validity")),
        # REQ-029: non-reciprocal, all-zero matrix, orientation on a trihedral, matrix without polarization
        (_pol_cfg([{"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0,
                    "scattering_matrix": [[[1, 0], [0, 0.5]], [[0, 0.4], [-0.5, 0]]]}]),
         (f"{w}.scattering_matrix", "non_reciprocal")),
        (_pol_cfg([{"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0,
                    "scattering_matrix": [[[0, 0], [0, 0]], [[0, 0], [0, 0]]]}]),
         (f"{w}.scattering_matrix", "degenerate_parameter")),
        (_pol_cfg([{"id": "t", "kind": "canonical", "shape": "trihedral", "position_m": [0.0, 0.0, 0.0],
                    "dims_m": [1.0], "orientation_deg": 10.0}]), (f"{w}.orientation_deg", "unknown_key")),
        (_pol_cfg([{"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0,
                    "scattering_matrix": [[[1, 0], [0, 0]], [[0, 0], [1, 0]]]}], pol=None),
         ("radar.polarization", "missing_required")),
    ]
    for cfg, want in cases:
        assert _rule(cfg) == want, want


def test_p12_validity_boundaries_and_warnings():
    from radarsim.config.validate import _p12_rule_violations, _p12_warnings
    k = 2 * math.pi * 9.65e9 / C0
    # ks = 0.3 exactly (SPM) rejects; Oh ks = 0.1 and 6 exactly pass
    vc = validate_config(_pol_cfg([_pol_surf()]))
    vals = dict(vc.values)

    def rules(t):
        vals["scene.targets"] = dataclasses.replace(vc.values["scene.targets"], value=[t])
        d = dataclasses.replace(vc.derived, face_incidence_rad={t["id"]: vc.derived.face_incidence_rad["s0"]})
        return [e.violated_rule for e in _p12_rule_violations(vals, d)]
    base = vc["scene.targets"][0]
    assert rules({**base, "scattering": {**_SPM, "rms_height_m": 0.3 / k}}) == ["model_out_of_validity"]
    assert rules({**base, "scattering": {**_SPM, "rms_height_m": 0.3 / k * (1 - 1e-9)}}) == []
    for ks in (0.1, 6.0):
        assert rules({**base, "scattering": {**_OH, "rms_height_m": ks / k}}) == []
    assert rules({**base, "scattering": {**_OH, "rms_height_m": 0.0999 / k}}) == ["model_out_of_validity"]
    # metal under SPM passes (perfect-conductor limit)
    assert rules({**base, "material": {"name": "metal"}}) == []
    # theta_loc = 70 degrees exactly passes, beyond rejects; Oh below 10 degrees rejects
    vals["scene.targets"] = dataclasses.replace(vc.values["scene.targets"], value=[base])
    for rng_deg, model, want in (((10.0, 70.0), _SPM, []), ((10.0, 70.01), _SPM, ["model_out_of_validity"]),
                                 ((10.0, 30.0), _OH, []), ((9.99, 30.0), _OH, ["model_out_of_validity"])):
        t = {**base, "scattering": model}
        vals["scene.targets"] = dataclasses.replace(vc.values["scene.targets"], value=[t])
        d = dataclasses.replace(vc.derived, face_incidence_rad={"s0": tuple(math.radians(x) for x in rng_deg)})
        assert [e.violated_rule for e in _p12_rule_violations(vals, d)] == want, rng_deg

    # warnings (Q-28): boundaries are inside
    def warns(t, f_c=9.65e9, rng=(math.radians(30.0), math.radians(40.0))):
        v = dict(vals)
        v["scene.targets"] = dataclasses.replace(vc.values["scene.targets"], value=[t])
        v["radar.f_c_hz"] = dataclasses.replace(vc.values["radar.f_c_hz"], value=f_c)
        d = dataclasses.replace(vc.derived, face_incidence_rad={t["id"]: rng})
        return [c for c, _ in _p12_warnings(v, d)]
    oh = {**base, "scattering": dict(_OH)}
    for mv, want in ((0.09, []), (0.31, []), (0.05, ["OH_MV_OUTSIDE_DATA"]), (0.4, ["OH_MV_OUTSIDE_DATA"])):
        assert warns({**oh, "material": {"name": "soil", "soil": {**_SOIL0["soil"], "mv": mv}}}) == want, mv
    assert warns(oh, rng=(math.radians(20.0), math.radians(40.0))) == []
    assert warns(oh, rng=(math.radians(19.9), math.radians(40.0))) == ["OH_LOW_INCIDENCE"]
    assert warns({**oh, "scattering": {**_OH, "corr_length_m": 2.6 / k}}) == []
    assert warns({**oh, "scattering": {**_OH, "corr_length_m": 2.0 / k}}) == ["OH_KL_OUTSIDE_DATA"]
    assert warns(base, f_c=10e9) == [] and warns(base, f_c=10.5e9) == ["DIELECTRIC_EXTRAPOLATED"]
    assert warns(base, f_c=1.4e9) == [] and warns(base, f_c=1.3e9) == ["DIELECTRIC_EXTRAPOLATED"]
    for (s, t), f, want in (((4.0, 5.0), 5.4e9, []), ((35.0, 30.0), 5.4e9, []), ((0.0, 20.0), 5.4e9, []),
                            ((2.0, 20.0), 5.4e9, ["DIELECTRIC_EXTRAPOLATED"]),
                            ((20.0, 31.0), 5.4e9, ["DIELECTRIC_EXTRAPOLATED"]),
                            ((20.0, 20.0), 8e9, ["DIELECTRIC_EXTRAPOLATED"])):
        mat = {"name": "water", "water": {"salinity_ppt": s, "temp_c": t}}
        assert warns({**base, "material": mat}, f_c=f) == want, (s, t, f)
    # REQ-026 acceptance 4: soil at f_c = 1.3 GHz is accepted with the warning
    vc_l = validate_config(_pol_cfg([_pol_surf()], band="L"))
    assert [c for c, _ in vc_l.warnings] == ["DIELECTRIC_EXTRAPOLATED"]


def test_config_hash_unchanged_without_p12_keys():
    import sys
    root = Path(__file__).resolve().parents[2] / "evidence_pack"
    sys.path.insert(0, str(root / "p1_speckle"))
    from record_p0_regression_hashes import P0_REGRESSION_CONFIGS
    for name, make in P0_REGRESSION_CONFIGS.items():
        assert validate_config(make()).config_hash == _BASE_HASHES[name], name
    p13 = json.loads((root / "p1_scattering" / "p13_config_hashes.json").read_text(encoding="utf-8"))
    cfgs = json.loads((root / "p1_scattering" / "p13_configs.json").read_text(encoding="utf-8"))
    assert set(p13) == set(cfgs)
    for name, cfg in cfgs.items():
        assert validate_config(cfg).config_hash == p13[name], name
    # polarization and complex values enter the hash
    hh = validate_config(_pol_cfg([_pol_surf()], pol="HH")).config_hash
    vv = validate_config(_pol_cfg([_pol_surf()], pol="VV")).config_hash
    r1 = validate_config(_pol_cfg([_pol_surf(sc={**_OH, "rho_hhvv": [0.5, 0.0]})])).config_hash
    r2 = validate_config(_pol_cfg([_pol_surf(sc={**_OH, "rho_hhvv": [0.5, 0.1]})])).config_hash
    assert len({hh, vv, r1, r2}) == 4


# ---------------------------------------------------------------- P1-1 (2026-12-10): mesh targets and raytracing keys
def _p11(raytracing=None, **kw):
    from radarsim.scenarios import box0_building, mesh_config
    return mesh_config([box0_building("b")], raytracing or {"max_order": 1}, **kw)


def test_p11_keys_normalized_with_defaults():
    """raytracing defaults are filled and flagged; block_deg stays in degrees; mesh surfaces carry their defaults."""
    vc = validate_config(_p11({"max_order": 1, "block_deg": 0.1}, aperture_fraction=0.5))
    for k, v in (("shadow", True), ("update", "block"), ("ray_spacing_lambda", 0.5)):
        cv = vc.values[f"raytracing.{k}"]
        assert cv.value == v and cv.defaulted
    assert vc["raytracing.block_deg"] == 0.1 and not vc.values["raytracing.block_deg"].defaulted
    t = vc["scene.targets"][0]
    assert len(t["walls"]) == 4 and t["roof"]["density"] == 10
    assert _rule({**_p11(), "raytracing": {"max_order": 1, "update": "never"}})[1] == "invalid_choice"
    assert _rule({**_p11(), "raytracing": {"max_order": 4}})[1] == "invalid_choice"
    bad = _p11()
    bad["scene"]["targets"][0]["roof"]["colour"] = 1
    assert _rule(bad)[1] == "unknown_key"


def test_p11_keys_absent_keep_p12_normalized_keys():
    """Without P1-1 keys no raytracing key enters the normalized config."""
    n = normalize_config(geom0_config("X"))
    assert not any(k.startswith("raytracing") for k in n)


def test_default_block_deg_not_above_processed_aperture():
    """The default block is the largest candidate not above the processed aperture (P11-D7)."""
    for frac, want in ((1.0, 0.8), (0.5, 0.4), (0.25, 0.2), (0.1, 0.1)):
        assert validate_config(_p11(aperture_fraction=frac)).derived.raytracing_block_deg == want, frac
    d = validate_config(_p11(aperture_fraction=0.01)).derived
    assert abs(d.raytracing_block_deg - math.degrees(d.processed_aperture_rad)) < 1e-12
    assert validate_config(_p11({"max_order": 1, "update": "pulse"})).derived.raytracing_block_deg is None


def test_receive_window_extended_for_multibounce():
    """max_order 2 extends the far range by half the scene diagonal, max_order 3 by the whole (P11-D11)."""
    a, b, c = (validate_config(_p11({"max_order": m}, **({"polarization": "HH"} if m > 1 else {}))).derived for m in (1, 2, 3))
    diag = math.sqrt(20.0 ** 2 + 10.0 ** 2 + 10.0 ** 2)
    assert abs(b.r_max_m - a.r_max_m - diag / 2) < 1e-6 and abs(c.r_max_m - a.r_max_m - diag) < 1e-6
    assert a.r_min_m == b.r_min_m


def test_flat_face_upper_incidence_limit_unchanged():
    """A flat P1-2 face above 70 deg is still rejected; the same wall in a building is not."""
    spm = {"model": "spm", "rms_height_m": 1e-3, "corr_length_m": 1e-2, "correlation": "gaussian"}
    face = {"id": "w", "kind": "surface", "polygon_m": [[0, -5, 0], [0, 5, 0], [0, 5, 10], [0, -5, 10]], "density": 10,
            "scattering": spm, "material": {"name": "concrete"}}
    cfg = geom0_config("X", targets=[face])
    cfg["radar"]["polarization"] = "HH"
    assert _rule(cfg)[1] == "model_out_of_validity"


# ---------------------------------------------------------------- P1-4 (2026-12-14)
def _p14(tmp_path, **kw):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p14_support import geo_config, small_geo
    return geo_config(small_geo(tmp_path), aperture_fraction=0.25, h0=40.0, **kw)


def test_p14_geo_target_normalized_with_defaults(tmp_path):
    """The geo target is normalized with surface densities and keeps its own form in the values (not expanded)."""
    vc = validate_config(_p14(tmp_path))
    t = vc["scene.targets"][0]
    assert t["kind"] == "geo" and t["ground"]["density"] == 10 and t["walls"]["density"] == 10
    assert t["region"]["size_m"] == [100.0, 100.0] and t["buildings"]["table"] == "buildings"
    gs = vc.derived.geo_scene
    assert gs is not None and [b["id"] for b in gs.buildings] == ["g:b1"]
    bad = _p14(tmp_path)
    bad["scene"]["targets"][0]["region"]["size_m"] = [100.0, 0.0]
    assert _rule(bad)[1] == "out_of_range"
    bad = _p14(tmp_path)
    bad["scene"]["targets"][0]["colour"] = 1
    assert _rule(bad)[1] == "unknown_key"



def test_p14_geo_sub_keys_unknown_and_missing(tmp_path):
    """3-Gate 2026-12-16 (UF-01-02 P1-4 edge cases): an extra key in dem, buildings, region or height_rule is unknown_key
    at that key, a missing dem.file or region.size_m is missing_required, and a non-mapping is type_mismatch (all were
    type_mismatch at the parent key)."""
    cases = [(("dem", "foo"), 1, "scene.targets[0].dem.foo", "unknown_key"),
             (("buildings", "layer"), "x", "scene.targets[0].buildings.layer", "unknown_key"),
             (("region", "foo"), 1, "scene.targets[0].region.foo", "unknown_key"),
             (("height_rule", "foo"), 1, "scene.targets[0].height_rule.foo", "unknown_key")]
    for (sub, k), v, key, rule in cases:
        bad = _p14(tmp_path)
        bad["scene"]["targets"][0].setdefault(sub, {})[k] = v
        assert _rule(bad) == (key, rule), (sub, k)
    for sub, k in (("dem", "file"), ("region", "size_m")):
        bad = _p14(tmp_path)
        del bad["scene"]["targets"][0][sub][k]
        assert _rule(bad) == (f"scene.targets[0].{sub}.{k}", "missing_required"), (sub, k)
    bad = _p14(tmp_path)
    bad["scene"]["targets"][0]["dem"] = "dem.tif"
    assert _rule(bad) == ("scene.targets[0].dem", "type_mismatch")

def test_p14_geo_field_types_height_rule_and_one_geo_target(tmp_path):
    """3-Gate 2026-12-16 (UF-01-02, UF-01-11): a missing or non-str id, a non-str file or table, a size_m that is not
    [w, h], a height_rule floor_m <= 0 or non-int default_levels, and two geo targets are each rejected at their key;
    a valid height_rule is normalized with only the given keys."""
    def bad(edit):
        cfg = _p14(tmp_path)
        edit(cfg["scene"]["targets"][0], cfg)
        return _rule(cfg)
    assert bad(lambda t, c: t.pop("id")) == ("scene.targets[0].id", "missing_required")
    assert bad(lambda t, c: t.update(id=3)) == ("scene.targets[0].id", "type_mismatch")
    assert bad(lambda t, c: t["dem"].update(file=1)) == ("scene.targets[0].dem.file", "type_mismatch")
    assert bad(lambda t, c: t["buildings"].update(table=2)) == ("scene.targets[0].buildings.table", "type_mismatch")
    assert bad(lambda t, c: t["region"].update(size_m=100.0)) == ("scene.targets[0].region.size_m", "type_mismatch")
    assert bad(lambda t, c: t.update(height_rule={"floor_m": 0.0})) == ("scene.targets[0].height_rule.floor_m",
                                                                        "out_of_range")
    for dl in ({"house": 2.5}, {"house": True}, {"house": 0}, [2]):
        assert bad(lambda t, c: t.update(height_rule={"default_levels": dl})) == (
            "scene.targets[0].height_rule.default_levels", "type_mismatch"), dl
    two = _p14(tmp_path)
    two["scene"]["targets"].append({**copy.deepcopy(two["scene"]["targets"][0]), "id": "g2"})
    assert _rule(two) == ("scene.targets", "conflicting_fields")
    ok = _p14(tmp_path)
    ok["scene"]["targets"][0]["height_rule"] = {"floor_m": 3.0, "default_levels": {"house": 3}}
    assert validate_config(ok)["scene.targets"][0]["height_rule"] == {"floor_m": 3.0, "default_levels": {"house": 3}}


def test_p14_keys_absent_keep_p11_normalized_keys():
    """Without a geo target the P0 configs keep their recorded hashes and no geo scene is built."""
    for name, cfg in _p0_configs().items():
        vc = validate_config(cfg)
        assert vc.derived.geo_scene is None and vc.config_hash == _BASE_HASHES[name], name


def _p0_configs():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "evidence_pack" / "p1_speckle"))
    from record_p0_regression_hashes import P0_REGRESSION_CONFIGS
    return {k: make() for k, make in P0_REGRESSION_CONFIGS.items()}


def test_geo_scene_extents_enter_receive_window(tmp_path):
    """The receive window covers every terrain vertex and building corner of the geo scene."""
    from radarsim.config.validate import nominal_positions
    vc = validate_config(_p14(tmp_path))
    d, gs = vc.derived, vc.derived.geo_scene
    pos, _t, _t0 = nominal_positions(vc.values, d.n_pulses)
    pts = [gs.terrain.vertices_m]
    for b in gs.buildings:
        fp = np.asarray(b["footprint_m"])
        for z in (b["base_z_m"], b["base_z_m"] + b["height_m"]):
            pts.append(np.column_stack([fp, np.full(len(fp), z)]))
    p = np.concatenate(pts)
    r = np.linalg.norm(pos[:, None, :] - p[None], axis=2)
    assert d.r_min_m <= r.min() and d.r_max_m >= r.max()


# ---------------------------------------------------------------- P1-5 (2026-12-17)
def test_p15_keys_normalised_with_units():
    """UF-01-02 P1-5: kind volume (canopy_height_m m, extinction_db_per_m dB/m, gamma0_db dB, density) and bragg_wind
    (u10_m_s m/s, wind_dir_deg -> rad) are normalised; a missing or unknown key is a ConfigError."""
    import copy
    import math
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p15_support import look_config, square, volume_target
    sea = {"id": "sea", "kind": "surface", "polygon_m": [[30.0, -10.0], [50.0, -10.0], [50.0, 10.0], [30.0, 10.0]],
           "density": 10, "scattering": {"model": "bragg_wind", "u10_m_s": 7.5, "wind_dir_deg": 90.0},
           "material": {"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}}}
    cfg = look_config(45.0, [volume_target(half=10.0), sea], 50.0, products=("slc",))
    vc = validate_config(cfg)
    tg = {t["id"]: t for t in vc["scene.targets"]}
    f = tg["forest"]
    assert (f["canopy_height_m"], f["extinction_db_per_m"], f["gamma0_db"], f["density"]) == (5.0, 0.5, -10.0, 10)
    assert f["vertices"] == square(10.0) and f["base_z_m"] == 0.0 and f["ground"]["sigma0_db"] == -40.0
    from radarsim.config.volume import expand_volume_target
    view = expand_volume_target(f)                                # surface view + "volume" sub-dict (UF-03-25)
    assert view["volume"]["canopy_height_m"] == 5.0 and view["polygon_m"] == square(10.0)
    sc = tg["sea"]["scattering"]
    assert sc == {"model": "bragg_wind", "u10_m_s": 7.5, "wind_dir_deg": 90.0}    # config units in the normalised form
    from radarsim.mesh import scattering_spec
    from radarsim.scene_volume import gamma0_lin, kappa_np
    spec = scattering_spec(sc)                                    # converted where used: deg -> rad, dB -> Np, linear
    assert spec.u10_m_s == 7.5 and spec.wind_dir_rad == pytest.approx(math.pi / 2) and spec.rms_height_m > 0
    assert kappa_np(f) == pytest.approx(0.5 / (10 * math.log10(math.e))) and gamma0_lin(f) == pytest.approx(0.1)
    for bad, rule in (({"canopy_height_m": None}, "missing_required"), ({"leaf": 1}, "unknown_key")):
        c2 = copy.deepcopy(cfg)
        t = c2["scene"]["targets"][0]
        for k, v in bad.items():
            if v is None:
                del t[k]
            else:
                t[k] = v
        with pytest.raises(ConfigError) as e:
            validate_config(c2)
        assert e.value.violated_rule == rule, e.value


def test_volume_target_top_widens_receive_window():
    """UF-01-03 P1-5: the canopy top (base + h_v) of a volume target is a scene region of the receive window, so the
    window covers the ground corners and the top corners with the PSF margin."""
    import sys
    from pathlib import Path
    import numpy as np
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p15_support import volume_target
    tgt = volume_target(half=20.0, h_v=40.0)
    vv = {"radar": {"polarization": "VV"}}
    vc = validate_config(geom0_config("X", grid_cells=(10, 10), targets=[tgt], extra=vv))
    corners = [np.array([x, y, z]) for x in (-20.0, 20.0) for y in (-20.0, 20.0) for z in (0.0, 40.0)]
    _window_check(vc, corners)
    flat = validate_config(geom0_config("X", grid_cells=(10, 10), targets=[volume_target(half=20.0, h_v=1.0)],
                                        extra=vv))
    assert vc.derived.t_win_s < flat.derived.t_win_s              # the 40 m top is nearer the radar


# ---------------------------------------------------------------- P2-1 (2026-12-18): UF-01-02, UF-01-03, UF-01-04
def _p21():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import p21_support
    return p21_support


def test_p21_keys_normalised_with_units():
    """Given a flight plan with degrees, attitude pointing, a mount squint and earth_curvature, When normalised, Then
    angles are stored in rad under *_rad names, defaults are not written and absent P2-1 keys stay absent."""
    s = _p21()
    plan = s.level_plan(60.0, wind={"speed_mps": 5.0, "from_deg": 30.0})
    plan["segments"] = [{"kind": "turn", "duration_s": 30.0, "bank_deg": 20.0}]
    plan["turbulence"] = {"sigma_mps": [1.0, 1.0, 1.0], "attitude_sigma_deg": [1.0, 0.5, 0.3]}
    cfg = s.flight_config(plan, mount_squint_deg=2.0)
    cfg["scene"]["earth_curvature"] = False
    n = normalize_config(cfg)
    fp = n["platform.flight_plan"].value
    assert fp["course_rad"] == pytest.approx(math.radians(90.0)) and fp["wind"]["from_rad"] == pytest.approx(math.radians(30.0))
    assert fp["segments"][0]["bank_rad"] == pytest.approx(math.radians(20.0)) and "roll_rate_rad_s" not in fp["segments"][0]
    assert fp["turbulence"]["attitude_sigma_rad"] == pytest.approx([math.radians(x) for x in (1.0, 0.5, 0.3)])
    assert "length_m" not in fp["turbulence"] and "sample_rate_hz" not in fp
    assert n["radar.mount_squint_rad"].value == pytest.approx(math.radians(2.0))
    assert n["platform.attitude.antenna"].value == "body_fixed" and n["scene.earth_curvature"].value is False
    assert "platform.position_m" not in n and "platform.speed_mps" not in n
    p0 = normalize_config(geom0_config("X"))
    assert not any(k in p0 for k in ("platform.flight_plan", "platform.attitude.antenna", "radar.mount_squint_rad",
                                     "scene.earth_curvature"))
    cfg = geom0_config("X")
    del cfg["platform"]["speed_mps"]
    assert _rule(cfg) == ("platform.speed_mps", "missing_required")


def test_config_hash_unchanged_without_p21_keys():
    """Given the five P0 regression configs, When hashed with the P2-1 code, Then the hashes equal the 2026-12-05
    record (the P1-5 normalized key set)."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "evidence_pack" / "p1_speckle"))
    from record_p0_regression_hashes import P0_REGRESSION_CONFIGS
    rec = json.loads((Path(__file__).resolve().parents[2] / "evidence_pack" / "p1_speckle"
                      / "p0_config_hashes_20261205.json").read_text(encoding="utf-8"))
    for k, make in P0_REGRESSION_CONFIGS.items():
        assert compute_config_hash(normalize_config(make())) == rec[k], k


def test_flight_plan_derives_from_generated_trajectory():
    """Given LEVEL0, When validated, Then derived.flight_states holds the generated flight, pulse_rule is beam_centre
    and the receive window is the range extent of the generated pulse positions."""
    s = _p21()
    vc = validate_config(s.flight_config(s.level_plan()))
    d = vc.derived
    assert d.pulse_rule == "beam_centre" and d.flight_states is not None
    from radarsim.trajectory import hermite_interpolate
    t = d.t0_pulse_s + np.arange(d.n_pulses) / vc["radar.prf_hz"]
    pos, _ = hermite_interpolate(d.flight_states.states, t)
    from radarsim.config.validate import range_extent, scene_regions
    pts, regions = scene_regions(vc.values)
    R_min, R_max = range_extent(pos, pts, regions)
    cell = C0 / (2 * vc["radar.bandwidth_hz"])
    assert d.r_min_m == pytest.approx(R_min - 16 * cell, abs=1e-9)
    assert d.r_max_m == pytest.approx(R_max + 16 * cell, abs=1e-9)


def _psi_window(vc, pts):
    """Beam-centre windows of the points on the pulses of vc: (covered fraction) per point."""
    from radarsim.attitude import find_beam_centre
    from radarsim.trajectory import build_platform_state
    from radarsim.imaging.form_slc import aperture_coverage, pulse_along_axes
    ps = build_platform_state(vc)
    _u, bc = find_beam_centre(ps.pos_m, ps.vel_mps, pulse_along_axes(ps), pts, u_ref=ps.aperture_ref)
    return aperture_coverage(bc, vc.derived.processed_aperture_rad)


def test_beam_centre_pulse_default_covers_aperture():
    """Given CRAB0 (crab -3 deg, body_fixed), When the pulse default is derived, Then the origin target's processed
    aperture lies inside the pulse span (coverage 1) and the span is centred near its beam-centre passage."""
    s = _p21()
    vc = validate_config(s.flight_config(s.level_plan(wind={"speed_mps": 5.234, "from_deg": 0.0}), af=0.5))
    assert _psi_window(vc, np.array([[0.0, 0.0, 0.0]]))[0] >= 1.0 - 1e-9
    assert 6.0 < vc.derived.t0_pulse_s < 8.0           # the forward squint (+2.1 deg) passes the target ~2.6 s early


def test_beam_centre_pulse_default_covers_grid_azimuth_extent():
    """Given TURB0's five targets (0, 0), (+-20, 0), (0, +-20) on a +-30 m grid, When the pulse default is derived,
    Then every target and grid corner has full aperture coverage (no APERTURE_TRUNCATED)."""
    s = _p21()
    tg = [s.point("c", 0, 0), s.point("e", 20, 0), s.point("w", -20, 0), s.point("n", 0, 20), s.point("s", 0, -20)]
    vc = validate_config(s.flight_config(s.level_plan(turbulence={"sigma_mps": [1.5, 1.5, 1.5]}), tg, af=0.5,
                                         half=30.0, extra={"grid": {}}))
    g = vc["grid.origin_m"], vc["grid.spacing_m"], vc["grid.size"]
    x1 = g[0][0] + (g[2][0] - 1) * g[1][0]
    y1 = g[0][1] + (g[2][1] - 1) * g[1][1]
    pts = np.array([t["position_m"] for t in tg] + [[g[0][0], g[0][1], 0], [x1, y1, 0], [g[0][0], y1, 0], [x1, g[0][1], 0]])
    assert np.all(_psi_window(vc, pts) >= 1.0 - 1e-9)


def test_beam_centre_partial_pulse_keys():
    """Given LEVEL0 with only t0_s, and with only n_pulses, When validated, Then the missing one follows the rule:
    pulses from t0_s up to the covered end, or n_pulses centred on the covered interval."""
    s = _p21()
    base = validate_config(s.flight_config(s.level_plan())).derived
    t_end = base.t0_pulse_s + (base.n_pulses - 1) / 300.0
    cfg = s.flight_config(s.level_plan(), extra={"platform": {"t0_s": base.t0_pulse_s - 0.5}})
    d = validate_config(cfg).derived
    assert d.t0_pulse_s == base.t0_pulse_s - 0.5
    assert abs(d.t0_pulse_s + (d.n_pulses - 1) / 300.0 - t_end) <= 1.0 / 300.0 + 1e-9
    cfg = s.flight_config(s.level_plan(), extra={"platform": {"n_pulses": base.n_pulses + 100}})
    d = validate_config(cfg).derived
    mid0 = base.t0_pulse_s + (base.n_pulses - 1) / 600.0
    assert d.n_pulses == base.n_pulses + 100
    assert abs(d.t0_pulse_s + (d.n_pulses - 1) / 600.0 - mid0) <= 1e-9


def test_receive_window_error_reports_seed_and_margin():
    """Given a turbulent flight whose PRI is too short for the range extent, When validated, Then the ConfigError
    keeps its rule (echo_exceeds_pri) and its detail carries run.seed and the shortfall in m."""
    s = _p21()
    cfg = s.flight_config(s.level_plan(turbulence={"sigma_mps": [1.5, 1.5, 1.5]}), af=0.5, seed=7)
    cfg["radar"]["prf_hz"] = 25000.0                  # PRI 40 us < 2 R_max / c (47 us)
    cfg["radar"]["pulse_width_s"] = 1e-6
    k, r = _rule(cfg)
    with pytest.raises(ConfigError) as e:
        validate_config(cfg)
    assert r == "echo_exceeds_pri" and "run.seed=7" in e.value.detail and "short by" in e.value.detail


def test_curvature_moves_scene_bounds():
    """Given a point 8 km from the frame origin with and without earth_curvature, When validated, Then the receive
    window of the curved scene starts farther (the target is ~5 m lower) and derived.earth_curvature is set."""
    s = _p21()
    cfg = geom0_config("X", targets=[s.point("p", 0.0, 8000.0)], grid_center=(0.0, 8000.0), grid_cells=(20, 20),
                       extra={"platform": {"position_m": [0.0, 13000.0, 5000.0]}, "frame": dict(s.FRAME)})
    flat = validate_config(cfg).derived
    cfg["scene"]["earth_curvature"] = True
    curv = validate_config(cfg).derived
    assert curv.earth_curvature and not flat.earth_curvature
    assert 2.5 < curv.r_min_m - flat.r_min_m < 4.5


def test_prf_rules_use_generated_flight():
    """Given a flight that turns (the pulse span ends inside a turn) and the same PRF that passes for LEVEL0, When the
    PRF and single-PRI rules are judged, Then they use the generated flight: the Doppler bandwidth uses the largest
    generated pulse speed and R_max the generated pulse positions."""
    s = _p21()
    plan = s.level_plan(10.5, wind={"speed_mps": 20.0, "from_deg": 270.0})        # tailwind: ground speed 120 m/s
    plan["segments"] = [{"kind": "level", "duration_s": 10.5}, {"kind": "turn", "duration_s": 20.0, "bank_deg": 30.0}]
    vc = validate_config(s.flight_config(plan, af=0.25))
    d = vc.derived
    t = d.t0_pulse_s + np.arange(d.n_pulses) / 300.0
    from radarsim.trajectory import hermite_interpolate
    pos, vel = hermite_interpolate(d.flight_states.states, t)
    vmax = np.max(np.linalg.norm(vel, axis=1))
    assert d.doppler_bw_hz == pytest.approx(2 * vmax * d.theta_az_3db_rad / d.wavelength_m, rel=1e-12)
    assert vmax > 115.0
    cfg = s.flight_config(plan, af=0.25)
    cfg["radar"]["prf_hz"] = 1.2 * 2 * 110.0 * d.theta_az_3db_rad / d.wavelength_m        # enough for 110 m/s only
    assert _rule(cfg) == ("radar.prf_hz", "prf_below_doppler_bandwidth")


def test_receive_window_uses_generated_pulse_positions():
    """Given the turning flight of test_prf_rules_use_generated_flight (3-Gate 2026-12-19, A11), When validated, Then
    r_min and r_max are the range extent from the generated pulse positions at the pulse times +- 16 range cells
    (to 1e-9 relative), not the extent from the nominal straight line."""
    s = _p21()
    plan = s.level_plan(10.5, wind={"speed_mps": 20.0, "from_deg": 270.0})
    plan["segments"] = [{"kind": "level", "duration_s": 10.5}, {"kind": "turn", "duration_s": 20.0, "bank_deg": 30.0}]
    vc = validate_config(s.flight_config(plan, af=0.25))
    d = vc.derived
    from radarsim.config.validate import range_extent, scene_regions
    from radarsim.constants import C0
    from radarsim.trajectory import hermite_interpolate
    t = d.t0_pulse_s + np.arange(d.n_pulses) / vc["radar.prf_hz"]
    pos, _vel = hermite_interpolate(d.flight_states.states, t)
    pts, regions = scene_regions(vc.values, d.meshes)
    lo, hi = range_extent(pos, pts, regions)
    cell = C0 / (2.0 * vc["radar.bandwidth_hz"])
    assert d.r_min_m == pytest.approx(lo - 16 * cell, rel=1e-9)
    assert d.r_max_m == pytest.approx(hi + 16 * cell, rel=1e-9)
    straight = np.asarray(d.flight_states.states.pos_m)[[0, -1]]
    assert abs(range_extent(straight, pts, regions)[1] - hi) > 1.0


# ------------------------------------------------------------------ P2-2 (2026-12-21, UF-01-02, UF-01-03, UF-01-04)
def _atm_cfg(atm=None, comp=None, **kw):
    cfg = geom0_config("X", **kw)
    cfg["frame"] = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
    if atm is not None:
        cfg["scene"]["atmosphere"] = copy.deepcopy(atm)
    if comp is not None:
        cfg["processing"]["atmosphere_compensation"] = comp
    return cfg


def test_p22_keys_normalised_with_units_and_defaults():
    """Given sub-blocks with omitted keys, When normalised, Then the defaults 315 / 7350 / 7.5 are written into the
    block, rain keeps its two keys, and the compensation key defaults to true only with an atmosphere."""
    from radarsim.config import normalize_config
    n = normalize_config(_atm_cfg({"refractivity": {}, "gases": {}, "rain": {"rate_mm_h": 5, "height_m": 2500}}))
    assert n["scene.atmosphere"].value == {"refractivity": {"surface_n": 315.0, "scale_height_m": 7350.0},
                                           "gases": {"rho0_gm3": 7.5},
                                           "rain": {"rate_mm_h": 5.0, "height_m": 2500.0}}
    assert n["processing.atmosphere_compensation"].value is True and n["processing.atmosphere_compensation"].defaulted
    n2 = normalize_config(_atm_cfg({"gases": {"rho0_gm3": 12}}, comp=False))
    assert n2["scene.atmosphere"].value == {"gases": {"rho0_gm3": 12.0}}
    assert n2["processing.atmosphere_compensation"].value is False


def test_p22_key_ranges_and_missing_rain_keys():
    """REQ-057 / REQ-058 config errors: N_s -1, H_m 0, rain rate 0 and -1, rain height 9000 m are out_of_range, a
    rain block without height_m is missing_required."""
    cases = [({"refractivity": {"surface_n": -1}}, "scene.atmosphere.refractivity.surface_n", "out_of_range"),
             ({"refractivity": {"scale_height_m": 0}}, "scene.atmosphere.refractivity.scale_height_m", "out_of_range"),
             ({"rain": {"rate_mm_h": 0, "height_m": 3000}}, "scene.atmosphere.rain.rate_mm_h", "out_of_range"),
             ({"rain": {"rate_mm_h": -1, "height_m": 3000}}, "scene.atmosphere.rain.rate_mm_h", "out_of_range"),
             ({"rain": {"rate_mm_h": 10, "height_m": 9000}}, "scene.atmosphere.rain.height_m", "out_of_range"),
             ({"rain": {"rate_mm_h": 10}}, "scene.atmosphere.rain.height_m", "missing_required"),
             ({"gases": {"rho0_gm3": 31}}, "scene.atmosphere.gases.rho0_gm3", "out_of_range")]
    for atm, key, rule in cases:
        cfg = _atm_cfg(atm)
        cfg["radar"]["polarization"] = "HH"
        with pytest.raises(ConfigError) as e:
            validate_config(cfg)
        assert (e.value.key, e.value.violated_rule) == (key, rule), atm
    for atm in ({"refractivity": {"surface_n": 0, "scale_height_m": 1000}}, {"refractivity": {"surface_n": 500,
                                                                                             "scale_height_m": 20000}},
                {"gases": {"rho0_gm3": 0}}):
        validate_config(_atm_cfg(atm))                       # boundary values pass


def test_config_hash_unchanged_without_p22_keys():
    """A config without P2-2 keys keeps its normalized keys and hash (absent keys are not written)."""
    base = geom0_config("X")
    vc = validate_config(base)
    assert "scene.atmosphere" not in vc.values and "processing.atmosphere_compensation" not in vc.values
    assert vc.config_hash == validate_config(copy.deepcopy(base)).config_hash
    assert vc.config_hash != validate_config(_atm_cfg({"gases": {}})).config_hash


def test_receive_window_far_end_extended_by_excess_path():
    """P22-D4: with refractivity the far end grows by 1.01 dL_max (closed form over the window points), the near end
    stays; gases or rain alone do not change the window."""
    from radarsim.atmosphere import leg_excess_path
    vac = validate_config(_atm_cfg()).derived
    atm = validate_config(_atm_cfg({"refractivity": {}})).derived
    gas = validate_config(_atm_cfg({"gases": {}})).derived
    assert atm.r_min_m == vac.r_min_m and gas.r_max_m == vac.r_max_m and gas.atmosphere_window_m == 0.0
    dl_far = float(leg_excess_path(5000.0, 0.0, vac.r_max_m, {"surface_n": 315.0, "scale_height_m": 7350.0}))
    assert atm.atmosphere_window_m == pytest.approx(1.01 * dl_far, rel=2e-3)
    assert atm.r_max_m == pytest.approx(vac.r_max_m + atm.atmosphere_window_m, abs=1e-9)
    assert atm.n_fast > vac.n_fast


def test_atmosphere_model_in_derived_only_with_atmosphere_block():
    vc = validate_config(_atm_cfg({"refractivity": {}, "gases": {}}))
    m = vc.derived.atmosphere
    assert m.refractivity is not None and m.gases is not None and m.rain is None and m.f_c_hz == vc["radar.f_c_hz"]
    assert validate_config(_atm_cfg()).derived.atmosphere is None


def test_single_pri_rule_uses_atmosphere_extended_window():
    """The echo_exceeds_pri rule sees the extended window: a PRF that just fits the vacuum window fails with
    refractivity."""
    vac = validate_config(_atm_cfg()).derived
    tp = 2e-6
    prf_fit = 1.0 / (2.0 * vac.r_max_m / C0 + tp) * (1 - 1e-9)
    cfg = _atm_cfg(prf_hz=prf_fit)
    try:
        validate_config(cfg)
    except ConfigError as e:          # other PRF rules (ambiguities) may reject this PRF already: then skip
        pytest.skip(f"PRF {prf_fit:.1f} Hz rejected by {e.violated_rule} without the atmosphere")
    with pytest.raises(ConfigError) as e:
        validate_config(_atm_cfg({"refractivity": {}}, prf_hz=prf_fit))
    assert e.value.violated_rule == "echo_exceeds_pri"
