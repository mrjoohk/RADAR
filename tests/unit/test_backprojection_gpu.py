"""UF-05-07/08 GPU path: pixel-parallel BP equals the CPU path and is bit-identical across runs and pulse blocks.

Without a working CuPy device these tests are reported as SKIPPED (never as a pass)."""
import numpy as np
import pytest

from radarsim.imaging import form_slc
from radarsim.runner import probe_gpu
from radarsim.scenarios import geom0_config
from radarsim.testing import CPU, run_chain
from radarsim.types import BackendHandle

pytestmark = pytest.mark.gpu


def _gpu():
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: GPU BP not exercised (not counted as a pass)")
    import cupy as cp
    return BackendHandle("gpu", cp)


def _rel(a, b):
    a, b = a.astype(np.complex128), b.astype(np.complex128)
    return np.linalg.norm(a - b) / np.linalg.norm(b)


@pytest.mark.parametrize("delay_model, window, mode", [("stop_and_go", "uniform", "truth"),
                                                        ("exact", "taylor", "truth"),
                                                        ("exact", "hamming", "fast")])
def test_gpu_form_slc_matches_cpu(delay_model, window, mode):
    """Given raw (truth) or rc (fast) echoes, both delay models and cosine-series windows,
    When BP runs on CPU and GPU, Then slc agrees to <= 1e-9 relative and the metadata fields are equal."""
    gpu = _gpu()
    pts = [{"id": f"p{i}", "kind": "point", "position_m": [x, y, 0.0], "sigma_m2": 1.0}
           for i, (x, y) in enumerate([(0.0, 0.0), (-3.0, 1.5), (4.0, -2.0)])]
    extra = {"platform": {"n_pulses": 90}, "processing": {"delay_model": delay_model, "pulse_block": 32}}
    products = ("slc",) if mode == "fast" else ("raw", "slc")
    cfg = geom0_config("X", grid_cells=(10, 10), targets=pts, mode=mode, az_window=window, range_window=window,
                       products=products, extra=extra)
    ch = run_chain(cfg, "echo")
    a = form_slc(ch["echo"], ch["ps"], ch["vc"], CPU)
    b = form_slc(ch["echo"], ch["ps"], ch["vc"], gpu)
    assert ch["echo"].kind == ("rc" if mode == "fast" else "raw")
    assert a.processing_delay_model == b.processing_delay_model == delay_model
    assert a.bp_backend == "cpu" and b.bp_backend == "gpu"
    assert b.slc.dtype == np.complex64 and b.slc.shape == a.slc.shape
    assert _rel(b.slc, a.slc) <= 1e-9
    assert b.range_gain == a.range_gain and b.upsample == a.upsample


def test_gpu_form_slc_bit_identical_across_runs_and_pulse_blocks():
    """REQ-023: GPU BP accumulates each pixel over pulses in ascending order in one thread (no atomics),
    so repeated runs and different pulse blocks give the same bytes."""
    gpu = _gpu()
    surface = [{"id": "s", "kind": "surface", "polygon_m": [[-30, -8], [30, -8], [30, 8], [-30, 8]],
                "sigma0_db": -10.0}]
    cfg = geom0_config("C", grid_cells=(14, 14), targets=surface, noise=True, seed=5,
                       extra={"platform": {"n_pulses": 120}})
    ch = run_chain(cfg, "echo")
    imgs = [form_slc(ch["echo"], ch["ps"], ch["vc"], gpu, pulse_block=pb) for pb in (64, 64, 7, 120)]
    assert all(i.bp_backend == "gpu" for i in imgs)
    assert len({i.slc.tobytes() for i in imgs}) == 1


def test_gpu_window_centre_array_matches_cpu():
    """P2-1 (UF-05-07): Given the crab scene with per-pixel beam-centre windows, When imaged on the GPU (per-pixel
    centre kernel) and the CPU, Then ||SLC_gpu - SLC_cpu|| / ||SLC_cpu|| <= 1e-4 and two GPU runs are bit identical."""
    import sys
    from pathlib import Path
    gpu = _gpu()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from p21_support import flight_config, level_plan
    ch = run_chain(flight_config(level_plan(wind={"speed_mps": 5.234, "from_deg": 0.0}), af=0.5, half=4.0), "echo")
    c = form_slc(ch["echo"], ch["ps"], ch["vc"], CPU).slc
    g1 = form_slc(ch["echo"], ch["ps"], ch["vc"], gpu).slc
    g2 = form_slc(ch["echo"], ch["ps"], ch["vc"], gpu).slc
    assert _rel(g1, c) <= 1e-4 and g1.tobytes() == g2.tobytes()


def test_gpu_atmosphere_compensation_matches_cpu():
    """P2-2 (UF-05-07 GPU): compensated BP on the GPU equals the CPU within 1e-9 (stop_and_go and exact)."""
    gpu = _gpu()
    for dm in ("stop_and_go", "exact"):
        cfg = geom0_config("X", grid_cells=(16, 16))
        cfg["frame"] = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
        cfg["scene"]["atmosphere"] = {"refractivity": {}, "gases": {}}
        cfg["processing"]["atmosphere_compensation"] = True
        cfg["processing"]["delay_model"] = dm
        ch = run_chain(cfg, "raw")
        a = form_slc(ch["echo"], ch["ps"], ch["vc"], CPU).slc
        b = form_slc(ch["echo"], ch["ps"], ch["vc"], gpu).slc
        assert _rel(b, a) <= 1e-9, dm


def test_gpu_atmosphere_compensation_with_sag_matches_cpu():
    """P2-2 (UF-05-07 GPU, Q-67): on the curved ATM0F scene (exact delay model) the compensating kernel adds the same
    first-order sag term as the CPU: SLC within 1e-9."""
    import sys
    from pathlib import Path
    gpu = _gpu()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import p22_support as s
    ch = run_chain(s.atm0f_config(True), "raw")
    a = form_slc(ch["echo"], ch["ps"], ch["vc"], CPU).slc
    b = form_slc(ch["echo"], ch["ps"], ch["vc"], gpu).slc
    assert _rel(b, a) <= 1e-9
