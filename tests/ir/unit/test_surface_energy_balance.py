"""UF-05-02 load_weather, UF-05-04 surface_forcing, UF-05-06 env_temperature, radiative equilibrium (IR:REQ-015)."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest

from irsim.constants import SIGMA_SB
from irsim.errors import ConfigError, IrRunLog, ThermalError
from irsim.evaluation.references import heat_conduction_reference
from irsim.thermal.model import (SWINBANK, Forcing, LayerGrid, WeatherSeries, env_temperature, load_weather,
                                 surface_forcing, thermal_step)
from irsim.types import BackSpec, SunState, ThermalFacets

UTC = timezone.utc
T0 = datetime(2026, 6, 20, tzinfo=UTC)


def _facets(n=3, kinds=(0, 1, 2), normals=None, area=None):
    return ThermalFacets(1, (0.0, 0.0, 1.0, 1, 1), {-1: n - 1}, np.zeros((n, 3)),
                         np.tile([0.0, 0.0, 1.0], (n, 1)) if normals is None else np.asarray(normals, float),
                         np.ones(n) if area is None else np.asarray(area, float), np.zeros(n, np.int16),
                         np.array(kinds, np.int8), np.full(n, np.nan))


def _csv(path, rows, dlw=True):
    head = "time_utc,t_air_k,wind_mps,dni_wm2,dhi_wm2" + (",dlw_wm2" if dlw else "")
    path.write_text("\n".join([head] + rows) + "\n", encoding="utf-8")
    return path


def test_weather_parse_coverage_interp(tmp_path):
    p = _csv(tmp_path / "w.csv", ["2026-06-20T00:00:00Z,290,1,0,0,300", "2026-06-20T02:00:00Z,294,3,500,100,320"])
    w = load_weather(p, T0, T0 + timedelta(hours=2))
    v = w.at(3600.0)
    assert v["t_air_k"] == pytest.approx(292.0) and v["dlw_wm2"] == pytest.approx(310.0) and w.has_dlw
    w2 = load_weather(_csv(tmp_path / "n.csv", ["2026-06-20T00:00:00Z,290,1,0,0", "2026-06-20T02:00:00Z,294,3,500,100"],
                           dlw=False), T0, T0 + timedelta(hours=1))
    assert not w2.has_dlw
    cases = [
        (_csv(tmp_path / "a.csv", ["2026-06-20T00:00:00Z,290,1,0,0,300"]), T0 + timedelta(hours=1), "weather_coverage"),
        (_csv(tmp_path / "b.csv", ["2026-06-20T02:00:00Z,290,1,0,0,300", "2026-06-20T01:00:00Z,290,1,0,0,300"]),
         T0, "non_monotonic"),
        (_csv(tmp_path / "c.csv", ["2026-06-20T00:00:00Z,190,1,0,0,300", "2026-06-20T02:00:00Z,290,1,0,0,300"]),
         T0, "out_of_range"),
        (_csv(tmp_path / "d.csv", ["2026-06-20T00:00:00Z,290,1,0,0,30", "2026-06-20T02:00:00Z,290,1,0,0,300"]),
         T0, "out_of_range"),
    ]
    for path, t_end, rule in cases:
        with pytest.raises(ConfigError) as ei:
            load_weather(path, T0, t_end)
        assert ei.value.violated_rule == rule, rule
    nocol = tmp_path / "e.csv"
    nocol.write_text("time_utc,t_air_k\n2026-06-20T00:00:00Z,290\n", encoding="utf-8")
    with pytest.raises(ConfigError) as ei:
        load_weather(nocol, T0, T0)
    assert ei.value.violated_rule == "missing_required"
    with pytest.raises(ConfigError) as ei:
        load_weather(tmp_path / "none.csv", T0, T0)
    assert ei.value.violated_rule == "source_unreadable"


def _weather(dlw=True, dni=800.0, wind=2.0):
    cols = {"t_air_k": np.array([290.0, 290.0]), "wind_mps": np.array([wind, wind]), "dni_wm2": np.array([dni, dni]),
            "dhi_wm2": np.array([100.0, 100.0])}
    if dlw:
        cols["dlw_wm2"] = np.array([300.0, 300.0])
    return WeatherSeries(T0, np.array([0.0, 1e6]), cols)


def test_forcing_terms_and_swinbank_warning():
    fac = _facets(normals=[[0, 0, 1.0], [1.0, 0, 0], [0, 0, 1.0]])
    sun = SunState(math.radians(30), 0.0, np.array([0.0, 0.5, math.sqrt(0.75)]), 1.0, False)
    lit = np.array([1.0, 1.0, 0.5], np.float32)
    v = np.array([1.0, 0.5, 1.0 + 1e-13])
    f = surface_forcing(0.0, sun, lit, v, _weather(), fac, np.full(3, 0.6), 280.0, (5.7, 3.8))
    assert f.q_sw[0] == pytest.approx(0.6 * (800 * math.sqrt(0.75) + 100))
    assert f.q_sw[1] == pytest.approx(0.6 * (0.0 + 100 * 0.5))           # facing east, sun from north
    assert f.q_sw[2] == pytest.approx(0.6 * (800 * math.sqrt(0.75) * 0.5 + 100))
    assert f.lw_in[1] == pytest.approx(300 * 0.5 + 0.5 * SIGMA_SB * 280.0 ** 4)
    assert f.h_c == pytest.approx(5.7 + 3.8 * 2.0) and f.t_air == 290.0
    log = IrRunLog()
    night = SunState(2.0, 0.0, np.array([0.0, 0.5, -0.4]), 1.0, True)
    diag = {}
    g = surface_forcing(0.0, night, lit, v, _weather(dlw=False), fac, np.full(3, 0.6), 280.0, (5.7, 0.0), log, diag)
    surface_forcing(0.0, night, lit, v, _weather(dlw=False), fac, np.full(3, 0.6), 280.0, (5.7, 0.0), log, diag)
    assert log.codes() == ["SKY_LW_ESTIMATED"] and diag["dni_below_horizon_steps"] == 2
    assert g.lw_in[0] == pytest.approx(SWINBANK * 290.0 ** 6) and g.h_c == 5.7
    assert g.q_sw[0] == pytest.approx(0.6 * 100)


def test_radiative_equilibrium_thin_plate():
    # thin high-conductance plate, adiabatic back, no convection, V_sky = 1, DNI 800 W/m² at normal incidence
    n = 3
    C = np.array([50.0, 100.0, 50.0])
    grid = LayerGrid(n, C[None], np.full((1, n - 1), 1e5), np.array([n]), (BackSpec("adiabatic"),), np.array([1e-3]), {})
    f = Forcing(np.array([0.6 * 800.0]), np.array([300.0]), 0.0, 280.0)
    T = np.full((1, n), 280.0)
    for _ in range(4000):
        T, qs, qb = thermal_step(T, grid, np.array([0]), f, f, np.array([0.9]), 60.0)
    t_eq = heat_conduction_reference("radiative_equilibrium", {"eps": 0.9, "alpha": 0.6, "e_wm2": 800.0,
                                                               "lw_down_wm2": 300.0})
    assert abs(T[0, 0] - t_eq) <= 0.01 and abs(qs[0]) < 1e-6 and qb[0] == 0.0


def test_steady_plate_counts_long_wave_and_convection_once():
    """Given a thin plate with sun, sky long-wave and wind convection, When it reaches steady state, Then its
    temperature solves alpha*E + eps*L - eps*sigma*T^4 + h_c*(T_air - T) = 0: emission enters once (no extra
    radiative share added to h_c) and convection once (the linearization adds no second radiation term)."""
    n, eps, h_c, t_air, q_sw, lw = 3, 0.9, 5.7 + 3.8 * 2.0, 290.0, 0.6 * 800.0, 300.0
    grid = LayerGrid(n, np.array([[50.0, 100.0, 50.0]]), np.full((1, n - 1), 1e5), np.array([n]),
                     (BackSpec("adiabatic"),), np.array([1e-3]), {})
    f = Forcing(np.array([q_sw]), np.array([lw]), h_c, t_air)
    T = np.full((1, n), t_air)
    for _ in range(3000):
        T, qs, _ = thermal_step(T, grid, np.array([0]), f, f, np.array([eps]), 60.0)

    def balance(t, h_rad_extra=0.0, n_emit=1.0):
        return q_sw + eps * lw - n_emit * eps * SIGMA_SB * t ** 4 + (h_c + h_rad_extra) * (t_air - t)

    def root(fn):
        lo, hi = 200.0, 400.0
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if fn(mid) > 0 else (lo, mid)
        return 0.5 * (lo + hi)

    t_once = root(balance)
    assert abs(T[0, 0] - t_once) <= 0.01 and abs(qs[0]) < 1e-6
    h_r = 4.0 * eps * SIGMA_SB * t_air ** 3                                # what a double count would add
    assert abs(T[0, 0] - root(lambda t: balance(t, h_rad_extra=h_r))) > 2.0
    assert abs(T[0, 0] - root(lambda t: balance(t, n_emit=2.0))) > 2.0


def test_env_temperature_modes():
    fac = _facets(area=[2.0, 1.0, 5.0])
    assert env_temperature(np.array([300.0, 330.0, 999.0]), fac, "scene_mean", 280.0) == pytest.approx(310.0)
    assert env_temperature(np.array([300.0, 330.0, 999.0]), fac, "air", 280.0) == 280.0
    only_far = _facets(n=2, kinds=(2, 2))
    assert env_temperature(np.array([300.0, 300.0]), only_far, "scene_mean", 281.0) == 281.0
    with pytest.raises(ThermalError) as ei:
        env_temperature(np.array([np.nan, 300.0, 300.0]), fac, "scene_mean", 280.0)
    assert ei.value.code == "non_finite_env"


def test_exposed_back_thin_and_thick_plate():
    """back = exposed: the back node gets its own surface energy balance from the back facet's forcing."""
    eps = 0.9
    # facet 0 = front surface (solved row), facet 1 = its back facet (forcing only)
    f = Forcing(np.array([480.0, 0.0]), np.array([300.0, 400.0]), 0.0, 280.0)
    n = 3
    thin = LayerGrid(n, np.array([[50.0, 100.0, 50.0]]), np.full((1, n - 1), 1e5), np.array([n]),
                     (BackSpec("exposed"),), np.array([1e-3]), {})
    T = np.full((1, n), 280.0)
    for _ in range(6000):
        T, qs, qb = thermal_step(T, thin, np.array([0]), f, f, np.array([eps, eps]), 60.0, back_index=np.array([1]))
    t_eq = ((480.0 + eps * 700.0) / (2 * eps * SIGMA_SB)) ** 0.25
    assert abs(T[0, 0] - t_eq) <= 0.01 and abs(T[0, -1] - t_eq) <= 0.01
    assert abs(qs[0] + qb[0]) < 1e-6                                       # steady: in at the front, out at the back
    # thick, low-conductance slab: ΔT across it = through-flux × d / k
    d, k, nn = 0.05, 0.5, 11
    h = d / (nn - 1)
    C = np.full(nn, 1e6 * h)
    C[[0, -1]] *= 0.5
    thick = LayerGrid(nn, C[None], np.full((1, nn - 1), k / h), np.array([nn]), (BackSpec("exposed"),),
                      np.array([d]), {})
    T = np.full((1, nn), 280.0)
    for _ in range(20000):
        T, qs, qb = thermal_step(T, thick, np.array([0]), f, f, np.array([eps, eps]), 60.0, back_index=np.array([1]))
    assert abs(qs[0] + qb[0]) < 1e-6 and qs[0] > 1.0
    assert (T[0, 0] - T[0, -1]) == pytest.approx(qs[0] * d / k, rel=1e-6)
    with pytest.raises(ThermalError) as ei:                                 # exposed back needs its facet
        thermal_step(T, thick, np.array([0]), f, f, np.array([eps, eps]), 60.0)
    assert ei.value.code == "missing_back_facet"
