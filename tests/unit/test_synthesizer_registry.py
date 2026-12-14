"""UF-04-02 resolve_raw_synthesizer (plug-in registry, swap boundary)."""
import importlib.util
import sys

import numpy as np
import pytest

from radarsim.config import validate_config
from radarsim.errors import ConfigError, RadarSimError
from radarsim.scenarios import geom0_config
from radarsim.signal.registry import (ParamSpec, RawSynthesizer, check_synthesis_params, register_raw_synthesizer,
                                      registered_methods, resolve_raw_synthesizer, unregister_raw_synthesizer)
from radarsim.types import BackendHandle

CPU = BackendHandle("cpu", np)


def test_resolve_known_methods():
    assert {"direct", "impulse_fft"} <= set(registered_methods())
    d, pd = resolve_raw_synthesizer("direct", {}, CPU)
    assert d.name == "direct" and pd == {"os_factor": 16} and "cpu" in d.supported_backends
    i, pi = resolve_raw_synthesizer("impulse_fft", {"taps": 48}, CPU)
    assert i.name == "impulse_fft" and pi["taps"] == 48 and pi["engine"] == "builtin" and pi["oversample"] == 2
    assert d.declared_assumptions and i.declared_assumptions and d.version and i.version


def test_resolve_rejects_unknown_method_and_params():
    with pytest.raises(ConfigError) as ei:
        resolve_raw_synthesizer("nope", {}, CPU)
    assert (ei.value.key, ei.value.violated_rule) == ("synthesis.method", "unknown_synthesis_method")
    with pytest.raises(ConfigError) as ei:
        resolve_raw_synthesizer("direct", {"os_factor": 16, "colour": 3}, CPU)
    assert (ei.value.key, ei.value.violated_rule) == ("synthesis.params.colour", "unknown_key")
    with pytest.raises(ConfigError) as ei:
        resolve_raw_synthesizer("direct", {}, BackendHandle("gpu", None))
    assert ei.value.violated_rule == "backend_not_supported"
    cfg = geom0_config("X", method="direct", extra={"run": {"backend": "gpu"}})
    with pytest.raises(ConfigError) as ei:
        validate_config(cfg)
    assert (ei.value.key, ei.value.violated_rule) == ("synthesis.method", "backend_not_supported")


def test_duplicate_registration_rejected():
    class Impostor(RawSynthesizer):
        name = "direct"
    with pytest.raises(RadarSimError) as ei:
        register_raw_synthesizer(Impostor)
    assert ei.value.code == "duplicate_synthesizer"


def test_builtin_params_schema_units_and_ranges():
    d, _ = resolve_raw_synthesizer("direct", {}, CPU)
    i, _ = resolve_raw_synthesizer("impulse_fft", {}, CPU)
    for s in (d, i):
        assert all(spec.unit for spec in s.params_schema.values())
    assert d.params_schema["os_factor"].lo == 16 and d.params_schema["os_factor"].default == 16
    p = i.params_schema
    assert (p["taps"].lo, p["taps"].hi, p["taps"].default) == (8, 128, 12)
    assert (p["oversample"].lo, p["oversample"].hi, p["oversample"].default) == (2, 8, 2)
    assert p["kaiser_beta"].default == 10.0 and p["nufft_tol"].default == 1e-9
    assert (p["taylor_order"].lo, p["taylor_order"].hi, p["taylor_order"].default) == (0, 2, 1)
    assert (p["nufft_tol"].lo, p["nufft_tol"].hi) == (1e-14, 1e-6)
    assert p["max_intrapulse_phase_rad"].unit == "rad" and p["engine"].choices == ("builtin", "finufft")
    for bad in ({"taps": 4}, {"oversample": 16}, {"nufft_tol": 1e-3}):
        with pytest.raises(ConfigError) as ei:
            check_synthesis_params(i, bad)
        assert ei.value.violated_rule == "out_of_range" and ei.value.key.startswith("synthesis.params.")
    with pytest.raises(ConfigError) as ei:
        check_synthesis_params(d, {"os_factor": 8})
    assert ei.value.violated_rule == "out_of_range"

    class Unitless(RawSynthesizer):
        name = "test_unitless"
        params_schema = {"k": ParamSpec("float", "", 1.0)}
    register_raw_synthesizer(Unitless)
    try:
        with pytest.raises(ConfigError) as ei:
            resolve_raw_synthesizer("test_unitless", {}, CPU)
        assert ei.value.violated_rule == "unit_missing"
    finally:
        unregister_raw_synthesizer("test_unitless")


def test_finufft_engine_unavailable_rejected(monkeypatch):
    """Given finufft cannot be imported (simulated with a None entry in sys.modules, so the path is exercised whether
    or not the library is installed), When the finufft engine is requested, Then ConfigError engine_unavailable."""
    installed = importlib.util.find_spec("finufft") is not None
    monkeypatch.setitem(sys.modules, "finufft", None)
    with pytest.raises(ConfigError) as ei:
        resolve_raw_synthesizer("impulse_fft", {"engine": "finufft"}, CPU)
    assert (ei.value.key, ei.value.violated_rule) == ("synthesis.params.engine", "engine_unavailable")
    cfg = geom0_config("X", extra={"synthesis": {"params": {"engine": "finufft"}}})
    with pytest.raises(ConfigError) as ei:
        validate_config(cfg)
    assert ei.value.violated_rule == "engine_unavailable"
    monkeypatch.delitem(sys.modules, "finufft")
    assert (importlib.util.find_spec("finufft") is not None) == installed  # nothing was installed as a side effect


def test_capabilities_default_empty_and_builtin_declared():
    """P1-1 (UF-04-02): a method declares no capability by default; the built-in methods honour the illumination."""
    from radarsim.signal.registry import RawSynthesizer, lookup_synthesizer
    assert RawSynthesizer.capabilities == frozenset()
    for m in ("direct", "impulse_fft"):
        assert "illumination" in lookup_synthesizer(m).capabilities
