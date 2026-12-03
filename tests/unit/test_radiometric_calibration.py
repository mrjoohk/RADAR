"""UF-06-01 compute_incidence_map, UF-06-03 apply_calibration, UF-06-05 calibrate_slc guard rails."""
import dataclasses
import math

import numpy as np
import pytest

from radarsim.calibration import apply_calibration, calibrate_slc, compute_incidence_map
from radarsim.errors import CalibrationError, RunLog
from radarsim.imaging.grid import make_bp_grid
from radarsim.scenarios import geom0_config
from radarsim.testing import run_chain
from radarsim.types import EnuFrame, PlatformState


def _ps(z=5000.0, n=41):
    x = np.linspace(-20, 20, n)
    pos = np.column_stack([x, np.full(n, 5000.0), np.full(n, z)])
    return PlatformState(np.arange(n) / 100.0, pos, np.tile([100.0, 0, 0], (n, 1)), EnuFrame(), "straight_line")


def test_incidence_matches_geometry_45deg():
    g, _ = make_bp_grid({"origin_m": [-2.0, -100.0], "spacing_m": [1.0, 50.0], "size": [5, 5]}, EnuFrame())
    inc, n_trunc = compute_incidence_map(g, _ps())
    assert inc.dtype == np.float32 and inc.shape == (5, 5)
    r = 2  # y = 0 -> ground range 5000 at altitude 5000
    assert inc[r, 2] == pytest.approx(math.radians(45.0), abs=1e-6)
    assert inc[0, 2] == pytest.approx(math.atan2(5100.0, 5000.0), abs=1e-6)
    assert n_trunc == 0


def test_incidence_rejects_invalid_geometry():
    g, _ = make_bp_grid({"origin_m": [0.0, 0.0], "spacing_m": [1.0, 1.0], "size": [2, 2]}, EnuFrame())
    with pytest.raises(CalibrationError) as ei:
        compute_incidence_map(g, _ps(z=-10.0))
    assert "incidence outside" in ei.value.detail
    g2, _ = make_bp_grid({"origin_m": [100.0, 0.0], "spacing_m": [1.0, 1.0], "size": [2, 2]}, EnuFrame())
    _, n_trunc = compute_incidence_map(g2, _ps())  # pixels beyond the track end: truncated aperture counted
    assert n_trunc == 4


def test_beta0_sigma0_formula():
    rng = np.random.default_rng(2)
    slc = (rng.standard_normal((6, 7)) + 1j * rng.standard_normal((6, 7))).astype(np.complex64)
    cal = rng.uniform(0.5, 2.0, (6, 7))
    inc = rng.uniform(0.3, 1.2, (6, 7)).astype(np.float32)
    b, s, n = apply_calibration(slc, cal, inc)
    p = np.abs(slc.astype(complex)) ** 2
    assert np.allclose(b, 10 * np.log10(p / cal), atol=1e-4)
    assert np.allclose(s, 10 * np.log10(p / cal * np.sin(inc.astype(float))), atol=1e-4)
    assert b.dtype == np.float32 and n == 0
    with pytest.raises(CalibrationError):
        apply_calibration(slc, cal[:5], inc)
    bad = slc.copy()
    bad[0, 0] = np.nan
    with pytest.raises(CalibrationError):
        apply_calibration(bad, cal, inc)


def test_db_floor_counted():
    slc = np.zeros((3, 4), np.complex64)
    slc[0, 0] = 1.0
    b, s, n = apply_calibration(slc, np.ones((3, 4)), np.full((3, 4), 0.5, np.float32))
    assert n == 11 and np.all(b[slc == 0] == -200.0) and b[0, 0] == pytest.approx(0.0)


def test_assemble_geo_tie_points_shape():
    cfg = geom0_config("X", grid_cells=(40, 40), extra={"frame": {"lat0_deg": 36.0, "lon0_deg": 127.0},
                                                        "platform": {"n_pulses": 140}})
    ch = run_chain(cfg, "slc")
    cal = calibrate_slc(ch["slc"], ch["ps"], ch["vc"])
    ny, nx = ch["slc"].grid.shape
    assert cal.geo.lat_deg.shape == (math.ceil(ny / 32) + 1, math.ceil(nx / 32) + 1)
    from radarsim.calibration import convert_enu_geodetic
    g = ch["slc"].grid
    p00 = convert_enu_geodetic(np.array([[g.x_m[0], g.y_m[0], 0.0]]), g.frame, "to_geodetic")[0]
    assert cal.geo.lat_deg[0, 0] == pytest.approx(p00[0], abs=1e-12) and cal.geo.lon_deg[0, 0] == pytest.approx(p00[1])
    assert cal.cal_map.shape == (ny, nx) and np.all(cal.cal_map > 0)
    assert cal.cal_derivation["tie_interp_error_db"] <= 0.01
    small = run_chain(geom0_config("X", grid_cells=(1, 1), extra={"platform": {"n_pulses": 140}}), "slc")
    c2 = calibrate_slc(small["slc"], small["ps"], small["vc"])
    assert c2.geo.lat_deg.shape == (2, 2)


def test_assemble_warns_on_floor():
    ch = run_chain(geom0_config("X", grid_cells=(6, 6), targets=[], extra={"platform": {"n_pulses": 140}}), "slc")
    log = RunLog()
    cal = calibrate_slc(ch["slc"], ch["ps"], ch["vc"], None, log)
    assert log.has("DB_FLOOR_APPLIED") and np.all(np.asarray(cal.sigma0_db) == -200.0)


def test_calibration_map_on_grid_with_few_tie_columns():
    """UF-06-02: a narrow grid (2 tie columns, many tie rows) fits the K_g spline with per-axis degrees
    (rows: min(3, n_rows-1), cols: min(3, n_cols-1)) instead of failing in the spline fit."""
    cfg = geom0_config("X", grid_cells=(40, 6), noise=False, az_window="hamming", range_window="hamming",
                       products=("raw", "slc", "sigma0_db"))
    ch = run_chain(cfg, "slc")
    ny, nx = ch["slc"].slc.shape
    assert nx <= 32 < ny  # one tie step spans all columns
    cal = calibrate_slc(ch["slc"], ch["ps"], ch["vc"], None, RunLog())
    assert cal.sigma0_db.shape == (ny, nx) and np.all(np.isfinite(cal.sigma0_db))


def test_kg_at_points_chunking_is_bit_identical(monkeypatch):
    """UF-06-02: K_g is evaluated in point chunks of bounded size (pulses x points); per-point sums over
    pulses are unchanged, so any chunk size gives the same bytes."""
    import radarsim.calibration.calibrate as C
    cfg = geom0_config("X", grid_cells=(8, 8), noise=False, products=("raw", "slc"))
    ch = run_chain(cfg, "slc")
    vc, ps, s = ch["vc"], ch["ps"], ch["slc"]
    g = s.grid
    pts = np.array([[x, y, 0.0] for y in g.y_m[::3] for x in g.x_m[::3]])
    args = (ps, vc, s.az_window, vc.derived.processed_aperture_rad, 1.0)
    ref = C.kg_at_points(pts, *args)
    monkeypatch.setattr(C, "KG_CHUNK_ELEMS", ps.n_pulses * 7)  # 7 points per chunk
    assert C.kg_at_points(pts, *args).tobytes() == ref.tobytes()
    assert ref.shape == (pts.shape[0],) and np.all(ref > 0)


def test_kg_and_incidence_threads_are_bit_identical():
    """UF-06-01/02: CPU threads split points (K_g) and row tiles (incidence); results do not depend on the
    number of threads."""
    import radarsim.calibration.calibrate as C
    cfg = geom0_config("X", grid_cells=(10, 10), noise=False, products=("raw", "slc"))
    ch = run_chain(cfg, "slc")
    vc, ps, s = ch["vc"], ch["ps"], ch["slc"]
    g = s.grid
    pts = np.array([[x, y, 0.0] for y in g.y_m for x in g.x_m])
    args = (ps, vc, s.az_window, vc.derived.processed_aperture_rad, 1.0)
    k1 = C.kg_at_points(pts, *args, workers=1)
    k4 = C.kg_at_points(pts, *args, workers=4)
    assert k1.tobytes() == k4.tobytes()
    i1, n1 = compute_incidence_map(g, ps, tile_rows=4, workers=1)
    i4, n4 = compute_incidence_map(g, ps, tile_rows=4, workers=4)
    assert i1.tobytes() == i4.tobytes() and n1 == n4
