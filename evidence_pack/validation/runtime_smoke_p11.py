"""Gate 1 runtime smoke for the P1-1 mesh ray tracing path (post-implementation validation 2026-12-11).

One GEOM0 X-band scene that uses every P1-1 scene key at once: an SPM ground, a building (rough concrete front wall,
sigma0 walls, smooth metal roof), a second building whose metal front wall lies in the same plane, an inline trihedral,
an OBJ file mesh (units, yaw, translation) with a textured group, and an STL file mesh. raytracing {max_order 3, shadow, block}.
run_scenario runs end to end with evaluation on the CPU and, when a CuPy device is present, twice on the GPU with
gpu_fallback=forbid, then once with update = pulse.
Checks: only allowed warnings, finite non-zero SLC, metadata.raytracing complete, scene_truth mesh records, model
assumptions, one family per coplanar front wall, every requested metric measured or skipped with a reason, GPU runs
bit-identical, CPU vs GPU SLC within REQ-023 1e-4, the same path and occlusion counts on both backends.
Usage: python runtime_smoke_p11.py"""
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from p11_support import box0_stl_binary, canonical_mesh, obj_text  # noqa: E402
from radarsim.runner import probe_gpu, run_scenario  # noqa: E402
from radarsim.scenarios import box_building, grid_cells_for, ground0, mesh_config, rough_sigma0, rough_spm  # noqa: E402

ALLOWED = {"MESH_FACE_GRAZING", "WORKERS_CAPPED"}
METAL_ROOF = {"surface": "smooth", "material": {"name": "metal"}}
backends = ["cpu"] + (["gpu", "gpu"] if probe_gpu() else [])
print("runtime smoke P1-1: GEOM0 X HH, aperture 0.5, SPM ground, 2 coplanar-front buildings, trihedral, OBJ, STL, max_order 3")
print("python", sys.version.split()[0], "numpy", np.__version__, "| backends", backends)


def slc_of(res) -> np.ndarray:
    f = res.bundle.file("slc")
    return np.array(np.load(f.path) if str(f.path).endswith(".npy") else np.fromfile(f.path, f.dtype).reshape(f.shape))


def scene(td: Path, backend: str, **rt) -> dict:
    (td / "m.obj").write_text(obj_text(), encoding="utf-8")
    (td / "m.stl").write_bytes(box0_stl_binary(1.0))
    tex = {**rough_sigma0(-10.0), "texture": {"nu": 2.0, "patch_m": 1.0}}
    targets = [
        ground0((40.0, 30.0)),
        box_building("b1", (-8.0, 0.0), (8.0, 4.0), 4.0, rough_spm({"name": "concrete"}), rough_sigma0(-15.0), METAL_ROOF),
        box_building("b2", (4.0, 0.0), (8.0, 4.0), 4.0, rough_spm({"name": "metal"}), rough_sigma0(-15.0),
                     rough_sigma0(-20.0)),
        canonical_mesh("trihedral", "tri", (0.0, 11.0, 0.5)),
        {"id": "obj", "kind": "mesh", "file": str(td / "m.obj"), "units_m": 0.2, "groups": {"default": tex},
         "transform": {"translate_m": [14.0, -9.0, 0.0], "yaw_deg": 15.0}},
        {"id": "stl", "kind": "mesh", "file": str(td / "m.stl"), "units_m": 0.2, "groups": {"default": rough_sigma0(-12.0)},
         "transform": {"translate_m": [-14.0, -10.0, 0.0]}}]
    return mesh_config(targets, {"max_order": 3, "shadow": True, "ray_spacing_lambda": 1.0, **rt}, polarization="HH",
                       aperture_fraction=0.5, grid_cells=grid_cells_for(20.0, 24.0, 0.5),
                       products=("slc", "beta0_db", "sigma0_db"),
                       extra={"run": {"backend": backend}, "scene": {"seed": 7}})


SPEC = {"metrics": ["shadow", "double_bounce", "mesh_rcs"],
        "mesh_targets": [{"target": "tri", "shape": "trihedral", "dims_m": [1.0], "position_m": [0.0, 11.0, 0.5]}]}
ok, slc, rec = True, [], []
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    td = Path(tmp)
    runs = [(b, {"update": "block"}) for b in backends] + ([("gpu", {"update": "pulse"})] if "gpu" in backends else [])
    for i, (be, rt) in enumerate(runs):
        t0 = time.perf_counter()
        r = run_scenario(scene(td, be, **rt), output_dir=td / f"run{i}",
                         options={"gpu_fallback": "forbid" if be == "gpu" else "allow", "evaluate": True, "eval_spec": SPEC})
        dt = time.perf_counter() - t0
        md = json.loads(Path(r.bundle.metadata_path).read_text(encoding="utf-8"))
        m = json.loads(next((td / f"run{i}").rglob("metrics.json")).read_text(encoding="utf-8"))
        a, rm = slc_of(r), md["raytracing"]
        truth = {t["id"]: t for t in md["scene_truth"]}
        named = {(s.get("target"), s["metric"]) for s in m["skipped"] if s.get("reason")}
        done = {(e["target"], k) for k in SPEC["metrics"] for e in m.get(k, [])}
        want = {(b, k) for b in ("b1", "b2") for k in ("shadow", "double_bounce")} | {("tri", "mesh_rcs")}
        checks = {
            "backend": r.backend_used == be, "warnings": {w[0] for w in r.warnings} <= ALLOWED,
            "finite_nonzero": bool(np.isfinite(np.abs(a)).all() and np.abs(a).max() > 0),
            "update": rm["update"] == rt["update"] and (rm["block_deg"] is None) == (rt["update"] == "pulse"),
            "orders": {"1", "2", "3"} <= set(rm["equivalents_by_order"]), "occluded": rm["n_occluded_pairs"] > 0,
            "families": {"b1:wall:0→ground", "b2:wall:0→ground"} <= set(rm["families"]),
            "truth": truth["obj"]["n_triangles"] == 10 and len(truth["obj"]["source"]["sha256"]) == 64
            and truth["stl"]["source"]["sha256"] != truth["obj"]["source"]["sha256"],
            "input_hash": md["input_hash"] != md["config_hash"] if "input_hash" in md else True,
            "assumptions": all(k in md["model_assumptions"] for k in ("raytracing_shadow", "raytracing_chains",
                                                                      "raytracing_mixed_paths")),
            "metrics": want <= named | done}
        good = all(checks.values())
        ok &= good
        slc.append(a)
        rec.append(rm)
        print(f"[{be} {rt['update']}] {dt:.1f} s | blocks {rm['n_blocks']} | equivalents {rm['equivalents_by_order']} | "
              f"occluded {rm['n_occluded_pairs']} | measured {sorted(done)} skipped "
              f"{sorted((str(t), k) for t, k in named & want)} | "
              f"{ {k: v for k, v in checks.items() if not v} or 'all true'} -> {'PASS' if good else 'FAIL'}")
if "gpu" in backends:
    same = np.array_equal(slc[1], slc[2])
    rel = float(np.max(np.abs(slc[1] - slc[0])) / np.max(np.abs(slc[0])))
    counts = all(rec[0][k] == rec[1][k] for k in ("equivalents_by_order", "rays_by_order", "n_occluded_pairs"))
    ok &= same and rel <= 1e-4 and counts
    print(f"GPU runs bit-identical: {same} | CPU vs GPU max |dSLC|/max|SLC| = {rel:.2e} (REQ-023 <= 1e-4) | same counts: {counts}")
print("runtime smoke P1-1:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
