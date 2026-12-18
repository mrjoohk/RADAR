"""UF-03-16 pol_phases and UF-03-17 channel_response (REQ-028, P1-A10)."""
import math

import numpy as np
import pytest

from radarsim.errors import SceneError, SignalError
from radarsim.evaluation.polarimetry import orientation_estimator
from radarsim.evaluation.surface_ref import reference_orientation
from radarsim.scattering.channel import channel_response, pol_phases
from radarsim.scattering.dielectric import material_record
from radarsim.scattering.surface import surface_backscatter
from radarsim.types import ScatteringSpec

C0 = 299_792_458.0
K_X = 2 * math.pi * 9.65e9 / C0
SOIL0 = {"name": "soil", "soil": {"mv": 0.20, "sand_pct": 40.0, "clay_pct": 20.0}}
SPM = ScatteringSpec(model="spm", rms_height_m=1e-3, corr_length_m=10e-3, correlation="gaussian")
UP = np.array([0.0, 0.0, 1.0])


def los_deg(look_deg, n=1):
    t = math.radians(look_deg)
    return np.repeat(np.array([[0.0, -math.sin(t), math.cos(t)]]), n, axis=0)


def tilted(omega_deg):
    n = np.array([-math.tan(math.radians(omega_deg)), 0.0, 1.0])
    return n / np.linalg.norm(n)


def ensemble(spec, normal, n=200_000, seed=1, look=45.0):
    m = material_record(SOIL0, 9.65e9, "s")
    rng = np.random.default_rng(seed)
    los = los_deg(look, n)
    sigma = np.ones(n)
    phase0 = rng.uniform(0, 2 * np.pi, n)
    pol = rng.uniform(0, 2 * np.pi, (n, 2))
    amp = {}
    for ch in ("HH", "HV", "VH", "VV"):
        s, ph = channel_response(ch, spec, m, K_X, normal, los, sigma, phase0, pol)
        amp[ch] = np.sqrt(s) * np.exp(1j * ph)
    return amp, m


def gamma(a, b):
    return np.mean(a * np.conj(b)) / math.sqrt(np.mean(np.abs(a) ** 2) * np.mean(np.abs(b) ** 2))


# ---------------------------------------------------------------- UF-03-16
def test_pol_phases_identical_across_channels_and_scene_stream_untouched():
    slices = [("a", slice(2, 7)), ("b", slice(7, 10))]
    a = pol_phases(slices, 12, np.random.default_rng(42))
    b = pol_phases(slices, 12, np.random.default_rng(42))
    assert np.array_equal(a, b)
    # exactly 2 x 8 draws are consumed from the pol stream
    r = np.random.default_rng(42)
    pol_phases(slices, 12, r)
    fresh = np.random.default_rng(42)
    fresh.random(16)
    assert r.random() == fresh.random()


def test_pol_phases_order_is_target_then_phi1_then_phi2():
    slices = [("a", slice(0, 3)), ("b", slice(3, 3)), ("c", slice(5, 9))]
    out = pol_phases(slices, 10, np.random.default_rng(7))
    ref = np.random.default_rng(7)
    a1, a2 = 2 * np.pi * ref.random(3), 2 * np.pi * ref.random(3)
    c1, c2 = 2 * np.pi * ref.random(4), 2 * np.pi * ref.random(4)
    assert np.array_equal(out[0:3, 0], a1) and np.array_equal(out[0:3, 1], a2)
    assert np.array_equal(out[5:9, 0], c1) and np.array_equal(out[5:9, 1], c2)
    assert out.shape == (10, 2) and out.dtype == np.float64
    assert np.all((out[out != 0] >= 0) & (out[out != 0] < 2 * np.pi))


def test_pol_phases_zero_outside_scattering_faces():
    out = pol_phases([("a", slice(2, 4))], 6, np.random.default_rng(1))
    assert np.all(out[[0, 1, 4, 5]] == 0.0)
    r = np.random.default_rng(9)
    empty = pol_phases([], 5, r)
    assert np.all(empty == 0.0) and empty.shape == (5, 2)
    assert r.random() == np.random.default_rng(9).random()        # no draws without faces
    for bad in ([("a", slice(0, 7))], [("a", slice(0, 3)), ("b", slice(2, 4))], [("a", slice(3, 5)), ("b", slice(0, 2))]):
        with pytest.raises(SceneError, match="invalid face slices for polarimetric phases"):
            pol_phases(bad, 6, np.random.default_rng(1))


# ---------------------------------------------------------------- UF-03-17
def test_flat_face_channel_sigma_equals_model_sigma0():
    m = material_record(SOIL0, 9.65e9, "s")
    looks = np.array([30.0, 45.0, 60.0])
    los = np.vstack([los_deg(a) for a in looks])
    sigma = np.array([0.5, 1.0, 2.0])
    phase0 = np.array([0.1, 1.0, -2.0])
    pol = np.array([[0.3, 4.0], [1.0, 2.0], [5.0, 0.2]])
    r = surface_backscatter(SPM, m, K_X, np.radians(looks))
    s_hh, p_hh = channel_response("HH", SPM, m, K_X, UP, los, sigma, phase0, pol)
    s_vv, p_vv = channel_response("VV", SPM, m, K_X, UP, los, sigma, phase0, pol)
    s_hv, p_hv = channel_response("HV", SPM, m, K_X, UP, los, sigma, phase0, pol)
    assert np.allclose(s_hh, sigma * r.sigma0_hh, rtol=1e-12)
    assert np.allclose(s_vv, sigma * r.sigma0_vv, rtol=1e-12)
    assert np.all(s_hv == 0.0) and np.array_equal(p_hv, phase0)
    # co-pol phase difference of one point equals arg rho (SPM: |rho| = 1)
    d = np.angle(np.exp(1j * (p_hh - p_vv)))
    assert np.allclose(d, np.angle(r.rho), atol=1e-12)


def test_hv_and_vh_outputs_bit_identical():
    m = material_record(SOIL0, 9.65e9, "s")
    oh = ScatteringSpec(model="oh", rms_height_m=5e-3)
    rng = np.random.default_rng(2)
    los = los_deg(45.0, 100)
    args = (m, K_X, tilted(15.0), los, rng.uniform(0.1, 1, 100), rng.uniform(0, 6, 100), rng.uniform(0, 6, (100, 2)))
    a = channel_response("HV", oh, *args)
    b = channel_response("VH", oh, *args)
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])


def test_ensemble_copol_correlation_equals_rho():
    for rho in (0.5 + 0.0j, 0.3 - 0.4j, 0.0j):
        oh = ScatteringSpec(model="oh", rms_height_m=5e-3, rho_hhvv=rho)
        amp, m = ensemble(oh, UP)
        assert abs(gamma(amp["HH"], amp["VV"]) - rho) <= 0.01
        r = surface_backscatter(oh, m, K_X, np.array([math.radians(45.0)]))
        for ch, s0 in (("HH", r.sigma0_hh), ("VV", r.sigma0_vv), ("HV", r.sigma0_hv)):
            assert np.mean(np.abs(amp[ch]) ** 2) == pytest.approx(s0[0], rel=0.01)


def test_ensemble_cross_and_copol_uncorrelated():
    oh = ScatteringSpec(model="oh", rms_height_m=5e-3, rho_hhvv=0.5 + 0.0j)
    for normal in (UP, tilted(0.0)):
        amp, _ = ensemble(oh, normal, seed=4)
        assert abs(gamma(amp["HH"], amp["HV"])) <= 0.01
        assert abs(gamma(amp["VV"], amp["HV"])) <= 0.01
    # tilted face: rotation mixes the channels, cross-pol then correlates with co-pol, as the basis change implies
    amp, _ = ensemble(SPM, tilted(20.0), seed=6)
    assert abs(gamma(amp["HH"], amp["HV"])) > 0.5


def test_tilted_face_chain_orientation_has_lee_sign():
    """Chain amplitudes of a tilted SPM face give the signed Lee 2000 angle through the IF-08 estimator."""
    radar = np.array([0.0, -5000.0, 5000.0])                     # look 45 degrees, scatterer at the origin
    for om in (-20.0, -10.0, 10.0, 20.0):
        amp, m = ensemble(SPM, tilted(om), n=64, seed=8)
        est, _ = orientation_estimator(amp["HH"], amp["HV"], amp["VV"])
        _, lee, _ = reference_orientation(tilted(om), np.zeros((1, 3)), radar, SPM, m.eps, K_X)
        assert est == pytest.approx(lee[0], abs=1e-9), om


def test_tilted_face_ensemble_power_matches_reference_rotation():
    oh = ScatteringSpec(model="oh", rms_height_m=5e-3, rho_hhvv=0.5 + 0.2j)
    radar = np.array([0.0, -5000.0, 5000.0])
    amp, m = ensemble(oh, tilted(20.0), seed=12)
    sig, _, _ = reference_orientation(tilted(20.0), np.zeros((1, 3)), radar, oh, m.eps, K_X)
    for ch, key in (("HH", "hh"), ("VV", "vv"), ("HV", "hv")):
        assert np.mean(np.abs(amp[ch]) ** 2) == pytest.approx(sig[key][0], rel=0.015), ch


def test_backfacing_pairs_zero_sigma_and_phase0_kept():
    m = material_record(SOIL0, 9.65e9, "s")
    los = np.array([[0.0, -0.6, 0.8], [0.0, -0.6, -0.8], [1.0, 0.0, 0.0]])
    phase0 = np.array([0.5, 1.5, 2.5])
    for ch in ("HH", "HV", "VH", "VV"):
        s, p = channel_response(ch, SPM, m, K_X, UP, los, np.ones(3), phase0, np.zeros((3, 2)))
        assert np.all(s[1:] == 0.0) and np.array_equal(p[1:], phase0[1:])
        assert s.dtype == np.float64 and p.dtype == np.float64


def test_channel_response_rejects_unknown_channel_and_bad_shapes():
    m = material_record(SOIL0, 9.65e9, "s")
    los = los_deg(45.0, 2)
    with pytest.raises(SceneError, match="unknown polarization channel"):
        channel_response("RR", SPM, m, K_X, UP, los, np.ones(2), np.zeros(2), np.zeros((2, 2)))
    with pytest.raises(SignalError, match="channel pattern input shape mismatch"):
        channel_response("HH", SPM, m, K_X, UP, los, np.ones(3), np.zeros(2), np.zeros((2, 2)))
    with pytest.raises(SignalError, match="channel pattern input shape mismatch"):
        channel_response("HH", SPM, m, K_X, UP, los, np.ones(2), np.zeros(2), np.zeros((2, 3)))
    with pytest.raises(SignalError, match="channel pattern input shape mismatch"):
        channel_response("HH", SPM, m, K_X, UP, los, np.array([1.0, np.inf]), np.zeros(2), np.zeros((2, 2)))


# ---------------------------------------------------------------- UF-03-04, UF-03-05, UF-04-07 (P1-2 revisions)
_SOIL0 = {"name": "soil", "soil": {"mv": 0.20, "sand_pct": 40.0, "clay_pct": 20.0}}
_SPMD = {"model": "spm", "rms_height_m": 1e-3, "corr_length_m": 10e-3, "correlation": "gaussian"}


def _pol_scene(channel, extra_targets=(), scene_seed=None):
    from radarsim.scenarios import geom0_config
    from radarsim.testing import run_chain
    t = [{"id": "f", "kind": "surface", "polygon_m": [[-3, -3], [3, -3], [3, 3], [-3, 3]], "scattering": dict(_SPMD),
          "material": dict(_SOIL0)}] + list(extra_targets)
    cfg = geom0_config("X", targets=t, extra={"radar": {"polarization": channel},
                                              "platform": {"n_pulses": 24}})
    if scene_seed is not None:
        cfg["scene"]["seed"] = scene_seed
    return run_chain(cfg, "scene")


def test_channel_pattern_evaluate_complex_matches_uf_03_17():
    from radarsim.scattering import ChannelPattern
    m = material_record(SOIL0, 9.65e9, "s")
    n = tilted(10.0)
    pat = ChannelPattern("face:x", "VV", SPM, m, K_X, tuple(n))
    rng = np.random.default_rng(3)
    los = los_deg(45.0, 20)
    args = (los, rng.uniform(0.1, 1, 20), rng.uniform(0, 6, 20), rng.uniform(0, 6, (20, 2)))
    a = pat.evaluate_complex(*args)
    b = channel_response("VV", SPM, m, K_X, n, *args)
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])


def test_channel_pattern_plain_evaluate_raises():
    from radarsim.scattering import ChannelPattern
    pat = ChannelPattern("face:x", "HH", SPM, material_record(SOIL0, 9.65e9, "s"), K_X, (0.0, 0.0, 1.0))
    with pytest.raises(SignalError, match="channel pattern requires evaluate_complex"):
        pat.evaluate(los_deg(45.0, 2), np.ones(2))
    from radarsim.scenarios import geom0_config
    from radarsim.testing import run_chain
    cfg = geom0_config("X", targets=[{"id": "f", "kind": "surface", "polygon_m": [[-3, -3], [3, -3], [3, 3], [-3, 3]],
                                      "scattering": dict(_SPMD), "material": dict(_SOIL0)}],
                       extra={"radar": {"polarization": "HH"},
                              "scene": {"patterns": [{"name": "face:f", "kind": "isotropic"}]}})
    with pytest.raises(SceneError, match="reserved pattern name"):
        run_chain(cfg, "scene")


def test_assemble_channel_runs_share_positions_and_phases():
    pt = [{"id": "p", "kind": "point", "position_m": [0.0, 8.0, 0.0], "sigma_m2": 2.0,
           "scattering_matrix": [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.5], [-0.5, 0.0]]]}]
    hh = _pol_scene("HH", pt)["sc"]
    vv = _pol_scene("VV", pt)["sc"]
    f_hh, f_vv = hh.targets[0], vv.targets[0]
    assert f_hh.index == f_vv.index and f_hh.channel == "HH" and f_vv.channel == "VV"
    for a, b in ((hh.pos_m, vv.pos_m), (hh.pol_phase_rad, vv.pol_phase_rad),
                 (hh.phase0_rad[f_hh.index], vv.phase0_rad[f_vv.index]),
                 (hh.sigma_m2[f_hh.index], vv.sigma_m2[f_vv.index])):
        assert np.array_equal(a, b)
    # the channel difference lives in the ChannelPattern and the point target's sigma and phase0
    assert hh.patterns[0].channel == "HH" and vv.patterns[0].channel == "VV"
    p_hh, p_vv = hh.targets[1].index, vv.targets[1].index
    assert vv.sigma_m2[p_vv][0] == pytest.approx(0.25 * hh.sigma_m2[p_hh][0], rel=1e-15)
    assert vv.phase0_rad[p_vv][0] == pytest.approx(np.pi)
    assert np.all(hh.pol_phase_rad[p_hh] == 0.0)
    # the pol stream follows scene.seed: same scene seed, different run seed -> same pol phases
    a = _pol_scene("HH", scene_seed=5)["sc"].pol_phase_rad
    assert np.array_equal(a, _pol_scene("VV", scene_seed=5)["sc"].pol_phase_rad)
    assert not np.array_equal(a, hh.pol_phase_rad)


def test_assemble_sigma0db_face_zero_in_cross_pol():
    from radarsim.scenarios import geom0_config
    from radarsim.testing import run_chain
    t = [{"id": "s", "kind": "surface", "polygon_m": [[-3, -3], [3, -3], [3, 3], [-3, 3]], "sigma0_db": -10.0},
         {"id": "t", "kind": "canonical", "shape": "trihedral", "position_m": [0.0, 8.0, 0.0], "dims_m": [1.0]}]
    out = {}
    for ch in ("HH", "HV", "VV", None):
        cfg = geom0_config("X", targets=t, extra={"platform": {"n_pulses": 24}})
        if ch:
            cfg["radar"]["polarization"] = ch
        out[ch] = run_chain(cfg, "scene")["sc"]
    base = out[None]
    assert base.pol_phase_rad is None and all(r.channel is None for r in base.targets)
    for ch in ("HH", "VV"):
        assert np.array_equal(out[ch].sigma_m2, base.sigma_m2) and np.array_equal(out[ch].pos_m, base.pos_m)
        assert out[ch].pol_phase_rad.shape == (base.n, 2) and np.all(out[ch].pol_phase_rad == 0.0)
    hv = out["HV"]
    assert hv.n == base.n and np.all(hv.sigma_m2 == 0.0)          # sigma0_db face and trihedral HV kept at 0
    assert np.array_equal(hv.pos_m, base.pos_m)


def test_aspect_sigma_channel_pattern_returns_pair_phase():
    from radarsim.scattering import ChannelPattern
    from radarsim.signal.geometry import aspect_sigma, aspect_sigma_phase
    from radarsim.scene import HalfspacePattern
    m = material_record(SOIL0, 9.65e9, "s")
    pats = (HalfspacePattern("w", (0.0, -1.0, 0.0)), ChannelPattern("face:x", "HH", SPM, m, K_X, (0.0, 0.0, 1.0)))
    rng = np.random.default_rng(4)
    k, n = 3, 6
    los = np.broadcast_to(los_deg(45.0), (k, n, 3)).copy()
    sig = rng.uniform(0.5, 1.0, n)
    ph0 = rng.uniform(0, 6, n)
    pp = rng.uniform(0, 6, (n, 2))
    pid = np.array([-1, 0, 1, 1, 0, 1], np.int32)
    s, ph = aspect_sigma_phase(sig, pid, pats, los, ph0, pp)
    sel = np.nonzero(pid == 1)[0]
    ref_s, ref_p = channel_response("HH", SPM, m, K_X, (0.0, 0.0, 1.0), los[:, sel].reshape(-1, 3),
                                    np.tile(sig[sel], k), np.tile(ph0[sel], k), np.tile(pp[sel], (k, 1)))
    assert np.array_equal(s[:, sel].ravel(), ref_s) and np.array_equal(ph[:, sel].ravel(), ref_p)
    other = np.nonzero(pid != 1)[0]
    assert np.array_equal(ph[:, other], np.broadcast_to(ph0[other], (k, other.size)))
    assert np.array_equal(s[:, other], aspect_sigma(sig[other], pid[other], pats, los[:, other]))
    with pytest.raises(SignalError, match="channel pattern requires pol_phase_rad"):
        aspect_sigma_phase(sig, pid, pats, los, ph0, None)
    # no ChannelPattern in the chunk: phase None and the P1-3 sigma
    s2, ph2 = aspect_sigma_phase(sig, np.where(pid == 1, -1, pid), pats, los, ph0, pp)
    assert ph2 is None and np.array_equal(s2, aspect_sigma(sig, np.where(pid == 1, -1, pid), pats, los))


# ---------------------------------------------------------------- P1-5 (2026-12-17)
def test_bragg_channel_amplitude_uses_pulse_wind_angle():
    """UF-03-17 P1-5: a bragg_wind face takes the wind angle of each pair from its line of sight."""
    from radarsim.scattering.wind_sea import wind_sea_spectrum
    from radarsim.scattering.surface import bragg_coefficients
    from radarsim.types import ScatteringSpec
    mat = material_record({"name": "water", "water": {"salinity_ppt": 35.0, "temp_c": 20.0}}, 9.65e9)
    k = 2 * math.pi * 9.65e9 / 299_792_458.0
    spec = ScatteringSpec("bragg_wind", 0.1, u10_m_s=10.0, wind_dir_rad=0.0)      # wind from the north (+y)
    th = math.radians(40.0)
    los = np.array([[0.0, math.sin(th), math.cos(th)], [math.sin(th), 0.0, math.cos(th)]])   # radar north, east
    out = {}
    for ch in ("HH", "VV", "HV"):
        out[ch], _ = channel_response(ch, spec, mat, k, (0.0, 0.0, 1.0), los, np.ones(2), np.zeros(2), np.zeros((2, 2)))
    kb = np.full(2, 2 * k * math.sin(th))
    psi, _, d = wind_sea_spectrum(10.0, kb, np.array([0.0, math.pi / 2]))
    ahh, avv = bragg_coefficients(mat, np.full(2, th))
    base = 16 * math.pi * k ** 4 * math.cos(th) ** 4 * psi
    np.testing.assert_allclose(out["HH"], base * np.abs(ahh) ** 2, rtol=1e-6)   # arccos near 1
    np.testing.assert_allclose(out["VV"], base * np.abs(avv) ** 2, rtol=1e-6)
    assert out["VV"][0] / out["VV"][1] == pytest.approx((1 + d[0]) / (1 - d[0]), rel=1e-6)
    assert np.all(out["HV"] == 0.0)
