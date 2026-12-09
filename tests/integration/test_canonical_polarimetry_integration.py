"""REQ-029 / UF-03-01, UF-03-02, UF-03-18, UF-03-05, UF-08-05, UF-08-30: canonical and point-target scattering
matrices through the full chain (chip-interpolated complex peaks of the channel runs)."""
import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p12_support import backend, metrics, pol_metrics, record, run_channels  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.errors import ConfigError  # noqa: E402
from radarsim.scene import canonical_rcs  # noqa: E402
from radarsim.scenarios import geom0_config, resolution_units  # noqa: E402

FRAC = 1.0
_SL, GR, AZ = resolution_units("X", FRAC)
ALL = ("HH", "HV", "VH", "VV")


def canonical_targets():
    """Trihedral, dihedral psi = 0 and dihedral psi = 22.5 deg, >= 40 resolution units apart in range and azimuth."""
    da, dr = 42 * AZ, 42 * GR
    return [{"id": "tri", "kind": "canonical", "shape": "trihedral", "position_m": [0.0, 0.0, 0.0], "dims_m": [1.0]},
            {"id": "dih0", "kind": "canonical", "shape": "dihedral", "position_m": [da, dr, 0.0], "dims_m": [1.0, 1.0],
             "orientation_deg": 0.0},
            {"id": "dih22", "kind": "canonical", "shape": "dihedral", "position_m": [-da, -dr, 0.0],
             "dims_m": [1.0, 1.0], "orientation_deg": 22.5}]


def canonical_config(targets, half_rg, half_az, products=("slc",)):
    return geom0_config("X", targets=targets, aperture_fraction=FRAC, range_window="taylor", az_window="taylor",
                        products=products, grid_cells=(2 * half_rg / GR + 24, 2 * half_az / AZ + 24),
                        extra={"run": {"backend": backend()}})


def _phase_err(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


@pytest.mark.slow
def test_trihedral_and_dihedral_channel_ratios_and_phases(tmp_path):
    """Given a trihedral (a = 1 m), dihedrals (1 m x 1 m) at psi = 0 and 22.5 deg, X GEOM0, Taylor (5, -35 dB) in
    range and azimuth, noise off, When HH/HV/VH/VV run and the chip-interpolated complex peaks are read, Then the
    trihedral has HH/VV = 0 +- 0.1 dB, phase 0 +- 5 deg and HH RCS within 0.5 dB of canonical_rcs; the psi = 0
    dihedral has phase 180 +- 5 deg and HV <= HH - 40 dB; the psi = 22.5 dihedral has HV/HH = 0 +- 0.2 dB."""
    tg = canonical_targets()
    half_rg, half_az = 42 * GR + 4, 42 * AZ + 4
    runs = run_channels(canonical_config(tg, half_rg, half_az, ("slc", "sigma0_db")), ALL, tmp_path,
                        {"metrics": ["point_rcs"]})
    pm = pol_metrics(runs, {"targets": ["tri", "dih0", "dih22"], "metrics": ["canonical"]}, tmp_path / "pol")
    rcs = metrics(runs["HH"][0])["targets"]["tri"]["peak_rcs_dbsm"]
    want = 10 * math.log10(canonical_rcs("trihedral", [1.0], 9.65e9))
    record("canonical_polarimetry", "canonical_targets", {"pol": pm, "tri_hh_rcs_dbsm": rcs, "canonical_rcs_dbsm": want})
    tri, d0, d22 = (pm["targets"][k] for k in ("tri", "dih0", "dih22"))
    assert abs(tri["ratio_db"]["VV"]) <= 0.1, tri
    assert _phase_err(tri["copol_phase_deg"], 0.0) <= 5.0, tri
    assert abs(rcs - want) <= 0.5, (rcs, want)
    assert _phase_err(d0["copol_phase_deg"], 180.0) <= 5.0, d0
    for c in ("HV", "VH"):
        assert d0["zero_peak"][c] or d0["ratio_db"][c] <= -40.0, d0
        assert abs(d22["ratio_db"][c]) <= 0.2, d22


@pytest.mark.slow
def test_point_target_user_matrix_ratios_and_phases(tmp_path):
    """Given a point target with S = [[1, 0.5j], [0.5j, -0.5]], When the four channels run, Then the peak intensity
    ratios are within 0.1 dB of the |S_pq|^2 ratios and the inter-channel phases within 5 deg of the arg
    differences; [[1, 0.5j], [0.4j, -0.5]] is non_reciprocal and orientation_deg on a trihedral unknown_key."""
    S = [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.5], [-0.5, 0.0]]]
    pt = [{"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 10.0, "scattering_matrix": S}]
    runs = run_channels(canonical_config(pt, 10.0, 10.0), ALL, tmp_path)
    pm = pol_metrics(runs, {"targets": ["p"], "metrics": ["canonical"]}, tmp_path / "pol")
    ent = pm["targets"]["p"]
    record("canonical_polarimetry", "point_user_matrix", ent)
    for c in ALL:
        assert abs(ent["ratio_db"][c] - ent["predicted_ratio_db"][c]) <= 0.1, (c, ent)
    want_phase = {"HH": 0.0, "HV": 90.0, "VH": 90.0, "VV": 180.0}
    for c in ALL:
        assert _phase_err(ent["phase_deg_vs_reference"][c], want_phase[c]) <= 5.0, (c, ent)
    bad = [{**pt[0], "scattering_matrix": [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.4], [-0.5, 0.0]]]}]
    with pytest.raises(ConfigError) as ei:
        validate_config(geom0_config("X", targets=bad, extra={"radar": {"polarization": "HH"}}))
    assert ei.value.violated_rule == "non_reciprocal"
    tri = [{"id": "t", "kind": "canonical", "shape": "trihedral", "position_m": [0.0, 0.0, 0.0], "dims_m": [1.0],
            "orientation_deg": 5.0}]
    with pytest.raises(ConfigError) as ei:
        validate_config(geom0_config("X", targets=tri, extra={"radar": {"polarization": "HH"}}))
    assert ei.value.violated_rule == "unknown_key"
    json.dumps(pm)
