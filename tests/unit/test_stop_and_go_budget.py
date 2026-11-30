"""UF-08-04 stop_and_go_budget_extremes (REQ-022 approximation budget)."""
import math

import pytest

from radarsim.errors import EvaluationError
from radarsim.evaluation.oracles import stop_and_go_budget_extremes

C = 299_792_458.0


def test_budget_zero_for_stationary_platform():
    b = stop_and_go_budget_extremes([{"band": "X", "alt_m": 5000.0, "speed_mps": 1e-3, "look_deg": 45.0,
                                      "prf_hz": 1.0}])["conditions"][0]
    assert b["residual_rad"] < 1e-9 and b["shift_px"] < 1e-6 and b["exceeds"] is False


def test_budget_matches_analytic_small_angle():
    # broadside: the linear phase term of tau_exact - 2R/c shifts the image by v·R/c along track
    for band, (alt, v, look) in {"X": (5000.0, 100.0, 45.0), "L": (3000.0, 250.0, 30.0)}.items():
        b = stop_and_go_budget_extremes([{"band": band, "alt_m": alt, "speed_mps": v, "look_deg": look,
                                          "L_a_m": 1.0}])["conditions"][0]
        R = alt / math.cos(math.radians(look))
        lam = C / {"X": 9.65e9, "L": 1.3e9}[band]
        az_px = lam / (2 * 0.886 * lam / 1.0) / 2
        assert b["shift_px"] * az_px == pytest.approx(v * R / C, rel=0.01)
        assert b["residual_rad"] < math.pi / 8 and b["exceeds"] is False


def test_budget_flags_extreme_condition():
    ex = [{"band": "X", "alt_m": 15000.0, "speed_mps": 300.0, "look_deg": 15.0, "L_a_m": 0.1},
          {"band": "X", "alt_m": 15000.0, "speed_mps": 300.0, "look_deg": 75.0},
          {"band": "C", "alt_m": 500.0, "speed_mps": 50.0, "look_deg": 15.0}]
    r = stop_and_go_budget_extremes(ex)["conditions"]
    assert r[0]["exceeds"] is True and r[0]["shift_px"] > 0.1
    assert r[1]["skipped"] == "slant range > 50 km"
    assert r[2]["exceeds"] is False and r[2]["enu_plane_height_offset_m"] > 0
    with pytest.raises(EvaluationError) as ei:
        stop_and_go_budget_extremes([{"band": "Ku", "alt_m": 1e3, "speed_mps": 100.0, "look_deg": 45.0}])
    assert ei.value.metric == "delay_budget"
