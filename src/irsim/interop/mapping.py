"""IF-12 coefficient mapping.

UF-12-03 load_mapping_file   UF-12-04 resolve_parts   UF-12-05 derive_part_materials
UF-12-06 aggregate_face_temperature

3D files carry material ids and part conditions only; the numbers live in the material DB.
"""
from __future__ import annotations

import copy
import fnmatch
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from radarsim import errors as _rs
from radarsim.config.validate import load_config_source
from radarsim.trace import traced

from ..errors import ConfigError, IrRunLog, translate_radarsim_error
from ..types import AIR_BASE_K, AIR_OFFSET_MAX_K, encode_air, is_air, parse_air
from ..scene.materials import _yaml_files

CONDITION_KEYS = ("material", "temperature_k", "thickness_m", "back", "material_map")
BACK_TYPES = ("adiabatic", "fixed_temp", "convective", "heat_flux", "exposed")
ORIGINS = ("node_tag", "material_tag", "mapping", "config", "alias", "default")
FLAT_TAG_KEYS = {"irsim_material": "material", "irsim_temperature_k": "temperature_k",
                 "irsim_thickness_m": "thickness_m", "irsim_back": "back"}


def collect_tag_props(props, where: str) -> dict | None:
    """Custom properties (glTF extras, Blender/FBX user properties) → an unvalidated part condition or None.

    ``irsim`` is an object or a JSON string; the flat keys irsim_material, irsim_temperature_k,
    irsim_thickness_m and irsim_back (a type name or JSON) add to it. Blender writes flat string and number
    properties as they are, so a model exported straight from Blender carries its tags (REQ-025).
    """
    if not isinstance(props, dict):
        return None
    tag = {}
    if "irsim" in props:
        raw = props["irsim"]
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ConfigError(f"{where}.irsim", "parse_error", str(exc), props["irsim"]) from exc
        if not isinstance(raw, dict):
            raise ConfigError(f"{where}.irsim", "type_mismatch", "expected an object", raw)
        tag.update(raw)
    for key, name in FLAT_TAG_KEYS.items():
        if key not in props:
            continue
        v = props[key]
        if name == "back" and isinstance(v, str):
            try:
                v = json.loads(v) if v.strip().startswith("{") else {"type": v.strip()}
            except json.JSONDecodeError as exc:
                raise ConfigError(f"{where}.{key}", "parse_error", str(exc), props[key]) from exc
        if name in tag and tag[name] != v:
            raise ConfigError(f"{where}.{key}", "conflicting_fields", f"irsim.{name} is {tag[name]!r}", v)
        tag[name] = v
    return tag or None


def check_part_condition(cond, where: str, need_material: bool = True, base_dir=None) -> dict:
    """Validate a part condition {material, temperature_k?, thickness_m?, back?, material_map?}; returns a copy.

    A relative material_map image is taken relative to base_dir (the file that declares it) when given.
    """
    if not isinstance(cond, dict):
        raise ConfigError(where, "type_mismatch", "expected a mapping")
    out = {}
    for name, v in cond.items():
        k = f"{where}.{name}"
        if name not in CONDITION_KEYS:
            raise ConfigError(k, "unknown_key", "")
        if name == "material":
            if not isinstance(v, str) or not v:
                raise ConfigError(k, "type_mismatch", repr(v), v)
            out[name] = v
        elif name == "material_map":
            if not isinstance(v, dict) or not isinstance(v.get("image"), str) or not isinstance(v.get("lut"), dict):
                raise ConfigError(k, "type_mismatch", "expected {image: path, lut: {value: material}}")
            mm = copy.deepcopy(dict(v))
            if base_dir is not None and not Path(mm["image"]).is_absolute():
                mm["image"] = str(Path(base_dir) / mm["image"])
            out[name] = mm
        elif name == "back":
            if not isinstance(v, dict) or v.get("type") not in BACK_TYPES:
                raise ConfigError(k, "invalid_choice", repr(v), v)
            out[name] = copy.deepcopy(dict(v))
        elif name == "temperature_k" and parse_air(v) is not None:          # REQ-027 "air[+-N]"
            off = parse_air(v)
            if abs(off) > AIR_OFFSET_MAX_K:
                raise ConfigError(k, "out_of_range", f"air offset {off:+g} K", v)
            out[name] = encode_air(off)
        else:
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
                raise ConfigError(k, "type_mismatch", repr(v), v)
            f = float(v)
            if name == "temperature_k" and is_air(f) and abs(f - AIR_BASE_K) <= AIR_OFFSET_MAX_K:
                out[name] = f                                         # already encoded by config validation
                continue
            if (name == "temperature_k" and not 150.0 <= f <= 2000.0) or (name == "thickness_m" and f < 1e-4):
                raise ConfigError(k, "out_of_range", f"{f}", f)
            out[name] = f
    if need_material and "material" not in out:
        raise ConfigError(f"{where}.material", "missing_required", "")
    if "material_map" in out and ("thickness_m" in out or "back" in out):
        raise ConfigError(f"{where}.material_map", "conflicting_fields", "material_map with thickness_m or back")
    return out


# ------------------------------------------------------------------ UF-12-03
@dataclass(frozen=True)
class MapRule:
    kind: str            # node | material
    pattern: str
    exact: bool
    condition: dict


@dataclass(frozen=True)
class IrMap:
    rules: tuple
    unmapped: str = "error"
    default_material: str | None = None
    path: str = ""


@traced("irsim.interop.load_mapping_file")
def load_mapping_file(mapping_path, model_sha256: str | None, log: IrRunLog) -> IrMap:
    """Read an *.irmap.yaml mapping file (UF-12-03)."""
    key = "mapping_path"
    p = Path(mapping_path)
    try:
        doc = load_config_source(p)
    except _rs.RadarSimError as exc:
        err = translate_radarsim_error(exc)
        if isinstance(err, ConfigError):
            raise ConfigError(key, err.violated_rule, f"{p}: {exc.detail}") from exc
        raise err from exc
    for name in doc:
        if name not in ("irmap_version", "model", "parts", "unmapped", "default_material"):
            raise ConfigError(f"{key}.{name}", "unknown_key", str(p))
    if doc.get("irmap_version") != 1:
        raise ConfigError(f"{key}.irmap_version", "out_of_range", repr(doc.get("irmap_version")))
    model = doc.get("model") or {}
    if not isinstance(model, dict) or any(k not in ("path", "sha256", "units", "up_axis") for k in model):
        raise ConfigError(f"{key}.model", "unknown_key", str(p))
    if model.get("sha256") and model_sha256 and model["sha256"] != model_sha256:
        log.warn("MAPPING_MODEL_CHANGED", f"{p.name}: model sha256 differs from the mapping file")
    parts = doc.get("parts") or []
    if not isinstance(parts, list):
        raise ConfigError(f"{key}.parts", "type_mismatch", "expected a list")
    rules = []
    for i, r in enumerate(parts):
        where = f"{key}.parts[{i}]"
        if not isinstance(r, dict):
            raise ConfigError(where, "type_mismatch", "expected a mapping")
        match = r.get("match")
        if not isinstance(match, dict) or len(match) != 1 or next(iter(match)) not in ("node", "material"):
            raise ConfigError(f"{where}.match", "shape_mismatch", "exactly one of node, material")
        kind, pattern = next(iter(match.items()))
        cond = check_part_condition({k: v for k, v in r.items() if k != "match"}, where, base_dir=p.parent)
        rules.append(MapRule(kind, str(pattern), not any(c in str(pattern) for c in "*?["), cond))
    unmapped = doc.get("unmapped", "error")
    if unmapped not in ("error", "warn_default"):
        raise ConfigError(f"{key}.unmapped", "invalid_choice", repr(unmapped), unmapped)
    default = doc.get("default_material")
    if unmapped == "warn_default" and not default:
        raise ConfigError(f"{key}.default_material", "missing_required", "unmapped = warn_default")
    return IrMap(tuple(rules), unmapped, default, str(p))


def load_material_aliases(paths) -> list:
    """Top-level `aliases` lists of the material DB files: {simready_base, simready_coating?, material}."""
    out = []
    for path in _yaml_files(paths):
        if path.suffix.lower() not in (".yaml", ".yml"):
            continue
        doc = load_config_source(path)
        for i, a in enumerate(doc.get("aliases") or []):
            if not isinstance(a, dict) or not a.get("simready_base") or not a.get("material"):
                raise ConfigError(f"{path.name}.aliases[{i}]", "missing_required", "simready_base and material")
            out.append({"simready_base": a["simready_base"], "simready_coating": a.get("simready_coating"),
                        "material": a["material"]})
    return out


def load_name_hints(paths) -> list:
    """Top-level ``name_hints`` lists of the material DB files: [{pattern, material}] in file order (REQ-026).

    pattern is an fnmatch pattern matched case-insensitively against a material or node name. Hints only
    suggest (mapping-file drafts, the Blender add-on); a run never uses them.
    """
    out = []
    for path in _yaml_files(paths):
        if path.suffix.lower() not in (".yaml", ".yml"):
            continue
        doc = load_config_source(path)
        for i, h in enumerate(doc.get("name_hints") or []):
            where = f"{path.name}.name_hints[{i}]"
            if not isinstance(h, dict) or not isinstance(h.get("pattern"), str) or not h["pattern"] \
                    or not isinstance(h.get("material"), str) or not h["material"]:
                raise ConfigError(where, "missing_required", "pattern and material (strings)")
            out.append({"pattern": h["pattern"].lower(), "material": h["material"]})
    return out


def hint_for(name: str, hints: list) -> str | None:
    """Material id of the first hint whose pattern matches name (case-insensitive), or None."""
    low = str(name).lower()
    for h in hints:
        if fnmatch.fnmatchcase(low, h["pattern"]):
            return h["material"]
    return None


# ------------------------------------------------------------------ UF-12-04
def _rule_hits(rules, kind: str, name: str, where: str):
    hits = [r for r in rules if r.kind == kind and (r.pattern == name if r.exact else fnmatch.fnmatchcase(name, r.pattern))]
    for exact in (True, False):
        level = [r for r in hits if r.exact == exact]
        if len(level) > 1:
            raise ConfigError(where, "ambiguous_mapping",
                              f"{kind} {name!r} matches {[r.pattern for r in level]}", name)
        if level:
            return level[0]
    return None


@traced("irsim.interop.resolve_parts")
def resolve_parts(imported, irmap: IrMap | None, config_parts: dict | None, aliases: list, area_m2,
                  log: IrRunLog, where: str = "scene.objects[0]"):
    """Part condition of every face by source precedence (UF-12-04).

    Returns (face_key str[F], parts {key: condition + origin}, report [{part, origin, material, area_m2}]).
    A face decided by a node-level source gets its node path as key, otherwise its part key.
    """
    raw = imported.raw
    nodes = imported.node_path or ("",) * raw.faces.shape[0]
    area = np.asarray(area_m2, dtype=np.float64)
    rules = irmap.rules if irmap is not None else ()
    decided: dict = {}
    face_key = np.empty(raw.faces.shape[0], dtype=object)
    pair_of = {}
    for i, pair in enumerate(zip(nodes, raw.usemtl)):
        pair_of.setdefault(pair, []).append(i)
    defaulted = 0.0
    for (node, part), faces in pair_of.items():
        cond = origin = None
        key = part
        if node in imported.node_tags and "material" in imported.node_tags[node]:
            cond, origin, key = imported.node_tags[node], "node_tag", node
        elif part in imported.material_tags and "material" in imported.material_tags[part]:
            cond, origin = imported.material_tags[part], "material_tag"
        else:
            r = _rule_hits(rules, "node", node, f"{where}.mapping_path") if node else None
            if r is not None:
                cond, origin, key = r.condition, "mapping", node
            else:
                r = _rule_hits(rules, "material", part, f"{where}.mapping_path")
                if r is not None:
                    cond, origin = r.condition, "mapping"
                elif config_parts and part in config_parts:
                    cond, origin = config_parts[part], "config"
                elif part in imported.aliases:
                    base, coat = imported.aliases[part]
                    hit = [a for a in aliases if a["simready_base"] == base and a.get("simready_coating") == coat]
                    hit = hit or [a for a in aliases if a["simready_base"] == base and not a.get("simready_coating")]
                    if hit:
                        cond, origin = {"material": hit[0]["material"]}, "alias"
                        log.warn("MATERIAL_FROM_ALIAS", f"{part!r}: {base}/{coat} → {hit[0]['material']}")
        if cond is None and irmap is not None and irmap.unmapped == "warn_default":
            cond, origin = {"material": irmap.default_material}, "default"
            defaulted += float(area[faces].sum())
        if cond is None:
            raise ConfigError(f"{where}.parts", "unmapped_part", f"part {part!r} (node {node!r}) has no mapping", part)
        # node-level condition fields fill in what the material-level source leaves out (temperature, thickness)
        merged = dict(cond)
        if origin != "node_tag" and node in imported.node_tags:
            merged.update({k: v for k, v in imported.node_tags[node].items() if k != "material"})
            key = node if len(merged) != len(cond) else key
        prev = decided.get(key)
        entry = {**merged, "origin": origin}
        if prev is not None and prev != entry:
            raise ConfigError(f"{where}.parts", "ambiguous_mapping", f"key {key!r} has two conditions", key)
        decided[key] = entry
        face_key[faces] = key
    if defaulted > 0:
        log.warn("UNMAPPED_PARTS_DEFAULTED", f"{defaulted / area.sum():.1%} of the area uses {irmap.default_material!r}")
    report = []
    keys = face_key.astype(str)
    for k, c in decided.items():
        report.append({"part": k, "origin": c["origin"], "material": c["material"],
                       "area_m2": float(area[keys == k].sum())})
    return keys, decided, report


# ------------------------------------------------------------------ UF-12-05
def _condition_id(cond: dict) -> str:
    bits = []
    if "thickness_m" in cond:
        bits.append(f"thickness_m={cond['thickness_m']:g}")
    if "back" in cond:
        bits.append("back=" + json.dumps(cond["back"], sort_keys=True, separators=(",", ":")))
    return ",".join(bits)


@traced("irsim.interop.derive_part_materials")
def derive_part_materials(parts: dict, records: dict, where: str = "scene.objects[0]"):
    """Derived material records for parts that change thickness or back condition (UF-12-05).

    Returns (records incl. derived, part key → material name). Original records are not modified.
    """
    out = dict(records)
    part_mat = {}
    for key, cond in parts.items():
        name = cond["material"]
        if name not in records:
            raise ConfigError(f"{where}.parts.{key}.material", "unknown_material", f"{name!r} is not in the material DB",
                              name)
        cid = _condition_id(cond)
        if not cid:
            part_mat[key] = name
            continue
        base = records[name]
        if base.get("thermal") is None:
            raise ConfigError(f"{where}.parts.{key}", "missing_required", f"{name!r} has no thermal section")
        new_id = f"{name}@{cid}"
        if new_id not in out:
            rec = copy.deepcopy(base)
            rec["id"] = new_id
            th = rec["thermal"]
            if "thickness_m" in cond:
                th["layers"][0]["thickness_m"] = cond["thickness_m"]
            if "back" in cond:
                th["back"] = copy.deepcopy(cond["back"])
            th["source"] = f"{th.get('source')}; derived from {name!r} for part {key!r}: {cid}"
            out[new_id] = rec
        part_mat[key] = new_id
    return out, part_mat


# ------------------------------------------------------------------ UF-12-06
@traced("irsim.interop.aggregate_face_temperature")
def aggregate_face_temperature(t_frames_k, mesh, n_src: tuple) -> np.ndarray:
    """Area-weighted mean temperature per source face of every object, objects concatenated (UF-12-06).

    t_frames_k: [K, N_f] thermal result (facets 0 … F−1 are the mesh faces). Missing faces are NaN.
    """
    t = np.asarray(t_frames_k, dtype=np.float64)[:, :mesh.n_faces]
    offsets = np.concatenate([[0], np.cumsum(n_src)]).astype(np.int64)
    col = offsets[np.asarray(mesh.object_idx, dtype=np.int64)] + np.asarray(mesh.src_face, dtype=np.int64)
    n = int(offsets[-1])
    w = np.zeros(n)
    np.add.at(w, col, mesh.area_m2)
    acc = np.zeros((t.shape[0], n))
    for k in range(t.shape[0]):
        np.add.at(acc[k], col, t[k] * mesh.area_m2)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.where(w > 0, acc / np.where(w > 0, w, 1.0), np.nan)
    return out.astype(np.float32)
