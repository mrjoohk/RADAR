"""Reproducibility (IR:REQ-018, REQ-010 frame-count independence)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import small_run_config  # noqa: E402

from irsim.runner.run import run_ir_scenario


def _hashes(r):
    meta = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    return {a["name"]: a["sha256"] for a in meta["arrays"]}


def test_cpu_runs_bitwise_identical(tmp_path):
    cfg = small_run_config(tmp_path, n_frames=3, seed=11)
    a = run_ir_scenario(cfg, tmp_path / "a", backend="cpu")
    b = run_ir_scenario(cfg, tmp_path / "b", backend="cpu")
    assert _hashes(a) == _hashes(b)


def test_seed_changes_noise_not_signal(tmp_path):
    a = run_ir_scenario(small_run_config(tmp_path, n_frames=2, seed=1), tmp_path / "a", backend="cpu")
    b = run_ir_scenario(small_run_config(tmp_path, n_frames=2, seed=2), tmp_path / "b", backend="cpu")
    ha, hb = _hashes(a), _hashes(b)
    assert ha["signal_ideal"] == hb["signal_ideal"] and ha["dn"] != hb["dn"]
    ia = np.load(a.bundle.output_dir / "signal_ideal.npy").astype(float)
    da = np.load(a.bundle.output_dir / "dn.npy").astype(float)
    db = np.load(b.bundle.output_dir / "dn.npy").astype(float)
    # residual noise patterns: the DN minus the noise-free expectation of each frame
    q = 7e6 / (2 ** 14 - 1)
    ra = (da - ia / q).ravel()
    rb = (db - ia / q).ravel()
    ra, rb = ra - ra.mean(), rb - rb.mean()
    corr = float(ra @ rb / np.sqrt((ra @ ra) * (rb @ rb)))
    assert abs(corr) < 0.05


def test_frame_count_independent_fpn_and_noise(tmp_path):
    a = run_ir_scenario(small_run_config(tmp_path, n_frames=4, seed=3), tmp_path / "a", backend="cpu")
    b = run_ir_scenario(small_run_config(tmp_path, n_frames=8, seed=3), tmp_path / "b", backend="cpu")
    da = np.load(a.bundle.output_dir / "dn.npy")
    db = np.load(b.bundle.output_dir / "dn.npy")
    assert np.array_equal(da, db[:4])
    assert np.array_equal(np.load(a.bundle.output_dir / "dead.npy"), np.load(b.bundle.output_dir / "dead.npy"))
