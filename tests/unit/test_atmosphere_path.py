"""P2-2 excess path and pair assembly (UF-04-22, UF-04-23, UF-04-25) and REQ-057 acceptance 1 - 2."""
import math

import numpy as np
import pytest

from radarsim import atmosphere as at
from radarsim.constants import C0
from radarsim.curvature import move_points
from radarsim.errors import SignalError
from radarsim.evaluation import atmosphere_ref as R
from radarsim.evaluation.platform_ref import height_above
from radarsim.types import EnuFrame

FRAME = EnuFrame(37.5, 127.0, 0.0)
FRAME_D = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
REF = {"surface_n": 315.0, "scale_height_m": 7350.0}


def _pairs(n, seed):
    rng = np.random.default_rng(seed)
    r = rng.uniform(0.0, 50_000.0, n)
    az = rng.uniform(0.0, 2 * math.pi, n)
    sc = np.column_stack([rng.uniform(-500, 500, n), rng.uniform(-500, 500, n), rng.uniform(-100.0, 3000.0, n)])
    an = np.column_stack([sc[:, 0] + r * np.cos(az), sc[:, 1] + r * np.sin(az), rng.uniform(500.0, 15_000.0, n)])
    return an, sc


# ------------------------------------------------------------------ UF-04-22
def test_point_heights_flat_and_geodetic():
    """h0 + z with up (0, 0, 1) flat; with curvature the ellipsoid height (IF-08 geodesy within 1e-6 m) and the unit
    ellipsoid normal."""
    pts = np.array([[0.0, 0.0, 0.0], [20_000.0, -30_000.0, 1500.0], [-45_000.0, 5000.0, -200.0]])
    m = at.build_atmosphere_model({"refractivity": {}}, 9.65e9, EnuFrame(37.5, 127.0, 12.0), False)
    h, up = at.point_heights(pts, m)
    assert np.array_equal(h, 12.0 + pts[:, 2]) and np.array_equal(up, np.tile([0.0, 0.0, 1.0], (3, 1)))
    mc = at.build_atmosphere_model({"refractivity": {}}, 9.65e9, FRAME, True)
    h, up = at.point_heights(pts, mc)
    assert np.max(np.abs(h - height_above(pts, FRAME_D))) <= 1e-6
    assert np.allclose(np.linalg.norm(up, axis=1), 1.0, atol=1e-14)
    # the normal points along the height gradient
    eps = 0.5
    for i, p in enumerate(pts):
        g = np.array([(height_above(p[None] + eps * e, FRAME_D) - height_above(p[None] - eps * e, FRAME_D))[0]
                      / (2 * eps) for e in np.eye(3)])
        assert np.arccos(np.clip(g @ up[i] / np.linalg.norm(g), -1, 1)) <= 1e-7


def test_point_heights_rejects_bad_shapes_and_values():
    m = at.build_atmosphere_model({"refractivity": {}}, 9.65e9, FRAME, False)
    with pytest.raises(SignalError, match="\\[n, 3\\]"):
        at.point_heights(np.zeros((3, 2)), m)
    with pytest.raises(SignalError, match="non-finite"):
        at.point_heights(np.array([[0.0, np.inf, 0.0]]), m)
    h, up = at.point_heights(np.zeros((0, 3)), m)
    assert h.shape == (0,) and up.shape == (0, 3)


# ------------------------------------------------------------------ UF-04-23
@pytest.mark.parametrize("ref", [REF, {"surface_n": 400.0, "scale_height_m": 6000.0}])
def test_excess_path_matches_numerical_integration_flat(ref):
    """REQ-057 acceptance 1: 10^4 pairs, flat heights h0 + z: the closed form is within max(0.1 mm, 1e-5 dL) of the
    IF-08 numerical integral along the line."""
    an, sc = _pairs(10_000, 3)
    Rl = np.linalg.norm(an - sc, axis=1)
    got = at.leg_excess_path(an[:, 2], sc[:, 2], Rl, ref)
    num = R.leg_integral(an, sc, FRAME_D, "flat", ref)["dL_m"]
    assert np.all(np.abs(got - num) <= np.maximum(1e-4, 1e-5 * num)), np.max(np.abs(got - num))


@pytest.mark.parametrize("ref", [REF, {"surface_n": 400.0, "scale_height_m": 6000.0}])
def test_excess_path_curvature_within_tolerance(ref):
    """REQ-057 acceptance 2: same pairs with earth_curvature (endpoints at their ellipsoid heights): the closed form
    on the endpoint heights is within max(1 mm, 5e-3 dL) of the integral along the true straight line over the
    ellipsoid (IF-08 geodesy)."""
    an, sc = _pairs(10_000, 4)
    sc = move_points(sc, FRAME)
    m = at.build_atmosphere_model({"refractivity": ref}, 9.65e9, FRAME, True)
    ha, _ = at.point_heights(an, m)
    hx, _ = at.point_heights(sc, m)
    Rl = np.linalg.norm(an - sc, axis=1)
    got = at.leg_excess_path(ha, hx, Rl, m.refractivity, earth_radius=at.earth_radius_m(FRAME))   # chain on curved scenes
    num = R.leg_integral(an, sc, FRAME_D, "geodetic", ref)["dL_m"]
    assert np.all(np.abs(got - num) <= np.maximum(1e-3, 5e-3 * num)), np.max(np.abs(got - num) / num)


def test_excess_path_equal_heights_and_negative_heights():
    ns, H = REF["surface_n"], REF["scale_height_m"]
    # horizontal leg: the point limit, continuous across the 1 mm threshold
    a = at.leg_excess_path(np.array([1000.0]), np.array([1000.0]), np.array([5000.0]), REF)[0]
    assert a == pytest.approx(1e-6 * ns * math.exp(-1000.0 / H) * 5000.0, rel=1e-14)
    b = at.leg_excess_path(np.array([1000.0 + 1.0001e-3]), np.array([1000.0]), np.array([5000.0]), REF)[0]
    c = at.leg_excess_path(np.array([1000.0 + 0.9999e-3]), np.array([1000.0]), np.array([5000.0]), REF)[0]
    assert abs(b / c - 1) <= 1e-9
    # both ends below h = 0: N = N_s along the leg
    d = at.leg_excess_path(np.array([-10.0]), np.array([-80.0]), np.array([300.0]), REF)[0]
    assert d == pytest.approx(1e-6 * ns * 300.0, rel=1e-14)
    # crossing h = 0: the negative part at N_s plus the exponential part
    e = at.leg_excess_path(np.array([2000.0]), np.array([-100.0]), np.array([4200.0]), REF)[0]
    want = 1e-6 * 4200.0 / 2100.0 * (ns * 100.0 + ns * H * (1 - math.exp(-2000.0 / H)))
    assert e == pytest.approx(want, rel=1e-13)


def test_excess_path_zero_refractivity():
    z = at.leg_excess_path(np.array([5000.0, 1.0]), np.array([0.0, 0.0]), np.array([7000.0, 3.0]),
                           {"surface_n": 0.0, "scale_height_m": 7350.0})
    assert np.all(z == 0.0)
    with pytest.raises(SignalError, match="non-finite"):
        at.leg_excess_path(np.array([np.nan]), np.array([0.0]), np.array([1.0]), REF)


# ------------------------------------------------------------------ UF-04-25
def _scene():
    pos = np.array([[0.0, 5000.0, 5000.0], [30.0, 5000.0, 5000.0]])
    vel = np.tile([100.0, 0.0, 0.0], (2, 1))
    x = np.array([[0.0, 0.0, 0.0], [10.0, -400.0, 0.0], [-20.0, 400.0, 0.0]])
    from radarsim.signal.geometry import two_way_delay
    tau, _ = two_way_delay(pos, vel, x, "exact")
    return pos, vel, x, tau


def test_pair_atmosphere_shapes_and_identity_terms():
    """Guard rails: shapes [k, n_c]; refractivity only -> amp 1; gases only -> delta tau 0; empty input."""
    pos, vel, x, tau = _scene()
    m = at.build_atmosphere_model({"refractivity": {}}, 9.65e9, FRAME, False)
    L = at.pair_atmosphere(pos, vel, x, tau, m, None)
    assert L.delta_tau_s.shape == (2, 3) and np.all(L.amp_factor == 1.0) and np.all(L.delta_tau_s > 0)
    m = at.build_atmosphere_model({"gases": {}}, 9.65e9, FRAME, False)
    L = at.pair_atmosphere(pos, vel, x, tau, m, None)
    assert np.all(L.delta_tau_s == 0.0) and np.all((L.amp_factor > 0) & (L.amp_factor < 1))
    E = at.pair_atmosphere(pos[:0], vel[:0], x, tau[:0], m, None)
    assert E.delta_tau_s.shape == (0, 3)
    mr = at.build_atmosphere_model({"rain": {"rate_mm_h": 10.0, "height_m": 3000.0}}, 9.65e9, FRAME, False)
    with pytest.raises(SignalError, match="channel"):
        at.pair_atmosphere(pos, vel, x, tau, mr, None)
    # delay of the two legs ~ (dL_tx + dL_rx)/c with the closed form
    m = at.build_atmosphere_model({"refractivity": {}}, 9.65e9, FRAME, False)
    L = at.pair_atmosphere(pos, vel, x, tau, m, None, diagnostics=True)
    Rtx = np.linalg.norm(pos[:, None] - x[None], axis=-1)
    assert np.allclose(L.excess_path_m[0], at.leg_excess_path(pos[:, None, 2], x[None, :, 2], Rtx, REF), rtol=1e-14)
    assert np.allclose(L.delta_tau_s, L.excess_path_m.sum(axis=0) / C0, rtol=1e-15)


def test_pair_atmosphere_cross_channel_uses_h_and_v_legs():
    """HV: V transmits (q), H receives (p); HH and VV use one polarization on both legs (P22-D6)."""
    pos, vel, x, tau = _scene()
    m = at.build_atmosphere_model({"gases": {}, "rain": {"rate_mm_h": 10.0, "height_m": 3000.0}}, 9.65e9, FRAME,
                                  False)
    hh = at.pair_atmosphere(pos, vel, x, tau, m, "HH", diagnostics=True)
    vv = at.pair_atmosphere(pos, vel, x, tau, m, "VV", diagnostics=True)
    hv = at.pair_atmosphere(pos, vel, x, tau, m, "HV", diagnostics=True)
    vh = at.pair_atmosphere(pos, vel, x, tau, m, "VH", diagnostics=True)
    assert np.array_equal(hv.attenuation_db[0], vv.attenuation_db[0]) and np.array_equal(hv.attenuation_db[1],
                                                                                          hh.attenuation_db[1])
    assert np.array_equal(vh.attenuation_db[0], hh.attenuation_db[0]) and np.array_equal(vh.attenuation_db[1],
                                                                                          vv.attenuation_db[1])
    assert np.all(hh.attenuation_db.sum(axis=0) > vv.attenuation_db.sum(axis=0))
    assert np.allclose(hv.amp_factor, vh.amp_factor, rtol=1e-9)


def test_pair_atmosphere_stop_and_go_legs_equal():
    pos, vel, x, _tau = _scene()
    from radarsim.signal.geometry import two_way_delay
    tau_s, _ = two_way_delay(pos, vel, x, "stop_and_go")
    m = at.build_atmosphere_model({"refractivity": {}, "gases": {}}, 9.65e9, FRAME, False)
    L = at.pair_atmosphere(pos, vel, x, tau_s, m, None, "stop_and_go", diagnostics=True)
    assert np.array_equal(L.excess_path_m[0], L.excess_path_m[1])
    assert np.array_equal(L.attenuation_db[0], L.attenuation_db[1])
    Le = at.pair_atmosphere(pos, vel, x, two_way_delay(pos, vel, x, "exact")[0], m, None, "exact", diagnostics=True)
    assert np.all(np.abs(Le.excess_path_m[1] - Le.excess_path_m[0]) < 1e-5)      # receive leg moved by v tau only
    with pytest.raises(SignalError, match="delay model"):
        at.pair_atmosphere(pos, vel, x, tau_s, m, None, "bistatic")


def test_sag_correction_series_closed_form_and_flat_limit():
    """Q-67 (UF-04-23): the sag term's integral is continuous across |b| = 0.5 (series / closed form), vanishes without
    earth curvature, gains nothing below h = 0 and matches a direct quadrature of the first-order integrand."""
    from scipy.integrate import quad
    for b in (1e-9, 0.4999, 0.5001, -0.4999, -0.5001, 3.0, -12.0):
        ref = quad(lambda u: u * (1 - u) * math.exp(-b * u), 0.1, 0.9, epsabs=0, epsrel=1e-13)[0]
        got = at._poly_exp_integral(np.array([b]), np.array([0.1]), np.array([0.9]), np)[0]
        assert got == pytest.approx(ref, rel=1e-12), b
    Re = at.earth_radius_m(FRAME)
    ha, hx, Rl = np.array([12_000.0]), np.array([0.0]), np.array([46_380.0])
    lin = at.leg_excess_path(ha, hx, Rl, REF)
    assert np.array_equal(at.leg_excess_path(ha, hx, Rl, REF, earth_radius=None), lin)
    sag = at.sag_correction(ha, hx, Rl, REF, Re)[0]
    q = (Rl[0] ** 2 - 12_000.0 ** 2) / (2 * Re)
    want = 1e-6 * 315.0 * Rl[0] * q / 7350.0 * quad(lambda u: math.exp(-12_000.0 * u / 7350.0) * u * (1 - u), 0, 1,
                                                       epsrel=1e-13)[0]
    assert sag == pytest.approx(want, rel=1e-10) and 0.020 < sag < 0.029          # ATM0F: about 24 mm
    assert at.sag_correction(np.array([-10.0]), np.array([-50.0]), np.array([30_000.0]), REF, Re)[0] == 0.0
