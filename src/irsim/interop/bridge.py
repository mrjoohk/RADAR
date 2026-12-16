"""IF-12 game-engine bridge through Blender. UF-12-14 import_engine_model, UF-12-15 export_engine_results.

Unity and Unreal keep models as FBX (also glTF, USD, .blend). irsim reads glTF and USD itself; FBX is a
closed format, so Blender (headless, ``blender -b``) converts it. The Blender side is
``blender/irsim_bridge.py``; it uses only bpy and writes a JSON report that is checked here.

Blender is found from the ``blender`` argument, then the IRSIM_BLENDER environment variable, then PATH,
then the standard Windows install folder.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np

from radarsim.trace import traced

from ..errors import ConfigError, SceneError

BRIDGE = Path(__file__).with_name("blender") / "irsim_bridge.py"
ENGINES = ("unity", "unreal")
SOURCE_SUFFIXES = (".fbx", ".glb", ".gltf", ".usd", ".usda", ".usdc", ".usdz", ".obj", ".blend")
EXTENT_WARN_M = (0.05, 2000.0)          # a model outside this size is probably in the wrong unit


def find_blender(blender=None) -> Path:
    """Path of blender(.exe); SceneError tool_missing when none is found."""
    cands = [blender, os.environ.get("IRSIM_BLENDER"), shutil.which("blender")]
    pf = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Blender Foundation"
    if pf.is_dir():
        cands += [str(p) for p in sorted(pf.glob("Blender*/blender.exe"), reverse=True)]
    for c in cands:
        if c and Path(c).is_file():
            return Path(c)
    raise SceneError("tool_missing", "Blender not found: pass --blender, set IRSIM_BLENDER or put blender on PATH")


def run_bridge(command: str, src, out, args: dict | None = None, blender=None, timeout_s: float = 900.0) -> dict:
    """Run one irsim_bridge.py command in background Blender; the report dict, or SceneError tool_failed."""
    exe = find_blender(blender)
    out = Path(out)
    report = out.with_name(out.name + ".bridge.json")
    if report.exists():
        report.unlink()
    cmd = [str(exe), "-b", "--factory-startup", "--python-exit-code", "3", "-P", str(BRIDGE), "--",
           command, str(Path(src).resolve()), str(out.resolve()), str(report.resolve()), json.dumps(args or {})]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, encoding="utf-8",
                              errors="replace")
    except subprocess.TimeoutExpired as exc:
        raise SceneError("tool_failed", f"Blender {command} timed out after {timeout_s:.0f} s") from exc
    if not report.is_file():
        tail = "\n".join((proc.stdout + proc.stderr).strip().splitlines()[-8:])
        raise SceneError("tool_failed", f"Blender {command} exited {proc.returncode} without a report:\n{tail}")
    rep = json.loads(report.read_text(encoding="utf-8"))
    if not rep.get("ok"):
        raise SceneError("tool_failed", f"Blender {command}: {rep.get('error')}")
    return rep


def inspect_engine_file(path, faces: bool = False, blender=None) -> dict:
    """Read a model back in Blender: bbox (metres, +Z up), UV map names, materials; with faces, each
    polygon's world corners and temperature UV. Used to check what an engine will receive."""
    path = Path(path)
    if not path.is_file():
        raise SceneError("mesh_unreadable", f"{path}: no such file")
    return run_bridge("inspect", path, path.with_name(path.name + ".inspect"), {"faces": faces}, blender)


@traced("irsim.interop.import_engine_model")
def import_engine_model(src, out=None, *, keep_lods: bool = False, keep_collision: bool = False,
                        scale: float = 1.0, obj_up: str = "Z", blender=None) -> dict:
    """Convert a Unity/Unreal source asset to an irsim GLB (metres, +Y up, part = material) (UF-12-14).

    Report keys: output, dropped [{object, reason}], materials, double_sided (materials written two-sided),
    tags, triangles, extent_m, warnings. FBX and OBJ parts are written one-sided, as Unity and Unreal draw them by
    default, unless tagged irsim_back = exposed; other formats keep their own two-sided flag.
    """
    src = Path(src)
    if src.suffix.lower() not in SOURCE_SUFFIXES:
        raise ConfigError("model", "unsupported_format", f"{src.suffix!r}; expected one of {SOURCE_SUFFIXES}",
                          str(src))
    if not src.is_file():
        raise SceneError("mesh_unreadable", f"{src}: no such file")
    if not (np.isfinite(scale) and scale > 0):
        raise ConfigError("scale", "out_of_range", f"{scale!r} must be > 0", scale)
    if obj_up not in ("Y", "Z"):
        raise ConfigError("obj_up", "invalid_choice", f"{obj_up!r} not in ('Y', 'Z')", obj_up)
    out = Path(out) if out else src.with_name(src.stem + ".irsim.glb")
    if out.suffix.lower() != ".glb":
        raise ConfigError("out", "unsupported_format", f"{out.name}: the converted model is a .glb", str(out))
    if out.resolve() == src.resolve():
        raise ConfigError("out", "conflicting_fields", "output would overwrite the source", str(out))
    rep = run_bridge("to-gltf", src, out, {"keep_lods": keep_lods, "keep_collision": keep_collision,
                                           "scale": scale, "obj_up": obj_up}, blender)
    ext = max(rep["extent_m"])
    rep["warnings"] = []
    if not EXTENT_WARN_M[0] <= ext <= EXTENT_WARN_M[1]:
        rep["warnings"].append(f"model is {ext:.3g} m across; check the source unit (use scale)")
    if any(":" in m for m in rep["materials"]):
        rep["warnings"].append("material names contain ':'; mapping patterns must quote them")
    return rep


def _part_means(face_t: np.ndarray, keys) -> dict:
    keys = np.asarray(keys, dtype=object)
    out = {}
    for p in dict.fromkeys(keys.tolist()):
        v = face_t[keys == p]
        v = v[np.isfinite(v)]
        out[p] = round(float(v.mean()), 3) if v.size else None
    return out


@traced("irsim.interop.export_engine_results")
def export_engine_results(run_dir, out, engine: str, frame: int = 0, object_id: str | None = None,
                          blender=None) -> dict:
    """Face temperatures of one frame → FBX or GLB for Unity/Unreal, plus a JSON sidecar (UF-12-15).

    The model must be a glTF object of the run (an import_engine_model output). Encoding: vertex colour
    (T - lo) / (hi - lo) and UV map irsim_T (U = T [K], V = 1 where the face has a value).
    """
    if engine not in ENGINES:
        raise ConfigError("engine", "invalid_choice", f"{engine!r} not in {ENGINES}", engine)
    out = Path(out)
    if out.suffix.lower() not in (".fbx", ".glb"):
        raise ConfigError("out", "unsupported_format", f"{out.name}: expected .fbx or .glb", str(out))
    from ..scene.mesh import load_model
    from .export import _load_run, _scale, export_gltf_results
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = out.with_name(out.stem + ".irsim_result.glb")
    export_gltf_results(run_dir, stage, frame, object_id)          # validates frame, object and model digest
    meta, info, face, times = _load_run(run_dir, object_id, "gltf")
    lo, hi = _scale(face)
    rep = run_bridge("to-engine", stage, out, {"engine": engine, "scale_k": [lo, hi]}, blender)
    stage.unlink()
    keys = load_model(info["mesh_path"]).raw.usemtl
    sidecar = {"irsim_engine_export": 1, "engine": engine, "model": out.name, "object": info["id"],
               "source_model": info["mesh_path"], "run_dir": str(Path(run_dir)), "frame": frame,
               "frame_utc": times[frame], "config_hash": meta.get("config_hash", ""),
               "encoding": {"vertex_color": "linear gray (T - lo) / (hi - lo); magenta (0.5, 0, 0.5) = no value",
                            "uv_map": "irsim_T: U = temperature [K], V = 1 if the face has a value else 0",
                            "scale_k": [lo, hi]},
               "part_mean_temperature_k": _part_means(face[frame], keys)}
    side = out.with_name(out.stem + ".irsim.json")
    side.write_text(json.dumps(sidecar, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    rep["sidecar"] = str(side)
    return rep
