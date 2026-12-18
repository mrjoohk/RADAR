"""Place handoff assets in a scene from a layout file (UF-12-19, REQ-028).

    irsim-map layout LAYOUT.yaml [--base CONFIG.yaml] [-o OUT.yaml] [--fit-ground]

A layout names a handoff project folder (assets/<id>/export/<id>.glb and assets/<id>/asset.json, the Blender
handoff kit layout) and lists placements: fixed ones (at_m, yaw_deg) and scattered ones (a polygon, a count and a
seed). Each asset's footprint is the x-y rectangle of asset.json dimensions_m around its origin (bottom centre),
turned by its yaw. The result is a run config: the base config with the placed assets appended to scene.objects.
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import numpy as np

from radarsim import errors as _rs
from radarsim.config.validate import load_config_source

from ..errors import ConfigError, translate_radarsim_error

TRIES_PER_ITEM = 200
GROUND_MARGIN_M = 5.0
_PLACE_KEYS = {"asset", "id", "at_m", "yaw_deg", "scatter", "enclosure"}
_ENCLOSURE_KEYS = {"air_changes_per_hour", "h_inside_wm2k", "parts"}
_SCATTER_KEYS = {"polygon_m", "count", "seed", "min_gap_m", "yaw_deg"}


def _load(src, key):
    if isinstance(src, dict):
        return copy.deepcopy(src), None
    p = Path(src)
    try:
        return load_config_source(p), p.parent
    except _rs.RadarSimError as exc:
        err = translate_radarsim_error(exc)
        if isinstance(err, ConfigError):
            raise ConfigError(key, err.violated_rule, f"{p}: {exc.detail}") from exc
        raise err from exc


def footprint(dims_xy, at, yaw_deg) -> np.ndarray:
    """Corners [4, 2] (counter-clockwise) of a dims_xy rectangle centred at `at`, turned by yaw_deg."""
    hx, hy = 0.5 * float(dims_xy[0]), 0.5 * float(dims_xy[1])
    c, s = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    local = np.array([[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]])
    return local @ np.array([[c, s], [-s, c]]) + np.asarray(at, dtype=np.float64)


def _grow(rect: np.ndarray, d: float) -> np.ndarray:
    """The rectangle with every side pushed out by d."""
    if d <= 0:
        return rect
    centre = rect.mean(axis=0)
    ex, ey = rect[1] - rect[0], rect[3] - rect[0]
    ux, uy = ex / np.linalg.norm(ex), ey / np.linalg.norm(ey)
    hx, hy = 0.5 * np.linalg.norm(ex) + d, 0.5 * np.linalg.norm(ey) + d
    return np.array([centre - hx * ux - hy * uy, centre + hx * ux - hy * uy, centre + hx * ux + hy * uy,
                     centre - hx * ux + hy * uy])


def rects_overlap(a: np.ndarray, b: np.ndarray) -> bool:
    """Separating-axis test for two convex quads; touching edges count as overlap."""
    for r in (a, b):
        for i in range(4):
            e = r[(i + 1) % 4] - r[i]
            n = np.array([-e[1], e[0]])
            pa, pb = a @ n, b @ n
            if pa.max() < pb.min() or pb.max() < pa.min():
                return False
    return True


def _inside(poly: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Even-odd point-in-polygon for points [N, 2]."""
    x, y = pts[:, 0], pts[:, 1]
    inside = np.zeros(len(pts), dtype=bool)
    for i in range(len(poly)):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % len(poly)]
        cross = (y0 > y) != (y1 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            xs = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
        inside ^= cross & (x < xs)
    return inside


def _segments_cross(p0, p1, q0, q1) -> bool:
    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2 = orient(q0, q1, p0), orient(q0, q1, p1)
    d3, d4 = orient(p0, p1, q0), orient(p0, p1, q1)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def rect_in_polygon(rect: np.ndarray, poly: np.ndarray) -> bool:
    """All corners inside and no polygon edge crossing a rectangle edge (also right for concave polygons)."""
    if not _inside(poly, rect).all():
        return False
    for i in range(4):
        for j in range(len(poly)):
            if _segments_cross(rect[i], rect[(i + 1) % 4], poly[j], poly[(j + 1) % len(poly)]):
                return False
    return True


def _asset(root: Path, aid: str, key: str):
    """(GLB path, footprint dims (x, y) m, enclosure_parts list | None) of a handoff asset."""
    glb = root / "assets" / aid / "export" / f"{aid}.glb"
    meta = root / "assets" / aid / "asset.json"
    for f in (glb, meta):
        if not f.is_file():
            raise ConfigError(key, "source_unreadable", f"{f}: no such file")
    try:
        doc = json.loads(meta.read_text(encoding="utf-8"))
        dims = doc.get("dimensions_m")
    except (OSError, ValueError) as exc:
        raise ConfigError(key, "source_unreadable", f"{meta}: {exc}") from exc
    if not isinstance(dims, dict) or any(k not in dims for k in ("x", "y")):
        raise ConfigError(f"{key}.dimensions_m", "missing_required", f"{meta}: dimensions_m with x and y")
    xy = (float(dims["x"]), float(dims["y"]))
    if not all(math.isfinite(v) and v > 0 for v in xy):
        raise ConfigError(f"{key}.dimensions_m", "out_of_range", f"{meta}: {xy}")
    parts = doc.get("enclosure_parts")                       # REQ-037: the slots that bound the asset's air
    if parts is not None and not (isinstance(parts, list) and parts and all(isinstance(p, str) for p in parts)):
        raise ConfigError(f"{key}.enclosure_parts", "type_mismatch", f"{meta}: a non-empty list of slot names")
    return glb.resolve(), xy, parts


def place_assets(layout, base=None, fit_ground: bool = False) -> tuple[dict, dict]:
    """(config, report) with the layout's assets appended to the base config's scene.objects (UF-12-19)."""
    lay, lay_dir = _load(layout, "layout")
    for k in lay:
        if k not in ("assets_root", "place"):
            raise ConfigError(f"layout.{k}", "unknown_key", "layout keys: assets_root, place")
    if "assets_root" not in lay or not lay.get("place"):
        raise ConfigError("layout", "missing_required", "assets_root and a non-empty place list")
    root = Path(lay["assets_root"])
    if not root.is_absolute() and lay_dir is not None:
        root = lay_dir / root
    cfg = {} if base is None else _load(base, "base")[0]
    objects = cfg.setdefault("scene", {}).setdefault("objects", [])
    used = {o.get("id") for o in objects}
    placed, fixed_rects, tries, warnings = [], [], {}, []
    counters: dict = {}

    def new_id(asset, given, key):
        if given is None:
            counters[asset] = counters.get(asset, 0) + 1
            given = f"{asset}_{counters[asset]}"
            while given in used:
                counters[asset] += 1
                given = f"{asset}_{counters[asset]}"
        if given in used:
            raise ConfigError(key, "conflicting_fields", f"id {given!r} is used twice")
        used.add(given)
        return given

    enclosures = []

    def add(aid, oid, glb, at, yaw, rect, enclosure=None, asset_parts=None):
        if enclosure is not None and "parts" not in enclosure and asset_parts:
            enclosure = {**enclosure, "parts": list(asset_parts)}          # the asset's own enclosure_parts
        objects.append({"id": oid, "mesh_path": str(glb), "position_m": [float(at[0]), float(at[1]), 0.0],
                        "yaw_deg": float(yaw)})
        placed.append({"id": oid, "asset": aid, "at_m": [float(at[0]), float(at[1])], "yaw_deg": float(yaw),
                       "footprint_m": rect.round(6).tolist()})
        if enclosure is not None:                            # REQ-037: the object's air is an enclosure
            enclosures.append({"object": oid, **enclosure})

    def enclosure_of(e, key):
        enc = e.get("enclosure")
        if enc is None:
            return None
        if not isinstance(enc, dict):
            raise ConfigError(f"{key}.enclosure", "type_mismatch", "a mapping {air_changes_per_hour, ...}")
        for k in enc:
            if k not in _ENCLOSURE_KEYS:
                raise ConfigError(f"{key}.enclosure.{k}", "unknown_key", f"enclosure keys: {sorted(_ENCLOSURE_KEYS)}")
        if "air_changes_per_hour" not in enc:
            raise ConfigError(f"{key}.enclosure.air_changes_per_hour", "missing_required", "air changes per hour")
        return dict(enc)

    entries = list(enumerate(lay["place"]))
    for i, e in entries:                                     # fixed placements first
        key = f"layout.place[{i}]"
        if not isinstance(e, dict):
            raise ConfigError(key, "type_mismatch", "a mapping")
        for k in e:
            if k not in _PLACE_KEYS:
                raise ConfigError(f"{key}.{k}", "unknown_key", f"place keys: {sorted(_PLACE_KEYS)}")
        if "asset" not in e:
            raise ConfigError(f"{key}.asset", "missing_required", "asset id")
        if ("at_m" in e) == ("scatter" in e):
            rule = "conflicting_fields" if "at_m" in e else "missing_required"
            raise ConfigError(key, rule, "give exactly one of at_m and scatter")
        if "scatter" in e:
            continue
        glb, xy, aparts = _asset(root, str(e["asset"]), key)
        at = [float(v) for v in e["at_m"]]
        if len(at) != 2 or not all(math.isfinite(v) for v in at):
            raise ConfigError(f"{key}.at_m", "shape_mismatch", "[x, y] in metres")
        yaw = float(e.get("yaw_deg", 0.0))
        rect = footprint(xy, at, yaw)
        oid = new_id(str(e["asset"]), e.get("id"), f"{key}.id")
        for other, r in fixed_rects:
            if rects_overlap(rect, r):
                raise ConfigError(key, "conflicting_fields", f"footprints of {other!r} and {oid!r} overlap")
        fixed_rects.append((oid, rect))
        add(str(e["asset"]), oid, glb, at, yaw, rect, enclosure_of(e, key), aparts)

    all_rects = [r for _, r in fixed_rects]
    for i, e in entries:                                     # then scattered ones, avoiding everything placed
        if "scatter" not in e:
            continue
        key = f"layout.place[{i}].scatter"
        sc = e["scatter"]
        for k in sc:
            if k not in _SCATTER_KEYS:
                raise ConfigError(f"{key}.{k}", "unknown_key", f"scatter keys: {sorted(_SCATTER_KEYS)}")
        for k in ("polygon_m", "count", "seed"):
            if k not in sc:
                raise ConfigError(f"{key}.{k}", "missing_required", k)
        poly = np.asarray(sc["polygon_m"], dtype=np.float64)
        if poly.ndim != 2 or poly.shape[1] != 2 or len(poly) < 3:
            raise ConfigError(f"{key}.polygon_m", "invalid_polygon", "at least 3 [x, y] vertices")
        count, seed = int(sc["count"]), int(sc["seed"])
        gap = float(sc.get("min_gap_m", 0.0))
        if count < 1 or seed < 0 or not gap >= 0:
            raise ConfigError(key, "out_of_range", f"count {count} ≥ 1, seed {seed} ≥ 0, min_gap_m {gap} ≥ 0")
        yaw_rule = sc.get("yaw_deg", 0.0)
        glb, xy, aparts = _asset(root, str(e["asset"]), f"layout.place[{i}]")
        rng = np.random.default_rng(seed)
        lo, hi = poly.min(axis=0), poly.max(axis=0)
        mine = []
        n_try = 0
        while len(mine) < count and n_try < count * TRIES_PER_ITEM:
            n_try += 1
            at = rng.uniform(lo, hi)
            yaw = float(rng.uniform(0.0, 360.0)) if yaw_rule == "random" else float(yaw_rule)
            rect = footprint(xy, at, yaw)
            if not rect_in_polygon(rect, poly):
                continue
            grown = _grow(rect, 0.5 * gap)
            if any(rects_overlap(grown, _grow(r, 0.5 * gap)) for r in all_rects):
                continue
            mine.append((at, yaw, rect))
            all_rects.append(rect)
        if len(mine) < count:
            raise ConfigError(key, "out_of_range", f"placed {len(mine)} of {count} {e['asset']!r} after {n_try} tries; "
                              "enlarge the polygon or lower count / min_gap_m")
        given = e.get("id")
        ids = [new_id(str(e["asset"]), None if given is None else f"{given}_{k}", f"layout.place[{i}].id")
               for k in range(1, count + 1)]
        enc = enclosure_of(e, f"layout.place[{i}]")
        for oid, (at, yaw, rect) in zip(ids, mine):
            add(str(e["asset"]), oid, glb, at, yaw, rect, enc, aparts)
        tries[f"place[{i}]"] = n_try

    pts = np.concatenate([np.asarray(p["footprint_m"]) for p in placed])
    th = cfg.get("thermal")
    if enclosures:
        if isinstance(th, dict):
            th["enclosures"] = list(th.get("enclosures") or []) + enclosures
        else:
            warnings.append(f"LAYOUT_ENCLOSURE_WITHOUT_THERMAL: {len(enclosures)} enclosures given but the base config "
                            "has no thermal section (P0); they are left out")
    ext = th.get("ground_extent_m") if isinstance(th, dict) else None
    need = [float(pts[:, 0].min()), float(pts[:, 0].max()), float(pts[:, 1].min()), float(pts[:, 1].max())]
    if ext is not None:
        ext = [float(v) for v in ext]
        outside = need[0] < ext[0] or need[1] > ext[1] or need[2] < ext[2] or need[3] > ext[3]
        if outside and fit_ground:
            th["ground_extent_m"] = [min(ext[0], need[0] - GROUND_MARGIN_M), max(ext[1], need[1] + GROUND_MARGIN_M),
                                     min(ext[2], need[2] - GROUND_MARGIN_M), max(ext[3], need[3] + GROUND_MARGIN_M)]
        elif outside:
            warnings.append(f"LAYOUT_OUTSIDE_GROUND: footprints span x {need[0]:.1f}..{need[1]:.1f}, "
                            f"y {need[2]:.1f}..{need[3]:.1f} m; ground_extent_m is {ext} (use --fit-ground)")
    elif fit_ground and isinstance(th, dict):
        th["ground_extent_m"] = [need[0] - GROUND_MARGIN_M, need[1] + GROUND_MARGIN_M,
                                 need[2] - GROUND_MARGIN_M, need[3] + GROUND_MARGIN_M]
    return cfg, {"placed": placed, "scatter_tries": tries, "warnings": warnings}


def write_config(cfg: dict, out) -> Path:
    out = Path(out)
    if out.suffix.lower() == ".json":
        out.write_text(json.dumps(cfg, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        import yaml
        out.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return out
