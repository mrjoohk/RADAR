"""REQ-010 E2E: fast mode produces rc / slc / sigma0 without raw; a raw request is rejected."""
import json

import numpy as np
import pytest

from radarsim.errors import ConfigError
from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config


def test_fast_mode_produces_rc_slc_without_raw(tmp_path):
    cfg = geom0_config("C", mode="fast", noise=True, products=("rc", "slc", "beta0_db", "sigma0_db"),
                       grid_cells=(20.5, 20.5))
    res = run_scenario(cfg, output_dir=tmp_path / "fast")
    files = {p.name for p in (tmp_path / "fast").iterdir()}
    assert "raw.npy" not in files and {"rc.npy", "slc.npy", "sigma0_db.npy", "metadata.json"} <= files
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    assert md["mode"] == "fast" and md["fast_time"]["kind"] == "rc" and "synthesis" not in md
    assert md["range_compression"]["convention"] == "fast_ideal"
    rc = np.load(tmp_path / "fast" / "rc.npy")
    assert rc.dtype == np.complex64 and list(rc.shape) == md["products"]["rc"]["shape"]
    slc = np.load(tmp_path / "fast" / "slc.npy")
    i = np.unravel_index(np.argmax(np.abs(slc)), slc.shape)
    assert abs(i[0] - slc.shape[0] // 2) <= 1 and abs(i[1] - slc.shape[1] // 2) <= 1  # target focused at the centre
    with pytest.raises(ConfigError) as ei:
        run_scenario(geom0_config("C", mode="fast", products=("raw", "slc")), output_dir=tmp_path / "bad")
    assert (ei.value.key, ei.value.violated_rule) == ("output.products", "raw unavailable in fast mode")
    assert not (tmp_path / "bad").exists() or not any((tmp_path / "bad").iterdir())
