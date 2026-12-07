"""UF-03-11 apply_epoch_displacement (REQ-018)."""
import numpy as np
import pytest

from radarsim.errors import SceneError
from radarsim.scene_structure import apply_epoch_displacement
from radarsim.types import Scatterers, TargetRecord


def _scene(n_a=60_000, n_b=40_000, seed=0):
    rng = np.random.default_rng(seed)
    n = n_a + n_b
    recs = (TargetRecord("A", "surface", slice(0, n_a), np.zeros(3)),
            TargetRecord("B", "surface", slice(n_a, n), np.zeros(3)))
    return Scatterers(rng.normal(size=(n, 3)) * 50, rng.random(n), rng.random(n) * 6.28, np.zeros(n, np.int32),
                      (), recs)


def _rng(seed=3):
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed).spawn(3)[2]))


def test_displacement_std_matches_sigma():
    sc = _scene()
    sig = np.array([0.001, 0.002, 0.003])
    out = apply_epoch_displacement(sc, {"sigma_m": sig.tolist(), "seed": 3, "targets": None}, _rng())
    d = out.pos_m - sc.pos_m
    assert np.allclose(d.std(axis=0), sig, rtol=0.02)
    assert np.allclose(d.mean(axis=0), 0.0, atol=5 * sig / np.sqrt(sc.n))
    for name in ("sigma_m2", "phase0_rad", "pattern_id"):
        assert np.array_equal(getattr(out, name), getattr(sc, name))
    assert all(np.array_equal(r.epoch_sigma_m, sig) for r in out.targets)
    # targets are visited in scene order, N(0,1) [n,3] each, times sigma
    r = _rng()
    ref = np.concatenate([r.standard_normal((60_000, 3)), r.standard_normal((40_000, 3))]) * sig
    assert np.allclose(d, ref, rtol=0, atol=1e-12)


def test_only_listed_targets_move():
    sc = _scene()
    out = apply_epoch_displacement(sc, {"sigma_m": [0.0, 0.0, 0.003], "seed": 3, "targets": ["B"]}, _rng())
    assert np.array_equal(out.pos_m[:60_000], sc.pos_m[:60_000])
    assert np.all(out.pos_m[60_000:, 2] != sc.pos_m[60_000:, 2])
    assert out.targets[0].epoch_sigma_m is None and np.array_equal(out.targets[1].epoch_sigma_m, [0, 0, 0.003])
    # listing order does not matter: scene order is used
    a = apply_epoch_displacement(sc, {"sigma_m": [0.001] * 3, "seed": 3, "targets": ["B", "A"]}, _rng())
    b = apply_epoch_displacement(sc, {"sigma_m": [0.001] * 3, "seed": 3, "targets": ["A", "B"]}, _rng())
    assert np.array_equal(a.pos_m, b.pos_m)
    with pytest.raises(SceneError) as ei:
        apply_epoch_displacement(sc, {"sigma_m": [0.001] * 3, "seed": 3, "targets": ["C"]}, _rng())
    assert ei.value.detail == "unknown epoch target"
    with pytest.raises(SceneError) as ei:
        apply_epoch_displacement(sc, {"sigma_m": [-0.001, 0, 0], "seed": 3, "targets": None}, _rng())
    assert ei.value.detail == "epoch sigma out of range"


def test_zero_sigma_is_bit_identical():
    sc = _scene(1000, 1000)
    r = _rng()
    st = r.bit_generator.state
    out = apply_epoch_displacement(sc, {"sigma_m": [0.0, 0.0, 0.0], "seed": 3, "targets": None}, r)
    assert out is sc and r.bit_generator.state == st
    # a listed target with no points is skipped without drawing
    e = Scatterers(sc.pos_m, sc.sigma_m2, sc.phase0_rad, sc.pattern_id, (),
                   (TargetRecord("E", "point", slice(0, 0), np.zeros(3)),) + sc.targets)
    r = _rng()
    a = apply_epoch_displacement(e, {"sigma_m": [0.001] * 3, "seed": 3, "targets": ["E", "A"]}, r)
    b = apply_epoch_displacement(sc, {"sigma_m": [0.001] * 3, "seed": 3, "targets": ["A"]}, _rng())
    assert np.array_equal(a.pos_m, b.pos_m)


def test_displacement_independent_of_scene_stream():
    s1, s2 = _scene(seed=1), _scene(seed=2)                    # different scene draws, same point counts
    ep = {"sigma_m": [0.002, 0.001, 0.0], "seed": 3, "targets": None}
    d1 = apply_epoch_displacement(s1, ep, _rng()).pos_m - s1.pos_m
    d2 = apply_epoch_displacement(s2, ep, _rng()).pos_m - s2.pos_m
    assert np.allclose(d1, d2, rtol=0, atol=1e-12)
