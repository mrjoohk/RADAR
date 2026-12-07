"""UF-07-04 write_arrays with format="hdf5" (D-F, implemented 2026-12-05).

All products go to one file, products.h5, one dataset per product name. The file is written in .partial and moved
into place with os.replace. FileEntry.sha256 for an hdf5 dataset is the SHA-256 of the dataset's C-order data bytes
(the HDF5 container bytes are not hashed), so the same array gives the same hash in npy and hdf5 runs."""
import hashlib
import sys

import numpy as np
import pytest

import radarsim.products.metadata as pm
from radarsim.errors import ProductError
from radarsim.products import load_product_array, write_arrays
from radarsim.runner.array_store import ArrayStore

h5py = pytest.importorskip("h5py", reason="h5py not installed: hdf5 output not exercised (not counted as a pass)")


def _data_sha(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def test_write_arrays_hdf5_single_file_with_datasets_and_data_hash(tmp_path):
    """Given float32, complex64 and float64 arrays, When write_arrays runs with format hdf5,
    Then one products.h5 holds a dataset per name with the same values, each FileEntry points at products.h5 with
    the array's shape, dtype and data SHA-256, and .partial is empty."""
    a = np.arange(12, dtype=np.float32).reshape(3, 4)
    arrays = {"sigma0_db": a, "slc": (a + 1j).astype(np.complex64), "platform_state": np.ones((5, 7))}
    files = write_arrays(arrays, tmp_path, "hdf5")
    assert [f.name for f in files] == ["sigma0_db", "slc", "platform_state"]
    assert sorted(p.name for p in tmp_path.iterdir() if p.is_file()) == ["products.h5"]
    assert not list((tmp_path / ".partial").glob("*"))
    with h5py.File(tmp_path / "products.h5", "r") as f:
        assert sorted(f.keys()) == ["platform_state", "sigma0_db", "slc"]
        for e in files:
            assert e.path == tmp_path / "products.h5"
            assert f[e.name].shape == e.shape and str(f[e.name].dtype) == e.dtype
            np.testing.assert_array_equal(f[e.name][()], arrays[e.name])
            assert e.sha256 == _data_sha(arrays[e.name])


def test_write_arrays_hdf5_copies_array_store_arrays_in_blocks(tmp_path, monkeypatch):
    """Given an ArrayStore array larger than the copy block, When it is written with format hdf5,
    Then the dataset equals the stored array and the hash covers every block."""
    monkeypatch.setattr(pm, "H5_BLOCK_BYTES", 64)  # 64-byte blocks: several blocks for a 10 x 4 complex64 array
    store = ArrayStore(tmp_path)
    mm = store.allocate("raw", (10, 4), np.complex64)
    mm[:] = (np.arange(40).reshape(10, 4) * (1 - 2j)).astype(np.complex64)
    ref = np.array(mm)
    files = write_arrays({"raw": "store"}, tmp_path, "hdf5", store)
    with h5py.File(tmp_path / "products.h5", "r") as f:
        np.testing.assert_array_equal(f["raw"][()], ref)
    assert files[0].sha256 == _data_sha(ref) and files[0].shape == (10, 4) and files[0].dtype == "complex64"


def test_write_arrays_hdf5_no_overwrite(tmp_path):
    """Given products.h5 already exists, When write_arrays runs again with format hdf5,
    Then ProductError "output exists" is raised and the existing file is unchanged."""
    write_arrays({"slc": np.zeros((2, 2), np.complex64)}, tmp_path, "hdf5")
    before = (tmp_path / "products.h5").read_bytes()
    with pytest.raises(ProductError) as ei:
        write_arrays({"slc": np.ones((2, 2), np.complex64)}, tmp_path, "hdf5")
    assert "output exists" in ei.value.detail
    assert (tmp_path / "products.h5").read_bytes() == before


def test_write_arrays_hdf5_cleanup_on_failure(tmp_path):
    """Given an unknown product name after a valid one, When write_arrays runs with format hdf5,
    Then ProductError is raised and neither products.h5 nor a partial file is left."""
    with pytest.raises(ProductError):
        write_arrays({"slc": np.zeros((2, 2), np.complex64), "bogus": np.zeros(2)}, tmp_path, "hdf5")
    assert not (tmp_path / "products.h5").exists()
    assert not list((tmp_path / ".partial").glob("*"))


def test_write_arrays_hdf5_without_h5py_rejected(tmp_path, monkeypatch):
    """Given h5py cannot be imported, When write_arrays runs with format hdf5,
    Then ProductError "h5py not installed" is raised and nothing is written."""
    monkeypatch.setitem(sys.modules, "h5py", None)
    with pytest.raises(ProductError) as ei:
        write_arrays({"slc": np.zeros((2, 2), np.complex64)}, tmp_path / "h", "hdf5")
    assert "h5py not installed" in ei.value.detail
    assert not (tmp_path / "h" / "products.h5").exists()


def test_load_product_array_reads_npy_and_hdf5_entries(tmp_path):
    """Given the same array written as npy and as hdf5, When load_product_array reads each metadata entry,
    Then both return the same values, shape and dtype."""
    a = (np.arange(6, dtype=np.float32).reshape(2, 3) + 1j).astype(np.complex64)
    write_arrays({"slc": a}, tmp_path / "n", "npy")
    write_arrays({"slc": a}, tmp_path / "h", "hdf5")
    n = load_product_array(tmp_path / "n", {"file": "slc.npy"})
    h = load_product_array(tmp_path / "h", {"file": "products.h5", "dataset": "slc"})
    for x in (n, h):
        assert x.shape == a.shape and x.dtype == a.dtype
        np.testing.assert_array_equal(x, a)


def test_write_arrays_hdf5_write_failure_leaves_no_file(tmp_path, monkeypatch):
    """Given the final move of products.h5 fails with OSError (disk or permission), When write_arrays runs with
    format hdf5, Then ProductError "write failed" is raised and neither products.h5 nor .partial/products.h5 is left."""
    def fail(src, dst):
        raise OSError("simulated disk failure")

    monkeypatch.setattr(pm.os, "replace", fail)
    with pytest.raises(ProductError) as ei:
        write_arrays({"slc": np.zeros((2, 2), np.complex64)}, tmp_path, "hdf5")
    assert "write failed" in ei.value.detail
    assert not (tmp_path / "products.h5").exists() and not (tmp_path / ".partial" / "products.h5").exists()
