"""IF-02 mesh loading and geometry.

UF-02-01 parse_obj   UF-02-02 transform_vertices   UF-02-03 face_geometry
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from radarsim.trace import traced

from ..errors import ConfigError, IrRunLog, SceneError

DEGENERATE_AREA_M2 = 1e-12


@dataclass(frozen=True)
class RawMesh:
    vertices: np.ndarray     # float64 [V,3] OBJ units
    faces: np.ndarray        # int32 [F,3] 0-based
    src_poly: np.ndarray     # int32 [F] index of the source polygon
    usemtl: tuple[str, ...]  # length F
    n_poly: int
    uv: np.ndarray | None = None   # float64 [F,3,2] per corner, v up (OBJ/USD convention), NaN = none (REQ-023)


@dataclass(frozen=True)
class ImportedMesh:
    """A loaded model (IF-12): RawMesh plus where each face came from and the IR tags found in the file.

    For USD and glTF the vertices are already metres, z-up, right-handed; raw.usemtl holds the part key
    (bound material path or name) and node_path the mesh prim path or glTF node path of each face.
    """

    raw: RawMesh
    node_path: tuple[str, ...] = ()
    material_tags: dict = field(default_factory=dict)      # part key → part condition
    node_tags: dict = field(default_factory=dict)          # node path → part condition
    aliases: dict = field(default_factory=dict)            # part key → (simready base, coating or None)
    double_sided: dict = field(default_factory=dict)       # node path or part key → bool
    native_metric: bool = False                            # True: metres, z-up (axes must not be given)


def _obj_index(tok: str, n_vertices: int, path: Path, line_no: int) -> int:
    try:
        i = int(tok.split("/")[0])
    except ValueError as exc:
        raise SceneError("mesh_bad_face", f"{path}:{line_no}: {tok!r}") from exc
    if i == 0 or i > n_vertices or i < -n_vertices:
        raise SceneError("mesh_index_out_of_range", f"{path}:{line_no}: index {i} with {n_vertices} vertices")
    return i - 1 if i > 0 else n_vertices + i


@traced("irsim.scene.parse_obj", assumptions=("A3",))
def parse_obj(mesh_path: str | Path, key: str = "mesh_path") -> RawMesh:
    """Read v / f / usemtl from a Wavefront OBJ; fan-triangulate n-gons (UF-02-01).

    Negative indices count back from the vertices read so far. Faces before any usemtl get
    the name "default". vt gives corner UVs when faces use v/vt. Other statements are ignored.
    """
    path = Path(mesh_path)
    if path.suffix.lower() != ".obj":
        raise ConfigError(key, "unsupported_format", f"{path.name}: not one of {sorted(MODEL_SUFFIXES)}", str(path))
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise SceneError("mesh_unreadable", f"{path}: {exc}") from exc
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    src: list[int] = []
    names: list[str] = []
    tex: list[tuple[float, float]] = []
    uvs: list = []
    current = "default"
    n_poly = 0
    for line_no, line in enumerate(text.splitlines(), 1):
        parts = line.split("#", 1)[0].split()
        if not parts:
            continue
        tag = parts[0]
        if tag == "v":
            try:
                xyz = tuple(float(x) for x in parts[1:4])
            except ValueError as exc:
                raise SceneError("mesh_non_finite", f"{path}:{line_no}: {line.strip()!r}") from exc
            if len(xyz) != 3 or not all(math.isfinite(x) for x in xyz):
                raise SceneError("mesh_non_finite", f"{path}:{line_no}: {line.strip()!r}")
            verts.append(xyz)
        elif tag == "vt":
            try:
                tex.append((float(parts[1]), float(parts[2]) if len(parts) > 2 else 0.0))
            except (ValueError, IndexError) as exc:
                raise SceneError("mesh_non_finite", f"{path}:{line_no}: {line.strip()!r}") from exc
        elif tag == "f":
            idx = [_obj_index(t, len(verts), path, line_no) for t in parts[1:]]
            if len(idx) < 3:
                raise SceneError("mesh_bad_face", f"{path}:{line_no}: face with {len(idx)} vertices")
            ti = []
            for t in parts[1:]:
                bits = t.split("/")
                ti.append(_obj_index(bits[1], len(tex), path, line_no) if len(bits) > 1 and bits[1] else None)
            for k in range(1, len(idx) - 1):
                faces.append((idx[0], idx[k], idx[k + 1]))
                c = (ti[0], ti[k], ti[k + 1])
                uvs.append(None if None in c else [tex[j] for j in c])
                src.append(n_poly)
                names.append(current)
            n_poly += 1
        elif tag == "usemtl":
            current = " ".join(parts[1:]) if len(parts) > 1 else "default"
    if not faces:
        raise SceneError("mesh_empty", f"{path}: no faces")
    uv = None
    if any(u is not None for u in uvs):
        uv = np.array([u if u is not None else [[np.nan, np.nan]] * 3 for u in uvs], dtype=np.float64)
    return RawMesh(vertices=np.asarray(verts, dtype=np.float64).reshape(-1, 3),
                   faces=np.asarray(faces, dtype=np.int32), src_poly=np.asarray(src, dtype=np.int32),
                   usemtl=tuple(names), n_poly=n_poly, uv=uv)


MODEL_SUFFIXES = {".obj": "obj", ".usd": "usd", ".usda": "usd", ".usdc": "usd", ".gltf": "gltf", ".glb": "gltf"}


def load_model(mesh_path: str | Path, key: str = "mesh_path") -> ImportedMesh:
    """Loader registry of UF-02-01: OBJ here, USD (UF-12-01) and glTF (UF-12-02) in irsim.interop."""
    kind = MODEL_SUFFIXES.get(Path(mesh_path).suffix.lower())
    if kind == "usd":
        from ..interop.usd_io import read_usd_mesh
        return read_usd_mesh(mesh_path, key)
    if kind == "gltf":
        from ..interop.gltf_io import read_gltf_mesh
        return read_gltf_mesh(mesh_path, key)
    raw = parse_obj(mesh_path, key)
    return ImportedMesh(raw, ("",) * raw.faces.shape[0])


def rotation_zyx(yaw: float, pitch: float, roll: float) -> np.ndarray:
    """R = Rz(yaw)·Ry(pitch)·Rx(roll), right-handed (yaw: +x → +y)."""
    cz, sz = math.cos(yaw), math.sin(yaw)
    cy, sy = math.cos(pitch), math.sin(pitch)
    cx, sx = math.cos(roll), math.sin(roll)
    rz = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]])
    ry = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]])
    rx = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]])
    return rz @ ry @ rx


_Y_UP = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]])   # (x, y, z) → (x, −z, y)


@traced("irsim.scene.transform_vertices", assumptions=("A3",))
def transform_vertices(vertices, axes: str, scale: float, yaw: float, pitch: float, roll: float,
                       position_m) -> np.ndarray:
    """OBJ → ENU: axis convention, scale, ZYX rotation, translation (UF-02-02)."""
    v = np.asarray(vertices, dtype=np.float64).reshape(-1, 3)
    pos = np.asarray(position_m, dtype=np.float64).reshape(3)
    if not np.all(np.isfinite(pos)) or not all(math.isfinite(x) for x in (scale, yaw, pitch, roll)):
        raise ConfigError("position_m", "non_finite", "object placement")
    if not scale > 0:
        raise ConfigError("scale", "out_of_range", f"scale {scale} ≤ 0", scale)
    if axes == "y_up":
        v = v @ _Y_UP.T
    elif axes != "z_up":
        raise ConfigError("axes", "invalid_choice", str(axes), axes)
    return (scale * v) @ rotation_zyx(yaw, pitch, roll).T + pos[None, :]


@traced("irsim.scene.face_geometry")
def face_geometry(vertices_enu, faces, object_id: str | None = None,
                  log: IrRunLog | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Unit normals (counter-clockwise side), areas and the keep mask (area ≥ 1e-12 m²) (UF-02-03)."""
    v = np.asarray(vertices_enu, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64).reshape(-1, 3)
    c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    norm = np.linalg.norm(c, axis=1)
    area = 0.5 * norm
    keep = area >= DEGENERATE_AREA_M2
    normal = np.zeros_like(c)
    normal[keep] = c[keep] / norm[keep, None]
    if f.shape[0] and not keep.any():
        raise SceneError("mesh_empty", "every face is degenerate", object_id)
    removed = int((~keep).sum())
    if removed and log is not None:
        log.warn("DEGENERATE_FACES_REMOVED", f"object {object_id}: {removed} faces")
    return normal, area, keep
