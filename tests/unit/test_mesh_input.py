"""UF-01-09 load_mesh_source, UF-01-10 check_mesh_rules (REQ-031)."""
import copy
import hashlib
import math
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p11_support import (BOX0_TRIS, BOX0_VERTS, GROUPS_ROUGH, box0_stl_ascii, box0_stl_binary, obj_text,  # noqa: E402
                         scene_of)

from radarsim.config import validate_config  # noqa: E402
from radarsim.config.mesh import load_mesh_source  # noqa: E402
from radarsim.errors import ConfigError  # noqa: E402
from radarsim.scenarios import (box0_building, box_building, mesh_config, rough_sigma0, rough_spm)  # noqa: E402

RT1 = {"max_order": 1, "shadow": True}


def _inline(**kw):
    return {"id": "m", "kind": "mesh", "vertices_m": BOX0_VERTS, "triangles": BOX0_TRIS, "groups": GROUPS_ROUGH, **kw}


def _rule(cfg):
    with pytest.raises(ConfigError) as ei:
        validate_config(cfg)
    return ei.value.violated_rule


def _file_spec(path, units=1.0, translate=(0.0, 0.0, 0.0), yaw=0.0):
    return {"id": "m", "file": str(path), "units_m": units, "transform": {"translate_m": list(translate), "yaw_rad": yaw}}


def test_box0_from_five_sources_has_same_geometry(tmp_path):
    """Given BOX0 as a building, inline, OBJ in metres, ASCII STL and binary STL in millimetres, When the scene is
    built, Then every source gives 10 triangles, the same face areas, BOX0 vertices and outward normals, and
    scene_truth carries n_triangles and source."""
    (tmp_path / "b.obj").write_text(obj_text(), encoding="utf-8")
    (tmp_path / "a.stl").write_text(box0_stl_ascii(1000.0), encoding="ascii")
    (tmp_path / "b.stl").write_bytes(box0_stl_binary(1000.0))
    files = {"obj": ("b.obj", 1.0), "ascii": ("a.stl", 1e-3), "binary": ("b.stl", 1e-3)}
    targets = {"building": box0_building("m"), "inline": _inline()}
    for k, (f, u) in files.items():
        targets[k] = {"id": "m", "kind": "mesh", "file": str(tmp_path / f), "units_m": u, "groups": GROUPS_ROUGH}
    box = np.array(sorted({tuple(v) for v in BOX0_VERTS}))
    for k, t in targets.items():
        sc, mesh = scene_of(mesh_config([t], RT1))
        assert mesh.n_triangles == 10, k
        c = mesh.vertices_m[mesh.triangles].mean(axis=1)
        assert np.all(np.einsum("ij,ij->i", mesh.tri_normal, c - [0.0, 0.0, 5.0]) > 0), k
        for v in mesh.vertices_m:
            assert np.min(np.abs(box - v).max(axis=1)) <= 1e-9, (k, v)
        areas = {}
        for n, a in zip(mesh.tri_normal, mesh.tri_area_m2):
            key = tuple(np.round(n).astype(int))
            areas[key] = areas.get(key, 0.0) + a
        want = {(0, 1, 0): 200.0, (0, -1, 0): 200.0, (1, 0, 0): 100.0, (-1, 0, 0): 100.0, (0, 0, 1): 200.0}
        assert areas.keys() == want.keys() and all(abs(areas[q] - want[q]) <= 1e-9 for q in want), k
        truth = sc.targets[0].summary()
        assert truth["n_triangles"] == 10
        if k in files:
            data = (tmp_path / files[k][0]).read_bytes()
            assert truth["source"]["sha256"] == hashlib.sha256(data).hexdigest()
            assert truth["source"]["units_m"] == files[k][1]
        else:
            assert truth["source"] == k


def test_obj_face_forms_and_negative_indices(tmp_path):
    """f accepts v, v/vt, v//vn, v/vt/vn and indices counted from the end."""
    p = tmp_path / "q.obj"
    p.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nvt 0 0\nvn 0 0 1\nf 1/1/1 2//1 3/1\nf -4 -2 -1\n", encoding="utf-8")
    src, w = load_mesh_source(_file_spec(p))
    assert src.triangles.tolist() == [[0, 1, 2], [0, 2, 3]] and w == []


def test_obj_usemtl_groups_and_polygon_fan(tmp_path):
    """usemtl names the groups; a polygon is split as a fan from its first vertex."""
    p = tmp_path / "q.obj"
    p.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nv 0 2 0\nusemtl wall\nf 1 2 3 4\nusemtl roof\nf 4 3 5\n", encoding="utf-8")
    src, _ = load_mesh_source(_file_spec(p))
    assert src.group_names == ("wall", "roof") and src.tri_group.tolist() == [0, 0, 1]
    assert src.triangles.tolist() == [[0, 1, 2], [0, 2, 3], [3, 2, 4]]


def test_obj_skipped_statements_warn_with_count(tmp_path):
    """Statements outside the grammar are skipped with a count; the silent list gives no warning."""
    p = tmp_path / "q.obj"
    p.write_text("# c\nmtllib a.mtl\no x\ng y\ns off\nv 0 0 0\nv 1 0 0\nv 0 1 0\nl 1 2\np 1\nvp 0 0\nf 1 2 3\n", encoding="utf-8")
    src, w = load_mesh_source(_file_spec(p))
    assert src.n_skipped_statements == 3
    assert [c for c, _ in w] == ["MESH_SKIPPED_STATEMENTS"] and "3" in w[0][1]


def test_stl_binary_starting_with_solid_is_read_as_binary(tmp_path):
    """A binary STL whose header starts with 'solid' is recognised by its length."""
    p = tmp_path / "b.stl"
    p.write_bytes(box0_stl_binary(1.0, header=b"solid exported"))
    src, _ = load_mesh_source(_file_spec(p))
    assert len(src.triangles) == 10 and len(src.vertices_m) == 8


def test_stl_normal_mismatch_warns(tmp_path):
    """Stored normals opposite to the winding warn; zero normals do not count; the winding decides."""
    p = tmp_path / "b.stl"
    p.write_bytes(box0_stl_binary(1.0, flip_normals=True))
    src, w = load_mesh_source(_file_spec(p))
    assert src.normal_mismatch_fraction == 1.0 and [c for c, _ in w] == ["MESH_NORMAL_MISMATCH"]
    p.write_bytes(box0_stl_binary(1.0, zero_normals=True))
    src, w = load_mesh_source(_file_spec(p))
    assert src.normal_mismatch_fraction == 0.0 and w == []


def test_units_yaw_translate_order(tmp_path):
    """Coordinates are scaled, rotated about z, then translated."""
    p = tmp_path / "q.obj"
    p.write_text("v 1000 0 0\nv 0 1000 0\nv 0 0 1000\nf 1 2 3\n", encoding="utf-8")
    src, _ = load_mesh_source(_file_spec(p, 1e-3, (10.0, 20.0, 30.0), math.radians(90.0)))
    np.testing.assert_allclose(src.vertices_m, [[10.0, 21.0, 30.0], [9.0, 20.0, 30.0], [10.0, 20.0, 31.0]], atol=1e-12)


def test_missing_file_and_unknown_extension_raise(tmp_path):
    """Missing file, unknown extension, broken OBJ, truncated binary STL."""
    (tmp_path / "bad.obj").write_text("v 0 0 x\n", encoding="utf-8")
    (tmp_path / "bad.stl").write_bytes(b"\0" * 80 + struct.pack("<I", 5) + b"\0" * 10)
    for name, rule in (("no.obj", "source_unreadable"), ("a.ply", "unsupported_format"), ("bad.obj", "parse_error"),
                       ("bad.stl", "parse_error")):
        with pytest.raises(ConfigError) as ei:
            load_mesh_source(_file_spec(tmp_path / name))
        assert ei.value.violated_rule == rule, name


def test_req031_nine_invalid_configs_raise_expected_rules(tmp_path):
    """The nine invalid configs of REQ-031 raise the listed rules."""
    tiny = [[0, 0, 0], [1e-4, 0, 0], [0, 2e-4, 0]]
    base = mesh_config([_inline()], RT1)
    cases = []
    for t, rule in ((_inline(triangles=[[0, 1, 99]]), "out_of_range"),
                    (_inline(vertices_m=tiny, triangles=[[0, 1, 2]]), "degenerate_parameter"),
                    ({"id": "m", "kind": "mesh", "file": str(tmp_path / "no.obj"), "units_m": 1.0, "groups": GROUPS_ROUGH},
                     "source_unreadable"),
                    ({"id": "m", "kind": "mesh", "file": "a.ply", "units_m": 1.0, "groups": GROUPS_ROUGH},
                     "unsupported_format"),
                    ({"id": "m", "kind": "mesh", "file": "a.stl", "groups": GROUPS_ROUGH}, "missing_required"),
                    (_inline(groups={"default": {"surface": "smooth", "material": {"name": "metal"}, "sigma0_db": -10.0}}),
                     "conflicting_fields")):
        c = copy.deepcopy(base)
        c["scene"]["targets"] = [t]
        cases.append((c, rule))
    c = copy.deepcopy(base)
    c["scene"]["targets"] = [{"id": "p", "kind": "point", "position_m": [0, 0, 0], "sigma_m2": 1.0}]
    cases.append((c, "unknown_key"))
    cases.append((mesh_config([_inline()], {"shadow": True}), "missing_required"))
    cases.append((mesh_config([_inline()], {"max_order": 2}), "missing_required"))
    for i, (cfg, rule) in enumerate(cases):
        assert _rule(cfg) == rule, i


def test_grazing_side_wall_config_is_accepted():
    """Side walls of a rough SPM box reach theta_loc ~ 89 deg and the config is still valid (P1-A29)."""
    s = rough_spm({"name": "concrete"})
    b = box_building("b", (0.0, 0.0), (20.0, 10.0), 10.0, s, s, rough_sigma0(-20.0))
    vc = validate_config(mesh_config([b], {"max_order": 1}, polarization="HH"))
    assert math.degrees(vc.derived.mesh_face_incidence_rad["b:wall:1"][1]) > 85.0


def test_oh_face_below_ten_degrees_is_rejected():
    """A roof-like Oh triangle facing the radar (theta_loc < 10 deg) is out of validity; a tilted one is not."""
    oh = {"surface": "rough", "scattering": {"model": "oh", "rms_height_m": 5e-3},
          "material": {"name": "soil", "soil": {"mv": 0.2, "sand_pct": 40.0, "clay_pct": 20.0}}}
    s2 = math.sqrt(0.5)
    facing = [[-1, 0, 0], [0, s2, -s2], [0, -s2, s2]]
    def cfg(v, tri):
        return mesh_config([{"id": "m", "kind": "mesh", "vertices_m": v, "triangles": tri, "groups": {"default": oh}}],
                           {"max_order": 1}, polarization="HH")
    n = np.cross(np.subtract(facing[1], facing[0]), np.subtract(facing[2], facing[0]))
    tri = [[0, 1, 2]] if n @ [0, 1, 1] > 0 else [[0, 2, 1]]
    assert _rule(cfg(facing, tri)) == "model_out_of_validity"
    validate_config(cfg([[-1, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]]))


def test_footprint_winding_and_self_intersection():
    """Clockwise and self-crossing footprints are degenerate; height 0 and a wall list of the wrong length out of range."""
    b = box0_building()
    cw, cross, flat, walls = (copy.deepcopy(b) for _ in range(4))
    cw["footprint_m"] = cw["footprint_m"][::-1]
    cross["footprint_m"] = [[0, 0], [10, 10], [10, 0], [0, 10]]
    flat["height_m"] = 0.0
    walls["walls"] = walls["walls"][:2]
    for t, rule in ((cw, "degenerate_parameter"), (cross, "degenerate_parameter"), (flat, "out_of_range"),
                    (walls, "out_of_range")):
        assert _rule(mesh_config([t], RT1)) == rule


def test_block_deg_boundary_at_processed_aperture():
    """block_deg equal to the processed aperture passes; above it and zero are out of range."""
    psi = math.degrees(validate_config(mesh_config([box0_building()], RT1)).derived.processed_aperture_rad)
    vc = validate_config(mesh_config([box0_building()], {**RT1, "block_deg": psi}))
    assert vc.derived.raytracing_block_deg == psi
    for b in (psi * 1.001, 0.0, -1.0):
        assert _rule(mesh_config([box0_building()], {**RT1, "block_deg": b})) == "out_of_range"


def test_config_without_mesh_skips_mesh_rules():
    """A config without mesh targets and raytracing keys has no mesh quantities."""
    from radarsim.scenarios import geom0_config
    vc = validate_config(geom0_config("X"))
    assert vc.derived.meshes == {} and vc.derived.raytracing_block_deg is None
    assert not any(k.startswith("raytracing") for k in vc.values)


def _without(d, *keys):
    return {k: v for k, v in d.items() if k not in keys}


def _surface(**kw):
    return _inline(groups={"default": {**GROUPS_ROUGH["default"], **kw}})


FILE = {"id": "m", "kind": "mesh", "file": "a.obj", "units_m": 1.0, "groups": GROUPS_ROUGH}


@pytest.mark.parametrize("target, rule", [
    (_inline(vertices_m=[[0, 0, "x"]] * 3), "type_mismatch"), (_inline(vertices_m=[[0, 0, float("nan")]] * 3), "non_finite"),
    (_inline(vertices_m="box"), "type_mismatch"), (_inline(vertices_m=[[0, 0]] * 3), "type_mismatch"),
    (_inline(triangles=[[0, 1, 2.5]]), "type_mismatch"), (_inline(triangles=[]), "degenerate_parameter"),
    (_inline(triangles=[[0, 1, 1]]), "degenerate_parameter"), (_inline(colour="red"), "unknown_key"),
    (_without(_inline(), "groups"), "missing_required"), (_without(_inline(), "triangles"), "missing_required"),
    (_inline(id=3), "type_mismatch"), (_inline(groups=[1]), "type_mismatch"), (_inline(groups={"default": 3}), "type_mismatch"),
    (_inline(groups={"other": GROUPS_ROUGH["default"]}), "missing_required"),
    (_inline(triangle_groups=["a"]), "type_mismatch"),
    (_surface(colour="red"), "unknown_key"), (_surface(surface="shiny"), "invalid_choice"),
    (_inline(groups={"default": _without(GROUPS_ROUGH["default"], "surface")}), "missing_required"),
    (_surface(density=10.5), "type_mismatch"), (_surface(texture={"model": "k", "nu": 1.0, "patch_m": 1.0}), "invalid_choice"),
    (_surface(texture={"nu": 0.1, "patch_m": 1.0}), "out_of_range"), (_surface(texture={"nu": 1.0, "patch_m": 0.0}), "out_of_range"),
    ({**FILE, "vertices_m": BOX0_VERTS}, "conflicting_fields"), ({**FILE, "file": 3}, "type_mismatch"),
    ({**FILE, "units_m": -1.0}, "out_of_range"), ({**FILE, "transform": "up"}, "type_mismatch"),
    ({**FILE, "transform": {"scale": 2.0}}, "unknown_key"),
    ({**box0_building("b"), "walls": "brick"}, "type_mismatch"), ({**box0_building("b"), "height_m": 0.0}, "out_of_range"),
    ({**box0_building("b"), "walls": [rough_sigma0(-10.0)] * 3}, "out_of_range"),
    ({**box0_building("b"), "footprint_m": box0_building("b")["footprint_m"][::-1]}, "degenerate_parameter"),
    ({**box0_building("b"), "roof": {"surface": "smooth"}}, "missing_required"),
])
def test_invalid_mesh_target_raises_its_rule(target, rule):
    """UF-01-02 / UF-01-10: each malformed mesh or building target is refused with the rule of the boundary table."""
    assert _rule(mesh_config([target], RT1)) == rule


def test_face_id_clash_and_triangle_limit_are_refused(monkeypatch):
    """Face ids must differ from every target id; the scene total of triangles is limited."""
    import radarsim.config.mesh as cm
    point = {"id": "b:roof", "kind": "point", "position_m": [0, 0, 0], "sigma_m2": 1.0}
    assert _rule(mesh_config([box0_building("b"), point], RT1)) == "conflicting_fields"
    monkeypatch.setattr(cm, "MAX_TRIANGLES", 9)
    assert _rule(mesh_config([box0_building("b")], RT1)) == "out_of_range"


@pytest.mark.parametrize("name, text", [
    ("a.obj", "v 0 0\n"), ("a.obj", "v 0 0 0\nv 1 0 0\nf 1 2\n"), ("a.obj", "v 0 0 0\nf 0 1 2\n"),
    ("a.stl", "solid s\nfacet normal 0 0\n"), ("a.stl", "solid s\nfacet normal 0 0 1\nouter loop\nvertex 0 0\n"),
    ("a.stl", "solid s\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nendloop\nendfacet\n"),
    ("a.stl", "solid s\ncolour red\n"),
])
def test_mesh_file_syntax_errors_name_the_line(tmp_path, name, text):
    """UF-01-09: a syntax error is a parse_error whose detail names the line."""
    (tmp_path / name).write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match="line") as ei:
        load_mesh_source(_file_spec(tmp_path / name))
    assert ei.value.violated_rule == "parse_error"


def test_geo_target_counts_as_mesh_target(tmp_path):
    """A geo target needs raytracing.max_order like a mesh target and may use raytracing."""
    from p14_support import geo_config, small_geo
    cfg = geo_config(small_geo(tmp_path), aperture_fraction=0.25, h0=40.0)
    del cfg["raytracing"]
    assert _rule(cfg) == "missing_required"
    ok = validate_config(geo_config(small_geo(tmp_path), raytracing={"max_order": 1, "shadow": False},
                                    aperture_fraction=0.25, h0=40.0))
    assert ok["raytracing.shadow"] is False
