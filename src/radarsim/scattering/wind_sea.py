"""UF-03-24 wind_sea_spectrum: Elfouhaily et al. (1997) directional wind-sea height spectrum (REQ-046, P15-D8).

Source: T. Elfouhaily, B. Chapron, K. Katsaros, D. Vandemark, "A unified directional spectrum for long and short
wind-driven waves", J. Geophys. Res. 102(C7), 15781-15796, 1997. Equations (checked against the original on
2026-12-17, evidence_pack/p1_volume/source_check/elfouhaily1997_check.md):
  (24) dispersion c(k) = sqrt(g/k (1 + (k/k_m)^2))          (30) S = k^-3 (B_l + B_h)
  (31) B_l = 1/2 alpha_p (c_p/c) F_p                          (32) F_p = L_PM J_p exp{-(Omega/sqrt10)(sqrt(k/k_p) - 1)}
  (2)  L_PM = exp{-5/4 (k_p/k)^2}                             (3)  J_p = gamma^Gamma, Gamma = exp{-(sqrt(k/k_p) - 1)^2/(2 sigma^2)},
       sigma = 0.08 (1 + 4 Omega^-3), gamma = 1.7 (Omega <= 1) or 1.7 + 6 log10(Omega), k_p = k_0 Omega^2, k_0 = g/U10^2
  (34) alpha_p = 6e-3 sqrt(Omega)                             (40) B_h = 1/2 alpha_m (c_m/c) F_m
  (41) F_m = exp{-1/4 (k/k_m - 1)^2}                          (44) alpha_m = 1e-2 [1 + ln(u*/c_m)] (u* < c_m),
                                                                         1e-2 [1 + 3 ln(u*/c_m)] (u* > c_m)
  (49) Phi = (1 + Delta cos 2phi) / (2 pi)                    (57) Delta = tanh{a_0 + a_p (c/c_p)^2.5 + a_m (c_m/c)^2.5}
  (59) a_0 = ln2/4, a_p = 4, a_m = 0.13 u*/c_m, c_m = 0.23 m/s, k_m = 370 rad/m
  (61) u* = sqrt(C_d) U10; C_d is not printed in the paper: Wu (1982) C_d = (0.8 + 0.065 U10) 1e-3 (P1-A43).
Fully developed sea, inverse wave age Omega = 0.84. Psi(k, phi) = S(k) Phi(k, phi) / k, so that
int int Psi k dk dphi = <h^2>.
"""
from __future__ import annotations

import math

import numpy as np

G = 9.81
K_M = 370.0
C_M = 0.23
OMEGA = 0.84
U10_RANGE = (2.0, 20.0)


def friction_velocity(u10_m_s: float) -> float:
    """u* = sqrt(C_d) U10 with Wu (1982) C_d = (0.8 + 0.065 U10) 1e-3 [m/s]."""
    return math.sqrt((0.8 + 0.065 * u10_m_s) * 1e-3) * u10_m_s


def _phase_speed(k, xp):
    return xp.sqrt(G / k * (1.0 + (k / K_M) ** 2))


def wind_sea_spectrum(u10_m_s: float, k_rad_per_m, phi_rad, xp=np):
    """2D height spectrum Psi(K, phi), omnidirectional S(K) and spreading Delta(K) (UF-03-24).

    Args:
        u10_m_s: wind speed at 10 m, m/s, in [2, 20].
        k_rad_per_m: float64 [n] > 0, rad/m (the Bragg wavenumber 2 k sin(theta)).
        phi_rad: float64 [n], rad; angle between the direction the wind blows from and the horizontal line of sight
            towards the radar (0 = looking into the wind). Phi depends on cos 2 phi only: no up/downwind asymmetry.
        xp: array module (numpy, or cupy in the GPU synthesizer).
    Returns:
        (psi float64 [n] m^4, s_omni float64 [n] m^3, delta float64 [n] in (-1, 1)).
    Raises:
        ValueError: U10 out of range, non-positive or non-finite k, non-finite phi, shape mismatch.
    """
    u = float(u10_m_s)
    if not (math.isfinite(u) and U10_RANGE[0] <= u <= U10_RANGE[1]):
        raise ValueError(f"u10_m_s {u10_m_s!r} outside [2, 20] m/s")
    k = xp.asarray(k_rad_per_m, dtype=xp.float64)
    phi = xp.asarray(phi_rad, dtype=xp.float64)
    if k.shape != phi.shape:
        raise ValueError("k and phi shapes differ")
    if k.size == 0:
        z = xp.zeros(k.shape, dtype=xp.float64)
        return z, z.copy(), z.copy()
    bad = ~(xp.isfinite(k) & (k > 0.0) & xp.isfinite(phi))
    if bool(xp.any(bad)):
        i = int(xp.argmax(bad.ravel()))
        raise ValueError(f"k must be finite and > 0, phi finite: first bad element {i}")
    k0 = G / u ** 2
    kp = k0 * OMEGA ** 2
    cp = math.sqrt(G / kp * (1.0 + (kp / K_M) ** 2))
    c = _phase_speed(k, xp)
    ustar = friction_velocity(u)
    gamma = 1.7 if OMEGA <= 1.0 else 1.7 + 6.0 * math.log10(OMEGA)
    sig = 0.08 * (1.0 + 4.0 * OMEGA ** -3)
    sq = xp.sqrt(k / kp)
    lpm = xp.exp(-1.25 * (kp / k) ** 2)
    jp = gamma ** xp.exp(-((sq - 1.0) ** 2) / (2.0 * sig * sig))
    alpha_p = 6e-3 * math.sqrt(OMEGA)
    fp = lpm * jp * xp.exp(-OMEGA / math.sqrt(10.0) * (sq - 1.0))
    b_l = 0.5 * alpha_p * (cp / c) * fp
    r = ustar / C_M
    alpha_m = 1e-2 * (1.0 + math.log(r)) if ustar < C_M else 1e-2 * (1.0 + 3.0 * math.log(r))
    fm = xp.exp(-0.25 * (k / K_M - 1.0) ** 2)
    b_h = 0.5 * alpha_m * (C_M / c) * fm
    s_omni = (b_l + b_h) / k ** 3
    a0, ap, am = math.log(2.0) / 4.0, 4.0, 0.13 * ustar / C_M
    delta = xp.tanh(a0 + ap * (c / cp) ** 2.5 + am * (C_M / c) ** 2.5)
    psi = s_omni * (1.0 + delta * xp.cos(2.0 * phi)) / (2.0 * math.pi) / k
    return psi, s_omni, delta


def wind_angle(los_unit, wind_dir_rad: float, xp=np):
    """phi_w [n] rad in [0, pi]: angle between the direction the wind blows from (azimuth wind_dir_rad from north,
    clockwise: unit (sin, cos, 0) in ENU) and the horizontal line of sight towards the radar (UF-03-17, P1-5).
    A vertical line of sight gives 0 (Phi depends on cos 2 phi only)."""
    los = xp.asarray(los_unit, dtype=xp.float64)
    lh = los[:, :2]
    mag = xp.sqrt(xp.sum(lh * lh, axis=1))
    w = (math.sin(wind_dir_rad), math.cos(wind_dir_rad))
    c = (lh[:, 0] * w[0] + lh[:, 1] * w[1]) / xp.where(mag > 0.0, mag, 1.0)
    return xp.where(mag > 0.0, xp.arccos(xp.clip(c, -1.0, 1.0)), 0.0)


def wind_sea_rms_height(u10_m_s: float) -> float:
    """sqrt(int S dk) of the spectrum, m (k from 1e-4 to 1e4 rad/m, log grid): the rms height used by the coherent
    reflection of a bragg_wind face in IF-10 (ScatteringSpec.rms_height_m)."""
    k = np.logspace(-4, 4, 20001)
    _, s, _ = wind_sea_spectrum(u10_m_s, k, np.zeros_like(k))
    return float(math.sqrt(np.trapezoid(s, k)))
