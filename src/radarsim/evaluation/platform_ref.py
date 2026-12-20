"""IF-08 P2-1 (2026-12-18) independent references.

UF-08-44 predict_pointing      UF-08-45 pulse_peak_profile    UF-08-46 accc_doppler_centroid
UF-08-47 geodesy (vincenty_inverse, ecef_to_geodetic_ref, enu_to_ecef_ref, height_above)
UF-08-48 turbulence_reference

Independence (rd/uf.md IF-08 P2-1 header): nothing here imports IF-02 (attitude, flight, trajectory), the UF-03-28
curvature module or IF-04/IF-05/IF-06 modules. Rotations and geodesy are written again here. Pulse-peak convention
(UF-08-44 and UF-08-45): s_rx is the unit-amplitude ideal LFM filtered by the run's receiver filter H_rx, the
compression reference is conj(s_rx(-t)) / ||s_rx||, so a point echo of amplitude A_k compresses to the peak power
A_k^2 ||s_rx||^2 and the matched-filter peak gain is ||s_rx||^2 (sample units) = f_s * integral |S H_rx|^2 df.
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError
from ._physics import C, beam_axes, lfm_spectrum, rx_filter, window_on_band

A_WGS = 6378137.0
F_WGS = 1.0 / 298.257223563
B_WGS = A_WGS * (1.0 - F_WGS)
E2_WGS = F_WGS * (2.0 - F_WGS)
METRIC = "p21"


# ------------------------------------------------------------------ UF-08-47
def vincenty_inverse(lat1: float, lon1: float, lat2: float, lon2: float, tol: float = 1e-12, max_iter: int = 200):
    """(s_m, alpha1_rad, alpha2_rad): geodesic distance and azimuths (from north, clockwise), Vincenty (1975)."""
    if lat1 == lat2 and lon1 == lon2:
        return 0.0, 0.0, 0.0
    L = lon2 - lon1
    U1 = math.atan((1 - F_WGS) * math.tan(lat1))
    U2 = math.atan((1 - F_WGS) * math.tan(lat2))
    sU1, cU1, sU2, cU2 = math.sin(U1), math.cos(U1), math.sin(U2), math.cos(U2)
    lam = L
    for _ in range(max_iter):
        sl, cl = math.sin(lam), math.cos(lam)
        ss = math.hypot(cU2 * sl, cU1 * sU2 - sU1 * cU2 * cl)
        if ss == 0.0:
            return 0.0, 0.0, 0.0
        cs = sU1 * sU2 + cU1 * cU2 * cl
        sig = math.atan2(ss, cs)
        sa = cU1 * cU2 * sl / ss
        c2a = 1.0 - sa * sa
        c2sm = cs - 2.0 * sU1 * sU2 / c2a if c2a != 0.0 else 0.0
        Cc = F_WGS / 16.0 * c2a * (4.0 + F_WGS * (4.0 - 3.0 * c2a))
        lam_new = L + (1.0 - Cc) * F_WGS * sa * (sig + Cc * ss * (c2sm + Cc * cs * (-1.0 + 2.0 * c2sm * c2sm)))
        if abs(lam_new - lam) < tol:
            lam = lam_new
            break
        lam = lam_new
    else:
        raise EvaluationError(METRIC, "vincenty did not converge")
    u2 = c2a * (A_WGS ** 2 - B_WGS ** 2) / B_WGS ** 2
    Aa = 1.0 + u2 / 16384.0 * (4096.0 + u2 * (-768.0 + u2 * (320.0 - 175.0 * u2)))
    Bb = u2 / 1024.0 * (256.0 + u2 * (-128.0 + u2 * (74.0 - 47.0 * u2)))
    dsig = Bb * ss * (c2sm + Bb / 4.0 * (cs * (-1.0 + 2.0 * c2sm * c2sm)
                                         - Bb / 6.0 * c2sm * (-3.0 + 4.0 * ss * ss) * (-3.0 + 4.0 * c2sm * c2sm)))
    s = B_WGS * Aa * (sig - dsig)
    sl, cl = math.sin(lam), math.cos(lam)
    a1 = math.atan2(cU2 * sl, cU1 * sU2 - sU1 * cU2 * cl)
    a2 = math.atan2(cU1 * sl, -sU1 * cU2 + cU1 * sU2 * cl)
    return s, a1, a2


def geodetic_to_ecef_ref(lat_rad, lon_rad, h_m) -> np.ndarray:
    la, lo, h = (np.asarray(v, dtype=np.float64) for v in (lat_rad, lon_rad, h_m))
    N = A_WGS / np.sqrt(1.0 - E2_WGS * np.sin(la) ** 2)
    return np.stack([(N + h) * np.cos(la) * np.cos(lo), (N + h) * np.cos(la) * np.sin(lo),
                     (N * (1.0 - E2_WGS) + h) * np.sin(la)], axis=-1)


def ecef_to_geodetic_ref(xyz: np.ndarray):
    """(lat, lon rad, h m) [P]: Bowring start, then the latitude fixed point tan(lat) = z / (p (1 - e^2 N/(N+h)))
    iterated on (lat, N) until |d lat| < 1e-14 rad (h from the normal projection, no division by cos lat)."""
    q = np.asarray(xyz, dtype=np.float64).reshape(-1, 3)
    if q.shape[0] == 0:
        z = np.zeros(0)
        return z, z.copy(), z.copy()
    x, y, z = q[:, 0], q[:, 1], q[:, 2]
    p = np.hypot(x, y)
    lon = np.where(p > 0, np.arctan2(y, x), 0.0)
    ep2 = E2_WGS / (1.0 - E2_WGS)
    th = np.arctan2(z * A_WGS, p * B_WGS)
    lat = np.arctan2(z + ep2 * B_WGS * np.sin(th) ** 3, p - E2_WGS * A_WGS * np.cos(th) ** 3)
    for _ in range(50):
        N = A_WGS / np.sqrt(1.0 - E2_WGS * np.sin(lat) ** 2)
        h = p * np.cos(lat) + z * np.sin(lat) - A_WGS ** 2 / N
        new = np.arctan2(z, p * (1.0 - E2_WGS * N / (N + h)))
        done = np.all(np.abs(new - lat) < 1e-14)
        lat = new
        if done:
            break
    N = A_WGS / np.sqrt(1.0 - E2_WGS * np.sin(lat) ** 2)
    h = p * np.cos(lat) + z * np.sin(lat) - A_WGS ** 2 / N
    return lat, lon, h


def _enu_rows(lat0: float, lon0: float) -> np.ndarray:
    sl, cl, so, co = math.sin(lat0), math.cos(lat0), math.sin(lon0), math.cos(lon0)
    return np.array([[-so, co, 0.0], [-sl * co, -sl * so, cl], [cl * co, cl * so, sl]])


def enu_to_ecef_ref(points_e: np.ndarray, frame: dict) -> np.ndarray:
    """E points [P,3] -> ECEF with the frame rotation and origin rebuilt here."""
    la, lo = math.radians(frame["lat0_deg"]), math.radians(frame["lon0_deg"])
    o = geodetic_to_ecef_ref(la, lo, frame["h0_m"])
    return o + np.asarray(points_e, dtype=np.float64).reshape(-1, 3) @ _enu_rows(la, lo)


def ecef_to_enu_ref(xyz: np.ndarray, frame: dict) -> np.ndarray:
    la, lo = math.radians(frame["lat0_deg"]), math.radians(frame["lon0_deg"])
    o = geodetic_to_ecef_ref(la, lo, frame["h0_m"])
    return (np.asarray(xyz, dtype=np.float64).reshape(-1, 3) - o) @ _enu_rows(la, lo).T


def height_above(points_e: np.ndarray, frame: dict) -> np.ndarray:
    """Ellipsoid height - h0 of E points [P]."""
    return ecef_to_geodetic_ref(enu_to_ecef_ref(points_e, frame))[2] - frame["h0_m"]


# ------------------------------------------------------------------ UF-08-44
def _ned_to_e(pos_e: np.ndarray, frame: dict) -> np.ndarray:
    """[K,3,3] E <- NED(a) at E positions (columns N, E, D)."""
    lat, lon, _ = ecef_to_geodetic_ref(enu_to_ecef_ref(pos_e, frame))
    sl, cl, so, co = np.sin(lat), np.cos(lat), np.sin(lon), np.cos(lon)
    n = np.stack([-sl * co, -sl * so, cl], axis=-1)
    e = np.stack([-so, co, np.zeros_like(lat)], axis=-1)
    d = np.stack([-cl * co, -cl * so, -sl], axis=-1)
    m = np.stack([n, e, d], axis=-1)
    la0, lo0 = math.radians(frame["lat0_deg"]), math.radians(frame["lon0_deg"])
    return _enu_rows(la0, lo0)[None] @ m


def _zyx(att_rad: np.ndarray) -> np.ndarray:
    """R_z(yaw) R_y(pitch) R_x(roll) built as a product of elementary rotations."""
    out = []
    for r, p, y in np.asarray(att_rad, dtype=np.float64).reshape(-1, 3):
        Rx = np.array([[1, 0, 0], [0, math.cos(r), -math.sin(r)], [0, math.sin(r), math.cos(r)]])
        Ry = np.array([[math.cos(p), 0, math.sin(p)], [0, 1, 0], [-math.sin(p), 0, math.cos(p)]])
        Rz = np.array([[math.cos(y), -math.sin(y), 0], [math.sin(y), math.cos(y), 0], [0, 0, 1]])
        out.append(Rz @ Ry @ Rx)
    return np.array(out).reshape(-1, 3, 3)


def pointing_axes(pos_e, vel_e, attitude_deg, mount: dict, antenna: str, frame: dict) -> np.ndarray:
    """[K,3,3] rows (a, e, d) in E of the antenna at each pulse."""
    pos = np.asarray(pos_e, dtype=np.float64).reshape(-1, 3)
    vel = np.asarray(vel_e, dtype=np.float64).reshape(-1, 3)
    side = mount.get("look_side", "right")
    L = math.radians(mount["look_angle_deg"])
    if antenna == "velocity":
        ua, el, bore = beam_axes(vel, side, L)
        return np.stack([ua, el, bore], axis=1)
    if attitude_deg is None:
        raise EvaluationError(METRIC, "platform_attitude product required")
    att = np.radians(np.asarray(attitude_deg, dtype=np.float64))
    if att.shape[0] != pos.shape[0]:
        raise EvaluationError(METRIC, "attitude length mismatch")
    if antenna == "stabilized":
        att = np.column_stack([np.zeros(att.shape[0]), np.zeros(att.shape[0]), att[:, 2]])
    sg = 1.0 if side == "right" else -1.0
    s = math.radians(mount.get("mount_squint_deg", 0.0))
    b = np.array([math.sin(s), sg * math.cos(s) * math.sin(L), math.cos(s) * math.cos(L)])
    a = np.array([math.cos(s), -sg * math.sin(s) * math.sin(L), -math.sin(s) * math.cos(L)])
    e = np.cross(b, a)
    M = _ned_to_e(pos, frame) @ _zyx(att)
    return np.stack([M @ a, M @ e, M @ b], axis=1)


def matched_filter_peak_gain(waveform: dict, receiver_filter: dict, n_freq: int = 1 << 18) -> float:
    """||s_rx||^2 in sample units = f_s * integral over |f| < f_s/2 of |S(f) H_rx(f)|^2 df (Parseval)."""
    fs = float(waveform["f_s_hz"])
    f = (np.arange(n_freq) + 0.5) / n_freq * fs - fs / 2.0
    S = lfm_spectrum(f, float(waveform["bandwidth_hz"]), float(waveform["pulse_width_s"]))
    H = rx_filter(f, fs, receiver_filter.get("kind", "ideal_nyquist"), receiver_filter.get("rolloff"))
    return float(fs * np.sum(np.abs(S * H) ** 2) * (fs / n_freq))


def _window(az_window: dict, x: np.ndarray) -> np.ndarray:
    return window_on_band(az_window.get("kind", "uniform"), x, az_window.get("nbar"), az_window.get("sll_db"))


def beam_centre_ref(pos, vel, axes, target):
    """(u_ref, k_c, psi_c [T], psi [K,T]) re-derived here: u_ref = mean unit horizontal velocity, k_c = argmin |u|,
    psi_c = squint of the line of sight at k_c, linear to u = 0 when u changes sign next to k_c."""
    h = vel[:, :2] / np.linalg.norm(vel[:, :2], axis=1, keepdims=True)
    s = h.sum(axis=0)
    u_ref = np.array([s[0], s[1], 0.0]) / np.linalg.norm(s)
    d = target[None, :, :] - pos[:, None, :]
    d /= np.linalg.norm(d, axis=2, keepdims=True)
    u = np.einsum("kti,ki->kt", d, axes[:, 0])
    psi = np.arcsin(np.clip(d @ u_ref, -1.0, 1.0))
    kc = np.argmin(np.abs(u), axis=0)
    t_idx = np.arange(target.shape[0])
    psi_c = psi[kc, t_idx].copy()
    K = pos.shape[0]
    for j in t_idx:
        k = kc[j]
        for nb in (k + 1, k - 1):
            if 0 <= nb < K and u[k, j] != 0.0 and np.sign(u[nb, j]) != np.sign(u[k, j]):
                f = u[k, j] / (u[k, j] - u[nb, j])
                psi_c[j] = psi[k, j] + f * (psi[nb, j] - psi[k, j])
                break
    return u_ref, kc, psi_c, psi


def predict_pointing(pulse_pos_m, pulse_vel_mps, attitude_deg, mount: dict, antenna: str, frame: dict, target_m,
                     radar: dict, az_window: dict, processed_aperture_rad: float, subapertures=()) -> dict:
    """UF-08-44: axes, one-way gains, pulse peak powers and image peak predictions."""
    pos = np.asarray(pulse_pos_m, dtype=np.float64).reshape(-1, 3)
    vel = np.asarray(pulse_vel_mps, dtype=np.float64).reshape(-1, 3)
    tgt = np.asarray(target_m, dtype=np.float64).reshape(-1, 3)
    axes = pointing_axes(pos, vel, attitude_deg, mount, antenna, frame)
    T = tgt.shape[0]
    if T == 0:
        z = np.zeros((0, pos.shape[0]))
        return {"axes": axes, "gain_one_way": z, "pulse_peak_w": z.copy(), "image_peak_pred": np.zeros(0),
                "image_peak_pred_sub": np.zeros((0, len(subapertures))), "psi_c_rad": np.zeros(0)}
    lam = float(radar["wavelength_m"])
    La, Ha = float(radar["L_a_m"]), float(radar["H_a_m"])
    d = tgt[None, :, :] - pos[:, None, :]
    R = np.linalg.norm(d, axis=2)
    dh = d / R[..., None]
    u = np.einsum("kti,ki->kt", dh, axes[:, 0])
    v = np.einsum("kti,ki->kt", dh, axes[:, 1])
    fwd = np.einsum("kti,ki->kt", dh, axes[:, 2]) > 0
    g0 = 4.0 * math.pi * La * Ha / lam ** 2
    G = np.where(fwd, g0 * np.sinc(La * u / lam) ** 2 * np.sinc(Ha * v / lam) ** 2, 0.0)       # [K,T]
    loss = 10.0 ** (float(radar.get("loss_db", 0.0)) / 10.0)
    sigma = np.asarray(radar.get("sigma_m2", np.ones(T)), dtype=np.float64).reshape(-1)
    A2 = float(radar["pt_w"]) * G ** 2 * lam ** 2 * sigma[None, :] / ((4.0 * math.pi) ** 3 * R ** 4 * loss)
    mf = matched_filter_peak_gain(radar["waveform"], radar.get("receiver_filter", {}))
    _u_ref, _kc, psi_c, psi = beam_centre_ref(pos, vel, axes, tgt)
    Psi = float(processed_aperture_rad)
    xn = (psi - psi_c[None, :]) / Psi
    w = np.where(np.abs(psi - psi_c[None, :]) <= Psi / 2.0, _window(az_window, xn), 0.0)
    img = (np.sum(w * G / R ** 2, axis=0)) ** 2
    subs = []
    for c, wd in subapertures:
        xs = (psi - psi_c[None, :] - c) / wd
        ws = np.where(np.abs(psi - psi_c[None, :] - c) <= wd / 2.0, _window(az_window, xs), 0.0)
        subs.append((np.sum(ws * G / R ** 2, axis=0)) ** 2)
    return {"axes": axes, "gain_one_way": G.T, "pulse_peak_w": (A2 * mf).T, "image_peak_pred": img,
            "image_peak_pred_sub": np.array(subs).T if subs else np.zeros((T, 0)), "psi_c_rad": psi_c,
            "matched_filter_peak_gain": mf}


# ------------------------------------------------------------------ UF-08-45
def pulse_peak_profile(raw: np.ndarray, waveform: dict, receiver_filter: dict, range_gate=None,
                       upsample: int = 8) -> np.ndarray:
    """UF-08-45: |compressed peak|^2 per pulse, reference conj(s_rx(-t)) / ||s_rx||, 8x band-limited upsampling,
    parabolic refinement of the peak sample."""
    x = np.asarray(raw)
    if x.ndim != 2:
        raise EvaluationError(METRIC, "raw must be [K, n_fast]")
    K, n = x.shape
    if K == 0:
        return np.zeros(0)
    fs = float(waveform["f_s_hz"])
    n_ref = int(math.ceil(float(waveform["pulse_width_s"]) * fs))
    if n < n_ref:
        raise EvaluationError(METRIC, "record shorter than pulse")
    N = 1 << int(math.ceil(math.log2(n + n_ref)))
    f = np.fft.fftfreq(N, 1.0 / fs)
    SH = lfm_spectrum(f, float(waveform["bandwidth_hz"]), float(waveform["pulse_width_s"])) * \
        rx_filter(f, fs, receiver_filter.get("kind", "ideal_nyquist"), receiver_filter.get("rolloff"))
    norm = math.sqrt(matched_filter_peak_gain(waveform, receiver_filter))
    ref = np.conj(fs * SH) / norm                          # DFT of conj(s_rx(-t)) / ||s_rx|| with t = 0 at index 0
    out = np.zeros(K)
    Nu = N * upsample
    gates = None
    if range_gate is not None:
        g = np.asarray(range_gate, dtype=np.float64)
        gates = np.broadcast_to(g.reshape(-1, 2), (K, 2)) if g.size == 2 else g.reshape(K, 2)
    for k in range(K):
        X = np.fft.fft(x[k].astype(np.complex128), N) * ref
        Xu = np.zeros(Nu, np.complex128)
        h = N // 2
        Xu[:h] = X[:h]
        Xu[-h:] = X[-h:]
        y = np.fft.ifft(Xu) * upsample                     # = ifft(X) on the coarse samples (band-limited)
        p = np.abs(y[: n * upsample]) ** 2
        if gates is not None:
            lo, hi = gates[k]
            m = np.zeros_like(p, dtype=bool)
            m[max(0, int(math.floor(lo * upsample))):max(0, int(math.ceil(hi * upsample)))] = True
            p = np.where(m, p, 0.0)
        i = int(np.argmax(p))
        if p[i] == 0.0:
            continue
        if 0 < i < p.size - 1:
            a, b, c = p[i - 1], p[i], p[i + 1]
            den = a - 2 * b + c
            out[k] = b - 0.25 * (a - c) ** 2 / den if den < 0 else b
        else:
            out[k] = p[i]
    return out


# ------------------------------------------------------------------ UF-08-46
def accc_doppler_centroid(data: np.ndarray, prf_hz: float) -> float:
    """UF-08-46: f_dc = PRF / (2 pi) arg sum s(k+1, n) s*(k, n), folded into (-PRF/2, PRF/2]."""
    x = np.asarray(data)
    if x.ndim != 2 or x.shape[0] < 2:
        raise EvaluationError(METRIC, "need at least two pulses")
    c = np.sum(x[1:].astype(np.complex128) * np.conj(x[:-1].astype(np.complex128)))
    if c == 0:
        raise EvaluationError(METRIC, "zero correlation")
    f = prf_hz / (2.0 * math.pi) * math.atan2(c.imag, c.real)
    return prf_hz / 2.0 if f == -prf_hz / 2.0 else f


# ------------------------------------------------------------------ UF-08-48
def dryden_time_psd(axis: int, sigma: float, L: float, V: float, omega: np.ndarray) -> np.ndarray:
    """One-sided S_w(omega) = Phi(omega / V) / V per rad/s, MIL-F-8785C 3.7.1.2 written again here."""
    Om = np.asarray(omega, dtype=np.float64) / V
    if axis == 0:
        phi = sigma ** 2 * 2.0 * L / math.pi / (1.0 + (L * Om) ** 2)
    else:
        phi = sigma ** 2 * L / math.pi * (1.0 + 3.0 * (L * Om) ** 2) / (1.0 + (L * Om) ** 2) ** 2
    return phi / V


def delta_p_psd_hz(axis: int, spec: dict, V: float, f_hz: np.ndarray) -> np.ndarray:
    """One-sided per Hz S(f) = 2 pi S_dp(omega = 2 pi f), S_dp = S_w / ((1 + w^2 T_r^2)(w^2 + T_ap^-2))."""
    w = 2.0 * math.pi * np.asarray(f_hz, dtype=np.float64)
    sig = float(spec["sigma_mps"][axis])
    L = float(spec.get("length_m", [533.4] * 3)[axis])
    tr, tap = float(spec.get("response_tau_s", 1.0)), float(spec.get("autopilot_tau_s", 10.0))
    Sw = dryden_time_psd(axis, sig, L, V, w)
    return 2.0 * math.pi * Sw / ((1.0 + w * w * tr * tr) * (w * w + 1.0 / tap ** 2))


def gm_psd_hz(sigma: float, tau: float, f_hz: np.ndarray) -> np.ndarray:
    """One-sided per Hz S(f) = 4 sigma^2 tau / (1 + (2 pi f tau)^2) (integral 0..inf = sigma^2)."""
    f = np.asarray(f_hz, dtype=np.float64)
    return 4.0 * sigma ** 2 * tau / (1.0 + (2.0 * math.pi * f * tau) ** 2)


def _analytic_var(fn) -> float:
    from scipy.integrate import quad
    return float(quad(fn, 0.0, np.inf, limit=500)[0])


def welch_segment(f_s_hz: float, min_seconds: float = 262.144) -> int:
    """Shortest power of two with length >= min_seconds at f_s."""
    return 1 << int(math.ceil(math.log2(min_seconds * f_s_hz - 1e-9)))


def third_octave_bands(f_lo: float = 0.05, f_hi: float = 5.0) -> list:
    """Base-10 1/3-octave bands (centres 10^(k/10)) whose nominal centre lies in [f_lo, f_hi] (5 % tolerance on
    the nominal values 0.05 and 5 Hz: exact centres 0.0501 and 5.012 Hz)."""
    out = []
    k = math.floor(10.0 * math.log10(f_lo)) - 1
    while True:
        fc = 10.0 ** (k / 10.0)
        lo, hi = fc / 10 ** 0.05, fc * 10 ** 0.05
        if f_lo * 0.95 <= fc <= f_hi * 1.05:
            out.append((lo, hi, fc))
        if fc > f_hi * 1.05:
            break
        k += 1
    return out


def turbulence_reference(spec: dict, airspeed_mps: float, delta_p_m: np.ndarray, attitude_perturbation_deg,
                         f_s_hz: float) -> dict:
    """UF-08-48: 1/3-octave band means of the Welch PSD (Hann, segment >= 262.144 s, 50 % overlap, averaged over
    realisations) against the analytic spectra, and std ratios; axes 0-2 delta_p, 3-5 attitude."""
    from scipy.signal import welch
    dp = np.asarray(delta_p_m, dtype=np.float64)
    if dp.ndim == 2:
        dp = dp[None]
    if dp.shape[0] == 0:
        raise EvaluationError(METRIC, "no realisation")
    ap = None if attitude_perturbation_deg is None else np.radians(np.asarray(attitude_perturbation_deg))
    if ap is not None and ap.ndim == 2:
        ap = ap[None]
    M = dp.shape[1]
    nseg = welch_segment(f_s_hz)
    if M < nseg:
        raise EvaluationError(METRIC, "record too short for 0.05 Hz bands")
    bands = third_octave_bands()
    df = f_s_hz / nseg
    for lo, hi, _fc in bands:
        nb = int(np.count_nonzero((np.arange(nseg // 2 + 1) * df >= lo) & (np.arange(nseg // 2 + 1) * df < hi)))
        if nb < 3:
            raise EvaluationError(METRIC, "record too short for 0.05 Hz bands")
    asig = [math.radians(x) for x in spec.get("attitude_sigma_deg", [0, 0, 0])] if "attitude_sigma_rad" not in spec \
        else list(spec["attitude_sigma_rad"])
    atau = list(spec.get("attitude_tau_s", [1.0, 1.0, 1.0]))
    series = [dp[:, :, i] for i in range(3)] + ([ap[:, :, i] for i in range(3)] if ap is not None else [None] * 3)
    models = [lambda f, i=i: delta_p_psd_hz(i, spec, airspeed_mps, f) for i in range(3)] + \
        [lambda f, i=i: gm_psd_hz(asig[i], atau[i], f) for i in range(3)]
    sig_ok = [float(spec["sigma_mps"][i]) > 0 for i in range(3)] + [asig[i] > 0 for i in range(3)]
    diff = np.full((len(bands), 6), np.nan)
    ratio = np.full(6, np.nan)
    skipped = []
    for ax in range(6):
        if not sig_ok[ax] or series[ax] is None:
            skipped.append(ax)
            continue
        f, P = welch(series[ax], fs=f_s_hz, window="hann", nperseg=nseg, noverlap=nseg // 2, axis=-1,
                     detrend=False, return_onesided=True, scaling="density")
        P = P.mean(axis=0)
        model = models[ax](f)
        for b, (lo, hi, _fc) in enumerate(bands):
            m = (f >= lo) & (f < hi)
            diff[b, ax] = 10.0 * math.log10(P[m].mean() / model[m].mean())
        var_an = _analytic_var(models[ax])
        ratio[ax] = float(np.std(series[ax]) / math.sqrt(var_an))
    return {"bands": [{"f_lo": lo, "f_hi": hi, "f_c": fc, "diff_db": [float(x) for x in diff[b]]}
                      for b, (lo, hi, fc) in enumerate(bands)],
            "std_ratio": [float(x) for x in ratio], "skipped_axes": skipped}
