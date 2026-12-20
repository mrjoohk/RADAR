"""Unified error hierarchy and warning log (if_list.md common conventions).

Every failure is signalled by an exception derived from :class:`RadarSimError`.
Recoverable anomalies are recorded with :meth:`RunLog.warn` and end up in
``metadata.json["warnings"]``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

WARNING_CODES = frozenset({
    "SCATTERERS_OUTSIDE_WINDOW",
    "TAYLOR_NBAR_LOW",
    "GPU_FALLBACK",
    "EMPTY_SCENE",
    "DB_FLOOR_APPLIED",
    "DELAY_MODEL_EXACT",
    "GRID_SURFACE_HEIGHT_MISMATCH",
    "WORKERS_CAPPED",
    # P1-2 (2026-12-07, Q-28)
    "DIELECTRIC_EXTRAPOLATED",
    "OH_KL_OUTSIDE_DATA",
    "OH_MV_OUTSIDE_DATA",
    "OH_LOW_INCIDENCE",
    # P1-1 (2026-12-10)
    "MESH_SKIPPED_STATEMENTS",
    "MESH_NORMAL_MISMATCH",
    "MESH_FACE_GRAZING",
    # P2-1 (2026-12-18, P21-D5)
    "APERTURE_TRUNCATED",
})


class RadarSimError(Exception):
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


class ConfigError(RadarSimError):
    def __init__(self, key: str | None, violated_rule: str, detail: str = "",
                 value: Any = None) -> None:
        self.value = value
        self.violated_rule = violated_rule
        super().__init__("config_error", key, f"[{violated_rule}] {detail}".strip())


class TrajectoryError(RadarSimError):
    def __init__(self, detail: str, t_s: float | None = None, code: str = "trajectory_error") -> None:
        self.t_s = t_s
        super().__init__(code, None, f"{detail} (t_s={t_s})" if t_s is not None else detail)


class SceneError(RadarSimError):
    def __init__(self, detail: str, target_id: str | None = None, code: str = "scene_error") -> None:
        self.target_id = target_id
        super().__init__(code, target_id, detail)


class SignalError(RadarSimError):
    def __init__(self, detail: str, pulse_index: int | None = None, code: str = "signal_error") -> None:
        self.pulse_index = pulse_index
        super().__init__(code, None, f"{detail} (pulse={pulse_index})" if pulse_index is not None else detail)


class ImagingError(RadarSimError):
    def __init__(self, detail: str, code: str = "imaging_error") -> None:
        super().__init__(code, None, detail)


class CalibrationError(RadarSimError):
    def __init__(self, detail: str, code: str = "calibration_error") -> None:
        super().__init__(code, None, detail)


class ProductError(RadarSimError):
    def __init__(self, detail: str, path: str | None = None, code: str = "product_error") -> None:
        self.path = path
        super().__init__(code, path, detail)


class EvaluationError(RadarSimError):
    def __init__(self, metric: str, detail: str = "", code: str = "evaluation_error") -> None:
        self.metric = metric
        super().__init__(code, metric, detail)


class BackendError(RadarSimError):
    def __init__(self, requested: str, detail: str = "", code: str = "backend_error") -> None:
        self.requested = requested
        super().__init__(code, requested, detail)


class RaytracingError(RadarSimError):
    """IF-10 (P1-1 2026-12-10)."""

    def __init__(self, detail: str, block_index: int | None = None, code: str = "raytracing_error") -> None:
        self.block_index = block_index
        self._plain = (detail, code)
        super().__init__(code, None, f"{detail} (block={block_index})" if block_index is not None else detail)

    def in_block(self, block_index: int) -> "RaytracingError":
        """The same error with the block it happened in (unchanged when a block is already named)."""
        return self if self.block_index is not None else RaytracingError(self._plain[0], block_index, self._plain[1])


class TruthMapError(RadarSimError):
    """IF-12 (P1-4 2026-12-14): internal invariant of the truth maps."""

    def __init__(self, map: str, detail: str, code: str = "truth_map_error") -> None:  # noqa: A002
        self.map = map
        super().__init__(code, None, f"{map}: {detail}")


@dataclass
class RunLog:
    """Collects (code, detail) warnings in emission order."""

    entries: list[tuple[str, str]] = field(default_factory=list)

    def warn(self, code: str, detail: str) -> None:
        if code not in WARNING_CODES:
            raise RadarSimError("unknown_warning_code", code, detail)
        self.entries.append((code, detail))

    def has(self, code: str) -> bool:
        return any(c == code for c, _ in self.entries)

    def extend(self, items) -> None:
        for code, detail in items:
            self.warn(code, detail)
