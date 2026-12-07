"""REQ-018 / UF-03-11, UF-08-13, UF-08-18, UF-08-24: temporal decorrelation from inter-pass displacement."""
import copy
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1_support import backend, pair, record, rect  # noqa: E402

from radarsim.scenarios import geom0_config, resolution_units  # noqa: E402

FRAC = 0.5


def _two_pass(targets, epoch, n_cells_y):
    _s, gr, az = resolution_units("X", FRAC)
    a = geom0_config("X", targets=targets, aperture_fraction=FRAC, grid_cells=(n_cells_y, 146), seed=1,
                     products=("slc",), extra={"run": {"backend": backend()}, "scene": {"seed": 7}})
    b = copy.deepcopy(a)
    b["run"]["seed"] = 2
    b["scene"]["epoch"] = epoch
    return a, b


@pytest.mark.slow
def test_temporal_coherence_follows_los_displacement(tmp_path):
    """Given B⊥ = 0, noise off, a σ⁰ = −10 dB flat surface and isotropic displacement σ = 1.65 / 2.91 mm,
    When |γ| between the passes is estimated on ≥ 10⁴ cells, Then |γ| is exp(−½(4π/λ)²σ_LOS²) ± 0.05
    (0.80 / 0.50) and the mean intensities differ by ≤ 0.2 dB."""
    _s, gr, az = resolution_units("X", FRAC)
    hx, hy = 142 * az / 2, 142 * gr / 2
    tg = [rect("s", -hx, hx, -hy, hy)]
    out = {}
    for sig, expect in ((1.65e-3, 0.80), (2.91e-3, 0.50)):
        a, b = _two_pass(tg, {"sigma_m": [sig] * 3, "seed": 11}, 146)
        r = pair(a, b, tmp_path / f"s{sig}", ["s"])["regions"]["s"]
        out[sig] = r
        assert r["n_cells"] >= 10_000, r
        assert r["predicted"]["temporal"] == pytest.approx(expect, abs=0.005)
        assert abs(r["abs_gamma"] - r["predicted"]["temporal"]) <= 0.05, (sig, r)
        # coherence() normalises by both powers; the intensity ratio comes from the pair inputs directly
        ia, ib = r["power_a"], r["power_b"]
        assert abs(10 * np.log10(ia / ib)) <= 0.2, r
    record("temporal_decorrelation", "temporal_coherence", {str(k): v for k, v in out.items()})


@pytest.mark.slow
def test_decorrelation_confined_to_displaced_face(tmp_path):
    """Given faces A (displaced, σ = 2.91 mm) and B (static) in one scene pair, When |γ| is estimated per face,
    Then A is 0.50 ± 0.05 and B ≥ 0.99."""
    _s, gr, az = resolution_units("X", FRAC)
    hx, hy = 142 * az / 2, 142 * gr / 2
    tg = [rect("A", -hx, hx, -2 * hy - 3.0, -3.0), rect("B", -hx, hx, 3.0, 2 * hy + 3.0)]
    a, b = _two_pass(tg, {"sigma_m": [2.91e-3] * 3, "seed": 11, "targets": ["A"]}, 2 * 146 + 40)
    reg = pair(a, b, tmp_path, ["A", "B"])["regions"]
    record("temporal_decorrelation", "confined_to_displaced_face", reg)
    assert reg["A"]["n_cells"] >= 10_000 and reg["B"]["n_cells"] >= 10_000
    assert abs(reg["A"]["abs_gamma"] - 0.50) <= 0.05, reg["A"]
    assert reg["B"]["abs_gamma"] >= 0.99, reg["B"]
    assert reg["B"]["predicted"]["temporal"] == 1.0
