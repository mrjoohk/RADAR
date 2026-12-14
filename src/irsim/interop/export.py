"""IF-12 result export. UF-12-07 export_usd_results, UF-12-08 export_gltf_results.

Face temperatures of a P1 run (face_temperature_k, IR:REQ-022) go back onto the model they came from, so
the result can be inspected in the 3D tool that made the model.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

from radarsim.trace import traced

from ..errors import ConfigError, ProductError
from ..scene.mesh import load_model
from .digest import model_digest

GRAY_NAN = (0.5, 0.0, 0.5)                                     # magenta-ish: no value (degenerate face)


def _load_run(run_dir, object_id: str | None, fmt: str):
    """(metadata, model info, face temperatures [K, n] of that object, frame UTC strings)."""
    run = Path(run_dir)
    meta = json.loads((run / "metadata.json").read_text(encoding="utf-8"))
    models = meta.get("scene_models") or []
    if object_id is None:
        cand = [m for m in models if m["format"] == fmt]
        if len(cand) != 1:
            raise ConfigError("object_id", "missing_required", f"{len(cand)} {fmt} objects; name one")
        info = cand[0]
    else:
        hit = [m for m in models if m["id"] == object_id]
        if not hit:
            raise ConfigError("object_id", "unknown_object", f"{object_id!r} not in the run", object_id)
        info = hit[0]
    path = run / "face_temperature_k.npy"
    if path.is_file():
        face = np.load(path)
    elif (run / "products.h5").is_file():
        import h5py
        with h5py.File(run / "products.h5", "r") as f:
            if "face_temperature_k" not in f:
                raise ProductError("missing_product", "run has no face_temperature_k (output.face_temperature)",
                                   str(run))
            face = f["face_temperature_k"][...]
    else:
        raise ProductError("missing_product", "run has no face_temperature_k (output.face_temperature)", str(run))
    if model_digest(info["mesh_path"]) != info["sha256"]:
        raise ProductError("model_changed", f"{info['mesh_path']} differs from the model the run used",
                           info["mesh_path"])
    start = 0
    for m in models:
        if m is info:
            break
        start += int(m["n_faces"])
    times = [str(f.get("t_utc")).replace("+00:00", "Z") for f in meta.get("frames", [])]
    return meta, info, face[:, start:start + int(info["n_faces"])].astype(np.float64), times


def _scale(face):
    fin = face[np.isfinite(face)]
    lo, hi = (float(fin.min()), float(fin.max())) if fin.size else (0.0, 1.0)
    return lo, (hi if hi > lo else lo + 1.0)


def _gray(values, lo, hi):
    g = np.clip((values - lo) / (hi - lo), 0.0, 1.0)
    rgb = np.stack([g, g, g], axis=-1)
    rgb[~np.isfinite(values)] = GRAY_NAN
    return rgb


def _poly_values(face_t, imported):
    """Triangle values [K, F] → per source polygon, triangle-area weighted [K, n_poly]."""
    raw = imported.raw
    v = raw.vertices[raw.faces]
    area = 0.5 * np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1)
    ok = np.isfinite(face_t)
    w = np.where(ok, area[None, :], 0.0)
    num = np.zeros((face_t.shape[0], raw.n_poly))
    den = np.zeros_like(num)
    for k in range(face_t.shape[0]):
        np.add.at(num[k], raw.src_poly, np.where(ok[k], face_t[k], 0.0) * w[k])
        np.add.at(den[k], raw.src_poly, w[k])
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan)


@traced("irsim.interop.export_usd_results")
def export_usd_results(run_dir, out_path, object_id: str | None = None) -> Path:
    """USD layer over the original stage with per-face temperature primvars per frame (UF-12-07)."""
    meta, info, face, times = _load_run(run_dir, object_id, "usd")
    from .usd_io import _pxr
    Usd, UsdGeom, _ = _pxr("mesh_path")
    from pxr import Sdf, Vt

    imported = load_model(info["mesh_path"])
    poly = _poly_values(face, imported)                         # [K, n_poly], global polygon order
    lo, hi = _scale(face)
    out = Path(out_path)
    if out.exists():
        out.unlink()
    stage = Usd.Stage.CreateNew(str(out))
    src = Path(info["mesh_path"]).resolve()
    try:                                                           # relative, so the pair can be moved together
        ref = Path(os.path.relpath(src, out.resolve().parent)).as_posix()
    except ValueError:                                             # another drive
        ref = src.as_posix()
    stage.GetRootLayer().subLayerPaths.append(ref)
    UsdGeom.SetStageMetersPerUnit(stage, UsdGeom.GetStageMetersPerUnit(Usd.Stage.Open(info["mesh_path"])))
    nodes = np.asarray(imported.node_path, dtype=object)
    skipped = []
    for node in dict.fromkeys(imported.node_path):
        polys = np.unique(imported.raw.src_poly[nodes == node])
        prim = stage.GetPrimAtPath(node)
        if not prim or prim.IsInstanceProxy():
            skipped.append(node)
            continue
        api = UsdGeom.PrimvarsAPI(prim)
        temp = api.CreatePrimvar("irsim:temperatureK", Sdf.ValueTypeNames.FloatArray, UsdGeom.Tokens.uniform)
        color = api.CreatePrimvar("displayColor", Sdf.ValueTypeNames.Color3fArray, UsdGeom.Tokens.uniform)
        for k in range(poly.shape[0]):
            vals = poly[k, polys]
            temp.Set(Vt.FloatArray(vals.astype(np.float32).tolist()), Usd.TimeCode(k))
            color.Set(Vt.Vec3fArray([tuple(c) for c in _gray(vals, lo, hi).tolist()]), Usd.TimeCode(k))
    stage.SetStartTimeCode(0)
    stage.SetEndTimeCode(max(poly.shape[0] - 1, 0))
    stage.GetRootLayer().customLayerData = {"irsim": {
        "run_dir": str(Path(run_dir)), "object": info["id"], "frames_utc": Vt.StringArray([str(x) for x in times]),
        "color_scale_k": Vt.DoubleArray([lo, hi]), "config_hash": meta.get("config_hash", ""),
        "skipped_prims": Vt.StringArray(skipped)}}
    stage.GetRootLayer().Save()
    return out


@traced("irsim.interop.export_gltf_results")
def export_gltf_results(run_dir, out_path, frame: int = 0, object_id: str | None = None) -> Path:
    """GLB of the model's triangles coloured by one frame's face temperature (UF-12-08).

    The temperature itself rides along as the float attribute _TEMPERATURE_K (one value per corner).
    """
    run = Path(run_dir)
    meta = json.loads((run / "metadata.json").read_text(encoding="utf-8"))
    n_frames = len(meta.get("frames", []))
    if not 0 <= frame < n_frames:
        raise ConfigError("frame", "out_of_range", f"frame {frame} not in [0, {n_frames})", frame)
    meta, info, face, times = _load_run(run_dir, object_id, "gltf")
    from .gltf_io import write_glb_triangles
    imported = load_model(info["mesh_path"])
    lo, hi = _scale(face)
    rgb = _gray(face[frame], lo, hi)
    return write_glb_triangles(out_path, imported, rgb, {"run_dir": str(run), "object": info["id"],
                                                          "frame": frame, "frame_utc": times[frame],
                                                          "color_scale_k": [lo, hi]}, temperature_k=face[frame])
