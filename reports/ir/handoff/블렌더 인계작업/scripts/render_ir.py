"""Place finished assets on bare soil and render them through the full irsim thermal chain.

    python scripts/render_ir.py <asset_id> [<asset_id> ...] [--root PROJECT_DIR] [--band LW0|MW0|SW0]
                                [--view-from s|n|e|w] [--spinup-h H] [--out NAME]

The assets stand in a row along x, 3 m apart, each with its origin (bottom centre) on the ground. The
weather is a measured summer day (NASA POWER, 36 N 127 E, 2026-06-12, kept in the RADAR repository),
rendered at local 00:00 and 12:00 from 45 degrees above the horizon. This is a look test, not a
prediction: use it to see that every part gets a sensible temperature, that thin plates and glass look
right and that nothing is missing.

Writes <root>/check/<name>.png (both times side by side) and <name>.json (mean brightness temperature
and pixel count per asset and material, the irsim warnings, and the run settings). Exit code 1 when the
run fails or an asset is missing from the image. Needs IRSIM_RADAR (scripts/env.ps1 sets it).
"""
import argparse
import csv
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

AIWS = Path(r"K:\01.workspace\AI_workspace")
RADAR = Path(os.environ.get("IRSIM_RADAR", AIWS / "RADAR"))
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(RADAR / "src"))

ATMOSPHERE = RADAR / "evidence_pack" / "ir" / "atmosphere_sources"
WEATHER_CSV = ATMOSPHERE / "weather_20260604_20260614.csv"
EXTINCTION_JSON = ATMOSPHERE / "extinction_20260612.json"
TIMES = {"00h": "2026-06-11T15:00:00Z", "12h": "2026-06-12T03:00:00Z"}     # local time = UTC + 9 h
GAP_M = 3.0
RANGE_M = 806.0                     # slant range; LW0 with a 160 mm lens gives about 0.06 m per pixel
FPA = (448, 320)
VIEW_AZ = {"s": -90.0, "n": 90.0, "w": 180.0, "e": 0.0}     # direction from the scene to the sensor


def air_k(t_utc):
    t = datetime.strptime(t_utc, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    rows = list(csv.DictReader(WEATHER_CSV.open(encoding="utf-8")))
    ts = [datetime.strptime(r["time_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
          for r in rows]
    vs = [float(r["t_air_k"]) for r in rows]
    for i in range(len(ts) - 1):
        if ts[i] <= t <= ts[i + 1]:
            return vs[i] + (vs[i + 1] - vs[i]) * (t - ts[i]) / (ts[i + 1] - ts[i])
    raise ValueError(f"{t_utc} outside the weather file")


def load_assets(root, ids):
    out = []
    for aid in ids:
        glb = root / "assets" / aid / "export" / f"{aid}.glb"
        meta = root / "assets" / aid / "asset.json"
        if not glb.is_file():
            raise SystemExit(f"error: {glb} not found (export the GLB first)")
        if not meta.is_file():
            raise SystemExit(f"error: {meta} not found")
        dims = json.loads(meta.read_text(encoding="utf-8"))["dimensions_m"]
        out.append((aid, glb, [float(dims[k]) for k in "xyz"]))
    return out


def layout(assets):
    """x position of each asset (row along x, centred) and the scene half-extents."""
    width = sum(d[0] for _, _, d in assets) + GAP_M * (len(assets) - 1)
    x, xs = -width / 2, []
    for _, _, d in assets:
        xs.append(x + d[0] / 2)
        x += d[0] + GAP_M
    half_y = max(d[1] for _, _, d in assets) / 2
    height = max(d[2] for _, _, d in assets)
    return xs, width / 2, half_y, height


def config(assets, band, view_from, spinup_h):
    xs, hx, hy, h = layout(assets)
    objects = [{"id": aid, "mesh_path": str(glb), "position_m": [x, 0.0, 0.0]}
               for (aid, glb, _), x in zip(assets, xs)]
    # Footprint at 0.06 m/pixel is about 27 x 19 m; step back when the row is wider than that.
    span = max(2 * hx + 4.0, (2 * hy + h) * 1.4 + 4.0)
    rng = RANGE_M * max(1.0, span / 24.0)
    az = math.radians(VIEW_AZ[view_from])
    d = rng / math.sqrt(2.0)
    start = [d * math.cos(az), d * math.sin(az), d]
    ext = [-hx - 8.0, hx + 8.0, -hy - 8.0, hy + 8.0]
    extinction = json.loads(EXTINCTION_JSON.read_text(encoding="utf-8"))["extinction_per_km"][band]
    sensor = {"preset": band, "aim_point_m": [0.0, 0.0, h / 3], "fpa": {"nx": FPA[0], "ny": FPA[1]},
              "frame": {"times_utc": list(TIMES.values()), "geometry": "fixed"}}
    if band == "LW0":
        sensor["optics"] = {"focal_mm": 160.0, "f_number": 1.2}
    return {
        "run": {"seed": 0, "backend": "auto"},
        "scene": {"origin": {"lat_deg": 36.0, "lon_deg": 127.0, "h_m": 0.0}, "time_utc": TIMES["00h"],
                  "materials_db": [str(RADAR / "data" / "materials")], "objects": objects,
                  "ground": {"regions": [], "background": {"material": "soil_dry"}}},
        "platform": {"start_position_m": start, "speed_mps": 100.0, "heading_deg": 0.0},
        "sensor": sensor,
        "atmosphere": {"model": "homogeneous",
                       "homogeneous": {"extinction_per_km": extinction, "t_air_source": "weather"}},
        "thermal": {"weather_path": str(WEATHER_CSV), "dt_s": 60.0, "spinup_h": spinup_h,
                    "ground_cell_m": 0.5, "ground_extent_m": ext, "max_facet_m": 0.5},
        "output": {"truth": ["material_id", "object_id"]},
    }


def figure(bt, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.family": ["Malgun Gothic", "DejaVu Sans"], "axes.unicode_minus": False})
    lo, hi = float(np.percentile(bt, 0.5)), float(np.percentile(bt, 99.5))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2))
    for ax, (k, img) in zip(axes, zip(TIMES, bt)):
        im = ax.imshow(img, cmap="gray", vmin=lo, vmax=hi, interpolation="nearest")
        ax.set_title(f"{title}, local {k[:2]}:00", color="#191919")
        ax.set_xticks([]), ax.set_yticks([])
    fig.colorbar(im, ax=axes, shrink=0.8, pad=0.02).set_label("brightness temperature (K)")
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--root", type=Path, default=HERE.parent, help="project folder (default: the folder above scripts/)")
    ap.add_argument("--band", default="LW0", choices=("LW0", "MW0", "SW0"))
    ap.add_argument("--view-from", default="s", choices=tuple(VIEW_AZ))
    ap.add_argument("--spinup-h", type=float, default=72.0)
    ap.add_argument("--out", help="output name (default: ir_<ids>_<band>)")
    a = ap.parse_args()

    import numpy as np
    from irsim.runner.run import run_ir_scenario

    root = a.root.resolve()
    assets = load_assets(root, a.ids)
    name = a.out or f"ir_{'_'.join(a.ids)}_{a.band}"
    out_dir = root / "check"
    work = out_dir / f"{name}_run"
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = config(assets, a.band, a.view_from, a.spinup_h)
    print(f"rendering {', '.join(a.ids)} ({a.band}, from {a.view_from}, spin-up {a.spinup_h:g} h) ...", flush=True)
    run_ir_scenario(cfg, work)

    meta = json.loads((work / "metadata.json").read_text(encoding="utf-8"))
    mat_names = {int(v["index"]): k for k, v in meta["material_sources"].items()}
    bt = np.load(work / "brightness_temp_k.npy")
    mid = np.load(work / "truth_material_id.npy")
    oid = np.load(work / "truth_object_id.npy")
    obj_names = {i: aid for i, (aid, _, _) in enumerate(assets)}
    stats = {"assets": {}, "air_k": {k: round(air_k(t), 2) for k, t in TIMES.items()},
             "settings": {"band": a.band, "view_from": a.view_from, "spinup_h": a.spinup_h,
                          "times_utc": TIMES, "weather": WEATHER_CSV.name},
             "warnings": [f"{w['code']}: {w['detail']}" for w in meta["warnings"]
                          if w["code"] != "UNVALIDATED_MATERIAL"]}
    missing = []
    for o, aid in obj_names.items():
        per = stats["assets"].setdefault(aid, {})
        for f, key in enumerate(TIMES):
            sel_o = oid[f] == o
            for m in np.unique(mid[f][sel_o]):
                sel = sel_o & (mid[f] == m)
                per.setdefault(mat_names.get(int(m), str(int(m))), {})[key] = {
                    "bt_mean_k": round(float(bt[f][sel].mean()), 2), "pixels": int(sel.sum())}
        if not per:
            missing.append(aid)
    (out_dir / f"{name}.json").write_text(json.dumps(stats, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    figure(bt, out_dir / f"{name}.png", f"{a.band} {' + '.join(a.ids)}")

    print(f"air temperature: 00h {stats['air_k']['00h']} K, 12h {stats['air_k']['12h']} K")
    print(f"{'asset':24} {'material':20} {'00h K':>8} {'12h K':>8} {'pixels':>8}")
    for aid, per in stats["assets"].items():
        for mat, v in sorted(per.items()):
            t0, t12 = v.get("00h", {}), v.get("12h", {})
            label = mat.split("@")[0] + (" *" if "@" in mat else "")      # * = part conditions (see .json)
            print(f"{aid:24} {label:20} {t0.get('bt_mean_k', '-'):>8} {t12.get('bt_mean_k', '-'):>8} "
                  f"{max(t0.get('pixels', 0), t12.get('pixels', 0)):>8}")
    for w in stats["warnings"]:
        print(f"WARN {w}")
    for aid in missing:
        print(f"FAIL {aid}: not in the image")
    print("* part conditions (thickness, back) are listed in full in the .json")
    print(f"wrote {out_dir / (name + '.png')}")
    print("RESULT: " + ("FAIL" if missing else "DONE (look at the image)"))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
