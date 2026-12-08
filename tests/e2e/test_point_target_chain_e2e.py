"""REQ-003 / REQ-006 / REQ-022 E2E: point-target timing, phase, power, PSF support and 9-point geolocation."""
import json
import math
from pathlib import Path

import numpy as np
import pytest

from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config, resolution_units
from radarsim.signal.conformance import req003_acceptances
from radarsim.testing import local_peak, preferred_backend

REPORTS = Path(__file__).resolve().parents[2] / "reports" / "geometry"


@pytest.mark.slow
def test_point_target_timing_phase_power_and_geolocation(tmp_path):
    report = {}
    for band in "LCX":
        acc = req003_acceptances("impulse_fft", {}, band)
        assert acc["timing_err_samples"] <= 0.01 and acc["phase_err_rad"] <= 0.01, (band, acc)
        assert abs(acc["power_err_db"]) <= 0.1, (band, acc)
        # REQ-006: a single target (range extent < 1 cell) keeps the full PSF: range IRW within 2 %
        cfg = geom0_config(band, grid_cells=(40.5, 40.5))
        res = run_scenario(cfg, output_dir=tmp_path / f"{band}_single",
                           options={"evaluate": True, "eval_spec": {"metrics": ["psf"]},
                                    "backend": preferred_backend()})
        t = json.loads(res.metrics_path.read_text(encoding="utf-8"))["targets"]["p0"]
        assert abs(t["psf"]["range"]["irw_m"] / t["theory"]["range"]["irw_m"] - 1) <= 0.02, band
        # REQ-022: 9 targets including the scene corners, located within 0.1 px in range and azimuth
        _, gr, az = resolution_units(band)
        pts = [(i * 12 * az, j * 12 * gr) for i in (-1, 0, 1) for j in (-1, 0, 1)]
        tg = [{"id": f"t{k}", "kind": "point", "position_m": [x, y, 0.0], "sigma_m2": 1.0} for k, (x, y) in enumerate(pts)]
        cfg9 = geom0_config(band, targets=tg, grid_cells=(36.5, 36.5), range_window="hamming", az_window="hamming")
        res9 = run_scenario(cfg9, output_dir=tmp_path / f"{band}_nine", options={"backend": preferred_backend()})
        md = json.loads(res9.bundle.metadata_path.read_text(encoding="utf-8"))
        g = md["imaging"]["grid"]
        x = g["origin_m"][0] + np.arange(g["size"][0]) * g["spacing_m"][0]
        y = g["origin_m"][1] + np.arange(g["size"][1]) * g["spacing_m"][1]
        slc = np.load(tmp_path / f"{band}_nine" / "slc.npy")
        worst = 0.0
        for (px, py) in pts:
            xp, yp, _ = local_peak(slc, x, y, (px, py), (3 * az, 3 * gr))
            ex = (xp - px) / g["spacing_m"][0]  # azimuth (x) offset in pixels
            ey = (yp - py) / g["spacing_m"][1]  # range (y) offset in pixels
            worst = max(worst, abs(ex), abs(ey))
            assert abs(ex) <= 0.1 and abs(ey) <= 0.1, (band, px, py, ex, ey)
        report[band] = {"req003": acc, "worst_offset_px": worst, "delay_model": md["imaging"]["processing_delay_model"]}
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "point_target_chain.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
