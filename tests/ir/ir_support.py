"""Shared IR test helpers (OBJ fixtures)."""
from __future__ import annotations

from pathlib import Path

CUBE_VERTS = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
              (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
# outward counter-clockwise quads (1-based)
CUBE_QUADS_SIDE = [(1, 2, 6, 5), (2, 3, 7, 6), (3, 4, 8, 7), (4, 1, 5, 8)]
CUBE_QUADS_CAPS = [(1, 4, 3, 2), (5, 6, 7, 8)]


def write_cube_obj(path: Path, half: float = 1.0, negative_caps: bool = True) -> Path:
    """2·half cube centred at the origin, z-up in OBJ terms; sides 'paint', caps 'metal'."""
    lines = ["# cube", "o cube", "mtllib none.mtl"]
    lines += [f"v {x * half} {y * half} {z * half}" for x, y, z in CUBE_VERTS]
    lines += ["vn 0 0 1", "vt 0 0", "usemtl paint", "s off"]
    lines += [f"f {a}/1/1 {b}/1/1 {c}/1/1 {d}/1/1" for a, b, c, d in CUBE_QUADS_SIDE]
    lines.append("usemtl metal")
    for quad in CUBE_QUADS_CAPS:
        idx = [i - 9 for i in quad] if negative_caps else list(quad)      # −8 … −1 refer to the 8 vertices
        lines.append("f " + " ".join(f"{i}//1" for i in idx))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def flat_sample_field(hs: int, ws: int, *, view_zenith_rad: float = 0.0, hit_kind: int = 2, sunlit: int = 1,
                      normal=(0.0, 0.0, 1.0), face_idx: int = -1, region_idx: int = -1):
    """Uniform synthetic SampleField (every sample sees the same surface)."""
    import numpy as np

    from irsim.types import SampleField

    full = lambda v, dt: np.full((hs, ws), v, dtype=dt)  # noqa: E731
    n = np.broadcast_to(np.asarray(normal, dtype=np.float64), (hs, ws, 3)).copy()
    return SampleField(hit_kind=full(hit_kind, np.int8), face_idx=full(face_idx, np.int32),
                       region_idx=full(region_idx, np.int16), point_m=np.zeros((hs, ws, 3)),
                       range_m=full(1000.0, np.float64), normal_eff=n,
                       cos_view=full(np.cos(view_zenith_rad), np.float64),
                       view_zenith_rad=full(view_zenith_rad, np.float64), sunlit=full(sunlit, np.uint8),
                       offaxis_cos=full(1.0, np.float64))


def write_atm_table(path, *, lam_um=(3.0, 4.0, 5.0), view_deg=(0.0, 30.0, 60.0), sun_deg=(0.0, 45.0, 85.0, 95.0),
                    sensor_alt_m=3000.0, seed=0):
    """Random but valid atmosphere .npz table."""
    import numpy as np

    rng = np.random.default_rng(seed)
    L, V, Z = len(lam_um), len(view_deg), len(sun_deg)
    np.savez(path, lambda_um=np.array(lam_um, float), view_zenith_deg=np.array(view_deg, float),
             sun_zenith_deg=np.array(sun_deg, float), tau_view=rng.uniform(0.5, 1.0, (V, L)),
             path_radiance=rng.uniform(0.0, 2.0, (Z, V, L)), tau_sun=rng.uniform(0.3, 1.0, (Z, L)),
             sky_irradiance=rng.uniform(0.0, 5.0, (Z, L)), sensor_alt_m=np.array(sensor_alt_m),
             ground_alt_m=np.array(0.0), source=np.array("synthetic test table"))
    return path


def write_box_obj(path, sx: float, sy: float, sz: float, z0: float = 0.0, material: str = "box"):
    """Axis-aligned z-up box centred on x = y = 0 from z0 to z0 + sz; outward CCW faces."""
    hx, hy = sx / 2.0, sy / 2.0
    v = [(-hx, -hy, z0), (hx, -hy, z0), (hx, hy, z0), (-hx, hy, z0),
         (-hx, -hy, z0 + sz), (hx, -hy, z0 + sz), (hx, hy, z0 + sz), (-hx, hy, z0 + sz)]
    quads = CUBE_QUADS_SIDE + CUBE_QUADS_CAPS
    lines = [f"v {x} {y} {z}" for x, y, z in v] + [f"usemtl {material}"]
    lines += ["f " + " ".join(str(i) for i in q) for q in quads]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_plate_obj(path, size: float, z: float, material: str = "plate"):
    """Horizontal square plate of side `size` at height z, normal +z."""
    h = size / 2.0
    lines = [f"v {-h} {-h} {z}", f"v {h} {-h} {z}", f"v {h} {h} {z}", f"v {-h} {h} {z}",
             f"usemtl {material}", "f 1 2 3 4"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def small_run_config(tmp_path, preset: str = "MW0", n_frames: int = 3, nx: int = 64, ny: int = 48, seed: int = 0,
                     temperature_k: float = 330.0, material: str = "paint_black_metal", **kw):
    """GEOM-IR0 run config with one 4 m box at the aim point and a reduced FPA (fast end-to-end runs)."""
    from irsim.scenarios import geom_ir0_config

    box = write_box_obj(tmp_path / "box.obj", 4, 4, 4)
    cfg = geom_ir0_config(preset, n_frames=n_frames, seed=seed,
                          objects=[{"id": "box", "mesh_path": str(box), "axes": "z_up",
                                    "parts": {"box": {"material": material, "temperature_k": temperature_k}}}], **kw)
    cfg["sensor"]["fpa"] = {"nx": nx, "ny": ny}
    return cfg


def write_weather_csv(path, start_utc: str, hours: float, step_min: float = 10.0, t_mean: float = 293.0,
                      t_amp: float = 6.0, wind: float = 2.0, dni_peak: float = 800.0, dlw: float | None = 320.0):
    """Synthetic diurnal weather: sinusoidal air temperature (max 15 h local ≈ 06 UTC at 127°E) and a
    clear-sky-like DNI/DHI from the solar elevation at 36°N 127°E."""
    import math
    from datetime import datetime, timedelta, timezone

    from irsim.geometry.solar import solar_position

    t0 = datetime.fromisoformat(start_utc.replace("Z", "+00:00"))
    lines = ["time_utc,t_air_k,wind_mps,dni_wm2,dhi_wm2" + (",dlw_wm2" if dlw is not None else "")]
    n = int(hours * 60 / step_min) + 1
    for i in range(n):
        t = t0 + timedelta(minutes=i * step_min)
        hour_local = (t.hour + t.minute / 60 + 8.47) % 24
        ta = t_mean + t_amp * math.cos(2 * math.pi * (hour_local - 15.0) / 24.0)
        sun = solar_position(t, math.radians(36.0), math.radians(127.0))
        el = max(0.0, 90.0 - math.degrees(sun.zenith_rad))
        s_el = math.sin(math.radians(el))
        dni = dni_peak * s_el ** 0.3 if el > 0 else 0.0
        dhi = 100.0 * s_el
        row = f"{t.isoformat().replace('+00:00', 'Z')},{ta:.4f},{wind},{dni:.4f},{dhi:.4f}"
        lines.append(row + (f",{dlw}" if dlw is not None else ""))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def p1_config(tmp_path, preset: str = "LW0", times=("2026-06-21T03:30:00Z",), n: int = 64, objects=None,
              background=None, weather_hours: float = 60.0, dlw: float | None = 320.0, thermal_over=None):
    """P1 GEOM-IR0 config (fixed geometry) with a synthetic weather table and a small ground grid."""
    from irsim.scenarios import geom_ir0_config

    cfg = geom_ir0_config(preset, objects=objects or [])
    cfg["scene"]["time_utc"] = times[0]
    cfg["scene"]["ground"]["background"] = background or {"material": "soil_dry"}
    cfg["sensor"]["fpa"] = {"nx": n, "ny": n}
    cfg["sensor"]["frame"] = {"times_utc": list(times), "geometry": "fixed"}
    start = "2026-06-19T00:00:00Z"
    w = write_weather_csv(tmp_path / "weather.csv", start, weather_hours + 24.0, dlw=dlw)
    th = {"weather_path": str(w), "dt_s": 300.0, "spinup_h": 24.0, "ground_cell_m": 1.0,
          "ground_extent_m": [-12.0, 12.0, -12.0, 12.0], "svf_directions": 64}
    th.update(thermal_over or {})
    cfg["thermal"] = th
    return cfg


def write_cube_usda(path, half: float = 1.0, meters_per_unit: float = 1.0, up_axis: str = "Z",
                    translate_m=(0.0, 0.0, 0.0), left_handed: bool = False, material_tags=None, mesh_tags=None,
                    simready=None, double_sided: bool = False, subsets: bool = True):
    """The OBJ test cube as a USD stage: /World (translate) / Cube, sides bound to Looks/paint and caps to
    Looks/metal through GeomSubsets. Arguments are z-up metres; the stage stores them in its own units/axes."""
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, Vt

    def to_stage(p):
        x, y, z = (c / meters_per_unit for c in p)
        return (x, z, -y) if up_axis == "Y" else (x, y, z)

    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageMetersPerUnit(stage, meters_per_unit)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y if up_axis == "Y" else UsdGeom.Tokens.z)
    world = UsdGeom.Xform.Define(stage, "/World")
    world.AddTranslateOp().Set(Gf.Vec3d(*to_stage(translate_m)))
    mesh = UsdGeom.Mesh.Define(stage, "/World/Cube")
    mesh.CreatePointsAttr(Vt.Vec3fArray([Gf.Vec3f(*to_stage((x * half, y * half, z * half))) for x, y, z in CUBE_VERTS]))
    quads = CUBE_QUADS_SIDE + CUBE_QUADS_CAPS
    if left_handed:
        quads = [tuple(reversed(q)) for q in quads]
        mesh.CreateOrientationAttr(UsdGeom.Tokens.leftHanded)
    mesh.CreateFaceVertexCountsAttr(Vt.IntArray([4] * 6))
    mesh.CreateFaceVertexIndicesAttr(Vt.IntArray([i - 1 for q in quads for i in q]))
    mesh.CreateDoubleSidedAttr(double_sided)
    mats = {}
    for name in ("paint", "metal"):
        m = UsdShade.Material.Define(stage, f"/World/Looks/{name}")
        for k, v in ((material_tags or {}).get(name) or {}).items():
            _usd_tag(m.GetPrim(), k, v)
        for k, v in ((simready or {}).get(name) or {}).items():
            m.GetPrim().CreateAttribute(f"omni:simready:nonvisual:{k}", Sdf.ValueTypeNames.Token).Set(v)
        mats[name] = m
    for k, v in (mesh_tags or {}).items():
        _usd_tag(mesh.GetPrim(), k, v)
    bind = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim())
    if subsets:
        for name, faces in (("paint", [0, 1, 2, 3]), ("metal", [4, 5])):
            sub = bind.CreateMaterialBindSubset(name, Vt.IntArray(faces), UsdGeom.Tokens.face)
            UsdShade.MaterialBindingAPI.Apply(sub.GetPrim()).Bind(mats[name])
    else:
        bind.Bind(mats["paint"])
    stage.GetRootLayer().Save()
    return path


def _usd_tag(prim, key, value):
    from pxr import Sdf

    if key == "irsim:material":
        prim.CreateAttribute(key, Sdf.ValueTypeNames.Token).Set(value)
    else:
        prim.CreateAttribute(key, Sdf.ValueTypeNames.Float).Set(float(value))


def write_cube_gltf(path, half: float = 1.0, translate_m=(0.0, 0.0, 0.0), child_scale=(1.0, 1.0, 1.0),
                    use_matrix: bool = False, material_extras=None, node_extras=None, double_sided: bool = False,
                    external_bin: bool = False, mode: int = 4):
    """The OBJ test cube as glTF (.gltf with a base64 or external buffer, or .glb): a root node with the
    translation and a child node with the mesh; primitive 0 = sides ('paint'), primitive 1 = caps ('metal').
    Arguments are z-up metres; the file is y-up as glTF requires."""
    import base64
    import json
    import struct

    import numpy as np

    def yup(p):
        x, y, z = p
        return (x, z, -y)

    blobs, views, accessors, prims = [], [], [], []
    for mat_i, quads in enumerate((CUBE_QUADS_SIDE, CUBE_QUADS_CAPS)):
        pos = np.array([yup((x * half, y * half, z * half)) for x, y, z in CUBE_VERTS], dtype=np.float32)
        tri = np.array([(q[0], q[k], q[k + 1]) for q in quads for k in (1, 2)], dtype=np.uint16) - 1
        for data, target in ((pos.tobytes(), 34962), (tri.tobytes(), 34963)):
            off = sum(len(b) for b in blobs)
            blobs.append(data + b"\0" * (-len(data) % 4))
            views.append({"buffer": 0, "byteOffset": off, "byteLength": len(data), "target": target})
        accessors.append({"bufferView": len(views) - 2, "componentType": 5126, "count": 8, "type": "VEC3",
                          "min": pos.min(axis=0).tolist(), "max": pos.max(axis=0).tolist()})
        accessors.append({"bufferView": len(views) - 1, "componentType": 5123, "count": int(tri.size), "type": "SCALAR"})
        prims.append({"attributes": {"POSITION": len(accessors) - 2}, "indices": len(accessors) - 1,
                      "material": mat_i, "mode": mode})
    binary = b"".join(blobs)
    mats = []
    for name in ("paint", "metal"):
        m = {"name": name, "doubleSided": double_sided}
        if material_extras and name in material_extras:
            m["extras"] = {"irsim": material_extras[name]}
        mats.append(m)
    child = {"name": "Cube", "mesh": 0, "scale": list(yup(child_scale))[:1] + [child_scale[2], child_scale[1]]}
    if node_extras:
        child["extras"] = {"irsim": node_extras}
    t = list(yup(translate_m))
    root = {"name": "World", "children": [1]}
    if use_matrix:
        root["matrix"] = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, t[0], t[1], t[2], 1]
    else:
        root["translation"] = t
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [root, child],
           "meshes": [{"name": "cube", "primitives": prims}], "materials": mats,
           "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(binary)}]}
    path = Path(path)
    if path.suffix == ".glb":
        js = json.dumps(doc).encode()
        js += b" " * (-len(js) % 4)
        body = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(binary), 0x004E4942) + binary
        path.write_bytes(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body)
    else:
        if external_bin:
            (path.parent / (path.stem + ".bin")).write_bytes(binary)
            doc["buffers"][0]["uri"] = path.stem + ".bin"
        else:
            doc["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(binary).decode()
        path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def write_textured_plate_obj(path, half: float = 20.0, z: float = 0.5, with_uv: bool = True):
    """Horizontal square plate, two triangles, u = (y + half)/(2·half), v = (x + half)/(2·half)."""
    corners = [(-half, -half), (half, -half), (half, half), (-half, half)]
    lines = [f"v {x} {y} {z}" for x, y in corners]
    if with_uv:
        lines += [f"vt {(y + half) / (2 * half)} {(x + half) / (2 * half)}" for x, y in corners]
        lines += ["usemtl plate", "f 1/1 2/2 3/3", "f 1/1 3/3 4/4"]
    else:
        lines += ["usemtl plate", "f 1 2 3", "f 1 3 4"]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return Path(path)


def write_index_png(path, rows):
    """8-bit grayscale PNG whose pixel values are the given integers (row 0 = top)."""
    import numpy as np
    from PIL import Image
    Image.fromarray(np.asarray(rows, dtype=np.uint8), mode="L").save(path)
    return Path(path)
