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
