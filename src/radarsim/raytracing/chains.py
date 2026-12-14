"""UF-10-07 propagate_tubes, UF-10-08 po_amplitude and the chain driver (REQ-033, P1-A19 ~ P1-A21, P11-D16)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..errors import RaytracingError
from ..scattering import coherent_reflection, reflect_field
from ..types import SceneMesh
from .equivalent import CellAccumulator, equivalent_position
from .intersect import Intersector
from .tubes import TubeFrame, ray_tubes

CHANNEL_INDEX = {"HH": (0, 0), "HV": (0, 1), "VH": (1, 0), "VV": (1, 1)}       # (receive, transmit)


def hv_basis(k, xp=np):
    """Radar basis h = z x k / |.|, v = h x k (East where k is vertical), each [n, 3]."""
    h = xp.stack([-k[:, 1], k[:, 0], xp.zeros(k.shape[0])], axis=1)
    m = xp.linalg.norm(h, axis=1, keepdims=True)
    ok = m > 1e-12
    h = xp.where(ok, h / xp.where(ok, m, 1.0), xp.asarray([1.0, 0.0, 0.0]))
    return h, xp.cross(h, k)


@dataclass(frozen=True)
class Interactions:
    """Reflections of one order whose last point sees the radar (backend arrays, length m)."""
    order: int
    tri: object
    point: object
    p_first: object
    k_in: object
    e_refl: object          # complex128 [m, 3, 2]
    path_m: object
    cross: object           # float64 [m, 2, 3], unit tube axes of the incoming ray
    path_tri: object        # int32 [m, 3]


class MeshDevice:
    """Per-triangle and per-face arrays of the mesh on the backend."""

    def __init__(self, mesh: SceneMesh, ix: Intersector):
        xp = ix.xp
        self.mesh, self.xp = mesh, xp
        self.normal = xp.asarray(mesh.tri_normal)
        self.face = xp.asarray(mesh.tri_face.astype(np.int32))
        self.reflector = xp.asarray(np.array([f.reflector for f in mesh.faces], bool))
        self.rough = xp.asarray(np.array([f.surface == "rough" for f in mesh.faces], bool))
        self.planar = xp.asarray(ix.planar)


def propagate_tubes(dirs, ix: Intersector, md: MeshDevice, radar_pos_m, frame: TubeFrame, max_order: int,
                    k_rad_per_m: float, n_rays: dict):
    """Follow the rays by specular reflection; yield Interactions per order (UF-10-07).

    A ray ends on a face without a material, on the back of a face, or when nothing is hit. The first bounce on a rough
    face is followed but not recorded (P1-A28)."""
    xp = ix.xp
    R = xp.asarray(np.asarray(radar_pos_m, np.float64))
    d = dirs
    n = d.shape[0]
    p = xp.broadcast_to(R, (n, 3))
    h, v = hv_basis(d, xp)
    E = xp.stack([h, v], axis=2).astype(xp.complex128)
    cross = xp.broadcast_to(xp.asarray(np.stack([frame.e1, frame.e2])), (n, 2, 3))
    L = xp.zeros(n)
    p1 = None
    ext = exf = None
    path = xp.full((n, 3), -1, xp.int32)
    for m in range(1, max_order + 1):
        if d.shape[0] == 0:
            return
        n_rays[m] = n_rays.get(m, 0) + int(d.shape[0])
        hit, t = ix.query(p, d, xp.inf, ext, exf, "closest")
        tri = xp.maximum(hit, 0)
        nrm = md.normal[tri]
        ok = (hit >= 0) & md.reflector[md.face[tri]] & (xp.sum(d * nrm, axis=1) < 0.0)
        idx = xp.flatnonzero(ok)
        if idx.size == 0:
            return
        tri, nrm, d, E, cross, path = tri[idx], nrm[idx], d[idx], E[idx], cross[idx], path[idx]
        p = p[idx] + t[idx][:, None] * d
        L = L[idx] + t[idx]
        p1 = p if m == 1 else p1[idx]
        path[:, m - 1] = tri
        f = md.face[tri]
        Er = xp.empty_like(E)
        kout = xp.empty_like(d)
        for fi in (np.unique(f) if xp is np else xp.asnumpy(xp.unique(f))):
            face = md.mesh.faces[int(fi)]
            sel = xp.flatnonzero(f == int(fi))
            gs, gp, ko, s, pi, po = coherent_reflection(face.material, face.rms_height_m, k_rad_per_m, nrm[sel], d[sel],
                                                        xp)
            Er[sel] = reflect_field(E[sel], gs, gp, s, pi, po, xp)
            kout[sel] = ko
        if not bool(xp.all(xp.isfinite(Er))):
            raise RaytracingError("non-finite field")
        exf_next = xp.where(md.planar[f], f, -1).astype(xp.int32)
        back = R - p
        dist = xp.linalg.norm(back, axis=1)
        u = back / dist[:, None]
        rec = xp.sum(u * nrm, axis=1) > 0.0
        if m == 1:
            rec &= ~md.rough[f]
        r = xp.flatnonzero(rec)
        if r.size:
            blocked, _ = ix.query(p[r], u[r], dist[r], tri[r], exf_next[r], "any")
            r = r[blocked < 0]
        if r.size:
            yield Interactions(m, tri[r], p[r], p1[r], d[r], Er[r], L[r], cross[r], path[r])
        cross = cross - 2.0 * xp.einsum("nqi,ni->nq", cross, nrm)[:, :, None] * nrm[:, None, :]
        E, d, ext, exf = Er, kout, tri, exf_next


def po_amplitude(hits: Interactions, md: MeshDevice, radar_pos_m, frame: TubeFrame, k_rad_per_m: float, channel: str):
    """(p_eq [m, 3], amp [m]) of the radar return of each interaction (UF-10-08).

    amp = (2 sqrt(pi) / lambda) A w e_p . E_r; A = (s L / L_ref)^2 is the tube section, w the sinc of the phase gradient
    k (k_in - u) over the tube footprint on the face."""
    xp = md.xp
    R = xp.asarray(np.asarray(radar_pos_m, np.float64))
    back = R - hits.point
    u = back / xp.linalg.norm(back, axis=1, keepdims=True)
    nrm = md.normal[hits.tri]
    side = frame.spacing_m * hits.path_m / frame.range_m
    kn = xp.sum(hits.k_in * nrm, axis=1)
    g = k_rad_per_m * (hits.k_in - u)
    w = xp.ones(u.shape[0])
    for q in range(2):
        c = hits.cross[:, q]
        edge = side[:, None] * (c - (xp.sum(c * nrm, axis=1) / kn)[:, None] * hits.k_in)
        w = w * xp.sinc(xp.sum(g * edge, axis=1) / (2.0 * np.pi))
    rec, tx = CHANNEL_INDEX[channel]
    e = hv_basis(-u, xp)[rec]
    amp = (k_rad_per_m / np.sqrt(np.pi)) * side ** 2 * w * xp.einsum("ni,ni->n", e, hits.e_refl[:, :, tx])
    if not bool(xp.all(xp.isfinite(amp))):
        raise RaytracingError("non-finite amplitude")
    d_int = xp.maximum(hits.path_m - xp.linalg.norm(hits.p_first - R, axis=1), 0.0)
    return equivalent_position(hits.p_first, hits.point, d_int, R, xp), amp


def trace_chains(ix: Intersector, md: MeshDevice, radar_pos_m, ref_point_m, spacing_m: float, max_order: int,
                 k_rad_per_m: float, channel: str, cell_m: float, n_rays: dict):
    """Coherent specular chains of one block: CellAccumulator.finish() arrays."""
    frame = TubeFrame.make(radar_pos_m, ref_point_m, spacing_m)
    acc = CellAccumulator(radar_pos_m, k_rad_per_m, cell_m, ref_point_m, ix.xp)
    for dirs, _ids in ray_tubes(md.mesh, frame, max_order, ix.xp):
        for hits in propagate_tubes(dirs, ix, md, radar_pos_m, frame, max_order, k_rad_per_m, n_rays):
            pos, amp = po_amplitude(hits, md, radar_pos_m, frame, k_rad_per_m, channel)
            nz = ix.xp.flatnonzero(amp != 0.0)
            if nz.size:
                acc.add(hits.order, pos[nz], amp[nz], hits.path_tri[nz])
    return acc.finish()
