"""UF-09-07 ArrayStore."""
import os
import shutil
from collections import namedtuple

import numpy as np
import pytest

from radarsim.errors import ProductError
from radarsim.runner import ArrayStore, allocate_array_store


def test_allocate_and_finalize_rename_only(tmp_path):
    st = allocate_array_store(tmp_path, [("raw", (4, 8), np.complex64), ("slc", (3, 3), np.complex64)])
    raw = st.get("raw")
    assert isinstance(raw, np.memmap) and raw.shape == (4, 8) and st.path("raw").parent.name == ".partial"
    raw[...] = 1 + 2j
    ino = os.stat(st.path("raw")).st_ino
    del raw
    final = st.finalize("raw")
    assert final == tmp_path / "raw.npy" and not (tmp_path / ".partial" / "raw.npy").exists()
    if ino:
        assert os.stat(final).st_ino == ino  # same file: renamed, not copied
    assert np.all(np.load(final) == 1 + 2j)
    with pytest.raises(ProductError) as ei:
        st.allocate("slc", (2, 2), np.complex64)
    assert "duplicate" in ei.value.detail


def test_insufficient_disk_rejected(tmp_path, monkeypatch):
    Usage = namedtuple("Usage", "total used free")
    monkeypatch.setattr(shutil, "disk_usage", lambda p: Usage(10_000, 9_000, 1_000))
    with pytest.raises(ProductError) as ei:
        allocate_array_store(tmp_path, [("raw", (100, 100), np.complex64)])
    assert "insufficient disk" in ei.value.detail and ei.value.path == str(tmp_path)


def test_discard_removes_only_own_files(tmp_path):
    (tmp_path / ".partial").mkdir()
    other = tmp_path / ".partial" / "someone_else.npy"
    other.write_bytes(b"keep")
    st = ArrayStore(tmp_path)
    st.allocate("raw", (2, 2), np.complex64)
    st.allocate("slc", (2, 2), np.complex64)
    st.discard_all()
    assert other.exists() and not (tmp_path / ".partial" / "raw.npy").exists()
    assert not (tmp_path / ".partial" / "slc.npy").exists() and st.names() == []


def test_finalize_conflict_and_restore(tmp_path):
    st = ArrayStore(tmp_path)
    a = st.allocate("slc", (2, 3), np.complex64)
    a[...] = 3.0
    st.flush("slc")
    assert "slc" in st and st.names() == ["slc"]
    del a
    (tmp_path / "slc.npy").write_bytes(b"existing")
    with pytest.raises(ProductError) as ei:
        st.finalize("slc")
    assert "output exists" in ei.value.detail and "slc" in st  # still owned by the store, nothing overwritten
    assert (tmp_path / "slc.npy").read_bytes() == b"existing"
    (tmp_path / "slc.npy").unlink()
    final = st.finalize("slc")
    st.restore("slc")  # back to .partial (metadata validation failure path)
    assert not final.exists() and st.path("slc").exists() and np.all(st.get("slc") == 3.0)
    st.discard_all()
