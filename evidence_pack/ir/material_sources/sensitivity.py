"""How much the uncertain material values move temperature and LWIR brightness temperature.

Each variant is a 3 m square ground patch under the demo weather (open sky, no shadow), one irsim run.
Usage: python sensitivity.py <work_dir> <out.json>
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "evidence_pack/ir/p1_chain/diurnal_demo")]
from make_demo import MATERIALS_DB, TIMES, config  # noqa: E402

SOIL_WET = {"k_wmk": 2.20, "rho_kgm3": 2000.0, "cp_jkgk": 1480.0}       # [OKE] saturated sandy soil
SOIL_CLAY = {"k_wmk": 0.25, "rho_kgm3": 1600.0, "cp_jkgk": 890.0}       # [OKE] dry clay soil
SOIL_OLD = {"k_wmk": 0.60, "rho_kgm3": 1500.0, "cp_jkgk": 1000.0}       # value used before this change
VARIANTS = {                                                            # id → (base, alpha, eps (LW, thermal), layer 0)
    "olive": ("armor_olive", None, None, {}), "olive_alpha_carc": ("armor_olive", 0.75, None, {}),
    "olive_eps_foi": ("armor_olive", None, 0.90, {}), "olive_10mm": ("armor_olive", None, None, {"thickness_m": 0.01}),
    "lowe": ("armor_lowe", None, None, {}), "lowe_alpha_as_olive": ("armor_lowe", 0.89, None, {}),
    "lowe_eps_silver": ("armor_lowe", None, 0.41, {}),
    "cover": ("armor_cover", None, None, {}), "cover_eps_lo": ("armor_cover", None, 0.70, {}),
    "cover_eps_hi": ("armor_cover", None, 0.90, {}), "cover_alpha_carc": ("armor_cover", 0.75, None, {}),
    "soil": ("soil_dry", None, None, {}), "soil_alpha_lo": ("soil_dry", 0.70, None, {}),
    "soil_alpha_hi": ("soil_dry", 0.85, None, {}), "soil_clay": ("soil_dry", None, None, SOIL_CLAY),
    "soil_wet": ("soil_dry", None, None, SOIL_WET), "soil_old_layer": ("soil_dry", None, None, SOIL_OLD),
    "asphalt": ("asphalt", None, None, {}), "asphalt_k_default": ("asphalt", None, None, {"k_wmk": 1.16}),
    "asphalt_alpha_fhwa": ("asphalt", 0.85, None, {}),
}


def main():
    from irsim.runner.run import run_ir_scenario
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    work.mkdir(parents=True, exist_ok=True)
    db = {m["id"]: m for m in yaml.safe_load(MATERIALS_DB.read_text(encoding="utf-8"))["materials"]}
    mats, regions = [], []
    for i, (vid, (base, alpha, eps, layer)) in enumerate(VARIANTS.items()):
        m = copy.deepcopy(db[base])
        m["id"] = vid
        if alpha is not None:
            m["thermal"]["solar_absorptivity"] = alpha
        if eps is not None:
            m["thermal"]["emissivity_lw"] = m["infrared"]["lw"] = eps
        m["thermal"]["layers"][0].update(layer)
        mats.append(m)
        x, y = -8.0 + 4.0 * (i % 5), -6.0 + 4.0 * (i // 5)
        regions.append({"polygon_m": [[x - 1.5, y - 1.5], [x + 1.5, y - 1.5], [x + 1.5, y + 1.5], [x - 1.5, y + 1.5]],
                        "material": vid})
    mats.append({**copy.deepcopy(db["soil_dry"]), "id": "rest"})
    (work / "materials.yaml").write_text(yaml.safe_dump({"materials": mats}, sort_keys=False), encoding="utf-8")
    cfg = config("LW0", work)
    cfg["scene"].update(objects=[], materials_db=[str(work / "materials.yaml")],
                        ground={"regions": regions, "background": {"material": "rest"}})
    cfg["thermal"].update(ground_cell_m=0.5, ground_extent_m=[-12.0, 12.0, -10.0, 10.0])
    r = run_ir_scenario(cfg, work / "LW0")
    print(r.backend_used, *r.warnings, sep="\n")
    mat = np.load(work / "LW0" / "truth_material_id.npy")[0]
    t, bt = (np.load(work / "LW0" / f"{n}.npy").astype(float) for n in ("truth_temperature_k", "brightness_temp_k"))
    index = json.loads((work / "LW0" / "metadata.json").read_text(encoding="utf-8"))["material_sources"]
    doc = {"times_utc": TIMES, "variants": {}}
    for vid in VARIANTS:
        inner = mat == index[vid]["index"]
        tk = [float(np.median(t[k][inner])) for k in range(len(TIMES))]
        bk = [float(np.median(bt[k][inner])) for k in range(len(TIMES))]
        doc["variants"][vid] = {"pixels": int(inner.sum()), "temperature_k": tk, "brightness_k": bk}
        print(f"{vid:20s} T", " ".join(f"{v:6.1f}" for v in tk), "| BT", " ".join(f"{v:6.1f}" for v in bk))
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
