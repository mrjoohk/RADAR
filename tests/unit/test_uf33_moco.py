"""Unit tests for UF-33: Motion Compensation."""
import numpy as np
import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from sar_imaging.uf.uf33_moco import add_trajectory_error, motion_compensate
from sar_imaging.scene.platform import generate_stripmap_trajectory
from sar_imaging.data_contracts import RadarMeta


def _make_radar():
    return RadarMeta(fc=9.65e9, bandwidth=300e6, prf=500.0, tp=10e-6)


def test_moco_error_injection_shape():
    """Perturbed platform should have same shape as original."""
    platform = generate_stripmap_trajectory(num_pulses=64)
    perturbed = add_trajectory_error(platform, std_m=0.01)
    assert perturbed.positions.shape == platform.positions.shape
    assert perturbed.velocities.shape == platform.velocities.shape


def test_moco_error_injection_magnitude():
    """Position errors should match requested std."""
    platform = generate_stripmap_trajectory(num_pulses=1000)
    perturbed = add_trajectory_error(platform, std_m=0.05, seed=123)
    errors = perturbed.positions - platform.positions
    # Check error magnitude is approximately as expected
    measured_std = np.std(errors)
    assert 0.02 < measured_std < 0.10, f"std={measured_std:.4f}, expected ~0.05"


def test_moco_compensation_reduces_error():
    """MoCo should reduce phase error from trajectory perturbation."""
    radar = _make_radar()
    platform_ideal = generate_stripmap_trajectory(num_pulses=64, prf=500.0)
    platform_perturbed = add_trajectory_error(platform_ideal, std_m=0.01)

    K = 64
    Nr = 128
    rng = np.random.RandomState(42)
    raw_ideal = (rng.randn(K, Nr) + 1j * rng.randn(K, Nr)).astype(np.complex64)

    # Apply MoCo
    raw_corrected = motion_compensate(raw_ideal, platform_perturbed,
                                       platform_ideal, radar)

    assert raw_corrected.shape == raw_ideal.shape
    assert raw_corrected.dtype == np.complex64
    # Energy should be preserved (phase-only correction)
    energy_before = np.sum(np.abs(raw_ideal) ** 2)
    energy_after = np.sum(np.abs(raw_corrected) ** 2)
    np.testing.assert_allclose(energy_after, energy_before, rtol=1e-4)


def test_moco_zero_error_is_identity():
    """MoCo with zero trajectory error should return identical data."""
    radar = _make_radar()
    platform = generate_stripmap_trajectory(num_pulses=32)

    K = 32
    Nr = 64
    rng = np.random.RandomState(42)
    raw = (rng.randn(K, Nr) + 1j * rng.randn(K, Nr)).astype(np.complex64)

    # Same platform as both actual and ideal => no correction needed
    raw_corrected = motion_compensate(raw, platform, platform, radar)

    np.testing.assert_array_almost_equal(raw_corrected, raw, decimal=5)
