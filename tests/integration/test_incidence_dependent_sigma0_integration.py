"""REQ-027 / UF-03-12 .. 03-17, UF-03-05/07/08, UF-04-07/14, UF-08-25/26, UF-08-12, UF-08-30: channel sigma0 of
SPM and Oh surfaces follows the incidence-dependent prediction through scene -> raw -> SLC -> sigma0."""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p12_support import OH, SPM, backend, face, metrics, pol_metrics, record, run_channels  # noqa: E402

from radarsim.scenarios import geom0_config, resolution_units  # noqa: E402

FRAC = 1.0


def look_config(look_deg: float, targets: list, half: float) -> dict:
    """GEOM0 altitude and speed at another look angle: the boresight still hits the ENU origin."""
    _sl, _gr, az = resolution_units("X", FRAC)
    gr = 299_792_458.0 / (2 * 600e6) / math.sin(math.radians(look_deg))
    y = 5000.0 * math.tan(math.radians(look_deg))
    dx, dy = az / 2, gr / 2                       # grid at half the resolution units of this look angle
    nx, ny = int(2 * half / dx) + 32, int(2 * half / dy) + 32
    grid = {"origin_m": [-(nx - 1) * dx / 2, -(ny - 1) * dy / 2], "spacing_m": [dx, dy], "size": [nx, ny], "z_m": 0.0}
    return geom0_config("X", targets=targets, aperture_fraction=FRAC, products=("slc", "beta0_db", "sigma0_db"),
                        extra={"run": {"backend": backend()}, "platform": {"position_m": [0.0, y, 5000.0]},
                               "radar": {"look_angle_deg": look_deg}, "grid": grid})


def _sweep(tmp, scattering, channels, half, min_cells):
    out = {}
    for look in (30.0, 45.0, 60.0):
        cfg = look_config(look, [face("f", -half, half, -half, half, scattering=scattering)], half)
        runs = run_channels(cfg, channels, tmp / f"look{int(look)}", {"metrics": ["distributed"]})
        pm = pol_metrics(runs, {"regions": ["f"], "metrics": ["channel_ratio"]}, tmp / f"pol{int(look)}")
        reg = pm["regions"]["f"]
        assert reg["n_cells"] >= min_cells, (look, reg["n_cells"], pm["skipped"])
        dist = {c: metrics(r)["targets"]["f"]["distributed"] for c, (r, _) in runs.items()}
        out[look] = {"region": reg, "distributed": {c: {k: v for k, v in d.items() if k != "prediction_model"}
                                                    for c, d in dist.items()}}
    return out


@pytest.mark.slow
def test_spm_sigma0_follows_incidence_prediction(tmp_path):
    """Given SOIL0 flat SPM (s 1 mm, l 10 mm, gaussian, ks ~0.20), density 10, noise off, look 30/45/60 deg,
    When HH and VV are imaged, Then the channel sigma0 mean over >= 2000 independent cells is within 0.5 dB of the
    prediction from the per-cell local incidence, HH/VV within 0.3 dB, and sigma0 falls with look as predicted."""
    res = _sweep(tmp_path, SPM, ("HH", "VV"), 26.0, 2000)
    record("surface_models", "spm_sigma0_vs_look", res)
    for look, r in res.items():
        reg = r["region"]
        for c in ("HH", "VV"):
            assert abs(reg["sigma0_db"][c] - reg["predicted_sigma0_db"][c]) <= 0.5, (look, c, reg)
            d = r["distributed"][c]
            assert abs(d["mean_db"] - d["predicted_sigma0_db"]) <= 0.5, (look, c, d)
        assert abs(reg["ratio_db"]["HH/VV"] - reg["predicted_ratio_db"]["HH/VV"]) <= 0.3, (look, reg)
    for c in ("HH", "VV"):
        meas = [res[a]["region"]["sigma0_db"][c] for a in (30.0, 45.0, 60.0)]
        pred = [res[a]["region"]["predicted_sigma0_db"][c] for a in (30.0, 45.0, 60.0)]
        assert pred[0] > pred[1] > pred[2] and meas[0] > meas[1] > meas[2], (c, meas, pred)


@pytest.mark.slow
def test_oh_sigma0_and_ratios_follow_prediction(tmp_path):
    """Given SOIL0 flat Oh (s 5 mm, ks ~1.0), look 30/45/60 deg, noise off, When HH, HV and VV are imaged, Then
    each channel sigma0 is within 0.5 dB of the prediction over >= 10^4 cells, HH/VV and HV/VV within 0.3 dB, and
    sigma0 falls with look as predicted."""
    res = _sweep(tmp_path, OH, ("HH", "HV", "VV"), 35.0, 10_000)
    record("surface_models", "oh_sigma0_vs_look", res)
    for look, r in res.items():
        reg = r["region"]
        for c in ("HH", "HV", "VV"):
            assert abs(reg["sigma0_db"][c] - reg["predicted_sigma0_db"][c]) <= 0.5, (look, c, reg)
        for q in ("HH/VV", "HV/VV"):
            assert abs(reg["ratio_db"][q] - reg["predicted_ratio_db"][q]) <= 0.3, (look, q, reg)
    for c in ("HH", "HV", "VV"):
        meas = [res[a]["region"]["sigma0_db"][c] for a in (30.0, 45.0, 60.0)]
        pred = [res[a]["region"]["predicted_sigma0_db"][c] for a in (30.0, 45.0, 60.0)]
        assert pred[0] > pred[1] > pred[2] and meas[0] > meas[1] > meas[2], (c, meas, pred)
