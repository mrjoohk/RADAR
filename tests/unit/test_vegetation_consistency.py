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


# ---------------------------------------------------------------- 3-Gate 2026-12-18
def test_class_mismatch_on_any_vegetation_pixel_and_skip_reason():
    """UF-08-42: a vegetation pixel with a non-volume code is a class mismatch even in shadow; no vegetation at all is
    'too few vegetation pixels'."""
    s0, mat, sh, lay, code, h, t, x, y = _maps()
    sh2, code2 = sh.copy(), code.copy()
    rows = np.flatnonzero((mat == 4).any(axis=1))[:5]
    sh2[rows] = 1
    code2[rows] = np.where(mat[rows] == 4, 50, code2[rows])
    with pytest.raises(EvaluationError, match="class mismatch"):
        measure_vegetation_consistency(s0, mat, sh2, lay, code2, h, t, x, y, 0.0, PC, CLASSES, GROUND, "VV", 9.65e9,
                                       0.354, 2.0, (1.0, 0.0))
    with pytest.raises(Skipped, match="too few vegetation pixels"):
        measure_vegetation_consistency(s0, np.ones_like(mat), sh, lay, code, h, t, x, y, 0.0, PC, CLASSES, GROUND, "VV",
                                       9.65e9, 0.354, 2.0, (1.0, 0.0))


def test_range_margin_uses_each_pixels_incidence():
    """UF-08-42: the range erosion is max(h_v cot theta_i) over the pixels, not h_v cot of the median angle: at near
    range (steeper cot) the kept forest is narrower."""
    pc_near = np.array([0.0, 1000.0, 3000.0])                    # theta 17 .. 20 deg: cot 3.3 .. 2.7
    s0, mat, sh, lay, code, h, t, x, y = _maps(h=15.0, ny=800, dy=0.25, half=(60.0, 90.0))
    out = measure_vegetation_consistency(s0, mat, sh, lay, code, h, t, x, y, 0.0, pc_near, CLASSES, GROUND, "VV",
                                         9.65e9, 0.354, 2.0, (1.0, 0.0))
    xx, yy = np.meshgrid(x, y)
    th = np.arccos(pc_near[2] / np.linalg.norm(pc_near - np.stack([xx, yy, 0 * xx], axis=-1), axis=-1))
    veg = mat == 4
    m_pix = float(np.max(15.0 / np.tan(th[veg])))
    m_med = 15.0 / math.tan(float(np.median(th[veg])))
    assert m_pix > m_med + 3.0
    inner = int(((np.abs(xx) < 60 - 4.0 - 1.0) & (np.abs(yy) < 90 - m_pix - 0.708)).sum())
    assert abs(out["n_pixels"] - inner) / inner < 0.05, (out["n_pixels"], inner)


@pytest.mark.parametrize("slope_r_deg, slope_a_deg", [(10.0, 25.0), (-8.0, 20.0)])
def test_azimuth_slope_is_deshifted_too(slope_r_deg, slope_a_deg):
    """UF-08-42 (3-Gate 2026-12-18): with range and azimuth slope, the map gradients are s_r/(1 - s_r cot) and
    s_a/(1 - s_r cot). For a LOS in the range plane cos(theta_n)/cos(alpha) does not depend on the azimuth slope, so it
    reaches sigma0 only through a model ground sigma0(theta_n): a thin canopy over SPM soil."""
    from radarsim.evaluation.volume_eval import _reference_ground
    ground = {"scattering": {"model": "spm", "rms_height_m": 0.003, "corr_length_m": 0.01, "correlation": "exponential"},
              "material": {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}}
    thin = {10: {"kind": "volume", "canopy_height_m": 2.0, "extinction_db_per_m": 0.1, "gamma0_db": -25.0}}
    s0, mat, sh, lay, code, h, _t, x, y = _maps(h=2.0)
    sr, sa = math.tan(math.radians(slope_r_deg)), math.tan(math.radians(slope_a_deg))
    xx, yy = np.meshgrid(x, y)
    den = 1.0 - sr * 1.0                                         # cot(45 deg) = 1
    terr = (-(sr / den) * yy + (sa / den) * xx).astype(np.float32)   # range away from the radar is -y; azimuth +x
    n = np.array([-sa, sr, 1.0]) / math.sqrt(1 + sa * sa + sr * sr)   # true plane z = -sr y + sa x
    d = PC - np.stack([xx, yy, 0 * xx], axis=-1)
    u = d / np.linalg.norm(d, axis=-1)[..., None]
    tn = np.arccos(u @ n).ravel()
    ti = np.arccos(PC[2] / np.linalg.norm(d, axis=-1)).ravel()
    sg = _reference_ground(ground, "VV", tn, 9.65e9)
    p, _ = predict_volume_sigma0(np.full(xx.size, 2.0), 0.1 / (10 * math.log10(math.e)), 10 ** -2.5, "VV", tn,
                                 np.full(xx.size, math.acos(n[2])), np.full(xx.size, math.atan(sr)), ti, sg)
    s0 = np.where(mat == 4, 10 * np.log10(p.reshape(xx.shape)), -20.0).astype(np.float32)
    out = measure_vegetation_consistency(s0, mat, sh, lay, code, h, terr, x, y, 0.0, PC, thin, ground, "VV", 9.65e9,
                                         0.354, 2.0, (1.0, 0.0))
    assert abs(out["diff_db"]) < 0.05, out
