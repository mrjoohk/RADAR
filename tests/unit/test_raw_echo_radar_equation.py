"""UF-04-08 radar_equation_amplitude, UF-04-14 contributions, UF-04-12 synthesize_echo guard rails."""
import math

import numpy as np
import pytest

from radarsim.config import validate_config
from radarsim.errors import RunLog, SignalError
from radarsim.scenarios import geom0_config
from radarsim.signal import synthesize_echo
from radarsim.signal.contributions import make_pulse_contributions
from radarsim.signal.echo import radar_params
from radarsim.signal.geometry import radar_equation_amplitude
from radarsim.signal.registry import RawSynthesizer, register_raw_synthesizer, unregister_raw_synthesizer
from radarsim.testing import CPU, run_chain
from radarsim.trajectory import build_platform_state
from radarsim.types import Scatterers, SynthesisReport, TimeAxis


def test_amplitude_matches_radar_equation():
    Pt, L_db, lam, G, sig, R = 1500.0, 2.0, 0.031, 2500.0, 3.0, 7071.0
    a = radar_equation_amplitude(Pt, L_db, lam, np.array([G]), np.array([sig]), np.array([R]))[0]
    ref = math.sqrt(Pt * G ** 2 * lam ** 2 * sig / ((4 * math.pi) ** 3 * R ** 4 * 10 ** (L_db / 10)))
    assert a == pytest.approx(ref, rel=1e-14)
    tiny = radar_equation_amplitude(1e-12, 0.0, lam, np.array([G]), np.array([sig]), np.array([R]))[0]
    assert tiny == pytest.approx(ref * math.sqrt(1e-12 / Pt / 10 ** (-L_db / 10)), rel=1e-12)
    assert radar_equation_amplitude(Pt, 0.0, lam, np.array([0.0]), np.array([sig]), np.array([R]))[0] == 0.0


def test_amplitude_r4_scaling_minus_12db():
    a1, a2 = radar_equation_amplitude(1.0, 0.0, 0.03, np.array([10.0, 10.0]), np.ones(2), np.array([5e3, 1e4]))
    assert 20 * math.log10(a2 / a1) == pytest.approx(-12.0412, abs=1e-4)


def _src(cfg, scat=None, gate=None):
    vc = validate_config(cfg)
    ps = build_platform_state(vc)
    if scat is None:
        scat = run_chain(cfg, "scene")["sc"]
    d = vc.derived
    src = make_pulse_contributions(ps, scat, radar_params(vc), TimeAxis(d.t_win_s, vc["radar.f_s_hz"], d.n_fast),
                                   vc["radar.pulse_width_s"], gate, 16, 4096)
    return vc, ps, src


def test_contributions_deterministic_order():
    tg = [{"id": f"p{i}", "kind": "point", "position_m": [float(i - 2), float(i % 3), 0.0], "sigma_m2": 1.0}
          for i in range(5)]
    vc, ps, src = _src(geom0_config("X", targets=tg, extra={"platform": {"n_pulses": 40}}))
    a = list(src.iter_blocks())
    b = list(src.iter_blocks())
    assert len(a) == 3  # 40 pulses in blocks of 16
    for x, y in zip(a, b):
        assert np.array_equal(x.pulse_index, y.pulse_index) and np.array_equal(x.tau0_s, y.tau0_s)
        key = x.pulse_index * 10 + x.scat_index
        assert np.all(np.diff(key) > 0)
        assert np.all(x.amp_sqrt_w > 0) and np.all(np.abs(x.tau_rate) < 1e-5)
    assert sum(x.m for x in a) == 40 * 5


def test_contributions_window_and_gate_counts():
    cfg = geom0_config("X", extra={"platform": {"n_pulses": 20}})
    vc = validate_config(cfg)
    far = Scatterers(np.array([[0.0, 0.0, 0.0], [0.0, -1000.0, 0.0]]), np.ones(2), np.zeros(2), np.full(2, -1, np.int32))
    _, _, src = _src(cfg, far)
    total = sum(x.m for x in src.iter_blocks())
    assert total == 20 and src.n_outside_window == 20
    side = Scatterers(np.array([[0.0, 0.0, 0.0], [300.0, 0.0, 0.0]]), np.ones(2), np.zeros(2), np.full(2, -1, np.int32))
    _, _, gated = _src(cfg, side, gate=-20.0)  # 300 m along-track is far outside the main beam at -20 dB two-way
    n = sum(x.m for x in gated.iter_blocks())
    assert gated.n_gated_pairs == 40 - n and gated.n_gated_pairs >= 20
    _, _, nogate = _src(cfg, side, gate=None)
    assert sum(x.m for x in nogate.iter_blocks()) == 40 and nogate.n_gated_pairs == 0
    assert vc.derived.n_pulses == 20


class _NaNSynth(RawSynthesizer):
    name = "test_nan_writer"
    version = "0.0"
    params_schema = {}
    supported_backends = frozenset({"cpu"})

    def synthesize(self, request, out):
        out[...] = np.nan
        return SynthesisReport(0, 0, np.zeros(out.shape[0], np.float32), {})


class _NoReport(RawSynthesizer):
    name = "test_no_report"
    version = "0.0"
    params_schema = {}
    supported_backends = frozenset({"cpu"})

    def synthesize(self, request, out):
        return object()


@pytest.fixture
def bad_synths():
    register_raw_synthesizer(_NaNSynth)
    register_raw_synthesizer(_NoReport)
    yield
    unregister_raw_synthesizer("test_nan_writer")
    unregister_raw_synthesizer("test_no_report")


def test_synthesize_echo_rejects_contract_violation(bad_synths):
    for method in ("test_nan_writer", "test_no_report"):
        cfg = geom0_config("X", method=method, extra={"platform": {"n_pulses": 4}})
        ch = run_chain(cfg, "scene")
        with pytest.raises(SignalError) as ei:
            synthesize_echo(ch["vc"], ch["ps"], ch["sc"], np.random.default_rng(0), CPU)
        assert ei.value.code == "synthesizer_contract" and method in ei.value.detail


def test_synthesize_echo_all_outside_policy():
    far = Scatterers(np.array([[0.0, -1000.0, 0.0]]), np.ones(1), np.zeros(1), np.full(1, -1, np.int32))
    cfg = geom0_config("X", extra={"platform": {"n_pulses": 4}})
    vc = validate_config(cfg)
    ps = build_platform_state(vc)
    with pytest.raises(SignalError) as ei:
        synthesize_echo(vc, ps, far, np.random.default_rng(0), CPU)
    assert "all scatterers outside" in ei.value.detail
    cfg["processing"]["on_all_outside"] = "continue"
    vc2 = validate_config(cfg)
    log = RunLog()
    echo = synthesize_echo(vc2, ps, far, np.random.default_rng(0), CPU, None, log)
    assert np.all(echo.data == 0) and log.has("SCATTERERS_OUTSIDE_WINDOW")
    empty = synthesize_echo(vc2, ps, Scatterers.empty(), np.random.default_rng(0), CPU, None, log)
    assert np.all(empty.data == 0) and log.has("EMPTY_SCENE")


def test_contributions_identical_for_any_chunking():
    # the sort-free merge of scatterer chunks must give the same stream as one chunk per block
    tg = [{"id": f"p{i}", "kind": "point", "position_m": [float(3 * i - 30), float(i % 5 - 2), 0.0], "sigma_m2": 1.0}
          for i in range(21)]
    cfg = geom0_config("X", targets=tg, extra={"platform": {"n_pulses": 30}})
    vc, ps, one = _src(cfg)
    scat = run_chain(cfg, "scene")["sc"]
    d = vc.derived
    ta = TimeAxis(d.t_win_s, vc["radar.f_s_hz"], d.n_fast)
    many = make_pulse_contributions(ps, scat, radar_params(vc), ta, vc["radar.pulse_width_s"], None, 16, 4)
    a, b = list(one.iter_blocks()), list(many.iter_blocks())
    assert len(a) == len(b) == 2
    for x, y in zip(a, b):
        assert x.k == y.k and x.m == y.m == (x.k.stop - x.k.start) * scat.n
        for f in ("pulse_index", "scat_index", "amp_sqrt_w", "tau0_s", "tau_rate", "phase0_rad"):
            assert np.array_equal(getattr(x, f), getattr(y, f)), f
        assert np.all(np.diff(y.pulse_index * scat.n + y.scat_index) > 0)
    assert many.n_outside_window == one.n_outside_window


def test_map_blocks_independent_of_worker_count_and_workers_resolved_within_budget():
    from radarsim.signal.contributions import TASK_PULSES, resolve_workers, worker_memory_bytes
    tg = [{"id": f"p{i}", "kind": "point", "position_m": [float(4 * i - 20), float(i % 3 - 1), 0.0], "sigma_m2": 1.0}
          for i in range(11)]
    cfg = geom0_config("X", targets=tg, extra={"platform": {"n_pulses": 3 * TASK_PULSES + 5}})
    vc, ps, src = _src(cfg)
    one = src.map_blocks(lambda pc: pc, workers=1)
    n1 = (src.n_outside_window, src.n_gated_pairs)
    many = src.map_blocks(lambda pc: pc, workers=4)
    assert (src.n_outside_window, src.n_gated_pairs) == n1
    assert [pc.k for pc in one] == [pc.k for pc in many] and len(one) == 4  # tasks of TASK_PULSES pulses
    for x, y in zip(one, many):
        for f in ("pulse_index", "scat_index", "amp_sqrt_w", "tau0_s", "tau_rate", "phase0_rad"):
            assert np.array_equal(getattr(x, f), getattr(y, f)), f
    with pytest.raises(SignalError):
        src.map_blocks(lambda pc: pc, workers=0)
    # None -> min(cpu, 8); the count is lowered to fit the memory budget, never below 1
    import os
    assert resolve_workers(None, 1000, 8.0) == (min(os.cpu_count(), 8),) * 2
    assert resolve_workers(4, 1000, 8.0) == (4, 4)
    big = 3_000_000
    used, wanted = resolve_workers(8, big, 8.0)
    assert wanted == 8 and 1 <= used < 8 and (1 << 30) + used * worker_memory_bytes(big) <= 8 * (1 << 30)
    assert resolve_workers(8, big, 0.5) == (1, 8)
    with pytest.raises(SignalError):
        resolve_workers(0, 10, 8.0)


def test_scatterer_chunk_default_follows_worker_count():
    """UF-04-14: processing.scatterer_chunk = None picks 4096 for one worker (cache blocking) and 16384 for
    several. With several threads, [TASK_PULSES, 4096] float64 temporaries (256 KB) fragment the Windows process
    heap and each run in the same process got slower (200 m scene: 71 -> 89 -> 104 s); 16384 (1 MiB) arrays
    bypass the heap and stayed flat (51 s). An explicit value is kept; the output never depends on the chunk."""
    from radarsim.config import validate_config
    from radarsim.signal.contributions import CHUNK_MULTI_WORKER, CHUNK_ONE_WORKER, TASK_PULSES, resolve_chunk
    assert validate_config(geom0_config("X"))["processing.scatterer_chunk"] is None
    assert resolve_chunk(None, 1) == CHUNK_ONE_WORKER == 4096
    assert resolve_chunk(None, 8) == resolve_chunk(None, 2) == CHUNK_MULTI_WORKER == 16384
    assert TASK_PULSES * CHUNK_MULTI_WORKER * 8 >= 1 << 20
    assert resolve_chunk(2048, 8) == 2048 and resolve_chunk(65536, 1) == 65536


# ---------------------------------------------------------------- P1-2 (2026-12-07)
def test_contributions_carry_pair_phase_from_channel_pattern():
    from radarsim.signal.geometry import aspect_sigma_phase, pulse_scatterer_geometry
    t = [{"id": "f", "kind": "surface", "polygon_m": [[-2, -2], [2, -2], [2, 2], [-2, 2]],
          "scattering": {"model": "oh", "rms_height_m": 5e-3},
          "material": {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}},
         {"id": "p", "kind": "point", "position_m": [0.0, 6.0, 0.0], "sigma_m2": 1.0}]
    cfg = geom0_config("X", targets=t, extra={"platform": {"n_pulses": 20}, "radar": {"polarization": "HV"}})
    vc, ps, src = _src(cfg)
    sc = src.scatterers
    blocks = list(src.iter_blocks())
    pts = sc.targets[1].index.start
    for pc in blocks:
        assert np.all(np.diff(pc.pulse_index * sc.n + pc.scat_index) > 0)     # (pulse, scatterer) order kept
        face = pc.scat_index < pts
        # point target: scatterer phase0; face points: per-pair phase phase0 + arg m (differs from phase0)
        assert np.array_equal(pc.phase0_rad[~face], sc.phase0_rad[pc.scat_index[~face]])
        assert not np.allclose(pc.phase0_rad[face], sc.phase0_rad[pc.scat_index[face]])
    # direct check of one pulse against UF-04-07
    pc = blocks[0]
    k = int(pc.pulse_index[0])
    sel = pc.pulse_index == k
    n = pc.scat_index[sel]
    los = (ps.pos_m[k] - sc.pos_m[n]) / np.linalg.norm(ps.pos_m[k] - sc.pos_m[n], axis=1)[:, None]
    sig, ph = aspect_sigma_phase(sc.sigma_m2[n], sc.pattern_id[n], sc.patterns, los[None], sc.phase0_rad[n],
                                 sc.pol_phase_rad[n])
    assert np.allclose(pc.phase0_rad[sel], ph[0], rtol=0, atol=1e-9)
    # the same contributions with a ChannelPattern but no pol phases: refused
    import dataclasses
    bad = dataclasses.replace(sc, pol_phase_rad=None)
    with pytest.raises(SignalError, match="channel pattern requires pol_phase_rad"):
        list(_src(cfg, bad)[2].iter_blocks())


def test_contributions_pass_pulse_axes_to_antenna_frame():
    """P2-1 (UF-04-14): Given PlatformState.antenna_axes equal to the A9 frame, When the contribution stream is built,
    Then every pair is bit identical to the stream without axes; axes squinted by 1 deg change the amplitudes and keep
    the pair order and delays."""
    import dataclasses
    from radarsim.signal.geometry import antenna_frame
    tg = [{"id": f"p{i}", "kind": "point", "position_m": [float(4 * i - 8), 0.0, 0.0], "sigma_m2": 1.0}
          for i in range(5)]
    cfg = geom0_config("X", targets=tg, extra={"platform": {"n_pulses": 40}})
    vc, ps, src = _src(cfg)
    ua, ue, ub = antenna_frame(ps.vel_mps, vc["radar.look_side"], vc["radar.look_angle_rad"])
    ax = np.stack([ua, ue, ub], axis=1)
    sc = run_chain(cfg, "scene")["sc"]
    d = vc.derived
    ta = TimeAxis(d.t_win_s, vc["radar.f_s_hz"], d.n_fast)

    def blocks(p):
        return list(make_pulse_contributions(p, sc, radar_params(vc), ta, vc["radar.pulse_width_s"], None, 16,
                                             4096).iter_blocks())
    base = blocks(ps)
    same = blocks(dataclasses.replace(ps, antenna_axes=ax))
    for x, y in zip(base, same):
        assert x.amp_sqrt_w.tobytes() == y.amp_sqrt_w.tobytes() and x.tau0_s.tobytes() == y.tau0_s.tobytes()
    c, s = np.cos(np.radians(1.0)), np.sin(np.radians(1.0))
    rot = np.stack([c * ua + s * ub, ue, -s * ua + c * ub], axis=1)          # squint the beam forward by 1 deg
    sq = blocks(dataclasses.replace(ps, antenna_axes=rot))
    assert all(np.array_equal(x.scat_index, y.scat_index) and np.array_equal(x.tau0_s, y.tau0_s)
               for x, y in zip(base, sq))
    assert not all(np.array_equal(x.amp_sqrt_w, y.amp_sqrt_w) for x, y in zip(base, sq))


# ------------------------------------------------------------------ P2-2 (2026-12-21, UF-04-14)
def _atm_chain(atm):
    cfg = geom0_config("X", grid_cells=(8, 8))
    cfg["frame"] = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
    if atm is not None:
        cfg["scene"]["atmosphere"] = atm
        cfg["radar"]["polarization"] = "HH"          # a plain point has no HV return (P1-A16); legs take any channel
    return run_chain(cfg, "scene")


def _pairs_of(ch, atmosphere=None, channel=None):
    vc = ch["vc"]
    d = vc.derived
    src = make_pulse_contributions(ch["ps"], ch["sc"], radar_params(vc), TimeAxis(d.t_win_s, vc["radar.f_s_hz"],
                                                                                    d.n_fast),
                                   vc["radar.pulse_width_s"], None, atmosphere=atmosphere, channel=channel)
    blocks = list(src.iter_blocks())
    return (np.concatenate([b.tau0_s for b in blocks]), np.concatenate([b.amp_sqrt_w for b in blocks]),
            np.concatenate([b.tau_rate for b in blocks]))


def test_contributions_apply_atmosphere_delay_and_amplitude():
    """Given the atmosphere model, When the contribution pairs are built, Then tau0 = tau0_vac + delta tau and
    amp = amp_vac x 10^(-(A_tx + A_rx)/20) (UF-04-25, exact legs, run channel), tau_rate unchanged."""
    from radarsim.atmosphere import pair_atmosphere
    atm = {"refractivity": {}, "gases": {}, "rain": {"rate_mm_h": 10.0, "height_m": 3000.0}}
    ch = _atm_chain(atm)
    m = ch["vc"].derived.atmosphere
    t0, a0, r0 = _pairs_of(ch)
    t1, a1, r1 = _pairs_of(ch, m, "HV")
    ps, x = ch["ps"], ch["sc"].pos_m[0]
    from radarsim.signal.geometry import two_way_delay
    tv, _ = two_way_delay(ps.pos_m, ps.vel_mps, x[None, :], "exact")
    legs = pair_atmosphere(ps.pos_m, ps.vel_mps, x[None, :], tv, m, "HV", "exact")
    assert np.array_equal(r1, r0)
    assert np.allclose(t1 - t0, legs.delta_tau_s[:, 0], rtol=1e-12, atol=1e-20)
    assert np.allclose(a1 / a0, legs.amp_factor[:, 0], rtol=1e-12)
    assert np.all(a1 < a0)


def test_contributions_bitwise_identical_without_atmosphere():
    ch = _atm_chain(None)
    a = _pairs_of(ch)
    b = _pairs_of(ch, None, None)
    assert all(np.array_equal(u, v) for u, v in zip(a, b))
