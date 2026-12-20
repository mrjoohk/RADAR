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


# ---------------------------------------------------------------- P1-2 (2026-12-07)
def test_pol_stream_shared_across_channels_noise_per_channel():
    from radarsim.runner import make_epoch_rng, make_pol_rng
    hh_s, hh_n = make_rng_streams(42, channel="HH")
    vv_s, vv_n = make_rng_streams(42, channel="VV")
    assert np.array_equal(hh_s.random(1000), vv_s.random(1000))          # scene stream unchanged
    assert not np.array_equal(hh_n.random(1000), vv_n.random(1000))      # thermal noise per channel
    noise = {c: make_rng_streams(42, channel=c)[1].random(64) for c in ("HH", "HV", "VH", "VV")}
    assert len({v.tobytes() for v in noise.values()}) == 4
    # noise_c = SeedSequence(seed).spawn(2)[1].spawn(4)[c]
    ref = np.random.Generator(np.random.PCG64(np.random.SeedSequence(42).spawn(2)[1].spawn(4)[2]))
    assert np.array_equal(noise["VH"], ref.random(64))
    # pol stream: same for every channel, keyed by scene.seed, distinct from scene/noise/epoch streams
    pol = make_pol_rng(42).random(1000)
    assert np.array_equal(pol, make_pol_rng(42).random(1000))
    ref = np.random.Generator(np.random.PCG64(np.random.SeedSequence(42).spawn(4)[3])).random(1000)
    assert np.array_equal(pol, ref)
    others = [make_rng_streams(42)[0].random(1000), make_rng_streams(42)[1].random(1000),
              make_epoch_rng(42).random(1000), hh_n.random(1000)]
    assert all(not np.array_equal(pol, o) for o in others)
    with pytest.raises(ConfigError):
        make_rng_streams(42, channel="RR")


def test_no_channel_keeps_p13_streams():
    a_s, a_n = make_rng_streams(42, scene_seed=5)
    b_s, b_n = make_rng_streams(42, scene_seed=5, channel=None)
    assert np.array_equal(a_s.random(1000), b_s.random(1000))
    assert np.array_equal(a_n.random(1000), b_n.random(1000))
    s0 = np.random.SeedSequence(42).spawn(2)[1]
    assert np.array_equal(make_rng_streams(42)[1].random(100),
                          np.random.Generator(np.random.PCG64(s0)).random(100))


# ---------------------------------------------------------------- P1-5 (2026-12-17)
def test_volume_stream_independent_of_scene_and_pol():
    from radarsim.runner.core import make_pol_rng, make_volume_rng
    a = make_volume_rng(5).random(8)
    b = make_volume_rng(5).random(8)
    assert np.array_equal(a, b)
    s, _ = make_rng_streams(5, None, None)
    assert not np.array_equal(a, s.random(8))
    assert not np.array_equal(a, make_pol_rng(5).random(8))
    assert not np.array_equal(a, make_volume_rng(6).random(8))
    with pytest.raises(ConfigError):
        make_volume_rng(-1)


def test_turbulence_stream_prefix_stable():
    """P2-1 (UF-09-01): the turbulence stream is SeedSequence(run.seed).spawn(6)[5]; the first five children of
    spawn(6) equal spawn(5), so every existing stream keeps its numbers; the stream depends on run.seed only and
    differs from the scene, noise, pol and volume streams."""
    from radarsim.runner.core import make_pol_rng, make_turbulence_rng, make_volume_rng
    for s in (0, 1, 12345):
        a, b = np.random.SeedSequence(s).spawn(6), np.random.SeedSequence(s).spawn(5)
        for x, y in zip(a[:5], b):
            assert np.array_equal(x.generate_state(8), y.generate_state(8))
    t1 = make_turbulence_rng(7).standard_normal(16)
    assert np.array_equal(t1, make_turbulence_rng(7).standard_normal(16))
    assert not np.array_equal(t1, make_turbulence_rng(8).standard_normal(16))
    sc, nz = make_rng_streams(7)
    others = [sc.standard_normal(16), nz.standard_normal(16), make_pol_rng(7).standard_normal(16),
              make_volume_rng(7).standard_normal(16)]
    assert not any(np.array_equal(t1, o) for o in others)
    with pytest.raises(ConfigError):
        make_turbulence_rng(-1)
