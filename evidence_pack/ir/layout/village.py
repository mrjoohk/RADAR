"""A village from the Blender handoff kit's example assets, placed by a layout file (REQ-028), in LWIR.

Usage: python village.py <kit_root> <work_dir> <out_dir>

kit_root is a handoff project folder with assets/example_house_a and assets/example_conifer_a built by the kit
(scripts/build_example.py). village.layout.yaml places four houses and scatters 20 conifers; the base config is
the diurnal demo's day (NASA POWER, 36 N 127 E, 2026-06-12) at local 00:00 and 12:00, LW0, seen from the south
at 45 degrees. The houses hold indoor air (REQ-037). Outputs: out_dir/village_lwir.png, village.json (placements,
run time, mean brightness temperature per material, indoor air per house, the facets the spin-up left unsettled
(REQ-038), warnings).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "evidence_pack/ir/p1_chain/diurnal_demo")]
from make_demo import EXTINCTION, mixed, REF_HUMIDITY, SENSOR, TIMES, WATER, WEATHER_CSV  # noqa: E402

from irsim.interop.layout import place_assets, write_config  # noqa: E402
from irsim.config.validate import parse_utc  # noqa: E402
from irsim.runner.run import run_ir_scenario  # noqa: E402
from irsim.thermal.model import load_weather  # noqa: E402

RUN_TIMES = {"00h": TIMES[0], "12h": TIMES[4]}


def base_config():
    return {
        "run": {"seed": 0, "backend": "auto"},
        "scene": {"origin": {"lat_deg": 36.0, "lon_deg": 127.0, "h_m": 0.0}, "time_utc": RUN_TIMES["00h"],
                  "materials_db": [str(REPO / "data" / "materials")], "objects": [],
                  "ground": {"regions": [{"polygon_m": [[-30, -1], [30, -1], [30, 1.5], [-30, 1.5]],
                                          "material": "asphalt"}],
                             "background": {"material": "soil_dry"}}},
        "platform": {"start_position_m": [0.0, -700.0, 700.0], "speed_mps": 100.0, "heading_deg": 90.0},
        "sensor": {"preset": "LW0", "aim_point_m": [0.0, 0.0, 0.0], "fpa": {"nx": 640, "ny": 480},
                   "frame": {"times_utc": list(RUN_TIMES.values()), "geometry": "fixed"}, **SENSOR["LW0"]},
        "atmosphere": {"model": "homogeneous",
                       "homogeneous": {"extinction_per_km": EXTINCTION["LW0"], "t_air_source": "weather",
                                       "diffuse_sun": "weather",                       # REQ-041
                                       "humidity_source": "weather", "water_extinction_per_km": WATER["LW0"],
                                       "reference_humidity_gm3": REF_HUMIDITY,        # REQ-042
                                       **mixed("LW0")}},                              # REQ-043
        "thermal": {"weather_path": str(WEATHER_CSV), "dt_s": 60.0, "spinup_h": 168.0, "ground_cell_m": 0.5,
                    "ground_extent_m": [-20.0, 20.0, -20.0, 20.0], "max_facet_m": 0.5},
        "output": {"truth": ["material_id"]},
    }


def figure(bt, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": ["Malgun Gothic", "DejaVu Sans"], "axes.unicode_minus": False})
    lo, hi = float(np.percentile(bt, 0.5)), float(np.percentile(bt, 99.5))
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.6))
    for ax, (k, img) in zip(axes, zip(RUN_TIMES, bt)):
        im = ax.imshow(img, cmap="gray", vmin=lo, vmax=hi, interpolation="nearest")
        ax.set_title(f"LWIR 밝기온도, 배치한 마을, 2026-06-12 {k[:2]}시 (현지)", color="#191919")
        ax.set_xticks([]), ax.set_yticks([])
    fig.colorbar(im, ax=axes, shrink=0.8, pad=0.02).set_label("K")
    fig.savefig(path, dpi=100, bbox_inches="tight")
    plt.close(fig)


def main():
    kit, work, out_dir = (Path(a).resolve() for a in sys.argv[1:4])
    work.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    layout = yaml.safe_load((Path(__file__).parent / "village.layout.yaml").read_text(encoding="utf-8"))
    layout["assets_root"] = str(kit)
    cfg, rep = place_assets(layout, base_config(), fit_ground=True)
    write_config(cfg, work / "village_config.yaml")
    t0 = time.perf_counter()
    run_ir_scenario(cfg, work / "run")
    seconds = time.perf_counter() - t0
    meta = json.loads((work / "run" / "metadata.json").read_text(encoding="utf-8"))
    names = {int(v["index"]): k.split("@")[0] for k, v in meta["material_sources"].items()}
    bt = np.load(work / "run" / "brightness_temp_k.npy")
    mid = np.load(work / "run" / "truth_material_id.npy")
    stats = {"placed": [{k: p[k] for k in ("id", "asset", "at_m", "yaw_deg")} for p in rep["placed"]],
             "scatter_tries": rep["scatter_tries"], "layout_warnings": rep["warnings"],
             "ground_extent_m": cfg["thermal"]["ground_extent_m"], "run_seconds": round(seconds, 1),
             "backend": meta.get("backend_used"), "materials": {},
             "warnings": [w["code"] + ": " + w["detail"] for w in meta["warnings"]
                          if w["code"] != "UNVALIDATED_MATERIAL"]}
    th = meta["thermal"]
    stats["enclosures"] = {k: {"volume_m3": round(v["volume_m3"], 2), "parts": next(
        e.get("parts") for e in cfg["thermal"]["enclosures"] if e["object"] == k),
        "air_k": dict(zip(RUN_TIMES, (round(x, 2) for x in v["air_k"])))} for k, v in th.get("enclosures", {}).items()}
    w = load_weather(WEATHER_CSV, parse_utc("time", RUN_TIMES["00h"]), parse_utc("time", RUN_TIMES["12h"]))
    stats["outdoor_air_k"] = {k: round(w.at((parse_utc("time", t) - w.t0).total_seconds())["t_air_k"], 2)
                              for k, t in RUN_TIMES.items()}
    stats["init_sensitivity_k"] = round(th["init_sensitivity_k"], 3)
    stats["unconverged"], stats["spinup_needed_h"] = th.get("unconverged", []), th.get("spinup_needed_h")
    for f, key in enumerate(RUN_TIMES):
        for i in np.unique(mid[f]):
            if i < 0:
                continue
            sel = mid[f] == i
            m = stats["materials"].setdefault(names[int(i)], {})
            m[key] = {"bt_mean_k": round(float(bt[f][sel].mean()), 2), "pixels": int(m.get(key, {}).get("pixels", 0)
                                                                                     + sel.sum())}
    (out_dir / "village.json").write_text(json.dumps(stats, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    figure(bt, out_dir / "village_lwir.png")
    print(json.dumps({k: v for k, v in stats.items() if k != "placed"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
