"""Interpolation / delay-model variants: which building makes the second-order line at y = -10 m, x in [-25, -12] (inside b1's shadow)? Taylor windows."""
import time, json, math, sys, tempfile
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
src = (ROOT / "evidence_pack/validation/runtime_smoke_p14.py").read_text(encoding="utf-8")
head = src.split("ok, slc, truth, rec = True")[0].replace("Path(__file__).resolve().parents[2]", repr(str(ROOT)).join(["Path(", ")"]))
g = {"__name__": "smoke"}
exec(compile(head, "smoke", "exec"), g)
orig = g["write_gpkg"]
TAY = {"range_window": {"kind": "taylor"}, "az_window": {"kind": "taylor"}}
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    d = Path(tmp)
    for drop, upd, win in (((), "block", TAY), ((), "block", {**TAY, "interp_half_width_cells": 4.0}), ((), "block", {**TAY, "upsample": 32, "interp_half_width_cells": 4.0}), ((), "block", {**TAY, "delay_model": "exact"})):
        g["write_gpkg"] = lambda p, rows, drop=drop: orig(p, [r for r in rows if r["osm_id"] not in drop])
        tag = "+".join(f"{k}={v}" for k, v in win.items() if k not in TAY) or "taylor"
        cfg = g["scene"](d / tag if False else d, "gpu")
        cfg["raytracing"]["update"] = upd
        if win: cfg.setdefault("processing", {}).update(win)
        t0 = time.perf_counter()
        r = g["run_scenario"](cfg, output_dir=d / tag, options={"gpu_fallback": "forbid"})
        md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
        b = g["arr"](r, "beta0_db").astype(np.float64)
        gr = md["imaging"]["grid"]; x0, y0 = gr["origin_m"][:2]; dx, dy = gr["spacing_m"][:2]
        xs = x0 + np.arange(b.shape[1]) * dx; ys = y0 + np.arange(b.shape[0]) * dy
        def box(xa, xb, ya, yb):
            s = b[np.ix_((ys >= ya) & (ys <= yb), (xs >= xa) & (xs <= xb))]
            return f"max {s.max():6.1f} mean {10*math.log10((10**(s/10)).mean()):6.1f}"
        print(f"{time.perf_counter()-t0:5.0f}s {tag:14s} line y[-10.6,-9.5] x[-24,-14]: {box(-24,-14,-10.6,-9.5)} | x[-4,4]: {box(-4,4,-10.6,-9.5)}"
              f" | shadow ref y[-15,-12] x[-24,-14]: {box(-24,-14,-15,-12)}", flush=True)
        if not drop:
            ps = np.load(r.bundle.file("platform_state").path) if False else None
            print("  track y (first pulse):", md.get("truth_maps", {}).get("track_origin_m"))
