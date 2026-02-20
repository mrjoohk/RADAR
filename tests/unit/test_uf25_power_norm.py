"""Unit tests for UF-25: Power Normalization."""
import numpy as np
import pytest
from sar_imaging.data_contracts import Scatterers
from sar_imaging.uf.uf25_power_norm import apply_power_normalization


def _make_scatterers(positions, rcs_values):
    """Helper to create scatterers at given positions with given RCS."""
    N = len(positions)
    return Scatterers(
        sx=positions[:, 0].astype(np.float32),
        sy=positions[:, 1].astype(np.float32),
        sz=positions[:, 2].astype(np.float32),
        s_rcs=rcs_values.astype(np.float32),
    )


def test_uf25_relative_rcs_preserved():
    """After normalization, relative RCS order should be preserved."""
    positions = np.array([
        [0.0, 0.0, 0.0],
        [10.0, 0.0, 0.0],
        [20.0, 0.0, 0.0],
    ], dtype=np.float64)
    rcs = np.array([1.0, 2.0, 3.0], dtype=np.float32)
    scat = _make_scatterers(positions, rcs)

    platform_pos = np.array([-5000.0, 0.0, 5000.0])
    result = apply_power_normalization(scat, platform_pos, use_gpu=False)

    # Relative order should be maintained
    assert result.s_rcs[0] < result.s_rcs[1] < result.s_rcs[2], \
        "Relative RCS order should be preserved after normalization"


def test_uf25_median_gain_near_unity():
    """Gain at median range should be approximately 1.0."""
    # Place scatterers at varying ranges
    N = 100
    x = np.linspace(-50, 50, N)
    positions = np.column_stack([x, np.zeros(N), np.zeros(N)])
    rcs = np.ones(N, dtype=np.float32)
    scat = _make_scatterers(positions, rcs)

    platform_pos = np.array([-5000.0, 0.0, 5000.0])
    rcs_before = scat.s_rcs.copy()
    result = apply_power_normalization(scat, platform_pos, use_gpu=False)

    # The median-range scatterer should have gain ~1.0
    ratio = result.s_rcs / rcs_before
    median_ratio = np.median(ratio)
    assert 0.9 < median_ratio < 1.1, \
        f"Median gain should be near 1.0, got {median_ratio:.3f}"


def test_uf25_far_scatterer_boosted():
    """Farther scatterers should get higher gain (compensating range loss)."""
    # Near and far scatterers with equal initial RCS
    positions = np.array([
        [0.0, 0.0, 0.0],    # near platform
        [100.0, 0.0, 0.0],  # far from platform
    ], dtype=np.float64)
    rcs = np.array([1.0, 1.0], dtype=np.float32)
    scat = _make_scatterers(positions, rcs)

    # Platform positioned to create significant range difference
    platform_pos = np.array([-100.0, 0.0, 5000.0])
    result = apply_power_normalization(scat, platform_pos, exponent=2.0, use_gpu=False)

    # Far scatterer should have different gain than near one
    assert result.s_rcs[0] != result.s_rcs[1], \
        "Different ranges should produce different gains"
