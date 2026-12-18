"""REQ-044 / UF-03-25, UF-03-26, UF-03-04, UF-03-05, UF-04-07, UF-04-17, UF-08-39, UF-08-12: the canopy sigma0 and the
ground attenuation follow the layer prediction through scene -> raw -> SLC -> sigma0."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p12_support import metrics, run_channels  # noqa: E402
from p15_support import backend, forest0, look_config, record  # noqa: E402


@pytest.mark.slow
def test_forest0_channel_sigma0_matches_layer_prediction(tmp_path):
    """Given FOREST0, look 30/45/60 deg, HH/VV/HV, When imaged, Then each channel mean sigma0 over >= 1e4 independent
    cells is within 0.5 dB of the layer prediction and changes with look in the predicted direction."""
    res = {}
    for look in (30.0, 45.0, 60.0):
        cfg = look_config(look, [forest0()], 50.0, backend=backend())
        runs = run_channels(cfg, ("HH", "VV", "HV"), tmp_path / f"look{int(look)}", {"metrics": ["volume"]})
        res[look] = {c: metrics(r)["volume"][0] for c, (r, _) in runs.items()}
    record("sigma0", "forest0_sigma0_vs_look", res)
    for look, by in res.items():
        for c, m in by.items():
            assert m["n_cells"] >= 10_000, (look, c, m)
            assert abs(m["sigma0_mean_db"] - m["predicted_sigma0_db"]) <= 0.5, (look, c, m)
    for c in ("HH", "VV", "HV"):
        meas = [res[a][c]["sigma0_mean_db"] for a in (30.0, 45.0, 60.0)]
        pred = [res[a][c]["predicted_sigma0_db"] for a in (30.0, 45.0, 60.0)]
        assert np.all(np.sign(np.diff(meas)) == np.sign(np.diff(pred))), (c, meas, pred)


@pytest.mark.slow
def test_forest0b_ground_attenuation(tmp_path):
    """Given FOREST0 and FOREST0B (same volume rows), look 45 deg, VV, When the linear mean sigma0 difference is divided
    by the linear ground difference (1 - 1e-4), Then the tau^2 estimate is within 0.5 dB of the prediction."""
    from radarsim.testing import run_chain
    out, rows = {}, {}
    for name, g in (("forest0", -40.0), ("forest0b", 0.0)):
        cfg = look_config(45.0, [forest0(g)], 50.0, backend=backend())
        runs = run_channels(cfg, ("VV",), tmp_path / name, {"metrics": ["volume"]})
        r, ch = runs["VV"]
        out[name] = metrics(r)["volume"][0]
        sc = ch["sc"]
        rows[name] = (np.asarray(sc.pos_m[sc.volume_rows]), np.asarray(sc.dipole_u[sc.volume_rows]))
    assert np.array_equal(rows["forest0"][0], rows["forest0b"][0]) and np.array_equal(rows["forest0"][1],
                                                                                      rows["forest0b"][1])
    lin = {k: 10 ** (v["sigma0_mean_db"] / 10) for k, v in out.items()}
    tau2 = (lin["forest0b"] - lin["forest0"]) / (1.0 - 1e-4)
    pred = out["forest0"]["tau2_mean_db"]
    rec = {"tau2_estimate_db": 10 * math.log10(tau2), "tau2_predicted_db": pred, "runs": out}
    record("sigma0", "forest0b_ground_attenuation", rec)
    assert abs(10 * math.log10(tau2) - pred) <= 0.5, rec
