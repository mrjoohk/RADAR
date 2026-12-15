"""Run the handoff completion checks for one asset and write the results to assets/<id>/check/.

    python scripts/check_asset.py <asset_id> [--root PROJECT_DIR]

Paths come from the environment (scripts/env.ps1 sets them) or default to the shared workspace:
IRSIM_RADAR (RADAR repository, read-only), IRSIM_BLENDER (blender.exe).

  1 tags      every LOD0 part has irsim_material                  check_mesh.py on the .blend
  2 irsim     irsim-map check ends with OK, no part left no_thermal irsim-map check on export/<id>.glb
  3 preview   writes check/<id>_lw.glb; a person must look at it  irsim-map preview --quantity lw
  4 size      bounding box within 1 % of asset.json dimensions_m   check_mesh.py
  5 faces     no mirrored objects, slivers, flipped or touching opposite faces   check_mesh.py
  6 engine    each export/<id>_unity.fbx / _unreal.fbx converts back to a GLB that passes 2 and 4
              (N/A when no FBX was made)

Writes check/<id>.check.txt, <id>_lw.glb, <id>.mesh.json, <id>.mesh.txt, the round-trip files and
check/<id>.summary.json. Exit code 1 if any check fails; criterion 3 is reported as MANUAL.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

AIWS = Path(r"K:\01.workspace\AI_workspace")
RADAR = Path(os.environ.get("IRSIM_RADAR", AIWS / "RADAR"))
BLENDER = Path(os.environ.get("IRSIM_BLENDER", AIWS / "tools" / "blender-5.3.1-windows-x64" / "blender.exe"))
IRDB = RADAR / "data" / "materials"
HERE = Path(__file__).resolve().parent


def run(cmd, log):
    env = dict(os.environ, PYTHONPATH=str(RADAR / "src"), PYTHONIOENCODING="utf-8")
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env)
    text = r.stdout + (f"\n[stderr]\n{r.stderr}" if r.stderr.strip() else "")
    log.write_text(text, encoding="utf-8")
    return r.returncode, r.stdout


def irsim(*args):
    return [sys.executable, "-m", "irsim.interop.cli", *args]


def irsim_check(glb, log):
    code, out = run(irsim("check", glb, "--materials-db", IRDB), log)
    lines = [ln for ln in out.splitlines() if ln.strip()]
    no_thermal = [ln.split()[0] for ln in lines[1:-1] if ln.rstrip().endswith("no_thermal")]
    ok = code == 0 and bool(lines) and lines[-1].strip() == "OK" and not no_thermal
    errors = [ln.strip() for ln in lines if ln.startswith("error:")]
    note = f"no_thermal (give irsim_temperature_k): {', '.join(no_thermal)}" if no_thermal else ""
    return ok, note or ("" if ok else (errors[0] if errors else f"see {log.name}"))


def mesh_check(src, asset_json, out_json, log, glb=False):
    cmd = [BLENDER, "-b", "--factory-startup"] + ([] if glb else [src])
    cmd += ["-P", HERE / "check_mesh.py", "--"] + (["--glb", src] if glb else [])
    cmd += ["--asset", asset_json, "--out", out_json]
    code, _ = run(cmd, log)
    if not out_json.exists():
        return None
    return json.loads(out_json.read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser(prog="check_asset.py")
    ap.add_argument("asset_id")
    ap.add_argument("--root", default=HERE.parent, help="project folder (default: the folder above scripts/)")
    a = ap.parse_args()
    d = Path(a.root) / "assets" / a.asset_id
    src, glb, meta = d / "source" / f"{a.asset_id}.blend", d / "export" / f"{a.asset_id}.glb", d / "asset.json"
    chk = d / "check"
    chk.mkdir(parents=True, exist_ok=True)
    missing = [str(p) for p in (src, glb, meta) if not p.exists()]
    if missing:
        print("missing: " + ", ".join(missing))
        return 1
    res = {}

    mesh = mesh_check(src, meta, chk / f"{a.asset_id}.mesh.json", chk / f"{a.asset_id}.mesh.txt")
    if mesh is None:
        res["1 tags"] = res["4 size"] = res["5 faces"] = ("FAIL", f"check_mesh did not run; see {a.asset_id}.mesh.txt")
    else:
        for key, part in (("1 tags", "tags"), ("4 size", "size"), ("5 faces", "faces")):
            res[key] = ("PASS", "") if mesh["pass"][part] else ("FAIL", "; ".join(mesh["fails"][part]))

    ok, note = irsim_check(glb, chk / f"{a.asset_id}.check.txt")
    res["2 irsim"] = ("PASS" if ok else "FAIL", note)

    lw = chk / f"{a.asset_id}_lw.glb"
    code, _ = run(irsim("preview", glb, "--materials-db", IRDB, "--quantity", "lw", "-o", lw),
                  chk / f"{a.asset_id}_lw.txt")
    res["3 preview"] = ("MANUAL", f"open {lw.name} in Blender") if code == 0 else ("FAIL", f"see {a.asset_id}_lw.txt")

    fbx = sorted((d / "export").glob(f"{a.asset_id}_*.fbx"))
    notes, fail = [], False
    for f in fbx:
        rt = chk / f"{f.stem}_rt.glb"
        code, _ = run(irsim("convert", f, "-o", rt, "--blender", BLENDER), chk / f"{f.stem}_rt.txt")
        ok2, note2 = (False, f"convert failed; see {f.stem}_rt.txt") if code else irsim_check(rt, chk / f"{f.stem}_rt.check.txt")
        m2 = mesh_check(rt, meta, chk / f"{f.stem}_rt.mesh.json", chk / f"{f.stem}_rt.mesh.txt", glb=True) if not code else None
        size_ok = bool(m2) and m2["pass"]["size"]
        if not (ok2 and size_ok):
            fail = True
            notes.append(f"{f.name}: " + "; ".join(x for x in (note2, "" if size_ok else
                         ("size: " + "; ".join(m2["fails"]["size"]) if m2 else "size not measured")) if x))
        else:
            notes.append(f"{f.name}: ok")
    res["6 engine"] = ("N/A", "no FBX in export/") if not fbx else ("FAIL" if fail else "PASS", "; ".join(notes))

    summary = {"asset": a.asset_id, "results": {k: {"status": s, "note": n} for k, (s, n) in sorted(res.items())},
               "warnings": mesh["warnings"] if mesh else [],
               "triangles_lod0": mesh["triangles_lod0"] if mesh else None,
               "dimensions_m": mesh["dimensions_m"] if mesh else None}
    (chk / f"{a.asset_id}.summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
    for k, (s, n) in sorted(res.items()):
        print(f"{k:<10} {s:<6} {n}")
    for w in summary["warnings"]:
        print(f"warning    {w}")
    return 1 if any(s == "FAIL" for s, _ in res.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
