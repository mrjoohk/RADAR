"""IF-07 P0 radiometry (IR:REQ-008; UF-07-03, 04, 06, 07)."""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from scipy import integrate

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import flat_sample_field  # noqa: E402

from irsim.atmosphere.models import homogeneous_state, none_state
from irsim.config.validate import build_spectral_grid
from irsim.constants import AU_M, C_LIGHT, H_PLANCK, K_BOLTZMANN, R_SUN_M, T_SUN_K
from irsim.errors import RadiometryError
from irsim.geometry.solar import build_solar_spectrum
from irsim.radiometry.band import BrightnessInverter, pixel_average_radiance
from irsim.radiometry.radiance import compute_radiometry, p0_sample_radiance, resolve_material_temperature
from irsim.types import GroundModel, GroundRegion, SceneMesh, SunState

SENSSET = {
    "SW0": ((0.9e-6, 1.7e-6), {"kind": "photon", "qe": 0.75}),
    "MW0": ((3.7e-6, 4.8e-6), {"kind": "photon", "qe": 0.80}),
    "LW0": ((8e-6, 12e-6), {"kind": "bolometer", "absorptance": 0.90}),
}


def _grid(name, L=201):
    band, det = SENSSET[name]
    return build_spectral_grid({"band_um": band, "n_lambda": L}, det)[0]


def _b(lam, t):
    return 2 * H_PLANCK * C_LIGHT ** 2 / lam ** 5 / math.expm1(H_PLANCK * C_LIGHT / (lam * K_BOLTZMANN * t))


def _sun(zen_deg, below=False):
    z = math.radians(zen_deg)
    return SunState(z, 0.0, np.array([0.0, math.sin(z), math.cos(z)]), 1.0, below)


def _mesh(temps, mats):
    f = len(temps)
    return SceneMesh(vertices=np.zeros((3, 3)), faces=np.zeros((f, 3), np.int32), normal=np.zeros((f, 3)),
                     area_m2=np.ones(f), material_idx=np.array(mats, np.int16), object_idx=np.zeros(f, np.int16),
                     part_idx=np.zeros(f, np.int16), fixed_temperature_k=np.array(temps, float), object_ids=("o",))


def _ground(t_bg=300.0, m_bg=0, regions=()):
    return GroundModel(tuple(regions), m_bg, t_bg)


def test_resolve_temperatures_p0_and_p1():
    sf = flat_sample_field(2, 3)
    sf.hit_kind[0, 0], sf.face_idx[0, 0] = 0, 1
    sf.hit_kind[0, 1], sf.region_idx[0, 1] = 1, 0
    mesh = _mesh([310.0, 320.0], [3, 4])
    ground = _ground(300.0, 0, [GroundRegion(np.zeros((3, 2)), 2, 290.0)])
    mat, t, v = resolve_material_temperature(sf, mesh, ground)
    assert mat.tolist() == [[4, 2, 0], [0, 0, 0]] and t.tolist() == [[320.0, 290.0, 300.0], [300.0] * 3]
    assert v is None
    facets = SimpleNamespace(facet_of=lambda s: np.array([[0, 1, 2], [2, 2, 2]]),
                             fixed_temperature_k=np.array([np.nan, 290.0, np.nan]))
    thermal = SimpleNamespace(t_frames_k=np.array([[400.0, 401.0, 402.0], [500.0, 501.0, 502.0]], np.float32),
                              v_sky=np.array([0.5, 0.6, 0.7]))
    _, t1, v1 = resolve_material_temperature(sf, mesh, ground, thermal, facets, k=1)
    assert t1.tolist() == [[500.0, 290.0, 502.0], [502.0] * 3] and v1[0].tolist() == [0.5, 0.6, 0.7]
    for args, code in (((thermal, None, 0), "thermal_mapping_missing"), ((thermal, facets, 2), "bad_frame_index")):
        with pytest.raises(RadiometryError) as ei:
            resolve_material_temperature(sf, mesh, ground, *args)
        assert ei.value.code == code
    with pytest.raises(RadiometryError) as ei:
        resolve_material_temperature(flat_sample_field(2, 3), mesh, _ground(np.nan))
    assert ei.value.code == "missing_temperature"


def test_blackbody_band_against_quad():
    for name, ((lo, hi), det) in SENSSET.items():
        g = _grid(name)
        inv = BrightnessInverter(g)
        for t in (200.0, 300.0, 500.0, 1000.0):
            sf = flat_sample_field(1, 2)
            rad = p0_sample_radiance(sf, np.zeros((1, 2), np.int16), np.full((1, 2), t), np.array([1.0]),
                                     _sun(30, below=True), np.zeros(g.n), none_state(g), g, det["kind"])
            ref, _ = integrate.quad(lambda x: _b(x, t), lo, hi, epsrel=1e-12, limit=200)
            assert abs(rad.l_band[0, 0] / ref - 1.0) <= 1e-6, (name, t)
            assert abs(inv(rad.l_band)[0, 0] - t) <= 1e-3
            if det["kind"] == "photon":
                refp, _ = integrate.quad(lambda x: det["qe"] * x / (H_PLANCK * C_LIGHT) * _b(x, t), lo, hi,
                                         epsrel=1e-12, limit=200)
            else:
                refp = det["absorptance"] * ref
            assert abs(rad.l_det[0, 0] / refp - 1.0) <= 1e-6


def test_lambert_solar_reflection_sw0():
    g = _grid("SW0")
    sol = build_solar_spectrum("blackbody", None, g)
    sun = _sun(40.0)
    lo, hi = SENSSET["SW0"][0]
    k = (R_SUN_M / AU_M) ** 2
    refl, _ = integrate.quad(lambda x: math.pi * _b(x, T_SUN_K) * k * math.cos(math.radians(40)), lo, hi,
                             epsrel=1e-12, limit=200)
    emis, _ = integrate.quad(lambda x: _b(x, 300.0), lo, hi, epsrel=1e-12, limit=200)
    expected = 0.3 / math.pi * refl + 0.7 * emis
    for sunlit, exp in ((1, expected), (0, 0.7 * emis)):
        sf = flat_sample_field(1, 1, sunlit=sunlit)
        rad = p0_sample_radiance(sf, np.zeros((1, 1), np.int16), np.full((1, 1), 300.0), np.array([0.7]),
                                 sun, sol.e_sun(1.0), none_state(g), g, "photon")
        assert abs(rad.l_band[0, 0] / exp - 1.0) <= 1e-6
    # a facet turned away from the sun gets no direct term
    sf = flat_sample_field(1, 1, normal=(0.0, -1.0, 0.0))
    rad = p0_sample_radiance(sf, np.zeros((1, 1), np.int16), np.full((1, 1), 300.0), np.array([0.7]),
                             sun, sol.e_sun(1.0), none_state(g), g, "photon")
    assert abs(rad.l_band[0, 0] / (0.7 * emis) - 1.0) <= 1e-6


def test_chunk_size_invariance():
    g = _grid("MW0", 41)
    rng = np.random.default_rng(5)
    sf = flat_sample_field(13, 17, view_zenith_rad=0.6)
    sf.view_zenith_rad[:] = rng.uniform(0.2, 1.0, (13, 17))
    t = rng.uniform(250.0, 400.0, (13, 17))
    mat = rng.integers(0, 2, (13, 17)).astype(np.int16)
    atm = homogeneous_state(2e-4, 288.0, 2000.0, 3000.0, _sun(35.0), g)
    args = (sf, mat, t, np.array([0.9, 0.4]), _sun(35.0), np.full(g.n, 1e8), atm, g, "photon")
    a = p0_sample_radiance(*args, chunk=7)
    b = p0_sample_radiance(*args)
    assert np.array_equal(a.l_band, b.l_band) and np.array_equal(a.l_det, b.l_det)
    empty = flat_sample_field(0, 0)
    e = p0_sample_radiance(empty, np.zeros((0, 0), np.int16), np.zeros((0, 0)), np.array([1.0]), _sun(30),
                           np.zeros(g.n), none_state(g), g, "photon")
    assert e.l_band.shape == (0, 0)
    bad = SimpleNamespace(tau_v=atm.tau_v, l_path=lambda th, xp=np: np.full((np.size(th), g.n), -1e12), tau_s=atm.tau_s,
                          e_sky=atm.e_sky)
    with pytest.raises(RadiometryError) as ei:
        p0_sample_radiance(sf, mat, t, np.array([0.9, 0.4]), _sun(35.0), np.zeros(g.n), bad, g, "photon")
    assert ei.value.code == "negative_radiance"


def test_pixel_average_symmetric_even_odd_s():
    g = _grid("LW0", 17)
    inv = BrightnessInverter(g)
    ny, nx, M = 3, 4, 4
    for s in (1, 2, 3, 4, 5):
        hs, ws = (ny + 2 * M) * s, (nx + 2 * M) * s
        o = s // 2
        rr, cc = np.meshgrid((np.arange(hs) - o) / s - M, (np.arange(ws) - o) / s - M, indexing="ij")
        ramp = 10.0 + 0.5 * rr + 0.25 * cc                     # linear in pixel coordinates
        ap, tb = pixel_average_radiance(ramp, s, M, ny, nx, inv)
        r0, c0 = np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij")
        assert ap.dtype == np.float32 and tb.dtype == np.float32
        assert np.allclose(ap, 10.0 + 0.5 * r0 + 0.25 * c0, rtol=0, atol=1e-5), s   # centred average
        const, _ = pixel_average_radiance(np.full((hs, ws), 7.0), s, M, ny, nx, inv)
        assert np.all(const == np.float32(7.0))
    ap1, _ = pixel_average_radiance(np.arange(11 * 12, dtype=float).reshape(11, 12), 1, M, ny, nx, inv)
    assert ap1[0, 0] == 4 * 12 + 4                              # s = 1: the centre sample


def test_compute_radiometry_mode_guard():
    g = _grid("LW0", 17)
    gray = SimpleNamespace(id="g", ir=SimpleNamespace(emis=SimpleNamespace(is_gray_isotropic=True, band_value=1.0),
                                                      brdf_kind="lambert"))
    spec = SimpleNamespace(id="s", ir=SimpleNamespace(emis=SimpleNamespace(is_gray_isotropic=False, band_value=None),
                                                      brdf_kind="lambert"))
    s, M, ny, nx = 2, 4, 2, 3
    sf = flat_sample_field((ny + 2 * M) * s, (nx + 2 * M) * s)
    out = compute_radiometry(sf, _mesh([], []), _ground(300.0), [gray], _sun(30, below=True), np.zeros(g.n),
                             none_state(g), g, "bolometer", s, M, ny, nx)
    assert out.radiance_ap.shape == (2, 3) and np.allclose(out.brightness_temp_k, 300.0, atol=1e-3)
    assert np.all(out.truth_temperature_k == 300.0) and out.truth_v_sky is None
    for mats, mode, code in (([gray, spec], "p0", "mode_mismatch"), ([gray], "p1", "mode_mismatch"),     # p1 needs the camera origin
                             ([gray], "p2", "mode_mismatch")):
        with pytest.raises(RadiometryError) as ei:
            compute_radiometry(sf, _mesh([], []), _ground(300.0), mats, _sun(30), np.zeros(g.n), none_state(g), g,
                               "bolometer", s, M, ny, nx, mode=mode)
        assert ei.value.code == code


def _naive_p0(sf, mat, t, eps_band, sun, e_sun, atm, g, kind):
    """Per-sample reference of UF-07-04 (Planck evaluated for every sample, one chunk)."""
    from irsim.radiometry.band import band_coefficients
    from irsim.radiometry.planck import planck_radiance
    eps = eps_band[mat.reshape(-1)]
    th = sf.view_zenith_rad.reshape(-1)
    cos_i = np.maximum(0.0, sf.normal_eff.reshape(-1, 3) @ sun.dir_enu) * sf.sunlit.reshape(-1)
    refl = ((1.0 - eps) / math.pi)[:, None] * (cos_i[:, None] * (e_sun * atm.tau_s)[None, :] + atm.e_sky[None, :])
    rad = atm.tau_v(th) * (eps[:, None] * planck_radiance(g.lam_m, t.reshape(-1)) + refl) + atm.l_path(th)
    out = []
    for c in (band_coefficients(g, "resp"), band_coefficients(g, "det", kind)):
        acc = np.zeros(rad.shape[0])
        for j in range(c.size):
            acc += rad[:, j] * c[j]
        out.append(acc.reshape(mat.shape))
    return out


def test_temperature_reuse_matches_per_sample_bitwise():
    g = _grid("MW0", 41)
    rng = np.random.default_rng(8)
    sf = flat_sample_field(9, 11)
    sf.view_zenith_rad[:] = rng.uniform(0.2, 1.0, (9, 11))
    t = rng.choice([290.0, 300.0, 333.3, 410.0], (9, 11))
    mat = rng.integers(0, 2, (9, 11)).astype(np.int16)
    sun = _sun(35.0)
    atm = homogeneous_state(2e-4, 288.0, 2000.0, 3000.0, sun, g)
    e_sun = np.full(g.n, 1e8)
    got = p0_sample_radiance(sf, mat, t, np.array([0.9, 0.4]), sun, e_sun, atm, g, "photon", chunk=13)
    ref_band, ref_det = _naive_p0(sf, mat, t, np.array([0.9, 0.4]), sun, e_sun, atm, g, "photon")
    assert np.array_equal(got.l_band, ref_band) and np.array_equal(got.l_det, ref_det)


@pytest.mark.gpu
def test_gpu_spectral_integration_matches_cpu():
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    import cupy as cp

    from irsim.atmosphere.models import load_atm_table, resample_atm_table, table_state
    g = _grid("LW0", 201)
    rng = np.random.default_rng(9)
    sf = flat_sample_field(40, 50)
    sf.view_zenith_rad[:] = rng.uniform(0.3, 0.9, (40, 50))
    sf.sunlit[:] = rng.integers(0, 2, (40, 50))
    t = rng.uniform(250.0, 350.0, (40, 50))
    mat = rng.integers(0, 3, (40, 50)).astype(np.int16)
    eps = np.array([0.95, 0.6, 0.1])
    sun = _sun(30.0)
    states = [none_state(g), homogeneous_state(3e-4, 290.0, 2000.0, 3000.0, sun, g)]
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from ir_support import write_atm_table
    with tempfile.TemporaryDirectory() as d:
        tab = resample_atm_table(load_atm_table(write_atm_table(Path(d) / "a.npz", lam_um=(7.0, 13.0),
                                                                view_deg=(0.0, 30.0, 60.0))), g)
    states.append(table_state(tab, sun))
    for atm in states:
        a = p0_sample_radiance(sf, mat, t, eps, sun, np.full(g.n, 1e7), atm, g, "bolometer", chunk=777)
        b = p0_sample_radiance(sf, mat, t, eps, sun, np.full(g.n, 1e7), atm, g, "bolometer", chunk=777, xp=cp)
        assert isinstance(b.l_band, np.ndarray)
        assert np.max(np.abs(b.l_band / a.l_band - 1.0)) <= 1e-12
        assert np.max(np.abs(b.l_det / a.l_det - 1.0)) <= 1e-12
