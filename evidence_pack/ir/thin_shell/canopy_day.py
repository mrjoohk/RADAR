"""A raised horizontal panel over a day: back = exposed versus the old one-sided (adiabatic) model.

Usage: python canopy_day.py <work_dir> <out.json>
Panel 8 m × 8 m at 2.5 m height, armor_cover layers (fabric, insulation, steel), demo weather of 2026-06-12.
Reports the top and underside temperatures; the underside is what a ground-level or low-angle sensor sees.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "evidence_pack/ir/p1_chain/diurnal_demo")]
from make_demo import TIMES, config  # noqa: E402


def main():
    from irsim.config.validate import validate_ir_config
    from irsim.errors import IrRunLog
    from irsim.runner.run import _prepare
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    work.mkdir(parents=True, exist_ok=True)
    obj = work / "panel.obj"
    obj.write_text("v -4 -4 2.5\nv 4 -4 2.5\nv 4 4 2.5\nv -4 4 2.5\nusemtl p\nf 1 2 3 4\n", encoding="utf-8")
    doc = {"times_utc": TIMES, "panel": "8 m x 8 m at 2.5 m, armor_cover", "cases": {}}
    for name, back in (("exposed", {"type": "exposed"}), ("adiabatic", None)):
        cfg = config("LW0", work)
        cfg["scene"]["objects"] = [{"id": "panel", "mesh_path": str(obj), "axes": "z_up",
                                    "parts": {"p": {"material": "armor_cover", **({"back": back} if back else {})}}}]
        cfg["thermal"].update(max_facet_m=2.0, ground_cell_m=1.0, ground_extent_m=[-10.0, 10.0, -10.0, 10.0])
        ctx = _prepare(validate_ir_config(cfg), None, IrRunLog())
        fac, t = ctx.facets, ctx.thermal.t_frames_k.astype(np.float64)
        front = np.arange(fac.n_object)
        rec = {"top_k": t[:, front].mean(axis=1).round(2).tolist()}
        if fac.back_of is not None:
            rec["underside_k"] = t[:, fac.back_of[front]].mean(axis=1).round(2).tolist()
            rec["underside_v_sky"] = float(ctx.thermal.v_sky[fac.back_of[front]].mean())
        rec["top_v_sky"] = float(ctx.thermal.v_sky[front].mean())
        doc["cases"][name] = rec
        print(name, rec)
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
