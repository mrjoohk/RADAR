"""IF-03 sensor geometry.

UF-03-03 frame_times            UF-03-04 select_up_reference / camera_pose
UF-03-05 project_points         UF-03-06 pixel_rays
UF-03-07 platform_positions
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta

import numpy as np

from radarsim import errors as _rs
from radarsim.trace import traced
from radarsim.trajectory import check_state_vectors, hermite_interpolate, straight_line_trajectory
from radarsim.types import StateVectors

from ..constants import UP_REF_MAX_DOT
from ..errors import ConfigError, GeometryError, translate_radarsim_error
from ..types import CameraPose, ro


# ------------------------------------------------------------------ UF-03-03
@traced("irsim.geometry.frame_times")
def frame_times(time_utc: datetime, *, t0_s: float = 0.0, frame_rate_hz: float | None = None,
                n_frames: int = 1, times_utc: list[datetime] | None = None
                ) -> tuple[np.ndarray, tuple[datetime, ...]]:
    """Frame times relative to scene.time_utc (or to times_utc[0]) and their UTC datetimes."""
    if times_utc is not None:
        if len(times_utc) == 0:
            raise ConfigError("sensor.frame.times_utc", "missing_required", "empty list")
        base = times_utc[0]
        t = np.array([(ti - base).total_seconds() for ti in times_utc], dtype=np.float64)
        if np.any(np.diff(t) <= 0):
            raise ConfigError("sensor.frame.times_utc", "non_monotonic",
                              "times_utc must be strictly increasing")
        return ro(t), tuple(times_utc)
    if n_frames > 1 and frame_rate_hz is None:
        raise ConfigError("sensor.frame.frame_rate_hz", "missing_required", "n_frames > 1")
    k = np.arange(n_frames, dtype=np.float64)
    t = t0_s + (k / frame_rate_hz if frame_rate_hz else k * 0.0)
    return ro(t), tuple(time_utc + timedelta(seconds=float(ti)) for ti in t)


# ------------------------------------------------------------------ UF-03-04
def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v)


def view_directions(pos_m: np.ndarray, aim_m: np.ndarray) -> np.ndarray:
    """Unit line-of-sight f̂ [K,3]; GeometryError if |aim − pos| < 1 m or non-finite."""
    pos = np.asarray(pos_m, dtype=np.float64).reshape(-1, 3)
    aim = np.asarray(aim_m, dtype=np.float64).reshape(3)
    if not (np.all(np.isfinite(pos)) and np.all(np.isfinite(aim))):
        raise GeometryError("non_finite", "platform position or aim point")
    d = aim[None, :] - pos
    n = np.linalg.norm(d, axis=1)
    if np.any(n < 1.0):
        raise GeometryError("degenerate_pointing", f"|aim − pos| = {float(n.min()):.3g} m < 1 m")
    return d / n[:, None]


@traced("irsim.geometry.select_up_reference")
def select_up_reference(f_hat: np.ndarray, vel0_mps: np.ndarray) -> np.ndarray:
    """Pick the run-wide up reference: ẑ, horizontal v̂_h, then lateral ẑ × v̂_h (UF-03-04).

    The first candidate with |f̂·u| ≤ 0.99 for every frame wins.
    """
    f = np.asarray(f_hat, dtype=np.float64).reshape(-1, 3)
    v = np.asarray(vel0_mps, dtype=np.float64).reshape(3)
    if not (np.all(np.isfinite(f)) and np.all(np.isfinite(v))):
        raise GeometryError("non_finite", "select_up_reference input")
    z = np.array([0.0, 0.0, 1.0])
    if np.all(np.abs(f @ z) <= UP_REF_MAX_DOT):
        return ro(z)
    vh = np.array([v[0], v[1], 0.0])
    if np.linalg.norm(vh) < 1e-6:
        raise GeometryError("undefined_roll", "ẑ rejected and horizontal speed < 1e-6 m/s")
    vh = _unit(vh)
    lat = _unit(np.cross(z, vh))
    for u in (vh, lat):
        if np.all(np.abs(f @ u) <= UP_REF_MAX_DOT):
            return ro(u)
    raise GeometryError("no_stable_up_reference",
                        "every candidate is within acos(0.99) of the line of sight in some frame")


@traced("irsim.geometry.camera_pose", assumptions=("A9",))
def camera_pose(pos_m, aim_m, up_ref, focal_m: float, pitch_m: float, nx: int, ny: int) -> CameraPose:
    """Stare-mode camera pose: R = [r̂ d̂ f̂], r̂ = normalize(f̂ × up), d̂ = f̂ × r̂ (UF-03-04)."""
    f = view_directions(pos_m, aim_m)[0]
    up = np.asarray(up_ref, dtype=np.float64).reshape(3)
    if not np.all(np.isfinite(up)):
        raise GeometryError("non_finite", "up_ref")
    r = np.cross(f, up)
    nr = np.linalg.norm(r)
    if nr < 1e-12:
        raise GeometryError("undefined_roll", "line of sight parallel to up_ref")
    r = r / nr
    d = np.cross(f, r)
    R = np.column_stack([r, d, f])
    return CameraPose(origin_m=ro(np.asarray(pos_m, dtype=np.float64).reshape(3)), R_cam2enu=ro(R),
                      focal_m=float(focal_m), pitch_m=float(pitch_m), nx=int(nx), ny=int(ny))


# ------------------------------------------------------------------ UF-03-05
@traced("irsim.geometry.project_points")
def project_points(pose: CameraPose, p_enu) -> tuple[np.ndarray, np.ndarray]:
    """Pinhole projection to fractional (row, col); points behind the camera give NaN."""
    p = np.asarray(p_enu, dtype=np.float64).reshape(-1, 3)
    c = (p - pose.origin_m[None, :]) @ pose.R_cam2enu
    zf = c[:, 2]
    ok = np.all(np.isfinite(c), axis=1) & (zf > 0)
    k = pose.focal_m / pose.pitch_m
    with np.errstate(divide="ignore", invalid="ignore"):
        col = k * c[:, 0] / zf + (pose.nx - 1) / 2.0
        row = k * c[:, 1] / zf + (pose.ny - 1) / 2.0
    rc = np.column_stack([row, col])
    rc[~ok] = np.nan
    return rc, ok


# ------------------------------------------------------------------ UF-03-06
@traced("irsim.geometry.pixel_rays")
def pixel_rays(pose: CameraPose, rc) -> np.ndarray:
    """Unit ENU ray directions for fractional pixel coordinates [..., 2] → [..., 3]."""
    a = np.asarray(rc, dtype=np.float64)
    row, col = a[..., 0], a[..., 1]
    x_fp = (col - (pose.nx - 1) / 2.0) * pose.pitch_m
    y_fp = ((pose.ny - 1) / 2.0 - row) * pose.pitch_m
    R = pose.R_cam2enu
    v = (pose.focal_m * R[:, 2] + x_fp[..., None] * R[:, 0] - y_fp[..., None] * R[:, 1])
    with np.errstate(invalid="ignore"):
        return v / np.linalg.norm(v, axis=-1, keepdims=True)


# ------------------------------------------------------------------ UF-03-07
@traced("irsim.geometry.platform_positions", assumptions=("A2",))
def platform_positions(platform: dict | None, state_vectors: StateVectors | None, t_s,
                       geometry: str = "track") -> tuple[np.ndarray, np.ndarray]:
    """Platform position/velocity at frame times from a straight line or state vectors.

    platform: {start_position_m [3], speed_mps, heading_rad (north, clockwise)}.
    """
    t = np.asarray(t_s, dtype=np.float64).reshape(-1)
    if (platform is None) == (state_vectors is None):
        raise ConfigError("platform", "conflicting_fields" if platform is not None else "missing_required",
                          "exactly one of platform and state_vectors is required")
    tq = t[:1] if geometry == "fixed" else t
    try:
        if platform is not None:
            heading_rs = math.pi / 2.0 - float(platform["heading_rad"])
            pos, vel = straight_line_trajectory(platform["start_position_m"], float(platform["speed_mps"]),
                                                heading_rs, tq)
        else:
            sv = check_state_vectors(state_vectors)
            pos, vel = hermite_interpolate(sv, tq)
    except _rs.RadarSimError as exc:
        raise translate_radarsim_error(exc) from exc
    pos = np.asarray(pos, dtype=np.float64)
    vel = np.asarray(vel, dtype=np.float64)
    if geometry == "fixed":
        pos = np.repeat(pos[:1], t.shape[0], axis=0)
        vel = np.repeat(vel[:1], t.shape[0], axis=0)
    return ro(pos), ro(vel)
