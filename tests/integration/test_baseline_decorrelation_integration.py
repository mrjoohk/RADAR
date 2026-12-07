"""REQ-017 / UF-03-05 (scene.seed), UF-08-13, UF-08-18, UF-08-24: baseline and SNR decorrelation of pass pairs."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1_support import backend, pair, record, rect  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.scenarios import geom0_config, insar_pair_configs, resolution_units  # noqa: E402

FRAC = 0.5


def _flat_base(n_cells=(130, 130), sigma0_db=-10.0, noise=False, **kw):
    _s, gr, az = resolution_units("X", FRAC)
    hx, hy = (n_cells[1] + 12) * az / 2, (n_cells[0] + 12) * gr / 2
    return geom0_config("X", targets=[rect("s", -hx, hx, -hy, hy, sigma0_db=sigma0_db)], aperture_fraction=FRAC,
                        grid_cells=(n_cells[0] + 16, n_cells[1] + 16), grid_oversample=2.2, products=("slc",),
                        noise=noise, extra={"run": {"backend": backend()}}, **kw)


@pytest.mark.slow
def test_baseline_coherence_matches_spectral_shift(tmp_path):
    """Given a σ⁰ = −10 dB flat surface, noise off, uniform range window, parallel tracks B⊥ ∈ {0, 110, 220} m,
    When |γ| of the two SLCs is estimated on ≥ 10⁴ independent cells, Then |γ| is 1 − Δf/B ± 0.05
    (Δf = f_c B⊥/(R tan θ_loc): 1.00 / 0.75 / 0.50) and |γ| ≥ 0.99 for B⊥ = 0."""
    base = _flat_base()
    out = {}
    for bp in (0.0, 110.0, 220.0):
        a, b = insar_pair_configs(base, bp, scene_seed=7)
        r = pair(a, b, tmp_path / f"bp{int(bp)}", ["s"])["regions"]["s"]
        out[bp] = r
        assert r["n_cells"] >= 10_000, r
        assert abs(r["abs_gamma"] - r["predicted"]["geo"]) <= 0.05, (bp, r)
    record("baseline_decorrelation", "baseline_coherence", {str(k): v for k, v in out.items()})
    assert out[0.0]["abs_gamma"] >= 0.99
    assert [round(out[b]["predicted"]["geo"], 2) for b in (0.0, 110.0, 220.0)] == [1.0, 0.75, 0.5]


@pytest.mark.slow
def test_snr_coherence_half_at_unit_snr(tmp_path):
    """Given B⊥ = 0, noise on, different run.seed, and σ⁰ equal to the predicted NESZ (SNR = 1), When |γ| is
    estimated, Then |γ| = SNR/(1 + SNR) = 0.50 ± 0.05."""
    from radarsim.evaluation import predict_nesz
    from radarsim.testing import run_chain
    probe = _flat_base(noise=True)
    ch = run_chain(probe, "scene")
    vc = ch["vc"]
    g = vc["grid.origin_m"], vc["grid.spacing_m"], vc["grid.size"]
    x = g[0][0] + np.arange(g[2][0]) * g[1][0]
    y = g[0][1] + np.arange(g[2][1]) * g[1][1]
    pred, _d = predict_nesz(vc, x, y, 0.0, ch["ps"].pos_m, ch["ps"].vel_mps)
    nesz_db = float(10 * np.log10(np.nanmean(10 ** (pred / 10))))
    base = _flat_base(noise=True, sigma0_db=nesz_db)
    a, b = insar_pair_configs(base, 0.0, scene_seed=7)
    assert validate_config(a)["run.seed"] != validate_config(b)["run.seed"]
    r = pair(a, b, tmp_path, ["s"], snr=1.0)["regions"]["s"]
    record("baseline_decorrelation", "snr_coherence", {"nesz_db": nesz_db, **r})
    assert r["n_cells"] >= 10_000 and r["predicted"]["snr"] == pytest.approx(0.5)
    assert abs(r["abs_gamma"] - 0.5) <= 0.05, r
