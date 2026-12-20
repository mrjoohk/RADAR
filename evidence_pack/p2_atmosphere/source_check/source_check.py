"""P2-2 source check (Q-65): recompute the numbers in the P2-2 requirements
from the ITU-R texts in reference/ITU-R (read-only, not in git).

Writes source_check.json next to this script. The P.676 spectroscopic tables
are read from the PDF at run time and are not copied into the repository.
The ITU-R SG 3 validation workbook (CG-3M3J-13-ValEx-Rev8.3.1.xlsx, same
folder) is read with openpyxl; only the reference values that the P2-2 tests
need are stored in the JSON.

Run: PYTHONIOENCODING=utf-8 python -P evidence_pack/p2_atmosphere/source_check/source_check.py
"""
import json
import math
import pathlib
import re

import openpyxl
import pymupdf

ROOT = pathlib.Path(__file__).resolve().parents[3]
REF = ROOT / "reference" / "ITU-R"
OUT = pathlib.Path(__file__).with_name("source_check.json")
P676 = REF / "R-REC-P.676-13-202208-I!!PDF-E.pdf"
VALEX = REF / "CG-3M3J-13-ValEx-Rev8.3.1.xlsx"
F_C = 9.65  # GHz, X band centre used by the P2-2 scenes
# validation frequencies kept in the JSON (GHz): 1-20 GHz every 1 GHz, then line regions
VALEX_KEEP = list(range(1, 21)) + [22, 30, 60, 90, 118, 130, 183, 325, 350]

NUM = re.compile(r"^[–-]?(\d+\.?\d*|\.\d+)$")   # "17506." and ".952" both occur


# ---------------------------------------------------------------- P.676-13
def read_table(doc, pages, header_last):
    """Rows of 7 numbers from the table pages (0-based page indices)."""
    vals = []
    for i in pages:
        lines = [s.strip() for s in doc[i].get_text().splitlines()]
        idx = [k for k, s in enumerate(lines) if s == header_last]
        if not idx:
            continue
        for s in lines[idx[0] + 1:]:
            s = s.replace(" ", "")          # "1 780.000000" (thousands space)
            if not s:
                continue
            if NUM.match(s):
                vals.append(float(s.replace("–", "-")))
            else:
                break
    assert len(vals) % 7 == 0, len(vals)
    return [vals[k:k + 7] for k in range(0, len(vals), 7)]


def p676_tables():
    doc = pymupdf.open(P676)
    oxy = read_table(doc, [9, 10], "a6")
    wat = read_table(doc, [10, 11], "b6")
    assert (len(oxy), len(wat)) == (44, 35), (len(oxy), len(wat))
    assert wat[-1][0] == 1780.0
    return oxy, wat


def gamma_p676(f, p, e, T, oxy, wat):
    """Specific attenuation (dB/km) by P.676-13 Annex 1 eqs (1)-(9).
    p dry pressure hPa, e water vapour partial pressure hPa, T K, f GHz."""
    th = 300.0 / T

    def shape(fi, df, dl):
        return f / fi * ((df - dl * (fi - f)) / ((fi - f) ** 2 + df ** 2)
                         + (df - dl * (fi + f)) / ((fi + f) ** 2 + df ** 2))

    n_o = 0.0
    for f0, a1, a2, a3, a4, a5, a6 in oxy:
        S = a1 * 1e-7 * p * th ** 3 * math.exp(a2 * (1 - th))
        df = a3 * 1e-4 * (p * th ** (0.8 - a4) + 1.1 * e * th)
        df = math.sqrt(df ** 2 + 2.25e-6)
        dl = (a5 + a6 * th) * 1e-4 * (p + e) * th ** 0.8
        n_o += S * shape(f0, df, dl)
    d = 5.6e-4 * (p + e) * th ** 0.8
    n_d = f * p * th ** 2 * (6.14e-5 / (d * (1 + (f / d) ** 2))
                             + 1.4e-12 * p * th ** 1.5 / (1 + 1.9e-5 * f ** 1.5))
    n_w = 0.0
    for f0, b1, b2, b3, b4, b5, b6 in wat:
        S = b1 * 1e-1 * e * th ** 3.5 * math.exp(b2 * (1 - th))
        df = b3 * 1e-4 * (p * th ** b4 + b5 * e * th ** b6)
        df = 0.535 * df + math.sqrt(0.217 * df ** 2 + 2.1316e-12 * f0 ** 2 / th)
        n_w += S * shape(f0, df, 0.0)
    return 0.1820 * f * (n_o + n_d), 0.1820 * f * n_w


# ---------------------------------------------------------------- P.835-7
def p835(z_km, rho0=7.5):
    """ITU-R reference atmosphere (P.835-7 Annex 1), 0 <= Z < 86 km:
    T (K), total P (hPa), water vapour density (g/m3)."""
    H = 6356.766 * z_km / (6356.766 + z_km)
    seg = [(0, 288.15, -6.5), (11, 216.65, 0.0), (20, 216.65, 1.0),
           (32, 228.65, 2.8), (47, 270.65, 0.0), (51, 270.65, -2.8),
           (71, 214.65, -2.0)]
    P = 1013.25
    for k, (h0, t0, L) in enumerate(seg):
        h1 = seg[k + 1][0] if k + 1 < len(seg) else 84.852
        hh = min(H, h1)
        if L == 0:
            Pn = P * math.exp(-34.1632 * (hh - h0) / t0)
        else:
            Pn = P * (t0 / (t0 + L * (hh - h0))) ** (34.1632 / L)
        T = t0 + L * (hh - h0)
        if H <= h1:
            P = Pn
            break
        P = Pn
    rho = rho0 * math.exp(-z_km / 2.0)
    e = rho * T / 216.7
    if e / P < 2e-6:                       # eq (8): constant mixing ratio
        rho = 2e-6 * P * 216.7 / T
    return T, P, rho


def refractivity_p453(T, P, rho):
    e = rho * T / 216.7
    return 77.6 * P / T - 5.6 * e / T + 3.75e5 * e / T ** 2      # eq (6)


# ---------------------------------------------------------------- P.838-3
KH = ([-5.33980, -0.35351, -0.23789, -0.94158],
      [-0.10008, 1.26970, 0.86036, 0.64552],
      [1.13098, 0.45400, 0.15354, 0.16817], -0.18961, 0.71147)
KV = ([-3.80595, -3.44965, -0.39902, 0.50167],
      [0.56934, -0.22911, 0.73042, 1.07319],
      [0.81061, 0.51059, 0.11899, 0.27195], -0.16398, 0.63297)
AH = ([-0.14318, 0.29591, 0.32177, -5.37610, 16.1721],
      [1.82442, 0.77564, 0.63773, -0.96230, -3.29980],
      [-0.55187, 0.19822, 0.13164, 1.47828, 3.43990], 0.67849, -1.95537)
AV = ([-0.07771, 0.56727, -0.20238, -48.2991, 48.5833],
      [2.33840, 0.95545, 1.14520, 0.791669, 0.791459],
      [-0.76284, 0.54039, 0.26809, 0.116226, 0.116479], -0.053739, 0.83433)


def p838_fit(f, tab, log_out):
    a, b, c, m, cc = tab
    lf = math.log10(f)
    s = sum(aj * math.exp(-((lf - bj) / cj) ** 2) for aj, bj, cj in zip(a, b, c))
    v = s + m * lf + cc
    return 10 ** v if log_out else v


def p838(f):
    return (p838_fit(f, KH, True), p838_fit(f, AH, False),
            p838_fit(f, KV, True), p838_fit(f, AV, False))


def p838_combined(f, elev_deg, tau_deg):
    kH, aH, kV, aV = p838(f)
    c = math.cos(math.radians(elev_deg)) ** 2 * math.cos(math.radians(2 * tau_deg))
    k = (kH + kV + (kH - kV) * c) / 2
    a = (kH * aH + kV * aV + (kH * aH - kV * aV) * c) / (2 * k)
    return k, a


# ---------------------------------------------------------------- ITU-R validation examples
def validation_examples(oxy, wat):
    """Compare gamma_p676 and p838 with the SG 3 validation workbook (8.3.1)."""
    wb = openpyxl.load_workbook(VALEX, read_only=True, data_only=True)
    out = {"workbook": VALEX.name}
    # P.676-13 SpAtt: oxygen and water sweep 1-350 GHz. The input p is used as the
    # dry pressure of eqs (1)-(9) (matches to machine precision only that way).
    ws = wb["P.676-13 SpAtt"]
    p, e, T = ws["E20"].value, ws["E21"].value, ws["E22"].value
    worst, ref = 0.0, {}
    for row in ws.iter_rows(min_row=34, max_row=383, values_only=True):
        f, go_r, gw_r = row[2], row[3], row[4]
        go, gw = gamma_p676(float(f), p, e, T, oxy, wat)
        worst = max(worst, abs(go / go_r - 1), abs(gw / gw_r - 1))
        if f in VALEX_KEEP:
            ref[str(f)] = {"oxygen": go_r, "water": gw_r}
    out["p676_spatt"] = {
        "condition": {"p_dry_hPa": p, "e_hPa": e, "T_K": T, "rho_gm3": ws["E23"].value},
        "frequencies_GHz": "1-350 step 1", "rows": 350,
        "worst_relative_error": float(f"{worst:.3g}"),
        "reference_dB_per_km": ref,
    }
    # P.838-3 Sp.Att: kH, kV, aH, aV, k, a, gamma_R for 14.25 and 29 GHz, tau 0 and 90 deg
    ws = wb["P.838-3 Sp.Att"]
    seen, worst, rows = set(), 0.0, []
    for r in ws.iter_rows(min_row=20, max_row=ws.max_row, values_only=True):
        if not isinstance(r[6], (int, float)):
            continue
        el, f, R, tau = r[5], r[6], r[7], r[8]
        key = (round(el, 9), f, R, tau)
        if key in seen:
            continue
        seen.add(key)
        kH, aH, kV, aV = p838(float(f))
        k, a = p838_combined(float(f), el, tau)
        got = (kH, kV, aH, aV, k, a, k * R ** a)
        worst = max(worst, max(abs(x / y - 1) for x, y in zip(got, r[9:16])))
        rows.append({"f_GHz": f, "elev_deg": el, "R_mm_h": R, "tau_deg": tau,
                     "k": r[13], "alpha": r[14], "gamma_dB_per_km": r[15]})
    out["p838_spatt"] = {"unique_rows": len(rows),
                         "worst_relative_error": float(f"{worst:.3g}"),
                         "reference": rows}
    return out


# ---------------------------------------------------------------- checks
def main():
    out = {}
    # P.453-14 eq (11): global reference profile, "terrestrial paths only"
    N0, h0 = 315.0, 7.35
    # ATM0 centre target: GEOM0 altitude 5 km, look 45 deg, flat world
    alt, look = 5.0, 45.0
    R = alt / math.cos(math.radians(look))
    dL_exp = 1e-6 * N0 * h0 * R / alt * (1 - math.exp(-alt / h0)) * 1e3
    # same path through P.835 + P.453 eq (6) (the Earth-space route of P.453 2.1)
    n = 5000
    integ = sum(refractivity_p453(*p835(alt * (k + 0.5) / n)) for k in range(n)) * alt / n
    dL_835 = 1e-6 * integ * R / alt * 1e3
    out["p453"] = {
        "N0": N0, "h0_km": h0,
        "atm0_centre_one_way_m_exponential": round(dL_exp, 4),
        "atm0_centre_one_way_m_p835_eq6": round(dL_835, 4),
        "ratio_p835_over_exponential": round(dL_835 / dL_exp, 4),
        "surface_N_p835_eq6": round(refractivity_p453(*p835(0.0)), 2),
    }
    for top in (12.0,):
        integ = sum(refractivity_p453(*p835(top * (k + 0.5) / n)) for k in range(n)) * top / n
        e_int = N0 * h0 * (1 - math.exp(-top / h0))
        out["p453"][f"column_0_{int(top)}km_ratio_p835_over_exponential"] = round(integ / e_int, 4)

    # P.676-13 + P.835-7
    oxy, wat = p676_tables()
    out["p676"] = {"oxygen_lines": len(oxy), "water_lines": len(wat)}
    T, P, rho = p835(0.0)
    e = rho * T / 216.7
    for f in (F_C, 10.0):
        go, gw = gamma_p676(f, P - e, e, T, oxy, wat)
        out["p676"][f"sea_level_ref_atm_{f}GHz_dB_per_km"] = {"oxygen": round(go, 5), "water": round(gw, 5)}
    # Fig. 1 condition: 1013.25 hPa total? (text: pressure 1013.25 hPa, 15 C, 7.5 g/m3)
    T15 = 288.15
    e15 = 7.5 * T15 / 216.7
    for label, pdry in (("p_dry_1013.25", 1013.25), ("p_total_1013.25", 1013.25 - e15)):
        go, gw = gamma_p676(10.0, pdry, e15, T15, oxy, wat)
        out["p676"][f"fig1_condition_10GHz_{label}"] = round(go + gw, 5)
    # ATM1 gas: straight leg from ground to 5 km at elevation 45 deg, round trip
    n = 2000
    A = 0.0
    for k in range(n):
        z = alt * (k + 0.5) / n
        T, P, rho = p835(z)
        e = rho * T / 216.7
        go, gw = gamma_p676(F_C, P - e, e, T, oxy, wat)
        A += (go + gw) * alt / n
    A_leg = A / math.sin(math.radians(look))
    out["p676"]["atm1_gas_round_trip_dB"] = round(2 * A_leg, 4)

    out["itu_validation_examples"] = validation_examples(oxy, wat)
    assert out["itu_validation_examples"]["p676_spatt"]["worst_relative_error"] < 1e-12
    assert out["itu_validation_examples"]["p838_spatt"]["worst_relative_error"] < 1e-12

    # P.838-3
    tab10 = {"kH": 0.01217, "aH": 1.2571, "kV": 0.01129, "aV": 1.2156}
    got10 = dict(zip(("kH", "aH", "kV", "aV"), p838(10.0)))
    out["p838"] = {
        "table5_10GHz": tab10,
        "eqs2_3_10GHz": {k: round(v, 5) for k, v in got10.items()},
        "eqs2_3_9.65GHz": {k: round(v, 5) for k, v in zip(("kH", "aH", "kV", "aV"), p838(F_C))},
    }
    Rr, hR = 10.0, 3.0
    Lrain = hR / math.sin(math.radians(look))
    leg = {}
    for pol, tau in (("H", 0.0), ("V", 90.0)):
        k, a = p838_combined(F_C, look, tau)
        leg[pol] = k * Rr ** a * Lrain
    out["p838"]["atm1_rain_round_trip_dB"] = {
        "HH": round(2 * leg["H"], 3), "VV": round(2 * leg["V"], 3),
        "HV": round(leg["H"] + leg["V"], 3), "leg_path_km": round(Lrain, 4)}
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
