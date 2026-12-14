"""IF-09 products and metadata.

UF-09-01 init_partial_output   UF-09-02 write_frame     UF-09-03 build_metadata
UF-09-04 validate_ir_metadata  UF-09-05 finalize_products (write_ir_arrays)

Work happens in ``<output_dir>.partial``; on success the directory is renamed to output_dir.
radarsim's ArrayStore, sha256_file and schema checker are reused; radarsim write_arrays is not
(its array names are limited to radarsim products and its FileEntry has no unit, D-IR7).
"""
from __future__ import annotations

import gc
import hashlib
import json
import math
import os
import shutil
from dataclasses import dataclass, field
from datetime import timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from radarsim import errors as _rs
from radarsim.products.metadata import sha256_file, validate_metadata
from radarsim.runner.array_store import ArrayStore
from radarsim.trace import ExecutionTrace, traced

from ..errors import IrRunLog, ProductError, translate_radarsim_error
from ..types import FrameProducts, FrameSet, IrFileEntry, IrProductBundle

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schemas" / "metadata.schema.json"
H5_NAME = "products.h5"
TRUTH_LAYERS = ("material_id", "object_id", "temperature_k", "range_m", "sunlit", "view_zenith_deg", "v_sky")
TRUTH_DTYPES = {"material_id": np.int16, "object_id": np.int16, "temperature_k": np.float32,
                "range_m": np.float32, "sunlit": np.uint8, "view_zenith_deg": np.float32, "v_sky": np.float32}
UNITS = {"dn": "DN", "saturated": "", "dead": "", "radiance_ap": "W/(m2 sr)", "brightness_temp_k": "K",
         "truth_material_id": "", "truth_object_id": "", "truth_temperature_k": "K", "truth_range_m": "m",
         "truth_sunlit": "", "truth_view_zenith_deg": "deg", "truth_v_sky": "", "face_temperature_k": "K"}
FRAME_DTYPES = {"dn": np.uint16, "signal_ideal": np.float32, "saturated": np.uint8, "radiance_ap": np.float32,
                "brightness_temp_k": np.float32}
# module → equation reference recorded in model_assumptions
EQUATIONS = {
    "irsim.geometry.solar_position": "IR:REQ-004 Michalsky + Saemundsson refraction",
    "irsim.geometry.build_solar_spectrum": "IR:REQ-004 E_sun = pi B(5772 K) (R_sun/AU)^2 / d^2",
    "irsim.geometry.camera_pose": "IR:REQ-005 R = [r d f]",
    "irsim.atmosphere.homogeneous_state": "IR:REQ-007 exponential extinction, isothermal",
    "irsim.atmosphere.table_state": "IR:REQ-007 bilinear table",
    "irsim.radiometry.p0_sample_radiance": "IR:REQ-008 L = tau_v [eps B + rho/pi (E_sun tau_s cos_i + E_sky)] + L_path",
    "irsim.sensor.focal_plane_irradiance": "IR:REQ-009 E = pi tau_o L / (1 + 4F^2) cos^4",
    "irsim.sensor.build_system_mtf": "IR:REQ-009 MTF_sys",
    "irsim.sensor.photon_detector": "IR:REQ-010 photon",
    "irsim.sensor.bolometer_detector": "IR:REQ-010 bolometer",
    "irsim.scene.build_brdf_model": "IR:REQ-013 lambert / normalized lobe",
}


def array_specs(n_frames: int, ny: int, nx: int, truth: Sequence[str], phase: str, n_src_faces: int | None = None
                ) -> list:
    specs = [(name, (n_frames, ny, nx), dt) for name, dt in FRAME_DTYPES.items()]
    specs.append(("dead", (ny, nx), np.uint8))
    for layer in TRUTH_LAYERS:
        if layer in truth and (layer != "v_sky" or phase == "P1"):
            specs.append((f"truth_{layer}", (n_frames, ny, nx), TRUTH_DTYPES[layer]))
    if n_src_faces is not None:                                   # IR:REQ-022, exception to the [K, ny, nx] rule
        specs.append(("face_temperature_k", (n_frames, n_src_faces), np.float32))
    return specs


# ------------------------------------------------------------------ UF-09-01
@dataclass
class PartialOutput:
    output_dir: Path
    work_dir: Path
    store: ArrayStore
    specs: dict
    written: set = field(default_factory=set)

    def discard(self) -> None:
        try:
            self.store.discard_all()
        finally:
            gc.collect()
            shutil.rmtree(self.work_dir, ignore_errors=True)


@traced("irsim.products.init_partial_output")
def init_partial_output(output_dir: str | Path, specs: list) -> PartialOutput:
    """Check output_dir and allocate memory-mapped frame-axis arrays in <output_dir>.partial (UF-09-01)."""
    out = Path(output_dir)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ProductError("output_exists", "output directory exists and is not empty", str(out))
    work = Path(str(out) + ".partial")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    store = ArrayStore(work)
    try:
        store.allocate_many([(n, s, d) for n, s, d in specs])
    except _rs.ProductError as exc:
        shutil.rmtree(work, ignore_errors=True)
        raise ProductError("disk_full", exc.detail, str(out)) from exc
    except OSError as exc:
        shutil.rmtree(work, ignore_errors=True)
        raise ProductError("disk_full", str(exc), str(out)) from exc
    return PartialOutput(out, work, store, {n: (tuple(s), np.dtype(d)) for n, s, d in specs})


# ------------------------------------------------------------------ UF-09-02
def _put(partial: PartialOutput, name: str, row, k: int | None) -> None:
    shape, dt = partial.specs[name]
    arr = np.asarray(row)
    want = shape[1:] if k is not None else shape
    if arr.shape != want:
        raise ProductError("shape_mismatch", f"{name}: {arr.shape} vs {want}", name)
    if arr.dtype != dt and not (arr.dtype == np.float64 and dt == np.float32):
        raise ProductError("dtype_mismatch", f"{name}: {arr.dtype} vs {dt}", name)
    mm = partial.store.get(name)
    if k is None:
        mm[...] = arr.astype(dt, copy=False)
    else:
        mm[k] = arr.astype(dt, copy=False)
    del mm


@traced("irsim.products.write_frame")
def write_frame(partial: PartialOutput, k: int, frame: FrameProducts, truth_select: Sequence[str]) -> None:
    """Write frame k into the stores; float64 → float32 only here (UF-09-02)."""
    n_frames = partial.specs["dn"][0][0]
    if not 0 <= k < n_frames:
        raise ProductError("bad_frame_index", f"k = {k}", str(k))
    if k in partial.written:
        raise ProductError("frame_rewritten", f"k = {k}", str(k))
    for name in FRAME_DTYPES:
        _put(partial, name, getattr(frame, name), k)
    for layer in TRUTH_LAYERS:
        key = f"truth_{layer}"
        if key in partial.specs and layer in truth_select:
            _put(partial, key, frame.truth[layer], k)
    partial.written.add(k)


def write_dead(partial: PartialOutput, dead: np.ndarray) -> None:
    _put(partial, "dead", dead, None)


def write_face_temperature(partial: PartialOutput, face_t: np.ndarray) -> None:
    _put(partial, "face_temperature_k", face_t, None)


# ------------------------------------------------------------------ UF-09-03
def _jsonable(obj: Any, path: str, check: bool) -> Any:
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        f = float(obj)
        if check and not math.isfinite(f):
            raise ProductError("non_finite_metadata", f"{path} = {f}", path)
        return f if math.isfinite(f) else None
    if obj is None or isinstance(obj, str):
        return obj
    if isinstance(obj, Path):
        return obj.as_posix()
    if isinstance(obj, np.ndarray):
        return _jsonable(obj.tolist(), path, check)
    if isinstance(obj, (list, tuple)):
        return [_jsonable(x, f"{path}[{i}]", check) for i, x in enumerate(obj)]
    if isinstance(obj, dict):
        return {str(k): _jsonable(v, f"{path}.{k}", check and k != "diagnostics") for k, v in obj.items()}
    if hasattr(obj, "isoformat"):
        return obj.astimezone(timezone.utc).isoformat()
    return str(obj)


@traced("irsim.products.build_metadata")
def build_metadata(run_info: dict, frames: FrameSet, projection: dict, sensor_effective: dict, materials,
                   atmosphere_source: dict, solar_source: str, thermal_report: dict | None,
                   trace: ExecutionTrace | None, log: IrRunLog, files: list | None = None) -> dict:
    """Metadata dict: run info, frames, projection, sensor, traceability, warnings (UF-09-03)."""
    unval = sorted(m.id for m in materials if m.status == "unvalidated")
    if unval:
        log.warn("UNVALIDATED_MATERIAL", ", ".join(unval))
    assumptions = []
    if trace is not None:
        for mod in trace.module_ids:
            if mod.startswith("irsim."):
                assumptions.append({"module": mod, "assumptions": list(trace.declared_assumptions.get(mod, ())),
                                    "equation": EQUATIONS.get(mod, "")})
    fr = []
    for k in range(frames.k):
        sun = frames.suns[k]
        fr.append({"k": k, "t_s": float(frames.t_s[k]), "t_utc": frames.t_utc[k], "pos_m": frames.pos_m[k],
                   "R_cam2enu": frames.poses[k].R_cam2enu,
                   "sun": {"zenith_rad": sun.zenith_rad, "azimuth_rad": sun.azimuth_rad,
                           "earth_sun_au": sun.earth_sun_au, "below_horizon": bool(sun.below_horizon)}})
    meta = {
        "schema_version": "1.0",
        "code_version": run_info["code_version"],
        "config_hash": run_info["config_hash"],
        "input_hash": run_info["input_hash"],
        "backend_used": run_info["backend_used"],
        "seed": run_info["seed"],
        "phase": run_info["phase"],
        "radiometry_mode": run_info["mode"],
        "timing_s": run_info.get("timing", {}),
        "frames": fr,
        "projection": projection,
        "solar_enabled": bool(run_info.get("solar_enabled", True)),
        "sensor": sensor_effective,
        "model_assumptions": assumptions,
        "material_sources": {m.id: {"source": m.source, "status": m.status, "index": m.index} for m in materials},
        "atmosphere_source": atmosphere_source,
        "solar_spectrum_source": solar_source,
        "thermal": thermal_report,
        "warnings": [{"code": c, "detail": d} for c, d in log.entries],
        "arrays": [file_ref(e) for e in (files or [])],
        "diagnostics": run_info.get("diagnostics", {}),
    }
    if run_info.get("scene_models"):
        meta["scene_models"] = list(run_info["scene_models"])
    return _jsonable(meta, "$", True)


def file_ref(e: IrFileEntry) -> dict:
    ref = {"name": e.name, "file": Path(e.path).name, "shape": list(e.shape), "dtype": e.dtype, "unit": e.unit,
           "sha256": e.sha256}
    if e.dataset is not None:
        ref["dataset"] = e.dataset
    return ref


# ------------------------------------------------------------------ UF-09-04
@traced("irsim.products.validate_ir_metadata")
def validate_ir_metadata(metadata: dict, schema_path: Path = SCHEMA_PATH) -> bool:
    """Validate against the irsim schema with the radarsim checker (UF-09-04)."""
    if not Path(schema_path).is_file():
        raise ProductError("schema_missing", str(schema_path), str(schema_path))
    try:
        return validate_metadata(metadata, schema_path)
    except _rs.ProductError as exc:
        raise ProductError("metadata_schema", exc.detail, "metadata.json") from exc


# ------------------------------------------------------------------ UF-09-05
def write_ir_arrays(partial: PartialOutput, fmt: str, units: dict) -> list:
    """Finalize store arrays as .npy files (rename) or copy them into one products.h5."""
    entries = []
    names = list(partial.specs)
    if fmt == "npy":
        for name in names:
            dst = partial.work_dir / f"{name}.npy"
            path = partial.store.finalize(name, dst)
            mm = np.load(path, mmap_mode="r")
            shape, dtype = tuple(int(s) for s in mm.shape), str(mm.dtype)
            del mm
            entries.append(IrFileEntry(name, path, shape, dtype, units[name], sha256_file(path)))
        return entries
    if fmt != "hdf5":
        raise ProductError("unknown_format", fmt, str(partial.output_dir))
    try:
        import h5py
    except ImportError as exc:                                   # pragma: no cover - depends on install
        raise ProductError("hdf5_unavailable", str(exc), str(partial.output_dir)) from exc
    path = partial.work_dir / H5_NAME
    with h5py.File(path, "w") as f:
        for name in names:
            src = partial.store.get(name)
            data = np.ascontiguousarray(src)
            f.create_dataset(name, data=data, track_times=False)
            entries.append(IrFileEntry(name, path, tuple(int(s) for s in data.shape), str(data.dtype), units[name],
                                       hashlib.sha256(data.tobytes()).hexdigest(), dataset=name))
            del src, data
    partial.store.discard_all()
    return entries


@traced("irsim.products.finalize_products")
def finalize_products(partial: PartialOutput, metadata_base: dict, fmt: str, units: dict) -> IrProductBundle:
    """Write arrays, validate and write metadata.json, rename .partial → output_dir (UF-09-05).

    Any failure removes the .partial directory and re-raises as ProductError.
    """
    out = partial.output_dir
    try:
        files = write_ir_arrays(partial, fmt, units)
        meta = dict(metadata_base)
        meta["arrays"] = [file_ref(e) for e in files]
        validate_ir_metadata(meta)
        mpath = partial.work_dir / "metadata.json"
        mpath.write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
        sub = partial.work_dir / ".partial"
        if sub.exists():
            shutil.rmtree(sub, ignore_errors=True)
        if out.exists():
            if any(out.iterdir()):
                raise ProductError("output_exists", "output directory appeared during the run", str(out))
            out.rmdir()
        os.replace(partial.work_dir, out)
    except ProductError:
        partial.discard()
        raise
    except OSError as exc:
        partial.discard()
        raise ProductError("write_failed", str(exc), str(out)) from exc
    final = [IrFileEntry(e.name, out / Path(e.path).name, e.shape, e.dtype, e.unit, e.sha256, e.dataset)
             for e in files]
    return IrProductBundle(out, final, out / "metadata.json")
