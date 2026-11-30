"""Wall-clock of the project impulse_fft synthesizer: old defaults vs the M1/M2 defaults.

Old: taps 32, kaiser_beta 8, taylor_order 2.  New: the registry defaults (taps 12, beta 10, taylor_order 1).
Calls the project code directly (no replica). Contributions are timed separately (iter_blocks) and inside
synthesize (which consumes them lazily). Runs are interleaved; the median of REPS is reported.
Usage: python exp_new_defaults.py [REPS]
"""
from __future__ import annotations

import hashlib
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from radarsim.scenarios import geom0_config  # noqa: E402
from radarsim.signal.conformance import CPU, ConformanceScene, _compress, _err_db  # noqa: E402
from radarsim.signal.contributions import make_pulse_contributions  # noqa: E402
from radarsim.signal.echo import radar_params, receiver_filter_spec, waveform_from_config  # noqa: E402
from radarsim.signal.registry import resolve_raw_synthesizer  # noqa: E402
from radarsim.signal.request import SynthesisRequest  # noqa: E402
from radarsim.testing import run_chain  # noqa: E402
from radarsim.types import Scatterers, TimeAxis  # noqa: E402

REPS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
CONFIGS = {
    "old (taps32/b8/order2)": {"taps": 32, "kaiser_beta": 8.0, "taylor_order": 2},
    "new (defaults)": {},
}
REF = {"taps": 64, "kaiser_beta": 20.0, "taylor_order": 2}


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


def contributions(scene):
    vc, ta, wf, rf, rp = objs(scene)
    return make_pulse_contributions(scene.platform_state, scene.scatterers, rp, ta, vc["radar.pulse_width_s"], None)


def time_contrib(scene):
    src = contributions(scene)
    t0 = time.perf_counter()
    n = sum(pc.m for pc in src.iter_blocks())
    return time.perf_counter() - t0, n


def run(scene, params):
    vc, ta, wf, rf, rp = objs(scene)
    src = contributions(scene)
    synth, p = resolve_raw_synthesizer("impulse_fft", params, CPU)
    out = np.zeros((scene.platform_state.n_pulses, ta.n_fast), np.complex64)
    t0 = time.perf_counter()
    rep = synth.synthesize(SynthesisRequest(scene.platform_state, scene.scatterers, wf, ta, rp, rf, None, p, CPU, src),
                           out)
    return out, time.perf_counter() - t0, rep


def inband(a, b, scene):
    vc, ta, wf, *_ = objs(scene)
    return _err_db(_compress(a, wf, vc)[0], _compress(b, wf, vc)[0])


def env_header():
    sha = hashlib.sha256((ROOT / "src/radarsim/signal/synth_impulse_fft.py").read_bytes()).hexdigest()[:12]
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True,
                          text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "src"], capture_output=True,
                           text=True).stdout.strip() != ""
    print(f"# python {platform.python_version()}, numpy {np.__version__}, {platform.processor()}, "
          f"cpus {os.cpu_count()}, OMP/MKL threads {os.environ.get('OMP_NUM_THREADS', 'unset')}")
    print(f"# git HEAD {head}{' + uncommitted src changes' if dirty else ''}; synth_impulse_fft.py sha256 {sha}")
    print(f"# reps {REPS} (interleaved, median reported)")


def bench(label, scene):
    vc, ta, wf, *_ = objs(scene)
    print(f"\n=== {label}: N={scene.scatterers.n}, K={scene.platform_state.n_pulses}, n_fast={ta.n_fast} ===")
    tc, n_pairs = [], 0
    times = {k: [] for k in CONFIGS}
    outs, reps = {}, {}
    for _ in range(REPS):
        t, n_pairs = time_contrib(scene)
        tc.append(t)
        for k, prm in CONFIGS.items():
            o, t, r = run(scene, prm)
            times[k].append(t)
            outs[k], reps[k] = o, r
    ref, _, _ = run(scene, REF)
    c = statistics.median(tc)
    print(f"  pairs {n_pairs:.3e}; contributions alone (iter_blocks) median {c:.2f} s  runs {[round(x, 2) for x in tc]}")
    base = statistics.median(times[next(iter(CONFIGS))])
    for k in CONFIGS:
        m = statistics.median(times[k])
        kern = reps[k].metadata["kernel"] if hasattr(reps[k], "metadata") else None
        print(f"  {k:24s} synthesize (incl. contributions) median {m:6.2f} s  "
              f"[{', '.join(f'{x:.2f}' for x in times[k])}]  speedup {base / m:4.2f}x  "
              f"synth-only ~{m - c:5.2f} s  ns/pair {1e9 * m / n_pairs:6.0f}  "
              f"in-band vs ref {inband(outs[k], ref, scene):6.1f} dB")
        if kern:
            print(f"      kernel {kern}")
    m_old = statistics.median(times[next(iter(CONFIGS))]) - c
    m_new = statistics.median(times["new (defaults)"]) - c
    print(f"  synthesis-only speedup (median minus contributions) {m_old / m_new:4.2f}x")


if __name__ == "__main__":
    env_header()
    bench("medium (X, x +-150 m, y +-40 m)", make_scene(40000, 64, 150.0, 40.0))
    bench("wide azimuth (X, x +-1000 m, y +-40 m)", make_scene(20000, 256, 1000.0, 40.0, seed=11))
