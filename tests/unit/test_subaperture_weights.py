"""UF-05-10 subaperture_weights, UF-05-11 sub-aperture accumulation (REQ-015).

GPU cases are reported as SKIPPED without a CuPy device (never counted as a pass)."""
import math

import numpy as np
import pytest

from radarsim.errors import ImagingError
from radarsim.imaging import form_slc
from radarsim.imaging.bp import azimuth_weights, backproject_block, subaperture_weights
from radarsim.runner import probe_gpu
from radarsim.scenarios import geom0_config
from radarsim.testing import CPU, run_chain
from radarsim.types import BackendHandle, SubapertureSpec, WindowSpec


def _geom(n=400, R=7000.0, half=0.01):
    psi = np.linspace(-half, half, n)
    pos = np.column_stack([-R * np.tan(psi), np.full(n, R), np.zeros(n)])  # pixel at origin, track along x
    ua = np.tile([1.0, 0.0, 0.0], (n, 1))
    return psi, pos, ua


def test_subaperture_weights_zero_outside_window():
    psi, pos, ua = _geom()
    sub = SubapertureSpec(0.003, 0.004)
    w = subaperture_weights(pos, ua, np.zeros((1, 3)), WindowSpec("uniform"), sub)[:, 0]
    psi_true = np.arcsin(np.clip((-pos[:, 0]) / np.linalg.norm(pos, axis=1), -1, 1))   # ψ as UF-05-05
    inside = np.abs(psi_true - 0.003) <= 0.002
    assert inside.sum() > 50 and np.all(w[inside] == 1.0) and np.all(w[~inside] == 0.0)
    wh = subaperture_weights(pos, ua, np.zeros((1, 3)), WindowSpec("hamming"), sub)[:, 0]
    x = (psi_true[inside] - 0.003) / 0.004 + 0.5
    assert np.allclose(wh[inside], 0.54 - 0.46 * np.cos(2 * np.pi * x), atol=1e-9)
    assert np.all(wh[~inside] == 0.0) and np.all((wh >= 0) & (wh <= 1))
    assert subaperture_weights(pos, ua, np.zeros((0, 3)), WindowSpec("uniform"), sub).shape == (psi.size, 0)


@pytest.mark.parametrize("window", ["uniform", "hamming", "taylor"])
def test_full_width_subaperture_equals_azimuth_weights(window):
    psi, pos, ua = _geom()
    rng = np.random.default_rng(0)
    pix = np.column_stack([rng.uniform(-50, 50, 30), rng.uniform(-50, 50, 30), np.zeros(30)])
    ws = WindowSpec(window, 5 if window == "taylor" else None, -35.0 if window == "taylor" else None)
    a = azimuth_weights(pos, ua, pix, ws, 0.012)
    b = subaperture_weights(pos, ua, pix, ws, SubapertureSpec(0.0, 0.012))
    assert a.tobytes() == b.tobytes()


def test_subaperture_weights_reject_bad_width():
    psi, pos, ua = _geom(10)
    for width in (0.0, -0.001, float("nan"), float("inf")):
        with pytest.raises(ImagingError) as ei:
            subaperture_weights(pos, ua, np.zeros((1, 3)), WindowSpec("uniform"), SubapertureSpec(0.0, width))
        assert ei.value.detail == "invalid subaperture width"


def _sub_cfg(**kw):
    pts = [{"id": f"p{i}", "kind": "point", "position_m": [x, y, 0.0], "sigma_m2": 1.0}
           for i, (x, y) in enumerate([(0.0, 0.0), (-3.0, 1.5), (4.0, -2.0)])]
    extra = {"platform": {"n_pulses": 120}, "processing": {"pulse_block": 32, "tile_pixels": 1024,
                                                            "subaperture": [{"center_deg": -0.1, "width_deg": 0.15},
                                                                            {"center_deg": 0.05, "width_deg": 0.2}]}}
    return geom0_config("X", grid_cells=(30, 12), targets=pts, extra=extra, **kw)


def test_subaperture_accumulator_shape_and_dtype():
    ch = run_chain(_sub_cfg(), "echo")
    img = form_slc(ch["echo"], ch["ps"], ch["vc"], CPU)
    ny, nx = img.slc.shape
    assert img.slc_subaperture.shape == (2, ny, nx) and img.slc_subaperture.dtype == np.complex64
    assert img.subapertures == ch["vc"].derived.subapertures
    assert np.all(np.isfinite(img.slc_subaperture)) and np.any(img.slc_subaperture[0] != 0)
    # a wrongly shaped accumulator is refused
    pos = ch["ps"].pos_m[:4]
    with pytest.raises(ImagingError) as ei:
        backproject_block(np.zeros((4, 64), complex), (0.0, 1e9, 64), pos, ch["ps"].vel_mps[:4], np.zeros((5, 3)),
                          "stop_and_go", 9.65e9, None, np.zeros((4, 5)), np.zeros(5, complex), 4,
                          sub_w=[np.zeros((4, 5))], sub_acc=np.zeros((2, 5), complex))
    assert ei.value.detail == "subaperture accumulator shape"
    # no sub-apertures: no array
    ch0 = run_chain(geom0_config("X", grid_cells=(10, 10), extra={"platform": {"n_pulses": 40}}), "echo")
    assert form_slc(ch0["echo"], ch0["ps"], ch0["vc"], CPU).slc_subaperture is None


@pytest.mark.gpu
def test_subaperture_cpu_gpu_equivalent():
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: GPU sub-aperture BP not exercised (not counted as a pass)")
    import cupy as cp
    ch = run_chain(_sub_cfg(az_window="hamming"), "echo")
    a = form_slc(ch["echo"], ch["ps"], ch["vc"], CPU)
    b = form_slc(ch["echo"], ch["ps"], ch["vc"], BackendHandle("gpu", cp))
    assert b.bp_backend == "gpu" and b.slc_subaperture.shape == a.slc_subaperture.shape
    for l in range(2):
        x, y = b.slc_subaperture[l].astype(complex), a.slc_subaperture[l].astype(complex)
        assert np.linalg.norm(x - y) / np.linalg.norm(y) <= 1e-9
    assert np.linalg.norm(b.slc.astype(complex) - a.slc) / np.linalg.norm(a.slc.astype(complex)) <= 1e-9
    c = form_slc(ch["echo"], ch["ps"], ch["vc"], BackendHandle("gpu", cp))
    assert c.slc_subaperture.tobytes() == b.slc_subaperture.tobytes()


def test_subaperture_centre_relative_to_beam_centre():
    """P2-1 (UF-05-10): with per-pixel psi_c the sub-aperture window is centred on psi_c + center; center 0 and
    width Psi equals the full-aperture beam-centre window with and without psi_c."""
    psi, pos, ua = _geom(half=0.02)
    pix = np.zeros((2, 3))
    pc = np.array([0.0, 0.004])
    s = SubapertureSpec(0.002, 0.004)
    w = subaperture_weights(pos, ua, pix, WindowSpec("uniform"), s, psi_c=pc)
    for j in range(2):
        assert np.array_equal(w[:, j] > 0, np.abs(psi - (pc[j] + 0.002)) <= 0.002)
    full = SubapertureSpec(0.0, 0.01)
    a = subaperture_weights(pos, ua, pix, WindowSpec("hamming"), full, psi_c=pc)
    b = azimuth_weights(pos, ua, pix, WindowSpec("hamming"), 0.01, psi_c=pc)
    assert np.array_equal(a, b)
    assert np.array_equal(subaperture_weights(pos, ua, pix, WindowSpec("hamming"), full),
                          azimuth_weights(pos, ua, pix, WindowSpec("hamming"), 0.01))
