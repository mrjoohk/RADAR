"""IF-03 sensor geometry (IR:REQ-005; UF-03-03 ~ UF-03-08)."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from radarsim.types import StateVectors

from irsim.config.validate import validate_ir_config
from irsim.errors import ConfigError, GeometryError
from irsim.geometry.camera import (camera_pose, frame_times, pixel_rays, platform_positions, project_points,
                                   select_up_reference, view_directions)
from irsim.geometry.frames import build_frame_set
from irsim.scenarios import GEOM_IR0_START_M, geom_ir0_config

UTC = timezone.utc
T0 = datetime(2026, 6, 21, 3, tzinfo=UTC)
PRESETS = ("SW0", "MW0", "LW0")


def _frames(preset, **kw):
    return build_frame_set(validate_ir_config(geom_ir0_config(preset, n_frames=3, frame_rate_hz=10.0, **kw)))


def test_frame_times_uniform_and_list():
    t, tu = frame_times(T0, t0_s=2.0, frame_rate_hz=10.0, n_frames=3)
    assert np.array_equal(t, [2.0, 2.1, 2.2]) and tu[1] == T0 + timedelta(seconds=2.1)
    t1, tu1 = frame_times(T0, t0_s=5.0, n_frames=1)
    assert np.array_equal(t1, [5.0]) and tu1 == (T0 + timedelta(seconds=5),)
    lst = [T0, T0 + timedelta(hours=1), T0 + timedelta(hours=3)]
    t2, tu2 = frame_times(T0, times_utc=lst)
    assert np.array_equal(t2, [0.0, 3600.0, 10800.0]) and tu2 == tuple(lst)
    with pytest.raises(ConfigError) as ei:
        frame_times(T0, times_utc=[T0, T0])
    assert (ei.value.key, ei.value.violated_rule) == ("sensor.frame.times_utc", "non_monotonic")
    with pytest.raises(ConfigError) as ei:
        frame_times(T0, n_frames=2)
    assert ei.value.violated_rule == "missing_required"


def test_pose_orthonormal_right_handed():
    for p in PRESETS:
        fs = _frames(p)
        for pose in fs.poses:
            R = pose.R_cam2enu
            assert np.linalg.norm(R.T @ R - np.eye(3)) <= 1e-12
            assert np.linalg.det(R) == pytest.approx(1.0, abs=1e-12)
            assert R[2, 0] == pytest.approx(0.0, abs=1e-15)          # r̂ horizontal with up = ẑ
            assert R[2, 1] > 0 or R[2, 2] < 0                          # d̂ has a downward image sense


def test_aim_point_projects_to_center():
    for p in PRESETS:
        fs = _frames(p)
        for pose in fs.poses:
            rc, ok = project_points(pose, [[0.0, 0.0, 0.0]])
            assert ok[0]
            assert abs(rc[0, 0] - (pose.ny - 1) / 2) <= 1e-9 and abs(rc[0, 1] - (pose.nx - 1) / 2) <= 1e-9
        los = -fs.pos_m[0]
        zen = math.degrees(math.acos(-los[2] / np.linalg.norm(los)))
        assert abs(zen - 45.0) <= 1e-9
        assert np.array_equal(fs.pos_m[0], GEOM_IR0_START_M)
        assert fs.pos_m[2, 1] == pytest.approx(20.0)                  # north at 100 m/s over 0.2 s
    rc, ok = project_points(fs.poses[0], np.empty((0, 3)))
    assert rc.shape == (0, 2) and ok.shape == (0,)
    behind = 2 * fs.poses[0].origin_m
    rc, ok = project_points(fs.poses[0], [behind, [np.nan, 0, 0]])
    assert not ok.any() and np.isnan(rc).all()


def test_project_ray_roundtrip():
    fs = _frames("MW0")
    pose = fs.poses[1]
    rng = np.random.default_rng(1)
    rc = np.column_stack([rng.uniform(-10, pose.ny + 10, 500), rng.uniform(-10, pose.nx + 10, 500)])
    d = pixel_rays(pose, rc)
    rc2, ok = project_points(pose, pose.origin_m + 1234.5 * d)
    assert ok.all() and np.max(np.abs(rc2 - rc)) <= 1e-9


def test_pixel_rays_unit_and_center_is_forward():
    pose = _frames("LW0").poses[0]
    grid = np.stack(np.meshgrid(np.arange(0, 512, 51.0), np.arange(0, 640, 63.0), indexing="ij"), axis=-1)
    d = pixel_rays(pose, grid)
    assert d.shape == grid.shape[:2] + (3,)
    assert np.allclose(np.linalg.norm(d, axis=-1), 1.0, atol=1e-15)
    c = pixel_rays(pose, [[(pose.ny - 1) / 2, (pose.nx - 1) / 2]])[0]
    assert np.allclose(c, pose.R_cam2enu[:, 2], atol=1e-15)
    assert pixel_rays(pose, np.empty((0, 2))).shape == (0, 3)
    assert np.isnan(pixel_rays(pose, [[np.nan, 0.0]])).all()
    far = pixel_rays(pose, [[0.0, 1e9]])[0]
    assert far @ pose.R_cam2enu[:, 2] > 0                              # stays in the front hemisphere
    # +col is camera right, +row is camera down
    right = pixel_rays(pose, [[(pose.ny - 1) / 2, pose.nx - 1.0]])[0] - c
    down = pixel_rays(pose, [[pose.ny - 1.0, (pose.nx - 1) / 2]])[0] - c
    assert right @ pose.R_cam2enu[:, 0] > 0 and down @ pose.R_cam2enu[:, 1] > 0


def test_select_up_reference_candidates_and_errors():
    # GEOM-IR0 side look: ẑ
    fs = _frames("MW0")
    assert np.array_equal(fs.up_ref, [0.0, 0.0, 1.0])
    # flyover: 3 km altitude, aim 30 km ahead, passes over the aim point (401 frames)
    t = np.linspace(0.0, 600.0, 401)
    pos = np.column_stack([np.zeros_like(t), -30000.0 + 100.0 * t, np.full_like(t, 3000.0)])
    f = view_directions(pos, np.zeros(3))
    assert np.max(np.abs(f[:, 2])) > 0.99 and np.max(np.abs(f[:, 1])) > 0.99
    up = select_up_reference(f, np.array([0.0, 100.0, 0.0]))
    assert np.allclose(up, [-1.0, 0.0, 0.0])
    poses = [camera_pose(p, np.zeros(3), up, 0.2, 15e-6, 640, 512) for p in pos[::50]]
    assert all(abs(np.linalg.det(q.R_cam2enu) - 1) < 1e-12 for q in poses)
    # horizontal heading for the second candidate: ẑ rejected but v̂_h fine
    f2 = np.array([[0.0, 0.0, -1.0], [1.0, 0.0, -1.0]]) / np.array([[1.0], [math.sqrt(2)]])
    assert np.allclose(select_up_reference(f2, np.array([0.0, 100.0, 0.0])), [0.0, 1.0, 0.0])
    with pytest.raises(GeometryError) as ei:
        select_up_reference(f2, np.zeros(3))
    assert ei.value.code == "undefined_roll"
    f3 = np.array([[0.0, 0.0, -1.0], [0.0, 1.0, 0.0], [1.0, 0.0, 0.0]])
    with pytest.raises(GeometryError) as ei:
        select_up_reference(f3, np.array([0.0, 100.0, 0.0]))
    assert ei.value.code == "no_stable_up_reference"
    with pytest.raises(GeometryError) as ei:
        select_up_reference(np.array([[np.nan, 0, 0]]), np.zeros(3))
    assert ei.value.code == "non_finite"
    with pytest.raises(GeometryError) as ei:
        camera_pose([0, 0, 3000.0], [0, 0, 2999.5], [0, 0, 1.0], 0.2, 15e-6, 640, 512)
    assert ei.value.code == "degenerate_pointing"


def test_platform_error_translation_and_heading_convention():
    t = np.array([0.0, 1.0])
    base = {"start_position_m": (0.0, 0.0, 3000.0), "speed_mps": 100.0}
    pos, vel = platform_positions({**base, "heading_rad": 0.0}, None, t)
    assert np.allclose(pos[1], [0.0, 100.0, 3000.0], atol=1e-9) and np.allclose(vel[0], [0, 100, 0], atol=1e-9)
    pos, _ = platform_positions({**base, "heading_rad": math.pi / 2}, None, t)
    assert np.allclose(pos[1], [100.0, 0.0, 3000.0], atol=1e-9)
    with pytest.raises(ConfigError) as ei:
        platform_positions({**base, "speed_mps": 20.0, "heading_rad": 0.0}, None, t)
    assert (ei.value.key, ei.value.violated_rule) == ("platform.speed_mps", "out_of_range")
    assert ei.value.__cause__ is not None
    ts = np.arange(0.0, 1.0, 0.01)
    sv = StateVectors(ts, np.column_stack([np.zeros_like(ts), 100 * ts, np.full_like(ts, 3000.0)]),
                      np.tile([0.0, 100.0, 0.0], (ts.size, 1)))
    with pytest.raises(GeometryError) as ei:
        platform_positions(None, sv, np.array([0.5, 2.0]))
    assert ei.value.t_s == 2.0 and ei.value.code == "trajectory_error"
    p1, _ = platform_positions(None, sv, np.array([0.5]))                 # K = 1
    assert p1.shape == (1, 3) and p1[0, 1] == pytest.approx(50.0)
    p1, _ = platform_positions({**base, "heading_rad": 0.0}, None, np.array([3.0]))
    assert np.array_equal(p1[0], [0.0, 0.0, 3000.0])
    with pytest.raises(ConfigError) as ei:
        platform_positions(None, None, t)
    assert ei.value.violated_rule == "missing_required"
    with pytest.raises(ConfigError) as ei:
        platform_positions({**base, "heading_rad": 0.0}, sv, t)
    assert ei.value.violated_rule == "conflicting_fields"


def test_fixed_geometry_replicates_first_time():
    a = _frames("MW0")
    b = build_frame_set(validate_ir_config(
        {**geom_ir0_config("MW0", n_frames=3, frame_rate_hz=10.0),
         "sensor": {**geom_ir0_config("MW0")["sensor"], "frame": {"n_frames": 3, "frame_rate_hz": 10.0,
                                                                  "geometry": "fixed"}}}))
    assert np.array_equal(b.pos_m[0], a.pos_m[0])
    for k in (1, 2):
        assert np.array_equal(b.pos_m[k], b.pos_m[0])
        assert np.array_equal(b.poses[k].R_cam2enu, b.poses[0].R_cam2enu)
    assert b.t_utc != a.t_utc[:1] * 3                                     # times still advance


def test_build_frame_set_lengths_consistent():
    fs = _frames("SW0")
    assert fs.k == 3 and fs.pos_m.shape == (3, 3) and len(fs.poses) == len(fs.suns) == len(fs.t_utc) == 3
    assert not any(s.below_horizon for s in fs.suns)
    cfg = geom_ir0_config("SW0", n_frames=3, frame_rate_hz=10.0)
    cfg["solar"] = {"enabled": False}
    off = build_frame_set(validate_ir_config(cfg))
    assert all(s.below_horizon for s in off.suns)
    assert off.suns[0].zenith_rad == fs.suns[0].zenith_rad                 # angles kept
    night = geom_ir0_config("LW0")
    night["scene"]["time_utc"] = "2026-06-21T15:00:00Z"
    assert build_frame_set(validate_ir_config(night)).suns[0].below_horizon
