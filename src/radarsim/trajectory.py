"""IF-02 — platform trajectory generation and interpolation.

UF-02-01 make_pulse_times        UF-02-02 straight_line_trajectory   UF-02-03 check_state_vectors
UF-02-04 hermite_interpolate     UF-02-05 recheck_geometry           UF-02-06 build_platform_state
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from .constants import C0
from .errors import ConfigError, TrajectoryError
from .trace import traced
from .types import EnuFrame, PlatformState, StateVectors, ValidatedConfig, _ro


# ------------------------------------------------------------------ UF-02-01
def make_pulse_times(prf_hz: float, n_pulses: int, t0_s: float) -> np.ndarray:
    if not isinstance(n_pulses, (int, np.integer)) or n_pulses < 2:
        raise ConfigError("platform.n_pulses", "min_pulses", f"n_pulses={n_pulses}", n_pulses)
    if not (math.isfinite(prf_hz) and prf_hz > 0):
        raise ConfigError("radar.prf_hz", "non_positive_prf", f"prf={prf_hz}", prf_hz)
    if not math.isfinite(t0_s):
        raise ConfigError("platform.t0_s", "non_finite", f"t0={t0_s}", t0_s)
    return t0_s + np.arange(int(n_pulses), dtype=np.float64) / prf_hz


# ------------------------------------------------------------------ UF-02-02
def straight_line_trajectory(start_pos_m, speed_mps: float, heading_rad: float, t_s: np.ndarray):
    p0 = np.asarray(start_pos_m, dtype=np.float64)
    if not (50.0 <= speed_mps <= 300.0):
        raise ConfigError("platform.speed_mps", "out_of_range", f"speed={speed_mps}", speed_mps)
    if not (500.0 <= p0[2] <= 15000.0):
        raise ConfigError("platform.position_m", "altitude_out_of_range", f"z={p0[2]}", p0[2])
    t = np.asarray(t_s, dtype=np.float64)
    u = np.array([math.cos(heading_rad), math.sin(heading_rad), 0.0])
    pos = p0[None, :] + speed_mps * (t - t[0])[:, None] * u[None, :]
    vel = np.broadcast_to(speed_mps * u, pos.shape).copy()
    return pos, vel


# ------------------------------------------------------------------ UF-02-03
def check_state_vectors(state_vectors: StateVectors) -> StateVectors:
    t = np.asarray(state_vectors.t_s, dtype=np.float64)
    p = np.asarray(state_vectors.pos_m, dtype=np.float64)
    v = np.asarray(state_vectors.vel_mps, dtype=np.float64)
    if t.ndim != 1 or t.shape[0] < 2 or p.shape != (t.shape[0], 3) or v.shape != (t.shape[0], 3):
        raise TrajectoryError("shape")
    bad = ~(np.isfinite(t) & np.all(np.isfinite(p), axis=1) & np.all(np.isfinite(v), axis=1))
    if np.any(bad):
        i = int(np.argmax(bad))
        raise TrajectoryError("non-finite state vector", float(t[i]) if np.isfinite(t[i]) else None)
    dt = np.diff(t)
    if np.any(dt <= 0):
        i = int(np.argmax(dt <= 0))
        raise TrajectoryError("non-monotonic time", float(t[i + 1]))
    if np.any(dt > 1.0 / 50.0 * (1 + 1e-9)):
        i = int(np.argmax(dt > 1.0 / 50.0 * (1 + 1e-9)))
        raise TrajectoryError("sample rate below 50 Hz", float(t[i]))
    speed = np.linalg.norm(v, axis=1)
    if np.any((speed < 50.0) | (speed > 300.0)):
        i = int(np.argmax((speed < 50.0) | (speed > 300.0)))
        raise TrajectoryError(f"speed {speed[i]:.3f} m/s outside [50, 300]", float(t[i]))
    if np.any((p[:, 2] < 500.0) | (p[:, 2] > 15000.0)):
        i = int(np.argmax((p[:, 2] < 500.0) | (p[:, 2] > 15000.0)))
        raise TrajectoryError(f"altitude {p[i, 2]:.1f} m outside [500, 15000]", float(t[i]))
    att = state_vectors.attitude_rad
    if att is not None:                                    # P2-1: attitude columns on every input sample
        from .attitude import check_attitude_limits
        att = np.asarray(att, dtype=np.float64)
        if att.shape != (t.shape[0], 3):
            raise TrajectoryError("attitude shape")
        bad = ~np.all(np.isfinite(att), axis=1)
        if np.any(bad):
            raise TrajectoryError("non-finite attitude", float(t[int(np.argmax(bad))]))
        check_attitude_limits(att, t)
        att = _ro(att)
    return StateVectors(_ro(t), _ro(p), _ro(v), att, state_vectors.frame_in)


# ------------------------------------------------------------------ UF-02-04
def hermite_interpolate(sv: StateVectors, t_s: np.ndarray):
    t = np.asarray(sv.t_s)
    tq = np.asarray(t_s, dtype=np.float64)
    out = (tq < t[0]) | (tq > t[-1])
    if np.any(out):
        raise TrajectoryError("pulse time outside state-vector range (no extrapolation)", float(tq[np.argmax(out)]))
    i = np.clip(np.searchsorted(t, tq, side="right") - 1, 0, t.shape[0] - 2)
    t0, t1 = t[i], t[i + 1]
    h = t1 - t0
    s = (tq - t0) / h
    p0, p1 = sv.pos_m[i], sv.pos_m[i + 1]
    v0, v1 = sv.vel_mps[i], sv.vel_mps[i + 1]
    s2, s3 = s * s, s * s * s
    h00 = 2 * s3 - 3 * s2 + 1
    h10 = s3 - 2 * s2 + s
    h01 = -2 * s3 + 3 * s2
    h11 = s3 - s2
    hh = h[:, None]
    pos = h00[:, None] * p0 + h10[:, None] * hh * v0 + h01[:, None] * p1 + h11[:, None] * hh * v1
    d00 = (6 * s2 - 6 * s)
    d10 = (3 * s2 - 4 * s + 1)
    d01 = (-6 * s2 + 6 * s)
    d11 = (3 * s2 - 2 * s)
    vel = (d00[:, None] * p0 + d01[:, None] * p1) / hh + d10[:, None] * v0 + d11[:, None] * v1
    exact = np.isclose(s, 0.0, rtol=0, atol=0)
    pos[exact] = p0[exact]
    vel[exact] = v0[exact]
    at_end = tq == t[-1]
    pos[at_end] = sv.pos_m[-1]
    vel[at_end] = sv.vel_mps[-1]
    return pos, vel


# ------------------------------------------------------------------ UF-02-05
def recheck_geometry(pos_m: np.ndarray, vel_mps: np.ndarray, validated_config: ValidatedConfig) -> bool:
    from .config.validate import multibounce_range_margin, range_extent_per_pulse, scene_regions
    vc = validated_config
    d = vc.derived
    prf = vc["radar.prf_hz"]
    tp = vc["radar.pulse_width_s"]
    vmax = float(np.max(np.linalg.norm(vel_mps, axis=1)))
    b_d = 2.0 * vmax * d.theta_az_3db_rad / d.wavelength_m
    if prf < 1.2 * b_d * (1 - 1e-12):
        raise ConfigError("radar.prf_hz", "prf_below_doppler_bandwidth", f"PRF={prf} < 1.2 B_D={1.2 * b_d}", prf)
    from .config.geo import expanded_values
    V = vc.values
    if getattr(d, "earth_curvature", False):                # P2-1: the same moved points as IF-01 (UF-03-28)
        from .config.platform import curvature_grid_view, curvature_view, frame_of
        V = curvature_view(V, frame_of(V), getattr(d, "curvature_mesh_refs", None))
    W = expanded_values(V, getattr(vc.derived, "geo_scene", None))       # P1-4: geo terrain and buildings
    if getattr(d, "earth_curvature", False):
        W = curvature_grid_view(W, vc.values, frame_of(vc.values))      # moved grid (A6, as IF-01)
    pts, regions = scene_regions(W, vc.derived.meshes)
    cell = C0 / (2.0 * vc["radar.bandwidth_hz"])
    t_end = d.t_win_s + d.n_fast / vc["radar.f_s_hz"]
    rmin, rmax = range_extent_per_pulse(np.asarray(pos_m, dtype=np.float64), pts, regions)
    rmax = rmax + multibounce_range_margin(W, pts, regions)          # P1-1, P11-D11
    pri_bad = 2.0 * (rmax + 16 * cell) / C0 + tp > 1.0 / prf * (1 + 1e-12)
    if np.any(pri_bad):
        raise ConfigError("radar.prf_hz", "echo_exceeds_pri", f"pulse {int(np.argmax(pri_bad))}", prf)
    lo = 2.0 * rmin / C0 - tp / 2.0
    hi = 2.0 * rmax / C0 + tp / 2.0
    outside = (lo < d.t_win_s) | (hi > t_end)
    if np.any(outside):
        k = int(np.argmax(outside))
        raise ConfigError("processing.receive_window", "scene_outside_window", f"first pulse {k}", k)
    _recheck_face_incidence(np.asarray(pos_m, dtype=np.float64), vc)
    return True


def _recheck_face_incidence(pos_m: np.ndarray, vc: ValidatedConfig) -> None:
    """P1-2: surface-model validity of every scattering face over the actual trajectory (UF-01-08 + IF-01 ranges).
    A straight-line trajectory gives the IF-01 result; a face with no front pulse is left out."""
    from .config.incidence import face_incidence_range
    from .config.validate import INCIDENCE_DEG
    from .scene_structure import face_frame
    from .config.volume import expand_volume_target
    for i, t in enumerate(vc["scene.targets"]):
        w = f"scene.targets[{i}]"
        if t["kind"] == "volume":                      # P1-5: the ground of a volume target (UF-01-08, 3-Gate 2026-12-18)
            t, w = expand_volume_target(t), f"{w}.ground"
        sc = t.get("scattering")
        if t["kind"] != "surface" or sc is None:
            continue
        poly = np.asarray(t["polygon_m"], dtype=np.float64)
        rng, _ = face_incidence_range(face_frame(poly, t["id"], t.get("z_m") if poly.shape[1] == 2 else None), pos_m)
        lo, hi = INCIDENCE_DEG[sc["model"]]
        if rng is not None and (rng[0] < math.radians(lo) * (1 - 1e-12) or rng[1] > math.radians(hi) * (1 + 1e-12)):
            raise ConfigError(f"{w}.scattering", "model_out_of_validity",
                              f"face {t['id']}: theta_loc [{math.degrees(rng[0]):.3f}, {math.degrees(rng[1]):.3f}] "
                              f"deg outside [{lo}, {hi}] on the actual trajectory", rng)
    if vc.derived.meshes or vc.derived.mesh_face_incidence_rad:      # P1-1: mesh faces, lower limit only
        from .config.mesh import mesh_face_incidence, mesh_surfaces, is_mesh
        from .config.geo import scene_targets
        targets = scene_targets(vc)
        ranges = mesh_face_incidence(targets, vc.derived.meshes, pos_m)
        for i, t in enumerate(targets):
            for suffix, fid, s in mesh_surfaces(t) if is_mesh(t) else ():
                rng = ranges.get(fid)
                if rng is not None and "scattering" in s \
                        and rng[0] < math.radians(INCIDENCE_DEG[s["scattering"]["model"]][0]) * (1 - 1e-12):
                    raise ConfigError(f"scene.targets[{i}]{suffix}.scattering", "model_out_of_validity",
                                      f"face {fid}: theta_loc min {math.degrees(rng[0]):.3f} deg on the actual "
                                      f"trajectory", rng)


# ------------------------------------------------------------------ UF-02-06
def _load_npz(path: str, frame: EnuFrame | None = None) -> StateVectors:
    """Read the external npz; P2-1 (UF-02-07): optional frame (enu, ecef, geodetic) and attitude columns."""
    try:
        from .attitude import P21_NPZ_FIELDS
        with np.load(Path(path), allow_pickle=False) as z:      # only the fields used (3-Gate 2026-12-19, A5)
            arrays = {k: z[k] for k in z.files if k in {"t_s", "pos_m", "vel_mps"} | P21_NPZ_FIELDS}
    except (OSError, KeyError, ValueError) as exc:
        raise ConfigError("platform.external.source", "source_unreadable", f"{path}: {exc}") from exc
    from .attitude import convert_external_states
    if not (set(arrays) - {"t_s", "pos_m", "vel_mps"}) & P21_NPZ_FIELDS:
        try:
            return StateVectors(arrays["t_s"], arrays["pos_m"], arrays["vel_mps"])
        except KeyError as exc:
            raise ConfigError("platform.external.source", "source_unreadable", f"{path}: {exc}") from exc
    return convert_external_states(arrays, frame if frame is not None else EnuFrame())


@traced("IF-02.build_platform_state")
def build_platform_state(validated_config: ValidatedConfig, state_vectors: StateVectors | None = None) -> PlatformState:
    vc = validated_config
    mode = vc["platform.mode"]
    src_path = vc["platform.external.source"]
    d = vc.derived
    t = make_pulse_times(vc["radar.prf_hz"], d.n_pulses, d.t0_pulse_s)
    frame = EnuFrame(math.degrees(vc["frame.lat0_rad"]), math.degrees(vc["frame.lon0_rad"]), vc["frame.h0_m"])
    ant = vc.get("platform.attitude.antenna") or "velocity"
    if mode == "flight_plan":                               # P2-1 (UF-02-04 on the generated samples)
        if state_vectors is not None or src_path is not None:
            raise ConfigError("platform.external.source", "unexpected_state_vectors", "flight_plan mode")
        sv = d.flight_states.states
        pos, vel = hermite_interpolate(sv, t)
        source = "flight_plan"
    elif mode == "straight_line":
        sv = None
        if state_vectors is not None or src_path is not None:
            raise ConfigError("platform.external.source", "unexpected_state_vectors", "straight_line mode")
        p_ref = np.asarray(vc["platform.position_m"], dtype=np.float64)
        h = vc["platform.heading_rad"]
        v = vc["platform.speed_mps"]
        u = np.array([math.cos(h), math.sin(h), 0.0])
        start = p_ref + v * t[0] * u
        pos, vel = straight_line_trajectory(start, v, h, t)
        source = "straight_line"
    else:
        if state_vectors is not None and src_path is not None:
            raise ConfigError("platform.external.source", "ambiguous_source", "API argument and config path")
        if state_vectors is None and src_path is None:
            raise ConfigError("platform.external.source", "missing_source", "external mode needs state vectors")
        sv = state_vectors if state_vectors is not None else _load_npz(src_path, frame)
        sv = check_state_vectors(sv)
        if ant != "velocity" and sv.attitude_rad is None:
            raise ConfigError("platform.attitude.antenna", "missing_required",
                              f"{ant} pointing needs attitude (roll_deg, pitch_deg, yaw_deg) in the state vectors")
        pos, vel = hermite_interpolate(sv, t)
        source = "external"
    recheck_geometry(pos, vel, vc)
    if sv is None or sv.attitude_rad is None:
        return PlatformState(_ro(t), _ro(pos), _ro(vel), frame, source)
    return _with_attitude(vc, t, pos, vel, frame, source, sv, ant)


def yaw_anchor_rad(first_yaw_rad: float) -> float:
    """The 2 pi multiple that puts the trajectory source's first yaw in [0, 2 pi) (shared by the two attitude
    products, UF-07-04)."""
    return -2.0 * math.pi * math.floor(first_yaw_rad / (2.0 * math.pi))


def _with_attitude(vc, t, pos, vel, frame, source, sv, ant) -> PlatformState:
    """P2-1 (UF-02-10 .. UF-02-12): pulse attitude, antenna axes (attitude pointing) and u_ref."""
    import time
    from .attitude import aperture_reference, build_antenna_axes, interpolate_attitude, unwrap_adjacent
    from .trace import set_flag
    t_start = time.perf_counter()
    att_s = np.asarray(sv.attitude_rad, dtype=np.float64).copy()
    att_s[:, 2] = unwrap_adjacent(att_s[:, 2])
    att_s[:, 2] += yaw_anchor_rad(float(att_s[0, 2]))
    try:
        att = interpolate_attitude(att_s, sv.t_s, t)
        axes = None
        if ant != "velocity":
            axes = build_antenna_axes(pos, att, frame, vc["radar.look_angle_rad"],
                                      vc.get("radar.mount_squint_rad") or 0.0, vc["radar.look_side"], ant, t)
        u_ref = aperture_reference(vel) if (source == "flight_plan" or ant != "velocity") else None
    except TrajectoryError:
        raise
    set_flag("attitude_s", time.perf_counter() - t_start)
    return PlatformState(_ro(t), _ro(pos), _ro(vel), frame, source, _ro(att),
                         None if axes is None else _ro(axes), None if u_ref is None else _ro(u_ref))
