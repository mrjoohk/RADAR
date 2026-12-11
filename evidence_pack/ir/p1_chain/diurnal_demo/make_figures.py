"""Figures of the diurnal demo. Usage: python make_figures.py <work_dir> <out_dir>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_demo import VEHICLES  # noqa: E402

plt.rcParams.update({"font.family": "Malgun Gothic", "axes.unicode_minus": False, "font.size": 11})
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600"]
NAMES = {"painted": "기준 도장", "engine_on": "엔진 가동", "low_emissivity": "저방사 도료", "covered": "위장 덮개"}
HOURS = [3 * k for k in range(8)]
BANDS = {"LW0": "LWIR 8–12 µm", "MW0": "MWIR 3.7–4.8 µm", "SW0": "SWIR 0.9–1.7 µm"}


def load(work, band, name):
    return np.load(work / band / f"{name}.npy")


def frame(ax, img, lo, hi, obj, label):
    ax.imshow(img, cmap="gray", vmin=lo, vmax=hi, interpolation="nearest")
    ax.set_xticks([]), ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    if label:
        for i, vid in enumerate(VEHICLES):
            r, c = np.nonzero(obj == i)
            ax.text(c.mean(), r.min() - 6, NAMES[vid], color="white", ha="center", va="bottom", fontsize=9.5,
                    bbox={"facecolor": "black", "alpha": 0.6, "pad": 1.5, "lw": 0})


def thermal_range(img):
    return np.percentile(img, [0.3, 99.0])


def sheet(work, out):
    ks = (0, 3, 4, 6)                                            # 00, 09, 12, 18 h
    obj = load(work, "LW0", "truth_object_id")[0]
    fig, ax = plt.subplots(len(ks), 3, figsize=(16, 16.4))
    sw = load(work, "SW0", "dn")
    sw_hi = np.percentile(sw[4], 99.5)
    for i, k in enumerate(ks):
        for j, band in enumerate(BANDS):
            a = ax[i, j]
            if band == "SW0":
                img, lo, hi = sw[k], 0.0, sw_hi
                note = f"0 ~ {sw_hi:.0f} DN"
            else:
                img = load(work, band, "brightness_temp_k")[k]
                lo, hi = thermal_range(img)
                note = f"{lo:.0f} ~ {hi:.0f} K"
            frame(a, img, lo, hi, obj, i == 0 and j == 0)
            a.set_title((f"{BANDS[band]}\n" if i == 0 else "") + f"{HOURS[k]:02d}시   {note}", color=INK, fontsize=12)
    fig.suptitle("같은 장면의 시각·대역별 IR 영상 (밝을수록 뜨겁거나 밝음)", fontsize=16, color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.985))
    fig.savefig(out / "band_time_sheet.png", dpi=85, facecolor="white")
    plt.close(fig)


def lw_day(work, out):
    bt, obj = load(work, "LW0", "brightness_temp_k"), load(work, "LW0", "truth_object_id")[0]
    fig, ax = plt.subplots(4, 2, figsize=(13, 20.2))
    for k in range(8):
        lo, hi = thermal_range(bt[k])
        frame(ax.flat[k], bt[k], lo, hi, obj, True)
        ax.flat[k].set_title(f"{HOURS[k]:02d}시   {lo:.0f} ~ {hi:.0f} K", color=INK, fontsize=13)
    fig.suptitle("LWIR 하루 변화: 밝기온도, 프레임마다 명암 자동 조정", fontsize=16, color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.985))
    fig.savefig(out / "lwir_day.png", dpi=85, facecolor="white")
    plt.close(fig)


def contrast(work):
    doc = {}
    for band in ("LW0", "MW0"):
        bt = load(work, band, "brightness_temp_k").astype(float)
        obj, mat = load(work, band, "truth_object_id"), load(work, band, "truth_material_id")
        soil_id = np.bincount(mat[0][obj[0] < 0].ravel()).argmax()          # background material
        bg = [bt[k][(obj[k] < 0) & (mat[k] == soil_id)].mean() for k in range(8)]
        doc[band] = {"soil_k": bg, **{v: [bt[k][obj[k] == i].mean() - bg[k] for k in range(8)]
                                      for i, v in enumerate(VEHICLES)}}
    return doc


def lines(doc, out):
    fig, ax = plt.subplots(figsize=(10, 5.6))
    ends = sorted(((doc["LW0"][v][-1], v) for v in VEHICLES))
    pos, last = {}, -np.inf
    for y, v in ends:                                            # keep the direct labels apart
        last = pos[v] = max(y, last + 1.6)
    for color, vid in zip(COLORS, VEHICLES):
        y = doc["LW0"][vid]
        ax.plot(HOURS, y, color=color, lw=2, marker="o", ms=7, mec="white", mew=1.5, label=NAMES[vid], clip_on=False)
        ax.text(21.5, pos[vid], f"{NAMES[vid]} {y[-1]:+.1f}", color=INK, va="center", fontsize=11)
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xlim(0, 21), ax.set_xticks(HOURS, [f"{h:02d}시" for h in HOURS])
    ax.set_ylabel("차량과 토양의 밝기온도 차 (K)", color=INK2)
    ax.grid(axis="y", color=GRID, lw=1), ax.set_axisbelow(True)
    ax.tick_params(colors=INK2, length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.legend(frameon=False, ncol=4, loc="lower left", bbox_to_anchor=(0, 1.0), labelcolor=INK, borderaxespad=0.2)
    ax.set_title("LWIR에서 차량이 배경보다 얼마나 뜨겁게 보이는가", loc="left", color=INK, fontsize=14, pad=34)
    fig.tight_layout(rect=(0, 0, 0.98, 1))
    fig.savefig(out / "lwir_contrast.png", dpi=110, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def main():
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sheet(work, out)
    lw_day(work, out)
    doc = contrast(work)
    lines(doc, out)
    (out / "contrast.json").write_text(json.dumps({"hours_kst": HOURS, **doc}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
