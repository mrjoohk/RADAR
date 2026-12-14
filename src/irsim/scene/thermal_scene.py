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
        if name not in ("solar_absorptivity", "emissivity_lw", "layers", "back", "source"):
            raise ConfigError(f"{key}.{name}", "unknown_key", "")
    alpha = _num(f"{key}.solar_absorptivity", thermal.get("solar_absorptivity"), 0.0, 1.0)
    eps = _num(f"{key}.emissivity_lw", thermal.get("emissivity_lw"), 0.0, 1.0)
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
    return ThermalMaterial(alpha, eps, ro(np.array(rows, dtype=np.float64)), spec, src)


# ------------------------------------------------------------------ UF-02-10
@traced("irsim.scene.subdivide_mesh")
def subdivide_mesh(mesh: SceneMesh, max_facet_m: float) -> SceneMesh:
    """Bisect triangles at the midpoint of their longest edge until every edge ≤ max_facet_m (UF-02-10).

    Face attributes are inherited; new vertices are appended (T-junctions allowed).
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
    verts = [v]
    n_v = v.shape[0]
    changed = False
    for _ in range(MAX_ITER):
        allv = np.concatenate(verts) if len(verts) > 1 else verts[0]
        p = allv[f]                                                   # [F,3,3]
        e = np.stack([np.linalg.norm(p[:, 1] - p[:, 0], axis=1), np.linalg.norm(p[:, 2] - p[:, 1], axis=1),
                      np.linalg.norm(p[:, 0] - p[:, 2], axis=1)], axis=1)
        split = e.max(axis=1) > max_facet_m
        if not split.any():
            break
        changed = True
        idx = np.nonzero(split)[0]
        k = e[idx].argmax(axis=1)                                     # longest edge (k, k+1)
        a = f[idx, k]
        b = f[idx, (k + 1) % 3]
        c = f[idx, (k + 2) % 3]
        mid = 0.5 * (allv[a] + allv[b])
        m = n_v + np.arange(idx.size)
        n_v += idx.size
        verts = [allv, mid]
        f1 = np.stack([a, m, c], axis=1)
        f2 = np.stack([m, b, c], axis=1)
        keep = ~split
        f = np.concatenate([f[keep], f1, f2])
        src = np.concatenate([src[keep], src[idx], src[idx]])
        if f.shape[0] > MAX_FACES:
            raise ConfigError("thermal.max_facet_m", "mesh_too_large", f"{f.shape[0]} faces after subdivision")
    else:
        raise SceneError("subdivision_diverged", f"edges still above {max_facet_m} m after {MAX_ITER} passes")
    if not changed:
        return mesh
    allv = np.concatenate(verts) if len(verts) > 1 else verts[0]
    order = np.argsort(src, kind="stable")                              # keep faces grouped by source face
    f, src = f[order], src[order]
    p = allv[f]
    area = 0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
    return dataclasses.replace(mesh, vertices=ro(allv), faces=ro(f.astype(np.int32)), area_m2=ro(area),
                               **{k: ro(np.asarray(a)[src]) for k, a in attrs.items()})
