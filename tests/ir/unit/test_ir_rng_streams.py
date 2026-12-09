"""IF-11 streams, backend, hashes and frame isolation (IR:REQ-018; UF-11-01 ~ 04)."""
from __future__ import annotations

import copy
import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import small_run_config  # noqa: E402

from radarsim.types import StateVectors

from irsim.config.validate import validate_ir_config
from irsim.errors import BackendError, ConfigError, IrRunLog, IrSimError
from irsim.runner.run import _prepare, input_hash_and_version, make_rng_streams, run_frame, select_ir_backend


def test_frame_stream_independent_of_frame_count():
    a, fa, _ = make_rng_streams(5, 4)
    b, fb, _ = make_rng_streams(5, 8)
    for k in range(4):
        assert np.array_equal(a[k].random(10), b[k].random(10))
    assert np.array_equal(fa.random(5), fb.random(5))
    one, _, _ = make_rng_streams(5, 1)
    assert len(one) == 1


def test_streams_distinct_and_seed_errors():
    noise, fpn, facet = make_rng_streams(1, 3)
    draws = [g.random(4).tolist() for g in (*noise, fpn, facet)]
    assert len({tuple(d) for d in draws}) == 5
    _, _, facet0 = make_rng_streams(1, 3, sample_seed=0)
    _, _, facet1 = make_rng_streams(99, 3, sample_seed=0)
    assert np.array_equal(facet0.random(5), facet1.random(5))         # independent of run.seed
    make_rng_streams(2 ** 70, 1)                                        # large seeds are allowed
    for bad, rule in ((-1, "out_of_range"), (True, "type_mismatch"), (1.5, "type_mismatch")):
        with pytest.raises(ConfigError) as ei:
            make_rng_streams(bad, 2)
        assert (ei.value.key, ei.value.violated_rule) == ("run.seed", rule)


def test_select_backend_policy_with_fake_probe():
    log = IrRunLog()
    h, used, reason = select_ir_backend("gpu", "allow", lambda: False, log)
    assert used == "cpu" and h.kind == "cpu" and reason and log.codes() == ["GPU_FALLBACK"]
    with pytest.raises(BackendError) as ei:
        select_ir_backend("gpu", "forbid", lambda: False)
    assert ei.value.requested == "gpu"
    assert select_ir_backend("cpu", "allow", lambda: True)[1] == "cpu"
    with pytest.raises(ConfigError) as ei:
        select_ir_backend("tpu", "allow", lambda: True)
    assert (ei.value.key, ei.value.violated_rule) == ("run.backend", "invalid_choice")


def test_input_hash_and_version():
    h = "ab" * 32
    ih, ver = input_hash_and_version(h, None)
    assert ih == h and ver.startswith("irsim 0.1.0")
    t = np.arange(3.0)
    sv = StateVectors(t, np.zeros((3, 3)), np.ones((3, 3)))
    ih2, _ = input_hash_and_version(h, sv)
    assert ih2 == hashlib.sha256(h.encode() + sv.to_bytes()).hexdigest() and ih2 != h
    with pytest.raises(IrSimError) as ei:
        input_hash_and_version("XYZ", None)
    assert ei.value.code == "bad_hash"


def test_run_frame_does_not_mutate_context(tmp_path):
    v = validate_ir_config(small_run_config(tmp_path, n_frames=2))
    ctx = _prepare(v, None, IrRunLog())
    snap = {k: copy.deepcopy(getattr(ctx, k)) for k in ("dead",)}
    fpn_gain = ctx.fpn.gain.copy()
    verts = ctx.mesh.vertices.copy()
    a = run_frame(0, ctx, "cpu", np.random.default_rng(1), IrRunLog())
    run_frame(1, ctx, "cpu", np.random.default_rng(2), IrRunLog())
    b = run_frame(0, ctx, "cpu", np.random.default_rng(1), IrRunLog())
    assert np.array_equal(a.dn, b.dn) and np.array_equal(a.radiance_ap, b.radiance_ap)
    assert np.array_equal(ctx.dead, snap["dead"]) and np.array_equal(ctx.fpn.gain, fpn_gain)
    assert np.array_equal(ctx.mesh.vertices, verts)
    assert set(a.truth) == {"material_id", "object_id", "temperature_k", "range_m", "sunlit", "view_zenith_deg"}
