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
