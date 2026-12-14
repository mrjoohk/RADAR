"""UF-10-06 ray_tubes: ray-tube grid towards the reflecting faces (REQ-033)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..errors import RaytracingError
from ..types import SceneMesh

TILE = 64                        # cells per tile side
TILES_PER_BATCH = 256            # 2^20 rays per batch (GPU)
TILES_PER_BATCH_CPU = 16         # 2^16 rays: the per-ray field arrays stay small when blocks run in threads
MAX_TUBES = 2_000_000_000
BIAS = 1 << 30


@dataclass(frozen=True)
class TubeFrame:
    """Launch plane through the reference point, perpendicular to the line of sight."""
    radar: np.ndarray
    ref: np.ndarray
    e1: np.ndarray
    e2: np.ndarray
    range_m: float
    spacing_m: float

    @staticmethod
    def make(radar_pos_m, ref_point_m, spacing_m: float) -> "TubeFrame":
        R, ref = np.asarray(radar_pos_m, np.float64), np.asarray(ref_point_m, np.float64)
        u = R - ref
        L = float(np.linalg.norm(u))
        u = u / L
        e1 = np.cross(u, [0.0, 0.0, 1.0])
        m = np.linalg.norm(e1)
        e1 = e1 / m if m > 1e-9 else np.array([1.0, 0.0, 0.0])
        return TubeFrame(R, ref, e1, np.cross(e1, u), L, float(spacing_m))

    def project(self, pts: np.ndarray) -> np.ndarray:
        """Grid-plane coordinates [.., 2] (m) of points seen from the radar."""
        d = np.asarray(pts, np.float64) - self.radar
        u = (self.ref - self.radar) / self.range_m
        q = d * (self.range_m / (d @ u))[..., None]
        return np.stack([q @ self.e1, q @ self.e2], axis=-1)


def _rect(xy: np.ndarray):
    return xy.min(axis=0), xy.max(axis=0)


def launch_rectangles(mesh: SceneMesh, frame: TubeFrame, max_order: int) -> list:
    """[(lo [2], hi [2])] rectangles of the launch plane that contain every useful ray.

    Smooth faces: their own projection. A rough planar reflector T (max_order >= 2): where a ray reflected by T can
    reach another reflector triangle U, i.e. the projection of U mirrored in T, cut to the projection of T."""
    tv = mesh.vertices_m[mesh.triangles]
    refl = np.array([f.reflector for f in mesh.faces], bool)
    tri_refl = refl[mesh.tri_face]
    out = []
    for i, f in enumerate(mesh.faces):
        if not f.reflector:
            continue
        own = tv[mesh.tri_face == i]
        if f.surface == "smooth":
            out.extend(_rect(p) for p in frame.project(own))
            continue
        if max_order < 2:
            continue
        t_lo, t_hi = _rect(frame.project(own).reshape(-1, 2))
        if f.normal is None:
            out.append((t_lo, t_hi))
            continue
        n, q = f.normal, own[0, 0]
        if (frame.radar - q) @ n <= 0.0:
            continue
        other = tv[tri_refl & (mesh.tri_face != i)]
        if not len(other):
            continue
        h = (other - q) @ n
        other, h = other[np.any(h > 1e-6, axis=1)], h[np.any(h > 1e-6, axis=1)]
        for p in frame.project(other - 2.0 * h[..., None] * n):
            lo, hi = _rect(p)
            lo, hi = np.maximum(lo, t_lo), np.minimum(hi, t_hi)
            if np.all(hi >= lo):
                out.append((lo, hi))
    return out


def ray_tubes(mesh: SceneMesh, frame: TubeFrame, max_order: int, xp=np):
    """Yield (dirs [n, 3], tube_id int64 [n]) batches of rays from the radar, on the array module xp."""
    s = frame.spacing_m
    tiles = []
    for lo, hi in launch_rectangles(mesh, frame, max_order):
        a = np.floor(lo / (s * TILE)).astype(np.int64)
        b = np.floor(hi / (s * TILE)).astype(np.int64)
        if float(b[0] - a[0] + 1) * float(b[1] - a[1] + 1) * TILE * TILE > MAX_TUBES:
            raise RaytracingError("too many ray tubes")
        i, j = np.meshgrid(np.arange(a[0], b[0] + 1), np.arange(a[1], b[1] + 1), indexing="ij")
        tiles.append(((i + BIAS) << 31 | (j + BIAS)).reshape(-1))
    if not tiles:
        return
    tiles = np.unique(np.concatenate(tiles))
    if tiles.size * TILE * TILE > MAX_TUBES:
        raise RaytracingError("too many ray tubes")
    cell = xp.arange(TILE, dtype=xp.int64)
    ci, cj = (g.reshape(-1) for g in xp.meshgrid(cell, cell, indexing="ij"))
    e1, e2 = xp.asarray(frame.e1), xp.asarray(frame.e2)
    base = xp.asarray(frame.ref - frame.radar)
    per = TILES_PER_BATCH_CPU if xp is np else TILES_PER_BATCH
    for k in range(0, tiles.size, per):
        t = xp.asarray(tiles[k:k + per])
        i = ((t >> 31) - BIAS)[:, None] * TILE + ci[None]
        j = ((t & ((1 << 31) - 1)) - BIAS)[:, None] * TILE + cj[None]
        i, j = i.reshape(-1), j.reshape(-1)
        d = base + ((i + 0.5) * s)[:, None] * e1 + ((j + 0.5) * s)[:, None] * e2
        yield d / xp.linalg.norm(d, axis=1, keepdims=True), ((i + BIAS) << 31) | (j + BIAS)
