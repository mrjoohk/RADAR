"""REQ-024 / REQ-023: raw synthesis is bit-identical for any worker count (parallel pulse tasks)."""
import json

import numpy as np

from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config
from radarsim.signal.contributions import TASK_PULSES, make_pulse_contributions
from radarsim.signal.echo import radar_params
from radarsim.testing import synthesis_setup, synthesize_with


def _cfg(method, workers, noise=False):
    rng = np.random.default_rng(12)
    tg = [{"id": f"s{i}", "kind": "point", "position_m": [float(rng.uniform(-20, 20)), float(rng.uniform(-8, 8)), 0.0],
           "sigma_m2": 1.0} for i in range(30)]
    return geom0_config("X", targets=tg, method=method, noise=noise, grid_cells=(10, 10), seed=5,
                        extra={"platform": {"n_pulses": 4 * TASK_PULSES + 3}, "processing": {"workers": workers}})


def test_raw_bit_identical_for_workers_1_and_8():
    for method in ("impulse_fft", "direct"):
        raws, counts = [], []
        for w in (1, 8):
            vc, ps, sc, wf, ta, src = synthesis_setup(_cfg(method, w))
            assert src.workers == w
            raws.append(synthesize_with(method, {}, vc, ps, sc, wf, ta, src))
            counts.append((src.n_outside_window, src.n_gated_pairs))
        assert raws[0].tobytes() == raws[1].tobytes(), method
        assert counts[0] == counts[1]
        assert np.max(np.abs(raws[0])) > 0


def test_full_chain_raw_and_slc_identical_for_workers_1_and_8(tmp_path):
    md = []
    for w in (1, 8):
        res = run_scenario(_cfg("impulse_fft", w, noise=True), output_dir=tmp_path / f"w{w}", options={"backend": "cpu"})
        md.append(json.loads(res.bundle.metadata_path.read_text(encoding="utf-8")))
    for name in ("raw", "slc"):
        assert md[0]["products"][name]["sha256"] == md[1]["products"][name]["sha256"], name
    assert md[0]["echo_stats"] == md[1]["echo_stats"]
