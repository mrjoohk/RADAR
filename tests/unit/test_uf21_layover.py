"""Unit tests for UF-21: Layover Detection."""
import numpy as np
import pytest
from sar_imaging.data_contracts import Scatterers
from sar_imaging.uf.uf21_layover import compute_layover_flag, apply_layover_flag


def _make_scatterers_with_normals(positions, normals):
    """Helper to create scatterers with normals."""
    N = len(positions)
    scat = Scatterers(
        sx=positions[:, 0].astype(np.float32),
        sy=positions[:, 1].astype(np.float32),
        sz=positions[:, 2].astype(np.float32),
        s_rcs=np.ones(N, dtype=np.float32),
    )
    scat.snx = normals[:, 0].astype(np.float32)
    scat.sny = normals[:, 1].astype(np.float32)
    scat.snz = normals[:, 2].astype(np.float32)
    return scat


def test_uf21_steep_slope_detected():
    """Steep slopes (near-vertical normal) should be flagged as layover."""
    # Vertical wall: normal pointing horizontally (steep slope)
    positions = np.array([[0.0, 0.0, 0.0]], dtype=np.float64)
    normals = np.array([[1.0, 0.0, 0.0]], dtype=np.float64)  # horizontal normal = vertical wall
    scat = _make_scatterers_with_normals(positions, normals)

    platform_pos = np.array([-5000.0, 0.0, 5000.0])
    flags = compute_layover_flag(scat, platform_pos, use_gpu=False)

    assert flags[0] > 0.5, "Vertical wall should be flagged as layover"


def test_uf21_flat_not_detected():
    """Flat ground (vertical normal) should NOT be flagged as layover."""
    positions = np.array([[0.0, 0.0, 0.0]], dtype=np.float64)
    normals = np.array([[0.0, 0.0, 1.0]], dtype=np.float64)  # vertical normal = flat ground
    scat = _make_scatterers_with_normals(positions, normals)

    platform_pos = np.array([-5000.0, 0.0, 5000.0])
    flags = compute_layover_flag(scat, platform_pos, use_gpu=False)

    assert flags[0] < 0.5, "Flat ground should NOT be flagged as layover"


def test_uf21_no_normals_returns_zeros():
    """Without normals, layover flags should be all zeros."""
    scat = Scatterers(
        sx=np.array([0.0], dtype=np.float32),
        sy=np.array([0.0], dtype=np.float32),
        sz=np.array([0.0], dtype=np.float32),
        s_rcs=np.ones(1, dtype=np.float32),
    )
    platform_pos = np.array([-5000.0, 0.0, 5000.0])
    flags = compute_layover_flag(scat, platform_pos, use_gpu=False)

    assert np.all(flags == 0), "No normals should produce zero flags"


def test_uf21_apply_attaches_flag():
    """apply_layover_flag should attach the flag to scatterers."""
    scat = Scatterers(
        sx=np.array([0.0, 1.0], dtype=np.float32),
        sy=np.array([0.0, 1.0], dtype=np.float32),
        sz=np.array([0.0, 0.0], dtype=np.float32),
        s_rcs=np.ones(2, dtype=np.float32),
    )
    flags = np.array([1.0, 0.0], dtype=np.float32)
    result = apply_layover_flag(scat, flags)

    assert result.layover_flag is not None
    np.testing.assert_array_equal(result.layover_flag, flags)
