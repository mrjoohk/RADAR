"""IF-04 shadow maps.

UF-04-07 build_shadow_map   UF-04-08 lit_by_shadow_map
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from radarsim.trace import traced

from ..errors import RenderError
from ..types import SceneMesh
from .raster import rasterize

MAX_TEXELS_SIDE = 8192
BIAS_TEXELS = 1.5
BIAS_TAN_CAP = 10.0
BIAS_KEY_REL = 2.0 ** -21


@dataclass(frozen=True)
class ShadowMap:
    u_axis: np.ndarray
    v_axis: np.ndarray
    w_axis: np.ndarray
    origin_uv: np.ndarray        # [2] (u, v) of the texel grid corner
    texel_m: float               # actual texel size (may be enlarged)
    key: np.ndarray              # float32 [Hm,Wm], −inf = empty
    tri_id: np.ndarray           # int32 [Hm,Wm]
    texel_enlarged: bool = False
    diag: dict = field(default_factory=dict)


def shadow_axes(w) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    w = np.asarray(w, dtype=np.float64).reshape(3)
    u = np.cross([0.0, 0.0, 1.0], w)
    if np.linalg.norm(u) < 1e-6:
        u = np.cross([1.0, 0.0, 0.0], w)
    u = u / np.linalg.norm(u)
    v = np.cross(w, u)
    return u, v, w


@traced("irsim.render.build_shadow_map")
def build_shadow_map(mesh: SceneMesh, w, bbox_points, texel_m: float, backend_kind: str = "cpu",
                     cover_mesh: bool = True) -> ShadowMap:
    """Orthographic depth map along direction w (w_z > 0), q = w·P (UF-04-07).

    cover_mesh = False limits the map to the query points' footprint (thermal queries): lookups
    only happen at those points and the rasterizer clips triangles to the map, so results equal
    the full-extent map at the same texel size.
    """
    w = np.asarray(w, dtype=np.float64).reshape(3)
    if w[2] <= 0:
        raise RenderError("direction_below_horizon", f"w_z = {w[2]}")
    if not texel_m > 0:
        raise RenderError("bad_texel", f"texel_m = {texel_m}")
    u, v, w = shadow_axes(w)
    bp = np.asarray(bbox_points, dtype=np.float64).reshape(-1, 3)
    pts = np.concatenate([bp, mesh.vertices.reshape(-1, 3)]) if cover_mesh else bp
    pu, pv = pts @ u, pts @ v
    tex = float(texel_m)
    enlarged = False
    while True:
        u0, v0 = pu.min() - 2 * tex, pv.min() - 2 * tex
        wm = int(math.ceil((pu.max() + 2 * tex - u0) / tex))
        hm = int(math.ceil((pv.max() + 2 * tex - v0) / tex))
        if wm <= MAX_TEXELS_SIDE and hm <= MAX_TEXELS_SIDE:
            break
        tex *= max(wm, hm) / MAX_TEXELS_SIDE * 1.0001
        enlarged = True
    wm, hm = max(wm, 1), max(hm, 1)
    if mesh.n_faces:
        tv = mesh.vertices[mesh.faces]                               # [F,3,3]
        tris = np.stack([(tv @ u - u0) / tex - 0.5, (tv @ v - v0) / tex - 0.5, tv @ w], axis=-1)
        key, tid = rasterize(tris, wm, hm, backend_kind)
    else:
        key = np.full((hm, wm), -np.inf, dtype=np.float32)
        tid = np.full((hm, wm), -1, dtype=np.int32)
    return ShadowMap(u, v, w, np.array([u0, v0]), tex, key, tid, enlarged,
                     {"texel_requested_m": float(texel_m), "texel_m": tex, "size": (hm, wm)})


@traced("irsim.render.lit_by_shadow_map")
def lit_by_shadow_map(smap: ShadowMap, points, normals, w, planes=None) -> tuple[np.ndarray, int]:
    """1 where the point is not occluded along w (UF-04-08); returns (lit uint8 [N], n_outside_map).

    Lit if K ≤ w·P + bias, bias = 1.5·texel·min(tan θ_i, 10) + 2⁻²¹·max(|K|, 1 m), cos θ_i = n·w.
    Faces turned away from w (n·w ≤ 0) are 0. Points outside the map are not occluded. With planes
    (mesh normals [F,3], a vertex per face [F,3]) the winning triangle is tested exactly by the distance
    along w to its plane instead of the biased key comparison (thermal queries).
    """
    p = np.asarray(points, dtype=np.float64).reshape(-1, 3)
    n = np.asarray(normals, dtype=np.float64).reshape(-1, 3)
    w = np.asarray(w, dtype=np.float64).reshape(3)
    if p.shape[0] == 0:
        return np.zeros(0, dtype=np.uint8), 0
    c = n @ w
    hm, wm = smap.key.shape
    j = np.floor((p @ smap.u_axis - smap.origin_uv[0]) / smap.texel_m).astype(np.int64)
    i = np.floor((p @ smap.v_axis - smap.origin_uv[1]) / smap.texel_m).astype(np.int64)
    inside = (i >= 0) & (i < hm) & (j >= 0) & (j < wm)
    k = np.full(p.shape[0], -np.inf)
    k[inside] = smap.key[i[inside], j[inside]].astype(np.float64)
    q = p @ w
    cc = np.clip(c, 1e-12, 1.0)
    tan_i = np.sqrt(np.maximum(0.0, 1.0 - cc * cc)) / cc
    bias = BIAS_TEXELS * smap.texel_m * np.minimum(tan_i, BIAS_TAN_CAP) \
        + BIAS_KEY_REL * np.maximum(np.where(np.isfinite(k), np.abs(k), 0.0), 1.0)
    lit = (k <= q + bias) & (c > 0)
    if planes is not None:
        # exact test against the winning triangle's plane: distance s along w from the point to that plane;
        # occluded only if the plane lies ahead (s > tol), so coplanar neighbours never shade a facet
        pn, pv = planes
        tid = np.full(p.shape[0], -1, dtype=np.int64)
        tid[inside] = smap.tri_id[i[inside], j[inside]]
        hit = tid >= 0
        nt = pn[tid[hit]]
        den = nt @ w
        s_dist = np.einsum("ij,ij->i", nt, pv[tid[hit]] - p[hit]) / np.where(np.abs(den) > 1e-9, den, 1.0)
        tol = 1e-6 + BIAS_KEY_REL * np.maximum(np.abs(q[hit]), 1.0)
        exact = np.where(np.abs(den) > 1e-9, s_dist <= tol, lit[hit])
        lit[hit] = exact & (c[hit] > 0)
    return lit.astype(np.uint8), int(np.count_nonzero(~inside))
