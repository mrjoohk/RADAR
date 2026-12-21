"""IF-01 — scenario config validation and derived quantities.

UF-01-01 load_config_source      UF-01-02 normalize_config     UF-01-03 compute_derived_quantities
UF-01-04 check_config_rules      UF-01-05 compute_config_hash  UF-01-06 validate_config (entry point)
"""
from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import math
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

import numpy as np
import yaml

from ..constants import BANDS, C0, PSF_MARGIN_CELLS
from ..errors import ConfigError, RunLog, TrajectoryError
from ..trace import traced
from ..types import ConfigValue, DerivedQuantities, SubapertureSpec, ValidatedConfig, WindowSpec
from .. import windows as win
from . import geo, mesh
from . import volume as vol
from .schema import (CORRELATIONS, DEFAULT_SCHEMA, EPOCH_FIELDS, MATERIAL_FIELDS, MATERIAL_NAMES,
                     MICROSTRUCTURE_FIELDS, PATTERN_FIELDS, PRODUCT_NAMES, SCATTERING_FIELDS, SCATTERING_MODELS,
                     SOIL_FIELDS, SUBAPERTURE_FIELDS, TARGET_FIELDS, TEXTURE_FIELDS, WATER_FIELDS, ConfigSchema,
                     KeySpec)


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
        if kind in mesh.MESH_KINDS:
            out.append(mesh.normalize_mesh_target(t, where))
            continue
        if kind == "geo":                                  # P1-4 (REQ-037)
            out.append(geo.normalize_geo_target(t, where))
            continue
        if kind == "volume":                               # P1-5 (REQ-044)
            out.append(vol.normalize_volume_target(t, where))
            continue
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
            if "sigma0_db" in tt:
                tt["sigma0_db"] = float(tt["sigma0_db"])
            if "scattering" in tt:
                tt["scattering"] = _normalize_scattering(tt["scattering"], f"{where}.scattering")
            if "material" in tt:
                tt["material"] = _normalize_material(tt["material"], f"{where}.material")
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
            if "orientation_deg" in tt:                  # P1-2: deg -> rad like every *_deg key
                tt["orientation_rad"] = math.radians(float(tt.pop("orientation_deg")))
        if kind == "point" and "scattering_matrix" in tt:
            tt["scattering_matrix"] = _complex_matrix(tt["scattering_matrix"], f"{where}.scattering_matrix")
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
        elif ftype == "dict":
            if not isinstance(v, dict):
                raise ConfigError(f"{where}.{name}", "type_mismatch", "expected mapping", v)
            out[name] = copy.deepcopy(v)
        elif ftype == "complex":
            out[name] = _complex2(v, f"{where}.{name}")
        else:
            if not isinstance(v, (list, tuple)):
                raise ConfigError(f"{where}.{name}", "type_mismatch", "expected list", v)
            out[name] = copy.deepcopy(list(v))
    return out


def _complex2(v, key: str) -> complex:
    """P1-2: a complex value is written [re, im] (two real numbers) and stored as a Python complex."""
    if isinstance(v, np.ndarray):
        v = v.tolist()
    if not isinstance(v, (list, tuple)) or len(v) != 2 or not all(_is_num(x) for x in v):
        raise ConfigError(key, "type_mismatch", "expected [re, im]", v)
    return complex(float(v[0]), float(v[1]))


def _complex_matrix(v, key: str) -> list:
    """[[hh, hv], [vh, vv]] with [re, im] elements -> 2 x 2 nested list of complex."""
    if not isinstance(v, (list, tuple)) or len(v) != 2 or not all(isinstance(r, (list, tuple)) and len(r) == 2
                                                                   for r in v):
        raise ConfigError(key, "type_mismatch", "expected [[hh, hv], [vh, vv]]", v)
    return [[_complex2(v[i][j], f"{key}[{i}][{j}]") for j in range(2)] for i in range(2)]


def _normalize_scattering(obj, where: str) -> dict:
    if isinstance(obj, dict) and obj.get("model") == "bragg_wind":          # P1-5 (REQ-046)
        return vol.normalize_bragg_scattering(obj, where)
    sc = _normalize_sub(obj, SCATTERING_FIELDS, where)
    if sc["model"] not in SCATTERING_MODELS:
        raise ConfigError(f"{where}.model", "invalid_choice", f"{sc['model']!r} not in {SCATTERING_MODELS}",
                          sc["model"])
    if "correlation" in sc and sc["correlation"] not in CORRELATIONS:
        raise ConfigError(f"{where}.correlation", "invalid_choice", f"{sc['correlation']!r} not in {CORRELATIONS}",
                          sc["correlation"])
    return sc


def _normalize_material(obj, where: str) -> dict:
    mt = _normalize_sub(obj, MATERIAL_FIELDS, where)
    if "name" in mt and mt["name"] not in MATERIAL_NAMES:
        raise ConfigError(f"{where}.name", "invalid_choice", f"{mt['name']!r} not in {MATERIAL_NAMES}", mt["name"])
    for sub, fields in (("soil", SOIL_FIELDS), ("water", WATER_FIELDS)):
        if sub in mt:
            if mt.get("name") != sub:
                raise ConfigError(f"{where}.{sub}", "unknown_key", f"{sub} parameters need name = {sub}", mt[sub])
            mt[sub] = _normalize_sub(mt[sub], fields, f"{where}.{sub}")
    if "eps" in mt:
        e = mt["eps"]
        if len(e) != 2 or not all(_is_num(x) for x in e):
            raise ConfigError(f"{where}.eps", "type_mismatch", "expected [eps', eps'']", e)
        mt["eps"] = [float(e[0]), float(e[1])]
    return mt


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
        elif key == "platform.flight_plan" and v is not None:          # P2-1 (REQ-051, REQ-052)
            from . import platform as p21
            v = p21.normalize_flight_plan(v)
        elif key == "scene.atmosphere" and v is not None:              # P2-2 (REQ-057, REQ-058)
            from .atmosphere import normalize_atmosphere
            v = normalize_atmosphere(v)
        elif key == "output.products":
            for p in v:
                if p not in PRODUCT_NAMES:
                    raise ConfigError(key, "invalid_choice", f"{p!r} not in {PRODUCT_NAMES}", p)
        if spec.unit == "deg":
            name = key[:-4] + "_rad"
            out[name] = ConfigValue(None if v is None else math.radians(v), "rad", defaulted)
        else:
            out[key] = ConfigValue(v, spec.unit, defaulted)
    from .platform import check_platform_required
    check_platform_required(out)                             # P2-1: position_m, speed_mps unless flight_plan
    from .atmosphere import fill_compensation_default
    fill_compensation_default(out)                           # P2-2: compensation defaults to true with an atmosphere
    if any(k.startswith("raytracing.") for k in out):        # P1-1 defaults (P11-D7)
        for key, v in (("raytracing.shadow", True), ("raytracing.update", "block"),
                       ("raytracing.ray_spacing_lambda", mesh.DEFAULT_RAY_SPACING_LAMBDA)):
            if key not in out or out[key].value is None:
                out[key] = ConfigValue(v, "1", True)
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


def scene_regions(values: Mapping[str, ConfigValue], meshes: dict | None = None) -> tuple[list, list]:
    """Return (points [P,3] list, regions) from scene targets and grid. A region is (poly [n,2], z) for a
    horizontal polygon (P0 format, grid) or (verts [n,3], None) for a 3D planar polygon (P1-3)."""
    pts = []
    regions = []
    for t in values["scene.targets"].value:
        if t["kind"] in ("point", "canonical"):
            pts.append(np.asarray(t["position_m"], float))
        elif t["kind"] == "building":                     # P1-1: the same 3D polygons as P1-3 faces (REQ-031)
            from ..mesh import building_polygons
            regions.extend((p.vertices_m, None) for p in building_polygons(t, t["id"]))
        elif t["kind"] == "mesh":                         # P1-1: bounding-box corners
            v = meshes[t["id"]].vertices_m
            lo, hi = v.min(axis=0), v.max(axis=0)
            pts.extend(np.array([x, y, z]) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2]))
        else:
            poly = np.asarray(t["polygon_m"], float)
            if poly.shape[1] == 3:
                regions.append((poly, None))
            else:
                regions.append((poly, float(t["z_m"])))
                if "volume" in t:                         # P1-5: the canopy top of a volume target (UF-01-03)
                    regions.append((poly, float(t["z_m"]) + float(t["volume"]["canopy_height_m"])))
    ox, oy = values["grid.origin_m"].value
    dx, dy = values["grid.spacing_m"].value
    nx, ny = values["grid.size"].value
    gx1 = ox + (nx - 1) * dx
    gy1 = oy + (ny - 1) * dy
    gpoly = np.array([[ox, oy], [gx1, oy], [gx1, gy1], [ox, gy1]], float)
    span = values.get("grid.z_span_m")
    if span is not None:                      # P2-1 curved grid (3-Gate 2026-12-19, A6): lowest and highest plane
        regions.extend((gpoly, float(z)) for z in span.value)
    regions.append((gpoly, float(values["grid.z_m"].value)))     # the grid-centre plane stays last
    return pts, regions


def _n_grid_regions(values) -> int:
    return 3 if values.get("grid.z_span_m") is not None else 1


def check_side_per_pulse(points: list, positions: np.ndarray, velocities: np.ndarray, look_side: str) -> None:
    """P2-1 (3-Gate 2026-12-19, A8): every scene point lies on the look side of every generated pulse (side =
    horizontal velocity x up, negated for left)."""
    if not points:
        return
    q = np.asarray(points, dtype=np.float64).reshape(-1, 3)
    v = np.asarray(velocities, dtype=np.float64)
    side = np.column_stack([v[:, 1], -v[:, 0], np.zeros(v.shape[0])])
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    if look_side == "left":
        side = -side
    s = np.einsum("pki,ki->pk", q[:, None, :] - np.asarray(positions, dtype=np.float64)[None], side)
    if np.any(s <= 0.0):
        i, k = np.unravel_index(int(np.argmax(s <= 0.0)), s.shape)
        raise ConfigError("scene", "scene_on_wrong_side",
                          f"point {q[i].tolist()} is not on the {look_side} side of pulse {int(k)}")


def multibounce_range_margin(values: Mapping[str, ConfigValue], pts: list, regions: list) -> float:
    """P11-D11: extra far range (m) for equivalent points of multi-bounce paths, (max_order - 1) D / 2 with D the
    diagonal of the box around the scene targets; 0 without mesh targets or with max_order 1."""
    order = values.get("raytracing.max_order")
    if order is None or order.value is None or order.value < 2:
        return 0.0
    v = [np.column_stack([p, np.full(len(p), z)]) if z is not None else np.asarray(p, float)
         for p, z in regions[:-_n_grid_regions(values)]]
    v += [np.asarray(q, float)[None] for q in pts]
    v = np.concatenate(v)
    return float((order.value - 1) * np.linalg.norm(v.max(axis=0) - v.min(axis=0)) / 2.0)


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


def compute_derived_quantities(normalized: Mapping[str, ConfigValue], meshes: dict | None = None,
                               flight=None, judge_points: np.ndarray | None = None,
                               earth_curvature: bool = False) -> DerivedQuantities:
    """UF-01-03: analytic radar/geometry/receive-window quantities.

    P2-1 (2026-12-18): with flight (FlightStates of a flight plan) the pulse times follow the beam-centre rule over
    judge_points and the geometry (side, receive window, PRF, incidence) comes from the generated flight at the pulse
    times instead of the nominal straight line."""
    V = normalized
    f_c = V["radar.f_c_hz"].value
    B = V["radar.bandwidth_hz"].value
    f_s = V["radar.f_s_hz"].value
    tp = V["radar.pulse_width_s"].value
    prf = V["radar.prf_hz"].value
    L_a = V["radar.antenna_length_m"].value
    H_a = V["radar.antenna_height_m"].value
    fpos = None
    if flight is not None:
        from .platform import flight_pulse_times, flight_view
        if not (f_c > 0 and L_a > 0 and prf > 0):
            raise ConfigError(None, "degenerate_parameter", "B, v, L_a, H_a, f_c, f_s, PRF must be > 0")
        psi0 = V["processing.processed_aperture_rad"].value or 0.886 * (C0 / f_c) / L_a
        t0f, nf = flight_pulse_times(V, flight.states, judge_points, psi0, prf)
        V, fpos, fvel = flight_view(V, flight, t0f, nf, prf)
    v = V["platform.speed_mps"].value
    if not (B > 0 and v > 0 and L_a > 0 and H_a > 0 and f_c > 0 and f_s > 0 and prf > 0):
        raise ConfigError(None, "degenerate_parameter", "B, v, L_a, H_a, f_c, f_s, PRF must be > 0")
    lam = C0 / f_c
    th_az = 0.886 * lam / L_a
    th_el = 0.886 * lam / H_a
    v_bd = v if fpos is None else float(np.max(np.linalg.norm(fvel, axis=1)))
    b_d = 2.0 * v_bd * th_az / lam
    psi = V["processing.processed_aperture_rad"].value
    if psi is None:
        psi = th_az
    if meshes is None:
        meshes = mesh.load_mesh_sources(V["scene.targets"].value)[0]
    pts, regions = scene_regions(V, meshes)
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
    if fpos is None:
        positions, t, t0 = nominal_positions(V, n_pulses)
    else:
        positions, t0 = fpos, V["platform.t0_s"].value
        check_side_per_pulse(all_pts, fpos, fvel, V["radar.look_side"].value)
    R_min, R_max = range_extent(positions, pts, regions)
    R_max += multibounce_range_margin(V, pts, regions)
    cell = C0 / (2.0 * B)
    r_min = R_min - PSF_MARGIN_CELLS * cell
    r_max = R_max + PSF_MARGIN_CELLS * cell
    atm_model, atm_ext = None, 0.0
    if V.get("scene.atmosphere") is not None and V["scene.atmosphere"].value is not None:     # P2-2 (UF-01-03)
        from ..atmosphere import build_atmosphere_model, earth_radius_m, leg_excess_path, point_heights
        from .atmosphere import check_heights
        from .platform import frame_of
        atm_model = build_atmosphere_model(V["scene.atmosphere"].value, f_c, frame_of(V), earth_curvature)
        bounds = np.asarray(all_pts, dtype=np.float64).reshape(-1, 3)
        check_heights(atm_model, positions, bounds)                                          # UF-01-14 (4)
        if atm_model.refractivity is not None and bounds.shape[0]:                           # P22-D4
            ant = np.asarray(positions, dtype=np.float64)[[0, len(positions) // 2, len(positions) - 1]]
            h_a, _ = point_heights(ant, atm_model)
            h_x, _ = point_heights(bounds, atm_model)
            R_leg = np.linalg.norm(ant[:, None, :] - bounds[None, :, :], axis=-1)
            dl = leg_excess_path(h_a[:, None], h_x[None, :], R_leg, atm_model.refractivity,
                                 earth_radius=earth_radius_m(atm_model.frame) if earth_curvature else None)
            atm_ext = 1.01 * float(np.max(dl))
            r_max += atm_ext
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
    pol_cv = V.get("radar.polarization")
    face_inc = _face_incidence(V, positions)
    has_mesh = any(mesh.is_mesh(t) for t in V["scene.targets"].value)
    block_deg = None
    if has_mesh and V["raytracing.update"].value == "block":
        user = V.get("raytracing.block_deg")
        block_deg = user.value if user is not None and user.value is not None else mesh.default_block_deg(psi)
    return DerivedQuantities(
        wavelength_m=lam, theta_az_3db_rad=th_az, theta_el_3db_rad=th_el, doppler_bw_hz=b_d,
        slant_res_m=cell * win.broadening(rw), ground_res_range_m=ground_unit * win.broadening(rw),
        az_res_m=az_unit * win.broadening(aw), r_min_m=r_min, r_max_m=r_max, t_win_s=t_win,
        n_fast=n_fast, n_rep=n_rep, n_pulses=int(n_pulses), processed_aperture_rad=float(psi),
        resolution_cell_area_m2=ground_unit * az_unit, chirp_rate_hz_per_s=B / tp,
        slant_res_unit_m=cell, ground_res_unit_m=ground_unit, az_res_unit_m=az_unit,
        incidence_center_rad=inc, t0_pulse_s=float(t0), speed_mps=v,
        density_cell_slant_m2=cell * az_unit, subapertures=subs,
        polarization=pol_cv.value if pol_cv is not None else None, face_incidence_rad=face_inc,
        meshes=meshes, raytracing_block_deg=block_deg,
        mesh_face_incidence_rad=mesh.mesh_face_incidence(V["scene.targets"].value, meshes, positions) if has_mesh
        else {},
        flight_states=flight, pulse_rule="legacy" if flight is None else "beam_centre",
        atmosphere=atm_model, atmosphere_window_m=atm_ext)


def _face_incidence(V, positions: np.ndarray) -> dict:
    """P1-2: theta_loc range of each scattering face over the nominal straight trajectory (UF-01-08)."""
    from ..scene_structure import face_frame
    from .incidence import face_incidence_range
    out = {}
    for t in V["scene.targets"].value:
        if t["kind"] != "surface" or "scattering" not in t:
            continue
        poly = np.asarray(t["polygon_m"], float)
        face = face_frame(poly, t["id"], t.get("z_m") if poly.shape[1] == 2 else None)
        rng, _ = face_incidence_range(face, positions)
        out[t["id"]] = rng
    return out


# ------------------------------------------------------------------ UF-01-04
def grid_spacing_limits(values, derived: DerivedQuantities, heading_rad: float | None = None) -> tuple[float, float]:
    """Max allowed grid spacing (dx, dy): Nyquist x2 for the rotated spectral support. P2-1: heading_rad (u_ref)
    replaces platform.heading_rad when given."""
    h = values["platform.heading_rad"].value if heading_rad is None else heading_rad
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
    viol.extend(_p12_rule_violations(V, derived))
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
    warnings.extend(_p12_warnings(V, derived))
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


SPM_KS_MAX = 0.3            # REQ-027: ks < 0.3, gaussian rms slope sqrt(2) s / l < 0.3
OH_KS = (0.1, 6.0)          # REQ-027: 0.1 <= ks <= 6
INCIDENCE_DEG = {"spm": (0.0, 70.0), "oh": (10.0, 70.0), "bragg_wind": vol.BRAGG_INCIDENCE_DEG}   # bragg: P1-5
OH_KL_DATA = (2.6, 19.7)
OH_MV_DATA = (0.09, 0.31)
OH_LOW_INCIDENCE_DEG = 20.0
RECIPROCITY_REL = 1e-12


def _num_rule(out: list, key: str, v: float, ok: bool, what: str) -> None:
    if not math.isfinite(v):
        out.append(ConfigError(key, "non_finite", what, v))
    elif not ok:
        out.append(ConfigError(key, "out_of_range", what, v))


def _p12_rule_violations(V, derived: DerivedQuantities, items: list | None = None) -> list:
    """P1-2 rules (2026-12-07) in fixed order after the P1-3 rules: out_of_range / non_finite,
    conflicting_fields, missing_required, unknown_key, non_reciprocal, degenerate_parameter, model_out_of_validity.

    items: [(where, target-like dict)] to check instead of scene.targets (P1-1 mesh faces, UF-01-10)."""
    if items is None:
        items = [(f"scene.targets[{i}]", t) for i, t in enumerate(V["scene.targets"].value)]
    pol_cv = V.get("radar.polarization")
    pol = pol_cv.value if pol_cv is not None else None
    k = 2.0 * math.pi * V["radar.f_c_hz"].value / C0
    rng_, conf, miss, unk, nonrec, degen, valid = [], [], [], [], [], [], []
    for w, t in items:
        sc, mt = t.get("scattering"), t.get("material")
        bragg = sc is not None and sc.get("model") == "bragg_wind"      # P1-5: ranges and material in UF-01-12
        if sc is not None and not bragg:
            _num_rule(rng_, f"{w}.scattering.rms_height_m", sc["rms_height_m"], sc["rms_height_m"] > 0.0, "must be > 0")
            if "corr_length_m" in sc:
                _num_rule(rng_, f"{w}.scattering.corr_length_m", sc["corr_length_m"], sc["corr_length_m"] > 0.0,
                          "must be > 0")
            if "rho_hhvv" in sc:
                r = sc["rho_hhvv"]
                _num_rule(rng_, f"{w}.scattering.rho_hhvv", abs(r), abs(r) <= 1.0, "|rho_hhvv| must be <= 1")
        if mt is not None:
            if "soil" in mt:
                so = mt["soil"]
                _num_rule(rng_, f"{w}.material.soil.mv", so["mv"], 0.0 <= so["mv"] <= 0.5, "mv not in [0, 0.5]")
                for f in ("sand_pct", "clay_pct"):
                    _num_rule(rng_, f"{w}.material.soil.{f}", so[f], 0.0 <= so[f] <= 100.0, f"{f} not in [0, 100]")
                tot = so["sand_pct"] + so["clay_pct"]
                if math.isfinite(tot) and tot > 100.0:
                    rng_.append(ConfigError(f"{w}.material.soil", "out_of_range", "sand + clay > 100 %", tot))
            if "water" in mt:
                wa = mt["water"]
                _num_rule(rng_, f"{w}.material.water.salinity_ppt", wa["salinity_ppt"],
                          0.0 <= wa["salinity_ppt"] <= 40.0, "salinity not in [0, 40] ppt")
                _num_rule(rng_, f"{w}.material.water.temp_c", wa["temp_c"], 0.0 <= wa["temp_c"] <= 40.0,
                          "temperature not in [0, 40] C")
            if "eps" in mt:
                e1, e2 = mt["eps"]
                _num_rule(rng_, f"{w}.material.eps", e1, e1 >= 1.0, "eps' must be >= 1")
                _num_rule(rng_, f"{w}.material.eps", e2, e2 >= 0.0, "eps'' must be >= 0")
        if "orientation_rad" in t:
            _num_rule(rng_, f"{w}.orientation_deg", t["orientation_rad"], True, "")
        sm = t.get("scattering_matrix")
        if sm is not None:
            flat = [sm[0][0], sm[0][1], sm[1][0], sm[1][1]]
            if not all(math.isfinite(z.real) and math.isfinite(z.imag) for z in flat):
                rng_.append(ConfigError(f"{w}.scattering_matrix", "non_finite", "", sm))
            else:
                peak = max(abs(z) for z in flat)
                if peak == 0.0:
                    degen.append(ConfigError(f"{w}.scattering_matrix", "degenerate_parameter", "all elements zero", sm))
                elif abs(sm[0][1] - sm[1][0]) > RECIPROCITY_REL * peak:
                    nonrec.append(ConfigError(f"{w}.scattering_matrix", "non_reciprocal",
                                              "S_hv != S_vh (BSA reciprocity)", sm))
        # key combinations
        if t["kind"] == "surface":
            if "sigma0_db" in t and sc is not None:
                conf.append(ConfigError(f"{w}.scattering", "conflicting_fields", "sigma0_db and scattering", sc))
            if "sigma0_db" not in t and sc is None:
                miss.append(ConfigError(f"{w}.sigma0_db", "missing_required", "sigma0_db or scattering"))
            if sc is not None and mt is None:
                miss.append(ConfigError(f"{w}.material", "missing_required", "scattering needs material"))
            if mt is not None and sc is None:
                miss.append(ConfigError(f"{w}.scattering", "missing_required", "material needs scattering"))
        if mt is not None:
            if "name" in mt and "eps" in mt:
                conf.append(ConfigError(f"{w}.material", "conflicting_fields", "name and eps", mt))
            if "name" not in mt and "eps" not in mt:
                miss.append(ConfigError(f"{w}.material.name", "missing_required", "name or eps"))
            for sub in ("soil", "water"):
                if mt.get("name") == sub and sub not in mt:
                    miss.append(ConfigError(f"{w}.material.{sub}", "missing_required", f"{sub} parameters"))
        if sc is not None and sc["model"] == "spm":
            for f in ("corr_length_m", "correlation"):
                if f not in sc:
                    miss.append(ConfigError(f"{w}.scattering.{f}", "missing_required", "spm needs it"))
        if pol is None and (sc is not None or sm is not None or "orientation_rad" in t):
            miss.append(ConfigError("radar.polarization", "missing_required",
                                    f"target {t['id']} uses polarimetric fields"))
        if "orientation_rad" in t and t.get("shape") != "dihedral":
            unk.append(ConfigError(f"{w}.orientation_deg", "unknown_key", "orientation only for dihedral"))
        # model validity
        if bragg and mt is not None:                      # P1-5: only the Bragg incidence range [20, 70] deg
            rng_t = derived.face_incidence_rad.get(t["id"])
            lo, hi = INCIDENCE_DEG["bragg_wind"]
            if rng_t is not None and (rng_t[0] < math.radians(lo) * (1 - 1e-12)
                                      or rng_t[1] > math.radians(hi) * (1 + 1e-12)):
                valid.append(ConfigError(f"{w}.scattering", "model_out_of_validity",
                                         f"face {t['id']}: theta_loc [{math.degrees(rng_t[0]):.3f}, "
                                         f"{math.degrees(rng_t[1]):.3f}] deg outside [{lo}, {hi}]", rng_t))
            continue
        if sc is not None and mt is not None:
            s = sc["rms_height_m"]
            if not (math.isfinite(s) and s > 0.0):
                continue
            ks = k * s
            name = mt.get("name", "user")
            if sc["model"] == "spm":
                if ks >= SPM_KS_MAX * (1 - 1e-12):               # boundary rejects (< comparison)
                    valid.append(ConfigError(f"{w}.scattering", "model_out_of_validity", f"spm ks = {ks:.4g} >= 0.3",
                                             ks))
                l = sc.get("corr_length_m")
                if sc.get("correlation") == "gaussian" and l is not None and l > 0.0 \
                        and math.sqrt(2.0) * s / l >= SPM_KS_MAX * (1 - 1e-12):
                    valid.append(ConfigError(f"{w}.scattering", "model_out_of_validity",
                                             f"spm rms slope sqrt(2) s/l = {math.sqrt(2.0) * s / l:.4g} >= 0.3", l))
            else:
                if not OH_KS[0] * (1 - 1e-12) <= ks <= OH_KS[1] * (1 + 1e-12):   # boundaries pass
                    valid.append(ConfigError(f"{w}.scattering", "model_out_of_validity",
                                             f"oh ks = {ks:.4g} not in [0.1, 6]", ks))
                if name != "soil":
                    valid.append(ConfigError(f"{w}.scattering", "model_out_of_validity",
                                             f"oh needs material soil, got {name}", name))
            rng_t = derived.face_incidence_rad.get(t["id"])
            lo, hi = INCIDENCE_DEG[sc["model"]]
            if rng_t is not None and (rng_t[0] < math.radians(lo) * (1 - 1e-12)
                                      or rng_t[1] > math.radians(hi) * (1 + 1e-12)):
                valid.append(ConfigError(f"{w}.scattering", "model_out_of_validity",
                                         f"face {t['id']}: theta_loc [{math.degrees(rng_t[0]):.3f}, "
                                         f"{math.degrees(rng_t[1]):.3f}] deg outside [{lo}, {hi}]", rng_t))
    return rng_ + conf + miss + unk + nonrec + degen + valid


def _p12_warnings(V, derived: DerivedQuantities) -> list:
    """P1-2 warnings (Q-28): DIELECTRIC_EXTRAPOLATED, OH_KL_OUTSIDE_DATA, OH_MV_OUTSIDE_DATA, OH_LOW_INCIDENCE."""
    f_c = V["radar.f_c_hz"].value
    k = 2.0 * math.pi * f_c / C0
    out = []
    items = list(V["scene.targets"].value)
    for t in V["scene.targets"].value:                       # P1-1: the faces of mesh targets
        if mesh.is_mesh(t):
            items += [{**s, "id": fid} for _, fid, s in mesh.mesh_surfaces(t)]
    for t in items:
        sc, mt = t.get("scattering"), t.get("material")
        if sc is None or mt is None:
            continue
        name = mt.get("name")
        if name == "soil" and (f_c < 1.4e9 or f_c > 10e9):
            out.append(("DIELECTRIC_EXTRAPOLATED", f"target {t['id']}: soil (Hallikainen rows 1.4-10 GHz) at "
                                                   f"f_c = {f_c / 1e9:.4g} GHz"))
        if name == "water":
            S, T = mt["water"]["salinity_ppt"], mt["water"]["temp_c"]
            if f_c >= 8e9 or (S > 0.0 and not 4.0 <= S <= 35.0) or not 5.0 <= T <= 30.0:
                out.append(("DIELECTRIC_EXTRAPOLATED", f"target {t['id']}: water (Klein-Swift fit 1.43 GHz, "
                                                       f"S 4-35 ppt, T 5-30 C) at f_c = {f_c / 1e9:.4g} GHz, "
                                                       f"S = {S}, T = {T}"))
        if sc["model"] != "oh":
            continue
        l = sc.get("corr_length_m")
        if l is not None and not OH_KL_DATA[0] <= k * l <= OH_KL_DATA[1]:
            out.append(("OH_KL_OUTSIDE_DATA", f"target {t['id']}: kl = {k * l:.4g} outside [2.6, 19.7]"))
        if name == "soil" and not OH_MV_DATA[0] <= mt["soil"]["mv"] <= OH_MV_DATA[1]:
            out.append(("OH_MV_OUTSIDE_DATA", f"target {t['id']}: m_v = {mt['soil']['mv']} outside [0.09, 0.31]"))
        rng_t = derived.face_incidence_rad.get(t["id"]) or derived.mesh_face_incidence_rad.get(t["id"])
        if rng_t is not None and rng_t[0] < math.radians(OH_LOW_INCIDENCE_DEG) * (1 - 1e-12):
            out.append(("OH_LOW_INCIDENCE", f"target {t['id']}: theta_loc min = {math.degrees(rng_t[0]):.3f} deg "
                                            f"< 20 deg"))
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
    if isinstance(v, (complex, np.complexfloating)):      # P1-2: complex as [re, im]
        c = complex(v)
        return [0.0 if c.real == 0.0 else c.real, 0.0 if c.imag == 0.0 else c.imag]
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
                    backend: str | None = None, turbulence_rng=None) -> ValidatedConfig:
    """UF-01-06: load -> normalize -> derive -> check -> hash; returns a frozen ValidatedConfig."""
    if not isinstance(schema, ConfigSchema):
        raise ConfigError(None, "invalid_schema", f"type {type(schema).__name__}")
    raw = load_config_source(config)
    normalized = normalize_config(raw, schema)
    base_dir = Path(config).parent if isinstance(config, (str, Path)) else None
    from . import platform as p21
    p21.check_p21_rules(normalized)                    # UF-01-13 (P2-1): combinations, attitude sources, 50 km
    from .atmosphere import check_atmosphere_rules
    check_atmosphere_rules(normalized)                 # UF-01-14 (P2-2): compensation key, rain polarization
    curv = bool(normalized.get("scene.earth_curvature") and normalized["scene.earth_curvature"].value)
    frame = p21.frame_of(normalized)
    mesh_refs = p21.file_mesh_refs(normalized, base_dir) if curv else None        # file meshes (3-Gate A3)
    scene_n = p21.curvature_view(normalized, frame, mesh_refs) if curv else normalized       # UF-03-28 (P2-1)
    meshes, mesh_warnings = mesh.load_mesh_sources(scene_n["scene.targets"].value, base_dir)       # P1-1, UF-01-09
    geo_scene = geo.build_geo_scene(normalized, base_dir)                                           # P1-4, IF-11
    if geo_scene is not None:
        meshes = {**meshes, geo_scene.geo_id: geo_scene.terrain}
    W = geo.expanded_values(scene_n, geo_scene)         # the scene as consumers see it; config_hash stays on `normalized`
    # (P1-5: volume targets are expanded into their ground surface + a volume sub-mapping in the same view)
    if curv:                                # P2-1: the moved grid-centre plane and the curved grid's height span
        W = p21.curvature_grid_view(W, normalized, frame)
    mesh.check_mesh_structure(W, meshes)                                                            # UF-01-10
    fs = None
    if normalized["platform.mode"].value == "flight_plan":                                          # P2-1, P21-D2
        fs = p21.generate_flight(normalized, turbulence_rng)
    seed = normalized["run.seed"].value
    try:
        derived = compute_derived_quantities(W, meshes, fs, p21.judgement_points(normalized, frame if curv else None)
                                             if fs is not None else None, earth_curvature=curv)
    except TrajectoryError as exc:          # UF-02-11/12 in the beam-centre rule (3-Gate 2026-12-19, A2)
        if fs is None:
            raise
        raise ConfigError(p21.KEY, "out_of_range", f"{exc.detail} (t_s={exc.t_s}, run.seed={seed})") from exc
    except ConfigError as exc:              # side, window and pulse-count rules on the generated flight (A7)
        if fs is None:
            raise
        detail = exc.detail.removeprefix(f"[{exc.violated_rule}]").strip()
        raise ConfigError(exc.key, exc.violated_rule, f"{detail} (run.seed={seed})", exc.value) from exc
    if fs is not None:
        W = p21.flight_view(W, fs, derived.t0_pulse_s, derived.n_pulses, normalized["radar.prf_hz"].value)[0]
    if curv:
        derived = dataclasses.replace(derived, earth_curvature=True, curvature_mesh_refs=mesh_refs or None)
    if geo_scene is not None:
        derived = dataclasses.replace(derived, geo_scene=geo_scene)
    vol.check_volume_water_rules(normalized, derived)          # UF-01-12 (P1-5): before the generic rules
    if vol.has_volume(normalized["scene.targets"].value) or (
            geo_scene is not None and geo_scene.land_cover is not None):
        derived = dataclasses.replace(derived, volume_cell_m2=derived.density_cell_slant_m2)
    try:
        warnings = check_config_rules(W, derived, backend)
    except ConfigError as exc:
        if fs is None:
            raise
        short = ""
        if exc.violated_rule == "echo_exceeds_pri":
            prf = normalized["radar.prf_hz"].value
            m = (2.0 * derived.r_max_m / C0 + normalized["radar.pulse_width_s"].value - 1.0 / prf) * C0 / 2.0
            short = f", short by {m:.3f} m"
        detail = exc.detail.removeprefix(f"[{exc.violated_rule}]").strip()
        raise ConfigError(exc.key, exc.violated_rule, f"{detail} (run.seed={seed}{short})", exc.value) from exc
    mesh.check_mesh_rules(W, derived)
    geo.check_geo_rules(normalized, derived)                                                        # UF-01-11
    warnings = list(warnings) + mesh_warnings
    return ValidatedConfig(values=normalized, derived=derived, config_hash=compute_config_hash(normalized),
                           warnings=tuple(warnings))


def run_log_from(vc: ValidatedConfig) -> RunLog:
    log = RunLog()
    log.extend(vc.warnings)
    return log
