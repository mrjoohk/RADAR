"""IF-01 — scenario config validation and derived quantities.

UF-01-01 load_ir_config_source      UF-01-02 normalize_ir_config
UF-01-03 check_ir_key_rules         UF-01-04 build_spectral_grid
UF-01-05 derive_view_quantities     UF-01-06 compute_ir_config_hash
UF-01-07 validate_ir_config
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from radarsim import errors as _rs
from radarsim.config.validate import load_config_source
from radarsim.products.metadata import sha256_file
from radarsim.trace import traced
from radarsim.types import StateVectors

from ..constants import BANDS, MAX_SAMPLE_GRID, MAX_SAMPLE_SIDE, MAX_VIEW_ZENITH_DEG
from ..errors import ConfigError, translate_radarsim_error
from ..geometry.camera import (camera_pose, frame_times, pixel_rays, platform_positions,
                               select_up_reference, view_directions)
from ..types import (AIR_OFFSET_MAX_K, IrConfigValue, IrDerived, SpectralGrid, ValidatedIrConfig, encode_air,
                     frozen_mapping, parse_air, ro)
from .presets import ALTERNATIVES, SENSSET
from .schema import (DEFAULT_SCHEMA, DETECTOR_BOLO_KEYS, DETECTOR_PHOTON_KEYS, OBJECT_PATH_FIELDS,
                     OPTIONAL, PATH_KEYS, REQUIRED, SUFFIX_UNITS, IrConfigSchema, K, MapOf, ObjList,
                     Section)

_T_MIN = datetime(1950, 1, 1, tzinfo=timezone.utc)
_T_END = datetime(2051, 1, 1, tzinfo=timezone.utc)
_SUFFIXES = sorted(SUFFIX_UNITS, key=len, reverse=True)
_SUFFIX_EXTRA = {"_per_k": ("DN/K", 1.0)}


# ------------------------------------------------------------------ UF-01-01
@traced("irsim.config.load_ir_config_source")
def load_ir_config_source(config: dict | Path | str) -> dict:
    """Parse a dict or YAML/JSON file into an independent dict (radarsim loader reused)."""
    try:
        return load_config_source(config)
    except _rs.RadarSimError as exc:
        raise translate_radarsim_error(exc) from exc


# ------------------------------------------------------------------ helpers
def _unit_of(name: str) -> tuple[str, float | None]:
    for suf, spec in _SUFFIX_EXTRA.items():
        if name.endswith(suf):
            return spec
    for suf in _SUFFIXES:
        if name.endswith(suf):
            return SUFFIX_UNITS[suf]
    return "", 1.0


def _convert(name: str, v: float) -> float:
    unit, factor = _unit_of(name)
    if factor is None:              # _deg
        return math.radians(v)
    return v * factor


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_range(spec: K, key: str, v: float) -> None:
    if spec.lo is not None and (v < spec.lo or (spec.lo_open and v == spec.lo)):
        raise ConfigError(key, "out_of_range", f"{v} below {'(' if spec.lo_open else '['}{spec.lo}", v)
    if spec.hi is not None and (v > spec.hi or (spec.hi_open and v == spec.hi)):
        raise ConfigError(key, "out_of_range", f"{v} above {spec.hi}{')' if spec.hi_open else ']'}", v)


def _num(key: str, v, spec: K | None = None) -> float:
    if not _is_num(v):
        raise ConfigError(key, "type_mismatch", f"expected a number, got {type(v).__name__}", v)
    f = float(v)
    if not math.isfinite(f):
        raise ConfigError(key, "non_finite", str(v), v)
    if spec is not None:
        _check_range(spec, key, f)
    return f


def parse_utc(key: str, v) -> datetime:
    """ISO 8601 with 'Z' or '+00:00' only (UF-01-02)."""
    if not isinstance(v, str):
        raise ConfigError(key, "type_mismatch", f"expected an ISO 8601 string, got {type(v).__name__}", v)
    s = v.strip()
    if not (s.endswith("Z") or s.endswith("+00:00")):
        raise ConfigError(key, "parse_error", f"{v!r}: time zone must be 'Z' or '+00:00'", v)
    try:
        t = datetime.fromisoformat(s[:-1] + "+00:00" if s.endswith("Z") else s)
    except ValueError as exc:
        raise ConfigError(key, "parse_error", f"{v!r}: {exc}", v) from exc
    t = t.astimezone(timezone.utc)
    if not (_T_MIN <= t < _T_END):
        raise ConfigError(key, "out_of_range", f"{v} outside 1950-01-01 .. 2050-12-31", v)
    return t


def _table(key: str, name: str, v) -> dict:
    if not isinstance(v, Mapping):
        raise ConfigError(key, "type_mismatch", "expected {lambda_um: [...], value: [...]}", v)
    extra = set(v) - {"lambda_um", "value"}
    if extra:
        raise ConfigError(f"{key}.{sorted(extra)[0]}", "unknown_key", "table keys are lambda_um, value")
    for sub in ("lambda_um", "value"):
        if sub not in v:
            raise ConfigError(f"{key}.{sub}", "missing_required", "")
    lam, val = v["lambda_um"], v["value"]
    if not (isinstance(lam, (list, tuple)) and isinstance(val, (list, tuple))) or len(lam) != len(val) \
            or len(lam) < 2:
        raise ConfigError(key, "type_mismatch", "lambda_um and value must be lists of equal length ≥ 2")
    lam_f = [_num(f"{key}.lambda_um", x) for x in lam]
    val_f = [_num(f"{key}.value", x) for x in val]
    _, vf = _unit_of(name)
    vf = 1.0 if vf is None else vf
    return {"lambda_m": tuple(x * 1e-6 for x in lam_f), "value": tuple(x * vf for x in val_f)}


def _leaf(spec: K, key: str, name: str, v) -> Any:
    t = spec.type
    if t == "float":
        return _convert(name, _num(key, v, spec))
    if t == "temp":                                   # REQ-027: a number or "air[+-N]"
        off = parse_air(v)
        if off is None:
            if isinstance(v, str):
                raise ConfigError(key, "type_mismatch", f"{v!r}: expected kelvin or 'air', 'air+N', 'air-N'", v)
            return _convert(name, _num(key, v, spec))
        if abs(off) > AIR_OFFSET_MAX_K:
            raise ConfigError(key, "out_of_range", f"air offset {off:+g} K beyond ±{AIR_OFFSET_MAX_K:g} K", v)
        return encode_air(off)
    if t == "int":
        if not (isinstance(v, int) and not isinstance(v, bool)):
            raise ConfigError(key, "type_mismatch", f"expected an integer, got {type(v).__name__}", v)
        _check_range(spec, key, v)
        if spec.odd and v % 2 == 0:
            raise ConfigError(key, "out_of_range", f"{v} must be odd", v)
        return int(v)
    if t == "bool":
        if not isinstance(v, bool):
            raise ConfigError(key, "type_mismatch", f"expected a bool, got {type(v).__name__}", v)
        return v
    if t == "str":
        if not isinstance(v, str):
            raise ConfigError(key, "type_mismatch", f"expected a string, got {type(v).__name__}", v)
        return v
    if t == "choice":
        if not isinstance(v, str):
            raise ConfigError(key, "type_mismatch", f"expected a string, got {type(v).__name__}", v)
        if v not in spec.choices:
            raise ConfigError(key, "invalid_choice", f"{v!r} not in {list(spec.choices)}", v)
        return v
    if t == "vec":
        if not isinstance(v, (list, tuple)) or len(v) != spec.length:
            raise ConfigError(key, "type_mismatch", f"expected a list of {spec.length} numbers", v)
        return tuple(_convert(name, _num(key, x)) for x in v)
    if t == "strlist":
        if not isinstance(v, (list, tuple)) or not all(isinstance(x, str) for x in v):
            raise ConfigError(key, "type_mismatch", "expected a list of strings", v)
        return tuple(v)
    if t == "time":
        return parse_utc(key, v)
    if t == "timelist":
        if not isinstance(v, (list, tuple)) or not (1 <= len(v) <= 10000):
            raise ConfigError(key, "type_mismatch", "expected a list of 1..10000 ISO 8601 strings", v)
        return tuple(parse_utc(key, x) for x in v)
    if t == "table":
        return _table(key, name, v)
    if t == "float_or_table":
        if isinstance(v, Mapping):
            tab = _table(key, name, v)
            lo_conv = spec.lo * 1e-3 if spec.lo is not None else None
            if lo_conv is not None and min(tab["value"]) < lo_conv:
                raise ConfigError(key, "out_of_range", "negative table value")
            return tab
        return _convert(name, _num(key, v, spec))
    if t == "subset":
        if not isinstance(v, (list, tuple)) or not all(isinstance(x, str) for x in v):
            raise ConfigError(key, "type_mismatch", "expected a list of strings", v)
        bad = [x for x in v if x not in spec.choices]
        if bad:
            raise ConfigError(key, "invalid_choice", f"{bad[0]!r} not in {list(spec.choices)}", bad[0])
        return tuple(v)
    if t == "mapping":
        if not isinstance(v, Mapping):
            raise ConfigError(key, "type_mismatch", "expected a mapping", v)
        return copy.deepcopy(dict(v))
    if t == "polygon":
        if not isinstance(v, (list, tuple)) or not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in v):
            raise ConfigError(key, "type_mismatch", "expected [[x, y], ...]", v)
        if len(v) < 3:
            raise ConfigError(key, "out_of_range", f"polygon needs ≥ 3 vertices, got {len(v)}", len(v))
        return tuple((_num(key, p[0]), _num(key, p[1])) for p in v)
    raise ConfigError(key, "schema_error", f"unknown type {t}")


def _item(fields: dict, obj, where: str) -> dict:
    if not isinstance(obj, Mapping):
        raise ConfigError(where, "type_mismatch", f"expected a mapping, got {type(obj).__name__}")
    for name in obj:
        if name not in fields:
            raise ConfigError(f"{where}.{name}", "unknown_key", "")
    out = {}
    for name, spec in fields.items():
        key = f"{where}.{name}"
        if isinstance(spec, MapOf):
            if name not in obj:
                if spec.default is REQUIRED:
                    raise ConfigError(key, "missing_required", "")
                continue
            m = obj[name]
            if not isinstance(m, Mapping) or not m:
                raise ConfigError(key, "type_mismatch", "expected a non-empty mapping")
            out[name] = {str(k): _item(spec.item, x, f"{key}.{k}") for k, x in m.items()}
        elif name in obj:
            out[name] = _leaf(spec, key, name, obj[name])
        elif spec.default is REQUIRED:
            raise ConfigError(key, "missing_required", "")
        elif spec.default is not OPTIONAL:
            out[name] = _leaf(spec, key, name, _plain(spec.default))
    return out


def _plain(v):
    return list(v) if isinstance(v, tuple) else v


def _walk(fields: dict, raw: Mapping, prefix: str, out: dict, preset_keys: dict) -> None:
    for name in raw:
        if name not in fields:
            raise ConfigError(f"{prefix}{name}", "unknown_key", "")
    for name, spec in fields.items():
        key = f"{prefix}{name}"
        if isinstance(spec, Section):
            sub = raw.get(name)
            if sub is None:
                if spec.conditional:
                    continue
                sub = {}
            if not isinstance(sub, Mapping):
                raise ConfigError(key, "type_mismatch", f"expected a mapping, got {type(sub).__name__}")
            _walk(spec.fields, sub, key + ".", out, preset_keys)
        elif isinstance(spec, ObjList):
            if name in raw:
                lst = raw[name]
                if not isinstance(lst, (list, tuple)):
                    raise ConfigError(key, "type_mismatch", "expected a list")
                items = tuple(_item(spec.item, x, f"{key}[{i}]") for i, x in enumerate(lst))
                out[key] = IrConfigValue(items, "", False, None)
            elif spec.default is REQUIRED:
                raise ConfigError(key, "missing_required", "")
            else:
                out[key] = IrConfigValue(tuple(spec.default), "", True, None)
        else:
            unit = _unit_of(name)[0]
            if spec.type in ("time", "timelist", "choice", "str", "strlist", "subset", "bool"):
                unit = ""
            if spec.type == "table":
                unit = ""
            if name in raw:
                src = preset_keys.get(key)
                out[key] = IrConfigValue(_leaf(spec, key, name, raw[name]), unit, src is not None, src)
            elif spec.default is REQUIRED:
                raise ConfigError(key, "missing_required", "")
            elif spec.default is not OPTIONAL:
                out[key] = IrConfigValue(_leaf(spec, key, name, _plain(spec.default)), unit, True, None)


def _dget(d: Mapping, dotted: str):
    cur: Any = d
    for part in dotted.split("."):
        if not isinstance(cur, Mapping) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _dset(d: dict, dotted: str, v) -> None:
    parts = dotted.split(".")
    cur = d
    for part in parts[:-1]:
        nxt = cur.get(part)
        if nxt is None:
            nxt = cur[part] = {}
        cur = nxt
    cur[parts[-1]] = v


# ------------------------------------------------------------------ UF-01-02
@traced("irsim.config.normalize_ir_config")
def normalize_ir_config(raw_config: dict, schema: IrConfigSchema = DEFAULT_SCHEMA) -> dict[str, IrConfigValue]:
    """Flatten to dotted keys with preset, defaults, unit conversion and range checks.

    Returns a plain dict (frozen later by UF-01-07). Lists of objects/regions are stored
    under one key as tuples of converted dicts.
    """
    raw = copy.deepcopy(raw_config)
    for name in schema.required_sections:
        if name not in raw:
            raise ConfigError(name, "missing_required", "top-level section")
    preset_keys: dict[str, str] = {}
    preset = _dget(raw, "sensor.preset")
    if preset is not None:
        if not isinstance(preset, str) or preset not in SENSSET:
            raise ConfigError("sensor.preset", "invalid_choice", f"{preset!r} not in {sorted(SENSSET)}", preset)
        values = SENSSET[preset]
        kind = _dget(raw, "sensor.detector.kind") or values["sensor.detector.kind"]
        other = DETECTOR_BOLO_KEYS if kind == "photon" else DETECTOR_PHOTON_KEYS
        for key, v in values.items():
            if key.rsplit(".", 1)[-1] in other:
                continue
            if _dget(raw, key) is not None:
                continue
            if any(_dget(raw, alt) is not None for alt in ALTERNATIVES.get(key, ())):
                continue
            _dset(raw, key, copy.deepcopy(v))
            preset_keys[key] = f"preset:{preset}"
    out: dict[str, IrConfigValue] = {}
    _walk(schema.root, raw, "", out, preset_keys)
    kind = out["sensor.detector.kind"].value
    per_kind = ({"sensor.detector.fpn_offset_e": 0.0} if kind == "photon"
                else {"sensor.detector.fpn_offset_dn": 0.0, "sensor.detector.netd_ref_k": 300.0})
    for key, v in per_kind.items():
        if key not in out:
            out[key] = IrConfigValue(v, _unit_of(key.rsplit(".", 1)[-1])[0], True, None)
    return out


# ------------------------------------------------------------------ UF-01-03
def _given(n: Mapping[str, IrConfigValue], key: str) -> bool:
    v = n.get(key)
    return v is not None and not (v.defaulted and v.source is None)


@traced("irsim.config.check_ir_key_rules")
def check_ir_key_rules(normalized: Mapping[str, IrConfigValue], has_state_vectors: bool) -> str:
    """Key-combination rules; returns phase 'P0' or 'P1'."""
    n = normalized
    has_platform = any(k.startswith("platform.") for k in n)
    if has_platform and has_state_vectors:
        raise ConfigError("platform", "conflicting_fields", "platform section and state_vectors both given")
    if not has_platform and not has_state_vectors:
        raise ConfigError("platform", "missing_required", "give a platform section or state_vectors")
    times = n.get("sensor.frame.times_utc")
    n_frames = n["sensor.frame.n_frames"].value
    if times is not None:
        if _given(n, "sensor.frame.frame_rate_hz"):
            raise ConfigError("sensor.frame.times_utc", "conflicting_fields", "times_utc and frame_rate_hz")
        if _given(n, "sensor.frame.n_frames"):
            raise ConfigError("sensor.frame.times_utc", "conflicting_fields", "times_utc and n_frames")
    elif n_frames > 1 and "sensor.frame.frame_rate_hz" not in n:
        raise ConfigError("sensor.frame.frame_rate_hz", "missing_required", "n_frames > 1")
    has_band = "sensor.spectral.band_um" in n
    has_resp = "sensor.spectral.response" in n
    if has_band and has_resp:
        raise ConfigError("sensor.spectral", "conflicting_fields", "band_um and response")
    if not has_band and not has_resp:
        raise ConfigError("sensor.spectral", "missing_required", "band_um or response")
    kind = n["sensor.detector.kind"].value
    if kind == "photon":
        own, other, pair = DETECTOR_PHOTON_KEYS, DETECTOR_BOLO_KEYS, ("qe", "qe_table")
        need = ("t_int_s", "well_e", "read_noise_e", "dark_current_eps")
    else:
        own, other, pair = DETECTOR_BOLO_KEYS, DETECTOR_PHOTON_KEYS, ("absorptance", "absorptance_table")
        need = ("netd_mk", "dn_per_k")
    for name in other:
        if _given(n, f"sensor.detector.{name}"):
            raise ConfigError(f"sensor.detector.{name}", "conflicting_fields", f"not a {kind} key")
    a, b = (f"sensor.detector.{x}" for x in pair)
    if a in n and b in n:
        raise ConfigError(b, "conflicting_fields", f"{pair[0]} and {pair[1]}")
    if a not in n and b not in n:
        raise ConfigError(a, "missing_required", f"{kind} needs {pair[0]} or {pair[1]}")
    for name in need:
        if f"sensor.detector.{name}" not in n:
            raise ConfigError(f"sensor.detector.{name}", "missing_required", f"{kind} detector")
    model = n["atmosphere.model"].value
    has_h = any(k.startswith("atmosphere.homogeneous.") for k in n)
    has_t = any(k.startswith("atmosphere.table.") for k in n)
    if model == "homogeneous" and not has_h:
        raise ConfigError("atmosphere.homogeneous.extinction_per_km", "missing_required", "model = homogeneous")
    if model == "table" and not has_t:
        raise ConfigError("atmosphere.table.path", "missing_required", "model = table")
    if (model != "homogeneous" and has_h) or (model != "table" and has_t):
        raise ConfigError("atmosphere", "conflicting_fields", f"model = {model} with another model's section")
    if model == "homogeneous":
        t_key = "atmosphere.homogeneous.t_air_k"
        src = n.get("atmosphere.homogeneous.t_air_source")
        if src is not None and src.value == "weather":
            if t_key in n:
                raise ConfigError(t_key, "conflicting_fields", "t_air_source = weather")
            if "thermal.weather_path" not in n:
                raise ConfigError("thermal.weather_path", "missing_required", "t_air_source = weather")
        elif t_key not in n:
            raise ConfigError(t_key, "missing_required", "model = homogeneous")
        dif = n.get("atmosphere.homogeneous.diffuse_sun")
        if dif is not None and dif.value == "weather" and "thermal.weather_path" not in n:
            raise ConfigError("thermal.weather_path", "missing_required", "diffuse_sun = weather")   # REQ-041
        hs = n.get("atmosphere.homogeneous.humidity_source")                                          # REQ-042
        water_keys = ("atmosphere.homogeneous.water_extinction_per_km", "atmosphere.homogeneous.reference_humidity_gm3")
        if hs is not None and hs.value == "weather":
            if "thermal.weather_path" not in n:
                raise ConfigError("thermal.weather_path", "missing_required", "humidity_source = weather")
            for k in water_keys:
                if k not in n:
                    raise ConfigError(k, "missing_required", "humidity_source = weather")
        else:
            for k in water_keys:
                if k in n:
                    raise ConfigError(k, "conflicting_fields", "only with humidity_source = weather")
        if "atmosphere.homogeneous.mixed_scale_height_m" in n and "atmosphere.homogeneous.mixed_extinction_per_km" not in n:
            raise ConfigError("atmosphere.homogeneous.mixed_scale_height_m", "conflicting_fields",
                              "only with mixed_extinction_per_km")                              # REQ-043
        cl = n.get("atmosphere.homogeneous.clouds")                                                  # REQ-044
        if cl is not None and cl.value == "weather":
            if "thermal.weather_path" not in n:
                raise ConfigError("thermal.weather_path", "missing_required", "clouds = weather")
        else:
            for k in ("atmosphere.homogeneous.cloud_temperature_offset_k", "atmosphere.homogeneous.cloud_emissivity"):
                if k in n:
                    raise ConfigError(k, "conflicting_fields", "only with clouds = weather")
    for i, obj in enumerate(n["scene.objects"].value):
        where = f"scene.objects[{i}]"
        if Path(obj["mesh_path"]).suffix.lower() == ".obj":
            if "axes" not in obj:
                raise ConfigError(f"{where}.axes", "missing_required", "OBJ models need axes")
            if "parts" not in obj and "mapping_path" not in obj:
                raise ConfigError(f"{where}.parts", "missing_required", "OBJ models need parts or mapping_path")
        elif "axes" in obj:
            raise ConfigError(f"{where}.axes", "conflicting_fields", "USD and glTF declare their own up axis")
    if n["solar.spectrum.model"].value == "table" and "solar.spectrum.table_path" not in n:
        raise ConfigError("solar.spectrum.table_path", "missing_required", "spectrum model = table")
    if kind == "photon":
        t_int = n["sensor.detector.t_int_s"].value
        if times is not None and len(times.value) > 1:
            ts = [t.timestamp() for t in times.value]
            interval = min(b - a for a, b in zip(ts, ts[1:]))
        elif times is None and n_frames > 1:
            interval = 1.0 / n["sensor.frame.frame_rate_hz"].value
        else:
            interval = math.inf
        if t_int > interval:
            raise ConfigError("sensor.detector.t_int_s", "out_of_range",
                              f"t_int {t_int} s > frame interval {interval} s", t_int)
    phase = "P1" if any(k.startswith("thermal.") for k in n) else "P0"
    if phase == "P0" and n.get("output.face_temperature") is not None and n["output.face_temperature"].value:
        raise ConfigError("output.face_temperature", "conflicting_fields", "face temperatures need a thermal section")
    if phase == "P1":
        m = n["thermal.sun_samples_per_facet"].value
        if math.isqrt(m) ** 2 != m:
            raise ConfigError("thermal.sun_samples_per_facet", "out_of_range", f"{m} is not a perfect square", m)
    return phase


# ------------------------------------------------------------------ UF-01-04
def simpson_weights(lam_min: float, lam_max: float, L: int) -> np.ndarray:
    """Composite Simpson weights Δλ/3·(1, 4, 2, …, 4, 1) on L (odd) uniform points."""
    if L < 3 or L % 2 == 0:
        raise ConfigError("sensor.spectral.n_lambda", "out_of_range", f"L = {L} must be odd ≥ 3", L)
    d = (lam_max - lam_min) / (L - 1)
    w = np.full(L, 2.0)
    w[1::2] = 4.0
    w[0] = w[-1] = 1.0
    return w * d / 3.0


def _band_label(lo: float, hi: float) -> str:
    for label, (a, b) in BANDS.items():
        if a <= lo and hi <= b:
            return label
    raise ConfigError("sensor.spectral", "band_out_of_range",
                      f"response [{lo * 1e6:.4g}, {hi * 1e6:.4g}] um is not inside one band", (lo, hi))


def _interp_table(key: str, tab: dict, lam: np.ndarray) -> np.ndarray:
    lt = np.asarray(tab["lambda_m"])
    vt = np.asarray(tab["value"])
    if np.any(np.diff(lt) <= 0):
        raise ConfigError(key, "invalid_response", "lambda must increase")
    if lam[0] < lt[0] - 1e-15 or lam[-1] > lt[-1] + 1e-15:
        raise ConfigError(key, "table_coverage", "table does not cover the response interval")
    return np.interp(lam, lt, vt)


@traced("irsim.config.build_spectral_grid")
def build_spectral_grid(spectral: Mapping[str, Any], detector: Mapping[str, Any]) -> tuple[SpectralGrid, str]:
    """Band label, uniform grid, Simpson weights, relative response and detector weights.

    spectral: {band_um: (lo, hi) m | response: {lambda_m, value}, n_lambda}
    detector: {kind, qe | qe_table | absorptance | absorptance_table}
    """
    L = int(spectral["n_lambda"])
    if L < 17 or L > 4001 or L % 2 == 0:
        raise ConfigError("sensor.spectral.n_lambda", "out_of_range", f"{L}", L)
    resp = spectral.get("response")
    if resp is not None:
        lt = np.asarray(resp["lambda_m"], dtype=np.float64)
        vt = np.asarray(resp["value"], dtype=np.float64)
        if np.any(np.diff(lt) <= 0) or np.any(vt < 0) or vt.max() <= 0:
            raise ConfigError("sensor.spectral.response", "invalid_response",
                              "lambda must increase, values ≥ 0 with max > 0")
        pos = np.nonzero(vt > 0)[0]
        i0 = max(pos[0] - 1, 0)
        i1 = min(pos[-1] + 1, lt.size - 1)
        lo, hi = float(lt[i0]), float(lt[i1])
    else:
        lo, hi = (float(x) for x in spectral["band_um"])
        if not hi > lo:
            raise ConfigError("sensor.spectral.band_um", "invalid_response", "band must have hi > lo")
    band = _band_label(lo, hi)
    lam = lo + (hi - lo) * np.arange(L, dtype=np.float64) / (L - 1)
    lam[-1] = hi
    w = simpson_weights(lo, hi, L)
    if resp is not None:
        r = np.interp(lam, lt, vt) / vt.max()
    else:
        r = np.ones(L)
    qe = absorp = None
    kind = detector["kind"]
    name = "qe" if kind == "photon" else "absorptance"
    tab = detector.get(f"{name}_table")
    if tab is not None:
        arr = _interp_table(f"sensor.detector.{name}_table", tab, lam)
        if np.any(arr < 0) or np.any(arr > 1):
            raise ConfigError(f"sensor.detector.{name}_table", "out_of_range", "values must be in [0, 1]")
    else:
        arr = np.full(L, float(detector[name]))
    if kind == "photon":
        qe = ro(arr)
    else:
        absorp = ro(arr)
    return SpectralGrid(lam_m=ro(lam), w_quad=ro(w), resp_rel=ro(r), qe=qe, absorptance=absorp), band


# ------------------------------------------------------------------ UF-01-05
def margin_pixels(lam_max_m: float, f_number: float, aberration_sigma_m: float, jitter_rad: float,
                  focal_m: float, pitch_m: float) -> int:
    """M = max(4, ⌈(2.44·λmax·F + 3·√(σ_ab² + (f·σ_j)²))/p⌉)."""
    blur = 2.44 * lam_max_m * f_number + 3.0 * math.hypot(aberration_sigma_m, focal_m * jitter_rad)
    return max(4, math.ceil(blur / pitch_m - 1e-12))


@traced("irsim.config.derive_view_quantities")
def derive_view_quantities(normalized: Mapping[str, IrConfigValue], grid: SpectralGrid, band: str,
                           positions: np.ndarray, vel: np.ndarray) -> IrDerived:
    """IFOV, aim GSD, view-zenith range and margin over all frames; view/grid-size checks."""
    g = lambda k: normalized[k].value  # noqa: E731
    f = g("sensor.optics.focal_mm")
    p = g("sensor.fpa.pitch_um")
    nx, ny, s = g("sensor.fpa.nx"), g("sensor.fpa.ny"), g("sensor.supersample")
    aim = np.asarray(g("sensor.aim_point_m"), dtype=np.float64)
    M = margin_pixels(float(grid.lam_m[-1]), g("sensor.optics.f_number"),
                      g("sensor.optics.aberration_sigma_um"), g("sensor.optics.jitter_urad"), f, p)
    hs, ws = (ny + 2 * M) * s, (nx + 2 * M) * s
    if hs > MAX_SAMPLE_SIDE or ws > MAX_SAMPLE_SIDE or hs * ws > MAX_SAMPLE_GRID:
        raise ConfigError("sensor.supersample", "sample_grid_too_large",
                          f"Hs×Ws = {hs}×{ws} (limits: each ≤ {MAX_SAMPLE_SIDE}, product ≤ {MAX_SAMPLE_GRID:.0e})",
                          s)
    pos = np.asarray(positions, dtype=np.float64).reshape(-1, 3)
    if np.any(pos[:, 2] <= aim[2]):
        raise ConfigError("sensor.aim_point_m", "view_above_horizon", "platform not above the aim point")
    f_hat = view_directions(pos, aim)
    up = select_up_reference(f_hat, np.asarray(vel, dtype=np.float64).reshape(-1, 3)[0])
    rows = np.linspace(-M - 0.5, ny - 1 + M + 0.5, 9)
    cols = np.linspace(-M - 0.5, nx - 1 + M + 0.5, 9)
    rc = np.stack(np.meshgrid(rows, cols, indexing="ij"), axis=-1).reshape(-1, 2)
    zmin, zmax = math.inf, -math.inf
    cos_lim = math.cos(math.radians(MAX_VIEW_ZENITH_DEG))
    uniq, first = np.unique(pos, axis=0, return_index=True)
    for i in sorted(first):
        pose = camera_pose(pos[i], aim, up, f, p, nx, ny)
        d = pixel_rays(pose, rc)
        if np.any(d[:, 2] >= 0):
            raise ConfigError("sensor.aim_point_m", "view_above_horizon",
                              "a field-edge ray points at or above the horizon")
        cz = -d[:, 2]
        if np.any(cz < cos_lim):
            raise ConfigError("sensor.aim_point_m", "view_above_horizon",
                              f"a field-edge ray has view zenith > {MAX_VIEW_ZENITH_DEG}°")
        z = np.arccos(np.clip(cz, -1.0, 1.0))
        zmin, zmax = min(zmin, float(z.min())), max(zmax, float(z.max()))
    los = aim - pos[0]
    r = float(np.linalg.norm(los))
    cos_aim = -los[2] / r
    ifov = p / f
    return IrDerived(ifov_rad=ifov, gsd_aim_m=(float(r * ifov), float(r * ifov / cos_aim)),
                     view_zenith_range_rad=(zmin, zmax), margin_px=M, spectral=grid, band=band)


# ------------------------------------------------------------------ UF-01-06
def _canon(v: Any, key: str) -> Any:
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        f = float(v)
        return 0.0 if f == 0.0 else f
    if v is None or isinstance(v, str):
        return v
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).isoformat()
    if isinstance(v, np.ndarray):
        return [_canon(x, key) for x in v.tolist()]
    if isinstance(v, (list, tuple)):
        return [_canon(x, key) for x in v]
    if isinstance(v, Mapping):
        return {str(k): _canon(x, key) for k, x in sorted(v.items())}
    raise ConfigError(key, "unhashable_value", f"type {type(v).__name__}", v)


def _path_digest(key: str, path_str: str) -> Any:
    path = Path(path_str)
    try:
        if path.is_dir():
            files = sorted(p for p in path.iterdir() if p.suffix.lower() in (".yaml", ".yml") and p.is_file())
            return {"dir": path_str, "files": [[p.name, sha256_file(p)] for p in files]}
        return {"file": path_str, "sha256": sha256_file(path)}
    except OSError as exc:
        raise ConfigError(key, "source_unreadable", f"{path}: {exc}") from exc


@traced("irsim.config.compute_ir_config_hash")
def compute_ir_config_hash(normalized: Mapping[str, IrConfigValue]) -> str:
    """SHA-256 over sorted (key, value, unit) JSON; referenced file contents are hashed in."""
    items = {}
    for k, cv in normalized.items():
        v = cv.value
        if k in PATH_KEYS:
            v = [_path_digest(k, x) for x in v] if isinstance(v, (list, tuple)) else _path_digest(k, v)
        elif k == "scene.objects":
            objs = []
            for i, obj in enumerate(v):
                o = dict(obj)
                for fld in OBJECT_PATH_FIELDS:
                    if o.get(fld) is not None:
                        o[fld] = _path_digest(f"scene.objects[{i}].{fld}", o[fld])
                from ..interop.digest import mapping_digest, model_digest
                if Path(o["mesh_path"]["file"]).suffix.lower() in (".gltf", ".usd", ".usda", ".usdc"):
                    o["mesh_path"]["sha256"] = model_digest(o["mesh_path"]["file"], f"scene.objects[{i}].mesh_path")
                if o.get("mapping_path") is not None:
                    o["mapping_path"]["sha256"] = mapping_digest(o["mapping_path"]["file"], f"scene.objects[{i}].mapping_path")
                parts = {}
                for pk, pc in (o.get("parts") or {}).items():
                    pc = dict(pc)
                    if isinstance(pc.get("material_map"), dict) and isinstance(pc["material_map"].get("image"), str):
                        mm = dict(pc["material_map"])
                        mm["image"] = _path_digest(f"scene.objects[{i}].parts.{pk}.material_map.image", mm["image"])
                        pc["material_map"] = mm
                    parts[pk] = pc
                if parts:
                    o["parts"] = parts
                objs.append(o)
            v = objs
        items[k] = [_canon(v, k), cv.unit]
    text = json.dumps(items, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ UF-01-07
def platform_dict(normalized: Mapping[str, IrConfigValue]) -> dict | None:
    if "platform.start_position_m" not in normalized:
        return None
    return {"start_position_m": normalized["platform.start_position_m"].value,
            "speed_mps": normalized["platform.speed_mps"].value,
            "heading_rad": normalized["platform.heading_deg"].value}


def frame_kwargs(normalized: Mapping[str, IrConfigValue]) -> dict:
    g = normalized.get
    times = g("sensor.frame.times_utc")
    rate = g("sensor.frame.frame_rate_hz")
    return {"t0_s": normalized["sensor.frame.t0_s"].value,
            "frame_rate_hz": None if rate is None else rate.value,
            "n_frames": normalized["sensor.frame.n_frames"].value,
            "times_utc": None if times is None else list(times.value)}


def frame_base_time(normalized: Mapping[str, IrConfigValue]) -> datetime:
    return normalized["scene.time_utc"].value


@traced("irsim.config.validate_ir_config")
def validate_ir_config(config: dict | Path | str, state_vectors: StateVectors | None = None,
                       schema: IrConfigSchema = DEFAULT_SCHEMA) -> ValidatedIrConfig:
    """Load → normalize → key rules → spectral grid → frame positions → derived → hash."""
    raw = load_ir_config_source(config)
    n = normalize_ir_config(raw, schema)
    phase = check_ir_key_rules(n, state_vectors is not None)
    spectral = {"n_lambda": n["sensor.spectral.n_lambda"].value,
                "band_um": n["sensor.spectral.band_um"].value if "sensor.spectral.band_um" in n else None,
                "response": n["sensor.spectral.response"].value if "sensor.spectral.response" in n else None}
    detector = {k.rsplit(".", 1)[-1]: v.value for k, v in n.items() if k.startswith("sensor.detector.")}
    grid, band = build_spectral_grid(spectral, detector)
    t_s, _ = frame_times(frame_base_time(n), **frame_kwargs(n))
    pos, vel = platform_positions(platform_dict(n), state_vectors, t_s, n["sensor.frame.geometry"].value)
    derived = derive_view_quantities(n, grid, band, pos, vel)
    h = compute_ir_config_hash(n)
    return ValidatedIrConfig(values=frozen_mapping(n), config_hash=h, derived=derived, phase=phase)
