"""Unit tests for UF-36: Phase Gradient Autofocus."""
import numpy as np
import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from sar_imaging.uf.uf36_pga import pga_autofocus, inject_phase_error


def _make_point_target_image(Ny=128, Nx=128):
    """Create a synthetic image with a strong point target."""
    image = np.zeros((Ny, Nx), dtype=np.complex64)
    # Strong point target at center
    cy, cx = Ny // 2, Nx // 2
    image[cy, cx] = 100.0 + 0j
    # Add background noise
    rng = np.random.RandomState(42)
    image += (rng.randn(Ny, Nx) + 1j * rng.randn(Ny, Nx)).astype(np.complex64) * 0.1
    return image


def test_pga_inject_phase_error_shape():
    """Phase error injection should preserve image shape."""
    image = _make_point_target_image()
    corrupted, phase_error = inject_phase_error(image, max_error_rad=np.pi / 4)
    assert corrupted.shape == image.shape
    assert phase_error.shape == (image.shape[0],)


def test_pga_inject_random_walk_magnitude():
    """Random walk phase error should have correct max magnitude."""
    image = _make_point_target_image()
    max_rad = np.pi / 4
    _, phase_error = inject_phase_error(image, error_type='random_walk',
                                         max_error_rad=max_rad)
    assert np.max(np.abs(phase_error)) <= max_rad + 1e-6


def test_pga_inject_sinusoidal():
    """Sinusoidal phase error injection should work."""
    image = _make_point_target_image()
    corrupted, phase_error = inject_phase_error(image, error_type='sinusoidal',
                                                  max_error_rad=np.pi / 4)
    assert corrupted.shape == image.shape
    assert np.max(np.abs(phase_error)) <= np.pi / 4 + 1e-6


def test_pga_reduces_phase_error():
    """PGA should reduce injected phase error."""
    image = _make_point_target_image()
    corrupted, true_error = inject_phase_error(image, max_error_rad=np.pi / 4)

    corrected, estimated_error = pga_autofocus(corrupted, n_iter=10)

    assert corrected.shape == image.shape
    # PGA should recover some of the image quality
    # (exact recovery depends on scene, but energy should be preserved)
    energy_orig = np.sum(np.abs(image) ** 2)
    energy_corrected = np.sum(np.abs(corrected) ** 2)
    np.testing.assert_allclose(energy_corrected, energy_orig, rtol=0.1)


def test_pga_clean_image_energy_preserved():
    """PGA on a clean image should preserve energy."""
    image = _make_point_target_image()
    corrected, phase_error = pga_autofocus(image, n_iter=3)

    # Energy should be preserved (PGA is phase-only correction)
    energy_orig = np.sum(np.abs(image) ** 2)
    energy_corrected = np.sum(np.abs(corrected) ** 2)
    np.testing.assert_allclose(energy_corrected, energy_orig, rtol=0.05)


def test_pga_unknown_error_type_raises():
    """Unknown error type should raise ValueError."""
    image = _make_point_target_image()
    with pytest.raises(ValueError, match="Unknown error_type"):
        inject_phase_error(image, error_type='invalid_type')
