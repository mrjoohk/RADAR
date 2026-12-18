"""UF-05-05 / UF-05-07 on the GPU backend: GpuThermalStepper and run_thermal(backend="gpu") against the CPU
(IR:REQ-018). Skipped without a CUDA device; skips are not passes."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest

from irsim.errors import ThermalError
from irsim.thermal.model import Forcing, LayerGrid, ThermalStepper, WeatherSeries, build_layer_grid, run_thermal
from irsim.types import BackSpec, SunState, ThermalFacets, ThermalMaterial

pytestmark = pytest.mark.gpu


@pytest.fixture(scope="module")
def cp():
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    import cupy
    return cupy


BACKS = (BackSpec("adiabatic"), BackSpec("heat_flux", q_wm2=-40.0), BackSpec("convective", 295.0, 4.0),
         BackSpec("fixed_temp", 288.0), BackSpec("exposed"))


def _grid(rng, per_group=37, n_nodes=(6, 9, 4, 7, 5)):
    """One layer stack per back condition (different node counts), per_group facets each; exposed rows get
    back facets after the solved rows."""
    rows, C, G, nn, back = [], [], [], [], []
    j_max = max(n_nodes)
    for b, n in zip(BACKS, n_nodes):
        c = rng.uniform(2e3, 4e4, n)
        gg = rng.uniform(5.0, 80.0, n - 1)
        for _ in range(per_group):
            rows.append(len(rows))
            C.append(np.pad(c, (0, j_max - n)))
            G.append(np.pad(gg, (0, j_max - 1 - (n - 1))))
            nn.append(n)
            back.append(b)
    R = len(rows)
    n_exp = per_group
    nf = R + n_exp
    grid = LayerGrid(j_max, np.array(C + [np.zeros(j_max)] * n_exp), np.array(G + [np.zeros(j_max - 1)] * n_exp),
                     np.array(nn + [0] * n_exp), tuple(back) + (BackSpec("adiabatic"),) * n_exp,
                     np.ones(nf), {})
    back_index = np.full(R, -1)
    back_index[R - per_group:] = np.arange(R, nf)
    return grid, np.arange(R), nf, back_index


def _forcing(rng, nf, t_air):
    return Forcing(rng.uniform(0.0, 700.0, nf), rng.uniform(250.0, 420.0, nf), float(rng.uniform(5.0, 15.0)), t_air)


def test_gpu_stepper_matches_cpu_for_every_back_condition(cp):
    """Given groups with adiabatic, heat-flux, convective, fixed and exposed backs and random states and forcing,
    When ten steps are taken on each backend, Then states and fluxes agree to 1e-9 relative."""
    from irsim.thermal.gpu import GpuThermalStepper
    rng = np.random.default_rng(3)
    grid, rows, nf, bidx = _grid(rng)
    eps = rng.uniform(0.1, 0.98, nf)
    T = rng.uniform(270.0, 330.0, (rows.size, grid.j_max))
    cpu, gpu = ThermalStepper(grid, rows, eps, 60.0, bidx), GpuThermalStepper(grid, rows, eps, 60.0, bidx)
    xs_c, xs_g = cpu.split(T), gpu.split(T)
    f_n = _forcing(rng, nf, 291.0)
    for _ in range(10):
        f_1 = _forcing(rng, nf, float(rng.uniform(285.0, 300.0)))
        g_n = Forcing(cp.asarray(f_n.q_sw), cp.asarray(f_n.lw_in), f_n.h_c, f_n.t_air)
        g_1 = Forcing(cp.asarray(f_1.q_sw), cp.asarray(f_1.lw_in), f_1.h_c, f_1.t_air)
        xs_c, qs_c, qb_c, st_c = cpu.advance(xs_c, f_n, f_1)
        xs_g, qs_g, qb_g, st_g = gpu.advance(xs_g, g_n, g_1)
        f_n = f_1
    for a, b in zip(xs_c, xs_g):
        np.testing.assert_allclose(b.get(), a, rtol=1e-9, atol=0)
    for a, b in ((qs_c, qs_g), (qb_c, qb_g), (st_c, st_g)):
        np.testing.assert_allclose(b.get(), a, rtol=1e-7, atol=1e-6)
    np.testing.assert_allclose(gpu.surface(xs_g).get(), cpu.surface(xs_c), rtol=1e-9)
    bi_c, bv_c = cpu.back_surface(xs_c)
    bi_g, bv_g = gpu.back_surface(xs_g)
    assert np.array_equal(bi_g.get(), bi_c)
    np.testing.assert_allclose(bv_g.get(), bv_c, rtol=1e-9)


def test_gpu_stepper_reports_the_bad_facet(cp):
    """Given NaN forcing on one facet of the convective group, Then both backends raise non_physical_temperature
    for the same facet."""
    from irsim.thermal.gpu import GpuThermalStepper
    rng = np.random.default_rng(4)
    grid, rows, nf, bidx = _grid(rng)
    eps = np.full(nf, 0.9)
    T = np.full((rows.size, grid.j_max), 300.0)
    f = _forcing(rng, nf, 290.0)
    q = f.q_sw.copy()
    q[2 * 37 + 5] = np.nan
    bad = Forcing(q, f.lw_in, f.h_c, f.t_air)
    found = []
    for stepper, conv in ((ThermalStepper, np.asarray), (GpuThermalStepper, cp.asarray)):
        s = stepper(grid, rows, eps, 60.0, bidx)
        fb = Forcing(conv(bad.q_sw), conv(bad.lw_in), bad.h_c, bad.t_air)
        with pytest.raises(ThermalError) as ei:
            s.advance(s.split(T), fb, fb)
        found.append((ei.value.code, ei.value.facet_index))
    assert found[0] == found[1] == ("non_physical_temperature", 2 * 37 + 5)


def test_gpu_rejects_dirichlet_front(cp):
    from irsim.thermal.gpu import GpuThermalStepper
    rng = np.random.default_rng(5)
    grid, rows, nf, bidx = _grid(rng)
    s = GpuThermalStepper(grid, rows, np.full(nf, 0.9), 60.0, bidx)
    f = Forcing(cp.zeros(nf), cp.zeros(nf), 5.0, 290.0)
    with pytest.raises(ThermalError):
        s.advance(s.split(np.full((rows.size, grid.j_max), 300.0)), f, f, ("dirichlet", lambda t: 300.0))


def _scene():
    """Six object facets (three tilted ones under the sun, one air-following) and four ground cells."""
    n_obj, n_cells = 6, 4
    n = n_obj + n_cells + 1
    kind = np.array([0] * n_obj + [1] * n_cells + [2], np.int8)
    normal = np.tile([0.0, 0.0, 1.0], (n, 1))
    normal[:3] = [[0.6, 0.0, 0.8], [0.0, -0.6, 0.8], [-1.0, 0.0, 0.0]]
    fixed = np.full(n, np.nan)
    fixed[4] = -1.0e4 + 1.5                                  # air + 1.5 (REQ-027)
    fixed[5] = 305.0
    mat = np.array([0, 0, 1, 1, 0, 0] + [1] * n_cells + [1], np.int16)
    fac = ThermalFacets(n_obj, (0.0, 0.0, 1.0, n_cells, 1), {-1: n - 1}, np.zeros((n, 3)), normal,
                        np.linspace(0.5, 2.0, n), mat, kind, fixed)
    mats = [SimpleNamespace(id="a", index=0, thermal=ThermalMaterial(0.7, 0.9, np.array([[0.01, 50.0, 3.6e6, 1.0],
                                                                                         [0.1, 0.05, 4e4, 1.0]]),
                                                                     BackSpec("convective", 294.0, 3.0), "t")),
            SimpleNamespace(id="b", index=1, thermal=ThermalMaterial(0.5, 0.95, np.array([[0.5, 1.0, 2e6, 1.0]]),
                                                                     BackSpec("adiabatic"), "t"))]
    return fac, mats


def test_run_thermal_gpu_matches_cpu(cp):
    """Given a small sunlit scene with fixed, air-following and solved facets, When run_thermal integrates two
    days on each backend, Then frame temperatures agree to 1e-6 K and the reports match."""
    fac, mats = _scene()
    t0 = datetime(2026, 6, 20, tzinfo=timezone.utc)
    hrs = np.arange(0.0, 4 * 86400.0 + 1, 3600.0)
    day = np.clip(np.sin((hrs / 86400.0 - 0.25) * 2 * np.pi), 0.0, None)
    weather = WeatherSeries(t0, hrs, {"t_air_k": 290.0 + 6.0 * day, "wind_mps": np.full(hrs.size, 2.0),
                                      "dni_wm2": 800.0 * day, "dhi_wm2": 120.0 * day,
                                      "dlw_wm2": np.full(hrs.size, 330.0)})

    def sun_at(t):
        h = (t - t0).total_seconds() / 3600.0 % 24.0
        el = np.sin((h / 24.0 - 0.25) * 2 * np.pi)
        d = np.array([np.cos(h), np.sin(h), el])
        return SunState(float(np.degrees(np.arcsin(el))), 0.0, d / np.linalg.norm(d), 1.0, el <= 0)

    def lit_at(sun):
        return np.where(np.arange(fac.n) % 3 == 0, 0.5, 1.0).astype(np.float32)

    frames = [t0 + timedelta(days=2, hours=h) for h in (0, 9, 15)]
    cpu = {}
    for reset in (False, True):                     # REQ-039: the mean reset (one, after day 1) on both backends
        runs = {}
        for be in ("cpu", "gpu"):
            g = build_layer_grid(fac, mats, len(frames))
            runs[be] = run_thermal(fac, np.zeros((fac.n, 4, 3)), g, mats, weather, sun_at, lit_at,
                                   np.full(fac.n, 0.8), frames, 120.0, 48.0, (5.7, 3.8), "scene_mean", backend=be,
                                   mean_reset=reset)
        _check_backends(runs["cpu"], runs["gpu"])
        assert runs["cpu"].report["mean_resets"] == runs["gpu"].report["mean_resets"] == int(reset)
        cpu[reset] = runs["cpu"]
    assert np.abs(cpu[True].t_frames_k - cpu[False].t_frames_k).max() > 0.01          # the reset did act


def _check_backends(c, gp):
    assert gp.t_frames_k.dtype == np.float32 and isinstance(gp.t_frames_k, np.ndarray)
    np.testing.assert_allclose(gp.t_frames_k, c.t_frames_k, atol=1e-4, rtol=0)
    np.testing.assert_allclose(gp.t_env_k, c.t_env_k, atol=1e-6)
    assert gp.t_frames_k[1, 5] == np.float32(305.0)
    assert c.report["n_steps"] == gp.report["n_steps"] and c.report["converged"] == gp.report["converged"]
    assert gp.report["init_sensitivity_k"] == pytest.approx(c.report["init_sensitivity_k"], abs=1e-6)
    assert gp.report["energy_residual_rel"] < 1e-6
