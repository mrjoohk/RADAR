"""REQ-051 / UF-02-08 generate_flight_plan, UF-02-04 on the generated samples (P2-1)."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import FRAME, flight_config, level_plan  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.config.platform import normalize_flight_plan  # noqa: E402
from radarsim.errors import ConfigError  # noqa: E402
from radarsim.evaluation.platform_ref import (ecef_to_geodetic_ref, enu_to_ecef_ref, vincenty_inverse)  # noqa: E402
from radarsim.flight import generate_flight_plan  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402

FR = EnuFrame(FRAME["lat0_deg"], FRAME["lon0_deg"], FRAME["h0_m"])


def _gen(plan):
    return generate_flight_plan(normalize_flight_plan(plan), FR)


def _geo(pos):
    return ecef_to_geodetic_ref(enu_to_ecef_ref(pos, FRAME))


def test_level_geodesic_height_speed_and_azimuth():
    """Given a level plan (course 37 deg, V_a 120 m/s, no wind, 60 s), When generated, Then the ellipsoid height stays
    within 1 mm, the ground speed equals V_a to 1e-6, and every foot point lies on one geodesic (independent Vincenty
    inverse from the start: the same start azimuth to 1e-8 rad for every sample). That azimuth differs from the
    course (the velocity direction at flight height) only by the height scaling of the meridian and prime-vertical
    radii, (M + h) / M vs (N + h) / N, about e^2 h / R ~ 2e-6 rad."""
    sv, _segs, crab = _gen(level_plan(60.0, course_deg=37.0, airspeed_mps=120.0))
    lat, lon, h = _geo(sv.pos_m)
    assert np.max(np.abs(h - 5000.0)) <= 1e-3
    assert np.max(np.abs(np.linalg.norm(sv.vel_mps, axis=1) / 120.0 - 1.0)) <= 1e-6
    assert np.all(crab == 0.0)
    a1 = [vincenty_inverse(lat[0], lon[0], lat[k], lon[k])[1] for k in (500, 3000, 6000)]
    assert max(a1) - min(a1) <= 1e-8, a1
    assert abs(a1[0] - math.radians(37.0)) <= 5e-6


def test_tangent_line_drop_at_2km():
    """Given a level flight from above the frame origin, When it has flown 2 km, Then the E height has dropped by
    the ellipsoid sag (about d^2 / (2 R), 0.31 m) while the ellipsoid height is unchanged (<= 1 mm)."""
    plan = level_plan(25.0, start={"position_m": [0.0, 0.0], "h_m": 5000.0})
    sv, _s, _c = _gen(plan)
    d = np.linalg.norm(sv.pos_m[:, :2] - sv.pos_m[0, :2], axis=1)
    k = int(np.argmin(np.abs(d - 2000.0)))
    _lat, _lon, h = _geo(sv.pos_m[[0, k]])
    assert abs(h[1] - h[0]) <= 1e-3
    drop = sv.pos_m[0, 2] - sv.pos_m[k, 2]
    lat0 = math.radians(FRAME["lat0_deg"])
    e2 = 6.69437999014e-3
    N = 6378137.0 / math.sqrt(1 - e2 * math.sin(lat0) ** 2)
    expect = d[k] ** 2 / (2 * (N + 5000.0))              # course 90: the east prime-vertical radius
    assert abs(drop - expect) / expect <= 0.01, (drop, expect)


def test_coordinated_turn_radius_and_roll():
    """Given a 30 deg bank turn without wind, When generated, Then the radius of the window part in the local
    horizontal plane is V_a^2 / (g tan 30) to 1e-4 and the roll in the window equals the bank."""
    plan = level_plan(5.0)
    plan["segments"] = [{"kind": "level", "duration_s": 5.0}, {"kind": "turn", "duration_s": 40.0, "bank_deg": 30.0},
                        {"kind": "level", "duration_s": 5.0}]
    sv, segs, _c = _gen(plan)
    w0, w1 = segs[1]["window_s"]
    m = (sv.t_s >= w0 + 0.5) & (sv.t_s <= w1 - 0.5)
    p = sv.pos_m[m]
    # local horizontal plane at the window middle: fit a circle to the positions projected on it
    from radarsim.curvature import ellipsoid_normal_e
    n = ellipsoid_normal_e(p[len(p) // 2][None], FR)[0]
    e1 = np.cross(n, [0.0, 0.0, 1.0]) if abs(n[2]) < 0.99 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(n, np.cross(e1, n))
    e1 /= np.linalg.norm(e1)
    e2v = np.cross(n, e1)
    q = np.column_stack([p @ e1, p @ e2v])
    A = np.column_stack([2 * q[:, 0], 2 * q[:, 1], np.ones(len(q))])
    cx, cy, c = np.linalg.lstsq(A, (q ** 2).sum(1), rcond=None)[0]
    R = math.sqrt(c + cx * cx + cy * cy)
    expect = 100.0 ** 2 / (9.80665 * math.tan(math.radians(30.0)))
    assert abs(R / expect - 1.0) <= 1e-4, (R, expect)
    assert np.max(np.abs(sv.attitude_rad[m, 0] - math.radians(30.0))) <= 1e-12


def test_wind_crab_per_sample_and_climb_rate():
    """Given wind 10 m/s from 30 deg and a climb at 4 deg, When generated, Then each sample's crab equals
    asin(W_perp / (V_a cos gamma)) of that sample's track (<= 1e-9 rad) and the window climb rate is V_a sin gamma."""
    plan = level_plan(60.0, wind={"speed_mps": 10.0, "from_deg": 30.0})
    plan["segments"] = [{"kind": "climb", "duration_s": 60.0, "path_angle_deg": 4.0}]
    sv, segs, crab = _gen(plan)
    v = sv.vel_mps
    lat, lon, h = _geo(sv.pos_m)
    from radarsim.attitude import r_e_from_ned
    Rn = r_e_from_ned(sv.pos_m, FR)
    vn = np.einsum("kji,kj->ki", Rn, v)                       # E -> NED
    alpha = np.arctan2(vn[:, 1], vn[:, 0])
    gam = sv.attitude_rad[:, 1]
    wperp = 10.0 * np.sin(math.radians(30.0) - alpha)
    assert np.max(np.abs(crab - np.arcsin(wperp / (100.0 * np.cos(gam))))) <= 1e-9
    w0, w1 = segs[0]["window_s"]
    m = (sv.t_s > w0 + 1) & (sv.t_s < w1 - 1)
    hd = np.gradient(h, sv.t_s)[m]
    assert np.max(np.abs(hd - 100.0 * math.sin(math.radians(4.0)))) <= 1e-6


def test_segment_boundaries_continuous():
    """Given level -> turn -> climb -> level, When generated, Then position and velocity stay continuous across
    every boundary: each step matches the trapezoid of the two velocities (no jump beyond the curvature term)."""
    plan = level_plan(5.0, wind={"speed_mps": 8.0, "from_deg": 200.0})
    plan["segments"] = [{"kind": "level", "duration_s": 5.0},
                        {"kind": "turn", "duration_s": 20.0, "bank_deg": -20.0},
                        {"kind": "climb", "duration_s": 20.0, "path_angle_deg": 3.0},
                        {"kind": "level", "duration_s": 5.0}]
    sv, segs, _c = _gen(plan)
    dt = sv.t_s[1] - sv.t_s[0]
    step = np.diff(sv.pos_m, axis=0)
    trap = 0.5 * (sv.vel_mps[1:] + sv.vel_mps[:-1]) * dt
    acc = np.linalg.norm(np.diff(sv.vel_mps, axis=0), axis=1) / dt
    assert np.max(np.linalg.norm(step - trap, axis=1)) <= 1e-4          # trapezoid error a' dt^3 / 12
    assert np.max(acc) <= 9.80665 * math.tan(math.radians(20.0)) * 1.05 + 1.0
    for s in segs[1:]:
        k = int(round(s["t_start_s"] / dt))
        assert np.linalg.norm(step[k - 1] - step[k]) <= 1e-3 * dt * 100


def test_invalid_plans_rejected():
    """Given a bank of 45.1 deg, a missing segment duration, a geodetic and an E start together and an unknown
    field, When normalised, Then ConfigError with the field key and rule."""
    p = level_plan()
    p["segments"] = [{"kind": "turn", "duration_s": 30.0, "bank_deg": 45.1}]
    with pytest.raises(ConfigError) as e:
        normalize_flight_plan(p)
    assert e.value.key == "platform.flight_plan.segments[0].bank_deg" and e.value.violated_rule == "out_of_range"
    p["segments"] = [{"kind": "turn", "duration_s": 30.0, "bank_deg": 45.0}]
    normalize_flight_plan(p)
    p["segments"] = [{"kind": "level"}]
    with pytest.raises(ConfigError) as e:
        normalize_flight_plan(p)
    assert e.value.violated_rule == "missing_required"
    p = level_plan(start={"position_m": [0.0, 0.0], "lat_deg": 37.0, "h_m": 5000.0})
    with pytest.raises(ConfigError) as e:
        normalize_flight_plan(p)
    assert e.value.violated_rule == "conflicting_fields"
    p = level_plan(gusts=1)
    with pytest.raises(ConfigError) as e:
        normalize_flight_plan(p)
    assert e.value.violated_rule == "unknown_key"


def test_entry_exit_and_crab_limits():
    """Given a turn whose entry + exit (bank / roll rate twice) exceeds its duration, equals it, and winds giving a
    crab of 30 deg and just above, When generated, Then out_of_range, pass, pass, out_of_range."""
    p = level_plan()
    p["segments"] = [{"kind": "turn", "duration_s": 5.9, "bank_deg": 30.0}]          # 2 x 3 s at 10 deg/s
    with pytest.raises(ConfigError) as e:
        _gen(p)
    assert e.value.violated_rule == "out_of_range"
    p["segments"] = [{"kind": "turn", "duration_s": 6.0, "bank_deg": 30.0}]
    _gen(p)
    w30 = 70.0 * math.sin(math.radians(30.0))                  # 35 m/s crosswind on a 70 m/s air speed
    ok = level_plan(10.0, airspeed_mps=70.0, wind={"speed_mps": w30 * (1 - 1e-12), "from_deg": 180.0})
    _gen(ok)
    bad = level_plan(10.0, airspeed_mps=70.0, wind={"speed_mps": 70.0 * math.sin(math.radians(30.01)),
                                                  "from_deg": 180.0})
    with pytest.raises(ConfigError) as e:
        _gen(bad)
    assert e.value.violated_rule == "out_of_range"


def test_pulses_interpolate_flight_states():
    """Given LEVEL0, When IF-02 builds the PlatformState, Then the pulse positions equal the cubic Hermite of the
    generated samples to 1e-9 m and a plan shorter than the pulses is refused with the pulse time."""
    from radarsim.trajectory import build_platform_state, hermite_interpolate
    vc = validate_config(flight_config(level_plan()))
    ps = build_platform_state(vc)
    pos, _vel = hermite_interpolate(vc.derived.flight_states.states, ps.t_s)
    assert np.max(np.abs(pos - ps.pos_m)) <= 1e-9
    assert ps.source == "flight_plan"
    with pytest.raises(ConfigError) as e:
        validate_config(flight_config(level_plan(10.0)))                # the target is passed at t = 10 s
    assert "flight too short" in e.value.detail


# ---------------------------------------------------------------- 3-Gate review 2026-12-19 (A9)
def test_polar_latitude_error_carries_the_sample_time():
    """Given a 300 m/s northbound plan starting at 89.85 deg, When generated, Then TrajectoryError('polar latitude')
    with t_s the time of the step that reached the limit (not None)."""
    from radarsim.errors import TrajectoryError
    p = normalize_flight_plan({"start": {"lat_deg": 89.85, "lon_deg": 0.0, "h_m": 5000.0}, "course_deg": 0.0,
                               "airspeed_mps": 300.0, "segments": [{"kind": "level", "duration_s": 60.0}]})
    with pytest.raises(TrajectoryError) as e:
        generate_flight_plan(p, EnuFrame(89.85, 0.0, 0.0))
    assert "polar latitude" in str(e.value) and e.value.t_s is not None and 0.0 <= e.value.t_s <= 60.0
