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


# ------------------------------------------------------------------ P2-2 (2026-12-21, UF-08-04, UF-08-53, UF-08-54)
import numpy as np  # noqa: E402

from radarsim.evaluation import atmosphere_ref as R  # noqa: E402

FRAME = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
REF = {"surface_n": 315.0, "scale_height_m": 7350.0}


def _line(n=601, prf=300.0, v=100.0, y=5000.0, z=5000.0):
    t = (np.arange(n) - (n - 1) / 2) / prf
    return t, np.column_stack([v * t, np.full(n, y), np.full(n, z)]), np.tile([v, 0.0, 0.0], (n, 1))


def test_extreme_budget_range_shift_uses_ground_projection():
    """F-284 (P22-D9): the oracle's range shift is the slant shift / sin(look) over the ground pixel."""
    import radarsim.evaluation.oracles as O
    rec = stop_and_go_budget_extremes([{"band": "X", "alt_m": 5000.0, "speed_mps": 300.0, "look_deg": 45.0}])
    c = rec["conditions"][0]
    assert "shift_px" in c and c["shift_px"] > 0
    src = __import__("inspect").getsource(O.stop_and_go_budget_extremes)
    assert "/ math.sin(look)" in src.split("dr_m =")[1].split("\n")[0]


def test_trajectory_budget_zero_for_constant_velocity_samples():
    t, p, v = _line()
    rows = R.trajectory_budget((t, p, v), (t[100:500], p[100:500], v[100:500]), np.zeros((1, 3)), 9.65e9,
                               (0.18, 0.18), 0.00687)
    assert rows[0]["max_phase_diff_rad"] <= 1e-9 and rows[0]["shift_px"] <= 1e-9


def test_trajectory_budget_matches_analytic_for_turn():
    """REQ-060 acceptance 2 on a circular turn: the phase difference maximum is within +-20 % of 2 pi/lambda
    |u . 1/2 a tau^2| (a = centripetal acceleration)."""
    V, Rt = 100.0, 1767.0                      # bank 30 deg: R = V^2 / (g tan 30)
    t = np.arange(-20.0, 20.0, 0.01)
    w = V / Rt
    p = np.column_stack([Rt * np.sin(w * t), Rt * (1 - np.cos(w * t)) + 5000.0, np.full(t.size, 5000.0)])
    v = np.column_stack([V * np.cos(w * t), V * np.sin(w * t), np.zeros(t.size)])
    tk = np.arange(-1.0, 1.0, 1 / 300.0)
    i = np.searchsorted(t, tk)
    pk = np.column_stack([Rt * np.sin(w * tk), Rt * (1 - np.cos(w * tk)) + 5000.0, np.full(tk.size, 5000.0)])
    vk = np.column_stack([V * np.cos(w * tk), V * np.sin(w * tk), np.zeros(tk.size)])
    x = np.array([[0.0, 0.0, 0.0]])
    r = R.trajectory_budget((t, p, v), (tk, pk, vk), x, 9.65e9, (0.18, 0.18), 0.0275)[0]
    assert r["max_phase_diff_rad"] == pytest.approx(r["analytic_rad"], rel=0.2)
    assert r["residual_rad"] <= math.pi / 8 and r["shift_px"] <= 0.1
    del i


def test_trajectory_budget_range_shift_uses_ground_projection():
    """A constant along-range offset of the generated receive positions shows up as slant / sin(theta_i) on the
    ground: the shift in pixels is larger than the slant shift over the same spacing."""
    t, p, v = _line()
    q = p + np.array([0.0, 0.0, -0.001])                    # receive positions 1 mm lower than the straight line
    rows = R.trajectory_budget((t, q, v), (t[100:500], p[100:500], v[100:500]), np.zeros((1, 3)), 9.65e9,
                               (1.0, 1.0), 0.00687)
    slant_mm = 0.5 * 0.001 * math.cos(math.radians(45.0)) * 1e3
    assert rows[0]["shift_px"] * 1e3 == pytest.approx(slant_mm / math.sin(math.radians(45.0)), rel=0.05)


def test_ray_bending_matches_audit_estimate():
    """P2-A12 audit check: altitude 500 m, slant range 50 km -> straight vs bent optical path about 9 mm, below 0.1
    slant pixel."""
    d = math.sqrt(50_000.0 ** 2 - 500.0 ** 2)
    r = R.ray_bending(np.array([[0.0, -d, 500.0]]), np.zeros((1, 3)), FRAME, REF, 0.177)[0]
    assert 0.007 < r["bending_m"] < 0.011 and r["bending_slant_px"] <= 0.1


def test_ray_bending_zero_without_refractivity():
    r = R.ray_bending(np.array([[0.0, -20_000.0, 8000.0]]), np.zeros((1, 3)), FRAME,
                      {"surface_n": 0.0, "scale_height_m": 7350.0}, 0.177)[0]
    assert abs(r["bending_m"]) < 1e-6                # quadrature noise over a 21 km leg (~1e-11 relative)
    # ENU z is measured from the tangent plane: z = -1000 m at 80 km is about 500 m below the sphere
    low = R.ray_bending(np.array([[0.0, -80_000.0, -1000.0]]), np.zeros((1, 3)), FRAME, REF, 0.177)[0]
    assert low["skipped"] == "below horizon"


def test_closed_form_vs_ellipsoid_line_matches_sag_estimate():
    """ATM0F leg: the linear closed form on the endpoint heights is about 24 mm shorter than the line over the
    ellipsoid; the chain's form with the first-order sag term (Q-67) is within 0.5 mm of it."""
    r = R.ray_bending(np.array([[0.0, 44_800.0, 12_000.0]]), np.zeros((1, 3)), FRAME, REF, 0.129)[0]
    assert 0.020 < r["linear_closed_form_vs_ellipsoid_m"] < 0.029
    assert abs(r["closed_form_vs_ellipsoid_m"]) <= 5e-4
