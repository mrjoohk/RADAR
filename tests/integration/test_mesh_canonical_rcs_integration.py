"""REQ-033: plate, dihedral and trihedral meshes against the analytic RCS and P1-2 scattering matrices (X GEOM0)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import CONCRETE, canonical_config, canonical_eval_targets, record  # noqa: E402
from p12_support import backend, metrics, pol_metrics, run_channels  # noqa: E402

from radarsim.runner import run_scenario  # noqa: E402

LIMIT_DB = {"plate": 0.5, "dihedral": 1.0, "trihedral": 1.0}


def _rcs(cfg, out, targets):
    spec = {"metrics": ["mesh_rcs"], "mesh_targets": targets}
    r = run_scenario(cfg, output_dir=out, options={"backend": backend(), "evaluate": True, "eval_spec": spec})
    m = metrics(r)
    assert not [s for s in m["skipped"] if s.get("metric") == "mesh_rcs"]
    return {v["target"]: v for v in m["mesh_rcs"]}


@pytest.fixture(scope="module")
def order3(tmp_path_factory):
    """The four channel runs of the three-target scene at max_order 3."""
    tmp = tmp_path_factory.mktemp("canon")
    spec = {"metrics": ["mesh_rcs"], "mesh_targets": canonical_eval_targets()}
    runs = run_channels(canonical_config(3, "HH", backend=backend()), ("HH", "HV", "VH", "VV"), tmp, spec)
    rcs = {c: {v["target"]: v for v in metrics(r)["mesh_rcs"]} for c, (r, _) in runs.items()}
    pol = pol_metrics(runs, {"metrics": [], "mesh_targets": canonical_eval_targets()}, tmp / "pol")["targets"]
    return {"rcs": rcs, "pol": pol}


def test_mesh_canonical_targets_match_predictions(order3):
    """REQ-033: RCS within 0.5 / 1.0 / 1.0 dB; dihedral HH-VV 180 deg and HV <= -30 dB; plate and trihedral 0 dB, 0 deg."""
    for s, lim in LIMIT_DB.items():
        for c in ("HH", "VV"):
            v = order3["rcs"][c][s]
            assert abs(v["rcs_dbsm"] - v["predicted_dbsm"]) <= lim, (s, c, v)
    pol = order3["pol"]

    def ratio(s, key):
        v = pol[s]["ratio_db"][key]
        return -400.0 if v is None else v

    for s in LIMIT_DB:
        want = 180.0 if s == "dihedral" else 0.0
        assert abs((pol[s]["copol_phase_deg"] - want + 180.0) % 360.0 - 180.0) <= 10.0, s
        if s != "dihedral":
            assert abs(ratio(s, "VV")) <= 0.2, s
    assert ratio("dihedral", "HV") <= -30.0
    record("canonical", "order3", order3)


def test_max_order_1_keeps_only_the_plate(order3, tmp_path):
    """REQ-033: with max_order 1 the plate is unchanged (0.1 dB) and the corner reflectors lose at least 20 dB."""
    one = _rcs(canonical_config(1, "HH", backend=backend()), tmp_path / "o1", canonical_eval_targets())
    ref = order3["rcs"]["HH"]
    assert abs(one["plate"]["rcs_dbsm"] - ref["plate"]["rcs_dbsm"]) <= 0.1
    for s in ("dihedral", "trihedral"):
        assert one[s]["rcs_dbsm"] <= ref[s]["rcs_dbsm"] - 20.0, s
    record("canonical", "order1", one)


def test_concrete_plate_scales_with_fresnel(tmp_path):
    """REQ-033: a concrete plate follows the prediction with the normal-incidence Fresnel reflection within 0.5 dB."""
    v = _rcs(canonical_config(3, "HH", surface=CONCRETE, shapes=("plate",), backend=backend()), tmp_path / "cc",
             canonical_eval_targets({"name": "concrete"}, ("plate",)))["plate"]
    assert abs(v["rcs_dbsm"] - v["predicted_dbsm"]) <= 0.5
    record("canonical", "concrete_plate", v)
