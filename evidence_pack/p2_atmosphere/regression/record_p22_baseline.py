"""REQ-061 regression baseline for P2-2, recorded on the CPU before the P2-2 code change.

src/radarsim is unchanged between the P2-1 implementation (643627e) and the start of P2-2 (57797ea; the commits in
between touch only the IR simulator), so the existing records stay the pre-P2-2 hashes of:
  - the P1-5 regression set of 16 scenes (evidence_pack/p1_scene/regression_check_p14.py and its records);
  - GEOREG0, FOREST0, WATER0, CURVED, SUBAP (evidence_pack/p2_platform/regression/p21_baseline_after_cpu.json).
This script adds what those records lack:
  --hashes   raw / SLC / sigma0 sha256 of the P2-1 scenes ATT0, CRAB0, TURB0A and CURV0 (full CPU runs).
  --choices  the imaging delay model and delay budget that UF-05-09 picks for every regression scene, computed
             with IF-01, IF-02 and the IF-05 grid only (no synthesis). P22-D9 changes the pixel conversion of
             the budget; a scene whose choice changes would change its SLC, so the choice is recorded per scene.

Usage (from the project root):
  python evidence_pack/p2_atmosphere/regression/record_p22_baseline.py --hashes OUT_JSON [--compare BEFORE_JSON]
  python evidence_pack/p2_atmosphere/regression/record_p22_baseline.py --choices OUT_JSON [--compare BEFORE_JSON]
Exit status 1 if --compare finds a difference."""
import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "evidence_pack" / "p1_speckle")]

import numpy as np  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import geom0_config  # noqa: E402
from radarsim.types import StateVectors  # noqa: E402


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _curved_sv(t0: float, t1: float) -> StateVectors:
    t = np.arange(t0, t1 + 1e-9, 0.02)
    A, Az, w = 1.0, 0.5, 0.2
    pos = np.column_stack([100.0 * t, 5000.0 + A * np.sin(w * t), 5000.0 + Az * np.cos(w * t)])
    vel = np.column_stack([np.full_like(t, 100.0), A * w * np.cos(w * t), -Az * w * np.sin(w * t)])
    return StateVectors(t, pos, vel)


def p21_scenes(tmp: Path) -> dict:
    """ATT0, CRAB0, TURB0A, CURV0 (tests/p21_support.py)."""
    import p21_support as s
    return {"ATT0": (s.att0_config(s.att0_npz(tmp / "att0.npz")), None),
            "CRAB0": (s.crab0_config(), None),
            "TURB0A": (s.turb0_config(attitude=True), None),
            "CURV0": (s.curv0_config(), None)}


def p15_p21_scenes() -> dict:
    """The REQ-056 additions (same configs as evidence_pack/p2_platform/regression/record_p21_baseline.py)."""
    from p14_support import georeg0_config
    from p15_support import WATER0, forest0, look_config
    from p1_support import rect
    curved = geom0_config("C", grid_cells=(40.5, 40.5), products=("raw", "slc"),
                          extra={"platform": {"mode": "external"}})
    d = validate_config(curved).derived
    prf = curved["radar"]["prf_hz"]
    sv = _curved_sv(d.t0_pulse_s - 0.2, d.t0_pulse_s + (d.n_pulses - 1) / prf + 0.2)
    tg = [rect("s", -15.0, 15.0, -10.0, 10.0), {"id": "p", "kind": "point", "position_m": [2.0, 3.0, 0.0],
                                                "sigma_m2": 4.0}]
    subap = geom0_config("X", targets=tg, grid_cells=(60, 16), noise=True, seed=8, az_window="hamming",
                         products=("raw", "slc", "slc_subaperture"),
                         extra={"processing": {"subaperture": [{"center_deg": -0.08, "width_deg": 0.2},
                                                               {"center_deg": 0.08, "width_deg": 0.2}]}})
    return {"GEOREG0": (georeg0_config(max_order=1, products=("slc", "sigma0_db", "truth_maps")), None),
            "FOREST0": (look_config(45.0, [forest0()], 50.0), None),
            "WATER0": (look_config(45.0, [WATER0], 100.0), None),
            "CURVED": (curved, sv), "SUBAP": (subap, None)}


def regression16() -> dict:
    mod = _load(ROOT / "evidence_pack" / "p1_scene" / "regression_check_p14.py", "regression_check_p14")
    return {k: (v, None) for k, v in mod.scenes().items()}


def delay_choice(cfg, sv) -> dict:
    """UF-05-09 on the scene's platform state and BP grid, exactly as form_slc_image calls it."""
    from radarsim.config.validate import grid_spacing_limits
    from radarsim.errors import RunLog
    from radarsim.imaging.delay_model import select_processing_delay_model
    from radarsim.imaging.form_slc import curvature_z_map
    from radarsim.imaging.grid import make_bp_grid
    from radarsim.trajectory import build_platform_state
    vc = validate_config(cfg)
    d = vc.derived
    ps = build_platform_state(vc, sv)
    grid_spec = {"origin_m": vc["grid.origin_m"], "spacing_m": vc["grid.spacing_m"], "size": vc["grid.size"],
                 "z_m": vc["grid.z_m"]}
    if getattr(d, "earth_curvature", False):
        grid_spec["z_m"] = curvature_z_map(grid_spec, ps.frame)
    apref = ps.aperture_ref
    heading = None if apref is None else float(np.arctan2(apref[1], apref[0]))
    grid, _tiles = make_bp_grid(grid_spec, ps.frame, vc["processing.tile_pixels"],
                                grid_spacing_limits(vc.values, d, heading))
    kappa = vc["radar.bandwidth_hz"] / vc["radar.pulse_width_s"] if vc["run.mode"] == "truth" else None
    log = RunLog()
    model, budget = select_processing_delay_model(ps, grid, d, vc["radar.f_c_hz"], kappa, vc["radar.look_side"],
                                                  vc["radar.look_angle_rad"], vc["processing.delay_model"], log)
    return {"model": model, "budget": budget.as_dict()}


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--hashes")
    g.add_argument("--choices")
    ap.add_argument("--compare")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    before = json.loads(Path(a.compare).read_text(encoding="utf-8"))["scenes"] if a.compare else None
    out, bad = {}, 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        if a.hashes:
            sc = p21_scenes(tmp)
        else:
            sc = {**regression16(), **p15_p21_scenes(), **p21_scenes(tmp)}
        names = [n for n in sc if not a.only or n in a.only]
        for name in names:
            cfg, sv = sc[name]
            t = time.perf_counter()
            if a.hashes:
                with tempfile.TemporaryDirectory() as d:
                    r = run_scenario(cfg, sv, Path(d) / "run", {"backend": "cpu"})
                    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
                    got = {p: v["sha256"] for p, v in sorted(md["products"].items())}
                    npy = {f.stem: hashlib.sha256(f.read_bytes()).hexdigest()
                           for f in sorted(Path(r.bundle.output_dir).glob("*.npy"))}
                    model = md.get("imaging", {}).get("processing_delay_model") or \
                        md.get("execution", {}).get("processing_delay_model")
                out[name] = {"products_sha256": got, "npy_sha256": npy, "processing_delay_model": model,
                             "warnings": [w[0] for w in r.warnings]}
                same = None if before is None else (before[name]["products_sha256"] == got
                                                    and before[name]["npy_sha256"] == npy)
            else:
                out[name] = delay_choice(cfg, sv)
                same = None if before is None else before[name]["model"] == out[name]["model"]
            out[name]["elapsed_s"] = round(time.perf_counter() - t, 1)
            if same is False:
                bad += 1
            tag = "" if same is None else ("equal" if same else "DIFFERENT")
            extra = out[name].get("model", out[name].get("processing_delay_model"))
            print(f"{name:42s} {out[name]['elapsed_s']:8.1f} s  {extra}  {tag}", flush=True)
    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", "src/radarsim", "tests"],
                           capture_output=True, text=True).stdout.strip()
    rec = {"backend": "cpu", "kind": "hashes" if a.hashes else "delay_model_choices", "code_commit": commit,
           "code_dirty": bool(dirty), "scenes": out}
    if before is not None:
        rec["compared_with"] = a.compare
        rec["equal"] = bad == 0
    dest = Path(a.hashes or a.choices)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    if before is not None:
        print(f"{len(names) - bad}/{len(names)} scenes equal to {a.compare}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
