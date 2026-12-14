"""IF-02 scene geometry and assembly (IR:REQ-002; UF-02-02, 03, 08, 09, 11)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import CUBE_VERTS, write_cube_obj  # noqa: E402

from irsim.config.validate import validate_ir_config
from irsim.errors import ConfigError, IrRunLog, SceneError
from irsim.scene.assembly import assemble_scene, build_ground_model, face_attributes
from irsim.scene.mesh import face_geometry, parse_obj, rotation_zyx, transform_vertices
from irsim.scenarios import geom_ir0_config


def _cube_object(path, **kw):
    obj = {"id": "box", "mesh_path": str(path), "axes": "y_up", "scale": 1.5, "yaw_deg": 30.0,
           "position_m": [10.0, 20.0, 0.0],
           "parts": {"paint": {"material": "paint_black_metal", "temperature_k": 310.0},
                     "metal": {"material": "aluminum_bare", "temperature_k": 320.0}}}
    obj.update(kw)
    return obj


def _validated(objects, **kw):
    return validate_ir_config(geom_ir0_config("LW0", objects=objects, **kw))


def test_transform_y_up_scale_yaw_position():
    v = np.array(CUBE_VERTS, dtype=float)
    out = transform_vertices(v, "y_up", 1.5, math.radians(30.0), 0.0, 0.0, [10.0, 20.0, 0.0])
    c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
    for (x, y, z), got in zip(v, out):
        e = 1.5 * x, -1.5 * z, 1.5 * y                 # y_up → ENU
        exp = (c * e[0] - s * e[1] + 10.0, s * e[0] + c * e[1] + 20.0, e[2])
        assert np.max(np.abs(got - exp)) <= 1e-12
    z = transform_vertices(v, "z_up", 2.0, 0.0, 0.0, 0.0, [0, 0, 0])
    assert np.array_equal(z, 2.0 * v)
    R = rotation_zyx(0.3, -0.2, 0.7)
    assert np.allclose(R.T @ R, np.eye(3), atol=1e-15) and np.linalg.det(R) == pytest.approx(1.0)
    assert np.allclose(rotation_zyx(math.pi / 2, 0, 0) @ [1, 0, 0], [0, 1, 0], atol=1e-15)   # +x → +y
    assert transform_vertices(np.empty((0, 3)), "z_up", 1.0, 0, 0, 0, [0, 0, 0]).shape == (0, 3)
    for args, rule in (((0.0, [0, 0, 0]), "out_of_range"), ((1.0, [0, np.nan, 0]), "non_finite")):
        with pytest.raises(ConfigError) as ei:
            transform_vertices(v, "z_up", args[0], 0, 0, 0, args[1])
        assert ei.value.violated_rule == rule


def test_face_normals_outward_and_area_sum(tmp_path):
    raw = parse_obj(write_cube_obj(tmp_path / "c.obj"))
    v = transform_vertices(raw.vertices, "y_up", 1.5, math.radians(30), 0, 0, [10, 20, 0])
    normal, area, keep = face_geometry(v, raw.faces)
    assert keep.all() and area.sum() == pytest.approx(54.0, abs=1e-9)
    centre = v.mean(axis=0)
    fc = v[raw.faces].mean(axis=1)
    assert np.all(np.einsum("ij,ij->i", fc - centre, normal) > 0)
    assert np.allclose(np.linalg.norm(normal, axis=1), 1.0, atol=1e-15)
    # large coordinates keep float64 precision
    big = v + 1e6
    _, area_big, _ = face_geometry(big, raw.faces)
    assert area_big.sum() == pytest.approx(54.0, rel=1e-9)


def test_degenerate_faces_removed_with_warning(tmp_path):
    v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [2, 0, 0]], float)
    f = np.array([[0, 1, 2], [0, 1, 3]], np.int32)               # second is collinear
    log = IrRunLog()
    normal, area, keep = face_geometry(v, f, "obj", log)
    assert keep.tolist() == [True, False] and np.array_equal(normal[1], [0, 0, 0])
    assert log.entries == [("DEGENERATE_FACES_REMOVED", "object obj: 1 faces")]
    with pytest.raises(SceneError) as ei:
        face_geometry(v, f[1:], "obj")
    assert ei.value.code == "mesh_empty"


def test_temperature_precedence_and_part_mapping(tmp_path):
    raw = parse_obj(write_cube_obj(tmp_path / "c.obj"))
    keep = np.ones(12, bool)
    keep[0] = False
    obj = {"parts": {"paint": {"material": "a"}, "metal": {"material": "b", "temperature_k": 330.0}},
           "temperature_k": 300.0}
    mi = {"a": 0, "b": 1}
    m, p, t, names = face_attributes(0, obj, raw, keep, mi, "P0")
    assert names == ("paint", "metal") and m.dtype == np.int16 and m.shape == (11,)
    assert m.tolist() == [0] * 7 + [1] * 4 and p.tolist() == [0] * 7 + [1] * 4
    assert t.tolist() == [300.0] * 7 + [330.0] * 4                # object default < part value
    tmap = np.arange(6, dtype=float) + 400.0
    _, _, t2, _ = face_attributes(0, obj, raw, keep, mi, "P0", tmap)
    assert t2.tolist() == np.repeat(tmap, 2)[1:].tolist()           # map wins, per source polygon
    obj_p1 = {"parts": {"paint": {"material": "a"}, "metal": {"material": "b"}}}
    _, _, t3, _ = face_attributes(0, obj_p1, raw, keep, mi, "P1")
    assert np.isnan(t3).all()


def test_face_attribute_errors(tmp_path):
    raw = parse_obj(write_cube_obj(tmp_path / "c.obj"))
    keep = np.ones(12, bool)
    mi = {"a": 0}
    cases = [
        ({"parts": {"paint": {"material": "a", "temperature_k": 300.0}}}, None, ("scene.objects[2].parts", "unmapped_part")),
        ({"parts": {"paint": {"material": "a", "temperature_k": 300.0}, "metal": {"material": "zzz"}}}, None,
         ("scene.objects[2].parts.metal.material", "unknown_material")),
        ({"parts": {"paint": {"material": "a"}, "metal": {"material": "a"}}, "temperature_k": 300.0},
         np.full(5, 300.0), ("scene.objects[2].temperature_map_path", "temperature_map_shape")),
        ({"parts": {"paint": {"material": "a"}, "metal": {"material": "a"}}, "temperature_k": 300.0},
         np.full((6, 1), 300.0), ("scene.objects[2].temperature_map_path", "temperature_map_shape")),
        ({"parts": {"paint": {"material": "a"}, "metal": {"material": "a"}}, "temperature_k": 300.0},
         np.array([300.0] * 5 + [100.0]), ("scene.objects[2].temperature_map_path", "out_of_range")),
        ({"parts": {"paint": {"material": "a"}, "metal": {"material": "a"}}, "temperature_k": 300.0},
         np.array([300.0] * 5 + [np.nan]), ("scene.objects[2].temperature_map_path", "out_of_range")),
        ({"parts": {"paint": {"material": "a", "temperature_k": 300.0}, "metal": {"material": "a"}}}, None,
         ("scene.objects[2].parts.metal.temperature_k", "missing_temperature")),
    ]
    for obj, tmap, expected in cases:
        with pytest.raises(ConfigError) as ei:
            face_attributes(2, obj, raw, keep, mi, "P0", tmap)
        assert (ei.value.key, ei.value.violated_rule) == expected


def test_ground_model_orientation_and_validation():
    mi = {"soil": 0, "road": 1}
    cw = [[0, 0], [0, 10], [10, 10], [10, 0]]
    g = build_ground_model([{"polygon_m": cw, "material": "road", "temperature_k": 320.0}],
                           {"material": "soil", "temperature_k": 300.0}, mi, "P0")
    poly = g.regions[0].polygon_m
    area = 0.5 * np.sum(poly[:, 0] * np.roll(poly[:, 1], -1) - np.roll(poly[:, 0], -1) * poly[:, 1])
    assert area == pytest.approx(100.0) and g.regions[0].material_idx == 1
    assert (g.background_material_idx, g.background_temperature_k) == (0, 300.0)
    assert build_ground_model([], {"material": "soil", "temperature_k": 300.0}, mi, "P0").regions == ()
    bad = [
        ([{"polygon_m": [[0, 0], [1, 1], [2, 2]], "material": "road", "temperature_k": 300.0}], "invalid_polygon"),
        ([{"polygon_m": [[0, 0], [2, 2], [2, 0], [0, 2]], "material": "road", "temperature_k": 300.0}], "invalid_polygon"),
        ([{"polygon_m": [[0, 0], [1, 0]], "material": "road", "temperature_k": 300.0}], "invalid_polygon"),
        ([{"polygon_m": cw, "material": "road"}], "missing_temperature"),
        ([{"polygon_m": cw, "material": "lava", "temperature_k": 300.0}], "unknown_material"),
    ]
    for regions, rule in bad:
        with pytest.raises(ConfigError) as ei:
            build_ground_model(regions, {"material": "soil", "temperature_k": 300.0}, mi, "P0")
        assert ei.value.violated_rule == rule
    with pytest.raises(ConfigError) as ei:
        build_ground_model([], {"material": "soil"}, mi, "P0")
    assert ei.value.violated_rule == "missing_temperature"
    assert math.isnan(build_ground_model([], {"material": "soil"}, mi, "P1").background_temperature_k)


def test_assemble_scene_concatenates_objects(tmp_path):
    cube = write_cube_obj(tmp_path / "c.obj")
    objs = [_cube_object(cube), _cube_object(cube, id="box2", axes="z_up", scale=1.0, yaw_deg=0.0,
                                             position_m=[50.0, 0.0, 1.0])]
    log = IrRunLog()
    v = _validated(objs)
    mesh, ground, mats = assemble_scene(v, log)
    assert mesh.n_faces == 24 and mesh.vertices.shape == (16, 3) and mesh.faces.max() == 15
    assert mesh.object_ids == ("box", "box2") and mesh.object_idx.tolist() == [0] * 12 + [1] * 12
    assert [m.id for m in mats] == ["paint_black_metal", "aluminum_bare", "soil_dry"]
    assert [m.index for m in mats] == [0, 1, 2] and ground.background_material_idx == 2
    assert mesh.material_idx[:12].tolist() == [0] * 8 + [1] * 4
    assert mesh.fixed_temperature_k[:12].tolist() == [310.0] * 8 + [320.0] * 4
    assert mesh.area_m2[12:].sum() == pytest.approx(24.0)
    assert np.allclose(mesh.vertices[8:], np.array(CUBE_VERTS) + [50.0, 0.0, 1.0])
    assert mats[0].ir.emis.band_value == 0.93 and mats[0].status == "unvalidated"
    assert log.entries == []
    log2 = IrRunLog()
    mesh0, _, mats0 = assemble_scene(_validated([]), log2)
    assert mesh0.n_faces == 0 and mesh0.faces.shape == (0, 3) and [m.id for m in mats0] == ["soil_dry"]
    assert log2.codes() == ["EMPTY_SCENE"]
    with pytest.raises(ConfigError) as ei:
        assemble_scene(_validated([_cube_object(cube), _cube_object(cube)]))
    assert (ei.value.key, ei.value.violated_rule) == ("scene.objects", "duplicate_object_id")


def test_req002_error_sequence(tmp_path):
    cube = write_cube_obj(tmp_path / "c.obj")
    bad_idx = tmp_path / "bad.obj"
    bad_idx.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nusemtl paint\nf 1 2 9\n", encoding="utf-8")
    np.save(tmp_path / "tmap.npy", np.full(5, 300.0))
    paint_only = {"paint": {"material": "paint_black_metal", "temperature_k": 300.0}}
    # A missing mesh is rejected first by IF-01 (the config hash reads it); IF-02 reports
    # mesh_unreadable when the file disappears after validation.
    gone = write_cube_obj(tmp_path / "gone.obj")
    v_gone = _validated([_cube_object(gone)])
    gone.unlink()
    with pytest.raises(SceneError) as ei:
        assemble_scene(v_gone)
    assert ei.value.code == "mesh_unreadable"
    with pytest.raises(ConfigError) as ei:
        _validated([_cube_object(tmp_path / "missing.obj")])
    assert (ei.value.key, ei.value.violated_rule) == ("scene.objects[0].mesh_path", "source_unreadable")
    cases = [
        (_cube_object(cube, parts=paint_only), ConfigError, "unmapped_part"),
        (_cube_object(bad_idx, parts=paint_only), SceneError, "mesh_index_out_of_range"),
        (_cube_object(cube, temperature_map_path=str(tmp_path / "tmap.npy")), ConfigError, "temperature_map_shape"),
        (_cube_object(cube, parts={"paint": {"material": "unobtainium", "temperature_k": 300.0},
                                   "metal": {"material": "aluminum_bare", "temperature_k": 300.0}}),
         ConfigError, "unknown_material"),
    ]
    for obj, exc, rule in cases:
        with pytest.raises(exc) as ei:
            assemble_scene(_validated([obj]))
        got = ei.value.violated_rule if exc is ConfigError else ei.value.code
        assert got == rule


def test_subdivide_preserves_area_normals_attributes(tmp_path):
    from irsim.scene.thermal_scene import subdivide_mesh
    from irsim.types import SceneMesh

    raw = parse_obj(write_cube_obj(tmp_path / "c.obj", half=2.0))
    n, a, k = face_geometry(raw.vertices, raw.faces)
    f = raw.faces.shape[0]
    mesh = SceneMesh(raw.vertices, raw.faces, n, a, np.arange(f, dtype=np.int16) % 3, np.zeros(f, np.int16),
                     np.arange(f, dtype=np.int16), np.linspace(300, 311, f), ("c",))
    sub = subdivide_mesh(mesh, 1.0)
    p = sub.vertices[sub.faces]
    edges = np.stack([np.linalg.norm(p[:, i] - p[:, (i + 1) % 3], axis=1) for i in range(3)], axis=1)
    assert edges.max() <= 1.0 + 1e-12 and sub.n_faces > f
    assert sub.area_m2.sum() == pytest.approx(a.sum(), rel=1e-12)
    c = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    assert np.allclose(c / np.linalg.norm(c, axis=1, keepdims=True), sub.normal, atol=1e-12)
    for src in range(f):                                   # attributes follow their source face
        sel = sub.part_idx == src
        assert sel.any() and np.all(sub.fixed_temperature_k[sel] == mesh.fixed_temperature_k[src])
        assert sub.area_m2[sel].sum() == pytest.approx(a[src], rel=1e-12)
    assert np.array_equal(sub.vertices[:8], mesh.vertices)         # original vertices unchanged
    assert subdivide_mesh(mesh, 100.0) is mesh
    with pytest.raises(ConfigError):
        subdivide_mesh(mesh, 0.0)
    with pytest.raises(ConfigError) as ei:
        subdivide_mesh(mesh, 1e-3)
    assert ei.value.violated_rule == "mesh_too_large"


def test_subdivision_is_conforming(tmp_path):
    """No T-junctions: every edge of the subdivided closed cube is shared by exactly two faces."""
    from collections import Counter

    from irsim.scene.thermal_scene import subdivide_mesh
    from irsim.types import SceneMesh

    raw = parse_obj(write_cube_obj(tmp_path / "c.obj", half=2.0))
    n, a, _ = face_geometry(raw.vertices, raw.faces)
    f = raw.faces.shape[0]
    mesh = SceneMesh(raw.vertices, raw.faces, n, a, np.zeros(f, np.int16), np.zeros(f, np.int16),
                     np.zeros(f, np.int16), np.full(f, 300.0), ("c",))
    for limit in (1.0, 0.7, 0.3):
        sub = subdivide_mesh(mesh, limit)
        key = [tuple(np.round(sub.vertices[v], 9)) for v in range(sub.vertices.shape[0])]
        edges = Counter()
        for tri in sub.faces.tolist():
            for i in range(3):
                edges[tuple(sorted((key[tri[i]], key[tri[(i + 1) % 3]])))] += 1
        assert set(edges.values()) == {2}, limit
