"""REQ-017 e2e (REQ-018/019 share the pair path): scene-sharing pass pair, coherence and phase-height slope
(UF-03-05, UF-08-13, UF-08-18, UF-08-20, UF-08-22, UF-08-24, UF-09-05)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1_support import backend, pair, record, rect, tilted_face  # noqa: E402

from radarsim.scenarios import geom0_config, insar_pair_configs, resolution_units  # noqa: E402

FRAC = 0.5


@pytest.mark.slow
def test_insar_pair_coherence_and_phase_slope(tmp_path):
    """Given a face tilted +10° in range and a flat face, B⊥ = 110 m, noise off, When the interferometric phase of
    the tilted face is fitted against face height and the flat face's mean phase is taken, Then the slope is
    k_z = 4πB⊥/(λ R sin θ) ± 5 % and |φ̄| ≤ 0.05 rad on the flat face; both coherences follow γ_geo(θ_loc) ± 0.05."""
    _s, gr, az = resolution_units("X", FRAC)
    half_az = 60 * az
    tilt = tilted_face("tilt10", 10.0, half_az, 22.0, center=(0.0, -30.0, 0.0))
    flat = rect("flat", -half_az, half_az, 10.0, 50.0)
    base = geom0_config("X", targets=[tilt, flat], aperture_fraction=FRAC, grid_cells=(105 / gr, 2 * half_az / az + 12),
                        grid_oversample=2.2, products=("slc",), extra={"run": {"backend": backend()}})
    a, b = insar_pair_configs(base, 110.0, scene_seed=21)
    rep = pair(a, b, tmp_path, ["tilt10", "flat"], metrics_list=("coherence", "phase_height"))
    record("baseline_decorrelation", "insar_pair_e2e", rep)
    t, f = rep["regions"]["tilt10"], rep["regions"]["flat"]
    assert rep["warnings"] == []
    assert abs(abs(t["phase_height_slope_rad_per_m"]) - t["k_z_rad_per_m"]) <= 0.05 * t["k_z_rad_per_m"], t
    assert abs(f["mean_phase_rad"]) <= 0.05, f
    for r in (t, f):
        assert abs(r["abs_gamma"] - r["predicted"]["total"]) <= 0.05, r
    assert t["predicted"]["geo"] < f["predicted"]["geo"]          # steeper local incidence, larger spectral shift
