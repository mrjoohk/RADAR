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


# ---------------------------------------------------------------- P2-1 (2026-12-18)
def test_incidence_from_ellipsoid_normal():
    """UF-06-01: Given pixels at the frame origin and 8 km north, When theta_i is taken from the ellipsoid normal,
    Then the origin pixel keeps its flat theta_i (1e-12 rad) and the 8 km pixel changes by about 8000 / R."""
    ps = _ps(z=5000.0)
    ps = dataclasses.replace(ps, pos_m=ps.pos_m + np.array([0.0, 8000.0, 0.0]))
    fr = EnuFrame(37.5, 127.0, 0.0)
    g0, _ = make_bp_grid({"origin_m": [-1.0, -1.0], "spacing_m": [1.0, 1.0], "size": [3, 3], "z_m": 0.0}, fr)
    g8, _ = make_bp_grid({"origin_m": [-1.0, 3999.0], "spacing_m": [1.0, 1.0], "size": [3, 3], "z_m": 0.0}, fr)
    a, _ = compute_incidence_map(g0, ps)
    b, _ = compute_incidence_map(g0, ps, ellipsoid_normal=True)
    assert abs(float(a[1, 1]) - float(b[1, 1])) <= 1e-7          # float32 map; the origin normal is the frame z
    c, _ = compute_incidence_map(g8, ps)
    d, _ = compute_incidence_map(g8, ps, ellipsoid_normal=True)
    tilt = 4000.0 / 6.36e6
    assert abs(abs(float(c[1, 1]) - float(d[1, 1])) / tilt - 1.0) < 0.05


def test_cal_map_uses_axes_and_beam_centre_window():
    """UF-06-02: Given the crab scene (squint +2.1 deg, processed aperture 0.4 deg), When K_g is evaluated with the
    pulse axes and the beam-centre window, Then it is within 0.5 dB of the no-wind LEVEL0 K_g at the same point and
    more than 10 dB above the K_g that keeps the beam-centre window but takes the gain from the velocity (A9)
    frame, whose beam is not squinted (so the axes are really used)."""
    import sys
    from pathlib import Path
    from radarsim.calibration.calibrate import kg_at_points
    from radarsim.windows import window_from_values
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p21_support import flight_config, level_plan
    out = {}
    for tag, plan in (("crab", level_plan(wind={"speed_mps": 5.234, "from_deg": 0.0})), ("level", level_plan())):
        ch = run_chain(flight_config(plan, af=0.5, half=4.0), "scene")
        ps, vc = ch["ps"], ch["vc"]
        aw = window_from_values("uniform", 5, -35.0)
        pts = np.array([[0.0, 0.0, 0.0]])
        out[tag] = kg_at_points(pts, ps, vc, aw, vc.derived.processed_aperture_rad, 1.0)[0]
        if tag == "crab":
            out["zero"] = kg_at_points(pts, dataclasses.replace(ps, antenna_axes=None), vc, aw,
                                       vc.derived.processed_aperture_rad, 1.0)[0]
    assert abs(10 * np.log10(out["crab"] / out["level"])) <= 0.5
    assert 10 * np.log10(out["crab"] / out["zero"]) > 10.0


# ------------------------------------------------------------------ P2-2 (2026-12-21, UF-06-02)
def _atm1s_small(comp, atm=True):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import p22_support as s
    return s.atm1s_config("VV", comp, atmosphere=atm, side_m=40.0)


def test_kg_includes_round_trip_attenuation_when_compensated():
    """Guard rail: with compensation K_g is the vacuum K_g times about 10^(-(A_tx + A_rx)/10) (ATM1 VV round trip
    about 1.57 dB); without compensation the map is the vacuum map bit for bit; cal_derivation records it."""
    vac = run_chain(_atm1s_small(None, atm=False))["cal"]
    on = run_chain(_atm1s_small(True))["cal"]
    off = run_chain(_atm1s_small(False))["cal"]
    ratio_db = 10 * np.log10(on.cal_map / vac.cal_map)
    assert np.all(np.abs(ratio_db + 1.566) < 0.03), (ratio_db.min(), ratio_db.max())
    assert off.cal_map.tobytes() == vac.cal_map.tobytes()
    a = on.cal_derivation["atmosphere"]
    assert a["compensated"] and 1.5 < a["round_trip_db_min"] <= a["round_trip_db_max"] < 1.65
    assert off.cal_derivation["atmosphere"] == {"compensated": False}


def test_gpu_kg_atmosphere_matches_cpu():
    """Guard rail: the compensated K_g runs on the host for both backends (P2-1 precedent), so the GPU run gives
    the CPU map."""
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: GPU calibration not exercised (not counted as a pass)")
    a = run_chain(_atm1s_small(True))["cal"].cal_map
    b = run_chain(_atm1s_small(True), backend="gpu")["cal"].cal_map
    assert np.max(np.abs(b / a - 1)) <= 1e-9
