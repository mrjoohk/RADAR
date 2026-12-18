"""REQ-019 reference-scene benchmark (Q-06 proposal): P0 one frame and P1 thermal + 24 frames, GPU and CPU.

Usage: python benchmark.py <out_dir> [case ...]

Scene: irsim.scenarios.benchmark_config (MW0 at GEOM-IR0, 640 x 512, s = 4, 201 spectral points, 103 boxes of
972 triangles = 100,116 triangles). P1 adds soil_dry ground cells of 2 m (110,924 thermal facets), the NASA POWER
weather of evidence_pack/ir/atmosphere_sources, 48 h spin-up and 24 hourly frames with fixed geometry. The box
material bench_slab20 is the 20-node column Q-06 sets (REQ-019 acceptance); armor_olive (3) and concrete_pavement (44)
bracket it.
Each case runs in its own process (so the peak working set is its own) through irsim.runner.run.run_benchmark:
P0 cases 1 warm-up + 5 repeats (REQ-019), P1 GPU 1 + 5, P1 CPU 0 + 1 (one run takes many minutes).
Limits (Q-06, accepted 2026-12-18): P0 GPU total ≤ 5 s, P0 CPU total ≤ 120 s, P1 CPU thermal model (stage prepare)
≤ 600 s, peak RSS ≤ 8 GiB in every case. The summary step re-judges every case file with judge_benchmark, so files
measured before the limits were set carry the same verdict.
Outputs: out_dir/<case>.json (benchmark.json of the case), out_dir/summary.json.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
WEATHER = REPO / "evidence_pack/ir/atmosphere_sources/weather_20260604_20260614.csv"
CASES = {                    # name: (phase, backend, box material, warm-up, repeats)
    "p0_gpu": ("P0", "gpu", "armor_olive", 1, 5),
    "p0_cpu": ("P0", "cpu", "armor_olive", 1, 5),
    "p1_gpu_steel": ("P1", "gpu", "armor_olive", 1, 5),
    "p1_gpu_concrete": ("P1", "gpu", "concrete_pavement", 1, 5),
    "p1_cpu_steel": ("P1", "cpu", "armor_olive", 0, 1),
    "p1_cpu_concrete": ("P1", "cpu", "concrete_pavement", 0, 1),
    "p1_gpu_slab20": ("P1", "gpu", "bench_slab20", 1, 5),
    "p1_cpu_slab20": ("P1", "cpu", "bench_slab20", 0, 1),
}
MEM = 8 * 2 ** 30
LIMITS = {                   # REQ-019 / Q-06
    "p0_gpu": {"total": 5.0, "peak_rss_bytes": MEM},
    "p0_cpu": {"total": 120.0, "peak_rss_bytes": MEM},
    **{c: ({"prepare": 600.0, "peak_rss_bytes": MEM} if c.startswith("p1_cpu") else {"peak_rss_bytes": MEM})
       for c in CASES if c.startswith("p1_")},
}


def one(case: str, out: Path) -> None:
    sys.path.insert(0, str(REPO / "src"))
    from radarsim.runner import probe_gpu

    from irsim.runner.run import run_benchmark
    from irsim.scenarios import benchmark_config

    phase, backend, mat, warm, rep = CASES[case]
    work = Path(tempfile.mkdtemp(prefix=f"bench_{case}_"))
    cfg = benchmark_config(work, phase, WEATHER, backend=backend, box_material=mat)
    probe = probe_gpu if backend == "gpu" else (lambda: False)
    p = run_benchmark(cfg, work / "bench", n_warmup=warm, n_repeat=rep, limits=LIMITS[case], device_probe=probe)
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc.update(case=case, phase=phase, backend_requested=backend, box_material=mat)
    (out / f"{case}.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(case, round(doc["total_s"], 1), "s", doc["backend_used"], flush=True)


def main():
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    wanted = sys.argv[2:] or list(CASES)
    if len(wanted) == 1 and sys.argv[2:]:
        one(wanted[0], out)
        return
    for case in wanted:
        subprocess.run([sys.executable, __file__, str(out), case], check=True)
    sys.path.insert(0, str(REPO / "src"))
    from irsim.runner.run import judge_benchmark

    summary = {}
    for case in CASES:
        f = out / f"{case}.json"
        if f.exists():
            d = json.loads(f.read_text(encoding="utf-8"))
            d["limits"] = LIMITS[case]
            d["pass"] = judge_benchmark(d["stages"], d["peak_rss_bytes"], LIMITS[case])
            f.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
            summary[case] = {"total_s": round(d["total_s"], 2), "stages_s": {k: round(v, 2) for k, v in d["stages"].items()},
                             "peak_rss_gb": round((d["peak_rss_bytes"] or 0) / 2 ** 30, 2),
                             "gpu_pool_gb": round((d["gpu_pool_bytes"] or 0) / 2 ** 30, 2),
                             "backend_used": d["backend_used"], "runs": f"{d['n_warmup']}+{d['n_repeat']}",
                             "box_material": d["box_material"], "limits": d["limits"], "pass": d["pass"]}
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
