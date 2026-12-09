"""UF-03-08 build_frame_set — frame times, positions, poses and sun states."""
from __future__ import annotations

import dataclasses

import numpy as np

from radarsim.trace import traced
from radarsim.types import StateVectors

from ..config.validate import frame_base_time, frame_kwargs, platform_dict
from ..types import FrameSet, ValidatedIrConfig
from .camera import camera_pose, frame_times, platform_positions, select_up_reference, view_directions
from .solar import solar_position


@traced("irsim.geometry.build_frame_set")
def build_frame_set(validated: ValidatedIrConfig, state_vectors: StateVectors | None = None) -> FrameSet:
    """UF-03-03 → UF-03-07 → one select_up_reference → per-frame pose and sun (UF-03-08).

    solar.enabled = false marks every sun below the horizon; angles are kept.
    """
    n = validated.values
    g = validated.get
    t_s, t_utc = frame_times(frame_base_time(n), **frame_kwargs(n))
    pos, vel = platform_positions(platform_dict(n), state_vectors, t_s, g("sensor.frame.geometry"))
    aim = np.asarray(g("sensor.aim_point_m"), dtype=np.float64)
    up = select_up_reference(view_directions(pos, aim), vel[0])
    focal, pitch = g("sensor.optics.focal_mm"), g("sensor.fpa.pitch_um")
    nx, ny = g("sensor.fpa.nx"), g("sensor.fpa.ny")
    lat, lon = g("scene.origin.lat_deg"), g("scene.origin.lon_deg")
    p_hpa, t_c = g("solar.pressure_hpa"), g("solar.temp_c")
    enabled = bool(g("solar.enabled", True))
    poses, suns = [], []
    prev_key, prev_pose = None, None
    for k in range(t_s.shape[0]):
        key = pos[k].tobytes()
        if key == prev_key:
            pose = prev_pose
        else:
            pose = camera_pose(pos[k], aim, up, focal, pitch, nx, ny)
            prev_key, prev_pose = key, pose
        poses.append(pose)
        sun = solar_position(t_utc[k], lat, lon, p_hpa, t_c)
        if not enabled:
            sun = dataclasses.replace(sun, below_horizon=True)
        suns.append(sun)
    return FrameSet(t_s=t_s, t_utc=t_utc, pos_m=pos, poses=tuple(poses), suns=tuple(suns), up_ref=up)
