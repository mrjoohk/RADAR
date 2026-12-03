"""UF-06-01/02/05 GPU path: incidence map and K_g on the GPU equal the CPU path, and repeated GPU runs give the
same bytes (one thread per pixel, pulses in ascending order, no atomics).

Without a working CuPy device these tests are reported as SKIPPED (never as a pass)."""
import numpy as np
import pytest

from radarsim.calibration import calibrate_slc, compute_incidence_map
from radarsim.calibration import calibrate as C
from radarsim.errors import RunLog
from radarsim.runner import probe_gpu
from radarsim.scenarios import geom0_config
from radarsim.testing import CPU, run_chain
from radarsim.types import BackendHandle

pytestmark = pytest.mark.gpu


def _gpu():
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: GPU calibration not exercised (not counted as a pass)")
    import cupy as cp
    return BackendHandle("gpu", cp)


def _chain(window):
    cfg = geom0_config("X", grid_cells=(12, 12), noise=False, az_window=window, range_window=window,
                       products=("raw", "slc", "sigma0_db"), extra={"platform": {"n_pulses": 160}})
    return run_chain(cfg, "slc")


@pytest.mark.parametrize("window", ["uniform", "taylor"])
def test_gpu_incidence_and_kg_match_cpu(window):
    """Given grid pixels and a platform track, When incidence and K_g run on CPU and GPU,
    Then incidence agrees to <= 1e-6 rad, the truncation count is equal and K_g agrees to <= 1e-9 relative."""
    gpu = _gpu()
    ch = _chain(window)
    s, ps, vc = ch["slc"], ch["ps"], ch["vc"]
    inc_c, nt_c = compute_incidence_map(s.grid, ps)
    inc_g, nt_g = compute_incidence_map(s.grid, ps, backend=gpu)
    assert inc_g.dtype == np.float32 and inc_g.shape == inc_c.shape and nt_g == nt_c
    assert np.max(np.abs(inc_g.astype(np.float64) - inc_c)) <= 1e-6
    g = s.grid
    pts = np.array([[x, y, 0.0] for y in g.y_m for x in g.x_m])
    args = (ps, vc, s.az_window, vc.derived.processed_aperture_rad, 1.0)
    kc = C.kg_at_points(pts, *args)
    kg = C.kg_at_points(pts, *args, backend=gpu)
    assert kg.shape == kc.shape and kg.dtype == np.float64
    assert np.max(np.abs(kg - kc) / kc) <= 1e-9


def test_gpu_calibrate_slc_matches_cpu_and_is_bit_identical_across_runs():
    """REQ-023: calibrate_slc on the GPU gives the CPU cal_map to <= 1e-9 relative (sigma0 to <= 1e-4 dB)
    and two GPU runs give the same bytes; the derivation records the backend."""
    gpu = _gpu()
    ch = _chain("uniform")
    s, ps, vc = ch["slc"], ch["ps"], ch["vc"]
    a = calibrate_slc(s, ps, vc, None, RunLog())
    b1 = calibrate_slc(s, ps, vc, None, RunLog(), backend=gpu)
    b2 = calibrate_slc(s, ps, vc, None, RunLog(), backend=gpu)
    assert a.cal_derivation["calibration_backend"] == "cpu" and b1.cal_derivation["calibration_backend"] == "gpu"
    assert np.max(np.abs(b1.cal_map - a.cal_map) / a.cal_map) <= 1e-9
    assert np.max(np.abs(b1.sigma0_db.astype(np.float64) - a.sigma0_db)) <= 1e-4
    assert b1.cal_map.tobytes() == b2.cal_map.tobytes() and b1.sigma0_db.tobytes() == b2.sigma0_db.tobytes()
    assert b1.incidence_rad.tobytes() == b2.incidence_rad.tobytes()


def test_cpu_backend_handle_is_the_default():
    """The CPU handle and the default (no backend) are the same path: identical bytes."""
    ch = _chain("hamming")
    s, ps, vc = ch["slc"], ch["ps"], ch["vc"]
    a = calibrate_slc(s, ps, vc, None, RunLog())
    b = calibrate_slc(s, ps, vc, None, RunLog(), backend=CPU)
    assert a.cal_map.tobytes() == b.cal_map.tobytes()
