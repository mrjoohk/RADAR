"""IF-04 sensor-view rendering.

UF-04-04 sample_grid_rays     UF-04-05 ground_intersections   UF-04-06 resolve_visibility
UF-04-09 truth_layers         UF-04-12 render_view            UF-04-13 glass_layer
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass, field

import numpy as np

from radarsim.trace import traced

from ..constants import MAX_SAMPLE_GRID
from ..errors import ConfigError, RenderError
from ..geometry.camera import pixel_rays
from ..types import CameraPose, GlassLayer, GroundModel, SampleField, SceneMesh, SunState, TruthGeom
from .raster import clip_near_plane, rasterize
from .shadow import build_shadow_map, lit_by_shadow_map

ENGINES = ("builtin",)
Z_NEAR_M = 1.0


# ------------------------------------------------------------------ UF-04-04
def sample_pixel_coords(s: int, margin: int, ny: int, nx: int) -> tuple[np.ndarray, np.ndarray]:
    """Fractional pixel (row, col) of every sample: (i − ⌊s/2⌋)/s − M (D-IR1)."""
    hs, ws = (ny + 2 * margin) * s, (nx + 2 * margin) * s
    rows = (np.arange(hs) - s // 2) / s - margin
    cols = (np.arange(ws) - s // 2) / s - margin
    return rows, cols


@traced("irsim.render.sample_grid_rays")
def sample_grid_rays(pose: CameraPose, s: int, margin: int) -> tuple[np.ndarray, np.ndarray]:
    """Unit ray directions [Hs,Ws,3] and the optical-axis cosine [Hs,Ws] (UF-04-04)."""
    hs, ws = (pose.ny + 2 * margin) * s, (pose.nx + 2 * margin) * s
    if hs * ws > MAX_SAMPLE_GRID:
        raise RenderError("sample_grid_too_large", f"{hs}×{ws}")
    rows, cols = sample_pixel_coords(s, margin, pose.ny, pose.nx)
    rc = np.stack(np.meshgrid(rows, cols, indexing="ij"), axis=-1)
    d = pixel_rays(pose, rc)
    return d, np.minimum(d @ pose.R_cam2enu[:, 2], 1.0)


# ------------------------------------------------------------------ UF-04-05
def points_in_polygon(x: np.ndarray, y: np.ndarray, poly: np.ndarray) -> np.ndarray:
    """Even–odd rule, vectorized over points."""
    inside = np.zeros(x.shape, dtype=bool)
    m = poly.shape[0]
    for a in range(m):
        x1, y1 = poly[a]
        x2, y2 = poly[(a + 1) % m]
        cond = (y1 > y) != (y2 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            xc = (x2 - x1) * (y - y1) / (y2 - y1) + x1
        inside ^= cond & (x < xc)
    return inside


@traced("irsim.render.ground_intersections", assumptions=("A1",))
def ground_intersections(origin, dirs: np.ndarray, ground: GroundModel
                         ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Analytic z = 0 hits and the first containing region (UF-04-05)."""
    o = np.asarray(origin, dtype=np.float64).reshape(3)
    dz = dirs[..., 2]
    if np.any(dz >= 0):
        raise RenderError("ray_misses_ground", f"{int(np.count_nonzero(dz >= 0))} rays do not descend")
    t = -o[2] / dz
    pt = o + t[..., None] * dirs
    pt[..., 2] = 0.0
    region = np.full(dz.shape, -1, dtype=np.int16)
    for idx, reg in enumerate(ground.regions):
        free = region < 0
        hit = points_in_polygon(pt[..., 0], pt[..., 1], reg.polygon_m) & free
        region[hit] = idx
    return t, pt, region


# ------------------------------------------------------------------ UF-04-06
EDGE_TOL = 1e-9                 # barycentric slack for samples the rasterizer put on a shared edge


def moller_trumbore(o: np.ndarray, d: np.ndarray, v0: np.ndarray, v1: np.ndarray, v2: np.ndarray, tol: float = 0.0):
    """Ray–triangle distances (NaN where missed), o [3], d/v* [N,3]; tol widens the barycentric bounds."""
    e1, e2 = v1 - v0, v2 - v0
    pv = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, pv)
    with np.errstate(divide="ignore", invalid="ignore"):
        inv = 1.0 / det
        tv = o[None, :] - v0
        u = np.einsum("ij,ij->i", tv, pv) * inv
        qv = np.cross(tv, e1)
        v = np.einsum("ij,ij->i", d, qv) * inv
        t = np.einsum("ij,ij->i", e2, qv) * inv
    ok = (np.abs(det) > 1e-300) & (u >= -tol) & (v >= -tol) & (u + v <= 1 + tol) & (t > 0)
    return np.where(ok, t, np.nan)


@traced("irsim.render.resolve_visibility")
def resolve_visibility(tri_id: np.ndarray, src_face: np.ndarray, t_ground: np.ndarray, p_ground: np.ndarray,
                       region_idx: np.ndarray, mesh: SceneMesh, origin, dirs: np.ndarray,
                       offaxis_cos: np.ndarray) -> tuple[SampleField, int]:
    """Object vs ground per sample with exact ray–triangle distances (UF-04-06).

    Returns (SampleField with sunlit = 0, number of rasterized samples whose exact test failed).
    """
    o = np.asarray(origin, dtype=np.float64).reshape(3)
    shape = tri_id.shape
    if tri_id.size and (tri_id.max() >= src_face.size or tri_id.min() < -1):
        raise RenderError("bad_tri_id", "tri_id outside the clipped triangle list")
    hit_kind = np.where(region_idx >= 0, 1, 2).astype(np.int8)
    face = np.full(shape, -1, dtype=np.int32)
    t = t_ground.copy()
    normal = np.zeros(shape + (3,))
    normal[..., 2] = 1.0
    sel = np.nonzero(tri_id.ravel() >= 0)[0]
    n_fail = 0
    if sel.size:
        f = src_face[tri_id.ravel()[sel]]
        tri = mesh.vertices[mesh.faces[f]]
        d = dirs.reshape(-1, 3)[sel]
        t_obj = moller_trumbore(o, d, tri[:, 0], tri[:, 1], tri[:, 2])
        miss = np.isnan(t_obj)
        n_fail = int(np.count_nonzero(miss))
        if n_fail:
            # the raster test already put the sample on this triangle; on a shared edge the exact test can fail
            # by rounding on both triangles, which would show the ground through a crack. Accept near misses.
            t_obj[miss] = moller_trumbore(o, d[miss], tri[miss, 0], tri[miss, 1], tri[miss, 2], tol=EDGE_TOL)
            n_fail = int(np.count_nonzero(np.isnan(t_obj)))
        closer = np.isfinite(t_obj) & (t_obj < t_ground.ravel()[sel])
        idx = sel[closer]
        hk = hit_kind.ravel()
        hk[idx] = 0
        face.ravel()[idx] = f[closer]
        t.ravel()[idx] = t_obj[closer]
        nrm = mesh.normal[f[closer]]
        normal.reshape(-1, 3)[idx] = nrm
    region = np.where(hit_kind == 0, -1, region_idx).astype(np.int16)
    d = dirs
    nd = np.einsum("...k,...k->...", normal, d)
    normal = np.where((nd > 0)[..., None], -normal, normal)
    point = o + t[..., None] * d
    point[hit_kind != 0, 2] = 0.0
    cos_view = np.maximum(np.abs(nd), 1e-9)
    vz = np.arccos(np.clip((o[2] - point[..., 2]) / t, -1.0, 1.0))
    sf = SampleField(hit_kind=hit_kind, face_idx=face, region_idx=region, point_m=point, range_m=t,
                     normal_eff=normal, cos_view=cos_view, view_zenith_rad=vz,
                     sunlit=np.zeros(shape, dtype=np.uint8), offaxis_cos=offaxis_cos)
    return sf, n_fail


# ------------------------------------------------------------------ UF-04-09
def centre(a: np.ndarray, s: int, margin: int, ny: int, nx: int) -> np.ndarray:
    o = margin * s + s // 2
    return a[o:o + (ny - 1) * s + 1:s, o:o + (nx - 1) * s + 1:s]


@traced("irsim.render.truth_layers")
def truth_layers(sample: SampleField, mesh: SceneMesh, ground: GroundModel, s: int, margin: int,
                 ny: int, nx: int) -> TruthGeom:
    """Geometric truth at the pixel-centre samples (UF-04-09)."""
    if not sample.sunlit_set:
        raise RenderError("sunlit_not_set", "truth layers need sunlit from render_view")
    hk = centre(sample.hit_kind, s, margin, ny, nx)
    fi = centre(sample.face_idx, s, margin, ny, nx)
    ri = centre(sample.region_idx, s, margin, ny, nx)
    mat = np.full(hk.shape, ground.background_material_idx, dtype=np.int16)
    obj = np.full(hk.shape, -1, dtype=np.int16)
    o = hk == 0
    if np.any(o):
        mat[o] = mesh.sample_material(fi[o], centre(sample.point_m, s, margin, ny, nx)[o])
    obj[o] = mesh.object_idx[fi[o]]
    r = hk == 1
    if np.any(r):
        mat[r] = np.array([g.material_idx for g in ground.regions], dtype=np.int16)[ri[r]]
    return TruthGeom(material_id=mat, object_id=obj,
                     range_m=centre(sample.range_m, s, margin, ny, nx).astype(np.float32),
                     view_zenith_deg=np.degrees(centre(sample.view_zenith_rad, s, margin, ny, nx)).astype(np.float32),
                     sunlit=centre(sample.sunlit, s, margin, ny, nx).astype(np.uint8))


# ------------------------------------------------------------------ UF-04-13
@traced("irsim.render.glass_layer", assumptions=("A19",))
def glass_layer(tri_id_g: np.ndarray, src_g: np.ndarray, behind: SampleField, mesh: SceneMesh, origin,
                dirs: np.ndarray) -> tuple[GlassLayer, int]:
    """Nearest transmissive face in front of the opaque hit, as a masked 1-D SampleField (UF-04-13).

    Reuses the exact ray–triangle step of UF-04-06 with the opaque range standing in for the
    ground distance, so a pane counts only where it is strictly closer than what lies behind it.
    Panes behind this one come from further calls with a peeled raster (render_view, REQ-032).
    """
    front, n_fail = resolve_visibility(tri_id_g, src_g, behind.range_m, behind.point_m, behind.region_idx, mesh,
                                       origin, dirs, behind.offaxis_cos)
    mask = front.hit_kind == 0
    sub = SampleField(hit_kind=np.zeros(int(mask.sum()), dtype=np.int8), face_idx=front.face_idx[mask],
                      region_idx=np.full(int(mask.sum()), -1, dtype=np.int16), point_m=front.point_m[mask],
                      range_m=front.range_m[mask], normal_eff=front.normal_eff[mask], cos_view=front.cos_view[mask],
                      view_zenith_rad=front.view_zenith_rad[mask], sunlit=np.zeros(int(mask.sum()), dtype=np.uint8),
                      offaxis_cos=front.offaxis_cos[mask])
    return GlassLayer(mask, sub), n_fail


PEEL_MIN_M = 1e-3      # a deeper pane must lie at least this much farther along the ray (REQ-032)
PEEL_MIN_REL = 2.0 ** -20   # or this share of the range, where 1 mm is below the float32 key resolution
SUN_PEEL_M = 1e-3      # the same 1 mm toward the sun
PANE_AHEAD_M = 5e-4    # a pane plane dims a point when it lies this much ahead of it toward the sun


def _dimmed_by(smap, face_of_tri: np.ndarray, mesh: SceneMesh, pts: np.ndarray, w: np.ndarray
               ) -> tuple[np.ndarray, np.ndarray]:
    """(bool [n] where the pane found in the point's texel lies ahead of the point along w, its face [n] or −1).

    The depth is measured exactly to the pane's plane from the point, not read from the texel centre, so a
    pane a few millimetres in front of another surface dims it while the point's own plane (its own pane,
    or a coplanar neighbour or a flush wall) never does; no slope bias is needed (REQ-032, review D1-I-N01).
    """
    p = np.asarray(pts, dtype=np.float64).reshape(-1, 3)
    hm, wm = smap.key.shape
    j = np.floor((p @ smap.u_axis - smap.origin_uv[0]) / smap.texel_m).astype(np.int64)
    i = np.floor((p @ smap.v_axis - smap.origin_uv[1]) / smap.texel_m).astype(np.int64)
    inside = (i >= 0) & (i < hm) & (j >= 0) & (j < wm)
    tid = np.full(p.shape[0], -1, dtype=np.int64)
    tid[inside] = smap.tri_id[i[inside], j[inside]]
    hit = tid >= 0
    out = np.zeros(p.shape[0], dtype=bool)
    face = np.full(p.shape[0], -1, dtype=np.int64)
    if not hit.any():
        return out, face
    g = face_of_tri[tid[hit]]
    n = mesh.normal[g]
    d = np.einsum("ij,ij->i", n, mesh.vertices[mesh.faces[g, 0]])
    nw = n @ w
    ok = np.abs(nw) > 1e-9
    t = np.where(ok, (d - np.einsum("ij,ij->i", n, p[hit])) / np.where(ok, nw, 1.0), 0.0)
    out[np.flatnonzero(hit)] = ok & (t > PANE_AHEAD_M)
    face[np.flatnonzero(hit)] = g
    return out, face


def _peel_below(key: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Raster floor for the next pane layer: 1/(z + max(1 mm, z·2⁻²⁰)) where a pane was found, else −inf."""
    z = 1.0 / np.where(mask, key.astype(np.float64), 1.0)
    below = (1.0 / (z + np.maximum(PEEL_MIN_M, z * PEEL_MIN_REL))).astype(np.float32)
    return np.where(mask, np.minimum(below, np.nextafter(key, np.float32(-np.inf))), np.float32(-np.inf)).astype(np.float32)


def _sun_through_glass(mesh: SceneMesh, tau_face: np.ndarray, sun_dir, corners, texel_m: float, backend_kind: str,
                       max_layers: int, point_sets: list, tau_at=None) -> tuple[list, int]:
    """Sun factor Π τ over every pane surface between each point and the sun (REQ-032).

    point_sets: [(points [n,3], normals [n,3])]. For each τ the pane shadow map is peeled away from the sun one
    layer at a time (SUN_PEEL_M apart), applied to every point set and dropped, so one map is held at a time.
    A layer dims a point when its pane plane lies ahead of the point (_dimmed_by). Points facing away keep 1.
    tau_at(faces [m], cos_i [m]) → τ [m] gives each pane's transmittance at the sun's incidence (REQ-034);
    without it the face's normal-incidence τ is used. Returns (factors, points a layer beyond max_layers would still dim).
    """
    w = np.asarray(sun_dir, dtype=np.float64)
    factors = [np.ones(p.shape[0]) for p, _ in point_sets]
    facing = [np.asarray(n, dtype=np.float64).reshape(-1, 3) @ w > 0 for _, n in point_sets]
    truncated = 0
    for tau in np.unique(tau_face[tau_face > 0]):
        below = None
        group = tau_face == tau
        face_of_tri = np.flatnonzero(group)
        for depth in range(max_layers + 1):
            smap = build_shadow_map(mesh, w, corners, texel_m, backend_kind, faces=group, below=below)
            if not np.any(np.isfinite(smap.key)):
                break
            for i, (p, n) in enumerate(point_sets):
                dim, face = _dimmed_by(smap, face_of_tri, mesh, p, w)
                dim &= facing[i]
                if depth == max_layers:
                    truncated += int(np.count_nonzero(dim))
                elif dim.any():
                    k = np.flatnonzero(dim)
                    t = np.full(k.size, float(tau)) if tau_at is None else \
                        np.asarray(tau_at(face[k], np.abs(mesh.normal[face[k]] @ w)), dtype=np.float64)
                    factors[i][k] = factors[i][k] * t
            if depth == max_layers:
                break
            below = (smap.key - (SUN_PEEL_M + np.abs(smap.key) * 2.0 ** -20)).astype(np.float32)
            below[~np.isfinite(smap.key)] = -np.inf
            del smap
    return factors, truncated


# ------------------------------------------------------------------ UF-04-12
@dataclass(frozen=True)
class RenderResult:
    sample: SampleField
    truth: TruthGeom
    diag: dict = field(default_factory=dict)
    glass: GlassLayer | None = None


@traced("irsim.render.render_view", assumptions=("A1",))
def render_view(mesh: SceneMesh, ground: GroundModel, pose: CameraPose, sun: SunState, s: int, margin: int,
                texel_m: float, engine: str = "builtin", backend_kind: str = "cpu",
                tau_face: np.ndarray | None = None, max_glass_layers: int = 4, pane_tau_at=None) -> RenderResult:
    """Rays → near clip → raster → visibility → shadows → truth for one frame (UF-04-12).

    tau_face (float [F], the band transmittance of each face's material) marks panes: they are left
    out of the opaque pass, rendered as a glass layer in front of it (UF-04-13), and pass τ of the
    direct sun to whatever lies behind them. Without panes the result is the same as before.
    Panes behind panes are peeled up to max_glass_layers deep, along the view and toward the sun (REQ-032).
    pane_tau_at(faces, cos_i) → τ, when given, makes the sun factor follow each pane's incidence angle (REQ-034).
    """
    if not (isinstance(max_glass_layers, (int, np.integer)) and max_glass_layers >= 1):
        raise RenderError("bad_max_glass_layers", f"{max_glass_layers!r}")
    if engine not in ENGINES:
        raise ConfigError("render.engine", "unknown_engine", f"{engine!r} not in {list(ENGINES)}", engine)
    dirs, offaxis = sample_grid_rays(pose, s, margin)
    hs, ws = dirs.shape[:2]
    R = pose.R_cam2enu
    tv = mesh.vertices[mesh.faces] if mesh.n_faces else np.empty((0, 3, 3))
    cam = (tv - pose.origin_m) @ R
    clipped, src = clip_near_plane(cam, Z_NEAR_M)
    k = pose.focal_m / pose.pitch_m
    zc = clipped[..., 2]
    x = (k * clipped[..., 0] / zc + (pose.nx - 1) / 2.0 + margin) * s + s // 2
    y = (k * clipped[..., 1] / zc + (pose.ny - 1) / 2.0 + margin) * s + s // 2
    tris = np.stack([x, y, 1.0 / zc], axis=-1) if clipped.size else np.empty((0, 3, 3))
    pane = None
    if tau_face is not None and mesh.n_faces:
        tau_face = np.asarray(tau_face, dtype=np.float64).reshape(-1)
        if tau_face.size != mesh.n_faces:
            raise RenderError("bad_tau_face", f"{tau_face.size} values for {mesh.n_faces} faces")
        pane = tau_face > 0
        if not pane.any():
            pane = None
    keep = np.ones(src.size, dtype=bool) if pane is None else ~pane[src]
    _, tri_id = rasterize(tris[keep], ws, hs, backend_kind)
    t_g, p_g, region = ground_intersections(pose.origin_m, dirs, ground)
    sample, n_fail = resolve_visibility(tri_id, src[keep], t_g, p_g, region, mesh, pose.origin_m, dirs, offaxis)
    diag = {"exact_hit_failures": n_fail, "n_clipped_tris": int(clipped.shape[0])}
    layers: list = []
    if pane is not None:
        below, fails = None, 0
        for depth in range(max_glass_layers + 1):
            key_g, tri_g = rasterize(tris[~keep], ws, hs, backend_kind, below)
            gl, g_fail = glass_layer(tri_g, src[~keep], sample, mesh, pose.origin_m, dirs)
            if depth == max_glass_layers:
                diag["glass_layers_truncated"] = int(gl.mask.sum())
                break
            if depth and not gl.mask.any():
                break
            layers.append(gl)
            fails += g_fail
            below = _peel_below(key_g, gl.mask)
        diag.update({"glass_samples": int(layers[0].mask.sum()), "glass_exact_hit_failures": fails,
                     "glass_deeper_samples": int(sum(int(g.mask.sum()) for g in layers[1:]))})
    g_lit = [np.zeros(g.sample.shape, dtype=np.uint8) for g in layers]
    g_factor = [None] * len(layers)
    if sun.below_horizon:
        sunlit = np.zeros((hs, ws), dtype=np.uint8)
        factor = None
    else:
        pts = sample.point_m.reshape(-1, 3)
        box = np.array([[pts[:, 0].min(), pts[:, 1].min(), pts[:, 2].min()],
                        [pts[:, 0].max(), pts[:, 1].max(), pts[:, 2].max()]])
        corners = np.array([[box[i, 0], box[j, 1], box[l, 2]] for i in (0, 1) for j in (0, 1) for l in (0, 1)])
        smap = build_shadow_map(mesh, sun.dir_enu, corners, texel_m, backend_kind,
                                faces=None if pane is None else ~pane)
        nrm = sample.normal_eff.reshape(-1, 3)
        lit, n_out = lit_by_shadow_map(smap, pts, nrm, sun.dir_enu)
        sunlit = lit.reshape(hs, ws)
        diag.update({"shadow_texel_m": smap.texel_m, "shadow_texel_enlarged": smap.texel_enlarged,
                     "shadow_points_outside": n_out})
        factor = None
        if pane is not None:
            for i, g in enumerate(layers):
                g_lit[i], _ = lit_by_shadow_map(smap, g.sample.point_m, g.sample.normal_eff, sun.dir_enu)
            sets = [(pts, nrm)] + [(g.sample.point_m, g.sample.normal_eff) for g in layers]
            fs, sun_trunc = _sun_through_glass(mesh, tau_face, sun.dir_enu, corners, texel_m, backend_kind,
                                               max_glass_layers, sets, pane_tau_at)
            factor = fs[0].reshape(hs, ws)
            g_factor = fs[1:]
            diag["glass_sun_layers_truncated"] = sun_trunc
    sample = dataclasses.replace(sample, sunlit=sunlit, sunlit_set=True, sun_factor=factor)
    truth = truth_layers(sample, mesh, ground, s, margin, pose.ny, pose.nx)
    glass = None
    for i in range(len(layers) - 1, -1, -1):                 # link back to front: glass is the first pane
        glass = GlassLayer(layers[i].mask, dataclasses.replace(layers[i].sample, sunlit=g_lit[i], sunlit_set=True,
                                                               sun_factor=g_factor[i]), glass)
    if glass is not None:
        truth = _glass_truth(truth, glass, mesh, s, margin, pose.ny, pose.nx)
    return RenderResult(sample, truth, diag, glass)


def _glass_truth(truth: TruthGeom, glass: GlassLayer, mesh: SceneMesh, s: int, margin: int, ny: int,
                 nx: int) -> TruthGeom:
    """Truth layers describe the first surface on the ray, so a pane replaces what is behind it."""
    where = np.full(glass.mask.shape, -1, dtype=np.int64)
    where[glass.mask] = np.arange(int(glass.mask.sum()))
    c = centre(where, s, margin, ny, nx)
    on = c >= 0
    if not np.any(on):
        return truth
    g = glass.sample
    i = c[on]
    mat, obj = truth.material_id.copy(), truth.object_id.copy()
    rng, vz, lit = truth.range_m.copy(), truth.view_zenith_deg.copy(), truth.sunlit.copy()
    mat[on] = mesh.sample_material(g.face_idx[i], g.point_m[i])
    obj[on] = mesh.object_idx[g.face_idx[i]]
    rng[on] = g.range_m[i]
    vz[on] = np.degrees(g.view_zenith_rad[i])
    lit[on] = g.sunlit[i]
    return TruthGeom(material_id=mat, object_id=obj, range_m=rng, view_zenith_deg=vz, sunlit=lit)
