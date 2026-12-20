"""One table for the image sky's uncertainty: each term's change of the LWIR hemispheric emissivity and of the contrast.

Usage: python sky_budget.py <out.json>

The image uses the sky only through the hemispheric 8-12 um emissivity (A12). Each term below is a change of it from
the model, at each diurnal demo frame, taken from the earlier evidence of this folder (each against its own model
baseline, so the differences, not the levels, are combined):
    diffusivity      1 - 2E3 exact layer minus 1.66                  hemispheric_conversion.json
    kimball          Kimball 1982 conversion of the model zenith      hemispheric.json (rendered)
    lapse            6.5 K/km to 11 km instead of the isothermal layer hemispheric.json (rendered)
    idso_166         column scaled to the Idso zenith, 1.66           sensitivity.json (rendered)
    idso_kimball     Kimball conversion of the Idso zenith            hemispheric.json (rendered)
    inversion        3-6 K over 100-300 m, night frames only          night_residual.json
    continuum        self-continuum with e^2 form, e_ref 0-16.8 hPa   night_residual.json
    aerosol          LW aerosol 0.02 per km halved and doubled        computed here (1.66, the model's columns)
Contrast changes: rendered where the evidence rendered the case; otherwise estimated as the term's change of the
hemispheric emissivity times the frame's contrast per unit hemispheric emissivity, the mean slope of the three
rendered cases (kimball, lapse, idso_166) at that frame. The rendered cases show how far that proportionality holds.
The terms are not independent (the continuum and the inversion both act on the water, Kimball and the lapse rate
both lower the slant-path emission), so they are listed, not added.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from hemispheric_conversion import DIFFUSIVITY, X, band, columns, planck  # noqa: E402

VEH = ("low_emissivity", "covered")


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def main():
    conv, hemi, sens, night = (load(n) for n in ("hemispheric_conversion.json", "hemispheric.json",
                                                    "sensitivity.json", "night_residual.json"))
    hours = hemi["hours_kst"]
    n = len(hours)
    terms = {}

    def rendered(dh, diff):
        return {"d_hemi": [round(v, 4) for v in dh],
                "d_contrast_k": {v: [round(x, 3) for x in diff["vehicles"][v]["bt_contrast_k"]] for v in VEH},
                "contrast": "rendered"}

    sky_h = hemi["sky"]
    terms["kimball"] = rendered([s["hemispheric_kimball"] - s["hemispheric_model"] for s in sky_h["kimball"]],
                                hemi["case_minus_model"]["kimball"])
    terms["lapse"] = rendered([s["hemispheric_lapse"] - s["hemispheric_model"] for s in sky_h["lapse"]],
                              hemi["case_minus_model"]["lapse"])
    terms["idso_kimball"] = rendered([s["hemispheric_idso_kimball"] - s["hemispheric_model"]
                                      for s in sky_h["idso_kimball"]], hemi["case_minus_model"]["idso_kimball"])
    terms["idso_166"] = rendered([s["hemispheric_idso"] - s["hemispheric_model"] for s in sens["sky"]],
                                 sens["idso_minus_model"])

    slope = {}
    for v in VEH:
        slope[v] = [float(np.mean([terms[t]["d_contrast_k"][v][i] / terms[t]["d_hemi"][i]
                                   for t in ("kimball", "lapse", "idso_166")])) for i in range(n)]

    def estimated(dh_lo, dh_hi, note):
        out = {"d_hemi": [None if lo is None else [round(lo, 4), round(hi, 4)] for lo, hi in zip(dh_lo, dh_hi)],
               "d_contrast_k": {}, "contrast": "estimated", "note": note}
        for v in VEH:
            out["d_contrast_k"][v] = [None if lo is None else sorted([round(lo * slope[v][i], 2),
                                                                      round(hi * slope[v][i], 2)])
                                      for i, (lo, hi) in enumerate(zip(dh_lo, dh_hi))]
        return out

    cf = conv["frames"]
    d = [f["hemi_exact_iso"] - f["hemi_model"] for f in cf]
    terms["diffusivity"] = estimated(d, d, "exact isothermal layer minus 1.66")

    nf = night["frames"]
    inv = [[f["inversion"][k]["hemi_8_12"] - f["model"]["hemi_8_12"] for k in f["inversion"]] if "inversion" in f
           else None for f in nf]
    terms["inversion"] = estimated([None if x is None else min(x) for x in inv],
                                   [None if x is None else max(x) for x in inv], "3-6 K over 100-300 m, 00-06 h")
    con = [[f["continuum"][k]["hemi_8_12"] - f["model"]["hemi_8_12"] for k in f["continuum"]] for f in nf]
    terms["continuum"] = estimated([min(x) for x in con], [max(x) for x in con], "e_ref 0-16.8 hPa")

    aer = []
    for f in cf:
        t = f["t_air_k"]
        h2o, co2, a = columns(f["w_mm"])
        w = planck(X, t)
        base = band(-np.expm1(-DIFFUSIVITY * (h2o + co2 + a)), w)
        aer.append([band(-np.expm1(-DIFFUSIVITY * (h2o + co2 + s * a)), w) - base for s in (0.5, 2.0)])
    terms["aerosol"] = estimated([x[0] for x in aer], [x[1] for x in aer], "LW aerosol x0.5 and x2")

    doc = {"note": "see the module docstring", "hours_kst": hours,
           "contrast_per_unit_hemi_k": {v: [round(s, 2) for s in slope[v]] for v in VEH},
           "model_hemi_1p66": [round(s["hemispheric_model"], 4) for s in sky_h["kimball"]],
           "terms": terms}
    Path(sys.argv[1]).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print("slope", doc["contrast_per_unit_hemi_k"])
    for k, v in terms.items():
        print(k, v["contrast"], v["d_hemi"][0], v["d_hemi"][5], v["d_contrast_k"]["low_emissivity"][0],
              v["d_contrast_k"]["low_emissivity"][5], v["d_contrast_k"]["covered"][0])


if __name__ == "__main__":
    main()
