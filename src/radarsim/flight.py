"""IF-02 (P2-1, 2026-12-18) — flight plan and turbulence.

UF-02-08 generate_flight_plan    UF-02-09 apply_turbulence

Kinematics on the WGS84 ellipsoid (rd/assumptions_and_constraints_p2.md, REQ-051): the state (phi, lambda, h, theta)
is integrated by RK4 at the generation sample interval, with sub-steps split at segment and ramp boundaries. theta
is the foot-point geodesic azimuth alpha_f in level and climb segments (geodesic transport alpha_f' = lambda' sin phi
= s' sin alpha_f tan phi / N) and the air-velocity heading psi_a in turns (psi_a' = lambda' sin phi + g tan phi_b /
V_a). The horizontal ground velocity (V_N, V_E) at flight height gives phi' = V_N / (M + h) and
lambda' = V_E / ((N + h) cos phi); this is the exact form of s' = V_h R_alpha / (R_alpha + h).
"""
from __future__ import annotations

import math

import numpy as np
from scipy.linalg import expm, solve_continuous_lyapunov

from .calibration.geodesy import convert_enu_geodetic, geodetic_to_ecef
from .constants import WGS84_A, WGS84_E2
from .errors import ConfigError, TrajectoryError
from .types import EnuFrame, FlightStates, StateVectors

G0 = 9.80665
DEFAULT_ROLL_RATE = math.radians(10.0)
DEFAULT_PITCH_RATE = math.radians(1.0)
DEFAULT_SAMPLE_RATE_HZ = 100.0
DRYDEN_L_M = 533.4                     # 1750 ft (MIL-F-8785C 3.7.2.1)
CRAB_LIMIT = math.radians(30.0)
KEY = "platform.flight_plan"


# ------------------------------------------------------------------ helpers
def _mn(phi: float):
    s2 = math.sin(phi) ** 2
    w = math.sqrt(1.0 - WGS84_E2 * s2)
    return WGS84_A * (1.0 - WGS84_E2) / w ** 3, WGS84_A / w


def segment_profile(seg: dict) -> tuple:
    """(entry/exit time t_e, peak value, kind) of a segment; the ramp value at local time tau is profile_value."""
    kind = seg["kind"]
    d = float(seg["duration_s"])
    if kind == "turn":
        peak = float(seg["bank_rad"])
        rate = float(seg.get("roll_rate_rad_s", DEFAULT_ROLL_RATE))
    elif kind == "climb":
        peak = float(seg["path_angle_rad"])
        rate = float(seg.get("pitch_rate_rad_s", DEFAULT_PITCH_RATE))
    else:
        return 0.0, 0.0, kind
    return abs(peak) / rate, peak, kind


def profile_value(seg: dict, tau: float) -> float:
    te, peak, kind = segment_profile(seg)
    if kind == "level" or peak == 0.0:
        return 0.0
    d = float(seg["duration_s"])
    f = min(1.0, tau / te, (d - tau) / te) if te > 0 else 1.0
    return peak * max(f, 0.0)


def _wind(plan: dict):
    w = plan.get("wind")
    if not w:
        return 0.0, 0.0
    return float(w.get("speed_mps", 0.0)), float(w.get("from_rad", 0.0))


class _Kin:
    """Velocity and attitude of the flight state y = (phi, lam, h, theta) in segment seg at local time tau."""

    def __init__(self, plan: dict):
        self.va = float(plan["airspeed_mps"])
        self.W, self.wfrom = _wind(plan)

    def ground(self, y, seg, tau):
        phi, _lam, h, th = y
        M, N = _mn(phi)
        kind = seg["kind"]
        W, wf = self.W, self.wfrom
        if kind == "turn":
            psi = th
            vn = self.va * math.cos(psi) - W * math.cos(wf)
            ve = self.va * math.sin(psi) - W * math.sin(wf)
            alpha = math.atan2(ve, vn)
            vh = math.hypot(vn, ve)
            hdot = 0.0
            gam = 0.0
            bank = profile_value(seg, tau)
            crab = _wrap(psi - alpha)
        else:
            gam = profile_value(seg, tau) if kind == "climb" else 0.0
            alpha = math.atan2((N + h) / N * math.sin(th), (M + h) / M * math.cos(th))
            wperp = W * math.sin(wf - alpha)
            wpar = -W * math.cos(wf - alpha)
            vac = self.va * math.cos(gam)
            sb = wperp / vac
            if abs(sb) >= 1.0:
                raise ConfigError(KEY, "out_of_range", f"crosswind {wperp:.3f} m/s exceeds the air speed", W)
            crab = math.asin(sb)
            vh = vac * math.cos(crab) + wpar
            hdot = self.va * math.sin(gam)
            bank = 0.0
            psi = alpha + crab
            vn, ve = vh * math.cos(alpha), vh * math.sin(alpha)
        return vn, ve, hdot, alpha, vh, psi, crab, bank, gam, M, N

    def deriv(self, y, seg, tau):
        phi, _lam, h, th = y
        vn, ve, hdot, _a, _vh, _psi, _c, bank, _g, M, N = self.ground(y, seg, tau)
        cphi = math.cos(phi)
        if abs(cphi) < math.cos(math.radians(89.9)):
            raise TrajectoryError("polar latitude", None)
        phid = vn / (M + h)
        lamd = ve / ((N + h) * cphi)
        thd = lamd * math.sin(phi)
        if seg["kind"] == "turn":
            thd += G0 * math.tan(bank) / self.va
        return (phid, lamd, hdot, thd)


def _wrap(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def _convert_theta(kin: _Kin, y, seg_from, tau_from, seg_to):
    """theta meaning changes between turn (psi_a) and level/climb (alpha_f) at a segment boundary."""
    a_turn = seg_from["kind"] == "turn"
    b_turn = seg_to["kind"] == "turn"
    if a_turn == b_turn:
        return y
    phi, lam, h, _th = y
    vn, ve, _hd, alpha, _vh, psi, *_ = kin.ground(y, seg_from, tau_from)
    if b_turn:
        return (phi, lam, h, psi)
    M, N = _mn(phi)
    af = math.atan2(N / (N + h) * math.sin(alpha), M / (M + h) * math.cos(alpha))
    return (phi, lam, h, af)


def _rk4(kin, y, seg, tau0, dt):
    k1 = kin.deriv(y, seg, tau0)
    y2 = tuple(a + 0.5 * dt * b for a, b in zip(y, k1))
    k2 = kin.deriv(y2, seg, tau0 + 0.5 * dt)
    y3 = tuple(a + 0.5 * dt * b for a, b in zip(y, k2))
    k3 = kin.deriv(y3, seg, tau0 + 0.5 * dt)
    y4 = tuple(a + dt * b for a, b in zip(y, k3))
    k4 = kin.deriv(y4, seg, tau0 + dt)
    return tuple(a + dt / 6.0 * (b + 2 * c + 2 * d + e) for a, b, c, d, e in zip(y, k1, k2, k3, k4))


def start_geodetic(plan: dict, frame: EnuFrame) -> tuple:
    """(phi rad, lambda rad, h m) of the plan start ({lat_rad, lon_rad, h_m} or {position_m [2], h_m} in E)."""
    st = plan["start"]
    if "position_m" in st:
        from .curvature import move_points
        x, y = (float(v) for v in st["position_m"])
        p = move_points(np.array([[x, y, float(st["h_m"]) - frame.h0_m]]), frame)
        g = convert_enu_geodetic(p, frame, "to_geodetic")[0]
        return math.radians(g[0]), math.radians(g[1]), float(st["h_m"])
    return float(st["lat_rad"]), float(st["lon_rad"]), float(st["h_m"])


def _integrate(kin, y, segs, starts, bounds, times, rows, seg_at):
    """RK4 over the generation samples, sub-steps split at segment and ramp boundaries; fills rows in place."""
    m = times.shape[0]
    cur = 0
    for k in range(m):
        tk = times[k]
        try:
            y, cur = _step(kin, y, cur, k, segs, starts, bounds, times, rows, seg_at)
        except TrajectoryError as exc:          # a derivative without its time (polar latitude): name the step (A9)
            if exc.t_s is not None:
                raise
            raise TrajectoryError(exc.detail, float(tk)) from exc


def _step(kin, y, cur, k, segs, starts, bounds, times, rows, seg_at):
    """Record sample k and integrate to sample k + 1."""
    m = times.shape[0]
    tk = times[k]
    si = seg_at(tk)
    if si != cur:
        y = _convert_theta(kin, y, segs[cur], tk - starts[cur], segs[si])
        cur = si
    rows[k] = _record(kin, y, segs[cur], tk - starts[cur])
    if k == m - 1:
        return y, cur
    t1 = times[k + 1]
    cuts = [b for b in bounds if tk + 1e-12 < b < t1 - 1e-12]
    a = tk
    for b in cuts + [t1]:
        mid = 0.5 * (a + b)
        si = seg_at(mid)
        if si != cur:
            y = _convert_theta(kin, y, segs[cur], a - starts[cur], segs[si])
            cur = si
        y = _rk4(kin, y, segs[cur], a - starts[cur], b - a)
        a = b
    return y, cur


# ------------------------------------------------------------------ UF-02-08
def generate_flight_plan(plan: dict, frame: EnuFrame):
    """UF-02-08: nominal StateVectors (E, attitude), segment list and crab [M] of a flight plan (angles in rad)."""
    segs = list(plan["segments"])
    fs = float(plan.get("sample_rate_hz", DEFAULT_SAMPLE_RATE_HZ))
    dt = 1.0 / fs
    starts, t = [], 0.0
    seg_rows = []
    for i, s in enumerate(segs):
        d = float(s["duration_s"])
        te, _peak, kind = segment_profile(s)
        if 2.0 * te > d * (1 + 1e-12):
            raise ConfigError(f"{KEY}.segments[{i}]", "out_of_range",
                              f"segment {i}: entry + exit {2 * te:.3f} s > duration {d} s", d)
        starts.append(t)
        win = (t, t + d) if kind == "level" else (t + te, t + d - te)
        seg_rows.append({"kind": kind, "t_start_s": t, "t_end_s": t + d, "window_s": win})
        t += d
    total = t
    m = max(2, int(math.floor(total * fs + 1e-9)) + 1)
    times = np.arange(m, dtype=np.float64) / fs
    kin = _Kin(plan)
    phi, lam, h = start_geodetic(plan, frame)
    chi0 = float(plan["course_rad"])
    seg0 = segs[0]
    if seg0["kind"] == "turn":                  # start heading: the crab that holds the course in still segments
        y0 = (phi, lam, h, chi0)
        lvl = {"kind": "level", "duration_s": 1.0}
        psi = kin.ground(_to_af(y0), lvl, 0.0)[5]
        y = (phi, lam, h, psi)
    else:
        y = _to_af((phi, lam, h, chi0))
    bounds = []
    for i, s in enumerate(segs):
        te, _p, kind = segment_profile(s)
        bounds += [starts[i], starts[i] + float(s["duration_s"])]
        if kind != "level":
            bounds += [starts[i] + te, starts[i] + float(s["duration_s"]) - te]
    bounds = sorted(set(bounds))

    def seg_at(tt):
        for i in range(len(segs) - 1, -1, -1):
            if tt >= starts[i] - 1e-12:
                return i
        return 0

    rows = np.zeros((m, 11))
    _integrate(kin, y, segs, starts, bounds, times, rows, seg_at)
    lat, lon, hh = rows[:, 0], rows[:, 1], rows[:, 2]
    from .attitude import r_e_from_ecef, r_ecef_from_ned, unwrap_adjacent
    R = r_e_from_ecef(frame)
    o = geodetic_to_ecef(frame.lat0_deg, frame.lon0_deg, frame.h0_m)
    X = geodetic_to_ecef(np.degrees(lat), np.degrees(lon), hh)
    pos = (X - o) @ R.T
    vned = np.column_stack([rows[:, 3], rows[:, 4], -rows[:, 5]])
    vel = np.einsum("ij,kjl,kl->ki", R, r_ecef_from_ned(lat, lon), vned)
    crab = rows[:, 7]
    if np.any(np.abs(crab) > CRAB_LIMIT * (1 + 1e-12)):
        i = int(np.argmax(np.abs(crab) > CRAB_LIMIT * (1 + 1e-12)))
        raise ConfigError(KEY, "out_of_range",
                          f"crab {math.degrees(crab[i]):.4f} deg > 30 deg at t = {times[i]:.3f} s", float(crab[i]))
    att = np.column_stack([rows[:, 8], rows[:, 9], unwrap_adjacent(rows[:, 6])])
    nominal = StateVectors(times, pos, vel, att, "flight_plan")
    return nominal, seg_rows, crab


def _to_af(y):
    phi, lam, h, alpha = y
    M, N = _mn(phi)
    return (phi, lam, h, math.atan2(N / (N + h) * math.sin(alpha), M / (M + h) * math.cos(alpha)))


def _record(kin, y, seg, tau):
    vn, ve, hdot, alpha, vh, psi, crab, bank, gam, _M, _N = kin.ground(y, seg, tau)
    return (y[0], y[1], y[2], vn, ve, hdot, psi, crab, bank, gam, alpha)


# ------------------------------------------------------------------ UF-02-09
def turbulence_defaults(spec: dict) -> dict:
    s = dict(spec)
    s.setdefault("model", "dryden")
    s.setdefault("length_m", [DRYDEN_L_M] * 3)
    s.setdefault("response_tau_s", 1.0)
    s.setdefault("autopilot_tau_s", 10.0)
    s.setdefault("attitude_sigma_rad", [0.0, 0.0, 0.0])
    s.setdefault("attitude_tau_s", [1.0, 1.0, 1.0])
    return s


def axis_system(sigma: float, length_m: float, airspeed: float, t_r: float, t_ap: float, axis: int):
    """Continuous (A, B) of one air axis: Dryden shaping filter -> 1/(1 + T_r s) -> path hold.

    Axis 0 (forward, u): first order, states (gust, w_f, delta_p). Axes 1, 2 (v, w): second order, states (x1, x2,
    w_f, delta_p) with gust = sigma sqrt(tau)/tau^2 (x1 + sqrt(3) tau x2), tau = L / V_a (Taylor omega = Omega V_a).
    Driven by unit white noise dW (E dW^2 = dt), the gust has the one-sided spectrum Phi(omega / V_a) / V_a of
    MIL-F-8785C 3.7.1.2 and variance sigma^2."""
    tau = length_m / airspeed
    if axis == 0:
        A = np.array([[-1.0 / tau, 0.0, 0.0], [1.0 / t_r, -1.0 / t_r, 0.0], [0.0, 1.0, -1.0 / t_ap]])
        B = np.array([sigma * math.sqrt(2.0 / tau), 0.0, 0.0])
        return A, B
    k = sigma * math.sqrt(tau) / tau ** 2
    A = np.array([[0.0, 1.0, 0.0, 0.0],
                  [-1.0 / tau ** 2, -2.0 / tau, 0.0, 0.0],
                  [k / t_r, k * math.sqrt(3.0) * tau / t_r, -1.0 / t_r, 0.0],
                  [0.0, 0.0, 1.0, -1.0 / t_ap]])
    B = np.array([0.0, 1.0, 0.0, 0.0])
    return A, B


def _psd_factor(Q: np.ndarray) -> np.ndarray:
    """Symmetric eigen factor V sqrt(Lambda) (negative eigenvalues set to 0)."""
    Q = 0.5 * (Q + Q.T)
    lam, V = np.linalg.eigh(Q)
    return V * np.sqrt(np.clip(lam, 0.0, None))[None, :]


def discretize(A: np.ndarray, B: np.ndarray, dt: float):
    """Exact discretisation: Phi = expm(A dt), Q_d by Van Loan, stationary covariance by Lyapunov; eigen factors."""
    n = A.shape[0]
    Q = np.outer(B, B)
    F = expm(np.block([[-A, Q], [np.zeros((n, n)), A.T]]) * dt)
    Phi = F[n:, n:].T
    Qd = Phi @ F[:n, n:]
    if np.all(Q == 0.0):
        return Phi, np.zeros((n, n)), np.zeros((n, n))
    P = solve_continuous_lyapunov(A, -Q)
    return Phi, _psd_factor(Qd), _psd_factor(P)


def apply_turbulence(spec: dict | None, nominal: StateVectors, segments, crab_rad: np.ndarray, airspeed_mps: float,
                     rng: np.random.Generator | None, frame: EnuFrame, nominal_attitude: np.ndarray | None = None
                     ) -> FlightStates:
    """UF-02-09: nominal flight + Dryden position deviation (air-velocity axes) + Gauss-Markov attitude
    perturbation -> FlightStates. Draw order: axes forward, right, down, roll, pitch, yaw; standard_normal((M, n_i))
    per axis (row 0 initial stationary state, rows 1 .. M-1 steps)."""
    att_nom = np.asarray(nominal.attitude_rad if nominal_attitude is None else nominal_attitude, dtype=np.float64)
    if spec is None:
        return FlightStates(nominal, att_nom, None, tuple(segments), np.asarray(crab_rad), nominal.pos_m)
    if rng is None:
        raise ValueError("turbulence stream required")
    s = turbulence_defaults(spec)
    t = np.asarray(nominal.t_s, dtype=np.float64)
    M = t.shape[0]
    dt = float(t[1] - t[0])
    sig = [float(v) for v in s["sigma_mps"]]
    L = [float(v) for v in s["length_m"]]
    tr, tap = float(s["response_tau_s"]), float(s["autopilot_tau_s"])
    dp = np.zeros((M, 3))
    dpd = np.zeros((M, 3))
    for ax in range(3):
        A, B = axis_system(sig[ax], L[ax], airspeed_mps, tr, tap, ax)
        n = A.shape[0]
        z = rng.standard_normal((M, n))
        if sig[ax] == 0.0:
            continue
        Phi, Lq, Lp = discretize(A, B, dt)
        w = z[1:] @ Lq.T
        x = np.empty((M, n))
        x[0] = Lp @ z[0]
        xi = x[0]
        for k in range(1, M):
            xi = Phi @ xi + w[k - 1]
            x[k] = xi
        dp[:, ax] = x[:, -1]
        dpd[:, ax] = x[:, -2] - x[:, -1] / tap
    asig = [float(v) for v in s["attitude_sigma_rad"]]
    atau = [float(v) for v in s["attitude_tau_s"]]
    pert = np.zeros((M, 3))
    for ax in range(3):
        z = rng.standard_normal((M, 1))[:, 0]
        if asig[ax] == 0.0:
            continue
        rho = math.exp(-dt / atau[ax])
        c = asig[ax] * math.sqrt(1.0 - rho * rho)
        a = np.empty(M)
        a[0] = asig[ax] * z[0]
        from scipy.signal import lfilter
        a[1:] = lfilter([c], [1.0, -rho], z[1:], zi=[rho * a[0]])[0]
        pert[:, ax] = a
    from .attitude import r_e_from_ned
    Rn = r_e_from_ned(nominal.pos_m, frame)                         # [M,3,3] E <- NED(a)
    yaw = att_nom[:, 2]
    f_ned = np.column_stack([np.cos(yaw), np.sin(yaw), np.zeros(M)])
    r_ned = np.column_stack([-np.sin(yaw), np.cos(yaw), np.zeros(M)])
    d_ned = np.tile([0.0, 0.0, 1.0], (M, 1))
    axes = np.stack([np.einsum("kij,kj->ki", Rn, v) for v in (f_ned, r_ned, d_ned)], axis=2)   # columns f, r, d
    dp_e = np.einsum("kij,kj->ki", axes, dp)
    dpd_e = np.einsum("kij,kj->ki", axes, dpd)
    fe = axes[:, :, 0]
    fdot = np.gradient(fe, t, axis=0) if M > 2 else np.zeros_like(fe)
    de = axes[:, :, 2]
    wz = np.einsum("ki,ki->k", np.cross(fe, fdot), de)
    vel = np.asarray(nominal.vel_mps) + dpd_e + np.cross(wz[:, None] * de, dp_e)
    pos = np.asarray(nominal.pos_m) + dp_e
    att = att_nom + pert
    if not (np.all(np.isfinite(pos)) and np.all(np.isfinite(vel)) and np.all(np.isfinite(att))):
        bad = ~(np.all(np.isfinite(pos), axis=1) & np.all(np.isfinite(vel), axis=1) & np.all(np.isfinite(att), axis=1))
        raise TrajectoryError("non-finite turbulent state", float(t[int(np.argmax(bad))]))
    states = StateVectors(t, pos, vel, att, "flight_plan")
    turb = {"delta_p_m": dp, "attitude_perturbation_rad": pert,
            "rms": {"position_m": np.sqrt(np.mean(dp ** 2, axis=0)),
                    "attitude_rad": np.sqrt(np.mean(pert ** 2, axis=0))}}
    return FlightStates(states, att_nom, turb, tuple(segments), np.asarray(crab_rad), np.asarray(nominal.pos_m))
