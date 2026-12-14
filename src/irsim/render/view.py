"""IF-04 sensor-view rendering.

UF-04-04 sample_grid_rays     UF-04-05 ground_intersections   UF-04-06 resolve_visibility
UF-04-09 truth_layers         UF-04-12 render_view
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
from ..types import CameraPose, GroundModel, SampleField, SceneMesh, SunState, TruthGeom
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


# ------------------------------------------------------------------ UF-04-12
@dataclass(frozen=True)
class RenderResult:
    sample: SampleField
    truth: TruthGeom
    diag: dict = field(default_factory=dict)


@traced("irsim.render.render_view", assumptions=("A1",))
def render_view(mesh: SceneMesh, ground: GroundModel, pose: CameraPose, sun: SunState, s: int, margin: int,
                texel_m: float, engine: str = "builtin", backend_kind: str = "cpu") -> RenderResult:
    """Rays → near clip → raster → visibility → shadows → truth for one frame (UF-04-12)."""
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
    _, tri_id = rasterize(tris, ws, hs, backend_kind)
    t_g, p_g, region = ground_intersections(pose.origin_m, dirs, ground)
    sample, n_fail = resolve_visibility(tri_id, src, t_g, p_g, region, mesh, pose.origin_m, dirs, offaxis)
    diag = {"exact_hit_failures": n_fail, "n_clipped_tris": int(clipped.shape[0])}
    if sun.below_horizon:
        sunlit = np.zeros((hs, ws), dtype=np.uint8)
    else:
        pts = sample.point_m.reshape(-1, 3)
        box = np.array([[pts[:, 0].min(), pts[:, 1].min(), pts[:, 2].min()],
                        [pts[:, 0].max(), pts[:, 1].max(), pts[:, 2].max()]])
        corners = np.array([[box[i, 0], box[j, 1], box[l, 2]] for i in (0, 1) for j in (0, 1) for l in (0, 1)])
        smap = build_shadow_map(mesh, sun.dir_enu, corners, texel_m, backend_kind)
        lit, n_out = lit_by_shadow_map(smap, pts, sample.normal_eff.reshape(-1, 3), sun.dir_enu)
        sunlit = lit.reshape(hs, ws)
        diag.update({"shadow_texel_m": smap.texel_m, "shadow_texel_enlarged": smap.texel_enlarged,
                     "shadow_points_outside": n_out})
    sample = dataclasses.replace(sample, sunlit=sunlit, sunlit_set=True)
    truth = truth_layers(sample, mesh, ground, s, margin, pose.ny, pose.nx)
    return RenderResult(sample, truth, diag)
