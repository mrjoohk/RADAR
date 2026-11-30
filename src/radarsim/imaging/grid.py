"""UF-05-04 make_bp_grid: equally spaced BP grid and row-block tiles."""
from __future__ import annotations

import numpy as np

from ..errors import ImagingError
from ..types import BPGrid, EnuFrame, _ro


def make_bp_grid(grid_spec: dict, frame: EnuFrame, tile_pixels: int = 4096,
                 spacing_limits: tuple | None = None):
    ox, oy = (float(v) for v in grid_spec["origin_m"])
    dx, dy = (float(v) for v in grid_spec["spacing_m"])
    nx, ny = (int(v) for v in grid_spec["size"])
    if dx <= 0 or dy <= 0 or nx < 2 or ny < 2:
        raise ImagingError("grid spacing must be > 0 and size >= 2")
    if spacing_limits is not None:
        lx, ly = spacing_limits
        if dx > lx * (1 + 1e-12) or dy > ly * (1 + 1e-12):
            raise ImagingError(f"grid undersampled: ({dx}, {dy}) > ({lx}, {ly})")
    z = grid_spec.get("z_m", 0.0)
    if np.ndim(z) != 0:
        z = np.asarray(z, dtype=np.float64)
        if z.shape != (ny, nx):
            raise ImagingError("z map shape mismatch")
        z = _ro(z)
    else:
        z = float(z)
    x = ox + np.arange(nx) * dx
    y = oy + np.arange(ny) * dy
    grid = BPGrid(_ro(x), _ro(y), z, frame)
    rows_per = max(1, int(tile_pixels) // nx)
    tiles = [(slice(r, min(ny, r + rows_per)), slice(0, nx)) for r in range(0, ny, rows_per)]
    return grid, tiles
