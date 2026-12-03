"""UF-09-04 profile_stage."""
import numpy as np
import pytest

from radarsim.runner import profile_stage
from radarsim.types import BackendHandle

CPU = BackendHandle("cpu", np)


def test_stage_record_fields_filled():
    recs = []
    out, rec = profile_stage("bp", lambda: np.ones(2_000_000).sum(), CPU, True, recs)
    assert out == 2_000_000.0 and recs == [rec]
    assert rec.stage == "bp" and rec.wall_s >= 0 and rec.peak_host_mem_b >= 16_000_000
    assert rec.peak_device_mem_b is None and rec.backend_used == "cpu" and rec.status == "ok"
    out2, rec2 = profile_stage("bp", lambda: 5, CPU, False)
    assert out2 == 5 and rec2 is None


def test_stage_record_on_exception():
    recs = []

    def bad():
        raise RuntimeError("stage failed")
    with pytest.raises(RuntimeError):
        profile_stage("raw", bad, CPU, True, recs)
    assert len(recs) == 1 and recs[0].status == "error" and recs[0].stage == "raw"


def test_peak_process_memory_is_measured():
    """REQ-024: the process peak working set is a real measurement (it was 0 on Windows before the fix)."""
    from radarsim.runner.core import _peak_rss
    a = np.ones(8_000_000)  # 64 MB held while measuring
    peak = _peak_rss()
    assert a.sum() == 8_000_000.0
    assert peak >= a.nbytes
