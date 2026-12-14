"""IF-03 P1-3 (2026-12-05) — cause-level speckle structure of the scene.

UF-03-06 face_frame             UF-03-07 select_density_rule   UF-03-08 sample_face
UF-03-09 apply_texture          UF-03-10 make_microclusters    UF-03-11 apply_epoch_displacement

All random draws come from the host streams handed in (scene stream for UF-03-08..10, epoch stream for
UF-03-11); nothing here depends on the trajectory (REQ-017, P1-D4).
"""
from __future__ import annotations

import dataclasses
import math

import numpy as np

from .errors import SceneError
from .types import DerivedQuantities, FaceFrame, Scatterers, TargetRecord

MAX_POINTS = 10_000_000
MAX_TEXTURE_PATCHES = 10_000_000
PLANARITY_TOL_M = 1e-3
MIN_AREA_M2 = 1e-9
EAST = np.array([1.0, 0.0, 0.0])
NORTH = np.array([0.0, 1.0, 0.0])
UP = np.array([0.0, 0.0, 1.0])
ENU_AXES = (EAST, NORTH, UP)


# ------------------------------------------------------------------ UF-03-06
def _newell(p: np.ndarray) -> np.ndarray:
    return np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)


def _plane_distance_leave_one_out(p: np.ndarray) -> float:
    """max_i distance of vertex i from the Newell plane of the other vertices (0 for triangles)."""
    if len(p) <= 3:
        return 0.0
    worst = 0.0
    for i in range(len(p)):
        q = np.delete(p, i, axis=0)
        n = _newell(q)
        nn = np.linalg.norm(n)
        if nn == 0.0:
            continue
        worst = max(worst, abs(float((p[i] - q.mean(axis=0)) @ (n / nn))))
    return worst


def face_frame(polygon_m, target_id: str = "surface", z_m: float | None = None) -> FaceFrame:
    """Validate a planar polygon and build its frame: Newell normal (CCW front side), u = East projected
    (North if |n·E| > 0.9), v = n × u, uv vertices (CCW), true area. P0 format [M, 2] + z_m: n = Up, u = E."""
    from .scene import _is_simple, _signed_area
    p = np.asarray(polygon_m, dtype=np.float64)
    if p.ndim != 2 or p.shape[0] < 3 or p.shape[1] not in (2, 3) or not np.all(np.isfinite(p)):
        raise SceneError("invalid polygon", target_id)
    if p.shape[1] == 2:
        if z_m is None or not math.isfinite(float(z_m)):
            raise SceneError("invalid polygon", target_id)
        area = _signed_area(p)
        if abs(area) < MIN_AREA_M2 or not _is_simple(p):
            raise SceneError("invalid polygon", target_id)
        if area < 0:
            p = p[::-1].copy()
        origin = np.array([p[:, 0].mean(), p[:, 1].mean(), float(z_m)])
        uv = p - origin[:2]
        return FaceFrame(origin, EAST.copy(), NORTH.copy(), UP.copy(), uv, abs(area), 0.0)
    n = _newell(p)
    nn = float(np.linalg.norm(n))
    if not nn > 2.0 * MIN_AREA_M2:
        raise SceneError("invalid polygon", target_id)
    n = n / nn
    planarity = _plane_distance_leave_one_out(p)
    if planarity > PLANARITY_TOL_M:
        raise SceneError("non-planar polygon", target_id)
    origin = p.mean(axis=0)
    ref = EAST if abs(float(n @ EAST)) <= 0.9 else NORTH
    u = ref - float(ref @ n) * n
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    d = p - origin
    uv = np.column_stack([d @ u, d @ v])
    area = _signed_area(uv)
    if area < MIN_AREA_M2 or not _is_simple(uv):
        raise SceneError("invalid polygon", target_id)
    return FaceFrame(origin, u, v, n, uv, area, planarity)


# ------------------------------------------------------------------ UF-03-07
def target_uses_p1(t: dict) -> bool:
    poly = t.get("polygon_m")
    return ("texture" in t or "microstructure" in t or "scattering" in t      # P1-2: scattering faces (UF-03-07)
            or (poly is not None and len(poly) > 0 and len(poly[0]) == 3))


def select_density_rule(target_spec: dict, scene_seed_given: bool, derived: DerivedQuantities) -> tuple:
    """(cell_area_m2, rule): slant_cell (c/2B · λ/2Ψ, trajectory-free) for 3D/texture/microstructure/scattering
    faces or when scene.seed is given, otherwise the P0 ground cell (P1-D1; scattering faces P1-2)."""
    tid = target_spec.get("id")
    if target_spec.get("kind") != "surface":
        raise SceneError("not a surface target", tid)
    if scene_seed_given or target_uses_p1(target_spec):
        cell, rule = derived.density_cell_slant_m2, "slant_cell"
    else:
        cell, rule = derived.resolution_cell_area_m2, "ground_cell_p0"
    if not (math.isfinite(cell) and cell > 0.0):
        raise SceneError("cell area must be > 0", tid)
    return float(cell), rule


# ------------------------------------------------------------------ UF-03-08
def sample_face(face: FaceFrame, sigma0_db: float | None, density: int, cell_area_m2: float,
                rng: np.random.Generator, target_id: str = "surface") -> Scatterers:
    """Uniform sub-scatterers on the face (same RNG order as UF-03-03); Σσ = σ⁰·A_true; pattern `face:<id>`.

    P1-2: sigma0_db None is a scattering face sampled at unit σ⁰ (Σσ = A_true); its channel σ⁰ is applied per
    pulse by the ChannelPattern, and the record keeps sigma0_db None."""
    from .scene import _sample_polygon_points
    if not isinstance(density, (int, np.integer)) or density < 10:
        raise SceneError("density below 10 per resolution cell", target_id)
    if sigma0_db is not None and not (-60.0 <= sigma0_db <= 10.0):
        raise SceneError("sigma0_db outside [-60, 10]", target_id)
    if not (math.isfinite(cell_area_m2) and cell_area_m2 > 0):
        raise SceneError("cell area must be > 0", target_id)
    area = float(face.area_m2)
    n = int(math.ceil(density * area / cell_area_m2))
    if n > MAX_POINTS:
        raise SceneError(f"too many sub-scatterers: {n} (~{n * 64 / 1e9:.2f} GB)", target_id)
    uv, phase, tri = _sample_polygon_points(face.uv_m, n, rng, with_triangle=True)
    pos = face.to_xyz(uv)
    sigma_each = (1.0 if sigma0_db is None else 10.0 ** (sigma0_db / 10.0)) * area / n
    centroid = pos.mean(axis=0) if n else face.origin_m.copy()
    name = f"face:{target_id}"
    rec = TargetRecord(target_id, "surface", slice(0, n), centroid,
                       sigma0_db=None if sigma0_db is None else float(sigma0_db),
                       polygon_m=face.to_xyz(face.uv_m), pattern=name, normal=face.normal.copy(), area_true_m2=area,
                       n_points=n)
    # tri_id: local ear-clip triangle of each point (P1-1); assemble_scatterers drops it, build_scene_and_mesh maps it
    return Scatterers(pos, np.full(n, sigma_each), phase, np.full(n, -1, np.int32), (), (rec,), (name,), tri_id=tri)


# ------------------------------------------------------------------ UF-03-09
def apply_texture(sigma_m2: np.ndarray, pos_m: np.ndarray, face: FaceFrame, texture: dict,
                  rng: np.random.Generator) -> tuple:
    """σ·τ with τ ~ Gamma(ν, 1/ν) per patch_m square in face coordinates (grid from the vertex bbox,
    drawn row-major (n_v, n_u) in one call, independent of the point count)."""
    nu = float(texture.get("nu", float("nan")))
    L = float(texture.get("patch_m", float("nan")))
    if texture.get("model", "gamma") != "gamma" or not (0.5 <= nu <= 100.0) or not (math.isfinite(L) and L > 0):
        raise SceneError("texture out of range")
    lo = face.uv_m.min(axis=0)
    hi = face.uv_m.max(axis=0)
    n_u = max(1, int(math.ceil((hi[0] - lo[0]) / L)))
    n_v = max(1, int(math.ceil((hi[1] - lo[1]) / L)))
    if n_u * n_v > MAX_TEXTURE_PATCHES:
        raise SceneError("too many texture patches")
    tau = rng.gamma(nu, 1.0 / nu, size=(n_v, n_u))
    sig = np.asarray(sigma_m2, dtype=np.float64)
    if sig.size:
        uv = face.to_uv(pos_m)
        iu = np.clip(np.floor((uv[:, 0] - lo[0]) / L).astype(np.int64), 0, n_u - 1)
        iv = np.clip(np.floor((uv[:, 1] - lo[1]) / L).astype(np.int64), 0, n_v - 1)
        out = sig * tau[iv, iu]
    else:
        out = sig.copy()
    corner = face.origin_m + lo[0] * face.u + lo[1] * face.v
    record = {"nu": nu, "patch_m": L, "origin_m": corner, "u": face.u.copy(), "v": face.v.copy(),
              "n_patches": (n_u, n_v)}
    return out, record


# ------------------------------------------------------------------ UF-03-10
def make_microclusters(partial: Scatterers, axes: tuple, microstructure: dict, rng: np.random.Generator,
                       axes_label: str = "face") -> Scatterers:
    """Replace each point by m micro-points uniform in the box [−D/2, D/2] (axes u, v, n), independent uniform
    phases, σ/m each. Rows of parent i: i·m .. i·m + m − 1. RNG: positions 3mN, then phases mN."""
    A = np.vstack([np.asarray(a, dtype=np.float64) for a in axes])
    if A.shape != (3, 3) or not np.all(np.isfinite(A)) or np.max(np.abs(A @ A.T - np.eye(3))) > 1e-12:
        raise SceneError("invalid microstructure axes")
    m = int(microstructure["m"])
    D = np.asarray(microstructure["size_m"], dtype=np.float64)
    if m < 1 or D.shape != (3,) or not np.all(np.isfinite(D)) or np.any(D < 0):
        raise SceneError("invalid microstructure")
    N = partial.n
    if m * N > MAX_POINTS:
        raise SceneError(f"too many sub-scatterers: {m * N}")
    ms_rec = {"m": m, "size_m": D.tolist(), "axes": axes_label}
    recs = tuple(dataclasses.replace(r, index=slice(r.index.start * m, r.index.stop * m),
                                     n_points=(r.index.stop - r.index.start) * m, microstructure=dict(ms_rec))
                 for r in partial.targets)
    if N == 0:
        return dataclasses.replace(partial, targets=recs)
    off = ((rng.random(3 * m * N).reshape(N * m, 3) - 0.5) * D) @ A
    phase = 2.0 * math.pi * rng.random(m * N)
    phase = np.where(phase >= 2.0 * math.pi, 0.0, phase)
    pos = np.repeat(np.asarray(partial.pos_m, dtype=np.float64), m, axis=0) + off
    sig = np.repeat(np.asarray(partial.sigma_m2, dtype=np.float64) / m, m)
    pid = np.repeat(np.asarray(partial.pattern_id, dtype=np.int32), m)
    return Scatterers(pos, sig, phase, pid, partial.patterns, recs, partial.pattern_refs)


# ------------------------------------------------------------------ UF-03-11
def apply_epoch_displacement(scatterers: Scatterers, epoch: dict, rng_epoch: np.random.Generator) -> Scatterers:
    """Add N(0, diag σ²) to every point of the listed targets (scene target order, [n, 3] row order) from the
    epoch stream only; σ, phase, patterns unchanged. σ = 0 returns the input object without drawing."""
    from .types import _ro
    sig = np.asarray(epoch.get("sigma_m"), dtype=np.float64)
    if sig.shape != (3,) or not np.all(np.isfinite(sig)) or np.any(sig < 0):
        raise SceneError("epoch sigma out of range")
    listed = epoch.get("targets")
    ids = [r.id for r in scatterers.targets]
    if listed is not None:
        missing = [t for t in listed if t not in ids]
        if missing:
            raise SceneError("unknown epoch target", missing[0])
    if not np.any(sig > 0):
        return scatterers
    sel = set(ids if listed is None else listed)
    pos = np.array(scatterers.pos_m, dtype=np.float64, copy=True)
    recs = []
    for r in scatterers.targets:
        if r.id in sel:
            n = r.index.stop - r.index.start
            if n > 0:
                pos[r.index] += rng_epoch.standard_normal((n, 3)) * sig
            r = dataclasses.replace(r, epoch_sigma_m=sig.copy())
        recs.append(r)
    return dataclasses.replace(scatterers, pos_m=_ro(pos), targets=tuple(recs))


# ------------------------------------------------------------------ helpers for UF-03-05
def planned_points(t: dict, scene_seed_given: bool, derived: DerivedQuantities) -> int:
    """Point count a target will produce (micro-points included), computed before any random draw."""
    m = int(t["microstructure"]["m"]) if "microstructure" in t else 1
    if t["kind"] != "surface":
        return m
    cell, _ = select_density_rule(t, scene_seed_given, derived)
    poly = np.asarray(t["polygon_m"], dtype=np.float64)
    area = face_frame(poly, t["id"], z_m=t.get("z_m", 0.0)).area_m2
    return int(math.ceil(int(t["density"]) * area / cell)) * m
