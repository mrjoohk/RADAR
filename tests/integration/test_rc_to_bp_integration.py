"""IF-05 chain vs the interpolation-free reference BP (UF-05-08, REQ-006, REQ-020)."""
import math

import numpy as np

from radarsim.evaluation.oracles import reference_bp
from radarsim.scenarios import geom0_config, resolution_units
from radarsim.testing import err_db, preferred_backend, run_chain


def _axes(cfg):
    g = cfg["grid"]
    x = g["origin_m"][0] + np.arange(g["size"][0]) * g["spacing_m"][0]
    y = g["origin_m"][1] + np.arange(g["size"][1]) * g["spacing_m"][1]
    return x, y


def test_bp_vs_direct_reference_minus40db():
    for band in ("X", "L"):
        _, gr, az = resolution_units(band)
        rng = np.random.default_rng(6)
        tg = [{"id": "p0", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0}]
        tg += [{"id": f"d{i}", "kind": "point", "position_m": [float(rng.uniform(-3, 3) * az), float(rng.uniform(-3, 3) * gr),
                                                               0.0], "sigma_m2": float(rng.exponential(0.05))}
               for i in range(400)]
        cfg = geom0_config(band, targets=tg, grid_cells=(6.0, 6.0), grid_oversample=8.0)  # spacing = resolution/8
        ch = run_chain(cfg, "slc", backend=preferred_backend())
        x, y = _axes(cfg)
        e, s = ch["echo"], ch["slc"]
        ref = reference_bp(np.asarray(e.data), ch["ps"].pos_m, ch["ps"].vel_mps, ch["vc"], x, y, 0.0,
                           s.processing_delay_model, e.t0_s, ch["sc"].n)
        assert err_db(s.slc, ref) <= -40.0, band
        # point-target peak loss (scene with the point target alone)
        cfg1 = geom0_config(band, grid_cells=(6.0, 6.0), grid_oversample=8.0)
        c1 = run_chain(cfg1, "slc", backend=preferred_backend())
        r1 = reference_bp(np.asarray(c1["echo"].data), c1["ps"].pos_m, c1["ps"].vel_mps, c1["vc"], x, y, 0.0,
                          c1["slc"].processing_delay_model, c1["echo"].t0_s, 1)
        i = np.unravel_index(np.argmax(np.abs(r1)), r1.shape)
        loss = 20 * math.log10(abs(c1["slc"].slc[i]) / abs(r1[i]))
        assert abs(loss) <= 0.05, (band, loss)
    # SAR-B01 regression: a single point target with a range extent < 1 cell keeps the full PSF support
    from radarsim.evaluation import extract_point_chip, measure_psf_cuts, subpixel_peak, theoretical_psf
    cfg = geom0_config("X", grid_cells=(40.5, 40.5))
    ch = run_chain(cfg, "slc", backend=preferred_backend())
    x, y = _axes(cfg)
    sl, gr, az = resolution_units("X")
    chip, axes, raw, off = extract_point_chip(ch["slc"].slc, x, y, [0, 0, 0], (gr, az), 8)
    pr, pc, _, _ = subpixel_peak(chip)
    cuts = measure_psf_cuts(raw, (pr / 8, pc / 8), ((0.0, -1.0), (1.0, 0.0)), (x[1] - x[0], y[1] - y[0]),
                            (16 * gr, 16 * az))
    th = theoretical_psf(ch["vc"], {"kind": "uniform"}, {"kind": "uniform"}, math.radians(45))
    assert abs(cuts["range"]["irw_m"] / th["range"]["irw_m"] - 1) <= 0.02
