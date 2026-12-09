"""CPU vs GPU runs (IR:REQ-018; UF-11-05 chain verification)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import small_run_config  # noqa: E402

from irsim.errors import BackendError
from irsim.runner.run import run_ir_scenario


@pytest.mark.gpu
def test_gpu_cpu_equivalence_tolerances(tmp_path):
    from radarsim.runner import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")
    cfg = small_run_config(tmp_path, n_frames=2, seed=6)
    cpu = run_ir_scenario(cfg, tmp_path / "cpu", backend="cpu").bundle.output_dir
    g = run_ir_scenario(cfg, tmp_path / "gpu", backend="gpu")
    assert g.backend_used == "gpu"
    gpu = g.bundle.output_dir
    for name in ("radiance_ap", "signal_ideal"):
        a, b = np.load(cpu / f"{name}.npy").astype(float), np.load(gpu / f"{name}.npy").astype(float)
        assert np.max(np.abs(a - b) / np.abs(a)) <= 1e-6, name
    d = np.load(cpu / "dn.npy").astype(int) - np.load(gpu / "dn.npy").astype(int)
    assert np.max(np.abs(d)) <= 1 and np.mean(d != 0) <= 1e-4


def test_gpu_unavailable_policy(tmp_path):
    cfg = small_run_config(tmp_path, n_frames=1)
    r = run_ir_scenario(cfg, tmp_path / "fb", backend="gpu", device_probe=lambda: False)
    assert r.backend_used == "cpu" and "GPU_FALLBACK" in [c for c, _ in r.warnings]
    cfg["run"]["gpu_fallback"] = "forbid"
    with pytest.raises(BackendError):
        run_ir_scenario(cfg, tmp_path / "forbid", backend="gpu", device_probe=lambda: False)
    assert not (tmp_path / "forbid").exists() and not (tmp_path / "forbid.partial").exists()
