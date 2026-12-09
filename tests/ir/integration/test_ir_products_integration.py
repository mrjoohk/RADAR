"""npy vs HDF5 products (IR:REQ-011; UF-09-05 chain verification)."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import h5py
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import small_run_config  # noqa: E402

from irsim.runner.run import run_ir_scenario


def test_npy_hdf5_bitwise_and_hashes(tmp_path):
    cfg = small_run_config(tmp_path, n_frames=3, seed=4)
    a = run_ir_scenario(cfg, tmp_path / "npy", backend="cpu")
    cfg["output"] = {"format": "hdf5"}
    b = run_ir_scenario(cfg, tmp_path / "h5", backend="cpu")
    ma = json.loads(a.bundle.metadata_path.read_text(encoding="utf-8"))
    mb = json.loads(b.bundle.metadata_path.read_text(encoding="utf-8"))
    assert {x["file"] for x in mb["arrays"]} == {"products.h5"}
    with h5py.File(b.bundle.output_dir / "products.h5", "r") as f:
        for entry in mb["arrays"]:
            data = f[entry["dataset"]][()]
            assert hashlib.sha256(np.ascontiguousarray(data).tobytes()).hexdigest() == entry["sha256"]
            npy = np.load(a.bundle.output_dir / f"{entry['name']}.npy")
            assert np.array_equal(npy, data) and npy.dtype == data.dtype
    # npy stores the .npy header too, so only the data arrays are compared bit for bit
    assert [x["name"] for x in ma["arrays"]] == [x["name"] for x in mb["arrays"]]
    assert not list(tmp_path.glob("*.partial"))
