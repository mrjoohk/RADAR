"""REQ-028 / UF-03-05, UF-03-16/17, UF-04-14, UF-09-01/05, UF-07-02, UF-08-13, UF-08-30: channel runs of one
scene are mutually coherent; cross-pol is uncorrelated with co-pol; HV = VH without noise; metadata; regression."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p12_support import (EVIDENCE, OH, backend, face, pol_metrics, product_sha, record,  # noqa: E402
                         run_channels)

from radarsim.config import validate_config  # noqa: E402
from radarsim.errors import ConfigError  # noqa: E402
from radarsim.products import validate_metadata  # noqa: E402
from radarsim.scenarios import geom0_config, resolution_units  # noqa: E402

FRAC = 1.0
_SL, GR, AZ = resolution_units("X", FRAC)


def cfg_for(targets, half_rg, half_az, noise=False, products=("slc", "sigma0_db"), **kw):
    return geom0_config("X", targets=targets, aperture_fraction=FRAC, noise=noise, products=products,
                        grid_cells=(2 * half_rg / GR + 16, 2 * half_az / AZ + 16),
                        extra={"run": {"backend": backend()}, **kw})


@pytest.mark.slow
def test_spm_hh_vv_coherence_and_copol_phase(tmp_path):
    """Given SOIL0 flat SPM (s 1 mm, l 10 mm), >= 10^4 independent cells, noise off, When HH and VV are run with
    only the polarization changed, Then |gamma_hhvv| >= 0.98 and arg<s_hh s_vv*> is within 5 deg of
    arg(R_s R_p*)."""
    runs = run_channels(cfg_for([face("f", -28.0, 28.0, -28.0, 28.0)], 28.0, 28.0), ("HH", "VV"), tmp_path)
    pm = pol_metrics(runs, {"regions": ["f"], "metrics": ["copol_coherence"]}, tmp_path / "pol")
    reg = pm["regions"]["f"]
    record("polarimetric_coherence", "spm_hh_vv", reg)
    assert reg["n_cells"] >= 10_000
    c = reg["copol_coherence"]
    assert c["abs_gamma"] >= 0.98
    d = np.degrees(np.angle(np.exp(1j * (c["phase_rad"] - reg["predicted_copol"]["phase_rad"]))))
    assert abs(d) <= 5.0, (c, reg["predicted_copol"])


@pytest.mark.slow
def test_oh_hh_hv_decorrelated_and_rho_half(tmp_path):
    """Given SOIL0 flat Oh (s 5 mm), >= 10^4 cells, noise off, When HH and HV are correlated, and HH and VV with
    rho_hhvv = [0.5, 0], Then |gamma_hhhv| <= 0.05 and |gamma_hhvv| = 0.50 +- 0.05."""
    runs = run_channels(cfg_for([face("f", -28.0, 28.0, -28.0, 28.0, scattering=OH)], 28.0, 28.0), ("HH", "HV"),
                        tmp_path / "a")
    pm = pol_metrics(runs, {"regions": ["f"], "metrics": ["cross_coherence"]}, tmp_path / "pa")
    oh_rho = {**OH, "rho_hhvv": [0.5, 0.0]}
    runs2 = run_channels(cfg_for([face("f", -28.0, 28.0, -28.0, 28.0, scattering=oh_rho)], 28.0, 28.0),
                         ("HH", "VV"), tmp_path / "b")
    pm2 = pol_metrics(runs2, {"regions": ["f"], "metrics": ["copol_coherence"]}, tmp_path / "pb")
    a, b = pm["regions"]["f"], pm2["regions"]["f"]
    record("polarimetric_coherence", "oh_cross_and_rho_half", {"hh_hv": a, "hh_vv_rho_0p5": b})
    assert a["n_cells"] >= 10_000 and b["n_cells"] >= 10_000
    assert a["cross_coherence"]["abs_gamma"] <= 0.05
    assert abs(b["copol_coherence"]["abs_gamma"] - 0.50) <= 0.05


@pytest.mark.slow
def test_hv_vh_bit_identical_without_noise_decorrelated_with_noise(tmp_path):
    """Given SOIL0 Oh face and an empty area of >= 10^4 independent cells, When HV and VH run with noise off and
    then with noise on, Then the noise-off SLCs are bit-identical and the noise-on empty-area |gamma| <= 0.05."""
    t = [face("f", -10.0, 10.0, -30.0, -10.0, scattering=OH)]
    off = run_channels(cfg_for(t, 40.0, 40.0, products=("raw", "slc")), ("HV", "VH"), tmp_path / "off")
    sha = {c: product_sha(r) for c, (r, _) in off.items()}
    assert sha["HV"]["raw"] == sha["VH"]["raw"] and sha["HV"]["slc"] == sha["VH"]["slc"]
    on = run_channels(cfg_for(t, 40.0, 40.0, noise=True), ("HV", "VH"), tmp_path / "on")
    region = ((-36.0, 36.0), (6.0, 38.0))           # far from the face (y < -10 m): noise only
    pm = pol_metrics(on, {"regions": [], "metrics": [], "noise_region": region}, tmp_path / "pol")
    record("polarimetric_coherence", "hv_vh_noise", {"sha_noise_off": sha, "noise_region": pm["noise_region"]})
    assert pm["noise_region"]["n_cells"] >= 10_000, pm
    assert pm["noise_region"]["abs_gamma"] <= 0.05, pm


def test_polarimetric_metadata_schema_and_assumptions(tmp_path):
    """Given a polarization run (SPM face, sigma0_db face, dihedral), When products are written, Then metadata
    validates with polarization {channel, basis} and the new model_assumptions; "RR" and a scattering_matrix
    without radar.polarization are rejected (invalid_choice, missing_required)."""
    t = [face("f", -6.0, 6.0, -6.0, 6.0),
         {"id": "s", "kind": "surface", "polygon_m": [[-6, 10], [6, 10], [6, 16], [-6, 16]], "sigma0_db": -15.0},
         {"id": "d", "kind": "canonical", "shape": "dihedral", "position_m": [0.0, -12.0, 0.0], "dims_m": [1.0, 1.0],
          "orientation_deg": 10.0}]
    cfg = geom0_config("X", targets=t, grid_cells=(110, 30), products=("slc",), extra={"platform": {"n_pulses": 96}})
    runs = run_channels(cfg, ("VV",), tmp_path)
    md = json.loads(runs["VV"][0].bundle.metadata_path.read_text(encoding="utf-8"))
    assert validate_metadata(md)
    assert md["polarization"] == {"channel": "VV", "basis": "BSA"}
    for k in ("polarization_basis", "surface_scattering", "dielectric", "sigma0_db_polarization"):
        assert k in md["model_assumptions"], k
    assert md["model_assumptions"]["dielectric"] == "dielectric: hallikainen1985"
    with pytest.raises(ConfigError) as ei:
        validate_config(geom0_config("X", extra={"radar": {"polarization": "RR"}}))
    assert ei.value.violated_rule == "invalid_choice"
    pt = [{"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0,
           "scattering_matrix": [[[1, 0], [0, 0]], [[0, 0], [1, 0]]]}]
    with pytest.raises(ConfigError) as ei:
        validate_config(geom0_config("X", targets=pt))
    assert (ei.value.key, ei.value.violated_rule) == ("radar.polarization", "missing_required")


@pytest.mark.slow
def test_p0_and_p13_configs_match_recorded_hashes():
    """Given the P0 reference configs (5) and the P1-3 acceptance scenes (6), When run after the P1-2 change,
    Then the product hashes equal the records. On a GPU host this is the device-fingerprinted pre-check
    (evidence_pack/p1_scattering/regression_hashes_gpu.json); the CPU record check (~2 h) runs before closing
    P1-2 with `regression_check.py check --backend cpu`."""
    sys.path.insert(0, str(EVIDENCE))
    import regression_check
    rc = regression_check.check("gpu" if backend() == "gpu" else "cpu")
    assert rc == 0
