"""IF-01 P2-1 (2026-12-18): flight plan normalisation (UF-01-02), flight derivation and the beam-centre pulse
default (UF-01-03), and the P2-1 key rules (UF-01-13).

Absent P2-1 keys leave every function here unused, so P1-5 configs keep their normalized values and config_hash.
"""
from __future__ import annotations

import copy
import math
from typing import Callable, Mapping

import numpy as np

from ..errors import ConfigError, TrajectoryError
from ..types import ConfigValue, EnuFrame

KEY = "platform.flight_plan"
FP_FIELDS = {"start", "course_deg", "airspeed_mps", "wind", "segments", "sample_rate_hz", "turbulence"}
START_FIELDS = ({"lat_deg", "lon_deg", "h_m"}, {"position_m", "h_m"})
WIND_FIELDS = {"speed_mps", "from_deg"}
SEG_FIELDS = {"level": {"kind", "duration_s"},
              "turn": {"kind", "duration_s", "bank_deg", "roll_rate_deg_s"},
              "climb": {"kind", "duration_s", "path_angle_deg", "pitch_rate_deg_s"}}
TURB_FIELDS = {"model", "sigma_mps", "length_m", "response_tau_s", "autopilot_tau_s", "attitude_sigma_deg",
               "attitude_tau_s"}


def _num(v, key: str) -> float:
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, float, np.integer, np.floating)):
        raise ConfigError(key, "type_mismatch", f"expected number, got {type(v).__name__}", v)
    f = float(v)
    if not math.isfinite(f):
        raise ConfigError(key, "non_finite", str(v), v)
    return f


def _vec(v, n: int, key: str) -> list:
    if isinstance(v, np.ndarray):
        v = v.tolist()
    if not isinstance(v, (list, tuple)) or len(v) != n:
        raise ConfigError(key, "type_mismatch", f"expected {n}-vector", v)
    return [_num(x, key) for x in v]


def _in(key: str, v: float, lo: float, hi: float, lo_open: bool = False) -> None:
    if v < lo or v > hi or (lo_open and v == lo):
        raise ConfigError(key, "out_of_range", f"{v} not in {'(' if lo_open else '['}{lo}, {hi}]", v)


def _fields(obj, allowed: set, where: str) -> None:
    if not isinstance(obj, dict):
        raise ConfigError(where, "type_mismatch", "expected mapping", obj)
    for k in obj:
        if k not in allowed:
            raise ConfigError(f"{where}.{k}", "unknown_key", "", obj[k])


# ------------------------------------------------------------------ UF-01-02 (flight plan)
def normalize_flight_plan(fp: dict) -> dict:
    """Units (deg -> rad) and the field ranges of the P2-1 boundary table; defaults are not written."""
    _fields(fp, FP_FIELDS, KEY)
    for req in ("start", "course_deg", "airspeed_mps", "segments"):
        if req not in fp:
            raise ConfigError(f"{KEY}.{req}", "missing_required", "")
    st = fp["start"]
    if not isinstance(st, dict):
        raise ConfigError(f"{KEY}.start", "type_mismatch", "expected mapping", st)
    if "position_m" in st and ("lat_deg" in st or "lon_deg" in st):
        raise ConfigError(f"{KEY}.start", "conflicting_fields", "geodetic start and position_m", st)
    allowed = START_FIELDS[1] if "position_m" in st else START_FIELDS[0]
    _fields(st, allowed, f"{KEY}.start")
    for k in allowed:
        if k not in st:
            raise ConfigError(f"{KEY}.start.{k}", "missing_required", "")
    if "position_m" in st:
        start = {"position_m": _vec(st["position_m"], 2, f"{KEY}.start.position_m"),
                 "h_m": _num(st["h_m"], f"{KEY}.start.h_m")}
    else:
        lat = _num(st["lat_deg"], f"{KEY}.start.lat_deg")
        lon = _num(st["lon_deg"], f"{KEY}.start.lon_deg")
        _in(f"{KEY}.start.lat_deg", lat, -89.9, 89.9)
        start = {"lat_rad": math.radians(lat), "lon_rad": math.radians(lon), "h_m": _num(st["h_m"], f"{KEY}.start.h_m")}
    out = {"start": start, "course_rad": math.radians(_num(fp["course_deg"], f"{KEY}.course_deg"))}
    va = _num(fp["airspeed_mps"], f"{KEY}.airspeed_mps")
    _in(f"{KEY}.airspeed_mps", va, 50.0, 300.0)
    out["airspeed_mps"] = va
    if "wind" in fp:
        w = fp["wind"]
        _fields(w, WIND_FIELDS, f"{KEY}.wind")
        sp = _num(w.get("speed_mps", 0.0), f"{KEY}.wind.speed_mps")
        _in(f"{KEY}.wind.speed_mps", sp, 0.0, 40.0)
        out["wind"] = {"speed_mps": sp, "from_rad": math.radians(_num(w.get("from_deg", 0.0), f"{KEY}.wind.from_deg"))}
    segs = fp["segments"]
    if not isinstance(segs, (list, tuple)) or not segs:
        raise ConfigError(f"{KEY}.segments", "type_mismatch", "non-empty list of segments", segs)
    out["segments"] = [_normalize_segment(s, f"{KEY}.segments[{i}]") for i, s in enumerate(segs)]
    if "sample_rate_hz" in fp:
        fs = _num(fp["sample_rate_hz"], f"{KEY}.sample_rate_hz")
        _in(f"{KEY}.sample_rate_hz", fs, 50.0, 1000.0)
        out["sample_rate_hz"] = fs
    if "turbulence" in fp:
        out["turbulence"] = _normalize_turbulence(fp["turbulence"], f"{KEY}.turbulence")
    return out


def _normalize_segment(s, where: str) -> dict:
    if not isinstance(s, dict) or s.get("kind") not in SEG_FIELDS:
        raise ConfigError(f"{where}.kind", "invalid_choice", "level, turn or climb",
                          s.get("kind") if isinstance(s, dict) else s)
    kind = s["kind"]
    _fields(s, SEG_FIELDS[kind], where)
    if "duration_s" not in s:
        raise ConfigError(f"{where}.duration_s", "missing_required", "")
    d = _num(s["duration_s"], f"{where}.duration_s")
    _in(f"{where}.duration_s", d, 0.0, math.inf, lo_open=True)
    out = {"kind": kind, "duration_s": d}
    if kind == "turn":
        if "bank_deg" not in s:
            raise ConfigError(f"{where}.bank_deg", "missing_required", "")
        b = _num(s["bank_deg"], f"{where}.bank_deg")
        if not (0.0 < abs(b) <= 45.0):
            raise ConfigError(f"{where}.bank_deg", "out_of_range", f"|{b}| not in (0, 45]", b)
        out["bank_rad"] = math.radians(b)
        if "roll_rate_deg_s" in s:
            r = _num(s["roll_rate_deg_s"], f"{where}.roll_rate_deg_s")
            _in(f"{where}.roll_rate_deg_s", r, 1.0, 30.0)
            out["roll_rate_rad_s"] = math.radians(r)
    elif kind == "climb":
        if "path_angle_deg" not in s:
            raise ConfigError(f"{where}.path_angle_deg", "missing_required", "")
        g = _num(s["path_angle_deg"], f"{where}.path_angle_deg")
        if not (0.0 < abs(g) <= 10.0):
            raise ConfigError(f"{where}.path_angle_deg", "out_of_range", f"|{g}| not in (0, 10]", g)
        out["path_angle_rad"] = math.radians(g)
        if "pitch_rate_deg_s" in s:
            r = _num(s["pitch_rate_deg_s"], f"{where}.pitch_rate_deg_s")
            _in(f"{where}.pitch_rate_deg_s", r, 0.1, 5.0)
            out["pitch_rate_rad_s"] = math.radians(r)
    return out


def _normalize_turbulence(tb, where: str) -> dict:
    _fields(tb, TURB_FIELDS, where)
    model = tb.get("model", "dryden")
    if model != "dryden":
        raise ConfigError(f"{where}.model", "invalid_choice", "only 'dryden'", model)
    if "sigma_mps" not in tb:
        raise ConfigError(f"{where}.sigma_mps", "missing_required", "")
    out = {"model": "dryden", "sigma_mps": _vec(tb["sigma_mps"], 3, f"{where}.sigma_mps")}
    for x in out["sigma_mps"]:
        _in(f"{where}.sigma_mps", x, 0.0, 10.0)
    if "length_m" in tb:
        out["length_m"] = _vec(tb["length_m"], 3, f"{where}.length_m")
        for x in out["length_m"]:
            _in(f"{where}.length_m", x, 10.0, 2000.0)
    for k, lo, hi in (("response_tau_s", 0.1, 10.0), ("autopilot_tau_s", 1.0, 100.0)):
        if k in tb:
            out[k] = _num(tb[k], f"{where}.{k}")
            _in(f"{where}.{k}", out[k], lo, hi)
    if "attitude_sigma_deg" in tb:
        a = _vec(tb["attitude_sigma_deg"], 3, f"{where}.attitude_sigma_deg")
        for x in a:
            _in(f"{where}.attitude_sigma_deg", x, 0.0, 5.0)
        out["attitude_sigma_rad"] = [math.radians(x) for x in a]
    if "attitude_tau_s" in tb:
        out["attitude_tau_s"] = _vec(tb["attitude_tau_s"], 3, f"{where}.attitude_tau_s")
        for x in out["attitude_tau_s"]:
            _in(f"{where}.attitude_tau_s", x, 0.1, 100.0)
    return out


def check_platform_required(out: dict) -> None:
    """position_m and speed_mps stay required unless mode = flight_plan (same error as before)."""
    if out["platform.mode"].value == "flight_plan":
        return
    for k in ("platform.position_m", "platform.speed_mps"):
        if k not in out or out[k].value is None:
            raise ConfigError(k, "missing_required", "")


# ------------------------------------------------------------------ helpers shared with IF-02
def frame_of(values) -> EnuFrame:
    return EnuFrame(math.degrees(values["frame.lat0_rad"].value), math.degrees(values["frame.lon0_rad"].value),
                    values["frame.h0_m"].value)


def _get(values, key, default=None):
    cv = values.get(key)
    return default if cv is None or cv.value is None else cv.value


def antenna_mode(values) -> str:
    return _get(values, "platform.attitude.antenna", "velocity")


P21_KEYS = ("platform.flight_plan", "platform.attitude.antenna", "radar.mount_squint_rad", "scene.earth_curvature")


def has_p21_keys(values) -> bool:
    return any(values.get(k) is not None for k in P21_KEYS) \
        or values["platform.mode"].value == "flight_plan" \
        or any(p in values["output.products"].value for p in ("platform_attitude", "platform_flight"))


def _npz_has_attitude(path: str | None) -> bool:
    if path is None:
        return False
    from pathlib import Path
    try:
        with np.load(Path(path), allow_pickle=False) as z:
            names = set(z.files)
    except (OSError, ValueError) as exc:
        raise ConfigError("platform.external.source", "source_unreadable", f"{path}: {exc}") from exc
    return all(c in names for c in ("roll_deg", "pitch_deg", "yaw_deg"))


# ------------------------------------------------------------------ UF-01-13
def check_p21_rules(values, expanded_targets: list | None = None) -> None:
    """UF-01-13 config rules: (2) combinations, (3) attitude sources and platform products, (4) the 50 km limit of
    curvature reference points. Field ranges (1) are checked while normalising, the generated-flight ranges by
    check_generated_flight. A config without P2-1 keys returns at once."""
    if not has_p21_keys(values):
        return
    mode = values["platform.mode"].value
    ant = antenna_mode(values)
    prods = values["output.products"].value
    # (2) combinations
    if mode == "flight_plan":
        if values.get(KEY) is None or values[KEY].value is None:          # 3-Gate 2026-12-19 (A1)
            raise ConfigError(KEY, "missing_required", "platform.mode flight_plan needs platform.flight_plan")
        for k in ("platform.position_m", "platform.speed_mps", "platform.heading_rad"):
            cv = values.get(k)
            if cv is not None and cv.value is not None and not cv.defaulted:
                name = k.replace("_rad", "_deg")
                raise ConfigError(name, "conflicting_fields", "flight_plan with " + name, cv.value)
    elif values.get("platform.flight_plan") is not None:
        raise ConfigError(KEY, "conflicting_fields", f"flight_plan given with platform.mode {mode}")
    sq = _get(values, "radar.mount_squint_rad", 0.0)
    if ant == "velocity" and sq != 0.0:
        raise ConfigError("radar.mount_squint_deg", "conflicting_fields", "mount squint needs attitude pointing",
                          math.degrees(sq))
    if ant != "velocity" and "truth_maps" in prods:
        raise ConfigError("output.products", "conflicting_fields",
                          "truth_maps with attitude pointing (squint truth maps are P2-3)", prods)
    # (3) sources
    src = _get(values, "platform.external.source")
    has_att = mode == "flight_plan" or (mode == "external" and src is not None and _npz_has_attitude(src))
    api_vectors = mode == "external" and src is None       # attitude of API vectors is checked by IF-02
    if ant != "velocity" and not has_att and not api_vectors:
        raise ConfigError("platform.external.source" if mode == "external" else "platform.attitude.antenna",
                          "missing_required", "body_fixed/stabilized need an attitude source "
                          "(flight_plan or npz roll_deg, pitch_deg, yaw_deg)")
    if "platform_attitude" in prods and not has_att and not api_vectors:
        raise ConfigError("output.products", "missing_required", "platform_attitude needs an attitude source", prods)
    if "platform_flight" in prods and mode != "flight_plan":
        raise ConfigError("output.products", "missing_required", "platform_flight needs platform.mode flight_plan",
                          prods)
    # (4) curvature reference points
    if _get(values, "scene.earth_curvature", False):
        from ..curvature import check_reference_distance
        check_reference_distance(list(values["scene.targets"].value) if expanded_targets is None else expanded_targets)


def check_generated_flight(states, seed: int) -> None:
    """UF-01-13 (1): ENU speed in [50, 300] m/s, ENU z in [500, 15 000] m, |roll| <= 60 deg, |pitch| <= 30 deg on the
    generated samples (ConfigError out_of_range with the sample time and run.seed)."""
    t = np.asarray(states.t_s)
    sp = np.linalg.norm(states.vel_mps, axis=1)
    z = np.asarray(states.pos_m)[:, 2]
    att = np.asarray(states.attitude_rad)
    checks = (((sp < 50.0) | (sp > 300.0), lambda i: f"ENU speed {sp[i]:.3f} m/s outside [50, 300]"),
              ((z < 500.0) | (z > 15000.0), lambda i: f"ENU z {z[i]:.1f} m outside [500, 15000]"),
              (np.abs(att[:, 0]) > math.radians(60.0) * (1 + 1e-12), lambda i: "roll beyond 60 deg"),
              (np.abs(att[:, 1]) > math.radians(30.0) * (1 + 1e-12), lambda i: "pitch beyond 30 deg"))
    for bad, what in checks:
        if np.any(bad):
            i = int(np.argmax(bad))
            raise ConfigError(KEY, "out_of_range", f"{what(i)} at t = {t[i]:.3f} s (run.seed={seed})", float(t[i]))


# ------------------------------------------------------------------ UF-01-03 (flight plan)
def generate_flight(values, rng_factory: Callable[[int], np.random.Generator] | None = None):
    """FlightStates of the flight plan (UF-02-08, UF-02-09 with the IF-09 turbulence stream)."""
    import time
    from ..flight import apply_turbulence, generate_flight_plan
    from ..trace import set_flag
    t_start = time.perf_counter()
    plan = values[KEY].value
    frame = frame_of(values)
    seed = values["run.seed"].value
    try:
        nominal, segs, crab = generate_flight_plan(plan, frame)
        spec = plan.get("turbulence")
        rng = None
        if spec is not None:
            if rng_factory is None:
                from ..runner.core import make_turbulence_rng as rng_factory
            rng = rng_factory(seed)
        fs = apply_turbulence(spec, nominal, segs, crab, plan["airspeed_mps"], rng, frame)
    except TrajectoryError as exc:
        raise ConfigError(KEY, "out_of_range", f"{exc.detail} (t_s={exc.t_s}, run.seed={seed})") from exc
    check_generated_flight(fs.states, seed)
    set_flag("flight_generation_s", time.perf_counter() - t_start)
    return fs


def sample_along_axes(values, states) -> np.ndarray:
    """Length axis a of the generation samples: UF-02-11 axis a with attitude pointing, else v / |v|."""
    ant = antenna_mode(values)
    if ant == "velocity":
        v = np.asarray(states.vel_mps)
        return v / np.linalg.norm(v, axis=1, keepdims=True)
    from ..attitude import build_antenna_axes
    return build_antenna_axes(states.pos_m, states.attitude_rad, frame_of(values),
                              values["radar.look_angle_rad"].value, _get(values, "radar.mount_squint_rad", 0.0),
                              values["radar.look_side"].value, ant, states.t_s)[:, 0]


def _crossing(t: np.ndarray, psi: np.ndarray, level: float, k0: int, forward: bool):
    """First time from sample k0 (forward or backward) where psi crosses level (linear between samples)."""
    rng = range(k0, len(t) - 1) if forward else range(k0 - 1, -1, -1)
    for k in rng:
        a, b = psi[k] - level, psi[k + 1] - level
        if a == 0.0:
            return float(t[k]), k
        if a * b < 0.0 or b == 0.0:
            f = a / (a - b)
            return float(t[k] + f * (t[k + 1] - t[k])), k
    return None, None


def _shortfall_samples(t: np.ndarray, psi: np.ndarray, level: float, e: int) -> int:
    """Generation samples missing beyond end sample e until psi would reach level (local rate at that end)."""
    n = 1 if e == 0 else e - 1
    dt = abs(float(t[n] - t[e]))
    rate = abs(float(psi[n] - psi[e])) / dt
    if rate <= 0.0:
        return len(t)
    return max(1, int(math.ceil(abs(float(psi[e]) - level) / rate / dt)))


def beam_centre_pulse_window(values, states, points: np.ndarray, psi_ap: float, prf: float):
    """[t_a, t_b] (with margins) and u_ref of the beam-centre rule: the union over the points of the times where
    psi = asin(d . u_ref) runs through psi_c +- Psi/2. u_ref is the mean horizontal direction of the samples in the
    interval, fixed by two iterations."""
    from ..attitude import aperture_reference, find_beam_centre
    t = np.asarray(states.t_s)
    pos = np.asarray(states.pos_m)
    vel = np.asarray(states.vel_mps)
    along = sample_along_axes(values, states)
    u_ref = aperture_reference(vel)
    for _ in range(3):                          # initial, then two fixed-point iterations
        _, bc = find_beam_centre(pos, vel, along, points, u_ref=u_ref)
        lo, hi, rate = np.inf, -np.inf, []
        for p in range(points.shape[0]):
            d = points[p] - pos
            psi = np.arcsin(np.clip((d / np.linalg.norm(d, axis=1, keepdims=True)) @ u_ref, -1.0, 1.0))
            kc = int(bc.pulse_index[p])
            ta, ka = _crossing(t, psi, bc.squint_rad[p] + psi_ap / 2.0, kc, forward=False)
            tb, kb = _crossing(t, psi, bc.squint_rad[p] - psi_ap / 2.0, kc, forward=True)
            if ta is None or tb is None:
                ta2, _ = _crossing(t, psi, bc.squint_rad[p] + psi_ap / 2.0, kc, forward=True)
                tb2, _ = _crossing(t, psi, bc.squint_rad[p] - psi_ap / 2.0, kc, forward=False)
                ta, tb = (ta if ta is not None else ta2), (tb if tb is not None else tb2)
            if ta is None or tb is None:
                short = _shortfall_samples(t, psi, bc.squint_rad[p] + psi_ap / 2.0, 0) if ta is None \
                    else _shortfall_samples(t, psi, bc.squint_rad[p] - psi_ap / 2.0, len(t) - 1)
                raise ConfigError(f"{KEY}.segments", "out_of_range",
                                  f"flight too short for processed aperture, short by {short} samples")
            if ta > tb:
                ta, tb = tb, ta
            lo, hi = min(lo, ta), max(hi, tb)
            k = min(max(kc, 1), len(t) - 2)
            rate.append(abs(psi[k + 1] - psi[k - 1]) / (t[k + 1] - t[k - 1]))
        sel = (t >= lo) & (t <= hi)
        if np.count_nonzero(sel) >= 2:
            u_ref = aperture_reference(vel[sel])
    margin = max(1.0 / prf, 0.01 * psi_ap / max(min(rate), 1e-12))
    return lo - margin, hi + margin, u_ref


def flight_pulse_times(values, states, points: np.ndarray, psi_ap: float, prf: float):
    """(t0, n_pulses) of the beam-centre rule; a user t0_s or n_pulses fixes that one."""
    ta, tb, _ = beam_centre_pulse_window(values, states, points, psi_ap, prf)
    t0_user = _get(values, "platform.t0_s")
    n_user = _get(values, "platform.n_pulses")
    if t0_user is not None and n_user is not None:
        t0, n = float(t0_user), int(n_user)
    elif t0_user is not None:
        t0 = float(t0_user)
        n = max(2, int(math.ceil((tb - t0) * prf)) + 1)
    else:
        n = int(n_user) if n_user is not None else max(2, int(math.ceil((tb - ta) * prf)) + 1)
        t0 = 0.5 * (ta + tb) - (n - 1) / (2.0 * prf)
    t = np.asarray(states.t_s)
    t_last = t0 + (n - 1) / prf
    if t0 < t[0] - 1e-9 or t_last > t[-1] + 1e-9:
        short = int(math.ceil(max(t[0] - t0, t_last - t[-1]) / float(t[1] - t[0])))
        raise ConfigError(f"{KEY}.segments", "out_of_range",
                          f"flight too short for processed aperture: pulses [{t0:.3f}, {t_last:.3f}] s outside the "
                          f"flight [{t[0]:.3f}, {t[-1]:.3f}] s, short by {short} samples")
    return t0, n


def judgement_points(values, curvature_frame: EnuFrame | None) -> np.ndarray:
    """Grid corners and centre (grid.z_m) and point/canonical targets, moved onto the ellipsoid with curvature."""
    ox, oy = values["grid.origin_m"].value
    dx, dy = values["grid.spacing_m"].value
    nx, ny = values["grid.size"].value
    z = float(values["grid.z_m"].value)
    xs, ys = (ox, ox + (nx - 1) * dx), (oy, oy + (ny - 1) * dy)
    pts = [[x, y, z] for x in xs for y in ys] + [[0.5 * (xs[0] + xs[1]), 0.5 * (ys[0] + ys[1]), z]]
    pts += [list(t["position_m"]) for t in values["scene.targets"].value if t["kind"] in ("point", "canonical")]
    p = np.asarray(pts, dtype=np.float64)
    if curvature_frame is not None:
        from ..curvature import move_points
        p = move_points(p, curvature_frame)
    return p


def flight_view(values, fs, t0: float, n: int, prf: float) -> tuple[dict, np.ndarray, np.ndarray]:
    """Consumer view of the platform keys for the IF-01 rules: position at the aperture centre, mean speed and the
    heading of u_ref (ENU, counter-clockwise from East). Returns (view, pulse positions, pulse velocities)."""
    from ..trajectory import hermite_interpolate
    tk = t0 + np.arange(n) / prf
    pos, vel = hermite_interpolate(fs.states, tk)
    from ..attitude import aperture_reference
    u = aperture_reference(vel)
    mid = 0.5 * (tk[0] + tk[-1])
    pm, _ = hermite_interpolate(fs.states, np.array([mid]))
    W = dict(values)
    W["platform.position_m"] = ConfigValue(tuple(float(x) for x in pm[0]), "m", True)
    W["platform.speed_mps"] = ConfigValue(float(np.mean(np.linalg.norm(vel, axis=1))), "m/s", True)
    W["platform.heading_rad"] = ConfigValue(math.atan2(u[1], u[0]), "rad", True)
    W["platform.t0_s"] = ConfigValue(float(t0), "s", True)
    W["platform.n_pulses"] = ConfigValue(int(n), "1", True)
    return W, pos, vel


def file_mesh_refs(values, base_dir=None) -> dict:
    """{target id: reference point [3]} of the file meshes: the mean of their loaded ENU vertices (UF-01-09 applies
    units, yaw and translate). A file mesh has no vertices in the config, so IF-01 loads it once here (3-Gate
    2026-12-19, A3); inline meshes use their vertices directly."""
    from . import mesh
    files = [t for t in values["scene.targets"].value if t["kind"] == "mesh" and "file" in t]
    if not files:
        return {}
    srcs = mesh.load_mesh_sources(files, base_dir)[0]
    return {k: np.asarray(s.vertices_m, dtype=np.float64).mean(axis=0) for k, s in srcs.items()}


def curvature_view(values, frame: EnuFrame, mesh_refs: dict | None = None) -> dict:
    """Scene targets moved onto the ellipsoid (UF-03-28) for the receive-window and side checks."""
    from ..curvature import move_targets
    W = dict(values)
    W["scene.targets"] = ConfigValue(move_targets(list(values["scene.targets"].value), frame, mesh_refs), "1",
                                     values["scene.targets"].defaulted)
    return W


GRID_LATTICE = 9


def curvature_grid_view(W: dict, values, frame: EnuFrame) -> dict:
    """Grid keys of the consumer view with earth_curvature: grid.z_m = the moved grid-centre height (incidence) and
    grid.z_span_m = (lowest, highest) moved height of a 9 x 9 lattice over the grid (3-Gate 2026-12-19, A6), so the
    receive-window regions bracket the curved grid the image is formed on."""
    from ..curvature import move_points
    W = dict(W)
    W["grid.z_m"] = ConfigValue(float(judgement_points(values, frame)[4, 2]), "m", True)
    ox, oy = values["grid.origin_m"].value
    dx, dy = values["grid.spacing_m"].value
    nx, ny = values["grid.size"].value
    xs, ys = np.meshgrid(np.linspace(ox, ox + (nx - 1) * dx, GRID_LATTICE),
                         np.linspace(oy, oy + (ny - 1) * dy, GRID_LATTICE))
    z0 = float(values["grid.z_m"].value)
    q = move_points(np.column_stack([xs.ravel(), ys.ravel(), np.full(xs.size, z0)]), frame)
    W["grid.z_span_m"] = ConfigValue((float(q[:, 2].min()), float(q[:, 2].max())), "m", True)
    return W


def copy_values(values: Mapping) -> dict:
    return {k: copy.copy(v) for k, v in values.items()}
