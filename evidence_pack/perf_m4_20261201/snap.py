"""Snapshot contribution streams and impulse_fft/direct raw outputs; compare against a saved snapshot.

Usage: python snap.py capture|compare <file.npz> [--tau-tol]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(r"K:\01.workspace\AI_workspace\RADAR")
import os
sys.path.insert(0, os.environ.get("RADARSIM_SRC", str(ROOT / "src")))

from radarsim.constants import C0  # noqa: E402
from radarsim.scenarios import geom0_config  # noqa: E402
from radarsim.signal.conformance import CPU, ConformanceScene  # noqa: E402
from radarsim.signal.contributions import make_pulse_contributions  # noqa: E402
from radarsim.signal.echo import radar_params, receiver_filter_spec, waveform_from_config  # noqa: E402
from radarsim.signal.geometry import two_way_delay  # noqa: E402
from radarsim.signal.registry import resolve_raw_synthesizer  # noqa: E402
from radarsim.signal.request import SynthesisRequest  # noqa: E402
from radarsim.testing import run_chain  # noqa: E402
from radarsim.types import Scatterers, TimeAxis  # noqa: E402


def make_scene(N, K, x_half, y_half, seed=7, band="X"):
    corners = [{"id": f"c{i}", "kind": "point", "position_m": [sx * x_half, sy * y_half, 0.0], "sigma_m2": 1.0}
               for i, (sx, sy) in enumerate([(-1, -1), (-1, 1), (1, -1), (1, 1)])]
    cfg = geom0_config(band, targets=corners, grid_cells=(20, 20), extra={"platform": {"n_pulses": K}})
    ch = run_chain(cfg, "scene")
    rng = np.random.default_rng(seed)
    pos = np.column_stack([rng.uniform(-x_half, x_half, N), rng.uniform(-y_half, y_half, N), np.zeros(N)])
    sc = Scatterers(pos, rng.exponential(1.0, N), rng.uniform(0, 2 * np.pi, N), np.full(N, -1, np.int32))
    return ConformanceScene(ch["vc"], ch["ps"], sc, band)


def objs(scene):
    vc = scene.validated_config
    d = vc.derived
    ta = TimeAxis(d.t_win_s, vc["radar.f_s_hz"], d.n_fast)
    return vc, ta, waveform_from_config(vc), receiver_filter_spec(vc), radar_params(vc)


def old_two_way_delay(p, vel, x):
    """Verbatim copy of the fixed-point iteration (commit 9ca5c03) for |dtau| comparison."""
    d_tx = p[:, None, :] - x[None, :, :]
    r_tx = np.sqrt(np.einsum("kni,kni->kn", d_tx, d_tx))
    tau = (r_tx + r_tx) / C0
    for _ in range(8):
        d_rx = d_tx + vel[:, None, :] * tau[..., None]
        r_rx = np.sqrt(np.einsum("kni,kni->kn", d_rx, d_rx))
        new = (r_tx + r_rx) / C0
        diff = np.max(np.abs(new - tau))
        tau = new
        if diff <= 1e-15:
            break
    d_rx = d_tx + vel[:, None, :] * tau[..., None]
    r_rx = np.sqrt(np.einsum("kni,kni->kn", d_rx, d_rx))
    rdot_tx = np.einsum("kni,ki->kn", d_tx, vel) / r_tx
    rdot_rx = np.einsum("kni,ki->kn", d_rx, vel) / r_rx
    return tau, (rdot_tx + rdot_rx) / (C0 - rdot_rx)


SCENES = {
    "medium": lambda: make_scene(40000, 64, 150.0, 40.0),
    "wide": lambda: make_scene(20000, 256, 1000.0, 40.0, seed=11),
    "small_chunked": lambda: make_scene(3000, 40, 150.0, 40.0, seed=3),
}


def collect():
    res = {}
    for name, mk in SCENES.items():
        sc = mk()
        vc, ta, wf, rf, rp = objs(sc)
        kw = dict(pulse_block=7, chunk=500) if name == "small_chunked" else {}
        src = make_pulse_contributions(sc.platform_state, sc.scatterers, rp, ta, vc["radar.pulse_width_s"], None, **kw)
        cols = {f: [] for f in ("pk", "sn", "a", "t0", "rt", "ph", "ks")}
        for pc in src.iter_blocks():
            cols["pk"].append(pc.pulse_index); cols["sn"].append(pc.scat_index)
            cols["a"].append(pc.amp_sqrt_w); cols["t0"].append(pc.tau0_s); cols["rt"].append(pc.tau_rate)
            cols["ph"].append(pc.phase0_rad); cols["ks"].append(np.array([pc.k.start, pc.k.stop, pc.m]))
        for f, v in cols.items():
            res[f"{name}/{f}"] = np.concatenate(v)
        res[f"{name}/n_out"] = np.array([src.n_outside_window, src.n_gated_pairs])
        methods = [("impulse_fft", {})] + ([("direct", {})] if name == "small_chunked" else [])
        for m, prm in methods:
            synth, p = resolve_raw_synthesizer(m, prm, CPU)
            out = np.zeros((sc.platform_state.n_pulses, ta.n_fast), np.complex64)
            src2 = make_pulse_contributions(sc.platform_state, sc.scatterers, rp, ta, vc["radar.pulse_width_s"], None, **kw)
            synth.synthesize(SynthesisRequest(sc.platform_state, sc.scatterers, wf, ta, rp, rf, None, p, CPU, src2), out)
            res[f"{name}/raw_{m}"] = out
        # delay-only comparison against the verbatim old iteration, over all pairs of the scene
        ps = sc.platform_state
        x = sc.scatterers.pos_m
        dt, dr, tmax = 0.0, 0.0, 0.0
        for k0 in range(0, ps.n_pulses, 16):
            s = slice(k0, k0 + 16)
            t_old, r_old = old_two_way_delay(ps.pos_m[s], ps.vel_mps[s], x)
            t_new, r_new = two_way_delay(ps.pos_m[s], ps.vel_mps[s], x, "exact")
            dt = max(dt, float(np.max(np.abs(t_new - t_old))))
            dr = max(dr, float(np.max(np.abs(r_new - r_old))))
            tmax = max(tmax, float(np.max(t_old)))
        res[f"{name}/dtau"] = np.array([dt, dr, tmax])
    return res


if __name__ == "__main__":
    mode, path = sys.argv[1], sys.argv[2]
    cur = collect()
    if mode == "capture":
        np.savez(path, **cur)
        print("captured", len(cur), "arrays")
    else:
        old = np.load(path)
        for key in cur:
            if key.endswith("/dtau"):
                dt, dr, tmax = cur[key]
                print(f"{key}: max|dtau| {dt:.3e} s (tau up to {tmax:.3e} s, rel {dt / tmax:.2e}); max|drate| {dr:.3e}")
                continue
            a, b = cur[key], old[key]
            if a.shape != b.shape:
                print(f"{key}: SHAPE {a.shape} vs {b.shape}")
                continue
            same = a.tobytes() == b.tobytes()
            if same:
                print(f"{key}: bit-identical")
            else:
                d = np.max(np.abs(a.astype(np.complex128) - b.astype(np.complex128)))
                ref = np.max(np.abs(b.astype(np.complex128)))
                err_db = 20 * np.log10(np.linalg.norm((a - b).ravel()) / np.linalg.norm(b.ravel())) if ref else 0
                print(f"{key}: DIFFERS max|d| {d:.3e} (max|ref| {ref:.3e}), rel-L2 {err_db:.1f} dB")
