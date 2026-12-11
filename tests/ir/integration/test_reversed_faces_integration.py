"""Solved faces seen from behind: rendering is two-sided, the thermal model is not (IR:REQ-006, REQ-015).

An OBJ with reversed vertex order is heated and cooled on the hidden side, so its temperatures are wrong;
the run must say so instead of returning them silently.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import p1_config, write_box_obj, write_plate_obj  # noqa: E402

from irsim.runner.run import run_ir_scenario

CODE = "FACES_SEEN_FROM_BEHIND"


def _reverse(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    out = ["f " + " ".join(reversed(x.split()[1:])) if x.startswith("f ") else x for x in lines]
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def _run(tmp_path, shape, reverse, **part):
    obj = tmp_path / "o.obj"
    if shape == "box":
        write_box_obj(obj, 5.0, 5.0, 3.0, z0=0.1, material="p")
    else:
        write_plate_obj(obj, 6.0, 1.0, material="p")
    if reverse:
        _reverse(obj)
    cfg = p1_config(tmp_path, n=32, objects=[
        {"id": "target", "mesh_path": str(obj), "axes": "z_up", "parts": {"p": {"material": "paint_black_metal", **part}}}])
    return [d for c, d in run_ir_scenario(cfg, tmp_path / "out", backend="cpu").warnings if c == CODE]


@pytest.mark.parametrize("shape", ["box", "plate"])
def test_reversed_object_warns_once_with_its_id(tmp_path, shape):
    found = _run(tmp_path, shape, reverse=True)
    assert len(found) == 1 and "target" in found[0]


@pytest.mark.parametrize("shape", ["box", "plate"])
def test_outward_faces_do_not_warn(tmp_path, shape):
    assert _run(tmp_path, shape, reverse=False) == []


def test_fixed_temperature_faces_do_not_warn(tmp_path):
    assert _run(tmp_path, "plate", reverse=True, temperature_k=320.0) == []
