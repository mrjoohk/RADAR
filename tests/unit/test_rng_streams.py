"""UF-09-01 make_rng_streams."""
import numpy as np
import pytest

from radarsim.errors import ConfigError
from radarsim.runner import make_rng_streams


def test_streams_reproducible_for_seed():
    a_s, a_n = make_rng_streams(42)
    b_s, b_n = make_rng_streams(42)
    assert np.array_equal(a_s.random(10_000), b_s.random(10_000))
    assert np.array_equal(a_n.standard_normal(10_000), b_n.standard_normal(10_000))
    assert isinstance(a_s.bit_generator, np.random.PCG64)
    c_s, _ = make_rng_streams(43)
    assert not np.array_equal(make_rng_streams(42)[0].random(8), c_s.random(8))
    for bad in (-1, 1.5, True, 2 ** 63):
        with pytest.raises(ConfigError) as ei:
            make_rng_streams(bad)
        assert (ei.value.key, ei.value.violated_rule) == ("run.seed", "invalid_seed")


def test_streams_independent_of_consumption():
    s1, n1 = make_rng_streams(7)
    s2, n2 = make_rng_streams(7)
    s1.random(123_457)  # scene stream consumption differs between runs
    assert np.array_equal(n1.standard_normal(1000), n2.standard_normal(1000))
    assert not np.array_equal(make_rng_streams(7)[0].random(100), make_rng_streams(7)[1].random(100))


# ---------------------------------------------------------------- P1-3 (2026-12-05)
def test_scene_seed_equal_run_seed_matches_p0_streams():
    from radarsim.runner import make_epoch_rng
    p0_s, p0_n = make_rng_streams(42)
    s, n = make_rng_streams(42, scene_seed=42)
    assert np.array_equal(p0_s.random(1000), s.random(1000))
    assert np.array_equal(p0_n.random(1000), n.random(1000))
    # scene.seed moves only the scene stream; the noise stream stays the run.seed stream
    s2, n2 = make_rng_streams(42, scene_seed=5)
    assert np.array_equal(make_rng_streams(42)[1].random(100), n2.random(100))
    assert np.array_equal(make_rng_streams(5)[0].random(100), s2.random(100))
    assert make_epoch_rng(None) is None
    with pytest.raises(ConfigError) as ei:
        make_rng_streams(1, scene_seed=-3)
    assert (ei.value.key, ei.value.violated_rule) == ("scene.seed", "invalid_seed")
    with pytest.raises(ConfigError) as ei:
        make_epoch_rng(1.5)
    assert (ei.value.key, ei.value.violated_rule) == ("scene.epoch.seed", "invalid_seed")


def test_epoch_stream_differs_from_scene_and_noise():
    from radarsim.runner import make_epoch_rng
    s, n = make_rng_streams(7, scene_seed=7)
    e = make_epoch_rng(7)
    a, b, c = s.random(64), n.random(64), e.random(64)
    assert not np.array_equal(a, c) and not np.array_equal(b, c)
    ref = np.random.Generator(np.random.PCG64(np.random.SeedSequence(7).spawn(3)[2]))
    assert np.array_equal(make_epoch_rng(7).random(64), ref.random(64))
    assert isinstance(e.bit_generator, np.random.PCG64)
