"""REQ-013 E2E: an external curved trajectory (Hermite-interpolated state vectors) focuses a point target."""
import json

import numpy as np
import pytest

from radarsim.config import validate_config
from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config
from radarsim.testing import preferred_backend
from radarsim.types import StateVectors


def _curved(t0, t1):
    """Curved flight: lateral/vertical oscillation sampled at 50 Hz. Over the ~2 s aperture the path departs
    from a straight line by ~4 cm (several radians of C-band phase if ignored). The yaw rate A·w²/v stays
    small because the beam follows the velocity (A9): a fast yaw would change the processed aperture itself."""
    t = np.arange(t0, t1 + 1e-9, 0.02)
    A, Az, w = 1.0, 0.5, 0.2
    pos = np.column_stack([100.0 * t, 5000.0 + A * np.sin(w * t), 5000.0 + Az * np.cos(w * t)])
    vel = np.column_stack([np.full_like(t, 100.0), A * w * np.cos(w * t), -Az * w * np.sin(w * t)])
    return StateVectors(t, pos, vel)


@pytest.mark.slow
def test_curved_external_trajectory_focuses_point_target(tmp_path):
    spec = {"metrics": ["psf", "position", "point_rcs"]}
    straight = geom0_config("C", grid_cells=(40.5, 40.5))
    curved = geom0_config("C", grid_cells=(40.5, 40.5), extra={"platform": {"mode": "external"}})
    vc = validate_config(curved)
    d = vc.derived
    sv = _curved(d.t0_pulse_s - 0.2, d.t0_pulse_s + (d.n_pulses - 1) / vc["radar.prf_hz"] + 0.2)
    opts = {"evaluate": True, "eval_spec": spec, "backend": preferred_backend()}
    rs = run_scenario(straight, output_dir=tmp_path / "s", options=opts)
    rc = run_scenario(curved, sv, tmp_path / "c", options=opts)
    ms = json.loads(rs.metrics_path.read_text(encoding="utf-8"))["targets"]["p0"]
    mc = json.loads(rc.metrics_path.read_text(encoding="utf-8"))["targets"]["p0"]
    assert abs(mc["peak_rcs_dbsm"] - ms["peak_rcs_dbsm"]) <= 0.5
    assert abs(mc["position_offset_px"]["range"]) <= 0.1 and abs(mc["position_offset_px"]["azimuth"]) <= 0.1
    for ax in ("range", "azimuth"):
        assert abs(mc["psf"][ax]["irw_m"] / mc["theory"][ax]["irw_m"] - 1) <= 0.02, ax
        assert abs(mc["psf"][ax]["pslr_db"] - mc["theory"][ax]["pslr_db"]) <= 0.5, ax
    md = json.loads(rc.bundle.metadata_path.read_text(encoding="utf-8"))
    assert md["platform"]["source"] == "external" and rc.input_hash != vc.config_hash
