"""UF-12-09 model_digest (IR:REQ-021)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import write_cube_gltf, write_cube_obj, write_cube_usda  # noqa: E402

from radarsim.products.metadata import sha256_file  # noqa: E402

from irsim.errors import ConfigError  # noqa: E402
from irsim.interop.digest import model_digest  # noqa: E402


def test_digest_follows_dependencies(tmp_path):
    obj = write_cube_obj(tmp_path / "c.obj")
    glb = write_cube_gltf(tmp_path / "c.glb")
    assert model_digest(obj) == sha256_file(obj) and model_digest(glb) == sha256_file(glb)
    gltf = write_cube_gltf(tmp_path / "e.gltf", external_bin=True)
    d0 = model_digest(gltf)
    assert len(d0) == 64 and d0 != sha256_file(gltf)
    binf = tmp_path / "e.bin"
    binf.write_bytes(binf.read_bytes()[:-4] + b"\x01\x02\x03\x04")
    assert model_digest(gltf) != d0                                        # only the buffer changed
    with pytest.raises(ConfigError) as ei:
        model_digest(tmp_path / "missing.glb")
    assert ei.value.violated_rule == "source_unreadable"
    pytest.importorskip("pxr")
    from pxr import Usd
    write_cube_usda(tmp_path / "sub.usda")
    top = tmp_path / "top.usda"
    st = Usd.Stage.CreateNew(str(top))
    st.GetRootLayer().subLayerPaths.append("sub.usda")
    st.GetRootLayer().Save()
    u0 = model_digest(top)
    sub = tmp_path / "sub.usda"
    sub.write_text(sub.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")   # only the sublayer
    assert model_digest(top) != u0
    # moving the pair keeps the digest (paths are relative to the model)
    other = tmp_path / "moved"
    other.mkdir()
    for n in ("top.usda", "sub.usda"):
        (other / n).write_bytes((tmp_path / n).read_bytes())
    assert model_digest(other / "top.usda") == model_digest(top)


def test_digest_edge_cases(tmp_path, monkeypatch):
    emb = write_cube_gltf(tmp_path / "b.gltf")                              # base64 buffer: only the JSON counts
    d_emb = model_digest(emb)
    assert len(d_emb) == 64 and d_emb != sha256_file(emb)
    ext = write_cube_gltf(tmp_path / "x.gltf", external_bin=True)
    d_ext = model_digest(ext)
    (tmp_path / "x.bin").unlink()
    assert model_digest(ext) != d_ext                                     # a missing buffer changes the digest
    broken = tmp_path / "broken.gltf"
    broken.write_text("{not json", encoding="utf-8")
    assert model_digest(broken) == sha256_file(broken)
    usd = write_cube_usda(tmp_path / "u.usda") if _has_pxr() else None
    monkeypatch.setitem(sys.modules, "pxr", None)
    if usd is not None:
        assert model_digest(usd) == sha256_file(usd)                     # without usd-core: the root file only


def _has_pxr():
    try:
        import pxr  # noqa: F401
    except ImportError:
        return False
    return True


def test_config_hash_follows_material_map_images(tmp_path):
    from ir_support import write_index_png, write_textured_plate_obj

    from irsim.config.validate import validate_ir_config
    from irsim.interop.digest import mapping_digest
    from irsim.scenarios import geom_ir0_config
    png = write_index_png(tmp_path / "m.png", [[0, 1]])
    plate = str(write_textured_plate_obj(tmp_path / "p.obj"))
    part = {"material": "blackbody", "temperature_k": 300.0,
            "material_map": {"image": str(png), "lut": {0: "blackbody", 1: "gray_0p7"}}}
    cfg = geom_ir0_config("LW0", objects=[{"id": "p", "mesh_path": plate, "axes": "z_up", "parts": {"plate": part}}])
    h0 = validate_ir_config(cfg).config_hash
    write_index_png(png, [[1, 0]])
    assert validate_ir_config(cfg).config_hash != h0
    irmap = tmp_path / "p.irmap.yaml"
    irmap.write_text("irmap_version: 1\nparts:\n  - match: {material: plate}\n    material: blackbody\n"
                     "    material_map: {image: m.png, lut: {0: blackbody}}\n", encoding="utf-8")
    d0 = mapping_digest(irmap)
    write_index_png(png, [[0, 0]])
    assert mapping_digest(irmap) != d0
