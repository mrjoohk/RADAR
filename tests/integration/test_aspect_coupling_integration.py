"""IF-03 x IF-04: per-pulse aspect patterns through the contribution stream (UF-04-14, REQ-008)."""
import numpy as np

from radarsim.imaging import form_slc
from radarsim.scenarios import geom0_config
from radarsim.testing import CPU, run_chain


def _cfg(heading_deg, pos, pattern):
    t = {"id": "hs", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0}
    pats = []
    if pattern:
        t["pattern"] = "plus_x"
        pats = [{"name": "plus_x", "kind": "halfspace", "normal": [1.0, 0.0, 0.0]}]
    cfg = geom0_config("C", targets=[t], grid_cells=(12, 12),
                       extra={"platform": {"heading_deg": heading_deg, "position_m": pos}, "scene": {"patterns": pats}})
    # the grid axes stay (x, y); for north/south flight swap the spacings (azimuth is along y)
    dx, dy = cfg["grid"]["spacing_m"]
    nx, ny = cfg["grid"]["size"]
    cfg["grid"]["spacing_m"] = [dy, dx]
    cfg["grid"]["size"] = [ny, nx]
    cfg["grid"]["origin_m"] = [-(ny - 1) * dy / 2, -(nx - 1) * dx / 2]
    return cfg


def test_per_pulse_aspect_through_contributions():
    # radar on +x (flying south, right-looking towards -x) vs radar on -x (flying north)
    plus = run_chain(_cfg(270.0, [5000.0, 0.0, 5000.0], True), "slc")
    minus = run_chain(_cfg(90.0, [-5000.0, 0.0, 5000.0], True), "slc")
    iso = run_chain(_cfg(270.0, [5000.0, 0.0, 5000.0], False), "slc")
    p_ref = float(np.max(np.abs(iso["slc"].slc.astype(complex))) ** 2)
    p_plus = float(np.max(np.abs(plus["slc"].slc.astype(complex))) ** 2)
    p_minus = float(np.max(np.abs(minus["slc"].slc.astype(complex))) ** 2)
    assert abs(10 * np.log10(p_plus / p_ref)) <= 0.1
    assert 10 * np.log10(max(p_minus, 1e-300) / p_ref) <= -60.0
    # the pattern is evaluated per pulse from the actual platform position
    src_amp = []
    from radarsim.signal.contributions import make_pulse_contributions
    from radarsim.signal.echo import radar_params
    from radarsim.types import TimeAxis
    vc = plus["vc"]
    d = vc.derived
    src = make_pulse_contributions(plus["ps"], plus["sc"], radar_params(vc), TimeAxis(d.t_win_s, vc["radar.f_s_hz"],
                                   d.n_fast), vc["radar.pulse_width_s"], None)
    n = sum(pc.m for pc in src.iter_blocks())
    assert n == plus["ps"].n_pulses  # every pulse sees the +x half-space
