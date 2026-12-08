"""IF-04 noise -> IF-06 sigma0: noise-only NESZ vs the independent prediction (UF-06-05, REQ-004/021)."""
import math

import numpy as np

from radarsim.evaluation.metrics import measure_nesz
from radarsim.evaluation.oracles import predict_nesz
from radarsim.scenarios import geom0_config
from radarsim.testing import preferred_backend, run_chain


def test_noise_only_scene_nesz_matches_prediction():
    cfg = geom0_config("C", targets=[], noise=True, pt_w=200.0, grid_cells=(50.5, 50.5))
    ch = run_chain(cfg, "cal", backend=preferred_backend())
    sig = 10 ** (np.asarray(ch["cal"].sigma0_db, np.float64) / 10)
    assert sig.size >= 10_000
    meas, reason = measure_nesz(sig, np.ones(sig.shape, bool), True)
    g = ch["slc"].grid
    pred, _ = predict_nesz(ch["vc"], g.x_m, g.y_m, 0.0, ch["ps"].pos_m, ch["ps"].vel_mps)
    pred_mean = 10 * math.log10(np.mean(10 ** (pred / 10)))
    assert reason is None and abs(meas - pred_mean) <= 0.5, (meas, pred_mean)
    assert ch["echo"].noise_enabled and ch["echo"].noise_power_w > 0
