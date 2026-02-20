"""Unit tests for UF-37: Layover Echo Integration."""
import numpy as np
import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from sar_imaging.uf.uf37_layover_echo import add_layover_echoes
from sar_imaging.data_contracts import Scatterers


def _make_layover_scatterers():
    """Create scatterers with layover flags."""
    n = 5
    return Scatterers(
        sx=np.array([0.0, 1.0, 2.0, 3.0, 4.0], dtype=np.float32),
        sy=np.zeros(n, dtype=np.float32),
        sz=np.array([0.0, 10.0, 20.0, 0.0, 5.0], dtype=np.float32),
        s_rcs=np.ones(n, dtype=np.float32),
        layover_flag=np.array([0.0, 1.0, 1.0, 0.0, 0.0], dtype=np.float32),
    )


def test_layover_echo_adds_scatterers():
    """Layover echo should add secondary scatterers for flagged ones."""
    scat = _make_layover_scatterers()
    platform_pos = np.array([0.0, 0.0, 5000.0])
    result = add_layover_echoes(scat, platform_pos)
    # 2 layover-flagged scatterers → 2 additional
    assert result.N == scat.N + 2


def test_layover_echo_at_ground_level():
    """Secondary layover scatterers should be at z=0."""
    scat = _make_layover_scatterers()
    platform_pos = np.array([0.0, 0.0, 5000.0])
    result = add_layover_echoes(scat, platform_pos)
    secondary_z = result.sz[scat.N:]
    np.testing.assert_array_equal(secondary_z, 0.0)


def test_layover_echo_reduced_rcs():
    """Layover echo RCS should be reduced."""
    scat = _make_layover_scatterers()
    platform_pos = np.array([0.0, 0.0, 5000.0])
    boost = 0.3
    result = add_layover_echoes(scat, platform_pos, layover_boost=boost)
    sec_rcs = result.s_rcs[scat.N:]
    expected = scat.s_rcs[scat.layover_flag > 0.5] * boost
    np.testing.assert_allclose(sec_rcs, expected, rtol=1e-5)


def test_layover_echo_no_flags_skips():
    """Without layover flags, should return unchanged."""
    scat = Scatterers(
        sx=np.zeros(3, dtype=np.float32),
        sy=np.zeros(3, dtype=np.float32),
        sz=np.zeros(3, dtype=np.float32),
        s_rcs=np.ones(3, dtype=np.float32),
    )
    platform_pos = np.array([0.0, 0.0, 5000.0])
    result = add_layover_echoes(scat, platform_pos)
    assert result.N == 3


def test_layover_echo_no_flagged_scatterers():
    """With all flags=0, should add nothing."""
    scat = Scatterers(
        sx=np.zeros(3, dtype=np.float32),
        sy=np.zeros(3, dtype=np.float32),
        sz=np.ones(3, dtype=np.float32) * 10.0,
        s_rcs=np.ones(3, dtype=np.float32),
        layover_flag=np.zeros(3, dtype=np.float32),
    )
    platform_pos = np.array([0.0, 0.0, 5000.0])
    result = add_layover_echoes(scat, platform_pos)
    assert result.N == 3
