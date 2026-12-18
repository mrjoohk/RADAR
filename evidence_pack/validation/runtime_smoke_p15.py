"""Gate 1 runtime smoke for the P1-5 volume, wind-sea and land-cover paths (post-implementation validation 2026-12-18).

Scene A (synthetic, mesh path): a box building with a kind volume canopy behind it and another in front of its front
wall, plus a bragg_wind sea face; VV, raytracing {max_order 2, shadow true}; products slc, beta0_db, sigma0_db; metrics
volume and water.
Scene B (geo path): a sloped synthetic DEM with one building and a land-cover raster of three classes (tree 10 with an
ETH-style canopy raster and one nodata pixel, built-up 50 ground, water 80 bragg); HV channel; products slc, beta0_db,
sigma0_db, truth_maps; metric vegetation_consistency.
run_scenario runs each scene with evaluation on the CPU and, when a CuPy device is present, twice on the GPU with
gpu_fallback=forbid.
Checks: only allowed warnings, finite non-zero SLC, volume rows appended after all targets, metadata volume and land_cover
records, profile stages land_cover and volume, seven truth maps with vegetation (4) and water (5), metrics measured or
skipped with a reason, GPU runs bit-identical, CPU vs GPU SLC within REQ-023 1e-4, truth maps bit-identical on every run.
Usage: python runtime_smoke_p15.py"""
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from p14_support import (GEOREG0_LAT, GEOREG0_LON, GEOREG0_N, geo_config, small_geo)  # noqa: E402
from p15_support import STEP, TREE_CLASS, landcover_tif, look_config, volume_target  # noqa: E402
from radarsim.runner import probe_gpu, run_scenario  # noqa: E402
from radarsim.scenarios import box_building, grid_cells_for, rough_sigma0, rough_spm  # noqa: E402

ALLOWED = {"MESH_FACE_GRAZING", "WORKERS_CAPPED", "DIELECTRIC_EXTRAPOLATED"}
TRUTH7 = ("truth_terrain_height_m", "truth_building", "truth_shadow", "truth_layover", "truth_material",
          "truth_canopy_height_m", "truth_land_cover_code")
WATER = {"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}}
backends = ["cpu"] + (["gpu", "gpu"] if probe_gpu() else [])
print("runtime smoke P1-5 | python", sys.version.split()[0], "numpy", np.__version__, "| backends", backends)


def scene_a(backend: str) -> dict:
    box = box_building("b", (0.0, 0.0), (20.0, 10.0), 10.0, rough_spm({"name": "concrete"}), rough_sigma0(-15.0),
                       rough_sigma0(-20.0))
    back = volume_target("behind", vertices=[[-15.0, -6.0], [15.0, -6.0], [15.0, -30.0], [-15.0, -30.0]], h_v=6.0)
    front = volume_target("front", vertices=[[-15.0, 6.0], [15.0, 6.0], [15.0, 18.0], [-15.0, 18.0]], h_v=3.0,
                          ke_db=1.0, g0_db=-12.0, ground={"surface": "rough", "sigma0_db": -18.0, "density": 10})
    sea = {"id": "sea", "kind": "surface", "polygon_m": [[20.0, -30.0], [40.0, -30.0], [40.0, 18.0], [20.0, 18.0]],
           "density": 10, "scattering": {"model": "bragg_wind", "u10_m_s": 8.0, "wind_dir_deg": 30.0},
           "material": WATER}
    return look_config(45.0, [box, back, front, sea], 40.0, pol="VV", af=0.25, backend=backend,
                       extra={"raytracing": {"max_order": 2, "shadow": True}})


def scene_b(tmp: Path, backend: str) -> dict:
    n = 120
    codes = np.full((n, n), 50, np.uint8)
    codes[:, : n // 2] = 10
    codes[: n // 2, n // 2:] = 80                       # north-east quadrant, reaches the region centre
    canopy = np.full((n, n), 14, np.uint8)
    canopy[n // 2, n // 2 - 2] = 255
    lon0, lat0 = GEOREG0_LON - (n // 2) * STEP, GEOREG0_LAT + (n // 2) * STEP
    lc = landcover_tif(tmp / "lc.tif", codes, lon0, lat0)
    ch = landcover_tif(tmp / "ch.tif", canopy, lon0, lat0)
    geo = small_geo(tmp, size=(60.0, 60.0), h0=40.0,
                    f=lambda e, nn: 40.0 + 0.0 * e + 0.08 * (nn - GEOREG0_N))
    geo["land_cover"] = {"file": str(lc), "canopy_height": {"file": str(ch), "codes": [10], "min_height_m": 2.0},
                         "classes": {"10": dict(TREE_CLASS), "50": {"kind": "ground"},
                                     "80": {"kind": "water", "u10_m_s": 6.0, "wind_dir_deg": 90.0, "material": WATER}}}
    return geo_config(geo, aperture_fraction=0.25, h0=40.0, polarization="HV",
                      products=("slc", "beta0_db", "sigma0_db", "truth_maps"), grid_cells=grid_cells_for(35.0, 35.0, 0.25),
                      extra={"run": {"backend": backend}})


def run(cfg: dict, out: Path, backend: str, metrics: list):
    t0 = time.perf_counter()
    r = run_scenario(cfg, output_dir=out, options={"backend": backend, "gpu_fallback": "forbid", "profile": True,
                                                    "evaluate": True, "eval_spec": {"metrics": metrics}})
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    m = json.loads(Path(r.metrics_path).read_text(encoding="utf-8"))
    return r, md, m, time.perf_counter() - t0


bad = 0


def check(cond: bool, what: str):
    global bad
    if not cond:
        bad += 1
    print(("  ok   " if cond else "  FAIL ") + what)


with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    for name in ("A", "B"):
        slc, sha, truth = {}, {}, {}
        for i, be in enumerate(backends):
            out = td / f"{name}{i}"
            if name == "A":
                r, md, m, dt = run(scene_a(be), out, be, ["volume", "water"])
            else:
                (td / f"src{i}").mkdir()
                r, md, m, dt = run(scene_b(td / f"src{i}", be), out, be, ["vegetation_consistency"])
            print(f"scene {name} {be}: {dt:.1f} s, warnings {sorted({w[0] for w in r.warnings})}")
            check({w[0] for w in r.warnings} <= ALLOWED, "only allowed warnings")
            s = np.load(Path(r.bundle.output_dir) / "slc.npy")
            check(bool(np.all(np.isfinite(s)) and np.abs(s).max() > 0), "finite non-zero SLC")
            slc[i], sha[i] = s, md["products"]["slc"]["sha256"]
            stages = {x.stage for x in r.stage_records}
            check("volume" in stages and (name == "A" or "land_cover" in stages), f"profile stages {sorted(stages)}")
            vol = [t for t in md["scene_truth"] if t.get("volume")]
            check(bool(vol) and all(t["volume"]["n_volume"] > 0 for t in vol), "volume records with rows")
            if name == "A":
                ids = {t["id"] for t in vol}
                check(ids == {"behind", "front"}, f"volume targets {sorted(ids)}")
                for k in ("volume", "water"):
                    got = m.get(k)
                    sk = [x for x in m.get("skipped", []) if x.get("metric") == k]
                    check(bool(got) or bool(sk), f"{k} metric measured or skipped: "
                          f"{[(e.get('target'), round(e['sigma0_mean_db'] - e['predicted_sigma0_db'], 2)) for e in got or []] or sk}")
            else:
                check(set(TRUTH7) <= set(md["products"]), "seven truth maps")
                mat = np.load(Path(r.bundle.output_dir) / "truth_material.npy")
                check(bool((mat == 4).any() and (mat == 5).any()), f"materials {sorted(np.unique(mat).tolist())}")
                lc = md["scene_geo"]["land_cover"]
                check(set(lc["class_pixels"]) == {"10", "50", "80"} and lc["canopy_height_source"]["default"] >= 1,
                      f"scene_geo.land_cover {lc['class_pixels']} {lc['canopy_height_source']}")
                ve = m.get("vegetation_consistency")
                sk = [x for x in m.get("skipped", []) if x.get("metric") == "vegetation_consistency"]
                check(bool(ve) or bool(sk), f"vegetation_consistency {ve or sk}")
                truth[i] = {k: md["products"][k]["sha256"] for k in TRUTH7}
        if len(backends) == 3:
            rel = float(np.linalg.norm(slc[1] - slc[0]) / np.linalg.norm(slc[0]))
            print(f"scene {name}: CPU vs GPU |dSLC|/|SLC| = {rel:.2e}")
            check(rel <= 1e-4, "CPU vs GPU within 1e-4")
            check(sha[1] == sha[2], "GPU runs bit-identical")
            if name == "B":
                check(truth[0] == truth[1] == truth[2], "truth maps bit-identical on every run")
print("PASS" if bad == 0 else f"FAIL ({bad})")
sys.exit(1 if bad else 0)
