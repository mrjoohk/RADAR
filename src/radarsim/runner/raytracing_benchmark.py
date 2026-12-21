"""UF-09-08 run_raytracing_benchmark: ray tracing performance record of the urban reference scene (REQ-036).

Each backend runs in its own process so that the peak host memory of one does not hide the other's."""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

from ..errors import BackendError, RadarSimError
from .core import _peak_rss, code_version, hardware_spec, probe_gpu, run_scenario

RESULT_NAME = "p1_raytracing_urban0.json"
GEO_RESULT_NAME = "p1_geo_georeg0.json"          # P1-4 GEOREG0 record (REQ-042)
VOLUME_RESULT_NAME = "p1_volume_georeg0.json"   # P1-5 GEOREG0 + land cover record (REQ-049)


def _child(job_path: str) -> None:
    """Entry point of the benchmark process: run one config and write its record."""
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    res = run_scenario(job["config"], None, job["run_dir"], {"backend": job["backend"], "gpu_fallback": "forbid",
                                                             "profile": True, **job["options"]})
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    rt = md["raytracing"]
    wall = {r.stage: r.wall_s for r in res.stage_records}
    dev = [r.peak_device_mem_b for r in res.stage_records if r.peak_device_mem_b is not None]
    sc = rt["stage_s"]
    rec = {"backend_used": res.backend_used, "hardware": hardware_spec(), "code_version": code_version(),
           "n_pulses": md["platform"]["n_pulses"], "n_blocks": rt["n_blocks"], "block_deg": rt["block_deg"],
           "bvh_build_s": sc["bvh"], "rays_by_order": rt["rays_by_order"],
           "n_equivalents": rt["equivalents_by_order"], "n_occluded_pairs": rt["n_occluded_pairs"],
           "stage_s": {"scene": wall["scene"], "visibility": sc["visibility"], "paths": sc["chains"] + sc["mixed"],
                       "raw": wall["raw"], "bp": wall["bp"], "total": sum(wall.values())},
           "peak_host_mem_b": _peak_rss(), "peak_device_mem_b": max(dev) if dev else None,
           "warnings": [list(w) for w in res.warnings], "slc_sha256": md["products"]["slc"]["sha256"]}
    if job.get("geo_fields"):                  # P1-4: geo stage times, sub-scatterers, triangles, truth-map time
        gs = res_geo_timing(job["config"])
        rec["geo_s"] = gs
        rec["truth_maps_s"] = wall.get("truth_maps")
        mesh = [s for s in md["scene_truth"] if s.get("kind") in ("mesh", "building")]
        rec["n_subscatterers"] = int(sum(s["n_points"] for s in mesh))
        rec["n_triangles"] = int(sum(s["n_triangles"] for s in mesh))
        rec["n_buildings"] = sum(1 for b in md["scene_geo"]["buildings"] if b["included"])
        rec["stage_s"]["geo"] = wall.get("geo")
        if "land_cover" in wall:               # P1-5: land-cover and volume stages, volume and water sub-scatterers
            geo = next(s for s in md["scene_truth"] if s.get("land_cover"))
            table = md["scene_geo"]["land_cover"]["classes"]
            by = geo["land_cover"]["class_sub_scatterers"]
            rec["stage_s"]["land_cover"] = wall["land_cover"]
            rec["stage_s"]["volume"] = wall.get("volume")
            rec["n_volume_subscatterers"] = int(sum(s["volume"]["n_volume"] for s in md["scene_truth"]
                                                    if s.get("volume")))
            rec["n_water_subscatterers"] = int(sum(n for k, n in by.items() if table[k]["kind"] == "water"))
            rec["class_sub_scatterers"] = by
    Path(job["result"]).write_text(json.dumps(rec, indent=1), encoding="utf-8")


def res_geo_timing(config: dict) -> dict:
    """{read, terrain, buildings} s of the geo scene, measured by a fresh validation in this process."""
    from ..config import validate_config
    gs = validate_config(config).derived.geo_scene
    return {k: float(v) for k, v in gs.timing_s.items()} if gs is not None else {}


def _run(config: dict, backend: str, work: Path, name: str, options: dict, geo_fields: bool = False
         ) -> tuple[dict, Path]:
    run_dir, result, job = work / name, work / f"{name}.json", work / f"{name}_job.json"
    job.write_text(json.dumps({"config": config, "backend": backend, "run_dir": str(run_dir), "result": str(result),
                               "options": options, "geo_fields": geo_fields}), encoding="utf-8")
    src = str(Path(__file__).resolve().parents[2])
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in (src, os.environ.get("PYTHONPATH")) if p),
           "PYTHONIOENCODING": "utf-8"}
    code = "import sys; from radarsim.runner.raytracing_benchmark import _child; _child(sys.argv[1])"
    p = subprocess.run([sys.executable, "-c", code, str(job)], env=env, capture_output=True, encoding="utf-8",
                       errors="replace")
    if p.returncode != 0 or not result.exists():
        tail = "\n".join((p.stderr or "").strip().splitlines()[-5:])
        raise RadarSimError("benchmark_run_failed", None, f"{backend}: {tail}")
    return json.loads(result.read_text(encoding="utf-8")), run_dir


def _load_slc(run_dir: Path):
    from ..products import load_product_array
    md = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))
    return load_product_array(run_dir, md["products"]["slc"])


def slc_difference_db(a, ref) -> float:
    """10 log10(sum|a - ref|^2 / sum|ref|^2), accumulated row by row."""
    num = den = 0.0
    for i in range(ref.shape[0]):
        r = np.asarray(ref[i], np.complex128)
        num += float(np.sum(np.abs(np.asarray(a[i], np.complex128) - r) ** 2))
        den += float(np.sum(np.abs(r) ** 2))
    return 10.0 * float(np.log10(num / den)) if num > 0.0 else -400.0


def run_raytracing_benchmark(config: dict, output_dir: Path | str, backends: tuple = ("cpu", "gpu"),
                             reference_block_deg: float | None = None, work_dir: Path | str | None = None,
                             options: dict | None = None, record_name: str = RESULT_NAME, geo_fields: bool = False
                             ) -> Path:
    """Write the record (default p1_raytracing_urban0.json) with one entry per backend; returns its path.

    Args:
        config: scenario with mesh targets and the slc product (scenarios.urban0_config).
        output_dir: folder of the JSON record. Entries of other backends already in it are kept.
        backends: subset of ("cpu", "gpu"); a missing GPU is recorded as skipped, not replaced by the CPU.
        reference_block_deg: also compare the configured block size with this finer block on the GPU.
        work_dir: folder of the products, <work_dir>/<backend> (default <output_dir>/raytracing_runs).
        options: extra run_scenario options, e.g. evaluate / eval_spec.
        record_name: file name of the record (P1-4: GEO_RESULT_NAME for GEOREG0).
        geo_fields: add geo_s {read, terrain, buildings}, truth_maps_s, n_subscatterers, n_triangles, n_buildings
            and stage_s.geo (P1-4, REQ-042).

    Raises:
        RadarSimError: a run failed; nothing is written.
    """
    out = Path(output_dir)
    work = Path(work_dir) if work_dir is not None else out / "raytracing_runs"
    work.mkdir(parents=True, exist_ok=True)
    unknown = set(backends) - {"cpu", "gpu"}
    if unknown:
        raise BackendError("unknown backend", f"{sorted(unknown)}")
    gpu = probe_gpu()
    entries, diff = {}, None
    for b in backends:
        if b == "gpu" and not gpu:
            entries[b] = {"skipped": "no CUDA device"}
            continue
        entries[b], _ = _run(config, b, work, b, dict(options or {}), geo_fields)
    if reference_block_deg is not None and gpu and "gpu" in backends:
        fine = copy.deepcopy(config)
        fine["raytracing"].update({"update": "block", "block_deg": float(reference_block_deg)})
        rec, fine_dir = _run(fine, "gpu", work, "gpu_reference", {})
        diff = {"block_deg": entries["gpu"]["block_deg"], "reference_block_deg": float(reference_block_deg),
                "diff_energy_db": slc_difference_db(_load_slc(work / "gpu"), _load_slc(fine_dir)),
                "reference_stage_s": rec["stage_s"]}
    path = out / record_name
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data.setdefault("backends", {}).update(entries)
    data["block_vs_reference"] = diff if diff is not None else data.get("block_vs_reference")
    out.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return path


# ------------------------------------------------------------------ P2-1 (2026-12-18, REQ-056)
PLATFORM_RESULT_NAME = "p2_platform.json"
PLATFORM_STAGES = ("flight_generation", "trajectory", "attitude", "scene", "raw", "bp")


def _platform_child(job_path: str) -> None:
    """Benchmark process of one P2-1 scene: stage times, peak host and device memory."""
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    res = run_scenario(job["config"], None, job["run_dir"], {"backend": job["backend"], "gpu_fallback": "forbid",
                                                             "profile": True})
    wall = {r.stage: r.wall_s for r in res.stage_records}
    dev = [r.peak_device_mem_b for r in res.stage_records if r.peak_device_mem_b is not None]
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    stages = tuple(job.get("stages", PLATFORM_STAGES))
    total = sum(v for k, v in wall.items() if k != "atmosphere")     # atmosphere time lies inside raw/bp/calibration
    rec = {"backend_used": res.backend_used, "hardware": hardware_spec(), "code_version": code_version(),
           "n_pulses": md["platform"]["n_pulses"],
           "stage_s": {**{k: wall.get(k) for k in stages}, "total": total},
           "peak_host_mem_b": _peak_rss(), "peak_device_mem_b": max(dev) if dev else None,
           "warnings": [list(w) for w in res.warnings], "slc_sha256": md["products"]["slc"]["sha256"]}
    Path(job["result"]).write_text(json.dumps(rec, indent=1), encoding="utf-8")


ATMOSPHERE_RESULT_NAME = "p2_atmosphere.json"                     # P2-2 (2026-12-21, REQ-061)
ATMOSPHERE_STAGES = ("config", "atmosphere", "raw", "bp", "calibration")


def run_platform_benchmark(configs: dict, output_dir: Path | str, backends: tuple = ("cpu", "gpu"),
                           work_dir: Path | str | None = None, record_name: str = PLATFORM_RESULT_NAME,
                           stages: tuple = PLATFORM_STAGES) -> Path:
    """UF-09-08 (P2-1): one record entry per scene and backend in reports/performance/p2_platform.json, each backend
    in its own process; a missing GPU is recorded as skipped with the reason (the CPU entry stays).

    Args:
        configs: {scene name: config} (ATT0, CRAB0, TURB0A, CURV0).
        output_dir: folder of the JSON record; entries of other scenes already in it are kept.
    """
    out = Path(output_dir)
    work = Path(work_dir) if work_dir is not None else out / "platform_runs"
    work.mkdir(parents=True, exist_ok=True)
    gpu = probe_gpu()
    path = out / record_name
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    scenes = data.setdefault("scenes", {})
    src = str(Path(__file__).resolve().parents[2])
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in (src, os.environ.get("PYTHONPATH")) if p),
           "PYTHONIOENCODING": "utf-8"}
    for name, cfg in configs.items():
        entry = {}
        for b in backends:
            if b == "gpu" and not gpu:
                entry[b] = {"skipped": "no CUDA device"}
                continue
            run_dir, result, job = work / f"{name}_{b}", work / f"{name}_{b}.json", work / f"{name}_{b}_job.json"
            job.write_text(json.dumps({"config": cfg, "backend": b, "run_dir": str(run_dir), "result": str(result),
                                       "stages": list(stages)}), encoding="utf-8")
            code = "import sys; from radarsim.runner.raytracing_benchmark import _platform_child; " \
                   "_platform_child(sys.argv[1])"
            p = subprocess.run([sys.executable, "-c", code, str(job)], env=env, capture_output=True,
                               encoding="utf-8", errors="replace")
            if p.returncode != 0 or not result.exists():
                tail = "\n".join((p.stderr or "").strip().splitlines()[-5:])
                raise RadarSimError("benchmark_run_failed", None, f"{name} {b}: {tail}")
            entry[b] = json.loads(result.read_text(encoding="utf-8"))
        scenes[name] = entry
    out.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return path
