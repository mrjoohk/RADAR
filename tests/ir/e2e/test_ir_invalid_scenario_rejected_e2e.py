"""REQ-001 acceptance 2: ten single violations rejected through the public API (UF-01-07 chain)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ir_support import small_run_config  # noqa: E402

from irsim.errors import ConfigError
from irsim.runner.run import run_ir_scenario


def test_ten_violations_rejected(tmp_path):
    hot = tmp_path / "eps.yaml"
    hot.write_text(yaml.safe_dump({"materials": [{"id": "shiny", "infrared": {"model": "band_gray", "sw": 1.2,
                                                                               "mw": 1.2, "lw": 1.2,
                                                                               "source": "bad"}}]}),
                   encoding="utf-8")

    def base(**kw):
        return small_run_config(tmp_path, n_frames=3, **kw)

    def unknown(c):
        c["sensor"]["optics_typo"] = 1

    def no_axes(c):
        c["scene"]["objects"][0].pop("axes")

    def band(c):
        c["sensor"]["spectral"] = {"band_um": [2.0, 3.5]}

    def fnum(c):
        c["sensor"]["optics"] = {"f_number": 0.5}

    def ss(c):
        c["sensor"]["supersample"] = 20

    def temp(c):
        c["scene"]["objects"][0]["parts"]["box"]["temperature_k"] = 100.0

    def eps(c):
        c["scene"]["materials_db"] = [str(hot)]
        c["scene"]["ground"]["background"]["material"] = "shiny"
        c["scene"]["objects"][0]["parts"]["box"]["material"] = "shiny"

    def tint(c):
        c["sensor"]["detector"] = {"t_int_s": 0.5}

    def horizon(c):
        # SENSSET FPA (640 × 512): the reduced test FPA is too narrow to reach the horizon at 89.5°
        c["sensor"].pop("fpa")
        c["sensor"]["aim_point_m"] = [-3000.0 + 3000.0 * math.tan(math.radians(89.5)), 0.0, 0.0]

    def tz(c):
        c["scene"]["time_utc"] = "2026-06-21 03:00"

    cases = [
        (unknown, "sensor.optics_typo", "unknown_key"),
        (no_axes, "scene.objects[0].axes", "missing_required"),
        (band, "sensor.spectral", "band_out_of_range"),
        (fnum, "sensor.optics.f_number", "out_of_range"),
        (ss, "sensor.supersample", "out_of_range"),
        (temp, "scene.objects[0].parts.box.temperature_k", "out_of_range"),
        (eps, "materials.shiny.infrared.sw", "out_of_range"),
        (tint, "sensor.detector.t_int_s", "out_of_range"),
        (horizon, "sensor.aim_point_m", "view_above_horizon"),
        (tz, "scene.time_utc", "parse_error"),
    ]
    for i, (mutate, key, rule) in enumerate(cases):
        cfg = base()
        mutate(cfg)
        with pytest.raises(ConfigError) as ei:
            run_ir_scenario(cfg, tmp_path / f"o{i}", backend="cpu")
        assert (ei.value.key, ei.value.violated_rule) == (key, rule), mutate.__name__
        assert not (tmp_path / f"o{i}").exists() and not (tmp_path / f"o{i}.partial").exists()
