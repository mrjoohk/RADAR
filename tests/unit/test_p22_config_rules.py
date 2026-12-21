"""IF-01 P2-2 rules (UF-01-14) and the REQ-057 / REQ-058 config errors."""
import copy

import pytest

import p22_support as s
from radarsim.config import validate_config
from radarsim.errors import ConfigError


def _err(cfg):
    with pytest.raises(ConfigError) as e:
        validate_config(cfg)
    return e.value.key, e.value.violated_rule


def test_compensation_without_atmosphere_conflicts():
    """REQ-057 acceptance 4 (third case): processing.atmosphere_compensation without scene.atmosphere."""
    for v in (True, False):
        cfg = s.atm0_config(None, atmosphere=False)
        cfg["processing"]["atmosphere_compensation"] = v
        assert _err(cfg) == ("processing.atmosphere_compensation", "conflicting_fields")


def test_empty_atmosphere_block_missing_required():
    cfg = s.atm0_config(None, atmosphere=False)
    cfg["scene"]["atmosphere"] = {}
    assert _err(cfg) == ("scene.atmosphere", "missing_required")
    cfg["scene"]["atmosphere"] = {"clouds": {}}
    assert _err(cfg) == ("scene.atmosphere.clouds", "unknown_key")


def test_rain_requires_polarization_gases_do_not():
    cfg = s.atm0_config(None, atmosphere=False)
    cfg["scene"]["atmosphere"] = {"rain": {"rate_mm_h": 10.0, "height_m": 3000.0}}
    assert _err(cfg) == ("radar.polarization", "missing_required")
    cfg["scene"]["atmosphere"] = {"gases": {}}
    vc = validate_config(cfg)
    assert vc.derived.atmosphere.gases is not None and vc.derived.polarization is None


def test_height_limit_100km_boundary():
    """UF-01-14 (4): antenna and scene-bound heights above 100 km are out_of_range (P.835 reference range)."""
    import numpy as np
    from radarsim.atmosphere import build_atmosphere_model
    from radarsim.config.atmosphere import check_heights
    from radarsim.types import EnuFrame
    m = build_atmosphere_model({"refractivity": {}}, 9.65e9, EnuFrame(37.5, 127.0, 0.0), False)
    check_heights(m, np.array([[0.0, 0.0, 100_000.0]]), np.array([[0.0, 0.0, -100.0]]))
    with pytest.raises(ConfigError) as e:
        check_heights(m, np.array([[0.0, 0.0, 100_000.5]]), np.zeros((1, 3)))
    assert (e.value.key, e.value.violated_rule) == ("scene.atmosphere", "out_of_range")
    with pytest.raises(ConfigError):
        check_heights(m, np.zeros((1, 3)), np.array([[0.0, 0.0, 100_001.0]]))


def test_config_without_p22_keys_skips_rules():
    vc = validate_config(s.atm0_config(None, atmosphere=False))
    assert vc.derived.atmosphere is None and vc.derived.atmosphere_window_m == 0.0
    assert "scene.atmosphere" not in vc.values and "processing.atmosphere_compensation" not in vc.values
