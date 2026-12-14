"""UF-10-01 plan_blocks (REQ-035)."""
import math

import numpy as np
import pytest

from radarsim.errors import RaytracingError
from radarsim.raytracing import plan_blocks
from radarsim.types import EnuFrame, PlatformState

REF = np.zeros(3)


def _ps(x, vx=100.0):
    x = np.asarray(x, float)
    K = len(x)
    return PlatformState(np.arange(K) / 300.0, np.column_stack([x, np.full(K, 5000.0), np.full(K, 5000.0)]),
                         np.tile([vx, 0.0, 0.0], (K, 1)), EnuFrame(), "external")


def test_block_boundaries_follow_azimuth_angle():
    """Block index = floor(accumulated squint / block size); a block wider than the track gives one block."""
    ps = _ps(np.arange(-100.0, 100.0, 1 / 3))
    pl = plan_blocks(ps, REF, "block", 0.4)
    psi = np.arcsin(-ps.pos_m[:, 0] / np.linalg.norm(ps.pos_m, axis=1))
    want = np.floor(np.abs(psi - psi[0]) / math.radians(0.4))
    assert np.array_equal(pl.block_of_pulse, want) and pl.n_blocks == int(want.max()) + 1
    assert plan_blocks(ps, REF, "block", 10.0).n_blocks == 1


def test_center_pulse_is_middle_index():
    """The centre pulse is the middle index of its block (the lower one for an even count)."""
    pl = plan_blocks(_ps(np.arange(-100.0, 100.0, 1 / 3)), REF, "block", 0.4)
    for b in range(pl.n_blocks):
        idx = np.flatnonzero(pl.block_of_pulse == b)
        assert pl.center_pulse[b] == idx[(idx.size - 1) // 2]
        assert np.array_equal(pl.radar_pos_m[b], [-100.0 + pl.center_pulse[b] / 3, 5000.0, 5000.0]) or \
            abs(pl.radar_pos_m[b][0] - (-100.0 + pl.center_pulse[b] / 3)) < 1e-9


def test_pulse_update_is_one_block_per_pulse():
    """update = pulse: every pulse is its own block and no block size is recorded."""
    pl = plan_blocks(_ps(np.arange(-5.0, 5.0)), REF, "pulse", None)
    assert pl.block_deg is None and np.array_equal(pl.block_of_pulse, np.arange(10))
    assert np.array_equal(pl.center_pulse, np.arange(10))


def test_non_monotonic_squint_keeps_block_index_monotonic():
    """A track that turns back still gives non-decreasing, gap-free block numbers; invalid input raises."""
    x = np.concatenate([np.arange(0.0, 60.0), np.arange(60.0, 0.0, -1.0)])
    pl = plan_blocks(_ps(x), REF, "block", 0.2)
    d = np.diff(pl.block_of_pulse)
    assert d.min() >= 0 and d.max() <= 1 and pl.block_of_pulse[0] == 0
    for args in (("block", 0.0), ("block", None), ("other", 0.1)):
        with pytest.raises(RaytracingError):
            plan_blocks(_ps(x), REF, *args)
