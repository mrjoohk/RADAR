"""UF-05-01 build_thermal_facets — object faces, ground cells, far-ground facets and sample points (D-IR6)."""
from __future__ import annotations

import math

import numpy as np

from radarsim.trace import traced

from ..errors import ConfigError
from ..render.view import points_in_polygon
from ..types import GroundModel, SceneMesh, ThermalFacets, ro

MAX_CELLS = 4_000_000
EXTENT_PAD_M = 30.0
POINT_OFFSET_M = 1e-3


def _triangle_samples(tri: np.ndarray, m: int, rng: np.random.Generator) -> np.ndarray:
    """m × m stratified, jittered samples per triangle (square → triangle warp) → [F, m², 3]."""
    f = tri.shape[0]
    i, j = np.meshgrid(np.arange(m), np.arange(m), indexing="ij")
    u = (i.ravel()[None, :] + rng.random((f, m * m))) / m
    v = (j.ravel()[None, :] + rng.random((f, m * m))) / m
    su = np.sqrt(u)
    a, b, c = tri[:, None, 0], tri[:, None, 1], tri[:, None, 2]
    return (1 - su)[..., None] * a + (su * (1 - v))[..., None] * b + (su * v)[..., None] * c


@traced("irsim.thermal.build_thermal_facets", assumptions=("A1", "A14"))
def build_thermal_facets(mesh: SceneMesh, ground: GroundModel, ground_cell_m: float, ground_extent_m,
                         n_samples: int, rng: np.random.Generator) -> tuple[ThermalFacets, np.ndarray]:
    """Facets and per-facet sample points [N_f, S, 3] (offset 1e-3 m along the normal)."""
    m = math.isqrt(n_samples)
    if m * m != n_samples or n_samples < 4:
        raise ConfigError("thermal.sun_samples_per_facet", "out_of_range", f"{n_samples}", n_samples)
    if ground_extent_m is None:
        if mesh.n_faces == 0:
            raise ConfigError("thermal.ground_extent_m", "missing_required", "no objects to derive the extent")
        lo, hi = mesh.vertices[:, :2].min(axis=0), mesh.vertices[:, :2].max(axis=0)
        ext = (lo[0] - EXTENT_PAD_M, hi[0] + EXTENT_PAD_M, lo[1] - EXTENT_PAD_M, hi[1] + EXTENT_PAD_M)
    else:
        ext = tuple(float(x) for x in ground_extent_m)
        if not (ext[1] > ext[0] and ext[3] > ext[2]):
            raise ConfigError("thermal.ground_extent_m", "out_of_range", f"{ext}", ext)
    cell = float(ground_cell_m)
    nxc = int(math.ceil((ext[1] - ext[0]) / cell - 1e-9))
    nyc = int(math.ceil((ext[3] - ext[2]) / cell - 1e-9))
    if nxc * nyc > MAX_CELLS:
        raise ConfigError("thermal.ground_cell_m", "thermal_grid_too_large", f"{nxc}×{nyc} cells", cell)
    x0, y0 = ext[0], ext[2]
    cx = x0 + (np.arange(nxc) + 0.5) * cell
    cy = y0 + (np.arange(nyc) + 0.5) * cell
    gx, gy = np.meshgrid(cx, cy)                                         # row = y, col = x
    gx, gy = gx.ravel(), gy.ravel()
    reg = np.full(gx.shape, -1, dtype=np.int64)
    for k, r in enumerate(ground.regions):
        hit = points_in_polygon(gx, gy, r.polygon_m) & (reg < 0)
        reg[hit] = k
    rmat = np.array([r.material_idx for r in ground.regions] + [ground.background_material_idx], dtype=np.int16)
    rtemp = np.array([r.fixed_temperature_k for r in ground.regions] + [ground.background_temperature_k])
    n_cells = gx.size
    F = mesh.n_faces
    far_keys = list(range(len(ground.regions))) + [-1]
    far_index = {key: F + n_cells + i for i, key in enumerate(far_keys)}
    n_far = len(far_keys)
    tri = mesh.vertices[mesh.faces] if F else np.empty((0, 3, 3))
    centres = np.concatenate([tri.mean(axis=1), np.column_stack([gx, gy, np.zeros(n_cells)]),
                              np.array([[*(ground.regions[k].polygon_m.mean(axis=0) if k >= 0 else (0.0, 0.0)), 0.0]
                                        for k in far_keys])])
    normal = np.concatenate([mesh.normal, np.tile([0.0, 0.0, 1.0], (n_cells + n_far, 1))])
    area = np.concatenate([mesh.area_m2, np.full(n_cells, cell * cell), np.zeros(n_far)])
    mat = np.concatenate([mesh.material_idx, rmat[reg], rmat[np.array(far_keys)]]).astype(np.int16)
    fixed = np.concatenate([mesh.fixed_temperature_k, rtemp[reg], rtemp[np.array(far_keys)]])
    kind = np.concatenate([np.zeros(F, np.int8), np.ones(n_cells, np.int8), np.full(n_far, 2, np.int8)])
    facets = ThermalFacets(F, (x0, y0, cell, nxc, nyc), far_index, ro(centres), ro(normal), ro(area), ro(mat),
                           ro(kind), ro(fixed))
    obj_pts = _triangle_samples(tri, m, rng) if F else np.empty((0, n_samples, 3))
    i, j = np.meshgrid(np.arange(m), np.arange(m), indexing="ij")
    ju = (i.ravel()[None, :] + rng.random((n_cells, n_samples))) / m
    jv = (j.ravel()[None, :] + rng.random((n_cells, n_samples))) / m
    cell_pts = np.stack([gx[:, None] - cell / 2 + ju * cell, gy[:, None] - cell / 2 + jv * cell,
                         np.zeros((n_cells, n_samples))], axis=-1)
    far_pts = np.repeat(centres[F + n_cells:][:, None, :], n_samples, axis=1)
    pts = np.concatenate([obj_pts, cell_pts, far_pts]) + POINT_OFFSET_M * normal[:, None, :]
    return facets, pts


# ------------------------------------------------------------------ UF-05-08
@traced("irsim.thermal.add_back_facets", assumptions=("A14",))
def add_back_facets(facets: ThermalFacets, points: np.ndarray, exposed: np.ndarray) -> tuple[ThermalFacets, np.ndarray]:
    """Append a back facet (kind 3, normal −n) for every exposed object face (UF-05-08).

    Existing facet indices do not move. The back sample points are the front ones moved 2e-3 m against
    the normal (the front points sit 1e-3 m in front of the face).
    """
    exposed = np.asarray(exposed, dtype=bool)
    idx = np.nonzero(exposed)[0]
    if idx.size == 0:
        return facets, points
    n0 = facets.n
    back_of = np.full(n0 + idx.size, -1, dtype=np.int64)
    back_of[idx] = n0 + np.arange(idx.size)
    cat = np.concatenate
    out = ThermalFacets(
        facets.n_object, facets.ground_grid, facets.far_index,
        ro(cat([facets.center_m, facets.center_m[idx]])), ro(cat([facets.normal, -facets.normal[idx]])),
        ro(cat([facets.area_m2, facets.area_m2[idx]])), ro(cat([facets.material_idx, facets.material_idx[idx]])),
        ro(cat([facets.kind, np.full(idx.size, 3, dtype=facets.kind.dtype)])),
        ro(cat([facets.fixed_temperature_k, np.full(idx.size, np.nan)])), ro(back_of))
    pts = np.asarray(points)
    back_pts = pts[idx] - 2e-3 * facets.normal[idx][:, None, :]
    return out, cat([pts, back_pts])
