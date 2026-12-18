"""REQ-048 unit tests of UF-08-42 measure_vegetation_consistency on synthetic truth maps."""
import math

import numpy as np
import pytest

from radarsim.errors import EvaluationError
from radarsim.evaluation.metrics import Skipped
from radarsim.evaluation.volume_eval import measure_vegetation_consistency
from radarsim.evaluation.volume_pred import predict_volume_sigma0

CLASSES = {10: {"kind": "volume", "canopy_height_m": 15.0, "extinction_db_per_m": 0.8, "gamma0_db": -7.0},
           50: {"kind": "ground"}}
GROUND = {"sigma0_db": -20.0}
PC = np.array([0.0, 5000.0, 5000.0])


def _maps(nx=200, ny=400, dx=1.0, dy=0.5, h=10.0, half=(60.0, 60.0)):
    x = (np.arange(nx) - nx / 2) * dx
    y = (np.arange(ny) - ny / 2) * dy
    xx, yy = np.meshgrid(x, y)
    veg = (np.abs(xx) < half[0]) & (np.abs(yy) < half[1])
    mat = np.where(veg, 4, 1).astype(np.uint8)
    code = np.where(veg, 10, 50).astype(np.uint8)
    canopy = np.where(veg, h, 0.0).astype(np.float32)
    terrain = np.zeros(xx.shape, np.float32)
    zero = np.zeros(xx.shape, np.uint8)
    d = PC - np.stack([xx, yy, np.zeros_like(xx)], axis=-1)
    th = np.arccos(d[..., 2] / np.linalg.norm(d, axis=-1))
    p, _ = predict_volume_sigma0(np.full(xx.size, h), 0.8 / (10 * math.log10(math.e)), 10 ** -0.7, "VV", th.ravel(),
                                 np.zeros(xx.size), np.zeros(xx.size), th.ravel(), np.full(xx.size, 0.01))
    s0 = np.where(veg, 10 * np.log10(p.reshape(xx.shape)), -20.0).astype(np.float32)
    return s0, mat, zero, zero.copy(), code, canopy, terrain, x, y


def test_flat_synthetic_forest_matches_prediction():
    s0, mat, sh, lay, code, h, t, x, y = _maps()
    out = measure_vegetation_consistency(s0, mat, sh, lay, code, h, t, x, y, 0.0, PC, CLASSES, GROUND, "VV", 9.65e9,
                                         0.354, 2.0, (1.0, 0.0))
    assert abs(out["diff_db"]) < 1e-5 and out["n_pixels"] >= 1000 and out["n_sidelobe_excluded"] == 0


def test_vegetation_margins_and_sidelobe_guard():
    s0, mat, sh, lay, code, h, t, x, y = _maps()
    out = measure_vegetation_consistency(s0, mat, sh, lay, code, h, t, x, y, 0.0, PC, CLASSES, GROUND, "VV", 9.65e9,
                                         0.354, 2.0, (1.0, 0.0))
    xx, yy = np.meshgrid(x, y)
    margin_y = 10.0 / math.tan(math.radians(45.0)) + 2 * 0.354
    full = int(((np.abs(xx) < 60) & (np.abs(yy) < 60)).sum())
    assert out["n_pixels"] < full
    inner = int(((np.abs(xx) < 60 - 4.0 - 1.0) & (np.abs(yy) < 60 - margin_y - 0.5)).sum())
    assert abs(out["n_pixels"] - inner) / inner < 0.05
    bright = s0.copy()
    mat_b = mat.copy()
    bright[200, 100] = 30.0                                        # one bright non-vegetation point in the forest
    mat_b[200, 100] = 2
    win = ({"kind": "uniform"}, {"kind": "uniform"})
    g = measure_vegetation_consistency(bright, mat_b, sh, lay, code, h, t, x, y, 0.0, PC, CLASSES, GROUND, "VV", 9.65e9,
                                       0.354, 2.0, (1.0, 0.0), windows=win)
    assert 0 < g["n_sidelobe_excluded"] < out["n_pixels"]


def test_vegetation_consistency_skips_and_errors():
    s0, mat, sh, lay, code, h, t, x, y = _maps(half=(5.0, 5.0))
    with pytest.raises(Skipped):
        measure_vegetation_consistency(s0, mat, sh, lay, code, h, t, x, y, 0.0, PC, CLASSES, GROUND, "VV", 9.65e9,
                                       0.354, 2.0, (1.0, 0.0))
    s0, mat, sh, lay, code, h, t, x, y = _maps()
    bad = np.where(mat == 4, 50, code).astype(np.uint8)
    with pytest.raises(EvaluationError):
        measure_vegetation_consistency(s0, mat, sh, lay, bad, h, t, x, y, 0.0, PC, CLASSES, GROUND, "VV", 9.65e9,
                                       0.354, 2.0, (1.0, 0.0))
    with pytest.raises(EvaluationError):
        measure_vegetation_consistency(s0[:10], mat, sh, lay, code, h, t, x, y, 0.0, PC, CLASSES, GROUND, "VV", 9.65e9,
                                       0.354, 2.0, (1.0, 0.0))


@pytest.mark.parametrize("slope_deg", [-10.0, 10.0])
def test_sloped_forest_uses_local_geometry(slope_deg):
    """A plane rising away from the radar (slope > 0, facing it) or towards it (< 0): the prediction from the truth terrain
    equals predict_volume_sigma0 with theta_n = theta_i -+ slope and alpha_r = +-slope, and differs from the flat one."""
    s0, mat, sh, lay, code, h, _t, x, y = _maps()
    a = math.radians(slope_deg)
    xx, yy = np.meshgrid(x, y)
    # the radar is at +y: rising towards -y faces it. The truth map holds the terrain where it images (shifted towards the
    # radar by z cot theta_i), so its gradient along ground range is s / (1 - s cot theta_i), s = tan(slope)
    cot = 1.0 / math.tan(math.radians(45.0))
    g = math.tan(a) / (1.0 - math.tan(a) * cot)
    terr = (-g * yy).astype(np.float32)
    d = PC - np.stack([xx, yy, terr], axis=-1)
    n = np.array([0.0, math.sin(a), math.cos(a)])
    u = d / np.linalg.norm(d, axis=-1)[..., None]
    tn = np.arccos(u @ n)
    ti = np.arccos((PC[2] - 0.0) / np.linalg.norm(PC - np.stack([xx, yy, 0 * xx], axis=-1), axis=-1))
    p, _ = predict_volume_sigma0(np.full(xx.size, 10.0), 0.8 / (10 * math.log10(math.e)), 10 ** -0.7, "VV", tn.ravel(),
                                 np.full(xx.size, abs(a)), np.full(xx.size, a), ti.ravel(), np.full(xx.size, 0.01))
    s0 = np.where(mat == 4, 10 * np.log10(p.reshape(xx.shape)), -20.0).astype(np.float32)
    out = measure_vegetation_consistency(s0, mat, sh, lay, code, h, terr, x, y, 0.0, PC, CLASSES, GROUND, "VV", 9.65e9,
                                         0.354, 2.0, (1.0, 0.0))
    flat = measure_vegetation_consistency(*_maps()[:7], x, y, 0.0, PC, CLASSES, GROUND, "VV", 9.65e9, 0.354, 2.0,
                                          (1.0, 0.0))
    assert abs(out["diff_db"]) < 0.05, out
    assert (out["predicted_mean_db"] - flat["predicted_mean_db"]) * slope_deg > 1.0       # > 1 dB brighter when facing
