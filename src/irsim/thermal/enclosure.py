"""Enclosed air of closed objects (REQ-031): which facets face it and how its temperature moves (UF-05-09, UF-05-10).

An enclosure is a scene object whose mesh bounds a volume of air: a glasshouse, a car body. Its air is one
well-mixed node. Facets whose front side lies inside convect to that node instead of the outdoor air, and
object faces whose convective back faces the inside take the node as their back temperature. The node
exchanges heat with those surfaces and with the outdoor air by ventilation.

Inside means an odd number of the object's triangles above the point (a ray straight up). A shell that is
open at the bottom and stands on the ground (z = 0) is therefore closed by the ground, and its volume
Σ z̄ n_z A over its triangles is exact because the missing floor lies at z = 0.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from radarsim.trace import traced

from ..errors import ConfigError
from ..types import SceneMesh, ThermalFacets

RHO_CP_AIR = 1.2 * 1005.0        # J/(m³·K): dry air near 20 °C, 1 atm
SIDE_OFFSET_M = 1e-3             # same offset as the facet sample points (facets.POINT_OFFSET_M)
_JITTER = np.array([3.1e-6, 7.3e-6])   # moves the vertical ray off shared triangle edges
FLOOR_ON_GROUND_M = 2e-3        # a downward face this close to z = 0 is a floor lying on the ground


@dataclass(frozen=True)
class Enclosures:
    names: tuple[str, ...]
    volume_m3: np.ndarray        # [E]
    ach_per_h: np.ndarray        # [E] air changes per hour with the outdoor air
    h_inside: np.ndarray         # [E] W/(m²·K) convection of the inside fronts
    front: np.ndarray            # int64 [N_f] enclosure whose air the facet's front faces, −1 = outdoor
    back: np.ndarray             # int64 [N_f] enclosure whose air the convective back faces, −1 = material t_k
    notes: tuple = ()            # (warning code, detail) found while locating

    @property
    def n(self) -> int:
        return len(self.names)


class _Tris:
    """Triangles [T, 3, 3] in the vertices/faces form the occlusion search expects."""

    def __init__(self, tri: np.ndarray):
        self.vertices = np.asarray(tri, dtype=np.float64).reshape(-1, 3)
        self.faces = np.arange(self.vertices.shape[0], dtype=np.int64).reshape(-1, 3)
        self.n_faces = int(self.faces.shape[0])


def _above_count(points: np.ndarray, tri: np.ndarray) -> np.ndarray:
    """Number of triangles straight above each point (int [M]), with the binned search of the thermal
    occlusion queries (work ~ points + triangle footprints, not points × triangles)."""
    from ..render.thermal_geometry import pane_crossings
    if tri.shape[0] == 0 or points.shape[0] == 0:
        return np.zeros(points.shape[0], dtype=np.int64)
    q = np.array(points, dtype=np.float64)
    q[:, :2] += _JITTER
    _, counts = pane_crossings(_Tris(tri), q, np.array([0.0, 0.0, 1.0]), np.zeros(tri.shape[0], np.int64), 1)
    return counts[:, 0].astype(np.int64)


def _inside(points: np.ndarray, tri: np.ndarray) -> np.ndarray:
    """Upward-ray parity of points [M, 3] against triangles [T, 3, 3] → bool [M]."""
    return (_above_count(points, tri) % 2) == 1


def shell_volume(tri: np.ndarray) -> float:
    """Σ z̄ n_z A of outward-facing triangles [T, 3, 3]: the volume above z = 0 they bound (m³)."""
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])           # 2 A n
    return float(np.sum(tri[:, :, 2].mean(axis=1) * cross[:, 2]) / 2.0)


@traced("irsim.thermal.locate_enclosures", assumptions=("A20",))
def locate_enclosures(facets: ThermalFacets, mesh: SceneMesh, specs, back_convective: np.ndarray) -> Enclosures:
    """Enclosure volumes and the facet sides that face each enclosure's air (UF-05-09).

    specs: the validated thermal.enclosures items ({object, air_changes_per_hour, h_inside_wm2k, parts?}); parts
    limits the bounding faces to those parts of the object (REQ-037), e.g. leaving out a porch canopy.
    back_convective: bool [N_f], object faces whose material back is convective.
    A side inside several enclosures belongs to the smallest one.
    """
    specs = tuple(specs or ())
    nf = facets.n
    front = np.full(nf, -1, dtype=np.int64)
    back = np.full(nf, -1, dtype=np.int64)
    if not specs:
        return Enclosures((), np.zeros(0), np.zeros(0), np.zeros(0), front, back)
    notes = []
    names, vol, ach, h_in, tris = [], [], [], [], []
    for i, sp in enumerate(specs):
        key = f"thermal.enclosures[{i}].object"
        oid = sp["object"]
        if oid not in mesh.object_ids:
            raise ConfigError(key, "unknown_object", f"{oid!r} is not in scene.objects", oid)
        if oid in names:
            raise ConfigError(key, "duplicate_enclosure", f"{oid!r} is listed twice", oid)
        k = mesh.object_ids.index(oid)
        sel = np.asarray(mesh.object_idx) == k
        if sp.get("parts"):
            pnames = tuple(mesh.part_names[k]) if len(mesh.part_names) > k else ()
            bad = [p for p in sp["parts"] if p not in pnames]
            if bad:
                raise ConfigError(f"thermal.enclosures[{i}].parts", "unknown_part",
                                  f"{bad[0]!r} is not a part of {oid!r} (parts: {list(pnames)})", bad[0])
            want = np.array([pnames.index(p) for p in sp["parts"]])
            sel &= np.isin(np.asarray(mesh.part_idx), want)
        tri = mesh.vertices[mesh.faces[sel]]
        v = shell_volume(tri)
        if not v > 1e-6:
            raise ConfigError(key, "enclosure_not_closed",
                              f"{oid!r} bounds {v:.3g} m³; it needs outward normals around a volume", oid)
        normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        if tri[:, :, 2].min() > SIDE_OFFSET_M and not np.any(normal[:, 2] < 0):
            notes.append(("ENCLOSURE_OPEN_ABOVE_GROUND",
                          f"{oid!r} has no downward faces and does not reach the ground (lowest z "
                          f"{tri[:, :, 2].min():.3g} m); the ground closes it, so its volume and inside reach down to z = 0"))
        names.append(oid)
        vol.append(v)
        ach.append(float(sp["air_changes_per_hour"]))
        h_in.append(float(sp["h_inside_wm2k"]))
        tris.append(tri)
    centre, normal = np.asarray(facets.center_m), np.asarray(facets.normal)
    kind = np.asarray(facets.kind)
    side_pts = {"front": centre + SIDE_OFFSET_M * normal, "back": centre - SIDE_OFFSET_M * normal}
    cand = {"front": np.nonzero(kind != 2)[0], "back": np.nonzero(np.asarray(back_convective, dtype=bool))[0]}
    target = {"front": front, "back": back}
    for e in np.argsort(vol)[::-1]:                    # smallest last, so it wins
        tri = tris[e]
        lo, hi = tri.reshape(-1, 3).min(axis=0), tri.reshape(-1, 3).max(axis=0)
        for side in ("front", "back"):
            idx = cand[side]
            p = side_pts[side][idx]
            near = np.all((p[:, :2] >= lo[:2]) & (p[:, :2] <= hi[:2]), axis=1) & (p[:, 2] <= hi[2])
            sel = idx[near]
            inside = _inside(side_pts[side][sel], tri)
            if side == "front":                        # ground cells under a floor lying on the ground face no air
                n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
                floor = tri[(n[:, 2] < 0) & (tri[:, :, 2].max(axis=1) <= FLOOR_ON_GROUND_M)]
                cells = inside & (kind[sel] == 1)
                if floor.shape[0] and cells.any():
                    under = np.zeros_like(cells)
                    low = side_pts[side][sel[cells]] - np.array([0.0, 0.0, 1.0])   # 1 m below, so the floor is above
                    under[cells] = _above_count(low, floor) % 2 == 1
                    inside &= ~under
            target[side][sel[inside]] = e
    for e, name in enumerate(names):
        if not np.any(front == e) and not np.any(back == e):
            notes.append(("ENCLOSURE_NO_SURFACES", f"{name!r}: no facet faces its air; it only follows the "
                                                   "outdoor air by ventilation"))
    return Enclosures(tuple(names), np.array(vol), np.array(ach), np.array(h_in), front, back, tuple(notes))


@traced("irsim.thermal.step_enclosure_air", assumptions=("A20",))
def step_enclosure_air(t_air: np.ndarray, t_out: float, dt: float, volume_m3: np.ndarray, ach_per_h: np.ndarray,
                       ha_e: np.ndarray, hat_e: np.ndarray) -> np.ndarray:
    """Backward-Euler step of each enclosure's air node (UF-05-10).

    ρc V dT/dt = Σ hA (T_s − T) + ρc V (ACH/3600) (T_out − T), with the surface temperatures held at the
    end of the step: ha_e = Σ hA [E] (W/K), hat_e = Σ hA T_s [E] (W).
    """
    t_air = np.asarray(t_air, dtype=np.float64)
    if not (dt > 0 and np.isfinite(t_out)):
        raise ValueError("dt must be > 0 and t_out finite")
    if np.any(~np.isfinite(hat_e)) or np.any(ha_e < 0):
        raise ValueError("non-finite surface sums")
    cap = RHO_CP_AIR * volume_m3 / dt
    g_v = RHO_CP_AIR * volume_m3 * ach_per_h / 3600.0
    den = cap + ha_e + g_v
    if np.any(den <= 0):
        raise ValueError("enclosure with no capacity")
    return (cap * t_air + hat_e + g_v * t_out) / den
