"""UF-05-07 backproject_block, UF-05-08 form_slc guard rails."""
import dataclasses

import numpy as np
import pytest

from radarsim.errors import ImagingError
from radarsim.imaging import form_slc
from radarsim.imaging.bp import backproject_block
from radarsim.imaging.interp import half_taps, interpolate_range
from radarsim.scenarios import geom0_config
from radarsim.signal.geometry import two_way_delay
from radarsim.testing import CPU, run_chain

FC = 9.65e9


def _setup(n_pix=50, K=4, f0=3e6, x_off=0.0):
    rng = np.random.default_rng(0)
    pos = np.column_stack([np.linspace(-1, 1, K) + x_off, np.full(K, 5000.0), np.full(K, 5000.0)])
    vel = np.tile([100.0, 0, 0], (K, 1))
    pix = np.column_stack([rng.uniform(-5, 5, n_pix), rng.uniform(-5, 5, n_pix), np.zeros(n_pix)])
    tau_c, _ = two_way_delay(pos[:1], vel[:1], np.zeros((1, 3)), "stop_and_go")
    t0, fu, n = float(tau_c[0, 0]) - 0.2e-6, 8 * 720e6, 6000
    tau = t0 + np.arange(n) / fu
    lines = np.exp(2j * np.pi * f0 * (tau - t0))[None, :] * (1 + 0.1 * np.arange(K))[:, None]
    return pos, vel, pix, (t0, fu, n), lines


def test_single_pulse_bp_matches_direct_formula():
    pos, vel, pix, ax, lines = _setup(K=1)
    w = np.random.default_rng(1).uniform(0.2, 1.0, (1, pix.shape[0]))
    h = half_taps(1.0, ax[1], 600e6)
    acc = np.zeros(pix.shape[0], np.complex128)
    backproject_block(lines, ax, pos, vel, pix, "stop_and_go", FC, None, w, acc, h)
    tau0, _ = two_way_delay(pos, vel, pix, "stop_and_go")
    ref = w[0] * interpolate_range(lines[0], ax, tau0[0], 1.0, 600e6) * np.exp(2j * np.pi * FC * tau0[0])
    assert np.allclose(acc, ref, rtol=1e-12, atol=0)
    with pytest.raises(ImagingError):
        backproject_block(lines, ax, pos, vel, pix, "stop_and_go", FC, None, w, acc.astype(np.complex64), h)


def test_exact_model_range_doppler_shift():
    pos, vel, pix, ax, lines = _setup(K=1, f0=2e6, x_off=3000.0)  # squinted geometry -> sizeable tau_rate
    kappa = 1e12  # long, slow chirp
    w = np.ones((1, pix.shape[0]))
    h = half_taps(1.0, ax[1], 600e6)
    acc = np.zeros(pix.shape[0], np.complex128)
    backproject_block(lines, ax, pos, vel, pix, "exact", FC, kappa, w, acc, h)
    tau0, rate = two_way_delay(pos, vel, pix, "exact")
    tq = np.angle(acc * np.exp(-2j * np.pi * FC * tau0[0])) / (2 * np.pi * 2e6) + ax[0]
    shift = FC * rate[0] / kappa
    assert np.max(np.abs(shift)) > 1e-9
    wrap = 1 / 2e6
    d = (tq - (tau0[0] + shift) + wrap / 2) % wrap - wrap / 2
    assert np.max(np.abs(d)) < 1e-12
    acc2 = np.zeros(pix.shape[0], np.complex128)
    backproject_block(lines, ax, pos, vel, pix, "exact", FC, None, w, acc2, h)  # fast rc: no coupling shift
    tq2 = np.angle(acc2 * np.exp(-2j * np.pi * FC * tau0[0])) / (2 * np.pi * 2e6) + ax[0]
    d2 = (tq2 - tau0[0] + wrap / 2) % wrap - wrap / 2
    assert np.max(np.abs(d2)) < 1e-12


def test_pulse_order_accumulation_deterministic():
    pos, vel, pix, ax, lines = _setup(K=10)
    w = np.ones((10, pix.shape[0]))
    h = half_taps(1.0, ax[1], 600e6)
    a = np.zeros(pix.shape[0], np.complex128)
    b = np.zeros(pix.shape[0], np.complex128)
    backproject_block(lines, ax, pos, vel, pix, "stop_and_go", FC, None, w, a, h)
    backproject_block(lines, ax, pos, vel, pix, "stop_and_go", FC, None, w, b, h)
    assert a.tobytes() == b.tobytes()
    c = np.zeros(pix.shape[0], np.complex128)
    for k in range(10):
        backproject_block(lines[k:k + 1], ax, pos[k:k + 1], vel[k:k + 1], pix, "stop_and_go", FC, None, w[k:k + 1], c, h)
    assert np.max(np.abs(a - c)) <= 1e-12 * np.max(np.abs(a))


def test_form_slc_rejects_inconsistent_echo():
    ch = run_chain(geom0_config("X", grid_cells=(8, 8), extra={"platform": {"n_pulses": 8}}), "echo")
    e = ch["echo"]
    with pytest.raises(ImagingError):
        form_slc(dataclasses.replace(e, waveform=None), ch["ps"], ch["vc"], CPU)
    with pytest.raises(ImagingError):
        form_slc(dataclasses.replace(e, kind="rc", rc_gain=None), ch["ps"], ch["vc"], CPU)
    with pytest.raises(ImagingError):
        form_slc(dataclasses.replace(e, data=e.data[:4]), ch["ps"], ch["vc"], CPU)
    # receive-window coverage check (grid outside the delays covered by the rc axis)
    with pytest.raises(ImagingError) as ei:
        form_slc(dataclasses.replace(e, t0_s=e.t0_s + 3e-6), ch["ps"], ch["vc"], CPU)
    assert "coverage" in ei.value.detail


def test_form_slc_block_size_invariance():
    ch = run_chain(geom0_config("X", grid_cells=(12, 12), extra={"platform": {"n_pulses": 60}}), "echo")
    a = form_slc(ch["echo"], ch["ps"], ch["vc"], CPU, pulse_block=7).slc
    b = form_slc(ch["echo"], ch["ps"], ch["vc"], CPU, pulse_block=60).slc
    rel = np.linalg.norm(a.astype(complex) - b) / np.linalg.norm(b.astype(complex))
    assert rel <= 1e-6 and a.dtype == np.complex64


def test_form_slc_threads_over_tiles_bit_identical():
    """UF-05-08: CPU BP splits pixel tiles over processing.workers threads; each tile still adds pulses in
    ascending order into its own rows, so 1 and 4 threads give the same bytes."""
    pts = [{"id": f"p{i}", "kind": "point", "position_m": [x, y, 0.0], "sigma_m2": 1.0}
           for i, (x, y) in enumerate([(0.0, 0.0), (-3.0, 1.5), (4.0, -2.0)])]
    imgs = []
    for w in (1, 4):
        cfg = geom0_config("X", grid_cells=(40, 40), targets=pts, noise=True, seed=3,
                           extra={"platform": {"n_pulses": 96},
                                  "processing": {"workers": w, "tile_pixels": 1024, "pulse_block": 32}})
        ch = run_chain(cfg, "echo")
        imgs.append(form_slc(ch["echo"], ch["ps"], ch["vc"], CPU))
    ny, nx = imgs[0].slc.shape
    assert ny * nx > 4 * 1024  # several tiles
    assert imgs[0].slc.tobytes() == imgs[1].slc.tobytes()


def test_form_slc_uses_worker_threads(monkeypatch):
    """UF-05-08: with processing.workers > 1 the CPU tile loop runs on a thread pool of that size."""
    import concurrent.futures as cf
    import sys
    F = sys.modules["radarsim.imaging.form_slc"]  # the package attribute of that name is the function
    seen = []
    real = cf.ThreadPoolExecutor

    class Spy(real):
        def __init__(self, max_workers=None, *a, **k):
            seen.append(max_workers)
            super().__init__(max_workers, *a, **k)
    monkeypatch.setattr(F, "ThreadPoolExecutor", Spy, raising=False)
    cfg = geom0_config("X", grid_cells=(24, 24), extra={"platform": {"n_pulses": 64},
                                                        "processing": {"workers": 3, "tile_pixels": 1024}})
    ch = run_chain(cfg, "echo")
    form_slc(ch["echo"], ch["ps"], ch["vc"], CPU)
    assert seen == [3]


def test_form_slc_full_aperture_bytes_unchanged_with_subapertures():
    """UF-05-08 P1-3: sub-apertures ride along in the same pulse-block/tile loop and leave slc bytes unchanged."""
    pts = [{"id": f"p{i}", "kind": "point", "position_m": [x, y, 0.0], "sigma_m2": 1.0}
           for i, (x, y) in enumerate([(0.0, 0.0), (-3.0, 1.5), (4.0, -2.0)])]
    base = {"platform": {"n_pulses": 96}, "processing": {"workers": 4, "tile_pixels": 1024, "pulse_block": 32}}
    with_sub = {"platform": {"n_pulses": 96},
                "processing": {"workers": 4, "tile_pixels": 1024, "pulse_block": 32,
                               "subaperture": [{"center_deg": 0.0, "width_deg": 0.1}]}}
    out = []
    for extra in (base, with_sub):
        ch = run_chain(geom0_config("X", grid_cells=(40, 20), targets=pts, noise=True, seed=3, az_window="hamming",
                                    extra=extra), "echo")
        out.append(form_slc(ch["echo"], ch["ps"], ch["vc"], CPU))
    assert out[0].slc.tobytes() == out[1].slc.tobytes()
    assert out[0].slc_subaperture is None and out[1].slc_subaperture.shape == (1,) + out[1].slc.shape


# ---------------------------------------------------------------- P2-1 (2026-12-18): beam-centre aperture
def _crab_chain():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p21_support import flight_config, level_plan
    cfg = flight_config(level_plan(wind={"speed_mps": 5.234, "from_deg": 0.0}), af=0.5, half=4.0)
    return run_chain(cfg, "echo")


def test_tile_uses_per_pixel_beam_centre():
    """Given a 3 deg crab (beam squinted +2.1 deg, processed aperture 0.4 deg), When imaged with the beam-centre
    windows, Then the peak is more than 10 dB above the same raw imaged with windows centred on psi = 0, and the
    per-tile psi_c equals the whole-grid psi_c (tile independent)."""
    from radarsim.attitude import find_beam_centre
    from radarsim.imaging.form_slc import beam_centre_tiles, pulse_along_axes
    ch = _crab_chain()
    ps, vc = ch["ps"], ch["vc"]
    a = np.abs(form_slc(ch["echo"], ps, vc, CPU).slc).max()
    b = np.abs(form_slc(ch["echo"], dataclasses.replace(ps, aperture_ref=None), vc, CPU).slc).max()
    assert a > 10 ** (10.0 / 20) * b       # > 10 dB; also holds without a divide when b is 0
    pix = np.column_stack([np.linspace(-5, 5, 40), np.linspace(-3, 3, 40), np.zeros(40)])
    whole = beam_centre_tiles(ps, [pix], vc.derived.processed_aperture_rad, None)[0]
    split = np.concatenate(beam_centre_tiles(ps, [pix[:13], pix[13:]], vc.derived.processed_aperture_rad, None))
    assert np.array_equal(whole, split)
    _u, bc = find_beam_centre(ps.pos_m, ps.vel_mps, pulse_along_axes(ps), pix, u_ref=ps.aperture_ref)
    assert np.array_equal(whole, bc.squint_rad)


def test_aperture_truncated_warning_detail():
    """Given the crab pulses cut to their first half, When the beam-centre windows are formed, Then one
    APERTURE_TRUNCATED warning carries the uncovered pixel fraction in (0, 1] and the minimum covered fraction in
    [0, 1); the full pulse set gives no warning."""
    import re
    from radarsim.errors import RunLog
    from radarsim.imaging.form_slc import beam_centre_tiles
    ch = _crab_chain()
    ps, vc = ch["ps"], ch["vc"]
    pix = np.column_stack([np.linspace(-3, 3, 20), np.zeros(20), np.zeros(20)])
    log = RunLog()
    beam_centre_tiles(ps, [pix], vc.derived.processed_aperture_rad, log)
    assert not log.has("APERTURE_TRUNCATED")
    h = ps.n_pulses // 2
    cut = dataclasses.replace(ps, t_s=ps.t_s[:h], pos_m=ps.pos_m[:h], vel_mps=ps.vel_mps[:h],
                              attitude_rad=ps.attitude_rad[:h], antenna_axes=ps.antenna_axes[:h])
    beam_centre_tiles(cut, [pix], vc.derived.processed_aperture_rad, log)
    msgs = [d for c, d in log.entries if c == "APERTURE_TRUNCATED"]
    assert len(msgs) == 1
    u, m = (float(x) for x in re.findall(r"[-+]?\d*\.\d+", msgs[0])[:2])
    assert 0.0 < u <= 1.0 and 0.0 <= m < 1.0


# ------------------------------------------------------------------ P2-2 (2026-12-21, UF-05-07, UF-05-08)
def _atm_cfg(comp):
    cfg = geom0_config("X", grid_cells=(16, 16))
    cfg["frame"] = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
    cfg["scene"]["atmosphere"] = {"refractivity": {}}
    cfg["processing"]["atmosphere_compensation"] = comp
    return cfg


def _peak(slc):
    a = np.abs(slc)
    return np.unravel_index(np.argmax(a), a.shape), float(a.max())


def test_compensated_bp_refocuses_atmospheric_delay():
    """Given raw with a 1.6 m one-way excess path, When imaged with compensation, Then the peak is at the vacuum
    pixel with the vacuum peak value (1e-3); without compensation it is about 13 range pixels away."""
    vac = geom0_config("X", grid_cells=(16, 16))
    vac["frame"] = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
    vac["grid"]["origin_m"][1] -= 3.0                       # room for the uncompensated image (about 2.3 m)
    vac["grid"]["size"][1] += int(round(6.0 / vac["grid"]["spacing_m"][1]))
    c_on, c_off = _atm_cfg(True), _atm_cfg(False)
    for c in (c_on, c_off):
        c["grid"] = dict(vac["grid"])
    p0, v0 = _peak(run_chain(vac, "slc")["slc"].slc)
    p1, v1 = _peak(run_chain(c_on, "slc")["slc"].slc)
    p2, _v2 = _peak(run_chain(c_off, "slc")["slc"].slc)
    assert p1 == p0 and v1 == pytest.approx(v0, rel=1e-3)
    assert 11 <= p0[0] - p2[0] <= 15 and p2[1] == p0[1]


def test_form_slc_records_atmosphere_compensation_flag():
    assert run_chain(_atm_cfg(True), "slc")["slc"].atmosphere_compensated is True
    assert run_chain(_atm_cfg(False), "slc")["slc"].atmosphere_compensated is False
    assert run_chain(geom0_config("X", grid_cells=(8, 8)), "slc")["slc"].atmosphere_compensated is None
