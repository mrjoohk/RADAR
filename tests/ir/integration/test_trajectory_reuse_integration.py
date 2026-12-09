"""radarsim trajectory reuse through IF-03 (IR:REQ-005; UF-03-07, UF-03-08 chain)."""
from __future__ import annotations

import numpy as np

from radarsim.types import StateVectors

from irsim.config.validate import validate_ir_config
from irsim.geometry.camera import project_points
from irsim.geometry.frames import build_frame_set
from irsim.scenarios import geom_ir0_config


def test_straight_vs_state_vectors_within_0p1mm():
    cfg = geom_ir0_config("MW0", n_frames=20, frame_rate_hz=7.0)
    a = build_frame_set(validate_ir_config(cfg))
    ts = np.arange(0.0, 3.5, 0.01)                               # 100 Hz
    sv = StateVectors(ts, np.column_stack([np.full_like(ts, -3000.0), 100.0 * ts, np.full_like(ts, 3000.0)]),
                      np.tile([0.0, 100.0, 0.0], (ts.size, 1)))
    cfg_sv = geom_ir0_config("MW0", n_frames=20, frame_rate_hz=7.0)
    cfg_sv.pop("platform")
    b = build_frame_set(validate_ir_config(cfg_sv, state_vectors=sv), state_vectors=sv)
    assert np.max(np.abs(a.pos_m - b.pos_m)) <= 1e-4
    for pa, pb in zip(a.poses, b.poses):
        assert np.max(np.abs(pa.R_cam2enu - pb.R_cam2enu)) <= 1e-9


def test_frame_set_geom_ir0_aim_at_center():
    for preset in ("SW0", "MW0", "LW0"):
        fs = build_frame_set(validate_ir_config(geom_ir0_config(preset, n_frames=3, frame_rate_hz=10.0)))
        for pose in fs.poses:
            rc, ok = project_points(pose, [[0.0, 0.0, 0.0]])
            assert ok[0] and np.max(np.abs(rc[0] - [(pose.ny - 1) / 2, (pose.nx - 1) / 2])) <= 1e-9
