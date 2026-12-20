"""IF-02 (P2-1, 2026-12-18) — external frames, attitude interpolation, antenna axes and the beam centre.

UF-02-07 convert_external_states   UF-02-10 interpolate_attitude   UF-02-11 build_antenna_axes
UF-02-12 find_beam_centre

Rotation conventions (rd/uf.md IF-02 P2-1 header): R_{E<-ECEF} is the ENU rotation of frame (lat0, lon0);
R_{ECEF<-NED(a)} is built from the geodetic latitude and longitude of the aircraft position a. Attitude is ZYX
(yaw psi, pitch theta, roll phi), C_b^n = R_z(psi) R_y(theta) R_x(phi); body x nose, y right wing, z down.
antenna_axes[k] rows are a (along), e (elevation), d (line of sight).
"""
from __future__ import annotations

import math
from typing import Mapping

import numpy as np

from .calibration.geodesy import _rotation, convert_enu_geodetic, geodetic_to_ecef
from .errors import ConfigError, TrajectoryError
from .types import BeamCentre, EnuFrame, StateVectors

ROLL_LIMIT_RAD = math.radians(60.0)
PITCH_LIMIT_RAD = math.radians(30.0)
BEAM_DOWN_MIN = math.sin(math.radians(5.0))
ATTITUDE_COLUMNS = ("roll_deg", "pitch_deg", "yaw_deg")
P21_NPZ_FIELDS = {"frame", "lat_deg", "lon_deg", "h_m", "vel_ned_mps", *ATTITUDE_COLUMNS}
SOURCE_KEY = "platform.external.source"


# ------------------------------------------------------------------ rotation helpers
def r_e_from_ecef(frame: EnuFrame) -> np.ndarray:
    """R_{E<-ECEF}: rows east, north, up of the frame origin in ECEF."""
    return _rotation(frame.lat0_deg, frame.lon0_deg)


def r_ecef_from_ned(lat_rad, lon_rad) -> np.ndarray:
    """R_{ECEF<-NED} [..., 3, 3]: columns north, east, down at geodetic (lat, lon)."""
    la = np.asarray(lat_rad, dtype=np.float64)
    lo = np.asarray(lon_rad, dtype=np.float64)
    sl, cl, so, co = np.sin(la), np.cos(la), np.sin(lo), np.cos(lo)
    n = np.stack([-sl * co, -sl * so, cl], axis=-1)
    e = np.stack([-so, co, np.zeros_like(la)], axis=-1)
    d = np.stack([-cl * co, -cl * so, -sl], axis=-1)
    return np.stack([n, e, d], axis=-1)


def r_e_from_ned(pos_m: np.ndarray, frame: EnuFrame) -> np.ndarray:
    """R_{E<-NED(a_k)} [K,3,3] at E positions pos_m [K,3] (geodetic latitude and longitude of each point)."""
    pos = np.asarray(pos_m, dtype=np.float64).reshape(-1, 3)
    if pos.shape[0] == 0:
        return np.zeros((0, 3, 3))
    g = convert_enu_geodetic(pos, frame, "to_geodetic")
    return r_e_from_ecef(frame)[None] @ r_ecef_from_ned(np.radians(g[:, 0]), np.radians(g[:, 1]))


def euler_zyx(att_rad: np.ndarray) -> np.ndarray:
    """C_b^n = R_z(yaw) R_y(pitch) R_x(roll) [K,3,3] from (roll, pitch, yaw) [K,3]."""
    a = np.asarray(att_rad, dtype=np.float64).reshape(-1, 3)
    cr, sr = np.cos(a[:, 0]), np.sin(a[:, 0])
    cp, sp = np.cos(a[:, 1]), np.sin(a[:, 1])
    cy, sy = np.cos(a[:, 2]), np.sin(a[:, 2])
    m = np.empty((a.shape[0], 3, 3))
    m[:, 0, 0] = cy * cp
    m[:, 0, 1] = cy * sp * sr - sy * cr
    m[:, 0, 2] = cy * sp * cr + sy * sr
    m[:, 1, 0] = sy * cp
    m[:, 1, 1] = sy * sp * sr + cy * cr
    m[:, 1, 2] = sy * sp * cr - cy * sr
    m[:, 2, 0] = -sp
    m[:, 2, 1] = cp * sr
    m[:, 2, 2] = cp * cr
    return m


def yaw_rotation(yaw_rad: np.ndarray) -> np.ndarray:
    """R_z(yaw) [K,3,3] (stabilized antenna)."""
    y = np.asarray(yaw_rad, dtype=np.float64).reshape(-1)
    c, s = np.cos(y), np.sin(y)
    m = np.zeros((y.shape[0], 3, 3))
    m[:, 0, 0], m[:, 0, 1], m[:, 1, 0], m[:, 1, 1], m[:, 2, 2] = c, -s, s, c, 1.0
    return m


def unwrap_adjacent(angle_rad: np.ndarray) -> np.ndarray:
    """Unwrap so adjacent differences fall in (-pi, pi] (np.unwrap puts exactly -pi to +pi as well)."""
    a = np.asarray(angle_rad, dtype=np.float64)
    if a.size < 2:
        return a.copy()
    d = np.diff(a)
    d = d - 2.0 * np.pi * np.ceil((d - np.pi) / (2.0 * np.pi))
    return np.concatenate([a[:1], a[0] + np.cumsum(d)])


# ------------------------------------------------------------------ UF-02-07
def _need(arrays: Mapping, names, frame_name: str) -> None:
    miss = [n for n in names if n not in arrays]
    if miss:
        raise ConfigError(SOURCE_KEY, "missing_required", f"frame {frame_name}: missing {', '.join(miss)}")


def convert_external_states(arrays: Mapping[str, np.ndarray], frame: EnuFrame) -> StateVectors:
    """UF-02-07: external npz fields (enu, ecef or geodetic, optional attitude columns) -> E StateVectors.

    enu (or no frame) without attitude columns returns the input arrays as they are (same objects)."""
    fr = arrays.get("frame")
    fr = None if fr is None else str(np.asarray(fr).item() if np.ndim(fr) == 0 else np.asarray(fr).reshape(-1)[0])
    fr = "enu" if fr is None else fr
    if fr not in ("enu", "ecef", "geodetic"):
        raise ConfigError(SOURCE_KEY, "invalid_choice", f"frame {fr}", fr)
    _need(arrays, ("t_s",), fr)
    t = arrays["t_s"]
    m = int(np.asarray(t).shape[0]) if np.ndim(t) else 0
    have = [c for c in ATTITUDE_COLUMNS if c in arrays]
    if 0 < len(have) < 3:
        raise ConfigError(SOURCE_KEY, "missing_required", "attitude columns roll_deg, pitch_deg, yaw_deg")
    att = None
    if have:
        cols = [np.asarray(arrays[c], dtype=np.float64) for c in ATTITUDE_COLUMNS]
        if any(c.shape != (m,) for c in cols):
            raise ConfigError(SOURCE_KEY, "shape_mismatch", "attitude column length differs from t_s")
        att = np.radians(np.column_stack(cols))
    if fr == "enu":
        _need(arrays, ("pos_m", "vel_mps"), fr)
        pos, vel = arrays["pos_m"], arrays["vel_mps"]
        if np.shape(pos) != (m, 3) or np.shape(vel) != (m, 3):
            raise ConfigError(SOURCE_KEY, "shape_mismatch", "pos_m/vel_mps shape differs from [len(t_s), 3]")
        return StateVectors(t, pos, vel, att, "enu")
    R = r_e_from_ecef(frame)
    o = geodetic_to_ecef(frame.lat0_deg, frame.lon0_deg, frame.h0_m)
    if fr == "ecef":
        _need(arrays, ("pos_m", "vel_mps"), fr)
        X = np.asarray(arrays["pos_m"], dtype=np.float64)
        V = np.asarray(arrays["vel_mps"], dtype=np.float64)
        if X.shape != (m, 3) or V.shape != (m, 3):
            raise ConfigError(SOURCE_KEY, "shape_mismatch", "pos_m/vel_mps shape differs from [len(t_s), 3]")
        return StateVectors(t, (X - o) @ R.T, V @ R.T, att, "ecef")
    _need(arrays, ("lat_deg", "lon_deg", "h_m", "vel_ned_mps"), fr)
    lat, lon, h = (np.asarray(arrays[k], dtype=np.float64) for k in ("lat_deg", "lon_deg", "h_m"))
    vn = np.asarray(arrays["vel_ned_mps"], dtype=np.float64)
    if lat.shape != (m,) or lon.shape != (m,) or h.shape != (m,) or vn.shape != (m, 3):
        raise ConfigError(SOURCE_KEY, "shape_mismatch", "geodetic fields differ in length from t_s")
    X = geodetic_to_ecef(lat, lon, h)
    Rn = r_ecef_from_ned(np.radians(lat), np.radians(lon))
    V = np.einsum("kij,kj->ki", Rn, vn)
    return StateVectors(t, (X - o) @ R.T, V @ R.T, att, "geodetic")


# ------------------------------------------------------------------ UF-02-10
def _quat_from_zyx(a: np.ndarray) -> np.ndarray:
    hr, hp, hy = a[:, 0] / 2, a[:, 1] / 2, a[:, 2] / 2
    cr, sr, cp, sp, cy, sy = np.cos(hr), np.sin(hr), np.cos(hp), np.sin(hp), np.cos(hy), np.sin(hy)
    return np.column_stack([cy * cp * cr + sy * sp * sr, cy * cp * sr - sy * sp * cr,
                            cy * sp * cr + sy * cp * sr, sy * cp * cr - cy * sp * sr])


def _zyx_from_quat(q: np.ndarray) -> np.ndarray:
    w, x, y, z = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    roll = np.arctan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    pitch = np.arcsin(np.clip(2 * (w * y - z * x), -1.0, 1.0))
    yaw = np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    return np.column_stack([roll, pitch, yaw])


def check_attitude_limits(att_rad: np.ndarray, t_s: np.ndarray) -> None:
    """|roll| <= 60 deg and |pitch| <= 30 deg on every row (TrajectoryError at the first violating time)."""
    a = np.asarray(att_rad, dtype=np.float64)
    bad_r = np.abs(a[:, 0]) > ROLL_LIMIT_RAD * (1 + 1e-12)
    bad_p = np.abs(a[:, 1]) > PITCH_LIMIT_RAD * (1 + 1e-12)
    bad = bad_r | bad_p
    if np.any(bad):
        i = int(np.argmax(bad))
        raise TrajectoryError("roll limit" if bad_r[i] else "pitch limit", float(np.asarray(t_s)[i]))


def interpolate_attitude(attitude_rad: np.ndarray, t_s: np.ndarray, t_k: np.ndarray) -> np.ndarray:
    """UF-02-10: unit-quaternion SLERP of the sample attitude to the pulse times; yaw continuous in the source's
    unwrapped 2*pi reference; roll and pitch limits checked on the pulses."""
    a = np.asarray(attitude_rad, dtype=np.float64)
    t = np.asarray(t_s, dtype=np.float64)
    tq = np.asarray(t_k, dtype=np.float64)
    if t.ndim != 1 or t.shape[0] < 2 or a.shape != (t.shape[0], 3):
        raise TrajectoryError("attitude needs at least two samples", float(t[0]) if t.size else None)
    bad = ~(np.isfinite(t) & np.all(np.isfinite(a), axis=1))
    if np.any(bad):
        i = int(np.argmax(bad))
        raise TrajectoryError("non-finite attitude", float(t[i]) if np.isfinite(t[i]) else None)
    if tq.size == 0:
        return np.zeros((0, 3))
    out = (tq < t[0]) | (tq > t[-1])
    if np.any(out):
        raise TrajectoryError("pulse time outside attitude range (no extrapolation)", float(tq[np.argmax(out)]))
    yaw_u = unwrap_adjacent(a[:, 2])
    au = np.column_stack([a[:, 0], a[:, 1], yaw_u])
    q = _quat_from_zyx(au)
    for i in range(1, q.shape[0]):                  # short arc: consecutive quaternions in the same hemisphere
        if np.dot(q[i], q[i - 1]) < 0:
            q[i] = -q[i]
    i = np.clip(np.searchsorted(t, tq, side="right") - 1, 0, t.shape[0] - 2)
    s = (tq - t[i]) / (t[i + 1] - t[i])
    q0, q1 = q[i], q[i + 1]
    dot = np.clip(np.sum(q0 * q1, axis=1), -1.0, 1.0)
    lin = dot > 1.0 - 1e-12
    th = np.arccos(np.where(lin, 0.5, dot))
    sth = np.sin(th)
    w0 = np.where(lin, 1.0 - s, np.sin((1.0 - s) * th) / np.where(lin, 1.0, sth))
    w1 = np.where(lin, s, np.sin(s * th) / np.where(lin, 1.0, sth))
    qi = w0[:, None] * q0 + w1[:, None] * q1
    qi /= np.linalg.norm(qi, axis=1, keepdims=True)
    r = _zyx_from_quat(qi)
    exact = s == 0.0                                 # sample times give the sample attitude (rounding only)
    ref = yaw_u[i] + s * (yaw_u[i + 1] - yaw_u[i])
    r[:, 2] = r[:, 2] + 2.0 * np.pi * np.round((ref - r[:, 2]) / (2.0 * np.pi))
    r[exact] = au[i[exact]]
    at_end = tq == t[-1]
    r[at_end] = au[-1]
    check_attitude_limits(r, tq)
    return r


# ------------------------------------------------------------------ UF-02-11
def mount_vectors(look_angle_rad: float, mount_squint_rad: float, look_side: str):
    """Body-frame b_b (line of sight), a_b = d b_b / d s_m (along), e_b = b_b x a_b."""
    sg = 1.0 if look_side == "right" else -1.0
    L, s = look_angle_rad, mount_squint_rad
    b = np.array([math.sin(s), sg * math.cos(s) * math.sin(L), math.cos(s) * math.cos(L)])
    a = np.array([math.cos(s), -sg * math.sin(s) * math.sin(L), -math.sin(s) * math.cos(L)])
    return b, a, np.cross(b, a)


def build_antenna_axes(pos_m: np.ndarray, attitude_rad: np.ndarray, frame: EnuFrame, look_angle_rad: float,
                       mount_squint_rad: float, look_side: str, antenna: str, t_s: np.ndarray | None = None
                       ) -> np.ndarray:
    """UF-02-11: pulse antenna axes [K,3,3] (rows a, e, d in E); beam centre must stay 5 deg below the horizon."""
    pos = np.asarray(pos_m, dtype=np.float64).reshape(-1, 3)
    att = np.asarray(attitude_rad, dtype=np.float64).reshape(-1, 3)
    k = pos.shape[0]
    if k == 0:
        return np.zeros((0, 3, 3))
    if antenna not in ("body_fixed", "stabilized"):
        raise ConfigError("platform.attitude.antenna", "invalid_choice", f"antenna {antenna}", antenna)
    Mn = r_e_from_ned(pos, frame)
    C = euler_zyx(att) if antenna == "body_fixed" else yaw_rotation(att[:, 2])
    Mk = Mn @ C
    b, a, e = mount_vectors(look_angle_rad, mount_squint_rad, look_side)
    axes = np.stack([Mk @ a, Mk @ e, Mk @ b], axis=1)                  # rows a, e, d
    down = np.einsum("kij,kj->ki", np.transpose(Mn, (0, 2, 1)), axes[:, 2])[:, 2]   # NED down component of d
    bad = down < BEAM_DOWN_MIN * (1 - 1e-12)
    if np.any(bad):
        i = int(np.argmax(bad))
        raise TrajectoryError("beam above horizon", None if t_s is None else float(np.asarray(t_s)[i]))
    return axes


# ------------------------------------------------------------------ UF-02-12
def aperture_reference(vel_mps: np.ndarray) -> np.ndarray:
    """u_ref: normalised sum of the unit horizontal velocity directions (TrajectoryError if they spread too far)."""
    v = np.asarray(vel_mps, dtype=np.float64).reshape(-1, 3)
    hn = np.linalg.norm(v[:, :2], axis=1, keepdims=True)
    if v.shape[0] == 0 or not np.all(hn > 0.0):            # no horizontal direction (3-Gate 2026-12-19, A14)
        raise TrajectoryError("aperture reference undefined")
    h = v[:, :2] / hn
    s = h.sum(axis=0)
    n = float(np.linalg.norm(s))
    if n / v.shape[0] < 0.5:
        raise TrajectoryError("aperture reference undefined")
    return np.array([s[0] / n, s[1] / n, 0.0])


def find_beam_centre(pos_m: np.ndarray, vel_mps: np.ndarray, along_axes: np.ndarray, points: np.ndarray,
                     block: int = 256, chunk: int = 4096, u_ref: np.ndarray | None = None):
    """UF-02-12: u_ref and, per point, the pulse of minimum |u| = |d_hat . a| and the squint psi_c of the line of
    sight to the point there (linear interpolation to u = 0 when u changes sign next to it).

    Returns (u_ref [3], BeamCentre). The result does not depend on block or chunk. u_ref may be given (callers that
    fix it on another pulse set); otherwise it is computed from vel_mps."""
    pos = np.asarray(pos_m, dtype=np.float64).reshape(-1, 3)
    ax = np.asarray(along_axes, dtype=np.float64).reshape(-1, 3)
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 3)
    ur = aperture_reference(vel_mps) if u_ref is None else np.asarray(u_ref, dtype=np.float64)
    K, P = pos.shape[0], pts.shape[0]
    if P == 0:
        z = np.zeros(0)
        return ur, BeamCentre(np.zeros(0, dtype=np.int64), z, z.copy(), z.copy(), z.copy())
    if block < 1:
        raise ValueError("block must be >= 1")
    kc = np.zeros(P, dtype=np.int64)
    for p0 in range(0, P, chunk):
        pp = pts[p0:p0 + chunk]
        best = np.full(pp.shape[0], np.inf)
        bi = np.zeros(pp.shape[0], dtype=np.int64)
        for k0 in range(0, K, block):
            u = _u(pos[k0:k0 + block], ax[k0:k0 + block], pp)          # [kb, pb]
            au = np.abs(u)
            j = np.argmin(au, axis=0)
            m = au[j, np.arange(pp.shape[0])]
            upd = m < best                                             # strict: ties keep the earlier pulse
            best[upd] = m[upd]
            bi[upd] = k0 + j[upd]
        kc[p0:p0 + chunk] = bi
    def at(k):
        d = pts - pos[k]
        r = np.linalg.norm(d, axis=1)
        if np.any(r == 0):
            raise TrajectoryError("point coincides with platform")
        dh = d / r[:, None]
        return np.einsum("pi,pi->p", dh, ax[k]), np.arcsin(np.clip(dh @ ur, -1.0, 1.0))

    u0, psi0 = at(kc)
    psi_c = psi0.copy()
    if K > 1:
        done = u0 == 0.0
        for nb in (kc + 1, kc - 1):                                    # sign change after, then before k_c
            ok = (nb >= 0) & (nb < K)
            u1, psi1 = at(np.clip(nb, 0, K - 1))
            cross = ok & ~done & (np.sign(u1) != np.sign(u0))
            f = np.where(cross, u0 / np.where(cross, u0 - u1, 1.0), 0.0)
            psi_c = np.where(cross, psi0 + f * (psi1 - psi0), psi_c)
            done |= cross
    _, psi_first = at(np.zeros(P, dtype=np.int64))
    _, psi_last = at(np.full(P, K - 1, dtype=np.int64))
    return ur, BeamCentre(kc, psi_c, np.abs(u0), psi_first, psi_last)


def _u(pos: np.ndarray, ax: np.ndarray, pts: np.ndarray) -> np.ndarray:
    d = pts[None, :, :] - pos[:, None, :]
    r = np.linalg.norm(d, axis=2)
    if np.any(r == 0):
        raise TrajectoryError("point coincides with platform")
    return np.einsum("kpi,ki->kp", d, ax) / r
