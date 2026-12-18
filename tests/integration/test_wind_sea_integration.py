"""REQ-046 / UF-03-24, UF-03-14, UF-03-17, UF-08-41, UF-08-12: wind-sea sigma0 follows the Elfouhaily first-order Bragg
prediction through scene -> raw -> SLC -> sigma0."""
import copy
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p12_support import metrics, run_channels  # noqa: E402
from p15_support import WATER0, backend, look_config, record  # noqa: E402


def _water(u10: float, phi_w_deg: float) -> dict:
    """WATER0 with the wind direction that gives phi_w at the GEOM0 boresight (the radar is north, +y, of the sea)."""
    w = copy.deepcopy(WATER0)
    w["scattering"]["u10_m_s"] = u10
    w["scattering"]["wind_dir_deg"] = float(phi_w_deg % 360.0)   # 0: the wind blows from the radar side (upwind look)
    return w


@pytest.mark.slow
def test_water0_sigma0_follows_bragg_prediction(tmp_path):
    """Given WATER0, U10 in {5, 10} m/s, phi_w in {0, 90} deg, look in {30, 45} deg, HH and VV, When imaged, Then each
    channel mean sigma0 is within 0.5 dB of the prediction, upwind/crosswind within 0.3 dB of the predicted ratio and
    the 10 m/s sigma0 exceeds the 5 m/s sigma0 in every combination."""
    res = {}
    for look in (30.0, 45.0):
        for u in (5.0, 10.0):
            for phi in (0.0, 90.0):
                cfg = look_config(look, [_water(u, phi)], 100.0, backend=backend())
                runs = run_channels(cfg, ("HH", "VV"), tmp_path / f"l{int(look)}u{int(u)}p{int(phi)}",
                                    {"metrics": ["water"]})
                res[f"{look:g}/{u:g}/{phi:g}"] = {c: metrics(r)["water"][0] for c, (r, _) in runs.items()}
    record("water", "water0_sigma0", res)
    for key, by in res.items():
        for c, m in by.items():
            assert m["n_cells"] >= 10_000, (key, c, m)
            assert abs(m["sigma0_mean_db"] - m["predicted_sigma0_db"]) <= 0.5, (key, c, m)
    for look in (30.0, 45.0):
        for u in (5.0, 10.0):
            for c in ("HH", "VV"):
                up, cr = res[f"{look:g}/{u:g}/0"][c], res[f"{look:g}/{u:g}/90"][c]
                meas = up["sigma0_mean_db"] - cr["sigma0_mean_db"]
                pred = up["predicted_sigma0_db"] - cr["predicted_sigma0_db"]
                assert abs(meas - pred) <= 0.3, (look, u, c, meas, pred)
                assert np.isclose(up["phi_w_deg"], 0.0, atol=3.0) and np.isclose(cr["phi_w_deg"], 90.0, atol=3.0)
        for phi in (0.0, 90.0):
            for c in ("HH", "VV"):
                assert (res[f"{look:g}/10/{phi:g}"][c]["sigma0_mean_db"]
                        > res[f"{look:g}/5/{phi:g}"][c]["sigma0_mean_db"]), (look, phi, c)
