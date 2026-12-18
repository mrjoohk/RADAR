"""IF-03 P1-5 (REQ-043 ~ REQ-047): canopy rows of the ground under a volume target, UF-03-27 assign_land_cover_models
and the volume rows appended after every target (P15-D1, P15-D2).

Volume rows come only from the volume stream SeedSequence(scene.seed or run.seed).spawn(5)[4], drawn in target order:
a kind volume target (its ground polygon) as one region, a geo target triangle by triangle and, inside a triangle, its
volume classes in ascending code order. The scene and pol streams are untouched, so a config whose volume target is
replaced by the same polygon surface gives bit-identical other rows.
"""
from __future__ import annotations

import dataclasses
import math

import numpy as np

from .errors import SceneError
from .scattering.volume import VolumePattern, sample_volume_scatterers
from .types import CanopyRows, Scatterers, _ro

DB_PER_NP = 10.0 * math.log10(math.e)
UP = np.array([0.0, 0.0, 1.0])


def volume_rng(vc) -> np.random.Generator:
    seed = vc.get("scene.seed")
    seed = int(vc["run.seed"] if seed is None else seed)
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed).spawn(5)[4]))


def kappa_np(spec: dict) -> float:
    return float(spec["extinction_db_per_m"]) / DB_PER_NP


def gamma0_lin(spec: dict) -> float:
    return 10.0 ** (float(spec["gamma0_db"]) / 10.0)


@dataclasses.dataclass
class CanopyPart:
    """Canopy rows of one partial (aligned with its rows)."""
    depth: np.ndarray
    normal: np.ndarray
    kappa: np.ndarray

    @staticmethod
    def none(n: int) -> "CanopyPart":
        return CanopyPart(np.zeros(n), np.broadcast_to(UP, (n, 3)).copy(), np.zeros(n))


@dataclasses.dataclass
class VolumeBlock:
    """Volume rows of one source (a volume target or one class of a geo target), appended after every target."""
    target_id: str
    pattern_name: str
    rows: object                          # scattering.volume.VolumeRows
    meta: dict


def ground_canopy(n: int, volume: dict) -> CanopyPart:
    """Ground rows under a flat volume target: d = h_v, normal +z (UF-03-05 P1-5)."""
    return CanopyPart(np.full(n, float(volume["canopy_height_m"])), np.broadcast_to(UP, (n, 3)).copy(),
                      np.full(n, kappa_np(volume)))


def polygon_volume_block(t: dict, cell: float, rng) -> VolumeBlock:
    v = t["volume"]
    rows = sample_volume_scatterers(np.asarray(t["polygon_m"], np.float64), float(v["canopy_height_m"]), kappa_np(v),
                                    gamma0_lin(v), int(v["density"]), cell, UP, rng, base_z_m=float(t["z_m"]),
                                    target_id=t["id"])
    return VolumeBlock(t["id"], f"volume:{t['id']}", rows, dict(v))


# ------------------------------------------------------------------ UF-03-27
def assign_land_cover_models(part: Scatterers, tri_id: np.ndarray, mesh, land_cover, frame, cell: float,
                             footprints, rng, pol: str, ground_spec: dict, material, k_rad: float, patterns: tuple,
                             geo_id: str):
    """Land-cover models of the geo terrain rows and the volume rows of its volume classes (UF-03-27).

    Args:
        part: the terrain partial (rows of the ground group; pattern ids are global ids into `patterns`).
        tri_id: int32 [n] SceneMesh triangle of each row.
        mesh: SceneMesh (terrain triangles: vertices, tri_normal); land_cover: geo.landcover.LandCover; frame: EnuFrame.
        cell: rho_r * rho_az; footprints: building footprints [k, 2] (rows inside are not created).
        rng: volume stream; pol: radar channel; ground_spec: the terrain ground surface (sigma0_db or scattering).
        material: callable(material spec, id) -> MaterialRecord; k_rad: wavenumber; patterns: current patterns.
        geo_id: id of the geo target.
    Returns:
        (part with water rows on bragg patterns, CanopyPart of the rows, patterns, [VolumeBlock per volume class],
         land_cover record {class_sub_scatterers, class_volume_scatterers}).
    Raises:
        SceneError: a row whose class has no entry in the table (UF-11-07 prevents it).
    """
    from .geo.landcover import lookup_land_cover
    from .geo.terrain import point_in_polygon
    from .mesh import scattering_spec
    from .scattering import ChannelPattern
    pos = np.asarray(part.pos_m, np.float64)
    n = len(pos)
    codes, hv, _src = lookup_land_cover(land_cover, pos, frame) if n else (np.zeros(0, np.uint8), np.zeros(0), None)
    table = land_cover.class_table
    unknown = sorted({int(c) for c in np.unique(codes)} - set(table))
    if unknown:
        raise SceneError(f"land-cover codes {unknown} have no class", geo_id)
    unchecked = sorted({int(c) for c in np.unique(codes)} - set(land_cover.codes_in_region))
    if unchecked:                                      # 3-Gate 2026-12-18: no class the UF-01-12 rules did not see
        raise SceneError(f"land-cover codes {unchecked} of terrain rows are neither in the region nor at a terrain vertex",
                         geo_id)
    canopy = CanopyPart.none(n)
    nrm = mesh.tri_normal[tri_id] if n else np.zeros((0, 3))
    pid = np.asarray(part.pattern_id, np.int32).copy()
    sig = np.asarray(part.sigma_m2, np.float64).copy()
    sigma0_ground = 10.0 ** (ground_spec["sigma0_db"] / 10.0) if "sigma0_db" in ground_spec else None
    counts = {}
    for code in sorted(int(c) for c in np.unique(codes)):
        sel = codes == code
        counts[code] = int(sel.sum())
        spec = table[code]
        if spec["kind"] == "volume":
            canopy.depth[sel] = hv[sel] * nrm[sel, 2]
            canopy.normal[sel] = nrm[sel]
            canopy.kappa[sel] = kappa_np(spec)
        elif spec["kind"] == "water":
            sc = scattering_spec({"model": "bragg_wind", "u10_m_s": spec["u10_m_s"], "wind_dir_deg": spec["wind_dir_deg"]})
            mat = material(spec["material"], f"{geo_id}:class{code}")
            known = {}
            for r in np.flatnonzero(sel):
                key = tuple(np.round(nrm[r], 12))
                if key not in known:
                    known[key] = len(patterns)
                    patterns = patterns + (ChannelPattern(f"face:{geo_id}:class{code}#{len(known) - 1}", pol, sc, mat,
                                                          k_rad, tuple(nrm[r].tolist())),)
                pid[r] = known[key]
            if sigma0_ground is not None:                  # unit sigma0 on the water rows (bragg sigma0 from the pattern)
                sig[sel] = sig[sel] / sigma0_ground
    part = dataclasses.replace(part, pattern_id=pid, sigma_m2=sig)
    # volume rows: triangle order, volume classes in ascending code order inside a triangle
    vol_codes = sorted(c for c, s in table.items() if s["kind"] == "volume" and c in land_cover.codes_in_region)
    excl = [(np.asarray(q).min(axis=0), np.asarray(q).max(axis=0), np.asarray(q)) for q in footprints]
    blocks = {c: [] for c in vol_codes}
    tris = mesh.vertices_m[mesh.triangles]
    terr = sorted(set(int(t) for t in np.unique(tri_id))) if n else []
    for ti in (terr if vol_codes else []):
        xyz = tris[ti]
        normal = mesh.tri_normal[ti]
        if normal[2] < 1e-6:
            continue
        lo, hi = xyz[:, :2].min(axis=0), xyz[:, :2].max(axis=0)
        for c in vol_codes:
            spec = table[c]

            def keep(g, c=c, lo=lo, hi=hi):
                cc, _h, _s = lookup_land_cover(land_cover, g, frame)
                k = cc == c
                for qlo, qhi, q in excl:
                    if np.any(qhi < lo) or np.any(qlo > hi):
                        continue
                    k &= ~point_in_polygon(g[:, :2], q)
                return k

            def hfun(xy, xyz=xyz, c=c):
                g = np.column_stack([xy, _plane_z(xyz, xy)])
                _cc, h, _s = lookup_land_cover(land_cover, g, frame)
                return np.where(h > 0.0, h, float(spec["canopy_height_m"]))

            rows = sample_volume_scatterers(xyz, hfun, kappa_np(spec), gamma0_lin(spec), int(spec["density"]), cell,
                                            normal, rng, keep=keep, target_id=geo_id)
            blocks[c].append(rows)
    out_blocks = []
    for c in vol_codes:
        rows = _concat_rows(blocks[c])
        out_blocks.append(VolumeBlock(geo_id, f"volume:{geo_id}:class{c}", rows, {"code": c, **table[c]}))
    record = {"class_sub_scatterers": {str(k): v for k, v in counts.items()},
              "class_volume_scatterers": {str(b.meta["code"]): b.rows.n for b in out_blocks}}
    return part, canopy, patterns, out_blocks, record


def _plane_z(xyz: np.ndarray, xy: np.ndarray) -> np.ndarray:
    a, b, c = xyz
    n = np.cross(b - a, c - a)
    return a[2] - (n[0] * (xy[:, 0] - a[0]) + n[1] * (xy[:, 1] - a[1])) / n[2]


def _concat_rows(parts: list):
    from .scattering.volume import VolumeRows, _empty
    parts = [p for p in parts if p.n]
    if not parts:
        return _empty()
    return VolumeRows(*(np.concatenate([getattr(p, f.name) for p in parts]) for f in dataclasses.fields(VolumeRows)))


def append_volume_rows(sc: Scatterers, canopy_parts: list, blocks: list, pol: str) -> Scatterers:
    """IF-03 rows followed by the volume rows (UF-03-05 P1-5): pattern, canopy, dipole and record fields."""
    n0 = sc.n
    pats = list(sc.patterns)
    pos, sig, ph, pid, du = [sc.pos_m], [sc.sigma_m2], [sc.phase0_rad], [sc.pattern_id], [np.zeros((n0, 3))]
    cd = [np.concatenate([c.depth for c in canopy_parts])] if canopy_parts else [np.zeros(n0)]
    cn = [np.concatenate([c.normal for c in canopy_parts])] if canopy_parts else [np.broadcast_to(UP, (n0, 3)).copy()]
    ck = [np.concatenate([c.kappa for c in canopy_parts])] if canopy_parts else [np.zeros(n0)]
    if cd[0].shape[0] != n0:
        raise SceneError("canopy rows do not match the scene rows")
    slices, off = {}, n0
    for b in blocks:
        r = b.rows
        idx = len(pats)
        pats.append(VolumePattern(b.pattern_name, pol))
        pos.append(r.pos_m)
        sig.append(r.sigma_m2)
        ph.append(r.phase0_rad)
        pid.append(np.full(r.n, idx, np.int32))
        du.append(r.dipole_u)
        cd.append(r.depth_m)
        cn.append(r.layer_normal)
        ck.append(r.kappa_np_per_m)
        slices.setdefault(b.target_id, []).append((b, slice(off, off + r.n)))
        off += r.n
    from .scene import MAX_SUB_SCATTERERS
    if off > MAX_SUB_SCATTERERS:
        raise SceneError(f"too many sub-scatterers: {off} in the scene (limit {MAX_SUB_SCATTERERS})")
    recs = []
    for rec in sc.targets:
        if rec.faces is not None and rec.land_cover is None:       # geo terrain: the face record carries it
            lcr = next((f.land_cover for f in rec.faces if f.land_cover is not None), None)
            if lcr is not None:
                rec = dataclasses.replace(rec, land_cover=lcr)
        if rec.id not in slices:
            recs.append(rec)
            continue
        parts = slices[rec.id]
        vi = slice(parts[0][1].start, parts[-1][1].stop)
        if len(parts) == 1 and "code" not in parts[0][0].meta:
            vol = {**parts[0][0].meta, "n_volume": vi.stop - vi.start, "volume_index": vi}
        else:
            vol = {"classes": {str(b.meta["code"]): {**{k: v for k, v in b.meta.items() if k != "code"},
                                                     "n_volume": s.stop - s.start} for b, s in parts},
                   "n_volume": vi.stop - vi.start, "volume_index": vi}
        recs.append(dataclasses.replace(rec, volume=vol))
    pol_phase = sc.pol_phase_rad
    if pol_phase is not None:
        pol_phase = np.concatenate([pol_phase, np.zeros((off - n0, 2))])
    tri = sc.tri_id
    if tri is not None:
        tri = np.concatenate([tri, np.full(off - n0, -1, np.int32)])
    depth = np.concatenate(cd)
    canopy = CanopyRows(_ro(depth), _ro(np.concatenate(cn)), _ro(np.concatenate(ck))) if np.any(depth > 0.0) else None
    return dataclasses.replace(
        sc, pos_m=_ro(np.concatenate(pos)), sigma_m2=_ro(np.concatenate(sig)), phase0_rad=_ro(np.concatenate(ph)),
        pattern_id=_ro(np.concatenate(pid).astype(np.int32)), patterns=tuple(pats), targets=tuple(recs),
        pol_phase_rad=None if pol_phase is None else _ro(pol_phase), tri_id=None if tri is None else _ro(tri),
        canopy=canopy, dipole_u=_ro(np.concatenate(du)) if blocks else None,
        volume_rows=slice(n0, off) if blocks else None)
