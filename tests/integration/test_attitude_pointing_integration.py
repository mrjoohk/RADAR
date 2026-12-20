"""REQ-053 / UF-02-06, UF-04-14, UF-05-08, UF-06-02, UF-07-02, UF-08-49: attitude pointing through the whole chain
(ATT0, ATT0S, CRAB0, CRAB0-D, CRAB0 sub-apertures, truncated aperture)."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import (att0_config, att0_npz, crab0_config, crab0_subaperture_config, crab0d_config,  # noqa: E402
                         record)

from radarsim.config import validate_config  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.testing import preferred_backend  # noqa: E402


def _metrics(r):
    return json.loads(r.metrics_path.read_text(encoding="utf-8"))


def _run(cfg, out, p21=None, metrics=("p21",), backend=None):
    opts = {"backend": backend or preferred_backend()}
    if p21 is not None or metrics:
        opts.update(evaluate=True, eval_spec={"metrics": list(metrics), "p21": p21})
    return run_scenario(cfg, output_dir=out, options=opts)


@pytest.mark.slow
def test_att0_pulse_peak_profile_matches_prediction(tmp_path):
    """Given ATT0 (external geodetic npz with roll/pitch/yaw motion, body_fixed), When raw is range-compressed and the
    point-target peak measured per pulse, Then it is within +-0.2 dB of the radar equation x two-way gain on every
    pulse whose predicted two-way gain is within 6 dB of the maximum."""
    npz = att0_npz(tmp_path / "att0.npz")
    r = _run(att0_config(npz, "body_fixed"), tmp_path / "r", {"items": ["pulse_profile"]})
    pp = _metrics(r)["p21"]["pulse_profile"][0]
    record("attitude", "att0_pulse_profile", pp)
    assert pp["n_pulses"] >= 300 and pp["max_abs_diff_db"] <= 0.2, pp


@pytest.mark.slow
def test_att0s_differs_from_body_fixed_prediction(tmp_path):
    """Given ATT0S (the same motion, stabilized antenna), When the pulse peaks are compared, Then they match the
    stabilized prediction within +-0.2 dB and differ from the body_fixed prediction with the same attitude by at
    least 1 dB on some pulse (the stabilisation is really applied)."""
    npz = att0_npz(tmp_path / "att0.npz")
    r = _run(att0_config(npz, "stabilized"), tmp_path / "r", {"items": ["pulse_profile"]})
    pp = _metrics(r)["p21"]["pulse_profile"][0]
    record("attitude", "att0s_pulse_profile", pp)
    assert pp["max_abs_diff_db"] <= 0.2, pp
    assert pp["contrast"]["mode"] == "body_fixed" and pp["contrast"]["max_abs_diff_db"] >= 1.0, pp


@pytest.mark.slow
def test_crab_peak_irw_intensity_and_doppler(tmp_path):
    """Given CRAB0 and its no-wind run, When imaged and the Doppler centroid measured by ACCC, Then both peaks are
    within 0.1 pixel of the true position, the azimuth IRW along the beam-centre line of sight is the theory +-2 %,
    the peak intensity ratio is the predicted ratio +-0.3 dB, the Doppler centroid is the prediction 2 v.d/lambda
    (folded) +-0.02 PRF and metadata.platform records the aperture."""
    spec = {"metrics": ["psf", "position", "p21"]}
    ref = run_scenario(crab0_config(False), output_dir=tmp_path / "nowind",
                       options={"backend": preferred_backend(), "evaluate": True,
                                "eval_spec": {**spec, "p21": {"items": ["peaks", "doppler"]}}})
    r = run_scenario(crab0_config(True), output_dir=tmp_path / "crab",
                     options={"backend": preferred_backend(), "evaluate": True,
                              "eval_spec": {**spec, "p21": {"items": ["peaks", "psf", "doppler"],
                                                            "reference_dir": str(ref.bundle.output_dir)}}})
    m, m0 = _metrics(r), _metrics(ref)
    p21 = m["p21"]
    pk = p21["peaks"][0]
    pk0 = m0["p21"]["peaks"][0]
    theory = m["targets"]["p0"]["theory"]["azimuth"]["irw_m"]
    psf = p21["psf"][0]
    rec = {"crab": pk, "nowind": pk0, "psf": psf, "theory_az_irw_m": theory, "doppler": p21["doppler"],
           "doppler_nowind": m0["p21"]["doppler"]}
    record("attitude", "crab0_peaks_doppler", rec)
    for p in (pk, pk0):
        assert abs(p["offset_px"]["range"]) <= 0.1 and abs(p["offset_px"]["azimuth"]) <= 0.1, p
    assert abs(psf["irw_az_m"] / theory - 1.0) <= 0.02, psf
    assert 1.9 < math.degrees(psf["psi_c_rad"]) < 2.3
    assert abs(pk["intensity_ratio_db"] - pk["predicted_ratio_db"]) <= 0.3, pk
    assert abs(p21["doppler"]["diff_prf"]) <= 0.02 and abs(m0["p21"]["doppler"]["diff_prf"]) <= 0.02, rec
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    assert md["platform"]["aperture"]["pulse_rule"] == "beam_centre"
    assert 1.9 < md["platform"]["aperture"]["psi_c_deg"]["grid_centre"] < 2.3


@pytest.mark.slow
def test_crab_uniform_surface_sigma0_matches_no_wind(tmp_path):
    """Given CRAB0-D (400 m x 400 m uniform surface) and its no-wind run, When calibrated, Then the mean sigma0 over
    the grid interior agrees within +-0.3 dB (K_cal follows the pointing and the beam-centre window) and the surface
    Doppler centroid is the prediction +-0.02 PRF."""
    out = {}
    for tag, wind in (("crab", True), ("nowind", False)):
        r = _run(crab0d_config(wind), tmp_path / tag, {"items": ["doppler"]})
        s = np.load(r.bundle.file("sigma0_db").path)
        ny, nx = s.shape
        inner = 10 ** (s[ny // 4:3 * ny // 4, nx // 4:3 * nx // 4] / 10)
        out[tag] = {"sigma0_mean_db": float(10 * np.log10(inner.mean())), "doppler": _metrics(r)["p21"]["doppler"]}
    record("attitude", "crab0d_sigma0_doppler", out)
    assert abs(out["crab"]["sigma0_mean_db"] - out["nowind"]["sigma0_mean_db"]) <= 0.3, out
    assert abs(out["crab"]["sigma0_mean_db"] + 10.0) <= 0.5, out
    assert abs(out["crab"]["doppler"]["diff_prf"]) <= 0.02, out


@pytest.mark.slow
def test_crab_subapertures_peaks_and_ratio(tmp_path):
    """Given CRAB0 with two sub-apertures at psi_c -+ Psi/4 (width Psi/2), When imaged, Then both sub-aperture peaks
    are within 0.1 pixel of the true position and their intensity ratio is the predicted ratio +-0.3 dB."""
    r = _run(crab0_subaperture_config(), tmp_path / "r", {"items": ["subapertures"]})
    sub = _metrics(r)["p21"]["subapertures"]
    record("attitude", "crab0_subapertures", sub)
    pos = [s for s in sub if "offset_px" in s]
    assert len(pos) == 2
    for s in pos:
        assert abs(s["offset_px"]["range"]) <= 0.1 and abs(s["offset_px"]["azimuth"]) <= 0.1, s
    ratio = next(s for s in sub if "ratio_db" in s)
    assert abs(ratio["ratio_db"] - ratio["predicted_ratio_db"]) <= 0.3, ratio


@pytest.mark.slow
def test_aperture_truncated_warning_only_when_shifted(tmp_path):
    """Given CRAB0 with the default pulses and with platform.t0_s moved by half the pulse span, When imaged, Then only
    the shifted run warns APERTURE_TRUNCATED, with an uncovered pixel fraction in (0, 1] and a minimum covered
    fraction in [0, 1)."""
    import re
    base = crab0_config(products=("raw", "slc"))
    d = validate_config(base).derived
    shifted = crab0_config(products=("raw", "slc"),
                           extra={"platform": {"t0_s": d.t0_pulse_s + 0.5 * d.n_pulses / 300.0,
                                               "n_pulses": d.n_pulses}})
    a = _run(base, tmp_path / "a", metrics=())
    b = _run(shifted, tmp_path / "b", metrics=())
    assert not any(c == "APERTURE_TRUNCATED" for c, _ in a.warnings)
    w = [dd for c, dd in b.warnings if c == "APERTURE_TRUNCATED"]
    record("attitude", "crab0_truncated_warning", {"default": a.warnings, "shifted": b.warnings})
    assert len(w) == 1
    u, mn = (float(x) for x in re.findall(r"[-+]?\d*\.\d+", w[0])[:2])
    assert 0.0 < u <= 1.0 and 0.0 <= mn < 1.0
