"""REQ-058 acceptance 4 (E2E): ATM1 (gases + 10 mm/h rain below 3 km), the origin target with HH 1, HV = VH 0.5, VV 1,
run per channel with and without the atmosphere (compensation false): each channel's peak intensity ratio equals
-(A_tx + A_rx) of its legs (IF-08 prediction; HV and VH get A_H + A_V) within 0.05 dB."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import p22_support as s  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.evaluation import atmosphere_eval as E  # noqa: E402
from radarsim.evaluation.evaluate import load_bundle  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.trajectory import build_platform_state  # noqa: E402


class _T:
    id, nominal_pos_m = "p0", np.zeros(3)


@pytest.mark.slow
def test_atm1_channel_peak_ratio_matches_leg_attenuation(tmp_path):
    rec = {}
    be = s.fast_backend()
    for ch in ("HH", "HV", "VH", "VV"):
        cfg = s.atm1_config(ch, False)
        vac = s.atm1_config(ch, None, atmosphere=False)
        bundles = []
        for name, c in (("atm", cfg), ("vac", vac)):
            r = run_scenario(c, None, tmp_path / f"{ch}_{name}", {"backend": be, "gpu_fallback": "forbid"})
            bundles.append(load_bundle(r.bundle))
        vc = validate_config(cfg)
        ps = build_platform_state(vc, None)
        units = (vc.derived.ground_res_unit_m, vc.derived.az_res_unit_m)
        md, arr = bundles[0]
        m = E.p22_metrics(md, arr, [_T()], ps.pos_m, ps.vel_mps, units, (0.0, -1.0), (1.0, 0.0), bundles[1])
        pr = m["targets"][0]["peak_ratio_db"]
        legs = md["atmosphere"]["reference"]["attenuation_db"]
        rec[ch] = {**pr, "backend": be, "reference_legs_db": legs["channel"]}
        assert abs(pr["measured"] - pr["predicted"]) <= 0.05, (ch, pr)
    # cross channels: one H leg and one V leg; co-pol channels: two legs of one polarization
    assert rec["HV"]["predicted"] == pytest.approx(rec["VH"]["predicted"], abs=1e-3)
    assert rec["HH"]["predicted"] < rec["HV"]["predicted"] < rec["VV"]["predicted"] < 0
    s.record("attenuation", "atm1_channel_peak_ratio", rec)
