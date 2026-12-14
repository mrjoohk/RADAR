"""Same tank as OBJ, USD and glTF through the whole P1 chain; then results back to USD and glTF.

Usage: python format_equivalence.py <work_dir> <out.json>
The USD carries material ids as irsim:material tags on its Material prims; the glTF has no tags and uses a
mapping file. USD keeps the OBJ face order and should match bit for bit up to float32 rounding. The glTF
is written per part, so its faces come in another order; the thermal model's random sun samples are drawn
per facet in order, so the glTF run differs by sampling noise. That noise is measured by rerunning the OBJ
with another thermal.sample_seed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "evidence_pack/ir/p1_chain/diurnal_demo")]
from make_demo import TIMES, VEHICLES, config, tank  # noqa: E402

PART_MAT = {"body": "armor_olive", "track": "track", "deck": "armor_olive", "exhaust": "track"}


def obj_to_usd(obj_path, usd_path):
    from pxr import Sdf, Usd, UsdGeom, UsdShade, Vt

    from irsim.scene.mesh import parse_obj
    raw = parse_obj(obj_path)
    stage = Usd.Stage.CreateNew(str(usd_path))
    UsdGeom.SetStageMetersPerUnit(stage, 0.01)                   # centimetres, y-up: exercise the conversion
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.Xform.Define(stage, "/Tank")
    mesh = UsdGeom.Mesh.Define(stage, "/Tank/Hull")
    v = raw.vertices * 100.0
    mesh.CreatePointsAttr(Vt.Vec3fArray([(x, z, -y) for x, y, z in v.tolist()]))
    mesh.CreateFaceVertexCountsAttr(Vt.IntArray([3] * raw.faces.shape[0]))
    mesh.CreateFaceVertexIndicesAttr(Vt.IntArray(raw.faces.ravel().tolist()))
    bind = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim())
    names = np.asarray(raw.usemtl, dtype=object)
    for part, mat in PART_MAT.items():
        m = UsdShade.Material.Define(stage, f"/Tank/Looks/{part}")
        m.GetPrim().CreateAttribute("irsim:material", Sdf.ValueTypeNames.Token).Set(mat)
        sub = bind.CreateMaterialBindSubset(part, Vt.IntArray(np.nonzero(names == part)[0].tolist()))
        UsdShade.MaterialBindingAPI.Apply(sub.GetPrim()).Bind(m)
    stage.GetRootLayer().Save()


def obj_to_glb(obj_path, glb_path):
    from irsim.interop.gltf_io import write_glb_triangles
    from irsim.scene.mesh import ImportedMesh, parse_obj
    raw = parse_obj(obj_path)
    write_glb_triangles(glb_path, ImportedMesh(raw, ("",) * raw.faces.shape[0]), np.ones((raw.faces.shape[0], 3)), {})


def run(work, name, mesh_path, sample_seed=0, **extra):
    from irsim.runner.run import run_ir_scenario
    cfg = config("LW0", work)
    cfg["sensor"]["frame"]["times_utc"] = [TIMES[0], TIMES[4]]          # 00 h and 12 h
    cfg["sensor"]["fpa"] = {"nx": 224, "ny": 160}
    cfg["thermal"].update(spinup_h=24.0, max_facet_m=1.0, ground_cell_m=1.0, dt_s=120.0, sample_seed=sample_seed)
    cfg["scene"]["objects"] = [{**o, "mesh_path": str(mesh_path), **extra} for o in cfg["scene"]["objects"]
                               if o["id"] == "painted"]
    if extra.get("_obj"):
        cfg["scene"]["objects"][0].pop("_obj")
    else:
        for o in cfg["scene"]["objects"]:
            o.pop("axes", None)
            o.pop("parts", None)
    cfg["output"] = {"face_temperature": True}
    out = work / name
    run_ir_scenario(cfg, out)
    return out


def main():
    work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    work.mkdir(parents=True, exist_ok=True)
    tank(work / "tank.obj")
    obj_to_usd(work / "tank.obj", work / "tank.usda")
    obj_to_glb(work / "tank.obj", work / "tank.glb")
    (work / "tank.irmap.yaml").write_text(yaml.safe_dump({"irmap_version": 1, "parts": [
        {"match": {"material": p}, "material": m} for p, m in PART_MAT.items()]}), encoding="utf-8")
    runs = {"obj": run(work, "obj", work / "tank.obj", _obj=True),
            "usd": run(work, "usd", work / "tank.usda"),
            "gltf": run(work, "gltf", work / "tank.glb", mapping_path=str(work / "tank.irmap.yaml")),
            "obj_seed1": run(work, "obj_seed1", work / "tank.obj", sample_seed=1, _obj=True)}
    face = {k: np.load(v / "face_temperature_k.npy").astype(np.float64) for k, v in runs.items()}
    bt = {k: np.load(v / "brightness_temp_k.npy").astype(np.float64) for k, v in runs.items()}
    from scipy.spatial import cKDTree

    from irsim.interop.gltf_io import read_gltf_mesh
    from irsim.scene.mesh import parse_obj
    o, g = parse_obj(work / "tank.obj"), read_gltf_mesh(work / "tank.glb")
    dist, order = cKDTree(g.raw.vertices[g.raw.faces].mean(axis=1)).query(o.vertices[o.faces].mean(axis=1))
    face["gltf"] = face["gltf"][:, order]                                   # glTF faces in OBJ order
    from irsim.interop.export import export_gltf_results, export_usd_results
    export_usd_results(runs["usd"], work / "result.usda")
    export_gltf_results(runs["gltf"], work / "result_12h.glb", frame=1)
    keys = ("usd", "gltf", "obj_seed1")
    doc = {"faces": int(face["obj"].shape[1]), "times_utc": [TIMES[0], TIMES[4]],
           "gltf_face_match_max_m": float(dist.max()),
           "face_temperature_max_abs_diff_k": {k: float(np.nanmax(np.abs(face[k] - face["obj"]))) for k in keys},
           "brightness_max_abs_diff_k": {k: float(np.max(np.abs(bt[k] - bt["obj"]))) for k in keys},
           "brightness_p99_abs_diff_k": {k: float(np.percentile(np.abs(bt[k] - bt["obj"]), 99)) for k in keys},
           "face_temperature_range_k": [float(np.nanmin(face["obj"])), float(np.nanmax(face["obj"]))],
           "origins": {k: json.loads((runs[k] / "metadata.json").read_text(encoding="utf-8"))["scene_models"][0]
                       .get("parts") for k in ("usd", "gltf")}}
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in doc.items() if k != "origins"}, indent=1))


if __name__ == "__main__":
    main()
