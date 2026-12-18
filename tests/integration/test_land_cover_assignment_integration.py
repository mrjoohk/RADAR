"""REQ-043 / UF-11-07, UF-11-08, UF-11-09, UF-03-27, UF-07-02: GEOREG0 terrain rows take the land-cover class of their
position; the class shares of the rows match the class shares of the terrain area outside the buildings."""
import sys
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import scene_of  # noqa: E402
from p14_support import georeg0_config  # noqa: E402
from p15_support import area_shares, georeg0_land_cover_config, record  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.geo.landcover import lookup_land_cover  # noqa: E402
from radarsim.geo.terrain import region_enu  # noqa: E402

@pytest.mark.slow
def test_georeg0_class_fractions_match_terrain_area():
    """Given GEOREG0 with the land cover of REQ-048, When the scene is built, Then the class share of the terrain rows
    inside the region is within 1 %p of the class share of the terrain area outside the footprints, and the
    land-cover records are written."""
    t0 = time.perf_counter()
    cfg = georeg0_land_cover_config(products=("slc",))
    vc = validate_config(cfg)
    gs = vc.derived.geo_scene
    sc, _mesh = scene_of(cfg)
    t1 = time.perf_counter()
    rec = next(r for r in sc.targets if r.id == gs.geo_id)
    rows = sc.pos_m[rec.index]
    _c, _h, sq = region_enu(gs.region, gs.frame)
    lo, hi = sq.min(axis=0), sq.max(axis=0)
    inside = np.all((rows[:, :2] >= lo) & (rows[:, :2] <= hi), axis=1)
    codes, _, _ = lookup_land_cover(gs.land_cover, rows[inside], gs.frame)
    meas = {int(k): float(np.mean(codes == k)) for k in np.unique(codes)}
    pred = area_shares(gs, gs.frame)
    out = {"measured_share": meas, "area_share": pred, "rows_inside": int(inside.sum()),
           "class_pixels": gs.land_cover.class_pixels, "canopy_height_source": gs.land_cover.canopy_height_source,
           "record": rec.land_cover, "volume": {k: v for k, v in rec.volume.items() if k != "volume_index"},
           "scene_s": t1 - t0, "n_rows": sc.n, "n_volume_rows": sc.volume_rows.stop - sc.volume_rows.start}
    record("land_cover", "georeg0_class_shares", out)
    assert set(meas) == set(pred) == {10, 30, 40, 50, 60}
    for k in pred:
        assert abs(meas[k] - pred[k]) <= 0.01, (k, meas[k], pred[k])
    md = gs.as_metadata(gs.frame)["land_cover"]
    assert md["class_pixels"] == {"10": 583, "30": 10, "40": 53, "50": 3014, "60": 12}
    assert set(rec.land_cover["class_sub_scatterers"]) == {"10", "30", "40", "50", "60"}
    assert sc.n <= 10_000_000
