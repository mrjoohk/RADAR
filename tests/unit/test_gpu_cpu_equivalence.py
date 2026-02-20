"""GPU/CPU Equivalence Tests.

Verifies that GPU and CPU paths produce equivalent results
for raw echo generation and backprojection.
Tolerance: max relative error < 1e-4.
"""
import numpy as np
import pytest
from sar_imaging.data_contracts import RadarMeta, PlatformMeta, Scatterers, BPGrid
from sar_imaging.scene.platform import generate_stripmap_trajectory
from sar_imaging.uf.uf28_raw_echo import generate_raw_echo
from sar_imaging.uf.uf27_streaming_bp import backproject_full
from sar_imaging.uf.uf22_enu import create_bp_grid
from sar_imaging.cuda.gpu_backend import is_gpu_available


def _make_test_setup():
    """Create a small test scene for equivalence testing."""
    radar = RadarMeta(fc=9.65e9, bandwidth=300e6, prf=500.0, tp=10e-6)
    platform = generate_stripmap_trajectory(
        altitude=5000.0, velocity=100.0, look_angle_deg=45.0,
        num_pulses=32, prf=500.0)

    # A few point targets at known positions
    positions = np.array([
        [0.0, 0.0, 0.0],
        [10.0, 5.0, 0.0],
        [-5.0, 3.0, 0.0],
    ], dtype=np.float64)
    rcs = np.array([100.0, 50.0, 75.0], dtype=np.float32)

    scat = Scatterers(
        sx=positions[:, 0].astype(np.float32),
        sy=positions[:, 1].astype(np.float32),
        sz=positions[:, 2].astype(np.float32),
        s_rcs=rcs,
    )
    bp_grid = create_bp_grid(-20, 20, -20, 20, spacing=2.0)
    return scat, platform, radar, bp_grid


@pytest.mark.skipif(not is_gpu_available(), reason="GPU not available")
def test_raw_echo_gpu_cpu_equivalence():
    """Raw echo: GPU and CPU results should match within tolerance."""
    scat, platform, radar, _ = _make_test_setup()

    # CPU path
    raw_cpu, tau_cpu = generate_raw_echo(scat, platform, radar, use_gpu=False)

    # GPU path
    raw_gpu, tau_gpu = generate_raw_echo(scat, platform, radar, use_gpu=True)

    # Compare tau axes
    np.testing.assert_allclose(tau_cpu, tau_gpu, rtol=1e-10,
                                err_msg="tau axes should be identical")

    # Compare raw echo data
    cpu_energy = np.sum(np.abs(raw_cpu) ** 2)
    gpu_energy = np.sum(np.abs(raw_gpu) ** 2)

    assert cpu_energy > 1e-10, "CPU raw echo energy should be non-zero"
    assert gpu_energy > 1e-10, "GPU raw echo energy should be non-zero"

    # Normalize and compare
    max_val = max(np.max(np.abs(raw_cpu)), np.max(np.abs(raw_gpu)))
    if max_val > 0:
        diff = np.max(np.abs(raw_cpu - raw_gpu)) / max_val
        assert diff < 1e-4, \
            f"Raw echo GPU/CPU max relative diff = {diff:.2e}, expected < 1e-4"


@pytest.mark.skipif(not is_gpu_available(), reason="GPU not available")
def test_bp_gpu_cpu_equivalence():
    """Backprojection: GPU and CPU results should match within tolerance."""
    scat, platform, radar, bp_grid = _make_test_setup()

    # Generate raw echo (use CPU for determinism)
    raw, tau_axis = generate_raw_echo(scat, platform, radar, use_gpu=False)

    # CPU BP
    image_cpu = backproject_full(raw, tau_axis, platform, radar, bp_grid, use_gpu=False)

    # GPU BP
    image_gpu = backproject_full(raw, tau_axis, platform, radar, bp_grid, use_gpu=True)

    # Compare
    cpu_peak = np.max(np.abs(image_cpu))
    gpu_peak = np.max(np.abs(image_gpu))

    assert cpu_peak > 1e-10, "CPU BP image should have non-zero peak"
    assert gpu_peak > 1e-10, "GPU BP image should have non-zero peak"

    max_val = max(cpu_peak, gpu_peak)
    if max_val > 0:
        diff = np.max(np.abs(image_cpu - image_gpu)) / max_val
        assert diff < 1e-4, \
            f"BP GPU/CPU max relative diff = {diff:.2e}, expected < 1e-4"
