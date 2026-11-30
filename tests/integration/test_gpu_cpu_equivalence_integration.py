"""REQ-023 GPU/CPU equivalence. Without a working CuPy device this test is reported as SKIPPED (never as a pass)."""
import json

import numpy as np
import pytest

from radarsim.runner import probe_gpu, run_scenario
from radarsim.scenarios import geom0_config
from radarsim.signal.registry import lookup_synthesizer, registered_methods


@pytest.mark.gpu
def test_gpu_slc_within_1e4_and_backend_used_gpu(tmp_path):
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: GPU equivalence not exercised (not counted as a pass)")
    gpu_methods = [m for m in registered_methods() if "gpu" in lookup_synthesizer(m).supported_backends]
    if not gpu_methods:
        pytest.skip("no registered synthesis method supports the GPU backend (GPU kernels not implemented)")
    cfg = geom0_config("X", method=gpu_methods[0], grid_cells=(10, 10))
    cpu = run_scenario(cfg, output_dir=tmp_path / "cpu", options={"backend": "cpu"})
    gpu = run_scenario(cfg, output_dir=tmp_path / "gpu", options={"backend": "gpu", "gpu_fallback": "forbid"})
    assert gpu.backend_used == "gpu"
    md = json.loads(gpu.bundle.metadata_path.read_text(encoding="utf-8"))
    assert md["backend_used"] == "gpu"
    a = np.load(tmp_path / "cpu" / "slc.npy").astype(complex)
    b = np.load(tmp_path / "gpu" / "slc.npy").astype(complex)
    assert np.linalg.norm(b - a) / np.linalg.norm(a) <= 1e-4
