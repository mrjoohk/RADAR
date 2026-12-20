"""UF-07-04 platform products (P2-1): platform_attitude and platform_flight arrays, shared yaw anchor."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import FRAME, flight_config, level_plan  # noqa: E402

from radarsim.config.platform import normalize_flight_plan  # noqa: E402
from radarsim.flight import apply_turbulence, generate_flight_plan  # noqa: E402
from radarsim.products.platform_meta import platform_arrays  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402

FR = EnuFrame(FRAME["lat0_deg"], FRAME["lon0_deg"], FRAME["h0_m"])
NAMES = ("platform_flight_t_s", "platform_flight_pos_m", "platform_flight_vel_mps", "platform_flight_attitude_deg",
         "platform_flight_nominal_pos_m", "platform_flight_delta_p_m", "platform_flight_attitude_perturbation_deg")


def test_platform_attitude_and_flight_arrays_written(tmp_path):
    """Given LEVEL0 with platform_attitude and platform_flight, When run, Then platform_attitude_deg [K,3] and the
    seven generation-rate arrays are written with their sha256 in metadata.products; delta_p and the attitude
    perturbation are zero without turbulence and nominal = actual positions."""
    cfg = flight_config(level_plan(), products=("raw", "platform_attitude", "platform_flight"))
    r = run_scenario(cfg, output_dir=tmp_path / "r", options={"backend": "cpu"})
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    K = md["platform"]["n_pulses"]
    assert md["products"]["platform_attitude_deg"]["shape"] == [K, 3]
    M = md["products"]["platform_flight_t_s"]["shape"][0]
    assert M == 6001
    for n in NAMES:
        assert n in md["products"] and len(md["products"][n]["sha256"]) == 64
    a = {n: np.load(r.bundle.file(n).path) for n in NAMES}
    assert np.all(a["platform_flight_delta_p_m"] == 0.0) and np.all(a["platform_flight_attitude_perturbation_deg"] == 0)
    assert np.array_equal(a["platform_flight_pos_m"], a["platform_flight_nominal_pos_m"])
    assert a["platform_flight_attitude_deg"][0, 2] == pytest.approx(90.0)


def test_yaw_anchor_shared_with_flight_source():
    """Given a 300 deg course and a right turn (the yaw passes 360 deg), and pulses after the crossing, When both
    products are formed, Then the yaw of both is continuous, the first pulse yaw is above 360 deg (the source's
    reference, not re-wrapped) and platform_attitude is the SLERP of platform_flight to 1e-9 deg."""
    from radarsim.attitude import interpolate_attitude
    from radarsim.trajectory import _with_attitude, hermite_interpolate
    plan = level_plan(2.0, course_deg=300.0)
    plan["segments"] = [{"kind": "level", "duration_s": 2.0}, {"kind": "turn", "duration_s": 60.0, "bank_deg": 30.0}]
    nominal, segs, crab = generate_flight_plan(normalize_flight_plan(plan), FR)
    fs = apply_turbulence(None, nominal, segs, crab, 100.0, None, FR)
    t = 40.0 + np.arange(300) / 300.0
    pos, vel = hermite_interpolate(fs.states, t)
    ps = _with_attitude(None, t, pos, vel, FR, "flight_plan", fs.states, "velocity")
    out = platform_arrays(("platform_attitude", "platform_flight"),
                          SimpleNamespace(derived=SimpleNamespace(flight_states=fs)), ps)
    fy = out["platform_flight_attitude_deg"][:, 2]
    assert 300.0 <= fy[0] < 301.0 and fy[-1] > 400.0 and np.max(np.abs(np.diff(fy))) < 1.0
    py = out["platform_attitude_deg"][:, 2]
    assert py[0] > 360.0 and np.max(np.abs(np.diff(py))) < 0.1
    slerp = np.degrees(interpolate_attitude(np.radians(out["platform_flight_attitude_deg"]),
                                            out["platform_flight_t_s"], t))
    assert np.max(np.abs(slerp - out["platform_attitude_deg"])) <= 1e-9
