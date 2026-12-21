"""P2-2 attenuation library (UF-04-18 .. UF-04-21, UF-04-24) and REQ-058 acceptance 1 - 3."""
import json
import math
from pathlib import Path

import numpy as np
import pytest

from radarsim import atmosphere as at
from radarsim.errors import SignalError
from radarsim.evaluation import atmosphere_ref as R
from radarsim.types import EnuFrame

ROOT = Path(__file__).resolve().parents[2]
SC = json.loads((ROOT / "evidence_pack" / "p2_atmosphere" / "source_check" / "source_check.json").read_text(
    encoding="utf-8"))["itu_validation_examples"]
FRAME = EnuFrame(37.5, 127.0, 0.0)
FRAME_D = {"lat0_deg": 37.5, "lon0_deg": 127.0, "h0_m": 0.0}
ATM1 = {"gases": {}, "rain": {"rate_mm_h": 10.0, "height_m": 3000.0}}


def _geom_h(Hp_km):
    """Geometric height (m) of a geopotential height (km')."""
    return 1000.0 * 6356.766 * Hp_km / (6356.766 - Hp_km)


# ------------------------------------------------------------------ UF-04-18
def test_reference_profile_matches_p835_segment_values():
    """Given the P.835-7 layer bases, When the profile is evaluated there, Then T and P are the printed values."""
    base = {11.0: (216.65, 226.3226), 20.0: (216.65, 54.74980), 32.0: (228.65, 8.680422), 47.0: (270.65, 1.109106),
            51.0: (270.65, 0.6694167), 71.0: (214.65, 0.03956649)}
    z = np.array([0.0] + [_geom_h(h) for h in base])
    T, P, _r, _e = at.reference_profile(z, 7.5)
    assert T[0] == 288.15 and P[0] == 1013.25
    for i, (t, p) in enumerate(base.values(), start=1):
        assert T[i] == pytest.approx(t, abs=1e-9) and P[i] == pytest.approx(p, rel=1e-12)
    T2, _P2, _, _ = at.reference_profile(np.array([86_000.0, 91_000.0, 100_000.0]), 7.5)
    assert T2[0] == T2[1] == 186.8673
    assert T2[2] == pytest.approx(263.1905 - 76.3232 * math.sqrt(1 - (9 / 19.9429) ** 2), rel=1e-12)


def test_reference_profile_water_vapour_floor_and_dry_setting():
    """Given rho0 7.5 and 0, When the profile is evaluated, Then rho = 7.5 exp(-h/2 km) below the mixing-ratio floor,
    e/P = 2e-6 above it, and the dry setting has rho = e = 0."""
    z = np.array([0.0, 2000.0, 40_000.0, 80_000.0])
    T, P, rho, e = at.reference_profile(z, 7.5)
    assert rho[0] == 7.5 and rho[1] == pytest.approx(7.5 * math.exp(-1.0), rel=1e-14)
    assert np.allclose(e[2:] / P[2:], 2e-6, rtol=1e-12)
    assert np.allclose(e, rho * T / 216.7, rtol=1e-14)
    _T, _P, rho0, e0 = at.reference_profile(z, 0.0)
    assert np.all(rho0 == 0.0) and np.all(e0 == 0.0)


def test_reference_profile_rejects_heights_above_100km():
    with pytest.raises(SignalError, match="outside"):
        at.reference_profile(np.array([100_001.0]), 7.5)
    with pytest.raises(SignalError):
        at.reference_profile(np.array([np.nan]), 7.5)
    with pytest.raises(SignalError):
        at.reference_profile(np.array([0.0]), 31.0)
    assert [a.size for a in at.reference_profile(np.zeros(0), 7.5)] == [0, 0, 0, 0]


# ------------------------------------------------------------------ UF-04-19
def test_gas_attenuation_matches_validation_examples():
    """Given the ITU-R SG 3 validation sheet P.676-13 SpAtt (29 frequencies of source_check.json), When gamma_o and
    gamma_w are computed with p = 1013.25 hPa dry, e = 9.973 hPa, T = 288.15 K, Then both are within 1e-6 relative."""
    v = SC["p676_spatt"]
    c = v["condition"]
    worst = 0.0
    for f, ref in v["reference_dB_per_km"].items():
        go, gw = at.gas_specific_attenuation(float(f) * 1e9, np.array([c["p_dry_hPa"]]), np.array([c["e_hPa"]]),
                                             np.array([c["T_K"]]))
        worst = max(worst, abs(go[0] / ref["oxygen"] - 1), abs(gw[0] / ref["water"] - 1))
    assert len(v["reference_dB_per_km"]) == 29 and worst <= 1e-6, worst


def test_gas_attenuation_matches_reference_within_1_percent():
    """REQ-058 acceptance 1: reference atmosphere heights 0, 2, 5, 10 km and f_c 1.25, 5.4, 9.65 GHz, the chain's
    gamma_gas is within 1 % of the IF-08 implementation (separately transcribed tables)."""
    for h in (0.0, 2000.0, 5000.0, 10_000.0):
        for f in (1.25, 5.4, 9.65):
            T, P, _r, e = at.reference_profile(np.array([h]), 7.5)
            go, gw = at.gas_specific_attenuation(f * 1e9, P - e, e, T)
            ref = R.gas_gamma_ref(np.array([h]), 7.5, f)[0]
            assert (go + gw)[0] == pytest.approx(ref, rel=0.01), (h, f)


def test_gas_attenuation_dry_and_zero_pressure_limits():
    go, gw = at.gas_specific_attenuation(9.65e9, np.array([1013.25]), np.array([0.0]), np.array([288.15]))
    assert gw[0] == 0.0 and go[0] > 0.0
    go, gw = at.gas_specific_attenuation(9.65e9, np.array([0.0]), np.array([0.0]), np.array([200.0]))
    assert go[0] == 0.0 and gw[0] == 0.0
    with pytest.raises(SignalError, match="outside"):
        at.gas_specific_attenuation(0.5e9, np.array([1.0]), np.array([0.0]), np.array([288.0]))
    with pytest.raises(SignalError):
        at.gas_specific_attenuation(9.65e9, np.array([-1.0]), np.array([0.0]), np.array([288.0]))
    with pytest.raises(SignalError, match="shape"):
        at.gas_specific_attenuation(9.65e9, np.array([1.0, 2.0]), np.array([0.0]), np.array([288.0]))


def test_line_tables_identical_to_reference_transcription():
    """P22-D8: the chain tables (line-parsed) and the IF-08 tables (word positions) are value-for-value equal."""
    from radarsim import itu_tables as a
    from radarsim.evaluation import itu_tables_ref as b
    assert (len(a.OXYGEN_LINES), len(a.WATER_LINES)) == (44, 35) and a.WATER_LINES[-1][0] == 1780.0
    assert a.OXYGEN_LINES == b.OXYGEN and a.WATER_LINES == b.WATER
    for k in ("KH", "KV", "AH", "AV"):
        assert getattr(a, "P838_" + k) == getattr(b, k)


# ------------------------------------------------------------------ UF-04-20
def test_rain_coefficients_match_table5_and_validation_examples():
    """Table 5 at 10 GHz and the 16 rows of the validation sheet P.838-3 Sp.Att (k, alpha, gamma) within 1e-6."""
    kh, ah, kv, av = at.rain_coefficients(10e9)
    assert (round(kh, 5), round(ah, 4), round(kv, 5), round(av, 4)) == (0.01217, 1.2571, 0.01129, 1.2156)
    rows = SC["p838_spatt"]["reference"]
    assert len(rows) == 16
    for r in rows:
        c = at.rain_coefficients(r["f_GHz"] * 1e9)
        k, a = at.combine_rain(*c, math.radians(r["elev_deg"]), math.radians(r["tau_deg"]))
        assert k == pytest.approx(r["k"], rel=1e-6) and a == pytest.approx(r["alpha"], rel=1e-6)
        assert k * r["R_mm_h"] ** a == pytest.approx(r["gamma_dB_per_km"], rel=1e-6)


def test_rain_specific_attenuation_matches_reference():
    """REQ-058 acceptance 2: 9.65 GHz, 1 / 10 / 50 mm/h, elevation 0 / 45 / 90 deg, H and V: the chain's gamma_R is
    within 1e-6 dB/km of the IF-08 calculation."""
    c = at.rain_coefficients(9.65e9)
    for rate in (1.0, 10.0, 50.0):
        for el in (0.0, 45.0, 90.0):
            for tau in (0.0, math.pi / 2):
                k, a = at.combine_rain(*c, math.radians(el), tau)
                _k, _a, g_ref = R.p838_ref(9.65, math.radians(el), tau, rate)
                assert abs(k * rate ** a - float(g_ref)) <= 1e-6


def test_combined_coefficients_vertical_path_polarization_independent():
    c = at.rain_coefficients(9.65e9)
    kH, aH = at.combine_rain(*c, math.pi / 2, 0.0)
    kV, aV = at.combine_rain(*c, math.pi / 2, math.pi / 2)
    assert float(kH) == pytest.approx(float(kV), rel=1e-14) and float(aH) == pytest.approx(float(aV), rel=1e-14)
    assert float(kH) == pytest.approx((c[0] + c[2]) / 2, rel=1e-14)
    with pytest.raises(SignalError, match="tilt"):
        at.combine_rain(*c, 0.0, math.pi / 4)


# ------------------------------------------------------------------ UF-04-21
def test_gas_table_matches_direct_quadrature():
    """The cumulative table at 5, 15 and 100 km agrees with an adaptive integral of gamma within 1e-6 dB."""
    from scipy.integrate import quad
    m = at.build_atmosphere_model({"gases": {}}, 9.65e9, FRAME, False)
    g = m.gases
    assert g["h_m"].size == 10_001 and np.all(np.diff(g["cum_db"]) > 0)

    def gam(h):
        return float(at.gas_gamma_db_per_m(np.array([h]), 7.5, 9.65e9)[0])
    for top in (5000.0, 15_000.0, 100_000.0):
        pts = [p for p in (_geom_h(11.0), _geom_h(20.0), _geom_h(32.0), _geom_h(47.0), _geom_h(51.0), _geom_h(71.0))
               if p < top]
        ref, _err = quad(gam, 0.0, top, points=pts or None, limit=400, epsabs=1e-12, epsrel=1e-11)
        got = float(np.interp(top, g["h_m"], g["cum_db"]))
        assert abs(got - ref) <= 1e-6, (top, got, ref)


def test_model_terms_follow_sub_blocks():
    m = at.build_atmosphere_model({"refractivity": {}}, 9.65e9, FRAME, False)
    assert m.refractivity == {"surface_n": 315.0, "scale_height_m": 7350.0} and m.gases is None and m.rain is None
    m = at.build_atmosphere_model(ATM1, 9.65e9, FRAME, True)
    assert m.refractivity is None and m.gases["rho0_gm3"] == 7.5 and m.earth_curvature
    assert m.rain["rate_mm_h"] == 10.0 and m.rain["k_h"] == pytest.approx(at.rain_coefficients(9.65e9)[0])
    m = at.build_atmosphere_model({"gases": {"rho0_gm3": 0.0}}, 9.65e9, FRAME, False)
    dry = at.build_atmosphere_model({"gases": {}}, 9.65e9, FRAME, False)
    assert m.gases["cum_db"][-1] < dry.gases["cum_db"][-1]


def test_model_build_is_deterministic():
    a = at.build_atmosphere_model(ATM1, 9.65e9, FRAME, False)
    b = at.build_atmosphere_model(ATM1, 9.65e9, FRAME, False)
    assert a.gases["cum_db"].tobytes() == b.gases["cum_db"].tobytes() and a.rain == b.rain


# ------------------------------------------------------------------ UF-04-24
def _pairs(n, seed=0):
    rng = np.random.default_rng(seed)
    r = rng.uniform(0.0, 50_000.0, n)
    az = rng.uniform(0.0, 2 * math.pi, n)
    sc = np.column_stack([rng.uniform(-500, 500, n), rng.uniform(-500, 500, n), rng.uniform(-100.0, 3000.0, n)])
    an = np.column_stack([sc[:, 0] + r * np.cos(az), sc[:, 1] + r * np.sin(az), rng.uniform(500.0, 15_000.0, n)])
    return an, sc


@pytest.mark.parametrize("curved", [False, True])
def test_leg_attenuation_matches_numerical_integration(curved):
    """REQ-058 acceptance 3: 10^4 pairs (horizontal <= 50 km, scatterer z -100..3000 m, antenna z 500..15000 m) in
    the ATM1 atmosphere: the chain's leg attenuation is within 0.001 dB of the IF-08 numerical integral with the same
    height definition (h0 + z, or linear between the endpoint ellipsoid heights)."""
    an, sc = _pairs(10_000, seed=1 + curved)
    if curved:
        from radarsim.curvature import move_points
        sc = move_points(sc, FRAME) + np.array([0.0, 0.0, 0.0])
    m = at.build_atmosphere_model(ATM1, 9.65e9, FRAME, curved)
    ha, _ = at.point_heights(an, m)
    hx, ux = at.point_heights(sc, m)
    Rl = np.linalg.norm(an - sc, axis=1)
    s = np.einsum("ij,ij->i", an - sc, ux) / Rl
    for pol in ("H", "V"):
        got = at.leg_attenuation(ha, hx, Rl, s, m, pol)
        ref = R.leg_integral(an, sc, FRAME_D, "geodetic_linear" if curved else "flat", None, 7.5,
                             ATM1["rain"], 9.65, pol)
        err = np.max(np.abs(got - (ref["A_gas_db"] + ref["A_rain_db"])))
        assert err <= 1e-3, (pol, err)


def test_rain_fraction_above_below_and_equal_heights():
    m = at.build_atmosphere_model({"rain": {"rate_mm_h": 10.0, "height_m": 3000.0}}, 9.65e9, FRAME, False)
    gam = float(at.combine_rain(*at.rain_coefficients(9.65e9), math.radians(30.0), 0.0)[0]) * 10.0 ** float(
        at.combine_rain(*at.rain_coefficients(9.65e9), math.radians(30.0), 0.0)[1]) / 1000.0
    s = np.full(4, 0.5)
    A = at.leg_attenuation(np.array([4000.0, 6000.0, 2000.0, 1500.0]), np.array([0.0, 3500.0, 0.0, 1500.0]),
                           np.full(4, 1000.0), s, m, "H")
    assert A[0] == pytest.approx(gam * 1000.0 * 0.75, rel=1e-12)       # 3 km of the 4 km rise below h_R
    assert A[1] == 0.0                                                  # both ends above h_R
    assert A[2] == pytest.approx(gam * 1000.0, rel=1e-12)              # whole leg below h_R
    assert A[3] == pytest.approx(gam * 1000.0, rel=1e-12)              # horizontal leg below h_R (point limit)
    with pytest.raises(SignalError, match="polarization"):
        at.leg_attenuation(np.array([1.0]), np.array([0.0]), np.array([1.0]), np.array([0.5]), m, None)


def test_leg_attenuation_negative_heights_and_no_terms():
    m = at.build_atmosphere_model({"gases": {}}, 9.65e9, FRAME, False)
    g0 = m.gases["gamma_surface_db_per_m"]
    A = at.leg_attenuation(np.array([-50.0]), np.array([-100.0]), np.array([200.0]), np.array([0.25]), m, None)
    assert A[0] == pytest.approx(g0 * 200.0, rel=1e-12)
    m0 = at.build_atmosphere_model({"refractivity": {}}, 9.65e9, FRAME, False)
    assert np.all(at.leg_attenuation(np.array([5000.0]), np.array([0.0]), np.array([7000.0]), np.array([0.7]), m0,
                                     None) == 0.0)
    with pytest.raises(SignalError, match="100 km"):
        at.leg_attenuation(np.array([100_100.0]), np.array([0.0]), np.array([1e5]), np.array([0.9]), m, None)
