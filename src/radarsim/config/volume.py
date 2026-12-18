"""IF-01 P1-5 keys (REQ-043 ~ REQ-047): kind volume targets, the bragg_wind scattering model, geo land_cover, the
expanded view and UF-01-12 check_volume_water_rules.

A volume target is normalized as given (it alone enters config_hash). Scene consumers see it expanded in place into a
surface target with the same id, vertices (as polygon_m at z_m = base_z_m) and ground surface fields, plus a "volume"
sub-mapping; the ground is therefore sampled, checked and windowed exactly like that polygon surface (P15-D2).
"""
from __future__ import annotations

import copy
import math

import numpy as np

from ..errors import ConfigError

VOLUME_FIELDS = {"id": True, "kind": True, "vertices": True, "base_z_m": False, "canopy_height_m": True,
                 "extinction_db_per_m": True, "gamma0_db": True, "density": False, "ground": True}
BRAGG_FIELDS = {"model": ("str", "1", True), "u10_m_s": ("float", "m/s", True), "wind_dir_deg": ("float", "deg", True)}
CLASS_KINDS = ("ground", "volume", "water")
H_V_MAX_M = 60.0
KAPPA_MAX_DB = 10.0
GAMMA0_DB_RANGE = (-40.0, 0.0)
U10_RANGE = (2.0, 20.0)
BRAGG_INCIDENCE_DEG = (20.0, 70.0)


def _num(v, key):
    from .mesh import _num as num
    return num(v, key)


def _int(v, key):
    if not isinstance(v, (int, np.integer)) or isinstance(v, (bool, np.bool_)):
        raise ConfigError(key, "type_mismatch", "expected int", v)
    return int(v)


def _volume_params(obj: dict, where: str) -> dict:
    out = {"canopy_height_m": _num(obj["canopy_height_m"], f"{where}.canopy_height_m"),
           "extinction_db_per_m": _num(obj["extinction_db_per_m"], f"{where}.extinction_db_per_m"),
           "gamma0_db": _num(obj["gamma0_db"], f"{where}.gamma0_db"),
           "density": _int(obj.get("density", 10), f"{where}.density")}
    return out


def normalize_bragg_scattering(obj: dict, where: str) -> dict:
    """surface.scattering {model: bragg_wind, u10_m_s, wind_dir_deg} (UF-01-02, P1-5). Ranges are UF-01-12."""
    from .validate import _normalize_sub
    return _normalize_sub(obj, BRAGG_FIELDS, where)


def normalize_volume_target(t: dict, where: str) -> dict:
    """Normalized kind volume target (UF-01-02, P1-5)."""
    from .mesh import _fields, _normalize_surface
    t = copy.deepcopy(t)
    if not isinstance(t.get("id"), str):
        raise ConfigError(f"{where}.id", "missing_required" if "id" not in t else "type_mismatch", "")
    _fields(t, VOLUME_FIELDS, where)
    verts = t["vertices"]
    if not isinstance(verts, (list, tuple)) or len(verts) < 3 or not all(
            isinstance(p, (list, tuple)) and len(p) == 2 for p in verts):
        raise ConfigError(f"{where}.vertices", "type_mismatch", "expected [[x, y], ...] (>= 3)", verts)
    out = {"id": t["id"], "kind": "volume", "vertices": [[_num(c, f"{where}.vertices") for c in p] for p in verts],
           "base_z_m": _num(t.get("base_z_m", 0.0), f"{where}.base_z_m"), **_volume_params(t, where),
           "ground": _normalize_surface(t["ground"], f"{where}.ground")}
    return out


def normalize_land_cover(obj, where: str) -> dict:
    """geo.land_cover {file, canopy_height {file, codes, min_height_m}?, classes {code: class}} (UF-01-02, P1-5)."""
    from .geo import _sub_keys
    from .validate import _normalize_material
    _sub_keys(obj, where, {"file", "canopy_height", "classes"}, {"file", "classes"})
    if not isinstance(obj["file"], str):
        raise ConfigError(f"{where}.file", "type_mismatch", "expected str", obj["file"])
    out = {"file": obj["file"], "classes": {}}
    if "canopy_height" in obj:
        ch = obj["canopy_height"]
        _sub_keys(ch, f"{where}.canopy_height", {"file", "codes", "min_height_m"}, {"file", "codes", "min_height_m"})
        if not isinstance(ch["file"], str):
            raise ConfigError(f"{where}.canopy_height.file", "type_mismatch", "expected str", ch["file"])
        codes = ch["codes"]
        if not isinstance(codes, (list, tuple)) or not codes:
            raise ConfigError(f"{where}.canopy_height.codes", "type_mismatch", "expected a list of class codes", codes)
        hmin = _num(ch["min_height_m"], f"{where}.canopy_height.min_height_m")
        if not hmin > 0.0:
            raise ConfigError(f"{where}.canopy_height.min_height_m", "out_of_range", "must be > 0", hmin)
        out["canopy_height"] = {"file": ch["file"], "codes": [_int(c, f"{where}.canopy_height.codes") for c in codes],
                                "min_height_m": hmin}
    classes = obj["classes"]
    if not isinstance(classes, dict) or not classes:
        raise ConfigError(f"{where}.classes", "type_mismatch", "expected {code: class}", classes)
    for key, cs in classes.items():
        ok = (isinstance(key, int) and not isinstance(key, bool)) or (isinstance(key, str) and key.strip().isascii()
                                                                       and key.strip().isdigit())
        if not ok:                                      # no silent truncation of 10.7 (3-Gate 2026-12-18)
            raise ConfigError(f"{where}.classes", "type_mismatch", f"class code {key!r} is not an integer", key)
        code = int(key)
        w = f"{where}.classes.{code}"
        if not 1 <= code <= 254:
            raise ConfigError(w, "out_of_range", "class codes are 1 .. 254", code)
        if not isinstance(cs, dict) or cs.get("kind") not in CLASS_KINDS:
            raise ConfigError(f"{w}.kind", "invalid_choice", f"kind not in {CLASS_KINDS}", cs)
        if cs["kind"] == "ground":
            _sub_keys(cs, w, {"kind"}, {"kind"})
            out["classes"][code] = {"kind": "ground"}
        elif cs["kind"] == "volume":
            _sub_keys(cs, w, {"kind", "canopy_height_m", "extinction_db_per_m", "gamma0_db", "density"},
                      {"kind", "canopy_height_m", "extinction_db_per_m", "gamma0_db"})
            out["classes"][code] = {"kind": "volume", **_volume_params(cs, w)}
        else:
            _sub_keys(cs, w, {"kind", "u10_m_s", "wind_dir_deg", "material"}, {"kind", "u10_m_s", "wind_dir_deg", "material"})
            out["classes"][code] = {"kind": "water", "u10_m_s": _num(cs["u10_m_s"], f"{w}.u10_m_s"),
                                    "wind_dir_deg": _num(cs["wind_dir_deg"], f"{w}.wind_dir_deg"),
                                    "material": _normalize_material(cs["material"], f"{w}.material")}
    for c in out.get("canopy_height", {}).get("codes", []):
        if c not in out["classes"]:
            raise ConfigError(f"{where}.canopy_height.codes", "missing_required", f"code {c} has no class", c)
    return out


def expand_volume_target(t: dict) -> dict:
    """Surface view of a volume target (scene consumers): same id, polygon_m = vertices at z_m = base_z_m."""
    g = {k: copy.deepcopy(v) for k, v in t["ground"].items() if k != "surface"}
    return {"id": t["id"], "kind": "surface", "polygon_m": copy.deepcopy(t["vertices"]), "z_m": t["base_z_m"], **g,
            "volume": {k: t[k] for k in ("canopy_height_m", "extinction_db_per_m", "gamma0_db", "density")}}


def has_volume(targets) -> bool:
    return any(t.get("kind") == "volume" for t in targets)


# ------------------------------------------------------------------ UF-01-12
def _clip_convex(subject: np.ndarray, clip: np.ndarray) -> np.ndarray:
    """Sutherland-Hodgman: the part of convex polygon `subject` inside CCW convex polygon `clip`."""
    out = subject
    for a, b in zip(clip, np.roll(clip, -1, axis=0)):
        if len(out) == 0:
            break
        inp, out = out, []
        side = lambda p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])  # noqa: E731
        for i in range(len(inp)):
            cur, prv = inp[i], inp[i - 1]
            sc, sp = side(cur), side(prv)
            if sc >= 0.0:
                if sp < 0.0:
                    out.append(prv + (cur - prv) * (sp / (sp - sc)))
                out.append(cur)
            elif sp >= 0.0:
                out.append(prv + (cur - prv) * (sp / (sp - sc)))
        out = np.asarray(out, np.float64).reshape(-1, 2)
    return out


def _area(poly: np.ndarray) -> float:
    if len(poly) < 3:
        return 0.0
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * abs(float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)))


def overlap_area(p: np.ndarray, q: np.ndarray) -> float:
    """Area shared by two simple polygons [m, 2] (ear-clip triangles, pairwise convex clipping); touching edges give 0."""
    from ..scene import _ear_clip, _signed_area
    tri = []
    for poly in (p, q):
        poly = np.asarray(poly, np.float64)
        poly = poly if _signed_area(poly) > 0 else poly[::-1]
        tri.append([poly[list(t)] for t in _ear_clip(poly)])
    total = 0.0
    for ta in tri[0]:
        lo_a, hi_a = ta.min(axis=0), ta.max(axis=0)
        for tb in tri[1]:
            if np.any(tb.max(axis=0) < lo_a) or np.any(tb.min(axis=0) > hi_a):
                continue
            total += _area(_clip_convex(ta, tb))
    return total


def _range(key, v, ok, what):
    if not (math.isfinite(v) and ok):
        raise ConfigError(key, "out_of_range", what, v)


def _check_volume_params(p: dict, w: str) -> None:
    _range(f"{w}.canopy_height_m", p["canopy_height_m"], 0.0 < p["canopy_height_m"] <= H_V_MAX_M, "not in (0, 60] m")
    _range(f"{w}.extinction_db_per_m", p["extinction_db_per_m"], 0.0 < p["extinction_db_per_m"] <= KAPPA_MAX_DB,
           "not in (0, 10] dB/m")
    lo, hi = GAMMA0_DB_RANGE
    _range(f"{w}.gamma0_db", p["gamma0_db"], lo <= p["gamma0_db"] <= hi, "not in [-40, 0] dB")


def _check_bragg(sc: dict, mt: dict | None, w: str) -> None:
    if mt is None or mt.get("name") != "water":
        raise ConfigError(f"{w}.material.name", "invalid_choice", "bragg_wind needs material water",
                          None if mt is None else mt.get("name"))
    if "water" not in mt:                               # salinity and temperature (3-Gate 2026-12-18)
        raise ConfigError(f"{w}.material.water", "missing_required", "water parameters")
    _range(f"{w}.scattering.u10_m_s", sc["u10_m_s"], U10_RANGE[0] <= sc["u10_m_s"] <= U10_RANGE[1], "not in [2, 20] m/s")
    _range(f"{w}.scattering.wind_dir_deg", sc["wind_dir_deg"], 0.0 <= sc["wind_dir_deg"] < 360.0, "not in [0, 360) deg")


def check_volume_water_rules(V, derived) -> None:
    """UF-01-12: volume target ranges, polarization, rough ground, overlap; bragg_wind material, wind, incidence;
    land-cover water/volume classes of the region need polarization. V is the normalized (unexpanded) mapping."""
    targets = V["scene.targets"].value
    pol_cv = V.get("radar.polarization")
    pol = pol_cv.value if pol_cv is not None else None
    polys = []
    for i, t in enumerate(targets):
        w = f"scene.targets[{i}]"
        if t.get("kind") == "volume":
            _check_volume_params(t, w)
            if pol is None:
                raise ConfigError("radar.polarization", "missing_required", f"volume target {t['id']} needs a channel")
            if t["ground"]["surface"] != "rough":
                raise ConfigError(f"{w}.ground.surface", "conflicting_fields", "the ground under a canopy must be rough",
                                  t["ground"]["surface"])
            polys.append((w, t["id"], np.asarray(t["vertices"], np.float64), True))
        elif t.get("kind") == "surface":                  # 2D or 3D polygon: its xy projection (3-Gate 2026-12-18)
            polys.append((w, t["id"], np.asarray(t["polygon_m"], np.float64)[:, :2], False))
    for a in range(len(polys)):
        for b in range(a + 1, len(polys)):
            (wa, ia, pa, va), (wb, ib, pb, vb) = polys[a], polys[b]
            if (va or vb) and overlap_area(pa, pb) > 1e-9:
                raise ConfigError(f"{wa if va else wb}.vertices", "conflicting_fields",
                                  f"volume target overlaps {ib if va else ia}", [ia, ib])
    items = []
    for i, t in enumerate(targets):
        w = f"scene.targets[{i}]"
        if t.get("kind") == "surface":
            items.append((w, t))
        elif t.get("kind") == "volume":
            items.append((f"{w}.ground", t["ground"]))
        elif t.get("kind") in ("building", "mesh", "geo"):
            from .mesh import is_mesh, mesh_surfaces
            if is_mesh(t):
                items.extend((f"{w}{suffix}", s) for suffix, _fid, s in mesh_surfaces(t))
    for w, s in items:
        sc = s.get("scattering")
        if sc is not None and sc.get("model") == "bragg_wind":
            _check_bragg(sc, s.get("material"), w)
    gs = getattr(derived, "geo_scene", None)
    lc = getattr(gs, "land_cover", None) if gs is not None else None
    if lc is not None:
        gi = next(i for i, t in enumerate(targets) if t.get("kind") == "geo" and t.get("land_cover") is not None)
        for code in lc.codes_in_region:
            cs = lc.class_table[code]
            wc = f"scene.targets[{gi}].land_cover.classes.{code}"
            if cs["kind"] == "volume":
                _check_volume_params(cs, wc)
            if cs["kind"] == "water":
                _check_bragg({"u10_m_s": cs["u10_m_s"], "wind_dir_deg": cs["wind_dir_deg"]}, cs["material"], wc)
            if cs["kind"] in ("volume", "water") and pol is None:
                raise ConfigError("radar.polarization", "missing_required",
                                  f"land-cover class {code} ({cs['kind']}) needs a channel")
