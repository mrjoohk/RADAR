"""REQ-030 / UF-03-15, UF-03-17, UF-08-20, UF-08-27, UF-08-28, UF-08-12, UF-08-30: azimuth-sloped faces shift the
polarization orientation angle (Lee et al. 2000) and the radar-basis channel sigma0."""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p12_support import backend, metrics, pol_metrics, record, run_channels, slope_face  # noqa: E402

from radarsim.scenarios import geom0_config, resolution_units  # noqa: E402

FRAC = 1.0
_SL, GR, AZ = resolution_units("X", FRAC)
OMEGAS = (0.0, 10.0, 20.0)
HALF = 14.0


@pytest.fixture(scope="module")
def sloped(tmp_path_factory):
    """SOIL0 SPM faces with omega in {0, 10, 20} deg, eta = 0, X GEOM0 (look 45), noise off; HH, HV, VV runs."""
    tmp = tmp_path_factory.mktemp("orient")
    faces = [slope_face(f"w{int(o)}", o, HALF, HALF, center=(x, 0.0, 0.0)) for o, x in zip(OMEGAS, (-45.0, 0.0, 45.0))]
    cfg = geom0_config("X", targets=faces, aperture_fraction=FRAC, products=("slc", "beta0_db", "sigma0_db"),
                       grid_cells=(2 * HALF / GR + 30, (90 + 2 * HALF) / AZ + 30),
                       extra={"run": {"backend": backend()}})
    runs = run_channels(cfg, ("HH", "HV", "VV"), tmp, {"metrics": ["face_radiometry"]})
    pm = pol_metrics(runs, {"regions": [f["id"] for f in faces], "metrics": ["orientation", "channel_ratio"]},
                     tmp / "pol")
    return runs, pm


def _lee_deg(omega):
    return math.degrees(math.atan2(math.tan(math.radians(omega)), math.sin(math.radians(45.0))))


@pytest.mark.slow
def test_orientation_angle_vs_lee_and_hv_ratio(sloped):
    """Then |theta_or_hat| is within 2 deg of Lee 2000 (0, 14.0, 27.2 deg) with >= 2000 cells per face, and the
    omega = 20 deg HV/VV is within 0.5 dB of the rotated SPM prediction."""
    _runs, pm = sloped
    record("orientation_angle", "orientation_and_hv_ratio", pm)
    for o in OMEGAS:
        reg = pm["regions"][f"w{int(o)}"]
        assert reg["n_cells"] >= 2000, (o, reg["n_cells"])
        ori = reg["orientation"]
        assert abs(abs(ori["theta_or_deg"]) - _lee_deg(o)) <= 2.0, (o, ori)
        assert abs(ori["predicted_theta_or_deg"] - _lee_deg(o)) <= 0.5, (o, ori)
    r20 = pm["regions"]["w20"]
    assert abs(r20["ratio_db"]["HV/VV"] - r20["predicted_ratio_db"]["HV/VV"]) <= 0.5, r20


@pytest.mark.slow
def test_tilted_face_vv_beta0_vs_rotated_prediction(sloped):
    """Then each face's VV beta0 mean (REQ-014 projection, 3 units inside) is within 0.5 dB of
    sigma0_vv,radar / |n . n_sp|, and at omega = 20 deg the rotated VV is about 1 dB below the local VV."""
    runs, pm = sloped
    faces = metrics(runs["VV"][0])["faces"]
    record("orientation_angle", "vv_beta0_faces", faces)
    for o in OMEGAS:
        f = faces[f"w{int(o)}"]
        assert abs(f["beta0_mean_db"] - f["predicted_beta0_db"]) <= 0.5, (o, f)
    # the rotation lowers VV relative to the face without azimuth slope
    assert pm["regions"]["w20"]["predicted_sigma0_db"]["VV"] < pm["regions"]["w0"]["predicted_sigma0_db"]["VV"]


@pytest.mark.slow
def test_flat_face_no_cross_pol_and_zero_orientation(sloped):
    """Then on the omega = 0 face sigma0_hv <= sigma0_vv - 40 dB and the folded |theta_or_hat| <= 2 deg."""
    _runs, pm = sloped
    reg = pm["regions"]["w0"]
    hv = reg["sigma0_db"]["HV"]
    assert hv is None or hv <= reg["sigma0_db"]["VV"] - 40.0, reg
    assert abs(reg["orientation"]["theta_or_deg"]) <= 2.0, reg
