"""IF-03 surface -> image: single-look speckle statistics emerge from sub-scatterers (UF-03-05, REQ-009, A8)."""
import json
from pathlib import Path

import numpy as np
import pytest

from radarsim.evaluation import distributed_stats
from radarsim.scenarios import geom0_config, resolution_units
from radarsim.testing import preferred_backend, run_chain

REPORTS = Path(__file__).resolve().parents[2] / "reports" / "target_library"


@pytest.mark.slow
def test_scene_to_image_speckle_statistics():
    band, frac = "X", 0.5
    _, gr, az = resolution_units(band, frac)
    irw_a = 0.886 * az
    m_r = int(np.ceil(2 * irw_a / gr)) + 1  # edge margin (2 IRW, azimuth IRW governs) in range cells
    cells = (100 + 2 * m_r, 104)
    hx, hy = cells[1] * az / 2, cells[0] * gr / 2
    poly = [[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]]
    tg = [{"id": "srf", "kind": "surface", "polygon_m": poly, "sigma0_db": -10.0, "density": 10}]
    cfg = geom0_config(band, targets=tg, grid_cells=(cells[0] + 2, cells[1] + 2), aperture_fraction=frac, seed=5)
    ch = run_chain(cfg, "cal", backend=preferred_backend())
    g = ch["slc"].grid
    sig = 10 ** (np.asarray(ch["cal"].sigma0_db, np.float64) / 10)
    st = distributed_stats(sig, g.x_m, g.y_m, poly, (0.886 * gr, irw_a), spacing_m=(az, gr), min_cells=10_000)
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "speckle_statistics.json").write_text(json.dumps({"density": 10, **st}, indent=1), encoding="utf-8")
    assert st["n_cells"] >= 10_000
    assert abs(st["enl"] - 1.0) <= 0.15, st
    assert st["ks_p"] >= 0.05, st
