import numpy as np
import pytest

from radarsim.scenarios import geom0_config


@pytest.fixture
def x_point_config():
    """GEOM0 X-band, one σ = 1 m² point target at the origin, 2 µs pulse, noise off."""
    return geom0_config("X")


@pytest.fixture
def rng():
    return np.random.default_rng(20261128)


def gpu_available() -> bool:
    from radarsim.runner import probe_gpu
    return probe_gpu()
