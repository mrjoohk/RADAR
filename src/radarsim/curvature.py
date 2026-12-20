"""UF-03-28 (P2-1, 2026-12-18) — move synthetic targets and grid points onto the WGS84 ellipsoid (earth_curvature).

A point (x, y, z) with z = ellipsoid height - h0 keeps its horizontal ENU (x, y); its ENU z' is solved on the ENU
vertical so that the geodetic height is h0 + z (Newton, residual <= 1e-6 m). A rigid target is moved by its reference
point r -> r' with the minimal rotation R that takes the frame vertical to the ellipsoid normal at r'
(v' = r' + R (v - r)). geo targets are left as they are (already exact).

Rigid rotation is applied to points, surface polygons and inline mesh vertices. Buildings and volumes (vertical
prisms), canonical targets (scalar orientation) and file meshes are translated by r' - r only: their schema has no
way to carry a tilt. The tilt is the angle between the ENU vertical and the normal, horizontal distance / R
(1.3 mrad at 8 km); see the implementation report.

3-Gate 2026-12-19: the reference point of a file mesh is the mean of its loaded ENU vertices (IF-01 loads the file,
`config.platform.file_mesh_refs`, and passes the points as mesh_refs); an inline mesh uses its vertex mean (inline
meshes carry no transform after normalisation). A 2-D surface (polygon_m + z_m) keeps its 2-D form when R = I (target
at the frame origin), so its P0 sampling path is unchanged; otherwise the rotated polygon is 3-D.
"""
from __future__ import annotations

import copy
import math

import numpy as np

from .calibration.geodesy import _rotation, convert_enu_geodetic
from .errors import ConfigError
from .types import EnuFrame

MAX_HORIZONTAL_M = 50_000.0
TOL_M = 1e-6
MAX_ITER = 10


def ellipsoid_normal_e(points_m: np.ndarray, frame: EnuFrame) -> np.ndarray:
    """Unit ellipsoid normal (geodetic up) in E at E points [P,3]."""
    p = np.asarray(points_m, dtype=np.float64).reshape(-1, 3)
    if p.shape[0] == 0:
        return np.zeros((0, 3))
    g = convert_enu_geodetic(p, frame, "to_geodetic")
    la, lo = np.radians(g[:, 0]), np.radians(g[:, 1])
    n = np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])
    return n @ _rotation(frame.lat0_deg, frame.lon0_deg).T


def move_points(points_m: np.ndarray, frame: EnuFrame) -> np.ndarray:
    """Point rule: keep (x, y), solve ENU z' with geodetic height h0 + z."""
    p = np.asarray(points_m, dtype=np.float64).reshape(-1, 3)
    if p.shape[0] == 0:
        return np.zeros((0, 3))
    out = p.copy()
    target = frame.h0_m + p[:, 2]
    for _ in range(MAX_ITER + 1):
        g = convert_enu_geodetic(out, frame, "to_geodetic")
        res = g[:, 2] - target
        if np.all(np.abs(res) <= TOL_M):
            return out
        nz = ellipsoid_normal_e(out, frame)[:, 2]          # d h / d z' = normal . z_E
        out[:, 2] -= res / nz
    raise ConfigError("scene.earth_curvature", "out_of_range", "curvature solve did not converge")


def _rotation_to(n: np.ndarray) -> np.ndarray:
    """Minimal rotation (Rodrigues) taking z = (0, 0, 1) to the unit vector n."""
    z = np.array([0.0, 0.0, 1.0])
    v = np.cross(z, n)
    s = float(np.linalg.norm(v))
    c = float(np.dot(z, n))
    if s < 1e-15:
        return np.eye(3)
    k = v / s
    K = np.array([[0.0, -k[2], k[1]], [k[2], 0.0, -k[0]], [-k[1], k[0], 0.0]])
    return np.eye(3) + s * K + (1.0 - c) * (K @ K)


def reference_point(t: dict, mesh_refs: dict | None = None) -> np.ndarray | None:
    """Reference point r of a target dict (None for geo, and for a file mesh whose loaded reference is not given)."""
    kind = t["kind"]
    if kind in ("point", "canonical"):
        return np.asarray(t["position_m"], dtype=np.float64)
    if kind == "surface":
        poly = np.asarray(t["polygon_m"], dtype=np.float64)
        if poly.shape[1] == 2:
            return np.array([poly[:, 0].mean(), poly[:, 1].mean(), float(t.get("z_m", 0.0))])
        return poly.mean(axis=0)
    if kind == "volume":
        v = np.asarray(t["vertices"], dtype=np.float64)
        z = float(t.get("base_z_m", 0.0)) if v.shape[1] == 2 else float(v[:, 2].mean())
        return np.array([v[:, 0].mean(), v[:, 1].mean(), z])
    if kind == "building":
        fp = np.asarray(t["footprint_m"], dtype=np.float64)
        return np.array([fp[:, 0].mean(), fp[:, 1].mean(), float(t["base_z_m"])])
    if kind == "mesh":
        if "vertices_m" in t:
            return np.asarray(t["vertices_m"], dtype=np.float64).mean(axis=0)
        if mesh_refs is not None and t["id"] in mesh_refs:
            return np.asarray(mesh_refs[t["id"]], dtype=np.float64)
        return None
    return None


def check_reference_distance(targets: list, frame: EnuFrame | None = None, mesh_refs: dict | None = None) -> None:
    """Reject a synthetic target whose reference point lies more than 50 km horizontally from the frame origin (a file
    mesh is judged once its loaded reference is given)."""
    for i, t in enumerate(targets):
        r = reference_point(t, mesh_refs)
        if r is None:
            continue
        d = math.hypot(r[0], r[1])
        if d > MAX_HORIZONTAL_M * (1 + 1e-12):
            raise ConfigError(f"scene.targets[{i}]", "out_of_range",
                              f"reference point {d / 1000:.3f} km from the frame origin (> 50 km)", d)


def move_targets(targets: list, frame: EnuFrame, mesh_refs: dict | None = None) -> list:
    """Rigid ellipsoid move of every synthetic target (new dicts; geo targets returned unchanged). File meshes need
    their loaded reference points in mesh_refs ({id: [3]})."""
    check_reference_distance(targets, frame, mesh_refs)
    out = []
    for t in targets:
        if t["kind"] == "mesh" and "file" in t and (mesh_refs is None or t["id"] not in mesh_refs):
            raise ConfigError("scene.earth_curvature", "missing_required",
                              f"file mesh {t['id']}: reference point of the loaded vertices not given")
        r = reference_point(t, mesh_refs)
        if r is None:
            out.append(t)
            continue
        r2 = move_points(r[None], frame)[0]
        R = _rotation_to(ellipsoid_normal_e(r2[None], frame)[0])
        tt = copy.deepcopy(t)
        kind = t["kind"]
        shift = r2 - r
        if kind in ("point", "canonical"):
            tt["position_m"] = [float(x) for x in r2]
        elif kind == "surface":
            poly = np.asarray(t["polygon_m"], dtype=np.float64)
            if poly.shape[1] == 2 and np.array_equal(R, np.eye(3)):        # keep the P0 form (A4)
                tt["polygon_m"] = [[float(x + shift[0]), float(y + shift[1])] for x, y in poly]
                tt["z_m"] = float(t.get("z_m", 0.0) + shift[2])
                out.append(tt)
                continue
            if poly.shape[1] == 2:
                poly = np.column_stack([poly, np.full(poly.shape[0], float(t.get("z_m", 0.0)))])
                tt.pop("z_m", None)
            tt["polygon_m"] = [[float(c) for c in row] for row in (r2 + (poly - r) @ R.T)]
        elif kind == "volume":
            v = np.asarray(t["vertices"], dtype=np.float64)
            if v.shape[1] == 2:
                tt["vertices"] = [[float(x + shift[0]), float(y + shift[1])] for x, y in v]
                tt["base_z_m"] = float(t.get("base_z_m", 0.0) + shift[2])
            else:
                tt["vertices"] = [[float(c) for c in row] for row in (v + shift)]
        elif kind == "building":
            fp = np.asarray(t["footprint_m"], dtype=np.float64)
            tt["footprint_m"] = [[float(x + shift[0]), float(y + shift[1])] for x, y in fp]
            tt["base_z_m"] = float(t["base_z_m"] + shift[2])
        elif kind == "mesh":
            if "vertices_m" in t:
                v = np.asarray(t["vertices_m"], dtype=np.float64)
                tt["vertices_m"] = [[float(c) for c in row] for row in (r2 + (v - r) @ R.T)]
            else:
                tr = dict(t.get("transform") or {"translate_m": [0.0, 0.0, 0.0], "yaw_rad": 0.0})
                tr["translate_m"] = [float(x) for x in np.asarray(tr.get("translate_m", [0, 0, 0])) + shift]
                tr.setdefault("yaw_rad", 0.0)
                tt["transform"] = tr
        out.append(tt)
    return out


def reference_geodetic(targets: list, frame: EnuFrame, mesh_refs: dict | None = None) -> list:
    """[{id, lat_deg, lon_deg, h_m}] of the moved reference points (metadata.platform.earth_curvature) of the
    unmoved targets (a rigid move takes r to the point-rule image r')."""
    out = []
    for t in targets:
        r = reference_point(t, mesh_refs)
        if r is None:
            continue
        g = convert_enu_geodetic(move_points(r[None], frame), frame, "to_geodetic")[0]
        out.append({"id": t["id"], "lat_deg": float(g[0]), "lon_deg": float(g[1]), "h_m": float(g[2])})
    return out
