"""Per-pulse geometry helpers of IF-04 (shared by synthesis methods; UF-04-05 also by IF-05).

UF-04-03 antenna_frame         UF-04-04 pulse_scatterer_geometry   UF-04-05 two_way_delay
UF-04-06 antenna_gain          UF-04-07 aspect_sigma               UF-04-08 radar_equation_amplitude
UF-04-13 illumination_gate
"""
from __future__ import annotations

import math

import numpy as np

from ..constants import C0
from ..errors import ConfigError, RadarSimError, SignalError

_Z = np.array([0.0, 0.0, 1.0])


# ------------------------------------------------------------------ UF-04-03
def antenna_frame(vel_mps: np.ndarray, look_side: str, look_angle_rad: float, antenna_axes: np.ndarray | None = None):
    """Orthonormal right-handed (u_along, u_el, u_bore) per pulse, antenna follows velocity (A9).

    P2-1 (2026-12-18): antenna_axes [k,3,3] (rows a, e, d from IF-02 UF-02-11) are returned as (a, e, d) without
    computing; None keeps the A9 frame."""
    v = np.atleast_2d(np.asarray(vel_mps, dtype=np.float64))
    if v.shape[-1] != 3:
        raise SignalError("velocity must be [k, 3]")
    if antenna_axes is not None:
        ax = np.asarray(antenna_axes, dtype=np.float64).reshape(-1, 3, 3)
        if ax.shape[0] != v.shape[0]:
            raise SignalError("antenna axes length mismatch")
        return ax[:, 0], ax[:, 1], ax[:, 2]
    speed = np.linalg.norm(v, axis=1)
    bad = ~np.isfinite(speed) | (speed == 0.0)
    if np.any(bad):
        raise SignalError("zero or non-finite velocity", int(np.argmax(bad)))
    u_along = v / speed[:, None]
    vh = np.linalg.norm(u_along[:, :2], axis=1)
    if np.any(vh < 1e-3):
        raise SignalError("velocity nearly vertical; side vector undefined", int(np.argmax(vh < 1e-3)))
    if look_side not in ("right", "left"):
        raise SignalError(f"invalid look_side {look_side!r}")
    side = np.cross(u_along, _Z)
    side /= np.linalg.norm(side, axis=1)[:, None]
    if look_side == "left":
        side = -side
    zp = _Z[None, :] - (u_along @ _Z)[:, None] * u_along
    zp /= np.linalg.norm(zp, axis=1)[:, None]
    u_bore = -math.cos(look_angle_rad) * zp + math.sin(look_angle_rad) * side
    u_el = np.cross(u_bore, u_along)
    u_el /= np.linalg.norm(u_el, axis=1)[:, None]
    return u_along, u_el, u_bore


# ------------------------------------------------------------------ UF-04-04
def _pair_offsets(pos_m: np.ndarray, scat_pos_m: np.ndarray):
    """delta = p_k - x_n [k,n,3] and its norm [k,n] (shared by UF-04-04 and UF-04-05)."""
    p = np.atleast_2d(np.asarray(pos_m, dtype=np.float64))
    x = np.asarray(scat_pos_m, dtype=np.float64).reshape(-1, 3)
    delta = p[:, None, :] - x[None, :, :]
    return delta, np.sqrt(np.einsum("kni,kni->kn", delta, delta))


def _geometry_from_offsets(delta: np.ndarray, R: np.ndarray, frame):
    u_along, u_el, u_bore = frame
    if R.size and np.min(R) < 1.0:
        raise SignalError("scatterer at radar position")
    with np.errstate(invalid="ignore", divide="ignore"):
        los = delta / R[..., None] if R.size else delta
    d = -los
    u = np.einsum("kni,ki->kn", d, u_along)
    v = np.einsum("kni,ki->kn", d, u_el)
    fwd = np.einsum("kni,ki->kn", d, u_bore) > 0.0
    return R, los, np.stack([u, v], axis=-1), fwd


def pulse_scatterer_geometry(pos_m: np.ndarray, frame, scat_pos_m: np.ndarray):
    """R [k,n], los [k,n,3] (scatterer -> radar), dir_cos [k,n,2] (u, v), forward [k,n]."""
    delta, R = _pair_offsets(pos_m, scat_pos_m)
    return _geometry_from_offsets(delta, R, frame)


# ------------------------------------------------------------------ UF-04-05
def two_way_delay(pos_m: np.ndarray, vel_mps: np.ndarray, scat_pos_m: np.ndarray,
                  delay_model: str, atmosphere=None, h_x=None, up_x=None, h_k=None, up_k=None):
    """tau0 [k,n] (centre-of-chirp two-way delay) and tau_rate = d tau/d u [k,n].

    exact: transmit at p_k, receive at p_k + v_k tau (constant velocity over the echo). The
    condition c tau = r_tx + |d_tx + v tau|, d_tx = p - x, has the closed-form root
    tau = 2 (c r_tx + d_tx·v) / (c^2 - |v|^2) (replaces the earlier fixed-point iteration).
    tau_rate is the derivative w.r.t. the transmit time offset u within the pulse:
    (rdot_tx + rdot_rx)/(c - rdot_rx), rdot = v·(p - x)/|p - x|.

    P2-2 (2026-12-21): with atmosphere (AtmosphereModel with refractivity) tau0 gets (dL_tx + dL_rx)/c of the same
    delay model's legs (UF-04-25); tau_rate stays the vacuum value. Optional h_x/up_x/h_k/up_k are precomputed
    heights (UF-04-22). atmosphere None (or no refractivity) returns the vacuum delay unchanged.
    """
    if delay_model not in ("stop_and_go", "exact"):
        raise RadarSimError("invalid_delay_model", None, repr(delay_model))
    vel = np.atleast_2d(np.asarray(vel_mps, dtype=np.float64))
    d_tx, r_tx = _pair_offsets(pos_m, scat_pos_m)
    if delay_model == "stop_and_go":
        tau, rate = 2.0 * r_tx / C0, np.zeros_like(r_tx)
    else:
        tau, rate = _exact_delay_from_offsets(d_tx, r_tx, vel)
    if atmosphere is None or atmosphere.refractivity is None:
        return tau, rate
    from ..atmosphere import pair_atmosphere
    legs = pair_atmosphere(pos_m, vel, scat_pos_m, tau, atmosphere, None, delay_model, R_tx_m=r_tx, h_x=h_x,
                           up_x=up_x, h_k=h_k, up_k=up_k, terms="delay")
    return tau + legs.delta_tau_s, rate


def _exact_delay_from_offsets(d_tx: np.ndarray, r_tx: np.ndarray, vel: np.ndarray):
    """Closed-form exact delay and tau_rate from d_tx = p - x [k,n,3], r_tx = |d_tx| [k,n]."""
    vv = np.einsum("ki,ki->k", vel, vel)
    if np.any(vv >= C0 * C0):
        raise SignalError("platform speed must be below c")
    dv = np.einsum("kni,ki->kn", d_tx, vel)
    # tau = 2 (r_tx + d_tx·v/c) / (c (1 - |v|^2/c^2)); exactly 2 r_tx / c when v = 0
    tau = 2.0 * (r_tx + dv / C0) / (C0 * (1.0 - vv / (C0 * C0)))[:, None]
    # receive leg without forming d_rx [k,n,3]: |d_rx| = c tau - r_tx, d_rx·v = d_tx·v + tau |v|^2
    r_rx = C0 * tau - r_tx
    with np.errstate(invalid="ignore", divide="ignore"):
        rdot_tx = dv / r_tx
        rdot_rx = (dv + tau * vv[:, None]) / r_rx
    tau_rate = (rdot_tx + rdot_rx) / (C0 - rdot_rx)
    return tau, tau_rate


# ------------------------------------------------------------------ UF-04-06
def antenna_gain(dir_cos: np.ndarray, forward: np.ndarray, L_a_m: float, H_a_m: float,
                 wavelength_m: float):
    """One-way gain G = G0 sinc^2(L_a u/λ) sinc^2(H_a v/λ), 0 in the backward hemisphere."""
    dc = np.asarray(dir_cos, dtype=np.float64)
    fwd = np.asarray(forward, dtype=bool)
    if dc.shape[:-1] != fwd.shape or dc.shape[-1] != 2:
        raise SignalError("shape mismatch dir_cos/forward")
    g0 = 4.0 * math.pi * L_a_m * H_a_m / wavelength_m ** 2
    g = g0 * np.sinc(L_a_m * dc[..., 0] / wavelength_m) ** 2 * np.sinc(H_a_m * dc[..., 1] / wavelength_m) ** 2
    return np.where(fwd, g, 0.0), g0


# ------------------------------------------------------------------ UF-04-07
def aspect_sigma(sigma_m2: np.ndarray, pattern_id: np.ndarray, patterns: tuple,
                 los_unit: np.ndarray) -> np.ndarray:
    """sigma_eff [k, n_c]: isotropic broadcast, otherwise one evaluate() call per pattern id."""
    sig = np.asarray(sigma_m2, dtype=np.float64)
    pid = np.asarray(pattern_id)
    k = los_unit.shape[0]
    out = np.broadcast_to(sig, (k, sig.shape[0])).copy()
    for p in np.unique(pid[pid >= 0]) if pid.size else []:
        if p >= len(patterns):
            raise SignalError(f"unknown pattern_id {int(p)}")
        sel = np.nonzero(pid == p)[0]
        l = los_unit[:, sel, :].reshape(-1, 3)
        s = np.broadcast_to(sig[sel], (k, sel.size)).reshape(-1)
        val = np.asarray(patterns[int(p)].evaluate(l, s), dtype=np.float64)
        if val.shape != s.shape or not np.all(np.isfinite(val)) or np.any(val < 0):
            raise SignalError(f"aspect pattern returned invalid sigma (pattern_id={int(p)})")
        out[:, sel] = val.reshape(k, sel.size)
    if np.any(pid < -1):
        raise SignalError("unknown pattern_id")
    return out


def has_channel_pattern(patterns: tuple) -> bool:
    """P1-2: a pattern with evaluate_complex (ChannelPattern) needs the per-pair phase path."""
    return any(hasattr(p, "evaluate_complex") for p in patterns)


def aspect_sigma_phase(sigma_m2: np.ndarray, pattern_id: np.ndarray, patterns: tuple, los_unit: np.ndarray,
                       phase0_rad: np.ndarray, pol_phase_rad: np.ndarray | None, dipole_u: np.ndarray | None = None):
    """P1-2 (UF-04-07): (sigma_eff [k, n_c], phase [k, n_c] | None).

    ChannelPattern ids call evaluate_complex(los, sigma, phase0, pol_phase) and give a per-pair phase; the other
    columns keep phase0. Without a ChannelPattern in the chunk the phase is None (no array is built) and
    sigma_eff equals aspect_sigma."""
    pid = np.asarray(pattern_id)
    cids = [int(p) for p in (np.unique(pid[pid >= 0]) if pid.size else [])
            if p < len(patterns) and hasattr(patterns[int(p)], "evaluate_complex")]
    if not cids:
        return aspect_sigma(sigma_m2, pattern_id, patterns, los_unit), None
    if pol_phase_rad is None:
        raise SignalError("channel pattern requires pol_phase_rad")
    sig = np.asarray(sigma_m2, dtype=np.float64)
    ph0 = np.asarray(phase0_rad, dtype=np.float64)
    pp = np.asarray(pol_phase_rad, dtype=np.float64)
    k = los_unit.shape[0]
    rest = np.where(np.isin(pid, cids), -1, pid)
    out = aspect_sigma(sig, rest, patterns, los_unit)
    phase = np.broadcast_to(ph0, (k, ph0.shape[0])).copy()
    for p in cids:
        sel = np.nonzero(pid == p)[0]
        l = los_unit[:, sel, :].reshape(-1, 3)
        s = np.broadcast_to(sig[sel], (k, sel.size)).reshape(-1)
        p0 = np.broadcast_to(ph0[sel], (k, sel.size)).reshape(-1)
        q = np.broadcast_to(pp[sel], (k, sel.size, 2)).reshape(-1, 2)
        if getattr(patterns[p], "needs_dipole", False):     # P1-5: VolumePattern rows carry their dipoles
            if dipole_u is None:
                raise SignalError("volume pattern requires dipole_u")
            du = np.broadcast_to(np.asarray(dipole_u, np.float64)[sel], (k, sel.size, 3)).reshape(-1, 3)
            val, ph = patterns[p].evaluate_complex(l, s, p0, q, dipole_u=du)
        else:
            val, ph = patterns[p].evaluate_complex(l, s, p0, q)
        val = np.asarray(val, dtype=np.float64)
        ph = np.asarray(ph, dtype=np.float64)
        if val.shape != s.shape or not np.all(np.isfinite(val)) or np.any(val < 0):
            raise SignalError(f"aspect pattern returned invalid sigma (pattern_id={p})")
        if ph.shape != s.shape or not np.all(np.isfinite(ph)):
            raise SignalError(f"aspect pattern returned invalid phase (pattern_id={p})")
        out[:, sel] = val.reshape(k, sel.size)
        phase[:, sel] = ph.reshape(k, sel.size)
    return out, phase


# ------------------------------------------------------------------ UF-04-07 (P1-1): IF-10 illumination
def row_segments(sc, k0: int, k1: int) -> list:
    """Row ranges to evaluate for pulses [k0, k1): every IF-03 row, then the equivalent scatterers of the blocks those
    pulses belong to (IF-10 sorts them by start block). Without illumination: all rows."""
    il = sc.illumination
    if il is None:
        return [(0, sc.n)]
    base = int(sc.n_base)
    if sc.n == base:
        return [(0, base)]
    b0, b1 = int(il.block_of_pulse[k0]), int(il.block_of_pulse[k1 - 1])
    rb = il.row_blocks[base:]
    longest = int((rb[:, 1] - rb[:, 0]).max())
    lo = base + int(np.searchsorted(rb[:, 0], b0 - longest, side="right"))
    hi = base + int(np.searchsorted(rb[:, 0], b1, side="right"))
    return [(0, base)] + ([(lo, hi)] if hi > lo else [])


def illumination_factor(sc, ks: slice, lo: int, hi: int) -> np.ndarray:
    """f(n, k) in {0, 1} as float64 [k, hi - lo] (rows lo:hi do not straddle n_base)."""
    il = sc.illumination
    blocks = il.block_of_pulse[ks]
    if hi <= sc.n_base:
        return il.visibility.unpack(slice(lo, hi), blocks).T.astype(np.float64)
    rb = il.row_blocks[lo:hi]
    return ((blocks[:, None] >= rb[None, :, 0]) & (blocks[:, None] < rb[None, :, 1])).astype(np.float64)


# ------------------------------------------------------------------ UF-04-08
def radar_equation_amplitude(Pt_w: float, loss_db: float, wavelength_m: float, G: np.ndarray,
                             sigma_eff_m2: np.ndarray, R_m: np.ndarray) -> np.ndarray:
    """A = sqrt(Pt G^2 λ^2 σ / ((4π)^3 R^4 L)) = G (λ/(4πR)) sqrt(Pt σ/(4π L)) / R."""
    L = 10.0 ** (loss_db / 10.0)
    R = np.asarray(R_m, dtype=np.float64)
    with np.errstate(invalid="ignore", over="ignore"):
        a = (np.asarray(G, dtype=np.float64) * (wavelength_m / (4.0 * math.pi * R))
             * np.sqrt(Pt_w * np.asarray(sigma_eff_m2, dtype=np.float64) / (4.0 * math.pi * L)) / R)
    if not np.all(np.isfinite(a)):
        raise SignalError("non-finite amplitude")
    return a


# ------------------------------------------------------------------ UF-04-13
def illumination_gate(G: np.ndarray, G0: float, gate_db: float | None):
    """keep = (G/G0)^2 >= 10^(gate_db/10); None or -inf keeps everything."""
    if gate_db is not None and gate_db > 0:
        raise ConfigError("synthesis.gate_db", "gate_must_be_nonpositive", f"{gate_db}", gate_db)
    G = np.asarray(G, dtype=np.float64)
    if gate_db is None or gate_db == -math.inf:
        return np.ones(G.shape, bool), 0
    keep = (G / G0) ** 2 >= 10.0 ** (gate_db / 10.0)
    keep &= G > 0
    return keep, int(np.count_nonzero(~keep))
