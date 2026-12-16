"""UF-05-03 build_layer_grid, UF-05-05 thermal_step, UF-05-07 run_thermal guards (IR:REQ-015)."""
from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np
import pytest

from irsim.errors import ConfigError, IrRunLog, ThermalError
from irsim.thermal.model import (OMEGA_DAY, Forcing, LayerGrid, build_layer_grid, run_thermal, thermal_step)
from irsim.types import BackSpec, SunState, ThermalFacets, ThermalMaterial


def _facets(n_obj=0, n_cells=1, fixed=None, mat=None):
    n = n_obj + n_cells + 1
    kind = np.array([0] * n_obj + [1] * n_cells + [2], np.int8)
    return ThermalFacets(n_obj, (0.0, 0.0, 1.0, n_cells, 1), {-1: n - 1}, np.zeros((n, 3)),
                         np.tile([0.0, 0.0, 1.0], (n, 1)), np.ones(n), np.zeros(n, np.int16) if mat is None else mat,
                         kind, np.full(n, np.nan) if fixed is None else fixed)


def _mat(layers, back=BackSpec("adiabatic"), idx=0, alpha=0.6, eps=0.9):
    return SimpleNamespace(id=f"m{idx}", index=idx,
                           thermal=ThermalMaterial(alpha, eps, np.array(layers, float), back, "test"))


def _single(d, k, rc, back):
    from irsim.thermal.model import _layer_nodes
    n = _layer_nodes(np.array([[d, k, rc, 1.0]]), 1.0)[0]
    h = d / (n - 1)
    C = np.full(n, rc * h)
    C[0] = C[-1] = rc * h / 2
    return LayerGrid(n, C[None], np.full((1, n - 1), k / h), np.array([n]), (back,), np.array([d]), {}), n, h


ZERO = Forcing(np.zeros(1), np.zeros(1), 0.0, 300.0)


def test_layer_grid_capacity_conductance_sums():
    layers = [[0.1, 0.75, 2300.0, 920.0], [0.4, 0.6, 1500.0, 1000.0]]
    g = build_layer_grid(_facets(), [_mat(layers)], 3)
    n = g.n_nodes[0]
    assert np.sum(g.C[0, :n]) == pytest.approx(0.1 * 2300 * 920 + 0.4 * 1500 * 1000, rel=1e-12)
    # series resistance through the slab equals Σ d/k
    assert np.sum(1.0 / g.G[0, :n - 1]) == pytest.approx(0.1 / 0.75 + 0.4 / 0.6, rel=1e-12)
    assert g.n_nodes[-1] > 0 and g.total_depth_m[0] == pytest.approx(0.5)
    kappa = 0.6 / 1.5e6
    assert n - 1 >= math.ceil(0.4 / (0.25 * math.sqrt(2 * kappa / OMEGA_DAY))) + 2
    thin = build_layer_grid(_facets(), [_mat([[1e-4, 50.0, 7850.0, 470.0]])], 1)
    assert thin.n_nodes[0] == 3
    fixed = build_layer_grid(_facets(fixed=np.array([300.0, np.nan])), [_mat(layers)], 1)
    assert fixed.n_nodes.tolist()[0] == 0 and fixed.n_nodes[1] > 0
    deep = build_layer_grid(_facets(), [_mat([[50.0, 0.3, 2000.0, 1000.0]])], 1)
    assert deep.j_max <= 200 and deep.diag["dz_scaled_materials"] == ["m0"]
    with pytest.raises(ConfigError) as ei:
        build_layer_grid(_facets(), [SimpleNamespace(id="bare", index=0, thermal=None)], 1)
    assert ei.value.violated_rule == "missing_required"
    with pytest.raises(ConfigError) as ei:
        build_layer_grid(_facets(), [_mat(layers)], 10 ** 9)
    assert ei.value.violated_rule == "thermal_memory_too_large"


def test_shallow_depth_warning():
    log = IrRunLog()
    build_layer_grid(_facets(), [_mat([[0.1, 1.0, 2e6, 1.0]])], 1, log)
    assert log.codes() == ["THERMAL_DEPTH_SHALLOW"]
    log2 = IrRunLog()
    build_layer_grid(_facets(), [_mat([[2.0, 1.0, 2e6, 1.0]])], 1, log2)
    assert log2.entries == []


def test_slab_steady_linear_profile():
    g, n, h = _single(0.1, 1.0, 2e6, BackSpec("fixed_temp", t_k=300.0))
    T = np.full((1, n), 300.0)
    for _ in range(3000):
        T, qs, qb = thermal_step(T, g, np.array([0]), ZERO, ZERO, np.zeros(1), 600.0, ("dirichlet", lambda t: 350.0), 0)
    z = np.arange(n) * h
    assert np.max(np.abs(T[0] - (350.0 - 500.0 * z))) <= 1e-6
    assert qb[0] == pytest.approx(-500.0, rel=1e-6)                    # heat leaves through the fixed back
    for back in (BackSpec("convective", t_k=280.0, h_wm2k=5.0), BackSpec("heat_flux", q_wm2=-20.0)):
        g2, n2, _ = _single(0.1, 1.0, 2e6, back)
        T2 = np.full((1, n2), 300.0)
        for _ in range(4000):
            T2, _, qb2 = thermal_step(T2, g2, np.array([0]), ZERO, ZERO, np.zeros(1), 600.0,
                                      ("dirichlet", lambda t: 350.0), 0)
        grad = (T2[0, 0] - T2[0, -1]) / 0.1
        assert grad == pytest.approx(-qb2[0], rel=1e-3)               # steady: conduction = back flux


@pytest.mark.slow
def test_periodic_semi_infinite_amplitude_phase():
    g, n, h = _single(2.0, 1.0, 2e6, BackSpec("adiabatic"))
    assert n == 69
    T0, P, dt = 300.0, 86400.0, 60.0
    w = 2 * math.pi / P
    T = np.full((1, n), T0)
    ts, rec = [], []
    for i in range(int(10 * P / dt)):
        t1 = (i + 1) * dt
        T, _, _ = thermal_step(T, g, np.array([0]), ZERO, ZERO, np.zeros(1), dt,
                               ("dirichlet", lambda t: T0 + 10 * math.sin(w * t)), t1)
        if t1 > 9 * P:
            ts.append(t1)
            rec.append(T[0].copy())
    ts, rec = np.array(ts), np.array(rec)
    d = math.sqrt(2 * 5e-7 / w)
    # complex amplitude of every node, sin(ωt) as phase reference: T_j − T0 = Im[Z_j e^{iωt}]
    basis = np.column_stack([np.sin(w * ts), np.cos(w * ts), np.ones_like(ts)])
    coef = np.linalg.lstsq(basis, rec - T0, rcond=None)[0]
    Z = coef[0] + 1j * coef[1]
    log_amp, phase = np.log(np.abs(Z)), np.unwrap(np.angle(Z))
    depth = np.arange(n) * h
    for z in (0.05, 0.1, 0.2):
        # the acceptance depths fall between nodes (spacing 2.9 cm); log-amplitude and phase are
        # interpolated linearly, which is exact for a damped wave
        amp = math.exp(np.interp(z, depth, log_amp))
        lag = -np.interp(z, depth, phase) / w
        assert abs(amp / (10 * math.exp(-z / d)) - 1) <= 0.01, (z, amp)
        assert abs(lag - z / (d * w)) <= 0.02 * P, (z, lag)


def test_run_thermal_simulation_guards():
    from datetime import datetime, timedelta, timezone

    from irsim.thermal.model import WeatherSeries
    t0 = datetime(2026, 6, 20, tzinfo=timezone.utc)
    weather = WeatherSeries(t0, np.array([0.0, 4 * 86400.0]),
                            {"t_air_k": np.array([290.0, 290.0]), "wind_mps": np.array([1.0, 1.0]),
                             "dni_wm2": np.zeros(2), "dhi_wm2": np.zeros(2), "dlw_wm2": np.array([300.0, 300.0])})
    night = SunState(2.0, 0.0, np.array([0.0, 0.5, -0.4]), 1.0, True)
    frames = [t0 + timedelta(days=2), t0 + timedelta(days=2, minutes=7)]
    fac = _facets(fixed=np.array([310.0, 305.0]))
    g = build_layer_grid(fac, [_mat([[0.5, 1.0, 2e6, 1.0]])], 2)
    r = run_thermal(fac, np.zeros((2, 4, 3)), g, [_mat([[0.5, 1.0, 2e6, 1.0]])], weather, lambda t: night,
                    lambda s: np.zeros(2, np.float32), np.ones(2), frames, 300.0, 24.0, (5.7, 3.8), "scene_mean")
    assert np.array_equal(r.t_frames_k[0], np.float32([310.0, 305.0])) and r.report["n_steps"] >= 0
    fac2 = _facets()
    mats = [_mat([[0.5, 1.0, 2e6, 1.0]])]
    g2 = build_layer_grid(fac2, mats, 2)
    r2 = run_thermal(fac2, np.zeros((2, 4, 3)), g2, mats, weather, lambda t: night,
                     lambda s: np.zeros(2, np.float32), np.ones(2), frames, 300.0, 24.0, (5.7, 3.8), "air")
    assert r2.t_frames_k.shape == (2, 2) and np.all(np.isfinite(r2.t_frames_k))
    assert np.allclose(r2.t_env_k, 290.0) and r2.report["energy_residual_rel"] < 1e-6
    with pytest.raises(ThermalError) as ei:
        T = np.full((2, g2.j_max), 300.0)
        thermal_step(T, g2, np.array([0, 1]), Forcing(np.full(2, np.nan), np.zeros(2), 5.0, 290.0),
                     Forcing(np.full(2, np.nan), np.zeros(2), 5.0, 290.0), np.full(2, 0.9), 600.0)
    assert ei.value.facet_index == 0


def test_sunlit_fractions_reused_across_spinup_days():
    """Given a sun that retraces the same path every day, When run_thermal spins up for three days, Then the
    sunlit fraction is queried with the sun up only about one day's worth (later days reuse a direction within
    0.25 deg), never twice for the same direction, and the report counts those daytime queries."""
    from datetime import datetime, timedelta, timezone

    from irsim.thermal.model import WeatherSeries
    t0 = datetime(2026, 6, 20, tzinfo=timezone.utc)
    hrs = np.arange(0.0, 5 * 86400.0 + 1, 3600.0)
    day = np.clip(np.sin((hrs / 86400.0 - 0.25) * 2 * np.pi), 0.0, None)
    weather = WeatherSeries(t0, hrs, {"t_air_k": 290.0 + 6.0 * day, "wind_mps": np.full(hrs.size, 2.0),
                                      "dni_wm2": 800.0 * day, "dhi_wm2": 120.0 * day,
                                      "dlw_wm2": np.full(hrs.size, 330.0)})

    def sun_at(t):                                   # same direction at the same time of day, every day
        h = (t - t0).total_seconds() / 86400.0 % 1.0
        el = math.sin((h - 0.25) * 2 * math.pi)
        az = 2 * math.pi * h
        d = np.array([math.cos(az) * math.sqrt(1 - el * el), math.sin(az) * math.sqrt(1 - el * el), el])
        return SunState(math.degrees(math.asin(el)), math.degrees(az), d, 1.0, el <= 0)

    calls = []

    def lit_at(sun):
        calls.append((*np.round(sun.dir_enu, 12), sun.below_horizon))
        return np.where(np.arange(3) == 0, 0.25, 1.0).astype(np.float32)

    fac = _facets(n_obj=1, n_cells=1)
    mats = [_mat([[0.3, 1.0, 2e6, 1.0]])]
    frames = [t0 + timedelta(days=3, hours=h) for h in (6, 12)]
    r = run_thermal(fac, np.zeros((3, 4, 3)), build_layer_grid(fac, mats, 2), mats, weather, sun_at, lit_at,
                    np.ones(3), frames, 300.0, 72.0, (5.7, 3.8), "scene_mean")
    per_day = 86400 / 300 / 2                        # steps with the sun up in one day
    up = [c for c in calls if not c[3]]
    assert r.report["lit_queries"] == len(up)
    assert 0.3 * per_day < len(up) <= 1.1 * per_day + 2
    assert len(set(up)) == len(up)                   # never the same direction twice
    assert np.all(np.isfinite(r.t_frames_k))
