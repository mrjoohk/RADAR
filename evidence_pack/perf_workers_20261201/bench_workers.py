"""Wall-clock and peak memory of impulse_fft (and its contributions) versus the worker count.

Each (scene, workers) case runs in a fresh process so the peak working set belongs to that case alone.
Scenes are those of review_docs/261128_raw_synthesis_evidence/exp_new_defaults.py (medium, wide azimuth).
Usage: python bench_workers.py [REPS] [WORKERS...]      (driver)
       python bench_workers.py --case SCENE WORKERS REPS  (one case, prints one JSON line)
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def _peak_ws() -> int:
    import psutil
    return int(psutil.Process().memory_info().peak_wset)


def case(scene_name: str, workers: int, reps: int) -> dict:
    import numpy as np
    from radarsim.scenarios import geom0_config
    from radarsim.signal.conformance import CPU, ConformanceScene
    from radarsim.signal.contributions import make_pulse_contributions
    from radarsim.signal.echo import radar_params, receiver_filter_spec, waveform_from_config
    from radarsim.signal.registry import resolve_raw_synthesizer
    from radarsim.signal.request import SynthesisRequest
    from radarsim.testing import run_chain
    from radarsim.types import Scatterers, TimeAxis

    N, K, xh, yh, seed = {"medium": (40000, 64, 150.0, 40.0, 7), "wide": (20000, 256, 1000.0, 40.0, 11),
                         "large": (400000, 64, 150.0, 40.0, 5)}[scene_name]
    corners = [{"id": f"c{i}", "kind": "point", "position_m": [sx * xh, sy * yh, 0.0], "sigma_m2": 1.0}
               for i, (sx, sy) in enumerate([(-1, -1), (-1, 1), (1, -1), (1, 1)])]
    cfg = geom0_config("X", targets=corners, grid_cells=(20, 20), extra={"platform": {"n_pulses": K}})
    ch = run_chain(cfg, "scene")
    rng = np.random.default_rng(seed)
    pos = np.column_stack([rng.uniform(-xh, xh, N), rng.uniform(-yh, yh, N), np.zeros(N)])
    sc = Scatterers(pos, rng.exponential(1.0, N), rng.uniform(0, 2 * np.pi, N), np.full(N, -1, np.int32))
    scene = ConformanceScene(ch["vc"], ch["ps"], sc, "X")
    vc = scene.validated_config
    d = vc.derived
    ta = TimeAxis(d.t_win_s, vc["radar.f_s_hz"], d.n_fast)
    wf, rf, rp = waveform_from_config(vc), receiver_filter_spec(vc), radar_params(vc)
    synth, p = resolve_raw_synthesizer("impulse_fft", {}, CPU)

    def src():
        return make_pulse_contributions(scene.platform_state, sc, rp, ta, vc["radar.pulse_width_s"], None,
                                        workers=workers)

    base_ws = _peak_ws()
    t_contrib, t_total, n_pairs = [], [], 0
    out = None
    for _ in range(reps):
        s = src()
        t0 = time.perf_counter()
        n_pairs = sum(s.map_blocks(lambda pc: pc.m))
        t_contrib.append(time.perf_counter() - t0)
        out = np.zeros((K, ta.n_fast), np.complex64)
        t0 = time.perf_counter()
        synth.synthesize(SynthesisRequest(scene.platform_state, sc, wf, ta, rp, rf, None, p, CPU, src()), out)
        t_total.append(time.perf_counter() - t0)
    return {"scene": scene_name, "N": N, "K": K, "workers": workers, "pairs": n_pairs,
            "contrib_s": statistics.median(t_contrib), "total_s": statistics.median(t_total),
            "contrib_runs": [round(x, 3) for x in t_contrib], "total_runs": [round(x, 3) for x in t_total],
            "peak_ws_b": _peak_ws(), "ws_before_run_b": base_ws,
            "raw_sha256": hashlib.sha256(out.tobytes()).hexdigest()}


def main(argv):
    reps = int(argv[0]) if argv else 3
    workers = [int(w) for w in argv[1:]] or [1, 2, 4, 8]
    import numpy as np
    print(f"# python {platform.python_version()}, numpy {np.__version__}, {platform.processor()}, "
          f"logical cpus {os.cpu_count()}; 8-core reference approximated by workers=8 on this host")
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True,
                          text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "src"], capture_output=True,
                           text=True).stdout.strip() != ""
    print(f"# git HEAD {head}{' + uncommitted src changes' if dirty else ''}; reps {reps} (median); "
          f"fresh process per case")
    rows = []
    for scene in ("medium", "wide"):
        for w in workers:
            r = subprocess.run([sys.executable, __file__, "--case", scene, str(w), str(reps)], capture_output=True,
                               text=True)
            if r.returncode:
                print(r.stderr)
                raise SystemExit(1)
            rows.append(json.loads(r.stdout.strip().splitlines()[-1]))
    for scene in ("medium", "wide"):
        rs = [r for r in rows if r["scene"] == scene]
        b = rs[0]
        print(f"\n=== {scene}: N={b['N']}, K={b['K']}, pairs {b['pairs']:.3e} ===")
        print(f"{'workers':>7} {'contrib s':>9} {'total s':>8} {'speedup':>7} {'eff':>5} {'ns/pair':>7} "
              f"{'ms/pulse':>8} {'peak WS MB':>10}  raw sha256[:12]")
        for r in rs:
            sp = b["total_s"] / r["total_s"]
            print(f"{r['workers']:>7} {r['contrib_s']:>9.3f} {r['total_s']:>8.3f} {sp:>7.2f} "
                  f"{sp / r['workers']:>5.2f} {1e9 * r['total_s'] / r['pairs']:>7.0f} "
                  f"{1e3 * r['total_s'] / r['K']:>8.2f} {r['peak_ws_b'] / 2**20:>10.0f}  {r['raw_sha256'][:12]}")
        same = len({r["raw_sha256"] for r in rs}) == 1
        print(f"  raw bit-identical across worker counts: {same}")
    (Path(__file__).with_name("bench_workers.json")).write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--case"]:
        print(json.dumps(case(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))))
    else:
        main(sys.argv[1:])
