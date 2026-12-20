"""Gate 1 runtime smoke for the P2-1 platform paths (post-implementation validation 2026-12-19).

None of the acceptance scenes combines the P2-1 features; this smoke does.
Scene A (level flight, everything on): flight plan with wind (crab), Dryden turbulence and the attitude perturbation,
stabilized antenna with a 3 deg mount squint, scene.earth_curvature, three point targets and a small rough surface;
products raw, slc, sigma0_db, platform_attitude, platform_flight; metrics psf, position, p21 (doppler, psf, curvature).
Scene B (turn during the aperture): level 5 s, coordinated turn (bank 2 deg, roll rate 4 deg/s) for 30 s, level 25 s;
body_fixed antenna; two point targets whose beam-centre passage falls inside the turn; products raw, slc,
platform_attitude, platform_flight; metrics psf, position.
run_scenario runs each scene with evaluation on the CPU and, when a CuPy device is present, twice on the GPU with
gpu_fallback=forbid.
Checks: no warnings, finite non-zero SLC, metadata.platform P2-1 keys, platform products present, profile stages
flight_generation and attitude, point peaks within 0.1 px of the true (independent) positions, p21 items measured or
skipped with a reason, GPU runs bit-identical, CPU vs GPU SLC within REQ-023 1e-4, platform products bit-identical on
every run.
Usage: python runtime_smoke_p21.py"""
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from p21_support import TURB, WIND_CRAB, flight_config, level_plan, point  # noqa: E402
from radarsim.runner import probe_gpu, run_scenario  # noqa: E402

backends = ["cpu"] + (["gpu", "gpu"] if probe_gpu() else [])
print("runtime smoke P2-1 | python", sys.version.split()[0], "numpy", np.__version__, "| backends", backends)
PLATFORM_PRODUCTS = ("platform_attitude_deg", "platform_flight_pos_m")


def scene_a(backend: str) -> dict:
    tb = dict(TURB, attitude_sigma_deg=[0.5, 0.3, 0.2], attitude_tau_s=[2.0, 2.0, 2.0])
    plan = level_plan(wind=dict(WIND_CRAB), turbulence=tb)
    surf = {"id": "s", "kind": "surface", "polygon_m": [[-30.0, 15.0], [30.0, 15.0], [30.0, 35.0], [-30.0, 35.0]],
            "sigma0_db": -15.0, "density": 10}
    cfg = flight_config(plan, [point("a", 0.0, 0.0), point("b", 25.0, -15.0), point("c", -25.0, 10.0), surf],
                        antenna="stabilized", products=("raw", "slc", "sigma0_db", "platform_attitude",
                                                        "platform_flight"),
                        af=0.5, half=40.0, mount_squint_deg=3.0, extra={"run": {"backend": backend}})
    cfg["scene"]["earth_curvature"] = True
    return cfg


def scene_b(backend: str) -> dict:
    plan = level_plan(start={"position_m": [-1500.0, 5000.0], "h_m": 5000.0})
    plan["segments"] = [{"kind": "level", "duration_s": 5.0},
                        {"kind": "turn", "duration_s": 30.0, "bank_deg": 2.0, "roll_rate_deg_s": 4.0},
                        {"kind": "level", "duration_s": 25.0}]
    cfg = flight_config(plan, [point("a", 0.0, 0.0), point("b", 20.0, 10.0)],
                        products=("raw", "slc", "platform_attitude", "platform_flight"), af=0.25, half=25.0,
                        extra={"run": {"backend": backend}})
    # u_ref of a turning flight is rotated from +x further than the level scenes, so the UF-01-04 limit is tighter
    # (the first run of this smoke was refused with grid_undersampled); 0.8 x the azimuth spacing.
    g = cfg["grid"]
    dx, dy = g["spacing_m"]
    nx = int(round(g["size"][0] / 0.8))
    cx = g["origin_m"][0] + (g["size"][0] - 1) * dx / 2
    g["spacing_m"] = [0.8 * dx, dy]
    g["size"] = [nx, g["size"][1]]
    g["origin_m"] = [cx - (nx - 1) * 0.8 * dx / 2, g["origin_m"][1]]
    return cfg


def run(cfg: dict, out: Path, backend: str, spec: dict):
    t0 = time.perf_counter()
    r = run_scenario(cfg, output_dir=out, options={"backend": backend, "gpu_fallback": "forbid", "profile": True,
                                                    "evaluate": True, "eval_spec": spec})
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    m = json.loads(Path(r.metrics_path).read_text(encoding="utf-8"))
    return r, md, m, time.perf_counter() - t0


bad = 0


def check(cond: bool, what: str):
    global bad
    if not cond:
        bad += 1
    print(("  ok   " if cond else "  FAIL ") + what)


SPECS = {"A": ({"metrics": ["psf", "position", "p21"], "p21": {"items": ["doppler", "psf", "curvature"]}},
               ["a", "b", "c"], {"mode", "frame_in", "attitude", "flight_plan", "turbulence", "aperture",
                                 "earth_curvature"}),
         "B": ({"metrics": ["psf", "position"]}, ["a", "b"], {"mode", "frame_in", "attitude", "flight_plan",
                                                              "aperture"})}
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    for name, make in (("A", scene_a), ("B", scene_b)):
        spec, ids, keys = SPECS[name]
        slc, sha, plat = {}, {}, {}
        for i, be in enumerate(backends):
            r, md, m, dt = run(make(be), td / f"{name}{i}", be, spec)
            print(f"scene {name} {be}: {dt:.1f} s, warnings {sorted({w[0] for w in r.warnings})}")
            check(not r.warnings, "no warnings")
            s = np.load(Path(r.bundle.output_dir) / "slc.npy")
            check(bool(np.all(np.isfinite(s)) and np.abs(s).max() > 0), "finite non-zero SLC")
            slc[i], sha[i] = s, md["products"]["slc"]["sha256"]
            pk = set(md["platform"])
            check(keys <= pk, f"metadata.platform keys {sorted(pk & keys)} (missing {sorted(keys - pk)})")
            check(md["platform"]["mode"] == "flight_plan" and md["platform"]["frame_in"] == "flight_plan",
                  f"mode/frame_in {md['platform']['mode']}/{md['platform']['frame_in']}")
            check(all(p in md["products"] for p in PLATFORM_PRODUCTS), "platform products written")
            stages = {x.stage for x in r.stage_records}
            check({"flight_generation", "attitude"} <= stages, f"profile stages {sorted(stages)}")
            offs = {t: m["targets"][t]["position_offset_px"] for t in ids}
            worst = max(max(abs(v["range"]), abs(v["azimuth"])) for v in offs.values())
            check(worst <= 0.1, f"point peaks within 0.1 px (worst {worst:.3f})")
            if name == "A":
                p21 = m.get("p21") or {}
                sk = [x for x in m.get("skipped", []) if "p21" in str(x.get("metric", ""))]
                got = sorted(k for k in ("doppler", "psf", "curvature") if p21.get(k))
                check(bool(got) or bool(sk), f"p21 items measured {got}, skipped {sk}")
                aps = md["platform"]["aperture"]["psi_c_deg"]
                print(f"    psi_c deg {aps}, crab {md['platform']['flight_plan'].get('crab_deg')}, "
                      f"curvature targets {len(md['platform']['earth_curvature']['targets'])}")
            else:
                segs = md["platform"]["flight_plan"]["segments"]
                print(f"    segments {[(s['kind'], round(s['t_start_s'], 2), round(s['t_end_s'], 2)) for s in segs]}, "
                      f"psi_c deg {md['platform']['aperture']['psi_c_deg']}")
            plat[i] = {p: md["products"][p]["sha256"] for p in PLATFORM_PRODUCTS}
        if len(backends) == 3:
            rel = float(np.linalg.norm(slc[1] - slc[0]) / np.linalg.norm(slc[0]))
            print(f"scene {name}: CPU vs GPU |dSLC|/|SLC| = {rel:.2e}")
            check(rel <= 1e-4, "CPU vs GPU within 1e-4")
            check(sha[1] == sha[2], "GPU runs bit-identical")
            check(plat[0] == plat[1] == plat[2], "platform products bit-identical on every run")
print("PASS" if bad == 0 else f"FAIL ({bad})")
sys.exit(1 if bad else 0)
