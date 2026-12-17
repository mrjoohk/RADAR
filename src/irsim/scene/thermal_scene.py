"""IF-02 P1 scene parts.

UF-02-07 build_thermal_material   UF-02-10 subdivide_mesh
"""
from __future__ import annotations

import dataclasses
import math

import numpy as np

from radarsim.trace import traced

from ..errors import ConfigError, SceneError
from ..types import BackSpec, SceneMesh, ThermalMaterial, ro

MAX_FACES = 5_000_000
MAX_ITER = 64
BACK_TYPES = ("adiabatic", "fixed_temp", "convective", "heat_flux", "exposed")


def _num(key: str, v, lo: float | None = None, hi: float | None = None, lo_open: bool = False) -> float:
    if v is None:
        raise ConfigError(key, "missing_required", "")
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ConfigError(key, "type_mismatch", repr(v), v)
    f = float(v)
    if not math.isfinite(f):
        raise ConfigError(key, "non_finite", repr(v), v)
    if (lo is not None and (f < lo or (lo_open and f == lo))) or (hi is not None and f > hi):
        raise ConfigError(key, "out_of_range", f"{f}", f)
    return f


# ------------------------------------------------------------------ UF-02-07
@traced("irsim.scene.build_thermal_material", assumptions=("A14",))
def build_thermal_material(material_id: str, thermal: dict | None) -> ThermalMaterial:
    """Validate a material's thermal section and pack its layers (UF-02-07)."""
    key = f"materials.{material_id}.thermal"
    if not isinstance(thermal, dict):
        raise ConfigError(key, "missing_required", "a solved facet needs a thermal section")
    for name in thermal:
        if name not in ("solar_absorptivity", "solar_transmittance", "refractive_index", "emissivity_lw", "layers",
                        "back", "source"):
            raise ConfigError(f"{key}.{name}", "unknown_key", "")
    alpha = _num(f"{key}.solar_absorptivity", thermal.get("solar_absorptivity"), 0.0, 1.0)
    eps = _num(f"{key}.emissivity_lw", thermal.get("emissivity_lw"), 0.0, 1.0)
    tau = 0.0
    if thermal.get("solar_transmittance") is not None:
        tau = _num(f"{key}.solar_transmittance", thermal.get("solar_transmittance"), 0.0, 1.0)
        if alpha + tau > 1.0 + 1e-9:
            raise ConfigError(f"{key}.solar_transmittance", "out_of_range",
                              f"solar_absorptivity {alpha} + solar_transmittance {tau} > 1", tau)
    n_s = None
    if thermal.get("refractive_index") is not None:              # REQ-035: τ_s(θ) of a pane
        n_s = _num(f"{key}.refractive_index", thermal.get("refractive_index"), 1.0, 4.0, lo_open=True)
        if tau <= 0.0:
            n_s = None
    src = thermal.get("source")
    if src is None or (isinstance(src, str) and not src.strip()):
        raise ConfigError(f"{key}.source", "missing_source", "")
    layers = thermal.get("layers")
    if not isinstance(layers, list) or not 1 <= len(layers) <= 50:
        raise ConfigError(f"{key}.layers", "out_of_range", "1 to 50 layers", None if layers is None else len(layers))
    rows = []
    for i, lay in enumerate(layers):
        lk = f"{key}.layers[{i}]"
        if not isinstance(lay, dict):
            raise ConfigError(lk, "type_mismatch", "expected a mapping")
        rows.append([_num(f"{lk}.thickness_m", lay.get("thickness_m"), 1e-4),
                     _num(f"{lk}.k_wmk", lay.get("k_wmk"), 0.0, lo_open=True),
                     _num(f"{lk}.rho_kgm3", lay.get("rho_kgm3"), 0.0, lo_open=True),
                     _num(f"{lk}.cp_jkgk", lay.get("cp_jkgk"), 0.0, lo_open=True)])
    back = thermal.get("back", {"type": "adiabatic"})
    bk = f"{key}.back"
    if not isinstance(back, dict) or back.get("type") not in BACK_TYPES:
        raise ConfigError(f"{bk}.type", "invalid_choice", repr(back), back)
    t = back["type"]
    if t == "fixed_temp":
        spec = BackSpec(t, t_k=_num(f"{bk}.t_k", back.get("t_k"), 150.0, 2000.0))
    elif t == "convective":
        spec = BackSpec(t, t_k=_num(f"{bk}.t_k", back.get("t_k"), 150.0, 2000.0),
                        h_wm2k=_num(f"{bk}.h_wm2k", back.get("h_wm2k"), 0.0))
    elif t == "heat_flux":
        spec = BackSpec(t, q_wm2=_num(f"{bk}.q_wm2", back.get("q_wm2")))
    else:
        spec = BackSpec(t)
    return ThermalMaterial(alpha, eps, ro(np.array(rows, dtype=np.float64)), spec, src, tau, n_s)


def _lex_greater(pa: np.ndarray, pb: np.ndarray) -> np.ndarray:
    """Row-wise (x, y, z) lexicographic pa > pb."""
    d = pa != pb
    i = np.argmax(d, axis=1)
    r = np.arange(pa.shape[0])
    return d.any(axis=1) & (pa[r, i] > pb[r, i])


def _split_marked(f: np.ndarray, mid: np.ndarray, src: np.ndarray, v: np.ndarray):
    """Split each face by its marked edges (mid ≥ 0): 1 → 2 faces, 2 → 3, 3 → 4; orientation kept."""
    k = (mid >= 0).sum(axis=1)
    out_f, out_s = [f[k == 0]], [src[k == 0]]
    for n_marked in (1, 2, 3):
        sel = np.nonzero(k == n_marked)[0]
        if sel.size == 0:
            continue
        ff, mm, ss = f[sel], mid[sel], src[sel]
        if n_marked == 3:
            a, b, c = ff.T
            mab, mbc, mca = mm.T
            new = [np.stack(x, axis=1) for x in ((a, mab, mca), (mab, b, mbc), (mca, mbc, c), (mab, mbc, mca))]
        else:
            # rotate so that (n_marked = 1) edge 0 is the marked one, (n_marked = 2) edge 2 is the unmarked one
            r = np.argmax(mm >= 0, axis=1) if n_marked == 1 else (np.argmin(mm >= 0, axis=1) + 1) % 3
            rows = np.arange(sel.size)
            a, b, c = (ff[rows, (r + j) % 3] for j in range(3))
            m0, m1 = mm[rows, r % 3], mm[rows, (r + 1) % 3]
            if n_marked == 1:
                new = [np.stack((a, m0, c), axis=1), np.stack((m0, b, c), axis=1)]
            else:
                # corner triangle at b, then the quad (a, m0, m1, c) cut along its shorter diagonal
                d1 = np.linalg.norm(v[a] - v[m1], axis=1)
                d2 = np.linalg.norm(v[m0] - v[c], axis=1)
                use1 = (d1 <= d2)[:, None]
                t1 = np.where(use1, np.stack((a, m0, m1), axis=1), np.stack((a, m0, c), axis=1))
                t2 = np.where(use1, np.stack((a, m1, c), axis=1), np.stack((m0, m1, c), axis=1))
                new = [np.stack((m0, b, m1), axis=1), t1, t2]
        out_f += new
        out_s += [ss] * len(new)
    return np.concatenate(out_f).astype(np.int64), np.concatenate(out_s)


# ------------------------------------------------------------------ UF-02-10
@traced("irsim.scene.subdivide_mesh")
def subdivide_mesh(mesh: SceneMesh, max_facet_m: float) -> SceneMesh:
    """Split every edge longer than max_facet_m at its midpoint until all edges fit (UF-02-10).

    A midpoint is shared by every face with that edge, so the result has no T-junctions (they left
    sub-pixel cracks in the rendered image). Faces with 1, 2 or 3 split edges become 2, 3 or 4 faces.
    Face attributes are inherited; new vertices are appended.
    """
    if not max_facet_m > 0:
        raise ConfigError("thermal.max_facet_m", "out_of_range", f"{max_facet_m}", max_facet_m)
    v = np.asarray(mesh.vertices, dtype=np.float64)
    f = np.asarray(mesh.faces, dtype=np.int64)
    if f.shape[0] == 0:
        return mesh
    attrs = {"normal": mesh.normal, "material_idx": mesh.material_idx, "object_idx": mesh.object_idx,
             "part_idx": mesh.part_idx, "fixed_temperature_k": mesh.fixed_temperature_k}
    if mesh.src_face is not None:
        attrs["src_face"] = mesh.src_face
    src = np.arange(f.shape[0])
    allv = v
    changed = False
    for _ in range(MAX_ITER):
        p = allv[f]                                                   # [F,3,3]
        e = np.stack([np.linalg.norm(p[:, (i + 1) % 3] - p[:, i], axis=1) for i in range(3)], axis=1)
        mark = e > max_facet_m                                        # edge i = (v_i, v_{i+1})
        if not mark.any():
            break
        changed = True
        # one midpoint per geometric edge, shared by every face that has it (no T-junctions)
        a_i = f[mark]
        b_i = np.stack([f[:, 1], f[:, 2], f[:, 0]], axis=1)[mark]
        pa, pb = allv[a_i], allv[b_i]
        swap = _lex_greater(pa, pb)                                   # canonical endpoint order per edge
        first = np.where(swap[:, None], pb, pa)
        second = np.where(swap[:, None], pa, pb)
        key = np.concatenate([first, second], axis=1)
        uniq, inv = np.unique(key, axis=0, return_inverse=True)
        mids = 0.5 * (uniq[:, :3] + uniq[:, 3:])
        mid_idx = np.full(f.shape, -1, dtype=np.int64)
        mid_idx[mark] = allv.shape[0] + inv.reshape(-1)
        allv = np.concatenate([allv, mids])
        f, src = _split_marked(f, mid_idx, src, allv)
        if f.shape[0] > MAX_FACES:
            raise ConfigError("thermal.max_facet_m", "mesh_too_large", f"{f.shape[0]} faces after subdivision")
    else:
        raise SceneError("subdivision_diverged", f"edges still above {max_facet_m} m after {MAX_ITER} passes")
    if not changed:
        return mesh
    order = np.argsort(src, kind="stable")                              # keep faces grouped by source face
    f, src = f[order], src[order]
    p = allv[f]
    area = 0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
    return dataclasses.replace(mesh, vertices=ro(allv), faces=ro(f.astype(np.int32)), area_m2=ro(area),
                               **{k: ro(np.asarray(a)[src]) for k, a in attrs.items()})
