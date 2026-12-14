"""UF-08-32 measure_shadow, UF-08-35 measure_line (REQ-032, REQ-034)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import canonical_mesh, traced_of  # noqa: E402

from radarsim.evaluation.metrics import Skipped
from radarsim.evaluation.raytracing_eval import measure_line, measure_shadow

X = np.arange(-30.0, 30.0, 0.5)
Y = np.arange(-40.0, 40.0, 0.15)
GR = 0.35


def _profile(lo=-15.0, hi=5.0, dark=-45.0):
    p = np.full(Y.shape, -15.0)
    p[(Y >= lo) & (Y <= hi)] = dark
    p[(Y > hi) & (Y <= 15.0)] = -5.0
    return np.repeat(p[:, None], X.size, axis=1)


def test_shadow_edges_on_synthetic_profile():
    """Edges of a synthetic shadow are found to half a sample."""
    m = measure_shadow(_profile(), X, Y, (-10.0, 10.0), (-15.0, 5.0), (5.0, 15.0), GR)
    assert abs(m["measured_dark_m"][0] + 15.0) <= 0.15 and abs(m["measured_dark_m"][1] - 5.0) <= 0.15
    m = measure_shadow(_profile(-12.0), X, Y, (-10.0, 10.0), (-15.0, 5.0), (5.0, 15.0), GR)
    assert abs(m["measured_dark_m"][0] + 12.0) <= 0.15


def test_shadow_edge_is_6_db_below_the_bright_side():
    """Q-37: on a linear dB ramp the far edge is 6 dB below the ground and the near edge 6 dB below the layover, the
    first one met from the middle of the shadow; a later dip of the ground does not count."""
    ramp = np.interp(Y, [-20.0, -15.0, -10.0, 0.0, 5.0, 10.0, 15.5, 15.6],
                     [-15.0, -25.0, -45.0, -45.0, -25.0, -5.0, -5.0, -15.0])
    ramp[np.abs(Y + 18.5) < 0.2] = -40.0
    m = measure_shadow(np.repeat(ramp[:, None], X.size, axis=1), X, Y, (-10.0, 10.0), (-15.0, 5.0), (9.0, 15.0), GR)
    assert abs(m["measured_dark_m"][0] + 17.0) < 0.2 and abs(m["measured_dark_m"][1] - 8.5) < 0.2


def test_shadow_depth_and_outside_delta():
    """Depth is the outside level minus the dark level; the outside change is relative to the reference image."""
    ref = np.full((Y.size, X.size), -15.3)
    m = measure_shadow(_profile(), X, Y, (-10.0, 10.0), (-15.0, 5.0), (5.0, 15.0), GR, ref)
    assert abs(m["depth_db"] - 30.0) < 0.1 and abs(m["outside_delta_db"] - 0.3) < 1e-6


def test_shadow_skipped_when_edge_missing():
    """No edge, a too short shadow or no outside ground is skipped with a reason."""
    flat = np.full((Y.size, X.size), -15.0)
    with pytest.raises(Skipped, match="no shadow edge"):
        measure_shadow(flat, X, Y, (-10.0, 10.0), (-15.0, 5.0), (5.0, 15.0), GR)
    with pytest.raises(Skipped, match="too short"):
        measure_shadow(flat, X, Y, (-10.0, 10.0), (4.0, 5.0), (5.0, 15.0), GR)
    with pytest.raises(Skipped, match="no ground"):
        measure_shadow(flat, X, Y, (-10.0, 10.0), (-39.0, 5.0), (5.0, 39.5), GR)


def _line(L=30.0, at=5.0, level=10.0):
    s = np.full((Y.size, X.size), -60.0)
    g = level + 10 * np.log10(np.exp(-((Y - at) / 0.25) ** 2) + 1e-9)
    on = np.abs(X) <= L / 2
    s[:, on] = np.maximum(s[:, on], g[:, None])
    return s


def test_line_position_and_length_on_synthetic_line():
    """Position to a tenth of a cell, length to the azimuth smoothing."""
    m = measure_line(_line(at=5.07), X, Y, 5.0, (-15.0, 15.0), GR, 1.0)
    assert abs(m["measured_line_m"] - 5.07) < 0.035 and abs(m["length_m"] - 30.5) <= 2.0
    assert m["line_pixels"].any() and not m["line_pixels"][np.abs(Y - 5.0) > 0.71].any()


def test_line_energy_matches_point_rcs_normalisation():
    """The line energy is sum(sigma0) times the pixel area, like the integrated point RCS."""
    s = _line()
    rows, cols = np.abs(Y - 5.0) <= 2 * GR, np.abs(X) <= 17.0
    want = (10 ** (s[np.ix_(rows, cols)] / 10)).sum() * 0.5 * 0.15
    assert abs(measure_line(s, X, Y, 5.0, (-15.0, 15.0), GR, 1.0)["energy_m2"] / want - 1) < 1e-9


def test_line_skipped_when_outside_grid():
    """A line outside the grid or without a peak is skipped."""
    with pytest.raises(Skipped, match="outside grid"):
        measure_line(_line(), X, Y, 39.5, (-15.0, 15.0), GR, 1.0)
    ramp = np.repeat(Y[:, None], X.size, axis=1)
    with pytest.raises(Skipped, match="no line peak"):
        measure_line(ramp, X, Y, 5.0, (-15.0, 15.0), GR, 1.0)


# ---------------------------------------------------------------- UF-08-12 / UF-08-34 / UF-08-36 preconditions
def _bounce_scene(front, channel="HH"):
    from radarsim.scenarios import box_building, ground0, mesh_config, rough_sigma0
    return mesh_config([ground0((12.0, 24.0)), box_building("b", (0.0, 0.0), (6.0, 4.0), 4.0, front, rough_sigma0(-15.0),
                                                            rough_sigma0(-20.0))],
                       {"max_order": 2, "ray_spacing_lambda": 2.0}, polarization=channel, grid_cells=(90, 20))


def _bounce_metrics(cfg):
    from radarsim.evaluation.raytracing_eval import raytracing_metrics
    vc, ps, sc, _m, tr, _w = traced_of(cfg)
    ny, nx = 200, 80
    x, y = np.linspace(-8.0, 8.0, nx), np.linspace(-14.0, 14.0, ny)
    metrics = {"skipped": []}
    md = {"raytracing": tr.summary.as_dict(), "noise": {"enabled": False}}
    arr = {"sigma0_db": np.repeat(-20.0 - np.abs(y - 2.0)[:, None], nx, axis=1), "slc": np.zeros((ny, nx))}
    raytracing_metrics({"double_bounce"}, md, arr, sc, ps, vc, {}, (x, y, 0.0), metrics)
    return vc, ps, sc, md, metrics


def test_double_bounce_with_oh_wall_is_skipped_not_raised():
    """IF-08: a wall whose model has no independent prediction is skipped with a reason; the run goes on."""
    oh = {"surface": "rough", "scattering": {"model": "oh", "rms_height_m": 5e-3}, "density": 10,
          "material": {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}}
    metrics = _bounce_metrics(_bounce_scene(oh))[-1]
    assert metrics["double_bounce"] == []
    assert [(s["target"], s["metric"]) for s in metrics["skipped"]] == [("b", "double_bounce")]
    assert "oh" in metrics["skipped"][0]["reason"]


def test_cross_pol_run_has_no_copol_prediction():
    """UF-08-34: an HV run predicts no coherent line and no HH/VV ratio."""
    from radarsim.evaluation.raytracing_eval import building_geometry, double_bounce_prediction
    from radarsim.scenarios import rough_spm
    vc, ps, sc, md, metrics = _bounce_metrics(_bounce_scene(rough_spm({"name": "concrete"}), "HV"))
    b = building_geometry(vc, ps.pos_m, ps.vel_mps)[0]
    pr = double_bounce_prediction(b, vc, md, sc, ps.pos_m)
    assert pr["energy_m2"]["coherent"] == 0.0 and pr["hh_vv_db"] is None and pr["phase_hhvv_deg"] is None
    assert len(metrics["double_bounce"]) == 1


def test_trihedral_turned_away_from_the_radar_is_skipped():
    """UF-08-36: the trihedral prediction holds on its axis; more than 5 deg off it is skipped."""
    from radarsim.evaluation.raytracing_eval import mesh_target_off_axis_deg
    from radarsim.scenarios import mesh_config
    t = canonical_mesh("trihedral", "t", (0.0, 0.0, 0.0))
    cfg = mesh_config([t], {"max_order": 3}, polarization="HH")
    vc, ps, *_ = traced_of(cfg)
    assert mesh_target_off_axis_deg("t", vc, ps.pos_m) < 0.1
    a = np.radians(10.0)
    turn = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    t = {**t, "vertices_m": (np.array(t["vertices_m"]) @ turn.T).tolist()}
    vc2, *_ = traced_of(mesh_config([t], {"max_order": 3}, polarization="HH"))
    assert 5.0 < mesh_target_off_axis_deg("t", vc2, ps.pos_m) < 10.0
    from radarsim.evaluation.raytracing_eval import raytracing_metrics
    metrics = {"skipped": []}
    raytracing_metrics({"mesh_rcs"}, {"raytracing": {}}, {"sigma0_db": np.zeros((2, 2)), "slc": np.zeros((2, 2))}, None, ps,
                       vc2, {"mesh_targets": [{"target": "t", "shape": "trihedral", "dims_m": [1.0],
                                               "position_m": [0.0, 0.0, 0.0]}]}, (X, Y, 0.0), metrics)
    assert metrics["mesh_rcs"] == [] and metrics["skipped"][0]["reason"] == "trihedral not facing radar"


# ---------------------------------------------------------------- UF-08-37 refusals
def _bundle(tmp_path, name, slc, grid=1):
    return name, {"imaging": {"grid": grid}, "raytracing": {"n_blocks": 1}}, {"slc": slc}


def test_block_update_refuses_bad_references(monkeypatch, tmp_path):
    """UF-08-37: an empty reference, another grid or another scene is an error; identical SLCs are recorded as -400 dB."""
    import radarsim.evaluation.evaluate as ev
    from radarsim.errors import EvaluationError
    from radarsim.evaluation import evaluate_block_update
    vc, ps, *_ = traced_of(_bounce_scene({"surface": "rough", "sigma0_db": -15.0, "density": 10}))
    other = traced_of(_bounce_scene({"surface": "rough", "sigma0_db": -16.0, "density": 10}))[0]
    ones, axes = np.ones((4, 4), np.complex64), (np.arange(4.0), np.arange(4.0), 0.0)
    monkeypatch.setattr(ev, "load_bundle", lambda b: (b[1], b[2]))
    monkeypatch.setattr(ev, "_grid_axes", lambda md: axes)
    spec = {"default_block_deg": 0.8, "platform_state": ps}
    good, vcs = _bundle(tmp_path, "p", ones), {"pulse": vc, 0.8: vc}

    def run(pulse, block, v):
        import json
        return json.loads(evaluate_block_update(pulse, {0.8: block}, v, spec, tmp_path).read_text(encoding="utf-8"))
    with pytest.raises(EvaluationError, match="empty reference"):
        run(_bundle(tmp_path, "z", 0 * ones), good, vcs)
    with pytest.raises(EvaluationError, match="grid mismatch"):
        run(good, _bundle(tmp_path, "g", ones, grid=2), vcs)
    with pytest.raises(EvaluationError, match="scene mismatch"):
        run(good, good, {"pulse": vc, 0.8: other})
    out = run(good, good, vcs)
    assert out["candidates"][0]["diff_energy_db"] == -400.0 and out["default_passes"] is True


# ---------------------------------------------------------------- UF-08-12 P1-1 skip paths
WANT = {"shadow", "double_bounce", "mesh_rcs"}
PLATE = {"mesh_targets": [{"target": "p", "shape": "plate", "dims_m": [1.0, 1.0], "position_m": [0.0, 0.0, 0.0]}]}


def _skips(targets, products=("slc", "beta0_db", "sigma0_db"), raytracing=True, want=WANT):
    """{(target, metric): reason} of raytracing_metrics on a flat image."""
    from radarsim.evaluation.raytracing_eval import raytracing_metrics
    from radarsim.scenarios import mesh_config
    vc, ps, sc, _m, tr, _w = traced_of(mesh_config(targets, {"max_order": 1}, polarization="HH", grid_cells=(90, 20)))
    arr = {k: np.full((Y.size, X.size), -15.0) for k in products}
    metrics = {"skipped": []}
    md = {"noise": {"enabled": False}, **({"raytracing": tr.summary.as_dict()} if raytracing else {})}
    raytracing_metrics(want, md, arr, sc, ps, vc, PLATE, (X, Y, 0.0), metrics)
    return {(s.get("target"), s["metric"]): s["reason"] for s in metrics["skipped"]}


def _box(tid="b", y=0.0):
    from radarsim.scenarios import box_building, rough_sigma0
    return box_building(tid, (0.0, y), (6.0, 4.0), 4.0, *[rough_sigma0(-15.0)] * 3)


def _ground():
    from radarsim.scenarios import ground0
    return ground0((20.0, 60.0), sigma0_db=-15.0)


def test_metrics_skipped_without_raytracing_metadata():
    """A bundle without metadata.raytracing skips all three metrics."""
    assert _skips([_ground(), _box()], raytracing=False) == {(None, m): "no raytracing" for m in WANT}


def test_metrics_skipped_when_products_are_missing():
    """Each metric names the product it needs."""
    r = _skips([_ground(), _box()], products=("slc",))
    assert "beta0_db" in r[("b", "shadow")] and "sigma0_db" in r[("b", "double_bounce")] and "sigma0_db" in r[("p", "mesh_rcs")]


def test_metrics_skipped_when_the_prediction_premise_fails():
    """A turned building and a building without ground below it are skipped with the premise as the reason."""
    a = np.radians(10.0)
    b = _box()
    b["footprint_m"] = (np.array(b["footprint_m"]) @ [[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]).tolist()
    for targets, why in (([_ground(), b], "not a box"), ([_box()], "no flat ground")):
        r = _skips(targets, want={"shadow", "double_bounce"})
        assert why in r[("b", "shadow")] and why in r[("b", "double_bounce")]


def test_metrics_skipped_when_another_building_overlaps():
    """A building whose line lies in the shadow of the one in front, or whose shadow end lies in the layover of the one
    behind, is skipped."""
    r = _skips([_ground(), _box(), _box("front", 7.0), _box("back", -7.0)], want={"shadow", "double_bounce"})
    assert "line overlaps" in r[("b", "double_bounce")] and "far edge overlaps" in r[("b", "shadow")]


def test_polarimetric_double_bounce_needs_both_channels():
    """UF-08-30: without HH or VV the double-bounce entry is skipped."""
    from radarsim.evaluation.raytracing_eval import polarimetric_double_bounce
    out, skip = polarimetric_double_bounce({"HH": None}, {}, {}, None, None, (X, Y, 0.0))
    assert out == [] and skip == [{"metric": "double_bounce", "reason": "needs HH and VV"}]
