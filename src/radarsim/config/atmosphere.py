"""IF-01 P2-2 (2026-12-21): scene.atmosphere normalisation (UF-01-02) and the P2-2 key rules (UF-01-14).

Absent P2-2 keys leave every function here unused, so P2-1 configs keep their normalized values and config_hash.
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import ConfigError
from ..types import ConfigValue

KEY = "scene.atmosphere"
COMP = "processing.atmosphere_compensation"
SUB = {"refractivity": {"surface_n": (0.0, 500.0, False), "scale_height_m": (1000.0, 20000.0, False)},
       "gases": {"rho0_gm3": (0.0, 30.0, False)},
       "rain": {"rate_mm_h": (0.0, 150.0, True), "height_m": (0.0, 8000.0, True)}}
DEFAULTS = {"refractivity": {"surface_n": 315.0, "scale_height_m": 7350.0}, "gases": {"rho0_gm3": 7.5}}
MAX_HEIGHT_M = 100_000.0


def _num(v, key: str) -> float:
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, float, np.integer, np.floating)):
        raise ConfigError(key, "type_mismatch", f"expected number, got {type(v).__name__}", v)
    f = float(v)
    if not math.isfinite(f):
        raise ConfigError(key, "non_finite", str(v), v)
    return f


def normalize_atmosphere(atm) -> dict:
    """UF-01-02: sub-block fields, ranges (P2-2 boundary table), defaults written for given sub-blocks; the two rain
    keys are required. A block without any sub-block is missing_required (UF-01-14 (2), checked here so the
    empty block never reaches the model)."""
    if not isinstance(atm, dict):
        raise ConfigError(KEY, "type_mismatch", "expected mapping", atm)
    for k in atm:
        if k not in SUB:
            raise ConfigError(f"{KEY}.{k}", "unknown_key", "", atm[k])
    if not atm:
        raise ConfigError(KEY, "missing_required", "scene.atmosphere needs refractivity, gases or rain")
    out = {}
    for name, fields in SUB.items():
        if name not in atm:
            continue
        blk = atm[name]
        where = f"{KEY}.{name}"
        if blk is None:
            blk = {}
        if not isinstance(blk, dict):
            raise ConfigError(where, "type_mismatch", "expected mapping", blk)
        for k in blk:
            if k not in fields:
                raise ConfigError(f"{where}.{k}", "unknown_key", "", blk[k])
        vals = {}
        for k, (lo, hi, lo_open) in fields.items():
            if k not in blk:
                if name == "rain":
                    raise ConfigError(f"{where}.{k}", "missing_required", "rain needs rate_mm_h and height_m")
                vals[k] = DEFAULTS[name][k]
                continue
            v = _num(blk[k], f"{where}.{k}")
            if v < lo or v > hi or (lo_open and v == lo):
                raise ConfigError(f"{where}.{k}", "out_of_range",
                                  f"{v} not in {'(' if lo_open else '['}{lo}, {hi}]", v)
            vals[k] = v
        out[name] = vals
    return out


def has_atmosphere(values) -> bool:
    cv = values.get(KEY)
    return cv is not None and cv.value is not None


def compensation(values) -> bool:
    cv = values.get(COMP)
    return bool(cv.value) if cv is not None and cv.value is not None else False


def fill_compensation_default(out: dict) -> None:
    """processing.atmosphere_compensation defaults to true only when scene.atmosphere is given."""
    if has_atmosphere(out) and (COMP not in out or out[COMP].value is None):
        out[COMP] = ConfigValue(True, "1", True)


def check_atmosphere_rules(values) -> None:
    """UF-01-14 (1), (3): compensation key without scene.atmosphere, rain without radar.polarization. The height
    limit (4) is checked by check_heights once the trajectory and scene bounds are known."""
    comp = values.get(COMP)
    if not has_atmosphere(values):
        if comp is not None and comp.value is not None and not comp.defaulted:
            raise ConfigError(COMP, "conflicting_fields", "processing.atmosphere_compensation needs scene.atmosphere",
                              comp.value)
        return
    if "rain" in values[KEY].value:
        pol = values.get("radar.polarization")
        if pol is None or pol.value is None:
            raise ConfigError("radar.polarization", "missing_required",
                              "rain attenuation differs between H and V; set radar.polarization (P22-D6)")


def check_heights(model, antenna_m: np.ndarray, scene_points_m: np.ndarray) -> None:
    """UF-01-14 (4): antenna and scene-bound heights <= 100 km (P.835 reference atmosphere)."""
    from ..atmosphere import point_heights
    for what, pts in (("antenna", antenna_m), ("scene bound", scene_points_m)):
        p = np.asarray(pts, dtype=np.float64).reshape(-1, 3)
        if p.shape[0] == 0:
            continue
        h, _ = point_heights(p, model)
        if float(np.max(h)) > MAX_HEIGHT_M:
            raise ConfigError(KEY, "out_of_range", f"{what} height {float(np.max(h)):.1f} m above 100 km",
                              float(np.max(h)))
