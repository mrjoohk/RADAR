"""Band emissivity and solar absorptivity from ECOSTRESS Spectral Library spectra.

Usage: python derive_bands.py <out.json>     (needs internet; spectra are read in memory, not stored)

Data: ECOSTRESS Spectral Library v1.0, NASA JPL, https://speclib.jpl.nasa.gov
Cite: Meerdink et al. 2019, RSE 230, 111196; Baldridge et al. 2009, RSE 113, 711-715.
The spectra are directional (10 deg) hemispherical reflectance, so emissivity = 1 - R (Kirchhoff, A4).

Weights: SW 0.9-1.7 um by a 5772 K blackbody; MW 3.7-4.8 and LW 8-12 um by a 300 K blackbody;
eps_total 3 um to the end of the spectrum (at most 14 um) by 300 K; alpha_solar 0.3-2.5 um by 5772 K
(the first tabulated value is held below the start of the spectrum).
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.request

import numpy as np

BASE = "https://speclib.jpl.nasa.gov/ecospeclibdata/"
PAINT = "manmade.generalconstructionmaterial.paint.solid."
SPECTRA = {
    "olive_green_paint": [PAINT + "all.0407uuupnt.jhu.becknic", PAINT + "all.0408uuupnt.jhu.becknic"],
    "black_paint_on_aluminum": [PAINT + "all.0402uuupnt.jhu.becknic"],
    "silver_paint": [PAINT + "tir.1246.jpl.nicolet"],
    "paving_asphalt": [f"manmade.road.pavingasphalt.solid.all.{s}uuuasp.jhu.becknic" for s in ("0095", "0096", "0674")],
    "black_rubber": ["manmade.roofingmaterial.rubber.solid.all.0833uuurbr.jhu.becknic"],
    "bare_aluminum": ["manmade.roofingmaterial.metal.solid.all.0384uuualm.jhu.becknic"],
    "soil_inceptisol": [f"soil.inceptisol.{s}.jhu.becknic" for s in (
        "dystrochrept.none.all.88p2535", "haplumbrept.none.all.88p4699", "plaggept.none.all.85p3707",
        "ustocrept.none.all.82p2671", "xerumbrept.none.all.87p325", "haplumbrept.none.all.86p4561",
        "cryumbrept.none.all.87p3855")],
    # 2026-12-14: common game-environment surfaces (Unity / Unreal scenes)
    "concrete": ["manmade.concrete.constructionconcrete.solid.all.0598uuucnc.jhu.becknic"]
                + [f"manmade.concrete.pavingconcrete.solid.all.{s}uuucnc.jhu.becknic" for s in ("0397", "0424")]
                + ["manmade.concrete.pavingconcrete.solid.all.0092uuu_cnc.jhu.becknic"],
    "brick": [f"manmade.generalconstructionmaterial.brick.solid.all.{s}uuubrk.jhu.becknic"
              for s in ("0097", "0412", "0413")],
    "cinder_block": ["manmade.generalconstructionmaterial.cementcinderblock.solid.all.0432uuucnc.jhu.becknic"],
    "glass": ["manmade.generalconstructionmaterial.glas.solid.all.0796uuugls.jhu.becknic"],
    "marble": ["manmade.generalconstructionmaterial.marble.solid.all.0722uuumbl.jhu.becknic"],
    "wood": [f"manmade.generalconstructionmaterial.wood.solid.all.{s}uuuwod.jhu.becknic" for s in ("0404", "0410")],
    "roof_tile": ["manmade.roofingmaterial.tile.solid.all.0484uuupot.jhu.becknic"],
    "asphalt_shingle": ["manmade.roofingmaterial.roofingshingle.solid.all.0490uuuasp.jhu.becknic"]
                       + [f"manmade.roofingmaterial.shingle.solid.all.{s}uuuasp.jhu.becknic"
                          for s in ("0597", "0672", "0683")],
    "roofing_rubber": [f"manmade.roofingmaterial.rubber.solid.all.{s}uuurbr.jhu.becknic"
                       for s in ("0795", "0833", "0834")],
    "copper_roofing": [f"manmade.roofingmaterial.metal.solid.all.{s}uuucop.jhu.becknic"
                       for s in ("0681", "0682", "0692")],
    "steel_roofing": ["manmade.roofingmaterial.metal.solid.all.0525uuustla.jhu.becknic",
                      "manmade.roofingmaterial.metal.solid.all.0525uuustlb.jhu.becknic",
                      "manmade.roofingmaterial.metal.solid.all.0526uuustla.jhu.becknic"],
    "tap_water": ["water.tapwater.none.liquid.all.tapwater.jhu.becknic"],
    "seawater": ["water.seawater.none.liquid.tir.seawater.jhu.becknic"],
    "snow": [f"water.snow.{g}.{s}.all.{n}_snw_.jhu.becknic" for g, s, n in (
        ("finegranular", "fine", "fine"), ("mediumgranular", "medium", "medgran"),
        ("coarsegranular", "coarse", "coarse"))],
    "green_grass": ["vegetation.grass.unknown.unknown.all.grass.jhu.becknic"],
    "dry_grass": ["nonphotosyntheticvegetation.leaves.unknown.unknown.all.drygrass.jhu.becknic"],
    "conifer": ["vegetation.tree.unknown.unknown.all.conifer.jhu.becknic"],
    "deciduous": ["vegetation.tree.unknown.unknown.all.deciduous.jhu.becknic"],
}
QUANTITIES = {"sw": (0.9, 1.7, 5772.0), "mw": (3.7, 4.8, 300.0), "lw": (8.0, 12.0, 300.0),
              "eps_total": (3.0, 14.0, 300.0), "alpha_solar": (0.3, 2.5, 5772.0)}


def read_spectrum(name):
    text = urllib.request.urlopen(f"{BASE}{name}.spectrum.txt", timeout=60).read().decode("latin1")
    rows, head = [], {}
    for line in text.splitlines():
        m = re.match(r"^\s*([-\d.]+)\s+([-\d.]+)\s*$", line)
        if m:
            rows.append((float(m[1]), float(m[2])))
        elif ":" in line:
            key, val = line.split(":", 1)
            head[key.strip()] = val.strip()
    a = np.array(sorted(rows))
    return head, a[:, 0], 1.0 - a[:, 1] / 100.0


def weighted(lam, eps, lo, hi, temp):
    x = np.linspace(lo, hi, 4001)
    w = x ** -5.0 / np.expm1(14387.77 / (x * temp))
    return float(np.sum(w * np.interp(x, lam, eps)) / np.sum(w))


def main():
    out = {}
    for group, names in SPECTRA.items():
        samples = []
        for name in names:
            head, lam, eps = read_spectrum(name)
            time.sleep(0.5)
            rec = {"spectrum": name, "name": head.get("Name"), "sample": head.get("Sample No."),
                   "range_um": [float(lam[0]), float(lam[-1])]}
            for q, (lo, hi, temp) in QUANTITIES.items():
                if q == "eps_total":
                    hi = min(hi, float(lam[-1]))
                covered = lam[-1] >= hi - 0.01 and (lam[0] <= lo + 0.01 or (q == "alpha_solar" and lam[0] <= 0.45))
                rec[q] = round(weighted(lam, eps, lo, hi, temp), 4) if covered else None
            samples.append(rec)
        have = {q: [s[q] for s in samples if s[q] is not None] for q in QUANTITIES}
        out[group] = {"mean": {q: round(float(np.mean(v)), 3) for q, v in have.items() if v},
                      "min": {q: min(v) for q, v in have.items() if v},
                      "max": {q: max(v) for q, v in have.items() if v}, "samples": samples}
        print(group, out[group]["mean"])
    with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1)
        f.write("\n")


if __name__ == "__main__":
    main()
