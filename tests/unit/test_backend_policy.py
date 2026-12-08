"""GPU-first backend choice for tests and studies (radarsim.testing.preferred_backend, run_chain backend)."""
import numpy as np
import pytest

import radarsim.testing as T
from radarsim.scenarios import geom0_config


def test_preferred_backend_is_gpu_when_device_answers(monkeypatch):
    monkeypatch.delenv(T.TEST_BACKEND_ENV, raising=False)
    monkeypatch.setattr(T, "_gpu_available", lambda: True)
    assert T.preferred_backend() == "gpu"


def test_preferred_backend_falls_back_to_cpu_without_device(monkeypatch):
    monkeypatch.setenv(T.TEST_BACKEND_ENV, "auto")
    monkeypatch.setattr(T, "_gpu_available", lambda: False)
    assert T.preferred_backend() == "cpu"


def test_preferred_backend_env_cpu_pins_cpu_even_with_device(monkeypatch):
    monkeypatch.setenv(T.TEST_BACKEND_ENV, "CPU")
    monkeypatch.setattr(T, "_gpu_available", lambda: True)
    assert T.preferred_backend() == "cpu"


def test_preferred_backend_env_gpu_without_device_raises(monkeypatch):
    monkeypatch.setenv(T.TEST_BACKEND_ENV, "gpu")
    monkeypatch.setattr(T, "_gpu_available", lambda: False)
    with pytest.raises(RuntimeError):
        T.preferred_backend()


def test_preferred_backend_rejects_unknown_value(monkeypatch):
    monkeypatch.setenv(T.TEST_BACKEND_ENV, "tpu")
    with pytest.raises(ValueError):
        T.preferred_backend()


def test_backend_handle_rejects_unknown_kind():
    assert T.backend_handle("cpu") is T.CPU
    with pytest.raises(ValueError):
        T.backend_handle("tpu")


def test_run_chain_fast_mode_stays_on_cpu_when_gpu_requested():
    cfg = geom0_config("X", grid_cells=(12, 12), mode="fast", products=("slc",))
    ch = T.run_chain(cfg, "slc", backend="gpu")
    assert ch["backend"] == "cpu"


@pytest.mark.gpu
def test_run_chain_gpu_matches_cpu_calibrated_image():
    """Given a small point-target X scene, When run_chain runs to calibration on GPU and CPU, Then the backend used
    is recorded and the SLC and sigma0 agree to the REQ-023 GPU/CPU tolerance
    (SLC relative 1e-4; sigma0 within 1e-3 dB)."""
    if not T._gpu_available():
        pytest.skip("no CUDA device")
    cfg = geom0_config("X", grid_cells=(16, 16))
    g = T.run_chain(cfg, "cal", backend="gpu")
    c = T.run_chain(cfg, "cal", backend="cpu")
    assert (g["backend"], c["backend"]) == ("gpu", "cpu")
    a, b = np.asarray(g["slc"].slc), np.asarray(c["slc"].slc)
    assert np.max(np.abs(a - b)) <= 1e-4 * np.max(np.abs(b))
    sa, sb = np.asarray(g["cal"].sigma0_db), np.asarray(c["cal"].sigma0_db)
    fin = np.isfinite(sb)
    assert np.array_equal(fin, np.isfinite(sa)) and np.max(np.abs(sa[fin] - sb[fin])) <= 1e-3   # dB
