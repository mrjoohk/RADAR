"""run_ir_scenario end to end (IR:REQ-011, REQ-010; UF-09-05, UF-11-04, UF-11-05)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import small_run_config  # noqa: E402

from radarsim.products.metadata import sha256_file

from irsim.errors import ProductError
from irsim.products.writer import validate_ir_metadata
from irsim.runner.run import run_ir_scenario


def test_three_frame_run_products(tmp_path):
    cfg = small_run_config(tmp_path, n_frames=3)
    r = run_ir_scenario(cfg, tmp_path / "out", backend="cpu")
    out = r.bundle.output_dir
    meta = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    assert validate_ir_metadata(meta)
    assert not Path(str(out) + ".partial").exists()
    for a in meta["arrays"]:
        assert sha256_file(out / a["file"]) == a["sha256"]
        arr = np.load(out / a["file"])
        assert list(arr.shape) == a["shape"] and str(arr.dtype) == a["dtype"]
        if a["name"] != "dead":
            assert arr.shape[0] == 3
    assert len(meta["frames"]) == 3 and meta["projection"]["nx"] == 64
    assert meta["frames"][1]["pos_m"][1] == pytest.approx(10.0)          # 100 m/s × 0.1 s north
    assert r.config_hash == meta["config_hash"] == r.input_hash
    obj = np.load(out / "truth_object_id.npy")
    t = np.load(out / "truth_temperature_k.npy")
    assert np.all(t[obj == 0] == np.float32(330.0)) and np.all(t[obj == -1] == np.float32(300.0))
    bt = np.load(out / "brightness_temp_k.npy")
    assert bt[obj == 0].mean() > bt[obj == -1].mean()                   # the hot box is brighter
    with pytest.raises(ProductError) as ei:
        run_ir_scenario(cfg, out, backend="cpu")
    assert ei.value.code == "output_exists"


def test_empty_scene_and_saturation(tmp_path):
    cfg = small_run_config(tmp_path, n_frames=1)
    cfg["scene"]["objects"] = []
    r = run_ir_scenario(cfg, tmp_path / "empty", backend="cpu")
    assert ("EMPTY_SCENE", "no objects; ground only") in r.warnings
    hot = small_run_config(tmp_path, n_frames=2, temperature_k=1000.0, material="blackbody")
    r = run_ir_scenario(hot, tmp_path / "hot", backend="cpu")
    out = r.bundle.output_dir
    sat = np.load(out / "saturated.npy")
    dn = np.load(out / "dn.npy")
    obj = np.load(out / "truth_object_id.npy")
    assert sat[obj == 0].mean() > 0.9 and np.all(dn[sat == 1] == 2 ** 14 - 1)
    assert [c for c, _ in r.warnings].count("PIXELS_SATURATED") == 1


@pytest.mark.slow
def test_netd_measurement_e2e(tmp_path):
    """REQ-010 E2E: LW0 temporal NETD through the public API (uniform blackbody ground)."""
    from irsim.evaluation.metrics import measure_netd

    def cfg(t, seed):
        c = small_run_config(tmp_path, preset="LW0", n_frames=64, seed=seed, background_material="blackbody")
        c["scene"]["objects"] = []
        c["scene"]["ground"]["background"]["temperature_k"] = t
        c["sensor"]["detector"] = {"fpn_gain_pct": 0.0, "fpn_offset_dn": 0.0, "dead_fraction": 0.0}
        c["sensor"]["frame"]["frame_rate_hz"] = 30.0
        return c
    cold = run_ir_scenario(cfg(300.0, 1), tmp_path / "c", backend="cpu").bundle.output_dir
    hot = run_ir_scenario(cfg(301.0, 2), tmp_path / "h", backend="cpu").bundle.output_dir
    r = measure_netd(np.load(hot / "dn.npy"), np.load(cold / "dn.npy"), (8, 40, 8, 56), 1.0, lambda d: d, 0.05)
    assert abs(r["rel_err"]) <= 0.05, r
