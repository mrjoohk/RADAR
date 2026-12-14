"""UF-04-02 resolve_raw_synthesizer: RawSynthesizer plug-in registry (swap boundary for D-1).

A synthesis method is a class with ``name``, ``version``, ``params_schema``,
``declared_assumptions``, ``supported_backends`` and ``synthesize(request, out) -> SynthesisReport``.
Register with ``@register_raw_synthesizer``. Invariants are checked by IF-04 (UF-04-12) and by
the conformance test (UF-04-16).
"""
from __future__ import annotations

import importlib
import math
from dataclasses import dataclass
from typing import Any

from ..errors import ConfigError, RadarSimError


@dataclass(frozen=True)
class ParamSpec:
    type: str            # int | float | enum
    unit: str
    default: Any
    lo: float | None = None
    hi: float | None = None
    choices: tuple = ()


class RawSynthesizer:
    """Protocol base. Subclasses must not draw random numbers and must write only ``out``."""

    name: str = ""
    version: str = "0"
    params_schema: dict = {}
    declared_assumptions: tuple = ()
    supported_backends: frozenset = frozenset({"cpu"})
    # optional features the method honours: "illumination" = Scatterers.illumination (IF-10, P1-1). A method that does
    # not declare it is refused for a scene that needs it instead of ignoring the shadow (UF-04-12).
    capabilities: frozenset = frozenset()

    def synthesize(self, request, out):  # pragma: no cover - interface
        raise NotImplementedError


_REGISTRY: dict[str, type] = {}
_BUILTINS = ("radarsim.signal.synth_direct", "radarsim.signal.synth_impulse_fft")
_loaded = False


def register_raw_synthesizer(cls: type) -> type:
    name = getattr(cls, "name", "")
    if not name:
        raise RadarSimError("invalid_synthesizer", None, "synthesizer class needs a name")
    if name in _REGISTRY and _REGISTRY[name] is not cls:
        raise RadarSimError("duplicate_synthesizer", name, f"method {name!r} already registered")
    _REGISTRY[name] = cls
    return cls


def unregister_raw_synthesizer(name: str) -> None:
    _REGISTRY.pop(name, None)


def _ensure_builtins() -> None:
    global _loaded
    if not _loaded:
        _loaded = True
        for mod in _BUILTINS:
            importlib.import_module(mod)


def registered_methods() -> list[str]:
    _ensure_builtins()
    return sorted(_REGISTRY)


def lookup_synthesizer(method: str) -> RawSynthesizer:
    _ensure_builtins()
    cls = _REGISTRY.get(method)
    if cls is None:
        raise ConfigError("synthesis.method", "unknown_synthesis_method",
                          f"{method!r} not in {sorted(_REGISTRY)}", method)
    return cls()


def check_synthesis_params(synth: RawSynthesizer, params: dict) -> dict:
    """Apply params_schema: unknown keys rejected, defaults filled, unit and range checked."""
    params = dict(params or {})
    for k in params:
        if k not in synth.params_schema:
            raise ConfigError(f"synthesis.params.{k}", "unknown_key", f"method {synth.name}", params[k])
    out = {}
    for k, spec in synth.params_schema.items():
        key = f"synthesis.params.{k}"
        if not spec.unit:
            raise ConfigError(key, "unit_missing", f"method {synth.name} declares no unit")
        v = params.get(k, spec.default)
        if spec.type == "int":
            if not isinstance(v, int) or isinstance(v, bool):
                raise ConfigError(key, "type_mismatch", "expected int", v)
        elif spec.type == "float":
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise ConfigError(key, "type_mismatch", "expected number", v)
            v = float(v)
            if not math.isfinite(v):
                raise ConfigError(key, "non_finite", str(v), v)
        elif spec.type == "enum":
            if v not in spec.choices:
                raise ConfigError(key, "invalid_choice", f"{v!r} not in {spec.choices}", v)
        if spec.lo is not None and v < spec.lo:
            raise ConfigError(key, "out_of_range", f"{v} < {spec.lo}", v)
        if spec.hi is not None and v > spec.hi:
            raise ConfigError(key, "out_of_range", f"{v} > {spec.hi}", v)
        out[k] = v
    return out


def check_engine_available(params: dict, backend_kind: str) -> None:
    if params.get("engine") == "finufft":
        mod = "cufinufft" if backend_kind == "gpu" else "finufft"
        try:
            importlib.import_module(mod)
        except Exception as exc:  # ImportError or a broken install
            raise ConfigError("synthesis.params.engine", "engine_unavailable",
                              f"{mod} cannot be imported ({exc.__class__.__name__}); not installed automatically",
                              "finufft") from exc


def resolve_raw_synthesizer(method: str, params: dict, backend) -> tuple[RawSynthesizer, dict]:
    """UF-04-02: (synthesizer, params_checked) for a backend handle."""
    synth = lookup_synthesizer(method)
    kind = getattr(backend, "kind", backend)
    if kind not in synth.supported_backends:
        raise ConfigError("synthesis.method", "backend_not_supported",
                          f"{method} supports {sorted(synth.supported_backends)}, requested {kind}", kind)
    checked = check_synthesis_params(synth, params)
    check_engine_available(checked, kind)
    return synth, checked
