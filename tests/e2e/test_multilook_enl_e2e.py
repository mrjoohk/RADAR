"""REQ-015 e2e (UF-05-11, UF-08-14, UF-08-15, UF-08-17): four-look ENL and single-look intensity
autocovariance on one run."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1_support import backend, metrics, record, rect, run  # noqa: E402

from radarsim.constants import C0  # noqa: E402
from radarsim.scenarios import BAND_RADAR, geom0_config, resolution_units  # noqa: E402


@pytest.mark.slow
def test_four_look_enl_and_autocovariance(tmp_path):
    """Given a flat σ⁰ = −10 dB surface, density 10, noise off, uniform windows and four non-overlapping
    sub-apertures across the 3 dB beam, When the looks are normalised and averaged (≥ 10⁴ cells) and the full
    aperture single-look intensity autocovariance is measured at lags 0 .. 3 resolution units, Then ENL = 4.0 ± 0.4
    and every lag is within 0.05 of |R_h(Δ)|²."""
    f_c, _B, _fs, L_a, _H = BAND_RADAR["X"]
    beam = 0.886 * (C0 / f_c) / L_a
    w = beam / 4
    subs = [{"center_deg": math.degrees(-beam / 2 + (i + 0.5) * w), "width_deg": math.degrees(w)} for i in range(4)]
    _s, gr, az = resolution_units("X", 1.0)
    half_x, half_y = (104 * 4 * az) / 2, (106 * gr) / 2
    cfg = geom0_config("X", targets=[rect("s", -half_x, half_x, -half_y, half_y)], aperture_fraction=1.0,
                       grid_cells=(2 * half_y / gr + 10, 2 * half_x / az + 10), products=("slc", "slc_subaperture"),
                       extra={"run": {"backend": backend()}, "processing": {"subaperture": subs}})
    lags = [(0, 0)] + [(k / 2, 0) for k in range(1, 7)] + [(0, k / 2) for k in range(1, 7)]
    res, _ch = run(cfg, tmp_path / "run", {"metrics": ["speckle"], "subaperture_pairs": [],
                                           "multilook": [0, 1, 2, 3], "autocov_lags_res": lags})
    sp = metrics(res)["speckle"]
    record("aspect_decorrelation", "multilook_enl_autocovariance", sp)
    ml = sp["enl_multilook"]
    assert ml["n_looks"] == 4 and ml["n_cells"] >= 10_000, ml
    assert abs(ml["enl"] - 4.0) <= 0.4, ml
    ac = sp["autocovariance"]
    meas, pred = np.asarray(ac["measured"]), np.asarray(ac["predicted"])
    assert meas[0] == pytest.approx(1.0) and pred[0] == pytest.approx(1.0)
    assert np.max(np.abs(meas - pred)) <= 0.05, list(zip(ac["lags_res"], meas.round(3), pred.round(3)))
