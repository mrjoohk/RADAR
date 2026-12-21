"""IF-08 independent atmosphere references (UF-08-50 .. UF-08-54, P2-2).

Does not import the chain's atmosphere (radarsim.atmosphere, radarsim.itu_tables) nor IF-04/IF-05/IF-06.
Tables: radarsim/evaluation/itu_tables_ref.py (word-position extraction, P22-D8). Geodesy: UF-08-47.

UF-08-50 p835_ref / p676_ref / p838_ref     ITU-R P.835-7, P.676-13 Annex 1, P.838-3, written again here
UF-08-51 leg_integral                       numerical integral along the straight leg (flat or geodetic heights)
UF-08-53 trajectory_budget                  generated-trajectory round trip vs constant-velocity round trip
UF-08-54 ray_bending                        spherical stratified ray (Snell invariant) vs straight chord
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError
from . import itu_tables_ref as T
from .platform_ref import A_WGS, E2_WGS, ecef_to_geodetic_ref, enu_to_ecef_ref

C_LIGHT = 299_792_458.0

# P.835-7 Annex 1 layers in geopotential km': base height, base temperature, lapse rate K/km'
_LAYERS = ((0.0, 288.15, -6.5), (11.0, 216.65, 0.0), (20.0, 216.65, 1.0), (32.0, 228.65, 2.8),
           (47.0, 270.65, 0.0), (51.0, 270.65, -2.8), (71.0, 214.65, -2.0))
_G = 34.1632                              # g0 M / R* in K/km' (P.835-7 eqs (3))
_H_KINK_GEOM_M = 11.0 * 6356.766 / (6356.766 - 11.0) * 1000.0   # geometric height of the 11 km' layer top


# ------------------------------------------------------------------ UF-08-50
def p835_ref(z_m, rho0_gm3: float = 7.5):
    """(T K, P hPa total, rho g/m3, e hPa) at geometric heights z (m), each layer integrated from 1013.25 hPa."""
    z = np.atleast_1d(np.asarray(z_m, dtype=np.float64))
    if np.any(~np.isfinite(z)) or np.any(z < -1e-9) or np.any(z > 100_000.0 * (1 + 1e-12)):
        raise EvaluationError("atmosphere", "height outside the reference atmosphere")
    Zk = np.clip(z, 0.0, 100_000.0) / 1000.0
    Hk = 6356.766 * Zk / (6356.766 + Zk)
    T = np.empty_like(Zk)
    P = np.empty_like(Zk)
    # base pressure of each layer integrated upward from 1013.25 hPa (not the printed values of P.835)
    bases, p = [], 1013.25
    for j, (hb, tb, lr) in enumerate(_LAYERS):
        bases.append(p)
        top = _LAYERS[j + 1][0] if j + 1 < len(_LAYERS) else 84.852
        p = p * math.exp(-_G * (top - hb) / tb) if lr == 0.0 else p * (tb / (tb + lr * (top - hb))) ** (_G / lr)
    low = Zk < 86.0
    for j, (hb, tb, lr) in enumerate(_LAYERS):
        top = _LAYERS[j + 1][0] if j + 1 < len(_LAYERS) else 84.852
        sel = low & (Hk >= hb) & ((Hk < top) if j + 1 < len(_LAYERS) else True)
        hh = Hk[sel] - hb
        T[sel] = tb + lr * hh
        P[sel] = bases[j] * (np.exp(-_G * hh / tb) if lr == 0.0 else (tb / (tb + lr * hh)) ** (_G / lr))
    zz = Zk[~low]
    T[~low] = np.where(zz <= 91.0, 186.8673,
                       263.1905 - 76.3232 * np.sqrt(np.maximum(0.0, 1 - ((zz - 91.0) / 19.9429) ** 2)))
    P[~low] = np.exp(95.571899 - 4.011801 * zz + 6.424731e-2 * zz ** 2 - 4.789660e-4 * zz ** 3 + 1.340543e-6 * zz ** 4)
    if rho0_gm3 == 0.0:
        return T, P, np.zeros_like(T), np.zeros_like(T)
    rho = rho0_gm3 * np.exp(-Zk / 2.0)
    e = rho * T / 216.7
    lowmix = e < 2e-6 * P
    rho = np.where(lowmix, 2e-6 * P * 216.7 / T, rho)
    return T, P, rho, rho * T / 216.7


def p676_ref(f_ghz: float, p_dry, e, temp):
    """(gamma_o, gamma_w) dB/km, line by line over the IF-08 table copy (P.676-13 Annex 1 eqs (1)-(9))."""
    if not (1.0 <= f_ghz <= 1000.0):
        raise EvaluationError("atmosphere", f"frequency {f_ghz} GHz outside [1, 1000] GHz")
    p = np.atleast_1d(np.asarray(p_dry, dtype=np.float64))
    ee = np.atleast_1d(np.asarray(e, dtype=np.float64))
    th = 300.0 / np.atleast_1d(np.asarray(temp, dtype=np.float64))
    f = f_ghz
    no = np.zeros_like(p)
    for f0, a1, a2, a3, a4, a5, a6 in T.OXYGEN:
        S = a1 * 1e-7 * p * th ** 3 * np.exp(a2 * (1.0 - th))
        w = a3 * 1e-4 * (p * th ** (0.8 - a4) + 1.1 * ee * th)
        w = np.sqrt(w * w + 2.25e-6)
        dlt = (a5 + a6 * th) * 1e-4 * (p + ee) * th ** 0.8
        F = f / f0 * ((w - dlt * (f0 - f)) / ((f0 - f) ** 2 + w ** 2) + (w - dlt * (f0 + f)) / ((f0 + f) ** 2 + w ** 2))
        no += S * F
    d = 5.6e-4 * (p + ee) * th ** 0.8
    nd = f * p * th ** 2 * (6.14e-5 * d / (d ** 2 + f ** 2) + 1.4e-12 * p * th ** 1.5 / (1 + 1.9e-5 * f ** 1.5))
    nw = np.zeros_like(p)
    for f0, b1, b2, b3, b4, b5, b6 in T.WATER:
        S = b1 * 1e-1 * ee * th ** 3.5 * np.exp(b2 * (1.0 - th))
        w = b3 * 1e-4 * (p * th ** b4 + b5 * ee * th ** b6)
        w = 0.535 * w + np.sqrt(0.217 * w * w + 2.1316e-12 * f0 * f0 / th)
        F = f / f0 * (w / ((f0 - f) ** 2 + w ** 2) + w / ((f0 + f) ** 2 + w ** 2))
        nw += S * F
    return 0.1820 * f * (no + nd), 0.1820 * f * nw


def _fit838(lf, t):
    s = 0.0
    for a, b, c in zip(t["a"], t["b"], t["c"]):
        s = s + a * np.exp(-((lf - b) / c) ** 2)
    return s + t["m"] * lf + t["c0"]


def p838_ref(f_ghz: float, elevation_rad, tau_rad: float, rate_mm_h: float | None = None):
    """(k, alpha, gamma dB/km | None) for path elevation and polarization tilt (P.838-3 eqs (1)-(5))."""
    if not (1.0 <= f_ghz <= 1000.0):
        raise EvaluationError("atmosphere", f"frequency {f_ghz} GHz outside [1, 1000] GHz")
    lf = math.log10(f_ghz)
    kh, kv = 10.0 ** _fit838(lf, T.KH), 10.0 ** _fit838(lf, T.KV)
    ah, av = _fit838(lf, T.AH), _fit838(lf, T.AV)
    q = np.cos(np.asarray(elevation_rad, dtype=np.float64)) ** 2 * math.cos(2 * tau_rad)
    k = 0.5 * (kh + kv + (kh - kv) * q)
    al = 0.5 * (kh * ah + kv * av + (kh * ah - kv * av) * q) / k
    return k, al, (None if rate_mm_h is None else k * rate_mm_h ** al)


def gas_gamma_ref(h_m, rho0_gm3: float, f_ghz: float) -> np.ndarray:
    """gamma_o + gamma_w (dB/km) at heights (h < 0 -> h = 0)."""
    t, p, _r, e = p835_ref(np.maximum(np.asarray(h_m, dtype=np.float64), 0.0), rho0_gm3)
    go, gw = p676_ref(f_ghz, p - e, e, t)
    return go + gw


# ------------------------------------------------------------------ UF-08-51
_GL = {n: np.polynomial.legendre.leggauss(n) for n in (24, 48)}


def _up_and_height(points_e: np.ndarray, frame: dict, height_def: str):
    q = np.asarray(points_e, dtype=np.float64).reshape(-1, 3)
    if height_def == "flat":
        up = np.zeros_like(q)
        up[:, 2] = 1.0
        return frame["h0_m"] + q[:, 2], up
    lat, lon, h = ecef_to_geodetic_ref(enu_to_ecef_ref(q, frame))
    n_ecef = np.stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)], axis=-1)
    la, lo = math.radians(frame["lat0_deg"]), math.radians(frame["lon0_deg"])
    rows = np.array([[-math.sin(lo), math.cos(lo), 0.0],
                     [-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)],
                     [math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)]])
    return h, n_ecef @ rows.T


def _heights_on_leg(x, p, s, frame, height_def, ends=None):
    """Heights [n, m] at fractions s [n, m] along x -> p. geodetic_linear: the model's height definition (Q-62,
    P2-A21), linear between the endpoint ellipsoid heights ends = (h_x, h_p)."""
    if height_def == "geodetic_linear":
        hx, hp = ends
        return hx[:, None] + s * (hp - hx)[:, None]
    pts = x[:, None, :] + s[..., None] * (p - x)[:, None, :]
    h, _ = _up_and_height(pts.reshape(-1, 3), frame, height_def)
    return h.reshape(s.shape)


def _crossing(x, p, level, frame, height_def, h_x, h_p):
    if height_def == "geodetic_linear":
        with np.errstate(divide="ignore", invalid="ignore"):
            s = (level - h_x) / (h_p - h_x)
        return np.where(((h_x - level) * (h_p - level) < 0) & np.isfinite(s), s, np.nan)
    """Fraction s in (0, 1) where the leg height equals level (bisection; nan if not crossed)."""
    n = x.shape[0]
    lo, hi = np.zeros(n), np.ones(n)
    crossed = (h_x - level) * (h_p - level) < 0
    up = h_p > h_x
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        hm = _heights_on_leg(x, p, mid[:, None], frame, height_def, (h_x, h_p))[:, 0]
        above = hm > level
        go_lo = np.where(up, above, ~above)
        hi = np.where(go_lo, mid, hi)
        lo = np.where(go_lo, lo, mid)
    return np.where(crossed, 0.5 * (lo + hi), np.nan)


def _composite_gl(fun, x, p, frame, height_def, breaks, n, ends=None):
    """sum over sub-intervals of Gauss-Legendre n of fun(h) ds, s in [0, 1]; breaks [n_leg, k] sorted fractions."""
    node, wt = _GL[n]
    total = np.zeros(x.shape[0])
    edges = np.concatenate([np.zeros((x.shape[0], 1)), breaks, np.ones((x.shape[0], 1))], axis=1)
    for j in range(edges.shape[1] - 1):
        a, b = edges[:, j:j + 1], edges[:, j + 1:j + 2]
        s = 0.5 * (a + b) + 0.5 * (b - a) * node[None, :]
        h = _heights_on_leg(x, p, s, frame, height_def, ends)
        total += (0.5 * (b - a)[:, 0]) * (fun(h) @ wt)
    return total


def leg_integral(antenna_m, scatterer_m, frame: dict, height_def: str, refractivity: dict | None = None,
                 rho0_gm3: float | None = None, rain: dict | None = None, f_ghz: float | None = None,
                 pol: str | None = None, rel_tol: float = 1e-9) -> dict:
    """UF-08-51: {dL_m, A_gas_db, A_rain_db, sin_elev} [n] for straight legs antenna <-> scatterer.

    height_def: flat (h0 + z), geodetic (ellipsoid height of each point of the straight line) or geodetic_linear
    (linear between the endpoint ellipsoid heights: the model definition of Q-62, used by the image predictions).
    Composite Gauss-Legendre over sub-intervals split where the leg crosses h = 0, the 11 km' layer top and h_R;
    the order-24 and order-48 results must agree within rel_tol (else EvaluationError)."""
    if height_def not in ("flat", "geodetic", "geodetic_linear"):
        raise EvaluationError("atmosphere", f"unknown height definition {height_def!r}")
    p = np.asarray(antenna_m, dtype=np.float64).reshape(-1, 3)
    x = np.asarray(scatterer_m, dtype=np.float64).reshape(-1, 3)
    n = p.shape[0]
    if n == 0:
        z = np.zeros(0)
        return {"dL_m": z, "A_gas_db": z, "A_rain_db": z, "sin_elev": z}
    R = np.linalg.norm(p - x, axis=1)
    hd_pts = "geodetic" if height_def == "geodetic_linear" else height_def
    h_x, up_x = _up_and_height(x, frame, hd_pts)
    h_p, _ = _up_and_height(p, frame, hd_pts)
    if np.any(np.maximum(h_x, h_p) > 100_000.0):
        raise EvaluationError("atmosphere", "leg above 100 km")
    sin_el = np.einsum("ij,ij->i", p - x, up_x) / R
    levels = [0.0, _H_KINK_GEOM_M] + ([rain["height_m"]] if rain else [])
    br = np.stack([_crossing(x, p, lv, frame, height_def, h_x, h_p) for lv in levels], axis=1)
    br = np.sort(np.where(np.isnan(br), 1.0, br), axis=1)
    out = {"sin_elev": sin_el}

    def integrate(fun, name):
        a = _composite_gl(fun, x, p, frame, height_def, br, 24, (h_x, h_p)) * R
        b = _composite_gl(fun, x, p, frame, height_def, br, 48, (h_x, h_p)) * R
        if np.any(np.abs(a - b) > rel_tol * np.maximum(np.abs(b), 1e-12)):
            raise EvaluationError("atmosphere", f"{name} quadrature did not converge")
        return b

    if refractivity:
        ns, H = refractivity["surface_n"], refractivity["scale_height_m"]
        out["dL_m"] = integrate(lambda h: 1e-6 * ns * np.exp(-np.maximum(h, 0.0) / H), "excess path")
    else:
        out["dL_m"] = np.zeros(n)
    if rho0_gm3 is not None:
        shp = {}

        def gas(h):
            g = gas_gamma_ref(h.ravel(), rho0_gm3, f_ghz).reshape(h.shape) / 1000.0
            return g
        out["A_gas_db"] = integrate(gas, "gas")
    else:
        out["A_gas_db"] = np.zeros(n)
    if rain:
        tau = 0.0 if pol == "H" else math.pi / 2
        if pol not in ("H", "V"):
            raise EvaluationError("atmosphere", "rain needs a polarization")
        _k, _a, gam = p838_ref(f_ghz, np.arcsin(np.clip(sin_el, -1, 1)), tau, rain["rate_mm_h"])
        frac = _composite_gl(lambda h: (h < rain["height_m"]).astype(float), x, p, frame, height_def, br, 48,
                             (h_x, h_p))
        out["A_rain_db"] = gam / 1000.0 * R * frac
    else:
        out["A_rain_db"] = np.zeros(n)
    return out


def closed_form_excess_path(h_a, h_x, R, refractivity: dict, earth_radius: float | None = None):
    """The REQ-057 closed form written again for the IF-08 budget (UF-08-54), heights >= 0. With earth_radius the
    first-order sag term of Q-67 is added, here as a 64-point Gauss-Legendre integral of
    1e-6 N_s R (q/H) exp(-h_lin/H) s (1 - s) (q = (R^2 - dh^2) / (2 R_e)), independent of the chain's closed form."""
    ns, H = refractivity["surface_n"], refractivity["scale_height_m"]
    ha, hx, R = (np.asarray(v, dtype=np.float64) for v in (h_a, h_x, R))
    dh = ha - hx
    with np.errstate(invalid="ignore", divide="ignore"):
        full = 1e-6 * ns * H * R / dh * (np.exp(-hx / H) - np.exp(-ha / H))
    out = np.where(np.abs(dh) < 1e-3, 1e-6 * ns * np.exp(-0.5 * (ha + hx) / H) * R, full)
    if earth_radius is not None:
        node, wt = np.polynomial.legendre.leggauss(64)
        s = 0.5 * (node + 1.0)
        q = np.maximum(R * R - dh * dh, 0.0) / (2.0 * earth_radius)
        hl = hx[..., None] + s * dh[..., None]
        f = np.where(hl >= 0.0, np.exp(-np.maximum(hl, 0.0) / H) * s * (1 - s), 0.0)
        out = out + 1e-6 * ns * R * (q / H) * 0.5 * (f @ wt)
    return out


def gaussian_radius(frame: dict) -> float:
    return _gauss_mean_radius(math.radians(frame["lat0_deg"]))


# ------------------------------------------------------------------ UF-08-53
def hermite(t_s, pos, vel, tq):
    """Cubic Hermite position and its 2nd derivative at query times tq (samples t_s, pos, vel)."""
    t_s = np.asarray(t_s, dtype=np.float64)
    tq = np.asarray(tq, dtype=np.float64)
    if np.any(tq < t_s[0]) or np.any(tq > t_s[-1]):
        raise EvaluationError("delay_budget", "query time outside the generated samples")
    i = np.clip(np.searchsorted(t_s, tq, side="right") - 1, 0, t_s.size - 2)
    h = (t_s[i + 1] - t_s[i])[..., None]
    u = ((tq - t_s[i]) / (t_s[i + 1] - t_s[i]))[..., None]
    p0, p1, m0, m1 = pos[i], pos[i + 1], vel[i] * h, vel[i + 1] * h
    h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
    x = h00 * p0 + h10 * m0 + h01 * p1 + h11 * m1
    acc = ((12 * u - 6) * p0 + (6 * u - 4) * m0 + (-12 * u + 6) * p1 + (6 * u - 2) * m1) / h ** 2
    return x, acc


def trajectory_budget(samples: tuple, pulses: tuple, points_m, f_c_hz: float, grid_spacing_m: tuple,
                      processed_aperture_rad: float, aperture_mask=None, frame: dict | None = None) -> list:
    """UF-08-53: per judgement point {max_phase_diff_rad, residual_rad, shift_px, analytic_rad, n_pulses}."""
    ts, ps, vs = (np.asarray(a, dtype=np.float64) for a in samples)
    tk, pk, vk = (np.asarray(a, dtype=np.float64) for a in pulses)
    pts = np.asarray(points_m, dtype=np.float64).reshape(-1, 3)
    lam = C_LIGHT / f_c_hz
    spacing = min(abs(grid_spacing_m[0]), abs(grid_spacing_m[1]))
    vh = vk[:, :2].mean(axis=0)
    u_ref = np.array([vh[0], vh[1], 0.0]) / np.linalg.norm(vh)
    rows = []
    for j, x in enumerate(pts):
        d = pk - x
        r_tx = np.linalg.norm(d, axis=1)
        vv = np.einsum("ki,ki->k", vk, vk)
        tau_cv = 2.0 * (r_tx + np.einsum("ki,ki->k", d, vk) / C_LIGHT) / (C_LIGHT * (1.0 - vv / C_LIGHT ** 2))
        tau = tau_cv.copy()
        for _ in range(30):
            rx, _a = hermite(ts, ps, vs, tk + tau)
            new = (r_tx + np.linalg.norm(rx - x, axis=1)) / C_LIGHT
            done = np.max(np.abs(new - tau)) < 1e-17
            tau = new
            if done:
                break
        if aperture_mask is not None:
            sel = np.asarray(aperture_mask, bool)[:, j]
        else:
            los = (x - pk) / r_tx[:, None]
            psi = np.arcsin(np.clip(los @ u_ref, -1, 1))
            psi_c = psi[np.argmin(np.abs(psi))]
            sel = np.abs(psi - psi_c) <= processed_aperture_rad / 2.0
        rec = {"n_pulses": int(np.count_nonzero(sel))}
        if rec["n_pulses"] < 3:
            rec.update(max_phase_diff_rad=math.nan, residual_rad=math.nan, shift_px=math.nan, analytic_rad=math.nan,
                       skipped="fewer than 3 pulses in the processed aperture")
            rows.append(rec)
            continue
        dphi = 2 * math.pi * f_c_hz * (tau[sel] - tau_cv[sel])
        tt = tk[sel] - tk[sel].mean()
        A = np.column_stack([np.ones_like(tt), tt])
        coef, *_ = np.linalg.lstsq(A, dphi, rcond=None)
        res = dphi - A @ coef
        R = float(np.min(r_tx[sel]))
        v = float(np.mean(np.sqrt(vv[sel])))
        dx_m = abs(coef[1]) / (2 * math.pi) * lam * R / (2 * v)
        kc = np.nonzero(sel)[0][np.argmin(r_tx[sel])]
        up = np.array([0.0, 0.0, 1.0]) if frame is None else _up_and_height(x[None], frame, "geodetic")[1][0]
        sin_inc = math.sqrt(max(0.0, 1.0 - (float(d[kc] @ up) / r_tx[kc]) ** 2))
        dr_m = abs(float(np.mean(tau[sel] - tau_cv[sel]))) * C_LIGHT / 2.0 / sin_inc
        _x, acc = hermite(ts, ps, vs, tk[sel])
        uhat = -d[sel] / r_tx[sel][:, None]
        est = 2 * math.pi / lam * np.abs(np.einsum("ki,ki->k", uhat, 0.5 * acc * tau[sel][:, None] ** 2))
        rec.update(max_phase_diff_rad=float(np.max(np.abs(dphi))), residual_rad=float(np.max(np.abs(res))),
                   shift_px=float(max(dx_m, dr_m) / spacing), analytic_rad=float(np.max(est)))
        rows.append(rec)
    return rows


# ------------------------------------------------------------------ UF-08-54
def _gauss_mean_radius(lat_rad: float) -> float:
    s2 = math.sin(lat_rad) ** 2
    M = A_WGS * (1 - E2_WGS) / (1 - E2_WGS * s2) ** 1.5
    N = A_WGS / math.sqrt(1 - E2_WGS * s2)
    return math.sqrt(M * N)


def ray_bending(antenna_m, scatterer_m, frame: dict, refractivity: dict, ground_spacing_m: float,
                n_nodes: int = 400) -> list:
    """UF-08-54: per pair {bending_m, bending_slant_px, closed_form_vs_ellipsoid_m, elevation_deg} or skipped.

    Sphere of radius R_c (Gaussian mean radius at lat0) tangent to the frame origin; n(r) = 1 + 1e-6 N(r - R_c).
    closed_form_vs_ellipsoid_m: the chain's model (closed form + first-order sag, Q-67) vs the line over the
    ellipsoid; linear_closed_form_vs_ellipsoid_m: the same without the sag term (the Q-62 form)."""
    from scipy.optimize import brentq
    Rc = _gauss_mean_radius(math.radians(frame["lat0_deg"]))
    c = np.array([0.0, 0.0, -(Rc + frame["h0_m"])])
    ns, H = refractivity["surface_n"], refractivity["scale_height_m"]

    def nidx(r):
        return 1.0 + 1e-6 * ns * np.exp(-np.maximum(r - Rc, 0.0) / H)

    node, wt = np.polynomial.legendre.leggauss(n_nodes)
    rows = []
    P = np.asarray(antenna_m, dtype=np.float64).reshape(-1, 3)
    X = np.asarray(scatterer_m, dtype=np.float64).reshape(-1, 3)
    geo = leg_integral(P, X, frame, "geodetic", refractivity)
    hp_g, _ = _up_and_height(P, frame, "geodetic")
    hx_g, _ = _up_and_height(X, frame, "geodetic")
    Rg = np.linalg.norm(P - X, axis=1)
    cf_lin = closed_form_excess_path(hp_g, hx_g, Rg, refractivity)
    cf = closed_form_excess_path(hp_g, hx_g, Rg, refractivity, _gauss_mean_radius(math.radians(frame["lat0_deg"])))
    for i in range(P.shape[0]):
        a, b = P[i] - c, X[i] - c
        ra, rx = float(np.linalg.norm(a)), float(np.linalg.norm(b))
        phi = math.acos(min(1.0, float(a @ b) / (ra * rx)))
        chord = a - b
        elev = math.asin(float(chord @ (b / rx)) / float(np.linalg.norm(chord)))
        rec = {"elevation_deg": math.degrees(elev), "closed_form_vs_ellipsoid_m": float(geo["dL_m"][i] - cf[i]),
               "linear_closed_form_vs_ellipsoid_m": float(geo["dL_m"][i] - cf_lin[i])}
        if elev <= 0.0:
            rec["skipped"] = "below horizon"
            rows.append(rec)
            continue
        # straight chord optical path in the same spherical medium
        s = 0.5 * (node + 1.0)
        q = b[None, :] + s[:, None] * chord[None, :]
        L_line = float(np.linalg.norm(chord)) * 0.5 * float(wt @ nidx(np.linalg.norm(q, axis=1)))
        # ray: r = rx + (ra - rx) t^2 removes the 1/sqrt singularity at the lower end
        t = 0.5 * (node + 1.0)
        r = rx + (ra - rx) * t ** 2
        drdt = 2.0 * (ra - rx) * t
        nr = nidx(r) * r

        def phi_of(bb):
            return 0.5 * float(wt @ (bb / (r * np.sqrt(np.maximum(nr ** 2 - bb ** 2, 1e-300))) * drdt))

        b_hi = float(nidx(np.array([rx]))[0]) * rx * (1.0 - 1e-15)
        if phi_of(1e-9) > phi or phi_of(b_hi) < phi:
            rec["skipped"] = "ray parameter not bracketed"
            rows.append(rec)
            continue
        try:
            bb = brentq(lambda v: phi_of(v) - phi, 1e-9, b_hi, xtol=1e-12, rtol=1e-15, maxiter=50)
        except (ValueError, RuntimeError) as exc:
            raise EvaluationError("delay_budget", f"ray shooting failed: {exc}") from exc
        L_ray = 0.5 * float(wt @ (nr * nidx(r) / np.sqrt(nr ** 2 - bb ** 2) * drdt))
        bend = L_line - L_ray
        sin_inc = math.cos(elev)
        rec.update(bending_m=float(bend), bending_slant_px=float(bend / (ground_spacing_m * sin_inc)))
        rows.append(rec)
    return rows
