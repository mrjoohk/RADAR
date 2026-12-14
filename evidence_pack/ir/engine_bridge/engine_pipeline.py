"""Unity/Unreal asset → irsim → back to the engine, through Blender (UF-12-14, UF-12-15).

Usage: python engine_pipeline.py <work_dir> <out.json>   (Blender from IRSIM_BLENDER, PATH or Program Files)

1. The diurnal demo tank (OBJ) is written as two engine source assets with Blender: an Unreal FBX
   (centimetres, Z-up) and a Unity FBX (metres, Y-up), each with SM_Model_LOD0 / SM_Model_LOD1, an
   UCX_ collision hull and M_<part> materials.
2. irsim-map convert turns each FBX into an irsim GLB (LOD1 and UCX_ dropped); the geometry is compared
   with the OBJ: part areas, and each OBJ triangle's centroid lies on a GLB triangle of the same part and
   facing (Blender splits polygons into triangles differently from irsim, so triangles are not 1:1).
3. irsim-map init writes the mapping draft for the Unreal GLB; the M_<part> rules are filled in; check passes.
4. The P1 chain runs on the OBJ and on the Unreal GLB (LW0, 00 h and 12 h); area-weighted part mean
   temperatures and the image are compared. Triangulation and face order differ, so thermal facets and the
   sun sampling differ as in reports/ir/interop/usd_gltf_interop.md; the OBJ with another sample seed shows
   the size of that noise.
5. irsim-map export writes the 12 h result as Unity FBX, Unreal FBX and GLB; each is read back in Blender
   and its irsim_T UV map is compared with the run's face temperatures.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "evidence_pack/ir/interop"),
                str(REPO / "evidence_pack/ir/p1_chain/diurnal_demo")]
from format_equivalence import PART_MAT, run  # noqa: E402
from make_demo import TIMES, tank  # noqa: E402

from irsim.interop.bridge import find_blender, inspect_engine_file  # noqa: E402
from irsim.interop.cli import check_mapping, init_mapping, main as irsim_map  # noqa: E402

MAKE_ASSET = REPO / "tests/ir/blender/make_engine_asset.py"


def normals(m):
    v = m.raw.vertices[m.raw.faces]
    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    return n / np.linalg.norm(n, axis=1, keepdims=True)


def on_surface(a, b):
    """For each face of a, the face of b whose triangle contains a's centroid and faces the same way.

    The tank has coincident faces of opposite facing (deck bottom on hull top), so facing breaks the tie.
    """
    pa = a.raw.vertices[a.raw.faces].mean(axis=1)
    na = normals(a)
    tb = b.raw.vertices[b.raw.faces]
    e1, e2 = tb[:, 1] - tb[:, 0], tb[:, 2] - tb[:, 0]
    n = np.cross(e1, e2)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    d = pa[:, None, :] - tb[None, :, 0]                                   # [Na, Nb, 3]
    dist = np.abs(np.einsum("ijk,jk->ij", d, n))
    d00, d01, d11 = (e1 * e1).sum(1), (e1 * e2).sum(1), (e2 * e2).sum(1)
    d20, d21 = np.einsum("ijk,jk->ij", d, e1), np.einsum("ijk,jk->ij", d, e2)
    den = d00 * d11 - d01 * d01
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    inside = (v >= -1e-6) & (w >= -1e-6) & (v + w <= 1 + 1e-6)
    cost = np.where(inside, dist + (1.0 - na @ n.T), np.inf)
    idx = cost.argmin(axis=1)
    return idx, float(dist[np.arange(len(idx)), idx].max())


def areas(m):
    v = m.raw.vertices[m.raw.faces]
    return 0.5 * np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1)


def part_means(face_t, m, prefix=""):
    """Area-weighted mean face temperature per part and frame."""
    keys = np.asarray(m.raw.usemtl, dtype=object)
    a = areas(m)
    out = {}
    for p in dict.fromkeys(keys.tolist()):
        sel = (keys == p)[None, :] & np.isfinite(face_t)
        w = np.where(sel, a[None, :], 0.0)
        out[p[len(prefix):]] = (np.nansum(np.where(sel, face_t, 0.0) * w, axis=1) / w.sum(axis=1)).tolist()
    return out


def main():
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    work.mkdir(parents=True, exist_ok=True)
    blender = find_blender()
    tank(work / "tank.obj")
    from irsim.scene.mesh import load_model
    obj = load_model(work / "tank.obj")
    doc = {"blender": None, "assets": {}}
    for engine in ("unreal", "unity"):
        fbx = work / f"tank_{engine}.fbx"
        subprocess.run([str(blender), "-b", "--factory-startup", "--python-exit-code", "3", "-P", str(MAKE_ASSET),
                        "--", str(work / "tank.obj"), str(fbx), engine], check=True, capture_output=True)
        assert irsim_map(["convert", str(fbx), "-o", str(work / f"tank_{engine}.glb")]) == 0
        rep = json.loads((work / f"tank_{engine}.glb.bridge.json").read_text(encoding="utf-8"))
        doc["blender"] = rep["blender"]
        g = load_model(work / f"tank_{engine}.glb")
        idx, dmax = on_surface(obj, g)
        keys = np.asarray(g.raw.usemtl, dtype=object)[idx]
        doc["assets"][engine] = {
            "dropped": rep["dropped"], "materials": rep["materials"], "triangles": rep["triangles"],
            "obj_triangles": int(obj.raw.faces.shape[0]), "obj_centroid_off_surface_max_m": dmax,
            "normal_min_dot": float(np.min(np.sum(normals(obj) * normals(g)[idx], axis=1))),
            "parts_match": bool(np.all(keys == np.array(["M_" + k for k in obj.raw.usemtl], dtype=object))),
            "part_area_m2": {k: round(float(areas(g)[np.asarray(g.raw.usemtl, dtype=object) == k].sum()), 4)
                             for k in rep["materials"]},
            "obj_part_area_m2": {k: round(float(areas(obj)[np.asarray(obj.raw.usemtl, dtype=object) == k].sum()), 4)
                                 for k in dict.fromkeys(obj.raw.usemtl)}}
    glb = work / "tank_unreal.glb"
    irmap = init_mapping(glb, force=True)
    text = irmap.read_text(encoding="utf-8")
    for part, mat in PART_MAT.items():
        text = text.replace(f'- match: {{material: "M_{part}"}}\n    material: "UNMAPPED"',
                            f'- match: {{material: "M_{part}"}}\n    material: "{mat}"')
    irmap.write_text(text, encoding="utf-8")
    rows, ok = check_mapping(glb, irmap, ("data/materials",))
    doc["mapping_check"] = {"ok": ok, "rows": [{k: r[k] for k in ("part", "origin", "material", "status")}
                                               for r in rows]}
    runs = {"obj": run(work, "obj", work / "tank.obj", _obj=True),
            "unreal_glb": run(work, "unreal_glb", glb, mapping_path=str(irmap)),
            "obj_seed1": run(work, "obj_seed1", work / "tank.obj", sample_seed=1, _obj=True)}
    face = {k: np.load(v / "face_temperature_k.npy").astype(np.float64) for k, v in runs.items()}
    bt = {k: np.load(v / "brightness_temp_k.npy").astype(np.float64) for k, v in runs.items()}
    means = {"obj": part_means(face["obj"], obj), "obj_seed1": part_means(face["obj_seed1"], obj),
             "unreal_glb": part_means(face["unreal_glb"], load_model(glb), "M_")}
    doc["run"] = {"times_utc": [TIMES[0], TIMES[4]], "part_mean_temperature_k": means,
                  "part_mean_max_abs_diff_k": {k: max(abs(x - y) for p in means["obj"]
                                                      for x, y in zip(means[k][p], means["obj"][p]))
                                               for k in ("unreal_glb", "obj_seed1")},
                  "brightness_p99_abs_diff_k": {k: float(np.percentile(np.abs(bt[k] - bt["obj"]), 99))
                                                for k in ("unreal_glb", "obj_seed1")}}
    doc["export"] = {}
    run_dir = runs["unreal_glb"]
    t12 = np.load(run_dir / "face_temperature_k.npy")[1].astype(np.float64)
    g = load_model(glb)
    gc = g.raw.vertices[g.raw.faces].mean(axis=1)
    from scipy.spatial import cKDTree
    tree = cKDTree(gc)
    for engine, name in (("unity", "tank_12h_unity.fbx"), ("unreal", "tank_12h_unreal.fbx"),
                         ("unreal", "tank_12h.glb")):
        assert irsim_map(["export", str(run_dir), "-o", str(work / name), "--engine", engine, "--frame", "1"]) == 0
        back = inspect_engine_file(work / name, faces=True)
        tri = np.asarray([f["corners"] for f in back["faces"]], dtype=np.float64)
        dist, j = tree.query(tri.mean(axis=1))
        u = np.asarray([[c[0] for c in f["uv"]] for f in back["faces"]], dtype=np.float64)
        v = np.asarray([[c[1] for c in f["uv"]] for f in back["faces"]], dtype=np.float64)
        ref = t12[j]
        has = np.isfinite(ref)
        doc["export"][name] = {
            "engine": engine, "triangles": int(tri.shape[0]), "face_centroid_max_m": float(dist.max()),
            "bbox_m_zup": [back["bbox_min_m_zup"], back["bbox_max_m_zup"]], "uv_maps": back["uv_maps"],
            "irsim_T_max_abs_diff_k": float(np.max(np.abs(u[has] - ref[has, None]))),
            "faces_without_value": int((~has).sum()), "v_flag_consistent": bool(np.all((v[:, 0] == 1.0) == has)),
            "sidecar": json.loads((work / name).with_suffix(".irsim.json").read_text(encoding="utf-8"))}
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in doc.items() if k != "export"}, indent=1, ensure_ascii=False)[:3000])
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "sidecar"} for k, v in doc["export"].items()},
                     indent=1))


if __name__ == "__main__":
    main()
