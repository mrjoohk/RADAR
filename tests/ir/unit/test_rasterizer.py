"""IF-04 rasterizer, sample grid, ground hits, visibility and truth (IR:REQ-006)."""
from __future__ import annotations

import dataclasses
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import flat_sample_field  # noqa: E402

from irsim.errors import ConfigError, RenderError
from irsim.geometry.camera import camera_pose, pixel_rays
from irsim.render.raster import clip_near_plane, rasterize_cpu, rasterize_gpu
from irsim.render.view import (ground_intersections, render_view, resolve_visibility, sample_grid_rays,
                               truth_layers)
from irsim.types import GroundModel, GroundRegion, SceneMesh, SunState


def _tri(pts, q):
    return np.array([[p[0], p[1], qq] for p, qq in zip(pts, q)], dtype=float)


def test_two_triangles_share_edge_no_gap_no_overlap():
    a = _tri([(0, 0), (10, 0), (10, 10)], [1, 1, 1])
    b = _tri([(0, 0), (10, 10), (0, 10)], [1, 1, 1])
    _, ta = rasterize_cpu(a[None], 16, 16)
    _, tb = rasterize_cpu(b[None], 16, 16)
    _, both = rasterize_cpu(np.stack([a, b]), 16, 16)
    na, nb = (ta >= 0).sum(), (tb >= 0).sum()
    assert na + nb == (both >= 0).sum() == 100                  # half-open square: 10 × 10 samples
    assert not np.any((ta >= 0) & (tb >= 0))                    # no sample covered twice
    # winding does not matter
    _, rev = rasterize_cpu(a[[0, 2, 1]][None], 16, 16)
    assert np.array_equal(rev >= 0, ta >= 0)
    empty_k, empty_t = rasterize_cpu(np.empty((0, 3, 3)), 4, 3)
    assert np.all(empty_k == -np.inf) and np.all(empty_t == -1) and empty_k.dtype == np.float32
    degenerate = _tri([(0, 0), (5, 5), (10, 10)], [1, 1, 1])
    assert np.all(rasterize_cpu(degenerate[None], 16, 16)[1] == -1)


def test_depth_order_and_tie_break():
    near = _tri([(0, 0), (20, 0), (0, 20)], [2.0, 2.0, 2.0])
    far = _tri([(0, 0), (20, 0), (0, 20)], [1.0, 1.0, 1.0])
    k, t = rasterize_cpu(np.stack([far, near]), 8, 8)
    assert np.all(t[k > -np.inf] == 1) and k[1, 1] == np.float32(2.0)
    same = rasterize_cpu(np.stack([far, far.copy()]), 8, 8)[1]
    assert np.all(same[same >= 0] == 0)                         # equal key → smaller id
    tiny = far.copy()
    tiny[:, 2] += 1e-12                                          # below float32 resolution → tie
    assert np.all(rasterize_cpu(np.stack([tiny, far]), 8, 8)[1][1:4, 1:4] == 0)
    assert np.all(rasterize_cpu(np.stack([far, tiny]), 8, 8)[1][1:4, 1:4] == 0)
    # partially off-screen triangle is clipped to the screen
    off = _tri([(-50, -50), (60, -50), (-50, 60)], [1, 1, 1])
    k, t = rasterize_cpu(off[None], 8, 8)
    assert t[0, 0] == 0 and t[7, 7] == -1
    with pytest.raises(RenderError) as ei:
        rasterize_cpu(_tri([(0, 0), (np.nan, 0), (0, 1)], [1, 1, 1])[None], 8, 8)
    assert ei.value.code == "non_finite_projection"
    with pytest.raises(RenderError) as ei:
        rasterize_cpu(far[None], 16385, 8)
    assert ei.value.code == "raster_too_large"


def test_coverage_area_converges():
    base = np.array([(0.3, 0.2), (0.9, 0.35), (0.45, 0.95)])
    area = 0.5 * abs((base[1, 0] - base[0, 0]) * (base[2, 1] - base[0, 1])
                     - (base[1, 1] - base[0, 1]) * (base[2, 0] - base[0, 0]))
    errs = []
    for n in (32, 128, 512):
        tri = _tri(base * n, [1, 1, 1])
        cov = (rasterize_cpu(tri[None], n, n)[1] >= 0).sum()
        errs.append(abs(cov / (area * n * n) - 1.0))
    assert errs[2] < errs[0] and errs[2] < 0.01


@pytest.mark.gpu
def test_gpu_matches_cpu_bitwise():
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    rng = np.random.default_rng(4)
    F, W, H = 1500, 300, 200
    c = rng.uniform([0, 0], [W, H], (F, 2))
    tris = np.zeros((F, 3, 3))
    tris[:, :, :2] = c[:, None, :] + rng.uniform(-20, 20, (F, 3, 2))
    tris[:, :, 2] = rng.uniform(0.1, 1, (F, 1)) + rng.uniform(0, 0.01, (F, 3))
    tris[10] = tris[11]                                          # exact duplicate → tie-break path
    k1, t1 = rasterize_cpu(tris, W, H)
    k2, t2 = rasterize_gpu(tris, W, H)
    assert np.array_equal(k1, k2) and np.array_equal(t1, t2)
    ke, te = rasterize_gpu(np.empty((0, 3, 3)), 5, 4)
    assert np.all(te == -1) and np.all(ke == -np.inf)


def test_near_plane_clipping_cases():
    tris = np.array([
        [[0, 0, 5], [1, 0, 5], [0, 1, 5]],          # all in front
        [[0, 0, 0.5], [1, 0, 0.2], [0, 1, 0.1]],    # all behind
        [[0, 0, 3], [1, 0, 0], [0, 1, 0]],          # one in front → 1 triangle
        [[0, 0, 3], [1, 0, 3], [0, 1, 0]],          # two in front → 2 triangles
        [[0, 0, 1.0], [1, 0, 2], [0, 1, 2]],        # vertex on the plane counts as in front
    ], dtype=float)
    out, src = clip_near_plane(tris, 1.0)
    assert src.tolist() == [0, 4, 2, 3, 3]
    assert np.all(out[..., 2] >= 1.0 - 1e-15)
    one = out[2]
    assert np.allclose(sorted(one[:, 0]), [0, 0, 2 / 3]) and np.isclose(one[:, 2].max(), 3.0)
    assert clip_near_plane(np.empty((0, 3, 3)))[0].shape == (0, 3, 3)
    assert clip_near_plane(tris[1:2])[0].shape == (0, 3, 3)


def _pose(nx=20, ny=16):
    return camera_pose([-3000.0, 0.0, 3000.0], [0.0, 0.0, 0.0], [0, 0, 1.0], 0.2, 15e-6, nx, ny)


def test_sample_grid_center_alignment():
    pose = _pose()
    for s in (1, 2, 3, 4):
        d, off = sample_grid_rays(pose, s, 4)
        assert d.shape == ((16 + 8) * s, (20 + 8) * s, 3) and off.shape == d.shape[:2]
        for r, c in ((0, 0), (7, 11), (15, 19)):
            i, j = (r + 4) * s + s // 2, (c + 4) * s + s // 2
            assert np.allclose(d[i, j], pixel_rays(pose, [[r, c]])[0], atol=1e-15)
        assert np.all(off > 0) and np.all(off <= 1.0)
    big = camera_pose([-3000.0, 0.0, 3000.0], [0, 0, 0], [0, 0, 1.0], 0.2, 15e-6, 4096, 4096)
    with pytest.raises(RenderError) as ei:
        sample_grid_rays(big, 2, 4)
    assert ei.value.code == "sample_grid_too_large"


def test_ground_intersection_and_region_priority():
    o = np.array([0.0, 0.0, 100.0])
    d = np.array([[[0.0, 0.0, -1.0], [0.6, 0.0, -0.8], [0.0, 0.6, -0.8]]])
    sq = np.array([[-10, -10], [10, -10], [10, 10], [-10, 10]], float)
    big = np.array([[-100, -100], [100, -100], [100, 100], [-100, 100]], float)
    g = GroundModel((GroundRegion(sq, 1, 300.0), GroundRegion(big, 2, 300.0)), 0, 300.0)
    t, p, r = ground_intersections(o, d, g)
    assert np.allclose(t[0], [100.0, 125.0, 125.0]) and np.allclose(p[0, 1], [75.0, 0.0, 0.0])
    assert r[0].tolist() == [0, 1, 1]                            # first region wins on overlap
    _, _, r0 = ground_intersections(o, d, GroundModel((), 0, 300.0))
    assert np.all(r0 == -1)
    with pytest.raises(RenderError) as ei:
        ground_intersections(o, np.array([[[0.0, 0.6, 0.8]]]), g)
    assert ei.value.code == "ray_misses_ground"


def _square_mesh(z=10.0, half=5.0, flip=False):
    v = np.array([[-half, -half, z], [half, -half, z], [half, half, z], [-half, half, z]])
    f = np.array([[0, 1, 2], [0, 2, 3]], np.int32)
    if flip:
        f = f[:, ::-1].copy()
    n = np.tile([0.0, 0.0, -1.0 if flip else 1.0], (2, 1))
    return SceneMesh(vertices=v, faces=f, normal=n, area_m2=np.full(2, half * half * 2), material_idx=np.array([5, 5], np.int16),
                     object_idx=np.array([0, 0], np.int16), part_idx=np.zeros(2, np.int16),
                     fixed_temperature_k=np.full(2, 300.0), object_ids=("sq",))


def test_resolve_visibility_guards():
    o = np.array([0.0, 0.0, 100.0])
    d = np.array([[[0.0, 0.0, -1.0], [0.0, 0.5, -math.sqrt(0.75)]]])
    mesh = _square_mesh(flip=True)
    g = GroundModel((), 0, 300.0)
    t_g, p_g, reg = ground_intersections(o, d, g)
    tri_id = np.array([[0, 0]], np.int32)                         # second sample misses the square exactly
    sf, n_fail = resolve_visibility(tri_id, np.array([0, 1], np.int32), t_g, p_g, reg, mesh, o, d, np.ones((1, 2)))
    assert sf.hit_kind.tolist() == [[0, 2]] and sf.face_idx.tolist() == [[0, -1]] and n_fail == 1
    assert np.allclose(sf.range_m[0, 0], 90.0) and np.allclose(sf.normal_eff[0, 0], [0, 0, 1.0])   # flipped to viewer
    assert sf.point_m[0, 1, 2] == 0.0 and sf.cos_view[0, 0] == pytest.approx(1.0)
    assert not sf.sunlit_set and np.all(sf.sunlit == 0)
    below = _square_mesh(z=-5.0)
    t2, p2, r2 = ground_intersections(o, d[:, :1], g)
    sf2, _ = resolve_visibility(np.array([[0]], np.int32), np.array([0], np.int32), t2, p2, r2, below, o, d[:, :1],
                                np.ones((1, 1)))
    assert sf2.hit_kind[0, 0] == 2                                 # object under the ground loses
    with pytest.raises(RenderError) as ei:
        resolve_visibility(np.array([[3, 0]], np.int32), np.array([0, 1], np.int32), t_g, p_g, reg, mesh, o, d,
                           np.ones((1, 2)))
    assert ei.value.code == "bad_tri_id"


def test_truth_layers_from_center_samples():
    s, M, ny, nx = 2, 4, 3, 2
    hs, ws = (ny + 2 * M) * s, (nx + 2 * M) * s
    sf = flat_sample_field(hs, ws, sunlit=0)
    with pytest.raises(RenderError) as ei:
        truth_layers(sf, _square_mesh(), GroundModel((), 0, 300.0), s, M, ny, nx)
    assert ei.value.code == "sunlit_not_set"
    i0, j0 = M * s + s // 2, M * s + s // 2
    sf.hit_kind[i0, j0], sf.face_idx[i0, j0] = 0, 1
    sf.hit_kind[i0 + s, j0], sf.region_idx[i0 + s, j0] = 1, 0
    sf.sunlit[i0, j0] = 1
    sf = dataclasses.replace(sf, sunlit_set=True)
    g = GroundModel((GroundRegion(np.zeros((3, 2)), 7, 300.0),), 3, 300.0)
    tr = truth_layers(sf, _square_mesh(), g, s, M, ny, nx)
    assert tr.material_id.tolist() == [[5, 3], [7, 3], [3, 3]] and tr.object_id.tolist() == [[0, -1], [-1, -1], [-1, -1]]
    assert tr.sunlit.tolist() == [[1, 0], [0, 0], [0, 0]] and tr.range_m.dtype == np.float32
    assert np.allclose(tr.view_zenith_deg, 0.0)


def test_render_view_rejects_unknown_engine():
    sun = SunState(0.5, 1.0, np.array([0.0, 0.48, 0.88]), 1.0, False)
    with pytest.raises(ConfigError) as ei:
        render_view(_square_mesh(), GroundModel((), 0, 300.0), _pose(), sun, 1, 4, 0.1, engine="raytrace")
    assert (ei.value.key, ei.value.violated_rule) == ("render.engine", "unknown_engine")


def _two_squares(z_opaque, z_pane, half=50.0):
    a, b = _square_mesh(z_opaque, half), _square_mesh(z_pane, half)
    return SceneMesh(vertices=np.concatenate([a.vertices, b.vertices]), faces=np.concatenate([a.faces, b.faces + 4]),
                     normal=np.concatenate([a.normal, b.normal]), area_m2=np.concatenate([a.area_m2, b.area_m2]),
                     material_idx=np.array([5, 5, 6, 6], np.int16), object_idx=np.zeros(4, np.int16),
                     part_idx=np.zeros(4, np.int16), fixed_temperature_k=np.full(4, 300.0), object_ids=("sq",))


def test_glass_layer_only_where_pane_is_in_front():
    """UF-04-13 guard rail: a pane above the opaque square covers every sample, one below it none; panes never
    enter the opaque pass, and a tau_face of the wrong length is refused."""
    night = SunState(2.0, 1.0, np.array([0.0, 0.0, -1.0]), 1.0, True)
    tau = np.array([0.0, 0.0, 0.6, 0.6])
    ground = GroundModel((), 0, 300.0)
    above = render_view(_two_squares(10.0, 15.0), ground, _pose(), night, 1, 4, 0.1, tau_face=tau)
    assert above.glass.mask.all() and set(np.unique(above.glass.sample.face_idx).tolist()) <= {2, 3}
    assert set(np.unique(above.sample.face_idx).tolist()) <= {0, 1}
    assert np.allclose(above.glass.sample.point_m[:, 2], 15.0) and np.allclose(above.sample.point_m[..., 2], 10.0)
    assert above.truth.material_id.min() == 6                              # truth names the pane
    below = render_view(_two_squares(10.0, 5.0), ground, _pose(), night, 1, 4, 0.1, tau_face=tau)
    assert not below.glass.mask.any() and below.diag["glass_samples"] == 0
    assert below.truth.material_id.max() == 5
    with pytest.raises(RenderError) as ei:
        render_view(_two_squares(10.0, 15.0), ground, _pose(), night, 1, 4, 0.1, tau_face=tau[:3])
    assert ei.value.code == "bad_tau_face"


def _stack(depths=(2.0, 4.0, 8.0)):
    """Three overlapping screen triangles at 1/z = 1/2, 1/4, 1/8 over a 16 × 16 grid (two triangles per square)."""
    tris = []
    for z in depths:
        q = 1.0 / z
        tris += [[(1, 1, q), (15, 1, q), (15, 15, q)], [(1, 1, q), (15, 15, q), (1, 15, q)]]
    return np.array(tris, dtype=np.float64)


def test_rasterize_below_peels_layers():
    """UF-04-01/02 (REQ-032): Given three stacked squares, When each raster keeps only fragments with q below the
    previous layer's key (× (1 − 1e-5)), Then the layers come out nearest first (1/2, 1/4, 1/8), a fourth pass is
    empty, −inf in below empties that sample, and a below of the wrong shape is RenderError(bad_below)."""
    from irsim.render.raster import rasterize
    t = _stack()
    keys, below = [], None
    for _ in range(4):
        k, tid = rasterize_cpu(t, 16, 16, below)
        keys.append((k, tid))
        below = np.where(tid >= 0, k * np.float32(1 - 1e-5), np.float32(-np.inf)).astype(np.float32)
    inner = (slice(3, 13), slice(3, 13))
    for (k, tid), q, pair in zip(keys[:3], (0.5, 0.25, 0.125), ((0, 1), (2, 3), (4, 5))):
        assert np.all(k[inner] == np.float32(q)) and set(np.unique(tid[inner]).tolist()) <= set(pair)
    assert np.all(keys[3][1] == -1)
    cut = np.full((16, 16), np.float32(np.inf))
    cut[5, 5] = -np.inf
    k, tid = rasterize_cpu(t, 16, 16, cut)
    assert tid[5, 5] == -1 and tid[6, 6] >= 0
    with pytest.raises(RenderError, match="bad_below"):
        rasterize(t, 16, 16, "cpu", np.zeros((4, 4), np.float32))


@pytest.mark.gpu
def test_rasterize_below_gpu_matches_cpu():
    """UF-04-02 (REQ-032): Given the three stacked squares peeled four times, When the GPU raster gets the same
    below arrays, Then its keys and ids equal the CPU's at every pass."""
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    t = _stack()
    below = None
    for _ in range(4):
        k, tid = rasterize_cpu(t, 16, 16, below)
        kg, tg = rasterize_gpu(t, 16, 16, below)
        assert np.array_equal(kg, k) and np.array_equal(tg, tid)
        below = np.where(tid >= 0, k * np.float32(1 - 1e-5), np.float32(-np.inf)).astype(np.float32)
