"""REQ-056 regression record: the scenes added to the P1-5 regression set for P2-1, run on the CPU.

Scenes (rd/if_list.md "바뀌는 경로와 회귀 장면의 짝"):
  GEOREG0   P1-4 GEOREG0, max_order 1, slc + sigma0 + the truth maps (p14_support.georeg0_config)
  FOREST0   FOREST0 at look 45 deg, VV (p15_support.forest0, look_config)
  WATER0    WATER0, U10 10 m/s, VV (p15_support.WATER0, look_config)
  CURVED    REQ-013 external curved trajectory, C band (tests/e2e/test_curved_trajectory_focus_e2e.py)
  SUBAP     REQ-015 sub-aperture scene with noise and a Hamming window (tests/integration/
            test_subaperture_decorrelation_integration.py::test_full_aperture_slc_unchanged_with_subapertures)
The P1-5 regression set of 16 scenes is checked by evidence_pack/p1_scene/regression_check_p14.py against its
existing records.

Usage: python record_p21_baseline.py CODE_ROOT OUT_JSON [--compare BEFORE_JSON] [--only NAME ...]
CODE_ROOT is the checkout whose src/ and tests/ are imported. Record once with the code before P2-1 (commit c547e2d),
then run again with --compare on the P2-1 code. Exit status 1 if a hash differs from BEFORE_JSON."""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("code_root")
ap.add_argument("out_json")
ap.add_argument("--compare")
ap.add_argument("--only", nargs="*")
a = ap.parse_args()
code_root = Path(a.code_root).resolve()
sys.path[:0] = [str(code_root / "src"), str(code_root / "tests")]

import numpy as np  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.scenarios import geom0_config  # noqa: E402
from radarsim.types import StateVectors  # noqa: E402


def _curved_sv(t0: float, t1: float) -> StateVectors:
    t = np.arange(t0, t1 + 1e-9, 0.02)
    A, Az, w = 1.0, 0.5, 0.2
    pos = np.column_stack([100.0 * t, 5000.0 + A * np.sin(w * t), 5000.0 + Az * np.cos(w * t)])
    vel = np.column_stack([np.full_like(t, 100.0), A * w * np.cos(w * t), -Az * w * np.sin(w * t)])
    return StateVectors(t, pos, vel)


def scenes() -> dict:
    """name -> (config, state_vectors or None)."""
    from p14_support import georeg0_config
    from p15_support import WATER0, forest0, look_config
    curved = geom0_config("C", grid_cells=(40.5, 40.5), products=("raw", "slc"),
                          extra={"platform": {"mode": "external"}})
    d = validate_config(curved).derived
    prf = curved["radar"]["prf_hz"]
    sv = _curved_sv(d.t0_pulse_s - 0.2, d.t0_pulse_s + (d.n_pulses - 1) / prf + 0.2)
    from p1_support import rect
    tg = [rect("s", -15.0, 15.0, -10.0, 10.0), {"id": "p", "kind": "point", "position_m": [2.0, 3.0, 0.0],
                                                "sigma_m2": 4.0}]
    subap = geom0_config("X", targets=tg, grid_cells=(60, 16), noise=True, seed=8, az_window="hamming",
                         products=("raw", "slc", "slc_subaperture"),
                         extra={"processing": {"subaperture": [{"center_deg": -0.08, "width_deg": 0.2},
                                                               {"center_deg": 0.08, "width_deg": 0.2}]}})
    return {
        "GEOREG0": (georeg0_config(max_order=1, products=("slc", "sigma0_db", "truth_maps")), None),
        "FOREST0": (look_config(45.0, [forest0()], 50.0), None),
        "WATER0": (look_config(45.0, [WATER0], 100.0), None),
        "CURVED": (curved, sv),
        "SUBAP": (subap, None),
    }


def main() -> int:
    before = json.loads(Path(a.compare).read_text(encoding="utf-8"))["scenes"] if a.compare else None
    sc = scenes()
    names = [n for n in sc if not a.only or n in a.only]
    out, bad = {}, 0
    for name in names:
        cfg, sv = sc[name]
        with tempfile.TemporaryDirectory() as d:
            t = time.perf_counter()
            r = run_scenario(cfg, sv, Path(d) / "run", {"backend": "cpu"})
            md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
            got = {p: v["sha256"] for p, v in sorted(md["products"].items())}
            npy = {f.stem: hashlib.sha256(f.read_bytes()).hexdigest()
                   for f in sorted(Path(r.bundle.output_dir).glob("*.npy"))}
        out[name] = {"products_sha256": got, "npy_sha256": npy, "elapsed_s": round(time.perf_counter() - t, 1),
                     "warnings": [w[0] for w in r.warnings]}
        status = ""
        if before is not None:
            ok = before[name]["products_sha256"] == got and before[name]["npy_sha256"] == npy
            bad += not ok
            status = "equal" if ok else "DIFFERENT"
        print(f"{name:10s} cpu {out[name]['elapsed_s']:8.1f} s  {status}", flush=True)
    commit = subprocess.run(["git", "-C", str(code_root), "rev-parse", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(code_root), "status", "--porcelain", "--", "src", "tests"],
                           capture_output=True, text=True).stdout.strip()
    rec = {"backend": "cpu", "code_commit": commit, "code_dirty": bool(dirty), "scenes": out}
    if before is not None:
        rec["compared_with"] = a.compare
        rec["equal"] = bad == 0
    Path(a.out_json).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out_json).write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    if before is not None:
        print(f"{len(names) - bad}/{len(names)} scenes equal to {a.compare}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
