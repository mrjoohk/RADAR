"""UF-05-09 delay-model selection vs the independent budget oracle (UF-08-04), REQ-022."""
import math

import numpy as np
import pytest

from radarsim.config import validate_config
from radarsim.errors import ConfigError, RunLog
from radarsim.evaluation import extract_point_chip, measure_peak_offset, subpixel_peak
from radarsim.evaluation.oracles import stop_and_go_budget_extremes
from radarsim.imaging.delay_model import select_processing_delay_model
from radarsim.imaging.grid import make_bp_grid
from radarsim.scenarios import geom0_config, resolution_units
from radarsim.testing import run_chain
from radarsim.trajectory import build_platform_state


def _select(cfg, requested="auto"):
    vc = validate_config(cfg)
    ps = build_platform_state(vc)
    g, _ = make_bp_grid({"origin_m": vc["grid.origin_m"], "spacing_m": vc["grid.spacing_m"],
                         "size": vc["grid.size"], "z_m": 0.0}, ps.frame)
    log = RunLog()
    kappa = vc["radar.bandwidth_hz"] / vc["radar.pulse_width_s"]
    model, b = select_processing_delay_model(ps, g, vc.derived, vc["radar.f_c_hz"], kappa, "right",
                                             vc["radar.look_angle_rad"], requested, log)
    return vc, ps, g, model, b, log


def _extreme_cfg(**kw):
    # 15 km altitude, 60 deg look (R = 30 km), 300 m/s: along-track stop-and-go shift v R / c = 3 cm
    look = 60.0
    alt = 15000.0
    ground = alt * math.tan(math.radians(look))
    cfg = geom0_config("X", prf_hz=700.0, grid_cells=(40.5, 40.5), grid_center=(0.0, 0.0),
                       extra={"platform": {"position_m": [0.0, ground, alt], "speed_mps": 300.0},
                              "radar": {"look_angle_deg": look}, **kw})
    # ground-range resolution at 60 deg incidence is finer than at GEOM0's 45 deg: resample the grid in range
    gr = 299_792_458.0 / (2 * 600e6) / math.sin(math.radians(look))
    ny = int(round(40.5 * 2))
    cfg["grid"]["spacing_m"][1] = gr / 2
    cfg["grid"]["size"][1] = ny
    cfg["grid"]["origin_m"][1] = -(ny - 1) * gr / 4
    return cfg


def test_delay_model_selection_matches_reference_budget():
    # GEOM0: stop-and-go is within budget and agrees with the oracle (along-track shift v R / c)
    vc, ps, g, model, b, log = _select(geom0_config("X"))
    assert model == "stop_and_go" and not log.has("DELAY_MODEL_EXACT")
    o = stop_and_go_budget_extremes([{"band": "X", "alt_m": 5000.0, "speed_mps": 100.0, "look_deg": 45.0,
                                      "aperture_rad": vc.derived.processed_aperture_rad}])["conditions"][0]
    px_m = min(g.dx, g.dy)
    oracle_px_m = (vc.derived.wavelength_m / (2 * vc.derived.processed_aperture_rad)) / 2
    assert b.shift_px * px_m == pytest.approx(o["shift_px"] * oracle_px_m, rel=0.1)
    assert b.residual_rad < math.pi / 8 and o["residual_rad"] < math.pi / 8
    # extreme: the budget is exceeded -> exact model with a warning, explicit stop_and_go rejected
    cfg = _extreme_cfg()
    vc, ps, g, model, b, log = _select(cfg)
    assert model == "exact" and log.has("DELAY_MODEL_EXACT") and b.shift_px > 0.1
    with pytest.raises(ConfigError) as ei:
        _select(cfg, "stop_and_go")
    assert ei.value.violated_rule == "stop_and_go_budget_exceeded"
    # after the correction the point target is located within 0.1 px
    ch = run_chain(cfg, "slc")
    s = ch["slc"]
    assert s.processing_delay_model == "exact"
    sl = 299_792_458.0 / (2 * 600e6)
    gr = sl / math.sin(math.radians(60.0))
    az = vc.derived.az_res_unit_m
    chip, axes, raw, off = extract_point_chip(s.slc, s.grid.x_m, s.grid.y_m, [0, 0, 0], (gr, az), 8)
    r, a = measure_peak_offset(chip, axes, [0.0, 0.0, 0.0], (s.grid.dx, s.grid.dy), ((0.0, -1.0), (1.0, 0.0)))
    assert abs(r) <= 0.1 and abs(a) <= 0.1, (r, a)
