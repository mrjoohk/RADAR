"""UF-10-04 compute_visibility: block-wise occlusion of the scatterers by the scene mesh (REQ-032, P1-A18)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..errors import RaytracingError
from ..types import BlockPlan, Scatterers, SceneMesh, VisibilityMask
from .intersect import Intersector

GRAZING_LIMIT_RAD = np.radians(70.0)
OFFSET_M = 1e-6
BYTES_PER_PAIR = 400             # host or device bytes of one (point, block) pair in a query batch


@dataclass(frozen=True)
class FacePoints:
    """Face of each scatterer row: SceneMesh face index (-1 for point targets) and unit normal (0 for points)."""
    face: np.ndarray             # int32 [N]
    normal: np.ndarray           # float64 [N, 3]


def face_points(scatterers: Scatterers, mesh: SceneMesh) -> FacePoints:
    N = scatterers.n
    face = np.full(N, -1, np.int32)
    normal = np.zeros((N, 3))
    index = {f.face_id: i for i, f in enumerate(mesh.faces)}
    tri_id = scatterers.tri_id
    if tri_id is not None:
        on = tri_id >= 0
        face[on] = mesh.tri_face[tri_id[on]]
        normal[on] = mesh.tri_normal[tri_id[on]]
    for r in scatterers.targets:
        if r.kind == "surface" and r.id in index:
            i = index[r.id]
            face[r.index] = i
            normal[r.index] = mesh.faces[i].normal
    return FacePoints(face, normal)


def exclude_planar_face(face: np.ndarray, mesh: SceneMesh) -> np.ndarray:
    """Face index to leave out of an occlusion test: the own face when it is planar (P11-D15), else -1."""
    planar = np.array([f.normal is not None for f in mesh.faces] + [False], bool)
    return np.where(planar[face], face, -1).astype(np.int32)


def compute_visibility(scatterers: Scatterers, mesh: SceneMesh, ix: Intersector, plan: BlockPlan, shadow: bool,
                       memory_budget_b: float = 2e9, grazing_limit_rad: float = GRAZING_LIMIT_RAD):
    """(VisibilityMask, {face_id: grazing fraction}, occluded pair count, FacePoints).

    A point is hidden in a block when the segment to the block-centre radar position meets a triangle other than its
    own (and other than its own planar face). Points facing away keep 1: their pattern already gives 0. Points of rough
    scattering faces of mesh targets with theta_loc above the limit are 0 whatever `shadow` is (P1-A29)."""
    N, B = scatterers.n, plan.n_blocks
    fp = face_points(scatterers, mesh)
    pos = np.asarray(scatterers.pos_m, np.float64)
    tri = scatterers.tri_id if scatterers.tri_id is not None else np.full(N, -1, np.int32)
    ex_face = exclude_planar_face(fp.face, mesh)
    limited = np.zeros(len(mesh.faces) + 1, bool)
    for i, f in enumerate(mesh.faces):
        limited[i] = f.scattering is not None
    limited_pt = limited[fp.face] & (tri >= 0)
    bits = np.zeros((N, (B + 7) // 8), np.uint8)
    front_n = np.zeros(len(mesh.faces), np.int64)
    over_n = np.zeros(len(mesh.faces), np.int64)
    occluded = 0
    xp = ix.xp
    step = max(1024, int(min(memory_budget_b / BYTES_PER_PAIR, 1 << 22)))
    cos_lim = np.cos(grazing_limit_rad)
    for b in range(B):
        R = plan.radar_pos_m[b]
        for a in range(0, N, step):
            s = slice(a, min(N, a + step))
            d = R - pos[s]
            dist = np.linalg.norm(d, axis=1)
            if np.any(dist < 1.0):
                raise RaytracingError("scatterer at radar position", b)
            u = d / dist[:, None]
            c = np.einsum("ij,ij->i", u, fp.normal[s])
            vis = np.ones(u.shape[0], bool)
            lim = limited_pt[s] & (c > 0.0)
            over = lim & (c < cos_lim)
            if np.any(lim):
                front_n += np.bincount(fp.face[s][lim], minlength=front_n.size)
                over_n += np.bincount(fp.face[s][over], minlength=over_n.size)
            vis[over] = False
            if shadow:
                test = np.flatnonzero(vis & ((c > 0.0) | (fp.face[s] < 0)))
                if test.size:
                    on_tri = (tri[s][test] >= 0)[:, None]
                    org = pos[s][test] + OFFSET_M * np.where(on_tri, fp.normal[s][test], u[test])
                    hit, _ = ix.query(xp.asarray(org), xp.asarray(u[test]), xp.asarray(dist[test]),
                                      xp.asarray(tri[s][test]), xp.asarray(ex_face[s][test]), "any")
                    hit = hit if xp is np else xp.asnumpy(hit)
                    hidden = test[hit >= 0]
                    vis[hidden] = False
                    occluded += int(hidden.size)
            bits[s, b >> 3] |= (vis.astype(np.uint8) << (b & 7))
    grazing = {mesh.faces[i].face_id: float(over_n[i] / front_n[i]) for i in np.flatnonzero(over_n)}
    return VisibilityMask(bits, B), grazing, occluded, fp
