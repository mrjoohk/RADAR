"""UF-03-12 material_record and UF-08-25 reference_dielectric (REQ-026, Q-28, P1-A13, P1-A17)."""
import ast
import math
from pathlib import Path

import numpy as np
import pytest

from radarsim.constants import BANDSET
from radarsim.errors import EvaluationError, SceneError
from radarsim.evaluation.dielectric_ref import reference_dielectric
from radarsim.scattering.dielectric import material_record

SOIL0 = {"name": "soil", "soil": {"mv": 0.20, "sand_pct": 40.0, "clay_pct": 20.0}}
BAND_F = [BANDSET[b][0] for b in ("L", "C", "X")]


def soil(mv, sand, clay):
    return {"name": "soil", "soil": {"mv": mv, "sand_pct": sand, "clay_pct": clay}}


def water(s, t):
    return {"name": "water", "water": {"salinity_ppt": s, "temp_c": t}}


def rel(a, b):
    return abs(a - b) / abs(b)


# ---------------------------------------------------------------- UF-03-12 soil
@pytest.mark.parametrize("f_ghz", [1.4, 6.0, 8.0, 10.0, 7.0])
@pytest.mark.parametrize("mv", [0.1, 0.3])
@pytest.mark.parametrize("texture", [(40.0, 20.0), (51.5, 13.5)])
def test_soil_hallikainen_matches_independent_transcription(f_ghz, mv, texture):
    spec = soil(mv, *texture)
    m = material_record(spec, f_ghz * 1e9, "s")
    ref, _, source = reference_dielectric(spec, f_ghz * 1e9, "hallikainen1985")
    assert m.name == "soil" and m.model == "hallikainen1985" and not m.pec
    assert m.eps.imag <= 0.0
    assert rel(m.eps.real, ref.real) <= 1e-12
    assert rel(m.eps.imag, ref.imag) <= 1e-12
    assert "unvalidated" in source            # P1-A13: Hallikainen original not read


def test_soil_coefficients_interpolated_linearly_between_table_frequencies():
    spec = SOIL0
    e6 = material_record(spec, 6e9, "s").eps
    e8 = material_record(spec, 8e9, "s").eps
    e7 = material_record(spec, 7e9, "s").eps
    # the polynomial is linear in its coefficients, so coefficient interpolation = value interpolation
    assert abs(e7 - 0.5 * (e6 + e8)) <= 1e-12 * abs(e7)
    e65 = material_record(spec, 6.5e9, "s").eps
    assert abs(e65 - (0.75 * e6 + 0.25 * e8)) <= 1e-12 * abs(e65)
    # exactly on a table frequency: that row, not extrapolated
    for f in (1.4e9, 6e9, 8e9, 10e9):
        assert not material_record(spec, f, "s").extrapolated


def test_soil_below_1p4ghz_uses_1p4_row_and_flags_extrapolated():
    a = material_record(SOIL0, 1.3e9, "s")
    b = material_record(SOIL0, 1.4e9, "s")
    assert a.eps == b.eps
    assert a.extrapolated and not b.extrapolated
    assert material_record(SOIL0, 1.0e9, "s").extrapolated


def test_soil_uses_only_cross_checked_rows_and_flags_above_10ghz():
    a = material_record(SOIL0, 10e9, "s")
    for f in (10.5e9, 12e9):
        b = material_record(SOIL0, f, "s")
        assert b.eps == a.eps and b.extrapolated
    # no 4 GHz row (Q-28): 5.4 GHz lies between the 1.4 and 6 GHz rows
    e14 = material_record(SOIL0, 1.4e9, "s").eps
    e6 = material_record(SOIL0, 6e9, "s").eps
    w = (5.4 - 1.4) / (6.0 - 1.4)
    e54 = material_record(SOIL0, 5.4e9, "s").eps
    assert abs(e54 - ((1 - w) * e14 + w * e6)) <= 1e-12 * abs(e54)
    # 6 GHz eps'' c1 = +0.452 (P1-A17): d eps''/d sand at m_v = 1 is a1 + b1 + c1 = 0.002 - 0.058 + 0.452
    lo = material_record(soil(0.5, 40.0, 20.0), 6e9, "s").eps
    hi = material_record(soil(0.5, 41.0, 20.0), 6e9, "s").eps
    d = -(hi.imag - lo.imag)
    assert d == pytest.approx(0.002 + (-0.058) * 0.5 + 0.452 * 0.25, abs=1e-10)


def test_soil_loam_example_reproduces_descanso_1p4ghz_polynomial():
    """JPL DESCANSO eq. (5.1-20): S = 51.5 %, C = 13.5 % gives 2.2575 + 22.9925 m_v + 101.8015 m_v^2."""
    for mv in (0.05, 0.2, 0.4):
        e = material_record(soil(mv, 51.5, 13.5), 1.4e9, "s").eps
        assert e.real == pytest.approx(2.2575 + 22.9925 * mv + 101.8015 * mv * mv, rel=1e-12)


def test_soil_negative_loss_is_rejected_not_clipped():
    # 6 GHz eps'' at m_v = 0: -0.123 + 0.002 S + 0.003 C < 0 for sand = clay = 0
    with pytest.raises(SceneError, match="out of physical range"):
        material_record(soil(0.0, 0.0, 0.0), 6e9, "dry")


# ---------------------------------------------------------------- UF-03-12 water
def test_water_klein_swift_l_band_within_2pct_of_published():
    # Klein & Swift 1977 p. 110: eps = 75 - j42 at 1.43 GHz, S = 20 ppt, T = 20 C (printed as 75 + j42, sign slip)
    m = material_record(water(20.0, 20.0), 1.43e9, "w")
    assert m.model == "klein_swift1977" and not m.extrapolated
    assert rel(m.eps.real, 75.0) <= 0.02
    assert rel(-m.eps.imag, 42.0) <= 0.02
    # L band of BANDSET: the chain equals the independent transcription of the same formula
    for spec in (water(0.0, 20.0), water(35.0, 20.0)):
        e = material_record(spec, BAND_F[0], "w").eps
        ref, _, _ = reference_dielectric(spec, BAND_F[0], "klein_swift1977")
        assert rel(e.real, ref.real) <= 1e-12 and rel(e.imag, ref.imag) <= 1e-12


@pytest.mark.parametrize("spec", [water(0.0, 20.0), water(35.0, 20.0)])
def test_water_c_x_within_10pct_of_meissner_wentz_and_x_flagged(spec):
    for f in BAND_F:
        e = material_record(spec, f, "w")
        mw, _, _ = reference_dielectric(spec, f, "meissner_wentz2004")
        assert rel(e.eps.real, mw.real) <= 0.10
        assert rel(-e.eps.imag, -mw.imag) <= 0.10
        assert e.extrapolated == (f >= 8e9)


def test_water_zero_salinity_uses_distilled_formula_and_flags_outside_fit_range():
    T = 20.0
    eps_s_dw = 88.045 - 0.4147 * T + 6.295e-4 * T ** 2 + 1.075e-5 * T ** 3     # KS77 eq. (8)
    m = material_record(water(0.0, T), 1e9, "w")
    tau = 1.768e-11 - 6.086e-13 * T + 1.104e-14 * T ** 2 - 8.111e-17 * T ** 3   # eq. (17), b = 1 at S = 0
    w = 2 * math.pi * 1e9
    expect = 4.9 + (eps_s_dw - 4.9) / (1 + 1j * w * tau)
    assert abs(m.eps - expect) <= 1e-12 * abs(expect)
    assert not m.extrapolated
    # fit-range boundaries: S = 4, 35 and T = 5, 30 exactly are inside
    for s, t in ((4.0, 20.0), (35.0, 20.0), (20.0, 5.0), (20.0, 30.0), (0.0, 5.0)):
        assert not material_record(water(s, t), 1.3e9, "w").extrapolated, (s, t)
    for s, t in ((2.0, 20.0), (36.0, 20.0), (20.0, 4.0), (20.0, 31.0), (0.0, 0.0)):
        assert material_record(water(s, t), 1.3e9, "w").extrapolated, (s, t)
    # just above S = 0 the sea-water formula is used: the switch at S = 0 is a small step (~0.04 % in eps_s)
    a = material_record(water(0.0, T), 1.3e9, "w").eps
    b = material_record(water(1e-9, T), 1.3e9, "w").eps
    assert a != b and rel(b.real, a.real) < 2e-3


# ---------------------------------------------------------------- UF-03-12 ITU, metal, user
ITU = {"concrete": (5.24, 0.0, 0.0462, 0.7822, (1.0, 100.0)),
       "asphalt": (4.83, 0.0, 0.0108, 1.3969, (1.0, 40.0))}


@pytest.mark.parametrize("name", ["concrete", "asphalt"])
def test_itu_materials_match_p2040_4_table3_and_independent_copy(name):
    a, b, c, d, _ = ITU[name]
    for f in BAND_F:
        m = material_record({"name": name}, f, name)
        g = f / 1e9
        expect = a * g ** b - 1j * 17.98 * c * g ** d / g
        assert m.model == "itu_p2040_4" and not m.extrapolated and not m.pec
        assert rel(m.eps.real, expect.real) <= 1e-12 and rel(m.eps.imag, expect.imag) <= 1e-12
        ref, measured, source = reference_dielectric({"name": name}, f, "itu_p2040_4")
        assert rel(m.eps.real, ref.real) <= 1e-12 and rel(m.eps.imag, ref.imag) <= 1e-12
        assert measured is None
        assert "P.2040-4" in source and "Table 3" in source and "p. 2" in source


def test_itu_frequency_range_edges():
    material_record({"name": "concrete"}, 1e9, "c")          # 1 GHz is the lower edge, accepted
    with pytest.raises(SceneError, match="no sourced dielectric value"):
        material_record({"name": "concrete"}, 0.99e9, "c")
    material_record({"name": "asphalt"}, 12e9, "a")
    with pytest.raises(SceneError, match="no sourced dielectric value"):
        material_record({"name": "asphalt"}, 41e9, "a")


def test_metal_is_pec_and_user_eps_passthrough():
    m = material_record({"name": "metal"}, 9.65e9, "m")
    assert m.pec and m.eps is None and m.model == "pec" and m.name == "metal"
    u = material_record({"eps": [7.5, 0.25]}, 9.65e9, "u")
    assert u.name == "user" and u.model == "user" and not u.pec
    assert u.eps == complex(7.5, -0.25)
    with pytest.raises(SceneError, match="invalid material spec"):
        material_record({"name": "granite"}, 9.65e9, "g")
    with pytest.raises(SceneError, match="invalid material spec"):
        material_record({"name": "soil"}, 9.65e9, "g")


# ---------------------------------------------------------------- UF-08-25
def test_reference_dielectric_reproduces_published_values():
    # Meissner & Wentz 2004 Table 2 "fit" columns (pure water, 25 C)
    for f, re_fit, im_fit in ((1.7, 77.83, 6.42), (4.0, 75.35, 14.59)):
        e, _, src = reference_dielectric(water(0.0, 25.0), f * 1e9, "meissner_wentz2004")
        assert e.real == pytest.approx(re_fit, abs=0.01) and -e.imag == pytest.approx(im_fit, abs=0.01)
        assert "Meissner" in src
    e, _, src = reference_dielectric(water(20.0, 20.0), 1.43e9, "klein_swift1977")
    assert rel(e.real, 75.0) <= 0.02 and rel(-e.imag, 42.0) <= 0.02 and "Klein" in src
    e, measured, src = reference_dielectric(soil(0.2, 51.5, 13.5), 1.4e9, "hallikainen1985")
    assert e.real == pytest.approx(2.2575 + 22.9925 * 0.2 + 101.8015 * 0.04, rel=1e-12)
    assert measured is None and "unvalidated" in src
    assert reference_dielectric({"name": "metal"}, 9.65e9, "pec")[0] == "pec"
    assert reference_dielectric({"eps": [3.0, 0.1]}, 9.65e9, "user")[0] == complex(3.0, -0.1)


def test_reference_meissner_wentz_differs_from_klein_swift_within_10pct_c_x():
    for spec in (water(0.0, 20.0), water(35.0, 20.0)):
        for f in BAND_F[1:]:
            ks, _, _ = reference_dielectric(spec, f, "klein_swift1977")
            mw, _, _ = reference_dielectric(spec, f, "meissner_wentz2004")
            assert ks != mw
            assert rel(ks.real, mw.real) <= 0.10 and rel(ks.imag, mw.imag) <= 0.10


def test_reference_dielectric_rejects_model_material_mismatch():
    with pytest.raises(EvaluationError, match="model not applicable"):
        reference_dielectric(SOIL0, 9.65e9, "klein_swift1977")
    with pytest.raises(EvaluationError, match="model not applicable"):
        reference_dielectric(water(0.0, 20.0), 9.65e9, "hallikainen1985")


def test_reference_dielectric_module_imports_no_chain_module():
    path = Path(__file__).resolve().parents[2] / "src" / "radarsim" / "evaluation" / "dielectric_ref.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(("." * node.level) + (node.module or ""))
    assert not any("scattering" in n or "scene" in n or "config" in n for n in names), names


def test_record_dielectric_reference_values():
    """REQ-026 evidence: chain vs independent copy, Klein-Swift vs Meissner-Wentz differences at BANDSET, the one
    value Klein-Swift prints, ITU values with sources; measured soil values are not available (P1-A13)."""
    import json
    out = {"note": "measured Hallikainen tables not read (original unavailable, P1-A13): no residual entries; "
                   "water C/X compared with Meissner-Wentz 2004 (independent model), not with measurements",
           "soil": [], "water": [], "itu": [], "klein_swift_printed": {}}
    for mv in (0.1, 0.3):
        for f in (1.4e9, 6e9, 7e9, 8e9, 10e9):
            for tex in ((40.0, 20.0), (51.5, 13.5)):
                spec = soil(mv, *tex)
                e = material_record(spec, f, "s").eps
                r, meas, src = reference_dielectric(spec, f, "hallikainen1985")
                out["soil"].append({"f_ghz": f / 1e9, "mv": mv, "sand_pct": tex[0], "clay_pct": tex[1],
                                    "eps": [e.real, e.imag], "rel_err_vs_copy": max(rel(e.real, r.real),
                                                                                   rel(e.imag, r.imag)),
                                    "measured": meas, "source": src})
    for spec in (water(0.0, 20.0), water(35.0, 20.0)):
        for f in BAND_F:
            e = material_record(spec, f, "w")
            mw, _, src = reference_dielectric(spec, f, "meissner_wentz2004")
            out["water"].append({"f_ghz": f / 1e9, **spec["water"], "eps_klein_swift": [e.eps.real, e.eps.imag],
                                 "eps_meissner_wentz": [mw.real, mw.imag], "extrapolated": e.extrapolated,
                                 "rel_diff_real": rel(e.eps.real, mw.real), "rel_diff_imag": rel(e.eps.imag, mw.imag),
                                 "reference_source": src})
    e = material_record(water(20.0, 20.0), 1.43e9, "w").eps
    out["klein_swift_printed"] = {"f_ghz": 1.43, "salinity_ppt": 20.0, "temp_c": 20.0, "printed": [75.0, -42.0],
                                  "computed": [e.real, e.imag], "source": "Klein & Swift 1977 p. 110"}
    for name in ("concrete", "asphalt"):
        for f in BAND_F:
            e = material_record({"name": name}, f, name).eps
            _, _, src = reference_dielectric({"name": name}, f, "itu_p2040_4")
            out["itu"].append({"material": name, "f_ghz": f / 1e9, "eps": [e.real, e.imag], "source": src})
    d = Path(__file__).resolve().parents[2] / "evidence_pack" / "p1_scattering" / "dielectric"
    d.mkdir(parents=True, exist_ok=True)
    (d / "reference_values.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    assert max(s["rel_err_vs_copy"] for s in out["soil"]) <= 1e-12
    assert all(w["rel_diff_real"] <= 0.10 and w["rel_diff_imag"] <= 0.10 for w in out["water"])
