"""UF-10-04 compute_visibility and the IF-04 illumination factor (UF-04-07/12/14) (REQ-032)."""
import dataclasses
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import scene_of, traced_of  # noqa: E402

from radarsim.errors import SignalError  # noqa: E402
from radarsim.raytracing import Intersector, compute_visibility  # noqa: E402
from radarsim.scenarios import (box0_building, box_building, ground0, mesh_config, rough_sigma0, rough_spm)  # noqa: E402
from radarsim.signal.geometry import illumination_factor, row_segments  # noqa: E402
from radarsim.testing import CPU  # noqa: E402
from radarsim.types import BlockPlan, VisibilityMask  # noqa: E402

RADAR = np.array([[0.0, 5000.0, 5000.0]])
PLAN = BlockPlan("block", 1.0, np.zeros(2, np.int32), np.zeros(1, np.int32), RADAR, np.zeros(3), np.zeros(2))


def _pt(tid, x, y, z=0.5):
    return {"id": tid, "kind": "point", "position_m": [x, y, z], "sigma_m2": 10.0}


def _vis(targets, shadow=True, plan=PLAN, **kw):
    sc, mesh = scene_of(mesh_config(targets, {"max_order": 1}, **kw))
    ix = Intersector(mesh, CPU)
    v, g, n, _ = compute_visibility(sc, mesh, ix, plan, shadow)
    return sc, mesh, v.unpack(), g, n


def test_point_targets_inside_and_outside_box_shadow():
    """REQ-032: a point 0.5 m above the ground at y = -10 m is hidden in every block, at y = -25 m seen in every block."""
    cfg = mesh_config([ground0((80.0, 80.0), sigma0_db=-15.0), box0_building(), _pt("in", 0.0, -10.0), _pt("out", 0.0, -25.0)],
                      {"max_order": 1}, aperture_fraction=0.5)
    _vc, _ps, sc, _m, tr, _w = traced_of(cfg)
    v = tr.scatterers.illumination.visibility.unpack()
    rec = {t.id: t.index.start for t in sc.targets}
    assert tr.blocks.n_blocks >= 2
    assert np.all(v[rec["in"]] == 0) and np.all(v[rec["out"]] == 1)


def test_shadow_length_matches_height_times_tan():
    """Ground points behind the box are dark up to h tan(theta) behind the back wall (45 deg, 10 m)."""
    sc, _m, v, _g, _n = _vis([ground0((40.0, 80.0), sigma0_db=-15.0), box0_building()])
    p = sc.pos_m[sc.targets[0].index]
    dark = v[sc.targets[0].index, 0] == 0
    mid = np.abs(p[:, 0]) < 5.0
    y = p[mid & dark, 1]
    assert abs(y.min() + 15.0) < 0.1                                  # -5 m - 10 m tan(45 deg)
    assert abs(y.max() - 5.0) < 0.1                                   # ground under the building up to the front wall
    assert np.all(dark[mid & (p[:, 1] > -14.8) & (p[:, 1] < 4.9)])
    assert not np.any(dark[np.abs(p[:, 0]) > 12.0])


def test_own_planar_face_never_occludes_displaced_points():
    """Points moved below or above their own flat face stay visible (P11-D15)."""
    sc, mesh = scene_of(mesh_config([ground0((20.0, 20.0), sigma0_db=-15.0), box0_building("b")], {"max_order": 1}))
    sl = sc.targets[0].index
    pos = np.array(sc.pos_m)
    out = np.abs(pos[sl, 1]) > 8.0                                    # outside the footprint
    far = out & (pos[sl, 1] > 0)
    pos[sl, 2] -= 0.05
    v, *_ = compute_visibility(dataclasses.replace(sc, pos_m=pos), mesh, Intersector(mesh, CPU), PLAN, True)
    assert np.all(v.unpack()[sl][far] == 1)


def test_shadow_false_keeps_all_but_grazing():
    """shadow = false keeps every point; only the grazing rule can zero a pair."""
    _sc, _m, v, g, n = _vis([ground0((80.0, 80.0), sigma0_db=-15.0), box0_building()], shadow=False)
    assert np.all(v == 1) and n == 0 and g == {}


def test_grazing_side_wall_is_zero_and_reported():
    """A rough SPM side wall at theta_loc ~ 89 deg contributes 0 and is reported, also with shadow = false."""
    s = rough_spm({"name": "concrete"})
    b = box_building("b", (0.0, 0.0), (20.0, 10.0), 10.0, s, s, rough_sigma0(-20.0))
    plan = dataclasses.replace(PLAN, radar_pos_m=np.array([[60.0, 5000.0, 5000.0]]))
    sc, mesh, v, g, _ = _vis([b], shadow=False, plan=plan, polarization="HH")
    east = [f.face_id for f in mesh.faces if f.normal is not None and f.normal[0] > 0.9][0]
    assert list(g) == [east] and g[east] == 1.0
    rec = next(f for f in sc.targets[0].faces if f.id == east)
    assert np.all(v[rec.index] == 0)
    cfg = mesh_config([b], {"max_order": 1}, polarization="HH")
    assert any(c == "MESH_FACE_GRAZING" and "b:wall" in d for c, d in traced_of(cfg)[5])


def test_packed_bits_roundtrip():
    """pack / unpack, also for a subset of rows and blocks."""
    v = np.random.default_rng(0).random((50, 21)) > 0.5
    m = VisibilityMask.pack(v)
    assert m.bits.shape == (50, 3) and np.array_equal(m.unpack(), v)
    assert np.array_equal(m.unpack(slice(5, 20), np.array([0, 20, 20, 3])), v[5:20][:, [0, 20, 20, 3]])


def test_result_independent_of_batch_size_and_workers():
    """The visibility does not depend on the batch size."""
    sc, mesh = scene_of(mesh_config([ground0((40.0, 60.0), sigma0_db=-15.0), box0_building()], {"max_order": 1}))
    ix = Intersector(mesh, CPU)
    a = compute_visibility(sc, mesh, ix, PLAN, True, 2e9)
    b = compute_visibility(sc, mesh, ix, PLAN, True, 1.0)
    assert np.array_equal(a[0].bits, b[0].bits) and a[2] == b[2]


# ---------------------------------------------------------------- IF-04
def _lit(cfg):
    from radarsim.testing import synthesis_setup
    vc, ps, sc, wf, ta, src = synthesis_setup(cfg)
    tr = traced_of(cfg)[4]
    return vc, ps, sc, wf, ta, src, tr.scatterers


def _source(cfg, sc, vc, ps, ta):
    from radarsim.signal.contributions import make_pulse_contributions
    from radarsim.signal.echo import radar_params
    return make_pulse_contributions(ps, sc, radar_params(vc), ta, vc["radar.pulse_width_s"], None)


SMALL = dict(targets=[ground0((16.0, 40.0), sigma0_db=-15.0), box_building("b", (0.0, 0.0), (8.0, 4.0), 6.0, rough_sigma0(-10.0),
                                                                          rough_sigma0(-10.0), rough_sigma0(-10.0))],
             raytracing={"max_order": 1}, grid_cells=(60, 10))


def test_illumination_factor_zeroes_hidden_pairs():
    """Pairs of hidden (scatterer, block) are left out; the others keep their amplitude."""
    cfg = mesh_config(**SMALL)
    vc, ps, sc, _wf, ta, src, lit = _lit(cfg)
    base = list(src.iter_blocks(64))
    dark = list(_source(cfg, lit, vc, ps, ta).iter_blocks(64))
    v = lit.illumination.visibility.unpack()
    for a, b in zip(base, dark):
        keep = v[a.scat_index, lit.illumination.block_of_pulse[a.pulse_index]] == 1
        assert np.array_equal(a.scat_index[keep], b.scat_index) and np.array_equal(a.amp_sqrt_w[keep], b.amp_sqrt_w)
    assert sum(b.m for b in dark) < sum(a.m for a in base)


def test_all_visible_is_bit_identical():
    """With every bit set the contributions equal those without illumination."""
    cfg = mesh_config(**SMALL)
    vc, ps, sc, _wf, ta, src, lit = _lit(cfg)
    bits = np.full_like(lit.illumination.visibility.bits, 255)
    ill = dataclasses.replace(lit.illumination, visibility=VisibilityMask(bits, lit.illumination.visibility.n_blocks))
    b = _source(cfg, dataclasses.replace(lit, illumination=ill), vc, ps, ta)
    for p, q in zip(src.iter_blocks(64), b.iter_blocks(64)):
        for f in ("scat_index", "pulse_index", "amp_sqrt_w", "tau0_s", "tau_rate", "phase0_rad"):
            assert np.array_equal(getattr(p, f), getattr(q, f)), f


def test_synthesizer_without_illumination_is_rejected():
    """A synthesis method that does not declare the capability is refused instead of ignoring the shadow."""
    from radarsim.signal import registry
    from radarsim.testing import run_chain

    class Plain(registry.RawSynthesizer):
        name = "plain_test"
        version = "0"

    registry.register_raw_synthesizer(Plain)
    try:
        cfg = mesh_config(**SMALL)
        cfg["synthesis"] = {"method": "plain_test"}
        with pytest.raises(SignalError) as ei:
            run_chain(cfg, "echo")
        assert ei.value.code == "synthesizer_contract" and "illumination" in str(ei.value)
    finally:
        registry.unregister_raw_synthesizer("plain_test")


def test_inactive_equivalent_rows_are_skipped():
    """Equivalent rows are evaluated only for pulses of their blocks, with the same result as evaluating all rows."""
    s = rough_spm({"name": "concrete"})
    cfg = mesh_config([ground0((12.0, 24.0)), box_building("b", (0.0, 0.0), (6.0, 4.0), 4.0, s, rough_sigma0(-15.0),
                                                           rough_sigma0(-20.0))], {"max_order": 2, "ray_spacing_lambda": 2.0},
                      polarization="HH", grid_cells=(60, 10))
    lit = traced_of(cfg)[4].scatterers
    il, n = lit.illumination, lit.n_base
    assert lit.n > n
    for k0 in range(0, len(il.block_of_pulse), 40):
        k1 = min(k0 + 8, len(il.block_of_pulse))
        seg = row_segments(lit, k0, k1)
        assert seg[0] == (0, n)
        blocks = np.unique(il.block_of_pulse[k0:k1])
        on = np.array([any(a <= b < e for b in blocks) for a, e in il.row_blocks[n:]])
        lo, hi = seg[1] if len(seg) > 1 else (n, n)
        assert not np.any(on[:lo - n]) and not np.any(on[hi - n:])
        f = illumination_factor(lit, slice(k0, k1), lo, hi)
        assert set(np.unique(f)) <= {0.0, 1.0} and np.array_equal(f.any(axis=0), on[lo - n:hi - n])


# ---------------------------------------------------------------- P1-5 (2026-12-17)
def test_volume_rows_shadowed_at_their_height():
    """UF-10-04 P1-5: canopy rows behind a box are hidden exactly when the line to the block-centre radar position meets
    the back wall below its top (tri_id -1 rule, judged at each row's own 3D position)."""
    from p15_support import volume_target
    from radarsim.scenarios import box_building, mesh_config, rough_sigma0
    s = rough_sigma0(-10.0)
    box = box_building("b", (0.0, 0.0), (20.0, 10.0), 15.0, s, s, s)
    forest = volume_target(vertices=[[-8.0, -5.0], [8.0, -5.0], [8.0, -30.0], [-8.0, -30.0]], h_v=5.0)
    cfg = mesh_config([box, forest], {"max_order": 1}, polarization="HH", aperture_fraction=0.25,
                      grid_cells=(80, 40))
    _vc, _ps, sc, _mesh, traced, _w = traced_of(cfg)
    vr = sc.volume_rows
    p = np.asarray(sc.pos_m[vr])
    vis = traced.scatterers.illumination.visibility.unpack(None)[vr]
    for b in range(traced.blocks.radar_pos_m.shape[0]):
        R = traced.blocks.radar_pos_m[b]
        t = (-5.0 - p[:, 1]) / (R[1] - p[:, 1])
        zw = p[:, 2] + t * (R[2] - p[:, 2])
        xw = p[:, 0] + t * (R[0] - p[:, 0])
        hidden = (zw < 15.0) & (np.abs(xw) < 10.0)
        clear = (np.abs(zw - 15.0) > 0.05) & (np.abs(np.abs(xw) - 10.0) > 0.05)
        assert np.array_equal(vis[clear, b] == 0, hidden[clear]), b
        assert hidden.any() and (~hidden).any()
