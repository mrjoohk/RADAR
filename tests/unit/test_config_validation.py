"""UF-01-01 .. UF-01-06 (IF-01 config validation)."""
import copy
import dataclasses
import json
import math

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
