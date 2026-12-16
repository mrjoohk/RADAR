"""UF-08-38 measure_truth_consistency (P1-4, REQ-041): beta0 of the simulated image in the truth-map shadow and ground
pixels. Reads product arrays only; does not import the truth-map module (IF-12)."""
from __future__ import annotations

import math

import numpy as np
from scipy.ndimage import binary_erosion

from ..errors import EvaluationError
from .metrics import Skipped

DB_FLOOR = -200.0


def _erode(mask: np.ndarray, ry: int, rx: int) -> np.ndarray:
    st = np.ones((2 * ry + 1, 2 * rx + 1), bool)
    return binary_erosion(mask, structure=st, border_value=0)


def _mean_db(beta0_db: np.ndarray, m: np.ndarray) -> float:
    v = np.asarray(beta0_db, np.float64)[m]
    lin = np.where(v <= DB_FLOOR, 1e-20, 10.0 ** (v / 10.0))
    return 10.0 * math.log10(float(lin.mean()))


def measure_truth_consistency(beta0_db, truth_shadow, truth_layover, truth_material, truth_building, x_m, y_m,
                              ground_res_m: float, az_res_m: float) -> dict:
    """{shadow_mean_db, ground_mean_db, depth_db, n_shadow_pixels, n_ground_pixels}.

    Shadow pixels: shadow = 1, layover = 0, building = 0; ground pixels: material = 1, shadow = layover = 0; both eroded by
    two resolution cells in range (y) and azimuth (x)."""
    b = np.asarray(beta0_db)
    maps = [np.asarray(a) for a in (truth_shadow, truth_layover, truth_material, truth_building)]
    if any(a.shape != b.shape for a in maps):
        raise EvaluationError("truth_consistency", "shape mismatch")
    sh, lay, mat, bld = maps
    dx = float(abs(x_m[1] - x_m[0])) if len(x_m) > 1 else 1.0
    dy = float(abs(y_m[1] - y_m[0])) if len(y_m) > 1 else 1.0
    rx = max(1, int(math.ceil(2.0 * az_res_m / dx)))
    ry = max(1, int(math.ceil(2.0 * ground_res_m / dy)))
    shadow = _erode((sh == 1) & (lay == 0) & (bld == 0), ry, rx)
    ground = _erode((mat == 1) & (sh == 0) & (lay == 0), ry, rx)
    if not shadow.any():
        raise Skipped("no shadow pixels")
    if not ground.any():
        raise Skipped("no ground pixels")
    s, g = _mean_db(b, shadow), _mean_db(b, ground)
    return {"shadow_mean_db": s, "ground_mean_db": g, "depth_db": g - s, "n_shadow_pixels": int(shadow.sum()),
            "n_ground_pixels": int(ground.sum())}
