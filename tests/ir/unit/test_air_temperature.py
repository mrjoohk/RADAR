"""REQ-027: fixed temperatures that follow the weather air temperature ("air", "air+N", "air-N")."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import write_box_obj  # noqa: E402

from irsim.config.validate import validate_ir_config  # noqa: E402
from irsim.errors import ConfigError, IrRunLog  # noqa: E402
from irsim.interop.mapping import check_part_condition, collect_tag_props  # noqa: E402
from irsim.scenarios import geom_ir0_config  # noqa: E402
from irsim.scene.assembly import assemble_scene  # noqa: E402
from irsim.types import AIR_BASE_K, describe_temperature, encode_air, is_air, parse_air, resolve_air  # noqa: E402


def test_parse_encode_resolve():
    assert parse_air("air") == 0.0 and parse_air(" AIR + 2.5 ") == 2.5 and parse_air("air-1") == -1.0
    assert parse_air("air+.5") == 0.5
    for v in ("hot", "air+", "air*2", "2air", 300.0, None):
        assert parse_air(v) is None
    t = np.array([300.0, np.nan, encode_air(0.0), encode_air(3.0), encode_air(-2.0)])
    assert is_air(t).tolist() == [False, False, True, True, True]
    out = resolve_air(t, 290.0)
    assert out[0] == 300.0 and math.isnan(out[1]) and out[2:].tolist() == pytest.approx([290.0, 293.0, 288.0])
    assert describe_temperature(encode_air(0.0)) == "air" and describe_temperature(encode_air(2.5)) == "air+2.5"
    assert describe_temperature(310.0) == 310.0 and encode_air(0.0) == AIR_BASE_K


def _cfg(tmp_path, part_t, region_t=None):
    box = write_box_obj(tmp_path / "box.obj", 4, 4, 4)
    cfg = geom_ir0_config("LW0", objects=[{"id": "box", "mesh_path": str(box), "axes": "z_up",
                                           "parts": {"box": {"material": "foliage_deciduous",
                                                             "temperature_k": part_t}}}])
    if region_t is not None:
        cfg["scene"]["ground"]["regions"] = [{"polygon_m": [[-5, -5], [5, -5], [5, 5], [-5, 5]],
                                              "material": "grass_green", "temperature_k": region_t}]
    return cfg


def test_config_accepts_air_and_rejects_bad_values(tmp_path):
    """Given temperature_k strings, When the config is validated, Then 'air[+-N]' is kept as an air-following
    value and anything else is refused; P0 refuses 'air' because it has no weather."""
    v = validate_ir_config(_cfg(tmp_path, "air+2", region_t="air"))
    objs = v.get("scene.objects")
    assert describe_temperature(objs[0]["parts"]["box"]["temperature_k"]) == "air+2"
    for bad, rule in (("hot", "type_mismatch"), ("air+80", "out_of_range")):
        with pytest.raises(ConfigError) as e:
            validate_ir_config(_cfg(tmp_path, bad))
        assert e.value.violated_rule == rule, bad
    with pytest.raises(ConfigError) as e:
        assemble_scene(v, IrRunLog())                                     # geom_ir0_config is P0
    assert e.value.violated_rule == "conflicting_fields" and "P1" in str(e.value)


def test_mapping_and_tags_accept_air():
    c = check_part_condition({"material": "grass_green", "temperature_k": "air-1.5"}, "m")
    assert describe_temperature(c["temperature_k"]) == "air-1.5"
    tag = collect_tag_props({"irsim_material": "water", "irsim_temperature_k": "air"}, "t")
    assert describe_temperature(check_part_condition(tag, "t")["temperature_k"]) == "air"
    with pytest.raises(ConfigError) as e:
        check_part_condition({"material": "water", "temperature_k": "air+99"}, "m")
    assert e.value.violated_rule == "out_of_range"
    with pytest.raises(ConfigError):
        check_part_condition({"material": "water", "temperature_k": "warm"}, "m")
