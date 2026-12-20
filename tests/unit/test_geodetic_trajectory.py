"""REQ-050 / UF-02-07 convert_external_states, UF-02-03 checks after conversion, UF-02-10 interpolate_attitude."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import FRAME  # noqa: E402

from radarsim.attitude import (convert_external_states, euler_zyx, interpolate_attitude, mount_vectors,  # noqa: E402
                               r_ecef_from_ned)
from radarsim.calibration.geodesy import convert_enu_geodetic, geodetic_to_ecef  # noqa: E402
from radarsim.errors import ConfigError, TrajectoryError  # noqa: E402
from radarsim.evaluation.platform_ref import ecef_to_geodetic_ref, ecef_to_enu_ref  # noqa: E402
from radarsim.trajectory import check_state_vectors  # noqa: E402
from radarsim.types import EnuFrame, StateVectors  # noqa: E402

FR = EnuFrame(FRAME["lat0_deg"], FRAME["lon0_deg"], FRAME["h0_m"])


def _enu_track(n=200, dt=0.01):
    t = np.arange(n) * dt
    pos = np.column_stack([100.0 * t - 1000.0, 5000.0 + 2.0 * np.sin(0.5 * t), 5000.0 + 0.3 * t])
    vel = np.column_stack([np.full(n, 100.0), 1.0 * np.cos(0.5 * t), np.full(n, 0.3)])
    return t, pos, vel


def test_ecef_and_geodetic_match_enu_samples():
    """Given one track written as ENU, ECEF and geodetic (NED velocity), When converted to E, Then positions agree
    to 1e-8 m and velocities to 1e-9 m/s (independent ECEF -> E of UF-08-47 for the ECEF file)."""
    t, pos, vel = _enu_track()
    e = convert_external_states({"t_s": t, "pos_m": pos, "vel_mps": vel}, FR)
    R = np.array([[-math.sin(math.radians(127.0)), math.cos(math.radians(127.0)), 0.0],
                  [-math.sin(math.radians(37.5)) * math.cos(math.radians(127.0)),
                   -math.sin(math.radians(37.5)) * math.sin(math.radians(127.0)), math.cos(math.radians(37.5))],
                  [math.cos(math.radians(37.5)) * math.cos(math.radians(127.0)),
                   math.cos(math.radians(37.5)) * math.sin(math.radians(127.0)), math.sin(math.radians(37.5))]])
    o = geodetic_to_ecef(37.5, 127.0, 0.0)
    X, V = o + pos @ R, vel @ R
    c = convert_external_states({"t_s": t, "frame": np.array("ecef"), "pos_m": X, "vel_mps": V}, FR)
    assert np.max(np.abs(c.pos_m - pos)) <= 1e-8 and np.max(np.abs(c.vel_mps - vel)) <= 1e-9
    assert np.max(np.abs(ecef_to_enu_ref(X, FRAME) - pos)) <= 1e-8
    lat, lon, h = ecef_to_geodetic_ref(X)
    Rn = r_ecef_from_ned(lat, lon)
    vn = np.einsum("kji,kj->ki", Rn, V)
    g = convert_external_states({"t_s": t, "frame": np.array("geodetic"), "lat_deg": np.degrees(lat),
                                 "lon_deg": np.degrees(lon), "h_m": h, "vel_ned_mps": vn}, FR)
    assert np.max(np.abs(g.pos_m - pos)) <= 1e-8 and np.max(np.abs(g.vel_mps - vel)) <= 1e-9
    assert (c.frame_in, g.frame_in, e.frame_in) == ("ecef", "geodetic", "enu")


def test_frame_and_attitude_column_errors():
    """Given frame utm, a geodetic file without vel_ned_mps, two of three attitude columns and a short column, When
    converted, Then invalid_choice, missing_required, missing_required (named columns), shape_mismatch."""
    t, pos, vel = _enu_track(10)
    with pytest.raises(ConfigError) as e:
        convert_external_states({"t_s": t, "frame": np.array("utm"), "pos_m": pos, "vel_mps": vel}, FR)
    assert e.value.violated_rule == "invalid_choice" and "utm" in e.value.detail
    with pytest.raises(ConfigError) as e:
        convert_external_states({"t_s": t, "frame": np.array("geodetic"), "lat_deg": t, "lon_deg": t, "h_m": t}, FR)
    assert e.value.violated_rule == "missing_required" and "vel_ned_mps" in e.value.detail
    with pytest.raises(ConfigError) as e:
        convert_external_states({"t_s": t, "pos_m": pos, "vel_mps": vel, "roll_deg": t, "yaw_deg": t}, FR)
    assert e.value.violated_rule == "missing_required" and "roll_deg, pitch_deg, yaw_deg" in e.value.detail
    with pytest.raises(ConfigError) as e:
        convert_external_states({"t_s": t, "pos_m": pos[:5], "vel_mps": vel}, FR)
    assert e.value.violated_rule == "shape_mismatch"


def test_enu_without_frame_is_bitwise_unchanged():
    """Given an ENU file without frame and attitude columns, When converted, Then the same array objects come back
    and attitude_rad is None (the P1-5 external path)."""
    t, pos, vel = _enu_track(10)
    s = convert_external_states({"t_s": t, "pos_m": pos, "vel_mps": vel}, FR)
    assert s.pos_m is pos and s.vel_mps is vel and s.t_s is t and s.attitude_rad is None
    assert StateVectors(t, pos, vel).to_bytes() == s.to_bytes()


def test_speed_altitude_checks_after_conversion():
    """Given a geodetic file whose E speed is 45 m/s, and one with NaN height, When checked after conversion,
    Then TrajectoryError at the first sample, and at the NaN sample's time."""
    t, pos, vel = _enu_track(20)
    X = convert_enu_geodetic(pos, FR, "to_geodetic")
    slow = convert_external_states({"t_s": t, "frame": np.array("geodetic"), "lat_deg": X[:, 0], "lon_deg": X[:, 1],
                                    "h_m": X[:, 2], "vel_ned_mps": np.tile([0.0, 45.0, 0.0], (20, 1))}, FR)
    with pytest.raises(TrajectoryError) as e:
        check_state_vectors(slow)
    assert e.value.t_s == 0.0
    h = X[:, 2].copy()
    h[7] = np.nan
    bad = convert_external_states({"t_s": t, "frame": np.array("geodetic"), "lat_deg": X[:, 0], "lon_deg": X[:, 1],
                                   "h_m": h, "vel_ned_mps": np.tile([0.0, 100.0, 0.0], (20, 1))}, FR)
    with pytest.raises(TrajectoryError) as e:
        check_state_vectors(bad)
    assert e.value.t_s == pytest.approx(t[7])


def test_attitude_limits_checked_on_samples():
    """Given attitude columns with a 61 deg roll sample and with an inf pitch, When the state vectors are checked,
    Then TrajectoryError at that sample's time."""
    t, pos, vel = _enu_track(20)
    att = np.zeros((20, 3))
    att[5, 0] = math.radians(61.0)
    with pytest.raises(TrajectoryError) as e:
        check_state_vectors(StateVectors(t, pos, vel, att))
    assert e.value.t_s == pytest.approx(t[5]) and "roll" in e.value.detail
    att = np.zeros((20, 3))
    att[9, 1] = np.inf
    with pytest.raises(TrajectoryError) as e:
        check_state_vectors(StateVectors(t, pos, vel, att))
    assert e.value.t_s == pytest.approx(t[9])
    att = np.zeros((20, 3))
    att[:, 0] = math.radians(60.0)
    att[:, 1] = math.radians(-30.0)
    assert check_state_vectors(StateVectors(t, pos, vel, att)).attitude_rad is not None


def test_slerp_attitude_boresight_within_1e_4_rad():
    """Given sinusoidal attitude sampled at 50 Hz (ATT0 motion), When SLERP gives the pulse attitude, Then the
    body-fixed line of sight is within 1e-4 rad of the exact attitude's."""
    ts = np.arange(0.0, 6.0, 0.02)
    tk = np.arange(0.5, 5.5, 1 / 300)

    def att(t):
        return np.column_stack([np.radians(3 + 2 * np.sin(2 * np.pi * 0.2 * t)), np.full_like(t, np.radians(0.5)),
                                np.radians(90 + 0.5 * np.sin(2 * np.pi * 0.1 * t))])
    ai = interpolate_attitude(att(ts), ts, tk)
    b, _a, _e = mount_vectors(math.radians(45.0), 0.0, "right")
    d1 = euler_zyx(ai) @ b
    d0 = euler_zyx(att(tk)) @ b
    ang = np.arccos(np.clip(np.einsum("ki,ki->k", d1, d0), -1, 1))
    assert np.max(ang) <= 1e-4
    ex = interpolate_attitude(att(ts), ts, ts[[3, 10]])
    assert np.max(np.abs(ex - att(ts[[3, 10]]))) <= 1e-15


def test_attitude_limits_raise_with_time():
    """Given a 70 deg roll sample between two pulses and a pulse outside the samples, When interpolated, Then
    TrajectoryError at the first pulse beyond 60 deg ("roll limit") and at the outside pulse."""
    ts = np.array([0.0, 1.0, 2.0])
    a = np.zeros((3, 3))
    a[1, 0] = math.radians(70.0)
    tk = np.linspace(0.0, 2.0, 21)
    with pytest.raises(TrajectoryError) as e:
        interpolate_attitude(a, ts, tk)
    assert "roll" in e.value.detail and e.value.t_s == pytest.approx(0.9)
    with pytest.raises(TrajectoryError) as e:
        interpolate_attitude(np.zeros((3, 3)), ts, np.array([0.5, 2.5]))
    assert e.value.t_s == 2.5
    with pytest.raises(TrajectoryError):
        interpolate_attitude(np.zeros((1, 3)), ts[:1], np.array([0.0]))


def test_yaw_continuous_across_360():
    """Given yaw samples 358, 359, 1, 3 deg, When interpolated, Then the short arc is taken and the output yaw is
    continuous (359 -> 361 deg) in the source's 2 pi reference."""
    ts = np.arange(4.0)
    a = np.zeros((4, 3))
    a[:, 2] = np.radians([358.0, 359.0, 1.0, 3.0])
    tk = np.linspace(0.0, 3.0, 31)
    y = np.degrees(interpolate_attitude(a, ts, tk)[:, 2])
    assert np.all(np.diff(y) > 0) and np.max(np.diff(y)) < 0.3
    assert y[0] == pytest.approx(358.0) and y[-1] == pytest.approx(363.0)
    assert y[np.argmin(np.abs(tk - 1.5))] == pytest.approx(360.0, abs=1e-9)


# ---------------------------------------------------------------- 3-Gate review 2026-12-19 (A5)
def test_legacy_npz_with_an_extra_object_field_still_loads(tmp_path):
    """Given a P1-5 style npz (t_s, pos_m, vel_mps) with an extra object-dtype field and no P2-1 field, When it is
    read, Then the same StateVectors arrays as before P2-1 (only the three fields are read)."""
    from radarsim.trajectory import _load_npz
    t = np.arange(100) / 100.0
    pos = np.column_stack([100 * t, np.full(100, 5000.0), np.full(100, 5000.0)])
    vel = np.tile([100.0, 0.0, 0.0], (100, 1))
    p = tmp_path / "legacy.npz"
    np.savez(p, t_s=t, pos_m=pos, vel_mps=vel, meta=np.array({"note": "recorder"}, dtype=object))
    sv = _load_npz(str(p))
    assert np.array_equal(sv.t_s, t) and np.array_equal(sv.pos_m, pos) and np.array_equal(sv.vel_mps, vel)
    assert sv.attitude_rad is None and sv.frame_in == "enu"
