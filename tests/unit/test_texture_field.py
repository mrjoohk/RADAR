"""UF-03-09 apply_texture (REQ-016)."""
import math

import numpy as np
import pytest

from radarsim.errors import SceneError
from radarsim.scene_structure import apply_texture, face_frame

SQ = np.array([[0.0, 0.0], [100.0, 0.0], [100.0, 100.0], [0.0, 100.0]])


def test_texture_patch_gamma_mean_and_shape():
    f = face_frame(SQ, "s", z_m=0.0)
    L = 1.0
    gu, gv = np.meshgrid(np.arange(100) + 0.5, np.arange(100) + 0.5)
    pos = np.column_stack([gu.ravel(), gv.ravel(), np.zeros(gu.size)])     # one point per patch centre
    for nu in (1.0, 4.0):
        sig, rec = apply_texture(np.full(pos.shape[0], 2.0), pos, f, {"model": "gamma", "nu": nu, "patch_m": L},
                                 np.random.default_rng(11))
        tau = sig / 2.0
        n = tau.size
        assert rec["n_patches"] == (100, 100) and rec["nu"] == nu and rec["patch_m"] == L
        assert abs(tau.mean() - 1.0) <= 5 * math.sqrt(1.0 / nu / n)
        assert tau.var() == pytest.approx(1.0 / nu, rel=0.1)
        # gamma, not just two moments: third standardized moment 2/sqrt(nu)
        skew = np.mean((tau - tau.mean()) ** 3) / tau.std() ** 3
        assert skew == pytest.approx(2.0 / math.sqrt(nu), rel=0.2)
        corner = f.origin_m + f.uv_m.min(axis=0)[0] * f.u + f.uv_m.min(axis=0)[1] * f.v   # patch grid corner
        assert np.allclose(rec["origin_m"], corner, atol=1e-12) and np.array_equal(rec["u"], f.u)


def test_texture_constant_within_patch():
    f = face_frame(SQ, "s", z_m=0.0)
    rng = np.random.default_rng(1)
    pos = np.column_stack([rng.random(20_000) * 100, rng.random(20_000) * 100, np.zeros(20_000)])
    sigma = rng.random(20_000) + 0.5
    sig, rec = apply_texture(sigma, pos, f, {"model": "gamma", "nu": 2.0, "patch_m": 7.0}, np.random.default_rng(2))
    tau = sig / sigma
    uv = f.to_uv(pos) - f.uv_m.min(axis=0)
    key = np.floor(uv[:, 1] / 7.0).astype(int) * 1000 + np.floor(uv[:, 0] / 7.0).astype(int)
    for k in np.unique(key):
        t = tau[key == k]
        assert np.allclose(t, t[0], rtol=1e-12)
    assert rec["n_patches"] == (15, 15)
    # draws are row-major (n_v, n_u) in one call: patch (iv, iu) = gamma[iv, iu]
    ref = np.random.default_rng(2).gamma(2.0, 0.5, size=(15, 15))
    iu, iv = np.floor(uv[0] / 7.0).astype(int)
    assert tau[0] == pytest.approx(ref[iv, iu], rel=1e-12)
    # a point exactly on the upper bbox edge goes to the last patch
    edge = np.array([[100.0, 100.0, 0.0]])
    s1, _ = apply_texture(np.ones(1), edge, f, {"model": "gamma", "nu": 2.0, "patch_m": 7.0}, np.random.default_rng(2))
    assert s1[0] == pytest.approx(ref[14, 14], rel=1e-12)


def test_texture_absent_draws_no_random():
    from radarsim.config import validate_config
    from radarsim.scenarios import geom0_config
    from radarsim.scene import build_scene, sample_surface
    surf = {"id": "s", "kind": "surface", "polygon_m": [[-6.0, -10.0], [6.0, -10.0], [6.0, 10.0], [-6.0, 10.0]],
            "sigma0_db": -10.0, "density": 10}
    vc = validate_config(geom0_config("X", targets=[surf]))
    r1, r2 = np.random.default_rng(9), np.random.default_rng(9)
    sc = build_scene(vc, r1)
    ref = sample_surface(surf["polygon_m"], 0.0, -10.0, 10, vc.derived.resolution_cell_area_m2, r2, "s")
    assert np.array_equal(sc.pos_m, ref.pos_m) and np.array_equal(sc.sigma_m2, ref.sigma_m2)
    assert r1.bit_generator.state == r2.bit_generator.state
    # N = 0 still draws the patch field (consumption independent of the point count)
    f = face_frame(SQ, "s", z_m=0.0)
    ra, rb = np.random.default_rng(4), np.random.default_rng(4)
    s0, rec = apply_texture(np.zeros(0), np.zeros((0, 3)), f, {"model": "gamma", "nu": 3.0, "patch_m": 10.0}, ra)
    rb.gamma(3.0, 1 / 3.0, size=(10, 10))
    assert s0.shape == (0,) and ra.bit_generator.state == rb.bit_generator.state


def test_texture_patch_count_limit():
    f = face_frame(SQ, "s", z_m=0.0)
    pos = np.zeros((1, 3))
    with pytest.raises(SceneError) as ei:
        apply_texture(np.ones(1), pos, f, {"model": "gamma", "nu": 2.0, "patch_m": 0.01}, np.random.default_rng(0))
    assert ei.value.detail == "too many texture patches"
    for bad in ({"model": "gamma", "nu": 0.2, "patch_m": 1.0}, {"model": "gamma", "nu": 2.0, "patch_m": 0.0}):
        with pytest.raises(SceneError) as ei:
            apply_texture(np.ones(1), pos, f, bad, np.random.default_rng(0))
        assert ei.value.detail == "texture out of range"
