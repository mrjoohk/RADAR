"""REQ-028 regression baseline: product sha256 of the P1-3 acceptance scenes, recorded before any P1-2 code change.

One acceptance scene per REQ-014 .. REQ-019, built exactly as the first scene of the matching acceptance test
(tests/integration/test_*_integration.py), but forced to the CPU backend so the hashes do not depend on a GPU.
For the pass-pair REQs (017, 018) the second pass is recorded: it carries the P1-3 keys (scene.seed with a
baseline, scene.epoch) that the first pass shares with the other scenes.

Usage: python evidence_pack/p1_scattering/record_p13_regression_hashes.py [<out_dir>]
Writes into <out_dir> (default: this folder):
  p13_regression_hashes.json  {scene: {product: sha256}}  — compared by the P1-2 regression test (REQ-028)
  p13_config_hashes.json      {scene: config_hash}        — detects a changed config, apart from a changed output
  p13_configs.json            {scene: config dict}        — the frozen configs; the regression test reruns these
  p13_record_log.json         {scene: {seconds, products}} — run time per scene on the recording machine"""
import copy
import json
import math
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import numpy as np  # noqa: E402
from p1_support import rect, tilted_face  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.constants import C0  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import BAND_RADAR, geom0_config, insar_pair_configs, resolution_units  # noqa: E402

CPU = {"run": {"backend": "cpu"}}


def req014_tilted_faces() -> dict:
    """test_tilted_surface_radiometry_integration::test_tilted_face_beta0_follows_projection."""
    frac = 0.5
    _s, gr, az = resolution_units("X", frac)
    half_az = 60 * az
    faces = []
    for tid, deg, yc in (("flat", 0.0, 0.0), ("fore20", 20.0, -55.0), ("back20", -20.0, 55.0)):
        loc = np.radians(45.0 - deg)
        half_rg = 0.5 * 112 * gr * np.sin(np.radians(45.0)) / np.sin(loc)
        faces.append(tilted_face(tid, deg, half_az, half_rg, center=(0.0, yc, 0.0), density=40))
    return geom0_config("X", targets=faces, aperture_fraction=frac, grid_cells=(180 / gr * 1.0, 2 * half_az / az + 12),
                        products=("slc", "beta0_db"), extra=copy.deepcopy(CPU))


def req015_subaperture_overlap() -> dict:
    """test_subaperture_decorrelation_integration::test_subaperture_coherence_follows_spectral_overlap."""
    f_c, _B, _fs, L_a, _H = BAND_RADAR["X"]
    beam = 0.886 * (C0 / f_c) / L_a
    w = 0.4 * beam
    a = -beam / 2 + w / 2
    subs = [{"center_deg": math.degrees(c), "width_deg": math.degrees(w)}
            for c in [a] + [a + (1 - f) * w for f in (0.0, 0.25, 0.5, 0.75)]]
    _s, gr, az = resolution_units("X", 1.0)
    az_sub = C0 / f_c / (2 * w)
    half_x, half_y = (110 * az_sub) / 2, (106 * gr) / 2
    return geom0_config("X", targets=[rect("s", -half_x, half_x, -half_y, half_y)], aperture_fraction=1.0,
                        grid_cells=(2 * half_y / gr + 10, 2 * half_x / az + 10), products=("slc", "slc_subaperture"),
                        extra={"run": {"backend": "cpu"}, "processing": {"subaperture": subs}})


def req016_texture_nu4() -> dict:
    """test_k_distribution_speckle_integration::test_textured_surface_intensity_is_k_distributed, ν = 4, seed 3."""
    _s, gr, az = resolution_units("X", 1.0)
    L = 4.5 * az
    wx, wy = 70 * L, 72 * L
    tg = [rect("nu4", -wx / 2, wx / 2, -wy / 2, wy / 2, density=40,
               texture={"model": "gamma", "nu": 4.0, "patch_m": L})]
    return geom0_config("X", targets=tg, aperture_fraction=1.0, grid_cells=((wy + 20) / gr, wx / az + 12),
                        products=("slc", "beta0_db"), seed=3, range_window="hamming", az_window="hamming",
                        extra=copy.deepcopy(CPU))


def req017_baseline_pass_b() -> dict:
    """test_baseline_decorrelation_integration::test_baseline_coherence_matches_spectral_shift, B⊥ = 110 m, pass b."""
    frac = 0.5
    _s, gr, az = resolution_units("X", frac)
    hx, hy = (130 + 12) * az / 2, (130 + 12) * gr / 2
    base = geom0_config("X", targets=[rect("s", -hx, hx, -hy, hy, sigma0_db=-10.0)], aperture_fraction=frac,
                        grid_cells=(130 + 16, 130 + 16), grid_oversample=2.2, products=("slc",),
                        extra=copy.deepcopy(CPU))
    return insar_pair_configs(base, 110.0, scene_seed=7)[1]


def req018_temporal_pass_b() -> dict:
    """test_temporal_decorrelation_integration::test_temporal_coherence_follows_los_displacement, σ = 1.65 mm, pass b."""
    frac = 0.5
    _s, gr, az = resolution_units("X", frac)
    hx, hy = 142 * az / 2, 142 * gr / 2
    a = geom0_config("X", targets=[rect("s", -hx, hx, -hy, hy)], aperture_fraction=frac, grid_cells=(146, 146),
                     seed=1, products=("slc",), extra={"run": {"backend": "cpu"}, "scene": {"seed": 7}})
    b = copy.deepcopy(a)
    b["run"]["seed"] = 2
    b["scene"]["epoch"] = {"sigma_m": [1.65e-3] * 3, "seed": 11}
    return b


def req019_isolated_clusters() -> dict:
    """test_microcluster_anisotropy_integration::test_isolated_cluster_aspect_coherence, D = 1 m."""
    frac, n_az, n_rg, sp_az, sp_rg = 0.5, 16, 64, 16, 10
    psi = validate_config(geom0_config("X", aperture_fraction=frac)).derived.processed_aperture_rad
    w = 0.5 * psi
    looks = [{"center_deg": math.degrees(-w / 2), "width_deg": math.degrees(w)},
             {"center_deg": math.degrees(w / 2), "width_deg": math.degrees(w)}]
    cfg = geom0_config("X", aperture_fraction=frac, grid_cells=(n_rg * sp_rg + 12, n_az * sp_az + 12),
                       products=("slc", "slc_subaperture"),
                       extra={"run": {"backend": "cpu"}, "processing": {"subaperture": looks}})
    g = cfg["grid"]
    ox, oy = g["origin_m"]
    dx, dy = g["spacing_m"]
    nx, ny = g["size"]
    i0, j0 = (nx - 1 - (n_az - 1) * 2 * sp_az) // 2, (ny - 1 - (n_rg - 1) * 2 * sp_rg) // 2
    cfg["scene"]["targets"] = [{"id": f"c{i}_{j}", "kind": "point", "sigma_m2": 1.0,
                                "position_m": [ox + (i0 + 2 * sp_az * i) * dx, oy + (j0 + 2 * sp_rg * j) * dy, 0.0],
                                "microstructure": {"m": 16, "size_m": [1.0, 0.0, 0.0]}}
                               for i in range(n_az) for j in range(n_rg)]
    return cfg


P13_REGRESSION_CONFIGS = {
    "REQ014_tilted_faces": req014_tilted_faces,
    "REQ015_subaperture_overlap": req015_subaperture_overlap,
    "REQ016_texture_nu4_seed3": req016_texture_nu4,
    "REQ017_baseline_110m_pass_b": req017_baseline_pass_b,
    "REQ018_temporal_1p65mm_pass_b": req018_temporal_pass_b,
    "REQ019_isolated_clusters_D1m": req019_isolated_clusters,
}


def _plain(obj):
    """Config dict → JSON-safe (numpy scalars/arrays to Python)."""
    return json.loads(json.dumps(obj, default=lambda o: o.tolist() if hasattr(o, "tolist") else float(o)))


def run_hashes(only=None):
    prod, cfg_h, cfgs, log = {}, {}, {}, {}
    with tempfile.TemporaryDirectory() as d:
        for name, make in P13_REGRESSION_CONFIGS.items():
            if only and name not in only:
                continue
            cfg = make()
            t0 = time.perf_counter()
            res = run_scenario(cfg, output_dir=Path(d) / name, options={"backend": "cpu"})
            dt = time.perf_counter() - t0
            md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
            prod[name] = {k: v["sha256"] for k, v in sorted(md["products"].items())}
            cfg_h[name] = md["config_hash"]
            cfgs[name] = _plain(cfg)
            log[name] = {"seconds": round(dt, 1), "backend_used": res.backend_used, "products": sorted(prod[name])}
            print(f"{name}: {dt:.1f} s, {sorted(prod[name])}", flush=True)
    return prod, cfg_h, cfgs, log


def _write(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
    out.mkdir(parents=True, exist_ok=True)
    prod, cfg_h, cfgs, log = run_hashes()
    _write(out / "p13_regression_hashes.json", prod)
    _write(out / "p13_config_hashes.json", cfg_h)
    _write(out / "p13_configs.json", cfgs)
    _write(out / "p13_record_log.json", log)
    print(json.dumps(prod, indent=1))
