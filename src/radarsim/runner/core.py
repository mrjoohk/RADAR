"""IF-09 — run orchestration (public API).

UF-09-01 make_rng_streams   UF-09-02 select_backend   UF-09-04 profile_stage
UF-09-05 run_scenario       UF-09-06 run_benchmark    (UF-09-03 in radarsim.trace, UF-09-07 in array_store.py)
"""
from __future__ import annotations

import ctypes
import dataclasses
import gc
import hashlib
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .. import __version__
from ..errors import BackendError, ConfigError, ProductError, RadarSimError, RunLog
from ..trace import current_trace, set_flag, trace_context
from ..types import BackendHandle, RunResult, StageRecord, StateVectors
from .array_store import ArrayStore


# ------------------------------------------------------------------ UF-09-01
def _check_seed(seed, key: str) -> int:
    if not isinstance(seed, (int, np.integer)) or isinstance(seed, bool) or not (0 <= int(seed) < 2 ** 63):
        raise ConfigError(key, "invalid_seed", f"{seed!r}", seed)
    return int(seed)


CHANNEL_INDEX = {"HH": 0, "HV": 1, "VH": 2, "VV": 3}


def make_rng_streams(seed: int, scene_seed: int | None = None, channel: str | None = None):
    """(scene, noise) host PCG64 streams. scene = SeedSequence(scene_seed or seed).spawn(2)[0],
    noise = SeedSequence(seed).spawn(2)[1]; scene_seed None (or = seed) gives the P0 streams.
    P1-2 (2026-12-07): with a polarization channel the noise stream is SeedSequence(seed).spawn(2)[1].spawn(4)[c]
    (c = HH 0, HV 1, VH 2, VV 3), so each channel has independent thermal noise; channel None keeps P1-3."""
    s = _check_seed(seed, "run.seed")
    s_scene_seed = s if scene_seed is None else _check_seed(scene_seed, "scene.seed")
    _, s_noise = np.random.SeedSequence(s).spawn(2)
    if channel is not None:
        if channel not in CHANNEL_INDEX:
            raise ConfigError("radar.polarization", "invalid_choice", f"{channel!r}", channel)
        s_noise = s_noise.spawn(4)[CHANNEL_INDEX[channel]]
    s_scene = np.random.SeedSequence(s_scene_seed).spawn(2)[0]
    return np.random.Generator(np.random.PCG64(s_scene)), np.random.Generator(np.random.PCG64(s_noise))


def make_pol_rng(scene_seed: int) -> np.random.Generator:
    """P1-2 pol stream SeedSequence(scene_seed or run.seed).spawn(4)[3]: phi', phi'' of scattering faces (UF-03-16);
    shared by runs that differ only in polarization, distinct from the scene/noise/epoch streams."""
    s = _check_seed(scene_seed, "scene.seed")
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(s).spawn(4)[3]))


def make_volume_rng(scene_seed: int) -> np.random.Generator:
    """P1-5 volume stream SeedSequence(scene_seed or run.seed).spawn(5)[4]: volume rows of canopies (UF-03-25/27);
    distinct spawn key from the scene, noise, epoch and pol streams."""
    s = _check_seed(scene_seed, "scene.seed")
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(s).spawn(5)[4]))


def make_turbulence_rng(seed: int) -> np.random.Generator:
    """P2-1 turbulence stream SeedSequence(run.seed).spawn(6)[5] (UF-09-01, P21-D6). The first five children of
    spawn(6) equal spawn(5), so every existing stream is unchanged. It depends on run.seed only: a repeat pass with the
    same scene.seed and another run.seed flies through another turbulence realisation."""
    s = _check_seed(seed, "run.seed")
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(s).spawn(6)[5]))


def make_epoch_rng(epoch_seed: int | None):
    """P1-3 epoch stream SeedSequence(epoch_seed).spawn(3)[2] (distinct spawn key from scene/noise); None -> None."""
    if epoch_seed is None:
        return None
    s = _check_seed(epoch_seed, "scene.epoch.seed")
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(s).spawn(3)[2]))


# ------------------------------------------------------------------ UF-09-02
def probe_gpu() -> bool:
    """CuPy import, device count and one real kernel execution."""
    try:
        import cupy as cp
        if cp.cuda.runtime.getDeviceCount() < 1:
            return False
        return int(cp.arange(8, dtype=cp.int32).sum().get()) == 28
    except Exception:
        return False


def select_backend(requested: str, gpu_fallback: str = "allow", device_probe: Callable[[], bool] = probe_gpu,
                   method_backends: frozenset = frozenset({"cpu", "gpu"})):
    """Returns (BackendHandle, backend_used, fallback_reason | None)."""
    if requested not in ("auto", "cpu", "gpu"):
        raise ConfigError("run.backend", "invalid_choice", requested, requested)
    if requested == "cpu":
        return BackendHandle("cpu", np), "cpu", None
    if "gpu" not in method_backends:
        reason = "synthesis method supports cpu only"
        if requested == "gpu" and gpu_fallback == "forbid":
            raise BackendError("gpu", reason)
        return BackendHandle("cpu", np), "cpu", reason
    ok = bool(device_probe())
    if ok:
        import cupy as cp  # pragma: no cover - requires a GPU
        return BackendHandle("gpu", cp), "gpu", None
    reason = "GPU probe failed (CuPy import, device or kernel)"
    if requested == "gpu" and gpu_fallback == "forbid":
        raise BackendError("gpu", reason)
    return BackendHandle("cpu", np), "cpu", reason


# ------------------------------------------------------------------ UF-09-04
def _peak_rss() -> int:
    """Peak working set (Windows) or max RSS of this process in bytes; 0 if the platform call fails."""
    try:
        if sys.platform == "win32":
            from ctypes import wintypes

            class PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
            # explicit types: the default int return type truncates the 64-bit pseudo-handle and the call fails
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            get = ctypes.WinDLL("psapi").GetProcessMemoryInfo
            get.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
            get.restype = wintypes.BOOL
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            if not get(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
                return 0
            return int(pmc.PeakWorkingSetSize)
        import resource
        return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
    except Exception:
        return 0


def profile_stage(stage: str, fn: Callable[[], Any], backend: BackendHandle, enabled: bool = True,
                  records: list | None = None):
    """Run fn, measuring wall time and peak memory. Returns (result, StageRecord | None)."""
    if not enabled:
        return fn(), None
    started = not tracemalloc.is_tracing()
    if started:
        tracemalloc.start()
    tracemalloc.reset_peak()
    if backend.kind == "gpu":  # pragma: no cover
        backend.xp.cuda.Device().synchronize()
    t0 = time.perf_counter()
    status = "ok"
    try:
        result = fn()
    except Exception:
        status = "error"
        raise
    finally:
        if backend.kind == "gpu":  # pragma: no cover
            backend.xp.cuda.Device().synchronize()
        wall = time.perf_counter() - t0
        _, peak = tracemalloc.get_traced_memory()
        if started:
            tracemalloc.stop()
        dev = None
        if backend.kind == "gpu":  # pragma: no cover
            dev = int(backend.xp.get_default_memory_pool().total_bytes())
        rec = StageRecord(stage, float(wall), int(max(peak, 0)), dev, backend.kind, status)
        if records is not None:
            records.append(rec)
    return result, rec


# ------------------------------------------------------------------ helpers
def code_version() -> str:
    v = __version__
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5,
                             cwd=Path(__file__).resolve().parent).stdout.strip()
        if sha:
            v += f"+g{sha}"
    except Exception:
        pass
    return v


def input_hash(config_hash: str, state_vectors: StateVectors | None, mesh_sha256: tuple = ()) -> str:
    """SHA-256(config_hash || state vectors || mesh file hashes); the config_hash itself without external inputs."""
    if state_vectors is None and not mesh_sha256:
        return config_hash
    h = hashlib.sha256()
    h.update(config_hash.encode("ascii"))
    if state_vectors is not None:
        h.update(state_vectors.to_bytes())
    for s in mesh_sha256:                                      # P1-1 (P11-D4): file meshes in target order
        h.update(s.encode("ascii"))
    return h.hexdigest()


def _check_output_dir(out: Path) -> None:
    if out.exists() and any(out.iterdir()):
        raise ProductError("output_dir not empty", str(out))


def _cleanup_outputs(out: Path, store: ArrayStore | None, pre_existing: bool) -> None:
    if store is not None:
        store.discard_all()
    from ..products.metadata import ARRAY_NAMES            # every array product, truth maps and subapertures included
    for name in ARRAY_NAMES:
        p = out / f"{name}.npy"
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass
    for p in (out / "metadata.json", out / "products.h5"):
        if p.exists():
            p.unlink()
    shutil.rmtree(out / ".partial", ignore_errors=True)
    if not pre_existing:
        try:
            out.rmdir()
        except OSError:
            pass


def _stub(a):
    a = a if hasattr(a, "shape") else np.asarray(a)
    return np.lib.stride_tricks.as_strided(np.zeros(1, a.dtype), shape=a.shape, strides=(0,) * len(a.shape))


def _shape_only(obj, *fields):
    """Copy of a frozen product object whose store-backed arrays are replaced by zero-stride stubs."""
    if obj is None:
        return None
    rep = {f: _stub(getattr(obj, f)) for f in fields if isinstance(getattr(obj, f), np.memmap)}
    return dataclasses.replace(obj, **rep) if rep else obj


# ------------------------------------------------------------------ UF-09-05
def _run_once(config, state_vectors, out: Path, opts: dict, backend_req: str, records: list) -> RunResult:
    from ..config import run_log_from, validate_config, range_window_spec
    from ..trajectory import build_platform_state
    from ..scene import build_scene_and_mesh
    from ..signal import synthesize_echo
    from ..signal.registry import lookup_synthesizer
    from ..imaging import form_slc
    from ..calibration import calibrate_slc
    from ..products import write_products
    prof = bool(opts.get("profile", False))
    from ..atmosphere import timer_value as _atm_timer
    atm_t0 = _atm_timer()                                    # P2-2 (UF-09-04): atmosphere time of this run
    cpu = BackendHandle("cpu", np)
    vc, _ = profile_stage("config", lambda: validate_config(config, backend=backend_req,
                                                            turbulence_rng=make_turbulence_rng), cpu, prof, records)
    _tr0 = current_trace()
    fg = _tr0.flags.get("flight_generation_s") if _tr0 is not None else None
    if prof and fg is not None and records and records[-1].stage == "config":   # P2-1: flight generation stage
        c = records.pop()
        records.append(dataclasses.replace(c, wall_s=max(c.wall_s - fg, 0.0)))
        records.append(dataclasses.replace(c, stage="flight_generation", wall_s=float(fg)))
    from ..products.platform_meta import p21_flags
    if p21_flags(vc) is not None:                              # P2-1 (UF-07-01)
        set_flag("p21", p21_flags(vc))
    _gs = getattr(vc.derived, "geo_scene", None)
    if prof and _gs is not None and records and records[-1].stage == "config":   # P1-4: IF-11 time as its own stage
        g = float(sum(v for k, v in _gs.timing_s.items() if k != "land_cover"))
        lc_s = _gs.timing_s.get("land_cover")
        c = records.pop()
        records.append(dataclasses.replace(c, wall_s=max(c.wall_s - g - (lc_s or 0.0), 0.0)))
        records.append(dataclasses.replace(c, stage="geo", wall_s=g))
        if lc_s is not None:                                   # P1-5: land-cover read and lookup as its own stage
            records.append(dataclasses.replace(c, stage="land_cover", wall_s=float(lc_s)))
    log = run_log_from(vc)
    fallback = opts.get("gpu_fallback", vc["run.gpu_fallback"])
    synth = lookup_synthesizer(vc["synthesis.method"]) if vc["run.mode"] == "truth" else None
    method_backends = synth.supported_backends if synth is not None else frozenset({"cpu"})
    backend, used, reason = select_backend(backend_req, fallback, opts.get("device_probe", probe_gpu), method_backends)
    if reason and backend_req == "gpu":
        log.warn("GPU_FALLBACK", reason)
    channel = vc.get("radar.polarization")
    rng_scene, rng_noise = make_rng_streams(vc["run.seed"], vc.get("scene.seed"), channel)
    epoch = vc.get("scene.epoch")
    rng_epoch = make_epoch_rng(epoch["seed"] if epoch is not None else None)
    # P1-2: pol stream keyed by scene.seed (or run.seed), shared by runs that differ only in polarization
    rng_pol = None if channel is None else make_pol_rng(
        vc.get("scene.seed") if vc.get("scene.seed") is not None else vc["run.seed"])
    # P1-5: volume stream only with volume rows (volume targets or land-cover volume classes)
    gs0 = getattr(vc.derived, "geo_scene", None)
    lc0 = getattr(gs0, "land_cover", None) if gs0 is not None else None
    has_vol = any(t.get("kind") == "volume" for t in vc["scene.targets"]) or (
        lc0 is not None and any(lc0.class_table[c]["kind"] == "volume" for c in lc0.codes_in_region))
    rng_volume = make_volume_rng(vc.get("scene.seed") if vc.get("scene.seed") is not None else vc["run.seed"]) \
        if has_vol else None
    set_flag("mode", vc["run.mode"])
    ps, _ = profile_stage("trajectory", lambda: build_platform_state(vc, state_vectors), cpu, prof, records)
    _tr1 = current_trace()
    att_s = _tr1.flags.get("attitude_s") if _tr1 is not None else None
    if prof and att_s is not None and records and records[-1].stage == "trajectory":   # P2-1: attitude stage
        c = records.pop()
        records.append(dataclasses.replace(c, wall_s=max(c.wall_s - att_s, 0.0)))
        records.append(dataclasses.replace(c, stage="attitude", wall_s=float(att_s)))
    (sc, mesh), _ = profile_stage("scene", lambda: build_scene_and_mesh(vc, rng_scene, log, rng_epoch, rng_pol,
                                                                        rng_volume), cpu, prof, records)
    _tr = current_trace()
    vol_s = _tr.flags.get("volume_s") if _tr is not None else None
    if prof and vol_s is not None and records and records[-1].stage == "scene":   # P1-5: volume rows as their own stage
        c = records.pop()
        records.append(dataclasses.replace(c, wall_s=max(c.wall_s - vol_s, 0.0)))
        records.append(dataclasses.replace(c, stage="volume", wall_s=float(vol_s)))
    lit, rt_summary = sc, None
    if mesh is not None:                                       # P1-1: IF-10 between the scene and the synthesis
        from ..raytracing import trace_scene
        (traced_sc, rt_warn), _ = profile_stage("raytracing", lambda: trace_scene(vc, ps, sc, mesh, backend), backend,
                                                prof, records)
        log.extend(rt_warn)
        lit, rt_summary = traced_sc.scatterers, traced_sc.summary
    store = ArrayStore(out)
    try:
        echo, _ = profile_stage("raw", lambda: synthesize_echo(vc, ps, lit, rng_noise, backend, store, log),
                                backend, prof, records)
        products = set(vc["output.products"])
        slc = cal = None
        if products & {"slc", "beta0_db", "sigma0_db", "truth_maps"} or opts.get("evaluate"):
            slc, _ = profile_stage("bp", lambda: form_slc(echo, ps, vc, backend, store, log), backend, prof, records)
        if products & {"beta0_db", "sigma0_db"} or opts.get("evaluate"):
            cal, _ = profile_stage("calibration", lambda: calibrate_slc(slc, ps, vc, store, log, backend), backend,
                                   prof, records)
        truth = None
        gs = getattr(vc.derived, "geo_scene", None)
        if "truth_maps" in products:                       # P1-4: IF-12 on the CPU after imaging (P14-D4)
            from ..truth import assemble_truth_maps
            origin, tdir = truth_track(ps)
            truth, _ = profile_stage("truth_maps", lambda: assemble_truth_maps(gs, slc.grid, origin, tdir), cpu, prof,
                                     records)
            truth = dataclasses.replace(truth, omitted_targets=tuple(
                str(t["id"]) for t in vc["scene.targets"] if t.get("kind") != "geo"))   # IF-12: maps cover the geo scene only
        tr = current_trace()
        if gs is not None:
            set_flag("geo", {"floor_m": gs_rule(vc)["floor_m"], "default_levels": gs_rule(vc)["default_levels"],
                             "truth_maps": truth is not None})
        if slc is None and tr is not None:
            tr.flags.setdefault("processing_delay_model", "not imaged")
            tr.flags.setdefault("range_window", range_window_spec(vc.values).as_dict())
            tr.flags.setdefault("range_compression", "matched_filter")
        ext = tuple(m.sha256 for m in vc.derived.meshes.values() if m.sha256 is not None)
        if gs is not None:                                 # P1-4: the buildings file (the DEM is the terrain mesh's sha256)
            ext = ext + (gs.source["buildings"]["sha256"],)
            if gs.land_cover is not None:                  # P1-5: land-cover and canopy-height files
                ext = ext + tuple(f["sha256"] for f in gs.land_cover.files)
        ih = input_hash(vc.config_hash, state_vectors, ext)
        run_info = {"config_hash": vc.config_hash, "input_hash": ih, "seed": vc["run.seed"], "backend_used": used,
                    "code_version": code_version(), "warnings": list(log.entries)}
        if rt_summary is not None:
            run_info["raytracing"] = rt_summary.as_dict()
        if gs is not None:
            run_info["scene_geo"] = gs.as_metadata(ps.frame)
        if truth is not None:
            run_info["truth_maps"] = truth.as_metadata()
        from ..products.platform_meta import platform_record
        rec = platform_record(vc, ps, _frame_in(vc, state_vectors), slc.grid if slc is not None else None)
        if rec is not None:                                  # P2-1 (UF-07-02)
            run_info["platform_p21"] = rec
        if prof and getattr(vc.derived, "atmosphere", None) is not None:   # P2-2 (UF-09-04): summed UF-04-21/25 time
            from ..atmosphere import timer_value
            records.append(StageRecord("atmosphere", float(timer_value() - atm_t0), 0, None, used))
        from ..products.atmosphere_meta import atmosphere_flags, atmosphere_record
        arec = atmosphere_record(vc, ps, slc.grid if slc is not None else None)
        if arec is not None:                                 # P2-2 (UF-07-01, UF-07-02)
            run_info["atmosphere"] = arec
            set_flag("atmosphere_p22", atmosphere_flags(vc))
        # release memmap views so ArrayStore.finalize can rename (Windows); metadata needs shapes only
        prods = {"echo": _shape_only(echo, "data"), "slc_image": _shape_only(slc, "slc", "slc_subaperture"),
                 "calibrated": _shape_only(cal, "beta0_db", "sigma0_db"), "truth_maps": truth}
        del echo, slc, cal
        gc.collect()
        bundle, _ = profile_stage("products", lambda: write_products(
            prods, tr, run_info, out, vc["output.format"], store, vc, ps, sc), cpu, prof, records)
        metrics_path = None
        if opts.get("evaluate"):
            from ..evaluation import evaluate_products
            paths, _ = profile_stage("evaluation", lambda: evaluate_products(
                bundle, sc, ps, vc, opts.get("eval_spec", {"metrics": ["psf", "position", "point_rcs",
                                                                       "distributed", "nesz"]})), cpu, prof, records)
            metrics_path = paths.get("metrics")
        # intermediate arrays that were not requested as products (raw when only slc is asked for, slc and
        # beta0_db when only sigma0_db is) are deleted with .partial; finalized products are not in the store
        store.discard_all()
    except BaseException:
        store.discard_all()
        raise
    return RunResult(bundle, ih, used, list(log.entries), metrics_path, None, tuple(records))


def truth_track(ps) -> tuple:
    """IF-12 track of the truth maps: the aperture-centre pulse position and its unit velocity; P2-1 (UF-12-04): with a
    flight plan the direction is the horizontal u_ref (the turbulent velocity sway stays out of the truth geometry)."""
    k = ps.pos_m.shape[0] // 2
    v = np.asarray(ps.aperture_ref if ps.source == "flight_plan" else ps.vel_mps[k], np.float64)
    return ps.pos_m[k], v / np.linalg.norm(v)


def _frame_in(vc, state_vectors) -> str:
    """Input frame of the trajectory source (metadata.platform.frame_in, P2-1)."""
    mode = vc["platform.mode"]
    if mode == "flight_plan":
        return "flight_plan"
    if mode != "external":
        return "enu"
    if state_vectors is not None:
        return getattr(state_vectors, "frame_in", "enu")
    try:
        with np.load(Path(vc["platform.external.source"]), allow_pickle=False) as z:
            return str(np.asarray(z["frame"]).reshape(-1)[0]) if "frame" in z.files else "enu"
    except (OSError, ValueError):
        return "enu"


def gs_rule(vc) -> dict:
    """Height rule actually used for the geo target (defaults filled)."""
    from ..geo.buildings import DEFAULT_RULE
    t = next(t for t in vc["scene.targets"] if t.get("kind") == "geo")
    hr = t.get("height_rule") or {}
    return {"floor_m": hr.get("floor_m", DEFAULT_RULE["floor_m"]),
            "default_levels": {**DEFAULT_RULE["default_levels"], **hr.get("default_levels", {})}}


def run_scenario(config, state_vectors: StateVectors | None = None, output_dir: Path | str = "run_output",
                 options: dict | None = None) -> RunResult:
    """IF-09 public API: config -> products (+ optional evaluation)."""
    opts = dict(options or {})
    out = Path(output_dir)
    _check_output_dir(out)
    pre_existing = out.exists()
    out.mkdir(parents=True, exist_ok=True)
    backend_req = opts.get("backend")
    if backend_req is None:
        try:
            backend_req = (config.get("run", {}) or {}).get("backend", "auto") if isinstance(config, dict) else "auto"
        except AttributeError:
            backend_req = "auto"
    records: list = []
    try:
        with trace_context() as tr:
            try:
                res = _run_once(config, state_vectors, out, opts, backend_req, records)
            except BackendError as first:
                if opts.get("gpu_fallback", "allow") != "allow" or backend_req == "cpu":
                    raise
                _cleanup_outputs(out, None, True)
                try:
                    res = _run_once(config, state_vectors, out, opts, "cpu", records)
                except RadarSimError as second:
                    raise RadarSimError("gpu_rerun_failed", None, f"gpu: {first}; cpu rerun: {second}") from second
                res = RunResult(res.bundle, res.input_hash, "cpu", res.warnings + [("GPU_FALLBACK", str(first))],
                                res.metrics_path, None, res.stage_records)
            _LAST_TRACE["trace"] = tr
            return res
    except RadarSimError:
        _cleanup_outputs(out, None, pre_existing)
        raise
    except Exception as exc:
        _cleanup_outputs(out, None, pre_existing)
        raise RadarSimError("internal", None, f"{exc.__class__.__name__}: {exc}") from exc


_LAST_TRACE: dict = {}


def last_trace():
    """ExecutionTrace of the most recent run_scenario call (test/debug aid)."""
    return _LAST_TRACE.get("trace")


# ------------------------------------------------------------------ UF-09-06
def hardware_spec() -> dict:
    spec = {"cpu_model": platform.processor() or "unknown", "cpu_cores": os.cpu_count() or "unknown",
            "ram_bytes": "unknown", "gpu_model": "unknown", "gpu_vram_mib": "unknown", "gpu_driver": "unknown",
            "python": sys.version.split()[0], "numpy": np.__version__, "platform": platform.platform()}
    try:
        import scipy
        spec["scipy"] = scipy.__version__
    except Exception:
        pass
    try:
        if sys.platform == "win32":
            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            ms = MS()
            ms.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            spec["ram_bytes"] = int(ms.ullTotalPhys)
        else:
            spec["ram_bytes"] = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except Exception:
        pass
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            name, mem, drv = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]
            spec.update({"gpu_model": name, "gpu_vram_mib": int(float(mem)), "gpu_driver": drv})
    except Exception:
        pass
    spec["evidence_complete"] = all(v != "unknown" for v in spec.values())
    return spec


def _bench_one(config, out: Path, n_warmup: int, n_repeat: int, opts: dict) -> dict:
    used = []
    stages: dict[str, list] = {}
    mem: dict[str, list] = {}
    raw_sha = set()
    walls = []
    for i in range(n_warmup + n_repeat):
        sub = out / (f"warmup_{i}" if i < n_warmup else f"repeat_{i - n_warmup}")
        t0 = time.perf_counter()
        res = run_scenario(config, None, sub, opts)
        wall = time.perf_counter() - t0
        if i < n_warmup:
            continue
        walls.append(wall)
        used.append(res.backend_used)
        for rec in res.stage_records:
            stages.setdefault(rec.stage, []).append(rec.wall_s)
            mem.setdefault(rec.stage, []).append(rec.peak_host_mem_b)
        md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
        if "raw" in md["products"]:
            raw_sha.add(md["products"]["raw"]["sha256"])
    return {"stages_median_s": {k: statistics.median(v) for k, v in stages.items()},
            "stages_all_s": stages,
            "total_wall_median_s": statistics.median(walls), "total_wall_all_s": walls,
            "peak_host_mem_b": {k: int(max(v)) for k, v in mem.items()},
            "peak_host_mem_total_b": int(max((max(v) for v in mem.values()), default=0)),
            "backend_used": used[0] if used else "unknown",
            "valid": len(set(used)) == 1,
            "raw_sha256": sorted(raw_sha)}


def run_benchmark(config, output_dir: Path | str, n_warmup: int = 1, n_repeat: int = 5,
                  options: dict | None = None, workers: list[int] | tuple[int, ...] | None = None,
                  time_limit_s: float | None = None) -> Path:
    """benchmark.json from n_warmup + n_repeat runs (medians). With `workers`, the runs are repeated for each
    processing.workers value and per-worker results, raw bit-identity and the cost model are added.

    Each run's run_scenario wall time (products written) is recorded; time_limit_s (REQ-024, Q-06) is judged
    against the median of the first worker setting. options["profile"] (default True) turns the per-stage
    tracemalloc records off for timing runs; the memory check then uses the process peak working set."""
    if n_repeat < 5:
        raise ConfigError("benchmark.n_repeat", "min_repeat_5", f"n_repeat={n_repeat}", n_repeat)
    from ..config import load_config_source, validate_config
    from ..scene import build_scene
    from ..signal.contributions import resolve_workers
    from ..trajectory import build_platform_state
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    opts = dict(options or {})
    opts.setdefault("profile", True)
    base = load_config_source(config)
    vc = validate_config(base)
    n_pulses = build_platform_state(vc, None).n_pulses
    n_scat = build_scene(vc, make_rng_streams(vc["run.seed"], vc.get("scene.seed"))[0], RunLog()).n
    sweep = list(workers) if workers else [vc["processing.workers"]]
    by_w = {}
    for w in sweep:
        cfg = {**base, "processing": {**base.get("processing", {}), "workers": w}}
        vw = validate_config(cfg)
        used_w, _ = resolve_workers(vw["processing.workers"], n_scat, vw["processing.memory_budget_gb"])
        r = _bench_one(cfg, out / f"workers_{used_w if w is not None else 'auto'}", n_warmup, n_repeat, opts)
        r["workers_requested"] = w
        r["workers_used"] = used_w
        by_w[str(used_w)] = r
    first = next(iter(by_w.values()))
    w1 = by_w.get("1")
    pairs = n_pulses * n_scat
    cost = {"n_pulses": n_pulses, "n_scatterers": n_scat, "pulse_scatterer_pairs": pairs, "by_workers": {}}
    for k, r in by_w.items():
        t_raw = r["stages_median_s"].get("raw", 0.0)
        e = {"raw_ns_per_pair": 1e9 * t_raw / pairs if pairs else None,
             "raw_ms_per_pulse": 1e3 * t_raw / n_pulses if n_pulses else None}
        if w1 is not None and t_raw > 0:
            sp = w1["stages_median_s"].get("raw", 0.0) / t_raw
            e.update({"raw_speedup_vs_1": sp, "raw_scaling_efficiency": sp / int(k)})
        cost["by_workers"][k] = e
    shas = {s for r in by_w.values() for s in r["raw_sha256"]}
    budget_b = vc["processing.memory_budget_gb"] * (1 << 30)
    rss = _peak_rss()
    if opts["profile"]:
        within_mem = all(r["peak_host_mem_total_b"] <= budget_b for r in by_w.values())
    else:
        within_mem = 0 < rss <= budget_b
    bench = {
        "stages_median_s": first["stages_median_s"],
        "stages_all_s": first["stages_all_s"],
        "peak_host_mem_b": first["peak_host_mem_b"],
        "peak_process_rss_b": rss,
        "backend_used": first["backend_used"],
        "n_repeat": n_repeat, "n_warmup": n_warmup, "warmup": n_warmup >= 1,
        "valid": all(r["valid"] for r in by_w.values()),
        "hardware": hardware_spec(),
        "workers": [r["workers_used"] for r in by_w.values()],
        "by_workers": by_w,
        "raw_bit_identical_across_workers": len(shas) <= 1,
        "cost_model": cost,
        "memory_budget_gb": vc["processing.memory_budget_gb"],
        "peak_host_mem_within_budget": within_mem,
        "total_wall_median_s": first["total_wall_median_s"],
        "total_wall_all_s": first["total_wall_all_s"],
        "time_limit": {"limit_s": time_limit_s, "total_wall_median_s": first["total_wall_median_s"],
                       "within_limit": None if time_limit_s is None
                       else bool(first["total_wall_median_s"] <= time_limit_s)},
    }
    path = out / "benchmark.json"
    path.write_text(json.dumps(bench, indent=1), encoding="utf-8")
    return path
