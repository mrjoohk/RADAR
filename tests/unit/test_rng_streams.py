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
