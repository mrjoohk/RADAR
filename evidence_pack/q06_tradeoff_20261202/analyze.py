"""Unit-cost models from sweep.jsonl and predicted full-chain time and memory for candidate scenes.

Work measures:  raw = N*K scatterer-pulse pairs;  BP = n_pix*K pixel-pulses.
Unit cost (s per pair, s per pixel-pulse) is not constant on the CPU: it rises with N (cache and memory
bandwidth; the 8 GB budget also lowers the worker count, see resolve_workers). The model therefore uses
the measured unit cost of the nearest measured work size and keeps the largest measured rate beyond it
(an optimistic bound when the trend keeps rising). A hold-out check predicts the largest case from the
others to show how far this extrapolation can be off.
CPU memory: the runtime's own estimate BASE + workers*(fixed + 800 B*N) is compared with the measured
peak working set.

Usage: python analyze.py [sweep.jsonl]
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))
from radarsim.scene import MAX_SUB_SCATTERERS  # noqa: E402
from radarsim.signal.contributions import BASE_RESERVE_BYTES, resolve_workers, worker_memory_bytes  # noqa: E402

BUDGET_GB = 8.0


def work(r, which):
    return r["N"] * r["K"] if which == "raw" else r["n_pix"] * r["K"]


def secs(r, which):
    return r["raw_s"] if which == "raw" else r["bp_s"]


def rate_fn(rows, which):
    """Unit cost (s/unit) vs work: log-linear interpolation of measured points, flat beyond the ends."""
    pts = sorted((work(r, which), secs(r, which) / work(r, which)) for r in rows)
    x = np.log([p[0] for p in pts])
    y = np.array([p[1] for p in pts])
    return lambda w: float(np.interp(math.log(w), x, y))


def cpu_mem_est(N):
    w, _ = resolve_workers(8, N, BUDGET_GB)
    return w, BASE_RESERVE_BYTES + w * worker_memory_bytes(N)


def geometry(band, side_m, ap, density):
    """N, K, n_fast, n_pix for the sweep's square surface, from validate_config (same rules as a real run)."""
    from radarsim.config import validate_config
    from sweep import config
    vc = validate_config(config({"band": band, "side_m": side_m, "ap": ap, "density": density}, "cpu"))
    d = vc.derived
    nx, ny = vc["grid.size"]
    N = int(math.ceil(density * side_m * side_m / d.resolution_cell_area_m2))
    return {"N": N, "K": d.n_pulses, "n_fast": d.n_fast, "n_pix": int(nx) * int(ny),
            "ground_m": d.ground_res_unit_m * 1.0, "az_m": d.az_res_unit_m}


def main(path):
    rows = [json.loads(s) for s in Path(path).read_text(encoding="utf-8").splitlines() if s.strip()]
    errs = [r for r in rows if "error" in r]
    rows = [r for r in rows if "error" not in r]
    out = []
    w = out.append
    w(f"# {len(rows)} cases measured, {len(errs)} failed")
    w("## Measured (wall s; CPU = 8 workers requested for raw, BP single-thread NumPy; peak = process working set)")
    w(f"{'be':>3} {'axis':>7} {'band':>4} {'side':>5} {'ap':>5} {'dens':>4} {'N':>8} {'K':>5} {'n_pix':>7} {'wk':>2} "
      f"{'raw s':>7} {'bp s':>7} {'total s':>8} {'ns/pair':>7} {'ns/px-pulse':>11} {'peak MB':>7} {'est MB':>7}")
    for r in rows:
        wk, est = cpu_mem_est(r["N"])
        w(f"{r['backend']:>3} {r['axis']:>7} {r['band']:>4} {r['side_m']:>5.0f} {r['ap']:>5.3f} {r['density']:>4} "
          f"{r['N']:>8} {r['K']:>5} {r['n_pix']:>7} {wk if r['backend'] == 'cpu' else '-':>2} {r['raw_s']:>7.2f} "
          f"{r['bp_s']:>7.2f} {r['total_s']:>8.2f} {1e9 * r['raw_s'] / work(r, 'raw'):>7.1f} "
          f"{1e9 * r['bp_s'] / work(r, 'bp'):>11.2f} {r['peak_ws_b'] / 1e6:>7.0f} "
          f"{est / 1e6 if r['backend'] == 'cpu' else float('nan'):>7.0f}")
    w("")
    w("## Hold-out check: predict the largest case of each backend from the other cases")
    rates = {}
    for be in ("cpu", "gpu"):
        rb = [r for r in rows if r["backend"] == be]
        for which in ("raw", "bp"):
            big = max(rb, key=lambda r: work(r, which))
            f = rate_fn([r for r in rb if r is not big], which)
            pred = f(work(big, which)) * work(big, which)
            meas = secs(big, which)
            w(f"{be} {which:>3}: largest work {work(big, which):.3g} ({big['axis']}={big[big['axis']]}) predicted "
              f"{pred:.2f} s, measured {meas:.2f} s ({(pred - meas) / meas:+.0%})")
            rates[(be, which)] = rate_fn(rb, which)
    mx = {(be, which): max(work(r, which) for r in rows if r["backend"] == be)
          for be in ("cpu", "gpu") for which in ("raw", "bp")}
    over_cpu = [r for r in rows if r["backend"] == "cpu" and r["peak_ws_b"] > cpu_mem_est(r["N"])[1]]
    w("CPU memory: runtime estimate >= measured peak in "
      f"{sum(r['backend'] == 'cpu' for r in rows) - len(over_cpu)}/{sum(r['backend'] == 'cpu' for r in rows)} cases")
    w("")
    w("## Candidate reference scenes (prediction; GEOM0 5 km / 45 deg / 100 m/s, PRF 300 Hz, density 10/cell, noise on)")
    w("'x meas' = work / largest measured work (>1 = extrapolation; unit cost held at the largest measured rate)")
    cands = [("X", s, ap) for s in (100.0, 200.0, 400.0, 1000.0) for ap in (0.25, 0.5, 1.0)]
    cands += [("C", 400.0, 0.5), ("C", 1000.0, 0.5), ("L", 1000.0, 0.5), ("L", 2000.0, 0.5)]
    w(f"{'band':>4} {'side m':>6} {'ap':>5} {'cell rg x az m':>14} {'N':>9} {'K':>5} {'n_pix':>9} "
      f"{'CPU raw min':>11} {'CPU bp min':>10} {'CPU tot min':>11} {'GPU s':>7} {'wk':>2} {'CPU mem GB':>10} "
      f"{'x meas':>6} note")
    for band, side, ap in cands:
        g = geometry(band, side, ap, 10)
        cr = rates[("cpu", "raw")](work(g, "raw")) * work(g, "raw") / 60
        cb = rates[("cpu", "bp")](work(g, "bp")) * work(g, "bp") / 60
        gs = rates[("gpu", "raw")](work(g, "raw")) * work(g, "raw") + rates[("gpu", "bp")](work(g, "bp")) * work(g, "bp")
        wk, mem = cpu_mem_est(g["N"])
        xm = max(work(g, "raw") / mx[("cpu", "raw")], work(g, "bp") / mx[("cpu", "bp")])
        note = []
        if g["N"] > MAX_SUB_SCATTERERS:
            note.append(f"N > {MAX_SUB_SCATTERERS // 1_000_000}M scene cap")
        if mem > BUDGET_GB * (1 << 30):
            note.append("> 8 GB even with 1 worker")
        w(f"{band:>4} {side:>6.0f} {ap:>5.3f} {g['ground_m']:>5.2f} x {g['az_m']:>5.2f} {g['N']:>9} {g['K']:>5} "
          f"{g['n_pix']:>9} {cr:>11.1f} {cb:>10.1f} {cr + cb:>11.1f} {gs:>7.1f} {wk:>2} {mem / (1 << 30):>10.2f} "
          f"{xm:>6.1f} {'; '.join(note)}")
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(HERE / "sweep.jsonl"))
