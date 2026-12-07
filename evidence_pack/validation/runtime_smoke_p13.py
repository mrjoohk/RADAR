"""Gate 1 runtime smoke for the P1-3 scene path (post-implementation validation 2026-12-07).

One GEOM0 X-band scene that uses every P1-3 scene key at once: a 3D face tilted 15° with gamma texture, a flat
face, a point target with a micro-cluster, and scene.seed. run_scenario runs end to end with evaluation
(face_radiometry, texture) on the CPU and, when a CuPy device is present, twice on the GPU with
gpu_fallback=forbid. Checks: no warnings, finite SLC, P1 metadata (scene_seed, TargetRecord fields, model
assumptions for texture/microstructure/density rule), GPU runs bit-identical, CPU vs GPU SLC within REQ-023 1e-4.
Usage: python runtime_smoke_p13.py"""
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from p1_support import rect, tilted_face  # noqa: E402
from radarsim.runner import probe_gpu, run_scenario  # noqa: E402
from radarsim.scenarios import geom0_config, resolution_units  # noqa: E402

_s, _gr, az = resolution_units("X", 0.5)
targets = [
    tilted_face("tilt15", 15.0, 6.0, 4.0, center=(0.0, 3.0, 0.0), density=10,
                texture={"model": "gamma", "nu": 2.0, "patch_m": 4.5 * az}),
    rect("flat", -6.0, 6.0, -9.0, -3.0, density=10),
    {"id": "pt", "kind": "point", "position_m": [0.0, 10.0, 0.0], "sigma_m2": 10.0,
     "microstructure": {"m": 8, "size_m": [0.5, 0.5, 0.2]}},
]
backends = ["cpu"] + (["gpu", "gpu"] if probe_gpu() else [])
print("runtime smoke P1-3: GEOM0 X, aperture 0.5, tilted textured face + flat face + micro-cluster point, scene.seed 7")
print("python", sys.version.split()[0], "numpy", np.__version__, "| runs", backends)
ok = True
slcs, shas = [], []
for be in backends:
    cfg = geom0_config("X", targets=targets, aperture_fraction=0.5, grid_cells=(80, 40), products=("slc", "beta0_db"),
                       extra={"run": {"backend": be}, "scene": {"seed": 7}})
    with tempfile.TemporaryDirectory() as td:
        t0 = time.perf_counter()
        r = run_scenario(cfg, output_dir=Path(td) / "out",
                         options={"evaluate": True, "eval_spec": {"metrics": ["face_radiometry", "texture"]},
                                  "gpu_fallback": "forbid" if be == "gpu" else "allow"})
        dt = time.perf_counter() - t0
        f = r.bundle.file("slc")
        p = Path(f.path)
        slc = np.load(p) if p.suffix == ".npy" else np.fromfile(p, dtype=f.dtype).reshape(tuple(f.shape))
        slc = np.array(slc)
        md = json.loads(Path(r.bundle.metadata_path).read_text(encoding="utf-8"))
        m = json.loads(Path(r.metrics_path).read_text(encoding="utf-8")) if r.metrics_path else {}
        truth = {t["id"]: t for t in md["scene_truth"]}
        ma = json.dumps(md["model_assumptions"], ensure_ascii=False)
        checks = {
            "backend": r.backend_used == be,
            "no_warnings": not r.warnings,
            "finite": bool(np.isfinite(np.abs(slc)).all()),
            "scene_seed": md.get("scene_seed") == 7,
            "texture_record": bool(truth["tilt15"].get("texture")),
            "normal_record": truth["tilt15"].get("normal") is not None,
            "microstructure_record": bool(truth["pt"].get("microstructure")),
            "density_rule": truth["flat"].get("density_rule") == "slant_cell",
            "assumptions_mention_p1": all(k in ma for k in ("texture", "microstructure")),
            # each face is measured or skipped with a reason (smoke faces are below the 1000-cell minimum)
            "faces_evaluated": all(fid in m.get("faces", {}) or any(sk.get("target") == fid and sk.get("reason")
                                                                    for sk in m.get("skipped", []))
                                   for fid in ("tilt15", "flat")),
        }
        good = all(checks.values())
        ok &= good
        slcs.append(slc)
        shas.append(md["products"]["slc"]["sha256"])
        print(f"[{be}] elapsed {dt:.1f} s | warnings {r.warnings} | skipped {[s.get('reason') for s in m.get('skipped', [])]}")
        print(f"[{be}] faces {json.dumps(m.get('faces', {}), default=float)[:300]}")
        print(f"[{be}] checks {checks} -> {'PASS' if good else 'FAIL'}")
if len(slcs) == 3:
    bit = shas[1] == shas[2]
    rel = float(np.max(np.abs(slcs[1] - slcs[0])) / np.max(np.abs(slcs[0])))
    print(f"GPU run-to-run bit-identical: {bit} | CPU vs GPU max |ΔSLC|/max|SLC| = {rel:.2e} (REQ-023 ≤ 1e-4)")
    ok &= bit and rel <= 1e-4
print("runtime smoke P1-3:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
