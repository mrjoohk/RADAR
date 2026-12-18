"""Reference scenario builders: GEOM-IR0 × SENSSET (rd/ir/assumptions_and_constraints.md).

GEOM-IR0: origin 36.0°N 127.0°E, altitude 3000 m, 100 m/s, heading 0 (north), first frame at
(−3000, 0, 3000) m ENU looking east at the origin (view zenith 45°), 2026-06-21T03:00:00Z.
"""
from __future__ import annotations

import copy
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
REFERENCE_MATERIALS = REPO_ROOT / "data" / "materials"

GEOM_IR0_START_M = (-3000.0, 0.0, 3000.0)


def geom_ir0_config(preset: str = "MW0", *, n_frames: int = 1, frame_rate_hz: float | None = None,
                    objects: list | None = None, atmosphere: dict | None = None, seed: int = 0,
                    background_material: str = "soil_dry", background_temperature_k: float = 300.0,
                    materials_db: list | None = None) -> dict:
    """Valid GEOM-IR0 config for one SENSSET preset (dict, config units)."""
    frame: dict = {"n_frames": n_frames}
    if frame_rate_hz is not None:
        frame["frame_rate_hz"] = frame_rate_hz
    elif n_frames > 1:
        frame["frame_rate_hz"] = 10.0
    cfg = {
        "run": {"seed": seed, "backend": "cpu"},
        "scene": {
            "origin": {"lat_deg": 36.0, "lon_deg": 127.0, "h_m": 0.0},
            "time_utc": "2026-06-21T03:00:00Z",
            "materials_db": materials_db if materials_db is not None else [str(REFERENCE_MATERIALS)],
            "objects": copy.deepcopy(objects) if objects is not None else [],
            "ground": {"regions": [],
                       "background": {"material": background_material,
                                      "temperature_k": background_temperature_k}},
        },
        "platform": {"start_position_m": list(GEOM_IR0_START_M), "speed_mps": 100.0, "heading_deg": 0.0},
        "sensor": {"preset": preset, "aim_point_m": [0.0, 0.0, 0.0], "frame": frame},
        "atmosphere": copy.deepcopy(atmosphere) if atmosphere is not None else {"model": "none"},
    }
    return cfg


# ------------------------------------------------------------------ REQ-019 reference scene (Q-06 proposal)
BENCH_BOX_M = (3.0, 6.0, 2.5)          # one "vehicle" box, x × y × z
BENCH_SPLIT = 9                        # each box face is split 9 × 9 → 972 triangles per box
BENCH_SPACING_M = 15.0


def write_benchmark_obj(path: Path, n_triangles: int = 100_000) -> int:
    """Boxes on a 15 m grid around the origin, faces split BENCH_SPLIT², until ≥ n_triangles; returns the count."""
    k = BENCH_SPLIT
    per_box = 12 * k * k
    n_box = -(-n_triangles // per_box)
    cols = 11
    sx, sy, sz = BENCH_BOX_M
    lines, base = ["usemtl body"], 1
    for b in range(n_box):
        r, c = divmod(b, cols)
        x0 = (c - (cols - 1) / 2) * BENCH_SPACING_M - sx / 2
        y0 = (r - (n_box // cols) / 2) * BENCH_SPACING_M - sy / 2
        # six faces as (origin, u edge, v edge) with u × v pointing outward
        faces = [((x0, y0, 0.0), (0, sy, 0), (sx, 0, 0)), ((x0, y0, sz), (sx, 0, 0), (0, sy, 0)),
                 ((x0, y0, 0.0), (sx, 0, 0), (0, 0, sz)), ((x0, y0 + sy, 0.0), (0, 0, sz), (sx, 0, 0)),
                 ((x0, y0, 0.0), (0, 0, sz), (0, sy, 0)), ((x0 + sx, y0, 0.0), (0, sy, 0), (0, 0, sz))]
        for o, u, v in faces:
            for i in range(k + 1):
                for j in range(k + 1):
                    p = [o[d] + u[d] * i / k + v[d] * j / k for d in range(3)]
                    lines.append(f"v {p[0]:.6f} {p[1]:.6f} {p[2]:.6f}")
            for i in range(k):
                for j in range(k):
                    a = base + i * (k + 1) + j
                    lines.append(f"f {a} {a + k + 1} {a + k + 2}")
                    lines.append(f"f {a} {a + k + 2} {a + 1}")
            base += (k + 1) ** 2
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return n_box * per_box


BENCH_SLAB20 = "bench_slab20"


def write_slab20_material(path: Path | str) -> Path:
    """Material DB file holding bench_slab20: concrete_pavement's surface with one 0.8 m concrete layer.

    The node rule (UF-05-03: dz ≤ a quarter of the daily skin depth) gives this layer 20 nodes, the column Q-06
    proposes for the REQ-019 thermal benchmark. Benchmark-only; not a physical record.
    """
    p = Path(path)
    p.write_text(
        "# REQ-019 benchmark-only material (irsim.scenarios.write_slab20_material); not for scenes.\n"
        "materials:\n"
        f"  - id: {BENCH_SLAB20}\n"
        "    infrared: {model: band_gray, sw: 0.64, mw: 0.92, lw: 0.93, source: \"as concrete_pavement\"}\n"
        "    thermal:\n"
        "      solar_absorptivity: 0.69\n"
        "      emissivity_lw: 0.95\n"
        "      layers:\n"
        "        - {thickness_m: 0.8, k_wmk: 2.15, rho_kgm3: 2400.0, cp_jkgk: 900.0}\n"
        "      back: {type: adiabatic}\n"
        "      source: \"benchmark column: concrete_pavement's top layer, 0.8 m chosen for 20 nodes\"\n",
        encoding="utf-8")
    return p


def benchmark_config(work_dir: Path | str, phase: str = "P0", weather_path: Path | str | None = None,
                     preset: str = "MW0", n_triangles: int = 100_000, backend: str = "auto",
                     box_material: str = BENCH_SLAB20) -> dict:
    """REQ-019 reference scene (Q-06): 640 × 512, s = 4, 201 spectral points, ≥ 1e5 triangles.

    P0: one frame, the boxes at a fixed 320 K over soil at 300 K. P1: the boxes solved by the thermal model over
    soil_dry, 48 h spin-up and 24 hourly frames with fixed geometry; weather_path (CSV covering the spin-up and the
    frames) is required. The default box material bench_slab20 is a 20-node column (Q-06's 20 layers), written
    next to the OBJ; armor_olive (3 nodes) and concrete_pavement (44) bracket it. The boxes fill MW0's
    204 × 230 m view at GEOM-IR0.
    """
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    obj = work / "benchmark_boxes.obj"
    write_benchmark_obj(obj, n_triangles)
    dbs = [str(REFERENCE_MATERIALS)]
    if box_material == BENCH_SLAB20:
        dbs.append(str(write_slab20_material(work / "benchmark_materials.yaml")))
    part = {"material": box_material} if phase == "P1" else {"material": box_material, "temperature_k": 320.0}
    cfg = geom_ir0_config(preset, objects=[{"id": "boxes", "mesh_path": str(obj), "axes": "z_up",
                                            "parts": {"body": part}}], materials_db=dbs)
    cfg["run"]["backend"] = backend
    cfg["sensor"]["fpa"] = {"nx": 640, "ny": 512}
    cfg["sensor"]["supersample"] = 4
    cfg["sensor"]["spectral"] = {"n_lambda": 201}
    if phase == "P1":
        if weather_path is None:
            raise ValueError("phase P1 needs weather_path")
        from datetime import datetime, timedelta, timezone
        t0 = datetime(2026, 6, 12, 0, tzinfo=timezone.utc)
        times = [(t0 + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ") for h in range(24)]
        cfg["scene"]["time_utc"] = times[0]
        cfg["scene"]["ground"]["background"] = {"material": "soil_dry"}
        cfg["sensor"]["frame"] = {"times_utc": times, "geometry": "fixed"}
        cfg["thermal"] = {"weather_path": str(weather_path), "dt_s": 60.0, "spinup_h": 48.0, "ground_cell_m": 2.0,
                          "max_facet_m": 10.0}
    return cfg
