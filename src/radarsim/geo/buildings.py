"""UF-11-05 resolve_building_heights and UF-11-06 build_building_prisms (REQ-039, Q-43)."""
from __future__ import annotations

import copy
import math

import numpy as np

from ..calibration.geodesy import convert_enu_geodetic
from ..types import BuildingRecord, EnuFrame, GeoBuildingRow, GeoRaster, MeshSource
from .terrain import terrain_height
from .utm import from_lonlat, to_lonlat

MIN_VERTEX_GAP_M = 0.01
DEFAULT_RULE = {"floor_m": 2.8, "default_levels": {"house": 2, "apartments": 15, "other": 3}}


# ------------------------------------------------------------------ UF-11-05
def _positive_float(s):
    try:
        v = float(str(s).strip())
    except ValueError:
        return None
    return v if math.isfinite(v) and v > 0.0 else None


def _positive_int(s):
    t = str(s).strip()
    return int(t) if t.isascii() and t.isdigit() and int(t) > 0 else None    # isascii: '²'.isdigit() is True


def resolve_building_heights(row: GeoBuildingRow, rule: dict):
    """(height_m > 0, height_source, levels | None, reason | None): OSM height, else levels x floor_m, else the default
    number of floors of the building type (other when unknown) x floor_m."""
    floor = float(rule["floor_m"])
    why = []
    if row.height_raw is not None:
        h = _positive_float(row.height_raw)
        if h is not None:
            return h, "osm_height", None, None
        why.append(f"height {row.height_raw!r} not a positive number")
    if row.levels_raw is not None:
        lv = _positive_int(row.levels_raw)
        if lv is not None:
            return lv * floor, "levels", lv, "; ".join(why) or None
        why.append(f"building:levels {row.levels_raw!r} not a positive integer")
    d = rule["default_levels"]
    n = int(d.get(row.building, d["other"])) if row.building is not None else int(d["other"])
    return n * floor, "default", None, "; ".join(why) or None


# ------------------------------------------------------------------ UF-11-06
def _signed_area(p: np.ndarray) -> float:
    return 0.5 * float(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]))


def clean_ring(xy: np.ndarray) -> np.ndarray:
    """Drop the closing vertex and vertices closer than 1 cm to the previous kept one; counter-clockwise."""
    keep = []
    for p in np.asarray(xy, np.float64):
        if not keep or np.hypot(*(p - keep[-1])) >= MIN_VERTEX_GAP_M:
            keep.append(p)
    while len(keep) > 1 and np.hypot(*(keep[-1] - keep[0])) < MIN_VERTEX_GAP_M:
        keep.pop()
    r = np.asarray(keep).reshape(-1, 2)
    return r[::-1].copy() if len(r) >= 3 and _signed_area(r) < 0 else r


def ring_to_enu(ring: np.ndarray, crs: int, frame: EnuFrame) -> np.ndarray:
    lon, lat = to_lonlat(ring[:, 0], ring[:, 1], crs)
    return convert_enu_geodetic(np.column_stack([lat, lon, np.full(len(ring), frame.h0_m)]), frame, "to_enu")[:, :2]


def area_centroid(p: np.ndarray) -> np.ndarray:
    x, y = p[:, 0], p[:, 1]
    xn, yn = np.roll(x, -1), np.roll(y, -1)
    cr = x * yn - xn * y
    a = cr.sum() / 2.0
    if abs(a) < 1e-12:
        return p.mean(axis=0)
    return np.array([((x + xn) * cr).sum(), ((y + yn) * cr).sum()]) / (6.0 * a)


def _edge_terrain_points(tri: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Footprint vertices and the points where its edges cross terrain triangle edges (horizontal)."""
    pts = [p]
    e = tri[:, [0, 1, 1, 2, 2, 0], :2].reshape(-1, 2, 2)
    for a, b in zip(p, np.roll(p, -1, axis=0)):
        d = b - a
        c, f = e[:, 0], e[:, 1]
        g = f - c
        den = d[0] * g[:, 1] - d[1] * g[:, 0]
        ok = np.abs(den) > 1e-12
        t = np.where(ok, ((c[:, 0] - a[0]) * g[:, 1] - (c[:, 1] - a[1]) * g[:, 0]) / np.where(ok, den, 1.0), -1.0)
        s = np.where(ok, ((c[:, 0] - a[0]) * d[1] - (c[:, 1] - a[1]) * d[0]) / np.where(ok, den, 1.0), -1.0)
        m = ok & (t >= 0) & (t <= 1) & (s >= 0) & (s <= 1)
        pts.append(a + t[m, None] * d)
    return np.concatenate(pts)


def prepare_footprints(row: GeoBuildingRow, crs: int, frame: EnuFrame, region_c, region_h, raster: GeoRaster,
                       geo_id: str):
    """[(id, ENU ring | None, holes, reason | None)] of the row's parts whose centroid lies in the region."""
    out = []
    base = f"{geo_id}:b{row.fid}"
    if row.geom_type not in ("Polygon", "MultiPolygon") or not row.parts:
        return [(base, None, 0, "unsupported geometry")]
    xmin, xmax = sorted((raster.post_x[0], raster.post_x[-1]))
    ymin, ymax = sorted((raster.post_y[0], raster.post_y[-1]))
    for k, rings in enumerate(row.parts):
        pid = base if len(row.parts) == 1 else f"{base}_{k}"
        from ..scene import _is_simple
        if not rings or len(rings[0]) == 0:
            out.append((pid, None, 0, "empty polygon"))
            continue
        if not all(np.isfinite(np.asarray(r, np.float64)).all() for r in rings):
            out.append((pid, None, len(rings) - 1, "non-finite vertex"))  # a building reason, not a scene error
            continue
        ring = clean_ring(ring_to_enu(np.asarray(rings[0], np.float64), crs, frame))
        simple = len(ring) >= 3 and _is_simple(ring)
        c = area_centroid(ring) if simple else ring.mean(axis=0)        # a bow-tie has no meaningful area centroid
        if np.any(np.abs(c - region_c) > region_h):
            continue
        if not simple:
            out.append((pid, None, len(rings) - 1, "invalid footprint"))
            continue
        lon, lat = to_lonlat(rings[0][:, 0], rings[0][:, 1], crs)
        dx, dy = from_lonlat(lon, lat, raster.crs)
        if dx.min() < xmin or dx.max() > xmax or dy.min() < ymin or dy.max() > ymax:
            out.append((pid, None, len(rings) - 1, "footprint outside DEM"))
            continue
        out.append((pid, ring, len(rings) - 1, None))
    return out


def build_building_prisms(row: GeoBuildingRow, height: tuple, crs: int, frame: EnuFrame, terrain: MeshSource,
                          region_c, region_h, raster: GeoRaster, geo_id: str, walls: dict, roof: dict):
    """[(building target dict | None, BuildingRecord)] per part of the row whose centroid lies in the region.

    base_z = lowest terrain along the footprint edges, roof_z = max(terrain at the centroid, base_z) + rule height, and the
    building target's height_m = roof_z - base_z."""
    h, src, levels, reason = height
    tri = terrain.vertices_m[terrain.triangles]
    out = []
    for pid, ring, holes, why in prepare_footprints(row, crs, frame, region_c, region_h, raster, geo_id):
        if ring is None:
            out.append((None, BuildingRecord(pid, row.osm_id, row.building, None, None, None, None, None, holes, False,
                                             why)))
            continue
        z = terrain_height(tri, _edge_terrain_points(tri, ring))
        zc = terrain_height(tri, area_centroid(ring)[None])[0]
        if not np.all(np.isfinite(z)) or not np.isfinite(zc):
            out.append((None, BuildingRecord(pid, row.osm_id, row.building, None, None, None, None, None, holes, False,
                                             "footprint outside terrain")))
            continue
        base = float(z.min())
        top = float(max(zc, base) + h)
        tgt = {"id": pid, "kind": "building", "footprint_m": ring.tolist(), "base_z_m": base, "height_m": top - base,
               "walls": [copy.deepcopy(walls) for _ in range(len(ring))], "roof": copy.deepcopy(roof)}
        out.append((tgt, BuildingRecord(pid, row.osm_id, row.building, float(h), src, levels, base, top, holes, True,
                                        reason)))
    return out
