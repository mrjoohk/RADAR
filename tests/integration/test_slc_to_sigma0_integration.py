"""IF-05 -> IF-06: uniform sigma0 = -10 dB surface reproduced (REQ-007)."""
import numpy as np

from radarsim.evaluation import distributed_stats
from radarsim.scenarios import geom0_config, resolution_units
from radarsim.testing import preferred_backend, run_chain


def surface_config(band, cells=(40, 40), sigma0_db=-10.0, grid_margin=4, seed=3, **kw):
    _, gr, az = resolution_units(band)
    hx, hy = cells[1] * az / 2, cells[0] * gr / 2
    poly = [[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]]
    tg = [{"id": "srf", "kind": "surface", "polygon_m": poly, "sigma0_db": sigma0_db, "density": 10}]
    cfg = geom0_config(band, targets=tg, grid_cells=(cells[0] + grid_margin, cells[1] + grid_margin), seed=seed, **kw)
    return cfg, poly, (gr, az)


def test_uniform_surface_sigma0_minus10db():
    cfg, poly, (gr, az) = surface_config("X", cells=(64, 40))  # 2 IRW edge margin uses the azimuth IRW
    ch = run_chain(cfg, "cal", backend=preferred_backend())
    g = ch["slc"].grid
    sig = 10 ** (np.asarray(ch["cal"].sigma0_db, np.float64) / 10)
    # independent samples one resolution unit apart (uniform windows: sinc zeros at integer units)
    st = distributed_stats(sig, g.x_m, g.y_m, poly, (0.886 * gr, 0.886 * az), spacing_m=(az, gr), min_cells=1000)
    assert st["n_cells"] >= 1000
    assert abs(st["mean_db"] + 10.0) <= 0.5, st
