"""UF-02-01 .. UF-02-06 (IF-02 platform trajectory)."""
import dataclasses
import math

import numpy as np
import pytest

from radarsim.config import validate_config
from radarsim.errors import ConfigError, TrajectoryError
from radarsim.scenarios import geom0_config
from radarsim.trajectory import (build_platform_state, check_state_vectors, hermite_interpolate, make_pulse_times,
                                 recheck_geometry, straight_line_trajectory)
from radarsim.types import EnuFrame, StateVectors

G = 9.80665


def curved_path(t):
    """Analytic path with |a| <= 1 g and |jerk| <= 1 g/s: x = v t, y = A sin(w t), z = h + A cos(w t)/2."""
    v, A, w = 120.0, 9.0, 1.0  # a = A w^2 = 9 m/s^2, jerk = A w^3 = 9 m/s^3
    pos = np.column_stack([v * t, 5000.0 + A * np.sin(w * t), 5000.0 + 0.5 * A * np.cos(w * t)])
    vel = np.column_stack([np.full_like(t, v), A * w * np.cos(w * t), -0.5 * A * w * np.sin(w * t)])
    return pos, vel


def test_pulse_times_exact_spacing():
    t = make_pulse_times(500.0, 10, -1.0)
    assert np.array_equal(t, -1.0 + np.arange(10) / 500.0)
    big = make_pulse_times(1000.0, 10 ** 6, 1e4)
    k = np.array([0, 1, 999_999])
    assert np.array_equal(big[k], 1e4 + k / 1000.0)  # direct formula, no accumulated rounding
    assert np.all(np.diff(big) > 0)


def test_pulse_times_reject_invalid():
    with pytest.raises(ConfigError) as ei:
        make_pulse_times(500.0, 1, 0.0)
    assert (ei.value.key, ei.value.violated_rule) == ("platform.n_pulses", "min_pulses")
    for prf in (0.0, -1.0, math.inf):
        with pytest.raises(ConfigError) as ei:
            make_pulse_times(prf, 4, 0.0)
        assert ei.value.violated_rule == "non_positive_prf"


def test_straight_line_matches_closed_form():
    t = np.linspace(0.0, 2.0, 5)
    h = math.radians(30.0)
    pos, vel = straight_line_trajectory([10.0, 20.0, 3000.0], 150.0, h, t)
    u = np.array([math.cos(h), math.sin(h), 0.0])
    assert np.allclose(pos, np.array([10.0, 20.0, 3000.0]) + 150.0 * t[:, None] * u, atol=1e-9)
    assert np.allclose(vel, 150.0 * u) and vel.shape == (5, 3)
    p2, _ = straight_line_trajectory([0, 0, 1000.0], 60.0, h + 4 * math.pi, t[:2])  # heading not normalised
    assert np.allclose(p2[1], [60.0 * 0.5 * math.cos(h), 60.0 * 0.5 * math.sin(h), 1000.0])


def test_straight_line_rejects_out_of_range_speed():
    with pytest.raises(ConfigError) as ei:
        straight_line_trajectory([0, 0, 5000.0], 40.0, 0.0, np.zeros(2))
    assert ei.value.violated_rule == "out_of_range"
    with pytest.raises(ConfigError) as ei:
        straight_line_trajectory([0, 0, 400.0], 100.0, 0.0, np.zeros(2))
    assert ei.value.violated_rule == "altitude_out_of_range"


def test_state_vectors_reject_non_monotonic():
    t = np.array([0.0, 0.01, 0.01, 0.02])
    p, v = curved_path(t)
    with pytest.raises(TrajectoryError) as ei:
        check_state_vectors(StateVectors(t, p, v))
    assert ei.value.t_s == 0.01
    with pytest.raises(TrajectoryError):
        check_state_vectors(StateVectors(t[:1], p[:1], v[:1]))  # M < 2


def test_state_vectors_reject_low_rate_gap():
    t = np.array([0.0, 0.02, 0.05, 0.07])
    p, v = curved_path(t)
    with pytest.raises(TrajectoryError) as ei:
        check_state_vectors(StateVectors(t, p, v))
    assert ei.value.t_s == 0.02


def test_state_vectors_reject_non_finite_and_speed():
    t = np.arange(5) * 0.02
    p, v = curved_path(t)
    p[3, 1] = np.nan
    with pytest.raises(TrajectoryError) as ei:
        check_state_vectors(StateVectors(t, p, v))
    assert ei.value.t_s == pytest.approx(0.06)
    p, v = curved_path(t)
    v[2] = [400.0, 0, 0]
    with pytest.raises(TrajectoryError) as ei:
        check_state_vectors(StateVectors(t, p, v))
    assert ei.value.t_s == pytest.approx(0.04)


def test_hermite_error_below_0p1mm_on_curved_path():
    ts = np.arange(0, 201) * 0.02  # 50 Hz, 4 s
    p, v = curved_path(ts)
    sv = check_state_vectors(StateVectors(ts, p, v))
    tq = 0.1 + np.arange(1800) / 500.0  # PRF 500 Hz
    pq, vq = hermite_interpolate(sv, tq)
    pt, vt = curved_path(tq)
    assert np.max(np.linalg.norm(pq - pt, axis=1)) <= 1e-4
    assert np.max(np.linalg.norm(vq - vt, axis=1)) < 1e-2


def test_hermite_no_extrapolation():
    ts = np.arange(0, 11) * 0.02
    p, v = curved_path(ts)
    sv = check_state_vectors(StateVectors(ts, p, v))
    with pytest.raises(TrajectoryError) as ei:
        hermite_interpolate(sv, np.array([0.1, 0.19, 0.2001, 0.3]))
    assert ei.value.t_s == pytest.approx(0.2001)


def test_hermite_exact_at_knots():
    ts = np.arange(0, 11) * 0.02
    p, v = curved_path(ts)
    sv = check_state_vectors(StateVectors(ts, p, v))
    pq, vq = hermite_interpolate(sv, ts)
    assert np.array_equal(pq, p) and np.array_equal(vq, v)


def _external_cfg(**kw):
    cfg = geom0_config("X", extra={"platform": {"mode": "external", "n_pulses": 64}})
    cfg["platform"].update(kw)
    return cfg


def _sv_for(vc, pad=0.5):
    d = vc.derived
    ts = np.arange(d.t0_pulse_s - pad, d.t0_pulse_s + d.n_pulses / vc["radar.prf_hz"] + pad, 0.02)
    pos = np.column_stack([100.0 * ts, np.full_like(ts, 5000.0), np.full_like(ts, 5000.0)])
    vel = np.tile([100.0, 0.0, 0.0], (ts.size, 1))
    return StateVectors(ts, pos, vel)


def test_geometry_recheck_detects_window_exit():
    vc = validate_config(geom0_config("X", extra={"platform": {"n_pulses": 64}}))
    p = np.tile([0.0, 5000.0, 5000.0], (64, 1))
    v = np.tile([100.0, 0.0, 0.0], (64, 1))
    assert recheck_geometry(p, v, vc) is True
    p2 = p.copy()
    p2[40, 1] += 200.0  # one pulse 200 m further away: scene leaves the fixed receive window
    with pytest.raises(ConfigError) as ei:
        recheck_geometry(p2, v, vc)
    assert (ei.value.key, ei.value.violated_rule) == ("processing.receive_window", "scene_outside_window")
    assert "40" in ei.value.detail


def test_geometry_recheck_detects_prf_violation():
    vc = validate_config(geom0_config("X", extra={"platform": {"n_pulses": 64}}))
    p = np.tile([0.0, 5000.0, 5000.0], (64, 1))
    v = np.tile([100.0, 0.0, 0.0], (64, 1))
    v[10] = [180.0, 0.0, 0.0]  # instantaneous speed raises the Doppler bandwidth above PRF/1.2
    with pytest.raises(ConfigError) as ei:
        recheck_geometry(p, v, vc)
    assert (ei.value.key, ei.value.violated_rule) == ("radar.prf_hz", "prf_below_doppler_bandwidth")


def test_build_rejects_ambiguous_or_missing_source(tmp_path):
    vc = validate_config(_external_cfg())
    with pytest.raises(ConfigError) as ei:
        build_platform_state(vc, None)
    assert ei.value.violated_rule == "missing_source"
    sv = _sv_for(vc)
    np.savez(tmp_path / "sv.npz", t_s=sv.t_s, pos_m=sv.pos_m, vel_mps=sv.vel_mps)
    vc2 = validate_config(_external_cfg(external={"source": str(tmp_path / "sv.npz")}))
    with pytest.raises(ConfigError) as ei:
        build_platform_state(vc2, sv)
    assert ei.value.violated_rule == "ambiguous_source"
    assert build_platform_state(vc2, None).source == "external"
    vc3 = validate_config(geom0_config("X", extra={"platform": {"n_pulses": 64}}))
    with pytest.raises(ConfigError) as ei:
        build_platform_state(vc3, sv)
    assert ei.value.violated_rule == "unexpected_state_vectors"


def test_build_returns_frozen_state_with_frame():
    vc = validate_config(geom0_config("X", extra={"frame": {"lat0_deg": 36.5, "lon0_deg": 127.25, "h0_m": 50.0},
                                                  "platform": {"n_pulses": 64}}))
    ps = build_platform_state(vc)
    assert ps.frame == EnuFrame(36.5, 127.25, 50.0) and ps.source == "straight_line"
    assert ps.t_s.shape == (64,) and ps.pos_m.shape == (64, 3) and ps.pos_m.dtype == np.float64
    with pytest.raises(dataclasses.FrozenInstanceError):
        ps.source = "x"
    with pytest.raises(ValueError):
        ps.pos_m[0, 0] = 1.0
    mid = ps.pos_m[np.argmin(np.abs(ps.t_s))]
    assert np.allclose(mid[1:], [5000.0, 5000.0])


# ---------------------------------------------------------------- P1-2 (2026-12-07)
def test_geometry_recheck_face_incidence_validity_on_real_track():
    from radarsim.config.validate import nominal_positions
    from radarsim.trajectory import _recheck_face_incidence
    d = math.radians(20.0)              # face tilted away from the radar (+y): theta_loc ~ 45 + 20 degrees
    c, s = math.cos(d), math.sin(d)
    poly = [[-5.0, -5 * c, -5 * s], [5.0, -5 * c, -5 * s], [5.0, 5 * c, 5 * s], [-5.0, 5 * c, 5 * s]]
    face = {"id": "f", "kind": "surface", "polygon_m": poly, "density": 10,
            "scattering": {"model": "spm", "rms_height_m": 1e-3, "corr_length_m": 10e-3, "correlation": "gaussian"},
            "material": {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}}
    cfg = geom0_config("X", targets=[face], extra={"radar": {"polarization": "VV"}})
    vc = validate_config(cfg)
    lo, hi = vc.derived.face_incidence_rad["f"]
    assert 60.0 < math.degrees(hi) < 70.0
    # the nominal straight track gives the IF-01 result (passes)
    pos, _, _ = nominal_positions(vc.values, vc.derived.n_pulses)
    vel = np.tile([100.0, 0.0, 0.0], (len(pos), 1))
    assert recheck_geometry(pos, vel, vc) is True
    # an actual track 2 km lower sees the face beyond 70 degrees
    low = pos - np.array([0.0, 0.0, 2000.0])
    with pytest.raises(ConfigError) as ei:
        _recheck_face_incidence(low, vc)
    assert (ei.value.key, ei.value.violated_rule) == ("scene.targets[0].scattering", "model_out_of_validity")
    assert "f" in ei.value.detail
    # no scattering face: no extra check
    vc0 = validate_config(geom0_config("X"))
    _recheck_face_incidence(low, vc0)


def test_mesh_vertices_checked_against_receive_window():
    """P1-1 (UF-02-05): an external track that moves the mesh out of the receive window is refused."""
    import numpy as np
    import pytest
    from radarsim.config import validate_config
    from radarsim.errors import ConfigError
    from radarsim.scenarios import box0_building, mesh_config
    from radarsim.trajectory import build_platform_state, recheck_geometry
    vc = validate_config(mesh_config([box0_building("b")], {"max_order": 1}))
    ps = build_platform_state(vc, None)
    assert recheck_geometry(ps.pos_m, ps.vel_mps, vc)
    with pytest.raises(ConfigError) as ei:
        recheck_geometry(np.asarray(ps.pos_m) + [0.0, 50.0, 0.0], ps.vel_mps, vc)
    assert ei.value.violated_rule == "scene_outside_window"


def test_recheck_includes_geo_scene(tmp_path):
    """The actual-trajectory recheck sees the expanded geo scene: a far trajectory leaves the buildings outside the
    receive window and is refused, the nominal one passes."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p14_support import geo_config, small_geo
    from radarsim.trajectory import recheck_geometry
    vc = validate_config(geo_config(small_geo(tmp_path), aperture_fraction=0.25, h0=40.0))
    ps = build_platform_state(vc, None)
    assert recheck_geometry(ps.pos_m, ps.vel_mps, vc)
    with pytest.raises(ConfigError):
        recheck_geometry(ps.pos_m + np.array([0.0, 400.0, 0.0]), ps.vel_mps, vc)


# ---------------------------------------------------------------- P1-5 (2026-12-17)
def test_bragg_incidence_rechecked_on_real_track():
    """UF-02-05 P1-5: a bragg_wind face is rechecked on the actual track against [20, 70] deg."""
    from radarsim.config.validate import nominal_positions
    from radarsim.trajectory import _recheck_face_incidence
    sea = {"id": "sea", "kind": "surface", "polygon_m": [[-5.0, -5.0], [5.0, -5.0], [5.0, 5.0], [-5.0, 5.0]],
           "density": 10, "scattering": {"model": "bragg_wind", "u10_m_s": 8.0, "wind_dir_deg": 30.0},
           "material": {"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}}}
    vc = validate_config(geom0_config("X", targets=[sea], extra={"radar": {"polarization": "VV"}}))
    pos, _, _ = nominal_positions(vc.values, vc.derived.n_pulses)
    _recheck_face_incidence(pos, vc)                                   # nominal track: passes
    high = pos + np.array([0.0, 0.0, 15000.0])                        # incidence ~ 15 deg on the actual track
    with pytest.raises(ConfigError) as ei:
        _recheck_face_incidence(high, vc)
    assert (ei.value.key, ei.value.violated_rule) == ("scene.targets[0].scattering", "model_out_of_validity")


def test_volume_ground_rechecked_on_actual_trajectory():
    """UF-02-05 P1-5 (3-Gate 2026-12-18): the bragg ground of a kind volume target is rechecked on the actual trajectory
    like a bragg surface; the key names the ground."""
    import copy
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p15_support import WATER0, look_config, volume_target
    from radarsim.config import validate_config
    from radarsim.trajectory import _recheck_face_incidence
    ground = {"surface": "rough", "density": 10, "scattering": copy.deepcopy(WATER0["scattering"]),
              "material": copy.deepcopy(WATER0["material"])}
    vc = validate_config(look_config(45.0, [volume_target(half=40.0, ground=ground)], 60.0))
    pos = np.array([[0.0, 400.0, 5000.0], [10.0, 400.0, 5000.0]])          # theta_loc ~ 5 deg
    with pytest.raises(ConfigError) as e:
        _recheck_face_incidence(pos, vc)
    assert e.value.violated_rule == "model_out_of_validity" and e.value.key == "scene.targets[0].ground.scattering"


# ---------------------------------------------------------------- P2-1 (2026-12-18): UF-02-06 optional fields
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import FRAME, flight_config, level_plan  # noqa: E402


def test_build_flight_plan_state_fields():
    """Given LEVEL0 with body_fixed pointing, When the PlatformState is built, Then source is flight_plan, the pulse
    attitude is the SLERP of the generated attitude, antenna_axes are [K,3,3] unit rows and aperture_ref is the
    unit mean horizontal direction (z = 0, near +x for a course of 90 deg)."""
    vc = validate_config(flight_config(level_plan()))
    ps = build_platform_state(vc)
    K = ps.n_pulses
    assert ps.source == "flight_plan"
    assert ps.attitude_rad.shape == (K, 3) and ps.antenna_axes.shape == (K, 3, 3)
    assert np.allclose(np.linalg.norm(ps.antenna_axes, axis=2), 1.0, atol=1e-12)
    assert ps.aperture_ref[2] == 0.0 and np.linalg.norm(ps.aperture_ref) == pytest.approx(1.0, abs=1e-15)
    assert ps.aperture_ref[0] > 0.9999
    assert 0.0 <= math.degrees(ps.attitude_rad[0, 2]) < 360.0
    vcv = validate_config(flight_config(level_plan(), antenna="velocity"))
    psv = build_platform_state(vcv)
    assert psv.antenna_axes is None and psv.aperture_ref is not None and psv.attitude_rad is not None


def _ext_cfg(antenna):
    return geom0_config("X", extra={"platform": {"mode": "external", "attitude": {"antenna": antenna}},
                                    "frame": FRAME})


def _sv(vc, attitude):
    d = vc.derived
    t = np.arange(d.t0_pulse_s - 0.2, d.t0_pulse_s + d.n_pulses / 300.0 + 0.2, 0.01)
    pos = np.column_stack([100.0 * t, np.full_like(t, 5000.0), np.full_like(t, 5000.0)])
    vel = np.tile([100.0, 0.0, 0.0], (t.size, 1))
    att = np.column_stack([0 * t, 0 * t, np.full_like(t, math.radians(90.0))]) if attitude else None
    return StateVectors(t, pos, vel, att)


def test_api_vectors_without_attitude_rejected_for_pointing():
    """Given external body_fixed pointing and API state vectors without attitude, When IF-02 runs, Then
    ConfigError(platform.attitude.antenna, missing_required); with attitude the axes are built."""
    vc = validate_config(_ext_cfg("body_fixed"))
    with pytest.raises(ConfigError) as e:
        build_platform_state(vc, _sv(vc, False))
    assert e.value.key == "platform.attitude.antenna" and e.value.violated_rule == "missing_required"
    ps = build_platform_state(vc, _sv(vc, True))
    assert ps.antenna_axes is not None and ps.aperture_ref is not None


def test_velocity_mode_keeps_optional_fields_none():
    """Given straight_line, external ENU without attitude and external with attitude under velocity pointing, When
    IF-02 runs, Then antenna_axes and aperture_ref stay None (and attitude only records the columns), and the
    pulse positions equal the run without attitude columns bit for bit."""
    vc0 = validate_config(geom0_config("X"))
    ps0 = build_platform_state(vc0)
    assert ps0.attitude_rad is None and ps0.antenna_axes is None and ps0.aperture_ref is None
    vc = validate_config(_ext_cfg("velocity"))
    a = build_platform_state(vc, _sv(vc, False))
    b = build_platform_state(vc, _sv(vc, True))
    assert a.attitude_rad is None and b.attitude_rad is not None
    assert b.antenna_axes is None and b.aperture_ref is None
    assert a.pos_m.tobytes() == b.pos_m.tobytes() and a.vel_mps.tobytes() == b.vel_mps.tobytes()
