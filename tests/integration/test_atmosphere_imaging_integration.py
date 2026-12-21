"""REQ-057 (acceptance 3), REQ-059, REQ-060: the P2-2 atmosphere through raw synthesis, imaging, calibration and the
approximation budget, judged with the IF-08 independent references (UF-08-50 .. UF-08-55)."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import p22_support as s  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.curvature import move_points  # noqa: E402
from radarsim.evaluation import atmosphere_eval as E  # noqa: E402
from radarsim.evaluation import atmosphere_ref as R  # noqa: E402
from radarsim.evaluation.evaluate import load_bundle  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.trajectory import build_platform_state  # noqa: E402
from radarsim.types import EnuFrame  # noqa: E402

FRAME = EnuFrame(37.5, 127.0, 0.0)
RDIR, ADIR = (0.0, -1.0), (1.0, 0.0)               # GEOM0: ground range toward -y, azimuth +x


class _T:
    def __init__(self, tid, pos):
        self.id, self.nominal_pos_m = tid, np.asarray(pos, float)


def _targets(cfg):
    pts = np.array([t["position_m"] for t in cfg["scene"]["targets"]], float)
    if cfg["scene"].get("earth_curvature"):
        pts = move_points(pts, FRAME)
    return [_T(t["id"], p) for t, p in zip(cfg["scene"]["targets"], pts)]


def _run(cfg, d, name, backend=None):
    r = run_scenario(cfg, None, Path(d) / name, {"backend": backend or s.fast_backend(), "gpu_fallback": "forbid"})
    return load_bundle(r.bundle)


def _metrics(cfg, d, name, pair=None):
    md, arr = _run(cfg, d, name)
    vc = validate_config(cfg)
    ps = build_platform_state(vc, None)
    units = (vc.derived.ground_res_unit_m, vc.derived.az_res_unit_m)
    return E.p22_metrics(md, arr, _targets(cfg), ps.pos_m, ps.vel_mps, units, RDIR, ADIR, pair), md


@pytest.mark.slow
def test_atm0_atm0f_compensated_peaks_at_true_positions(tmp_path):
    """REQ-059 acceptance 1: ATM0 and ATM0F with compensation true put every target peak within 0.1 pixel of its
    true position."""
    rec = {}
    for name, mk in (("ATM0", s.atm0_config), ("ATM0F", s.atm0f_config)):
        m, md = _metrics(mk(True), tmp_path, name)
        assert md["atmosphere"]["compensation"] is True
        rec[name] = m["targets"]
        for t in m["targets"]:
            assert abs(t["measured_shift_px"]["range"]) <= 0.1 and abs(t["measured_shift_px"]["azimuth"]) <= 0.1, t
    s.record("imaging", "compensated_peaks", rec)


@pytest.mark.slow
def test_atm0_atm0f_uncompensated_shift_matches_prediction(tmp_path):
    """REQ-059 acceptance 2: with compensation false each peak moves as the IF-08 prediction (range and azimuth)
    within 0.1 pixel, and the ATM0 centre target moves >= 5 range pixels (the atmosphere is in the raw)."""
    rec = {}
    for name, mk in (("ATM0", s.atm0_config), ("ATM0F", s.atm0f_config)):
        m, _md = _metrics(mk(False), tmp_path, name)
        rec[name] = m["targets"]
        for t in m["targets"]:
            assert abs(t["peak_offset_px"]["range"]) <= 0.1 and abs(t["peak_offset_px"]["azimuth"]) <= 0.1, t
    centre = next(t for t in rec["ATM0"] if t["id"] == "centre")
    assert centre["measured_shift_px"]["range"] >= 5.0
    s.record("imaging", "uncompensated_shift", rec)


def _compress(raw, vc, n_fft):
    from radarsim.signal.echo import waveform_from_config
    S = waveform_from_config(vc).spectrum(n_fft)
    return np.fft.ifft(np.fft.fft(raw, n_fft, axis=1) * np.conj(S)[None, :], axis=1)


def _peak_values(rc, idx, half=24, up=16):
    """Complex value at the |.| peak of each pulse line near idx (FFT upsampled window)."""
    out = np.empty(rc.shape[0], complex)
    for k in range(rc.shape[0]):
        w = rc[k, idx - half: idx + half]
        W = np.fft.fft(w)
        n = w.size
        Z = np.zeros(n * up, complex)
        Z[: n // 2], Z[-n // 2:] = W[: n // 2], W[-n // 2:]
        z = np.fft.ifft(Z) * up
        out[k] = z[np.argmax(np.abs(z))]
    return out


@pytest.mark.slow
def test_atm0_phase_history_and_reference_excess_path(tmp_path):
    """REQ-057 acceptance 3: the origin target's per-pulse phase in the ATM0 raw differs from the vacuum raw by the
    IF-08 prediction -2 pi f_c (dL_tx + dL_rx)/c within 0.05 rad, and metadata.atmosphere's reference excess path
    is within 0.1 mm of the IF-08 integral."""
    from radarsim.constants import C0
    cfg = s.atm0_config(False, products=("raw",))
    vac = s.atm0_config(None, atmosphere=False, products=("raw",))
    md, arr = _run(cfg, tmp_path, "atm", "cpu")
    _md0, arr0 = _run(vac, tmp_path, "vac", "cpu")
    vc, vc0 = validate_config(cfg), validate_config(vac)
    ps = build_platform_state(vc, None)
    n_fft = 1 << int(math.ceil(math.log2(arr["raw"].shape[1] + vc.derived.n_rep)))
    x0 = np.zeros(3)
    R0 = np.linalg.norm(ps.pos_m - x0, axis=1)
    i_atm = int(round((2 * R0.mean() / C0 - md["fast_time"]["t0_s"]) * md["fast_time"]["f_s_hz"]))
    i_vac = int(round((2 * R0.mean() / C0 - _md0["fast_time"]["t0_s"]) * _md0["fast_time"]["f_s_hz"]))
    assert md["fast_time"]["t0_s"] == _md0["fast_time"]["t0_s"]      # same window start (far end extended only)
    rca = _compress(np.asarray(arr["raw"], complex), vc, n_fft)
    rcv = _compress(np.asarray(arr0["raw"], complex), vc0, n_fft)
    kmid = rcv.shape[0] // 2

    def locate(rc, i):          # the centre target's compressed peak on the middle pulse, within +-1500 samples
        lo = max(0, i - 1500)
        return lo + int(np.argmax(np.abs(rc[kmid, lo:i + 1500])))
    ca = _peak_values(rca, locate(rca, i_atm))
    cv = _peak_values(rcv, locate(rcv, i_vac))
    strong = np.abs(cv) > 0.1 * np.abs(cv).max()
    meas = np.angle(ca * np.conj(cv))
    pred = E.phase_history(ps.pos_m, ps.vel_mps, x0, E.params_of(md))
    err = np.angle(np.exp(1j * (meas - pred)))[strong]
    s.record("delay", "atm0_phase_history", {"max_abs_error_rad": float(np.max(np.abs(err))),
                                             "n_pulses": int(strong.sum()), "pred_mean_rad": float(pred.mean())})
    assert np.max(np.abs(err)) <= 0.05, np.max(np.abs(err))
    ref = md["atmosphere"]["reference"]
    k = ref["pulse_index"]
    L = E.legs(ps.pos_m[[k]], ps.vel_mps[[k]], np.array([ref["point_m"]]), E.params_of(md))
    assert abs(ref["excess_path_m"]["tx"] - float(L["dL_tx"][0])) <= 1e-4
    assert abs(ref["excess_path_m"]["rx"] - float(L["dL_rx"][0])) <= 1e-4


def _face_mean_db(sig_db, md, poly, margin_m):
    g = md["imaging"]["grid"]
    x = g["origin_m"][0] + np.arange(g["size"][0]) * g["spacing_m"][0]
    y = g["origin_m"][1] + np.arange(g["size"][1]) * g["spacing_m"][1]
    h = poly - margin_m
    mask = (np.abs(x)[None, :] <= h[0]) & (np.abs(y)[:, None] <= h[1])
    v = 10.0 ** (np.asarray(sig_db, float)[mask] / 10.0)
    return 10 * math.log10(v.mean()), mask, x, y


@pytest.mark.slow
def test_atm1s_sigma0_compensated_and_uncompensated(tmp_path):
    """REQ-059 acceptance 3 / 4: ATM1S (gases + rain, 400 m x 400 m sigma0 -10 dB surface), HH and VV: with
    compensation the face mean sigma0 (3 resolution units inside the edge) is within +-0.05 dB of the run without an
    atmosphere; without compensation its bias is within +-0.05 dB of the IF-08 prediction (mean of -(A_tx + A_rx))."""
    rec = {}
    for pol in ("HH", "VV"):
        vac = s.atm1s_config(pol, None, atmosphere=False)
        vc = validate_config(vac)
        margin = 3 * max(vc.derived.ground_res_unit_m, vc.derived.az_res_unit_m)
        md0, a0 = _run(vac, tmp_path, f"vac_{pol}")
        m0, mask, x, y = _face_mean_db(a0["sigma0_db"], md0, np.array([200.0, 200.0]), margin)
        out = {}
        for comp in (True, False):
            md, a = _run(s.atm1s_config(pol, comp), tmp_path, f"{pol}_{comp}")
            m, *_ = _face_mean_db(a["sigma0_db"], md, np.array([200.0, 200.0]), margin)
            out[comp] = (m, md)
        assert abs(out[True][0] - m0) <= 0.05, (pol, out[True][0], m0)
        ps = build_platform_state(validate_config(s.atm1s_config(pol, False)), None)
        cells = np.array([[xx, yy, 0.0] for xx in np.linspace(-185, 185, 12) for yy in np.linspace(-185, 185, 12)])
        prm = E.params_of(out[False][1])
        pred = E.sigma0_bias_db(ps.pos_m, ps.vel_mps, cells, {**prm, "channel": pol})
        bias = out[False][0] - m0
        rec[pol] = {"vacuum_db": m0, "compensated_db": out[True][0], "uncompensated_bias_db": bias,
                    "predicted_bias_db": pred, "backend": s.fast_backend()}
        assert abs(bias - pred) <= 0.05, (pol, bias, pred)
    s.record("imaging", "atm1s_sigma0", rec)


@pytest.mark.slow
def test_atm0_metadata_atmosphere_and_assumptions(tmp_path):
    """REQ-059 acceptance 5: metadata.atmosphere holds model, parameters, compensation, the reference excess path and
    leg attenuation; the P2-2 sentences are in model_assumptions; a run without an atmosphere has no such key."""
    for comp in (True, False):
        md, _a = _run(s.atm0_config(comp, products=("slc",)), tmp_path, f"m{comp}")
        a = md["atmosphere"]
        assert a["compensation"] is comp and set(a["model"]) == {"refractivity", "gases"}
        assert a["params"]["refractivity"] == {"surface_n": 315.0, "scale_height_m": 7350.0}
        assert 1.55 < a["reference"]["excess_path_m"]["tx"] < 1.65
        assert 0.09 < a["reference"]["attenuation_db"]["channel"]["round_trip"] < 0.11
        ma = md["model_assumptions"]
        assert "P2-A11" in ma["p22_stratified"] and "replaces A4" in ma["atmosphere"]
        assert ("p22_compensation" in ma) is comp
    md0, _ = _run(s.atm0_config(None, atmosphere=False, products=("slc",)), tmp_path, "m0")
    assert "atmosphere" not in md0 and not any(k.startswith("p22_") for k in md0["model_assumptions"])


def _turn0_points_and_pulses():
    """TURN0: generated samples, pulses around t = 15 s (PRF 300) and the five judgement points (200 m square around
    the t = 15 s beam-centre ground point, stabilized right-looking antenna at the look angle)."""
    cfg = s.turn0_config()
    vc = validate_config(cfg)
    st = vc.derived.flight_states.states
    t, p, v = np.asarray(st.t_s), np.asarray(st.pos_m), np.asarray(st.vel_mps)
    tk = 15.0 + np.arange(-600, 601) / 300.0
    pk, _a = R.hermite(t, p, v, tk)
    eps = 1e-3
    vk = (R.hermite(t, p, v, tk + eps)[0] - R.hermite(t, p, v, tk - eps)[0]) / (2 * eps)
    k = np.argmin(np.abs(tk - 15.0))
    u = vk[k, :2] / np.linalg.norm(vk[k, :2])
    side = np.array([u[1], -u[0], 0.0])                     # right of the track
    c = pk[k] + side * pk[k, 2] * math.tan(vc["radar.look_angle_rad"])
    c[2] = 0.0
    pts = np.array([c + np.array([dx, dy, 0.0]) for dx in (-100.0, 100.0) for dy in (-100.0, 100.0)] + [c])
    return (t, p, v), (tk, pk, vk), pts, vc


def _turb0a_points_and_pulses():
    import p21_support as s21
    cfg = s21.turb0_config(attitude=True)
    vc = validate_config(cfg)
    st = vc.derived.flight_states.states
    ps = build_platform_state(vc, None)
    g = cfg["grid"]
    x0, y0 = g["origin_m"]
    xs = [x0, x0 + (g["size"][0] - 1) * g["spacing_m"][0]]
    ys = [y0, y0 + (g["size"][1] - 1) * g["spacing_m"][1]]
    pts = np.array([[x, y, 0.0] for x in xs for y in ys] + [[sum(xs) / 2, sum(ys) / 2, 0.0]])
    return (st.t_s, st.pos_m, st.vel_mps), (ps.t_s, ps.pos_m, ps.vel_mps), pts, vc


@pytest.mark.slow
def test_budget_rows_recorded_and_within_limits():
    """REQ-060 acceptance 1 - 3: for TURB0A and TURN0 the constant-velocity round trip leaves a residual <= pi/8 and a
    shift <= 0.1 pixel; the TURN0 phase difference maximum is within +-20 % of 2 pi/lambda |u . 1/2 a tau^2|; for the
    ATM0 / ATM0F geometry and an altitude x slant-range grid the bending difference is <= 0.1 slant pixel; all rows
    are written to reports/geometry/approximation_budget.json (array p22)."""
    rows = []
    for name, fn in (("TURB0A", _turb0a_points_and_pulses), ("TURN0", _turn0_points_and_pulses)):
        smp, pul, pts, vc = fn()
        spacing = tuple(vc["grid.spacing_m"])
        out = R.trajectory_budget(smp, pul, pts, vc["radar.f_c_hz"], spacing, vc.derived.processed_aperture_rad)
        for j, o in enumerate(out):
            rows.append({"scene": name, "point": j, **o})
            assert o["residual_rad"] <= math.pi / 8 and o["shift_px"] <= 0.1, (name, j, o)
            if name == "TURN0":
                assert o["max_phase_diff_rad"] == pytest.approx(o["analytic_rad"], rel=0.2), (j, o)
    frame = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
    ref = {"surface_n": 315.0, "scale_height_m": 7350.0}
    slant_px = 299_792_458.0 / (4 * 600e6)                   # ground spacing x sin(theta_i) = c / (4 B)
    geo = [("ATM0", [0.0, 5000.0, 5000.0], [0.0, y, 0.0]) for y in (400.0, 0.0, -400.0)]
    geo += [("ATM0F", [0.0, 44800.0, 12000.0], [0.0, 0.0, 0.0])]
    for alt in (500.0, 2000.0, 5000.0, 10_000.0, 15_000.0):
        for sr in (5_000.0, 10_000.0, 20_000.0, 35_000.0, 50_000.0):
            if sr > alt * 1.05:
                geo.append(("grid", [0.0, math.sqrt(sr ** 2 - alt ** 2), alt], [0.0, 0.0, 0.0]))
    for name, a, x in geo:
        r = R.ray_bending(np.array([a]), np.array([x]), frame, ref, 1.0)[0]
        row = {"scene": name, "antenna_m": a, "scatterer_m": x, **r}
        if "skipped" not in r:
            row["bending_slant_px"] = r["bending_m"] / slant_px
            assert row["bending_slant_px"] <= 0.1, row
        rows.append(row)
    path = s.ROOT / "reports" / "geometry" / "approximation_budget.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data["p22"] = rows
    data.setdefault("notes", {})["p22"] = ("REQ-060: constant-velocity round trip vs generated trajectory (UF-08-53), "
                                           "straight vs bent ray and closed form vs ellipsoid line (UF-08-54)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, default=float) + "\n", encoding="utf-8")


@pytest.mark.slow
def test_evaluate_run_writes_atmosphere_block(tmp_path):
    """UF-08-12: evaluate_products with metrics ["atmosphere"] and the pair run writes metrics.json's atmosphere block
    (UF-08-55); without the pair run the ratio is skipped with its reason."""
    from radarsim.evaluation import evaluate_products
    from radarsim.scene import build_scene_and_mesh
    from radarsim.errors import RunLog
    from radarsim.runner import make_rng_streams
    be = s.fast_backend()
    pair = run_scenario(s.atm0_config(None, atmosphere=False), None, tmp_path / "vac", {"backend": be}).bundle
    cfg = s.atm0_config(False)
    r = run_scenario(cfg, None, tmp_path / "atm", {"backend": be})
    vc = validate_config(cfg)
    ps = build_platform_state(vc, None)
    sc, _m = build_scene_and_mesh(vc, make_rng_streams(vc["run.seed"])[0], RunLog())
    for spec, rep in (({"metrics": ["atmosphere"], "atmosphere_pair": pair}, "e1"), ({"metrics": ["atmosphere"]}, "e2")):
        paths = evaluate_products(r.bundle, sc, ps, vc, spec, tmp_path / rep)
        m = json.loads(Path(paths["metrics"]).read_text(encoding="utf-8"))
        tg = {t["id"]: t for t in m["atmosphere"]["targets"]}
        assert set(tg) == {"near", "centre", "far"} and abs(tg["centre"]["peak_offset_px"]["range"]) <= 0.1
        assert ("peak_ratio_db" in tg["centre"]) is (rep == "e1")
        assert any(x["metric"] == "atmosphere.peak_ratio_db" for x in m["skipped"]) is (rep == "e2")
