"""Mapping tools for 3D models (UF-12-10 init / check, UF-12-11 preview).

    python -m irsim.interop.cli init MODEL [-o OUT] [--force]
    python -m irsim.interop.cli check MODEL [--mapping MAP]
    python -m irsim.interop.cli preview MODEL [--mapping MAP] --quantity {sw,mw,lw,alpha} -o OUT.glb
    python -m irsim.interop.cli convert MODEL.fbx [-o OUT.glb] [--keep-lods] [--keep-collision] [--scale S]
    python -m irsim.interop.cli export RUN_DIR -o OUT.fbx --engine {unity,unreal} [--frame K] [--object ID]
    python -m irsim.interop.cli catalog [-o irsim_materials.json]      (material list for the Blender add-on)
    python -m irsim.interop.cli layout LAYOUT.yaml [--base CONFIG] [-o OUT.yaml] [--fit-ground]   (UF-12-19)

convert and export run Blender in the background (UF-12-14, UF-12-15); see bridge.py for how it is found.

--materials-db (repeatable) defaults to data/materials.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from ..errors import ConfigError, IrRunLog, IrSimError
from ..scene.materials import load_material_records
from ..scene.mesh import load_model
from .digest import model_digest
from .mapping import hint_for, load_mapping_file, load_material_aliases, load_name_hints, resolve_parts

PLACEHOLDER = "UNMAPPED"
QUANTITIES = ("sw", "mw", "lw", "alpha")
DEFAULT_DB = ("data/materials",)


def _areas(imported) -> np.ndarray:
    v = imported.raw.vertices[imported.raw.faces]
    return 0.5 * np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1)


def _suggest(imported, part: str, aliases: list, hints: list = ()) -> tuple[str, str]:
    """(material id or UNMAPPED, where it came from: tag | alias | name hint | '')."""
    tag = imported.material_tags.get(part, {})
    if tag.get("material"):
        return tag["material"], "tag"
    if part in imported.aliases:
        base, coat = imported.aliases[part]
        for a in aliases:
            if a["simready_base"] == base and a.get("simready_coating") in (coat, None):
                return a["material"], "alias"
    hit = hint_for(part, hints)
    if hit:
        return hit, "name hint"
    return PLACEHOLDER, ""


def init_mapping(mesh_path, out_path=None, materials_db=DEFAULT_DB, force: bool = False,
                 use_hints: bool = True) -> Path:
    """Write a mapping-file draft: one rule per part key, with the tag, alias or name-hint material when one
    is known (UF-12-10). A name-hint material is marked '# name hint: check'."""
    mesh_path = Path(mesh_path)
    out = Path(out_path) if out_path else mesh_path.with_name(mesh_path.stem + ".irmap.yaml")
    if out.exists() and not force:
        raise ConfigError("out_path", "output_exists", f"{out} exists (use --force)", str(out))
    imported = load_model(mesh_path)
    aliases = load_material_aliases(materials_db)
    hints = load_name_hints(materials_db) if use_hints else []
    area = _areas(imported)
    keys = np.asarray(imported.raw.usemtl, dtype=object)
    lines = ["# irsim mapping file draft. Replace UNMAPPED with material ids from the material DB.",
             "# Materials marked 'name hint' were guessed from the part name; check each one.",
             "# areas are in model units squared (metres for USD and glTF).",
             "irmap_version: 1", "model:", f"  path: {json.dumps(mesh_path.name)}",
             f"  sha256: {json.dumps(model_digest(mesh_path))}", "unmapped: error", "parts:"]
    for part in dict.fromkeys(imported.raw.usemtl):
        sel = keys == part
        lines.append(f"  # {int(sel.sum())} faces, {area[sel].sum():.1f} m2")
        lines.append(f"  - match: {{material: {json.dumps(part)}}}")
        mat, origin = _suggest(imported, part, aliases, hints)
        note = "  # name hint: check" if origin == "name hint" else ""
        lines.append(f"    material: {json.dumps(mat)}{note}")
    nodes = sorted(set(imported.node_path) - {""})
    if nodes:
        lines.append("# node paths (use match: {node: …} to give one node its own material or thickness):")
        lines += [f"#   {n}" for n in nodes]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def _resolve(mesh_path, mapping_path, materials_db, log):
    imported = load_model(mesh_path)
    irmap = load_mapping_file(mapping_path, model_digest(mesh_path), log) if mapping_path else None
    area = _areas(imported)
    keys, parts, report = resolve_parts(imported, irmap, None, load_material_aliases(materials_db), area, log,
                                        where=str(Path(mesh_path).name))
    return imported, keys, parts, report, area


def check_mapping(mesh_path, mapping_path=None, materials_db=DEFAULT_DB):
    """Rows {part, origin, material, area_pct, status} and whether nothing blocks a run (UF-12-10).

    status: ok | unmapped (placeholder left) | unknown_material | no_thermal (fine unless the part is solved).
    """
    log = IrRunLog()
    _, _, parts, report, area = _resolve(mesh_path, mapping_path, materials_db, log)
    records = load_material_records(materials_db)
    rows = []
    for r in report:
        name = r["material"]
        if name == PLACEHOLDER:
            status = "unmapped"
        elif name not in records:
            status = "unknown_material"
        elif records[name].get("thermal") is None and "temperature_k" not in parts[r["part"]]:
            status = "no_thermal"
        else:
            status = "ok"
        rows.append({**r, "area_pct": 100.0 * r["area_m2"] / float(area.sum()), "status": status})
    ok = all(r["status"] in ("ok", "no_thermal") for r in rows)
    return rows, ok


def _band_value(rec: dict, quantity: str) -> float | None:
    if quantity == "alpha":
        th = rec.get("thermal")
        return None if th is None else float(th["solar_absorptivity"])
    from ..config.presets import SENSSET
    from ..config.validate import build_spectral_grid
    from ..scene.materials import build_emissivity_model
    lo, hi = SENSSET[quantity.upper() + "0"]["sensor.spectral.band_um"]
    grid, band = build_spectral_grid({"band_um": (lo * 1e-6, hi * 1e-6), "n_lambda": 21}, {"kind": "photon", "qe": 1.0})
    eps = build_emissivity_model(rec["id"], rec["infrared"], band, grid).emissivity(np.ones(1))[0]
    return float(eps.mean())


def preview_materials(mesh_path, mapping_path, quantity: str, out_path, materials_db=DEFAULT_DB) -> Path:
    """GLB coloured by each part's band emissivity or solar absorptivity (UF-12-11)."""
    if quantity not in QUANTITIES:
        raise ConfigError("quantity", "invalid_choice", f"{quantity!r} not in {QUANTITIES}", quantity)
    log = IrRunLog()
    imported, keys, parts, _, _ = _resolve(mesh_path, mapping_path, materials_db, log)
    records = load_material_records(materials_db)
    values = {}
    for k, cond in parts.items():
        name = cond["material"]
        if name not in records:
            raise ConfigError(f"parts.{k}.material", "unknown_material", f"{name!r} is not in the material DB", name)
        values[k] = {"material": name, "value": _band_value(records[name], quantity)}
    rgb = np.empty((keys.size, 3))
    for k, v in values.items():
        rgb[keys == k] = (1.0, 0.0, 1.0) if v["value"] is None else (v["value"],) * 3
    from .gltf_io import write_glb_triangles
    import dataclasses
    shown = dataclasses.replace(imported, raw=dataclasses.replace(imported.raw, usemtl=tuple(keys)))
    return write_glb_triangles(out_path, shown, rgb, {"quantity": quantity, "parts": values,
                                                      "model": str(Path(mesh_path).name)})


CATALOG_VERSION = 1


def export_material_catalog(out_path, materials_db=DEFAULT_DB) -> Path:
    """JSON list of the material DB for tagging tools: id, status, model, source, band emissivity, solar
    absorptivity, thermal yes/no (UF-12-16). Band values are the normal-incidence band means used by preview."""
    from radarsim.products.metadata import sha256_file
    from .mapping import BACK_TYPES
    records = load_material_records(materials_db)
    mats = []
    for mid in sorted(records):
        rec = records[mid]
        ir = rec.get("infrared") or {}
        mats.append({"id": mid, "status": rec.get("status", ""), "model": ir.get("model", ""),
                     "source": str(ir.get("source", "")),
                     "epsilon": {q: round(_band_value(rec, q), 4) for q in ("sw", "mw", "lw")},
                     "alpha": _band_value(rec, "alpha"), "thermal": rec.get("thermal") is not None})
    files = sorted({str(Path(r["path"])) for r in records.values()})
    doc = {"irsim_catalog": CATALOG_VERSION, "materials_db": [str(Path(p)) for p in materials_db],
           "db_sha256": {f: sha256_file(f) for f in files}, "back_types": list(BACK_TYPES),
           "flat_keys": ["irsim_material", "irsim_temperature_k", "irsim_thickness_m", "irsim_back"],
           "name_hints": load_name_hints(materials_db), "materials": mats}
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    return out


def _bridge_cmd(a) -> int:
    from .bridge import export_engine_results, import_engine_model
    try:
        if a.cmd == "convert":
            rep = import_engine_model(a.model, a.out, keep_lods=a.keep_lods, keep_collision=a.keep_collision,
                                      scale=a.scale, obj_up=a.obj_up, blender=a.blender)
            print(rep["output"])
            print(f"  {rep['triangles']} triangles, {len(rep['materials'])} materials, "
                  f"extent {' x '.join(f'{e:.2f}' for e in rep['extent_m'])} m")
            for d in rep["dropped"]:
                print(f"  dropped {d['object']} ({d['reason']})")
            if rep.get("double_sided"):
                print(f"  two-sided: {', '.join(rep['double_sided'])}")
            for w in rep["warnings"]:
                print(f"  warning: {w}")
        else:
            rep = export_engine_results(a.run_dir, a.out, a.engine, a.frame, a.object, a.blender)
            print(rep["output"])
            print(f"  {rep['sidecar']}")
    except IrSimError as exc:
        print(f"error: {exc}")
        return 1
    return 0


def _layout_cmd(a) -> int:
    from .layout import place_assets, write_config
    try:
        cfg, rep = place_assets(a.layout, a.base, a.fit_ground)
    except IrSimError as exc:
        print(f"error: {exc}")
        return 1
    width = max([len(p["id"]) for p in rep["placed"]] + [2])
    print(f"{'id':<{width}}  {'asset':<24} {'x m':>8} {'y m':>8} {'yaw':>7}")
    for p in rep["placed"]:
        print(f"{p['id']:<{width}}  {p['asset']:<24} {p['at_m'][0]:8.2f} {p['at_m'][1]:8.2f} {p['yaw_deg']:7.1f}")
    for w in rep["warnings"]:
        print(f"warning: {w}")
    if a.out:
        print(write_config(cfg, a.out))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="irsim-map", description="irsim 3D model mapping tools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("init", "check", "preview"):
        p = sub.add_parser(name)
        p.add_argument("model")
        p.add_argument("--materials-db", action="append")
        if name != "init":
            p.add_argument("--mapping")
        if name in ("init", "preview"):
            p.add_argument("-o", "--out")
        if name == "init":
            p.add_argument("--force", action="store_true")
            p.add_argument("--no-hints", action="store_true", help="do not guess materials from part names")
        if name == "preview":
            p.add_argument("--quantity", default="lw", choices=QUANTITIES)
    p = sub.add_parser("convert", help="Unity/Unreal source asset (FBX, glTF, USD, OBJ, .blend) → irsim GLB")
    p.add_argument("model")
    p.add_argument("-o", "--out")
    p.add_argument("--keep-lods", action="store_true")
    p.add_argument("--keep-collision", action="store_true")
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--obj-up", default="Z", choices=("Y", "Z"))
    p.add_argument("--blender")
    p = sub.add_parser("export", help="run face temperatures → FBX/GLB for Unity or Unreal")
    p.add_argument("run_dir")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--engine", required=True, choices=("unity", "unreal"))
    p.add_argument("--frame", type=int, default=0)
    p.add_argument("--object")
    p.add_argument("--blender")
    p = sub.add_parser("catalog", help="material DB → JSON list for the Blender tagging add-on")
    p.add_argument("-o", "--out", default="irsim_materials.json")
    p.add_argument("--materials-db", action="append")
    p = sub.add_parser("layout", help="place handoff assets from a layout file → run config")
    p.add_argument("layout")
    p.add_argument("--base", help="base run config (YAML/JSON) to append the assets to")
    p.add_argument("-o", "--out", help="config to write (.yaml or .json); default: print the placements only")
    p.add_argument("--fit-ground", action="store_true", help="widen thermal.ground_extent_m to cover the footprints")
    a = ap.parse_args(argv)
    if a.cmd == "layout":
        return _layout_cmd(a)
    if a.cmd == "catalog":
        try:
            print(export_material_catalog(a.out, tuple(a.materials_db or DEFAULT_DB)))
        except IrSimError as exc:
            print(f"error: {exc}")
            return 1
        return 0
    if a.cmd in ("convert", "export"):
        return _bridge_cmd(a)
    db = tuple(a.materials_db or DEFAULT_DB)
    try:
        if a.cmd == "init":
            print(init_mapping(a.model, a.out, db, a.force, use_hints=not a.no_hints))
            return 0
        if a.cmd == "preview":
            out = a.out or str(Path(a.model).with_name(Path(a.model).stem + f".{a.quantity}.preview.glb"))
            print(preview_materials(a.model, a.mapping, a.quantity, out, db))
            return 0
        rows, ok = check_mapping(a.model, a.mapping, db)
    except IrSimError as exc:
        print(f"error: {exc}")
        return 1
    width = max([len(r["part"]) for r in rows] + [4])
    print(f"{'part':<{width}}  {'origin':<12} {'material':<28} {'area %':>7}  status")
    for r in rows:
        print(f"{r['part']:<{width}}  {r['origin']:<12} {r['material']:<28} {r['area_pct']:7.1f}  {r['status']}")
    print("OK" if ok else "problems found")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
