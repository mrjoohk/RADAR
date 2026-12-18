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


# ---------------------------------------------------------------- P1-3 (2026-12-05)
def _cfg(targets, **extra):
    from radarsim.scenarios import geom0_config
    return geom0_config("X", targets=targets, extra=extra or None)


def test_assemble_adds_face_halfspace_pattern():
    from radarsim.config import validate_config
    from radarsim.scene import build_scene
    face = {"id": "f", "kind": "surface", "sigma0_db": -10.0, "density": 10,
            "polygon_m": [[-5.0, -5.0, 1.0], [5.0, -5.0, 1.0], [5.0, 5.0, -1.0], [-5.0, 5.0, -1.0]]}
    pt = {"id": "p", "kind": "point", "position_m": [0.0, 20.0, 0.0], "sigma_m2": 1.0, "pattern": "hs"}
    cfg = _cfg([pt, face], scene={"patterns": [{"name": "hs", "kind": "halfspace", "normal": [0.0, 1.0, 1.0]}]})
    sc = build_scene(validate_config(cfg), np.random.default_rng(0))
    assert [p.name for p in sc.patterns] == ["hs", "face:f"]
    n_expected = np.array([0.0, 2.0, 10.0]) / np.linalg.norm([0.0, 2.0, 10.0])
    assert np.allclose(sc.patterns[1].normal, n_expected, atol=1e-14)
    rec = sc.targets[1]
    assert np.all(sc.pattern_id[rec.index] == 1) and np.all(sc.pattern_id[sc.targets[0].index] == 0)
    assert rec.pattern == "face:f" and np.allclose(rec.normal, n_expected)
    assert rec.area_true_m2 == pytest.approx(10.0 * np.hypot(10.0, 2.0), rel=1e-12)
    assert rec.density_rule == "slant_cell" and rec.n_points == rec.index.stop - rec.index.start
    # back side (LOS opposite the normal) contributes nothing; front side keeps sigma
    los = np.array([[0.0, -1.0, -1.0], [0.0, 1.0, 1.0]]) / np.sqrt(2)
    out = aspect_sigma(sc.sigma_m2, sc.pattern_id, sc.patterns, np.broadcast_to(los[:, None, :], (2, sc.n, 3)))
    assert np.all(out[0, rec.index] == 0.0) and np.allclose(out[1, rec.index], sc.sigma_m2[rec.index])
    # user pattern names may not use the reserved prefix
    bad = _cfg([pt], scene={"patterns": [{"name": "face:x", "kind": "halfspace", "normal": [0.0, 1.0, 1.0]}]})
    bad["scene"]["targets"][0]["pattern"] = "face:x"
    with pytest.raises(SceneError) as ei:
        build_scene(validate_config(bad), np.random.default_rng(0))
    assert ei.value.detail == "reserved pattern name"


def test_assemble_scene_total_limit_with_microclusters():
    from radarsim.config import validate_config
    from radarsim.scene import build_scene
    from radarsim.scenarios import resolution_units
    slant, _g, az = resolution_units("X", 0.25)
    cell = slant * az
    # each surface plans 10 * A / cell * m = 6e6 points (<= 1e7 alone), together 1.2e7 > 1e7
    side = float(np.sqrt(6e6 / 64 / 10 * cell))
    ms = {"m": 64, "size_m": [0.0, 0.0, 0.0]}
    tg = [{"id": f"s{i}", "kind": "surface", "sigma0_db": -10.0, "density": 10, "microstructure": ms,
           "polygon_m": [[x0, -side / 2], [x0 + side, -side / 2], [x0 + side, side / 2], [x0, side / 2]]}
          for i, x0 in enumerate((-side - 1.0, 1.0))]
    vc = validate_config(_cfg(tg))
    rng = np.random.default_rng(0)
    st = rng.bit_generator.state
    with pytest.raises(SceneError) as ei:
        build_scene(vc, rng)
    assert ei.value.detail.startswith("too many sub-scatterers")
    assert rng.bit_generator.state == st                       # checked before sampling


# ---------------------------------------------------------------- P1-2 (2026-12-07)
def test_aspect_sigma_without_channel_pattern_unchanged():
    from radarsim.signal.geometry import aspect_sigma_phase, has_channel_pattern
    pats = (HalfspacePattern("w", (0.0, -1.0, 0.0)),)
    rng = np.random.default_rng(2)
    los = rng.normal(size=(4, 7, 3))
    los /= np.linalg.norm(los, axis=2, keepdims=True)
    sig = rng.uniform(0, 1, 7)
    pid = np.array([-1, 0, 0, -1, 0, -1, -1], np.int32)
    s, ph = aspect_sigma_phase(sig, pid, pats, los, rng.uniform(0, 6, 7), None)
    assert ph is None and np.array_equal(s, aspect_sigma(sig, pid, pats, los))
    assert not has_channel_pattern(pats)


# ---------------------------------------------------------------- P1-5 (2026-12-17)
def test_volume_rows_appended_after_all_targets():
    """UF-03-05 P1-5: the volume rows follow every target's rows; the ground keeps the polygon-surface rows."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import copy
    from p11_support import scene_of
    from p15_support import look_config, volume_target
    point = {"id": "p", "kind": "point", "position_m": [0.0, 20.0, 0.0], "sigma_m2": 1.0}
    forest = volume_target(half=8.0, h_v=4.0)
    sc, _ = scene_of(look_config(45.0, [forest, point], 25.0))
    rec = {r.id: r for r in sc.targets}
    vr = sc.volume_rows
    assert vr.stop == sc.n and vr.start == rec["p"].index.stop
    assert rec["forest"].index.stop == rec["p"].index.start
    assert rec["forest"].volume["volume_index"] == vr and rec["forest"].volume["n_volume"] == vr.stop - vr.start
    g = rec["forest"].index
    np.testing.assert_array_equal(sc.canopy.depth_m[g], 4.0)
    np.testing.assert_allclose(np.linalg.norm(sc.dipole_u[vr], axis=1), 1.0)
    assert np.all(sc.dipole_u[: vr.start] == 0.0) and np.all(sc.canopy.depth_m[rec["p"].index] == 0.0)
    plain = {k: v for k, v in copy.deepcopy(forest).items()
             if k not in ("vertices", "base_z_m", "canopy_height_m", "extinction_db_per_m", "gamma0_db", "density",
                          "ground", "kind")}
    plain.update(kind="surface", polygon_m=forest["vertices"], z_m=0.0, sigma0_db=-40.0, density=10)
    sc2, _ = scene_of(look_config(45.0, [plain, point], 25.0))
    for a in ("pos_m", "sigma_m2", "phase0_rad"):
        np.testing.assert_array_equal(getattr(sc, a)[: vr.start], getattr(sc2, a))


def test_canopy_attenuation_applied_to_single_bounce_rows_only():
    """UF-04-07 P1-5: rows past the canopy arrays (IF-10 equivalents) get factor 1."""
    import math
    from radarsim.signal.contributions import _canopy_factor
    from radarsim.types import CanopyRows, Scatterers
    cp = CanopyRows(np.array([2.0, 0.0]), np.array([[0.0, 0.0, 1.0]] * 2), np.array([0.1, 0.1]))
    sc = Scatterers(np.zeros((4, 3)), np.ones(4), np.zeros(4), np.full(4, -1, np.int32), canopy=cp)
    los = np.broadcast_to([0.0, math.sin(0.6), math.cos(0.6)], (3, 4, 3))
    f = _canopy_factor(sc, 0, 4, los)
    np.testing.assert_allclose(f[:, 0], math.exp(-0.4 / math.cos(0.6)), rtol=1e-14)
    assert np.all(f[:, 1:] == 1.0)
