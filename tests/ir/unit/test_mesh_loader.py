"""UF-02-01 parse_obj (IR:REQ-002)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import CUBE_VERTS, write_cube_obj  # noqa: E402

from irsim.errors import ConfigError, SceneError
from irsim.scene.mesh import parse_obj


def test_parse_cube_quads_and_negative_indices(tmp_path):
    raw = parse_obj(write_cube_obj(tmp_path / "cube.obj"))
    assert raw.vertices.shape == (8, 3) and np.array_equal(raw.vertices, np.array(CUBE_VERTS, float))
    assert raw.faces.shape == (12, 3) and raw.faces.dtype == np.int32 and raw.n_poly == 6
    assert raw.usemtl == ("paint",) * 8 + ("metal",) * 4
    assert np.array_equal(raw.src_poly, np.repeat(np.arange(6), 2))
    # fan triangulation of the first quad (1, 2, 6, 5) → (0, 1, 5), (0, 5, 4)
    assert raw.faces[0].tolist() == [0, 1, 5] and raw.faces[1].tolist() == [0, 5, 4]
    # negative indices give the same faces as positive ones
    pos = parse_obj(write_cube_obj(tmp_path / "cube_pos.obj", negative_caps=False))
    assert np.array_equal(pos.faces, raw.faces)
    p = tmp_path / "pent.obj"
    p.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0.5 2 0\nv 0 1 0\nf 1 2 3 4 5\n", encoding="utf-8")
    pent = parse_obj(p)
    assert pent.faces.tolist() == [[0, 1, 2], [0, 2, 3], [0, 3, 4]] and pent.usemtl == ("default",) * 3


def test_parse_errors(tmp_path):
    counter = iter(range(100))

    def obj(text):
        p = tmp_path / f"t{next(counter)}.obj"
        p.write_text(text, encoding="utf-8")
        return p

    cases = [
        (tmp_path / "missing.obj", "mesh_unreadable"),
        (obj("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 4\n"), "mesh_index_out_of_range"),
        (obj("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 0 1 2\n"), "mesh_index_out_of_range"),
        (obj("v 0 0 0\nv 1 0 0\nv 0 1 0\nf -4 1 2\n"), "mesh_index_out_of_range"),
        (obj("v 0 0 0\nv 1 0 0\nf 1 2\n"), "mesh_bad_face"),
        (obj("v 0 0 0\nv 1 0 0\nv 0 1 0\n"), "mesh_empty"),
        (obj("v 0 0 nan\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"), "mesh_non_finite"),
        (obj("v 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"), "mesh_non_finite"),
        (obj("v 0 0 0\nv 1 0 0\nv 0 1 0\nf a b c\n"), "mesh_bad_face"),
    ]
    for path, code in cases:
        with pytest.raises(SceneError) as ei:
            parse_obj(path)
        assert ei.value.code == code, (path, code)
    with pytest.raises(ConfigError) as ei:
        parse_obj(tmp_path / "m.stl", key="scene.objects[0].mesh_path")
    assert (ei.value.key, ei.value.violated_rule) == ("scene.objects[0].mesh_path", "unsupported_format")
