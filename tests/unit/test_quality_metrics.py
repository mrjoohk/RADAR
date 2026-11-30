"""UF-08-01, UF-08-05 .. UF-08-11 (REQ-012 metric conventions)."""
import math

import numpy as np
import pytest

from radarsim.config import validate_config
from radarsim.errors import EvaluationError
from radarsim.evaluation import (Skipped, compare_to_reference, distributed_stats, extract_point_chip, measure_nesz,
                                 measure_peak_offset, measure_psf_cuts, point_rcs_integral, subpixel_peak,
                                 theoretical_psf, window_psf_metrics)
from radarsim.scenarios import geom0_config

C = 299_792_458.0


def sinc_image(nx=129, ny=129, res=(1.0, 1.0), spacing=(0.5, 0.5), shift=(0.0, 0.0)):
    x = (np.arange(nx) - nx // 2) * spacing[0]
    y = (np.arange(ny) - ny // 2) * spacing[1]
    img = np.outer(np.sinc((y - shift[1]) / res[1]), np.sinc((x - shift[0]) / res[0])).astype(np.complex64)
    return img, x, y


def test_theory_uniform_matches_closed_form():
    m = window_psf_metrics("uniform")
    assert m["irw_units"] == pytest.approx(0.8859, abs=0.001)
    assert m["pslr_db"] == pytest.approx(-13.26, abs=0.02) and m["islr_db"] == pytest.approx(-9.97, abs=0.02)
    vc = validate_config(geom0_config("X"))
    th = theoretical_psf(vc, {"kind": "uniform"}, {"kind": "uniform"}, math.radians(45), antenna_taper=False)
    assert th["range"]["irw_m"] == pytest.approx(0.8859 * C / (2 * 600e6) / math.sin(math.radians(45)), rel=1e-3)
    with pytest.raises(EvaluationError):
        theoretical_psf(vc, {"kind": "uniform"}, {"kind": "uniform"}, 0.0)


def test_theory_hamming_taylor_literature_values():
    h = window_psf_metrics("hamming")
    assert h["irw_units"] == pytest.approx(1.30, abs=0.01) and h["pslr_db"] == pytest.approx(-42.7, abs=0.1)
    t = window_psf_metrics("taylor", 5, -35.0)
    assert t["irw_units"] == pytest.approx(1.19, abs=0.01) and t["pslr_db"] == pytest.approx(-35.0, abs=0.3)


def test_chip_extraction_centered_on_peak():
    img, x, y = sinc_image()
    chip, (cx, cy), raw, off = extract_point_chip(img, x, y, [0.3, -0.2, 0.0], (1.0, 1.0), 8)
    assert raw.shape == (65, 65) and chip.shape == (520, 520)
    assert off == (32, 32) and abs(raw[32, 32]) == np.abs(raw).max()
    assert cx[0] == x[32] and cy[0] == y[32] and cx[1] - cx[0] == pytest.approx(0.5 / 8)
    with pytest.raises(EvaluationError):
        extract_point_chip(img, x, y, [0.0, 0.0, 0.0], (1.0, 1.0), 4)


def test_chip_out_of_grid_raises():
    img, x, y = sinc_image()
    with pytest.raises(EvaluationError) as ei:
        extract_point_chip(img, x, y, [30.0, 0.0, 0.0], (1.0, 1.0), 8, "edge")
    assert ei.value.metric == "psf"
    with pytest.raises(EvaluationError):
        extract_point_chip(np.zeros_like(img), x, y, [0.0, 0.0, 0.0], (1.0, 1.0), 8)
    with pytest.raises(Skipped) as sk:
        extract_point_chip(img, x, y, [0.0, 0.0, 0.0], (0.8, 0.8), 8)
    assert sk.value.reason == "grid undersampled"


def test_psf_cuts_on_analytic_sinc_chip():
    img, x, y = sinc_image()
    chip, axes, raw, off = extract_point_chip(img, x, y, [0, 0, 0], (1.0, 1.0), 8)
    pr, pc, _, _ = subpixel_peak(chip)
    m = measure_psf_cuts(raw, (pr / 8, pc / 8), ((0.0, 1.0), (1.0, 0.0)), (0.5, 0.5), (16.0, 16.0))
    for ax in ("range", "azimuth"):
        assert m[ax]["irw_m"] == pytest.approx(0.886, rel=0.01)
        assert m[ax]["pslr_db"] == pytest.approx(-13.26, abs=0.1)
        assert m[ax]["islr_db"] == pytest.approx(-9.97, abs=0.1)


def test_psf_cuts_skip_without_sidelobes():
    x = np.arange(-8, 9) * 0.5
    g = np.exp(-np.add.outer(x ** 2, x ** 2) / 2.0).astype(np.complex128)
    m = measure_psf_cuts(g, (8.0, 8.0), ((0.0, 1.0), (1.0, 0.0)), (0.5, 0.5), (4.0, 4.0))
    assert m["range"]["skipped"] == "no sidelobe in chip" and "pslr_db" not in m["range"]
    wide = np.exp(-np.add.outer(x ** 2, x ** 2) / 200.0).astype(np.complex128)
    with pytest.raises(EvaluationError) as ei:
        measure_psf_cuts(wide, (8.0, 8.0), ((0.0, 1.0), (1.0, 0.0)), (0.5, 0.5), (4.0, 4.0))
    assert "mainlobe exceeds chip" in ei.value.detail


def test_peak_offset_known_shift():
    img, x, y = sinc_image(shift=(0.15, -0.1))  # 0.3 px in x, -0.2 px in y at 0.5 m spacing
    chip, axes, raw, off = extract_point_chip(img, x, y, [0, 0, 0], (1.0, 1.0), 8)
    r, a = measure_peak_offset(chip, axes, [0.0, 0.0, 0.0], (0.5, 0.5), ((0.0, 1.0), (1.0, 0.0)))
    assert r == pytest.approx(-0.2, abs=0.01) and a == pytest.approx(0.3, abs=0.01)


def test_peak_offset_zero_for_centered_chip():
    img, x, y = sinc_image()
    chip, axes, raw, off = extract_point_chip(img, x, y, [0, 0, 0], (1.0, 1.0), 8)
    r, a = measure_peak_offset(chip, axes, [0.0, 0.0, 0.0], (0.5, 0.5), ((0.0, 1.0), (1.0, 0.0)))
    assert abs(r) <= 1e-3 and abs(a) <= 1e-3
    with pytest.raises(Skipped):
        measure_peak_offset(chip, axes, [0, 0, 0], (0.5, 0.5), ((0.0, 1.0), (1.0, 0.0)), height_mismatch=True)
    edge = np.zeros((5, 5))
    edge[0, 2] = 1
    with pytest.raises(EvaluationError) as ei:
        subpixel_peak(edge)
    assert "chip edge" in ei.value.detail


def test_point_rcs_integral_on_synthetic_chip():
    img, x, y = sinc_image(spacing=(0.5, 0.5))
    sigma = 10.0
    kg = 1.0 * 1.0  # ∫ sinc² dA for unit resolution
    s0 = sigma * np.abs(img.astype(complex)) ** 2 / kg
    val = point_rcs_integral(s0[32:97, 32:97], 0.0, 0.25)
    assert val == pytest.approx(10.0, abs=0.1)  # ±16 cells keeps all but ~1.3 % per axis of the energy


def test_point_rcs_background_subtraction():
    chip = np.full((10, 10), 0.01)
    chip[5, 5] += 2.0
    assert point_rcs_integral(chip, 0.01, 1.0) == pytest.approx(10 * math.log10(2.0))
    with pytest.raises(EvaluationError) as ei:
        point_rcs_integral(np.full((4, 4), 0.01), 0.02, 1.0)
    assert ei.value.metric == "point_rcs"


def test_distributed_stats_on_exponential_samples():
    rng = np.random.default_rng(9)
    s0 = rng.exponential(0.1, (130, 130))
    x = np.arange(130) * 1.0
    y = np.arange(130) * 1.0
    st = distributed_stats(s0, x, y, [[0, 0], [129, 0], [129, 129], [0, 129]], (0.5, 0.5), spacing_m=(1.0, 1.0))
    assert st["n_cells"] >= 10_000
    assert st["mean_db"] == pytest.approx(-10.0, abs=0.1) and st["enl"] == pytest.approx(1.0, abs=0.05)
    assert st["ks_p"] >= 0.05


def test_distributed_stats_insufficient_cells():
    s0 = np.random.default_rng(1).exponential(0.1, (30, 30))
    x = y = np.arange(30.0)
    with pytest.raises(EvaluationError) as ei:  # 2 IRW spacing -> < 1000 independent cells
        distributed_stats(s0, x, y, [[0, 0], [29, 0], [29, 29], [0, 29]], (0.5, 0.5))
    assert "insufficient independent cells" in ei.value.detail


def test_nesz_absent_when_noise_disabled():
    v, reason = measure_nesz(np.ones((200, 200)), np.ones((200, 200), bool), False)
    assert v is None and reason == "noise disabled"


def test_nesz_mean_of_noise_region():
    rng = np.random.default_rng(3)
    s0 = rng.exponential(1e-3, (120, 120))
    mask = np.ones(s0.shape, bool)
    v, reason = measure_nesz(s0, mask, True)
    assert reason is None and v == pytest.approx(10 * math.log10(s0.mean()))
    assert measure_nesz(s0, mask[:50], True)[0] is None if False else measure_nesz(s0[:50, :50], mask[:50, :50], True)[1] \
        == "insufficient noise-only pixels"
    s0[3, 3] = 1e-20
    with pytest.raises(EvaluationError):
        measure_nesz(s0, mask, True)


def test_error_energy_known_perturbation():
    rng = np.random.default_rng(0)
    ref = rng.standard_normal((32, 32)) + 1j * rng.standard_normal((32, 32))
    slc = (ref * (1 + 1e-3)).astype(np.complex64)
    c = compare_to_reference(slc, ref, [(3, 4)])
    assert c["error_energy_db"] == pytest.approx(-60.0, abs=0.05)
    assert c["peak_loss_db"][0] == pytest.approx(20 * math.log10(1.001), abs=1e-4)
    assert compare_to_reference(slc, ref, [])["peak_loss_db"] == []


def test_compare_rejects_empty_reference():
    with pytest.raises(EvaluationError) as ei:
        compare_to_reference(np.ones((4, 4)), np.zeros((4, 4)), [])
    assert "empty reference" in ei.value.detail
    with pytest.raises(EvaluationError):
        compare_to_reference(np.ones((4, 4)), np.ones((4, 5)), [])
