"""Shared helpers for the P1-1 tests (REQ-031 .. REQ-036)."""
from __future__ import annotations

import copy
import json
import struct
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence_pack" / "p1_raytracing"

# BOX0: 20 m (x) x 10 m (y) x 10 m, no floor, outward winding
BOX0_VERTS = [[-10.0, -5.0, 0.0], [10.0, -5.0, 0.0], [10.0, 5.0, 0.0], [-10.0, 5.0, 0.0],
              [-10.0, -5.0, 10.0], [10.0, -5.0, 10.0], [10.0, 5.0, 10.0], [-10.0, 5.0, 10.0]]
BOX0_TRIS = [[0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7], [4, 5, 6], [4, 6, 7]]
ROUGH = {"surface": "rough", "sigma0_db": -10.0, "density": 10}
GROUPS_ROUGH = {"default": ROUGH}
METAL = {"surface": "smooth", "material": {"name": "metal"}}
CONCRETE = {"surface": "smooth", "material": {"name": "concrete"}}


def obj_text() -> str:
    return "\n".join(["v %g %g %g" % tuple(v) for v in BOX0_VERTS] + ["f %d %d %d" % tuple(i + 1 for i in t)
                                                                       for t in BOX0_TRIS]) + "\n"


def _facets(scale, flip=False, zero=False):
    v = np.asarray(BOX0_VERTS) * scale
    for t in BOX0_TRIS:
        a, b, c = v[t]
        n = np.cross(b - a, c - a)
        n = n / np.linalg.norm(n)
        yield (n * (-1.0 if flip else 1.0)) * (0.0 if zero else 1.0), (a, b, c)


def box0_stl_ascii(scale: float) -> str:
    out = ["solid box0"]
    for n, pts in _facets(scale):
        out.append(" facet normal %r %r %r\n  outer loop" % tuple(float(x) for x in n))
        out += ["   vertex %r %r %r" % tuple(float(x) for x in p) for p in pts]
        out.append("  endloop\n endfacet")
    return "\n".join(out + ["endsolid box0"]) + "\n"


def box0_stl_binary(scale: float, header: bytes = b"box0", flip_normals=False, zero_normals=False) -> bytes:
    body = b"".join(struct.pack("<12fH", *[float(x) for x in n], *[float(x) for p in pts for x in p], 0)
                    for n, pts in _facets(scale, flip_normals, zero_normals))
    return header.ljust(80, b"\0")[:80] + struct.pack("<I", len(BOX0_TRIS)) + body


def scene_of(cfg: dict):
    """(Scatterers, SceneMesh) of a config."""
    from radarsim.config import validate_config
    from radarsim.runner.core import make_pol_rng, make_rng_streams
    from radarsim.scene import build_scene_and_mesh
    vc = validate_config(cfg)
    pol = vc.get("radar.polarization")
    rs, _ = make_rng_streams(vc["run.seed"], vc.get("scene.seed"), pol)
    return build_scene_and_mesh(vc, rs, rng_pol=None if pol is None else make_pol_rng(vc["run.seed"]))


def traced_of(cfg: dict, backend: str = "cpu"):
    """(vc, platform, base scatterers, mesh, TracedScene, warnings) of a config."""
    from radarsim.config import validate_config
    from radarsim.raytracing import trace_scene
    from radarsim.testing import backend_handle
    from radarsim.trajectory import build_platform_state
    vc = validate_config(cfg)
    ps = build_platform_state(vc, None)
    sc, mesh = scene_of(cfg)
    traced, warnings = trace_scene(vc, ps, sc, mesh, backend_handle(backend))
    return vc, ps, sc, mesh, traced, warnings


def quad(a, b, c, d):
    """Two triangles of the planar quad a, b, c, d (counter-clockwise)."""
    return [list(map(float, p)) for p in (a, b, c, d)], [[0, 1, 2], [0, 2, 3]]


def record(topic: str, name: str, obj) -> Path:
    d = EVIDENCE / topic
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.json"
    p.write_text(json.dumps(obj, indent=1, default=float, sort_keys=True) + "\n", encoding="utf-8")
    return p


def gpu_or_skip():
    import pytest
    from radarsim.runner.core import probe_gpu
    if not probe_gpu():
        pytest.skip("no CUDA device")


def deep(d, **kw):
    c = copy.deepcopy(d)
    c.update(kw)
    return c


# ------------------------------------------------------------------ REQ-033 canonical mesh targets (X GEOM0)
RADAR_CENTER = np.array([0.0, 5000.0, 5000.0])


def _u(a):
    return a / np.linalg.norm(a)


def _oriented(verts, tris, toward):
    """Winding chosen so that every normal has a positive component along `toward`."""
    v = np.asarray(verts, float)
    out = []
    for t in tris:
        n = np.cross(v[t[1]] - v[t[0]], v[t[2]] - v[t[0]])
        out.append(list(t) if n @ toward > 0 else [t[0], t[2], t[1]])
    return v.tolist(), out


def canonical_mesh(shape: str, tid: str, center, surface=None, a: float = 1.0) -> dict:
    """Plate normal to the aperture-centre line of sight, dihedral with its fold along azimuth and its opening towards
    the radar, or triangular trihedral with its axis along the line of sight; 1 m, smooth metal by default."""
    c = np.asarray(center, float)
    los = _u(RADAR_CENTER - c)
    ex = np.array([1.0, 0.0, 0.0])
    ev = np.cross(los, ex)
    if shape == "plate":
        p = [c + a * (i * ex + j * ev) for i, j in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
        v, t = _oriented(p, [[0, 1, 2], [0, 2, 3]], los)
    elif shape == "dihedral":
        d1, d2 = _u(los + ev), _u(los - ev)
        p = [c - a / 2 * ex, c + a / 2 * ex]
        p += [q + a * d1 for q in p] + [q + a * d2 for q in p]
        v, t = _oriented(p, [[0, 1, 3], [0, 3, 2], [0, 1, 5], [0, 5, 4]], los)
    else:
        e3, e1 = los, ex
        e2 = np.cross(e3, e1)
        edges = [_u(e3 / np.sqrt(3) + np.sqrt(2 / 3) * (np.cos(q) * e1 + np.sin(q) * e2)) for q in
                 np.pi / 2 + 2 * np.pi / 3 * np.arange(3)]
        p = [c] + [c + a * e for e in edges]
        v, t = _oriented(p, [[0, 1, 2], [0, 2, 3], [0, 3, 1]], los)
    return {"id": tid, "kind": "mesh", "vertices_m": v, "triangles": t, "groups": {"default": surface or METAL}}


CANONICAL_POS = {"plate": (0.0, -18.0, 0.0), "dihedral": (0.0, 0.0, 0.0), "trihedral": (0.0, 18.0, 0.0)}


def canonical_config(max_order: int, channel: str, surface=None, shapes=("plate", "dihedral", "trihedral"),
                     backend: str = "cpu", raytracing=None) -> dict:
    """REQ-033 scene: the three targets 18 m (about 51 range cells) apart, aperture fraction 0.25, Taylor windows."""
    from radarsim.scenarios import grid_cells_for, mesh_config
    tg = [canonical_mesh(s, s, CANONICAL_POS[s], surface if s == "plate" else None) for s in shapes]
    return mesh_config(tg, {"max_order": max_order, **(raytracing or {})}, polarization=channel, aperture_fraction=0.25,
                       range_window="taylor", az_window="taylor", products=("slc", "sigma0_db"),
                       grid_cells=grid_cells_for(26.0, 46.0, 0.25), extra={"run": {"backend": backend}})


def canonical_eval_targets(material=None, shapes=("plate", "dihedral", "trihedral")) -> list:
    dims = {"plate": [1.0, 1.0], "dihedral": [1.0, 1.0], "trihedral": [1.0]}
    return [{"target": s, "shape": s, "dims_m": dims[s], "position_m": list(CANONICAL_POS[s]),
             **({"material": material} if material is not None and s == "plate" else {})} for s in shapes]


def raw_mesh(tri_xyz, faces=None):
    """SceneMesh of bare triangles [T, 3, 3] (one sigma0 face, or one face per entry of `faces`)."""
    from radarsim.types import MeshFace, SceneMesh
    t = np.asarray(tri_xyz, float)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    m = np.linalg.norm(n, axis=1)
    f = np.zeros(len(t), np.int32) if faces is None else np.asarray(faces, np.int32)
    return SceneMesh(t.reshape(-1, 3), np.arange(3 * len(t), dtype=np.int32).reshape(-1, 3), n / m[:, None], m / 2, f,
                     tuple(MeshFace(f"f{i}", "t", "rough", -10.0) for i in range(int(f.max()) + 1)))


def mesh_of(targets):
    """SceneMesh of normalized-like target dicts (X band), without sampling scatterers."""
    from radarsim.config.mesh import load_mesh_sources
    from radarsim.config.validate import _normalize_targets
    from radarsim.mesh import build_scene_mesh
    from radarsim.scattering import material_record
    t = _normalize_targets(copy.deepcopy(list(targets)))
    return build_scene_mesh(t, load_mesh_sources(t)[0], lambda m, i: material_record(m, 9.65e9, i))[0]
