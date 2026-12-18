"""IF-03 mesh targets (P1-1, REQ-031): UF-03-19 building_polygons, UF-03-20 build_scene_mesh,
UF-03-21 sample_triangles. Independent of the trajectory (REQ-017).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .errors import SceneError
from .types import MeshFace, MeshSource, SceneMesh, ScatteringSpec

MIN_TRIANGLE_AREA_M2 = 1e-6
SAME_NORMAL_TOL = 1e-12


@dataclass(frozen=True)
class FacePolygon:
    face_id: str
    vertices_m: np.ndarray          # float64 [M, 3], counter-clockwise from outside
    surface: dict


# ------------------------------------------------------------------ UF-03-19
def building_polygons(spec: dict, target_id: str) -> list:
    """Walls (footprint edge order) then the roof as 3D polygons with outward normals; no floor.

    Args:
        spec: footprint_m [M, 2] counter-clockwise from above, base_z_m, height_m > 0, walls [M] surfaces, roof.
    Raises:
        SceneError: invalid footprint or wall list (IF-01 rejects them first).
    """
    from .scene import _signed_area
    fp = np.asarray(spec["footprint_m"], np.float64)
    base, h = float(spec["base_z_m"]), float(spec["height_m"])
    if fp.ndim != 2 or fp.shape[0] < 3 or not h > 0.0 or _signed_area(fp) <= 0.0:
        raise SceneError("invalid footprint", target_id)
    m = len(fp)
    if len(spec["walls"]) != m:
        raise SceneError("walls length mismatch", target_id)
    top = base + h
    out = []
    for i in range(m):
        (x0, y0), (x1, y1) = fp[i], fp[(i + 1) % m]
        out.append(FacePolygon(f"{target_id}:wall:{i}",
                               np.array([[x0, y0, base], [x1, y1, base], [x1, y1, top], [x0, y0, top]]),
                               spec["walls"][i]))
    out.append(FacePolygon(f"{target_id}:roof", np.column_stack([fp, np.full(m, top)]), spec["roof"]))
    return out


def scattering_spec(sc: dict) -> ScatteringSpec:
    if sc["model"] == "bragg_wind":                      # P1-5 (REQ-046)
        from .scattering.wind_sea import wind_sea_rms_height
        u = float(sc["u10_m_s"])
        return ScatteringSpec("bragg_wind", wind_sea_rms_height(u), u10_m_s=u,
                              wind_dir_rad=float(np.radians(sc["wind_dir_deg"])))
    return ScatteringSpec(sc["model"], sc["rms_height_m"], sc.get("corr_length_m"), sc.get("correlation"),
                          sc.get("rho_hhvv"))


def _triangle_geometry(xyz: np.ndarray, target_id: str):
    n = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
    mag = np.linalg.norm(n, axis=1)
    if mag.size and not float(mag.min()) >= 2.0 * MIN_TRIANGLE_AREA_M2:
        raise SceneError("degenerate triangle", target_id)
    return n / mag[:, None], 0.5 * mag


def flat_normal(tris: np.ndarray, target_id: str = "mesh") -> np.ndarray | None:
    """Unit normal of triangles [T, 3, 3] that all lie in one plane, else None."""
    n, _ = _triangle_geometry(tris, target_id)
    flat = np.all(np.abs(n - n[0]) <= SAME_NORMAL_TOL) and np.all(np.abs((tris - tris[0, 0]) @ n[0]) <= 1e-6)
    return n[0].copy() if flat else None


# ------------------------------------------------------------------ UF-03-20
def build_scene_mesh(targets: list, meshes: dict, material_of) -> tuple[SceneMesh, dict]:
    """Triangles of every building, mesh and flat surface target, in target order.

    Args:
        targets: normalized scene.targets.
        meshes: {target_id: MeshSource} of the inline and file meshes.
        material_of: callable (material spec dict, id) -> MaterialRecord (UF-03-12).
    Returns:
        (SceneMesh, tri_map): tri_map[face_id] is the int32 SceneMesh triangle of each ear-clip triangle of a polygon
        face (the order UF-03-08 samples), or of each triangle of a mesh group.
    """
    from .scene import _ear_clip
    from .scene_structure import face_frame
    xyz, face_idx, faces, tri_map = [], [], [], {}
    n_tri = 0

    def add(face_id, target_id, surf, tris, normal):
        nonlocal n_tri
        kind = surf.get("surface", "rough")
        mat = material_of(surf["material"], face_id) if "material" in surf else None
        sc = scattering_spec(surf["scattering"]) if "scattering" in surf else None
        faces.append(MeshFace(face_id, target_id, kind, surf.get("sigma0_db"), sc, mat, normal))
        xyz.append(tris)
        face_idx.append(np.full(len(tris), len(faces) - 1, np.int32))
        tri_map[face_id] = np.arange(n_tri, n_tri + len(tris), dtype=np.int32)
        n_tri += len(tris)

    def polygon(face_id, target_id, surf, poly, z_m=None):
        f = face_frame(poly, face_id, z_m=z_m)
        ears = np.asarray(_ear_clip(f.uv_m))
        add(face_id, target_id, surf, f.to_xyz(f.uv_m)[ears], f.normal.copy())

    for t in targets:
        tid = t["id"]
        if t["kind"] == "building":
            for p in building_polygons(t, tid):
                polygon(p.face_id, tid, p.surface, p.vertices_m)
        elif t["kind"] == "mesh":
            src: MeshSource = meshes[tid]
            for gi, g in enumerate(src.group_names):
                if g not in t["groups"]:
                    raise SceneError("group without surface", tid)
                tris = src.vertices_m[src.triangles[src.tri_group == gi]]
                add(f"{tid}:{g}", tid, t["groups"][g], tris, flat_normal(tris, tid))
        elif t["kind"] == "surface":
            poly = np.asarray(t["polygon_m"], np.float64)
            polygon(tid, tid, t, poly, t.get("z_m") if poly.shape[1] == 2 else None)
    if not faces:
        raise SceneError("scene mesh without faces")
    tri = np.concatenate(xyz)
    normal, area = _triangle_geometry(tri, "scene")
    v = tri.reshape(-1, 3)
    return SceneMesh(v, np.arange(len(v), dtype=np.int32).reshape(-1, 3), normal, area,
                     np.concatenate(face_idx), tuple(faces)), tri_map


# ------------------------------------------------------------------ UF-03-21
def triangle_point_count(area_m2: float, density: int, cell_area_m2: float) -> int:
    return int(math.ceil(int(density) * float(area_m2) / cell_area_m2))


def sample_triangle(vertices_m: np.ndarray, sigma0_db: float | None, density: int, cell_area_m2: float,
                    rng: np.random.Generator, target_id: str = "mesh"):
    """Uniform sub-scatterers of one rough triangle: (pos [N, 3], sigma [N], phase [N]).

    RNG order: barycentric (2N) -> phase (N). sigma0_db None is a scattering face sampled at unit sigma0."""
    if not isinstance(density, (int, np.integer)) or density < 10:
        raise SceneError("density below 10 per resolution cell", target_id)
    if sigma0_db is not None and not (-60.0 <= sigma0_db <= 10.0):
        raise SceneError("sigma0_db outside [-60, 10]", target_id)
    a, b, c = np.asarray(vertices_m, np.float64)
    area = 0.5 * float(np.linalg.norm(np.cross(b - a, c - a)))
    n = triangle_point_count(area, density, cell_area_m2)
    r = rng.random(2 * n).reshape(2, n)
    fold = r[0] + r[1] > 1.0
    r1 = np.where(fold, 1.0 - r[0], r[0])
    r2 = np.where(fold, 1.0 - r[1], r[1])
    pos = a + r1[:, None] * (b - a) + r2[:, None] * (c - a)
    phase = 2.0 * math.pi * rng.random(n)
    phase = np.where(phase >= 2.0 * math.pi, 0.0, phase)
    each = (1.0 if sigma0_db is None else 10.0 ** (sigma0_db / 10.0)) * area / n
    return pos, np.full(n, each), phase
