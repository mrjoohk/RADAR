"""IF-08 image-effect predictions (UF-08-52) and the metrics block guard rails (UF-08-55)."""
import math

import numpy as np
import pytest

from radarsim.errors import EvaluationError
from radarsim.evaluation import atmosphere_eval as E
from radarsim.evaluation import atmosphere_ref as R

FRAME = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}


def _track(n=201, y=5000.0, z=5000.0, v=100.0, prf=300.0):
    t = (np.arange(n) - (n - 1) / 2) / prf
    pos = np.column_stack([v * t, np.full(n, y), np.full(n, z)])
    return pos, np.tile([v, 0.0, 0.0], (n, 1))


def _prm(refr=True, gases=False, rain=None, channel=None):
    return {"refractivity": {"surface_n": 315.0, "scale_height_m": 7350.0} if refr else None,
            "rho0_gm3": 7.5 if gases else None, "rain": rain, "f_ghz": 9.65, "frame": dict(FRAME),
            "height_def": "flat", "channel": channel}


def test_shift_prediction_matches_flat_broadside_analytic():
    """Broadside, flat world: the image moves along the ground-range direction by about dL / sin(theta_i) (dL = mean
    one-leg excess path), and not in azimuth."""
    pos, vel = _track()
    x = np.zeros(3)
    y = E.predict_shift(pos, vel, x, 0.0, _prm())
    pc, vc = E.aperture_centre(pos, vel, x)
    L = E.legs(pc, vc, x, _prm())
    dl = 0.5 * float(L["dL_tx"][0] + L["dL_rx"][0])
    r = float(np.linalg.norm(pc - x))
    # exact geometry: |pc - y| = r + dl on the z = 0 plane, y on the x = 0 line
    want_y = -(math.sqrt((r + dl) ** 2 - 5000.0 ** 2) - 5000.0)
    assert abs(y[0]) < 1e-6 and y[1] == pytest.approx(want_y, abs=1e-6) and y[2] == 0.0
    assert abs(-y[1] - dl / math.sin(math.radians(45.0))) < 2e-3          # small-angle view of the same shift


def test_peak_ratio_equals_round_trip_attenuation():
    pos, vel = _track()
    rain = {"rate_mm_h": 10.0, "height_m": 3000.0}
    x = np.zeros(3)
    pr = E.peak_ratio_db(pos, vel, x, _prm(False, True, rain, "HV"))
    pc, vc = E.aperture_centre(pos, vel, x)
    hh = E.legs(pc, vc, x, _prm(False, True, rain), "HH")
    vv = E.legs(pc, vc, x, _prm(False, True, rain), "VV")
    assert pr == pytest.approx(-float(vv["A_tx"][0] + hh["A_rx"][0]), rel=1e-12)       # V transmits, H receives
    assert -pr == pytest.approx(1.533 + 0.0996, abs=0.01)                               # ATM1 HV, source check


def test_sigma0_bias_is_mask_mean_of_cell_attenuation():
    pos, vel = _track(601)
    cells = np.array([[x, y, 0.0] for x in np.linspace(-50, 50, 11) for y in np.linspace(-200, 200, 11)])
    prm = _prm(False, True)
    b = E.sigma0_bias_db(pos, vel, cells, prm)
    each = [-sum(float(v[0]) for k, v in E.legs(*E.aperture_centre(pos, vel, c), c, prm).items() if k[0] == "A")
            for c in cells[::30]]
    assert min(each) - 1e-9 <= b <= max(each) + 1e-9 and b == pytest.approx(-0.0996, abs=0.01)
    with pytest.raises(EvaluationError, match="too few"):
        E.sigma0_bias_db(pos, vel, cells[:50], prm)


def test_prediction_errors_without_atmosphere_metadata():
    with pytest.raises(EvaluationError, match="no atmosphere"):
        E.params_of({"platform": {"frame": FRAME}})
    pos, vel = _track()
    with pytest.raises(EvaluationError, match="zero-Doppler"):
        E.aperture_centre(pos, vel, np.array([1e5, 0.0, 0.0]))
    # without refractivity the image does not move
    y = E.predict_shift(pos, vel, np.zeros(3), 0.0, _prm(False, True))
    assert np.max(np.abs(y)) < 1e-9


def test_p22_metrics_skipped_without_atmosphere_metadata_or_pair():
    """Guard rail of UF-08-55: no metadata.atmosphere -> EvaluationError from the parameters; no pair run -> no
    peak ratio in the record."""
    with pytest.raises(EvaluationError, match="no atmosphere"):
        E.p22_metrics({"platform": {"frame": FRAME}, "imaging": {}}, {}, [], None, None, (1.0, 1.0), (0, -1), (1, 0))
    # a synthetic compensated image with a sinc peak at the origin: the record has no ratio without the pair run
    n, d = 129, 0.1
    ax = (np.arange(n) - n // 2) * d
    slc = (np.sinc(ax / 0.25)[:, None] * np.sinc(ax / 0.25)[None, :]).astype(np.complex64)
    md = {"platform": {"frame": FRAME}, "config_values": {},
          "atmosphere": {"params": {"gases": {"rho0_gm3": 7.5}}, "f_c_hz": 9.65e9, "compensation": True},
          "imaging": {"grid": {"origin_m": [ax[0], ax[0]], "spacing_m": [d, d], "size": [n, n], "z_m": 0.0}}}

    class Target:
        id, nominal_pos_m = "p0", np.zeros(3)
    out = E.p22_metrics(md, {"slc": slc}, [Target()], None, None, (0.25, 0.25), (0.0, -1.0), (1.0, 0.0))
    rec = out["targets"][0]
    assert out["compensation"] and "peak_ratio_db" not in rec
    assert abs(rec["peak_offset_px"]["range"]) < 0.05 and abs(rec["peak_offset_px"]["azimuth"]) < 0.05
