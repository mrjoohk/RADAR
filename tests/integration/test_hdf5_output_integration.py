"""IF-07 / REQ-010 selectable HDF5 container (A6): output.format = "hdf5" through run_scenario.

The run writes products.h5 and metadata.json only. Metadata product and platform entries name products.h5 and the
dataset, the values equal an npy run of the same config byte for byte, the hashes agree with the npy run's data,
and evaluation reads the hdf5 bundle."""
import hashlib
import json

import numpy as np
import pytest

from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config

h5py = pytest.importorskip("h5py", reason="h5py not installed: hdf5 output not exercised (not counted as a pass)")

PRODUCTS = ("raw", "slc", "sigma0_db")


def _cfg(fmt):
    return geom0_config("X", grid_cells=(10, 10), noise=True, seed=3, products=PRODUCTS,
                        extra={"output": {"format": fmt}})


def test_hdf5_run_matches_npy_run_and_records_datasets(tmp_path):
    """Given the same config with output.format npy and hdf5, When both run on the CPU,
    Then the hdf5 run leaves only products.h5 and metadata.json, its datasets equal the npy files byte for byte,
    metadata names products.h5 and each dataset, and each sha256 is the SHA-256 of the dataset's data bytes."""
    run_scenario(_cfg("npy"), output_dir=tmp_path / "n", options={"backend": "cpu"})
    res = run_scenario(_cfg("hdf5"), output_dir=tmp_path / "h", options={"backend": "cpu"})
    out = tmp_path / "h"
    assert sorted(p.name for p in out.iterdir()) == ["metadata.json", "products.h5"]
    md = json.loads(res.bundle.metadata_path.read_text(encoding="utf-8"))
    assert md["platform"]["file"] == "products.h5" and md["platform"]["dataset"] == "platform_state"
    with h5py.File(out / "products.h5", "r") as f:
        for name in PRODUCTS + ("platform_state",):
            ref = np.load(tmp_path / "n" / f"{name}.npy")
            got = f[name][()]
            assert got.dtype == ref.dtype and got.tobytes() == ref.tobytes(), name
            if name != "platform_state":
                ent = md["products"][name]
                assert (ent["file"], ent["dataset"]) == ("products.h5", name)
                assert ent["shape"] == list(ref.shape) and ent["dtype"] == str(ref.dtype)
                assert ent["sha256"] == hashlib.sha256(ref.tobytes()).hexdigest()


def test_hdf5_run_with_evaluation_writes_metrics(tmp_path):
    """Given a point-target scene with evaluation on, run once with output.format npy and once with hdf5,
    When both succeed, Then the hdf5 run's metrics (read from products.h5) equal the npy run's metrics
    and the hdf5 output directory has no .partial."""
    metrics = {}
    for fmt in ("npy", "hdf5"):
        cfg = geom0_config("X", targets=[{"id": "p0", "kind": "point", "position_m": [0.0, 0.0, 0.0],
                                          "sigma_m2": 10.0}],
                           extra={"output": {"format": fmt}})  # default 40 x 40 grid: the PSF chip fits
        res = run_scenario(cfg, output_dir=tmp_path / fmt, options={"backend": "cpu", "evaluate": True})
        assert res.metrics_path is not None and res.metrics_path.exists()
        metrics[fmt] = json.loads(res.metrics_path.read_text(encoding="utf-8"))
    assert metrics["hdf5"]["targets"] and metrics["hdf5"] == metrics["npy"]
    assert not (tmp_path / "hdf5" / ".partial").exists()
