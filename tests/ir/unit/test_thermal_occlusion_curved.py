"""Thermal visibility queries on curved meshes against brute-force ray casting (IR:REQ-014, UF-04-10)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from irsim.render.thermal_geometry import (FacetVisibility, fibonacci_hemisphere, lit_fraction, occluded_along,
                                           sky_view_factors)
from irsim.thermal.facets import build_thermal_facets
from irsim.types import GroundModel, SceneMesh, SunState


def _surface(n: int, concave: bool) -> SceneMesh:
    """Hemispherical dome (outward normals) or bowl (inward normals), radius 3 m."""
    th, ph = np.meshgrid(np.linspace(0, math.pi / 2, n), np.linspace(0, 2 * math.pi, 3 * n + 1), indexing="ij")
    p = 3.0 * np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], axis=-1)
    if concave:
        p = p * [1, 1, -1] + [0, 0, 3.0]
    nv = p.shape[1]
    v = p.reshape(-1, 3)
    f = []
    for i in range(n - 1):
        for j in range(nv - 1):
            a, b, c, d = i * nv + j, i * nv + j + 1, (i + 1) * nv + j + 1, (i + 1) * nv + j
            f += [[a, d, c], [a, c, b]]
    f = np.array(f, np.int32)
    centre = np.array([0.0, 0.0, 3.0 if concave else 0.0])

    def geometry(faces):
        q = v[faces]
        return q.mean(axis=1), np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
    mid, cr = geometry(f)
    side = np.einsum("ij,ij->i", cr, mid - centre) * (-1 if concave else 1)
    f[side < 0] = f[side < 0][:, ::-1]
    _, cr = geometry(f)
    area = 0.5 * np.linalg.norm(cr, axis=1)
    keep = area > 1e-9
    f, cr, area = f[keep], cr[keep], area[keep]
    k = len(f)
    z = np.zeros(k, np.int16)
    return SceneMesh(v, f, cr / (2 * area[:, None]), area, z, z, z, np.full(k, np.nan), ("m",))


def _raycast_visible(mesh, pts, normals, w):
    """Reference: 1 where n·w > 0 and no triangle lies ahead of the point along w (Möller–Trumbore, all pairs)."""
    q = mesh.vertices[mesh.faces]
    e1, e2 = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
    pv = np.cross(w, e2)
    det = np.einsum("ij,ij->i", e1, pv)
    ok = np.abs(det) > 1e-14
    v0, e1, e2, pv, det = q[ok, 0], e1[ok], e2[ok], pv[ok], det[ok]
    t = pts[:, None, :] - v0[None]
    u = np.einsum("nfk,fk->nf", t, pv) / det
    qv = np.cross(t, e1[None])
    vv = qv @ w / det
    d = np.einsum("nfk,fk->nf", qv, e2) / det
    hit = (u >= 0) & (vv >= 0) & (u + vv <= 1) & (d > 1e-6)
    return ((normals @ w > 0) & ~hit.any(axis=1)).astype(float)


@pytest.mark.parametrize("concave", [False, True], ids=["dome", "bowl"])
@pytest.mark.parametrize("n", [5, 10])
def test_curved_mesh_visibility_equals_ray_casting(concave, n):
    """No map resolution is involved, so every sample must agree with ray casting."""
    mesh = _surface(n, concave)
    fac, pts = build_thermal_facets(mesh, GroundModel((), 0, 300.0), 1.0, (-5.0, 5.0, -5.0, 5.0), 4,
                                    np.random.default_rng(0))
    near = fac.kind != 2                                       # far-ground facets are 1 by definition
    s = pts.shape[1]
    p = pts.reshape(-1, 3)
    normals = np.repeat(fac.normal, s, axis=0)
    ref = np.zeros(fac.n)
    for w in fibonacci_hemisphere(64):
        r = _raycast_visible(mesh, p, normals, w).reshape(fac.n, s)
        got = lit_fraction(fac, pts, mesh, SunState(0.0, 0.0, w, 1.0, False))
        assert np.array_equal(got[near], r.mean(axis=1)[near].astype(np.float32)), w
        ref += r.mean(axis=1) * np.maximum(0.0, fac.normal @ w) * 2 / 64
    v = sky_view_factors(fac, pts, mesh, 64)
    assert np.max(np.abs(v - ref)[near]) <= 1e-12


def test_occluder_thinner_than_any_texel_is_seen():
    """A 1 mm wall edge-on to the sun still shades exactly the points behind it."""
    v = np.array([[0.0, -2.0, 0.0], [0.0, 2.0, 0.0], [0.0, 2.0, 1.0], [0.0, -2.0, 1.0]])
    f = np.array([[0, 1, 2], [0, 2, 3]], np.int32)
    z = np.zeros(2, np.int16)
    wall = SceneMesh(v, f, np.tile([1.0, 0.0, 0.0], (2, 1)), np.full(2, 2.0), z, z, z, np.full(2, np.nan), ("m",))
    a = 1e-3                                                    # sun 1 mrad off the wall plane, 45° high
    w = np.array([a, 1.0, 1.0]) / np.linalg.norm([a, 1.0, 1.0])
    x = np.linspace(-2e-3, 2e-3, 401)
    pts = np.column_stack([x, np.full_like(x, -2.5), np.zeros_like(x)])
    up = np.tile([0.0, 0.0, 1.0], (x.size, 1))
    want = _raycast_visible(wall, pts, up, w)
    assert 0 < want.sum() < x.size
    assert np.array_equal(~occluded_along(wall, pts, w), want.astype(bool))


@pytest.mark.gpu
@pytest.mark.parametrize("concave", [False, True], ids=["dome", "bowl"])
def test_gpu_visibility_is_identical_to_cpu(concave):
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    mesh = _surface(20, concave)
    fac, pts = build_thermal_facets(mesh, GroundModel((), 0, 300.0), 0.5, (-6.0, 6.0, -6.0, 6.0), 16,
                                    np.random.default_rng(1))
    cpu, gpu = FacetVisibility(fac, pts, mesh), FacetVisibility(fac, pts, mesh, "gpu")
    assert gpu.gpu
    seen = set()
    for w in fibonacci_hemisphere(64):
        a = cpu.fraction(w)
        assert np.array_equal(a, gpu.fraction(w)), w
        seen |= set(np.unique(a).tolist())
    assert len(seen) == 17                       # every possible share k/16 occurs, so partial shading is covered


@pytest.mark.gpu
@pytest.mark.parametrize("cap", [2.0, 0.25], ids=["coarser", "one_cell"])
def test_gpu_visibility_identical_when_bins_coarsen(monkeypatch, cap):
    """Given a cap on (triangle, cell) pairs below what the first grid needs (2 per triangle, or fewer than the
    triangles so only a single cell is left), When the GPU coarsens its triangle bins, Then it stops and the
    fractions still equal the CPU's."""
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    import irsim.render.thermal_geometry as tg
    mesh = _surface(14, True)
    fac, pts = build_thermal_facets(mesh, GroundModel((), 0, 300.0), 0.5, (-6.0, 6.0, -6.0, 6.0), 16,
                                    np.random.default_rng(2))
    cpu, gpu = FacetVisibility(fac, pts, mesh), FacetVisibility(fac, pts, mesh, "gpu")
    monkeypatch.setattr(tg, "_MAX_ENTRIES", int(cap * mesh.n_faces))
    for w in fibonacci_hemisphere(16):
        assert np.array_equal(cpu.fraction(w), gpu.fraction(w)), w
