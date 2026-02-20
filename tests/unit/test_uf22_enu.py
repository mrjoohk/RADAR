"""Unit tests for UF-22: ENU Coordinate System & BP Grid."""
import numpy as np
import pytest
from sar_imaging.uf.uf22_enu import (
    create_bp_grid, create_bp_grid_from_dem, validate_roundtrip_enu,
)


def test_uf22_grid_creation_dimensions():
    """BP grid should have correct dimensions from bounds and spacing."""
    grid = create_bp_grid(-50, 50, -50, 50, spacing=1.0)
    assert grid.Nx == 101, f"Expected Nx=101, got {grid.Nx}"
    assert grid.Ny == 101, f"Expected Ny=101, got {grid.Ny}"
    assert grid.z_val == 0.0


def test_uf22_grid_from_dem():
    """BP grid from DEM axes should match input dimensions."""
    x_axis = np.arange(-10, 11, 1.0)
    y_axis = np.arange(-20, 21, 2.0)
    grid = create_bp_grid_from_dem(x_axis, y_axis, z_val=5.0)

    assert grid.Nx == len(x_axis)
    assert grid.Ny == len(y_axis)
    assert grid.z_val == 5.0
    np.testing.assert_array_almost_equal(grid.x_axis, x_axis)
    np.testing.assert_array_almost_equal(grid.y_axis, y_axis)


def test_uf22_grid_xyz_shape():
    """get_grid_xyz() should return [M, 3] array."""
    grid = create_bp_grid(-5, 5, -5, 5, spacing=1.0, z_val=0.0)
    xyz = grid.get_grid_xyz()

    expected_M = grid.Nx * grid.Ny
    assert xyz.shape == (expected_M, 3), f"Expected ({expected_M}, 3), got {xyz.shape}"
    assert np.all(xyz[:, 2] == 0.0), "z values should all be z_val"


def test_uf22_roundtrip_synthetic():
    """Synthetic scene round-trip error should be exactly 0."""
    points = np.array([[10.0, 20.0, 0.0]])
    rmse = validate_roundtrip_enu(points, spacing=1.0)
    assert rmse == 0.0, "Synthetic round-trip should have zero error"


def test_uf22_grid_spacing_consistency():
    """Grid spacing should be uniform and match requested spacing."""
    grid = create_bp_grid(0, 10, 0, 20, spacing=2.0)
    dx = np.diff(grid.x_axis)
    dy = np.diff(grid.y_axis)

    np.testing.assert_allclose(dx, 2.0, atol=1e-10)
    np.testing.assert_allclose(dy, 2.0, atol=1e-10)
