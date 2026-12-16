"""3-Gate P1-4 (2026-12-16): why the runtime smoke scene gives a negative truth_consistency depth at max_order 2.
GPU runs of the smoke scene with uniform windows; labels the shadow blobs, finds the peak, and compares the beta0 of the
w2 front-wall double-bounce line (y = -10 m) with the same range at the bright shadow blob. Usage: python <this file>"""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
src = (ROOT / "evidence_pack/validation/runtime_smoke_p14.py").read_text(encoding="utf-8")
head = src.split("ok, slc, truth, rec = True")[0].replace("Path(__file__).resolve().parents[2]", repr(str(ROOT)).join(["Path(", ")"]))
g = {"__name__": "smoke"}
exec(compile(head, "smoke", "exec"), g)
scene, arr, run_scenario = g["scene"], g["arr"], g["run_scenario"]


def runit(d, tag, proc=None, **rt):
    cfg = scene(d, "gpu")
    cfg["raytracing"].update(rt)
    if proc:
        cfg.setdefault("processing", {}).update(proc)
    r = run_scenario(cfg, output_dir=d / tag, options={"gpu_fallback": "forbid", "evaluate": True,
                                                       "eval_spec": {"metrics": ["truth_consistency"]}})
    m = json.loads(next((d / tag).rglob("metrics.json")).read_text(encoding="utf-8"))
    print(tag, json.dumps(m.get("truth_consistency") or m.get("skipped")), flush=True)
    return {k: arr(r, k) for k in ("beta0_db", "truth_shadow", "truth_building", "truth_layover", "truth_material")}, r


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    d = Path(tmp)
    a, r = runit(d, "o2")
    b, sh, bl, lay, mat = (a[k] for k in ("beta0_db", "truth_shadow", "truth_building", "truth_layover", "truth_material"))
    m = (sh == 1) & (lay == 0) & (bl == 0)
    gm = (mat == 1) & (sh == 0) & (lay == 0)
    lin = 10 ** (b.astype(np.float64) / 10)
    print("shape", b.shape, "raw (no erosion) shadow", 10 * np.log10(lin[m].mean()), "ground", 10 * np.log10(lin[gm].mean()))
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    gr = md["imaging"]["grid"]
    print("grid", gr["origin_m"], gr["spacing_m"], gr["size"])
    # per-building-free shadow blobs: label and print mean beta0 per blob and its bbox in metres
    from scipy.ndimage import label
    lab, n = label(m)
    x0, y0 = gr["origin_m"]
    dx, dy = gr["spacing_m"]
    for i in range(1, n + 1):
        w = lab == i
        if w.sum() < 20:
            continue
        rr, cc = np.where(w)
        print(f"blob {i}: {w.sum()} px, mean {10*np.log10(lin[w].mean()):6.1f} dB, x [{x0+cc.min()*dx:6.1f},{x0+cc.max()*dx:6.1f}]"
              f" y [{y0+rr.min()*dy:6.1f},{y0+rr.max()*dy:6.1f}]")
    pk = np.unravel_index(np.argmax(b), b.shape)
    print("peak", pk, float(b[pk]), "x", x0 + pk[1] * dx, "y", y0 + pk[0] * dy, "bld", int(bl[pk]), "lay", int(lay[pk]))
    print("frame track", md["truth_maps"]["track_origin_m"], md["truth_maps"]["track_dir"])

    ys = y0 + np.arange(b.shape[0]) * dy
    xs = x0 + np.arange(b.shape[1]) * dx
    band = (ys >= -12.0) & (ys <= -8.0)
    for name, xm in (("w2 front x[-5,5]", (xs >= -5) & (xs <= 5)), ("blob2 x[-24,-14]", (xs >= -24) & (xs <= -14))):
        sub = b[np.ix_(band, xm)]
        print(f"y[-12,-8] {name}: max {sub.max():6.1f} dB, mean {10*np.log10((10**(sub.astype(np.float64)/10)).mean()):6.1f} dB")
    row = b[np.argmin(np.abs(ys + 10.0))]
    print("row y=-10 beta0 by x:", " ".join(f"{x:.0f}:{v:.0f}" for x, v in zip(xs[::6], row[::6])))
