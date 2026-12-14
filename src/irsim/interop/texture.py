"""IF-12 texture material maps (REQ-023). UF-12-12 load_material_map, UF-12-13 assign_texture_materials.

A material map is an image whose texel values pick materials through a lookup table, as in DIRSIG's
material maps. Texels are nearest-neighbour, UVs repeat outside [0, 1), image row 0 is v = 1.
"""
from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from radarsim.products.metadata import sha256_file
from radarsim.trace import traced

from ..errors import ConfigError

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass(frozen=True)
class MaterialMap:
    texel_material: np.ndarray       # int16 [H, W], material index per texel
    sha256: str
    image: str
    materials: tuple                 # material ids it can produce (LUT values + fallback)

    def lookup(self, uv) -> np.ndarray:
        """Material index at uv [N, 2] (nearest texel, repeat)."""
        uv = np.asarray(uv, dtype=np.float64).reshape(-1, 2)
        h, w = self.texel_material.shape
        ix = np.mod(np.floor(uv[:, 0] * w), w).astype(np.int64)
        iy = np.mod(np.floor((1.0 - uv[:, 1]) * h), h).astype(np.int64)
        return self.texel_material[iy, ix]


@dataclass(frozen=True)
class TextureMaps:
    face_map: np.ndarray             # int16 [F], map index per face, −1 none
    corner_uv: np.ndarray            # float64 [F, 3, 2]
    maps: tuple

    def sample_material(self, face, point, vertices, faces, default=None) -> np.ndarray:
        """Material index of samples on faces: barycentric UV at the sample point, then the texel.

        Faces without a map keep `default` (their face material) — the caller passes mesh.material_idx[face].
        """
        face = np.asarray(face, dtype=np.int64).reshape(-1)
        p = np.asarray(point, dtype=np.float64).reshape(-1, 3)
        out = np.asarray(default if default is not None else np.zeros(face.size), dtype=np.int16).copy()
        m = self.face_map[face]
        sel = np.nonzero(m >= 0)[0]
        if sel.size == 0:
            return out
        tri = np.asarray(vertices)[np.asarray(faces)[face[sel]]]
        w = barycentric(tri, p[sel])
        uv = np.einsum("nk,nkd->nd", w, self.corner_uv[face[sel]])
        for mi in np.unique(m[sel]):
            k = m[sel] == mi
            out[sel[k]] = self.maps[int(mi)].lookup(uv[k])
        return out


def barycentric(tri: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Weights [N, 3] of points p [N, 3] in triangles tri [N, 3, 3] (projected into the triangle plane)."""
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    v0, v1, v2 = b - a, c - a, p - a
    d00 = np.einsum("ij,ij->i", v0, v0)
    d01 = np.einsum("ij,ij->i", v0, v1)
    d11 = np.einsum("ij,ij->i", v1, v1)
    d20 = np.einsum("ij,ij->i", v2, v0)
    d21 = np.einsum("ij,ij->i", v2, v1)
    den = d00 * d11 - d01 * d01
    ok = np.abs(den) > 1e-300
    safe = np.where(ok, den, 1.0)
    v = np.where(ok, (d11 * d20 - d01 * d21) / safe, 0.0)
    w = np.where(ok, (d00 * d21 - d01 * d20) / safe, 0.0)
    return np.stack([1.0 - v - w, v, w], axis=1)


# ------------------------------------------------------------------ UF-12-12
@traced("irsim.interop.load_material_map")
def load_material_map(spec: dict, fallback: str, material_index: dict, where: str = "material_map") -> MaterialMap:
    """Texel → material index array from an image and a value → material table (UF-12-12)."""
    if not isinstance(spec, dict) or "image" not in spec or "lut" not in spec:
        raise ConfigError(where, "missing_required", "material_map needs image and lut")
    lut = spec["lut"]
    if not isinstance(lut, dict) or not lut:
        raise ConfigError(f"{where}.lut", "type_mismatch", "expected a non-empty mapping")
    try:
        from PIL import Image
    except ImportError as exc:
        raise ConfigError(f"{where}.image", "unsupported_format", "Pillow not installed") from exc
    path = Path(spec["image"])
    try:
        img = Image.open(path)
        img.load()
    except (OSError, ValueError) as exc:
        raise ConfigError(f"{where}.image", "source_unreadable", f"{path}: {exc}", str(path)) from exc
    rgb = img.mode in ("RGB", "RGBA")
    for name in [fallback, *lut.values()]:
        if name not in material_index:
            raise ConfigError(f"{where}.lut", "unknown_material", f"{name!r} is not in the material DB", name)
    table = {}
    for key, name in lut.items():
        if rgb:
            if not isinstance(key, str) or not HEX.match(key):
                raise ConfigError(f"{where}.lut", "type_mismatch", f"RGB maps need '#rrggbb' keys, got {key!r}", key)
            table[int(key[1:], 16)] = material_index[name]
        else:
            if isinstance(key, bool) or not isinstance(key, int) or key < 0:
                raise ConfigError(f"{where}.lut", "type_mismatch", f"index maps need integer keys ≥ 0, got {key!r}",
                                  key)
            table[key] = material_index[name]
    if rgb:
        a = np.asarray(img.convert("RGB"), dtype=np.int64)
        values = (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]
    else:
        values = np.asarray(img if img.mode in ("L", "P", "I", "I;16") else img.convert("L"), dtype=np.int64)
    out = np.full(values.shape, material_index[fallback], dtype=np.int16)
    for val, mi in table.items():
        out[values == val] = mi
    used = tuple(dict.fromkeys([*lut.values(), fallback]))
    return MaterialMap(out, sha256_file(path), str(path), used)


# ------------------------------------------------------------------ UF-12-13
@traced("irsim.interop.assign_texture_materials")
def assign_texture_materials(mesh, src_xyz: list, src_uv: list, part_map: dict, maps: list):
    """Corner UVs of the (subdivided) faces and their centre-texel material (UF-12-13).

    src_xyz / src_uv: per object, the loaded faces in ENU [F_src, 3, 3] and their UVs [F_src, 3, 2] (or None).
    part_map: (object index, part index) → map index.
    """
    F = mesh.n_faces
    face_map = np.full(F, -1, dtype=np.int16)
    obj = np.asarray(mesh.object_idx, dtype=np.int64)
    part = np.asarray(mesh.part_idx, dtype=np.int64)
    for (oi, pi), mi in part_map.items():
        face_map[(obj == oi) & (part == pi)] = mi
    corner = np.zeros((F, 3, 2))
    mapped = np.nonzero(face_map >= 0)[0]
    src = np.asarray(mesh.src_face, dtype=np.int64)
    mat = np.asarray(mesh.material_idx).copy()
    for oi in np.unique(obj[mapped]):
        f = mapped[obj[mapped] == oi]
        uvs = src_uv[oi]
        if uvs is None or np.any(np.isnan(uvs[src[f]])):
            raise ConfigError(f"scene.objects[{oi}].mesh_path", "missing_uv",
                              "a part with material_map has faces without UV coordinates")
        tri = src_xyz[oi][src[f]]                                    # [n, 3, 3]
        cv = np.asarray(mesh.vertices)[np.asarray(mesh.faces)[f]]     # [n, 3, 3]
        for c in range(3):
            w = barycentric(tri, cv[:, c])
            corner[f, c] = np.einsum("nk,nkd->nd", w, uvs[src[f]])
        centre = corner[f].mean(axis=1)
        for mi in np.unique(face_map[f]):
            k = face_map[f] == mi
            mat[f[k]] = maps[int(mi)].lookup(centre[k])
    tex = TextureMaps(face_map, corner, tuple(maps))
    return dataclasses.replace(mesh, material_idx=mat.astype(np.int16), texture=tex)
