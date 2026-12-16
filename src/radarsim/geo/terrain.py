"""UF-11-04 build_terrain_mesh: DEM cells over the region (and the included building footprints) as an ENU triangle mesh
(REQ-038). Also the terrain-height lookup and the planar polygon helpers that IF-11 shares."""
from __future__ import annotations

import numpy as np

from ..calibration.geodesy import convert_enu_geodetic
from ..errors import ConfigError
from ..types import EnuFrame, GeoRaster, MeshSource
from .utm import from_lonlat, to_lonlat

EPS = 1e-9


# ------------------------------------------------------------------ planar helpers
def _cross(o, a, b):
    return (a[..., 0] - o[..., 0]) * (b[..., 1] - o[..., 1]) - (a[..., 1] - o[..., 1]) * (b[..., 0] - o[..., 0])


def point_in_polygon(pts: np.ndarray, poly: np.ndarray) -> np.ndarray:
    """bool [n]: points inside or on the boundary of a simple polygon [m, 2]."""
    p = np.asarray(pts, np.float64).reshape(-1, 2)
    q = np.asarray(poly, np.float64)
    inside = np.zeros(len(p), bool)
    on = np.zeros(len(p), bool)
    for a, b in zip(q, np.roll(q, -1, axis=0)):
        cond = (a[1] > p[:, 1]) != (b[1] > p[:, 1])
        with np.errstate(divide="ignore", invalid="ignore"):
            xs = (b[0] - a[0]) * (p[:, 1] - a[1]) / (b[1] - a[1]) + a[0]
        inside ^= cond & (p[:, 0] < xs)
        d = b - a
        L2 = d @ d
        t = np.clip(((p - a) @ d) / L2, 0.0, 1.0) if L2 > 0 else np.zeros(len(p))
        on |= np.hypot(*(a + t[:, None] * d - p).T) <= EPS
    return inside | on


def _segments_cross(a, b, c, d) -> bool:
    d1, d2 = _cross(c, d, a), _cross(c, d, b)
    d3, d4 = _cross(a, b, c), _cross(a, b, d)
    if ((d1 > EPS and d2 < -EPS) or (d1 < -EPS and d2 > EPS)) and ((d3 > EPS and d4 < -EPS) or (d3 < -EPS and d4 > EPS)):
        return True
    return False


def polygons_overlap(p: np.ndarray, q: np.ndarray) -> bool:
    """True when two simple polygons share an interior or boundary point."""
    if point_in_polygon(p, q).any() or point_in_polygon(q, p).any():
        return True
    for a, b in zip(p, np.roll(p, -1, axis=0)):
        for c, d in zip(q, np.roll(q, -1, axis=0)):
            if _segments_cross(a, b, c, d):
                return True
    return False


def terrain_height(tri: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """z (float64 [n]) of the terrain triangles [T, 3, 3] under horizontal points [n, 2]; NaN outside the mesh."""
    p = np.asarray(xy, np.float64).reshape(-1, 2)
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    lo, hi = tri[:, :, :2].min(axis=1) - 1e-6, tri[:, :, :2].max(axis=1) + 1e-6
    out = np.full(len(p), np.nan)
    for k, q in enumerate(p):
        cand = np.flatnonzero(np.all((q >= lo) & (q <= hi), axis=1))
        if not cand.size:
            continue
        A, Bv, C, D = a[cand], b[cand], c[cand], det[cand]
        w1 = ((q[0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (C[:, 0] - A[:, 0]) * (q[1] - A[:, 1])) / D
        w2 = ((Bv[:, 0] - A[:, 0]) * (q[1] - A[:, 1]) - (q[0] - A[:, 0]) * (Bv[:, 1] - A[:, 1])) / D
        ok = (w1 >= -1e-9) & (w2 >= -1e-9) & (w1 + w2 <= 1 + 1e-9)
        if ok.any():
            i = np.flatnonzero(ok)[0]
            out[k] = A[i, 2] + w1[i] * (Bv[i, 2] - A[i, 2]) + w2[i] * (C[i, 2] - A[i, 2])
    return out


def region_enu(region: dict, frame: EnuFrame):
    """(centre [2], half sizes [2], square polygon [4, 2]) of a region in the frame's ENU."""
    c = convert_enu_geodetic(np.array([[region["center_lat_deg"], region["center_lon_deg"], frame.h0_m]]), frame,
                             "to_enu")[0, :2]
    h = np.asarray(region["size_m"], np.float64) / 2.0
    sq = np.array([[c[0] - h[0], c[1] - h[1]], [c[0] + h[0], c[1] - h[1]], [c[0] + h[0], c[1] + h[1]],
                   [c[0] - h[0], c[1] + h[1]]])
    return c, h, sq


def posts_to_enu(raster: GeoRaster, rows: np.ndarray, cols: np.ndarray, frame: EnuFrame) -> np.ndarray:
    lon, lat = to_lonlat(raster.post_x[cols], raster.post_y[rows], raster.crs)
    h = raster.heights[rows, cols].astype(np.float64)
    return convert_enu_geodetic(np.column_stack([lat, lon, h]), frame, "to_enu")


def enu_to_crs(xy: np.ndarray, frame: EnuFrame, epsg: int):
    """Raster-CRS coordinates of horizontal ENU points (on the frame height)."""
    p = np.asarray(xy, np.float64).reshape(-1, 2)
    g = convert_enu_geodetic(np.column_stack([p, np.zeros(len(p))]), frame, "to_geodetic")
    return from_lonlat(g[:, 1], g[:, 0], epsg)


# ------------------------------------------------------------------ UF-11-04
def build_terrain_mesh(raster: GeoRaster, region: dict, cover_xy: list, frame: EnuFrame, key: str = "dem.file"):
    """(MeshSource kind geo_dem, dem_index int32 [V, 2], terrain_info) of the DEM cells overlapping the region square or a
    cover polygon (ENU). Cells are not clipped; each gives two counter-clockwise triangles split along (r, c)-(r+1, c+1).

    Raises:
        ConfigError(out_of_range): the region reaches beyond the posts, or a used cell has a nodata post.
    """
    _c, _h, sq = region_enu(region, frame)
    rows_n, cols_n = raster.heights.shape
    px, py = enu_to_crs(sq, frame, raster.crs)
    xmin, xmax = sorted((raster.post_x[0], raster.post_x[-1]))
    ymin, ymax = sorted((raster.post_y[0], raster.post_y[-1]))
    if px.min() < xmin - EPS or px.max() > xmax + EPS or py.min() < ymin - EPS or py.max() > ymax + EPS:
        raise ConfigError("region", "out_of_range", "region reaches beyond the DEM posts", region)
    polys = [sq] + [np.asarray(p, np.float64) for p in cover_xy]
    allx = np.concatenate([enu_to_crs(p, frame, raster.crs)[0] for p in polys])
    ally = np.concatenate([enu_to_crs(p, frame, raster.crs)[1] for p in polys])
    fc = (allx - raster.post_x[0]) / (raster.post_x[1] - raster.post_x[0])       # fractional post indices of the window
    fr = (ally - raster.post_y[0]) / (raster.post_y[1] - raster.post_y[0])
    c0, c1 = max(0, int(np.floor(fc.min())) - 2), min(cols_n - 1, int(np.ceil(fc.max())) + 2)
    r0, r1 = max(0, int(np.floor(fr.min())) - 2), min(rows_n - 1, int(np.ceil(fr.max())) + 2)
    R, C = np.meshgrid(np.arange(r0, r1 + 1), np.arange(c0, c1 + 1), indexing="ij")
    enu = posts_to_enu(raster, R.ravel(), C.ravel(), frame).reshape(R.shape + (3,))
    boxes = [(p.min(axis=0), p.max(axis=0)) for p in polys[1:]]           # bounding boxes: prefilter only
    vid: dict = {}
    verts, index, tris = [], [], []
    n_cells = n_build = 0
    for r in range(r1 - r0):
        for c in range(c1 - c0):
            quad = enu[[r, r + 1, r + 1, r], [c, c, c + 1, c + 1]]
            q2 = quad[:, :2]
            hit_region = polygons_overlap(q2, sq)
            qlo, qhi = q2.min(axis=0), q2.max(axis=0)
            hit_build = any(polygons_overlap(q2, p) for p, (lo, hi) in zip(polys[1:], boxes)
                            if not (np.any(qhi < lo - EPS) or np.any(qlo > hi + EPS)))
            if not (hit_region or hit_build):
                continue
            rr, cc = (r0 + r, r0 + r + 1, r0 + r + 1, r0 + r), (c0 + c, c0 + c, c0 + c + 1, c0 + c + 1)
            vals = raster.heights[list(rr), list(cc)]
            if (raster.nodata is not None and np.any(vals == raster.nodata)) or not np.all(np.isfinite(vals)):
                raise ConfigError(key, "out_of_range", f"nodata in DEM cell (row {r0 + r}, col {c0 + c})")
            n_cells += 1
            n_build += bool(hit_build)
            ids = []
            for k in range(4):
                kk = (rr[k], cc[k])
                if kk not in vid:
                    vid[kk] = len(verts)
                    verts.append(quad[k])
                    index.append(kk)
                ids.append(vid[kk])
            for t in ((ids[0], ids[1], ids[2]), (ids[0], ids[2], ids[3])):
                a, b, cpt = (verts[i] for i in t)
                up = (b[0] - a[0]) * (cpt[1] - a[1]) - (cpt[0] - a[0]) * (b[1] - a[1]) > 0
                tris.append(t if up else (t[0], t[2], t[1]))
    v = np.asarray(verts, np.float64).reshape(-1, 3)
    idx = np.asarray(index, np.int32).reshape(-1, 2)
    hv = raster.heights[idx[:, 0], idx[:, 1]]
    info = {"n_cells": n_cells, "n_triangles": 2 * n_cells, "height_range_m": [float(hv.min()), float(hv.max())],
            "dem_cells_with_buildings": n_build}
    src = MeshSource("geo_dem", v, np.asarray(tris, np.int64).reshape(-1, 3), np.zeros(len(tris), np.int32),
                     ("ground",), sha256=raster.sha256, file=raster.file)
    return src, idx, info
