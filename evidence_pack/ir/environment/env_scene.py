"""A small game-style town block in LWIR at local midnight and noon with the environment materials (REQ-026).

Usage: python env_scene.py <work_dir> <out_dir>

House: concrete walls, clay-tile gable roof, two glass windows and a pine door. Shed: brick walls and a
galvanized steel roof. A conifer (foliage cone on a pine trunk). Ground: asphalt road, concrete sidewalk,
grass lawn and a pond on dry soil. Weather: the diurnal demo's NASA POWER day (36 N, 127 E, 2026-06-12).
Grass, foliage and water have no thermal model. Grass and foliage follow the weather air temperature of each
frame (temperature_k: air, REQ-027); the pond is held at the day's mean air temperature. Both are first-order
stand-ins, not predictions. One P1 run with two frames.
Outputs: out_dir/env_lwir.png, env_scene.json (area-mean brightness temperature per material and time).
"""
from __future__ import annotations

import csv
import json
import math
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "evidence_pack/ir/p1_chain/diurnal_demo")]
from make_demo import EXTINCTION, mixed, REF_HUMIDITY, SENSOR, TIMES, WATER, WEATHER_CSV, Obj  # noqa: E402

RUN_TIMES = {"00h": TIMES[0], "12h": TIMES[4]}


def box(o, x0, x1, y0, y1, z0, z1, mats, top=True):
    """Axis-aligned box with outward faces; mats: dict side → part name (sides: -z +z -y +y -x +x)."""
    o.poly(mats["-z"], [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)])
    if top:
        o.poly(mats["+z"], [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)])
    o.poly(mats["-y"], [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)])
    o.poly(mats["+y"], [(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)])
    o.poly(mats["-x"], [(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)])
    o.poly(mats["+x"], [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)])


def town(path):
    o = Obj()
    walls = {s: "walls" for s in ("-z", "+z", "-y", "+y", "-x", "+x")}
    x0, x1, y0, y1, zt, zr, ov = -10.0, -2.0, 0.0, 6.0, 3.0, 4.6, 0.4            # house
    box(o, x0, x1, y0, y1, 0.02, zt, walls, top=False)
    ym = 0.5 * (y0 + y1)
    o.poly("roof", [(x0 - ov, y0 - ov, zt - 0.2), (x1 + ov, y0 - ov, zt - 0.2), (x1 + ov, ym, zr), (x0 - ov, ym, zr)])
    o.poly("roof", [(x1 + ov, y1 + ov, zt - 0.2), (x0 - ov, y1 + ov, zt - 0.2), (x0 - ov, ym, zr), (x1 + ov, ym, zr)])
    o.poly("walls", [(x0, y1, zt), (x0, y0, zt), (x0, ym, zr - 0.05)])
    o.poly("walls", [(x1, y0, zt), (x1, y1, zt), (x1, ym, zr - 0.05)])
    for wx in (-9.0, -4.6):                                                         # windows on the south wall
        o.poly("window", [(wx, -0.03, 1.0), (wx + 1.4, -0.03, 1.0), (wx + 1.4, -0.03, 2.2), (wx, -0.03, 2.2)])
    o.poly("door", [(-6.8, -0.03, 0.03), (-5.8, -0.03, 0.03), (-5.8, -0.03, 2.1), (-6.8, -0.03, 2.1)])
    shed = {s: "shed_walls" for s in ("-z", "-y", "+y", "-x", "+x")} | {"+z": "shed_roof"}
    box(o, 2.0, 7.0, 1.0, 5.0, 0.02, 2.6, shed)
    cx, cy, n = 11.0, 3.0, 12                                                       # conifer
    ring = [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)) for i in range(n)]
    for i in range(n):
        (a, b), (c, d) = ring[i], ring[(i + 1) % n]
        o.poly("foliage", [(cx + 1.8 * a, cy + 1.8 * b, 1.2), (cx + 1.8 * c, cy + 1.8 * d, 1.2), (cx, cy, 7.0)])
        o.poly("foliage", [(cx + 1.8 * c, cy + 1.8 * d, 1.2), (cx + 1.8 * a, cy + 1.8 * b, 1.2), (cx, cy, 1.2)])
        o.poly("trunk", [(cx + 0.2 * a, cy + 0.2 * b, 0.02), (cx + 0.2 * c, cy + 0.2 * d, 0.02),
                         (cx + 0.2 * c, cy + 0.2 * d, 1.2), (cx + 0.2 * a, cy + 0.2 * b, 1.2)])
    o.write(path)


def air_k(t_utc: str) -> float:
    """Air temperature at a time, linear between the HH:30 rows of the weather file."""
    t = datetime.strptime(t_utc, "%Y-%m-%dT%H:%M:%SZ").timestamp()
    rows = [(datetime.strptime(r["time_utc"], "%Y-%m-%dT%H:%M:%SZ").timestamp(), float(r["t_air_k"]))
            for r in csv.DictReader(WEATHER_CSV.open(encoding="utf-8"))]
    ts, vs = np.array([r[0] for r in rows]), np.array([r[1] for r in rows])
    return float(np.interp(t, ts, vs))


def day_mean_air_k(t_utc: str) -> float:
    t = datetime.strptime(t_utc, "%Y-%m-%dT%H:%M:%SZ").timestamp()
    return float(np.mean([air_k(datetime.utcfromtimestamp(t + 3600 * h).strftime("%Y-%m-%dT%H:%M:%SZ"))
                          for h in range(24)]))


def config(work, times, t_pond):
    rect = lambda x0, x1, y0, y1: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]       # noqa: E731
    obj = {"id": "town", "mesh_path": str(work / "town.obj"), "axes": "z_up", "position_m": [0.0, 0.0, 0.0],
           "parts": {"walls": {"material": "concrete_wall"}, "roof": {"material": "roof_tile_clay"},
                     "window": {"material": "glass_window"}, "door": {"material": "wood_pine"},
                     "shed_walls": {"material": "brick_wall"}, "shed_roof": {"material": "steel_galvanized"},
                     "foliage": {"material": "foliage_conifer", "temperature_k": "air"},
                     "trunk": {"material": "wood_pine"}}}
    return {
        "run": {"seed": 0, "backend": "auto"},
        "scene": {"origin": {"lat_deg": 36.0, "lon_deg": 127.0, "h_m": 0.0}, "time_utc": times[0],
                  "materials_db": [str(REPO / "data" / "materials")], "objects": [obj],
                  "ground": {"regions": [
                      {"polygon_m": rect(-20, 20, -8, -3), "material": "asphalt"},
                      {"polygon_m": rect(-20, 20, -3, -1), "material": "concrete_pavement"},
                      {"polygon_m": rect(-20, 20, 7, 12), "material": "grass_green", "temperature_k": "air"},
                      {"polygon_m": rect(13, 18, -0.5, 4.5), "material": "water", "temperature_k": t_pond}],
                      "background": {"material": "soil_dry"}}},
        "platform": {"start_position_m": [0.0, -570.0, 570.0], "speed_mps": 100.0, "heading_deg": 90.0},
        "sensor": {"preset": "LW0", "aim_point_m": [1.0, 2.0, 0.0], "fpa": {"nx": 448, "ny": 320},
                   "frame": {"times_utc": list(times), "geometry": "fixed"}, **SENSOR["LW0"]},
        "atmosphere": {"model": "homogeneous",
                       "homogeneous": {"extinction_per_km": EXTINCTION["LW0"], "t_air_source": "weather",
                                       "diffuse_sun": "weather",                       # REQ-041
                                       "humidity_source": "weather", "water_extinction_per_km": WATER["LW0"],
                                       "reference_humidity_gm3": REF_HUMIDITY,        # REQ-042
                                       **mixed("LW0")}},                              # REQ-043
        "thermal": {"weather_path": str(WEATHER_CSV), "dt_s": 60.0, "spinup_h": 168.0, "ground_cell_m": 0.5,
                    "ground_extent_m": [-20.0, 20.0, -8.0, 12.0], "max_facet_m": 0.5},
        "output": {"truth": ["material_id"]},
    }


def figure(work, out_dir, stats):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "Malgun Gothic", "axes.unicode_minus": False, "font.size": 11})
    bt = np.load(work / "day" / "brightness_temp_k.npy")
    imgs = {k: bt[i] for i, k in enumerate(RUN_TIMES)}
    lo = min(float(np.percentile(v, 0.5)) for v in imgs.values())
    hi = max(float(np.percentile(v, 99.5)) for v in imgs.values())
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2))
    for ax, (k, img) in zip(axes, imgs.items()):
        im = ax.imshow(img, cmap="gray", vmin=lo, vmax=hi, interpolation="nearest")
        ax.set_title(f"LWIR 밝기온도, 2026-06-12 {k[:2]}시 (현지)", color="#191919")
        ax.set_xticks([]), ax.set_yticks([])
    cb = fig.colorbar(im, ax=axes, shrink=0.8, pad=0.02)
    cb.set_label("K")
    fig.savefig(out_dir / "env_lwir.png", dpi=110, bbox_inches="tight")


def main():
    from irsim.runner.run import run_ir_scenario
    work, out_dir = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    town(work / "town.obj")
    t_pond = day_mean_air_k(RUN_TIMES["00h"])
    stats = {"air_k": {k: round(air_k(v), 2) for k, v in RUN_TIMES.items()}, "pond_k": round(t_pond, 2),
             "materials": {}}
    run_ir_scenario(config(work, list(RUN_TIMES.values()), t_pond), work / "day")
    meta = json.loads((work / "day" / "metadata.json").read_text(encoding="utf-8"))
    names = {int(v["index"]): k for k, v in meta["material_sources"].items()}
    stats["warnings"] = [w["code"] + ": " + w["detail"] for w in meta["warnings"]
                         if w["code"] != "UNVALIDATED_MATERIAL"]
    bt_all = np.load(work / "day" / "brightness_temp_k.npy")
    mid_all = np.load(work / "day" / "truth_material_id.npy")
    for f, key in enumerate(RUN_TIMES):
        bt, mid = bt_all[f], mid_all[f]
        for i in np.unique(mid):
            if i < 0:
                continue
            sel = mid == i
            stats["materials"].setdefault(names[int(i)], {})[key] = {"bt_mean_k": round(float(bt[sel].mean()), 2),
                                                                    "pixels": int(sel.sum())}
    (out_dir / "env_scene.json").write_text(json.dumps(stats, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    figure(work, out_dir, stats)
    print(json.dumps(stats, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
