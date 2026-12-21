"""UF-04-05 two_way_delay (shared by IF-04 and IF-05)."""
import math

import numpy as np
import pytest

from radarsim.constants import C0
from radarsim.errors import RadarSimError, SignalError
from radarsim.signal.geometry import two_way_delay


def test_exact_delay_matches_closed_form_for_constant_velocity():
    # radar moves along x at v; scatterer at x0 = (0, -d, -h) relative to p_k at t_k.
    # receive position p_k + v·tau: closed form from |p_k + v tau - x| = c tau - R  (solve quadratic)
    p = np.array([[0.0, 0.0, 0.0]])
    v = np.array([[250.0, 0.0, 0.0]])
    x = np.array([[1000.0, -7000.0, -5000.0]])
    R = np.linalg.norm(p - x)
    w = (p - x)[0]
    vv = v[0]
    # (w + vv tau)^2 = (c tau - R)^2  ->  (vv·vv - c^2) tau^2 + 2 (w·vv + c R) tau + (w·w - R^2) = 0
    a = vv @ vv - C0 ** 2
    b = 2 * (w @ vv + C0 * R)
    c = w @ w - R ** 2
    tau_ref = (-b - math.sqrt(b * b - 4 * a * c)) / (2 * a)
    tau, rate = two_way_delay(p, v, x, "exact")
    assert tau[0, 0] == pytest.approx(tau_ref, abs=1e-16)
    assert tau[0, 0] != 2 * R / C0


def test_stop_and_go_equals_exact_when_stationary():
    p = np.array([[0.0, 5000.0, 5000.0], [1.0, 5000.0, 5000.0]])
    v = np.zeros((2, 3))
    x = np.random.default_rng(1).uniform(-50, 50, (7, 3))
    te, re = two_way_delay(p, v, x, "exact")
    ts, rs = two_way_delay(p, v, x, "stop_and_go")
    assert np.array_equal(te, ts) and np.all(re == 0) and np.all(rs == 0)
    with pytest.raises(RadarSimError) as ei:
        two_way_delay(p, v, x, "approximately")
    assert ei.value.code == "invalid_delay_model"


def test_tau_rate_sign_and_magnitude():
    p = np.array([[0.0, 5000.0, 5000.0]])
    v = np.array([[100.0, 0.0, 0.0]])
    x = np.array([[200.0, 0.0, 0.0], [-200.0, 0.0, 0.0], [0.0, 0.0, 0.0]])
    tau, rate = two_way_delay(p, v, x, "exact")
    R = np.linalg.norm(p - x, axis=1)
    expected = -2 * 100.0 * x[:, 0] / R / C0  # approaching target -> range decreasing -> negative rate
    assert rate[0, 0] < 0 < rate[0, 1]
    assert np.allclose(rate[0, :2], expected[:2], rtol=1e-5)
    assert abs(rate[0, 2]) < 1e-9 and np.all(np.abs(rate) < 1e-5)
    # numerical derivative of tau w.r.t. transmit time offset u
    du = 1e-4
    tp, _ = two_way_delay(p + v * du, v, x, "exact")
    tm, _ = two_way_delay(p - v * du, v, x, "exact")
    assert np.allclose(rate, (tp - tm) / (2 * du), rtol=1e-6, atol=1e-15)


def test_exact_delay_satisfies_receive_condition_and_rejects_superluminal():
    # closed form tau = 2(c r_tx + d_tx·v)/(c^2 - |v|^2) must satisfy c tau = r_tx + |d_tx + v tau|
    rng = np.random.default_rng(5)
    p = rng.uniform(-2e4, 2e4, (6, 3)) + [0.0, 0.0, 6000.0]
    v = rng.uniform(-300.0, 300.0, (6, 3))
    x = rng.uniform(-3e3, 3e3, (50, 3))
    tau, _ = two_way_delay(p, v, x, "exact")
    d_tx = p[:, None, :] - x[None, :, :]
    r_tx = np.linalg.norm(d_tx, axis=-1)
    r_rx = np.linalg.norm(d_tx + v[:, None, :] * tau[..., None], axis=-1)
    assert np.max(np.abs(C0 * tau - r_tx - r_rx)) < 1e-8  # metres; ~ulp of a 40 km path
    assert np.all(tau > 2 * r_tx / C0 * (1 - 1e-5))
    with pytest.raises(SignalError):
        two_way_delay(p[:1], np.array([[C0, 0.0, 0.0]]), x, "exact")


# ------------------------------------------------------------------ P2-2 (2026-12-21, UF-04-05)
def _atm_model(**terms):
    from radarsim.atmosphere import build_atmosphere_model
    from radarsim.types import EnuFrame
    return build_atmosphere_model(terms or {"refractivity": {}}, 9.65e9, EnuFrame(37.5, 127.0, 0.0), False)


def test_atmosphere_adds_excess_delay_and_keeps_rate():
    """With refractivity tau0 grows by (dL_tx + dL_rx)/c of the delay model's legs; tau_rate is the vacuum value."""
    from radarsim.atmosphere import pair_atmosphere
    pos = np.array([[0.0, 5000.0, 5000.0], [50.0, 5000.0, 5000.0]])
    vel = np.tile([100.0, 0.0, 0.0], (2, 1))
    x = np.array([[0.0, 0.0, 0.0], [5.0, -300.0, 20.0]])
    m = _atm_model()
    for model in ("exact", "stop_and_go"):
        t0, r0 = two_way_delay(pos, vel, x, model)
        t1, r1 = two_way_delay(pos, vel, x, model, m)
        legs = pair_atmosphere(pos, vel, x, t0, m, None, model)
        assert np.array_equal(r1, r0) and np.array_equal(t1, t0 + legs.delta_tau_s)
        assert np.all((t1 - t0) * C0 / 2 > 1.5) and np.all((t1 - t0) * C0 / 2 < 1.8)      # ~1.6 m one way


def test_atmosphere_none_bitwise_identical():
    pos = np.array([[0.0, 5000.0, 5000.0]])
    vel = np.array([[100.0, 0.0, 0.0]])
    x = np.array([[0.0, 0.0, 0.0]])
    for model in ("exact", "stop_and_go"):
        a = two_way_delay(pos, vel, x, model)
        b = two_way_delay(pos, vel, x, model, None)
        c = two_way_delay(pos, vel, x, model, _atm_model(gases={}))       # no refractivity -> vacuum delay
        assert all(np.array_equal(u, v) for u, v in zip(a, b)) and all(np.array_equal(u, v) for u, v in zip(a, c))
