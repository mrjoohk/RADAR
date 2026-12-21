"""P2-2 troposphere: excess delay and gas/rain attenuation along straight legs (UF-04-18 .. UF-04-25).

UF-04-18 reference_profile          ITU-R P.835-7 Annex 1 reference atmosphere (T, P, rho, e)
UF-04-19 gas_specific_attenuation   ITU-R P.676-13 Annex 1 line-by-line gamma_o, gamma_w (dB/km)
UF-04-20 rain_coefficients          ITU-R P.838-3 eqs (2)-(3); combine_rain eqs (4)-(5)
UF-04-21 build_atmosphere_model     cumulative gas table and rain coefficients at f_c (P22-D3)
UF-04-22 point_heights              model height h and unit up vector (h0 + z, or geodetic height with curvature)
UF-04-23 leg_excess_path            closed-form straight-leg integral of N = N_s exp(-h/H) (+ first-order sag, Q-67)
UF-04-24 leg_attenuation            gas table + uniform rain below h_R, per polarization
UF-04-25 pair_atmosphere            transmit/receive leg geometry (P22-D2) -> delta tau, amplitude factor

The array functions take xp (numpy or cupy) so the GPU synthesis evaluates the same expressions (P22-D11).
Rec. ITU-R tables: radarsim/itu_tables.py (generated from the PDFs, P22-D8).
"""
from __future__ import annotations

import math
import threading
import time
from typing import Mapping

import numpy as np

from . import itu_tables as tab
from .constants import C0
from .errors import SignalError
from .types import AtmosphereModel, EnuFrame, LegAtmosphere

H_TOP_M = 100_000.0          # P.835 reference atmosphere upper limit
H_STEP_M = 10.0              # cumulative gas table spacing (P22-D3)
EQUAL_H_M = 1e-3             # legs with |h_a - h_x| below this use the point limit
GEOPOT_R_KM = 6356.766       # P.835-7 eq (1a)
DEFAULT_REFRACTIVITY = {"surface_n": 315.0, "scale_height_m": 7350.0}     # P.453-14 eq (11)
DEFAULT_RHO0_GM3 = 7.5                                                    # P.835-7 eq (6)

# P.835-7 eqs (2a-g), (3a-g): (H_lo km', H_hi km', T(H), P(H)) with the printed base pressures
_SEGMENTS = (
    (0.0, 11.0, lambda H: 288.15 - 6.5 * H, lambda H: 1013.25 * (288.15 / (288.15 - 6.5 * H)) ** (-34.1632 / 6.5)),
    (11.0, 20.0, lambda H: 216.65 + 0.0 * H, lambda H: 226.3226 * np.exp(-34.1632 * (H - 11.0) / 216.65)),
    (20.0, 32.0, lambda H: 216.65 + (H - 20.0), lambda H: 54.74980 * (216.65 / (216.65 + (H - 20.0))) ** 34.1632),
    (32.0, 47.0, lambda H: 228.65 + 2.8 * (H - 32.0),
     lambda H: 8.680422 * (228.65 / (228.65 + 2.8 * (H - 32.0))) ** (34.1632 / 2.8)),
    (47.0, 51.0, lambda H: 270.65 + 0.0 * H, lambda H: 1.109106 * np.exp(-34.1632 * (H - 47.0) / 270.65)),
    (51.0, 71.0, lambda H: 270.65 - 2.8 * (H - 51.0),
     lambda H: 0.6694167 * (270.65 / (270.65 - 2.8 * (H - 51.0))) ** (-34.1632 / 2.8)),
    (71.0, 84.852, lambda H: 214.65 - 2.0 * (H - 71.0),
     lambda H: 0.03956649 * (214.65 / (214.65 - 2.0 * (H - 71.0))) ** (-34.1632 / 2.0)),
)
_P_UPPER = (95.571899, -4.011801, 6.424731e-2, -4.789660e-4, 1.340543e-6)          # P.835-7 eq (5)


_TIMER = {"s": 0.0}
_TIMER_LOCK = threading.Lock()


def timer_reset() -> None:
    """UF-09-04 (P2-2): time spent in UF-04-21 and UF-04-25 since the reset (summed over worker threads)."""
    with _TIMER_LOCK:
        _TIMER["s"] = 0.0


def timer_value() -> float:
    with _TIMER_LOCK:
        return _TIMER["s"]


def _add_time(dt: float) -> None:
    with _TIMER_LOCK:
        _TIMER["s"] += dt


def _xp_of(a):
    try:
        import cupy as cp  # noqa: F401
        if type(a).__module__.startswith("cupy"):
            return cp
    except ImportError:
        pass
    return np


# ------------------------------------------------------------------ UF-04-18
def reference_profile(h_m, rho0_gm3: float, xp=np):
    """T_K, P_hPa (total), rho_gm3, e_hPa at geometric heights h_m in [0, 100 km] (P.835-7 Annex 1)."""
    h = xp.asarray(h_m, dtype=xp.float64)
    if h.size and not bool(xp.all(xp.isfinite(h)) and xp.all(h >= -1e-9) and xp.all(h <= H_TOP_M * (1 + 1e-12))):
        raise SignalError("height outside ITU-R reference atmosphere")
    if not (0.0 <= rho0_gm3 <= 30.0):
        raise SignalError(f"surface water vapour density {rho0_gm3} outside [0, 30] g/m3")
    Z = xp.clip(h, 0.0, H_TOP_M) / 1000.0
    H = GEOPOT_R_KM * Z / (GEOPOT_R_KM + Z)
    T = xp.zeros_like(Z)
    P = xp.zeros_like(Z)
    for lo, hi, ft, fp in _SEGMENTS:
        sel = (H >= lo) & (H < hi) if hi < 84.852 else (H >= lo) & (Z < 86.0)
        Hs = xp.clip(H, lo, hi)                      # evaluate each segment inside its own range only
        T = xp.where(sel, ft(Hs), T)
        P = xp.where(sel, fp(Hs), P)                 # np.exp in the lambdas dispatches to cupy arrays
    up = Z >= 86.0
    Zu = xp.clip(Z, 86.0, 100.0)
    Tu = xp.where(Zu <= 91.0, 186.8673,
                  263.1905 - 76.3232 * xp.sqrt(xp.clip(1.0 - ((Zu - 91.0) / 19.9429) ** 2, 0.0, None)))
    Pu = xp.exp(_P_UPPER[0] + Zu * (_P_UPPER[1] + Zu * (_P_UPPER[2] + Zu * (_P_UPPER[3] + Zu * _P_UPPER[4]))))
    T = xp.where(up, Tu, T)
    P = xp.where(up, Pu, P)
    if rho0_gm3 == 0.0:                              # dry atmosphere setting: no mixing-ratio floor
        z0 = xp.zeros_like(Z)
        return T, P, z0, z0.copy()
    rho = rho0_gm3 * xp.exp(-Z / 2.0)
    e = rho * T / 216.7
    floor = e / P < 2e-6                              # eq (8) above the height where e/P = 2e-6
    rho = xp.where(floor, 2e-6 * P * 216.7 / T, rho)
    e = rho * T / 216.7
    return T, P, rho, e


# ------------------------------------------------------------------ UF-04-19
_LINE_CACHE: dict = {}


def _lines(xp):
    key = xp.__name__
    if key not in _LINE_CACHE:
        _LINE_CACHE[key] = (xp.asarray(np.array(tab.OXYGEN_LINES, dtype=np.float64)),
                            xp.asarray(np.array(tab.WATER_LINES, dtype=np.float64)))
    return _LINE_CACHE[key]


def gas_specific_attenuation(f_hz: float, p_dry_hpa, e_hpa, T_K, xp=np):
    """gamma_o, gamma_w (dB/km) by P.676-13 Annex 1 eqs (1)-(9); p is the dry-air pressure."""
    f = float(f_hz) / 1e9
    if not (1.0 <= f <= 1000.0):
        raise SignalError(f"frequency {f} GHz outside P.676 Annex 1 range [1, 1000] GHz")
    p = xp.asarray(p_dry_hpa, dtype=xp.float64)
    e = xp.asarray(e_hpa, dtype=xp.float64)
    T = xp.asarray(T_K, dtype=xp.float64)
    if p.shape != e.shape or p.shape != T.shape:
        raise SignalError("p, e, T shape mismatch")
    if p.size and not bool(xp.all(xp.isfinite(p) & xp.isfinite(e) & xp.isfinite(T)) and xp.all(p >= 0)
                            and xp.all(e >= 0) and xp.all(T > 0)):
        raise SignalError("invalid p, e or T for P.676")
    oxy, wat = _lines(xp)
    th = (300.0 / T)[..., None]
    pp, ee = p[..., None], e[..., None]

    def shape(fi, df, dl):
        return f / fi * ((df - dl * (fi - f)) / ((fi - f) ** 2 + df ** 2)
                         + (df - dl * (fi + f)) / ((fi + f) ** 2 + df ** 2))

    f0, a1, a2, a3, a4, a5, a6 = (oxy[:, i] for i in range(7))
    S = a1 * 1e-7 * pp * th ** 3 * xp.exp(a2 * (1.0 - th))
    df = a3 * 1e-4 * (pp * th ** (0.8 - a4) + 1.1 * ee * th)
    df = xp.sqrt(df ** 2 + 2.25e-6)
    dl = (a5 + a6 * th) * 1e-4 * (pp + ee) * th ** 0.8
    n_o = xp.sum(S * shape(f0, df, dl), axis=-1)
    thd = 300.0 / T
    d = 5.6e-4 * (p + e) * thd ** 0.8
    n_d = f * p * thd ** 2 * (6.14e-5 * d / (d * d + f * f)
                              + 1.4e-12 * p * thd ** 1.5 / (1.0 + 1.9e-5 * f ** 1.5))
    g0, b1, b2, b3, b4, b5, b6 = (wat[:, i] for i in range(7))
    S = b1 * 1e-1 * ee * th ** 3.5 * xp.exp(b2 * (1.0 - th))
    df = b3 * 1e-4 * (pp * th ** b4 + b5 * ee * th ** b6)
    df = 0.535 * df + xp.sqrt(0.217 * df ** 2 + 2.1316e-12 * g0 ** 2 / th)
    n_w = xp.sum(S * shape(g0, df, 0.0), axis=-1)
    return 0.1820 * f * (n_o + n_d), 0.1820 * f * n_w


# ------------------------------------------------------------------ UF-04-20
def _p838_fit(lf: float, t: dict) -> float:
    return sum(a * math.exp(-((lf - b) / c) ** 2) for a, b, c in zip(t["a"], t["b"], t["c"])) + t["m"] * lf + t["c0"]


def rain_coefficients(f_hz: float) -> tuple[float, float, float, float]:
    """k_H, alpha_H, k_V, alpha_V at f (P.838-3 eqs (2), (3), Tables 1-4)."""
    f = float(f_hz) / 1e9
    if not (1.0 <= f <= 1000.0):
        raise SignalError(f"frequency {f} GHz outside P.838 range [1, 1000] GHz")
    lf = math.log10(f)
    return (10.0 ** _p838_fit(lf, tab.P838_KH), _p838_fit(lf, tab.P838_AH),
            10.0 ** _p838_fit(lf, tab.P838_KV), _p838_fit(lf, tab.P838_AV))


def combine_rain(k_h: float, a_h: float, k_v: float, a_v: float, elevation_rad, tau_rad: float, xp=np):
    """P.838-3 eqs (4), (5): k, alpha for path elevation theta and polarization tilt tau (H 0, V pi/2)."""
    if not (abs(tau_rad) < 1e-12 or abs(tau_rad - math.pi / 2) < 1e-12):
        raise SignalError("rain polarization tilt must be 0 (H) or pi/2 (V) (P2-A20)")
    c = xp.cos(xp.asarray(elevation_rad, dtype=xp.float64)) ** 2 * math.cos(2.0 * tau_rad)
    k = (k_h + k_v + (k_h - k_v) * c) / 2.0
    a = (k_h * a_h + k_v * a_v + (k_h * a_h - k_v * a_v) * c) / (2.0 * k)
    return k, a


# ------------------------------------------------------------------ UF-04-21
def gas_gamma_db_per_m(h_m, rho0_gm3: float, f_hz: float, xp=np):
    """gamma_o + gamma_w in dB/m at heights h (>= 0) through the reference atmosphere."""
    T, P, _rho, e = reference_profile(h_m, rho0_gm3, xp)
    go, gw = gas_specific_attenuation(f_hz, P - e, e, T, xp)
    return (go + gw) / 1000.0


def normalized_atmosphere(atm: Mapping) -> dict:
    """The sub-blocks of a normalized scene.atmosphere with defaults (refractivity / gases absent -> None)."""
    ref = atm.get("refractivity")
    gas = atm.get("gases")
    rain = atm.get("rain")
    return {"refractivity": None if ref is None else {**DEFAULT_REFRACTIVITY, **ref},
            "gases": None if gas is None else {"rho0_gm3": DEFAULT_RHO0_GM3, **gas},
            "rain": None if rain is None else dict(rain)}


def build_atmosphere_model(atm: Mapping, f_c_hz: float, frame: EnuFrame, earth_curvature: bool) -> AtmosphereModel:
    """UF-04-21: AtmosphereModel with the cumulative gas table (Simpson per 10 m cell) and P.838 coefficients."""
    t0 = time.perf_counter()
    a = normalized_atmosphere(atm)
    gases = None
    if a["gases"] is not None:
        rho0 = float(a["gases"]["rho0_gm3"])
        n = int(round(H_TOP_M / H_STEP_M))
        h = np.linspace(0.0, H_TOP_M, n + 1)
        g = gas_gamma_db_per_m(h, rho0, f_c_hz)
        gm = gas_gamma_db_per_m(h[:-1] + H_STEP_M / 2.0, rho0, f_c_hz)
        cum = np.concatenate([[0.0], np.cumsum(H_STEP_M / 6.0 * (g[:-1] + 4.0 * gm + g[1:]))])
        h.flags.writeable = False
        cum.flags.writeable = False
        gases = {"rho0_gm3": rho0, "h_m": h, "cum_db": cum, "gamma_surface_db_per_m": float(g[0])}
    rain = None
    if a["rain"] is not None:
        kh, ah, kv, av = rain_coefficients(f_c_hz)
        rain = {"rate_mm_h": float(a["rain"]["rate_mm_h"]), "height_m": float(a["rain"]["height_m"]),
                "k_h": kh, "alpha_h": ah, "k_v": kv, "alpha_v": av}
    ref = None if a["refractivity"] is None else {k: float(v) for k, v in a["refractivity"].items()}
    _add_time(time.perf_counter() - t0)
    return AtmosphereModel(frame=frame, earth_curvature=bool(earth_curvature), f_c_hz=float(f_c_hz),
                           refractivity=ref, gases=gases, rain=rain)


# ------------------------------------------------------------------ UF-04-22
def point_heights(points_m, model: AtmosphereModel) -> tuple[np.ndarray, np.ndarray]:
    """h (m) and unit up vector (E) of E points [n, 3]; host numpy (P22-D11)."""
    p = np.asarray(points_m, dtype=np.float64)
    if p.ndim != 2 or p.shape[1] != 3:
        raise SignalError(f"points must be [n, 3], got {p.shape}")
    if p.shape[0] == 0:
        return np.zeros(0), np.zeros((0, 3))
    if not np.all(np.isfinite(p)):
        raise SignalError("non-finite point")
    if not model.earth_curvature:
        up = np.zeros_like(p)
        up[:, 2] = 1.0
        return model.frame.h0_m + p[:, 2], up
    from .calibration.geodesy import convert_enu_geodetic
    from .curvature import ellipsoid_normal_e
    return convert_enu_geodetic(p, model.frame, "to_geodetic")[:, 2], ellipsoid_normal_e(p, model.frame)


# ------------------------------------------------------------------ UF-04-23
def earth_radius_m(frame: EnuFrame) -> float:
    """Gaussian mean radius sqrt(M N) of WGS84 at the frame latitude (sag of a straight leg, Q-67)."""
    a, e2 = 6_378_137.0, 6.694_379_990_141_32e-3
    s2 = math.sin(math.radians(frame.lat0_deg)) ** 2
    return math.sqrt(a * (1 - e2) / (1 - e2 * s2) ** 1.5 * a / math.sqrt(1 - e2 * s2))


def _poly_exp_integral(b, s1, s2, xp):
    """integral of s (1 - s) exp(-b s) ds over [s1, s2] (element-wise; series for |b| < 0.5)."""
    small = xp.abs(b) < 0.5
    bs = xp.where(small, 1.0, b)

    def anti(s):
        g = s * (1 - s) / bs + (1 - 2 * s) / bs ** 2 - 2.0 / bs ** 3
        return -xp.exp(-bs * s) * g
    closed = anti(s2) - anti(s1)
    series = xp.zeros_like(closed)
    term = xp.ones_like(closed)                      # (-b)^n / n!
    for n_ in range(14):
        series = series + term * ((s2 ** (n_ + 2) - s1 ** (n_ + 2)) / (n_ + 2)
                                  - (s2 ** (n_ + 3) - s1 ** (n_ + 3)) / (n_ + 3))
        term = term * (-b) / (n_ + 1)
    return xp.where(small, series, closed)


def sag_correction(h_a, h_x, R_m, refractivity: Mapping, earth_radius: float, xp=np):
    """First-order excess path of the straight leg's sag over the curved earth (Q-67).

    h(s) = h_lin(s) - q s (1 - s), q = D^2 / (2 R_e), D^2 = R^2 - (h_a - h_x)^2: to first order the leg gains
    1e-6 N_s R (q / H) * integral over h_lin >= 0 of exp(-h_lin / H) s (1 - s) ds (s = 0 at the scatterer); the part
    below h = 0 has a constant N and gains nothing."""
    ns = float(refractivity["surface_n"])
    H = float(refractivity["scale_height_m"])
    ha = xp.asarray(h_a, dtype=xp.float64)
    hx = xp.asarray(h_x, dtype=xp.float64)
    R = xp.asarray(R_m, dtype=xp.float64)
    dh = ha - hx
    q = xp.maximum(R * R - dh * dh, 0.0) / (2.0 * earth_radius)
    with np.errstate(divide="ignore", invalid="ignore"):
        s0 = xp.where(dh != 0, -hx / xp.where(dh != 0, dh, 1.0), 0.0)
    s1 = xp.where(hx >= 0, 0.0, xp.clip(s0, 0.0, 1.0))           # rising from below 0: [s0, 1]
    s2 = xp.where(ha >= 0, 1.0, xp.clip(s0, 0.0, 1.0))           # falling below 0: [0, s0]
    s2 = xp.maximum(s2, s1)
    b = dh / H
    integ = xp.exp(-hx / H) * _poly_exp_integral(b, s1, s2, xp)
    return 1e-6 * ns * R * (q / H) * integ


def leg_excess_path(h_a, h_x, R_m, refractivity: Mapping, xp=np, earth_radius: float | None = None):
    """Delta L (m) = 1e-6 * integral of N along a straight leg with linear height (P22-D3); with earth_radius (curved
    scenes) plus the first-order sag of the straight leg below the linear height (Q-67)."""
    ns = float(refractivity["surface_n"])
    H = float(refractivity["scale_height_m"])
    ha = xp.asarray(h_a, dtype=xp.float64)
    hx = xp.asarray(h_x, dtype=xp.float64)
    R = xp.asarray(R_m, dtype=xp.float64)
    if ns == 0.0:
        return xp.zeros(xp.broadcast_arrays(ha, hx, R)[0].shape)
    dh = ha - hx
    lo = xp.minimum(ha, hx)
    hi = xp.maximum(ha, hx)
    # integral of N(max(h, 0)) dh from lo to hi (>= 0): negative part N_s, positive part N_s H e^{-h/H}
    neg = ns * (xp.minimum(hi, 0.0) - xp.minimum(lo, 0.0))
    lo_p = xp.maximum(lo, 0.0)
    pos = ns * H * xp.exp(-lo_p / H) * (-xp.expm1(-(xp.maximum(hi, 0.0) - lo_p) / H))
    adh = xp.abs(dh)
    small = adh < EQUAL_H_M
    hbar = 0.5 * (ha + hx)
    point = ns * xp.exp(-xp.maximum(hbar, 0.0) / H)
    mean_n = xp.where(small, point, (neg + pos) / xp.where(small, 1.0, adh))
    out = 1e-6 * mean_n * R
    if earth_radius is not None:
        out = out + sag_correction(ha, hx, R, refractivity, earth_radius, xp)
    if out.size and not bool(xp.all(xp.isfinite(out))):
        raise SignalError("non-finite excess path")
    return out


# ------------------------------------------------------------------ UF-04-24
def _cum_gas(h, gases: Mapping, xp):
    hm = gases["h_m"] if xp is np else xp.asarray(gases["h_m"])
    cm = gases["cum_db"] if xp is np else xp.asarray(gases["cum_db"])
    g0 = gases["gamma_surface_db_per_m"]
    return xp.where(h < 0.0, g0 * h, xp.interp(xp.clip(h, 0.0, H_TOP_M), hm, cm))


def _gas_slope(h, gases: Mapping, xp):
    """Table slope at h (dB/m): the local gamma used by the |dh| < 1 mm limit."""
    hm = gases["h_m"] if xp is np else xp.asarray(gases["h_m"])
    cm = gases["cum_db"] if xp is np else xp.asarray(gases["cum_db"])
    i = xp.clip(xp.floor(xp.clip(h, 0.0, H_TOP_M) / H_STEP_M).astype(xp.int64), 0, hm.size - 2)
    s = (cm[i + 1] - cm[i]) / H_STEP_M
    return xp.where(h < 0.0, gases["gamma_surface_db_per_m"], s)


def leg_attenuation(h_a, h_x, R_m, sin_elev, model: AtmosphereModel, pol: str | None, xp=np):
    """A (dB) of one leg: gas from the cumulative table plus uniform rain below h_R (P22-D3)."""
    ha = xp.asarray(h_a, dtype=xp.float64)
    hx = xp.asarray(h_x, dtype=xp.float64)
    R = xp.asarray(R_m, dtype=xp.float64)
    shape = xp.broadcast_arrays(ha, hx, R)[0].shape
    A = xp.zeros(shape)
    if model.gases is None and model.rain is None:
        return A
    if bool(xp.any(xp.maximum(ha, hx) > H_TOP_M * (1 + 1e-12))):
        raise SignalError("leg height above 100 km (outside the gas table)")
    dh = ha - hx
    small = xp.abs(dh) < EQUAL_H_M
    den = xp.where(small, 1.0, dh)
    hbar = 0.5 * (ha + hx)
    if model.gases is not None:
        diff = _cum_gas(ha, model.gases, xp) - _cum_gas(hx, model.gases, xp)
        A = A + R * xp.where(small, _gas_slope(hbar, model.gases, xp), diff / den)
    if model.rain is not None:
        if pol not in ("H", "V"):
            raise SignalError("rain attenuation needs a polarization")
        r = model.rain
        tau = 0.0 if pol == "H" else math.pi / 2.0
        el = xp.arcsin(xp.clip(xp.asarray(sin_elev, dtype=xp.float64), -1.0, 1.0))
        k, alpha = combine_rain(r["k_h"], r["alpha_h"], r["k_v"], r["alpha_v"], el, tau, xp)
        gam = k * r["rate_mm_h"] ** alpha / 1000.0                     # dB/m
        hr = r["height_m"]
        frac = xp.where(small, (hbar < hr).astype(xp.float64),
                        (xp.minimum(ha, hr) - xp.minimum(hx, hr)) / den)
        A = A + gam * R * frac
    if A.size and not bool(xp.all(xp.isfinite(A))):
        raise SignalError("non-finite attenuation")
    return A


# ------------------------------------------------------------------ UF-04-25
def leg_pols(channel: str | None) -> tuple[str | None, str | None]:
    """(transmit, receive) polarization of channel S_pq: q transmits, p receives (P22-D6)."""
    if channel is None:
        return None, None
    if channel not in ("HH", "HV", "VH", "VV"):
        raise SignalError(f"unknown channel {channel!r}")
    return channel[1], channel[0]


def pair_atmosphere(pos_m, vel_mps, scat_pos_m, tau_vac_s, model: AtmosphereModel, channel: str | None,
                    delay_model: str = "exact", R_tx_m=None, h_x=None, up_x=None, h_k=None, up_k=None,
                    xp=np, diagnostics: bool = False, terms: str = "both") -> LegAtmosphere:
    """UF-04-25: delta tau (s) and amplitude factor 10^(-(A_tx + A_rx)/20) per pulse-scatterer pair.

    Transmit leg p_k -> x; receive leg (exact) from p_k + v_k tau_vac with length c tau_vac - R_tx and antenna
    height h_k + (v_k . up_k) tau_vac; stop_and_go uses the transmit leg twice (P22-D2). terms = "delay" skips
    the attenuation (BP compensation), "attenuation" skips the delay (calibration)."""
    if terms not in ("both", "delay", "attenuation"):
        raise SignalError(f"invalid terms {terms!r}")
    t0 = time.perf_counter()
    try:
        return _pair_atmosphere(pos_m, vel_mps, scat_pos_m, tau_vac_s, model, channel, delay_model, R_tx_m, h_x,
                                up_x, h_k, up_k, xp, diagnostics, terms)
    finally:
        _add_time(time.perf_counter() - t0)


def _pair_atmosphere(pos_m, vel_mps, scat_pos_m, tau_vac_s, model, channel, delay_model, R_tx_m, h_x, up_x, h_k,
                     up_k, xp, diagnostics, terms):
    want_delay, want_att = terms in ("both", "delay"), terms in ("both", "attenuation")
    if want_att and model.rain is not None and channel is None:
        raise SignalError("rain attenuation needs the run channel")
    if delay_model not in ("exact", "stop_and_go"):
        raise SignalError(f"invalid delay model {delay_model!r}")
    P = xp.asarray(pos_m, dtype=xp.float64).reshape(-1, 3)
    V = xp.asarray(vel_mps, dtype=xp.float64).reshape(-1, 3)
    X = xp.asarray(scat_pos_m, dtype=xp.float64).reshape(-1, 3)
    tau = xp.asarray(tau_vac_s, dtype=xp.float64)
    k, n = P.shape[0], X.shape[0]
    if k == 0 or n == 0:
        z = xp.zeros((k, n))
        return LegAtmosphere(z, xp.ones((k, n)))
    if h_x is None or up_x is None:
        hx_np, ux_np = point_heights(X.get() if xp is not np else X, model)
        h_x, up_x = xp.asarray(hx_np), xp.asarray(ux_np)
    if h_k is None or up_k is None:
        hk_np, uk_np = point_heights(P.get() if xp is not np else P, model)
        h_k, up_k = xp.asarray(hk_np), xp.asarray(uk_np)
    d = P[:, None, :] - X[None, :, :]
    if R_tx_m is None:
        R_tx = xp.sqrt(xp.sum(d * d, axis=-1))
    else:
        R_tx = xp.asarray(R_tx_m, dtype=xp.float64)
    num_tx = xp.sum(d * up_x[None, :, :], axis=-1)                        # (p_k - x) . up_x
    ha_tx = xp.broadcast_to(h_k[:, None], (k, n))
    hx2 = xp.broadcast_to(h_x[None, :], (k, n))
    if delay_model == "exact":
        R_rx = C0 * tau - R_tx
        vu_k = xp.sum(V * up_k, axis=-1)                                  # v_k . up_k
        ha_rx = h_k[:, None] + vu_k[:, None] * tau
        num_rx = num_tx + tau * (V @ up_x.T)                              # + tau v_k . up_x
    else:
        R_rx, ha_rx, num_rx = R_tx, ha_tx, num_tx
    s_tx = num_tx / R_tx
    s_rx = num_rx / R_rx
    dL_tx = dL_rx = xp.zeros((k, n))
    if want_delay and model.refractivity is not None:
        Re = earth_radius_m(model.frame) if model.earth_curvature else None        # Q-67 sag on curved scenes
        dL_tx = leg_excess_path(ha_tx, hx2, R_tx, model.refractivity, xp, Re)
        dL_rx = leg_excess_path(ha_rx, hx2, R_rx, model.refractivity, xp, Re)
    A_tx = A_rx = xp.zeros((k, n))
    if want_att:
        p_tx, p_rx = leg_pols(channel)
        A_tx = leg_attenuation(ha_tx, hx2, R_tx, s_tx, model, p_tx if model.rain is not None else None, xp)
        A_rx = leg_attenuation(ha_rx, hx2, R_rx, s_rx, model, p_rx if model.rain is not None else None, xp)
    dtau = (dL_tx + dL_rx) / C0
    amp = 10.0 ** (-(A_tx + A_rx) / 20.0)
    if not bool(xp.all(xp.isfinite(dtau)) and xp.all(xp.isfinite(amp))):
        bad = xp.argwhere(~(xp.isfinite(dtau) & xp.isfinite(amp)))[0]
        raise SignalError("non-finite atmosphere term", pulse_index=int(bad[0]))
    if diagnostics:
        return LegAtmosphere(dtau, amp, xp.stack([dL_tx, dL_rx]), xp.stack([A_tx, A_rx]), xp.stack([s_tx, s_rx]))
    return LegAtmosphere(dtau, amp)
