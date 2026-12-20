"""IF-06 atmosphere models (IR:REQ-007; UF-06-01 ~ UF-06-05)."""
from __future__ import annotations

import dataclasses
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import write_atm_table  # noqa: E402

from irsim.atmosphere.models import (build_atmosphere_model, homogeneous_state, load_atm_table,
                                     resample_atm_table, table_state)
from irsim.config.validate import build_spectral_grid
from irsim.errors import ConfigError, IrRunLog, RadiometryError
from irsim.radiometry.planck import planck_radiance
from irsim.types import IrConfigValue, SunState

MW, _ = build_spectral_grid({"band_um": (3.7e-6, 4.8e-6), "n_lambda": 23}, {"kind": "photon", "qe": 0.8})


def _sun(zen_deg, below=False):
    z = math.radians(zen_deg)
    return SunState(z, 0.0, np.array([0.0, math.sin(z), math.cos(z)]), 1.0, below)


def _vals(d):
    return {k: IrConfigValue(v, "", False) for k, v in d.items()}


def test_load_table_units_and_validation(tmp_path):
    p = write_atm_table(tmp_path / "a.npz")
    t = load_atm_table(p)
    raw = np.load(p)
    assert np.array_equal(t.lam_m, raw["lambda_um"] * 1e-6)
    assert np.array_equal(t.l_path, raw["path_radiance"] * 1e6) and np.array_equal(t.e_sky, raw["sky_irradiance"] * 1e6)
    assert np.array_equal(t.theta_s_rad, np.radians(raw["sun_zenith_deg"]))
    assert t.sensor_alt_m == 3000.0 and t.source == "synthetic test table"

    def bad(name, **over):
        d = dict(np.load(p))
        d.update(over)
        for k in [k for k, v in over.items() if v is None]:
            d.pop(k)
        q = tmp_path / f"{name}.npz"
        np.savez(q, **d)
        return q
    cases = [
        (tmp_path / "missing.npz", "source_unreadable"),
        (bad("nokey", tau_sun=None), "missing_required"),
        (bad("shape", tau_view=np.ones((2, 3))), "shape_mismatch"),
        (bad("tau", tau_view=np.full((3, 3), 1.2)), "out_of_range"),
        (bad("neg", sky_irradiance=-np.ones((4, 3))), "out_of_range"),
        (bad("nan", tau_sun=np.full((4, 3), np.nan)), "out_of_range"),
        (bad("mono", view_zenith_deg=np.array([0.0, 60.0, 30.0])), "non_monotonic"),
    ]
    obj = tmp_path / "obj.npz"
    np.savez(obj, **{**dict(np.load(p)), "source": np.array([{"a": 1}], dtype=object)})
    cases.append((obj, "source_unreadable"))                 # needs pickle
    for path, rule in cases:
        with pytest.raises(ConfigError) as ei:
            load_atm_table(path)
        assert ei.value.violated_rule == rule, rule


def test_spectral_resample_nodes_exact(tmp_path):
    t = load_atm_table(write_atm_table(tmp_path / "a.npz", lam_um=(3.7, 4.25, 4.8)))
    g, _ = build_spectral_grid({"band_um": (3.7e-6, 4.8e-6), "n_lambda": 21}, {"kind": "photon", "qe": 0.8})
    r = resample_atm_table(t, g)
    assert r.l_path.shape == (4, 3, 21) and r.tau_view.shape == (3, 21)
    assert np.array_equal(r.tau_view[:, [0, 10, 20]], t.tau_view)          # bit-identical at nodes
    assert np.array_equal(r.l_path[..., [0, 10, 20]], t.l_path)
    assert r.e_sky[1, 5] == pytest.approx(0.5 * (t.e_sky[1, 0] + t.e_sky[1, 1]), rel=1e-12)
    narrow = load_atm_table(write_atm_table(tmp_path / "n.npz", lam_um=(3.8, 4.8)))
    with pytest.raises(ConfigError) as ei:
        resample_atm_table(narrow, g)
    assert ei.value.violated_rule == "table_coverage"
    one = load_atm_table(write_atm_table(tmp_path / "o.npz", lam_um=(4.0,)))
    with pytest.raises(ConfigError) as ei:
        resample_atm_table(one, g)
    assert ei.value.violated_rule == "table_coverage"


def test_homogeneous_isothermal_identity():
    beta = 0.2e-3
    b = planck_radiance(MW.lam_m, np.array([288.0]))[0]
    st = homogeneous_state(beta, 288.0, 2000.0, 3000.0, _sun(30.0, below=True), MW)
    th = np.radians([0.0, 45.0, 60.0])
    l_ap = st.tau_v(th) * b[None, :] + st.l_path(th)               # blackbody ground at T_air
    assert np.max(np.abs(l_ap / b[None, :] - 1.0)) <= 1e-9
    assert np.all(st.tau_s == 0.0)
    col_v = beta * 2000.0 * (1 - math.exp(-1.5))
    assert st.tau_v(np.array([0.0]))[0, 0] == pytest.approx(math.exp(-col_v), rel=1e-14)
    assert st.e_sky[0] == pytest.approx(math.pi * (1 - math.exp(-1.66 * beta * 2000.0)) * b[0], rel=1e-13)
    day = homogeneous_state(beta, 288.0, 2000.0, 3000.0, _sun(60.0), MW)
    assert day.tau_s[0] == pytest.approx(math.exp(-beta * 2000.0 / 0.5), rel=1e-13)
    with pytest.raises(RadiometryError) as ei:
        st.tau_v(np.radians([89.95]))
    assert ei.value.code == "grazing_view"


def test_homogeneous_zero_extinction_equals_none():
    st = homogeneous_state(0.0, 288.0, 2000.0, 3000.0, _sun(30.0), MW)
    th = np.radians([0.0, 50.0])
    assert np.all(st.tau_v(th) == 1.0) and np.all(st.l_path(th) == 0.0)
    assert np.all(st.tau_s == 1.0) and np.all(st.e_sky == 0.0)


def test_homogeneous_high_sensor_bounded_by_column():
    beta = 0.3e-3
    st = homogeneous_state(beta, 250.0, 2000.0, 15000.0, _sun(30.0), MW)
    od = -np.log(st.tau_v(np.array([0.0]))[0, 0])
    assert od < beta * 2000.0 and od == pytest.approx(beta * 2000.0, rel=1e-3)
    grazing_sun = homogeneous_state(beta, 250.0, 2000.0, 3000.0, _sun(89.5), MW)
    assert grazing_sun.tau_s[0] == pytest.approx(math.exp(-beta * 2000.0 / math.cos(math.radians(89.5))))


def _bilinear(tab, ts, tv, zs, zv):
    """Independent bilinear interpolation (scalar loops)."""
    def idx(grid, q):
        for i in range(len(grid) - 1):
            if grid[i] <= q <= grid[i + 1]:
                return i, (q - grid[i]) / (grid[i + 1] - grid[i])
        raise ValueError
    i, a = idx(ts, zs)
    j, b = idx(tv, zv)
    return ((1 - a) * (1 - b) * tab[i, j] + a * (1 - b) * tab[i + 1, j]
            + (1 - a) * b * tab[i, j + 1] + a * b * tab[i + 1, j + 1])


def test_table_bilinear_matches_independent(tmp_path):
    g, _ = build_spectral_grid({"band_um": (3.7e-6, 4.8e-6), "n_lambda": 21}, {"kind": "photon", "qe": 0.8})
    t = resample_atm_table(load_atm_table(write_atm_table(tmp_path / "a.npz", lam_um=(3.7, 4.25, 4.8))), g)
    # grid nodes: bit-identical
    st = table_state(t, _sun(45.0))
    assert np.array_equal(st.l_path(np.radians([30.0]))[0], t.l_path[1, 1])
    assert np.array_equal(st.tau_v(np.radians([60.0]))[0], t.tau_view[2])
    assert np.array_equal(st.tau_s, t.tau_sun[1]) and np.array_equal(st.e_sky, t.e_sky[1])
    # between nodes: matches an independent bilinear interpolation
    zs, zv = math.radians(52.3), math.radians(17.9)
    st = table_state(t, _sun(52.3))
    got = st.l_path(np.array([zv]))[0]
    ref = _bilinear(t.l_path, t.theta_s_rad, t.theta_v_rad, zs, zv)
    assert np.max(np.abs(got / ref - 1.0)) <= 1e-12
    # night: τ_s = 0 and the max-θ_s row
    night = table_state(t, _sun(120.0, below=True))
    assert np.all(night.tau_s == 0) and np.array_equal(night.e_sky, t.e_sky[-1])
    assert np.array_equal(night.l_path(np.radians([0.0]))[0], t.l_path[-1, 0])
    with pytest.raises(ConfigError) as ei:
        table_state(t, _sun(97.0))                                      # "up" but outside the table
    assert ei.value.violated_rule == "table_coverage"
    with pytest.raises(RadiometryError) as ei:
        st.tau_v(np.radians([61.0]))
    assert ei.value.code == "table_coverage"
    day_only = resample_atm_table(load_atm_table(write_atm_table(tmp_path / "d.npz", lam_um=(3.7, 4.8),
                                                                 sun_deg=(0.0, 85.0))), g)
    with pytest.raises(ConfigError):
        table_state(day_only, _sun(100.0, below=True))


def test_build_model_dispatch_and_warnings(tmp_path):
    th = (math.radians(40), math.radians(50))
    none = build_atmosphere_model(_vals({"atmosphere.model": "none"}), MW, 3000.0, th, [_sun(30)])
    st = none.frame_state(_sun(30), 3000.0)
    assert none.source == {"model": "none"} and np.all(st.tau_v(np.array([0.3])) == 1.0)
    hom = build_atmosphere_model(_vals({"atmosphere.model": "homogeneous",
                                        "atmosphere.homogeneous.extinction_per_km": 2e-4,
                                        "atmosphere.homogeneous.t_air_k": 288.0,
                                        "atmosphere.homogeneous.scale_height_m": 2000.0}), MW, 3000.0, th, [_sun(30)])
    assert hom.source["model"] == "homogeneous" and hom.source["t_air_k"] == 288.0
    ref = homogeneous_state(2e-4, 288.0, 2000.0, 3000.0, _sun(30), MW)
    assert np.array_equal(hom.frame_state(_sun(30), 3000.0).e_sky, ref.e_sky)
    spec = build_atmosphere_model(_vals({"atmosphere.model": "homogeneous",
                                         "atmosphere.homogeneous.extinction_per_km": {"lambda_m": (3e-6, 5e-6),
                                                                                       "value": (1e-4, 3e-4)},
                                         "atmosphere.homogeneous.t_air_k": 288.0}), MW, 3000.0, th, [_sun(30)])
    assert spec.frame_state(_sun(30), 3000.0).tau_s[0] > spec.frame_state(_sun(30), 3000.0).tau_s[-1]
    p = write_atm_table(tmp_path / "t.npz", lam_um=(3.0, 5.0), sensor_alt_m=5000.0)
    log = IrRunLog()
    tab = build_atmosphere_model(_vals({"atmosphere.model": "table", "atmosphere.table.path": str(p)}), MW, 3000.0,
                                 th, [_sun(30), _sun(100, below=True)], log)
    assert log.codes() == ["ATMOSPHERE_ALTITUDE_MISMATCH"]
    assert tab.source["sha256"] and tab.source["source"] == "synthetic test table"
    assert tab.frame_state(_sun(30), 3000.0).tau_s.shape == (23,)
    for over, rule in ((dict(view_deg=(0.0, 45.0)), "table_coverage"),
                       (dict(sun_deg=(40.0, 95.0)), "table_coverage"),
                       (dict(sun_deg=(0.0, 85.0)), "table_coverage"),
                       (dict(lam_um=(3.8, 5.0)), "table_coverage")):
        q = write_atm_table(tmp_path / f"x{len(rule)}{len(str(over))}.npz", **{"lam_um": (3.0, 5.0), **over})
        with pytest.raises(ConfigError) as ei:
            build_atmosphere_model(_vals({"atmosphere.model": "table", "atmosphere.table.path": str(q)}), MW,
                                   3000.0, th, [_sun(30), _sun(100, below=True)])
        assert ei.value.violated_rule == rule, over
    all_night = build_atmosphere_model(
        _vals({"atmosphere.model": "table",
               "atmosphere.table.path": str(write_atm_table(tmp_path / "n.npz", lam_um=(3.0, 5.0),
                                                            sun_deg=(60.0, 95.0)))}),
        MW, 3000.0, th, [_sun(120, below=True)])
    assert np.all(all_night.frame_state(_sun(120, below=True), 3000.0).tau_s == 0)


def test_homogeneous_air_temperature_per_frame():
    """t_air_source = weather: each frame uses its own air temperature for path and sky radiance."""
    th = (math.radians(40), math.radians(50))
    vals = _vals({"atmosphere.model": "homogeneous", "atmosphere.homogeneous.extinction_per_km": 2e-4,
                  "atmosphere.homogeneous.t_air_source": "weather", "atmosphere.homogeneous.scale_height_m": 2000.0})
    atm = build_atmosphere_model(vals, MW, 3000.0, th, [_sun(30), _sun(60)], t_air_frames=(285.0, 301.5))
    q = np.array([0.3, 0.8])
    for k, (t, zen) in enumerate(((285.0, 30), (301.5, 60))):
        st, ref = atm.frame_state(_sun(zen), 3000.0, k), homogeneous_state(2e-4, t, 2000.0, 3000.0, _sun(zen), MW)
        assert np.array_equal(st.e_sky, ref.e_sky) and np.array_equal(st.l_path(q), ref.l_path(q))
        assert np.array_equal(st.tau_s, ref.tau_s)
    assert atm.source["t_air_source"] == "weather" and atm.source["t_air_k"] == [285.0, 301.5]
    with pytest.raises(ConfigError):                                     # weather source without the frame values
        build_atmosphere_model(vals, MW, 3000.0, th, [_sun(30)])


def test_absolute_humidity_from_weather_columns():
    """REQ-042: ρ_w = 216.7·e/T with e = p·q/(0.622 + 0.378·q) (hPa; q in kg/kg), as make_extinction.py uses."""
    from irsim.atmosphere.models import absolute_humidity_gm3

    e_hpa = 10.0 * 100.0 * 0.010 / (0.622 + 0.378 * 0.010)
    assert absolute_humidity_gm3(300.0, 10.0, 100.0) == pytest.approx(216.7 * e_hpa / 300.0, rel=1e-12)
    assert absolute_humidity_gm3(300.0, 10.0, 100.0) == pytest.approx(11.54, abs=0.01)
    assert absolute_humidity_gm3(280.0, 0.0, 100.0) == 0.0


def test_homogeneous_beta_follows_weather_humidity():
    """REQ-042: with humidity_source = weather, β(λ) = max(0, β_ref + k_w·(ρ_frame − ρ_ref)) for the path and the sky.
    The reference humidity reproduces the plain model bit for bit; a wetter frame has a brighter sky and a lower
    path transmittance; β never goes below 0; the source records the frame humidities."""
    lw, _ = build_spectral_grid({"band_um": (7.5e-6, 13e-6), "n_lambda": 23}, {"kind": "photon", "qe": 0.8})
    th = (math.radians(40), math.radians(50))
    base = {"atmosphere.model": "homogeneous", "atmosphere.homogeneous.extinction_per_km": 2e-4,
            "atmosphere.homogeneous.t_air_k": 290.0}
    hum = {**base, "atmosphere.homogeneous.humidity_source": "weather",
           "atmosphere.homogeneous.water_extinction_per_km": {"lambda_m": (7.5e-6, 13e-6), "value": (1e-5, 1.4e-5)},
           "atmosphere.homogeneous.reference_humidity_gm3": 12.0}
    suns = [_sun(30)] * 3
    plain = build_atmosphere_model(_vals(base), lw, 3000.0, th, suns)
    wet = build_atmosphere_model(_vals(hum), lw, 3000.0, th, suns, humidity_frames=(12.0, 18.0, 40.0))
    assert wet.source["humidity_source"] == "weather" and wet.source["humidity_gm3"] == [12.0, 18.0, 40.0]
    assert wet.source["reference_humidity_gm3"] == 12.0 and "humidity_source" not in plain.source
    tv = np.radians([45.0])
    p0, w0 = plain.frame_state(suns[0], 3000.0, 0), wet.frame_state(suns[0], 3000.0, 0)
    assert np.array_equal(w0.e_sky, p0.e_sky) and np.array_equal(w0.tau_v(tv), p0.tau_v(tv))
    assert np.array_equal(w0.l_path(tv), p0.l_path(tv)) and np.array_equal(w0.tau_s, p0.tau_s)
    kw = np.interp(lw.lam_m, (7.5e-6, 13e-6), (1e-5, 1.4e-5))
    w1 = wet.frame_state(suns[1], 3000.0, 1)
    ref = homogeneous_state(2e-4 + kw * 6.0, 290.0, 2000.0, 3000.0, suns[1], lw)
    np.testing.assert_allclose(w1.e_sky, ref.e_sky, rtol=1e-12)
    np.testing.assert_allclose(w1.tau_v(tv), ref.tau_v(tv), rtol=1e-12)
    assert np.all(w1.e_sky > p0.e_sky) and np.all(w1.tau_v(tv) < p0.tau_v(tv))
    dry = build_atmosphere_model(_vals({**hum, "atmosphere.homogeneous.reference_humidity_gm3": 40.0}), lw, 3000.0,
                                 th, suns, humidity_frames=(0.0, 0.0, 0.0))
    d0 = dry.frame_state(suns[0], 3000.0, 0)                            # 2e-4 − k_w·40 < 0 everywhere → β = 0
    assert np.all(d0.e_sky == 0.0) and np.all(d0.tau_v(tv) == 1.0) and np.all(d0.l_path(tv) == 0.0)
    with pytest.raises(ConfigError) as ei:
        build_atmosphere_model(_vals(hum), lw, 3000.0, th, suns)
    assert ei.value.key == "thermal.weather_path" and ei.value.violated_rule == "missing_required"


def test_homogeneous_mixed_gas_scale_height():
    """REQ-043: a well-mixed gas (CO₂) gets its own extinction β_m and scale height H_m (default 8 km). Its columns add
    to the others: col_v = β·H_s·(1 − e^{−h/H_s}) + β_m·H_m·(1 − e^{−h/H_m}), col = β·H_s + β_m·H_m, used by τ_v, L_path,
    τ_s and E_sky. With H_m = H_s it equals the plain model with β + β_m; the humidity term moves only β."""
    lw, _ = build_spectral_grid({"band_um": (7.5e-6, 13e-6), "n_lambda": 23}, {"kind": "photon", "qe": 0.8})
    th, tv, h = (math.radians(40), math.radians(50)), np.radians([45.0]), 3000.0
    base = {"atmosphere.model": "homogeneous", "atmosphere.homogeneous.extinction_per_km": 2e-4,
            "atmosphere.homogeneous.t_air_k": 290.0}
    knots = {"lambda_m": (7.5e-6, 13e-6), "value": (0.0, 1e-4)}
    mixed = {**base, "atmosphere.homogeneous.mixed_extinction_per_km": knots}
    suns = [_sun(30)]
    plain = build_atmosphere_model(_vals(base), lw, h, th, suns)
    m8 = build_atmosphere_model(_vals(mixed), lw, h, th, suns)
    assert m8.source["mixed_scale_height_m"] == 8000.0 and m8.source["mixed_extinction_per_m"] == {
        "lambda_m": [7.5e-6, 13e-6], "value_per_m": [0.0, 1e-4]}
    assert "mixed_extinction_per_m" not in plain.source and "mixed_scale_height_m" not in plain.source
    bm = np.interp(lw.lam_m, knots["lambda_m"], knots["value"])
    col_v = 2e-4 * 2000.0 * (1 - math.exp(-h / 2000.0)) + bm * 8000.0 * (1 - math.exp(-h / 8000.0))
    col = 2e-4 * 2000.0 + bm * 8000.0
    b_air = planck_radiance(lw.lam_m, np.array([290.0]))[0]
    st = m8.frame_state(suns[0], h)
    np.testing.assert_allclose(st.tau_v(tv)[0], np.exp(-col_v / math.cos(tv[0])), rtol=1e-12)
    np.testing.assert_allclose(st.l_path(tv)[0], -np.expm1(-col_v / math.cos(tv[0])) * b_air, rtol=1e-12)
    np.testing.assert_allclose(st.tau_s, np.exp(-col / math.cos(math.radians(30))), rtol=1e-12)
    np.testing.assert_allclose(st.e_sky, math.pi * -np.expm1(-1.66 * col) * b_air, rtol=1e-12)
    p0 = plain.frame_state(suns[0], h)
    assert np.all(st.e_sky[1:] > p0.e_sky[1:]) and st.e_sky[0] == pytest.approx(p0.e_sky[0], rel=1e-12)
    same = build_atmosphere_model(_vals({**mixed, "atmosphere.homogeneous.mixed_scale_height_m": 2000.0}), lw, h, th,
                                  suns).frame_state(suns[0], h)
    ref = homogeneous_state(2e-4 + bm, 290.0, 2000.0, h, suns[0], lw)
    for a, b in ((same.e_sky, ref.e_sky), (same.tau_s, ref.tau_s), (same.tau_v(tv), ref.tau_v(tv)),
                 (same.l_path(tv), ref.l_path(tv))):
        np.testing.assert_allclose(a, b, rtol=1e-12)
    dry = build_atmosphere_model(                                       # water term drives β to 0; β_m stays
        _vals({**mixed, "atmosphere.homogeneous.humidity_source": "weather",
               "atmosphere.homogeneous.water_extinction_per_km": 1e-5,
               "atmosphere.homogeneous.reference_humidity_gm3": 40.0}), lw, h, th, suns, humidity_frames=(0.0,))
    np.testing.assert_allclose(dry.frame_state(suns[0], h).e_sky, math.pi * -np.expm1(-1.66 * bm * 8000.0) * b_air,
                               rtol=1e-12, atol=1e-300)
    with pytest.raises(ConfigError) as ei:
        build_atmosphere_model(_vals({**base, "atmosphere.homogeneous.mixed_extinction_per_km": {
            "lambda_m": (8e-6, 13e-6), "value": (0.0, 1e-4)}}), lw, h, th, suns)
    assert ei.value.key == "atmosphere.homogeneous.mixed_extinction_per_km"
    assert ei.value.violated_rule == "table_coverage"


def test_homogeneous_cloud_term():
    """REQ-044: clouds = weather adds a cloud layer seen through the clear air below it to the sky,
    E_sky += π·c·ε_c·exp(−1.66·col)·B(T_air − ΔT_c), col the full column (with the mixed gas). τ_v, L_path and τ_s keep
    their values; c = 0 leaves the state as without clouds, bit for bit."""
    lw, _ = build_spectral_grid({"band_um": (7.5e-6, 13e-6), "n_lambda": 23}, {"kind": "photon", "qe": 0.8})
    th, tv, h = (math.radians(40), math.radians(50)), np.radians([45.0]), 600.0
    knots = {"lambda_m": (7.5e-6, 13e-6), "value": (0.0, 1e-4)}
    base = {"atmosphere.model": "homogeneous", "atmosphere.homogeneous.extinction_per_km": 2e-4,
            "atmosphere.homogeneous.t_air_k": 290.0, "atmosphere.homogeneous.mixed_extinction_per_km": knots}
    cloudy = {**base, "atmosphere.homogeneous.clouds": "weather"}
    suns = [_sun(30), _sun(60)]
    plain = build_atmosphere_model(_vals(base), lw, h, th, suns)
    m = build_atmosphere_model(_vals(cloudy), lw, h, th, suns, cloud_frames=(0.3, 0.0))
    assert m.source["clouds"] == "weather" and m.source["cloud_fraction"] == [0.3, 0.0]
    assert m.source["cloud_temperature_offset_k"] == 11.0 and m.source["cloud_emissivity"] == 1.0
    assert "clouds" not in plain.source
    bm = np.interp(lw.lam_m, knots["lambda_m"], knots["value"])
    col = 2e-4 * 2000.0 + bm * 8000.0
    b_c = planck_radiance(lw.lam_m, np.array([279.0]))[0]
    p0, c0 = plain.frame_state(suns[0], h, 0), m.frame_state(suns[0], h, 0)
    np.testing.assert_allclose(c0.e_sky, p0.e_sky + math.pi * 0.3 * np.exp(-1.66 * col) * b_c, rtol=1e-12)
    for a, b in ((c0.tau_s, p0.tau_s), (c0.tau_v(tv), p0.tau_v(tv)), (c0.l_path(tv), p0.l_path(tv))):
        assert np.array_equal(a, b)
    p1, c1 = plain.frame_state(suns[1], h, 1), m.frame_state(suns[1], h, 1)
    assert np.array_equal(c1.e_sky, p1.e_sky)
    half = build_atmosphere_model(_vals({**cloudy, "atmosphere.homogeneous.cloud_emissivity": 0.5,
                                         "atmosphere.homogeneous.cloud_temperature_offset_k": 30.0}),
                                  lw, h, th, suns, cloud_frames=(0.3, 0.0)).frame_state(suns[0], h, 0)
    b_30 = planck_radiance(lw.lam_m, np.array([260.0]))[0]
    np.testing.assert_allclose(half.e_sky - p0.e_sky, math.pi * 0.15 * np.exp(-1.66 * col) * b_30, rtol=1e-9)
    with pytest.raises(ConfigError) as ei:
        build_atmosphere_model(_vals(cloudy), lw, h, th, suns)
    assert ei.value.key == "thermal.weather_path" and ei.value.violated_rule == "missing_required"


def test_homogeneous_diffuse_sun_from_weather_dhi():
    """REQ-041: with diffuse_sun = weather the sky irradiance gains DHI shaped like the 5772 K sun spectrum (over the
    whole solar spectrum it integrates back to DHI); night frames (DHI 0) and the default add nothing."""
    from irsim.atmosphere.models import diffuse_sun_spectrum
    from irsim.constants import SIGMA_SB, T_SUN_K

    lam = np.linspace(0.1e-6, 100e-6, 200001)
    assert np.trapezoid(diffuse_sun_spectrum(lam, 120.0), lam) == pytest.approx(120.0, rel=2e-3)
    sw, _ = build_spectral_grid({"band_um": (0.9e-6, 1.7e-6), "n_lambda": 41}, {"kind": "photon", "qe": 0.8})
    th = (math.radians(40), math.radians(50))
    base = {"atmosphere.model": "homogeneous", "atmosphere.homogeneous.extinction_per_km": 0.1,
            "atmosphere.homogeneous.t_air_k": 290.0}
    suns = [_sun(30), _sun(100, below=True)]
    plain = build_atmosphere_model(_vals(base), sw, 3000.0, th, suns)
    lit = build_atmosphere_model(_vals({**base, "atmosphere.homogeneous.diffuse_sun": "weather"}), sw, 3000.0,
                                 th, suns, dhi_frames=(120.0, 0.0))
    assert lit.source["diffuse_sun"] == "weather" and lit.source["dhi_wm2"] == [120.0, 0.0]
    assert "diffuse_sun" not in plain.source
    add = lit.frame_state(suns[0], 3000.0, 0).e_sky - plain.frame_state(suns[0], 3000.0, 0).e_sky
    shape = math.pi * planck_radiance(sw.lam_m, np.array([T_SUN_K]))[0] / (SIGMA_SB * T_SUN_K ** 4)
    np.testing.assert_allclose(add, 120.0 * shape, rtol=1e-12)
    assert np.all(add > 0)
    night = lit.frame_state(suns[1], 3000.0, 1).e_sky - plain.frame_state(suns[1], 3000.0, 1).e_sky
    assert np.all(night == 0.0)
    with pytest.raises(ConfigError) as ei:
        build_atmosphere_model(_vals({**base, "atmosphere.homogeneous.diffuse_sun": "weather"}), sw, 3000.0, th,
                               suns)
    assert ei.value.key == "thermal.weather_path" and ei.value.violated_rule == "missing_required"
