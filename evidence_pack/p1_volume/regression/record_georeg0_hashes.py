"""REQ-049 / P15 regression record: run the P1-4 GEOREG0 scene (max_order 1, Q-46) on the CPU and write the sha256 of
the SLC, sigma0 and the five truth maps. Run it once on the code before P1-5 (a checkout of commit e3e2a03) to make the
record, and again with the P1-5 code to compare.

Usage: python record_georeg0_hashes.py CODE_ROOT OUT_JSON WORK_DIR
CODE_ROOT is the checkout whose src/ and tests/ are imported."""
import hashlib
import json
import sys
import time
from pathlib import Path

code_root, out_json, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), Path(sys.argv[3])
sys.path[:0] = [str(code_root / "src"), str(code_root / "tests")]
import subprocess  # noqa: E402

from p14_support import georeg0_config  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402

t0 = time.perf_counter()
r = run_scenario(georeg0_config(max_order=1, products=("slc", "sigma0_db", "truth_maps")), output_dir=work,
                 options={"backend": "cpu"})
names = ("slc", "sigma0_db", "truth_terrain_height_m", "truth_building", "truth_shadow", "truth_layover", "truth_material")
h = {n: hashlib.sha256((Path(r.bundle.output_dir) / f"{n}.npy").read_bytes()).hexdigest() for n in names}
commit = subprocess.run(["git", "-C", str(code_root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
rec = {"scene": "GEOREG0 max_order 1 (REQ-041 config, p14_support.georeg0_config)", "backend": "cpu",
       "code_commit": commit, "elapsed_s": round(time.perf_counter() - t0, 1), "sha256_npy": h,
       "warnings": [w[0] for w in r.warnings]}
out_json.parent.mkdir(parents=True, exist_ok=True)
out_json.write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps(rec, indent=1))
