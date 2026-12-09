"""UF-03-12 material_record: complex permittivity from a material spec at the centre frequency (REQ-026, Q-28).

Sources (evidence_pack/p1_scattering/p1a13_source_check/):
- soil: Hallikainen et al. 1985, IEEE TGRS GE-23(1) pp. 25-34. Original not read (P1-A13); coefficient rows are
  taken from secondary sources and only the rows on which two or more secondary sources agree are used
  (1.4, 6, 8, 10 GHz; Q-28). 6 GHz eps'' c1 = +0.452 follows the neighbouring-row trend (P1-A17).
- water: Klein & Swift 1977, IEEE TAP AP-25(1) pp. 104-111, eqs. (5), (8), (9)-(18), eps_inf = 4.9, alpha = 0.
- concrete, asphalt: ITU-R P.2040-4 Table 3 (concrete p. 25, asphalt p. 26).
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import SceneError
from ..types import MaterialRecord

GHZ = 1e9
EPS0_KS77 = 8.854e-12          # F/m, as printed in Klein & Swift 1977 p. 106

# Hallikainen 1985 polynomial rows: f_GHz -> (eps' row, eps'' row); each row (a0, a1, a2, b0, b1, b2, c0, c1, c2)
# eps = (a0 + a1 S + a2 C) + (b0 + b1 S + b2 C) m_v + (c0 + c1 S + c2 C) m_v^2, S/C in percent, m_v in cm3/cm3
HALLIKAINEN_ROWS = {
    1.4: ((2.862, -0.012, 0.001, 3.803, 0.462, -0.341, 119.006, -0.500, 0.633),
          (0.356, -0.003, -0.008, 5.507, 0.044, -0.002, 17.753, -0.313, 0.206)),
    6.0: ((1.993, 0.002, 0.015, 38.086, -0.176, -0.633, 10.720, 1.256, 1.522),
          (-0.123, 0.002, 0.003, 7.502, -0.058, -0.116, 2.942, 0.452, 0.543)),
    8.0: ((1.997, 0.002, 0.018, 25.579, -0.017, -0.412, 39.793, 0.723, 0.941),
          (-0.201, 0.003, 0.003, 11.266, -0.085, -0.155, 0.194, 0.584, 0.581)),
    10.0: ((2.502, -0.003, -0.003, 10.101, 0.221, -0.004, 77.482, -0.061, -0.135),
           (-0.070, 0.000, 0.001, 6.620, 0.015, -0.081, 21.578, 0.293, 0.332)),
}
HALLIKAINEN_SOURCE = ("Hallikainen et al. 1985 IEEE TGRS GE-23(1) pp. 25-34, rows 1.4/6/8/10 GHz from secondary "
                      "sources (IJRASET 2024 Tables 3-4; JPL DESCANSO eq. 5.1-17; ISPRS Annals IV-5 2018 eqs. 6-10; "
                      "DLR FB 2008-20 Table 3.1) [unvalidated: original not read, P1-A13/P1-A17]")
KLEIN_SWIFT_SOURCE = "Klein & Swift 1977 IEEE TAP AP-25(1) pp. 104-111, eqs. (5), (8), (9)-(18), eps_inf = 4.9"
# ITU-R P.2040-4 Table 3: eps' = a f^b, sigma = c f^d (f in GHz), eps'' = 17.98 sigma / f; valid band in GHz
ITU_TABLE3 = {
    "concrete": (5.24, 0.0, 0.0462, 0.7822, (1.0, 100.0), "ITU-R P.2040-4 Table 3, p. 25"),
    "asphalt": (4.83, 0.0, 0.0108, 1.3969, (1.0, 40.0), "ITU-R P.2040-4 Table 3, p. 26"),
}
SOURCES = {"hallikainen1985": HALLIKAINEN_SOURCE, "klein_swift1977": KLEIN_SWIFT_SOURCE,
           "itu_p2040_4": "ITU-R P.2040-4 Table 3 (concrete p. 25, asphalt p. 26)", "pec": "perfect conductor",
           "user": "user eps"}
NAMES = ("soil", "water", "concrete", "asphalt", "metal")


def _poly(row, sand: float, clay: float, mv: float) -> float:
    a0, a1, a2, b0, b1, b2, c0, c1, c2 = row
    return (a0 + a1 * sand + a2 * clay) + (b0 + b1 * sand + b2 * clay) * mv + (c0 + c1 * sand + c2 * clay) * mv * mv


def _soil(spec: dict, f_ghz: float) -> tuple[complex, bool]:
    mv, sand, clay = float(spec["mv"]), float(spec["sand_pct"]), float(spec["clay_pct"])
    freqs = sorted(HALLIKAINEN_ROWS)
    if f_ghz <= freqs[0] or f_ghz >= freqs[-1]:
        row = HALLIKAINEN_ROWS[freqs[0] if f_ghz <= freqs[0] else freqs[-1]]
        er, ei = _poly(row[0], sand, clay, mv), _poly(row[1], sand, clay, mv)
        return complex(er, -ei), not (f_ghz == freqs[0] or f_ghz == freqs[-1])
    if f_ghz in HALLIKAINEN_ROWS:
        row = HALLIKAINEN_ROWS[f_ghz]
        return complex(_poly(row[0], sand, clay, mv), -_poly(row[1], sand, clay, mv)), False
    hi = next(f for f in freqs if f > f_ghz)
    lo = freqs[freqs.index(hi) - 1]
    w = (f_ghz - lo) / (hi - lo)
    rows = [tuple((1.0 - w) * x + w * y for x, y in zip(HALLIKAINEN_ROWS[lo][j], HALLIKAINEN_ROWS[hi][j]))
            for j in (0, 1)]
    return complex(_poly(rows[0], sand, clay, mv), -_poly(rows[1], sand, clay, mv)), False


def _klein_swift(spec: dict, f_hz: float) -> tuple[complex, bool]:
    s, t = float(spec["salinity_ppt"]), float(spec["temp_c"])
    if s == 0.0:
        eps_s = 88.045 - 0.4147 * t + 6.295e-4 * t ** 2 + 1.075e-5 * t ** 3                       # (8)
        sigma = 0.0
    else:
        eps_t = 87.134 - 1.949e-1 * t - 1.276e-2 * t ** 2 + 2.491e-4 * t ** 3                    # (14)
        a_st = 1.000 + 1.613e-5 * s * t - 3.656e-3 * s + 3.210e-5 * s ** 2 - 4.232e-7 * s ** 3     # (15)
        eps_s = eps_t * a_st                                                                     # (13)
        delta = 25.0 - t                                                                         # (10)
        beta = (2.033e-2 + 1.266e-4 * delta + 2.464e-6 * delta ** 2
                - s * (1.849e-5 - 2.551e-7 * delta + 2.551e-8 * delta ** 2))                     # (11)
        sigma25 = s * (0.182521 - 1.46192e-3 * s + 2.09324e-5 * s ** 2 - 1.28205e-7 * s ** 3)    # (12)
        sigma = sigma25 * math.exp(-delta * beta)                                                # (9)
    tau0 = 1.768e-11 - 6.086e-13 * t + 1.104e-14 * t ** 2 - 8.111e-17 * t ** 3                   # (17)
    b_st = 1.000 + 2.282e-5 * s * t - 7.638e-4 * s - 7.760e-6 * s ** 2 + 1.105e-8 * s ** 3         # (18)
    tau = tau0 * b_st                                                                            # (16)
    w = 2.0 * math.pi * f_hz
    eps = 4.9 + (eps_s - 4.9) / (1.0 + 1j * w * tau) - 1j * sigma / (w * EPS0_KS77)              # (5), alpha = 0
    outside = (f_hz >= 8.0 * GHZ or (s > 0.0 and not 4.0 <= s <= 35.0) or not 5.0 <= t <= 30.0)
    return complex(eps), outside


def _itu(name: str, f_hz: float, target_id: str | None) -> complex:
    a, b, c, d, (lo, hi), _ = ITU_TABLE3[name]
    g = f_hz / GHZ
    if not lo <= g <= hi:
        raise SceneError("no sourced dielectric value for band", target_id)
    return complex(a * g ** b, -17.98 * (c * g ** d) / g)


def material_record(material_spec: dict, f_c_hz: float, target_id: str | None = None) -> MaterialRecord:
    """Build the MaterialRecord of one validated material spec at f_c (UF-03-12).

    Args:
        material_spec: IF-01 validated dict, {name, soil | water} or {eps: [eps', eps'']}.
        f_c_hz: centre frequency, Hz, [1e9, 12e9].
        target_id: owner surface id (error reporting).
    Returns:
        MaterialRecord with eps = eps' - j eps'' (None for metal).
    Raises:
        SceneError: invalid spec, no sourced value for the band, or a result outside eps' >= 1, eps'' >= 0.
    """
    spec = dict(material_spec or {})
    f = float(f_c_hz)
    if "eps" in spec and spec.get("name") is None:
        e = spec["eps"]
        if np.iscomplexobj(e) and np.ndim(e) == 0:          # already complex: keep the loss sign convention
            e = complex(e)
            eps = complex(e.real, -abs(e.imag))
        else:                                                # [eps', eps''] (REQ-026 input form)
            eps = complex(float(e[0]), -float(e[1]))
        if not (math.isfinite(eps.real) and math.isfinite(eps.imag)) or eps.real < 1.0:
            raise SceneError("invalid material spec (eps)", target_id)
        return MaterialRecord("user", eps, False, "user", False)
    name = spec.get("name")
    try:
        if name == "metal":
            return MaterialRecord("metal", None, True, "pec", False)
        if name == "soil":
            eps, extrap = _soil(spec["soil"], f / GHZ)
            model = "hallikainen1985"
        elif name == "water":
            eps, extrap = _klein_swift(spec["water"], f)
            model = "klein_swift1977"
        elif name in ITU_TABLE3:
            eps, extrap, model = _itu(name, f, target_id), False, "itu_p2040_4"
        else:
            raise SceneError("invalid material spec", target_id)
    except (KeyError, TypeError) as exc:
        raise SceneError(f"invalid material spec ({exc})", target_id) from None
    if not (math.isfinite(eps.real) and math.isfinite(eps.imag)) or eps.real < 1.0 or -eps.imag < 0.0:
        raise SceneError(f"dielectric model out of physical range (eps = {eps.real:.4g} - j{-eps.imag:.4g})",
                         target_id)
    return MaterialRecord(name, eps, False, model, bool(extrap))
