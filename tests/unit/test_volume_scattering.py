"""REQ-044 unit tests: volume rows (UF-03-25), dipole channel amplitude (UF-03-26), VolumePattern (UF-03-04 P1-5)
and canopy attenuation (UF-04-17)."""
import math

import numpy as np
import pytest

from radarsim.errors import SceneError, SignalError
from radarsim.scattering.volume import VolumePattern, dipole_channel_amplitude, sample_volume_scatterers
from radarsim.signal.canopy import canopy_attenuation

SQUARE = np.array([[-50.0, -50.0], [50.0, -50.0], [50.0, 50.0], [-50.0, 50.0]])
UP = np.array([0.0, 0.0, 1.0])


def _rows(seed=1, **kw):
    args = dict(region=SQUARE, h_v=5.0, kappa_np_per_m=0.5 / 4.343, gamma0_v=0.1, density=10, cell_m2=1.0,
                layer_normal=UP, rng_volume=np.random.default_rng(seed), base_z_m=2.0)
    args.update(kw)
    return sample_volume_scatterers(**args)


def test_volume_rows_count_heights_and_uniform_dipoles():
    r = _rows(density=20, cell_m2=0.5)
    assert r.n == math.ceil(20 * 1e4 / 0.5)
    assert np.all(np.abs(r.pos_m[:, :2]) <= 50.0)
    z = r.pos_m[:, 2] - 2.0
    assert z.min() >= 0.0 and z.max() <= 5.0 and abs(z.mean() - 2.5) < 0.02
    np.testing.assert_allclose(np.linalg.norm(r.dipole_u, axis=1), 1.0, rtol=1e-12)
    np.testing.assert_allclose(r.dipole_u.mean(axis=0), 0.0, atol=0.01)
    np.testing.assert_allclose(np.mean(r.dipole_u ** 2, axis=0), 1 / 3, atol=0.005)
    np.testing.assert_allclose(r.depth_m, 5.0 - z, rtol=1e-12)
    assert np.all((r.phase0_rad >= 0) & (r.phase0_rad < 2 * math.pi))
    tri = _rows(region=np.array([[0.0, 0.0, 1.0], [10.0, 0.0, 1.0], [0.0, 10.0, 6.0]]),
                layer_normal=np.array([0.0, -0.5, 1.0]) / math.sqrt(1.25), base_z_m=0.0)
    ground_z = 1.0 + 0.5 * tri.pos_m[:, 1]
    zz = tri.pos_m[:, 2] - ground_z
    assert zz.min() >= -1e-12 and zz.max() <= 5.0 + 1e-12
    np.testing.assert_allclose(tri.depth_m, (5.0 - zz) / math.sqrt(1.25), rtol=1e-9)


def test_volume_sigma_normalisation_reproduces_layer_sigma0():
    """Incoherent mean power per unit area of the rows with the per-pulse attenuation equals
    gamma0_v cos(theta)(1 - tau^2) for HH and VV and 1/3 of it for HV (flat layer, 45 deg)."""
    kap, hv, g0 = 0.5 / 4.343, 5.0, 0.1
    r = _rows(density=50, cell_m2=0.2, kappa_np_per_m=kap, h_v=hv, gamma0_v=g0, base_z_m=0.0)
    th = math.radians(45.0)
    los = np.broadcast_to([0.0, math.sin(th), math.cos(th)], (r.n, 3))
    att = canopy_attenuation(r.depth_m, r.layer_normal, r.kappa_np_per_m, los)
    tau2 = math.exp(-2 * kap * hv / math.cos(th))
    pred = g0 * math.cos(th) * (1 - tau2)
    for ch, w in (("HH", 1.0), ("VV", 1.0), ("HV", 1 / 3)):
        m = dipole_channel_amplitude(ch, r.dipole_u, los)
        s0 = np.sum(r.sigma_m2 * m * m * att) / 1e4
        assert abs(10 * math.log10(s0 / (w * pred))) < 0.05, ch


def test_volume_keep_mask_drops_rows_without_changing_draws():
    full = _rows()
    half = _rows(keep=lambda g: g[:, 0] > 0.0)
    sel = full.pos_m[:, 0] > 0.0
    np.testing.assert_array_equal(half.pos_m, full.pos_m[sel])
    np.testing.assert_array_equal(half.dipole_u, full.dipole_u[sel])
    np.testing.assert_array_equal(half.phase0_rad, full.phase0_rad[sel])
    np.testing.assert_array_equal(half.sigma_m2, full.sigma_m2[sel])
    none = _rows(keep=lambda g: np.zeros(len(g), bool))
    assert none.n == 0


def test_volume_rows_reject_low_density_and_bad_height():
    with pytest.raises(SceneError):
        _rows(density=9)
    with pytest.raises(SceneError):
        _rows(h_v=lambda xy: np.zeros(len(xy)))
    with pytest.raises(SceneError):
        _rows(kappa_np_per_m=0.0)
    with pytest.raises(ValueError):
        _rows(layer_normal=np.array([0.0, 0.0, 2.0]))
    assert _rows(region=np.array([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]])).n == 0
    a, b = _rows(seed=7), _rows(seed=7)
    np.testing.assert_array_equal(a.pos_m, b.pos_m)


def test_dipole_channel_amplitude_matches_projection():
    th = math.radians(40.0)
    los = np.array([[0.0, math.sin(th), math.cos(th)]])
    k = -los[0]
    h = np.cross([0, 0, 1.0], k)
    h /= np.linalg.norm(h)
    v = np.cross(h, k)
    for u in (h, v, (h + v) / math.sqrt(2), np.array([0.3, -0.5, 0.81]) / np.linalg.norm([0.3, -0.5, 0.81])):
        uu = np.asarray(u)[None]
        assert dipole_channel_amplitude("HH", uu, los)[0] == pytest.approx(float(h @ uu[0]) ** 2, abs=1e-15)
        assert dipole_channel_amplitude("VV", uu, los)[0] == pytest.approx(float(v @ uu[0]) ** 2, abs=1e-15)
        hv = dipole_channel_amplitude("HV", uu, los)[0]
        assert hv == dipole_channel_amplitude("VH", uu, los)[0] == pytest.approx(float(h @ uu[0]) * float(v @ uu[0]), abs=1e-15)


def test_random_dipole_channel_moments():
    rng = np.random.default_rng(3)
    n = 400_000
    cz = rng.uniform(-1, 1, n)
    ph = rng.uniform(0, 2 * math.pi, n)
    s = np.sqrt(1 - cz * cz)
    u = np.column_stack([s * np.cos(ph), s * np.sin(ph), cz])
    los = np.broadcast_to([0.0, 0.6, 0.8], (n, 3))
    hh, vv, hv = (dipole_channel_amplitude(c, u, los) for c in ("HH", "VV", "HV"))
    assert np.mean(hh * hh) == pytest.approx(0.2, abs=0.002)
    assert np.mean(vv * vv) == pytest.approx(0.2, abs=0.002)
    assert np.mean(hv * hv) == pytest.approx(1 / 15, abs=0.001)
    assert np.mean(hh * vv) == pytest.approx(1 / 15, abs=0.001)


def test_dipole_amplitude_rejects_vertical_los_and_bad_channel():
    u = np.array([[1.0, 0.0, 0.0]])
    with pytest.raises(SignalError):
        dipole_channel_amplitude("HH", u, np.array([[0.0, 0.0, 1.0]]))
    with pytest.raises(SignalError):
        dipole_channel_amplitude("XX", u, np.array([[0.0, 0.6, 0.8]]))
    with pytest.raises(SignalError):
        dipole_channel_amplitude("HH", u, np.zeros((2, 3)))
    assert dipole_channel_amplitude("HH", np.zeros((0, 3)), np.zeros((0, 3))).shape == (0,)


def test_volume_pattern_channel_sigma_and_phase():
    pat = VolumePattern("volume:f", "HV")
    los = np.array([[0.0, 0.6, 0.8], [0.0, 0.6, 0.8]])
    k = -los[0]
    h = np.cross([0, 0, 1.0], k)
    h /= np.linalg.norm(h)
    v = np.cross(h, k)
    u = np.array([(h + v) / math.sqrt(2), (h - v) / math.sqrt(2)])
    sig, ph = pat.evaluate_complex(los, np.array([2.0, 2.0]), np.array([0.1, 0.1]), None, dipole_u=u)
    np.testing.assert_allclose(sig, [0.5, 0.5], rtol=1e-12)
    np.testing.assert_allclose(ph, [0.1, 0.1 + math.pi], rtol=1e-12)
    with pytest.raises(SignalError):
        pat.evaluate(los, np.ones(2))
    with pytest.raises(SignalError):
        pat.evaluate_complex(los, np.ones(2), np.zeros(2), None)


def test_canopy_attenuation_matches_two_way_path():
    th = math.radians(30.0)
    los = np.array([[0.0, math.sin(th), math.cos(th)]])
    f = canopy_attenuation(np.array([4.0]), np.array([[0.0, 0.0, 1.0]]), np.array([0.2]), los)
    assert f[0] == pytest.approx(math.exp(-2 * 0.2 * 4.0 / math.cos(th)), rel=1e-14)
    nrm = np.array([[0.0, -math.sin(0.2), math.cos(0.2)]])
    c = float(nrm[0] @ los[0])
    assert canopy_attenuation(np.array([3.0]), nrm, np.array([0.1]), los)[0] == pytest.approx(math.exp(-0.6 / c), rel=1e-14)
    many = canopy_attenuation(np.array([1.0, 2.0]), np.array([[0, 0, 1.0]] * 2), np.array([0.1, 0.1]),
                              np.broadcast_to(los[0], (5, 2, 3)))
    assert many.shape == (5, 2)


def test_canopy_attenuation_zero_depth_is_exactly_one():
    los = np.array([[0.0, 0.0, 1e-30 + 0.0], [0.0, 0.6, 0.8]])
    f = canopy_attenuation(np.zeros(2), np.array([[0.0, 0.0, 1.0]] * 2), np.array([5.0, 5.0]), los)
    assert f.tolist() == [1.0, 1.0]


def test_canopy_attenuation_back_facing_is_zero():
    los = np.array([[0.0, 0.6, -0.8], [0.0, 1.0, 0.0]])
    f = canopy_attenuation(np.array([1.0, 1.0]), np.array([[0.0, 0.0, 1.0]] * 2), np.array([0.1, 0.1]), los)
    assert f.tolist() == [0.0, 0.0]
    with pytest.raises(SignalError):
        canopy_attenuation(np.array([-1.0]), np.array([[0.0, 0.0, 1.0]]), np.array([0.1]), los[:1])
    with pytest.raises(SignalError):
        canopy_attenuation(np.array([1.0]), np.array([[0.0, 0.0, 1.0]]), np.array([0.1, 0.2]), los[:1])
