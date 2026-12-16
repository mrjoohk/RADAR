"""Sidelobe-guard variant of the truth_consistency metric on saved smoke runs (uniform and Taylor windows)."""
import math, sys
from pathlib import Path
import numpy as np
from scipy.signal import fftconvolve
from scipy.signal.windows import taylor
from radarsim.evaluation.truth_eval import _erode
D = Path(sys.argv[1])

def irf1(u, kind):
    """Sidelobe envelope of the intensity IRF vs u = distance / rho0 (rho0 = first null of the uniform window), peak 1:
    the local maximum over u +- 0.5, so that grid points on exact nulls do not hide the sidelobes."""
    u = np.abs(np.asarray(u, np.float64))
    if kind == "uniform":
        return np.where(u < 1.0, np.sinc(u) ** 2, 1.0 / (np.pi * np.maximum(u, 1.0)) ** 2)
    N = 1024
    w = taylor(N, nbar=5, sll=35, norm=False)
    n = np.arange(N) - (N - 1) / 2
    fine = np.arange(0.0, float(u.max()) + 1.0, 0.025)
    a = np.abs(np.exp(2j * np.pi * np.outer(fine, n) / N) @ w) ** 2 / w.sum() ** 2
    env = np.array([a[max(0, i - 20):i + 21].max() if f >= 1.5 else a[i] for i, f in enumerate(fine)])
    return np.interp(u, fine, env)


def lin(b):
    return 10 ** (np.asarray(b, np.float64) / 10)

def masks(z, rg, ra, dx, dy):
    sh, lay, mat, bld = (z[k] for k in ("truth_shadow", "truth_layover", "truth_material", "truth_building"))
    rx, ry = max(1, math.ceil(2 * ra / dx)), max(1, math.ceil(2 * rg / dy))
    return _erode((sh == 1) & (lay == 0) & (bld == 0), ry, rx), _erode((mat == 1) & (sh == 0) & (lay == 0), ry, rx)

def leakage(I, kind, rg, ra, dx, dy):
    ny, nx = I.shape
    ux = np.arange(-nx + 1, nx) * dx / ra
    uy = np.arange(-ny + 1, ny) * dy / rg
    kx, ky = irf1(ux, kind), irf1(uy, kind)
    main_x, main_y = np.abs(ux) < (1.0 if kind == "uniform" else 1.5), np.abs(uy) < (1.0 if kind == "uniform" else 1.5)
    K = np.outer(ky, kx)
    K[np.ix_(main_y, main_x)] = 0.0
    norm = kx.sum() * ky.sum()                         # sum of the IRF over the grid: a point image sums to A * norm
    return fftconvolve(I, K, mode="same") / norm

def mdb(I, m):
    return 10 * math.log10(I[m].mean()) if m.any() else float("nan")

if __name__ == '__main__':
    for tag, kind in (("o1", "uniform"), ("o2", "uniform"), ("o1t", "taylor"), ("o2t", "taylor")):
        z = np.load(D / f"{tag}.npz")
        dx, dy = z["spacing"]; rg, ra = z["res"]
        I = lin(z["beta0_db"])
        s, g = masks(z, rg, ra, dx, dy)
        G = I[g].mean()
        L = leakage(I, kind, rg, ra, dx, dy)
        line = [f"{tag:4s} base depth {mdb(I, g) - mdb(I, s):6.1f} dB (n_s {s.sum()})  median depth "
                f"{10*math.log10(np.median(I[g]) / np.median(I[s])):6.1f}"]
        for T in (10, 13, 16):
            k = s & (L < G * 10 ** (-T / 10))
            line.append(f"guard T{T}: depth {mdb(I, g) - mdb(I, k):6.1f} n {k.sum():4d}")
        print("  ".join(line))
        print(f"      leakage in shadow: median {10*math.log10(np.median(L[s])/G):6.1f} dB re ground, max {10*math.log10(L[s].max()/G):6.1f}")

    # o2 - o1 coherent difference: higher-order part of the image in the shadow pixels
    for a, b, kind in (("o2", "o1", "uniform"), ("o2t", "o1t", "taylor")):
        za, zb = np.load(D / f"{a}.npz"), np.load(D / f"{b}.npz")
        dx, dy = za["spacing"]; rg, ra = za["res"]
        s, g = masks(za, rg, ra, dx, dy)
        Ia = lin(za["beta0_db"]); scale = Ia.sum() / (np.abs(za["slc"]) ** 2).sum()
        Id = np.abs(za["slc"].astype(np.complex128) - zb["slc"]) ** 2 * scale
        Ld = leakage(Id, kind, rg, ra, dx, dy)
        G = Ia[g].mean()
        print(f"{a}-{b}: higher-order power in shadow {mdb(Id, s) - 10*math.log10(G):6.1f} dB re ground, its predicted sidelobe"
              f" leakage {10*math.log10(Ld[s].mean()/G):6.1f} dB; in ground {mdb(Id, g) - 10*math.log10(G):6.1f} dB")
