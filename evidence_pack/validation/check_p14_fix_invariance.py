"""3-Gate P1-4 (2026-12-16): the truth-map and truth_consistency fixes leave the recorded GEOREG0 results unchanged.
Rebuilds the GEOREG0 GeoScene from the config, recomputes the five truth maps on the recorded SLC grid and track, and
recomputes truth_consistency from the recorded beta0 and maps; compares with a saved run folder.
Usage: check_p14_fix_invariance.py <run folder with metadata.json, truth_*.npy, beta0_db.npy, evaluation/metrics.json>
       [maps.npz: first call saves the recomputed maps, a second call (other code) compares with them]
The terrain height recomputed on a grid rebuilt from metadata differs from the in-run map in a few pixels by about
1e-6 m (float32 last bits) with the committed code as well, so the code comparison uses the saved .npz."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from p14_support import georeg0_config  # noqa: E402
from radarsim.config import validate_config  # noqa: E402
from radarsim.evaluation.truth_eval import measure_truth_consistency  # noqa: E402
from radarsim.truth import assemble_truth_maps  # noqa: E402
from radarsim.types import BPGrid, EnuFrame  # noqa: E402

run = Path(sys.argv[1])
md = json.loads((run / "metadata.json").read_text(encoding="utf-8"))
g = md["imaging"]["grid"]
saved = {k: np.load(run / f"{k}.npy") for k in ("truth_terrain_height_m", "truth_building", "truth_shadow",
                                                   "truth_layover", "truth_material")}
ny, nx = saved["truth_shadow"].shape
x = g["origin_m"][0] + g["spacing_m"][0] * np.arange(g["size"][0])
y = g["origin_m"][1] + g["spacing_m"][1] * np.arange(g["size"][1])
if (len(y), len(x)) != (ny, nx):
    x = g["origin_m"][0] + g["spacing_m"][0] * np.arange(g["size"][1])
    y = g["origin_m"][1] + g["spacing_m"][1] * np.arange(g["size"][0])
assert (len(y), len(x)) == (ny, nx), (len(y), len(x), ny, nx)
grid = BPGrid(x, y, float(g["z_m"]), EnuFrame(**g["frame"]))
vc = validate_config(georeg0_config())
tm = assemble_truth_maps(vc.derived.geo_scene, grid, md["truth_maps"]["track_origin_m"], md["truth_maps"]["track_dir"])
ok = True
for k, a in tm.arrays().items():
    same = np.array_equal(a, saved[k], equal_nan=True) and a.dtype == saved[k].dtype
    ok &= same
    print(f"{k:24s} identical {same}")
    if not same:
        b = saved[k]
        na, nb = np.isnan(a.astype(np.float64)), np.isnan(b.astype(np.float64))
        m = ~na & ~nb
        d = np.abs(a[m].astype(np.float64) - b[m].astype(np.float64))
        print(f"   NaN {na.sum()} / {nb.sum()}, NaN mismatch {(na != nb).sum()}, differing {(d > 0).sum()} of {m.sum()},"
              f" max |d| {d.max() if d.size else 0:.3g}")
if len(sys.argv) > 2:                               # save the recomputed maps, or compare with an earlier save
    other = Path(sys.argv[2])
    if other.exists():
        prev = np.load(other)
        same = all(np.array_equal(tm.arrays()[k], prev[k], equal_nan=True) for k in prev.files)
        print("recomputed maps identical to", other.name, same)
        ok = same and all(np.array_equal(tm.arrays()[k], saved[k]) for k in saved if k != "truth_terrain_height_m")
    else:
        np.savez(other, **tm.arrays())
        print("saved recomputed maps to", other.name)
m = json.loads((run / "evaluation" / "metrics.json").read_text(encoding="utf-8"))["truth_consistency"]
tc = measure_truth_consistency(np.load(run / "beta0_db.npy"), saved["truth_shadow"], saved["truth_layover"],
                               saved["truth_material"], saved["truth_building"], x, y, vc.derived.ground_res_unit_m,
                               vc.derived.az_res_unit_m, md["truth_maps"]["track_dir"][:2])
same = all(tc[k] == m[k] for k in m)
ok &= same
print("truth_consistency identical", same, {k: tc[k] for k in ("depth_db", "n_shadow_pixels", "n_ground_pixels")})
print("RESULT", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
