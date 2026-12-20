"""IF-01 geo target (P1-4, REQ-037 ~ REQ-040): normalization, the expanded target view and UF-01-11 check_geo_rules.

A geo target is normalized as given (it alone enters config_hash). IF-11 turns it into a GeoScene, which is expanded in
place into a terrain mesh target (id = geo id, group ground) and the building targets of the included buildings. The
expanded list is what every scene consumer sees (P14-D1, P14-D2); ValidatedConfig.values keeps the geo target.
"""
from __future__ import annotations

import copy
import math

import numpy as np

from ..errors import ConfigError
from ..types import ConfigValue, EnuFrame

GEO_FIELDS = {"id": True, "kind": True, "dem": True, "buildings": True, "region": True, "ground": True, "walls": True,
              "roof": True, "height_rule": False, "land_cover": False}        # land_cover: P1-5 (REQ-043)
MAX_REGION_DISTANCE_M = 5000.0


def _num(v, key):
    from .mesh import _num as num
    return num(v, key)


def _sub_keys(obj, where: str, allowed: set, required: set) -> None:
    """A geo sub-mapping: not a mapping -> type_mismatch, extra key -> unknown_key, missing key -> missing_required."""
    if not isinstance(obj, dict):
        raise ConfigError(where, "type_mismatch", f"expected a mapping with {sorted(allowed)}", obj)
    for k in sorted(set(obj) - allowed):
        raise ConfigError(f"{where}.{k}", "unknown_key", "", obj[k])
    for k in sorted(required - set(obj)):
        raise ConfigError(f"{where}.{k}", "missing_required", "")


def normalize_geo_target(t: dict, where: str) -> dict:
    """Normalized geo target (UF-01-02, P1-4)."""
    from .mesh import _fields, _normalize_surface
    t = copy.deepcopy(t)
    if not isinstance(t.get("id"), str):
        raise ConfigError(f"{where}.id", "missing_required" if "id" not in t else "type_mismatch", "")
    _fields(t, GEO_FIELDS, where)
    dem, bld, reg = t["dem"], t["buildings"], t["region"]
    _sub_keys(dem, f"{where}.dem", {"file"}, {"file"})
    _sub_keys(bld, f"{where}.buildings", {"file", "table"}, {"file"})
    _sub_keys(reg, f"{where}.region", {"center_lat_deg", "center_lon_deg", "size_m"},
              {"center_lat_deg", "center_lon_deg", "size_m"})
    for k, v in (("dem.file", dem["file"]), ("buildings.file", bld["file"]), ("buildings.table", bld.get("table", ""))):
        if not isinstance(v, str):
            raise ConfigError(f"{where}.{k}", "type_mismatch", "expected str", v)
    lat = _num(reg["center_lat_deg"], f"{where}.region.center_lat_deg")
    lon = _num(reg["center_lon_deg"], f"{where}.region.center_lon_deg")
    size = reg["size_m"]
    if not isinstance(size, (list, tuple)) or len(size) != 2:
        raise ConfigError(f"{where}.region.size_m", "type_mismatch", "expected [w, h]", size)
    size = [_num(v, f"{where}.region.size_m") for v in size]
    if not (-80.0 <= lat <= 84.0) or not (-180.0 <= lon <= 180.0) or min(size) <= 0.0:
        raise ConfigError(f"{where}.region", "out_of_range", "centre outside UTM latitudes or size <= 0", reg)
    out = {"id": t["id"], "kind": "geo", "dem": {"file": dem["file"]},
           "buildings": {"file": bld["file"], **({"table": bld["table"]} if "table" in bld else {})},
           "region": {"center_lat_deg": lat, "center_lon_deg": lon, "size_m": size},
           "ground": _normalize_surface(t["ground"], f"{where}.ground"),
           "walls": _normalize_surface(t["walls"], f"{where}.walls"),
           "roof": _normalize_surface(t["roof"], f"{where}.roof")}
    if "height_rule" in t:
        hr = t["height_rule"]
        _sub_keys(hr, f"{where}.height_rule", {"floor_m", "default_levels"}, set())
        rule = {}
        if "floor_m" in hr:
            rule["floor_m"] = _num(hr["floor_m"], f"{where}.height_rule.floor_m")
            if rule["floor_m"] <= 0.0:
                raise ConfigError(f"{where}.height_rule.floor_m", "out_of_range", "must be > 0", hr["floor_m"])
        if "default_levels" in hr:
            dl = hr["default_levels"]
            if not isinstance(dl, dict) or not all(isinstance(v, int) and not isinstance(v, bool) and v >= 1
                                                   for v in dl.values()):
                raise ConfigError(f"{where}.height_rule.default_levels", "type_mismatch", "{type: int >= 1}", dl)
            rule["default_levels"] = {str(k): int(v) for k, v in dl.items()}
        out["height_rule"] = rule
    if "land_cover" in t:                                  # P1-5 (REQ-043)
        from .volume import normalize_land_cover
        out["land_cover"] = normalize_land_cover(t["land_cover"], f"{where}.land_cover")
    return out


def frame_of(V) -> EnuFrame:
    """The scene frame exactly as IF-02 builds it (trajectory.build_platform_state)."""
    return EnuFrame(math.degrees(V["frame.lat0_rad"].value), math.degrees(V["frame.lon0_rad"].value), V["frame.h0_m"].value)


def geo_targets(targets) -> list:
    return [(i, t) for i, t in enumerate(targets) if t.get("kind") == "geo"]


def build_geo_scene(V, base_dir=None):
    """GeoScene of the config's geo target (IF-11), None without one. More than one geo target is refused here, before
    any file is read (UF-01-11 rule 1)."""
    gs = geo_targets(V["scene.targets"].value)
    if not gs:
        return None
    if len(gs) > 1:
        raise ConfigError("scene.targets", "conflicting_fields", "at most one geo target", [t["id"] for _, t in gs])
    i, t = gs[0]
    _check_frame_and_region(V, t, f"scene.targets[{i}]")
    from ..geo import assemble_geo_scene
    return assemble_geo_scene(t, frame_of(V), base_dir, where=f"scene.targets[{i}]")


def expand_targets(targets, geo_scene) -> list:
    """Scene targets with the geo target replaced by its terrain mesh target and building targets, and (P1-5) each
    volume target replaced by its ground surface view with a "volume" sub-mapping."""
    from .volume import expand_volume_target, has_volume
    if geo_scene is None and not has_volume(targets):
        return list(targets)
    out = []
    for t in targets:
        if t.get("kind") == "volume":
            out.append(expand_volume_target(t))
            continue
        if t.get("kind") != "geo":
            out.append(t)
            continue
        out.append({"id": t["id"], "kind": "mesh", "groups": {"ground": copy.deepcopy(t["ground"])}, "geo": True,
                    "exclude_xy": [np.asarray(p, np.float64) for p in geo_scene.footprints_xy]})
        out.extend(copy.deepcopy(b) for b in geo_scene.buildings)
    return out


def expanded_values(V, geo_scene):
    """A copy of the normalized mapping whose scene.targets is the expanded list."""
    from .volume import has_volume
    if geo_scene is None and not has_volume(V["scene.targets"].value):
        return V
    W = dict(V)
    cv = V["scene.targets"]
    W["scene.targets"] = ConfigValue(expand_targets(cv.value, geo_scene), cv.unit, cv.defaulted)
    return W


def scene_targets(vc) -> list:
    """Expanded scene targets of a ValidatedConfig. P2-1 (UF-03-05): with earth_curvature the synthetic targets are
    first moved onto the ellipsoid (UF-03-28, geo targets unchanged); without it the list is the former one."""
    targets = vc["scene.targets"]
    if getattr(vc.derived, "earth_curvature", False):
        from ..curvature import move_targets
        from .platform import frame_of
        targets = move_targets(list(targets), frame_of(vc.values), getattr(vc.derived, "curvature_mesh_refs", None))
    return expand_targets(targets, getattr(vc.derived, "geo_scene", None))


# ------------------------------------------------------------------ UF-01-11
def _check_frame_and_region(V, t: dict, where: str) -> None:
    for k in ("frame.lat0_deg", "frame.lon0_deg"):
        cv = V.get(k.replace("_deg", "_rad"))                  # normalized keys are in rad
        if cv is None or cv.defaulted:
            raise ConfigError(k, "missing_required", "a geo target needs the frame written in the config")
    from ..calibration.geodesy import convert_enu_geodetic
    fr = frame_of(V)
    c = convert_enu_geodetic(np.array([[t["region"]["center_lat_deg"], t["region"]["center_lon_deg"], fr.h0_m]]), fr,
                             "to_enu")[0]
    d = math.hypot(c[0], c[1])
    if d > MAX_REGION_DISTANCE_M:
        raise ConfigError(f"{where}.region", "out_of_range", f"region centre {d:.0f} m from the frame origin (> 5 km)",
                          t["region"])


def check_geo_rules(V, derived) -> None:
    """UF-01-11: geo target count, frame, region distance, rough ground, truth_maps needs a geo target."""
    targets = V["scene.targets"].value
    gs = geo_targets(targets)
    if len(gs) > 1:
        raise ConfigError("scene.targets", "conflicting_fields", "at most one geo target", [t["id"] for _, t in gs])
    for i, t in gs:
        _check_frame_and_region(V, t, f"scene.targets[{i}]")
        if t["ground"]["surface"] != "rough":
            raise ConfigError(f"scene.targets[{i}].ground.surface", "conflicting_fields", "the terrain must be rough",
                              t["ground"]["surface"])
    prods = V["output.products"].value
    if "truth_maps" in prods and not gs:
        raise ConfigError("output.products", "missing_required", "truth_maps needs a geo target", list(prods))
