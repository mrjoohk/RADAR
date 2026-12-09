"""UF-08-25 reference_dielectric: independent reference permittivity (REQ-026, P12-D8).

Independence rule: this module imports nothing from radarsim.scattering, radarsim.scene or radarsim.config and
keeps its own transcription of every coefficient (copied again from the source pages recorded in
evidence_pack/p1_scattering/p1a13_source_check/). Agreement with the chain to 1e-12 detects transcription errors.
"""
from __future__ import annotations

import math

from ..errors import EvaluationError

# Hallikainen et al. 1985 (IEEE TGRS GE-23(1) pp. 25-34): rows used per Q-28; keyed by part and term.
# term "a": constant, "b": m_v, "c": m_v^2; each term = x0 + x1 * sand_pct + x2 * clay_pct
_HALLIKAINEN = {
    1.4: {"real": {"a": (2.862, -0.012, 0.001), "b": (3.803, 0.462, -0.341), "c": (119.006, -0.500, 0.633)},
          "imag": {"a": (0.356, -0.003, -0.008), "b": (5.507, 0.044, -0.002), "c": (17.753, -0.313, 0.206)}},
    6.0: {"real": {"a": (1.993, 0.002, 0.015), "b": (38.086, -0.176, -0.633), "c": (10.720, 1.256, 1.522)},
          "imag": {"a": (-0.123, 0.002, 0.003), "b": (7.502, -0.058, -0.116), "c": (2.942, 0.452, 0.543)}},
    8.0: {"real": {"a": (1.997, 0.002, 0.018), "b": (25.579, -0.017, -0.412), "c": (39.793, 0.723, 0.941)},
          "imag": {"a": (-0.201, 0.003, 0.003), "b": (11.266, -0.085, -0.155), "c": (0.194, 0.584, 0.581)}},
    10.0: {"real": {"a": (2.502, -0.003, -0.003), "b": (10.101, 0.221, -0.004), "c": (77.482, -0.061, -0.135)},
           "imag": {"a": (-0.070, 0.000, 0.001), "b": (6.620, 0.015, -0.081), "c": (21.578, 0.293, 0.332)}},
}
_SRC_HALLIKAINEN = ("Hallikainen 1985 TGRS GE-23(1):25-34 polynomial; rows 1.4/6/8/10 GHz (secondary sources, "
                    "Q-28) [unvalidated: original not read, P1-A13]")
_SRC_KS = "Klein & Swift 1977 TAP AP-25(1):104-111 eqs. (5),(8),(9)-(18); eps_inf 4.9, alpha 0"
_SRC_MW = "Meissner & Wentz 2004 TGRS 42(9):1836-1849 eqs. (6)-(8),(11)-(17), Tables 3 and 6 (RSS manuscript)"
_ITU = {"concrete": {"a": 5.24, "b": 0.0, "c": 0.0462, "d": 0.7822, "f_ghz": (1.0, 100.0), "page": 25},
        "asphalt": {"a": 4.83, "b": 0.0, "c": 0.0108, "d": 1.3969, "f_ghz": (1.0, 40.0), "page": 26}}
# measured values reported by the originals for a (material, conditions, frequency) combination; none could be
# read for the combinations used here (Hallikainen original unavailable), so predictions report measured = None
_MEASURED: dict = {}
_APPLICABLE = {"hallikainen1985": "soil", "klein_swift1977": "water", "meissner_wentz2004": "water",
               "itu_p2040_4": ("concrete", "asphalt"), "pec": "metal"}


def _hallikainen(soil: dict, f_ghz: float) -> complex:
    keys = sorted(_HALLIKAINEN)
    f = min(max(f_ghz, keys[0]), keys[-1])
    lo = max(k for k in keys if k <= f)
    hi = min(k for k in keys if k >= f)
    w = 0.0 if hi == lo else (f - lo) / (hi - lo)
    sand, clay, mv = soil["sand_pct"], soil["clay_pct"], soil["mv"]

    def part(name):
        total = 0.0
        for power, term in enumerate(("a", "b", "c")):
            x = [(1.0 - w) * u + w * v for u, v in zip(_HALLIKAINEN[lo][name][term], _HALLIKAINEN[hi][name][term])]
            total += (x[0] + x[1] * sand + x[2] * clay) * mv ** power
        return total
    return complex(part("real"), -part("imag"))


def _klein_swift(water: dict, f_hz: float) -> complex:
    S, T = float(water["salinity_ppt"]), float(water["temp_c"])
    if S == 0.0:
        static = 88.045 + T * (-0.4147 + T * (6.295e-4 + T * 1.075e-5))
        cond = 0.0
    else:
        static = (87.134 + T * (-1.949e-1 + T * (-1.276e-2 + T * 2.491e-4))) * \
                 (1.0 + 1.613e-5 * S * T + S * (-3.656e-3 + S * (3.210e-5 + S * -4.232e-7)))
        D = 25.0 - T
        beta = 2.033e-2 + D * (1.266e-4 + D * 2.464e-6) - S * (1.849e-5 + D * (-2.551e-7 + D * 2.551e-8))
        cond = S * (0.182521 + S * (-1.46192e-3 + S * (2.09324e-5 + S * -1.28205e-7))) * math.exp(-D * beta)
    relax = (1.768e-11 + T * (-6.086e-13 + T * (1.104e-14 + T * -8.111e-17))) * \
            (1.0 + 2.282e-5 * S * T + S * (-7.638e-4 + S * (-7.760e-6 + S * 1.105e-8)))
    omega = 2.0 * math.pi * f_hz
    return 4.9 + (static - 4.9) / complex(1.0, omega * relax) - 1j * cond / (omega * 8.854e-12)


def _meissner_wentz(water: dict, f_hz: float) -> complex:
    S, T = float(water["salinity_ppt"]), float(water["temp_c"])
    nu = f_hz / 1e9
    a = (5.7230e0, 2.2379e-2, -7.1237e-4, 5.0478e0, -7.0315e-2, 6.0059e-4, 3.6143e0, 2.8841e-2, 1.3652e-1,
         1.4825e-3, 2.4166e-4)                                                            # Table 3
    b = (-3.56417e-3, 4.74868e-6, 1.15574e-5, 2.39357e-3, -3.13530e-5, 2.52477e-7, -6.28908e-3, 1.76032e-4,
         -9.22144e-5, -1.99723e-2, 1.81176e-4, -2.04265e-3, 1.57883e-4)                    # Table 6
    es0 = (3.70886e4 - 8.2168e1 * T) / (4.21854e2 + T)                                     # (7)
    e10 = a[0] + a[1] * T + a[2] * T * T                                                   # (8)
    n10 = (45.0 + T) / (a[3] + a[4] * T + a[5] * T * T)
    ei0 = a[6] + a[7] * T
    n20 = (45.0 + T) / (a[8] + a[9] * T + a[10] * T * T)
    es = es0 * math.exp(b[0] * S + b[1] * S * S + b[2] * T * S)                            # (17)
    n1 = n10 * (1.0 + S * (b[3] + b[4] * T + b[5] * T * T))
    e1 = e10 * math.exp(b[6] * S + b[7] * S * S + b[8] * T * S)
    n2 = n20 * (1.0 + S * (b[9] + b[10] * T))
    ei = ei0 * (1.0 + S * (b[11] + b[12] * T))
    if S == 0.0:
        sig = 0.0
    else:
        s35 = 2.903602 + 8.607e-2 * T + 4.738817e-4 * T ** 2 - 2.991e-6 * T ** 3 + 4.3047e-9 * T ** 4   # (12)
        r15 = S * (37.5109 + 5.45216 * S + 1.4409e-2 * S * S) / (1004.75 + 182.283 * S + S * S)        # (13)
        al0 = (6.9431 + 3.2841 * S - 9.9486e-2 * S * S) / (84.850 + 69.024 * S + S * S)               # (15)
        al1 = 49.843 - 0.2276 * S + 0.198e-2 * S * S                                                  # (16)
        sig = s35 * r15 * (1.0 + al0 * (T - 15.0) / (al1 + T))                                        # (11), (14)
    return (es - e1) / complex(1.0, nu / n1) + (e1 - ei) / complex(1.0, nu / n2) + ei - 1j * sig * 17.97510 / nu


def reference_dielectric(material_spec: dict, f_c_hz: float, model: str):
    """Reference permittivity, measured value (if published) and source string (UF-08-25).

    Args:
        material_spec: same form as UF-03-12.
        f_c_hz: Hz.
        model: hallikainen1985 | klein_swift1977 | meissner_wentz2004 | itu_p2040_4 | pec | user.
    Returns:
        (eps complex eps' - j eps'' or "pec", measured complex | None, source str).
    Raises:
        EvaluationError: model not applicable to the material.
    """
    spec = dict(material_spec or {})
    name = spec.get("name", "user" if "eps" in spec else None)
    if model == "user":
        if "eps" not in spec:
            raise EvaluationError("dielectric", "model not applicable")
        e = spec["eps"]
        eps = complex(e.real, -abs(e.imag)) if isinstance(e, complex) else complex(float(e[0]), -float(e[1]))
        return eps, None, "user eps"
    want = _APPLICABLE.get(model)
    if want is None or (name not in want if isinstance(want, tuple) else name != want):
        raise EvaluationError("dielectric", "model not applicable")
    if model == "pec":
        return "pec", None, "perfect conductor"
    if model == "hallikainen1985":
        return _hallikainen(spec["soil"], f_c_hz / 1e9), _MEASURED.get(("soil", f_c_hz)), _SRC_HALLIKAINEN
    if model == "klein_swift1977":
        return complex(_klein_swift(spec["water"], f_c_hz)), None, _SRC_KS
    if model == "meissner_wentz2004":
        return complex(_meissner_wentz(spec["water"], f_c_hz)), None, _SRC_MW
    c = _ITU[name]
    g = f_c_hz / 1e9
    if not c["f_ghz"][0] <= g <= c["f_ghz"][1]:
        raise EvaluationError("dielectric", "no sourced value for band")
    sigma = c["c"] * g ** c["d"]
    return (complex(c["a"] * g ** c["b"], -17.98 * sigma / g), None,
            f"ITU-R P.2040-4 Table 3, p. {c['page']} ({name})")

