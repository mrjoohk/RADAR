"""REQ-050 .. REQ-055 boundary rules / UF-01-13 check_p21_rules (P2-1)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import FRAME, flight_config, level_plan, point  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.errors import ConfigError  # noqa: E402
from radarsim.scenarios import geom0_config  # noqa: E402


def _err(cfg):
    with pytest.raises(ConfigError) as e:
        validate_config(cfg)
    return e.value


def test_flight_plan_and_turbulence_ranges():
    """Given each P2-1 boundary value just outside its range (bank, roll rate, path angle, pitch rate, duration,
    wind, sigma, L, T_r, T_ap, attitude sigma and tau, sample rate, mount squint), When validated, Then
    ConfigError(out_of_range) on that key; at the boundary it passes."""
    bad = [(("segments", 0, "bank_deg"), 45.1), (("segments", 0, "roll_rate_deg_s"), 31.0),
           (("wind", "speed_mps"), 40.5), (("sample_rate_hz",), 1001.0),
           (("turbulence", "sigma_mps"), [10.5, 0, 0]), (("turbulence", "length_m"), [5.0, 533.4, 533.4]),
           (("turbulence", "response_tau_s"), 11.0), (("turbulence", "autopilot_tau_s"), 0.5),
           (("turbulence", "attitude_sigma_deg"), [6.0, 0, 0]), (("turbulence", "attitude_tau_s"), [0.05, 1, 1])]
    for path, v in bad:
        plan = level_plan(60.0)
        plan["segments"] = [{"kind": "turn", "duration_s": 60.0, "bank_deg": 10.0}]
        plan["turbulence"] = {"sigma_mps": [0.0, 0.0, 0.0]}
        node = plan
        for p in path[:-1]:
            node = node.setdefault(p, {}) if isinstance(p, str) else node[p]
        node[path[-1]] = v
        e = _err(flight_config(plan))
        assert e.violated_rule == "out_of_range" and e.key.startswith("platform.flight_plan"), (path, e)
    climb = level_plan(60.0)
    climb["segments"] = [{"kind": "climb", "duration_s": 60.0, "path_angle_deg": 10.5}]
    assert _err(flight_config(climb)).violated_rule == "out_of_range"
    climb["segments"] = [{"kind": "climb", "duration_s": 60.0, "path_angle_deg": 2.0, "pitch_rate_deg_s": 6.0}]
    assert _err(flight_config(climb)).violated_rule == "out_of_range"
    cfg = flight_config(level_plan(), mount_squint_deg=50.0)
    e = _err(cfg)
    assert e.key == "radar.mount_squint_deg" and e.violated_rule == "out_of_range"


def test_generated_flight_speed_altitude_and_attitude_limits():
    """Given V_a 50 m/s with a 40 m/s headwind (ground speed 10 m/s) and a start at 400 m, When validated, Then
    ConfigError(platform.flight_plan, out_of_range) with the first sample time and run.seed in the detail."""
    plan = level_plan(30.0, airspeed_mps=50.0, wind={"speed_mps": 40.0, "from_deg": 90.0})
    e = _err(flight_config(plan))
    assert e.key == "platform.flight_plan" and e.violated_rule == "out_of_range"
    assert "t = 0.000 s" in e.detail and "run.seed=1" in e.detail
    low = level_plan(30.0, start={"position_m": [-1000.0, 5000.0], "h_m": 400.0})
    e = _err(flight_config(low))
    assert e.key == "platform.flight_plan" and "ENU z" in e.detail


def test_conflicting_combinations():
    """Given flight_plan with platform.position_m, velocity antenna with mount_squint 2 deg, body_fixed with
    truth_maps, When validated, Then conflicting_fields for each; velocity with mount_squint 0 passes."""
    cfg = flight_config(level_plan())
    cfg["platform"]["position_m"] = [0.0, 5000.0, 5000.0]
    e = _err(cfg)
    assert e.violated_rule == "conflicting_fields" and e.key == "platform.position_m"
    cfg = flight_config(level_plan(), antenna="velocity", mount_squint_deg=2.0)
    assert _err(cfg).violated_rule == "conflicting_fields"
    validate_config(flight_config(level_plan(), antenna="velocity", mount_squint_deg=0.0))
    cfg = flight_config(level_plan(), products=("slc", "truth_maps"))
    e = _err(cfg)
    assert e.key == "output.products" and e.violated_rule == "conflicting_fields"


def test_attitude_source_and_platform_products_required(tmp_path):
    """Given stabilized pointing on an external npz without attitude columns, an npz with two of three columns,
    platform_attitude on a straight line and platform_flight on an external run, When validated, Then
    missing_required (key platform.external.source / output.products)."""
    t = np.arange(0, 10, 0.01) - 5
    p = np.column_stack([100 * t, np.full_like(t, 5000.0), np.full_like(t, 5000.0)])
    v = np.tile([100.0, 0.0, 0.0], (t.size, 1))
    f1 = tmp_path / "a.npz"
    np.savez(f1, t_s=t, pos_m=p, vel_mps=v)
    f2 = tmp_path / "b.npz"
    np.savez(f2, t_s=t, pos_m=p, vel_mps=v, roll_deg=0 * t, yaw_deg=0 * t)
    for f in (f1, f2):
        cfg = geom0_config("X", extra={"platform": {"mode": "external", "external": {"source": str(f)},
                                                    "attitude": {"antenna": "stabilized"}}, "frame": FRAME})
        e = _err(cfg)
        assert e.violated_rule == "missing_required" and e.key == "platform.external.source"
    cfg = geom0_config("X", products=("raw", "platform_attitude"))
    e = _err(cfg)
    assert e.key == "output.products" and e.violated_rule == "missing_required"
    cfg = geom0_config("X", products=("raw", "platform_flight"),
                       extra={"platform": {"mode": "external", "external": {"source": str(f1)}}})
    e = _err(cfg)
    assert e.key == "output.products" and e.violated_rule == "missing_required"
    bad = tmp_path / "bad.npz"
    bad.write_bytes(b"not a zip")
    cfg = geom0_config("X", extra={"platform": {"mode": "external", "external": {"source": str(bad)},
                                                "attitude": {"antenna": "body_fixed"}}, "frame": FRAME})
    assert _err(cfg).violated_rule == "source_unreadable"


def test_curvature_reference_point_within_50km():
    """Given earth_curvature "yes" and a point 60 km from the frame origin, When validated, Then type_mismatch and
    out_of_range(scene.targets[0]); 50 km exactly passes the curvature rule."""
    cfg = geom0_config("X", extra={"frame": FRAME})
    cfg["scene"]["earth_curvature"] = "yes"
    e = _err(cfg)
    assert e.key == "scene.earth_curvature" and e.violated_rule == "type_mismatch"
    cfg = geom0_config("X", targets=[point("far", 60_000.0, 0.0)], extra={"frame": FRAME})
    cfg["scene"]["earth_curvature"] = True
    e = _err(cfg)
    assert e.key == "scene.targets[0]" and e.violated_rule == "out_of_range"
    from radarsim.config.platform import check_p21_rules
    from radarsim.config.validate import normalize_config
    cfg = geom0_config("X", targets=[point("edge", 0.0, 50_000.0)], extra={"frame": FRAME})
    cfg["scene"]["earth_curvature"] = True
    check_p21_rules(normalize_config(cfg))


def test_config_without_p21_keys_skips_rules(monkeypatch):
    """Given a P1-5 config, When validated, Then the P2-1 rules return at once (no npz read, no flight generation)."""
    import radarsim.config.platform as p21
    calls = []
    monkeypatch.setattr(p21, "_npz_has_attitude", lambda path: calls.append(path) or False)
    monkeypatch.setattr(p21, "generate_flight", lambda *a, **k: calls.append("flight"))
    vc = validate_config(geom0_config("X"))
    assert calls == [] and vc.derived.flight_states is None and vc.derived.pulse_rule == "legacy"
    assert vc.derived.earth_curvature is False


# ---------------------------------------------------------------- 3-Gate review 2026-12-19 (A1, A2, A7, A8, A10)
def test_flight_plan_mode_without_plan_is_missing_required():
    """Given platform.mode flight_plan and no platform.flight_plan, When validated, Then
    ConfigError(platform.flight_plan, missing_required) instead of a KeyError."""
    cfg = flight_config(level_plan())
    del cfg["platform"]["flight_plan"]
    e = _err(cfg)
    assert (e.key, e.violated_rule) == ("platform.flight_plan", "missing_required")


def test_beam_centre_trajectory_errors_become_config_errors_with_seed():
    """Given a 70 s turn at 45 deg bank (no aperture reference over the samples) and a 30 deg left bank under a
    75 deg right look (beam above the horizon), When validated, Then ConfigError(platform.flight_plan, out_of_range)
    whose detail keeps the UF-02-11/12 message, t_s and run.seed."""
    plan = level_plan()
    plan["segments"] = [{"kind": "turn", "duration_s": 70.0, "bank_deg": 45.0}]
    e = _err(flight_config(plan, seed=3))
    assert (e.key, e.violated_rule) == ("platform.flight_plan", "out_of_range")
    assert "aperture reference undefined" in e.detail and "t_s=" in e.detail and "run.seed=3" in e.detail
    plan = level_plan()
    plan["segments"] = [{"kind": "level", "duration_s": 20.0},
                        {"kind": "turn", "duration_s": 20.0, "bank_deg": -30.0}, {"kind": "level", "duration_s": 20.0}]
    cfg = flight_config(plan, seed=4)
    cfg["radar"]["look_angle_deg"] = 75.0
    e = _err(cfg)
    assert (e.key, e.violated_rule) == ("platform.flight_plan", "out_of_range")
    assert "beam above horizon" in e.detail and "t_s=21.01" in e.detail and "run.seed=4" in e.detail


def test_flight_geometry_errors_carry_run_seed_and_shortfall():
    """Given an 8 s turbulent plan (too short for the processed aperture) and a left look at a scene on the right,
    When validated with run.seed 7, Then both ConfigError details carry run.seed=7 and the short flight also the
    shortfall in samples."""
    turb = {"sigma_mps": [1.5, 1.5, 1.5]}
    e = _err(flight_config(level_plan(8.0, turbulence=dict(turb)), seed=7))
    assert (e.key, e.violated_rule) == ("platform.flight_plan.segments", "out_of_range")
    assert "flight too short for processed aperture" in e.detail and "run.seed=7" in e.detail
    assert "short by" in e.detail and "samples" in e.detail
    cfg = flight_config(level_plan(turbulence=dict(turb)), seed=7)
    cfg["radar"]["look_side"] = "left"
    e = _err(cfg)
    assert e.violated_rule == "scene_on_wrong_side" and "run.seed=7" in e.detail


def test_side_check_on_every_pulse():
    """Given pulse positions and velocities whose last pulse heads 60 deg left of the first and a point that is on
    the right of the first pulses but behind the last pulse's right side, When the per-pulse side check runs, Then
    ConfigError(scene, scene_on_wrong_side) names the pulse; the same point passes for a straight track."""
    from radarsim.config.validate import check_side_per_pulse
    h = np.radians(np.linspace(0.0, 60.0, 50))
    pos = np.column_stack([np.linspace(0.0, 300.0, 50), np.zeros(50), np.full(50, 5000.0)])
    vel = np.column_stack([100 * np.cos(h), 100 * np.sin(h), np.zeros(50)])
    q = [np.array([-5000.0, -2000.0, 0.0])]
    with pytest.raises(ConfigError) as e:
        check_side_per_pulse(q, pos, vel, "right")
    assert (e.value.key, e.value.violated_rule) == ("scene", "scene_on_wrong_side") and "pulse" in e.value.detail
    straight = np.column_stack([np.full(50, 100.0), np.zeros(50), np.zeros(50)])
    check_side_per_pulse(q, pos, straight, "right")


def test_flight_plan_field_boundaries_pass_and_exact_keys():
    """Given each P2-1 field at its boundary (bank 45, roll rate 1 and 30, wind 40, sample rate 50 and 1000,
    sigma 10, L 10 and 2000, T_r 0.1 and 10, T_ap 1 and 100, attitude sigma 5, attitude tau 0.1 and 100), When the
    plan is normalised, Then it passes; just outside, or duration_s 0 or -1, ConfigError(out_of_range) on exactly
    that key."""
    from radarsim.config.platform import normalize_flight_plan

    def plan(path, v):
        p = level_plan(60.0)
        p["segments"] = [{"kind": "turn", "duration_s": 60.0, "bank_deg": 10.0}]
        p["turbulence"] = {"sigma_mps": [0.0, 0.0, 0.0]}
        node = p
        for k in path[:-1]:
            node = node.setdefault(k, {}) if isinstance(k, str) else node[k]
        node[path[-1]] = v
        return p

    def key(path):
        return "platform.flight_plan" + "".join(f"[{k}]" if isinstance(k, int) else f".{k}" for k in path)

    cases = [(("segments", 0, "bank_deg"), [45.0, -45.0], [45.1]),
             (("segments", 0, "roll_rate_deg_s"), [1.0, 30.0], [0.9, 31.0]),
             (("segments", 0, "duration_s"), [], [0.0, -1.0]),
             (("wind", "speed_mps"), [40.0], [40.5]),
             (("sample_rate_hz",), [50.0, 1000.0], [49.0, 1001.0]),
             (("turbulence", "sigma_mps"), [[10.0, 0, 0]], [[10.5, 0, 0]]),
             (("turbulence", "length_m"), [[10.0, 2000.0, 533.4]], [[5.0, 533.4, 533.4]]),
             (("turbulence", "response_tau_s"), [0.1, 10.0], [11.0]),
             (("turbulence", "autopilot_tau_s"), [1.0, 100.0], [0.5]),
             (("turbulence", "attitude_sigma_deg"), [[5.0, 0, 0]], [[6.0, 0, 0]]),
             (("turbulence", "attitude_tau_s"), [[0.1, 100.0, 1.0]], [[0.05, 1, 1]])]
    for path, good, bad in cases:
        for v in good:
            normalize_flight_plan(plan(path, v))
        for v in bad:
            with pytest.raises(ConfigError) as e:
                normalize_flight_plan(plan(path, v))
            assert (e.value.key, e.value.violated_rule) == (key(path), "out_of_range"), (path, v, e.value)
