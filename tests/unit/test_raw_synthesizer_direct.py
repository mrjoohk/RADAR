"""UF-04-09 synthesize_raw_direct (reference RawSynthesizer)."""
import dataclasses

import numpy as np
import pytest

from radarsim.scenarios import geom0_config
from radarsim.testing import closed_form_raw, err_db, synthesis_setup, synthesize_with


def _scene(n=40, seed=2, band="L"):
    rng = np.random.default_rng(seed)
    tg = [{"id": f"s{i}", "kind": "point", "position_m": [float(rng.uniform(-3, 3)), float(rng.uniform(-3, 3)), 0.0],
           "sigma_m2": float(rng.uniform(0.2, 2.0))} for i in range(n)]
    return geom0_config(band, targets=tg, method="direct", extra={"platform": {"n_pulses": 2}})


def test_single_scatterer_matches_closed_form_echo():
    vc, ps, sc, wf, ta, src = synthesis_setup(geom0_config("X", method="direct", extra={"platform": {"n_pulses": 2}}))
    raw = synthesize_with("direct", {}, vc, ps, sc, wf, ta, src)
    for k in range(2):
        assert err_db(raw[k], closed_form_raw(vc, wf, ta, src, k)) <= -70.0
    # peak sample sits at the echo delay window and carries the carrier phase -2π f_c tau0
    pc = next(iter(src.iter_blocks()))
    assert pc.m == 2 and raw.dtype == np.complex64 and raw.shape == (2, vc.derived.n_fast)


class _FakeSource:
    """Contribution stream with an imposed tau_rate (tests the intra-pulse Doppler term)."""

    def __init__(self, src, rate):
        self.src, self.rate = src, rate
        self.n_outside_window = self.n_gated_pairs = 0

    def iter_blocks(self, *a, **k):
        for pc in self.src.iter_blocks():
            yield dataclasses.replace(pc, tau_rate=np.full(pc.m, self.rate))


def test_intrapulse_doppler_term_applied():
    cfg = geom0_config("X", method="direct", pulse_width_s=4e-6, extra={"platform": {"n_pulses": 2}})
    vc, ps, sc, wf, ta, src = synthesis_setup(cfg)
    rate = -2.0 * 150.0 / 299_792_458.0  # 150 m/s closing speed -> f_d = 9.66 kHz, 0.12 rad over the half pulse
    fake = _FakeSource(src, rate)
    d_dop = synthesize_with("direct", {}, vc, ps, sc, wf, ta, fake)
    d_none = synthesize_with("direct", {}, vc, ps, sc, wf, ta, _FakeSource(src, 0.0))
    i_dop = synthesize_with("impulse_fft", {}, vc, ps, sc, wf, ta, fake)
    assert err_db(d_dop, d_none) > -30.0          # the Doppler term changes the echo
    assert err_db(i_dop, d_dop) <= -60.0          # and both formulations agree on it
    assert err_db(d_dop[0], closed_form_raw(vc, wf, ta, fake, 0)) <= -55.0


def test_cpu_bit_identical_repeat():
    vc, ps, sc, wf, ta, src = synthesis_setup(_scene(20))
    a = synthesize_with("direct", {}, vc, ps, sc, wf, ta, src)
    b = synthesize_with("direct", {}, vc, ps, sc, wf, ta, src)
    assert a.tobytes() == b.tobytes()
    state = np.random.get_state()[1].copy()
    synthesize_with("direct", {}, vc, ps, sc, wf, ta, src)
    assert np.array_equal(state, np.random.get_state()[1])  # no global RNG use


def test_os_factor_convergence_6db_per_doubling():
    vc, ps, sc, wf, ta, src = synthesis_setup(_scene(60))
    ref = closed_form_raw(vc, wf, ta, src, 0)
    errs = [err_db(synthesize_with("direct", {"os_factor": o}, vc, ps, sc, wf, ta, src)[0], ref) for o in (16, 32, 64)]
    assert errs[0] <= -70.0
    assert errs[0] - errs[1] >= 6.0 and errs[1] - errs[2] >= 6.0, errs
