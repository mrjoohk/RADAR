"""P1-5 feasibility: RVoG volume coherence and phase-centre height for the planned InSAR acceptance scene
(GEOM0, look 45 deg, flat ground). gamma_v = int_0^h exp(i kz z) exp(2 s z / cos t) dz / int_0^h exp(2 s z / cos t) dz,
s = one-way power extinction [Np/m]; gamma = (gamma_v + mu) / (1 + mu), mu = ground-to-volume power ratio."""
import numpy as np

c0 = 299792458.0
R, th = 5000 / np.cos(np.radians(45)), np.radians(45)
for band, f, bw in (("L", 1.3e9, 80e6), ("C", 5.4e9, 300e6), ("X", 9.65e9, 600e6)):
    lam = c0 / f
    for hv, ke_db in ((15.0, {"L": 0.15, "C": 0.5, "X": 0.8}[band]),):
        s = ke_db / (10 * np.log10(np.e))
        z = np.linspace(0, hv, 20001)
        w = np.exp(2 * s * z / np.cos(th))
        tau2 = np.exp(-2 * s * hv / np.cos(th))
        for b in ({"L": (0, 10, 20, 40), "C": (0, 2, 5, 10), "X": (0, 1, 3, 6)}[band]):
            kz = 4 * np.pi * b / (lam * R * np.sin(th))
            gv = np.trapezoid(np.exp(1j * kz * z) * w, z) / np.trapezoid(w, z)
            geo = 1 - f * b / (R * np.tan(th)) / bw
            hc = np.angle(gv) / kz if kz else float("nan")
            for mu in (0.0, 0.5):
                g = (gv + mu) / (1 + mu)
                print(f"{band} hv {hv:4.1f} ke {ke_db:4.2f} dB/m tau2 {10*np.log10(tau2):6.1f} dB  B {b:3d} m kz {kz:6.3f}  "
                      f"mu {mu:3.1f}: |g_vol| {abs(g):.3f}  x geo {geo:.3f} = {abs(g)*geo:.3f}  phase-centre {np.angle(g)/kz if kz else float('nan'):5.2f} m")
