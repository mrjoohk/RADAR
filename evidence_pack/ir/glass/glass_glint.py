"""Sun glint off window glass in SWIR (REQ-036): mirror-lobe glass_window vs the previous lambert glass.

Usage: python glass_glint.py <out_dir>

Scene (P0 temperatures, no atmosphere, GEOM-IR0 noon, camera 45 deg from the west): three 6 x 6 m glass_window
panes over dry soil, side by side along y (image left = north). Pane A's normal bisects the sun and the camera
(the mirror geometry), pane B is tilted 0.5 deg off it and pane C 5 deg. Run "lobe" uses glass_window from the
environment DB (mirror lobe, specular fraction 1, 0.5 deg); run "lambert" is the same glass without the lobe,
as irsim drew glass before REQ-036.
Outputs: out_dir/glass_glint.json (pane mean band radiance per run), out_dir/glass_glint_swir.png.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "src"))
from irsim.config.validate import validate_ir_config  # noqa: E402
from irsim.geometry.frames import build_frame_set  # noqa: E402
from irsim.runner.run import run_ir_scenario  # noqa: E402
from irsim.scenarios import REFERENCE_MATERIALS, geom_ir0_config  # noqa: E402

PANES = {"A_mirror": (0.0, -9.0), "B_0p5deg": (0.5, 0.0), "C_5deg": (5.0, 9.0)}       # tilt, y position


def geometry():
    cfg = geom_ir0_config("SW0")
    cfg["sensor"]["aim_point_m"] = [0.0, 0.0, 6.0]
    fs = build_frame_set(validate_ir_config(cfg))
    to_cam = fs.pos_m[0] - np.array([0.0, 0.0, 6.0])
    sun = np.asarray(fs.suns[0].dir_enu)
    cam = to_cam / np.linalg.norm(to_cam)
    return sun, cam


def write_objs(work: Path) -> dict:
    """One OBJ per pane (separate objects, so the object truth tells them apart) → {pane: path}."""
    sun, cam = geometry()
    half = (sun + cam) / np.linalg.norm(sun + cam)
    axis = np.cross(half, [0.0, 0.0, 1.0])
    axis /= np.linalg.norm(axis)
    paths = {}
    for name, (tilt, y) in PANES.items():
        a = math.radians(tilt)
        n = half * math.cos(a) + np.cross(axis, half) * math.sin(a)
        u = np.cross([0.0, 1.0, 0.0], n)
        u /= np.linalg.norm(u)
        v = np.cross(n, u)
        c = np.array([0.0, y, 6.0])
        lines = ["v {:.9f} {:.9f} {:.9f}".format(*(c + 3 * (p * u + q * v))) for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        paths[name] = work / f"{name}.obj"
        paths[name].write_text("\n".join(lines + ["usemtl glass", "f 1 2 3 4"]) + "\n", encoding="utf-8")
    return paths


def run(out: Path, name: str, glass_id: str, db: Path) -> dict:
    work = out / name
    work.mkdir(parents=True, exist_ok=True)
    paths = write_objs(work)
    cfg = geom_ir0_config("SW0", materials_db=[str(REFERENCE_MATERIALS), str(db)], objects=[{
        "id": name, "mesh_path": str(path), "axes": "z_up",
        "parts": {"glass": {"material": glass_id, "temperature_k": 300.0}}} for name, path in paths.items()])
    cfg["sensor"]["aim_point_m"] = [0.0, 0.0, 6.0]
    cfg["sensor"]["fpa"] = {"nx": 96, "ny": 64}
    cfg["output"] = {"truth": ["object_id"], "face_temperature": False}
    r = run_ir_scenario(cfg, work / "run", backend="cpu")
    d = r.bundle.output_dir
    rad = np.load(d / "radiance_ap.npy")[0].astype(np.float64)
    obj = np.load(d / "truth_object_id.npy")[0]
    meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
    return {"radiance": rad, "object": obj, "warnings": [w["code"] for w in meta["warnings"]],
            "mode": meta["radiometry_mode"]}


def pane_medians(r: dict) -> dict:
    """Median band radiance and pixel count of each pane (object truth; objects in PANES order)."""
    return {name: {"median": round(float(np.median(r["radiance"][r["object"] == k])), 2),
                   "pixels": int(np.count_nonzero(r["object"] == k))} for k, name in enumerate(PANES)}


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    env = yaml.safe_load((REPO / "data/materials/irsim_environment.yaml").read_text(encoding="utf-8"))
    glass = next(m for m in env["materials"] if m["id"] == "glass_window")
    lam = json.loads(json.dumps(glass))
    lam["id"] = "glass_window_lambert"
    del lam["infrared"]["brdf"]
    db = out / "glass_lambert.yaml"
    db.write_text(json.dumps({"materials": [lam]}), encoding="utf-8")
    res = {name: run(out, name, gid, db) for name, gid in (("lobe", "glass_window"), ("lambert", "glass_window_lambert"))}
    summary = {name: {"mode": r["mode"], "warnings": r["warnings"], "pane_radiance_w_m2_sr": pane_medians(r)}
               for name, r in res.items()}
    (out / "glass_glint.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LogNorm
    vmax = max(float(r["radiance"].max()) for r in res.values())
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.6), constrained_layout=True)
    for ax, (name, title) in zip(axes, (("lambert", "before: glass reflects diffusely"),
                                        ("lobe", "now: mirror-like glass (REQ-036)"))):
        im = ax.imshow(np.clip(res[name]["radiance"], 1e-1, None), cmap="gray", norm=LogNorm(1e-1, vmax))
        ax.set_title(f"SWIR 0.9-1.7 um, noon - {title}", fontsize=9)
        ax.set_xticks([])
        ax.set_yticks([])
    fig.colorbar(im, ax=axes, shrink=0.9, label="band radiance W/(m2 sr), log scale")
    fig.text(0.01, 0.01, "panes left to right: 5 deg off the mirror geometry, 0.5 deg off, exactly at it "
             "(camera 45 deg from the west, 4.2 km)", fontsize=8)
    fig.savefig(out / "glass_glint_swir.png", dpi=110)


if __name__ == "__main__":
    main()
