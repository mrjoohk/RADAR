"""REQ-028 regression check, GPU first: rerun the P0 reference configs and the P1-3 acceptance scenes and compare
product sha256 with a record taken before the P1-2 code change.

Records
  CPU (authoritative, REQ-028):  evidence_pack/p1_speckle/p0_regression_hashes_20261205.json  (P0, 5 configs)
                                 evidence_pack/p1_scattering/p13_regression_hashes.json         (P1-3, 6 scenes)
  GPU (fast pre-check):          evidence_pack/p1_scattering/regression_hashes_gpu.json         (both sets)

GPU runs are bit-identical run to run on the same device, driver and CuPy (REQ-023 deterministic accumulation),
but differ from the CPU in the last bits. The GPU record therefore stores a device fingerprint, and a GPU check on a
different fingerprint refuses to compare instead of reporting a false regression. On the recording machine (RTX 5080) the
whole GPU check takes ~2 min; the CPU check takes ~2 h (REQ-016 texture scene alone ~87 min), so run it once before
closing P1-2, and the GPU check after every change.

Usage (from the project root)
  python evidence_pack/p1_scattering/regression_check.py record-gpu
  python evidence_pack/p1_scattering/regression_check.py check [--backend gpu|cpu] [--only NAME ...]
Exit status: 0 all equal, 1 a hash differs, 2 the record cannot be used (missing, or another GPU fingerprint)."""
import argparse
import copy
import datetime as _dt
import json
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "evidence_pack" / "p1_speckle"))

from radarsim.runner import run_scenario  # noqa: E402
from record_p0_regression_hashes import P0_REGRESSION_CONFIGS  # noqa: E402

P0_CPU_RECORD = ROOT / "evidence_pack" / "p1_speckle" / "p0_regression_hashes_20261205.json"
P13_CPU_RECORD = HERE / "p13_regression_hashes.json"
P13_CONFIGS = HERE / "p13_configs.json"
GPU_RECORD = HERE / "regression_hashes_gpu.json"


def gpu_fingerprint() -> dict:
    """Device name, compute capability, driver/runtime and CuPy versions — what GPU bit-identity depends on."""
    import cupy as cp
    dev = cp.cuda.Device(0)
    props = cp.cuda.runtime.getDeviceProperties(0)
    name = props["name"].decode() if isinstance(props["name"], bytes) else str(props["name"])
    return {"device": name, "compute_capability": dev.compute_capability,
            "driver": cp.cuda.runtime.driverGetVersion(), "runtime": cp.cuda.runtime.runtimeGetVersion(),
            "cupy": cp.__version__}


def scenes() -> dict:
    """{name: (set, config)} — P0 configs rebuilt by the P0 recorder, P1-3 configs from the frozen file."""
    out = {f"P0/{k}": ("p0", make()) for k, make in P0_REGRESSION_CONFIGS.items()}
    frozen = json.loads(P13_CONFIGS.read_text(encoding="utf-8"))
    out.update({f"P13/{k}": ("p13", cfg) for k, cfg in frozen.items()})
    return out


def run_one(cfg: dict, backend: str, tmp: Path) -> tuple:
    t0 = time.perf_counter()
    # fallback allowed: fast mode is CPU-only by design (X_point_fast records backend_used "cpu" in both records)
    res = run_scenario(copy.deepcopy(cfg), output_dir=tmp, options={"backend": backend, "gpu_fallback": "allow"})
    dt = time.perf_counter() - t0
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    return {k: v["sha256"] for k, v in sorted(md["products"].items())}, res.backend_used, dt


def run_all(backend: str, only=None) -> dict:
    out = {}
    with tempfile.TemporaryDirectory() as d:
        for i, (name, (_set, cfg)) in enumerate(scenes().items()):
            if only and name.split("/", 1)[1] not in only and name not in only:
                continue
            h, used, dt = run_one(cfg, backend, Path(d) / f"r{i}")
            out[name] = {"hashes": h, "backend_used": used, "seconds": round(dt, 1)}
            print(f"{name:42s} {used:3s} {dt:7.1f} s", flush=True)
    return out


def cpu_record() -> dict:
    p0 = json.loads(P0_CPU_RECORD.read_text(encoding="utf-8"))
    p13 = json.loads(P13_CPU_RECORD.read_text(encoding="utf-8"))
    return {**{f"P0/{k}": v for k, v in p0.items()}, **{f"P13/{k}": v for k, v in p13.items()}}


def record_gpu() -> int:
    fp = gpu_fingerprint()
    runs = run_all("gpu")
    rec = {"recorded": _dt.date.today().isoformat(), "fingerprint": fp,
           "hashes": {k: v["hashes"] for k, v in runs.items()},
           "backend_used": {k: v["backend_used"] for k, v in runs.items()},
           "seconds": {k: v["seconds"] for k, v in runs.items()}}
    GPU_RECORD.write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {GPU_RECORD.relative_to(ROOT)} ({len(runs)} scenes, {sum(rec['seconds'].values()):.0f} s)")
    return 0


def check(backend: str, only=None) -> int:
    if backend == "gpu":
        if not GPU_RECORD.exists():
            print(f"no GPU record ({GPU_RECORD.relative_to(ROOT)}); run record-gpu before the P1-2 change")
            return 2
        rec = json.loads(GPU_RECORD.read_text(encoding="utf-8"))
        fp = gpu_fingerprint()
        if fp != rec["fingerprint"]:
            print(f"GPU fingerprint differs: record {rec['fingerprint']}, now {fp}; use --backend cpu")
            return 2
        ref, ref_used = rec["hashes"], rec["backend_used"]
    else:
        ref, ref_used = cpu_record(), {}
    runs = run_all(backend, only)
    bad = []
    for name, r in runs.items():
        if name in ref_used and ref_used[name] != r["backend_used"]:     # e.g. a silent CPU fallback
            bad.append((name, [f"backend_used {r['backend_used']} (record {ref_used[name]})"]))
            continue
        want = ref.get(name)
        if want != r["hashes"]:
            diff = sorted(k for k in set(want or {}) | set(r["hashes"]) if (want or {}).get(k) != r["hashes"].get(k))
            bad.append((name, diff))
    for name, diff in bad:
        print(f"DIFF {name}: {', '.join(diff)}")
    print(f"{len(runs) - len(bad)}/{len(runs)} scenes equal to the {backend.upper()} record")
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("record-gpu", help="record GPU hashes of all scenes with the device fingerprint")
    c = sub.add_parser("check", help="rerun scenes and compare with the record")
    c.add_argument("--backend", choices=("gpu", "cpu"), default="gpu")
    c.add_argument("--only", nargs="*", help="scene names (with or without the P0/ or P13/ prefix)")
    a = ap.parse_args(argv)
    return record_gpu() if a.cmd == "record-gpu" else check(a.backend, a.only)


if __name__ == "__main__":
    sys.exit(main())
