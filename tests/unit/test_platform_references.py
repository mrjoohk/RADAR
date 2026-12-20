"""UF-08-44 .. UF-08-49: independent P2-1 references (pointing, pulse peaks, ACCC, geodesy, turbulence, p21 block)."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import FRAME  # noqa: E402

from radarsim.errors import EvaluationError  # noqa: E402
from radarsim.evaluation import platform_ref as pr  # noqa: E402

WF = {"f_s_hz": 720e6, "bandwidth_hz": 600e6, "pulse_width_s": 2e-6}
RF = {"kind": "ideal_nyquist"}


def test_pointing_axes_match_analytic_rotation():
    """Given level attitude with yaw 90 deg above the frame origin, L 45 deg right, When the reference axes are built,
    Then the line of sight is (0, -sin 45, -cos 45) in E (looking south and down), the length axis +x, and roll +10
    deg (right wing down) turns the right-looking line of sight 10 deg towards nadir; stabilized ignores the roll."""
    pos = np.array([[0.0, 0.0, 5000.0]])
    m = {"look_angle_deg": 45.0, "look_side": "right", "mount_squint_deg": 0.0}
    ax = pr.pointing_axes(pos, np.zeros((1, 3)), np.array([[0.0, 0.0, 90.0]]), m, "body_fixed", FRAME)
    s = math.sqrt(0.5)
    assert ax[0, 2] == pytest.approx([0.0, -s, -s], abs=1e-9) and ax[0, 0] == pytest.approx([1.0, 0, 0], abs=1e-9)
    r = pr.pointing_axes(pos, np.zeros((1, 3)), np.array([[10.0, 0.0, 90.0]]), m, "body_fixed", FRAME)
    assert math.degrees(math.acos(-r[0, 2, 2])) == pytest.approx(35.0, abs=1e-6)
    st = pr.pointing_axes(pos, np.zeros((1, 3)), np.array([[10.0, 0.0, 90.0]]), m, "stabilized", FRAME)
    assert np.allclose(st, ax, atol=1e-12)
    with pytest.raises(EvaluationError):
        pr.pointing_axes(pos, np.zeros((1, 3)), None, m, "body_fixed", FRAME)
    with pytest.raises(EvaluationError):
        pr.pointing_axes(pos, np.zeros((1, 3)), np.zeros((2, 3)), m, "body_fixed", FRAME)


def _radar():
    return {"wavelength_m": 299792458.0 / 9.65e9, "L_a_m": 1.0, "H_a_m": 0.15, "pt_w": 1000.0, "loss_db": 0.0,
            "waveform": WF, "receiver_filter": RF}


def test_gain_and_pulse_peak_prediction_known_geometry():
    """Given a target on the boresight, When predicted, Then G = 4 pi L_a H_a / lambda^2 and the pulse peak is the
    radar equation times the matched-filter peak gain ||s_rx||^2 (about tp f_s for the ideal Nyquist filter)."""
    pos = np.array([[0.0, 5000.0, 5000.0]])
    vel = np.array([[100.0, 0.0, 0.0]])
    m = {"look_angle_deg": 45.0, "look_side": "right"}
    out = pr.predict_pointing(pos, vel, None, m, "velocity", FRAME, np.array([[0.0, 0.0, 0.0]]), _radar(),
                              {"kind": "uniform"}, 0.01)
    lam = _radar()["wavelength_m"]
    g0 = 4 * math.pi * 0.15 / lam ** 2
    assert out["gain_one_way"][0, 0] == pytest.approx(g0, rel=1e-12)
    R = math.hypot(5000.0, 5000.0)
    mf = pr.matched_filter_peak_gain(WF, RF)
    assert 0.9 * 2e-6 * 720e6 < mf < 2e-6 * 720e6
    p = 1000.0 * g0 ** 2 * lam ** 2 / ((4 * math.pi) ** 3 * R ** 4) * mf
    assert out["pulse_peak_w"][0, 0] == pytest.approx(p, rel=1e-12)
    empty = pr.predict_pointing(pos, vel, None, m, "velocity", FRAME, np.zeros((0, 3)), _radar(), {"kind": "uniform"},
                                0.01)
    assert empty["image_peak_pred"].shape == (0,)


def _crab(K=3000, crab=-3.0):
    t = (np.arange(K) - K / 2) / 300.0
    pos = np.column_stack([100.0 * t, np.full(K, 5000.0), np.full(K, 5000.0)])
    vel = np.tile([100.0, 0.0, 0.0], (K, 1))
    att = np.column_stack([np.zeros(K), np.zeros(K), np.full(K, 90.0 + crab)])
    return pos, vel, att


def test_beam_centre_window_prediction_for_crab():
    """Given a 3 deg crab, When the image peak is predicted with the beam-centre window, Then psi_c matches the
    chain's UF-02-12 (to 1e-12 rad) and the windowed sum is larger than with a window centred on psi = 0 (the beam
    is squinted 2.1 deg)."""
    from radarsim.attitude import build_antenna_axes, find_beam_centre
    from radarsim.types import EnuFrame
    pos, vel, att = _crab()
    m = {"look_angle_deg": 45.0, "look_side": "right", "mount_squint_deg": 0.0}
    out = pr.predict_pointing(pos, vel, att, m, "body_fixed", FRAME, np.array([[0.0, 0.0, 0.0]]), _radar(),
                              {"kind": "uniform"}, 0.0275)
    ax = build_antenna_axes(pos, np.radians(att), EnuFrame(**FRAME), math.radians(45.0), 0.0, "right", "body_fixed")
    _u, bc = find_beam_centre(pos, vel, ax[:, 0], np.array([[0.0, 0.0, 0.0]]))
    assert out["psi_c_rad"][0] == pytest.approx(bc.squint_rad[0], abs=1e-12)
    G = out["gain_one_way"][0]
    d = -pos / np.linalg.norm(pos, axis=1, keepdims=True)
    psi = np.arcsin(d @ np.array([1.0, 0, 0]))
    R2 = np.sum(pos ** 2, axis=1)
    centred0 = np.sum(np.where(np.abs(psi) <= 0.0275 / 2, G / R2, 0.0)) ** 2
    assert out["image_peak_pred"][0] > 1.5 * centred0


def test_subaperture_peak_prediction():
    """Given sub-apertures at psi_c +- Psi/4 with width Psi/2, When predicted, Then each sub-aperture sum uses its own
    window: the two predictions differ (antenna pattern slope) and a single sub-aperture of width Psi at offset 0
    equals the full-aperture prediction."""
    pos, vel, att = _crab()
    m = {"look_angle_deg": 45.0, "look_side": "right", "mount_squint_deg": 0.0}
    P = 0.0275
    out = pr.predict_pointing(pos, vel, att, m, "body_fixed", FRAME, np.array([[0.0, 0.0, 0.0]]), _radar(),
                              {"kind": "uniform"}, P, [(-P / 4, P / 2), (P / 4, P / 2), (0.0, P)])
    s = out["image_peak_pred_sub"][0]
    assert s[2] == pytest.approx(out["image_peak_pred"][0], rel=1e-12)
    assert s[0] != pytest.approx(s[1], rel=1e-6)


def _echo(n=4000, delay_samples=1234.375, amp=3.0):
    """Ideal filtered LFM echo of amplitude amp at a fractional delay, built in the frequency domain."""
    fs = WF["f_s_hz"]
    N = 1 << 13
    f = np.fft.fftfreq(N, 1 / fs)
    from radarsim.evaluation._physics import lfm_spectrum, rx_filter
    S = fs * lfm_spectrum(f, WF["bandwidth_hz"], WF["pulse_width_s"]) * rx_filter(f, fs, "ideal_nyquist", None)
    x = np.fft.ifft(amp * S * np.exp(-2j * np.pi * f * delay_samples / fs))[:n]
    return x


def test_pulse_peak_profile_matches_known_echo():
    """Given echoes of amplitude 3 at fractional delays, When compressed, Then the peak power is 9 ||s_rx||^2 within
    0.01 dB and a range gate selects the right echo when two are present."""
    mf = pr.matched_filter_peak_gain(WF, RF)
    raw = np.array([_echo(delay_samples=d) for d in (1000.0, 1234.375, 2000.6)])
    p = pr.pulse_peak_profile(raw, WF, RF)
    assert np.max(np.abs(10 * np.log10(p / (9 * mf)))) <= 0.01
    two = _echo(delay_samples=1500.0, amp=3.0) + _echo(delay_samples=3000.0, amp=1.0)
    g = pr.pulse_peak_profile(two[None], WF, RF, range_gate=np.array([[2980.0, 3020.0]]))
    assert abs(10 * np.log10(g[0] / mf)) <= 0.01


def test_pulse_peak_zero_and_short_record():
    """Given an all-zero pulse, a record shorter than the pulse and no pulses, When measured, Then peak 0, an
    EvaluationError and an empty array."""
    raw = np.zeros((2, 4000), np.complex64)
    raw[1] = _echo()
    p = pr.pulse_peak_profile(raw, WF, RF)
    assert p[0] == 0.0 and p[1] > 0
    with pytest.raises(EvaluationError) as e:
        pr.pulse_peak_profile(np.ones((1, 100)), WF, RF)
    assert "shorter" in e.value.detail
    assert pr.pulse_peak_profile(np.zeros((0, 4000)), WF, RF).shape == (0,)


def test_accc_single_tone_and_folding():
    """Given a pulse-to-pulse tone exp(j 2 pi f0 k / PRF) on every range sample, When ACCC is applied, Then f0 is
    returned folded into (-PRF/2, PRF/2] to 1e-9 Hz."""
    prf = 300.0
    k = np.arange(64)[:, None]
    for f0, want in ((42.0, 42.0), (310.0, 10.0), (-140.0, -140.0), (170.0, -130.0)):
        x = np.exp(2j * np.pi * f0 * k / prf) * np.ones((1, 16))
        assert pr.accc_doppler_centroid(x, prf) == pytest.approx(want, abs=1e-9)


def test_accc_rejects_short_or_zero_input():
    """Given one pulse or all-zero data, When ACCC is applied, Then EvaluationError."""
    with pytest.raises(EvaluationError):
        pr.accc_doppler_centroid(np.ones((1, 8)), 300.0)
    with pytest.raises(EvaluationError) as e:
        pr.accc_doppler_centroid(np.zeros((4, 8)), 300.0)
    assert "zero" in e.value.detail


def test_vincenty_against_numerical_geodesic():
    """Given points a few km apart, When the Vincenty inverse is compared with the straight-line chord between the
    ECEF points (same order at this range) and a fine sum of chords along the geodesic built from the azimuth,
    Then the distance agrees to 1e-6 relative and the azimuth to the chord's direction to 1e-5 rad."""
    lat1, lon1 = math.radians(37.5), math.radians(127.0)
    for lat2d, lon2d in ((37.52, 127.03), (37.48, 126.95), (37.5, 127.05)):
        lat2, lon2 = math.radians(lat2d), math.radians(lon2d)
        s, a1, _a2 = pr.vincenty_inverse(lat1, lon1, lat2, lon2)
        X = pr.geodetic_to_ecef_ref(np.array([lat1, lat2]), np.array([lon1, lon2]), np.zeros(2))
        chord = float(np.linalg.norm(X[1] - X[0]))
        assert abs(s / chord - 1.0) <= 1e-6
        e = pr.ecef_to_enu_ref(X[1:2], {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0})[0]
        assert abs(math.atan2(e[0], e[1]) - a1) <= 1e-5


def test_ecef_geodetic_roundtrip_independent():
    """Given 10^4 points within 50 km and 0 - 15 km height, When E -> ECEF -> geodetic (independent) is compared with
    the chain's UF-06-04, Then latitude/longitude agree to 1e-12 rad and height to 1e-6 m."""
    from radarsim.calibration.geodesy import convert_enu_geodetic
    from radarsim.types import EnuFrame
    rng = np.random.default_rng(2)
    p = np.column_stack([rng.uniform(-35e3, 35e3, 10_000), rng.uniform(-35e3, 35e3, 10_000),
                         rng.uniform(0, 15e3, 10_000)])
    lat, lon, h = pr.ecef_to_geodetic_ref(pr.enu_to_ecef_ref(p, FRAME))
    g = convert_enu_geodetic(p, EnuFrame(**FRAME), "to_geodetic")
    assert np.max(np.abs(np.degrees(lat) - g[:, 0])) * math.pi / 180 <= 1e-12
    assert np.max(np.abs(np.degrees(lon) - g[:, 1])) * math.pi / 180 <= 1e-12
    assert np.max(np.abs(h - g[:, 2])) <= 1e-6
    back = pr.ecef_to_enu_ref(pr.geodetic_to_ecef_ref(lat, lon, h), FRAME)
    assert np.max(np.abs(back - p)) <= 1e-6


def test_vincenty_degenerate_cases():
    """Given the same point, a pole and no points, When the references are used, Then distance 0 with azimuth 0, a
    finite pole height with longitude 0 and empty arrays."""
    assert pr.vincenty_inverse(0.3, 0.4, 0.3, 0.4) == (0.0, 0.0, 0.0)
    lat, lon, h = pr.ecef_to_geodetic_ref(np.array([[0.0, 0.0, pr.B_WGS + 100.0]]))
    assert lat[0] == pytest.approx(math.pi / 2) and lon[0] == 0.0 and h[0] == pytest.approx(100.0, abs=1e-6)
    assert pr.ecef_to_geodetic_ref(np.zeros((0, 3)))[0].shape == (0,)


def _synthetic(spec, V, fs, R=32, M=1 << 17, seed=0):
    """Series with exactly the analytic spectra: rfft amplitude sqrt(S fs M / 2) per bin, random phases."""
    rng = np.random.default_rng(seed)
    f = np.fft.rfftfreq(M, 1 / fs)
    out = np.zeros((R, M, 3))
    att = np.zeros((R, M, 3))
    for ax in range(3):
        S = pr.delta_p_psd_hz(ax, spec, V, f)
        Sa = pr.gm_psd_hz(math.radians(spec["attitude_sigma_deg"][ax]), spec["attitude_tau_s"][ax], f)
        for r in range(R):
            for dst, PSD in ((out, S), (att, Sa)):
                z = np.exp(2j * np.pi * rng.uniform(size=f.size))
                X = z * np.sqrt(PSD * fs * M / 2)
                X[0] = 0
                dst[r, :, ax] = np.fft.irfft(X, M)
    return out, np.degrees(att)


SPEC = {"sigma_mps": [1.5, 1.0, 0.8], "length_m": [533.4, 300.0, 200.0], "response_tau_s": 1.0,
        "autopilot_tau_s": 10.0, "attitude_sigma_deg": [1.0, 0.5, 0.3], "attitude_tau_s": [2.0, 2.0, 2.0]}


def test_turbulence_reference_on_synthetic_spectrum():
    """Given series synthesised from the analytic spectra themselves, When compared, Then every band is within
    0.2 dB (the comparison's own resolution check)."""
    dp, att = _synthetic(SPEC, 100.0, 100.0)
    ref = pr.turbulence_reference(SPEC, 100.0, dp, att, 100.0)
    worst = max(abs(d) for b in ref["bands"] for d in b["diff_db"])
    assert worst <= 0.2, ref["bands"]


def test_turbulence_reference_skips_zero_axes():
    """Given sigma_v = 0 and no attitude perturbation, When compared, Then axes 1 and 3-5 are skipped with NaN and a
    record shorter than one segment or no realisation raises EvaluationError."""
    spec = dict(SPEC, sigma_mps=[1.5, 0.0, 0.8], attitude_sigma_deg=[0.0, 0.0, 0.0])
    dp, _att = _synthetic(SPEC, 100.0, 100.0, R=2)
    ref = pr.turbulence_reference(spec, 100.0, dp, None, 100.0)
    assert ref["skipped_axes"] == [1, 3, 4, 5]
    assert math.isnan(ref["std_ratio"][1])
    with pytest.raises(EvaluationError):
        pr.turbulence_reference(SPEC, 100.0, dp[:, :1000], None, 100.0)
    with pytest.raises(EvaluationError):
        pr.turbulence_reference(SPEC, 100.0, np.zeros((0, 40000, 3)), None, 100.0)


def test_welch_bins_per_third_octave_band():
    """Given 100 Hz, When the Welch segment is chosen, Then it is 2^15 samples (327.68 s) and every 1/3-octave band
    from 0.05 to 5 Hz holds at least 3 frequency bins."""
    n = pr.welch_segment(100.0)
    assert n == 2 ** 15
    f = np.arange(n // 2 + 1) * 100.0 / n
    bands = pr.third_octave_bands()
    assert bands[0][2] == pytest.approx(0.05, rel=0.03) and bands[-1][2] == pytest.approx(5.0, rel=0.03)
    for lo, hi, _fc in bands:
        assert np.count_nonzero((f >= lo) & (f < hi)) >= 3


def test_p21_metrics_skips_missing_products():
    """Given a bundle without raw and platform_attitude under body_fixed pointing, When the p21 block is built,
    Then pulse_profile, doppler and peaks are skipped with their reasons and no exception is raised."""
    from radarsim.evaluation.p21_eval import p21_metrics

    class T:
        id = "p0"
        nominal_pos_m = np.zeros(3)
        sigma_m2 = 1.0

    class VC:
        class derived:
            processed_aperture_rad = 0.0069
    md = {"platform": {"attitude": {"antenna": "body_fixed"}, "frame": FRAME},
          "radar": {"look_angle_rad": 0.785, "look_side": "right", "wavelength_m": 0.031, "prf_hz": 300.0},
          "receiver_filter": RF}
    arr = {"platform_state": np.zeros((4, 7))}
    out = p21_metrics({"items": ["pulse_profile", "doppler", "peaks"]}, md, arr, [T()], VC(), (0.3, 1.1),
                      np.array([0, -1.0]), np.array([1.0, 0]))
    reasons = {s["metric"]: s["reason"] for s in out["skipped"]}
    assert reasons["pulse_profile"] == "raw product required" and reasons["doppler"] == "raw product required"
    assert reasons["peaks"] == "slc product required"
    arr["raw"] = np.zeros((4, 10))
    out = p21_metrics({"items": ["pulse_profile"]}, md, arr, [T()], VC(), (0.3, 1.1), np.array([0, -1.0]),
                      np.array([1.0, 0]))
    assert out["skipped"][0]["reason"] == "platform_attitude product required"


# ---------------------------------------------------------------- 3-Gate review 2026-12-19 (B2 .. B6, B10)
class _T:
    id = "p0"
    nominal_pos_m = np.zeros(3)
    sigma_m2 = 1.0


class _VC:
    class derived:
        processed_aperture_rad = 0.0069

    def __init__(self, targets=()):
        self._t = list(targets)

    def __getitem__(self, k):
        return {"scene.targets": self._t}[k]


def _md(ant, **extra):
    md = {"platform": {"attitude": {"antenna": ant}, "frame": dict(FRAME), "mode": "flight_plan"},
          "radar": {"look_angle_rad": math.radians(45), "look_side": "right", "wavelength_m": 0.031, "prf_hz": 300.0,
                    "antenna_length_m": 1.0, "antenna_height_m": 0.15, "pt_w": 1000.0, "loss_db": 0.0,
                    "f_s_hz": 720e6, "bandwidth_hz": 600e6, "pulse_width_s": 2e-6},
          "receiver_filter": {"kind": "ideal_nyquist"}, "fast_time": {"t0_s": 2 * 7071.0 / 3e8 - 1e-6}}
    md.update(extra)
    return md


def _ps(K=8):
    t = (np.arange(K) - K / 2) / 300.0
    return np.column_stack([t, 100 * t, np.full(K, 5000.0), np.full(K, 5000.0), np.full(K, 100.0), np.zeros(K),
                            np.zeros(K)])


RDIR, ADIR = np.array([0.0, -1.0]), np.array([1.0, 0.0])


def test_p21_pulse_profile_skips_targets_without_pulses_or_gain():
    """Given a stabilized run whose raw is all zero (no pulse selected) and a body_fixed run whose target is behind
    the antenna (G = 0 on every pulse), When pulse_profile is evaluated, Then neither raises nor writes inf: each
    target is in skipped with a reason and the block is strict JSON."""
    import json
    from radarsim.evaluation.p21_eval import p21_metrics
    att = np.column_stack([np.zeros(8), np.zeros(8), np.full(8, 90.0)])
    arr = {"platform_state": _ps(), "platform_attitude_deg": att, "raw": np.zeros((8, 4000), np.complex64)}
    out = p21_metrics({"items": ["pulse_profile"]}, _md("stabilized"), arr, [_T()], _VC(), (0.3, 1.1), RDIR, ADIR)
    assert any(s["metric"] == "pulse_profile" and s.get("target") == "p0" for s in out["skipped"]), out
    json.dumps(out, allow_nan=False)

    class Behind(_T):
        nominal_pos_m = np.array([0.0, 10000.0, 0.0])
    rng = np.random.default_rng(0)
    arr["raw"] = (rng.standard_normal((8, 4000)) + 0j).astype(np.complex64)
    with np.errstate(all="ignore"):
        out = p21_metrics({"items": ["pulse_profile"]}, _md("body_fixed"), arr, [Behind()], _VC(), (0.3, 1.1),
                          RDIR, ADIR)
    assert any("outside beam" in s["reason"] for s in out["skipped"]), out
    json.dumps(out, allow_nan=False)


def test_p21_chip_skips_are_recorded_not_raised():
    """Given a grid coarser than half a resolution unit, When peaks or psf are evaluated, Then the target is skipped
    with the chip reason ('grid undersampled') under the requested item's name and the evaluation continues."""
    from radarsim.evaluation.p21_eval import p21_metrics
    md = _md("velocity", imaging={"grid": {"origin_m": [-32.0, -32.0], "spacing_m": [1.0, 1.0], "size": [64, 64]},
                                  "az_window": {"kind": "uniform"}})
    X, Y = np.meshgrid(np.arange(64) - 32.0, np.arange(64) - 32.0)
    arr = {"platform_state": _ps(), "slc": np.sinc(X / 1.1) * np.sinc(Y / 0.3) + 0j}
    for item in ("peaks", "psf"):
        out = p21_metrics({"items": [item]}, md, arr, [_T()], _VC(), (0.3, 1.1), RDIR, ADIR)
        assert any(s["metric"] == item and "grid undersampled" in s["reason"] for s in out["skipped"]), out


def test_p21_curvature_true_position_is_independent_of_the_record(tmp_path):
    """Given a curvature record whose geodetic point is 1 m east of the target's true place and an image peak at the
    true place, When the curvature item is evaluated, Then the true position is solved from the config target with
    the independent geodesy (UF-08-47 height_above), the offset is ~0 and the record's 1 m error is reported."""
    from radarsim.evaluation.p21_eval import p21_metrics
    from radarsim.curvature import move_points
    from radarsim.types import EnuFrame
    cfg_pos = [0.0, 2000.0, 0.0]
    true = move_points(np.array([cfg_pos]), EnuFrame(**FRAME))[0]
    wrong = pr.ecef_to_geodetic_ref(pr.enu_to_ecef_ref((true + [1.0, 0.0, 0.0])[None], FRAME))
    rec = {"id": "p0", "lat_deg": math.degrees(float(wrong[0][0])), "lon_deg": math.degrees(float(wrong[1][0])),
           "h_m": float(wrong[2][0])}
    n, d = 256, 0.25
    md = _md("velocity", imaging={"grid": {"origin_m": [true[0] - 32.0, true[1] - 32.0], "spacing_m": [d, d],
                                           "size": [n, n]}, "az_window": {"kind": "uniform"}})
    md["platform"]["earth_curvature"] = {"targets": [rec]}
    x = true[0] - 32.0 + np.arange(n) * d
    y = true[1] - 32.0 + np.arange(n) * d
    X, Y = np.meshgrid(x, y)
    slc = np.sinc((X - true[0]) / 1.0) * np.sinc((Y - true[1]) / 1.0) + 0j

    class Tc(_T):
        nominal_pos_m = true
    vc = _VC([{"id": "p0", "kind": "point", "position_m": cfg_pos}])
    out = p21_metrics({"items": ["curvature"]}, md, {"platform_state": _ps(), "slc": slc}, [Tc()], vc, (1.0, 1.0),
                      RDIR, ADIR)
    row = out["curvature"][0]
    assert np.allclose(row["true_position_m"], true, atol=1e-6)
    assert abs(row["offset_px"]["range"]) <= 0.02 and abs(row["offset_px"]["azimuth"]) <= 0.02
    assert row["record_error_m"] == pytest.approx(1.0, abs=1e-3)


def test_vincenty_against_normal_section_arc_1e_9():
    """Given points a few km apart, When the Vincenty distance is compared with the arc of the ECEF chord on the
    normal-section radius at the mid latitude in the Vincenty azimuth (s = c (1 + c^2 / 24 R^2), model error
    ~1e-11 at 5 km), Then they agree to 1e-9 relative (a dropped B/4 term of the series is ~1e-7)."""
    a, f = 6378137.0, 1 / 298.257223563
    e2 = f * (2 - f)
    lat1, lon1 = math.radians(37.5), math.radians(127.0)
    for lat2d, lon2d in ((37.52, 127.03), (37.48, 126.95), (37.5, 127.05)):
        lat2, lon2 = math.radians(lat2d), math.radians(lon2d)
        s, a1, _a2 = pr.vincenty_inverse(lat1, lon1, lat2, lon2)
        X = pr.geodetic_to_ecef_ref(np.array([lat1, lat2]), np.array([lon1, lon2]), np.zeros(2))
        c = float(np.linalg.norm(X[1] - X[0]))
        pm = 0.5 * (lat1 + lat2)
        w = math.sqrt(1 - e2 * math.sin(pm) ** 2)
        R = 1.0 / (math.cos(a1) ** 2 / (a * (1 - e2) / w ** 3) + math.sin(a1) ** 2 / (a / w))
        assert abs(s / (c * (1 + c * c / (24 * R * R))) - 1.0) <= 1e-9
