"""Unit tests for UF-35: Multi-Bounce (1st Order)."""
import numpy as np
import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from sar_imaging.uf.uf35_multibounce import add_ground_bounce
from sar_imaging.data_contracts import Scatterers


def _make_wall_scatterers():
    """Create scatterers representing a vertical wall."""
    n = 5
    return Scatterers(
        sx=np.array([10.0, 10.0, 10.0, 10.0, 10.0], dtype=np.float32),
        sy=np.zeros(n, dtype=np.float32),
        sz=np.array([5.0, 10.0, 15.0, 20.0, 25.0], dtype=np.float32),
        s_rcs=np.ones(n, dtype=np.float32),
        snx=np.ones(n, dtype=np.float32),  # horizontal normals (wall)
        sny=np.zeros(n, dtype=np.float32),
        snz=np.zeros(n, dtype=np.float32),  # nz=0 → vertical wall
    )


def test_multibounce_adds_scatterers():
    """Ground bounce should add scatterers for wall faces."""
    scat = _make_wall_scatterers()
    platform_pos = np.array([-500.0, 0.0, 5000.0])
    result = add_ground_bounce(scat, platform_pos)
    # All 5 are walls above threshold (default 2m), should add 5 bounce scatterers
    assert result.N > scat.N
    assert result.N == scat.N + 5  # one per wall scatterer


def test_multibounce_bounce_at_ground_level():
    """Bounce scatterers should be at z=0."""
    scat = _make_wall_scatterers()
    platform_pos = np.array([-500.0, 0.0, 5000.0])
    result = add_ground_bounce(scat, platform_pos)
    bounce_z = result.sz[scat.N:]
    np.testing.assert_array_equal(bounce_z, 0.0)


def test_multibounce_attenuated_rcs():
    """Bounce RCS should be attenuated."""
    scat = _make_wall_scatterers()
    platform_pos = np.array([-500.0, 0.0, 5000.0])
    attenuation = 0.3
    result = add_ground_bounce(scat, platform_pos, bounce_attenuation=attenuation)
    bounce_rcs = result.s_rcs[scat.N:]
    np.testing.assert_allclose(bounce_rcs, scat.s_rcs * attenuation, rtol=1e-5)


def test_multibounce_no_normals_skips():
    """Without normals, should return original scatterers unchanged."""
    scat = Scatterers(
        sx=np.zeros(5, dtype=np.float32),
        sy=np.zeros(5, dtype=np.float32),
        sz=np.ones(5, dtype=np.float32) * 10.0,
        s_rcs=np.ones(5, dtype=np.float32),
    )
    platform_pos = np.array([0.0, 0.0, 5000.0])
    result = add_ground_bounce(scat, platform_pos)
    assert result.N == scat.N


def test_multibounce_flat_surface_no_bounce():
    """Flat surface (nz≈1) should not produce bounce scatterers."""
    n = 5
    scat = Scatterers(
        sx=np.zeros(n, dtype=np.float32),
        sy=np.zeros(n, dtype=np.float32),
        sz=np.ones(n, dtype=np.float32) * 10.0,
        s_rcs=np.ones(n, dtype=np.float32),
        snx=np.zeros(n, dtype=np.float32),
        sny=np.zeros(n, dtype=np.float32),
        snz=np.ones(n, dtype=np.float32),  # nz=1 → flat ground
    )
    platform_pos = np.array([0.0, 0.0, 5000.0])
    result = add_ground_bounce(scat, platform_pos)
    assert result.N == scat.N  # no bounces added
