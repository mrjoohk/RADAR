"""IF-12 scene truth maps on the SLC grid (P1-4, REQ-040, P14-D4).

UF-12-01 locate_terrain_points     UF-12-02 test_segment_occlusion     UF-12-03 rasterize_building_layover
UF-12-04 assemble_truth_maps (entry point)          UF-12-05 rasterize_land_cover_truth (P1-5)

Geometry: the straight track L(t) = O + t d (O = position of the processed-aperture centre pulse, d its unit velocity,
taken horizontal). A point X has the zero-Doppler coordinate s(X) = (X - O).d, the range rho(X) = |X - O - s d| and the
zero-Doppler radar position R(X) = O + s d. A pixel (x, y, grid z) images the points with its s and rho.
Independent of IF-10 and of the scattering path: no import of raytracing, scattering, signal, scene or mesh. P1-5: the
land-cover classes come from the IF-11 lookup (geo.landcover, a data reader, P15-D5).
"""
from __future__ import annotations

import numpy as np

from ..errors import TruthMapError
from ..types import BPGrid, TruthMaps

LEGEND = {"0": "none", "1": "ground", "2": "roof", "3": "wall"}
LEGEND_LAND_COVER = {**LEGEND, "4": "vegetation", "5": "water"}
T_EPS = 1e-9                     # segment parameter below which an intersection belongs to the start point
LIFT_M = 1e-6                    # terrain start points are lifted this much before the terrain test
DEDUP_M = 1e-6


class _Track:
    def __init__(self, origin, direction):
        o = np.asarray(origin, np.float64).reshape(3)
        d = np.asarray(direction, np.float64).reshape(3)
        if not (np.all(np.isfinite(o)) and np.all(np.isfinite(d))) or abs(np.linalg.norm(d) - 1.0) > 1e-9:
            raise TruthMapError("geometry", "track origin and unit direction must be finite")
        dh = np.array([d[0], d[1], 0.0])
        if np.linalg.norm(dh) < 1e-6:
            raise TruthMapError("geometry", "vertical track")
        self.o, self.d = o, dh / np.linalg.norm(dh)          # horizontal track (P1-A35)
        self.n = np.cross([0.0, 0.0, 1.0], self.d)          # horizontal, left of the track

    def s(self, X):
        return (np.asarray(X) - self.o) @ self.d

    def rho(self, X):
        X = np.asarray(X, np.float64)
        w = X - self.o - self.s(X)[..., None] * self.d
        return np.linalg.norm(w, axis=-1)

    def radar(self, X):
        return self.o + self.s(X)[..., None] * self.d


def _pixels(grid: BPGrid):
    if not np.isscalar(grid.z_m) and np.ndim(grid.z_m) != 0:
        raise TruthMapError("geometry", "truth maps need a flat grid (scalar z_m)")
    z = float(grid.z_m)
    if not (np.isfinite(z) and np.all(np.isfinite(grid.x_m)) and np.all(np.isfinite(grid.y_m))):
        raise TruthMapError("geometry", "grid x_m, y_m and z_m must be finite")       # IF-12 failure mode
    X, Y = np.meshgrid(np.asarray(grid.x_m, np.float64), np.asarray(grid.y_m, np.float64))
    return np.stack([X, Y, np.full(X.shape, z)], axis=-1), z


def _image_xy(tr: _Track, s, rho, z_g: float, side: float):
    """Horizontal grid position (x, y) of the pixel with zero-Doppler coordinate s and range rho."""
    dz = z_g - tr.o[2]
    h = side * np.sqrt(np.maximum(np.asarray(rho) ** 2 - dz * dz, 0.0))
    p = tr.o[None, :2] + np.asarray(s)[..., None] * tr.d[None, :2] + h[..., None] * tr.n[None, :2]
    return p[..., 0], p[..., 1]


# ------------------------------------------------------------------ UF-12-01
def locate_terrain_points(terrain_tri, grid: BPGrid, track_origin_m, track_dir):
    """(point float64 [Ny, Nx, 3] (NaN = none), n_points int16 [Ny, Nx], foldover_pixels int).

    For each pixel, the points of the terrain surface with the pixel's s and rho; several points (fold-over) keep the
    highest one."""
    tr = _Track(track_origin_m, track_dir)
    P, z_g = _pixels(grid)
    Ny, Nx = P.shape[:2]
    S, RHO = tr.s(P), tr.rho(P)
    side = float(np.sign(np.mean((P[..., :2] - tr.o[:2]) @ tr.n[:2])) or 1.0)
    x0, y0 = float(grid.x_m[0]), float(grid.y_m[0])
    dx = float(grid.x_m[1] - grid.x_m[0]) if Nx > 1 else 1.0
    dy = float(grid.y_m[1] - grid.y_m[0]) if Ny > 1 else 1.0
    tri = np.asarray(terrain_tri, np.float64).reshape(-1, 3, 3)
    hits_pix, hits_pt = [], []
    for t in tri:
        sv, rv = tr.s(t), tr.rho(t)
        ix, iy = _image_xy(tr, sv, rv, z_g, side)
        j0, j1 = int(np.floor((ix.min() - x0) / dx)) - 2, int(np.ceil((ix.max() - x0) / dx)) + 2
        i0, i1 = int(np.floor((iy.min() - y0) / dy)) - 2, int(np.ceil((iy.max() - y0) / dy)) + 2
        j0, j1, i0, i1 = max(j0, 0), min(j1, Nx - 1), max(i0, 0), min(i1, Ny - 1)
        if j0 > j1 or i0 > i1:
            continue
        sp = S[i0:i1 + 1, j0:j1 + 1].ravel()
        rp = RHO[i0:i1 + 1, j0:j1 + 1].ravel()
        ok = (sp >= sv.min()) & (sp <= sv.max())
        if not ok.any():
            continue
        flat = (np.arange(i0, i1 + 1)[:, None] * Nx + np.arange(j0, j1 + 1)[None, :]).ravel()[ok]
        sp, rp = sp[ok], rp[ok]
        f = sv[None, :] - sp[:, None]                                    # [m, 3]
        ends = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            fa, fb = f[:, a], f[:, b]
            cross = (fa * fb <= 0) & (fa != fb)
            u = np.where(cross, fa / np.where(cross, fa - fb, 1.0), np.nan)
            ends.append(t[a][None] + u[:, None] * (t[b] - t[a])[None])
        E = np.stack(ends, axis=1)                                       # [m, 3 edges, 3]
        valid = np.isfinite(E[..., 0])
        best = np.full(len(sp), -1.0)
        A = np.full((len(sp), 3), np.nan)
        B = np.full((len(sp), 3), np.nan)
        for q1, q2 in ((0, 1), (0, 2), (1, 2)):                          # the cut segment = farthest pair of edge points
            m = valid[:, q1] & valid[:, q2]
            dist = np.where(m, np.linalg.norm(np.where(m[:, None], E[:, q1] - E[:, q2], 0.0), axis=1), -1.0)
            take = dist > best
            best = np.where(take, dist, best)
            A[take], B[take] = E[take, q1], E[take, q2]
        sel = np.flatnonzero(best > 0)
        if sel.size:
            A, B = A[sel], B[sel]
            w1 = A - tr.o - sp[sel, None] * tr.d
            dw = B - A
            qa = np.einsum("ij,ij->i", dw, dw)
            qb = 2.0 * np.einsum("ij,ij->i", w1, dw)
            qc = np.einsum("ij,ij->i", w1, w1) - rp[sel] ** 2
            disc = qb * qb - 4.0 * qa * qc
            good = disc >= 0
            sq = np.sqrt(np.where(good, disc, 0.0))
            for sgn in (-1.0, 1.0):
                u = np.where(good, (-qb + sgn * sq) / (2.0 * qa), np.nan)
                inr = good & (u >= -1e-12) & (u <= 1 + 1e-12)
                hp = A + np.clip(np.nan_to_num(u), 0, 1)[:, None] * dw
                inr &= side * ((hp[:, :2] - tr.o[:2]) @ tr.n[:2]) >= -1e-9   # look side only: drop the mirror root
                if inr.any():
                    hits_pix.append(flat[sel[inr]])
                    hits_pt.append(hp[inr])
    point = np.full((Ny * Nx, 3), np.nan)
    count = np.zeros(Ny * Nx, np.int16)
    if hits_pix:
        pix = np.concatenate(hits_pix)
        pts = np.concatenate(hits_pt)
        key = np.round(pts / DEDUP_M).astype(np.int64)
        order = np.lexsort((pts[:, 2], key[:, 2], key[:, 1], key[:, 0], pix))
        pix, pts, key = pix[order], pts[order], key[order]
        first = np.ones(len(pix), bool)
        first[1:] = (pix[1:] != pix[:-1]) | np.any(key[1:] != key[:-1], axis=1)
        pix, pts = pix[first], pts[first]
        np.add.at(count, pix, 1)
        by_z = np.lexsort((pts[:, 2], pix))                              # last of each pixel = highest
        last = np.ones(len(by_z), bool)
        last[:-1] = pix[by_z][1:] != pix[by_z][:-1]
        point[pix[by_z][last]] = pts[by_z][last]
    return point.reshape(Ny, Nx, 3), count.reshape(Ny, Nx), int(np.count_nonzero(count >= 2))


# ------------------------------------------------------------------ UF-12-02
def _point_in_polys(xy, poly):
    x, y = xy[:, 0], xy[:, 1]
    inside = np.zeros(len(xy), bool)
    for (x1, y1), (x2, y2) in zip(poly, np.roll(poly, -1, axis=0)):
        c = (y1 > y) != (y2 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            inside ^= c & (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1)
    return inside


def test_segment_occlusion(start, end, prisms, terrain_tri, skip_prism):
    """bool [n]: the segment start -> end meets a building prism (footprint x [base, roof]) other than skip_prism, or the
    terrain (start lifted 1e-6 m). Intersections at the start (t <= 1e-9) do not count."""
    S = np.asarray(start, np.float64).reshape(-1, 3)
    E = np.asarray(end, np.float64).reshape(-1, 3)
    skip = np.asarray(skip_prism, np.int64).reshape(-1)
    n = len(S)
    blocked = np.zeros(n, bool)
    if n == 0:
        return blocked
    tri = np.asarray(terrain_tri, np.float64).reshape(-1, 3, 3)
    tops = [float(p[2]) for p in prisms] + ([float(tri[..., 2].max())] if len(tri) else [])
    if not tops:
        return blocked
    D = E - S
    with np.errstate(divide="ignore", invalid="ignore"):
        tclip = np.where(D[:, 2] > 0, np.minimum(1.0, (max(tops) + 1e-6 - S[:, 2]) / D[:, 2]), 1.0)
    tclip = np.maximum(tclip, 0.0)
    C = S + tclip[:, None] * D
    lo, hi = np.minimum(S, C), np.maximum(S, C)
    glo, ghi = lo.min(axis=0), hi.max(axis=0)                           # box of all clipped segments: prefilter only
    for k, (fp, base, roof) in enumerate(prisms):
        fp = np.asarray(fp, np.float64)
        bl, bh = fp.min(axis=0), fp.max(axis=0)
        if np.any(ghi[:2] < bl) or np.any(glo[:2] > bh) or ghi[2] < base or glo[2] > roof:
            continue
        cand = np.flatnonzero(~blocked & (skip != k) & np.all(hi[:, :2] >= bl, axis=1) & np.all(lo[:, :2] <= bh, axis=1)
                              & (lo[:, 2] <= roof) & (hi[:, 2] >= base))
        if not cand.size:
            continue
        s, d = S[cand], D[cand]
        hit = np.zeros(len(cand), bool)
        for a, b in zip(fp, np.roll(fp, -1, axis=0)):                   # walls
            e = b - a
            den = d[:, 0] * e[1] - d[:, 1] * e[0]
            ok = np.abs(den) > 1e-15
            dd = np.where(ok, den, 1.0)
            t = ((a[0] - s[:, 0]) * e[1] - (a[1] - s[:, 1]) * e[0]) / dd
            u = ((a[0] - s[:, 0]) * d[:, 1] - (a[1] - s[:, 1]) * d[:, 0]) / dd
            z = s[:, 2] + t * d[:, 2]
            hit |= ok & (t > T_EPS) & (t <= tclip[cand]) & (u >= 0) & (u <= 1) & (z >= base) & (z <= roof)
        with np.errstate(divide="ignore", invalid="ignore"):                # roof
            tr_ = (roof - s[:, 2]) / d[:, 2]
        okr = np.isfinite(tr_) & (tr_ > T_EPS) & (tr_ <= tclip[cand])
        if okr.any():
            xy = s[okr, :2] + tr_[okr, None] * d[okr, :2]
            hr = np.zeros(len(cand), bool)
            hr[np.flatnonzero(okr)] = _point_in_polys(xy, fp)
            hit |= hr
        blocked[cand[hit]] = True
    if len(tri):
        Sl = S + np.array([0.0, 0.0, LIFT_M])
        tl, th = tri.min(axis=1), tri.max(axis=1)
        near = np.flatnonzero(np.all(th >= glo - 1e-9, axis=1) & np.all(tl <= ghi + 1e-9, axis=1))
        for t3, a_lo, a_hi in zip(tri[near], tl[near], th[near]):
            cand = np.flatnonzero(~blocked & np.all(hi >= a_lo - 1e-9, axis=1) & np.all(lo <= a_hi + 1e-9, axis=1))
            if not cand.size:
                continue
            o, d = Sl[cand], D[cand]
            e1, e2 = t3[1] - t3[0], t3[2] - t3[0]
            p = np.cross(d, e2)
            det = p @ e1
            ok = np.abs(det) > 1e-15
            inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
            tv = o - t3[0]
            u = np.einsum("ij,ij->i", tv, p) * inv
            q = np.cross(tv, e1)
            v = np.einsum("ij,ij->i", d, q) * inv
            t = (q @ e2) * inv
            hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > T_EPS) & (t < tclip[cand])
            blocked[cand[hit]] = True
    return blocked


# ------------------------------------------------------------------ UF-12-03
def _facing(tr: _Track, X, normal):
    u = tr.radar(X) - X
    return (u @ normal) > 0


def rasterize_building_layover(prisms, terrain_tri, grid: BPGrid, track_origin_m, track_dir):
    """(layover uint8 [Ny, Nx], material_building uint8 [Ny, Nx] with 2 roof, 3 wall) of the visible radar-facing points
    of the prism walls and roofs. Samples are spaced so that one step moves the image by at most half a pixel."""
    tr = _Track(track_origin_m, track_dir)
    P, z_g = _pixels(grid)
    Ny, Nx = P.shape[:2]
    side = float(np.sign(np.mean((P[..., :2] - tr.o[:2]) @ tr.n[:2])) or 1.0)
    x0, y0 = float(grid.x_m[0]), float(grid.y_m[0])
    dx = float(grid.x_m[1] - grid.x_m[0]) if Nx > 1 else 1.0
    dy = float(grid.y_m[1] - grid.y_m[0]) if Ny > 1 else 1.0
    lay = np.zeros((Ny, Nx), np.uint8)
    mat = np.zeros((Ny, Nx), np.uint8)

    def img(X):
        return _image_xy(tr, tr.s(X), tr.rho(X), z_g, side)

    def steps(c, a1, a2):
        """Parameter steps along unit axes a1, a2 at point c that move the image by at most half a pixel."""
        out = []
        for a in (a1, a2):
            x1, y1 = img(np.stack([c - 0.5 * a, c + 0.5 * a]))
            gx, gy = abs(x1[1] - x1[0]), abs(y1[1] - y1[0])
            rate = max(gx / dx, gy / dy, 1e-12)
            out.append(0.5 / rate)
        return out

    def splat(X, code):
        xi, yi = img(X)
        j = np.rint((xi - x0) / dx).astype(np.int64)
        i = np.rint((yi - y0) / dy).astype(np.int64)
        ok = (i >= 0) & (i < Ny) & (j >= 0) & (j < Nx)
        i, j = i[ok], j[ok]
        lay[i, j] = 1
        if code == 2:
            mat[i, j] = 2
        else:
            cur = mat[i, j]
            mat[i, j] = np.where(cur == 2, 2, 3)

    tri = np.asarray(terrain_tri, np.float64).reshape(-1, 3, 3)
    walls_pts = []
    for k, (fp, base, roof) in enumerate(prisms):
        fp = np.asarray(fp, np.float64)
        h = roof - base
        for a, b in zip(fp, np.roll(fp, -1, axis=0)):
            e = b - a
            L = float(np.hypot(*e))
            if L <= 0 or h <= 0:
                continue
            nrm = np.array([e[1], -e[0], 0.0]) / L                       # outward for a counter-clockwise footprint
            c = np.array([*(0.5 * (a + b)), base + 0.5 * h])
            if not _facing(tr, c[None], nrm)[0]:
                continue
            st, sz = steps(c, np.array([*(e / L), 0.0]), np.array([0.0, 0.0, 1.0]))
            nt, nz = int(np.ceil(L / st)) + 1, int(np.ceil(h / sz)) + 1
            T, Z = np.meshgrid(np.linspace(0, 1, nt), np.linspace(base, roof, nz))
            X = np.column_stack([a[0] + T.ravel() * e[0], a[1] + T.ravel() * e[1], Z.ravel()])
            X = X[_facing(tr, X, nrm)]
            vis = ~test_segment_occlusion(X, tr.radar(X), prisms, tri, np.full(len(X), k))
            walls_pts.append(X[vis])
        lo, hi = fp.min(axis=0), fp.max(axis=0)                          # roof
        c = np.array([*(0.5 * (lo + hi)), roof])
        sxs, sys_ = steps(c, np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]))
        gx = np.linspace(lo[0], hi[0], int(np.ceil((hi[0] - lo[0]) / sxs)) + 1)
        gy = np.linspace(lo[1], hi[1], int(np.ceil((hi[1] - lo[1]) / sys_)) + 1)
        GX, GY = np.meshgrid(gx, gy)
        xy = np.column_stack([GX.ravel(), GY.ravel()])
        xy = xy[_point_in_polys(xy, fp)]
        X = np.column_stack([xy, np.full(len(xy), roof)])
        vis = ~test_segment_occlusion(X, tr.radar(X), prisms, tri, np.full(len(X), k))
        walls_pts.append(None)
        splat(X[vis], 2)
    for X in walls_pts:
        if X is not None and len(X):
            splat(X, 3)
    return lay, mat


# ------------------------------------------------------------------ UF-12-04
def assemble_truth_maps(geo_scene, grid: BPGrid, track_origin_m, track_dir) -> TruthMaps:
    """The five truth maps of a GeoScene on the SLC grid."""
    if geo_scene is None:
        raise TruthMapError("input", "no geo scene")
    tr = _Track(track_origin_m, track_dir)
    tri = geo_scene.terrain.vertices_m[geo_scene.terrain.triangles]
    prisms = [(np.asarray(b["footprint_m"], np.float64), float(b["base_z_m"]), float(b["base_z_m"] + b["height_m"]))
              for b in geo_scene.buildings]
    order = {r.id: i + 1 for i, r in enumerate(geo_scene.records)}
    ids = [order[b["id"]] for b in geo_scene.buildings]
    point, _n, fold = locate_terrain_points(tri, grid, tr.o, tr.d)
    Ny, Nx = point.shape[:2]
    flat = point.reshape(-1, 3)
    valid = np.isfinite(flat[:, 0])
    building = np.zeros(Ny * Nx, np.int32)
    vi = np.flatnonzero(valid)
    for (fp, _b, _r), rid in zip(prisms, ids):
        lo, hi = fp.min(axis=0), fp.max(axis=0)
        c = vi[np.all((flat[vi, :2] >= lo) & (flat[vi, :2] <= hi), axis=1)]
        if c.size:
            building[c[_point_in_polys(flat[c, :2], fp)]] = rid
    shadow = np.zeros(Ny * Nx, np.uint8)
    g = vi[building[vi] == 0]
    if g.size:
        X = flat[g]
        shadow[g] = test_segment_occlusion(X, tr.radar(X), prisms, tri, np.full(len(g), -1)).astype(np.uint8)
    layover, mat_b = rasterize_building_layover(prisms, tri, grid, tr.o, tr.d)
    material = np.where(mat_b.ravel() > 0, mat_b.ravel(), np.where(valid & (building == 0), 1, 0)).astype(np.uint8)
    hgt = np.where(valid, flat[:, 2], np.nan).astype(np.float32)
    material = material.reshape(Ny, Nx)
    lc = getattr(geo_scene, "land_cover", None)
    if lc is None:
        return TruthMaps(hgt.reshape(Ny, Nx), building.reshape(Ny, Nx), shadow.reshape(Ny, Nx), layover,
                         material, dict(LEGEND), tr.o.copy(), tr.d.copy(), fold)
    material, canopy, code = rasterize_land_cover_truth(point, lc, geo_scene.frame, material)
    return TruthMaps(hgt.reshape(Ny, Nx), building.reshape(Ny, Nx), shadow.reshape(Ny, Nx), layover, material,
                     dict(LEGEND_LAND_COVER), tr.o.copy(), tr.d.copy(), fold, canopy_height_m=canopy, land_cover_code=code)


# ------------------------------------------------------------------ UF-12-05
def rasterize_land_cover_truth(points, land_cover, frame, material):
    """Vegetation / water material, canopy height and class code of the terrain point of each pixel (UF-12-05).

    Args:
        points: float64 [Ny, Nx, 3] m terrain points (UF-12-01), NaN = none.
        land_cover: geo.landcover.LandCover; frame: EnuFrame of the GeoScene.
        material: uint8 [Ny, Nx] in {0, 1, 2, 3}.
    Returns:
        (material uint8 [Ny, Nx] with 4 vegetation and 5 water on ground pixels (roof > wall > vegetation/water > ground),
         canopy_height_m float32 [Ny, Nx] (h_v of vegetation pixels, else 0),
         land_cover_code uint8 [Ny, Nx] (class code of pixels with material 1, 4 or 5, else 0)).
    Raises:
        TruthMapError: shape mismatch or no frame.
    """
    from ..geo.landcover import lookup_land_cover
    p = np.asarray(points, np.float64)
    m = np.asarray(material, np.uint8)
    if p.ndim != 3 or p.shape[2] != 3 or p.shape[:2] != m.shape or frame is None:
        raise TruthMapError("land_cover", "terrain points, material and frame do not match")
    flat = p.reshape(-1, 3)
    mat = m.ravel().copy()
    canopy = np.zeros(mat.shape, np.float32)
    code = np.zeros(mat.shape, np.uint8)
    g = np.flatnonzero(np.isfinite(flat[:, 0]) & (mat == 1))
    if g.size:
        cds, h, _src = lookup_land_cover(land_cover, flat[g], frame)
        lut = np.ones(256, np.uint8)                       # class code -> material (ground by default)
        for k, spec in land_cover.class_table.items():
            lut[int(k)] = {"volume": 4, "water": 5}.get(spec.get("kind"), 1)
        mat[g] = lut[cds]
        canopy[g] = np.where(mat[g] == 4, h, 0.0).astype(np.float32)
        code[g] = cds
    return mat.reshape(m.shape), canopy.reshape(m.shape), code.reshape(m.shape)
