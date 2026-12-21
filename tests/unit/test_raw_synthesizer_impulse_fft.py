"""UF-04-15 synthesize_raw_impulse_fft (default RawSynthesizer)."""
import dataclasses
import importlib.util

import numpy as np
import pytest

from radarsim.config import validate_config
from radarsim.errors import ConfigError, SignalError
from radarsim.scenarios import geom0_config
from radarsim.testing import err_db, synthesis_setup, synthesize_with


def _inband_err(a, b, wf, n_fast, B):
    from radarsim.imaging.compression import compress_range, make_range_window
    from radarsim.signal.fast import mf_fft_length
    from radarsim.types import WindowSpec
    n_fft = mf_fft_length(n_fast, wf.n_rep)
    S = wf.spectrum(n_fft)
    W, *_ = make_range_window(WindowSpec("uniform"), B, wf.f_s_hz, n_fft)
    ra, _, _ = compress_range(a, S, wf.n_rep, W, 0.0, wf.f_s_hz)
    rb, _, _ = compress_range(b, S, wf.n_rep, W, 0.0, wf.f_s_hz)
    return err_db(ra, rb)


def test_single_scatterer_error_vs_bandlimited_direct_below_minus60db():
    for band in "LCX":
        vc, ps, sc, wf, ta, src = synthesis_setup(geom0_config(band, extra={"platform": {"n_pulses": 3}}))
        imp = synthesize_with("impulse_fft", {}, vc, ps, sc, wf, ta, src)
        ref = synthesize_with("direct", {"os_factor": 16}, vc, ps, sc, wf, ta, src)
        assert err_db(imp, ref) <= -60.0, band
        assert _inband_err(imp, ref, wf, ta.n_fast, vc["radar.bandwidth_hz"]) <= -70.0, band


def test_builtin_and_finufft_engines_agree():
    if importlib.util.find_spec("finufft") is None:
        pytest.skip("finufft not installed (optional engine; installation needs approval)")
    vc, ps, sc, wf, ta, src = synthesis_setup(geom0_config("C", extra={"platform": {"n_pulses": 3}}))
    a = synthesize_with("impulse_fft", {"engine": "builtin"}, vc, ps, sc, wf, ta, src)
    b = synthesize_with("impulse_fft", {"engine": "finufft", "nufft_tol": 1e-12}, vc, ps, sc, wf, ta, src)
    assert err_db(a, b) <= -100.0


class _Spread:
    """Imposes a spread of tau_rate over the pairs (squinted / sidelobe scatterers)."""

    def __init__(self, src, v_max):
        self.src, self.v_max = src, v_max
        self.n_outside_window = self.n_gated_pairs = 0

    def iter_blocks(self, *a, **k):
        for pc in self.src.iter_blocks():
            r = -2.0 * np.linspace(-self.v_max, self.v_max, pc.m) / 299_792_458.0
            yield dataclasses.replace(pc, tau_rate=r)


def test_doppler_binning_bounds_phase_error():
    rng = np.random.default_rng(4)
    tg = [{"id": f"s{i}", "kind": "point", "position_m": [float(rng.uniform(-3, 3)), float(rng.uniform(-3, 3)), 0.0],
           "sigma_m2": 1.0} for i in range(80)]
    cfg = geom0_config("X", targets=tg, pulse_width_s=4e-6, extra={"platform": {"n_pulses": 2}})
    vc, ps, sc, wf, ta, src = synthesis_setup(cfg)
    fake = _Spread(src, 120.0)  # f_d spread ±7.7 kHz over the pairs of each pulse
    from radarsim.signal import resolve_raw_synthesizer
    from radarsim.signal.echo import radar_params, receiver_filter_spec
    from radarsim.signal.request import SynthesisRequest
    from radarsim.testing import CPU
    synth, p = resolve_raw_synthesizer("impulse_fft", {}, CPU)
    out = np.zeros((ps.n_pulses, ta.n_fast), np.complex64)
    rep = synth.synthesize(SynthesisRequest(ps, sc, wf, ta, radar_params(vc), receiver_filter_spec(vc), None, p, CPU,
                                            fake), out)
    bin_w = 2 * p["max_intrapulse_phase_rad"] / (np.pi * vc["radar.pulse_width_s"])
    # each pulse carries half of the ±7.7 kHz spread (7.7 kHz) -> at least 7.7e3 / bin_w bins
    assert rep.diagnostics["doppler_bins"] >= int(2 * 120.0 / 0.031066 / bin_w)
    ref = synthesize_with("direct", {}, vc, ps, sc, wf, ta, fake)
    assert err_db(out, ref) <= -60.0
    with pytest.raises(SignalError) as ei:
        synthesize_with("impulse_fft", {"max_intrapulse_phase_rad": 1e-5}, vc, ps, sc, wf, ta, fake)
    assert "too many doppler bins" in ei.value.detail


def test_params_out_of_range_rejected():
    for params, key in [({"taps": 200}, "synthesis.params.taps"), ({"oversample": 1}, "synthesis.params.oversample"),
                        ({"nufft_tol": 1e-3}, "synthesis.params.nufft_tol")]:
        with pytest.raises(ConfigError) as ei:
            validate_config(geom0_config("X", extra={"synthesis": {"params": params}}))
        assert (ei.value.key, ei.value.violated_rule) == (key, "out_of_range")


@pytest.mark.gpu
def test_gpu_path_matches_cpu_with_gate_aspect_and_doppler_bins():
    """GPU (CuPy, float64) path: same raw as the CPU path to complex64 rounding, same counters and bin count."""
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: GPU path not exercised (not counted as a pass)")
    import cupy
    from radarsim.signal import resolve_raw_synthesizer
    from radarsim.signal.conformance import wide_azimuth_scene
    from radarsim.signal.contributions import make_pulse_contributions
    from radarsim.signal.echo import radar_params, receiver_filter_spec, waveform_from_config
    from radarsim.signal.request import SynthesisRequest
    from radarsim.testing import CPU
    from radarsim.types import BackendHandle, Scatterers, TimeAxis
    gpu = BackendHandle("gpu", cupy)

    def both(vc, ps, sc, gate):
        d = vc.derived
        ta = TimeAxis(d.t_win_s, vc["radar.f_s_hz"], d.n_fast)
        wf, rp, rf = waveform_from_config(vc), radar_params(vc), receiver_filter_spec(vc)
        res = []
        for be in (CPU, gpu):
            src = make_pulse_contributions(ps, sc, rp, ta, vc["radar.pulse_width_s"], gate)
            synth, p = resolve_raw_synthesizer("impulse_fft", {}, be)
            out = np.zeros((ps.n_pulses, ta.n_fast), np.complex64)
            res.append((out, synth.synthesize(SynthesisRequest(ps, sc, wf, ta, rp, rf, gate, p, be, src), out)))
        (a, ra), (b, rb) = res
        assert rb.diagnostics["backend"] == "gpu" and ra.diagnostics["backend"] == "cpu"
        assert np.linalg.norm(b.astype(complex) - a) / np.linalg.norm(a) <= 1e-6
        assert (ra.n_outside_window, ra.n_gated_pairs) == (rb.n_outside_window, rb.n_gated_pairs)
        assert ra.diagnostics["doppler_bins"] == rb.diagnostics["doppler_bins"]
        return ra

    # several Doppler bins and the envelope term (wide azimuth, 4 us pulse)
    w = wide_azimuth_scene(np.random.default_rng(3))
    assert both(w.validated_config, w.platform_state, w.scatterers, None).diagnostics["doppler_bins"] >= 2
    # gate, half-space aspect pattern and a scatterer outside the receive window
    rng = np.random.default_rng(31)
    tg = [{"id": f"s{i}", "kind": "point", "position_m": [float(rng.uniform(-60, 60)), float(rng.uniform(-20, 20)), 0.0],
           "sigma_m2": 1.0, **({"pattern": "wall"} if i % 3 == 0 else {})} for i in range(60)]
    cfg = geom0_config("X", targets=tg, extra={"platform": {"n_pulses": 40},
                       "scene": {"patterns": [{"name": "wall", "kind": "halfspace", "normal": [0.0, -1.0, 0.0]}]}})
    vc, ps, sc, *_ = synthesis_setup(cfg)
    # + one scatterer outside the receive window and one 300 m along-track (outside the beam at -20 dB)
    far = Scatterers(np.vstack([sc.pos_m, [[0.0, -1000.0, 0.0], [300.0, 0.0, 0.0]]]), np.append(sc.sigma_m2, [1.0, 1.0]),
                     np.append(sc.phase0_rad, [0.0, 0.0]), np.append(sc.pattern_id, [-1, -1]).astype(np.int32),
                     sc.patterns)
    assert np.any(far.pattern_id >= 0)
    r = both(vc, ps, far, -20.0)
    assert r.n_outside_window >= 40 and r.n_gated_pairs > 0


@pytest.mark.gpu
def test_gpu_raw_bit_identical_over_five_runs():
    """REQ-023: integer fixed-point spreading makes GPU raw independent of atomic order (dense, wide-azimuth scene)."""
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: GPU path not exercised (not counted as a pass)")
    import hashlib
    import cupy
    from radarsim.signal import resolve_raw_synthesizer
    from radarsim.signal.contributions import make_pulse_contributions
    from radarsim.signal.echo import radar_params, receiver_filter_spec, waveform_from_config
    from radarsim.signal.request import SynthesisRequest
    from radarsim.types import BackendHandle, Scatterers, TimeAxis
    gpu = BackendHandle("gpu", cupy)
    corners = [{"id": f"c{i}", "kind": "point", "position_m": [sx * 1000.0, sy * 40.0, 0.0], "sigma_m2": 1.0}
               for i, (sx, sy) in enumerate([(-1, -1), (-1, 1), (1, -1), (1, 1)])]
    vc, ps, _, wf, ta, _ = synthesis_setup(geom0_config("X", targets=corners, grid_cells=(20, 20), pulse_width_s=4e-6,
                                                        extra={"platform": {"n_pulses": 64}}))
    rng = np.random.default_rng(11)
    N = 20000  # many pairs per grid cell -> atomic-order effects would show (they did with float64 atomics)
    sc = Scatterers(np.column_stack([rng.uniform(-1000, 1000, N), rng.uniform(-40, 40, N), np.zeros(N)]),
                    rng.exponential(1.0, N), rng.uniform(0, 2 * np.pi, N), np.full(N, -1, np.int32))
    hashes = set()
    for _ in range(5):
        src = make_pulse_contributions(ps, sc, radar_params(vc), ta, vc["radar.pulse_width_s"], None)
        synth, p = resolve_raw_synthesizer("impulse_fft", {}, gpu)
        out = np.zeros((ps.n_pulses, ta.n_fast), np.complex64)
        rep = synth.synthesize(SynthesisRequest(ps, sc, wf, ta, radar_params(vc), receiver_filter_spec(vc), None, p,
                                                gpu, src), out)
        assert rep.diagnostics["backend"] == "gpu" and rep.diagnostics["doppler_bins"] >= 2
        hashes.add(hashlib.sha256(out.tobytes()).hexdigest())
    assert len(hashes) == 1


# ---------------------------------------------------------------- P1-2 (2026-12-07)
def _pol_raw(channel, backend_kind, noise=False):
    import cupy
    from radarsim.signal import resolve_raw_synthesizer
    from radarsim.signal.echo import radar_params, receiver_filter_spec
    from radarsim.signal.request import SynthesisRequest
    from radarsim.testing import CPU
    from radarsim.types import BackendHandle
    be = CPU if backend_kind == "cpu" else BackendHandle("gpu", cupy)
    d = 0.35                                       # tilted Oh face (cross-pol and basis rotation present)
    c, s = np.cos(d), np.sin(d)
    poly = [[-3.0, -3 * c, 3 * s], [3.0, -3 * c, 3 * s], [3.0, 3 * c, -3 * s], [-3.0, 3 * c, -3 * s]]
    t = [{"id": "f", "kind": "surface", "polygon_m": poly, "scattering": {"model": "oh", "rms_height_m": 5e-3,
                                                                          "rho_hhvv": [0.4, 0.2]},
          "material": {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}},
         {"id": "d", "kind": "canonical", "shape": "dihedral", "position_m": [0.0, 8.0, 0.0], "dims_m": [1.0, 1.0],
          "orientation_deg": 10.0}]
    cfg = geom0_config("X", targets=t, extra={"platform": {"n_pulses": 32}, "radar": {"polarization": channel}})
    vc, ps, sc, wf, ta, src = synthesis_setup(cfg)
    synth, p = resolve_raw_synthesizer("impulse_fft", {}, be)
    out = np.zeros((ps.n_pulses, ta.n_fast), np.complex64)
    rep = synth.synthesize(SynthesisRequest(ps, sc, wf, ta, radar_params(vc), receiver_filter_spec(vc), None, p, be,
                                            src), out)
    assert rep.diagnostics["backend"] == backend_kind
    return out


@pytest.mark.gpu
def test_gpu_channel_pattern_matches_cpu_per_channel():
    """REQ-023 per channel: the device ChannelPattern (same UF-03-13 ~ 17 formula on cupy) matches the CPU path."""
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: GPU path not exercised (not counted as a pass)")
    for ch in ("HH", "HV", "VV"):
        a = _pol_raw(ch, "cpu")
        b = _pol_raw(ch, "gpu")
        assert np.linalg.norm(a) > 0
        assert np.linalg.norm(b.astype(complex) - a) / np.linalg.norm(a) <= 1e-6, ch
    import hashlib
    runs = {hashlib.sha256(_pol_raw("VV", "gpu").tobytes()).hexdigest() for _ in range(5)}
    assert len(runs) == 1


@pytest.mark.gpu
def test_gpu_hv_vh_raw_bit_identical():
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: GPU path not exercised (not counted as a pass)")
    assert np.array_equal(_pol_raw("HV", "gpu"), _pol_raw("VH", "gpu"))
    assert np.array_equal(_pol_raw("HV", "cpu"), _pol_raw("VH", "cpu"))


def test_gpu_illumination_matches_cpu():
    """P1-1 (UF-04-15): shadow bits and block-gated equivalent scatterers give the same raw on the GPU and the CPU."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p11_support import gpu_or_skip
    from radarsim.scenarios import box_building, ground0, mesh_config, rough_sigma0, rough_spm
    from radarsim.testing import run_chain
    gpu_or_skip()
    cfg = mesh_config([ground0((12.0, 24.0)), box_building("b", (0.0, 0.0), (6.0, 4.0), 4.0, rough_spm({"name": "concrete"}),
                                                           rough_sigma0(-15.0), rough_sigma0(-20.0))],
                      {"max_order": 2, "ray_spacing_lambda": 2.0}, polarization="HH", grid_cells=(60, 10))
    a = np.asarray(run_chain(cfg, "echo")["echo"].data)
    b = np.asarray(run_chain(cfg, "echo", backend="gpu")["echo"].data)
    c = np.asarray(run_chain(cfg, "echo", backend="gpu")["echo"].data)
    assert np.linalg.norm(a - b) / np.linalg.norm(a) <= 1e-6
    assert np.array_equal(b, c)


# ---------------------------------------------------------------- P1-5 (2026-12-17)
@pytest.mark.gpu
def test_gpu_volume_and_bragg_rows_match_cpu(tmp_path):
    """UF-04-15 P1-5: canopy attenuation, VolumePattern and the bragg ChannelPattern on the device match the CPU
    (slc <= 1e-4) and repeat bit-identically."""
    from radarsim.runner import probe_gpu, run_scenario
    if not probe_gpu():
        pytest.skip("no GPU")
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p15_support import look_config, square, volume_target
    sea = {"id": "sea", "kind": "surface", "polygon_m": square(8.0), "density": 10,
           "scattering": {"model": "bragg_wind", "u10_m_s": 10.0, "wind_dir_deg": 20.0},
           "material": {"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}}}
    forest = volume_target(vertices=[[10.0, -8.0], [26.0, -8.0], [26.0, 8.0], [10.0, 8.0]], h_v=4.0,
                           ground={"surface": "rough", "sigma0_db": -15.0, "density": 10})
    for ch in ("HV", "VV"):
        slc = []
        for i, be in enumerate(("cpu", "gpu", "gpu")):
            cfg = look_config(45.0, [sea, forest], 26.0, pol=ch, backend=be, products=("slc",))
            r = run_scenario(cfg, output_dir=tmp_path / f"{ch}{i}", options={"backend": be, "gpu_fallback": "forbid"})
            assert r.backend_used == be
            slc.append(np.load(r.bundle.output_dir / "slc.npy"))
        assert np.linalg.norm(slc[1] - slc[0]) / np.linalg.norm(slc[0]) <= 1e-4
        assert np.array_equal(slc[1], slc[2])


@pytest.mark.gpu
def test_gpu_uses_pulse_antenna_axes():
    """P2-1 (UF-04-15): Given the crab scene with body_fixed pulse axes, When raw is synthesised on the GPU and the
    CPU, Then ||raw_gpu - raw_cpu|| / ||raw_cpu|| <= 1e-4 and two GPU runs are bit identical."""
    import sys
    from pathlib import Path
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: GPU synthesis not exercised (not counted as a pass)")
    import cupy
    from radarsim.signal import synthesize_echo
    from radarsim.testing import CPU, run_chain
    from radarsim.types import BackendHandle
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p21_support import flight_config, level_plan
    ch = run_chain(flight_config(level_plan(wind={"speed_mps": 5.234, "from_deg": 0.0}), af=0.5, half=4.0), "scene")
    gpu = BackendHandle("gpu", cupy)
    from radarsim.runner import make_rng_streams
    out = []
    for be in (CPU, gpu, gpu):
        e = synthesize_echo(ch["vc"], ch["ps"], ch["sc"], make_rng_streams(1)[1], be)
        out.append(np.asarray(e.data).astype(np.complex128))
    assert np.linalg.norm(out[1] - out[0]) / np.linalg.norm(out[0]) <= 1e-4
    assert out[1].tobytes() == out[2].tobytes()


def test_gpu_atmosphere_delay_and_attenuation_match_cpu():
    """P2-2 (UF-04-15 GPU): Given ATM1 HV (gases + rain) and ATM0 (refractivity + gases), When raw is synthesised
    on the GPU and the CPU, Then ||raw_gpu - raw_cpu|| / ||raw_cpu|| <= 1e-4 and two GPU runs are bit identical."""
    import sys
    from pathlib import Path
    from radarsim.runner import make_rng_streams, probe_gpu
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: GPU synthesis not exercised (not counted as a pass)")
    import cupy
    from radarsim.signal import synthesize_echo
    from radarsim.testing import CPU, run_chain
    from radarsim.types import BackendHandle
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import p22_support as s
    gpu = BackendHandle("gpu", cupy)
    for cfg in (s.atm1_config("HV"), s.atm0_config(False)):
        ch = run_chain(cfg, "scene")
        out = []
        for be in (CPU, gpu, gpu):
            e = synthesize_echo(ch["vc"], ch["ps"], ch["sc"], make_rng_streams(1, None, ch["vc"].get(
                "radar.polarization"))[1], be)
            out.append(np.asarray(e.data).astype(np.complex128))
        assert np.linalg.norm(out[1] - out[0]) / np.linalg.norm(out[0]) <= 1e-4
        assert out[1].tobytes() == out[2].tobytes()
