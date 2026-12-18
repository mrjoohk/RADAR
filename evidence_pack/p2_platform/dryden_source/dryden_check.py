"""P2-A3 Dryden source check (2026-12-19): numeric checks of the MIL-F-8785C Dryden form, numpy only.

Source read: MIL-F-8785C (5 Nov 1980), 3.7.1.2 (Dryden form), 3.7.2 / 3.7.2.1 (medium/high altitude,
isotropic, L_u = L_v = L_w = 1750 ft for the Dryden form), 3.7.4.1 (Omega in rad/ft).
"""
import numpy as np

FT = 0.3048
L = 1750 * FT
print(f"1750 ft = {L:.4f} m (documents use 533.4 m)")


def phi_u(om, s, l):
    return s**2 * (2 * l / np.pi) / (1 + (l * om) ** 2)


def phi_vw(om, s, l):
    x = l * om
    return s**2 * (l / np.pi) * (1 + 3 * x**2) / (1 + x**2) ** 2


# One-sided normalisation: integral over Omega in [0, inf) must equal sigma^2 (substitute Omega = tan(t)/L).
t = np.linspace(0, np.pi / 2, 2_000_001)[:-1]
om = np.tan(t) / L
jac = 1 / (L * np.cos(t) ** 2)
for name, f in (("u", phi_u), ("v,w", phi_vw)):
    val = np.trapezoid(f(om, 1.0, L) * jac, t)
    print(f"integral Phi_{name} dOmega / sigma^2 = {val:.8f}")

# Temporal one-sided spectrum S(omega) = Phi(omega/V)/V keeps the variance.
V = 100.0
w = np.tan(t) * V / L
jw = V / (L * np.cos(t) ** 2)
print(f"integral S_u domega / sigma^2 (V={V} m/s) = {np.trapezoid(phi_u(w / V, 1.0, L) / V * jw, t):.8f}")

# Unit check: the formula is dimension-consistent, so L in m with Omega in rad/m gives the same
# variance per Hz of temporal frequency as L in ft with Omega in rad/ft.
f_hz = np.array([0.05, 0.5, 5.0])
s_m = phi_vw(2 * np.pi * f_hz / V, 1.0, L) / V
s_ft = phi_vw(2 * np.pi * f_hz / (V / FT), 1.0 / FT, 1750.0) / (V / FT) * FT**2
print("S_vw in m^2/s^2 per rad/s, metres vs feet:", np.array2string(s_m, precision=6), np.array2string(s_ft, precision=6))
print("max relative difference:", float(np.max(np.abs(s_m / s_ft - 1))))
