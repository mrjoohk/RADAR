# Source check — Elfouhaily et al. (1997) wind-wave spectrum (P1-A43, P15-D8, 2026-12-17)

Source: T. Elfouhaily, B. Chapron, K. Katsaros, D. Vandemark, "A unified directional spectrum for long and short
wind-driven waves", J. Geophys. Res. 102(C7), 15781–15796, 1997. Read from the Ifremer open archive copy
(archimer.ifremer.fr/doc/00091/20226, file 17877.pdf, 1,056,506 bytes, sha256
50fe069ada389d3367590a2c99d9d5cfee474646948413012d95e2539fcff6a2; download approved by the user 2026-12-17). The
scan was rendered with PyMuPDF (installed with user approval). The PDF is not kept in the repository.

Each item below compares the formula used in `feasibility/bragg_elfouhaily.py` (written from memory before the check) with
the paper.

| Item | Paper | Used before the check | Result |
|---|---|---|---|
| Omnidirectional spectrum | S = k⁻³(B_l + B_h), eq. (30) | same | match |
| Long-wave curvature | B_l = ½ α_p (c_p/c) F_p, eq. (31) | same | match |
| Long-wave side effect | F_p = L_PM J_p exp{−(Ω/√10)(√(k/k_p) − 1)}, eq. (32) | same | match |
| α_p | 6×10⁻³ √Ω, eq. (34) (the older Donelan–Pierson form 0.006 Ω^0.55 of section 3.1 is not the paper's model) | 6×10⁻³ √Ω | match |
| L_PM, J_p, Γ, σ, γ, k_p | eqs. (2), (3) and the list below them: L_PM = exp{−(5/4)(k_p/k)²}, J_p = γ^Γ, Γ = exp{−(√(k/k_p) − 1)²/(2σ²)}, σ = 0.08(1 + 4Ω_c⁻³), γ = 1.7 (0.84 < Ω_c < 1), 1.7 + 6 log Ω_c (1 < Ω_c < 5), k_p = k₀Ω_c², k₀ = g/U10² | same | match |
| Short-wave curvature | B_h = ½ α_m (c_m/c) F_m, eq. (40) | same | match |
| Short-wave side effect | F_m = exp{−¼(k/k_m − 1)²}, eq. (41) | L_PM·J_p·exp{−¼(k/k_m − 1)²} | **differs; corrected to eq. (41)** |
| α_m | 10⁻²[1 + ln(u*/c_m)] for u* < c_m, 10⁻²[1 + 3 ln(u*/c_m)] for u* > c_m, eq. (44) | same | match |
| c_m, k_m | c_m = √(2g/k_m) = 0.23 m/s, k_m = 370 rad/m (text near eqs. (24), (40), (59)) | 0.23 m/s, 370 rad/m | match |
| Dispersion | ω² = gk(1 + (k/k_m)²), eq. (24) | same | match |
| Spreading | Φ(k, φ) = (1/2π)[1 + Δ(k) cos 2φ], eq. (49); Δ = tanh{a₀ + a_p (c/c_p)^2.5 + a_m (c_m/c)^2.5}, eq. (57); a₀ = ln 2/4, a_p = 4, a_m = 0.13 u*/c_m, eq. (59) | same | match |
| Friction velocity | u* = √C_d10N · U10, eq. (61); the paper takes C_d10N from Garratt (1977) or Wu (1982) without printing it | Wu (1982): C_d = (0.8 + 0.065 U10)·10⁻³ | not in the paper; Wu (1982) is our choice (P1-A43) |
| Inverse wave age | fully developed Ω_c = 0.84 (section 3.1, eq. (37) asymptote) | 0.84 | match |

Effect of the F_m correction (feasibility rerun, `feasibility/bragg_elfouhaily_20261217.txt`): Bragg σ⁰ unchanged at the
printed 0.1 dB precision (Bragg wavenumbers 27–290 rad/m are far above k_p, where L_PM·J_p ≈ 1); mean-square slope
0.0319 / 0.0608 / 0.0848 at U10 = 5 / 10 / 15 m/s, 11.5 / 12.2 / 6.3 % above the Cox–Munk clean-surface fit.

Not checked against an original here: the Cox–Munk fit (0.003 + 5.12·10⁻³ U10) used only as a plausibility reference,
and the Wu (1982) drag coefficient.
