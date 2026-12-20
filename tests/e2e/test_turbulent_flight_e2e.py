"""REQ-055 E2E: turbulent flight (TURB0, TURB0A) through scene -> raw -> SLC -> evaluation on the CPU, with the
LEVEL0-5 intensity reference and the nominal-trajectory control (UF-02-06, UF-08-49, UF-09-05)."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p21_support import TURB_TARGETS, record, turb0_config  # noqa: E402

from radarsim.config import validate_config  # noqa: E402
from radarsim.imaging import form_slc  # noqa: E402
from radarsim.runner import run_scenario  # noqa: E402
from radarsim.testing import CPU, run_chain  # noqa: E402
from radarsim.trajectory import build_platform_state  # noqa: E402

SPEC = {"metrics": ["psf", "position", "p21"]}
IDS = [t["id"] for t in TURB_TARGETS]


def _run(cfg, out, ref_dir=None):
    p21 = {"items": ["peaks"], **({"reference_dir": str(ref_dir)} if ref_dir is not None else {})}
    r = run_scenario(cfg, output_dir=out, options={"backend": "cpu", "evaluate": True,
                                                   "eval_spec": {**SPEC, "p21": p21}})
    return r, json.loads(r.metrics_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    d = tmp_path_factory.mktemp("turb")
    level, ml = _run(turb0_config(turbulence=False), d / "level05")
    turb, mt = _run(turb0_config(), d / "turb0", level.bundle.output_dir)
    turba, ma = _run(turb0_config(attitude=True), d / "turb0a", turb.bundle.output_dir)
    return {"level": (level, ml), "turb": (turb, mt), "turba": (turba, ma)}


@pytest.mark.slow
def test_turb0_focus_and_intensity_ratio(runs):
    """Given TURB0 (Dryden 1.5 m/s, T_r 1 s, T_ap 10 s, run.seed 1) and LEVEL0-5, When run on the CPU, Then all five
    peaks are within 0.1 pixel of the true positions, range and azimuth IRW are the theory +-2 %, range PSLR the theory
    +-0.3 dB, azimuth PSLR the LEVEL0-5 value of the same target +-0.3 dB (Q-60: the 20 m spacing puts the
    neighbours' far sidelobes on the first azimuth sidelobe in both scenes), and each peak intensity is the LEVEL0-5
    one times the predicted ratio +-0.3 dB."""
    _r, m = runs["turb"]
    _rl, ml = runs["level"]
    rec = {}
    for tid in IDS:
        t = m["targets"][tid]
        ax = ("range", "azimuth")
        rec[tid] = {"offset_px": t["position_offset_px"],
                    "irw_ratio": {a: t["psf"][a]["irw_m"] / t["theory"][a]["irw_m"] for a in ax},
                    "pslr_diff_db": {
                        "range": t["psf"]["range"]["pslr_db"] - t["theory"]["range"]["pslr_db"],
                        "azimuth_vs_level05": t["psf"]["azimuth"]["pslr_db"]
                        - ml["targets"][tid]["psf"]["azimuth"]["pslr_db"]},
                    "azimuth_pslr_vs_theory_db": t["psf"]["azimuth"]["pslr_db"] - t["theory"]["azimuth"]["pslr_db"]}
    peaks = {p["target"]: p for p in m["p21"]["peaks"]}
    for tid in IDS:
        rec[tid]["ratio"] = (peaks[tid]["intensity_ratio_db"], peaks[tid]["predicted_ratio_db"])
    record("turbulence", "turb0_focus", rec)
    for tid, v in rec.items():
        assert abs(v["offset_px"]["range"]) <= 0.1 and abs(v["offset_px"]["azimuth"]) <= 0.1, (tid, v)
        assert all(abs(x - 1.0) <= 0.02 for x in v["irw_ratio"].values()), (tid, v)
        assert all(abs(x) <= 0.3 for x in v["pslr_diff_db"].values()), (tid, v)
        assert abs(v["ratio"][0] - v["ratio"][1]) <= 0.3, (tid, v)


@pytest.mark.slow
def test_turb0_nominal_trajectory_control_drops_3db(runs, tmp_path):
    """Given the TURB0 raw, When it is imaged with the nominal (turbulence-free) flight of the same plan at the same
    pulse times (t0_s and n_pulses from the TURB0 metadata), Then every peak intensity drops by more than 3 dB
    against the image formed with the true trajectory (the turbulence is really in the raw)."""
    r, _m = runs["turb"]
    md = json.loads(r.bundle.metadata_path.read_text(encoding="utf-8"))
    ch = run_chain(turb0_config(), "echo")
    ps_true = ch["ps"]
    nominal = turb0_config(turbulence=False)
    nominal["platform"]["t0_s"] = float(ps_true.t_s[0])
    nominal["platform"]["n_pulses"] = int(md["platform"]["n_pulses"])
    vc_n = validate_config(nominal)
    ps_n = build_platform_state(vc_n)
    assert np.array_equal(ps_n.t_s, ps_true.t_s)
    a = np.abs(form_slc(ch["echo"], ps_true, ch["vc"], CPU).slc)
    b = np.abs(form_slc(ch["echo"], ps_n, ch["vc"], CPU).slc)
    g = form_slc(ch["echo"], ps_true, ch["vc"], CPU).grid
    drops = {}
    for t in TURB_TARGETS:
        c = int(round((t["position_m"][0] - g.x_m[0]) / (g.x_m[1] - g.x_m[0])))
        rr = int(round((t["position_m"][1] - g.y_m[0]) / (g.y_m[1] - g.y_m[0])))
        win = (slice(max(0, rr - 40), rr + 41), slice(max(0, c - 10), c + 11))
        drops[t["id"]] = float(20 * np.log10(a[win].max() / b[win].max()))
    record("turbulence", "turb0_nominal_control", drops)
    assert all(v > 3.0 for v in drops.values()), drops


@pytest.mark.slow
def test_turb0a_focus_and_attitude_intensity_ratio(runs):
    """Given TURB0A (TURB0 + attitude perturbation 1, 0.5, 0.3 deg, tau 2 s), When run on the CPU, Then the five peaks
    are within 0.1 pixel of the true positions and each peak intensity is the TURB0 one times the predicted ratio
    ((sum w_k G_k / R_k^2)^2 with the one-way gain) +-0.3 dB."""
    _r, m = runs["turba"]
    peaks = {p["target"]: p for p in m["p21"]["peaks"]}
    rec = {tid: {"offset_px": m["targets"][tid]["position_offset_px"],
                 "ratio": (peaks[tid]["intensity_ratio_db"], peaks[tid]["predicted_ratio_db"])} for tid in IDS}
    record("turbulence", "turb0a_focus", rec)
    for tid, v in rec.items():
        assert abs(v["offset_px"]["range"]) <= 0.1 and abs(v["offset_px"]["azimuth"]) <= 0.1, (tid, v)
        assert abs(v["ratio"][0] - v["ratio"][1]) <= 0.3, (tid, v)
