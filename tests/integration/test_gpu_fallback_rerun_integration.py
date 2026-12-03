"""UF-09-05 / IF-09 backend policy: a GPU failure in the middle of a run (BackendError from a lower IF).

- gpu_fallback=allow: run_scenario reruns the whole scene on the CPU, backend_used="cpu", a GPU_FALLBACK warning
  names the GPU error, and the products equal a plain CPU run byte for byte.
- the CPU rerun fails too: one gpu_rerun_failed error that carries both messages; no product files are left.
- gpu_fallback=forbid: the BackendError propagates (no silent fallback) and no product files are left.

The failure is injected at the BP stage (IF-05) for the GPU backend only, after GPU raw synthesis has run, so a real
CuPy device is needed. Without one these tests are reported as SKIPPED (never as a pass)."""
import numpy as np
import pytest

import radarsim.imaging as imaging
from radarsim.errors import BackendError, RadarSimError
from radarsim.runner import probe_gpu, run_scenario
from radarsim.scenarios import geom0_config

pytestmark = pytest.mark.gpu

GPU_MSG = "injected GPU kernel failure"
CPU_MSG = "injected CPU failure"


def _cfg():
    return geom0_config("X", grid_cells=(10, 10), noise=True, seed=5, products=("raw", "slc", "sigma0_db"))


def _need_gpu():
    if not probe_gpu():
        pytest.skip("no CuPy GPU device: mid-run GPU failure not exercised (not counted as a pass)")


def _inject(monkeypatch, fail_cpu=False):
    real = imaging.form_slc

    def form_slc(echo, ps, vc, backend, store, log):
        if backend.kind == "gpu":
            raise BackendError("gpu", GPU_MSG)
        if fail_cpu:
            raise RadarSimError("internal", None, CPU_MSG)
        return real(echo, ps, vc, backend, store, log)

    monkeypatch.setattr(imaging, "form_slc", form_slc)


def _product_files(d):
    return sorted(p.name for p in d.rglob("*") if p.is_file()) if d.exists() else []


def test_gpu_failure_mid_run_reruns_on_cpu_with_warning(tmp_path, monkeypatch):
    """Given a GPU run whose BP stage raises BackendError and gpu_fallback=allow,
    When run_scenario runs, Then backend_used is "cpu", one GPU_FALLBACK warning names the GPU error,
    and raw/slc/sigma0_db equal a plain CPU run byte for byte."""
    _need_gpu()
    ref = run_scenario(_cfg(), output_dir=tmp_path / "cpu", options={"backend": "cpu"})
    _inject(monkeypatch)
    res = run_scenario(_cfg(), output_dir=tmp_path / "gpu", options={"backend": "gpu", "gpu_fallback": "allow"})
    assert res.backend_used == "cpu"
    fb = [w for w in res.warnings if w[0] == "GPU_FALLBACK"]
    assert len(fb) == 1 and GPU_MSG in fb[0][1]
    assert not (tmp_path / "gpu" / ".partial").exists()
    for name in ("raw", "slc", "sigma0_db"):
        a = np.load(tmp_path / "cpu" / f"{name}.npy")
        b = np.load(tmp_path / "gpu" / f"{name}.npy")
        assert a.tobytes() == b.tobytes(), name


def test_gpu_failure_then_cpu_rerun_failure_reports_both(tmp_path, monkeypatch):
    """Given the GPU BP stage and the CPU rerun both fail, When run_scenario runs with gpu_fallback=allow,
    Then it raises one gpu_rerun_failed error that names both failures and leaves no product files."""
    _need_gpu()
    _inject(monkeypatch, fail_cpu=True)
    out = tmp_path / "out"
    with pytest.raises(RadarSimError) as ei:
        run_scenario(_cfg(), output_dir=out, options={"backend": "gpu", "gpu_fallback": "allow"})
    assert ei.value.code == "gpu_rerun_failed"
    assert GPU_MSG in ei.value.detail and CPU_MSG in ei.value.detail
    assert _product_files(out) == []


def test_gpu_failure_mid_run_with_forbid_raises(tmp_path, monkeypatch):
    """Given the GPU BP stage raises BackendError and gpu_fallback=forbid, When run_scenario runs,
    Then the BackendError propagates (no CPU rerun) and no product files are left."""
    _need_gpu()
    _inject(monkeypatch)
    out = tmp_path / "out"
    with pytest.raises(BackendError) as ei:
        run_scenario(_cfg(), output_dir=out, options={"backend": "gpu", "gpu_fallback": "forbid"})
    assert GPU_MSG in ei.value.detail
    assert _product_files(out) == []
