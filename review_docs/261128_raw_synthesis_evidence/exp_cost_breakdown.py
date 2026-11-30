"""Per-pair cost breakdown of the project's impulse_fft raw synthesis (src/radarsim), error-budget
ablations, and an fp32 differential-range check.

Parts
  A  stage timing on a medium scene: contributions (geometry, delay, gain, ...) and synthesis
     (weights, Doppler bins, kernel evaluation, accumulation, grid FFT, moments, IFFT).
     The synthesis replica is checked bit-identical against ImpulseFftSynthesizer.synthesize.
  B  kernel taps / Kaiser beta vs accuracy against the band-limited direct reference (os_factor 16)
     on the REQ-003 X-band conformance scene, plus spreading time on the medium scene.
  B2 amplitude-tiered kernels on a wide scene (far side-lobe pairs get a short kernel).
  C  fp32 range/phase with a tile-local fp64 reference (worst case R = 50 km, X band).
  D  pairs per scatterer vs illumination gate (gate off -> every recorded pulse).
  E  tabulated kernel (no i0 per tap) and the combination taps 12 + table + amplitude tier.

Usage: python exp_cost_breakdown.py [A] [B] [B2] [C] [D] [E]      (default: all)
"""
from __future__ import annotations

import math
import sys
import time
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from radarsim.constants import C0  # noqa: E402
from radarsim.scenarios import geom0_config  # noqa: E402
from radarsim.signal import geometry as G  # noqa: E402
from radarsim.signal import synth_impulse_fft as SI  # noqa: E402
from radarsim.signal.conformance import CPU, ConformanceScene, _compress, _err_db, _synth, default_scene_set  # noqa: E402
from radarsim.signal.contributions import MAX_PAIRS_PER_BLOCK, make_pulse_contributions, split_by_pulse  # noqa: E402
from radarsim.signal.echo import radar_params, receiver_filter_spec, waveform_from_config  # noqa: E402
from radarsim.signal.frame import synthesis_frame  # noqa: E402
from radarsim.signal.registry import resolve_raw_synthesizer  # noqa: E402
from radarsim.signal.request import SynthesisRequest  # noqa: E402
from radarsim.signal.waveform import receiver_response  # noqa: E402
from radarsim.testing import run_chain  # noqa: E402
from radarsim.types import Scatterers, TimeAxis  # noqa: E402

PARTS = set(sys.argv[1:]) or {"A", "B", "B2", "C", "D", "E"}
REF_TAPS, REF_BETA = 64, 20.0       # B2 reference kernel (checked against direct in part B)


class Timer:
    def __init__(self):
        self.t: dict[str, float] = {}

    @contextmanager
    def __call__(self, key):
        t0 = time.perf_counter()
        yield
        self.t[key] = self.t.get(key, 0.0) + time.perf_counter() - t0

    def report(self, title, pairs):
        tot = sum(self.t.values())
        print(f"  {title}: total {tot:7.2f} s, {tot / pairs * 1e9:8.1f} ns/pair")
        for k, v in sorted(self.t.items(), key=lambda kv: -kv[1]):
            print(f"    {k:16s} {v:7.2f} s  {100 * v / tot:5.1f} %  {v / pairs * 1e9:8.1f} ns/pair")
        return tot


def make_scene(N, K, x_half, y_half, seed=7, band="X"):
    corners = [{"id": f"c{i}", "kind": "point", "position_m": [sx * x_half, sy * y_half, 0.0], "sigma_m2": 1.0}
               for i, (sx, sy) in enumerate([(-1, -1), (-1, 1), (1, -1), (1, 1)])]
    cfg = geom0_config(band, targets=corners, grid_cells=(20, 20), extra={"platform": {"n_pulses": K}})
    ch = run_chain(cfg, "scene")
    rng = np.random.default_rng(seed)
    pos = np.column_stack([rng.uniform(-x_half, x_half, N), rng.uniform(-y_half, y_half, N), np.zeros(N)])
    sc = Scatterers(pos, rng.exponential(1.0, N), rng.uniform(0, 2 * np.pi, N), np.full(N, -1, np.int32))
    return ConformanceScene(ch["vc"], ch["ps"], sc, band)


def scene_objs(scene):
    vc = scene.validated_config
    d = vc.derived
    ta = TimeAxis(d.t_win_s, vc["radar.f_s_hz"], d.n_fast)
    return vc, ta, waveform_from_config(vc), receiver_filter_spec(vc), radar_params(vc)


# ------------------------------------------------------------ contributions with timers
def timed_contributions(scene, tm):
    vc, ta, wf, rf, rp = scene_objs(scene)
    src = make_pulse_contributions(scene.platform_state, scene.scatterers, rp, ta, vc["radar.pulse_width_s"], None)
    ps, sc = scene.platform_state, scene.scatterers
    lam = C0 / rp.f_c_hz
    K, N = ps.n_pulses, sc.n
    pb, ch = src.pulse_block, src.chunk
    t_end = ta.t_win_s + ta.n_fast / ta.f_s_hz
    half = src.pulse_width_s / 2.0
    n_pairs_total = n_pairs_kept = 0
    for k0 in range(0, K, pb):
        ks = slice(k0, min(K, k0 + pb))
        nk = ks.stop - ks.start
        eff = max(1, min(ch, MAX_PAIRS_PER_BLOCK // max(nk, 1) // 8))
        parts = []
        for lo in range(0, N, eff):
            hi = min(N, lo + eff)
            pos, vel, x = ps.pos_m[ks], ps.vel_mps[ks], sc.pos_m[lo:hi]
            with tm("frame"):
                frame = G.antenna_frame(vel, rp.look_side, rp.look_angle_rad)
            with tm("geometry(R,los)"):
                R, los, dc, fwd = G.pulse_scatterer_geometry(pos, frame, x)
            with tm("exact_delay"):
                tau0, rate = G.two_way_delay(pos, vel, x, "exact")
            with tm("antenna_gain"):
                Gn, g0 = G.antenna_gain(dc, fwd, rp.L_a_m, rp.H_a_m, lam)
                keep, _ = G.illumination_gate(Gn, g0, None)
            with tm("aspect_sigma"):
                sig = G.aspect_sigma(sc.sigma_m2[lo:hi], sc.pattern_id[lo:hi], sc.patterns, los)
            with tm("radar_eq_amp"):
                amp = G.radar_equation_amplitude(rp.Pt_w, rp.loss_db, lam, Gn, sig, R)
            with tm("window_select"):
                inside = (tau0 + half >= ta.t_win_s) & (tau0 - half <= t_end)
                sel = keep & inside & (amp > 0.0)
                kk, nn = np.nonzero(sel)
                parts.append((kk + k0, nn + lo, amp[kk, nn], tau0[kk, nn], rate[kk, nn]))
            n_pairs_total += sel.size
            n_pairs_kept += kk.size
        with tm("block_sort"):
            pk = np.concatenate([p[0] for p in parts]).astype(np.int64)
            sn = np.concatenate([p[1] for p in parts]).astype(np.int64)
            order = np.lexsort((sn, pk))
            _ = [np.concatenate([p[i] for p in parts])[order] for i in (2, 3, 4)]
    return n_pairs_total, n_pairs_kept


# ------------------------------------------------------------ synthesis replica with timers
# Kernel evaluation mode of the replica:
#   False -> Kaiser-sinc with i0 per tap (the impulse_fft code before 2026-11-28 23:14)
#   True  -> the project's tabulated kernel radarsim.kernels.kernel_weights (current code, if present)
try:
    from radarsim.kernels import kernel_weights as _project_kernel_weights
except ImportError:  # older tree
    _project_kernel_weights = None
TABLE_KERNEL = _project_kernel_weights is not None


def spread_timed(pos, weights, M, taps, beta, tm):
    with tm("kernel_eval"):
        if TABLE_KERNEL:
            idx, ker = _project_kernel_weights(pos, taps, beta)
        else:
            base = np.floor(pos).astype(np.int64) - taps // 2 + 1
            idx = base[:, None] + np.arange(taps)[None, :]
            ker = SI.kaiser_sinc(idx - pos[:, None], taps, beta)
        ok = (idx >= 0) & (idx < M)
        ii = np.where(ok, idx, 0).ravel()
        kr = np.where(ok, ker, 0.0)
    out = []
    with tm("accumulate"):
        for w in weights:
            v = (kr * w[:, None]).ravel()
            out.append(np.bincount(ii, weights=v.real, minlength=M) + 1j * np.bincount(ii, weights=v.imag, minlength=M))
    return out


def synth_replica(scene, pcs, taps=32, beta=8.0, os_=2, maxph=0.01, tier=None, tm=None):
    """Same arithmetic as ImpulseFftSynthesizer.synthesize (engine builtin).
    tier = (rel_amp_threshold, taps_lo, beta_lo): pairs whose amplitude relative to the pulse maximum is
    below the threshold are spread with the (taps_lo, beta_lo) kernel."""
    tm = tm if tm is not None else Timer()
    vc, ta, wf, rf, rp = scene_objs(scene)
    K = scene.platform_state.n_pulses
    out = np.zeros((K, ta.n_fast), np.complex64)
    fr = synthesis_frame(ta.t_win_s, ta.f_s_hz, ta.n_fast, wf.n_rep)
    n2 = fr.n2
    M = os_ * n2
    F = os_ * ta.f_s_hz
    f = np.fft.fftfreq(n2, 1.0 / ta.f_s_hz)
    H = receiver_response(f, ta.f_s_hz, rf)
    band = H > 0
    kq = np.round(f * n2 / ta.f_s_hz).astype(np.int64) % M
    kern = [(taps, beta)] + ([(tier[1], tier[2])] if tier else [])
    Kft = {kb: SI._kernel_ft_on_grid(n2, os_, kb[0], kb[1], ta.f_s_hz) for kb in kern}
    f_c = rp.f_c_hz
    bin_w = 2.0 * maxph / (math.pi * wf.pulse_width_s)
    mom_cache = {}
    nbins = 0
    n_lo = n_all = 0
    for pc in pcs:
        for k, sl in split_by_pulse(pc):
            X = np.zeros(n2, np.complex128)
            m = sl.stop - sl.start
            if m:
                with tm("weights"):
                    a = pc.amp_sqrt_w[sl]
                    t0 = pc.tau0_s[sl]
                    w = a * np.exp(1j * (pc.phase0_rad[sl] - 2.0 * np.pi * f_c * t0))
                with tm("doppler_bins"):
                    fd = -f_c * pc.tau_rate[sl]
                    b = np.round(fd / bin_w).astype(np.int64)
                    ub = np.unique(b)
                    pos = (t0 - fr.t_g_s) * F
                    rel = a / a.max()
                nbins = max(nbins, ub.size)
                for bb in ub:
                    with tm("doppler_bins"):
                        sel = np.nonzero(b == bb)[0]
                        fb = bb * bin_w
                        delta = fd[sel] - fb
                        rate = pc.tau_rate[sl][sel]
                        order = SI.TAYLOR_ORDER if (np.any(delta != 0.0) or np.any(rate != 0.0)) else 0
                    with tm("taylor_weights"):
                        wsets = [w[sel] * (2j * np.pi * delta) ** mm / math.factorial(mm) for mm in range(order + 1)]
                        if order >= 2:
                            wsets[2] = wsets[2] - 2j * np.pi * wf.chirp_rate_hz_per_s * rate * w[sel]
                    if tier:
                        lo_mask = rel[sel] < tier[0]
                        groups = [(np.nonzero(~lo_mask)[0], kern[0]), (np.nonzero(lo_mask)[0], kern[1])]
                        n_lo += int(lo_mask.sum())
                    else:
                        groups = [(None, kern[0])]
                    n_all += sel.size
                    Z = None
                    for gi, (tp_, bt) in groups:
                        if gi is not None and gi.size == 0:
                            continue
                        p_ = pos[sel] if gi is None else pos[sel][gi]
                        ws = wsets if gi is None else [x[gi] for x in wsets]
                        grids = spread_timed(p_, ws, M, tp_, bt, tm)
                        with tm("fft_grid"):
                            zz = [np.fft.fft(g)[kq] / Kft[(tp_, bt)] for g in grids]
                        Z = zz if Z is None else [z1 + z2 for z1, z2 in zip(Z, zz)]
                    with tm("moments"):
                        if bb not in mom_cache:
                            mom_cache[bb] = wf.moment_spectra(f[band] - fb, SI.TAYLOR_ORDER)
                        mom = mom_cache[bb]
                        for mm, z in enumerate(Z):
                            X[band] += mom[mm] * z[band]
            with tm("ifft_out"):
                X *= H
                x = ta.f_s_hz * np.fft.ifft(X)
                out[k] = x[fr.pad:fr.pad + ta.n_fast].astype(np.complex64)
    return out, {"doppler_bins": nbins, "frac_lo": n_lo / max(n_all, 1), "n2": n2, "M": M}


def project_synth(scene, params):
    vc, ta, wf, rf, rp = scene_objs(scene)
    src = make_pulse_contributions(scene.platform_state, scene.scatterers, rp, ta, vc["radar.pulse_width_s"], None)
    synth, p = resolve_raw_synthesizer("impulse_fft", params, CPU)
    out = np.zeros((scene.platform_state.n_pulses, ta.n_fast), np.complex64)
    t0 = time.perf_counter()
    synth.synthesize(SynthesisRequest(scene.platform_state, scene.scatterers, wf, ta, rp, rf, None, p, CPU, src), out)
    return out, time.perf_counter() - t0, src


def pcs_of(scene):
    vc, ta, wf, rf, rp = scene_objs(scene)
    src = make_pulse_contributions(scene.platform_state, scene.scatterers, rp, ta, vc["radar.pulse_width_s"], None)
    t0 = time.perf_counter()
    pcs = list(src.iter_blocks())
    return pcs, time.perf_counter() - t0, sum(pc.m for pc in pcs)


def inband_err(raw, ref, scene):
    vc, ta, wf, rf, rp = scene_objs(scene)
    ra, _, _ = _compress(raw, wf, vc)
    rr, _, _ = _compress(ref, wf, vc)
    return _err_db(ra, rr)


# ================================================================== A
if "A" in PARTS:
    print("=== A. stage timing, medium scene (X, GEOM0, N=40000, K=64, x +-150 m, y +-40 m) ===")
    scA = make_scene(40000, 64, 150.0, 40.0)
    vc, ta, wf, rf, rp = scene_objs(scA)
    print(f"  n_fast={ta.n_fast}, n_rep={wf.n_rep}, tp={vc['radar.pulse_width_s'] * 1e6:.0f} us, "
          f"f_s={ta.f_s_hz / 1e6:.0f} MHz, pulse_block={vc['processing.pulse_block']}")
    tmc = Timer()
    n_tot, n_keep = timed_contributions(scA, tmc)
    print(f"  pairs K*N = {n_tot:,}, kept (inside window, amp > 0) = {n_keep:,} ({100 * n_keep / n_tot:.1f} %)")
    tot_c = tmc.report("contributions (replica, gate off)", n_keep)
    pcs, t_iter, m = pcs_of(scA)
    print(f"  project iter_blocks(): {t_iter:.2f} s for {m:,} pairs ({t_iter / m * 1e9:.1f} ns/pair)")
    has_table = TABLE_KERNEL
    for mode in ([False, True] if has_table else [False]):
        TABLE_KERNEL = mode
        tms = Timer()
        rep, info = synth_replica(scA, pcs, tm=tms)
        lab = "tabulated kernel (current code)" if mode else "i0 kernel per tap (code before 23:14)"
        tot_s = tms.report(f"synthesis (replica, taps 32, beta 8, {lab})", m)
    print(f"  frame n2={info['n2']}, spreading grid M={info['M']}, doppler bins (max per pulse)={info['doppler_bins']}")
    ref, t_proj, _ = project_synth(scA, {})
    same = bool(np.array_equal(ref, rep))
    print(f"  project ImpulseFftSynthesizer.synthesize (incl. contributions): {t_proj:.2f} s; "
          f"last replica bit-identical to project: {same} (diff {_err_db(rep, ref.astype(np.complex128)):.1f} dB)")
    t_ks = time.perf_counter()
    xs = np.random.default_rng(0).uniform(-16, 16, (m // 8, 32))
    SI.kaiser_sinc(xs, 32, 8.0)
    t_ks = time.perf_counter() - t_ks
    t_sn = time.perf_counter()
    np.sinc(xs)
    t_sn = time.perf_counter() - t_sn
    print(f"  kaiser_sinc micro: {t_ks:.2f} s vs plain np.sinc {t_sn:.2f} s on {xs.size:,} taps "
          f"(window i0 share ~{100 * (1 - t_sn / t_ks):.0f} %)")
    print(f"  => total {tot_c + tot_s:.1f} s; contributions {100 * tot_c / (tot_c + tot_s):.0f} %, "
          f"synthesis {100 * tot_s / (tot_c + tot_s):.0f} %")

# ================================================================== B
if "B" in PARTS:
    print("\n=== B. kernel taps / beta vs accuracy (REQ-003 X conformance scene, 401 scatterers, 6 pulses) ===")
    scX = [s for s in default_scene_set() if s.band == "X"][0]
    refX, wfX, _ = _synth("direct", {"os_factor": 16}, scX)
    rows = []
    for taps in (8, 12, 16, 24, 32, 64):
        best = None
        for beta in (2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0, 17.0, 20.0, 24.0, 28.0, 34.0, 40.0):
            a, _, _ = _synth("impulse_fft", {"taps": taps, "kaiser_beta": beta}, scX)
            r_db = _err_db(a, refX)
            i_db = inband_err(a, refX, scX)
            if taps == 32 and beta == 8.0:
                print(f"  default taps 32 beta 8: raw {r_db:7.1f} dB, in-band {i_db:7.1f} dB")
            if best is None or i_db < best[2]:
                best = (beta, r_db, i_db)
        rows.append((taps, *best))
        print(f"  taps {taps:3d}: best beta {best[0]:5.1f} -> raw {best[1]:7.1f} dB, in-band {best[2]:7.1f} dB "
              f"(criteria raw <= -60, in-band <= -70)")
    print("  spreading time on medium scene (kernel_eval + accumulate), N=40000, K=64:")
    scA = scA if "A" in PARTS else make_scene(40000, 64, 150.0, 40.0)
    pcs, _, m = pcs_of(scA)
    for taps, beta, *_ in rows:
        tm = Timer()
        synth_replica(scA, pcs, taps=taps, beta=beta, tm=tm)
        sp = tm.t.get("kernel_eval", 0) + tm.t.get("accumulate", 0)
        print(f"    taps {taps:3d}: spreading {sp:6.2f} s ({sp / m * 1e9:6.1f} ns/pair), synthesis total "
              f"{sum(tm.t.values()):6.2f} s")

# ================================================================== B2
if "B2" in PARTS:
    print("\n=== B2. amplitude-tiered kernels, wide scene (X, N=20000, K=32, x +-1000 m = +-8 deg) ===")
    scW = make_scene(20000, 32, 1000.0, 30.0, seed=11)
    pcs, _, m = pcs_of(scW)
    refW, _ = synth_replica(scW, pcs, taps=REF_TAPS, beta=REF_BETA)
    base, _ = synth_replica(scW, pcs)
    tm0 = Timer()
    synth_replica(scW, pcs, tm=tm0)
    t0s = sum(tm0.t.values())
    print(f"  reference = taps {REF_TAPS} beta {REF_BETA}; default (32, 8) vs reference: raw {_err_db(base, refW):7.1f} dB, "
          f"in-band {inband_err(base, refW, scW):7.1f} dB, synthesis {t0s:.2f} s")
    for thr_db in (-20.0, -30.0, -40.0):
        for tl, bl in ((8, 6.0), (12, 10.0)):
            tm = Timer()
            out, info = synth_replica(scW, pcs, tier=(10 ** (thr_db / 20), tl, bl), tm=tm)
            ts = sum(tm.t.values())
            print(f"  tier: |a|/max < {thr_db:5.0f} dB -> taps {tl:2d}: pairs in low tier {100 * info['frac_lo']:5.1f} %, "
                  f"raw {_err_db(out, refW):7.1f} dB, in-band {inband_err(out, refW, scW):7.1f} dB, "
                  f"synthesis {ts:6.2f} s ({t0s / ts:4.2f}x)")

# ================================================================== C
if "C" in PARTS:
    print("\n=== C. fp32 range with tile-local fp64 reference (X 9.65 GHz, R0 = 50 km, scene +-2.5 km) ===")
    lam = C0 / 9.65e9
    rng = np.random.default_rng(3)
    h = 50e3 / math.sqrt(2)
    xs_ = np.column_stack([rng.uniform(-2500, 2500, 200000), rng.uniform(-2500, 2500, 200000), np.zeros(200000)])
    pulses = np.column_stack([np.linspace(-3000, 3000, 16), np.full(16, h), np.full(16, h)])
    f_s = 720e6

    def wrap(p):
        return (p + np.pi) % (2 * np.pi) - np.pi

    R64 = np.linalg.norm(pulses[:, None, :] - xs_[None, :, :], axis=2)
    ph64 = (4 * np.pi / lam) * R64
    d32 = (pulses[:, None, :] - xs_[None, :, :]).astype(np.float32)
    R32 = np.sqrt(np.einsum("kni,kni->kn", d32, d32))
    e_ph = np.abs(wrap((4 * np.pi / lam) * R32.astype(np.float64) - ph64)).max()
    e_ps = (np.abs(R32.astype(np.float64) - R64) * 2 / C0 * f_s).max()
    print(f"  naive fp32 |p-x|               : max phase err {e_ph:8.4f} rad, max delay err {e_ps:8.4f} samples")
    for tile in (5000.0, 1000.0, 200.0, 50.0):
        cx = (np.floor(xs_[:, :2] / tile) + 0.5) * tile
        x0 = np.column_stack([cx, np.zeros(len(cx))])
        d0 = pulses[:, None, :] - x0[None, :, :]                 # fp64 per (pulse, tile); here per pair for brevity
        Rref = np.linalg.norm(d0, axis=2)
        phref = np.mod((4 * np.pi / lam) * Rref, 2 * np.pi)      # fp64, reduced
        dl = (xs_ - x0).astype(np.float32)[None, :, :]
        d0f = d0.astype(np.float32)
        q = np.einsum("kni,kni->kn", dl, dl) - 2 * np.einsum("kni,kni->kn", d0f, dl)
        Rn = np.sqrt(np.einsum("kni,kni->kn", d0f - dl, d0f - dl))
        dR = q / (Rref.astype(np.float32) + Rn)                  # fp32
        ph = phref + (np.float32(4 * np.pi / lam) * dR).astype(np.float64)
        e_ph = np.abs(wrap(ph - ph64)).max()
        e_ps = (np.abs(Rref + dR.astype(np.float64) - R64) * 2 / C0 * f_s).max()
        print(f"  tile {tile:6.0f} m, fp32 dR          : max phase err {e_ph:8.4f} rad, max delay err {e_ps:8.5f} samples "
              f"(max |dR| {np.abs(dR).max():7.1f} m)")
    print("  limits: BP phase <= pi/8 = 0.393 rad; conformance peak phase <= 0.01 rad, time <= 0.01 sample")

# ================================================================== D
if "D" in PARTS:
    print("\n=== D. pulses per scatterer vs illumination gate (two-way sinc^4 in azimuth, X, L_a = 1 m) ===")
    lam = C0 / 9.65e9
    for R, v, prf in ((7071.0, 100.0, 300.0), (8000.0, 100.0, 250.0)):
        th3 = 0.886 * lam / 1.0
        n3 = 2 * R * math.tan(th3 / 2) / v * prf
        print(f"  R = {R:.0f} m, v = {v:.0f} m/s, PRF = {prf:.0f} Hz: 3 dB footprint -> {n3:7.0f} pulses")
        for gdb in (-40, -60, -80):
            u0 = (10 ** (gdb / 10)) ** (-0.25) / math.pi
            s = u0 * lam / 1.0
            phi = math.asin(min(s, 1.0))
            n = 2 * R * math.tan(phi) / v * prf
            print(f"    gate {gdb:4d} dB: |sin phi| <= {s:5.3f} (phi {math.degrees(phi):5.1f} deg) -> {n:9.0f} pulses "
                  f"({n / n3:6.1f}x the 3 dB count)")
        print("    gate off (default): every recorded pulse -> pairs = N x K")

# ================================================================== E
if "E" in PARTS:
    print("\n=== E. project tabulated kernel (radarsim.kernels, n_frac 1024) x taps x amplitude tier ===")
    if _project_kernel_weights is None:
        raise SystemExit("radarsim.kernels not present")
    scX = [s for s in default_scene_set() if s.band == "X"][0]
    refX, _, _ = _synth("direct", {"os_factor": 16}, scX)
    for taps, beta in ((32, 8.0), (12, 10.0), (8, 8.0)):
        a1, _, _ = _synth("impulse_fft", {"taps": taps, "kaiser_beta": beta}, scX)
        print(f"  conformance X, current project code, taps {taps:2d} beta {beta:4.1f}: "
              f"raw {_err_db(a1, refX):7.1f} dB, in-band {inband_err(a1, refX, scX):7.1f} dB")
    scA = make_scene(40000, 64, 150.0, 40.0)
    pcs, _, m = pcs_of(scA)
    base_t = None
    for taps, beta, tab in ((32, 8.0, False), (32, 8.0, True), (12, 10.0, False), (12, 10.0, True), (8, 8.0, True)):
        TABLE_KERNEL = tab
        tm = Timer()
        synth_replica(scA, pcs, taps=taps, beta=beta, tm=tm)
        ts = sum(tm.t.values())
        base_t = base_t or ts
        print(f"  medium scene taps {taps:2d} {'table' if tab else 'i0   '}: kernel_eval {tm.t['kernel_eval']:5.2f} s, "
              f"accumulate {tm.t['accumulate']:5.2f} s, synthesis {ts:5.2f} s ({base_t / ts:4.2f}x vs default)")
    scW = make_scene(20000, 32, 1000.0, 30.0, seed=11)
    pcs, _, m = pcs_of(scW)
    TABLE_KERNEL = False
    refW, _ = synth_replica(scW, pcs, taps=REF_TAPS, beta=REF_BETA)
    tm0 = Timer()
    synth_replica(scW, pcs, tm=tm0)
    t0s = sum(tm0.t.values())
    TABLE_KERNEL = True
    for cfg in ((12, 10.0, None), (12, 10.0, (10 ** (-30 / 20), 8, 8.0)), (12, 10.0, (10 ** (-20 / 20), 8, 8.0))):
        tm = Timer()
        out, info = synth_replica(scW, pcs, taps=cfg[0], beta=cfg[1], tier=cfg[2], tm=tm)
        ts = sum(tm.t.values())
        lab = "no tier" if cfg[2] is None else f"tier < {20 * math.log10(cfg[2][0]):.0f} dB -> taps 8"
        print(f"  wide scene taps 12 table, {lab:22s}: in-band {inband_err(out, refW, scW):7.1f} dB, "
              f"synthesis {ts:5.2f} s ({t0s / ts:4.2f}x vs default {t0s:.2f} s)")
    TABLE_KERNEL = False
