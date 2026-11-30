"""IF-02 chain with external state vectors (UF-02-06, REQ-013)."""
import numpy as np
import pytest

from radarsim.config import validate_config
from radarsim.errors import TrajectoryError
from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config
from radarsim.trajectory import build_platform_state
from radarsim.types import StateVectors


def _sv(t0, t1, wobble=0.2):  # small lateral motion: the velocity-following beam (A9) stays on the scene
    t = np.arange(t0, t1 + 1e-9, 0.02)
    w = 0.8
    pos = np.column_stack([100.0 * t, 5000.0 + wobble * np.sin(w * t), 5000.0 + 0.5 * wobble * np.cos(w * t)])
    vel = np.column_stack([np.full_like(t, 100.0), wobble * w * np.cos(w * t), -0.5 * wobble * w * np.sin(w * t)])
    return StateVectors(t, pos, vel)


def test_external_vectors_to_platform_state(tmp_path):
    cfg = geom0_config("C", grid_cells=(8, 8), extra={"platform": {"mode": "external", "n_pulses": 200}})
    vc = validate_config(cfg)
    d = vc.derived
    t_last = d.t0_pulse_s + (d.n_pulses - 1) / vc["radar.prf_hz"]
    sv = _sv(d.t0_pulse_s - 0.1, t_last + 0.1)
    ps = build_platform_state(vc, sv)
    assert ps.source == "external" and ps.pos_m.shape == (200, 3)
    true = 5000.0 + 0.2 * np.sin(0.8 * ps.t_s)
    assert np.max(np.abs(ps.pos_m[:, 1] - true)) < 1e-4
    res = run_scenario(cfg, sv, tmp_path / "run")
    assert res.input_hash != vc.config_hash and len(res.input_hash) == 64
    assert np.array_equal(np.load(tmp_path / "run" / "platform_state.npy")[:, 2], ps.pos_m[:, 1])
    short = _sv(d.t0_pulse_s, t_last - 0.05)  # pulses beyond the end of the external data
    with pytest.raises(TrajectoryError) as ei:
        run_scenario(cfg, short, tmp_path / "fail")
    first_out = ps.t_s[ps.t_s > short.t_s[-1]][0]
    assert ei.value.t_s == first_out  # first pulse time outside the external data
    assert not (tmp_path / "fail").exists() or not any((tmp_path / "fail").iterdir())
