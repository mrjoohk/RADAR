"""IF-07 — products and metadata.

UF-07-01 build_model_assumptions   UF-07-02 collect_metadata   UF-07-03 validate_metadata
UF-07-04 write_arrays              UF-07-05 write_products (entry point)
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any

import numpy as np

from ..errors import ProductError
from ..trace import ExecutionTrace, traced
from ..types import FileEntry, ProductBundle

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schemas" / "metadata.schema.json"
SCHEMA_VERSION = "1.0"
REQUIRED_FLAGS = ("mode", "noise_enabled", "range_window", "range_compression", "receiver_filter",
                  "synthesis_method", "synthesis_engine", "processing_delay_model")
ARRAY_NAMES = ("raw", "rc", "slc", "beta0_db", "sigma0_db", "slc_subaperture", "platform_state",
               # P1-4 truth_maps product (P14-D6)
               "truth_terrain_height_m", "truth_building", "truth_shadow", "truth_layover", "truth_material",
               # P1-5 land-cover truth maps (P15-D7)
               "truth_canopy_height_m", "truth_land_cover_code",
               # P2-1 platform products (P21-D11)
               "platform_attitude_deg", "platform_flight_t_s", "platform_flight_pos_m", "platform_flight_vel_mps",
               "platform_flight_attitude_deg", "platform_flight_nominal_pos_m", "platform_flight_delta_p_m",
               "platform_flight_attitude_perturbation_deg")
H5_NAME = "products.h5"
H5_BLOCK_BYTES = 64 << 20  # ArrayStore arrays are copied into HDF5 in row blocks of about this size


# ------------------------------------------------------------------ UF-07-01
def _win_text(w: dict) -> str:
    if w.get("kind") == "taylor":
        return f"taylor (nbar={w['nbar']}, sll={w['sll_db']} dB)"
    return str(w.get("kind"))


def build_model_assumptions(execution_trace: ExecutionTrace) -> dict:
    """Sentences generated only from executed-module flags and declared assumptions."""
    fl = execution_trace.flags
    for name in REQUIRED_FLAGS:
        if name not in fl:
            raise ProductError(f"trace missing flag {name}")
    rf = fl["receiver_filter"] or {}
    out = {
        "mode": ("truth: physical raw synthesis, matched-filter range compression, backprojection"
                 if fl["mode"] == "truth" else "fast: ideal compressed range response synthesized directly (no raw)"),
        "noise": ("thermal noise k*T0*F*f_s, circular complex Gaussian from the host noise RNG"
                  if fl["noise_enabled"] else "noise disabled"),
        "range_window": _win_text(fl["range_window"]),
        "range_compression": ("matched filter conj(S(f)*H_rx(f))*W(f) by FFT" if fl["range_compression"] == "matched_filter"
                              else "ideal sinc compressed response (fast mode)"),
        "receiver_filter": (f"raised_cosine (rolloff={rf.get('rolloff')}), passband (1-r)*f_s/2"
                            if rf.get("kind") == "raised_cosine" else "ideal_nyquist (|f| < f_s/2)"),
        "synthesis_method": str(fl["synthesis_method"]),
        "synthesis_engine": str(fl["synthesis_engine"]),
        "processing_delay_model": str(fl["processing_delay_model"]),
    }
    out.update(_p1_assumptions(fl))
    for mid in execution_trace.module_ids:  # only modules that actually ran
        for a in execution_trace.declared_assumptions.get(mid, ()):
            key, _, text = a.partition(":")
            key = key.strip()
            text = text.strip() or key
            if key in out and out[key] != text:
                raise ProductError(f"conflicting assumption {key!r}: {out[key]!r} vs {text!r} ({mid})")
            out[key] = text
    from .atmosphere_meta import p22_assumptions               # P2-2 (UF-07-01): replaces the A4 sentence
    out.update(p22_assumptions(fl.get("atmosphere_p22")))
    return dict(sorted(out.items()))


def _num(x) -> str:
    return f"{float(x):g}"


def _p1_assumptions(fl: dict) -> dict:
    """P1-3 (2026-12-05): sentences from the scene/imaging flags; no flag, no sentence (P0 runs unchanged)."""
    out = {}
    rules = fl.get("density_rule")
    if rules:
        text = {"slant_cell": "density per slant cell c/2B x lambda/2Psi (trajectory-free)",
                "ground_cell_p0": "density per ground cell at the grid-centre incidence (P0 rule)"}
        out["scene_density_rule"] = "; ".join(text[r] for r in sorted(rules))
    tex = fl.get("texture")
    if tex:
        parts = [f"{t['target']}: nu={_num(t['nu'])}, patch={_num(t['patch_m'])} m" for t in tex]
        out["speckle_texture"] = ("gamma texture per patch multiplies sub-scatterer sigma, K-distributed single-look "
                                  "intensity (" + "; ".join(parts) + ")")
    ms = fl.get("microstructure")
    if ms:
        parts = [f"{t['target']}: m={int(t['m'])}, D=[{', '.join(_num(c) for c in t['size_m'])}] m ({t['axes']} axes)"
                 for t in ms]
        out["scatterer_microstructure"] = ("micro-clusters of m points uniform in a box, sigma/m each, independent "
                                           "uniform phases (" + "; ".join(parts) + ")")
    ep = fl.get("epoch")
    if ep:
        tg = "all targets" if ep.get("targets") is None else ", ".join(ep["targets"])
        sig = ", ".join(_num(c) for c in ep["sigma_m"])
        out["epoch_displacement"] = (f"inter-pass displacement N(0, diag sigma^2), sigma=[{sig}] m, "
                                     f"from the epoch stream (seed {int(ep['seed'])}) on {tg}")
    sa = fl.get("subaperture")
    if sa:
        parts = [f"centre {_num(s['center_rad'])} rad, width {_num(s['width_rad'])} rad" for s in sa]
        out["subaperture_looks"] = (f"{len(sa)} sub-apertures backprojected from the same raw on the same grid "
                                    "(" + "; ".join(parts) + ")")
    # P1-2 (2026-12-07)
    if fl.get("polarization"):
        out["polarization_basis"] = (f"channel {fl['polarization']}; polarization basis: BSA, reciprocal (S_hv = S_vh); "
                                     "one channel per run, channels share the scene and pol streams")
    rt = fl.get("raytracing")
    if rt:
        out.update(_raytracing_assumptions(rt))
    geo = fl.get("geo")
    if geo:
        out.update(_geo_assumptions(geo))
        if fl.get("land_cover"):                        # P1-5: the one-material ground of P1-A34 no longer holds
            out["geo_ground"] = ("the terrain is split by land-cover classes " + ", ".join(fl["land_cover"]) +
                                 "; each terrain point takes the class of the 10 m pixel it lies in (P1-A45)")
    if fl.get("volume") is not None or fl.get("land_cover"):
        out.update(_volume_assumptions(fl))
    sm = fl.get("surface_models")
    if sm:
        out["surface_scattering"] = "surface scattering: " + "; ".join(
            f"{m['target']}: {m['model']} ({m['validity']})" for m in sm)
    dm = fl.get("dielectric_models")
    if dm:
        out["dielectric"] = "dielectric: " + ", ".join(dm)
    if fl.get("sigma0_db_polarization_rule"):
        out["sigma0_db_polarization"] = "sigma0_db surfaces: HH = VV = sigma0, cross-pol zero (P1-A16)"
    from .platform_meta import p21_assumptions                  # P2-1 (UF-07-01): no flag, no sentence
    out.update(p21_assumptions(fl.get("p21")))
    return out


def _raytracing_assumptions(rt: dict) -> dict:
    """P1-1 (2026-12-10): sentences from the raytracing flag; multi-bounce ones only for runs with a channel."""
    how = "every pulse" if rt["update"] == "pulse" else f"blocks of {rt['block_deg']:g} deg of aperture angle"
    out = {"raytracing_shadow": ("geometric-optics binary occlusion by the scene mesh, no penumbra or diffraction "
                                 "(P1-A18)" if rt["shadow"] else "occlusion of single scattering switched off"),
           "raytracing_update": f"visibility and paths evaluated for {how} at the centre pulse (P1-A27)",
           "raytracing_grazing": "rough mesh faces contribute 0 where theta_loc exceeds 70 deg (P1-A29)",
           "raytracing_winding": "mesh triangles are counter-clockwise from outside; stored normals are not used (P1-A26)"}
    if rt["polarized"] and rt["max_order"] >= 1:
        out.update({
            "raytracing_chains": (f"specular ray tubes up to {rt['max_order']} interactions, physical-optics return at each "
                                  f"interaction, no edge diffraction (P1-A19)"),
            "raytracing_equivalent_point": "a path is one point at the exact two-way length of the block centre (P1-A20)",
            "raytracing_reflection": "coherent reflection = Fresnel x exp(-2 (ks cos theta)^2); metal is a perfect "
                                     "conductor; no transmission into faces (P1-A21, P1-A24)",
            "raytracing_first_bounce": "the first interaction on a rough face is left to its sub-scatterers (P1-A28)"})
    if rt["polarized"] and rt["max_order"] >= 2:
        out["raytracing_mixed_paths"] = ("reflector + rough sub-scatterer paths with reciprocal pairs (P1-A23); SPM faces "
                                         "scatter bistatically, Oh and sigma0 faces use the backscatter value at the "
                                         "incoming angle (P1-A22)")
    return out


def _volume_assumptions(fl: dict) -> dict:
    """P1-5 (2026-12-17): sentences of P1-A38 ~ P1-A46 from the volume and land_cover flags."""
    out = {}
    if fl.get("volume"):
        out["volume_dipoles"] = ("canopy = thin dipoles of uniformly random orientation at uniform heights in the layer "
                                 "0..h_v; HV/VV 1/3 and |rho_hhvv| 1/3 for the volume alone (P1-A38, P1-A40)")
        out["volume_extinction"] = ("two-way extinction exp(-2 kappa d / (n.los)) per pulse, polarization independent, "
                                    "layer top parallel to the ground; side entry at canopy edges ignored (P1-A39)")
        out["volume_first_order"] = ("first-order volume and attenuated ground only; no trunk-ground double bounce or "
                                     "volume-ground terms; canopies neither block nor attenuate other paths (P1-A41, Q-54)")
    if fl.get("land_cover_water"):
        out["land_cover_water"] = ("land-cover water classes " + ", ".join(fl["land_cover_water"]) + ": first-order "
                                   "Bragg with the Elfouhaily 1997 spectrum, theta_loc 20-70 deg; no tilt modulation, "
                                   "breaking or upwind/downwind asymmetry (P1-A42, P1-A43)")
    if fl.get("land_cover"):
        out["land_cover_data"] = ("ESA WorldCover 2021 classes and ETH 2020 canopy height (10 m pixels) differ in year and "
                                  "mix at edges; low vegetation takes the class height (P1-A44); class parameters are "
                                  "scene parameters (P1-A46)")
    return out


def _geo_assumptions(geo: dict) -> dict:
    """P1-4 (2026-12-14): sentences of P1-A30 ~ P1-A35 from the geo flag."""
    lv = ", ".join(f"{k} {v}" for k, v in sorted(geo["default_levels"].items()))
    out = {"geo_dem": ("the DEM is used as terrain height as given; Copernicus GLO-30 is partly a surface model, so terrain "
                       "under buildings may be raised (P1-A30)"),
           "geo_heights": ("DEM orthometric heights are used as ellipsoidal heights in the ENU conversion; the geoid "
                           "change over the region is ignored (P1-A31)"),
           "geo_building_height": (f"building height = OSM height, else levels x {_num(geo['floor_m'])} m, else default "
                                   f"levels ({lv}) x {_num(geo['floor_m'])} m; the source is recorded per building "
                                   "(P1-A32)"),
           "geo_lod1": "buildings are flat-roofed LOD1 prisms on the terrain, no roof shape, overhang or opening (P1-A33)",
           "geo_ground": "the terrain is one surface; roads, water and vegetation are not distinguished (P1-A34)"}
    if geo.get("truth_maps"):
        out["geo_truth_maps"] = ("truth maps use each point's zero-Doppler position on the straight track through the "
                                 "processed-aperture centre pulse; the change of view across the aperture is ignored "
                                 "(P1-A35)")
    return out


# ------------------------------------------------------------------ UF-07-02
def _check_finite(obj: Any, path: str = "$") -> None:
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ProductError(f"non-finite metadata value at {path}")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _check_finite(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _check_finite(v, f"{path}[{i}]")


def _jsonable(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        if obj.size > 10_000:
            raise ProductError("large array in metadata; use a file reference")
        return _jsonable(obj.tolist())
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, Path):
        return obj.name
    if isinstance(obj, (complex, np.complexfloating)):      # P1-2: complex values as [re, im]
        return [float(obj.real), float(obj.imag)]
    return obj


def _file_ref(entry: FileEntry) -> dict:
    """{"file"} for an npy product; {"file", "dataset"} for a dataset inside products.h5."""
    if entry.path.name == H5_NAME:
        return {"file": entry.path.name, "dataset": entry.name}
    return {"file": entry.path.name}


def collect_metadata(validated_config, platform_state, echo, slc_image, calibrated, scatterers, run_info: dict,
                     model_assumptions: dict, files: list, platform_entry: FileEntry) -> dict:
    vc = validated_config
    d = vc.derived
    md: dict = {
        "schema_version": SCHEMA_VERSION,
        "code_version": run_info["code_version"],
        "mode": vc["run.mode"],
        "backend_used": run_info["backend_used"],
        "seed": int(run_info["seed"]),
        "config_hash": run_info["config_hash"],
        "input_hash": run_info["input_hash"],
        "radar": {"f_c_hz": vc["radar.f_c_hz"], "bandwidth_hz": vc["radar.bandwidth_hz"], "f_s_hz": vc["radar.f_s_hz"],
                  "pulse_width_s": vc["radar.pulse_width_s"], "prf_hz": vc["radar.prf_hz"], "pt_w": vc["radar.pt_w"],
                  "antenna_length_m": vc["radar.antenna_length_m"], "antenna_height_m": vc["radar.antenna_height_m"],
                  "loss_db": vc["radar.loss_db"], "noise_figure_db": vc["radar.noise_figure_db"],
                  "look_angle_rad": vc["radar.look_angle_rad"], "look_side": vc["radar.look_side"],
                  "wavelength_m": d.wavelength_m},
        "platform": {"source": platform_state.source, "n_pulses": platform_state.n_pulses,
                     **_file_ref(platform_entry), "sha256": platform_entry.sha256,
                     "columns": ["t_s", "x_m", "y_m", "z_m", "vx_mps", "vy_mps", "vz_mps"],
                     "frame": {"lat0_deg": platform_state.frame.lat0_deg, "lon0_deg": platform_state.frame.lon0_deg,
                               "h0_m": platform_state.frame.h0_m}},
        "fast_time": {"kind": echo.kind, "t0_s": echo.t0_s, "f_s_hz": echo.f_s_hz, "n_samples": int(echo.data.shape[1])},
        "receiver_filter": echo.receiver_filter.as_dict(),
        "noise": {"enabled": bool(echo.noise_enabled), "power_per_sample_w": float(echo.noise_power_w)},
        "echo_stats": {"n_outside_window": echo.stats.n_outside_window, "n_gated_pairs": echo.stats.n_gated_pairs,
                       "pulse_peak_amp_max": float(np.max(echo.stats.pulse_peak_amp)) if echo.stats.pulse_peak_amp.size else 0.0},
        "model_assumptions": model_assumptions,
        "scene_truth": [r.summary() for r in scatterers.targets],
        "products": {f.name: {**_file_ref(f), "shape": list(f.shape), "dtype": f.dtype, "sha256": f.sha256}
                     for f in files if f.name != "platform_state"},
        "warnings": [[c, dd] for c, dd in run_info["warnings"]],
        "config_values": {k: _jsonable(v.value) for k, v in vc.values.items()},
    }
    # P1-3 optional fields (2026-12-05): only when the keys were given
    if vc.get("scene.seed") is not None:
        md["scene_seed"] = int(vc.get("scene.seed"))
    ep = vc.get("scene.epoch")
    if ep is not None:
        md["epoch"] = {"seed": int(ep["seed"]), "sigma_m": list(ep["sigma_m"]), "targets": ep["targets"]}
    if d.subapertures:
        md["subapertures"] = [s.as_dict() for s in d.subapertures]
    if vc.get("radar.polarization") is not None:          # P1-2: omitted for polarization-free runs
        md["polarization"] = {"channel": vc.get("radar.polarization"), "basis": "BSA"}
    for key in ("scene_geo", "truth_maps"):                     # P1-4: geo scene record and truth-map record
        if run_info.get(key) is not None:
            md[key] = run_info[key]
    if run_info.get("platform_p21") is not None:              # P2-1 (UF-07-02): keys added to metadata.platform
        md["platform"].update(run_info["platform_p21"])
    if run_info.get("atmosphere") is not None:                # P2-2 (UF-07-02): omitted without scene.atmosphere
        md["atmosphere"] = run_info["atmosphere"]
    if run_info.get("raytracing") is not None:                # P1-1: RaytracingSummary of a scene with mesh targets
        md["raytracing"] = run_info["raytracing"]
    if echo.synthesis is not None:
        md["synthesis"] = echo.synthesis.as_dict()
    rg = slc_image.range_gain if slc_image is not None else echo.rc_gain
    if rg is None and echo.waveform is not None:
        from ..signal.fast import compute_range_gain, mf_fft_length
        from ..config import range_window_spec
        from .. import windows as win
        n_fft = mf_fft_length(echo.data.shape[1], echo.waveform.n_rep)
        rw = range_window_spec(vc.values)
        rg = compute_range_gain(echo.waveform.spectrum(n_fft), win.band_window(rw, vc["radar.bandwidth_hz"],
                                vc["radar.f_s_hz"], n_fft), vc["radar.f_s_hz"], rw, "matched_filter_fft_rx",
                                vc["radar.bandwidth_hz"])
    md["range_compression"] = rg.as_dict()
    if slc_image is not None:
        md["imaging"] = {"grid": slc_image.grid.as_dict(), "az_window": slc_image.az_window.as_dict(),
                         "upsample": int(slc_image.upsample), "processing_delay_model": slc_image.processing_delay_model,
                         "delay_budget": slc_image.delay_budget.as_dict(),
                         "interp_half_width_cells": slc_image.interp_half_width_cells}
    if calibrated is not None:
        md["calibration"] = calibrated.cal_derivation
        g = calibrated.geo
        md["geo"] = {"tie_step_px": int(g.tie_step_px), "rows": g.rows, "cols": g.cols,
                     "lat_deg": g.lat_deg, "lon_deg": g.lon_deg, "h_m": g.h_m}
    md = _jsonable(md)
    _check_finite(md)
    return md


# ------------------------------------------------------------------ UF-07-03
def _type_ok(v, t) -> bool:
    if isinstance(t, list):
        return any(_type_ok(v, x) for x in t)
    return {"object": isinstance(v, dict), "array": isinstance(v, list), "string": isinstance(v, str),
            "boolean": isinstance(v, bool), "null": v is None,
            "integer": isinstance(v, int) and not isinstance(v, bool),
            "number": isinstance(v, (int, float)) and not isinstance(v, bool)}.get(t, False)


def _mini_validate(v, s: dict, path: str, errs: list) -> None:
    """Subset of JSON Schema 2020-12: type, enum, required, properties, additionalProperties, items,
    minimum, maximum, pattern."""
    if "type" in s and not _type_ok(v, s["type"]):
        errs.append((path, f"expected {s['type']}"))
        return
    if "enum" in s and v not in s["enum"]:
        errs.append((path, f"{v!r} not in enum"))
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if "minimum" in s and v < s["minimum"]:
            errs.append((path, f"{v} < minimum {s['minimum']}"))
        if "maximum" in s and v > s["maximum"]:
            errs.append((path, f"{v} > maximum {s['maximum']}"))
    if isinstance(v, str) and "pattern" in s and not re.search(s["pattern"], v):
        errs.append((path, f"does not match {s['pattern']}"))
    if isinstance(v, dict):
        for r in s.get("required", []):
            if r not in v:
                errs.append((f"{path}.{r}", "required property missing"))
        props = s.get("properties", {})
        for k, x in v.items():
            if k in props:
                _mini_validate(x, props[k], f"{path}.{k}", errs)
            else:
                ap = s.get("additionalProperties", True)
                if ap is False:
                    errs.append((f"{path}.{k}", "additional property not allowed"))
                elif isinstance(ap, dict):
                    _mini_validate(x, ap, f"{path}.{k}", errs)
    if isinstance(v, list) and isinstance(s.get("items"), dict):
        for i, x in enumerate(v):
            _mini_validate(x, s["items"], f"{path}[{i}]", errs)


def validate_metadata(metadata: dict, schema_path: Path | str = SCHEMA_PATH) -> bool:
    try:
        schema = json.loads(Path(schema_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProductError(f"schema unreadable: {exc}", str(schema_path)) from exc
    try:
        import jsonschema  # optional dependency
        v = jsonschema.Draft202012Validator(schema)
        errs = sorted(((".".join(str(p) for p in e.absolute_path) or "$", e.message) for e in v.iter_errors(metadata)))
    except ImportError:
        errs = []
        _mini_validate(metadata, schema, "$", errs)
        errs.sort()
    if errs:
        raise ProductError(f"metadata schema: {len(errs)} error(s); first at {errs[0][0]}: {errs[0][1]}",
                           "metadata.json")
    return True


# ------------------------------------------------------------------ UF-07-04
def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def load_product_array(output_dir: Path | str, entry: dict) -> np.ndarray:
    """Array for a metadata product or platform entry: a read-only memmap for npy, the dataset read into memory
    for a {"file": "products.h5", "dataset": name} entry."""
    path = Path(output_dir) / entry["file"]
    if "dataset" not in entry:
        return np.load(path, mmap_mode="r")
    import h5py  # optional dependency (extra "hdf5"); only hdf5 bundles reach here
    with h5py.File(path, "r") as f:
        return f[entry["dataset"]][()]


def _stored_shape_dtype(entry: FileEntry) -> tuple:
    if entry.path.name == H5_NAME:
        import h5py
        with h5py.File(entry.path, "r") as f:
            ds = f[entry.name]
            return tuple(int(s) for s in ds.shape), str(ds.dtype)
    mm = np.load(entry.path, mmap_mode="r")
    out = tuple(int(s) for s in mm.shape), str(mm.dtype)
    del mm
    return out


def _write_hdf5(arrays: dict, out_dir: Path, array_store) -> list:
    """All arrays in one products.h5 (one dataset each), written in .partial and moved with os.replace.
    sha256 = SHA-256 of the dataset's C-order data bytes; ArrayStore arrays are copied in H5_BLOCK_BYTES row blocks."""
    try:
        import h5py
    except ImportError as exc:
        raise ProductError("h5py not installed", str(out_dir)) from exc
    for name in arrays:
        if name not in ARRAY_NAMES:
            raise ProductError(f"unknown product {name!r}", str(out_dir))
    dst = out_dir / H5_NAME
    if dst.exists():
        raise ProductError("output exists", str(dst))
    partial = out_dir / ".partial"
    partial.mkdir(parents=True, exist_ok=True)
    tmp = partial / H5_NAME
    meta = []
    done = False
    try:
        with h5py.File(tmp, "w") as f:
            for name, arr in arrays.items():
                src = array_store.get(name) if isinstance(arr, str) and arr == "store" else np.asarray(arr)
                ds = f.create_dataset(name, shape=src.shape, dtype=src.dtype, track_times=False)
                h = hashlib.sha256()
                step = max(1, H5_BLOCK_BYTES // max(1, src[:1].nbytes))  # product arrays are >= 1-D
                for i in range(0, src.shape[0], step):
                    blk = np.ascontiguousarray(src[i:i + step])
                    ds[i:i + blk.shape[0]] = blk
                    h.update(blk.tobytes())
                meta.append((name, tuple(int(s) for s in src.shape), str(src.dtype), h.hexdigest()))
                del src
        os.replace(tmp, dst)
        done = True
    except OSError as exc:
        raise ProductError(f"write failed: {exc}", str(out_dir)) from exc
    finally:
        if not done:
            tmp.unlink(missing_ok=True)
    return [FileEntry(name, dst, shape, dtype, sha) for name, shape, dtype, sha in meta]


def write_arrays(arrays: dict, output_dir: Path | str, format: str = "npy", array_store=None) -> list:
    """arrays: name -> ndarray, or the string "store" to finalize the ArrayStore array of that name.

    format "hdf5" writes one products.h5 (UF-07-04, D-F implemented 2026-12-05); ArrayStore arrays are copied
    into it and stay in .partial for the caller to discard."""
    out_dir = Path(output_dir)
    if format == "hdf5":
        return _write_hdf5(arrays, out_dir, array_store)
    if format != "npy":
        raise ProductError(f"unknown format {format!r}", str(out_dir))
    partial = out_dir / ".partial"
    partial.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    entries = []
    try:
        for name, arr in arrays.items():
            if name not in ARRAY_NAMES:
                raise ProductError(f"unknown product {name!r}", str(out_dir))
            dst = out_dir / f"{name}.npy"
            if dst.exists():
                raise ProductError("output exists", str(dst))
            if isinstance(arr, str) and arr == "store":
                path = array_store.finalize(name, dst)
                created.append(path)
            else:
                tmp = partial / f"{name}.npy"
                np.save(tmp, np.asarray(arr))
                os.replace(tmp, dst)
                path = dst
                created.append(path)
            mm = np.load(path, mmap_mode="r")
            entries.append(FileEntry(name, path, tuple(int(s) for s in mm.shape), str(mm.dtype), sha256_file(path)))
            del mm
    except ProductError:
        _cleanup(created, partial)
        raise
    except OSError as exc:
        _cleanup(created, partial)
        raise ProductError(f"write failed: {exc}", str(out_dir)) from exc
    return entries


def _cleanup(created: list, partial: Path) -> None:
    for p in created:
        try:
            Path(p).unlink()
        except OSError:
            pass
    for p in partial.glob("*.npy"):
        if p.name.startswith(tuple(ARRAY_NAMES)) and p.stat().st_size >= 0:
            pass


# ------------------------------------------------------------------ UF-07-05
@traced("IF-07.write_products")
def write_products(products: dict, execution_trace: ExecutionTrace, run_info: dict, output_dir: Path | str,
                   format: str = "npy", array_store=None, validated_config=None, platform_state=None,
                   scatterers=None) -> ProductBundle:
    """products: {"echo", "slc_image", "calibrated"} objects; requested names from output.products."""
    out_dir = Path(output_dir)
    vc = validated_config
    echo = products.get("echo")
    slc_image = products.get("slc_image")
    cal = products.get("calibrated")
    requested = list(vc["output.products"])
    if vc["run.mode"] == "fast" and (echo is not None and echo.kind == "raw" or "raw" in requested):
        raise ProductError("internal invariant: raw in fast mode", str(out_dir))
    arrays: dict = {}
    from .platform_meta import platform_arrays
    for name in requested:
        if name in ("platform_attitude", "platform_flight"):    # P2-1 (UF-07-04)
            arrays.update(platform_arrays([name], vc, platform_state))
            continue
        if name == "truth_maps":                                # P1-4: one product name, five arrays (P14-D6)
            tm = products.get("truth_maps")
            if tm is None:
                raise ProductError("requested product 'truth_maps' not available", str(out_dir))
            arrays.update(tm.arrays())
            continue
        in_store = array_store is not None and name in array_store
        src = {"raw": echo if echo is not None and echo.kind == "raw" else None,
               "rc": echo if echo is not None and (echo.kind == "rc" or in_store) else None,
               "slc": slc_image, "beta0_db": cal, "sigma0_db": cal,
               "slc_subaperture": slc_image if slc_image is not None and slc_image.slc_subaperture is not None
               else None}[name]
        if src is None:
            raise ProductError(f"requested product {name!r} not available", str(out_dir))
        if in_store:
            arrays[name] = "store"
        else:
            arrays[name] = {"raw": lambda: echo.data, "rc": lambda: echo.data, "slc": lambda: slc_image.slc,
                            "beta0_db": lambda: cal.beta0_db, "sigma0_db": lambda: cal.sigma0_db,
                            "slc_subaperture": lambda: slc_image.slc_subaperture}[name]()
    ps = platform_state
    arrays["platform_state"] = np.column_stack([ps.t_s, ps.pos_m, ps.vel_mps]).astype(np.float64)
    files = write_arrays(arrays, out_dir, format, array_store)
    try:
        assumptions = build_model_assumptions(execution_trace)
        pe = next(f for f in files if f.name == "platform_state")
        md = collect_metadata(vc, ps, echo, slc_image, cal, scatterers, run_info, assumptions, files, pe)
        validate_metadata(md)
    except ProductError:
        for f in files:
            if array_store is not None and f.name in getattr(array_store, "_final", {}):
                array_store.restore(f.name)
            else:
                try:
                    f.path.unlink()
                except OSError:
                    pass
        raise
    meta_path = out_dir / "metadata.json"
    tmp = out_dir / ".partial" / "metadata.json"
    tmp.write_text(json.dumps(md, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, meta_path)
    for f in files:
        shape, dtype = _stored_shape_dtype(f)
        ok = shape == tuple(f.shape) and dtype == f.dtype
        if f.name != "platform_state":
            m = md["products"][f.name]
            ok = ok and tuple(m["shape"]) == tuple(f.shape) and m["dtype"] == f.dtype
        if not ok:
            raise ProductError(f"shape/dtype mismatch: {f.name}", str(f.path))
    try:
        (out_dir / ".partial").rmdir()
    except OSError:
        pass
    return ProductBundle(out_dir, tuple(files), meta_path)
