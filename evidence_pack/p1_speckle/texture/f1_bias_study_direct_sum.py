"""Direct-sum ν̂ at patch centres (same geometry as the chain) with original vs fresh phases, new seeds."""
import sys
import numpy as np
from p1_support import rect
from radarsim.scenarios import geom0_config, resolution_units
from radarsim.testing import run_chain
from radarsim.evaluation.face_projection import ground_pixel_indices
def nh(a): return 1/(np.mean(a*a)/(2*np.mean(a)**2)-1)
def h(q): return 0.54*np.sinc(q) + 0.23*(np.sinc(q-1) + np.sinc(q+1))
_s, gr, az = resolution_units("X", 1.0); L = 4.5 * az
wx, wy = 70 * L, 72 * L
for seed in [int(s) for s in sys.argv[1:]]:
    tg = [rect("s", -wx/2, wx/2, -wy/2, wy/2, density=40, texture={"model": "gamma", "nu": 4.0, "patch_m": L})]
    cfg = geom0_config("X", targets=tg, aperture_fraction=1.0, grid_cells=((wy + 20) / gr, wx / az + 12), seed=seed)
    ch = run_chain(cfg, "scene"); sc = ch["sc"]; vc = ch["vc"]
    lam = vc.derived.wavelength_m; rs = vc.derived.slant_res_unit_m; ra = vc.derived.az_res_unit_m
    pos = np.asarray(ch["ps"].pos_m); pc = pos[len(pos)//2]
    P = np.asarray(sc.pos_m); o = np.argsort(P[:, 0]); P = P[o]; xs = P[:, 0]
    sig = np.sqrt(np.asarray(sc.sigma_m2))[o]; ph0 = np.asarray(sc.phase0_rad)[o]
    R0 = lambda Q: np.hypot(Q[..., 1] - pc[1], Q[..., 2] - pc[2])
    tr = sc.targets[0].texture; n_u, n_v = tr["n_patches"]
    iu, iv = np.meshgrid(np.arange(1, n_u-1), np.arange(1, n_v-1)); iu, iv = iu.ravel(), iv.ravel()
    cen = np.asarray(tr["origin_m"])[None] + ((iu+0.5)*L)[:, None]*np.asarray(tr["u"]) + ((iv+0.5)*L)[:, None]*np.asarray(tr["v"])
    g = cfg["grid"]; x = g["origin_m"][0] + np.arange(g["size"][0]) * g["spacing_m"][0]
    y = g["origin_m"][1] + np.arange(g["size"][1]) * g["spacing_m"][1]
    ry, rx, ok = ground_pixel_indices(cen, pos, x, y, 0.0)
    idx = []
    for k in range(iu.size):
        xp, yp = x[rx[k]], y[ry[k]]; pp = np.array([xp, yp, 0.0])
        a, b = np.searchsorted(xs, [xp - 5*ra, xp + 5*ra])
        dR = R0(P[a:b]) - R0(pp); m = np.abs(dR) < 5*rs
        idx.append((a + np.nonzero(m)[0], sig[a:b][m] * h((P[a:b][m, 0] - xp)/ra) * h(dR[m]/rs) * np.exp(-1j*4*np.pi*dR[m]/lam)))
    def nu_of(ph): 
        z = np.exp(1j*ph); return nh(np.array([abs(z[i] @ w)**2 for i, w in idx]))
    rng = np.random.default_rng(1000 + seed)
    orig = nu_of(ph0); fresh = [nu_of(rng.uniform(0, 2*np.pi, ph0.size)) for _ in range(4)]
    print(f"seed {seed}: orig {orig:.3f} fresh mean {np.mean(fresh):.3f} sd {np.std(fresh):.3f} rank {int(np.sum(np.array(fresh) < orig))}/4 fresh {[round(f,3) for f in fresh]}", flush=True)
