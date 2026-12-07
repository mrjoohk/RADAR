"""REQ-014 e2e (UF-03-03, UF-03-05, UF-09-05): speckle statistics do not depend on how a region is tessellated."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1_support import backend, record, run  # noqa: E402

from radarsim.evaluation import load_bundle  # noqa: E402
from radarsim.evaluation.face_projection import project_face  # noqa: E402
from radarsim.scenarios import geom0_config, resolution_units  # noqa: E402

SIDE = 400.0


def _triangles(n_x=4, n_y=8):
    xs, ys = np.linspace(-SIDE / 2, SIDE / 2, n_x + 1), np.linspace(-SIDE / 2, SIDE / 2, n_y + 1)
    tg = []
    for i in range(n_x):
        for j in range(n_y):
            a, b, c, d = (xs[i], ys[j]), (xs[i + 1], ys[j]), (xs[i + 1], ys[j + 1]), (xs[i], ys[j + 1])
            for k, tri in enumerate(((a, b, c), (a, c, d))):
                tg.append({"id": f"t{i}_{j}_{k}", "kind": "surface", "polygon_m": [list(p) for p in tri],
                           "sigma0_db": -10.0, "density": 10})
    return tg


@pytest.mark.slow
def test_one_polygon_vs_64_triangles_enl_and_beta0(tmp_path):
    """Given the same 400 m × 400 m flat region as one polygon and as 64 triangles (density 10, noise off),
    When the single-look ENL and mean β⁰ are computed on the same inset region, Then ENL differs by ≤ 0.1 and the
    mean β⁰ by ≤ 0.2 dB."""
    _s, gr, az = resolution_units("X", 0.25)
    h = SIDE / 2
    one = [{"id": "sq", "kind": "surface", "polygon_m": [[-h, -h], [h, -h], [h, h], [-h, h]], "sigma0_db": -10.0,
            "density": 10}]
    tri = _triangles()
    assert len(tri) == 64
    out = {}
    for name, tg in (("one", one), ("tri64", tri)):
        cfg = geom0_config("X", targets=tg, aperture_fraction=0.25, grid_cells=(SIDE / gr + 12, SIDE / az + 12),
                           products=("beta0_db",), seed=5, extra={"run": {"backend": backend()}})
        res, ch = run(cfg, tmp_path / name)
        md, arr = load_bundle(res.bundle)
        g = md["imaging"]["grid"]
        x = g["origin_m"][0] + np.arange(g["size"][0]) * g["spacing_m"][0]
        y = g["origin_m"][1] + np.arange(g["size"][1]) * g["spacing_m"][1]
        mask, _h = project_face(np.array([[-h, -h, 0.0], [h, -h, 0.0], [h, h, 0.0], [-h, h, 0.0]]), ch["ps"].pos_m,
                                x, y, 0.0, (gr, az))
        sel = np.zeros_like(mask)
        sel[::2, ::2] = True
        v = 10 ** (np.asarray(arr["beta0_db"], np.float64)[mask & sel] / 10)
        del arr
        out[name] = {"n_cells": int(v.size), "enl": float(v.mean() ** 2 / v.var()),
                     "beta0_mean_db": float(10 * np.log10(v.mean())), "n_scatterers": int(ch["sc"].n)}
    record("tilted_surface", "tessellation_independence", out)
    assert out["one"]["n_cells"] >= 10_000
    assert abs(out["one"]["enl"] - out["tri64"]["enl"]) <= 0.1, out
    assert abs(out["one"]["beta0_mean_db"] - out["tri64"]["beta0_mean_db"]) <= 0.2, out
