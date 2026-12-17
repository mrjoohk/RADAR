"""irsim error hierarchy and warning log (rd/ir/if_list.md 공통 규약, D-IR7).

Every failure is an :class:`IrSimError`. Exceptions raised by reused radarsim
functions are translated at the IF boundary with :func:`translate_radarsim_error`;
the original exception stays as ``__cause__``. radarsim's own error types and
WARNING_CODES are not shared or modified.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from radarsim import errors as _rs

WARNING_CODES = frozenset({
    "DEGENERATE_FACES_REMOVED",
    "EMPTY_SCENE",
    "ATMOSPHERE_ALTITUDE_MISMATCH",
    "SUPERSAMPLING_LOW",
    "PIXELS_SATURATED",
    "GPU_FALLBACK",
    "EMISSIVITY_ANGLE_CLAMPED",
    "SKY_LW_ESTIMATED",
    "THERMAL_NOT_CONVERGED",
    "THERMAL_DEPTH_SHALLOW",
    "FACES_SEEN_FROM_BEHIND",
    "UNVALIDATED_MATERIAL",
    "MATERIAL_FROM_ALIAS",
    "MAPPING_MODEL_CHANGED",
    "UNMAPPED_PARTS_DEFAULTED",
    "DOUBLE_SIDED_SOLVED",
    "BACK_FACES_THROUGH_GLASS",
    "GLASS_LAYERS_TRUNCATED",
    "MAPPED_GLASS_OPAQUE",
    "ENCLOSURE_OPEN_ABOVE_GROUND",
    "ENCLOSURE_NO_SURFACES",
})


class IrSimError(Exception):
    """Base error. ``code`` is a stable machine-readable identifier."""

    def __init__(self, code: str, key: str | None = None, detail: str = "") -> None:
        self.code = code
        self.key = key
        self.detail = detail
        super().__init__(self._message())

    def _message(self) -> str:
        parts = [self.code]
        if self.key is not None:
            parts.append(f"key={self.key}")
        if self.detail:
            parts.append(self.detail)
        return ": ".join(parts)


class ConfigError(IrSimError):
    def __init__(self, key: str | None, violated_rule: str, detail: str = "",
                 value: Any = None) -> None:
        self.violated_rule = violated_rule
        self.value = value
        super().__init__("config_error", key, f"[{violated_rule}] {detail}".strip())


class SceneError(IrSimError):
    def __init__(self, code: str, detail: str = "", object_id: str | None = None) -> None:
        self.object_id = object_id
        super().__init__(code, object_id, detail)


class GeometryError(IrSimError):
    def __init__(self, code: str, detail: str = "", t_s: float | None = None) -> None:
        self.t_s = t_s
        super().__init__(code, None, f"{detail} (t_s={t_s})" if t_s is not None else detail)


class RenderError(IrSimError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code, None, detail)


class ThermalError(IrSimError):
    def __init__(self, code: str, detail: str = "", facet_index: int | None = None) -> None:
        self.facet_index = facet_index
        super().__init__(code, None, detail)


class RadiometryError(IrSimError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code, None, detail)


class SensorError(IrSimError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code, None, detail)


class ProductError(IrSimError):
    def __init__(self, code: str, detail: str = "", path: str | None = None) -> None:
        self.path = path
        super().__init__(code, path, detail)


class EvaluationError(IrSimError):
    def __init__(self, metric: str, code: str, detail: str = "") -> None:
        self.metric = metric
        super().__init__(code, metric, detail)


class BackendError(IrSimError):
    def __init__(self, requested: str, code: str = "backend_error", detail: str = "") -> None:
        self.requested = requested
        super().__init__(code, requested, detail)


def _strip_rule(detail: str, rule: str) -> str:
    prefix = f"[{rule}]"
    return detail[len(prefix):].strip() if detail.startswith(prefix) else detail


def translate_radarsim_error(exc: _rs.RadarSimError) -> IrSimError:
    """Map a radarsim error to the irsim type (if_list.md 공통 규약 오류 대응).

    Callers ``raise translate_radarsim_error(e) from e`` so the original stays as __cause__.
    """
    if isinstance(exc, _rs.ConfigError):
        return ConfigError(exc.key, exc.violated_rule, _strip_rule(exc.detail, exc.violated_rule),
                           exc.value)
    if isinstance(exc, _rs.TrajectoryError):
        suffix = f" (t_s={exc.t_s})"
        detail = exc.detail[:-len(suffix)] if exc.t_s is not None and exc.detail.endswith(suffix) else exc.detail
        return GeometryError(exc.code, detail, exc.t_s)
    if isinstance(exc, _rs.BackendError):
        return BackendError(exc.requested, exc.code, exc.detail)
    if isinstance(exc, _rs.ProductError):
        return ProductError(exc.code, exc.detail, exc.path)
    return IrSimError(exc.code, exc.key, exc.detail)


@dataclass
class IrRunLog:
    """Collects (code, detail) warnings in emission order."""

    entries: list[tuple[str, str]] = field(default_factory=list)

    def warn(self, code: str, detail: str) -> None:
        if code not in WARNING_CODES:
            raise IrSimError("unknown_warning_code", code, detail)
        self.entries.append((code, detail))

    def codes(self) -> list[str]:
        return [c for c, _ in self.entries]
