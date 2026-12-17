"""UF design check (2026-12-17): the volume-row model of UF-03-25/03-26/04-17 against the predictors of
UF-08-39/08-40. Monte Carlo over random dipoles and uniform heights in a flat layer; incoherent mean power per
unit horizontal area vs sigma0 = gamma0_v w cos(theta) (1 - tau^2); HV/VV and |gamma_hhvv|; closed-form RVoG
integral vs numerical quadrature."""
import numpy as np

rng = np.random.default_rng(1)
th = np.radians(45.0)
los = np.array([0.0, np.sin(th), np.cos(th)])            # scatterer -> radar (radar at +y, up)
k = -los
h = np.cross([0, 0, 1.0], k); h /= np.linalg.norm(h)
v = np.cross(h, k)
for hv, ke_db, g0_db in ((5.0, 0.5, -10.0), (15.0, 0.15, -10.0), (20.0, 0.8, -7.0)):
    kap = ke_db / (10 * np.log10(np.e))
    g0 = 10 ** (g0_db / 10)
    A, n = 1.0, 2_000_000
    z = hv * rng.random(n)
    cz = rng.uniform(-1, 1, n); ph = rng.uniform(0, 2 * np.pi, n); sz = np.sqrt(1 - cz ** 2)
    u = np.column_stack([sz * np.cos(ph), sz * np.sin(ph), cz])
    sig = 10 * kap * hv * g0 * A / n
    att = np.exp(-2 * kap * (hv - z) / np.cos(th))       # n.u = cos(theta) on flat ground
    mh, mv = u @ h, u @ v
    p = {"hh": mh * mh, "vv": mv * mv, "hv": mh * mv}
    tau2 = np.exp(-2 * kap * hv / np.cos(th))
    pred = g0 * np.cos(th) * (1 - tau2)
    s0 = {c: np.sum(sig * att * m ** 2) / A for c, m in p.items()}
    rho = np.sum(att * p["hh"] * p["vv"]) / np.sqrt(np.sum(att * p["hh"] ** 2) * np.sum(att * p["vv"] ** 2))
    print(f"h_v {hv:4.1f} m ke {ke_db} dB/m g0 {g0_db} dB: sigma0 vv {10*np.log10(s0['vv']):7.3f} hh {10*np.log10(s0['hh']):7.3f} "
          f"pred {10*np.log10(pred):7.3f} dB | hv/vv {10*np.log10(s0['hv']/s0['vv']):6.3f} dB (pred -4.771) | |rho_hhvv| {rho:.4f} (pred 0.3333)")


def rvog(hv, kap, thn, alpha, kz, mu):
    a = 2 * kap * np.cos(alpha) / np.cos(thn)
    if kz == 0:
        gv = 1.0 + 0j
    elif a == 0:
        gv = (np.exp(1j * kz * hv) - 1) / (1j * kz * hv)
    else:
        gv = a * (np.exp((a + 1j * kz) * hv) - 1) / ((a + 1j * kz) * (np.exp(a * hv) - 1))
    return (gv + mu) / (1 + mu)


for hv, ke_db, kz, mu in ((15.0, 0.15, 0.109, 0.0), (15.0, 0.15, 0.218, 0.0), (15.0, 0.15, 0.218, 0.5), (15.0, 0.0, 0.218, 0.0), (15.0, 0.15, 0.0, 0.0)):
    kap = ke_db / (10 * np.log10(np.e))
    zz = np.linspace(0, hv, 200001); w = np.exp(2 * kap * zz / np.cos(th))
    num = np.trapezoid(np.exp(1j * kz * zz) * w, zz) / np.trapezoid(w, zz) if kz else 1.0
    num = (num + mu) / (1 + mu)
    cf = rvog(hv, kap, th, 0.0, kz, mu)
    print(f"RVoG h_v {hv} ke {ke_db} kz {kz} mu {mu}: closed |g| {abs(cf):.6f} arg {np.angle(cf):.6f} | quad |g| {abs(num):.6f} arg {np.angle(num):.6f} | diff {abs(cf-num):.1e}")
