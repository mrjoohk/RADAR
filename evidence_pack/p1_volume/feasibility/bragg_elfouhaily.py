"""P1-5 feasibility (requirements stage, 2026-12-17): first-order SPM Bragg backscatter of a wind sea with the
Elfouhaily et al. (1997) spectrum. First written from memory; checked against the original on 2026-12-17
(evidence_pack/p1_volume/source_check/elfouhaily1997_check.md): F_m corrected to eq. (41). sigma0_pq = 16 pi k^4 cos^4(theta) |alpha_pq|^2 Psi(K_B, phi), K_B = 2 k sin(theta),
Psi(k, phi) = S(k) Phi(k, phi) / k with int S dk = <h^2> and int Phi dphi = 1 (same convention as the P1-2 SPM:
gaussian Psi = s^2 l^2 / (4 pi) exp(-K^2 l^2 / 4) gives 4 k^4 s^2 l^2 cos^4 |alpha|^2 exp(-k^2 l^2 sin^2))."""
import numpy as np

G, KM, CM = 9.81, 370.0, 0.23


def c_phase(k):
    return np.sqrt(G / k * (1 + (k / KM) ** 2))


def elfouhaily(k, u10, omega=0.84):
    """Omnidirectional elevation spectrum S(k) [m^3] and spreading Delta(k)."""
    k0 = G / u10 ** 2
    kp = k0 * omega ** 2
    cp = c_phase(kp)
    c = c_phase(k)
    ustar = np.sqrt((0.8 + 0.065 * u10) * 1e-3) * u10
    gam = 1.7 if omega < 1 else 1.7 + 6 * np.log10(omega)
    sig = 0.08 * (1 + 4 * omega ** -3)
    lpm = np.exp(-1.25 * (kp / k) ** 2)
    jp = gam ** np.exp(-((np.sqrt(k / kp) - 1) ** 2) / (2 * sig ** 2))
    alpha_p = 6e-3 * np.sqrt(omega)
    fp = lpm * jp * np.exp(-omega / np.sqrt(10) * (np.sqrt(k / kp) - 1))
    bl = 0.5 * alpha_p * cp / c * fp
    alpha_m = 1e-2 * (1 + np.log(ustar / CM)) if ustar < CM else 1e-2 * (1 + 3 * np.log(ustar / CM))
    fm = np.exp(-0.25 * (k / KM - 1) ** 2)                 # eq. (41): no L_PM J_p factor (source check 2026-12-17)
    bh = 0.5 * alpha_m * CM / c * fm
    am = 0.13 * ustar / CM
    delta = np.tanh(np.log(2) / 4 + 4 * (c / cp) ** 2.5 + am * (CM / c) ** 2.5)
    return k ** -3 * (bl + bh), delta


def alphas(eps, th):
    s, c = np.sin(th), np.cos(th)
    r = np.sqrt(eps - s * s)
    return (c - r) / (c + r), (eps - 1) * (s * s - eps * (1 + s * s)) / (eps * c + r) ** 2


def sigma0(f_hz, th_deg, u10, phi_deg, eps):
    k = 2 * np.pi * f_hz / 299792458.0
    th = np.radians(th_deg)
    kb = 2 * k * np.sin(th)
    s, d = elfouhaily(kb, u10)
    psi = s * (1 + d * np.cos(2 * np.radians(phi_deg))) / (2 * np.pi) / kb
    ahh, avv = alphas(eps, th)
    base = 16 * np.pi * k ** 4 * np.cos(th) ** 4 * psi
    return 10 * np.log10(base * abs(ahh) ** 2), 10 * np.log10(base * abs(avv) ** 2), kb


if __name__ == "__main__":
    # sea water permittivity, rough values for the check only (the model uses Klein-Swift, REQ-026)
    eps = {"L": 73 - 61j, "C": 64 - 36j, "X": 52 - 38j}
    f = {"L": 1.3e9, "C": 5.4e9, "X": 9.65e9}
    print("band theta U10 phi(0 upwind, 90 cross) -> sigma0 HH, VV dB, K_B rad/m")
    for b in ("L", "C", "X"):
        for th in (30, 45):
            for u in (5, 10, 15):
                for ph in (0, 90):
                    hh, vv, kb = sigma0(f[b], th, u, ph, eps[b])
                    print(f"{b} {th:2d} {u:2d} {ph:2d}: HH {hh:6.1f}  VV {vv:6.1f}  K_B {kb:6.1f}")
    # mean-square slope check against Cox-Munk clean surface (0.003 + 5.12e-3 U), integrating k^2 S over k
    for u in (5, 10, 15):
        k = np.logspace(-3, 4, 20000)
        s, _ = elfouhaily(k, u)
        mss = np.trapezoid(k ** 2 * s, k)
        print(f"U10 {u:2d}: mss {mss:.4f}  Cox-Munk {0.003 + 5.12e-3 * u:.4f}")
