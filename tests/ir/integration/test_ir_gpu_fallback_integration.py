"""A GPU stage that fails mid-run (UF-11-05: rerun on the CPU if allowed, propagate if forbidden)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import small_run_config  # noqa: E402

from radarsim.trace import traced

from irsim.errors import BackendError, RadiometryError, RenderError
from irsim.render import view
from irsim.runner import run as run_mod
from irsim.runner.run import run_ir_scenario

pytest.importorskip("cupy")            # select_backend imports CuPy once the (faked) probe succeeds


def _fail_gpu_raster(monkeypatch, make_error, on_call=1):
    """Run every raster on the CPU, but raise on the given GPU request."""
    real = view.rasterize
    seen = {"n": 0}
    as_gpu = traced("irsim.render.rasterize_gpu")(real)

    def fake(tris, w, h, backend_kind="cpu"):
        if backend_kind == "gpu":
            seen["n"] += 1
            if seen["n"] >= on_call:
                raise make_error()
            return as_gpu(tris, w, h, "cpu")       # leaves a "rasterize_gpu" entry in the trace
        return real(tris, w, h, "cpu")

    monkeypatch.setattr(view, "rasterize", fake)
    return seen


def _oom():
    import cupy as cp
    return cp.cuda.memory.OutOfMemoryError(1 << 34, 1 << 33)


ERRORS = {
    "kernel": lambda: BackendError("gpu", "gpu", "raster kernel failed"),
    "render_oom": lambda: RenderError("gpu_oom", "simulated"),
    "cupy_oom": _oom,
}


@pytest.mark.parametrize("kind", sorted(ERRORS))
def test_gpu_stage_failure_reruns_on_cpu(tmp_path, monkeypatch, kind):
    cfg = small_run_config(tmp_path, n_frames=2, seed=7)
    cfg["scene"]["objects"] = []                # EMPTY_SCENE is warned early, before the GPU stage fails
    cfg["run"]["backend"] = "gpu"
    ref = run_ir_scenario(cfg, tmp_path / "ref", backend="cpu")
    seen = _fail_gpu_raster(monkeypatch, ERRORS[kind], on_call=2)
    # frame 0 is already written to <out>.partial when a later frame fails
    monkeypatch.setattr(view, "build_shadow_map", _cpu_shadow(view.build_shadow_map))
    monkeypatch.setattr(run_mod, "run_sensor", _host_sensor(run_mod.run_sensor))
    r = run_ir_scenario(cfg, tmp_path / "out", device_probe=lambda: True)
    assert seen["n"] >= 2
    assert r.backend_used == "cpu"
    codes = [c for c, _ in r.warnings]
    assert codes.count("GPU_FALLBACK") == 1
    # warnings of the abandoned GPU attempt are not repeated
    assert sorted(c for c in codes if c != "GPU_FALLBACK") == sorted(c for c, _ in ref.warnings)
    meta = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    meta_ref = json.loads(ref.bundle.metadata_path.read_text(encoding="utf-8"))
    assert meta["backend_used"] == "cpu"
    # traceability lists only what produced the outputs, and the outputs equal a plain CPU run
    assert [m["module"] for m in meta["model_assumptions"]] == [m["module"] for m in meta_ref["model_assumptions"]]
    assert {a["name"]: a["sha256"] for a in meta["arrays"]} == {a["name"]: a["sha256"] for a in meta_ref["arrays"]}
    assert not list(tmp_path.glob("*.partial"))


def test_gpu_stage_failure_propagates_when_forbidden(tmp_path, monkeypatch):
    cfg = small_run_config(tmp_path, n_frames=2)
    cfg["run"] = {**cfg["run"], "backend": "gpu", "gpu_fallback": "forbid"}
    _fail_gpu_raster(monkeypatch, ERRORS["kernel"])
    with pytest.raises(BackendError):
        run_ir_scenario(cfg, tmp_path / "out", device_probe=lambda: True)
    assert not (tmp_path / "out").exists() and not list(tmp_path.glob("*.partial"))


def test_non_gpu_error_is_not_rerun(tmp_path, monkeypatch):
    """A physics or input error would fail on the CPU too, so it must not be masked as a GPU problem."""
    cfg = small_run_config(tmp_path, n_frames=1)
    calls = {"n": 0}

    def boom(*a, **k):
        calls["n"] += 1
        raise RadiometryError("negative_radiance", "simulated")

    monkeypatch.setattr(run_mod, "compute_radiometry", boom)
    monkeypatch.setattr(view, "rasterize", _cpu_raster(view.rasterize))
    with pytest.raises(RadiometryError):
        run_ir_scenario(cfg, tmp_path / "out", backend="gpu", device_probe=lambda: True)
    assert calls["n"] == 1
    assert not (tmp_path / "out").exists() and not list(tmp_path.glob("*.partial"))


def _cpu_raster(real):
    return lambda tris, w, h, backend_kind="cpu": real(tris, w, h, "cpu")


def _cpu_shadow(real):
    return lambda mesh, w, pts, texel, backend_kind="cpu", **k: real(mesh, w, pts, texel, "cpu", **k)


def _host_sensor(real):
    """Keep the sensor FFT on the host so only the raster pretends to be a GPU stage."""
    def call(*a, **k):
        a = list(a)
        if len(a) > 11:
            a[11] = np
        return real(*a, **k)
    return call
