"""Quantify fidelity loss of the reference SAR chain vs an exact (analytic) chain.

Chain under test: generate_raw_echo (ideal sinc, hw=8, 2x range sampling)
                  -> backproject_full (linear interpolation).
Reference:        per-pixel analytic sum  sum_k sum_i a_i sinc(B(tau_px - tau_i)) e^{j4pi fc (R_px - R_i)/c}
"""
import sys, numpy as np
sys.path.insert(0, sys.argv[1])
from sar_imaging.data_contracts import Scatterers, RadarMeta, BPGrid
from sar_imaging.scene.platform import generate_stripmap_trajectory
from sar_imaging.uf.uf28_raw_echo import generate_raw_echo
from sar_imaging.uf.uf27_streaming_bp import backproject_full

C = 299792458.0
radar = RadarMeta(fc=9.65e9, bandwidth=300e6, prf=500.0, tp=10e-6)
plat = generate_stripmap_trajectory(altitude=5000, velocity=100, look_angle_deg=45,
                                    num_pulses=256, prf=500)

def exact_bp(scat_xyz, amp, grid_xyz, plat_pos):
    out = np.zeros(len(grid_xyz), complex)
    for p in plat_pos:
        Rp = np.linalg.norm(grid_xyz - p, axis=1)
        Rs = np.linalg.norm(scat_xyz - p, axis=1)
        d = (2 * (Rp[:, None] - Rs[None, :]) / C) * radar.bandwidth
        out += (np.sinc(d) * amp[None, :] *
                np.exp(1j * 4 * np.pi * radar.fc * (Rp[:, None] - Rs[None, :]) / C)).sum(1)
    return out

def cut_metrics(cut, dx):
    p = np.abs(cut) ** 2; p /= p.max(); i0 = int(np.argmax(p))
    # main lobe = between first nulls (first local minima)
    l = i0
    while l > 0 and p[l - 1] < p[l]: l -= 1
    r = i0
    while r < len(p) - 1 and p[r + 1] < p[r]: r += 1
    side = np.concatenate([p[:l], p[r + 1:]])
    pslr = 10 * np.log10(side.max()) if side.size else -np.inf
    islr = 10 * np.log10(side.sum() / p[l:r + 1].sum()) if side.size else -np.inf
    above = np.where(p >= 0.5)[0]
    irw = (above[-1] - above[0] + 1) * dx
    return pslr, islr, irw

ANCH = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
def run_point(dx_r, dy_a, half_r=6.0, half_a=10.0):
    xs = [0.] + ([-ANCH, ANCH] if ANCH else []); rc = [1.] + ([1e-9, 1e-9] if ANCH else [])
    s = Scatterers(sx=np.array(xs, np.float32), sy=np.zeros(len(xs), np.float32),
                   sz=np.zeros(len(xs), np.float32), s_rcs=np.array(rc, np.float32))
    raw, tau = generate_raw_echo(s, plat, radar, use_gpu=False)
    g = BPGrid(x_axis=np.arange(-half_r, half_r + 1e-9, dx_r),
               y_axis=np.arange(-half_a, half_a + 1e-9, dy_a))
    img = backproject_full(raw, tau, plat, radar, g, use_gpu=False)
    xyz = g.get_grid_xyz().astype(np.float64)
    ref = exact_bp(np.zeros((1, 3)), np.ones(1), xyz, plat.positions).reshape(g.Ny, g.Nx)
    return g, img, ref

print("== Point target, fine grid (0.05 m range x 0.1 m az) ==")
g, img, ref = run_point(0.05, 0.1)
iy, ix = np.unravel_index(np.argmax(np.abs(ref)), ref.shape)
for name, im in (("chain", img), ("exact", ref)):
    pr = cut_metrics(im[iy, :], 0.05); pa = cut_metrics(im[:, ix], 0.1)
    print(f"{name}: range PSLR={pr[0]:.2f} ISLR={pr[1]:.2f} IRW={pr[2]:.3f} m | "
          f"az PSLR={pa[0]:.2f} ISLR={pa[1]:.2f} IRW={pa[2]:.3f} m | peak={np.abs(im).max():.2f}")
err = img - ref
print(f"chain-vs-exact error energy: {10*np.log10(np.sum(np.abs(err)**2)/np.sum(np.abs(ref)**2)):.1f} dB")

print("== Same target on the 1 m grid used by exp01 ==")
g1, img1, ref1 = run_point(1.0, 1.0, half_r=20, half_a=20)
iy, ix = np.unravel_index(np.argmax(np.abs(img1)), img1.shape)
pr = cut_metrics(img1[iy, :], 1.0)
print(f"1 m grid: range PSLR={pr[0]:.2f} ISLR={pr[1]:.2f} IRW={pr[2]:.2f} m")

print("== Distributed clutter: 400 random scatterers, 0.25 m grid ==")
rng = np.random.default_rng(0)
n = 400
xyz = np.column_stack([rng.uniform(-8, 8, n), rng.uniform(-8, 8, n), np.zeros(n)])
a = rng.rayleigh(1.0, n) * np.exp(1j * rng.uniform(0, 2*np.pi, n))
if ANCH:
    xyz = np.vstack([xyz, [[-ANCH, 0, 0], [ANCH, 0, 0]]]); a = np.concatenate([a, [1e-9, 1e-9]]); n += 2
s = Scatterers(sx=xyz[:, 0].astype(np.float32), sy=xyz[:, 1].astype(np.float32),
               sz=xyz[:, 2].astype(np.float32), s_rcs=np.abs(a).astype(np.float32),
               s_phase=np.angle(a).astype(np.float32))
raw, tau = generate_raw_echo(s, plat, radar, use_gpu=False)
g = BPGrid(x_axis=np.arange(-6, 6, 0.25), y_axis=np.arange(-6, 6, 0.25))
img = backproject_full(raw, tau, plat, radar, g, use_gpu=False)
ref = exact_bp(xyz, np.abs(a) * np.exp(1j * np.angle(a).astype(np.float32)),
               g.get_grid_xyz().astype(np.float64), plat.positions).reshape(g.Ny, g.Nx)
err = img - ref
print(f"clutter chain-vs-exact error energy: {10*np.log10(np.sum(np.abs(err)**2)/np.sum(np.abs(ref)**2)):.1f} dB")
