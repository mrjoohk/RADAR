"""A camouflage-patterned plate: one mesh, two paints from a material map, LWIR and SWIR at noon.

Usage: python camo_plate.py <work_dir> <out_dir>
Pattern: blotches of armor_carc383 (solar absorptivity 0.75, SWIR emissivity 0.61) on armor_olive
(0.89, 0.89). Same plate, same weather (2026-06-12, demo files), P1 thermal model.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "evidence_pack/ir/p1_chain/diurnal_demo"), str(REPO / "tests/ir")]
from make_demo import TIMES, config  # noqa: E402
from ir_support import write_textured_plate_obj  # noqa: E402


def pattern(path, n=256, seed=3):
    from PIL import Image
    from scipy import ndimage
    rng = np.random.default_rng(seed)
    field = ndimage.gaussian_filter(rng.standard_normal((n, n)), 10, mode="wrap")
    Image.fromarray((field > 0.0).astype(np.uint8), mode="L").save(path)


def main():
    from irsim.runner.run import run_ir_scenario
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    pattern(out / "camo_map.png")
    plate = write_textured_plate_obj(work / "plate.obj", half=6.0, z=0.3)
    obj = {"id": "plate", "mesh_path": str(plate), "axes": "z_up", "parts": {"plate": {
        "material": "armor_olive",
        "material_map": {"image": str(out / "camo_map.png"), "lut": {0: "armor_olive", 1: "armor_carc383"}}}}}
    stats = {}
    for band in ("LW0", "SW0"):
        cfg = config(band, work)
        cfg["scene"]["objects"] = [obj]
        cfg["sensor"]["frame"]["times_utc"] = [TIMES[4]]                       # 12 h local
        cfg["sensor"]["fpa"] = {"nx": 224, "ny": 160}
        cfg["thermal"].update(max_facet_m=0.1, ground_cell_m=0.5, ground_extent_m=[-10.0, 10.0, -10.0, 10.0],
                              spinup_h=48.0)
        run_ir_scenario(cfg, work / band)
        meta = json.loads((work / band / "metadata.json").read_text(encoding="utf-8"))
        idx = {k: v["index"] for k, v in meta["material_sources"].items()}
        mat = np.load(work / band / "truth_material_id.npy")[0]
        img = np.load(work / band / ("brightness_temp_k.npy" if band == "LW0" else "dn.npy"))[0].astype(float)
        t = np.load(work / band / "truth_temperature_k.npy")[0].astype(float)
        stats[band] = {m: {"pixels": int((mat == idx[m]).sum()), "image_mean": float(img[mat == idx[m]].mean()),
                           "temperature_mean_k": float(t[mat == idx[m]].mean())}
                       for m in ("armor_olive", "armor_carc383")}
        np.save(out / f"{band}_image.npy", img.astype(np.float32))
        np.save(out / f"{band}_material.npy", mat.astype(np.int16))
    (out / "camo_plate.json").write_text(json.dumps(stats, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(stats, indent=1))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "Malgun Gothic", "axes.unicode_minus": False})
    from PIL import Image
    fig, ax = plt.subplots(1, 4, figsize=(17, 4.2))
    ax[0].imshow(np.asarray(Image.open(out / "camo_map.png")), cmap="gray", interpolation="nearest")
    ax[0].set_title("소재 맵 (흰색 = Green 383 추정, 검정 = 국방색)")
    ax[1].imshow(np.load(out / "LW0_material.npy"), cmap="gray", interpolation="nearest")
    ax[1].set_title("영상의 진실 소재")
    lw = np.load(out / "LW0_image.npy")
    plate_px = np.load(out / "LW0_material.npy") >= 0
    lo, hi = np.percentile(lw, [1, 99.5])
    ax[2].imshow(lw, cmap="gray", vmin=lo, vmax=hi, interpolation="nearest")
    ax[2].set_title(f"LWIR 밝기온도 12시 ({lo:.0f} ~ {hi:.0f} K)")
    sw = np.load(out / "SW0_image.npy")
    ax[3].imshow(sw, cmap="gray", vmin=0, vmax=np.percentile(sw, 99.5), interpolation="nearest")
    ax[3].set_title("SWIR 12시 (DN)")
    for a in ax:
        a.set_xticks([]), a.set_yticks([])
    fig.tight_layout()
    fig.savefig(out / "camo_plate.png", dpi=90, facecolor="white")
    del plate_px


if __name__ == "__main__":
    main()
