"""UF-09-02 select_backend."""
import sys
import types

import numpy as np
import pytest

from radarsim.errors import BackendError
from radarsim.runner import select_backend


def test_auto_selects_gpu_when_probe_passes(monkeypatch):
    fake = types.ModuleType("cupy")
    monkeypatch.setitem(sys.modules, "cupy", fake)  # stand-in module; the probe result decides
    b, used, reason = select_backend("auto", "allow", lambda: True)
    assert (b.kind, used, reason) == ("gpu", "gpu", None) and b.xp is fake
    b, used, reason = select_backend("auto", "allow", lambda: False)
    assert (b.kind, used) == ("cpu", "cpu") and "probe failed" in reason
    called = []
    b, used, reason = select_backend("cpu", "forbid", lambda: called.append(1) or True)
    assert used == "cpu" and reason is None and called == []  # cpu request never probes


def test_gpu_forbid_raises_without_device():
    with pytest.raises(BackendError) as ei:
        select_backend("gpu", "forbid", lambda: False)
    assert ei.value.requested == "gpu"
    with pytest.raises(BackendError):
        select_backend("gpu", "forbid", lambda: True, frozenset({"cpu"}))  # method is cpu-only


def test_fallback_recorded_with_warning(tmp_path):
    b, used, reason = select_backend("gpu", "allow", lambda: False)
    assert used == "cpu" and b.xp is np and reason
    from radarsim.runner import run_scenario
    from radarsim.scenarios import geom0_config
    from radarsim.signal.registry import register_raw_synthesizer, unregister_raw_synthesizer
    from radarsim.signal.synth_impulse_fft import ImpulseFftSynthesizer

    class GpuCapable(ImpulseFftSynthesizer):  # built-in methods are CPU-only; a GPU-capable stand-in
        name = "test_gpu_capable"
        supported_backends = frozenset({"cpu", "gpu"})
    register_raw_synthesizer(GpuCapable)
    try:
        cfg = geom0_config("X", grid_cells=(4, 4), products=("slc",), method="test_gpu_capable",
                           extra={"platform": {"n_pulses": 140}})
        res = run_scenario(cfg, output_dir=tmp_path / "r", options={"backend": "gpu", "gpu_fallback": "allow",
                                                                      "device_probe": lambda: False})
    finally:
        unregister_raw_synthesizer("test_gpu_capable")
    assert res.backend_used == "cpu" and any(c == "GPU_FALLBACK" for c, _ in res.warnings)
    import json
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    assert md["backend_used"] == "cpu" and any(w[0] == "GPU_FALLBACK" for w in md["warnings"])


def test_invalid_backend_choice_rejected():
    from radarsim.errors import ConfigError
    with pytest.raises(ConfigError) as ei:
        select_backend("tpu", "allow", lambda: True)
    assert (ei.value.key, ei.value.violated_rule) == ("run.backend", "invalid_choice")
