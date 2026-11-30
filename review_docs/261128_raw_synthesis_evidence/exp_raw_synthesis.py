"""Raw echo synthesis: direct time-domain vs frequency-domain (exact sum / NUFFT).

One pulse, N point scatterers with random complex amplitude and random delay.
  A. direct   : raw[n] = sum_i a_i * s(t_n - tau_i) * exp(-j2*pi*fc*tau_i)   (analytic chirp, cost N*N_rep)
  B. freq-ex  : RAW[k] = S[k] * sum_i a_i exp(-j2*pi*fc*tau_i) exp(-j2*pi*f_k*tau_i)  (exact sum, cost N*N_fft)
  C. freq-nufft: same as B but the sum is a type-1 NUFFT (Gaussian gridding, Greengard & Lee 2004)

Reports
  1. NUFFT accuracy vs exact sum (C vs B)
  2. raw-domain difference A vs B (aliasing of out-of-band chirp energy, i.e. modelling difference)
  3. in-band difference after matched filter (what the image sees)
  4. wall-clock time (numpy, single process)
  5. two-way sinc^2 antenna pattern tail energy beyond an illumination gate

Usage: python exp_raw_synthesis.py [N_scatterers=4000] [msp=12]
"""
import sys
import time

import numpy as np

C0 = 299_792_458.0
B, FS, TP, FC = 600e6, 720e6, 10e-6, 9.65e9
KAPPA = B / TP
N = int(sys.argv[1]) if len(sys.argv) > 1 else 4000
MSP = int(sys.argv[2]) if len(sys.argv) > 2 else 12
SWATH_T = 2e-6

rng = np.random.default_rng(0)
n_rep = int(np.ceil(TP * FS))
n_fast = int(np.ceil((SWATH_T + TP) * FS)) + 64
t = np.arange(n_fast) / FS
tau = rng.uniform(16 / FS, SWATH_T, N)
amp = (rng.normal(size=N) + 1j * rng.normal(size=N)) / np.sqrt(2)
w = amp * np.exp(-2j * np.pi * FC * tau)          # carrier phase folded into weight


def chirp(x):
    inside = (x >= 0) & (x < TP)
    return np.where(inside, np.exp(1j * np.pi * KAPPA * (x - TP / 2) ** 2), 0)


# ---- A. direct time domain ------------------------------------------------
t0 = time.perf_counter()
raw_a = np.zeros(n_fast, complex)
for s in range(0, N, 64):
    sl = slice(s, s + 64)
    raw_a += (w[sl, None] * chirp(t[None, :] - tau[sl, None])).sum(0)
t_a = time.perf_counter() - t0

# ---- common frequency grid -------------------------------------------------
n_fft = 1 << int(np.ceil(np.log2(n_fast + n_rep)))
k = np.fft.fftfreq(n_fft, 1 / n_fft)               # integer frequency index
f = k * FS / n_fft
S = np.fft.fft(chirp(np.arange(n_rep) / FS), n_fft)

# ---- B. exact frequency-domain sum ---------------------------------------
t0 = time.perf_counter()
G_ex = np.zeros(n_fft, complex)
for s in range(0, N, 256):
    sl = slice(s, s + 256)
    G_ex += (w[sl, None] * np.exp(-2j * np.pi * f[None, :] * tau[sl, None])).sum(0)
raw_b = np.fft.ifft(S * G_ex)[:n_fast]
t_b = time.perf_counter() - t0


# ---- C. type-1 NUFFT by Gaussian gridding --------------------------------
def nufft1(x, c, m, msp=12, r=2):
    """F[k] = sum_j c_j exp(-1j*k*x_j), k in fftfreq order, x in [0, 2pi)."""
    mr = r * m
    tau_g = np.pi * msp / (m * m * r * (r - 0.5))
    h = 2 * np.pi / mr
    m0 = np.floor(x / h).astype(np.int64)
    grid = np.zeros(mr, complex)
    for l in range(-msp + 1, msp + 1):
        idx = m0 + l
        d = x - idx * h
        np.add.at(grid, idx % mr, c * np.exp(-d * d / (4 * tau_g)))
    # sum_m grid[m] exp(-j k m h) = FFT at index k (mod mr)
    Fg = np.fft.fft(grid) / mr
    kk = np.fft.fftfreq(m, 1 / m).astype(np.int64)
    return Fg[kk % mr] * np.sqrt(np.pi / tau_g) * np.exp(kk.astype(float) ** 2 * tau_g)


t0 = time.perf_counter()
x = np.mod(2 * np.pi * FS * tau / n_fft, 2 * np.pi)
G_nu = nufft1(x, w, n_fft, msp=MSP)
raw_c = np.fft.ifft(S * G_nu)[:n_fast]
t_c = time.perf_counter() - t0


def err_db(a, ref):
    return 10 * np.log10(np.sum(np.abs(a - ref) ** 2) / np.sum(np.abs(ref) ** 2))


def compress(raw):
    rc = np.fft.ifft(np.fft.fft(raw, n_fft) * np.conj(S))
    return rc[: n_fast - n_rep]                     # fully-overlapped (valid) lags


# in-band: restrict to |f| <= B/2 as the matched filter + band window does
band = np.abs(f) <= B / 2


def inband(raw):
    R = np.fft.fft(raw, n_fft) * np.conj(S)
    R[~band] = 0
    return np.fft.ifft(R)[: n_fast - n_rep]


# ---- antenna gate tail energy (two-way sinc^4 in u = L_a sin(phi)/lambda) --
u = np.linspace(1e-9, 400, 4_000_001)
p2 = np.sinc(u) ** 4
tot = np.trapezoid(p2, u)
gates = {}
for gdb in (-40, -60, -80):
    env = (1 / (np.pi * u)) ** 4
    u0 = (10 ** (gdb / 10)) ** (-0.25) / np.pi      # envelope crosses the gate
    gates[gdb] = (u0, np.trapezoid(p2[u > u0], u[u > u0]) / tot)

# ---- 6. band-limited receiver truth ----------------------------------------
# Physical receivers low-pass the echo (anti-alias filter) before the ADC.
# Emulate it: evaluate the analytic echo at 4*fs, apply an ideal |f| < fs/2
# filter, decimate by 4.  Do the same to the replica used by method B.
OS = int(sys.argv[3]) if len(sys.argv) > 3 else 4
t4 = np.arange(OS * n_fast) / (OS * FS)
raw_a4 = np.zeros(OS * n_fast, complex)
for s in range(0, N, 32):
    sl = slice(s, s + 32)
    raw_a4 += (w[sl, None] * chirp(t4[None, :] - tau[sl, None])).sum(0)


def bandlimit_decimate(x4, n_out):
    m4 = OS * n_fft * 2
    X = np.fft.fft(x4, m4)
    ff = np.fft.fftfreq(m4, 1 / (OS * FS))
    X[np.abs(ff) >= FS / 2] = 0
    return np.fft.ifft(X)[::OS][:n_out]


raw_a_bl = bandlimit_decimate(raw_a4, n_fast)
# the ideal filter rings before t=0: generate the replica delayed by npad samples,
# filter, then rotate back so the pre-cursor wraps to the end (circular model of method B)
npad = n_fft // 4
s_bl = bandlimit_decimate(chirp(np.arange(OS * n_fft) / (OS * FS) - npad / FS), n_fft)
s_bl_full = np.roll(s_bl, -npad)
raw_b_bl = np.fft.ifft(np.fft.fft(s_bl_full) * G_nu)[:n_fast]

print(f"N={N}, B={B/1e6:.0f} MHz, fs={FS/1e6:.0f} MHz, tp={TP*1e6:.0f} us, "
      f"N_rep={n_rep}, n_fast={n_fast}, n_fft={n_fft}, NUFFT msp={MSP}")
print(f"[1] NUFFT vs exact freq sum        : {err_db(G_nu, G_ex):8.1f} dB")
print(f"[2] raw, direct vs freq (exact)    : {err_db(raw_b, raw_a):8.1f} dB")
print(f"    raw, direct vs freq (NUFFT)    : {err_db(raw_c, raw_a):8.1f} dB")
print(f"[3] matched-filter output, A vs B  : {err_db(compress(raw_b), compress(raw_a)):8.1f} dB")
print(f"    in-band (|f|<=B/2), A vs B     : {err_db(inband(raw_b), inband(raw_a)):8.1f} dB")
print(f"    in-band (|f|<=B/2), A vs C     : {err_db(inband(raw_c), inband(raw_a)):8.1f} dB")
print(f"[4] time  direct {t_a:7.2f} s | freq-exact {t_b:7.2f} s | freq-NUFFT {t_c:7.3f} s"
      f"  -> speedup direct/NUFFT = {t_a / t_c:,.0f}x")
print(f"[6] band-limited receiver truth vs freq-NUFFT, raw    : {err_db(raw_b_bl, raw_a_bl):8.1f} dB")
print(f"    band-limited receiver truth vs freq-NUFFT, in-band: {err_db(inband(raw_b_bl), inband(raw_a_bl)):8.1f} dB")
for gdb, (u0, frac) in gates.items():
    print(f"[5] gate {gdb:4d} dB two-way: |u| > {u0:6.2f} (beamwidth units lambda/L_a) "
          f"tail energy = {10*np.log10(frac):6.1f} dB of total")
