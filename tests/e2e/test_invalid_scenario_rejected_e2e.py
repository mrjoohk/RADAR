"""REQ-001 E2E: each of the nine violations is rejected by run_scenario before any output exists."""
import pytest

from radarsim.errors import ConfigError
from radarsim.runner import run_scenario
from radarsim.scenarios import geom0_config


def _cases():
    out = []
    c = geom0_config("L")
    c["radar"].update({"bandwidth_hz": 200e6, "f_s_hz": 240e6})
    out.append((c, "radar.bandwidth_hz", "bandwidth_exceeds_limit"))
    c = geom0_config("L")
    c["radar"]["f_c_hz"] = 3.0e9
    out.append((c, "radar.f_c_hz", "frequency_out_of_band"))
    c = geom0_config("X")
    c["radar"]["f_s_hz"] = 700e6
    out.append((c, "radar.f_s_hz", "sampling_rate_below_1p2B"))
    c = geom0_config("X")
    c["grid"]["spacing_m"] = [s * 1.5 for s in c["grid"]["spacing_m"]]
    out.append((c, "grid.spacing_m", "grid_undersampled"))
    out.append((geom0_config("X", prf_hz=200.0), "radar.prf_hz", "prf_below_doppler_bandwidth"))
    out.append((geom0_config("L", pulse_width_s=2e-3), "radar.pulse_width_s", "pulse_width_exceeds_half_pri"))
    c = geom0_config("X")
    c["platform"]["position_m"] = [0.0, 16000.0, 16000.0]
    out.append((c, "platform.position_m", "altitude_out_of_range"))
    out.append((geom0_config("X", prf_hz=30000.0), "radar.prf_hz", "echo_exceeds_pri"))
    c = geom0_config("X")
    c["scene"]["unknown_field"] = 1
    out.append((c, "scene.unknown_field", "unknown_key"))
    return out


def test_each_violation_rejected_before_any_output(tmp_path):
    cases = _cases()
    assert len(cases) == 9
    for i, (cfg, key, rule) in enumerate(cases):
        out = tmp_path / f"case{i}"
        with pytest.raises(ConfigError) as ei:
            run_scenario(cfg, output_dir=out)
        assert (ei.value.key, ei.value.violated_rule) == (key, rule)
        assert not out.exists() or not any(out.rglob("*"))
