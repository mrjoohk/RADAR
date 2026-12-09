"""Gate 1 runtime smoke for the P1-2 scattering and polarization path (post-implementation validation 2026-12-09).

One GEOM0 X-band scene that uses every P1-2 scene key at once: a flat SPM soil face, an Oh soil face with a 10 deg
azimuth slope, a dihedral at orientation 22.5 deg, a point target with a reciprocal scattering matrix, and
scene.seed. run_scenario runs every channel (HH, HV, VH, VV) end to end on the CPU and, when a CuPy device is present,
on the GPU with gpu_fallback=forbid; evaluate_polarimetric_set then runs on each backend's channel set.
Checks per run: no warnings, finite SLC, metadata polarization {channel, basis BSA}, TargetRecord material /
scattering / scattering_matrix fields, model assumptions (polarization_basis, surface_scattering, dielectric).
Across runs: HV and VH SLC bit-identical (reciprocity, noise off), CPU vs GPU SLC within REQ-023 1e-4 per channel,
pol_metrics.json written with each requested target and region measured or skipped with a reason.
Usage: python runtime_smoke_p12.py"""
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from p12_support import OH, face, slope_face  # noqa: E402
from radarsim.evaluation import evaluate_polarimetric_set  # noqa: E402
from radarsim.runner import probe_gpu, run_scenario  # noqa: E402
from radarsim.scenarios import geom0_config, polarimetric_channel_configs  # noqa: E402
from radarsim.testing import run_chain  # noqa: E402
from radarsim.types import PolarimetricSet  # noqa: E402

CHANNELS = ("HH", "HV", "VH", "VV")
targets = [
    face("spm", -6.0, 6.0, -10.0, -5.0),
    slope_face("oh", 10.0, 6.0, 2.5, center=(0.0, 1.0, 0.0), scattering=OH),
    {"id": "dih", "kind": "canonical", "shape": "dihedral", "position_m": [14.0, 9.0, 0.0], "dims_m": [1.0, 1.0],
     "orientation_deg": 22.5},
    {"id": "pt", "kind": "point", "position_m": [-14.0, 9.0, 0.0], "sigma_m2": 1.0,
     "scattering_matrix": [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.5], [-0.5, 0.0]]]},
]
POL_SPEC = {"targets": ["dih", "pt"], "regions": ["spm", "oh"], "metrics": ["channel_ratio", "copol_coherence", "pauli", "orientation"]}
backends = ["cpu"] + (["gpu"] if probe_gpu() else [])
print("runtime smoke P1-2: GEOM0 X, aperture 0.5, SPM face + Oh sloped face + dihedral 22.5 deg + S-matrix point, "
      "scene.seed 7, channels", CHANNELS)
print("python", sys.version.split()[0], "numpy", np.__version__, "| backends", backends)


def read_slc(res) -> np.ndarray:
    f = res.bundle.file("slc")
    p = Path(f.path)
    a = np.load(p) if p.suffix == ".npy" else np.fromfile(p, dtype=f.dtype).reshape(tuple(f.shape))
    return np.array(a)


ok = True
slc = {}
with tempfile.TemporaryDirectory() as td:
    for be in backends:
        base = geom0_config("X", targets=targets, aperture_fraction=0.5, grid_cells=(80, 40),
                            products=("slc", "beta0_db"), extra={"run": {"backend": be}, "scene": {"seed": 7}})
        bundles, scatterers, vcs, ps = {}, {}, {}, None
        for cfg in polarimetric_channel_configs(base, CHANNELS):
            ch = cfg["radar"]["polarization"]
            t0 = time.perf_counter()
            r = run_scenario(cfg, output_dir=Path(td) / be / ch,
                             options={"gpu_fallback": "forbid" if be == "gpu" else "allow"})
            dt = time.perf_counter() - t0
            chain = run_chain(cfg, "scene")
            bundles[ch], scatterers[ch], vcs[ch], ps = r.bundle, chain["sc"], chain["vc"], chain["ps"]
            slc[(be, ch)] = read_slc(r)
            md = json.loads(Path(r.bundle.metadata_path).read_text(encoding="utf-8"))
            truth = {t["id"]: t for t in md["scene_truth"]}
            ma = json.dumps(md["model_assumptions"], ensure_ascii=False)
            checks = {
                "backend": r.backend_used == be,
                "no_warnings": not r.warnings,
                "finite": bool(np.isfinite(np.abs(slc[(be, ch)])).all()),
                "nonzero": bool(np.abs(slc[(be, ch)]).max() > 0),
                "polarization": md.get("polarization") == {"channel": ch, "basis": "BSA"},
                "scene_seed": md.get("scene_seed") == 7,
                "face_records": all(truth[f].get("material") and truth[f].get("scattering") for f in ("spm", "oh")),
                "smatrix_record": bool(truth["pt"].get("scattering_matrix")),
                "assumptions_mention_p12": all(k in ma for k in ("polarization_basis", "surface_scattering",
                                                                  "dielectric")),
            }
            good = all(checks.values())
            ok &= good
            print(f"[{be} {ch}] elapsed {dt:.1f} s | warnings {r.warnings} | checks "
                  f"{ {k: v for k, v in checks.items() if not v} or 'all true'} -> {'PASS' if good else 'FAIL'}")
        pm_path = evaluate_polarimetric_set(PolarimetricSet(bundles, scatterers, ps, vcs), POL_SPEC,
                                            Path(td) / be / "pol")
        pm = json.loads(Path(pm_path).read_text(encoding="utf-8"))
        skipped = pm.get("skipped", [])

        def covered(kind, name):
            return name in pm.get(kind, {}) or any(s.get(kind[:-1]) == name or s.get("target") == name
                                                   or s.get("region") == name for s in skipped if s.get("reason"))

        pol_ok = all(covered("targets", t) for t in POL_SPEC["targets"]) and \
            all(covered("regions", g) for g in POL_SPEC["regions"]) and set(pm.get("channels", [])) == set(CHANNELS)
        ok &= pol_ok
        print(f"[{be}] pol_metrics targets {sorted(pm.get('targets', {}))} regions {sorted(pm.get('regions', {}))} "
              f"skipped {[(s.get('target') or s.get('region'), s.get('reason')) for s in skipped]} -> "
              f"{'PASS' if pol_ok else 'FAIL'}")
        rec = bool(np.array_equal(slc[(be, "HV")], slc[(be, "VH")]))
        ok &= rec
        print(f"[{be}] HV and VH SLC bit-identical: {rec}")
if "gpu" in backends:
    worst = 0.0
    for ch in CHANNELS:
        a, b = slc[("cpu", ch)], slc[("gpu", ch)]
        rel = float(np.max(np.abs(b - a)) / np.max(np.abs(a)))
        worst = max(worst, rel)
        print(f"CPU vs GPU {ch}: max |dSLC|/max|SLC| = {rel:.2e}")
    ok &= worst <= 1e-4
    print(f"CPU vs GPU worst {worst:.2e} (REQ-023 <= 1e-4)")
print("runtime smoke P1-2:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
