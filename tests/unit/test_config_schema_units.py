"""UF-01-07 audit_config_usage (REQ-025 static traceability)."""
from pathlib import Path

from radarsim.config import DEFAULT_SCHEMA, ConfigSchema, KeySpec, audit_config_usage

SRC = Path(__file__).resolve().parents[2] / "src" / "radarsim"


def _schema_with(*extra):
    keys = dict(DEFAULT_SCHEMA.keys)
    for s in extra:
        keys[s.key] = s
    return ConfigSchema(keys)


def test_audit_detects_dead_key():
    rep = audit_config_usage(_schema_with(KeySpec("radar.never_read_hz", "float", "Hz", 1.0)), SRC)
    assert "radar.never_read_hz" in rep["dead_keys_list"]
    # REQ-025 acceptance on the real source tree: no key is defined without being read
    real = audit_config_usage(DEFAULT_SCHEMA, SRC)
    assert real["summary"]["dead_keys"] == 0, real["dead_keys_list"]
    assert real["keys"]["radar.f_c_hz"]["read_at"], "reads are located"


def test_audit_detects_unitless_key():
    rep = audit_config_usage(_schema_with(KeySpec("radar.mystery_gain", "float", "", 1.0)), SRC)
    assert rep["unitless_truth_keys_list"] == ["radar.mystery_gain"]
    assert audit_config_usage(DEFAULT_SCHEMA, SRC)["summary"]["unitless_truth_keys"] == 0


def test_audit_reports_dynamic_access(tmp_path):
    (tmp_path / "mod.py").write_text('def f(vc, b):\n    return vc[f"radar.{b}"], vc["radar.f_c_hz"]\n',
                                     encoding="utf-8")
    (tmp_path / "broken.py").write_text("def (:\n", encoding="utf-8")
    rep = audit_config_usage(DEFAULT_SCHEMA, tmp_path)
    assert rep["dynamic_access"] == ["mod.py:2"]
    assert rep["summary"]["parse_errors"] == 1
    assert rep["keys"]["radar.f_c_hz"]["read_at"] == ["mod.py:2"]
    empty = audit_config_usage(DEFAULT_SCHEMA, tmp_path / "nothing_here")
    assert empty["summary"]["dead_keys"] == len(DEFAULT_SCHEMA.keys)
