"""Unit tests for Config validation."""
import pytest
from sar_imaging.config import load_config, validate_config, _get_nested


def test_config_default_loads():
    """Default config should load and validate successfully."""
    cfg = load_config(None)
    validate_config(cfg)  # should not raise


def test_config_invalid_mode_rejected():
    """Invalid platform.mode should raise ValueError."""
    cfg = load_config(None)
    cfg['platform']['mode'] = 'invalid_mode'
    with pytest.raises(ValueError, match="platform.mode"):
        validate_config(cfg)


def test_config_spotlight_requires_target():
    """Spotlight mode without target_enu should raise ValueError."""
    cfg = load_config(None)
    cfg['platform']['mode'] = 'spotlight'
    cfg['platform']['spotlight'] = {}  # missing target_enu
    with pytest.raises(ValueError, match="target_enu"):
        validate_config(cfg)


def test_config_spotlight_target_must_be_3d():
    """Spotlight target_enu must be [x, y, z]."""
    cfg = load_config(None)
    cfg['platform']['mode'] = 'spotlight'
    cfg['platform']['spotlight'] = {'target_enu': [0.0, 0.0]}  # only 2D
    with pytest.raises(ValueError, match="target_enu"):
        validate_config(cfg)


def test_config_invalid_scatter_model_rejected():
    """Invalid scatter.model should raise ValueError."""
    cfg = load_config(None)
    cfg['scatter']['model'] = 'unknown_model'
    with pytest.raises(ValueError, match="scatter.model"):
        validate_config(cfg)


def test_config_invalid_imaging_method_rejected():
    """Invalid imaging.method should raise ValueError."""
    cfg = load_config(None)
    cfg['imaging']['method'] = 'fft_only'
    with pytest.raises(ValueError, match="imaging.method"):
        validate_config(cfg)


def test_config_yaml_loading(tmp_path):
    """Config from YAML file should override defaults."""
    yaml_content = """
experiment:
  id: TEST-01
seed: 123
radar:
  fc_hz: 5000000000.0
"""
    yaml_file = tmp_path / "test_config.yaml"
    yaml_file.write_text(yaml_content)

    cfg = load_config(str(yaml_file))
    assert cfg['experiment']['id'] == 'TEST-01'
    assert cfg['seed'] == 123
    assert cfg['radar']['fc_hz'] == 5.0e9
    # Defaults should still be present
    assert cfg['platform']['altitude_m'] == 5000.0


def test_config_get_nested():
    """_get_nested should access nested dict values."""
    cfg = {'a': {'b': {'c': 42}}}
    assert _get_nested(cfg, 'a.b.c') == 42
    assert _get_nested(cfg, 'a.b.d', 'default') == 'default'
    assert _get_nested(cfg, 'x.y', None) is None
