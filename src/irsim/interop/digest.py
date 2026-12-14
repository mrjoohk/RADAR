"""UF-12-09 model_digest: one sha256 over a model file and the files it pulls in."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from radarsim.products.metadata import sha256_file

from ..errors import ConfigError


def _rel(p: Path, base: Path) -> str:
    try:
        return Path(os.path.relpath(p, base)).as_posix()
    except ValueError:                                             # another drive
        return p.as_posix()


def _combine(entries) -> str:
    text = json.dumps(sorted(entries), separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def model_digest(mesh_path, key: str = "mesh_path") -> str:
    """sha256 of the model; .gltf adds its relative buffers and images, USD adds every dependent layer/asset."""
    path = Path(mesh_path)
    if not path.is_file():
        raise ConfigError(key, "source_unreadable", f"{path}: no such file", str(path))
    suffix = path.suffix.lower()
    base = path.resolve().parent
    if suffix == ".gltf":
        entries = [[path.name, sha256_file(path)]]
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return sha256_file(path)
        for item in doc.get("buffers", []) + doc.get("images", []):
            uri = item.get("uri")
            if not uri or uri.startswith("data:") or ":" in uri:
                continue
            f = path.parent / uri
            entries.append([uri, sha256_file(f) if f.is_file() else "missing"])
        return _combine(entries)
    if suffix in (".usd", ".usda", ".usdc"):
        try:
            from pxr import Sdf, UsdUtils
        except ImportError:
            return sha256_file(path)
        layers, assets, unresolved = UsdUtils.ComputeAllDependencies(Sdf.AssetPath(str(path.resolve())))
        entries = [[_rel(Path(l.realPath), base), sha256_file(l.realPath)] for l in layers if l.realPath]
        entries += [[_rel(Path(a), base), sha256_file(a)] for a in assets if Path(a).is_file()]
        entries += [[str(u), "unresolved"] for u in unresolved]
        return _combine(entries)
    return sha256_file(path)
