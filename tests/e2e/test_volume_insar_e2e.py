"""REQ-045 e2e (InSAR) / UF-08-40, UF-08-18, UF-08-24, UF-03-26: a canopy pass pair decorrelates and its phase centre
follows the RVoG prediction."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1_support import pair  # noqa: E402
from p15_support import backend, look_config, record, volume_target  # noqa: E402

from radarsim.scenarios import insar_pair_configs  # noqa: E402


def forest1(ground_sigma0_db: float) -> dict:
    """FOREST1: 300 m x 300 m, h_v 15 m, 0.15 dB/m, -10 dB, density 10; ground -40 dB (mu ~ 0) or -9.2 dB (mu ~ 0.5)."""
    return volume_target("forest", half=150.0, h_v=15.0, ke_db=0.15, g0_db=-10.0, ground_sigma0_db=ground_sigma0_db)


@pytest.mark.slow
def test_forest1_coherence_and_phase_centre_follow_rvog(tmp_path):
    """Given FOREST1 (mu ~ 0 and mu ~ 0.5), L band, look 45 deg, VV, B_perp in {0, 10, 20} m, When the pair coherence
    and mean phase are estimated over the evaluation cells, Then |gamma| is within 0.05 of the RVoG prediction (>= 0.99
    at B_perp = 0) and the phase-centre height within 1 m of the prediction at B_perp = 10 and 20 m."""
    out = {}
    for g_db in (-40.0, -9.2):
        base = look_config(45.0, [forest1(g_db)], 150.0, band="L", products=("slc",), backend=backend())
        for b in (0.0, 10.0, 20.0):
            a, c = insar_pair_configs(base, b, scene_seed=31)
            rep = pair(a, c, tmp_path / f"g{int(-g_db * 10)}b{int(b)}", ["forest"], metrics_list=("coherence",))
            out[f"{g_db:g}/{b:g}"] = {"warnings": rep["warnings"], **rep["regions"]["forest"]}
    record("polarimetry_insar", "forest1_rvog", out)
    for key, r in out.items():
        g_db, b = (float(v) for v in key.split("/"))
        assert r["n_cells"] >= 5_000 and r["warnings"] == [], (key, r)
        if b == 0.0:
            assert r["abs_gamma"] >= 0.99, (key, r)
            continue
        assert abs(r["abs_gamma"] - r["predicted"]["total"]) <= 0.05, (key, r)
        assert r["phase_per_height_sign"] == -1.0                         # track b is shifted upward (REQ-017)
        assert abs(r["phase_center_height_m"] - r["predicted"]["phase_center_height_m"]) <= 1.0, (key, r)
    mu0, mu5 = out["-40/20"], out["-9.2/20"]
    assert mu5["predicted"]["phase_center_height_m"] < mu0["predicted"]["phase_center_height_m"]   # ground pulls h_c down
