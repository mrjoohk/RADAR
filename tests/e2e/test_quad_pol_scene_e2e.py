"""REQ-029 E2E / UF-08-29, UF-08-30: quad-pol scene of canonical targets and a SOIL0 SPM surface; Pauli separation."""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integration"))
from p12_support import face, pol_metrics, record, run_channels  # noqa: E402
from test_canonical_polarimetry_integration import AZ, GR, canonical_config, canonical_targets  # noqa: E402


@pytest.mark.slow
def test_quad_pol_scene_pauli_separation(tmp_path):
    """Given the trihedral and the two dihedrals of the canonical test plus a SOIL0 SPM flat surface away from
    them, When HH/HV/VH/VV run and the Pauli components are formed, Then |hh - vv|^2 / |hh + vv|^2 <= -30 dB at
    the trihedral, |hh + vv|^2 / |hh - vv|^2 <= -30 dB at the psi = 0 dihedral, and over the surface's
    independent cells |hh + vv|^2 > |hh - vv|^2."""
    tg = canonical_targets()
    y0 = 42 * GR + 25.0
    tg.append(face("soil", -30.0, 30.0, y0, y0 + 30.0))
    half_rg, half_az = y0 + 32.0, 42 * AZ + 4
    runs = run_channels(canonical_config(tg, half_rg, half_az), ("HH", "HV", "VH", "VV"), tmp_path)
    pm = pol_metrics(runs, {"targets": ["tri", "dih0"], "regions": ["soil"], "metrics": ["pauli", "canonical"]},
                     tmp_path / "pol")
    record("canonical_polarimetry", "quad_pol_pauli", pm)
    tri, d0 = pm["targets"]["tri"]["pauli"], pm["targets"]["dih0"]["pauli"]
    assert 10 * math.log10(tri["even"] / tri["odd"]) <= -30.0, tri
    assert 10 * math.log10(d0["odd"] / d0["even"]) <= -30.0, d0
    surf = pm["regions"]["soil"]
    assert surf["n_cells"] >= 1000 and surf["pauli"]["odd"] > surf["pauli"]["even"], surf
