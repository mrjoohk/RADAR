"""IF-12 glTF side. UF-12-02 read_gltf_mesh, the GLB writer behind UF-12-08.

glTF 2.0 (ISO/IEC 12113): metres, +Y up, right-handed. Read with NumPy only.
"""
from __future__ import annotations

import base64
import json
import struct
from pathlib import Path

import numpy as np

from radarsim.trace import traced

from ..errors import ConfigError, SceneError
from ..scene.mesh import ImportedMesh, RawMesh
from .mapping import check_part_condition, collect_tag_props

COMPONENT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
N_COMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
GLB_MAGIC, CHUNK_JSON, CHUNK_BIN = 0x46546C67, 0x4E4F534A, 0x004E4942


def _load_doc(path: Path):
    """(json document, list of buffer bytes)."""
    if not path.is_file():
        raise SceneError("mesh_unreadable", f"{path}: no such file")
    data = path.read_bytes()
    glb_bin = None
    if path.suffix.lower() == ".glb":
        if len(data) < 20 or struct.unpack_from("<I", data, 0)[0] != GLB_MAGIC or struct.unpack_from("<I", data, 4)[0] != 2:
            raise SceneError("mesh_unreadable", f"{path}: not a glTF 2 binary")
        off, chunks = 12, {}
        while off + 8 <= len(data):
            n, kind = struct.unpack_from("<II", data, off)
            chunks.setdefault(kind, data[off + 8:off + 8 + n])
            off += 8 + n
        if CHUNK_JSON not in chunks:
            raise SceneError("mesh_unreadable", f"{path}: no JSON chunk")
        text, glb_bin = chunks[CHUNK_JSON], chunks.get(CHUNK_BIN)
    else:
        text = data
    try:
        doc = json.loads(text.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SceneError("mesh_unreadable", f"{path}: {exc}") from exc
    if not str(doc.get("asset", {}).get("version", "")).startswith("2"):
        raise SceneError("mesh_unreadable", f"{path}: asset.version is not 2.x")
    if doc.get("extensionsRequired"):
        raise SceneError("mesh_unreadable", f"{path}: required extensions {doc['extensionsRequired']} not supported")
    buffers = []
    for i, b in enumerate(doc.get("buffers", [])):
        uri = b.get("uri")
        if uri is None:
            if glb_bin is None:
                raise SceneError("mesh_unreadable", f"{path}: buffer {i} has no data")
            buffers.append(glb_bin)
        elif uri.startswith("data:"):
            head, _, payload = uri.partition(",")
            if not head.endswith(";base64"):
                raise SceneError("mesh_unreadable", f"{path}: buffer {i} data URI is not base64")
            buffers.append(base64.b64decode(payload))
        else:
            rel = Path(uri)
            if ":" in uri or rel.is_absolute() or ".." in rel.parts:
                raise SceneError("mesh_unreadable", f"{path}: buffer {i} URI {uri!r} outside the model folder")
            f = path.parent / rel
            if not f.is_file():
                raise SceneError("mesh_unreadable", f"{path}: buffer file {uri!r} missing")
            buffers.append(f.read_bytes())
    return doc, buffers


def _accessor(doc, buffers, idx: int, where: str) -> np.ndarray:
    try:
        acc = doc["accessors"][idx]
        if "sparse" in acc:
            raise SceneError("mesh_unreadable", f"{where}: sparse accessors are not supported")
        dt = np.dtype(COMPONENT[acc["componentType"]]).newbyteorder("<")
        nc, count = N_COMP[acc["type"]], int(acc["count"])
        view = doc["bufferViews"][acc["bufferView"]]
        buf = buffers[view["buffer"]]
    except (KeyError, IndexError, TypeError) as exc:
        raise SceneError("mesh_unreadable", f"{where}: bad accessor {idx}: {exc}") from exc
    start = int(view.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    stride = int(view.get("byteStride", 0)) or dt.itemsize * nc
    end = start + (count - 1) * stride + dt.itemsize * nc if count else start
    if end > int(view.get("byteOffset", 0)) + int(view["byteLength"]) or end > len(buf):
        raise SceneError("mesh_index_out_of_range", f"{where}: accessor {idx} runs past its buffer view")
    out = np.ndarray((count, nc), dtype=dt, buffer=buf, offset=start, strides=(stride, dt.itemsize)).astype(np.float64
                                                                                                          if dt.kind == "f"
                                                                                                          else np.int64)
    if acc.get("normalized") and dt.kind in "iu":
        out = out / np.iinfo(dt).max
    return out


def _local(node) -> np.ndarray:
    if "matrix" in node:
        return np.asarray(node["matrix"], dtype=np.float64).reshape(4, 4).T          # column-major
    t = np.asarray(node.get("translation", (0, 0, 0)), dtype=np.float64)
    x, y, z, w = np.asarray(node.get("rotation", (0, 0, 0, 1)), dtype=np.float64)
    r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    s = np.asarray(node.get("scale", (1, 1, 1)), dtype=np.float64)
    m = np.eye(4)
    m[:3, :3] = r * s[None, :]
    m[:3, 3] = t
    return m


def _tag(extras, where: str, base_dir=None):
    tag = collect_tag_props(extras, f"{where}.extras")
    if tag is None:
        return None
    return check_part_condition(tag, f"{where}.extras.irsim", need_material=False, base_dir=base_dir)


@traced("irsim.interop.read_gltf_mesh")
def read_gltf_mesh(mesh_path: str | Path, key: str = "mesh_path") -> ImportedMesh:
    """Read the default scene's TRIANGLES primitives as metre, z-up triangles (UF-12-02)."""
    path = Path(mesh_path)
    doc, buffers = _load_doc(path)
    mats = doc.get("materials", [])
    names = [m.get("name") or f"material[{i}]" for i, m in enumerate(mats)]
    mat_tags, node_tags, double = {}, {}, {}
    for i, m in enumerate(mats):
        t = _tag(m.get("extras"), f"{key}:materials[{i}]", path.parent)
        if t:
            mat_tags[names[i]] = t
        double[names[i]] = bool(m.get("doubleSided", False))
    nodes = doc.get("nodes", [])
    scenes = doc.get("scenes", [])
    roots = scenes[doc.get("scene", 0)]["nodes"] if scenes else list(range(len(nodes)))
    verts, faces, keys, paths, uvs = [], [], [], [], []
    v_off = 0
    stack = [(int(r), np.eye(4), "") for r in reversed(roots)]
    seen = 0
    while stack:
        ni, parent, prefix = stack.pop()
        seen += 1
        if seen > 100000:
            raise SceneError("mesh_unreadable", f"{path}: node graph too deep or cyclic")
        node = nodes[ni]
        world = parent @ _local(node)
        npath = f"{prefix}/{node.get('name') or f'node[{ni}]'}"
        t = _tag(node.get("extras"), f"{key}:nodes[{ni}]", path.parent)
        if t:
            node_tags[npath] = t
        if "mesh" in node:
            flip = np.linalg.det(world[:3, :3]) < 0
            for pi, prim in enumerate(doc["meshes"][node["mesh"]]["primitives"]):
                where = f"{path.name}:meshes[{node['mesh']}].primitives[{pi}]"
                if prim.get("mode", 4) != 4:
                    raise SceneError("unsupported_primitive", f"{where}: mode {prim.get('mode')} (only TRIANGLES)")
                p = _accessor(doc, buffers, prim["attributes"]["POSITION"], where)
                if "indices" in prim:
                    tri = _accessor(doc, buffers, prim["indices"], where).reshape(-1, 3)
                else:
                    tri = np.arange(p.shape[0] - p.shape[0] % 3).reshape(-1, 3)
                if tri.size and (tri.min() < 0 or tri.max() >= p.shape[0]):
                    raise SceneError("mesh_index_out_of_range", f"{where}: index outside {p.shape[0]} vertices")
                w = (np.c_[p, np.ones(len(p))] @ world.T)[:, :3]
                w = np.stack([w[:, 0], -w[:, 2], w[:, 1]], axis=1)              # +Y up → +Z up
                if not np.all(np.isfinite(w)):
                    raise SceneError("mesh_non_finite", f"{where}: non-finite position")
                if flip:
                    tri = tri[:, ::-1]
                if "TEXCOORD_0" in prim["attributes"]:
                    tc = _accessor(doc, buffers, prim["attributes"]["TEXCOORD_0"], where)[:, :2]
                    if tc.shape[0] != p.shape[0]:
                        raise SceneError("mesh_index_out_of_range", f"{where}: TEXCOORD_0 count differs from POSITION")
                    t = tc[tri]
                    uvs.append(np.stack([t[..., 0], 1.0 - t[..., 1]], axis=-1))          # glTF v runs down
                else:
                    uvs.append(np.full((tri.shape[0], 3, 2), np.nan))
                mi = prim.get("material")
                part = names[mi] if mi is not None else "default"
                verts.append(w)
                faces.append(tri + v_off)
                keys += [part] * tri.shape[0]
                paths += [npath] * tri.shape[0]
                v_off += w.shape[0]
        for c in reversed(node.get("children", [])):
            stack.append((int(c), world, npath))
    if not faces or sum(f.shape[0] for f in faces) == 0:
        raise SceneError("mesh_empty", f"{path}: no triangles")
    f = np.concatenate(faces).astype(np.int32)
    uv = np.concatenate(uvs) if uvs else None
    if uv is not None and np.all(np.isnan(uv)):
        uv = None
    raw = RawMesh(np.concatenate(verts), f, np.arange(f.shape[0], dtype=np.int32), tuple(keys), int(f.shape[0]), uv)
    return ImportedMesh(raw, tuple(paths), mat_tags, node_tags, {}, double, native_metric=True)


def write_glb_triangles(out_path, imported: ImportedMesh, rgb: np.ndarray, extras: dict,
                        temperature_k: np.ndarray | None = None) -> Path:
    """GLB with one primitive per part key, one vertex per triangle corner (+Y up) and COLOR_0 = rgb[F].

    temperature_k [F] (optional) adds the application attribute _TEMPERATURE_K (float32; 0 = no value, since
    glTF accessors may not hold NaN).
    """
    raw = imported.raw
    keys = np.asarray(raw.usemtl, dtype=object)
    blobs, views, accessors, prims, mats = [], [], [], [], []

    def add(arr, target, comp, typ, bounds=False):
        data = np.ascontiguousarray(arr, dtype="<f4").tobytes()
        off = sum(len(b) for b in blobs)
        blobs.append(data + b"\0" * (-len(data) % 4))
        views.append({"buffer": 0, "byteOffset": off, "byteLength": len(data), "target": target})
        acc = {"bufferView": len(views) - 1, "componentType": comp, "count": int(arr.shape[0]), "type": typ}
        if bounds:                                                  # required for POSITION
            acc["min"], acc["max"] = arr.min(axis=0).tolist(), arr.max(axis=0).tolist()
        accessors.append(acc)
        return len(accessors) - 1

    for part in dict.fromkeys(raw.usemtl):
        sel = np.nonzero(keys == part)[0]
        pos = raw.vertices[raw.faces[sel]].reshape(-1, 3)
        pos = np.stack([pos[:, 0], pos[:, 2], -pos[:, 1]], axis=1)              # +Z up → +Y up
        col = np.repeat(np.asarray(rgb, dtype=np.float64)[sel], 3, axis=0)
        a_pos = add(pos, 34962, 5126, "VEC3", bounds=True)
        a_col = add(col, 34962, 5126, "VEC3")
        attrs = {"POSITION": a_pos, "COLOR_0": a_col}
        if temperature_k is not None:
            t = np.nan_to_num(np.asarray(temperature_k, dtype=np.float64)[sel], nan=0.0, posinf=0.0, neginf=0.0)
            attrs["_TEMPERATURE_K"] = add(np.repeat(t, 3), 34962, 5126, "SCALAR")
        mats.append({"name": str(part), "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0},
                     "doubleSided": True})
        prims.append({"attributes": attrs, "material": len(mats) - 1, "mode": 4})
    binary = b"".join(blobs)
    doc = {"asset": {"version": "2.0", "generator": "irsim", "extras": {"irsim": extras}}, "scene": 0,
           "scenes": [{"nodes": [0]}], "nodes": [{"name": "irsim_result", "mesh": 0}],
           "meshes": [{"primitives": prims}], "materials": mats, "accessors": accessors, "bufferViews": views,
           "buffers": [{"byteLength": len(binary)}]}
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<II", len(js), CHUNK_JSON) + js + struct.pack("<II", len(binary), CHUNK_BIN) + binary
    out = Path(out_path)
    if out.suffix.lower() != ".glb":
        raise ConfigError("out_path", "unsupported_format", f"{out.name}: write .glb", str(out))
    out.write_bytes(struct.pack("<III", GLB_MAGIC, 2, 12 + len(body)) + body)
    return out
