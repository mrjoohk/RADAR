"""UF-03-02, UF-03-04, UF-03-05 (IF-03) and UF-04-07 aspect_sigma (REQ-008)."""
import numpy as np
import pytest

from radarsim.errors import RunLog, SceneError, SignalError
from radarsim.scene import (HalfspacePattern, assemble_scatterers, build_aspect_patterns,
                            point_targets_to_scatterers, sample_surface)
from radarsim.signal.geometry import aspect_sigma


def test_point_and_canonical_to_scatterers():
    specs = [{"id": "p", "kind": "point", "position_m": [1.0, 2.0, 0.0], "sigma_m2": 3.0},
             {"id": "c", "kind": "canonical", "position_m": [0.0, 0.0, 1.0], "shape": "sphere", "dims_m": [2.0]}]
    s = point_targets_to_scatterers(specs, 9.65e9)
    assert s.pos_m.shape == (2, 3) and s.pos_m.dtype == np.float64
    assert np.allclose(s.sigma_m2, [3.0, np.pi * 4.0]) and np.all(s.phase0_rad == 0)
    assert [t.id for t in s.targets] == ["p", "c"] and s.targets[1].index == slice(1, 2)
    assert np.all(s.pattern_id == -1)
    assert point_targets_to_scatterers([]).n == 0


def test_point_targets_reject_negative_sigma_and_dup_id():
    with pytest.raises(SceneError) as ei:
        point_targets_to_scatterers([{"id": "a", "kind": "point", "position_m": [0, 0, 0], "sigma_m2": -1.0}])
    assert ei.value.target_id == "a"
    with pytest.raises(SceneError) as ei:
        point_targets_to_scatterers([{"id": "a", "kind": "point", "position_m": [0, 0, 0], "sigma_m2": 1.0}] * 2)
    assert "duplicate" in ei.value.detail
    with pytest.raises(SceneError):
        point_targets_to_scatterers([{"id": "b", "kind": "point", "position_m": [0, np.inf, 0], "sigma_m2": 1.0}])


def test_halfspace_pattern_values():
    pats, ids = build_aspect_patterns([{"name": "px", "kind": "halfspace", "normal": [2.0, 0, 0]},
                                       {"name": "iso", "kind": "isotropic"}])
    assert ids == {"px": 0, "iso": -1} and pats[0].normal == (1.0, 0.0, 0.0)
    los = np.array([[1.0, 0, 0], [-1.0, 0, 0], [0.0, 1.0, 0]])
    assert np.array_equal(pats[0].evaluate(los, np.array([2.0, 2.0, 2.0])), [2.0, 0.0, 0.0])  # boundary -> 0


def test_pattern_spec_rejects_bad_normal():
    for spec, msg in [({"name": "z", "kind": "halfspace", "normal": [0, 0, 0]}, "invalid pattern normal"),
                      ({"name": "n", "kind": "halfspace", "normal": [np.nan, 0, 1]}, "invalid pattern normal"),
                      ({"name": "q", "kind": "quadric"}, "unknown pattern kind")]:
        with pytest.raises(SceneError) as ei:
            build_aspect_patterns([spec])
        assert msg in ei.value.detail


def test_assemble_offsets_target_slices():
    a = point_targets_to_scatterers([{"id": "p1", "kind": "point", "position_m": [0, 0, 0], "sigma_m2": 1.0,
                                      "pattern": "px"}])
    srf = sample_surface([[0, 0], [5, 0], [5, 5], [0, 5]], 0.0, -10.0, 10, 0.5, np.random.default_rng(0), "srf")
    b = point_targets_to_scatterers([{"id": "p2", "kind": "point", "position_m": [9, 9, 0], "sigma_m2": 2.0}])
    pats, ids = build_aspect_patterns([{"name": "px", "kind": "halfspace", "normal": [1, 0, 0]}])
    s = assemble_scatterers([a, srf, b], pats, ids)
    assert s.n == 2 + srf.n
    recs = {t.id: t for t in s.targets}
    assert recs["p1"].index == slice(0, 1) and recs["srf"].index == slice(1, 1 + srf.n)
    assert recs["p2"].index == slice(1 + srf.n, 2 + srf.n)
    assert s.sigma_m2[recs["p2"].index][0] == 2.0 and s.pattern_id[0] == 0 and s.pattern_id[1] == -1
    with pytest.raises(ValueError):
        s.pos_m[0, 0] = 1.0  # frozen arrays
    with pytest.raises(SceneError) as ei:
        assemble_scatterers([a], (), {})
    assert "unknown pattern name" in ei.value.detail


def test_assemble_empty_scene_warns():
    log = RunLog()
    s = assemble_scatterers([], (), {}, log)
    assert s.n == 0 and log.entries == [("EMPTY_SCENE", "scene has no scatterers")]
    bad = point_targets_to_scatterers([{"id": "x", "kind": "point", "position_m": [0, 0, 0], "sigma_m2": 1.0}])
    bad32 = type(bad)(bad.pos_m.astype(np.float32), bad.sigma_m2, bad.phase0_rad, bad.pattern_id, (), bad.targets)
    with pytest.raises(SceneError) as ei:
        assemble_scatterers([bad32], (), {})
    assert "float64" in ei.value.detail


def test_aspect_sigma_isotropic_broadcast():
    class Counting:
        calls = 0

        def evaluate(self, los, s):
            Counting.calls += 1
            return s
    los = np.zeros((4, 3, 3))
    out = aspect_sigma(np.array([1.0, 2.0, 3.0]), np.full(3, -1), (Counting(),), los)
    assert out.shape == (4, 3) and np.array_equal(out[2], [1.0, 2.0, 3.0]) and Counting.calls == 0


def test_aspect_sigma_halfspace_per_pulse():
    pat = HalfspacePattern("px", (1.0, 0.0, 0.0))
    los = np.zeros((2, 2, 3))
    los[0, :, 0] = 1.0   # pulse 0 sees from +x
    los[1, :, 0] = -1.0  # pulse 1 sees from -x
    out = aspect_sigma(np.array([1.0, 5.0]), np.array([0, -1]), (pat,), los)
    assert np.array_equal(out, [[1.0, 5.0], [0.0, 5.0]])


def test_aspect_sigma_rejects_negative_pattern_output():
    class Bad:
        def evaluate(self, los, s):
            return -s
    with pytest.raises(SignalError) as ei:
        aspect_sigma(np.array([1.0]), np.array([0]), (Bad(),), np.zeros((1, 1, 3)))
    assert "invalid sigma" in ei.value.detail
    with pytest.raises(SignalError) as ei:
        aspect_sigma(np.array([1.0]), np.array([3]), (Bad(),), np.zeros((1, 1, 3)))
    assert "unknown pattern_id" in ei.value.detail
