"""UF-05-04 make_bp_grid."""
import numpy as np
import pytest

from radarsim.errors import ImagingError
from radarsim.imaging.grid import make_bp_grid
from radarsim.types import EnuFrame


def test_grid_axes_exact():
    g, tiles = make_bp_grid({"origin_m": [-10.0, 5.0], "spacing_m": [0.25, 0.5], "size": [7, 3], "z_m": 2.0},
                            EnuFrame(), 1024)
    assert np.array_equal(g.x_m, -10.0 + np.arange(7) * 0.25) and np.array_equal(g.y_m, 5.0 + np.arange(3) * 0.5)
    assert g.shape == (3, 7) and g.z_m == 2.0
    xyz = g.tile_xyz(tiles[0])
    assert xyz.shape == (21, 3) and np.allclose(xyz[1], [-9.75, 5.0, 2.0]) and np.allclose(xyz[7], [-10.0, 5.5, 2.0])
    g2, t2 = make_bp_grid({"origin_m": [0, 0], "spacing_m": [1, 1], "size": [2, 2]}, EnuFrame(), 1024)
    assert len(t2) == 1
    with pytest.raises(ImagingError):
        make_bp_grid({"origin_m": [0, 0], "spacing_m": [1, 1], "size": [3, 2], "z_m": np.zeros((3, 2))}, EnuFrame())
    with pytest.raises(ImagingError) as ei:
        make_bp_grid({"origin_m": [0, 0], "spacing_m": [1, 1], "size": [3, 3]}, EnuFrame(), 1024, (0.5, 0.5))
    assert "undersampled" in ei.value.detail
    zmap = np.arange(6.0).reshape(2, 3)
    g3, t3 = make_bp_grid({"origin_m": [0, 0], "spacing_m": [1, 1], "size": [3, 2], "z_m": zmap}, EnuFrame())
    assert np.array_equal(g3.tile_xyz(t3[0])[:, 2], zmap.ravel())


def test_tiles_cover_grid_without_overlap():
    g, tiles = make_bp_grid({"origin_m": [0, 0], "spacing_m": [1, 1], "size": [300, 77]}, EnuFrame(), 1024)
    cover = np.zeros(g.shape, int)
    for rows, cols in tiles:
        cover[rows, cols] += 1
        assert (rows.stop - rows.start) * (cols.stop - cols.start) <= 1024 or rows.stop - rows.start == 1
    assert np.all(cover == 1)
    starts = [t[0].start for t in tiles]
    assert starts == sorted(starts)  # fixed row-major order


def test_curvature_grid_z_map():
    """P2-1 (UF-05-04): Given grid.z_m 0 around (0, 8000) under earth_curvature, When the z map is formed, Then every
    pixel's ENU z puts it on the ellipsoid (independent height <= 1e-6 m), about -5.0 m and varying with x, y."""
    from radarsim.evaluation.platform_ref import height_above
    from radarsim.imaging.form_slc import curvature_z_map
    spec = {"origin_m": [-50.0, 7950.0], "spacing_m": [5.0, 5.0], "size": [21, 21], "z_m": 0.0}
    fr = EnuFrame(37.5, 127.0, 0.0)
    z = curvature_z_map(spec, fr)
    assert z.shape == (21, 21) and -5.2 < z.mean() < -4.8 and np.ptp(z) > 0.05
    X, Y = np.meshgrid(-50.0 + 5 * np.arange(21), 7950.0 + 5 * np.arange(21))
    h = height_above(np.column_stack([X.ravel(), Y.ravel(), z.ravel()]), {"lat0_deg": 37.5, "lon0_deg": 127.0,
                                                                          "h0_m": 0.0})
    assert np.max(np.abs(h)) <= 1e-6
    grid, _t = make_bp_grid({**spec, "z_m": z}, fr)
    assert grid.z_at(slice(0, 1), slice(0, 1))[0, 0] == z[0, 0]
