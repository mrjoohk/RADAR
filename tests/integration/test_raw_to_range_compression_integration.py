"""IF-04 -> IF-05 compression: REQ-003 acceptances on the chain path (UF-04-12)."""
import json
from pathlib import Path

import numpy as np

from radarsim.scenarios import geom0_config
from radarsim.signal.conformance import req003_acceptances
from radarsim.testing import err_db, run_chain

REPORTS = Path(__file__).resolve().parents[2] / "reports" / "raw_echo"


def test_point_target_raw_compresses_to_predicted_peak():
    acc = req003_acceptances("impulse_fft", {}, "X")  # default method, broadside pulse at t = 0
    assert acc["timing_err_samples"] <= 0.01
    assert acc["phase_err_rad"] <= 0.01
    assert abs(acc["power_err_db"]) <= 0.1 and acc["peak_gain_convention"] == "matched_filter_fft_rx"
    assert abs(acc["r_2r_ratio_db"] + 12.04) <= 0.05
    assert abs(acc["half_beam_two_way_db"] + 6.0) <= 0.1
    # gate -60 dB vs none on the same scene: raw error <= -45 dB, recorded in reports/raw_echo/
    rng = np.random.default_rng(1)
    # scatterers spread +-2.5 km along track: most sit in far azimuth sidelobes (two-way < -60 dB)
    tg = [{"id": f"s{i}", "kind": "point", "position_m": [float(rng.uniform(-2500, 2500)), float(rng.uniform(-6, 6)),
                                                          0.0], "sigma_m2": 1.0} for i in range(200)]
    base = geom0_config("X", targets=tg, grid_cells=(30, 30), extra={"platform": {"n_pulses": 64}})
    gated = geom0_config("X", targets=tg, grid_cells=(30, 30),
                         extra={"platform": {"n_pulses": 64}, "synthesis": {"gate_db": -60.0}})
    a = run_chain(base, "echo")["echo"]
    b = run_chain(gated, "echo")["echo"]
    e = err_db(b.data, a.data)
    assert e <= -45.0 and b.synthesis.n_gated_pairs > 0 and b.synthesis.gate_db == -60.0
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "gate_minus60db.json").write_text(json.dumps({"raw_error_db": e, "n_gated_pairs": b.synthesis.n_gated_pairs,
                                                             "req003": acc}, indent=1), encoding="utf-8")
