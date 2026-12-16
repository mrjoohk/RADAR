"""SWIR at local noon: the same objects inside a glass house and in the open, clear glass vs the old opaque glass.

Usage: python greenhouse.py <out_dir>

Scene (P0, fixed temperatures 300 K, no atmosphere): on dry soil, a 14 x 10 x 3 m glass house (four walls and a
roof of glass_window) holds a marble block, an olive vehicle-sized box and a black rubber mat; the same three
objects stand in the open 20 m to the north. Run "clear" uses glass_window from the environment DB (SW
transmittance 0.698, REQ-029). Run "opaque" uses the previous glass_window values (sw 0.92, no transmittance),
which is how irsim drew every window before REQ-029.
Outputs: out_dir/greenhouse_swir.png and greenhouse.json (area means of radiance per object and run).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "src"))
from irsim.runner.run import run_ir_scenario  # noqa: E402
from irsim.scenarios import REFERENCE_MATERIALS, geom_ir0_config  # noqa: E402

OLD_GLASS = {"materials": [{"id": "glass_window_opaque", "infrared": {
    "model": "band_gray", "sw": 0.92, "mw": 0.97, "lw": 0.83,
    "source": "glass_window values before REQ-029 (ECOSTRESS 1 - R; absorption and transmission lumped)"}}]}
CONTENTS = {"marble": (-3.5, 0.0, 3.0, 3.0, 1.0), "olive": (2.0, 0.0, 4.0, 2.0, 1.8), "rubber": (0.0, 3.5, 6.0, 1.5, 0.05)}
HOUSE = (0.0, 0.0, 14.0, 10.0, 3.0)
OPEN_DY = 20.0               # the camera looks east, so north is to the left in the image


class Mesh:
    def __init__(self):
        self.v, self.groups = [], {}

    def quad(self, part, pts):
        base = len(self.v) + 1
        self.v.extend(pts)
        self.groups.setdefault(part, []).append(tuple(range(base, base + 4)))

    def box(self, part, cx, cy, sx, sy, sz, top=True):
        x0, x1, y0, y1 = cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2
        if top:
            self.quad(part, [(x0, y0, sz), (x1, y0, sz), (x1, y1, sz), (x0, y1, sz)])
        self.quad(part, [(x0, y0, 0), (x1, y0, 0), (x1, y0, sz), (x0, y0, sz)])
        self.quad(part, [(x1, y1, 0), (x0, y1, 0), (x0, y1, sz), (x1, y1, sz)])
        self.quad(part, [(x0, y1, 0), (x0, y0, 0), (x0, y0, sz), (x0, y1, sz)])
        self.quad(part, [(x1, y0, 0), (x1, y1, 0), (x1, y1, sz), (x1, y0, sz)])

    def write(self, path):
        lines = [f"v {x} {y} {z}" for x, y, z in self.v]
        for part, faces in self.groups.items():
            lines.append(f"usemtl {part}")
            lines += ["f " + " ".join(map(str, f)) for f in faces]
        Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def scene(work: Path) -> Path:
    m = Mesh()
    m.box("glass", *HOUSE)
    for name, (x, y, sx, sy, sz) in CONTENTS.items():
        m.box(name, x, y, sx, sy, sz)
        m.box(name + "_open", x, y + OPEN_DY, sx, sy, sz)
    path = work / "greenhouse.obj"
    m.write(path)
    return path


def config(work: Path, glass_material: str) -> dict:
    mats = {"marble": "marble", "olive": "armor_olive", "rubber": "rubber_black"}
    parts = {"glass": {"material": glass_material, "temperature_k": 300.0}}
    for k, v in mats.items():
        parts[k] = parts[k + "_open"] = {"material": v, "temperature_k": 300.0}
    db = work / "old_glass.yaml"
    db.write_text(json.dumps(OLD_GLASS), encoding="utf-8")
    cfg = geom_ir0_config("SW0", objects=[{"id": "greenhouse", "mesh_path": str(scene(work)), "axes": "z_up",
                                           "parts": parts}],
                          materials_db=[str(REFERENCE_MATERIALS), str(db)])
    cfg["scene"]["time_utc"] = "2026-06-21T03:30:00Z"           # 12:30 local at 127 E
    cfg["sensor"]["aim_point_m"] = [0.0, OPEN_DY / 2, 0.0]
    cfg["sensor"]["fpa"] = {"nx": 320, "ny": 200}
    cfg["output"] = {"truth": ["material_id"]}
    return cfg


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    res, imgs = {}, {}
    for run, glass in (("clear", "glass_window"), ("opaque", "glass_window_opaque")):
        work = out / f"work_{run}"
        work.mkdir(exist_ok=True)
        t0 = time.perf_counter()
        run_ir_scenario(config(work, glass), work / "run", backend="cpu")
        rad = np.load(work / "run" / "radiance_ap.npy")[0].astype(np.float64)
        mat = np.load(work / "run" / "truth_material_id.npy")[0]
        meta = json.loads((work / "run" / "metadata.json").read_text(encoding="utf-8"))
        idx = {k: v["index"] for k, v in meta["material_sources"].items()}
        imgs[run] = (rad, mat != idx["soil_dry"])
        res[run] = {"seconds": round(time.perf_counter() - t0, 1),
                    "glass_samples": meta["diagnostics"].get("glass_samples", 0),
                    "warnings": [w["code"] for w in meta["warnings"]],
                    "mean_radiance_w_m2_sr": {k: round(float(rad[mat == i].mean()), 4)
                                              for k, i in idx.items() if np.any(mat == i)}}
    # the objects under the roof, seen through it: compare against the open copies in the clear run
    res["note"] = ("material truth names the first surface, so pixels over the glass house count as glass; "
                   "the open copies give the unglazed values of marble, armor_olive and rubber_black")
    (out / "greenhouse.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    figure(imgs, out / "greenhouse_swir.png")
    print(json.dumps(res, indent=2))


def figure(imgs, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fg = np.logical_or.reduce([f for _, f in imgs.values()])
    r, c = np.nonzero(fg)
    r0, r1, c0, c1 = max(r.min() - 8, 0), r.max() + 9, max(c.min() - 8, 0), c.max() + 9
    crops = {k: a[r0:r1, c0:c1] for k, (a, _) in imgs.items()}
    hi = max(float(a.max()) for a in crops.values())
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    titles = {"clear": "clear glass (REQ-029, SW tau 0.70)", "opaque": "before: glass opaque (sw 0.92)"}
    for ax, (run, img) in zip(axes, crops.items()):
        im = ax.imshow(img, cmap="gray", vmin=0.0, vmax=hi, interpolation="nearest")
        ax.set_title(f"SWIR 0.9-1.7 um, 12:30 local - {titles[run]}", fontsize=9)
        ax.set_xticks([])
        ax.set_yticks([])
    fig.colorbar(im, ax=axes, shrink=0.8, label="band radiance W/(m2 sr)")
    fig.text(0.01, 0.01, "in each image, right: glass house holding a marble block, an olive box and a black mat; "
             "left: the same objects in the open (camera looks east from 4.2 km, 45 deg)", fontsize=8)
    fig.savefig(path, dpi=100, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
