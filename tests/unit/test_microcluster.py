"""UF-03-10 make_microclusters (REQ-019)."""
import math

import numpy as np
import pytest
from scipy import stats

from radarsim.errors import SceneError
from radarsim.scene_structure import make_microclusters
from radarsim.types import Scatterers, TargetRecord

ENU = (np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0]))


def _parents(n, seed=0):
    rng = np.random.default_rng(seed)
    pos = rng.normal(size=(n, 3)) * 100
    rec = TargetRecord("t", "surface", slice(0, n), pos.mean(axis=0))
    return Scatterers(pos, rng.random(n) + 0.1, rng.random(n) * 2 * np.pi, np.full(n, -1, np.int32), (), (rec,),
                      ("face:t",))


def test_microcluster_sigma_conserved_and_points_in_box():
    par = _parents(500)
    c = math.cos(0.3)
    s = math.sin(0.3)
    axes = (np.array([c, s, 0.0]), np.array([-s, c, 0.0]), np.array([0.0, 0.0, 1.0]))
    D = np.array([0.1, 0.05, 0.3])
    out = make_microclusters(par, axes, {"m": 8, "size_m": D.tolist()}, np.random.default_rng(1))
    assert out.n == 8 * 500
    assert out.sigma_m2.sum() == pytest.approx(par.sigma_m2.sum(), rel=1e-14)
    assert np.array_equal(out.sigma_m2.reshape(500, 8), np.repeat(par.sigma_m2[:, None] / 8, 8, axis=1))
    off = out.pos_m.reshape(500, 8, 3) - par.pos_m[:, None, :]
    A = np.vstack(axes)
    loc = off @ A.T
    assert np.all(np.abs(loc) <= D / 2 + 1e-12)
    # uniform in the box: each local coordinate spans most of [-D/2, D/2]
    assert np.all(loc.reshape(-1, 3).max(axis=0) > 0.45 * D) and np.all(loc.reshape(-1, 3).min(axis=0) < -0.45 * D)
    assert out.targets[0].index == slice(0, 4000) and out.pattern_refs == ("face:t",)
    assert out.targets[0].n_points == 4000
    assert out.targets[0].microstructure == {"m": 8, "size_m": D.tolist(), "axes": "face"}
    # D = 0: micro-points sit on the parent, phases still independent
    z = make_microclusters(par, axes, {"m": 4, "size_m": [0.0, 0.0, 0.0]}, np.random.default_rng(1))
    assert np.array_equal(z.pos_m, np.repeat(par.pos_m, 4, axis=0))
    assert len(np.unique(z.phase0_rad)) == z.n


def test_microcluster_phases_independent_uniform():
    par = _parents(20_000)
    out = make_microclusters(par, ENU, {"m": 4, "size_m": [0.1, 0.1, 0.1]}, np.random.default_rng(3))
    ph = out.phase0_rad
    assert np.all((ph >= 0) & (ph < 2 * np.pi))
    assert stats.kstest(ph / (2 * np.pi), "uniform").pvalue >= 0.01
    # phases are not inherited from the parent: circular correlation with the parent phase ~ 0
    pp = np.repeat(par.phase0_rad, 4)
    assert abs(np.mean(np.exp(1j * (ph - pp)))) < 5 / math.sqrt(ph.size)
    # RNG order: positions 3mN, then phases mN
    r = np.random.default_rng(3)
    u = r.random(3 * 4 * 20_000)
    p2 = 2 * np.pi * r.random(4 * 20_000)
    assert np.array_equal(ph, p2)
    assert np.allclose(out.pos_m - np.repeat(par.pos_m, 4, axis=0), (u.reshape(-1, 3) - 0.5) * 0.1, atol=1e-12)


def test_microcluster_order_keeps_parent_blocks():
    par = _parents(50)
    out = make_microclusters(par, ENU, {"m": 16, "size_m": [1.0, 0.0, 0.0]}, np.random.default_rng(4))
    blk = out.pos_m.reshape(50, 16, 3)
    assert np.all(np.linalg.norm(blk - par.pos_m[:, None, :], axis=-1) <= 0.5 + 1e-12)
    assert np.array_equal(out.pattern_id, np.repeat(par.pattern_id, 16))
    # empty input draws nothing
    e = Scatterers(np.zeros((0, 3)), np.zeros(0), np.zeros(0), np.zeros(0, np.int32), (),
                   (TargetRecord("e", "point", slice(0, 0), np.zeros(3)),), (None,))
    r = np.random.default_rng(5)
    st = r.bit_generator.state
    assert make_microclusters(e, ENU, {"m": 4, "size_m": [1.0, 0.0, 0.0]}, r).n == 0
    assert r.bit_generator.state == st


def test_microcluster_rejects_over_limit():
    n = 2_000_000
    big = Scatterers(np.broadcast_to(np.zeros(3), (n, 3)), np.broadcast_to(1.0, (n,)), np.broadcast_to(0.0, (n,)),
                     np.broadcast_to(np.int32(-1), (n,)), (), (TargetRecord("b", "surface", slice(0, n), np.zeros(3)),),
                     (None,))
    with pytest.raises(SceneError) as ei:
        make_microclusters(big, ENU, {"m": 8, "size_m": [0.0, 0.0, 0.0]}, np.random.default_rng(0))
    assert ei.value.detail.startswith("too many sub-scatterers")
    skew = (np.array([1.0, 0.0, 0.0]), np.array([0.1, 1.0, 0.0]), np.array([0.0, 0.0, 1.0]))
    with pytest.raises(SceneError) as ei:
        make_microclusters(_parents(3), skew, {"m": 2, "size_m": [0.0, 0.0, 0.0]}, np.random.default_rng(0))
    assert ei.value.detail == "invalid microstructure axes"
