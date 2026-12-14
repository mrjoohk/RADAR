"""UF-12-14 / UF-12-15 argument guards and Blender lookup (no Blender needed)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from irsim.errors import ConfigError, SceneError
from irsim.interop import bridge
from irsim.interop.bridge import _part_means, export_engine_results, find_blender, import_engine_model


def _no_blender(monkeypatch, tmp_path):
    monkeypatch.delenv("IRSIM_BLENDER", raising=False)
    monkeypatch.setattr(bridge.shutil, "which", lambda name: None)
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "nowhere"))


def test_find_blender_order(monkeypatch, tmp_path):
    _no_blender(monkeypatch, tmp_path)
    with pytest.raises(SceneError) as e:
        find_blender()
    assert e.value.code == "tool_missing"
    with pytest.raises(SceneError):
        find_blender(tmp_path / "missing.exe")
    env_exe = tmp_path / "env" / "blender.exe"
    env_exe.parent.mkdir()
    env_exe.write_bytes(b"")
    monkeypatch.setenv("IRSIM_BLENDER", str(env_exe))
    assert find_blender() == env_exe
    arg_exe = tmp_path / "arg.exe"
    arg_exe.write_bytes(b"")
    assert find_blender(arg_exe) == arg_exe                              # the argument wins
    monkeypatch.delenv("IRSIM_BLENDER")
    pf = tmp_path / "pf" / "Blender Foundation"
    for v in ("Blender 4.5", "Blender 5.3"):
        (pf / v).mkdir(parents=True)
        (pf / v / "blender.exe").write_bytes(b"")
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "pf"))
    assert find_blender() == pf / "Blender 5.3" / "blender.exe"          # newest install folder


def test_import_guards(tmp_path):
    fbx = tmp_path / "a.fbx"
    fbx.write_bytes(b"x")
    cases = [(dict(src=tmp_path / "a.max"), "unsupported_format"),
             (dict(src=tmp_path / "missing.fbx"), "mesh_unreadable"),
             (dict(src=fbx, scale=0.0), "out_of_range"),
             (dict(src=fbx, scale=float("nan")), "out_of_range"),
             (dict(src=fbx, obj_up="X"), "invalid_choice"),
             (dict(src=fbx, out=tmp_path / "a.gltf"), "unsupported_format")]
    for kw, rule in cases:
        with pytest.raises((ConfigError, SceneError)) as e:
            import_engine_model(**kw)
        got = getattr(e.value, "violated_rule", e.value.code)
        assert got == rule, kw
    glb = tmp_path / "b.glb"
    glb.write_bytes(b"x")
    with pytest.raises(ConfigError) as e:
        import_engine_model(glb, glb)
    assert e.value.violated_rule == "conflicting_fields"


def test_export_guards(tmp_path):
    with pytest.raises(ConfigError) as e:
        export_engine_results(tmp_path, tmp_path / "o.fbx", "godot")
    assert e.value.violated_rule == "invalid_choice"
    with pytest.raises(ConfigError) as e:
        export_engine_results(tmp_path, tmp_path / "o.obj", "unity")
    assert e.value.violated_rule == "unsupported_format"


def test_run_bridge_without_report(monkeypatch, tmp_path):
    """Blender that exits without writing a report is a tool_failed error with the output tail."""
    exe = tmp_path / "blender.exe"
    exe.write_bytes(b"")

    class P:
        returncode, stdout, stderr = 1, "Blender 5.3.1\nError: Python script failed\n", ""
    monkeypatch.setattr(bridge.subprocess, "run", lambda *a, **k: P())
    with pytest.raises(SceneError) as e:
        bridge.run_bridge("to-gltf", tmp_path / "a.fbx", tmp_path / "a.glb", {}, exe)
    assert e.value.code == "tool_failed" and "Python script failed" in str(e.value)

    def fail_report(cmd, **k):
        Path(cmd[-2]).write_text(json.dumps({"ok": False, "error": "ValueError: no mesh objects left"}))
        return P()
    monkeypatch.setattr(bridge.subprocess, "run", fail_report)
    with pytest.raises(SceneError) as e:
        bridge.run_bridge("to-gltf", tmp_path / "a.fbx", tmp_path / "a.glb", {}, exe)
    assert "no mesh objects left" in str(e.value)


def test_part_means():
    t = np.array([300.0, 302.0, np.nan, 310.0, np.nan])
    keys = ("a", "a", "a", "b", "c")
    assert _part_means(t, keys) == {"a": 301.0, "b": 310.0, "c": None}
