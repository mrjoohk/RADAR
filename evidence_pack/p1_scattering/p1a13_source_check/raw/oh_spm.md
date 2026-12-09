# P1-A13 source verification: Oh (1992) empirical model and first-order SPM normalization

Read-only research. Nothing was installed and no project files were edited. Every formula below was read from a page or file opened during this task. Labels: ORIGINAL = the author's own publication or code; SECONDARY = someone else restating it.

## (a) Sources read

| # | Source | Label | URL | How it was read |
|---|---|---|---|---|
| S1 | Y. Oh, K. Sarabandi, F. T. Ulaby, "An Empirical Model and an Inversion Technique for Radar Scattering from Bare Soil Surfaces", IEEE TGRS 30(2):370-381, Mar 1992 (full 12-page scan) | ORIGINAL | https://web.eecs.umich.edu/~saraband/KSIEEE/J107IEEETGRSMar92Oh.pdf (linked from co-author Sarabandi's publication page https://web.eecs.umich.edu/~saraband/journal.html) | Page images extracted and read visually, with equations zoomed. Deep Blue returned HTTP 403, so this copy was used instead. |
| S2 | I. Hajnsek, "Inversion of Surface Parameters Using Polarimetric SAR", Dissertation, DLR-Forschungsbericht 2001-30 (DLR elib 6080) | ORIGINAL for the dissertation; SECONDARY stand-in for the 2003 TGRS paper (same first author) | https://elib.dlr.de/6080/1/diss_hajnsek.pdf | Pages rendered (printed pp. 106-111) and equations read visually. |
| S3 | Ulaby and Long (2014) companion MATLAB code: `module10_1.m` (Code 10.1 I2EM backscatter, which calls Code 10.3 `I2EM_Bistat_model` and `roughness_spectrum`) | ORIGINAL code from the book's authors. It is code, not the book text. | https://mrs.eecs.umich.edu/code_overviews/module10_1.m (page: https://mrs.eecs.umich.edu/code_overviews/code10_1.html) | Source read. The n=1 term was ported to Python and checked numerically against SPM (section d). |
| S4 | K. Sarabandi, EECS 730 lecture notes "Electromagnetic Scattering By Random Rough Surfaces" (W09) | SECONDARY (course notes) | http://www.eecs.umich.edu/courses/eecs730/lect/ROUGH_W09_port.pdf | Pages 22, 26 and 34 rendered and read. |
| S5 | M. A. Karam, R. S. McDonough, ITU Journal: ICT Discoveries 2(1), 2019, Article 7 | SECONDARY | https://itu.int/dms_pub/itu-s/opb/journal/S-JOURNAL-ICTS.V2I1-2019-7-PDF-E.pdf | Pages 2-3 rendered and read. |

**Not readable in this task:**
- Hajnsek, Pottier, Cloude, TGRS 41(4):727-744, 2003. IEEE Xplore is paywalled, ResearchGate and Academia.edu returned 403, and no copy exists on DLR elib.
- Ulaby and Long 2014 book text.
- Ulaby, Moore, Fung vols. II/III. archive.org copies are restricted-access loans.
- Fung 1994.
- Tsang, Kong, Shin 1985.
- PMC7323588, which is behind a CAPTCHA (not bypassed).
- core.ac.uk copies, which returned 403.

## (b) Verbatim formulas

### Part 1: Oh et al. 1992 (S1, ORIGINAL)

- **Eq. (4), p. 376:** `q ≜ σ°_hv/σ°_vv = 0.23 √Γ₀ [1 − exp(−ks)]`
  - The Fig. 11 legend on p. 376 prints the same thing as `q=0.23*Γo^0.5 (1-exp(-ks))`.
- **Eq. (5), p. 376:** `Γ₀ = | (1 − √ε_r) / (1 + √ε_r) |²`. The paper calls it "the Fresnel reflectivity of the surface at nadir".
- **Eq. (6), p. 377:** `√p ≜ √(σ°_hh/σ°_vv) = 1 − (2θ/π)^[1/3Γ₀] · exp(−ks)`, "where θ is the incidence angle in radians."
  - Squared, this is `p = [1 − (2θ/π)^(1/(3Γ₀)) e^(−ks)]²`.
  - The exponent prints as `[1/3Γ₀]`. Eq. (11) writes it as `1/3Γ₀`, i.e. 1/(3Γ₀).
- **Eq. (7), p. 377:** `σ°_vv(θ, ε_r, ks) = (g cos³θ / √p) · [Γ_v(θ) + Γ_h(θ)]`
- **Eq. (8), p. 377:** `g = 0.7 [1 − exp(−0.65 (ks)^1.8)]`
- **Eq. (9), p. 377:** `σ°_hh(θ, ε_r, ks) = g √p cos³θ [Γ_v(θ) + Γ_h(θ)]`
- **Eq. (10), p. 377:** `σ°_hv(θ, ε_r, ks) = q σ°_vv(θ, ε_r, ks)`
- **Eq. (11), p. 379 (inversion, eliminating ks):** `(2θ/π)^(1/3Γ₀) · [1 − q/(0.23√Γ₀)] + √p − 1 = 0`

**Which reflectivities:**
- Γ₀ is the nadir reflectivity of Eq. (5) and appears only in p and q.
- Γ_v(θ) and Γ_h(θ) appear only in σ°_vv and σ°_hh. The paper describes them in words only (p. 377): "both σ°_vv and σ°_hh are proportional to the average of the vertically and horizontally polarized Fresnel reflectivities of the surface at the incidence angle θ."
- The paper prints no explicit formula for Γ_v(θ) or Γ_h(θ).
- The model contains no kl.

**Every constant:** 0.23, 1/2 (the square root on Γ₀), 2/π, 1/(3Γ₀), 0.7, 0.65, 1.8, cos³θ, and the 1/√p and √p factors.

**Table IV, p. 375 (Oh's SPM comparison):**
- Gaussian `exp[−ξ²/l²]` → `W(2k sinθ) = (l²/2)·exp[−(kl sinθ)²]`
- Exponential `exp[−|ξ|/l]` → `W(2k sinθ) = (l²/2)·[1 + (2kl sinθ)²]^−1`
- Measured → "Fourier Transform of ρ(ξ)"

Table IV gives no σ⁰ formula; the paper cites [5] (Ulaby, Moore, Fung) for the expressions. See the discrepancy in (d).

**Other definitions from S1:**
- Eq. (1), p. 372: Gaussian height pdf.
- Eq. (2), p. 372: `ρ(ξ) = exp[−|ξ|/l]`.
- Eq. (3), p. 372: `ρ(ξ) = exp[−ξ²/l²]`.
- p. 373: rms slope `m = s/l` (exponential) and `m = √2 s/l` (Gaussian).

### Part 2(a): Bragg coefficients, Hajnsek (S2, from the dissertation, not the 2003 TGRS paper)

- **Eq. (6.1), p. 106:** `[S] = [[S_HH, S_HV],[S_VH, S_VV]] = m_s [[R_S(θ,ε), 0],[0, R_P(θ,ε)]]`
  - m_s is the "backscatter amplitude containing the information about the roughness".
  - R_S and R_P are "Bragg scattering coefficients perpendicular and parallel to the incidence plane".
  - θ is the local incidence angle.
- **Eq. (6.2), p. 107:**
  - `R_S = (cosθ − √(ε − sin²θ)) / (cosθ + √(ε − sin²θ))`
  - `R_P = (ε − 1)(sin²θ − ε(1 + sin²θ)) / (ε cosθ + √(ε − sin²θ))²`
- R_S equals the Fresnel h coefficient. R_S corresponds to HH and R_P to VV.
- The dissertation restates Oh as Eq. (6.3) `p = (1 − (2θ/π)^(1/3Γ⁰) · e^(−ks))²` and Eq. (6.4) `q = 0.23 √Γ⁰ (1 − e^(−ks))` (pp. 110-111). These agree with S1.

### Part 2(b): first-order SPM normalization

**S3, Ulaby/Long code (ORIGINAL code), function `roughness_spectrum`:**
- Exponential: `wn(n) = L.^2 / n.^2 .* (1+(wvnb.*L/n).^2).^(-1.5)`
- Gaussian: `wn(n) = L.^2/(2*n) .* exp(-(wvnb.*L).^2 ./(4*n))`
- In backscatter (ths = thi, phs = 180), `wvnb = k*sqrt((ss*cfs - s*cf)^2 + ...)` = 2k sinθ.
- I2EM sum: `sigma = Σ_n |I(n)|² · wn(n)/n! · sig^(2n) · k^2/2 · exp(-sig^2 (kz^2+ksz^2))`, with shadowing factor and transition reflectivities.

**S4, lecture notes (SECONDARY):**
- p. 26 defines `W(k⊥) = lim_{A→∞} (1/A)⟨|F(k⊥)|²⟩`, where F is the Fourier transform of f(x,y) written as `∫∫ dx'dy' e^{i(k⊥−k⊥ⁱ)·r⊥} f` (no 2π factor).
- p. 34: `σ⁰_hhhh = (4/π) k₀⁴ cos⁴θᵢ |R_h|² W(−2k⊥ⁱ)`, with σ⁰_vvvv correspondingly.
- p. 26 (a different section) gives a bistatic form with prefactor `16π k₀⁴ cos²θ_s cos²θ_i`. The two sections evidently use different F/W scalings; I did not resolve this, so treat S4 as indicative only.

**S5, Karam and McDonough (SECONDARY):**
- Eq. (3): `W(κ) = (σ/2π)² ∫ dρ C(ρ) e^{jκ·ρ}`
- Eq. (4): `W(κ) = (σ²/4π) exp{−¼κ²ℓ²}`
- Eq. (12): `γ_pq^SPM = 8 (k² cosθ_s cosθ_i)² |g_pq|² W(k_xy)`
- Eq. (15): `γ_pq^SPM = (2k²σℓ cosθ_s cosθ_i)² |g_pq|² exp{−k_xy²ℓ²/4}`
- These are **internally inconsistent**. Eq. (12) combined with Eq. (4) gives a 2σ²ℓ²/π coefficient, while Eq. (15) gives 4σ²ℓ². This is a 2π mismatch. Do not use S5 for constants.

## (c) Data and validity ranges (S1 unless noted)

**Frequencies:**
- Table I (p. 371) gives centre frequencies L = 1.50 GHz (0.3 GHz bandwidth), C = 4.75 GHz and X = 9.50 GHz (0.5 GHz bandwidth each).
- The p. 370 text says "1.25, 4.75, and 9.5 GHz". The paper is internally inconsistent; Tables II-III and all figures use 1.5 GHz.
- S2 restates the frequencies as "1.5, 4.5 and 9.5 GHz" (secondary error).

**Incidence angles:** 10° to 70° (abstract). Samples at 10°, 20°, 30° (90 samples) and 40° to 70° (60 samples) (p. 371).

**Surfaces (Table II, p. 372):** four surfaces, S1-S4.
- s = 0.40, 0.32, 1.12, 3.02 cm.
- l = 8.4, 9.9, 8.4, 8.8 cm.
- ks ranges from 0.10 to 6.01 and kl from 2.6 to 19.7 (the 12 surface/frequency combinations).
- S1-S3 are closer to exponential ACF; S4 is closer to Gaussian.

**Moisture (Table III, p. 372):**
- m_v top layer 0.09-0.31; 4 cm depth 0.19-0.33.
- ε_r was measured at 4.8 GHz with a dielectric probe.
- m_v comes from the Hallikainen et al. model [11].

**Stated model ranges:**
- p. 376: "0.1 < ks < 6.0, 2.6 < kℓ < 19.7, and 0.09 < m_v < 0.31".
- p. 380, conclusion 4: "very good agreement ... over the ranges 0.1 ≤ ks ≤ 6, 2.5 ≤ kl ≤ 20, and 0.09 ≤ m_v ≤ 0.31", and "equally applicable" to data outside those ranges.
- p. 379: "we cannot ascertain its applicability or the applicability of the inversion model for surfaces with kl outside this range" (2.6 < kl < 19.7).

**Angular applicability (p. 377):** the model has no coherent term, so "its range of applicability does not include the angular range below 20° for smooth surfaces". For rough surfaces (S4) it "may be used at all angles between 0° and 70°".

**Inversion:** cannot estimate ks for ks > 3, because p and q saturate there (pp. 379-380).

**Independent validation:**
- Independent Data Set II, with s adjusted to 0.7 cm.
- Yamasaki 60 GHz data, ks = 0.16, 0.64, 1.75 (p. 378). The Fig. 16 caption's s/l values do not match the text.

**SPM validity:**
- S2 p. 110: "below than 0.3 ks".
- S1 p. 374: GO lower limit `ks > √2.5/cosθ`. The SPM region appears only graphically in Fig. 7 (Gaussian ACF).

## (d) Normalization analysis

**1. Convention, by derivation (my own math, not quoted).** Take `W(K) = (1/2π) ∫∫ ρ(r) e^{−iK·r} d²r`, where ρ is the normalized 2-D isotropic ACF.
- Gaussian ρ = exp(−r²/l²): W = (1/2π)·πl²·exp(−K²l²/4) = **(l²/2) exp(−K²l²/4)**.
- Exponential ρ = exp(−r/l): W = ∫₀^∞ r e^{−r/l} J₀(Kr) dr = **l²/(1+K²l²)^{3/2}**.
- These match S3's `wn(1)` exactly. At K = 2k sinθ, the Gaussian result also matches Oh's Table IV: (l²/2)exp(−(kl sinθ)²).

**2. Numerical check against the authors' code.** I ported S3's I2EM n=1 term (backscatter, Rvt→Rvi, Rht→Rhi, which is S3's own small-ks limit since St→St0) and compared it with `σ⁰_pp = 8 k⁴ s² cos⁴θ |α_pp|² W(2k sinθ)`, using α_hh = R_S and α_vv = R_P from S2 Eq. (6.2).
- Test points: ks = 0.01; kl = 1; θ = 20°, 40°, 60°; ε = 5+0.5j and 15+3j; both ACFs.
- **Result:** ratio I2EM/SPM = 0.9996-0.9999 for vv and hh. The residual equals the `exp(−s²(kz²+ksz²))` factor.
- With the code's built-in `cos(theta+0.01)` offset the ratio is 0.98-1.004; the offset is a code artefact.
- This confirms all of the following at once: the 8 prefactor, the W convention above, R_P as α_vv, and R_S as α_hh.
- Script: C:\Users\user\AppData\Local\Temp\claude\c70615babecbea1a\13b7f57a-f4f2-4be6-9852-c6a3a26b1224\scratchpad\scripts\i2em_spm_check.py

**3. Resulting constants.** Both forms you proposed are confirmed.
- Gaussian: **σ⁰_pp = 4 k⁴ s² l² cos⁴θ |α_pp|² exp(−k² l² sin²θ)**. Note that exp(−(kl sinθ)²) ≡ exp(−(2kl sinθ)²/4); these are the same expression, not alternatives.
- Exponential: **σ⁰_pp = 8 k⁴ s² l² cos⁴θ |α_pp|² / (1 + 4 k² l² sin²θ)^{3/2}**.
- If you instead use W′(K) = (1/4π²)∫∫ C(r) e^{−iK·r} d²r, with C = s²ρ (the (1/4π) Gaussian form, as in S5 Eq. 4), the prefactor becomes 16π rather than 8 s². S5 mixes the two conventions.
- S4's (4/π) prefactor is consistent with 8 only if its W is the un-normalized ∫∫C e^{iK·r} d²r = 2π s² W. That follows from its p. 26 F definition, but its p. 26 vs p. 34 prefactors (16π vs 4/π) were not reconciled.

**4. Discrepancy in Oh Table IV.** The exponential entry (l²/2)[1+(2kl sinθ)²]^−1 does not match the standard 2-D isotropic transform under the same convention as its own Gaussian entry, which would be l²[1+(2kl sinθ)²]^−3/2. It also does not match the 1-D transform. Do not use that entry. Oh's Gaussian entry is consistent.

## (e) Gaps

1. The Hajnsek, Pottier, Cloude 2003 TGRS paper was not readable. R_S and R_P come from Hajnsek's 2001 dissertation Eq. (6.2), not the TGRS equation numbers.
2. No original textbook text (Ulaby and Long; Ulaby, Moore and Fung; Fung; Tsang and Kong) was readable.
   - The 8k⁴s²cos⁴θ|α|²W form and its W convention are established by derivation plus numerical agreement with the Ulaby/Long companion code (ORIGINAL code).
   - They are not established by a printed textbook equation. I have no textbook equation or page numbers.
3. Oh 1992 gives no explicit formulas for Γ_v(θ) and Γ_h(θ), only "Fresnel reflectivities ... at the incidence angle θ". The standard |r_v|² and |r_h|² forms are an interpretation, not printed in S1.
4. Oh's L-band frequency is 1.25 GHz in the text but 1.50 GHz in Table I. The Fig. 16 caption s/l values conflict with the text.
5. Process note: early in the task, opening the DLR PDF URL in the Browser pane showed you a save-file dialog. That was not retried. You can dismiss or ignore the dialog.
