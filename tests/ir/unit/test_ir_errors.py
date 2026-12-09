"""irsim error hierarchy, radarsim error translation and warning log (if_list.md 공통 규약, D-IR7)."""
from __future__ import annotations

import pytest

from radarsim import errors as rs

from irsim import errors as ir


def test_translation_keeps_key_rule_code_and_fields():
    cfg = ir.translate_radarsim_error(rs.ConfigError("platform.speed_mps", "out_of_range", "speed=20", 20.0))
    assert isinstance(cfg, ir.ConfigError)
    assert (cfg.key, cfg.violated_rule, cfg.value) == ("platform.speed_mps", "out_of_range", 20.0)
    assert cfg.detail == "[out_of_range] speed=20"
    geo = ir.translate_radarsim_error(rs.TrajectoryError("gap", 1.5))
    assert isinstance(geo, ir.GeometryError) and geo.t_s == 1.5 and geo.code == "trajectory_error"
    assert geo.detail == "gap (t_s=1.5)"
    be = ir.translate_radarsim_error(rs.BackendError("gpu", "no device", code="gpu_unavailable"))
    assert isinstance(be, ir.BackendError) and be.requested == "gpu" and be.code == "gpu_unavailable"
    pe = ir.translate_radarsim_error(rs.ProductError("exists", path="/x", code="output_exists"))
    assert isinstance(pe, ir.ProductError) and pe.path == "/x" and pe.code == "output_exists"
    other = ir.translate_radarsim_error(rs.RadarSimError("nested_trace", None, "active"))
    assert type(other) is ir.IrSimError and other.code == "nested_trace"
    for cls in (rs.ConfigError, rs.TrajectoryError, rs.BackendError, rs.ProductError):
        assert not issubclass(ir.IrSimError, cls)                  # separate hierarchies


def test_subtypes_and_fields():
    cases = [
        (ir.SceneError("mesh_unreadable", "no file", object_id="box"), "box"),
        (ir.RenderError("unknown_engine", "x"), None),
        (ir.ThermalError("diverged", "x", facet_index=3), None),
        (ir.RadiometryError("bad_temperature"), None),
        (ir.SensorError("bad_gain"), None),
        (ir.EvaluationError("netd", "product_integrity", "hash"), "netd"),
    ]
    for err, key in cases:
        assert isinstance(err, ir.IrSimError) and err.key == key and err.code in str(err)
    assert ir.ThermalError("d", facet_index=3).facet_index == 3
    assert ir.EvaluationError("mtf", "skipped").metric == "mtf"


def test_run_log_accepts_only_known_codes():
    log = ir.IrRunLog()
    log.warn("EMPTY_SCENE", "no objects")
    log.warn("GPU_FALLBACK", "cpu")
    assert log.codes() == ["EMPTY_SCENE", "GPU_FALLBACK"]
    with pytest.raises(ir.IrSimError) as ei:
        log.warn("TAYLOR_NBAR_LOW", "radarsim code")
    assert ei.value.code == "unknown_warning_code"
