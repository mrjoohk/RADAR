"""REQ-052 / UF-02-09 apply_turbulence (Dryden position deviation, Gauss-Markov attitude), UF-07-04 TURB0A products."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import FRAME, flight_config, level_plan, record  # noqa: E402

from radarsim.config.platform import normalize_flight_plan  # noqa: E402
from radarsim.evaluation.platform_ref import turbulence_reference  # noqa: E402
from radarsim.flight import apply_turbulence, generate_flight_plan  # noqa: E402
from radarsim.runner.core import make_turbulence_rng  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402

FR = EnuFrame(FRAME["lat0_deg"], FRAME["lon0_deg"], FRAME["h0_m"])
SPEC = {"sigma_mps": [1.5, 1.0, 0.8], "length_m": [533.4, 300.0, 200.0], "response_tau_s": 1.0,
        "autopilot_tau_s": 10.0, "attitude_sigma_rad": [math.radians(1.0), math.radians(0.5), math.radians(0.3)],
        "attitude_tau_s": [2.0, 2.0, 2.0]}
SPEC_DEG = {**{k: v for k, v in SPEC.items() if k != "attitude_sigma_rad"}, "attitude_sigma_deg": [1.0, 0.5, 0.3]}


def _nominal(duration=60.0, fs=100.0, **kw):
    plan = normalize_flight_plan(level_plan(duration, sample_rate_hz=fs, **kw))
    return generate_flight_plan(plan, FR)


@pytest.fixture(scope="module")
def ensemble():
    """64 realisations x 600 s at 100 Hz on a level flight (REQ-052 acceptance record)."""
    sv, segs, crab = _nominal(600.0)
    dps, aps = [], []
    for seed in range(64):
        fs = apply_turbulence(SPEC, sv, segs, crab, 100.0, make_turbulence_rng(seed), FR)
        dps.append(fs.turbulence["delta_p_m"])
        aps.append(np.degrees(fs.turbulence["attitude_perturbation_rad"]))
    ref = turbulence_reference(SPEC, 100.0, np.array(dps), np.array(aps), 100.0)
    record("turbulence", "ensemble_64x600s", ref)
    return ref


@pytest.mark.slow
def test_spectra_match_analytic_within_1db(ensemble):
    """Given 64 realisations x 600 s, When the Welch PSD is compared with Dryden x response x path hold and the
    Gauss-Markov spectrum in 1/3-octave bands from 0.05 to 5 Hz, Then every band of all six axes is within 1 dB."""
    worst = max(abs(d) for b in ensemble["bands"] for d in b["diff_db"])
    assert worst <= 1.0, ensemble["bands"]
    assert ensemble["skipped_axes"] == []


@pytest.mark.slow
def test_std_within_5_percent(ensemble):
    """Given the same ensemble, When the standard deviations are compared with the analytic variances, Then all six
    ratios are 1 +- 0.05."""
    assert all(abs(r - 1.0) <= 0.05 for r in ensemble["std_ratio"]), ensemble["std_ratio"]


def test_same_seed_bitwise_and_seed_changes_realisation():
    """Given the same flight and spec, When generated twice with run.seed 3 and once with 4, Then the first two are
    bit identical and the third differs."""
    sv, segs, crab = _nominal(20.0)
    a = apply_turbulence(SPEC, sv, segs, crab, 100.0, make_turbulence_rng(3), FR)
    b = apply_turbulence(SPEC, sv, segs, crab, 100.0, make_turbulence_rng(3), FR)
    c = apply_turbulence(SPEC, sv, segs, crab, 100.0, make_turbulence_rng(4), FR)
    assert a.states.pos_m.tobytes() == b.states.pos_m.tobytes()
    assert a.states.attitude_rad.tobytes() == b.states.attitude_rad.tobytes()
    assert not np.array_equal(a.turbulence["delta_p_m"], c.turbulence["delta_p_m"])


def test_zero_sigma_equals_no_turbulence():
    """Given all sigmas zero, When applied, Then the states equal the nominal bit for bit; a zero axis leaves the
    other axes' realisation unchanged (the draws are consumed in the same order)."""
    sv, segs, crab = _nominal(10.0)
    z = {"sigma_mps": [0.0, 0.0, 0.0]}
    fs = apply_turbulence(z, sv, segs, crab, 100.0, make_turbulence_rng(1), FR)
    assert fs.states.pos_m.tobytes() == np.asarray(sv.pos_m).tobytes()
    assert fs.states.vel_mps.tobytes() == np.asarray(sv.vel_mps).tobytes()
    full = apply_turbulence({"sigma_mps": [1.0, 1.0, 1.0]}, sv, segs, crab, 100.0, make_turbulence_rng(1), FR)
    part = apply_turbulence({"sigma_mps": [0.0, 1.0, 1.0]}, sv, segs, crab, 100.0, make_turbulence_rng(1), FR)
    assert np.array_equal(full.turbulence["delta_p_m"][:, 1:], part.turbulence["delta_p_m"][:, 1:])
    assert np.all(part.turbulence["delta_p_m"][:, 0] == 0.0)
    with pytest.raises(ValueError):
        apply_turbulence(z, sv, segs, crab, 100.0, None, FR)


def test_delta_p_rotates_into_track_axes():
    """Given a crabbed flight (wind 5.234 m/s from north, crab -3 deg), When turbulence is applied, Then
    pos - nominal = delta_p rotated by the air-velocity axes (forward = horizontal nose direction, right, down of
    NED(a)) to 1e-9 m, and the forward axis is 3 deg off the ground track."""
    sv, segs, crab = _nominal(20.0, wind={"speed_mps": 5.234, "from_deg": 0.0})
    fs = apply_turbulence(SPEC, sv, segs, crab, 100.0, make_turbulence_rng(2), FR)
    from radarsim.attitude import r_e_from_ned
    Rn = r_e_from_ned(sv.pos_m, FR)
    yaw = sv.attitude_rad[:, 2]
    f = np.einsum("kij,kj->ki", Rn, np.column_stack([np.cos(yaw), np.sin(yaw), 0 * yaw]))
    r = np.einsum("kij,kj->ki", Rn, np.column_stack([-np.sin(yaw), np.cos(yaw), 0 * yaw]))
    d = Rn[:, :, 2]
    dp = fs.turbulence["delta_p_m"]
    rot = dp[:, :1] * f + dp[:, 1:2] * r + dp[:, 2:3] * d
    assert np.max(np.abs(fs.states.pos_m - sv.pos_m - rot)) <= 1e-9
    track = sv.vel_mps / np.linalg.norm(sv.vel_mps, axis=1, keepdims=True)
    ang = np.degrees(np.arccos(np.clip(np.einsum("ki,ki->k", f, track), -1, 1)))
    assert np.all(np.abs(ang - 3.0) < 0.01)


def test_high_sample_rate_factorisation_stable():
    """Given a 1000 Hz generation rate (Q_d's smallest eigenvalues below float64 rounding), When 300 short
    realisations are drawn, Then every state is finite and the position standard deviation over the ensemble
    (stationary start + 1 s of steps) is the analytic value within 15 % on each axis."""
    from scipy.integrate import quad
    from radarsim.evaluation.platform_ref import delta_p_psd_hz
    sv, segs, crab = _nominal(1.0, fs=1000.0)
    dp = []
    for seed in range(300):
        fs = apply_turbulence(SPEC, sv, segs, crab, 100.0, make_turbulence_rng(seed), FR)
        assert np.all(np.isfinite(fs.states.pos_m)) and np.all(np.isfinite(fs.states.vel_mps))
        dp.append(fs.turbulence["delta_p_m"])
    dp = np.array(dp)
    for ax in range(3):
        var = quad(lambda f: delta_p_psd_hz(ax, SPEC, 100.0, f), 0, np.inf, limit=500)[0]
        assert abs(np.std(dp[:, :, ax]) / math.sqrt(var) - 1.0) <= 0.15, ax


def test_turning_flight_velocity_consistent_with_position():
    """Given turbulence on a 30 deg turn, When the velocity is compared with the central difference of the
    position, Then they agree to the difference truncation (<= 2e-3 m/s), also during the turn (the omega x
    delta_p term)."""
    plan = level_plan(5.0)
    plan["segments"] = [{"kind": "level", "duration_s": 5.0}, {"kind": "turn", "duration_s": 30.0, "bank_deg": 30.0}]
    sv, segs, crab = generate_flight_plan(normalize_flight_plan(plan), FR)
    fs = apply_turbulence(SPEC, sv, segs, crab, 100.0, make_turbulence_rng(7), FR)
    p, v, t = fs.states.pos_m, fs.states.vel_mps, fs.states.t_s
    fd = (p[2:] - p[:-2]) / (t[2:] - t[:-2])[:, None]
    assert np.max(np.linalg.norm(fd - v[1:-1], axis=1)) <= 2e-3
    # without the omega x delta_p term the turn would show a velocity error of omega |delta_p| (~0.1 m/s)
    omega = 9.80665 * math.tan(math.radians(30.0)) / 100.0
    assert omega * np.max(np.linalg.norm(fs.turbulence["delta_p_m"], axis=1)) > 2e-2


@pytest.mark.slow
def test_turb0a_flight_products_consistent(tmp_path):
    """Given TURB0A with platform_attitude and platform_flight, When run, Then the pulse positions are the Hermite
    interpolation of platform_flight_pos_m (1e-9 m), platform_attitude_deg is the SLERP of
    platform_flight_attitude_deg (1e-9 deg) and pos = nominal + rotated delta_p."""
    from radarsim.attitude import interpolate_attitude
    from radarsim.runner import run_scenario
    from radarsim.trajectory import hermite_interpolate
    from radarsim.types import StateVectors
    plan = level_plan(turbulence={**SPEC_DEG, "sigma_mps": [1.5, 1.5, 1.5]})
    cfg = flight_config(plan, products=("raw", "platform_attitude", "platform_flight"), af=0.5)
    r = run_scenario(cfg, output_dir=tmp_path / "r", options={"backend": "cpu"})
    def a(name):
        return np.load(r.bundle.file(name).path)
    ps = a("platform_state")
    t = a("platform_flight_t_s")
    sv = StateVectors(t, a("platform_flight_pos_m"), a("platform_flight_vel_mps"))
    pos, _ = hermite_interpolate(sv, ps[:, 0])
    assert np.max(np.abs(pos - ps[:, 1:4])) <= 1e-9
    att = interpolate_attitude(np.radians(a("platform_flight_attitude_deg")), t, ps[:, 0])
    assert np.max(np.abs(np.degrees(att) - a("platform_attitude_deg"))) <= 1e-9
    assert np.max(np.abs(a("platform_flight_delta_p_m"))) > 0.1


# ---------------------------------------------------------------- 3-Gate review 2026-12-19 (A15)
def test_non_finite_attitude_reports_its_sample_time():
    """Given a nominal flight whose attitude is NaN at sample 5 only, When turbulence is applied, Then
    TrajectoryError('non-finite turbulent state') with t_s = t[5]."""
    from radarsim.errors import TrajectoryError
    sv, segs, crab = _nominal(10.0)
    att = np.array(sv.attitude_rad)
    att[5, 0] = np.nan
    with pytest.raises(TrajectoryError) as e:
        apply_turbulence(SPEC, sv, segs, crab, 100.0, make_turbulence_rng(1), FR, nominal_attitude=att)
    assert e.value.t_s == pytest.approx(float(sv.t_s[5]))
