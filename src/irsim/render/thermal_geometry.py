"""IF-04 P1 thermal-geometry queries.

UF-04-10 sky_view_factors   UF-04-11 lit_fraction
"""
from __future__ import annotations

import math

import numpy as np

from radarsim.trace import traced

from ..errors import ConfigError
from ..types import SceneMesh, SunState, ThermalFacets
from .shadow import ShadowMap, build_shadow_map, lit_by_shadow_map

GOLDEN_ANGLE = math.pi * (3.0 - math.sqrt(5.0))


def fibonacci_hemisphere(d: int) -> np.ndarray:
    """D directions with z > 0 of equal solid angle 2π/D (z uniform in (0, 1), golden-angle azimuth)."""
    i = np.arange(d)
    z = 1.0 - (i + 0.5) / d
    r = np.sqrt(1.0 - z * z)
    phi = i * GOLDEN_ANGLE
    return np.column_stack([r * np.cos(phi), r * np.sin(phi), z])


def _visible(mesh: SceneMesh, w: np.ndarray, pts: np.ndarray, normals: np.ndarray, texel_m: float,
             backend_kind: str) -> np.ndarray:
    if mesh.n_faces == 0:
        return (normals @ w > 0).astype(np.float64)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    box = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    smap = build_shadow_map(mesh, w, box, texel_m, backend_kind, cover_mesh=False)
    planes = (mesh.normal, mesh.vertices[mesh.faces[:, 0]])
    lit, _ = lit_by_shadow_map(smap, pts, normals, w, planes)
    return lit.astype(np.float64)


@traced("irsim.render.sky_view_factors", assumptions=("A12",))
def sky_view_factors(facets: ThermalFacets, points: np.ndarray, mesh: SceneMesh, n_dirs: int, texel_m: float,
                     backend_kind: str = "cpu") -> np.ndarray:
    """V = (1/π)·Σ_d vis̄_d·max(0, n·ω_d)·2π/D per facet; far-ground facets are 1 (UF-04-10)."""
    if n_dirs < 64:
        raise ConfigError("thermal.svf_directions", "out_of_range", f"{n_dirs} < 64", n_dirs)
    nf, s = points.shape[:2]
    pts = points.reshape(-1, 3)
    nrm = np.repeat(facets.normal, s, axis=0)
    acc = np.zeros(nf)
    for w in fibonacci_hemisphere(n_dirs):
        cosw = np.maximum(0.0, facets.normal @ w)
        if not np.any(cosw > 0):
            continue
        vis = _visible(mesh, w, pts, nrm, texel_m, backend_kind).reshape(nf, s).mean(axis=1)
        acc += vis * cosw
    v = np.clip(acc * (2.0 / n_dirs), 0.0, 1.0)
    v[facets.kind == 2] = 1.0
    return v


@traced("irsim.render.lit_fraction")
def lit_fraction(facets: ThermalFacets, points: np.ndarray, mesh: SceneMesh, sun: SunState, texel_m: float,
                 backend_kind: str = "cpu") -> np.ndarray:
    """Fraction of a facet's sample points that see the sun (0 below the horizon; far ground 1) (UF-04-11)."""
    nf, s = points.shape[:2]
    if sun.below_horizon:
        return np.zeros(nf, dtype=np.float32)
    w = np.asarray(sun.dir_enu, dtype=np.float64)
    vis = _visible(mesh, w, points.reshape(-1, 3), np.repeat(facets.normal, s, axis=0), texel_m, backend_kind)
    lit = vis.reshape(nf, s).mean(axis=1)
    lit[facets.kind == 2] = 1.0
    return lit.astype(np.float32)
