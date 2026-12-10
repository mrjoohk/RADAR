"""IF-10 independent references (partial: UF-10-07 dhr_quadrature_reference)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from irsim.errors import EvaluationError
from irsim.evaluation.brdf_reference import dhr_quadrature_reference


def _lambert(rho):
    def f(wi, wr, n):
        ok = (np.einsum("ij,ij->i", n, wi) > 0) & (np.einsum("ij,ij->i", n, wr) > 0)
        return np.where(ok[:, None], np.array(rho)[None, :] / math.pi, 0.0)
    return f


def test_dhr_quadrature_on_lambert_and_known_lobe():
    for ti in (0.0, 45.0, 85.0):
        d = dhr_quadrature_reference(_lambert([0.2, 0.7]), math.radians(ti), n_theta=64, n_phi=64)
        assert np.max(np.abs(d - [0.2, 0.7])) <= 1e-12
    # a normalized cosine lobe about the normal, ∫ (n+1)/(2π) cos^n θ · cos θ dΩ = (n+1)/(n+2)

    def phong(wi, wr, n):
        c = np.clip(wr[:, 2], 0, None)
        return ((6.0 / (2 * math.pi)) * c ** 5)[:, None]
    d = dhr_quadrature_reference(phong, 0.3, n_theta=128, n_phi=128, lobe_hint_rad=0.3)
    assert d[0] == pytest.approx(6.0 / 7.0, abs=1e-6)
    with pytest.raises(EvaluationError) as ei:
        dhr_quadrature_reference(_lambert([0.5]), math.radians(89.95))
    assert ei.value.code == "bad_request"
    with pytest.raises(EvaluationError) as ei:
        dhr_quadrature_reference(lambda wi, wr, n: -np.ones((wi.shape[0], 1)), 0.2, n_theta=8, n_phi=8)
    assert ei.value.code == "negative_brdf"

    def spike(wi, wr, n):                       # a narrow discontinuous strip the grids resolve differently
        return np.where(np.abs(wr[:, 0] + math.sin(0.5)) < 2e-3, 1e3, 0.0)[:, None]
    with pytest.raises(EvaluationError) as ei:
        dhr_quadrature_reference(spike, 0.5, n_theta=16, n_phi=16, lobe_hint_rad=0.01)
    assert ei.value.code in ("not_converged",)


def test_planck_reference_stefan_boltzmann():
    from irsim.constants import SIGMA_SB
    from irsim.evaluation.metrics import brightness_reference, planck_band_reference

    total = planck_band_reference(1e-7, 1e-3, None, 500.0)
    assert math.pi * total == pytest.approx(SIGMA_SB * 500.0 ** 4, rel=1e-5)
    l = planck_band_reference(8e-6, 12e-6, lambda x: 0.5, 300.0)
    assert brightness_reference(8e-6, 12e-6, lambda x: 0.5, l) == pytest.approx(300.0, abs=1e-6)
    with pytest.raises(EvaluationError) as ei:
        brightness_reference(8e-6, 12e-6, None, 1e9)
    assert ei.value.code == "out_of_range"
    with pytest.raises(EvaluationError) as ei:
        planck_band_reference(12e-6, 8e-6, None, 300.0)
    assert ei.value.code == "bad_request"


def test_netd_on_synthetic_gaussian_frames():
    from irsim.evaluation.metrics import measure_netd

    rng = np.random.default_rng(0)
    cold = rng.normal(1000.0, 5.0, (64, 30, 30))
    hot = rng.normal(1100.0, 5.0, (64, 30, 30))
    r = measure_netd(hot, cold, (0, 30, 0, 30), 1.0, lambda d: d, 0.05)
    assert r["netd_k"] == pytest.approx(0.05, rel=0.03) and r["n_pixels"] == 900
    excl = np.zeros((30, 30), bool)
    excl[:, :27] = True
    assert "skipped" in measure_netd(hot, cold, (0, 30, 0, 30), 1.0, lambda d: d, 0.05, exclude=excl)
    assert "skipped" in measure_netd(hot[:8], cold[:8], (0, 30, 0, 30), 1.0, lambda d: d, 0.05)
    with pytest.raises(EvaluationError) as ei:
        measure_netd(cold, hot, (0, 30, 0, 30), 1.0, lambda d: d, 0.05)
    assert ei.value.code == "non_positive_responsivity"


def test_edge_mtf_on_analytic_gaussian_edge():
    from scipy.special import erf

    from irsim.evaluation.metrics import measure_edge_mtf

    sigma, ang = 0.6, math.radians(5.0)
    rr, cc = np.meshgrid(np.arange(120.0), np.arange(120.0), indexing="ij")
    d = ((cc - 60.0) - math.tan(ang) * (rr - 60.0)) * math.cos(ang)
    img = 100.0 + 10.0 * 0.5 * (1 + erf(d / (math.sqrt(2) * sigma)))
    r = measure_edge_mtf(img, 5.0)
    ref = np.exp(-2 * math.pi ** 2 * sigma ** 2 * r["nu"] ** 2)
    k = r["nu"] <= 0.5
    assert abs(r["angle_deg"] - 5.0) < 0.1
    assert np.max(np.abs(r["mtf"][k] - ref[k])) <= 0.01
    assert "skipped" in measure_edge_mtf(np.full((40, 40), 5.0), 5.0)
    assert "skipped" in measure_edge_mtf(img, 12.0)


def test_mtf_reference_limits():
    from irsim.evaluation.metrics import mtf_reference

    p = {"f_number": 2.0, "focal_m": 0.2, "aberration_sigma_m": 0.0, "jitter_rad": 0.0, "pitch_m": 15e-6,
         "fill_factor": 1.0, "lam_m": np.array([1e-6, 1.5e-6]), "weight": np.array([1.0, 1.0])}
    nu = np.array([0.0, 0.25, 0.5])
    m = mtf_reference(p, nu, 0.0)
    assert m[0] == 1.0 and np.all(np.diff(m) < 0)
    assert m[2] < np.sinc(0.5) + 1e-12
    with pytest.raises(EvaluationError):
        mtf_reference({**p, "weight": np.zeros(2)}, nu, 0.0)
    with pytest.raises(EvaluationError):
        mtf_reference({**p, "pitch_m": -1.0}, nu, 0.0)


def test_centroid_on_synthetic_gaussian_spots():
    from irsim.evaluation.references import measure_point_centroids, project_points_reference

    R = np.column_stack([[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, -1.0]])   # nadir camera: r̂, d̂, f̂
    frame = {"pos_m": [0.0, 0.0, 1000.0], "R_cam2enu": R.tolist()}
    proj = {"focal_m": 0.1, "pitch_m": 1e-5, "nx": 80, "ny": 60}
    pts = np.array([[1.0, 1.5, 0.0], [-1.2, -0.7, 0.0], [10.0, 0.0, 0.0], [1.1, 1.5, 0.0]])
    rc, front = project_points_reference(pts, frame["pos_m"], R, 0.1, 1e-5, 80, 60)
    assert front.all() and rc[0, 1] == pytest.approx(39.5 + 10.0) and rc[0, 0] == pytest.approx(29.5 - 15.0)
    rr, cc = np.mgrid[0:60, 0:80]
    img = np.full((60, 80), 5.0)
    for r0, c0 in rc[:2]:
        img += 100.0 * np.exp(-((rr - r0) ** 2 + (cc - c0) ** 2) / (2 * 1.2 ** 2))
    res = measure_point_centroids(img, pts, frame, proj, 5, background=5.0)
    assert res["max_err_px"] < 0.01
    assert "outside" in res["skipped"][2] and "overlaps" in res["skipped"][3] and "overlaps" in res["skipped"][0]
    res2 = measure_point_centroids(img, pts[1:2], frame, proj, 5, background=5.0)
    assert res2["err_px"][0] < 0.01
    flat = measure_point_centroids(np.zeros((60, 80)), pts[1:2], frame, proj, 5, background=0.0)
    assert flat["max_err_px"] is None and "no positive" in flat["skipped"][0]
    with pytest.raises(EvaluationError):
        measure_point_centroids(img, pts, frame, proj, 2)


def test_solar_reference_cases_structure():
    from irsim.evaluation.solar_reference import REFERENCE_CASES, evaluate_solar
    from irsim.geometry.solar import solar_position

    def sun_fn(t, lat, lon, h, p, tc, refr):
        s = solar_position(t, math.radians(lat), math.radians(lon), p, tc, refraction=refr)
        return math.degrees(s.zenith_rad), math.degrees(s.azimuth_rad)
    res = evaluate_solar(sun_fn, solstices=(("2026-06-21", 36.0),))
    assert [r["case"] for r in res] == ["nrel_spa_example", "noon_2026-06-21_lat36"]
    assert all(r["pass"] for r in res) and res[0]["status"] == "unvalidated" == REFERENCE_CASES[0]["status"]
    high = [{**REFERENCE_CASES[0], "case": "low_sun", "zenith_ref": 85.0}]
    assert evaluate_solar(sun_fn, cases=high, solstices=())[0]["pass"] is None
    with pytest.raises(EvaluationError) as ei:
        evaluate_solar(lambda *a: 1 / 0, solstices=())
    assert ei.value.code == "sun_fn_failed"


def test_svf_analytic_values():
    from irsim.evaluation.references import svf_analytic_reference

    assert svf_analytic_reference("open_horizontal") == 1.0 and svf_analytic_reference("vertical_wall") == 0.5
    assert svf_analytic_reference("canyon_floor_center", {"H_m": 10, "W_m": 20}) == pytest.approx(1 / math.sqrt(2))
    assert svf_analytic_reference("canyon_floor_center", {"H_m": 1e-3, "W_m": 1e3}) == pytest.approx(1.0, abs=1e-10)
    for case, dims in (("canyon_floor_center", {"H_m": 0, "W_m": 1}), ("dome", None)):
        with pytest.raises(EvaluationError):
            svf_analytic_reference(case, dims)


def test_heat_conduction_reference_cases():
    from irsim.constants import SIGMA_SB
    from irsim.evaluation.references import heat_conduction_reference

    slab = heat_conduction_reference("slab_steady", {"t0_k": 300.0, "t1_k": 280.0, "thickness_m": 0.2})
    assert slab(0.05) == pytest.approx(295.0)
    per = heat_conduction_reference("periodic_semi_infinite", {"kappa_m2s": 1e-6, "period_s": 86400.0,
                                                               "amplitude_k": 10.0})
    d = math.sqrt(2e-6 / (2 * math.pi / 86400))
    a, lag = per(d)
    assert a == pytest.approx(10.0 / math.e) and lag == pytest.approx(86400 / (2 * math.pi))
    t = heat_conduction_reference("radiative_equilibrium", {"eps": 0.9, "alpha": 0.7, "e_wm2": 800.0,
                                                            "lw_down_wm2": 300.0})
    assert 0.9 * SIGMA_SB * t ** 4 == pytest.approx(0.7 * 800 + 0.9 * 300, rel=1e-10)
    with pytest.raises(EvaluationError) as ei:
        heat_conduction_reference("radiative_equilibrium", {"eps": 0.9, "alpha": 0.0, "e_wm2": 0, "lw_down_wm2": 0})
    assert ei.value.code == "no_solution"
    for case, p in (("periodic_semi_infinite", {"kappa_m2s": 0, "period_s": 1, "amplitude_k": 1}),
                    ("slab_steady", {"t0_k": 1, "t1_k": 1, "thickness_m": 0}), ("wave", {})):
        with pytest.raises(EvaluationError):
            heat_conduction_reference(case, p)
    with pytest.raises(EvaluationError):
        per(-1.0)


def test_evaluate_rejects_tampered_products(tmp_path):
    import json as _json
    import sys as _sys
    from pathlib import Path as _P
    _sys.path.insert(0, str(_P(__file__).resolve().parents[1]))
    from ir_support import small_run_config

    from irsim.evaluation.evaluate import evaluate_products
    from irsim.runner.run import run_ir_scenario

    r = run_ir_scenario(small_run_config(tmp_path, n_frames=1), tmp_path / "run", backend="cpu")
    out = r.bundle.output_dir
    ok = evaluate_products({"geometry": {"bundle": out, "points_enu": [[0.0, 0.0, 4.0]], "roi_half_px": 4}},
                           tmp_path / "m.json")
    assert "geometry" in ok["items"]
    with pytest.raises(EvaluationError) as ei:
        evaluate_products({"colour": {}}, tmp_path / "m.json")
    assert ei.value.code == "bad_request"
    arr = np.load(out / "radiance_ap.npy")
    arr[0, 0, 0] += 1.0
    np.save(out / "radiance_ap.npy", arr)
    with pytest.raises(EvaluationError) as ei:
        evaluate_products({"geometry": {"bundle": out, "points_enu": [[0.0, 0.0, 4.0]]}}, tmp_path / "m.json")
    assert (ei.value.code, ei.value.metric) == ("product_integrity", "geometry")
    (out / "radiance_ap.npy").unlink()
    with pytest.raises(EvaluationError) as ei:
        evaluate_products({"geometry": {"bundle": out, "points_enu": [[0.0, 0.0, 4.0]]}}, tmp_path / "m.json")
    assert ei.value.code == "product_integrity"


CHAIN_MODULES = ("scene", "geometry", "render", "thermal", "atmosphere", "radiometry", "sensor")


def test_evaluation_import_isolation():
    import ast
    import subprocess
    import sys as _sys
    from pathlib import Path as _P

    pkg = _P(__file__).resolve().parents[3] / "src" / "irsim" / "evaluation"
    for f in pkg.glob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                names = [mod]
                if node.level == 1:
                    names = [f"irsim.evaluation.{mod}"]
                elif node.level == 2:
                    names = [f"irsim.{mod}"]
            for n in names:
                parts = n.split(".")
                assert not (parts[0] == "irsim" and len(parts) > 1 and parts[1] in CHAIN_MODULES), (f.name, n)
    code = ("import sys, importlib, pkgutil, irsim.evaluation as e\n"
            "[importlib.import_module('irsim.evaluation.' + m.name) for m in pkgutil.iter_modules(e.__path__)]\n"
            "bad = [m for m in sys.modules if m.split('.')[:2][-1] in %r and m.startswith('irsim.')]\n"
            "print(','.join(bad))\n" % (CHAIN_MODULES,))
    out = subprocess.run([_sys.executable, "-c", code], capture_output=True, text=True,
                         env={**__import__("os").environ, "PYTHONPATH": str(pkg.parents[1])})
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == ""
