"""Gate 1 runtime smoke for the P1-4 geo scene and truth-map path (post-implementation validation 2026-12-16).

One small geo scene that uses every P1-4 input path at once: a synthetic UTM 52N GeoTIFF DEM with a slope, a GeoPackage
(EPSG 4326) with five rows - a building with an OSM height, one with building:levels, one with neither (default levels),
one with a courtyard hole, and a point row that must be excluded with a reason. raytracing {max_order 2, shadow true},
products slc, beta0_db, sigma0_db, truth_maps, and the truth_consistency metric.
run_scenario runs end to end with evaluation on the CPU and, when a CuPy device is present, twice on the GPU with
gpu_fallback=forbid.
Checks: only allowed warnings, finite non-zero SLC, metadata.scene_geo records (4 included, the point excluded with a
reason, the three height sources), five truth maps of the SLC shape with buildings and shadow present, truth_consistency
measured or skipped with a reason (at max_order 2 with uniform windows the shadow masks lie in the azimuth sidelobe skirt of the
double-bounce lines, see the 3-Gate report 2026-12-16; since the sidelobe guard of Q-47 the metric is skipped there instead of
reporting a negative depth), GPU runs bit-identical, CPU vs GPU SLC within REQ-023 1e-4, truth maps bit-identical on
every run (they are computed on the CPU).
Usage: python runtime_smoke_p14.py"""
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from p14_support import (GEOREG0_E, closed, dem_around, enu_ring_to_lonlat, geo_config, geo_target,  # noqa: E402
                         rough_concrete, rough_sigma0, rough_soil, wkb_point, wkb_polygon, write_geotiff, write_gpkg)
from radarsim.runner import probe_gpu, run_scenario  # noqa: E402
from radarsim.scenarios import grid_cells_for  # noqa: E402

ALLOWED = {"MESH_FACE_GRAZING", "WORKERS_CAPPED"}
TRUTH = ("truth_terrain_height_m", "truth_building", "truth_shadow", "truth_layover", "truth_material")
H0 = 40.0
backends = ["cpu"] + (["gpu", "gpu"] if probe_gpu() else [])
print("runtime smoke P1-4: GEOM0 X HH, aperture 0.25, sloped DEM, 4 buildings (height, levels, default, hole) + 1 point,"
      " max_order 2, truth_maps + truth_consistency")
print("python", sys.version.split()[0], "numpy", np.__version__, "| backends", backends)


def arr(res, name: str) -> np.ndarray:
    f = res.bundle.file(name)
    return np.array(np.load(f.path) if str(f.path).endswith(".npy") else np.fromfile(f.path, f.dtype).reshape(f.shape))


def ring(x0, y0, w, d):
    return closed(enu_ring_to_lonlat([[x0, y0], [x0 + w, y0], [x0 + w, y0 + d], [x0, y0 + d]], h0=H0))


def scene(td: Path, backend: str) -> dict:
    h, tie, sc = dem_around(lambda e, n: H0 + 0.03 * (e - GEOREG0_E))
    dem = write_geotiff(td / "dem.tif", h, tie, sc)
    hole = closed(enu_ring_to_lonlat([[16, 12], [20, 12], [20, 16], [16, 16]], h0=H0))
    rows = [
        {"geom": wkb_polygon([ring(-25, -5, 12, 8)]), "height": "12", "building": "yes", "osm_id": "w1"},
        {"geom": wkb_polygon([ring(-5, -20, 10, 10)]), "levels": "4", "building": "apartments", "osm_id": "w2"},
        {"geom": wkb_polygon([ring(-5, 12, 8, 8)]), "building": "house", "osm_id": "w3"},
        {"geom": wkb_polygon([ring(12, 8, 12, 12), hole]), "height": "9", "building": "yes", "osm_id": "w4"},
        {"geom": wkb_point(*enu_ring_to_lonlat([[0.0, 0.0]], h0=H0)[0]), "building": "yes", "osm_id": "n5"}]
    b = write_gpkg(td / "b.gpkg", rows)
    t = geo_target(dem, b, size=(70.0, 70.0), ground=rough_soil(), walls=rough_concrete(), roof=rough_sigma0(-15.0))
    return geo_config(t, raytracing={"max_order": 2, "shadow": True}, polarization="HH", aperture_fraction=0.25, h0=H0,
                      grid_cells=grid_cells_for(45.0, 45.0, 0.25), products=("slc", "beta0_db", "sigma0_db", "truth_maps"),
                      extra={"run": {"backend": backend}, "scene": {"seed": 7}})


ok, slc, truth, rec = True, [], [], []
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    td = Path(tmp)
    for i, be in enumerate(backends):
        t0 = time.perf_counter()
        r = run_scenario(scene(td, be), output_dir=td / f"run{i}",
                         options={"gpu_fallback": "forbid" if be == "gpu" else "allow", "evaluate": True,
                                  "eval_spec": {"metrics": ["truth_consistency"]}})
        dt = time.perf_counter() - t0
        md = json.loads(Path(r.bundle.metadata_path).read_text(encoding="utf-8"))
        m = json.loads(next((td / f"run{i}").rglob("metrics.json")).read_text(encoding="utf-8"))
        a = arr(r, "slc")
        maps = {k: arr(r, k) for k in TRUTH}
        bl = md["scene_geo"]["buildings"]
        inc = [x for x in bl if x["included"]]
        exc = [x for x in bl if not x["included"]]
        tc = m.get("truth_consistency")
        tc_skip = [s for s in m.get("skipped", []) if s.get("metric") == "truth_consistency" and s.get("reason")]
        checks = {
            "backend": r.backend_used == be, "warnings": {w[0] for w in r.warnings} <= ALLOWED,
            "finite_nonzero": bool(np.isfinite(np.abs(a)).all() and np.abs(a).max() > 0),
            "buildings_4_in_1_out": len(inc) == 4 and len(exc) == 1 and exc[0]["osm_id"] == "n5" and bool(exc[0]["reason"]),
            "height_sources": {x["height_source"] for x in inc} == {"osm_height", "levels", "default"},
            "hole_kept": any(x["osm_id"] == "w4" and x["holes"] == 1 for x in inc),
            "truth_shapes": all(v.shape == a.shape for v in maps.values()),
            "truth_content": bool(maps["truth_building"].any() and maps["truth_shadow"].any()
                                  and np.isfinite(maps["truth_terrain_height_m"]).any()),
            "truth_md": md["truth_maps"]["legend"] == {"0": "none", "1": "ground", "2": "roof", "3": "wall"}
                        and md["truth_maps"]["omitted_targets"] == [],
            "truth_consistency": bool(tc) or bool(tc_skip)}
        ok &= all(checks.values())
        slc.append(a)
        truth.append(maps)
        rec.append((be, r.warnings, md["raytracing"].get("n_equivalents"), md["raytracing"].get("n_rays")))
        print(f"run {i} {be}: {dt:6.1f} s  shape {a.shape}  buildings in/out {len(inc)}/{len(exc)} "
              f"sources {sorted(x['height_source'] for x in inc)}  excluded reason {exc[0]['reason'] if exc else None!r}")
        print(f"   truth: building px {int(np.count_nonzero(maps['truth_building']))}, shadow px "
              f"{int(np.count_nonzero(maps['truth_shadow']))}, layover px {int(np.count_nonzero(maps['truth_layover']))}"
              f"  truth_consistency {json.dumps(tc) if tc else tc_skip}")
        print("   warnings", sorted({w[0] for w in r.warnings}), " checks", "PASS" if all(checks.values()) else
              {k: v for k, v in checks.items() if not v})

if len(slc) == 3:
    gpu_same = bool(np.array_equal(slc[1], slc[2]))
    rel = float(np.abs(slc[1] - slc[0]).max() / np.abs(slc[0]).max())
    same_truth = all(np.array_equal(truth[0][k], t[k], equal_nan=k == "truth_terrain_height_m") for t in truth[1:] for k in TRUTH)
    same_counts = rec[0][2:] == rec[1][2:] == rec[2][2:]
    print(f"GPU runs bit-identical: {gpu_same}; CPU vs GPU max|dSLC|/max|SLC| = {rel:.2e} (REQ-023 <= 1e-4); "
          f"truth maps identical on all runs: {same_truth}; path counts equal: {same_counts} {rec[0][2:]}")
    ok &= gpu_same and rel <= 1e-4 and same_truth
print("RESULT", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
