"""UF-10-09 trace_mixed_paths: coherent reflection + rough sub-scatterer paths (REQ-034, P1-A22, P1-A23, P11-D14)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..errors import RaytracingError
from ..scattering import bistatic_spm, coherent_reflection, reflect_field, surface_backscatter
from ..scattering.bistatic import local_bases
from ..types import BlockPlan, EquivalentScatterers, Scatterers, SceneMesh
from .chains import CHANNEL_INDEX, hv_basis
from .equivalent import equivalent_position
from .intersect import Intersector
from .visibility import GRAZING_LIMIT_RAD, OFFSET_M, FacePoints, exclude_planar_face

AMPLITUDE_GROUP_RAD = np.radians(0.1)     # pulse update: one amplitude per 0.1 deg of aperture angle (P11-D14)
MAX_PLANES = 4096
MAX_ROWS = 50_000_000
BBOX_PAD_M = 1.0


@dataclass(frozen=True)
class ReflectorPlane:
    normal: np.ndarray
    offset: float
    lo: np.ndarray
    hi: np.ndarray


def reflector_planes(mesh: SceneMesh):
    """(planes, plane index of each triangle or -1): reflecting triangles grouped by plane."""
    refl = np.array([f.reflector for f in mesh.faces], bool)[mesh.tri_face]
    plane_of = np.full(mesh.n_triangles, -1, np.int32)
    tv = mesh.vertices_m[mesh.triangles]
    planes: list = []
    for t in np.flatnonzero(refl):
        n, off = mesh.tri_normal[t], float(mesh.tri_normal[t] @ tv[t, 0])
        j = next((i for i, (n0, o0, _) in enumerate(planes) if np.all(np.abs(n0 - n) <= 1e-9) and abs(o0 - off) <= 1e-6),
                 None)
        if j is None:
            j = len(planes)
            if j >= MAX_PLANES:
                raise RaytracingError("too many reflector planes")
            planes.append((n, off, []))
        planes[j][2].append(t)
        plane_of[t] = j
    return [ReflectorPlane(n, o, tv[ts].reshape(-1, 3).min(axis=0), tv[ts].reshape(-1, 3).max(axis=0))
            for n, o, ts in planes], plane_of


@dataclass(frozen=True)
class _Surface:
    """Scattering description of one face's sub-scatterers (rows of the base Scatterers)."""
    face_id: str
    rows: np.ndarray
    scattering: object
    material: object


def _surfaces(scatterers: Scatterers, mesh: SceneMesh) -> list:
    ids = {f.face_id for f in mesh.faces}
    out = []
    for r in scatterers.targets:
        for rec in (r.faces if r.faces is not None else (r,)):
            if rec.kind == "surface" and rec.id in ids and rec.index.stop > rec.index.start:
                rows = np.arange(rec.index.start, rec.index.stop)
                if rec.land_cover is not None or r.land_cover is not None:   # P1-5 (3-Gate 2026-12-18): water rows
                    pid = np.asarray(scatterers.pattern_id)[rows]
                    water = {}
                    for k in np.unique(pid):
                        pat = scatterers.patterns[int(k)]
                        spec = getattr(pat, "spec", None)
                        if spec is not None and spec.model == "bragg_wind":
                            water.setdefault((pat.name.split("#")[0]), []).append(int(k))
                    for name, ks in sorted(water.items()):
                        pat = scatterers.patterns[ks[0]]
                        out.append(_Surface(rec.id, rows[np.isin(pid, ks)], pat.spec, pat.material))
                    if water:
                        rows = rows[~np.isin(pid, [k for ks in water.values() for k in ks])]
                out.append(_Surface(rec.id, rows, rec.scattering, rec.material))
    return out


def scatter_vector(sf: _Surface, k: float, normal, k_in, k_out, field, phi, pol_phase, xp):
    """Scattered field vectors [n, 3, q] of the sub-scatterers (unit sigma_i, phase phi left out) for incident field
    columns `field` [n, 3, q]: bistatic SPM, or the backscatter value at the incoming angle for Oh and sigma0 faces."""
    if sf.scattering is not None and sf.scattering.model == "spm":
        f, (hi, vi, hs, vs) = bistatic_spm(sf.scattering, sf.material, k, normal, k_in, k_out, xp)
    else:
        hi, vi, hs, vs = local_bases(normal, k_in, k_out, xp)
        n = k_in.shape[0]
        f = xp.zeros((n, 2, 2), xp.complex128)
        if sf.scattering is None:                        # sigma0_db face: sigma0 is already in sigma_i, HH = VV (P1-A16)
            f[:, 0, 0], f[:, 1, 1] = -1.0, 1.0
        else:
            th = xp.arccos(xp.clip(-xp.sum(k_in * normal, axis=1), 0.0, 1.0))
            phi_w = None
            if sf.scattering.model == "bragg_wind":          # P1-5: wind angle of the incoming leg
                from ..scattering.wind_sea import wind_angle
                phi_w = wind_angle(-k_in, sf.scattering.wind_dir_rad, xp)
            r = surface_backscatter(sf.scattering, sf.material, k, xp.minimum(th, np.pi / 2 - 1e-9), xp, phi_w=phi_w)
            a = xp.abs(r.rho)
            vv = xp.sqrt(r.sigma0_vv) * r.u_vv * (a + xp.sqrt(xp.maximum(1.0 - a * a, 0.0))
                                                  * xp.exp(1j * (pol_phase[:, 0] - phi)))
            hv = xp.sqrt(r.sigma0_hv) * xp.exp(1j * (pol_phase[:, 1] - phi))
            f[:, 0, 0], f[:, 0, 1], f[:, 1, 0], f[:, 1, 1] = -xp.sqrt(r.sigma0_hh) * r.u_hh, -hv, hv, vv
    inc = xp.stack([xp.einsum("ni,niq->nq", hi, field), xp.einsum("ni,niq->nq", vi, field)], axis=1)
    s = xp.einsum("nab,nbq->naq", f, inc)
    return hs[:, :, None] * s[:, None, 0, :] + vs[:, :, None] * s[:, None, 1, :]


def _groups(plan: BlockPlan) -> list:
    """[(block indices, centre block)] that share one amplitude evaluation."""
    if plan.update == "block":
        return [(np.array([b]), b) for b in range(plan.n_blocks)]
    g = np.floor(plan.angle_rad / AMPLITUDE_GROUP_RAD).astype(np.int64)
    out = []
    for q in np.unique(g):
        idx = np.flatnonzero(g == q)
        out.append((idx, int(idx[(idx.size - 1) // 2])))
    return out


def _runs(valid: np.ndarray):
    """(row, first column, last column + 1) of every run of True along the columns."""
    pad = np.zeros((valid.shape[0], 1), np.int8)
    d = np.diff(np.concatenate([pad, valid.astype(np.int8), pad], axis=1), axis=1)
    r, a = np.nonzero(d == 1)
    _, b = np.nonzero(d == -1)
    return r, a, b


def trace_mixed_paths(scatterers: Scatterers, n_base: int, mesh: SceneMesh, ix: Intersector, plan: BlockPlan,
                      fp: FacePoints, max_order: int, k_rad_per_m: float, channel: str):
    """(EquivalentScatterers kind 1, families) of the reflector + rough-scatterer paths.

    For every reflector plane and every sub-scatterer in front of it, the ray towards the radar's mirror image must
    first hit that plane's reflector, and the legs reflector -> radar (and scatterer -> radar for order 2) must be free.
    Order 2 has the reciprocal pair (X + X^T), order 3 goes reflector -> scatterer -> reflector."""
    xp = ix.xp
    host = (lambda a: a) if xp is np else xp.asnumpy
    planes, plane_of = reflector_planes(mesh)
    surfaces = _surfaces(scatterers, mesh)
    k = float(k_rad_per_m)
    rec, tx = CHANNEL_INDEX[channel]
    tri_all = scatterers.tri_id if scatterers.tri_id is not None else np.full(n_base, -1, np.int32)
    ex_face_all = exclude_planar_face(fp.face[:n_base], mesh)
    plane_dev = xp.asarray(plane_of)
    planar = xp.asarray(ix.planar)
    tri_face = xp.asarray(mesh.tri_face.astype(np.int32))
    parts, families, total = [], {}, 0
    for blocks, center in _groups(plan):
        Rc = xp.asarray(plan.radar_pos_m[center])
        for pi, pl in enumerate(planes):
            n_h = pl.normal
            if plan.radar_pos_m[center] @ n_h - pl.offset <= 0.0:
                continue
            n = xp.asarray(n_h)
            for sf in surfaces:
                s_h = np.asarray(scatterers.pos_m[sf.rows], np.float64)
                side = s_h @ n_h - pl.offset
                front = side > OFFSET_M
                # reflection point for the group centre, pre-selected by the reflector's bounding box
                Rm_h = plan.radar_pos_m[center] - 2.0 * (plan.radar_pos_m[center] @ n_h - pl.offset) * n_h
                with np.errstate(divide="ignore", invalid="ignore"):
                    lam = side / (side + (plan.radar_pos_m[center] @ n_h - pl.offset))
                pr_h = s_h + lam[:, None] * (Rm_h - s_h)
                sel = np.flatnonzero(front & np.all((pr_h >= pl.lo - BBOX_PAD_M) & (pr_h <= pl.hi + BBOX_PAD_M), axis=1)
                                     & (np.asarray(scatterers.sigma_m2[sf.rows]) > 0.0))
                if sel.size == 0:
                    continue
                rows = sf.rows[sel]
                s = xp.asarray(s_h[sel])
                ns = xp.asarray(fp.normal[rows])
                et = xp.asarray(tri_all[rows])
                ef = xp.asarray(ex_face_all[rows])
                org = s + OFFSET_M * ns
                v2 = np.zeros((sel.size, blocks.size), bool)
                v3 = np.zeros((sel.size, blocks.size), bool)
                hit_tri = np.full((sel.size, blocks.size), -1, np.int32)
                for j, b in enumerate(blocks):
                    R_h = plan.radar_pos_m[b]
                    R = xp.asarray(R_h)
                    Rm = xp.asarray(R_h - 2.0 * (R_h @ n_h - pl.offset) * n_h)
                    d = Rm - s
                    d = d / xp.linalg.norm(d, axis=1, keepdims=True)
                    hit, t = ix.query(org, d, xp.inf, et, ef, "closest")
                    ok = xp.flatnonzero((hit >= 0) & (plane_dev[xp.maximum(hit, 0)] == pi))
                    if ok.size == 0:
                        continue
                    h = hit[ok]
                    pr = org[ok] + t[ok][:, None] * d[ok]
                    back = R - pr
                    dist = xp.linalg.norm(back, axis=1)
                    f = tri_face[h]
                    blk, _ = ix.query(pr, back / dist[:, None], dist, h, xp.where(planar[f], f, -1), "any")
                    ok = ok[blk < 0]
                    if ok.size == 0:
                        continue
                    okh = host(ok)
                    v3[okh, j] = True
                    hit_tri[okh, j] = host(hit[ok])
                    back = R - s[ok]
                    dist = xp.linalg.norm(back, axis=1)
                    u = back / dist[:, None]
                    blk, _ = ix.query(org[ok], u, dist, et[ok], ef[ok], "any")
                    free = (blk < 0) & (xp.sum(u * ns[ok], axis=1) > 0.0)
                    v2[okh[host(free)], j] = True
                use = np.flatnonzero(v3.any(axis=1))
                if use.size == 0:
                    continue
                # coplanar reflectors of several faces share the plane: each path takes the face it hit
                face_at = np.where(v3[use], mesh.tri_face[hit_tri[use]], -1)
                groups: list = []                              # [(reflector face, its face indices)], one per material
                for f in np.unique(face_at[face_at >= 0]):
                    rf = mesh.faces[int(f)]
                    same = next((g for g in groups if g[0].material == rf.material
                                 and g[0].rms_height_m == rf.rms_height_m), None)
                    if same is None:
                        groups.append((rf, [int(f)]))
                    else:
                        same[1].append(int(f))
                found: dict = {2: [], 3: []}
                for rf, group in groups:
                    sub = np.flatnonzero(np.isin(face_at, group).any(axis=1))
                    w = use[sub]
                    wi = xp.asarray(w)
                    pr = xp.asarray(pr_h[sel][w])
                    sp, nsp = s[wi], ns[wi]
                    a2, a3 = _amplitudes(sf, rf, k, n, Rc, pr, sp, nsp, xp.asarray(scatterers.phase0_rad[rows[w]]),
                                         None if scatterers.pol_phase_rad is None
                                         else xp.asarray(scatterers.pol_phase_rad[rows[w]]), rec, tx, max_order, xp)
                    sig = xp.sqrt(xp.asarray(np.asarray(scatterers.sigma_m2)[rows[w]]))
                    ds = xp.linalg.norm(sp - pr, axis=1)
                    for order, amp, valid, p1, pm, dint in ((2, a2, v2[w], pr, sp, ds), (3, a3, v3[w], pr, pr, 2.0 * ds)):
                        if amp is None:
                            continue
                        amp_h = host(amp * sig)
                        if not np.all(np.isfinite(amp_h)):
                            raise RaytracingError("non-finite amplitude", int(center))
                        pos = None
                        for f in group:
                            r, a, e = _runs(valid & (np.abs(amp_h) > 0.0)[:, None] & (face_at[sub] == f))
                            if r.size == 0:
                                continue
                            if pos is None:
                                pos = host(equivalent_position(p1, pm, dint, Rc, xp))
                            found[order].append((w[r], a, e, pos[r], amp_h[r]))
                            refl_id = mesh.faces[f].face_id
                            key = f"{refl_id}→{sf.face_id}" + (f"→{refl_id}" if order == 3 else "")
                            fam = families.setdefault(key, {"order": order, "n_paths": 0, "sum_abs2_m2": 0.0})
                            nb = blocks[e - 1] + 1 - blocks[a]
                            fam["n_paths"] += int(nb.sum())
                            fam["sum_abs2_m2"] += float(np.sum(np.abs(amp_h[r]) ** 2 * nb))
                for order, got in found.items():
                    if not got:
                        continue
                    w, a, e, pos, amp_h = (np.concatenate(q) for q in zip(*got))
                    by = np.lexsort((a, w))                    # scatterer, then start block
                    w, a, e, pos, amp_h = w[by], a[by], e[by], pos[by], amp_h[by]
                    total += w.size
                    if total > MAX_ROWS:
                        raise RaytracingError("too many mixed paths")
                    path = np.full((w.size, 3), -1, np.int32)
                    path[:, 0], path[:, 1] = hit_tri[w, a], tri_all[rows[w]]
                    if order == 3:
                        path[:, 2] = hit_tri[w, a]
                    rng = np.stack([blocks[a], blocks[e - 1] + 1], axis=1).astype(np.int32)
                    parts.append(EquivalentScatterers(pos, amp_h, np.full(w.size, order, np.int8),
                                                      np.ones(w.size, np.int8), rng, path, rows[w].astype(np.int64)))
    return EquivalentScatterers.concat(parts), families


def _amplitudes(sf, reflector, k, n, R, pr, s, ns, phi, pol, rec, tx, max_order, xp):
    """Channel amplitudes (unit sigma_i) of order 2 and order 3 (None when max_order is 2)."""
    m = s.shape[0]
    k1 = pr - R
    k1 = k1 / xp.linalg.norm(k1, axis=1, keepdims=True)
    k2 = s - pr
    k2 = k2 / xp.linalg.norm(k2, axis=1, keepdims=True)
    u = R - s
    u = u / xp.linalg.norm(u, axis=1, keepdims=True)
    h1, v1 = hv_basis(k1, xp)
    e1 = xp.stack([h1, v1], axis=2).astype(xp.complex128)                   # transmit vectors along the reflected leg
    gs, gp, _ko, sh, pin, pout = coherent_reflection(reflector.material, reflector.rms_height_m, k, n, k1, xp)
    a = reflect_field(e1, gs, gp, sh, pin, pout, xp)                        # incident field at the scatterer
    hb, vb = hv_basis(-u, xp)
    b = xp.stack([hb, vb], axis=2)                                          # radar vectors along the direct leg
    if pol is None:
        pol = xp.zeros((m, 2))
    ci = -xp.sum(k2 * ns, axis=1)
    co = xp.sum(u * ns, axis=1)
    lim = float(np.cos(GRAZING_LIMIT_RAD)) if sf.scattering is not None else 0.0
    ph = xp.exp(1j * phi)
    F = scatter_vector(sf, k, ns, k2, u, a, phi, pol, xp)
    X = xp.einsum("nip,niq->npq", b, F)
    a2 = xp.where((ci > lim) & (co > lim), (X[:, rec, tx] + X[:, tx, rec]) * ph, 0.0)
    if max_order < 3:
        return a2, None
    F = scatter_vector(sf, k, ns, k2, -k2, a, phi, pol, xp)
    Y = xp.einsum("nip,niq->npq", a, F)
    return a2, xp.where(ci > lim, Y[:, rec, tx] * ph, 0.0)
