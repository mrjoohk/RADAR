"""REQ-045 (polarimetry) / UF-03-26, UF-08-30: the canopy cross-pol ratio and HH-VV coherence follow the random-dipole
values."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p12_support import pol_metrics, run_channels  # noqa: E402
from p15_support import backend, forest0, look_config, record  # noqa: E402


@pytest.mark.slow
def test_forest0_cross_pol_ratio_and_copol_coherence(tmp_path):
    """Given FOREST0 HH, VV and HV at look 45 deg, When the channel ratios and the HH-VV coherence are estimated over the
    evaluation cells, Then HV/VV is -4.77 +- 0.3 dB, HH/VV 0 +- 0.3 dB and |gamma_hhvv| 0.33 +- 0.05."""
    cfg = look_config(45.0, [forest0()], 50.0, backend=backend())
    runs = run_channels(cfg, ("HH", "VV", "HV"), tmp_path / "runs")
    pm = pol_metrics(runs, {"regions": ["forest"], "metrics": ["channel_ratio", "copol_coherence"]}, tmp_path)
    reg = pm["regions"]["forest"]
    record("polarimetry_insar", "forest0_polarimetry", reg)
    assert reg["n_cells"] >= 10_000, pm["skipped"]
    assert abs(reg["ratio_db"]["HV/VV"] - (-4.771)) <= 0.3, reg
    assert abs(reg["ratio_db"]["HH/VV"]) <= 0.3, reg
    assert abs(reg["copol_coherence"]["abs_gamma"] - 0.333) <= 0.05, reg
    assert abs(reg["predicted_copol"]["abs_rho"] - 1 / 3) <= 0.01, reg
