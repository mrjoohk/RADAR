"""IF-12 USD side. UF-12-01 read_usd_mesh, UF-12-07 export_usd_results."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from radarsim.trace import traced

from ..errors import ConfigError, SceneError
from ..scene.mesh import ImportedMesh, RawMesh

TAG_KEYS = {"irsim:material": "material", "irsim:temperatureK": "temperature_k", "irsim:thicknessM": "thickness_m"}
SIMREADY = "omni:simready:nonvisual:"


def _pxr(key: str):
    try:
        from pxr import Usd, UsdGeom, UsdShade
    except ImportError as exc:
        raise ConfigError(key, "unsupported_format", "usd-core not installed (pip install usd-core)") from exc
    return Usd, UsdGeom, UsdShade


def _tags(prim, where: str) -> dict:
    out = {}
    for name, field_name in TAG_KEYS.items():
        attr = prim.GetAttribute(name)
        if not attr or not attr.HasAuthoredValue():
            continue
        v = attr.Get()
        if field_name == "material":
            if not isinstance(v, str) or not v:
                raise ConfigError(f"{where}.{name}", "type_mismatch", repr(v), v)
            out[field_name] = str(v)
        else:
            try:
                f = float(v)
            except (TypeError, ValueError) as exc:
                raise ConfigError(f"{where}.{name}", "type_mismatch", repr(v), v) from exc
            if not math.isfinite(f):
                raise ConfigError(f"{where}.{name}", "non_finite", repr(v), v)
            out[field_name] = f
    return out


def _simready(prim):
    base = prim.GetAttribute(SIMREADY + "base")
    if not base or not base.HasAuthoredValue():
        return None
    coat = prim.GetAttribute(SIMREADY + "coating")
    c = coat.Get() if coat and coat.HasAuthoredValue() else None
    return str(base.Get()), (None if c in (None, "", "none") else str(c))


@traced("irsim.interop.read_usd_mesh")
def read_usd_mesh(mesh_path: str | Path, key: str = "mesh_path") -> ImportedMesh:
    """Read every visible UsdGeom.Mesh as metre, z-up triangles with bound-material part keys (UF-12-01)."""
    Usd, UsdGeom, UsdShade = _pxr(key)
    path = Path(mesh_path)
    if not path.is_file():
        raise SceneError("mesh_unreadable", f"{path}: no such file")
    try:
        stage = Usd.Stage.Open(str(path))
    except Exception as exc:                                        # pxr raises Tf.ErrorException
        raise SceneError("mesh_unreadable", f"{path}: {exc}") from exc
    if stage is None:
        raise SceneError("mesh_unreadable", f"{path}: cannot open")
    mpu = float(UsdGeom.GetStageMetersPerUnit(stage))
    y_up = UsdGeom.GetStageUpAxis(stage) == UsdGeom.Tokens.y
    cache = UsdGeom.XformCache(Usd.TimeCode.Default())
    verts, faces, src, names, nodes, uvs = [], [], [], [], [], []
    mat_tags, node_tags, aliases, double = {}, {}, {}, {}
    v_off = poly_off = 0
    for prim in Usd.PrimRange(stage.GetPseudoRoot(), Usd.TraverseInstanceProxies()):
        if not prim.IsA(UsdGeom.Mesh):
            continue
        img = UsdGeom.Imageable(prim)
        if img.ComputeVisibility() == UsdGeom.Tokens.invisible:
            continue
        mesh = UsdGeom.Mesh(prim)
        pp = str(prim.GetPath())
        pts = mesh.GetPointsAttr().Get()
        counts = mesh.GetFaceVertexCountsAttr().Get()
        idx = mesh.GetFaceVertexIndicesAttr().Get()
        if pts is None or counts is None or idx is None or len(counts) == 0:
            continue
        p = np.asarray(pts, dtype=np.float64).reshape(-1, 3)
        counts = np.asarray(counts, dtype=np.int64)
        idx = np.asarray(idx, dtype=np.int64)
        if np.any(counts < 3):
            raise SceneError("mesh_bad_face", f"{pp}: face with fewer than 3 vertices")
        if counts.sum() != idx.size:
            raise SceneError("mesh_bad_face", f"{pp}: faceVertexCounts do not match faceVertexIndices")
        if idx.size and (idx.min() < 0 or idx.max() >= p.shape[0]):
            raise SceneError("mesh_index_out_of_range", f"{pp}: index outside {p.shape[0]} points")
        m = np.array(cache.GetLocalToWorldTransform(prim), dtype=np.float64)   # row-vector convention
        w = np.c_[p, np.ones(len(p))] @ m
        w = w[:, :3] * mpu
        if y_up:
            w = np.stack([w[:, 0], -w[:, 2], w[:, 1]], axis=1)
        if not np.all(np.isfinite(w)):
            raise SceneError("mesh_non_finite", f"{pp}: non-finite point")
        flip = (mesh.GetOrientationAttr().Get() == UsdGeom.Tokens.leftHanded) != (np.linalg.det(m[:3, :3]) < 0)
        # part key per face: GeomSubset bindings first, then the mesh binding, else the mesh path
        bind = UsdShade.MaterialBindingAPI(prim)
        whole = bind.ComputeBoundMaterial()[0]
        key_of = np.full(counts.size, str(whole.GetPath()) if whole else pp, dtype=object)
        for sub in UsdShade.MaterialBindingAPI(prim).GetMaterialBindSubsets():
            mat = UsdShade.MaterialBindingAPI(sub.GetPrim()).ComputeBoundMaterial()[0]
            if mat:
                key_of[np.asarray(sub.GetIndicesAttr().Get(), dtype=np.int64)] = str(mat.GetPath())
        for k in set(key_of.tolist()):
            mp = stage.GetPrimAtPath(k)
            if mp and mp.IsA(UsdShade.Material):
                t = _tags(mp, k)
                if t:
                    mat_tags[k] = t
                s = _simready(mp)
                if s:
                    aliases[k] = s
        t = _tags(prim, pp)
        if t:
            node_tags[pp] = t
        double[pp] = bool(mesh.GetDoubleSidedAttr().Get())
        st, st_mode = None, None
        pv = UsdGeom.PrimvarsAPI(prim).GetPrimvar("st")
        if pv and pv.HasValue():
            st_mode = pv.GetInterpolation()
            st = np.asarray(pv.ComputeFlattened(), dtype=np.float64).reshape(-1, 2)
            if (st_mode == UsdGeom.Tokens.vertex and st.shape[0] != p.shape[0]) or \
                    (st_mode == UsdGeom.Tokens.faceVarying and st.shape[0] != idx.size) or \
                    st_mode not in (UsdGeom.Tokens.vertex, UsdGeom.Tokens.faceVarying):
                st = None
        start = np.concatenate([[0], np.cumsum(counts)[:-1]])
        for fi, (s0, n) in enumerate(zip(start.tolist(), counts.tolist())):
            loop = idx[s0:s0 + n] + v_off
            corner = np.arange(s0, s0 + n)
            if flip:
                loop, corner = loop[::-1], corner[::-1]
            for j in range(1, n - 1):
                faces.append((loop[0], loop[j], loop[j + 1]))
                if st is None:
                    uvs.append(None)
                else:
                    c = corner[[0, j, j + 1]]
                    uvs.append(st[idx[c]] if st_mode == UsdGeom.Tokens.vertex else st[c])
                src.append(poly_off + fi)
                names.append(key_of[fi])
                nodes.append(pp)
        verts.append(w)
        v_off += w.shape[0]
        poly_off += counts.size
    if not faces:
        raise SceneError("mesh_empty", f"{path}: no mesh faces")
    uv = None
    if any(u is not None for u in uvs):
        uv = np.array([u if u is not None else np.full((3, 2), np.nan) for u in uvs], dtype=np.float64)
    raw = RawMesh(np.concatenate(verts), np.asarray(faces, dtype=np.int32), np.asarray(src, dtype=np.int32),
                  tuple(names), poly_off, uv)
    return ImportedMesh(raw, tuple(nodes), mat_tags, node_tags, aliases, double, native_metric=True)
