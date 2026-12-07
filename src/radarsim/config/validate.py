"""IF-01 — scenario config validation and derived quantities.

UF-01-01 load_config_source      UF-01-02 normalize_config     UF-01-03 compute_derived_quantities
UF-01-04 check_config_rules      UF-01-05 compute_config_hash  UF-01-06 validate_config (entry point)
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

import numpy as np
import yaml

from ..constants import BANDS, C0, PSF_MARGIN_CELLS
from ..errors import ConfigError, RunLog
from ..trace import traced
from ..types import ConfigValue, DerivedQuantities, SubapertureSpec, ValidatedConfig, WindowSpec
from .. import windows as win
from .schema import (DEFAULT_SCHEMA, EPOCH_FIELDS, MICROSTRUCTURE_FIELDS, PATTERN_FIELDS, PRODUCT_NAMES,
                     SUBAPERTURE_FIELDS, TARGET_FIELDS, TEXTURE_FIELDS, ConfigSchema, KeySpec)


# ------------------------------------------------------------------ UF-01-01
class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_mapping(loader, node, deep=False):
    mapping = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise ConfigError(None, "parse_error",
                              f"duplicate key {key!r} at line {key_node.start_mark.line + 1}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


def _json_no_dup(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ConfigError(None, "parse_error", f"duplicate key {k!r}")
        out[k] = v
    return out


def load_config_source(config: dict | Path | str) -> dict:
    """UF-01-01: parse a dict or YAML/JSON file into an independent dict copy."""
    if isinstance(config, Mapping):
        raw = copy.deepcopy(dict(config))
    elif isinstance(config, (str, Path)):
        path = Path(config)
        suffix = path.suffix.lower()
        if suffix not in (".yaml", ".yml", ".json"):
            raise ConfigError(None, "unsupported_format", str(path))
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ConfigError(None, "source_unreadable", f"{path}: {exc}") from exc
        try:
            if suffix == ".json":
                raw = json.loads(text, object_pairs_hook=_json_no_dup) if text.strip() else None
            else:
                raw = yaml.load(text, Loader=_UniqueKeyLoader)
        except ConfigError:
            raise
        except json.JSONDecodeError as exc:
            raise ConfigError(None, "parse_error", f"line {exc.lineno}: {exc.msg}") from exc
        except yaml.YAMLError as exc:
            mark = getattr(exc, "problem_mark", None)
            line = mark.line + 1 if mark is not None else "?"
            raise ConfigError(None, "parse_error", f"line {line}: {exc}") from exc
    else:
        raise ConfigError(None, "root_not_mapping", f"type {type(config).__name__}")
    if not isinstance(raw, dict):
        raise ConfigError(None, "root_not_mapping", f"got {type(raw).__name__}")
    return raw


# ------------------------------------------------------------------ UF-01-02
def _is_num(v) -> bool:
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_))


def _flatten(d: dict, schema: ConfigSchema, prefix: str = "") -> dict:
    out = {}
    leafs = schema.leaf_prefixes()
    for k, v in d.items():
        if not isinstance(k, str):
            raise ConfigError(str(k), "type_mismatch", "config keys must be strings", k)
        key = f"{prefix}{k}"
        if isinstance(v, dict) and key not in leafs:
            if not v:
                raise ConfigError(key, "unknown_key", "empty mapping")
            out.update(_flatten(v, schema, key + "."))
        else:
            out[key] = v
    return out


def _coerce(spec: KeySpec, key: str, v: Any) -> Any:
    if v is None:
        if spec.nullable:
            return None
        raise ConfigError(key, "type_mismatch", "null not allowed", v)
    t = spec.type
    if t == "float":
        if not _is_num(v):
            raise ConfigError(key, "type_mismatch", f"expected number, got {type(v).__name__}", v)
        f = float(v)
        if not math.isfinite(f):
            raise ConfigError(key, "non_finite", str(v), v)
        return f
    if t == "int":
        if not isinstance(v, (int, np.integer)) or isinstance(v, (bool, np.bool_)):
            raise ConfigError(key, "type_mismatch", f"expected int, got {type(v).__name__}", v)
        return int(v)
    if t == "bool":
        if not isinstance(v, (bool, np.bool_)):
            raise ConfigError(key, "type_mismatch", f"expected bool, got {type(v).__name__}", v)
        return bool(v)
    if t in ("str", "enum"):
        if not isinstance(v, str):
            raise ConfigError(key, "type_mismatch", f"expected str, got {type(v).__name__}", v)
        if t == "enum" and v not in spec.choices:
            raise ConfigError(key, "invalid_choice", f"{v!r} not in {spec.choices}", v)
        return v
    if t in ("vec2", "vec3", "int2"):
        n = 3 if t == "vec3" else 2
        if isinstance(v, np.ndarray):
            v = v.tolist()
        if not isinstance(v, (list, tuple)) or len(v) != n:
            raise ConfigError(key, "type_mismatch", f"expected {n}-vector", v)
        if t == "int2":
            if not all(isinstance(x, (int, np.integer)) and not isinstance(x, bool) for x in v):
                raise ConfigError(key, "type_mismatch", "expected integers", v)
            return tuple(int(x) for x in v)
        if not all(_is_num(x) for x in v):
            raise ConfigError(key, "type_mismatch", "expected numbers", v)
        vals = tuple(float(x) for x in v)
        if not all(math.isfinite(x) for x in vals):
            raise ConfigError(key, "non_finite", str(v), v)
        return vals
    if t == "list":
        if isinstance(v, tuple):
            v = list(v)
        if not isinstance(v, list):
            raise ConfigError(key, "type_mismatch", "expected list", v)
        return copy.deepcopy(v)
    if t == "dict":
        if not isinstance(v, dict):
            raise ConfigError(key, "type_mismatch", "expected mapping", v)
        return copy.deepcopy(v)
    raise ConfigError(key, "invalid_schema", f"unknown type {t}")


def _check_range(spec: KeySpec, key: str, v: Any) -> None:
    if v is None or spec.type not in ("float", "int"):
        return
    if spec.lo is not None and (v < spec.lo or (spec.lo_open and v == spec.lo)):
        raise ConfigError(key, "out_of_range", f"{v} below {'(' if spec.lo_open else '['}{spec.lo}", v)
    if spec.hi is not None and (v > spec.hi or (spec.hi_open and v == spec.hi)):
        raise ConfigError(key, "out_of_range", f"{v} above {spec.hi}{')' if spec.hi_open else ']'}", v)


def _check_fields(obj: dict, fields: dict, where: str) -> None:
    for name in obj:
        if name not in fields:
            raise ConfigError(f"{where}.{name}", "unknown_key", "", obj[name])
    for name, (ftype, _unit, req) in fields.items():
        if name not in obj:
            if req:
                raise ConfigError(f"{where}.{name}", "missing_required", "")
            continue
        v = obj[name]
        spec = KeySpec(f"{where}.{name}", "float" if ftype == "float" else ftype, _unit)
        if ftype == "list":
            if not isinstance(v, (list, tuple)):
                raise ConfigError(f"{where}.{name}", "type_mismatch", "expected list", v)
        else:
            _coerce(spec, f"{where}.{name}", v)


def _normalize_targets(targets: list) -> list:
    out = []
    for i, t in enumerate(targets):
        where = f"scene.targets[{i}]"
        if not isinstance(t, dict):
            raise ConfigError(where, "type_mismatch", "target must be a mapping", t)
        kind = t.get("kind")
        if kind not in TARGET_FIELDS:
            raise ConfigError(f"{where}.kind", "invalid_choice", f"{kind!r}", kind)
        _check_fields(t, TARGET_FIELDS[kind], where)
        tt = copy.deepcopy(t)
        if "position_m" in tt:
            tt["position_m"] = [float(x) for x in tt["position_m"]]
        if kind == "surface":
            poly = tt["polygon_m"]
            dim = len(poly[0]) if len(poly) and isinstance(poly[0], (list, tuple)) else 0
            if dim not in (2, 3) or not all(isinstance(p, (list, tuple)) and len(p) == dim
                                            and all(_is_num(c) for c in p) for p in poly):
                raise ConfigError(f"{where}.polygon_m", "type_mismatch", "expected [[x, y], ...] or [[x, y, z], ...]",
                                  poly)
            tt["polygon_m"] = [[float(c) for c in p] for p in poly]
            if dim == 2:
                tt.setdefault("z_m", 0.0)      # P0 format; a 3D polygon gets no z_m (ambiguous_polygon_height)
            if "z_m" in tt:
                tt["z_m"] = float(tt["z_m"])
            tt.setdefault("density", 10)
            tt["sigma0_db"] = float(tt["sigma0_db"])
            if "texture" in tt:
                tt["texture"] = _normalize_sub(tt["texture"], TEXTURE_FIELDS, f"{where}.texture")
                tt["texture"].setdefault("model", "gamma")
                if tt["texture"]["model"] != "gamma":
                    raise ConfigError(f"{where}.texture.model", "invalid_choice", "only 'gamma'",
                                      tt["texture"]["model"])
        if "microstructure" in tt:
            tt["microstructure"] = _normalize_sub(tt["microstructure"], MICROSTRUCTURE_FIELDS,
                                                  f"{where}.microstructure")
            tt["microstructure"]["size_m"] = _vec3(tt["microstructure"]["size_m"], f"{where}.microstructure.size_m")
        if kind == "point":
            tt["sigma_m2"] = float(tt["sigma_m2"])
        if kind == "canonical":
            tt["dims_m"] = [float(x) for x in tt["dims_m"]]
        out.append(tt)
    return out


def _vec3(v, key: str) -> list:
    """3-vector of numbers as floats; non-finite values pass through to the range rules (out_of_range)."""
    if not isinstance(v, (list, tuple)) or len(v) != 3 or not all(_is_num(x) for x in v):
        raise ConfigError(key, "type_mismatch", "expected 3 numbers", v)
    return [float(x) for x in v]


def _normalize_sub(obj, fields: dict, where: str) -> dict:
    """P1-3 sub-mapping: registered fields only, numbers as float/int, units carried in the field names."""
    if not isinstance(obj, dict):
        raise ConfigError(where, "type_mismatch", "expected mapping", obj)
    for name in obj:
        if name not in fields:
            raise ConfigError(f"{where}.{name}", "unknown_key", "", obj[name])
    out = {}
    for name, (ftype, _unit, req) in fields.items():
        if name not in obj:
            if req:
                raise ConfigError(f"{where}.{name}", "missing_required", "")
            continue
        v = obj[name]
        if ftype == "float":
            if not _is_num(v):
                raise ConfigError(f"{where}.{name}", "type_mismatch", "expected number", v)
            out[name] = float(v)
        elif ftype == "int":
            if not isinstance(v, (int, np.integer)) or isinstance(v, (bool, np.bool_)):
                raise ConfigError(f"{where}.{name}", "type_mismatch", "expected int", v)
            out[name] = int(v)
        elif ftype == "str":
            if not isinstance(v, str):
                raise ConfigError(f"{where}.{name}", "type_mismatch", "expected str", v)
            out[name] = v
        else:
            if not isinstance(v, (list, tuple)):
                raise ConfigError(f"{where}.{name}", "type_mismatch", "expected list", v)
            out[name] = copy.deepcopy(list(v))
    return out


def _normalize_epoch(v) -> dict | None:
    if v is None:
        return None
    ep = _normalize_sub(v, EPOCH_FIELDS, "scene.epoch")
    ep["sigma_m"] = _vec3(ep["sigma_m"], "scene.epoch.sigma_m")
    tg = ep.get("targets")
    if tg is not None and not all(isinstance(x, str) for x in tg):
        raise ConfigError("scene.epoch.targets", "type_mismatch", "expected target ids", tg)
    ep["targets"] = tg
    return {"sigma_m": ep["sigma_m"], "seed": ep["seed"], "targets": ep["targets"]}


def _normalize_subapertures(v) -> list | None:
    if v is None:
        return None
    out = []
    for i, item in enumerate(v):
        sa = _normalize_sub(item, SUBAPERTURE_FIELDS, f"processing.subaperture[{i}]")
        out.append({"center_rad": math.radians(sa["center_deg"]), "width_rad": math.radians(sa["width_deg"])})
    return out


def _normalize_patterns(patterns: list) -> list:
    out = []
    for i, p in enumerate(patterns):
        where = f"scene.patterns[{i}]"
        if not isinstance(p, dict):
            raise ConfigError(where, "type_mismatch", "pattern must be a mapping", p)
        _check_fields(p, PATTERN_FIELDS, where)
        pp = copy.deepcopy(p)
        if "normal" in pp:
            pp["normal"] = [float(x) for x in pp["normal"]]
        out.append(pp)
    return out


def normalize_config(raw_config: dict, schema: ConfigSchema = DEFAULT_SCHEMA) -> Mapping[str, ConfigValue]:
    """UF-01-02: flatten to dotted keys, apply defaults and units (deg -> rad)."""
    flat = _flatten(raw_config, schema)
    for key in flat:
        if key not in schema:
            raise ConfigError(key, "unknown_key", "not in ConfigSchema", flat[key])
    out: dict[str, ConfigValue] = {}
    for key, spec in schema.keys.items():
        if key in flat:
            v = _coerce(spec, key, flat[key])
            defaulted = False
        else:
            if spec.omit_when_absent:
                continue
            if spec.required:
                raise ConfigError(key, "missing_required", "")
            v = copy.deepcopy(spec.default)
            if isinstance(v, tuple) and spec.type == "list":
                v = list(v)
            defaulted = True
        _check_range(spec, key, v)
        if key == "scene.targets":
            v = _normalize_targets(v)
        elif key == "scene.patterns":
            v = _normalize_patterns(v)
        elif key == "scene.epoch":
            v = _normalize_epoch(v)
        elif key == "processing.subaperture":
            v = _normalize_subapertures(v)
        elif key == "output.products":
            for p in v:
                if p not in PRODUCT_NAMES:
                    raise ConfigError(key, "invalid_choice", f"{p!r} not in {PRODUCT_NAMES}", p)
        if spec.unit == "deg":
            name = key[:-4] + "_rad"
            out[name] = ConfigValue(None if v is None else math.radians(v), "rad", defaulted)
        else:
            out[key] = ConfigValue(v, spec.unit, defaulted)
    # synthesis method / params (dynamic schema)
    from ..signal.registry import check_synthesis_params, lookup_synthesizer
    method = out["synthesis.method"].value
    synth = lookup_synthesizer(method)
    params = check_synthesis_params(synth, out["synthesis.params"].value)
    out["synthesis.params"] = ConfigValue(params, "1", out["synthesis.params"].defaulted)
    return MappingProxyType(out)


# ------------------------------------------------------------------ UF-01-03
def _segment_min_dist(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Distances from points p [K,3] to segment a-b, returns [K]."""
    ab = b - a
    denom = float(ab @ ab)
    if denom == 0.0:
        return np.linalg.norm(p - a, axis=1)
    t = np.clip(((p - a) @ ab) / denom, 0.0, 1.0)
    q = a + t[:, None] * ab
    return np.linalg.norm(p - q, axis=1)


def _point_in_polygon(x: np.ndarray, y: np.ndarray, poly: np.ndarray) -> np.ndarray:
    inside = np.zeros(x.shape, bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        cond = ((y1 > y) != (y2 > y))
        with np.errstate(divide="ignore", invalid="ignore"):
            xc = (x2 - x1) * (y - y1) / (y2 - y1) + x1
        inside ^= cond & (x < xc)
    return inside


def scene_regions(values: Mapping[str, ConfigValue]) -> tuple[list, list]:
    """Return (points [P,3] list, regions) from scene targets and grid. A region is (poly [n,2], z) for a
    horizontal polygon (P0 format, grid) or (verts [n,3], None) for a 3D planar polygon (P1-3)."""
    pts = []
    regions = []
    for t in values["scene.targets"].value:
        if t["kind"] in ("point", "canonical"):
            pts.append(np.asarray(t["position_m"], float))
        else:
            poly = np.asarray(t["polygon_m"], float)
            if poly.shape[1] == 3:
                regions.append((poly, None))
            else:
                regions.append((poly, float(t["z_m"])))
    ox, oy = values["grid.origin_m"].value
    dx, dy = values["grid.spacing_m"].value
    nx, ny = values["grid.size"].value
    gx1 = ox + (nx - 1) * dx
    gy1 = oy + (ny - 1) * dy
    gpoly = np.array([[ox, oy], [gx1, oy], [gx1, gy1], [ox, gy1]], float)
    regions.append((gpoly, float(values["grid.z_m"].value)))
    return pts, regions


def nominal_positions(values: Mapping[str, ConfigValue], n_pulses: int) -> tuple[np.ndarray, np.ndarray, float]:
    prf = values["radar.prf_hz"].value
    v = values["platform.speed_mps"].value
    h = values["platform.heading_rad"].value
    p0 = np.asarray(values["platform.position_m"].value, float)
    t0 = values["platform.t0_s"].value
    if t0 is None:
        t0 = -(n_pulses - 1) / (2.0 * prf)
    t = t0 + np.arange(n_pulses) / prf
    u = np.array([math.cos(h), math.sin(h), 0.0])
    return p0 + v * t[:, None] * u, t, t0


def range_extent(positions: np.ndarray, pts: list, regions: list) -> tuple[float, float]:
    rmin, rmax = range_extent_per_pulse(positions, pts, regions)
    return float(rmin.min()), float(rmax.max())


def range_extent_per_pulse(positions: np.ndarray, pts: list, regions: list) -> tuple[np.ndarray, np.ndarray]:
    rmin = np.full(positions.shape[0], np.inf)
    rmax = np.zeros(positions.shape[0])
    for q in pts:
        d = np.linalg.norm(positions - q, axis=1)
        rmin = np.minimum(rmin, d)
        rmax = np.maximum(rmax, d)
    for poly, z in regions:
        verts = np.column_stack([poly, np.full(len(poly), z)]) if z is not None else poly
        for i in range(len(verts)):
            a, b = verts[i], verts[(i + 1) % len(verts)]
            rmin = np.minimum(rmin, _segment_min_dist(positions, a, b))
            rmax = np.maximum(rmax, np.linalg.norm(positions - a, axis=1))
        if z is not None:
            ins = _point_in_polygon(positions[:, 0], positions[:, 1], poly)
            if np.any(ins):
                rmin = np.where(ins, np.minimum(rmin, np.abs(positions[:, 2] - z)), rmin)
        else:
            # 3D face: the foot of the perpendicular may fall inside the polygon
            o, eu, ev, n = _plane_axes(verts)
            uv = np.column_stack([(verts - o) @ eu, (verts - o) @ ev])
            d = positions - o
            ins = _point_in_polygon(d @ eu, d @ ev, uv)
            if np.any(ins):
                rmin = np.where(ins, np.minimum(rmin, np.abs(d @ n)), rmin)
    return rmin, rmax


def _plane_axes(verts: np.ndarray):
    """(origin, u, v, normal) of a 3D polygon: Newell normal, u = East projected (North if |n·E| > 0.9)."""
    o = verts.mean(axis=0)
    n = np.zeros(3)
    for i in range(len(verts)):
        n += np.cross(verts[i], verts[(i + 1) % len(verts)])
    nn = np.linalg.norm(n)
    if nn == 0.0 or not np.isfinite(nn):
        raise ConfigError("scene.targets", "degenerate_parameter", "polygon with zero area")
    n /= nn
    ref = np.array([1.0, 0.0, 0.0]) if abs(n[0]) <= 0.9 else np.array([0.0, 1.0, 0.0])
    eu = ref - (ref @ n) * n
    eu /= np.linalg.norm(eu)
    return o, eu, np.cross(n, eu), n


def range_window_spec(values) -> WindowSpec:
    return win.window_from_values(values["processing.range_window.kind"].value,
                                  values["processing.range_window.nbar"].value,
                                  values["processing.range_window.sll_db"].value)


def az_window_spec(values) -> WindowSpec:
    return win.window_from_values(values["processing.az_window.kind"].value,
                                  values["processing.az_window.nbar"].value,
                                  values["processing.az_window.sll_db"].value)


def compute_derived_quantities(normalized: Mapping[str, ConfigValue]) -> DerivedQuantities:
    """UF-01-03: analytic radar/geometry/receive-window quantities."""
    V = normalized
    f_c = V["radar.f_c_hz"].value
    B = V["radar.bandwidth_hz"].value
    f_s = V["radar.f_s_hz"].value
    tp = V["radar.pulse_width_s"].value
    prf = V["radar.prf_hz"].value
    L_a = V["radar.antenna_length_m"].value
    H_a = V["radar.antenna_height_m"].value
    v = V["platform.speed_mps"].value
    if not (B > 0 and v > 0 and L_a > 0 and H_a > 0 and f_c > 0 and f_s > 0 and prf > 0):
        raise ConfigError(None, "degenerate_parameter", "B, v, L_a, H_a, f_c, f_s, PRF must be > 0")
    lam = C0 / f_c
    th_az = 0.886 * lam / L_a
    th_el = 0.886 * lam / H_a
    b_d = 2.0 * v * th_az / lam
    psi = V["processing.processed_aperture_rad"].value
    if psi is None:
        psi = th_az
    pts, regions = scene_regions(V)
    h = V["platform.heading_rad"].value
    u = np.array([math.cos(h), math.sin(h), 0.0])
    side = np.cross(u, [0.0, 0.0, 1.0])
    if V["radar.look_side"].value == "left":
        side = -side
    p_ref = np.asarray(V["platform.position_m"].value, float)
    all_pts = list(pts) + [np.array([px, py, z]) for poly, z in regions if z is not None for px, py in poly] \
        + [np.asarray(v, float) for poly, z in regions if z is None for v in poly]
    for q in all_pts:
        if float((q - p_ref) @ side) <= 0.0:
            raise ConfigError("scene", "scene_on_wrong_side",
                              f"point {q.tolist()} is not on the {V['radar.look_side'].value} side")
    along = np.array([float((q - p_ref) @ u) for q in all_pts])
    az_len = float(along.max() - along.min())
    r_center = max(float(np.linalg.norm(q - p_ref)) for q in all_pts)
    n_pulses = V["platform.n_pulses"].value
    if n_pulses is None:
        n_pulses = max(2, int(math.ceil((az_len + r_center * psi) / v * prf)) + 1)
    positions, t, t0 = nominal_positions(V, n_pulses)
    R_min, R_max = range_extent(positions, pts, regions)
    cell = C0 / (2.0 * B)
    r_min = R_min - PSF_MARGIN_CELLS * cell
    r_max = R_max + PSF_MARGIN_CELLS * cell
    if r_min <= 0:
        raise ConfigError("scene", "degenerate_parameter", "receive window starts at non-positive range")
    t_win = 2.0 * r_min / C0 - tp / 2.0
    t_end = 2.0 * r_max / C0 + tp / 2.0
    n_fast = int(math.ceil((t_end - t_win) * f_s))
    n_rep = int(math.ceil(tp * f_s))
    est_bytes = n_pulses * n_fast * 8
    if n_fast > 2 ** 31 - 1 or est_bytes > 2 ** 38:
        raise ConfigError("processing.receive_window", "window_too_large", f"estimated {est_bytes} bytes")
    # incidence at grid centre from aperture centre
    gpoly, gz = regions[-1]
    gc = np.array([gpoly[:, 0].mean(), gpoly[:, 1].mean(), gz])
    d = p_ref - gc
    inc = math.acos(min(1.0, max(-1.0, d[2] / np.linalg.norm(d))))
    if not (0.0 < inc < math.pi / 2):
        raise ConfigError("platform.position_m", "degenerate_parameter", "incidence outside (0, pi/2)")
    ground_unit = cell / math.sin(inc)
    az_unit = lam / (2.0 * psi)
    rw = range_window_spec(V)
    aw = az_window_spec(V)
    sa = V.get("processing.subaperture")
    subs = tuple(SubapertureSpec(float(x["center_rad"]), float(x["width_rad"])) for x in (sa.value or ())) \
        if sa is not None else ()
    return DerivedQuantities(
        wavelength_m=lam, theta_az_3db_rad=th_az, theta_el_3db_rad=th_el, doppler_bw_hz=b_d,
        slant_res_m=cell * win.broadening(rw), ground_res_range_m=ground_unit * win.broadening(rw),
        az_res_m=az_unit * win.broadening(aw), r_min_m=r_min, r_max_m=r_max, t_win_s=t_win,
        n_fast=n_fast, n_rep=n_rep, n_pulses=int(n_pulses), processed_aperture_rad=float(psi),
        resolution_cell_area_m2=ground_unit * az_unit, chirp_rate_hz_per_s=B / tp,
        slant_res_unit_m=cell, ground_res_unit_m=ground_unit, az_res_unit_m=az_unit,
        incidence_center_rad=inc, t0_pulse_s=float(t0), speed_mps=v,
        density_cell_slant_m2=cell * az_unit, subapertures=subs)


# ------------------------------------------------------------------ UF-01-04
def grid_spacing_limits(values, derived: DerivedQuantities) -> tuple[float, float]:
    """Max allowed grid spacing (dx, dy): Nyquist x2 for the rotated spectral support."""
    h = values["platform.heading_rad"].value
    u = np.array([math.cos(h), math.sin(h)])
    s = np.array([-u[1], u[0]])
    ra = derived.az_res_m
    rr = derived.ground_res_range_m
    ext_x = abs(u[0]) / ra + abs(s[0]) / rr
    ext_y = abs(u[1]) / ra + abs(s[1]) / rr
    return 1.0 / (2.0 * ext_x), 1.0 / (2.0 * ext_y)


def _ge(a: float, b: float) -> bool:
    return a >= b * (1.0 - 1e-12)


def check_config_rules(normalized: Mapping[str, ConfigValue], derived: DerivedQuantities,
                       backend: str | None = None) -> list[tuple[str, str]]:
    """UF-01-04: REQ-001 rules (fixed order) + fast-mode raw ban; returns warnings."""
    V = normalized
    f_c = V["radar.f_c_hz"].value
    B = V["radar.bandwidth_hz"].value
    f_s = V["radar.f_s_hz"].value
    tp = V["radar.pulse_width_s"].value
    prf = V["radar.prf_hz"].value
    band = next((name for name, (lo, hi, _cap) in BANDS.items() if lo <= f_c <= hi), None)
    cap = BANDS[band][2] if band else math.inf
    viol: list[ConfigError] = []
    if B > min(cap, 0.15 * f_c):
        viol.append(ConfigError("radar.bandwidth_hz", "bandwidth_exceeds_limit",
                                f"B={B} > min(band cap {cap}, 0.15 f_c={0.15 * f_c})", B))
    if band is None:
        viol.append(ConfigError("radar.f_c_hz", "frequency_out_of_band", f"f_c={f_c} not in L/C/X", f_c))
    if not _ge(f_s, 1.2 * B):
        viol.append(ConfigError("radar.f_s_hz", "sampling_rate_below_1p2B", f"f_s={f_s} < 1.2 B={1.2 * B}", f_s))
    dx, dy = V["grid.spacing_m"].value
    lim_x, lim_y = grid_spacing_limits(V, derived)
    if dx > lim_x * (1 + 1e-12) or dy > lim_y * (1 + 1e-12):
        viol.append(ConfigError("grid.spacing_m", "grid_undersampled",
                                f"spacing ({dx}, {dy}) > limit ({lim_x:.6g}, {lim_y:.6g})", (dx, dy)))
    if not _ge(prf, 1.2 * derived.doppler_bw_hz):
        viol.append(ConfigError("radar.prf_hz", "prf_below_doppler_bandwidth",
                                f"PRF={prf} < 1.2 B_D={1.2 * derived.doppler_bw_hz}", prf))
    if tp > 0.5 / prf * (1 + 1e-12):
        viol.append(ConfigError("radar.pulse_width_s", "pulse_width_exceeds_half_pri",
                                f"tp={tp} > 0.5/PRF={0.5 / prf}", tp))
    alt = V["platform.position_m"].value[2]
    if not (500.0 <= alt <= 15000.0):
        viol.append(ConfigError("platform.position_m", "altitude_out_of_range", f"z={alt} not in [500, 15000]", alt))
    if 2.0 * derived.r_max_m / C0 + tp > 1.0 / prf * (1 + 1e-12):
        viol.append(ConfigError("radar.prf_hz", "echo_exceeds_pri",
                                f"2 R_max/c + tp = {2 * derived.r_max_m / C0 + tp} > 1/PRF = {1 / prf}", prf))
    if V["run.mode"].value == "fast" and "raw" in V["output.products"].value:
        viol.append(ConfigError("output.products", "raw unavailable in fast mode", "", V["output.products"].value))
    if V["receiver.filter.kind"].value == "raised_cosine":
        r = V["receiver.filter.rolloff"].value
        if r is None:
            viol.append(ConfigError("receiver.filter", "missing_required", "raised_cosine needs rolloff"))
        elif (1.0 - r) * f_s / 2.0 < B / 2.0 * (1 - 1e-12):
            viol.append(ConfigError("receiver.filter", "receiver_passband_below_band",
                                    f"(1-{r}) f_s/2 = {(1 - r) * f_s / 2} < B/2 = {B / 2}", r))
    from ..signal.registry import check_engine_available, lookup_synthesizer
    synth = lookup_synthesizer(V["synthesis.method"].value)
    req = backend if backend is not None else V["run.backend"].value
    if V["run.mode"].value == "truth":
        try:
            check_engine_available(V["synthesis.params"].value, "gpu" if req == "gpu" else "cpu")
        except ConfigError as exc:
            viol.append(exc)
    if req == "gpu" and "gpu" not in synth.supported_backends:
        viol.append(ConfigError("synthesis.method", "backend_not_supported",
                                f"{synth.name} supports {sorted(synth.supported_backends)}", req))
    if V["platform.mode"].value == "external" and V["platform.n_pulses"].value is None:
        pass  # pulses derived from nominal geometry; IF-02 checks the external time range
    viol.extend(_p1_rule_violations(V, derived))
    if viol:
        first = viol[0]
        if len(viol) > 1:
            first = ConfigError(first.key, first.violated_rule,
                                f"{first.detail} (+{len(viol) - 1} more violations)", first.value)
        raise first
    warnings: list[tuple[str, str]] = []
    for name in ("range_window", "az_window"):
        if V[f"processing.{name}.kind"].value == "taylor":
            nbar = V[f"processing.{name}.nbar"].value
            sll = V[f"processing.{name}.sll_db"].value
            nmin = win.taylor_nbar_min(sll)
            if nbar < nmin:
                warnings.append(("TAYLOR_NBAR_LOW", f"{name}: nbar={nbar} < 2A^2+0.5={nmin:.3f}"))
    gz = V["grid.z_m"].value
    for t in V["scene.targets"].value:
        if t["kind"] == "surface" and len(t["polygon_m"][0]) == 2 \
                and abs(t["z_m"] - gz) >= 0.1 * derived.ground_res_range_m:
            warnings.append(("GRID_SURFACE_HEIGHT_MISMATCH",
                             f"target {t['id']}: surface z={t['z_m']} vs grid z={gz}"))
    return warnings


def _finite_ge0(vals) -> bool:
    return all(math.isfinite(x) and x >= 0.0 for x in vals)


def _p1_rule_violations(V, derived: DerivedQuantities) -> list:
    """P1-3 rules (2026-12-05) in fixed order: ranges, microstructure_too_large, unknown_target,
    ambiguous_polygon_height, outside_beam, outside_processed_aperture, missing_subaperture."""
    targets = V["scene.targets"].value
    ep_cv = V.get("scene.epoch")
    ep = ep_cv.value if ep_cv is not None else None
    sa_cv = V.get("processing.subaperture")
    subs = sa_cv.value if sa_cv is not None else None
    out: list[ConfigError] = []
    # 1. ranges
    for i, t in enumerate(targets):
        w = f"scene.targets[{i}]"
        tex = t.get("texture")
        if tex is not None:
            if not (math.isfinite(tex["nu"]) and 0.5 <= tex["nu"] <= 100.0):
                out.append(ConfigError(f"{w}.texture.nu", "out_of_range", "nu not in [0.5, 100]", tex["nu"]))
            if not (math.isfinite(tex["patch_m"]) and tex["patch_m"] > 0.0):
                out.append(ConfigError(f"{w}.texture.patch_m", "out_of_range", "patch_m must be > 0", tex["patch_m"]))
        ms = t.get("microstructure")
        if ms is not None:
            if not 2 <= ms["m"] <= 64:
                out.append(ConfigError(f"{w}.microstructure.m", "out_of_range", "m not in [2, 64]", ms["m"]))
            if not _finite_ge0(ms["size_m"]):
                out.append(ConfigError(f"{w}.microstructure.size_m", "out_of_range", "size_m must be finite >= 0",
                                       ms["size_m"]))
    if ep is not None:
        if not _finite_ge0(ep["sigma_m"]):
            out.append(ConfigError("scene.epoch.sigma_m", "out_of_range", "sigma_m must be finite >= 0",
                                   ep["sigma_m"]))
        if not 0 <= ep["seed"] < 2 ** 63:
            out.append(ConfigError("scene.epoch.seed", "out_of_range", "seed must be >= 0", ep["seed"]))
    if subs is not None:
        if not 1 <= len(subs) <= 16:
            out.append(ConfigError("processing.subaperture", "out_of_range", "1 to 16 sub-apertures", len(subs)))
        for s in subs:
            if not (math.isfinite(s["center_rad"]) and math.isfinite(s["width_rad"]) and s["width_rad"] > 0.0):
                out.append(ConfigError("processing.subaperture", "out_of_range", "width must be > 0, finite", s))
                break
    # 2. microstructure size (P1-D2, revised by Q-22): surface in-plane <= 0.5 min(ρ_r, ρ_az), point each <= max(ρ_r, ρ_az)
    rho_r, rho_az = derived.slant_res_unit_m, derived.az_res_unit_m
    for i, t in enumerate(targets):
        ms = t.get("microstructure")
        if ms is None or not _finite_ge0(ms["size_m"]):
            continue
        if t["kind"] == "surface":
            lim, comps, what = 0.5 * min(rho_r, rho_az), ms["size_m"][:2], "half a resolution unit"
        else:
            lim, comps, what = max(rho_r, rho_az), ms["size_m"], "a resolution unit"
        if any(c > lim * (1 + 1e-12) for c in comps):
            out.append(ConfigError(f"scene.targets[{i}].microstructure.size_m", "microstructure_too_large",
                                   f"microstructure larger than {what} (limit {lim:.6g} m)", ms["size_m"]))
    # 3. epoch target ids
    if ep is not None and ep["targets"] is not None:
        ids = {t["id"] for t in targets}
        missing = [x for x in ep["targets"] if x not in ids]
        if missing:
            out.append(ConfigError("scene.epoch.targets", "unknown_target", f"{missing}", ep["targets"]))
    # 4. 3D polygon with z_m
    for i, t in enumerate(targets):
        if t["kind"] == "surface" and len(t["polygon_m"][0]) == 3 and "z_m" in t:
            out.append(ConfigError(f"scene.targets[{i}].z_m", "ambiguous_polygon_height",
                                   "3D polygon_m with z_m", t["z_m"]))
    # 5./6. sub-aperture inside the 3 dB beam and the processed aperture (boundary passes)
    if subs:
        for rule, half in (("outside_beam", derived.theta_az_3db_rad / 2.0),
                           ("outside_processed_aperture", derived.processed_aperture_rad / 2.0)):
            bad = [s for s in subs if math.isfinite(s["center_rad"]) and math.isfinite(s["width_rad"])
                   and abs(s["center_rad"]) + s["width_rad"] / 2.0 > half * (1 + 1e-12)]
            if bad:
                out.append(ConfigError("processing.subaperture", rule,
                                       f"|center| + width/2 > {half:.6g} rad", bad[0]))
    # 7. sub-aperture product needs sub-apertures
    if "slc_subaperture" in V["output.products"].value and not subs:
        out.append(ConfigError("output.products", "missing_subaperture", "slc_subaperture without "
                               "processing.subaperture", V["output.products"].value))
    return out


# ------------------------------------------------------------------ UF-01-05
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
    if isinstance(v, np.ndarray):
        return [_canon(x, key) for x in v.tolist()]
    if isinstance(v, (list, tuple)):
        return [_canon(x, key) for x in v]
    if isinstance(v, Mapping):
        return {str(k): _canon(x, key) for k, x in sorted(v.items())}
    raise ConfigError(key, "unhashable_value", f"type {type(v).__name__}", v)


def compute_config_hash(normalized: Mapping[str, ConfigValue]) -> str:
    """UF-01-05: SHA-256 over sorted (key, value, unit) JSON; defaulted flag excluded."""
    items = {k: [_canon(cv.value, k), cv.unit] for k, cv in normalized.items()}
    text = json.dumps(items, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ UF-01-06
@traced("IF-01.validate_config")
def validate_config(config: dict | Path | str, schema: ConfigSchema = DEFAULT_SCHEMA,
                    backend: str | None = None) -> ValidatedConfig:
    """UF-01-06: load -> normalize -> derive -> check -> hash; returns a frozen ValidatedConfig."""
    if not isinstance(schema, ConfigSchema):
        raise ConfigError(None, "invalid_schema", f"type {type(schema).__name__}")
    raw = load_config_source(config)
    normalized = normalize_config(raw, schema)
    derived = compute_derived_quantities(normalized)
    warnings = check_config_rules(normalized, derived, backend)
    return ValidatedConfig(values=normalized, derived=derived, config_hash=compute_config_hash(normalized),
                           warnings=tuple(warnings))


def run_log_from(vc: ValidatedConfig) -> RunLog:
    log = RunLog()
    log.extend(vc.warnings)
    return log
