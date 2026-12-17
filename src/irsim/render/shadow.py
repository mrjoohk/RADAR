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
                     faces: np.ndarray | None = None, below: np.ndarray | None = None) -> ShadowMap:
    """Orthographic depth map along direction w (w_z > 0), q = w·P (UF-04-07).

    faces (bool [F]) limits the occluders; the map extent still covers every mesh vertex, so maps
    of different face subsets share one texel grid. tri_id then indexes the selected faces.
    below (float32 [Hm, Wm] of the same grid) keeps only surfaces with q < below: the next layer
    away from the light (depth peeling, REQ-032).
    """
    w = np.asarray(w, dtype=np.float64).reshape(3)
    if w[2] <= 0:
        raise RenderError("direction_below_horizon", f"w_z = {w[2]}")
    if not texel_m > 0:
        raise RenderError("bad_texel", f"texel_m = {texel_m}")
    u, v, w = shadow_axes(w)
    pts = np.concatenate([np.asarray(bbox_points, dtype=np.float64).reshape(-1, 3), mesh.vertices.reshape(-1, 3)])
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
    sel = mesh.faces if faces is None else mesh.faces[np.asarray(faces, dtype=bool)]
    if sel.shape[0]:
        tv = mesh.vertices[sel]                                      # [F,3,3]
        tris = np.stack([(tv @ u - u0) / tex - 0.5, (tv @ v - v0) / tex - 0.5, tv @ w], axis=-1)
        key, tid = rasterize(tris, wm, hm, backend_kind, below)
    else:
        key = np.full((hm, wm), -np.inf, dtype=np.float32)
        tid = np.full((hm, wm), -1, dtype=np.int32)
    return ShadowMap(u, v, w, np.array([u0, v0]), tex, key, tid, enlarged,
                     {"texel_requested_m": float(texel_m), "texel_m": tex, "size": (hm, wm)})


@traced("irsim.render.lit_by_shadow_map")
def lit_by_shadow_map(smap: ShadowMap, points, normals, w) -> tuple[np.ndarray, int]:
    """1 where the point is not occluded along w (UF-04-08); returns (lit uint8 [N], n_outside_map).

    Lit if K ≤ w·P + bias, bias = 1.5·texel·min(tan θ_i, 10) + 2⁻²¹·max(|K|, 1 m), cos θ_i = n·w.
    Faces turned away from w (n·w ≤ 0) are 0. Points outside the map are not occluded.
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
    return lit.astype(np.uint8), int(np.count_nonzero(~inside))
