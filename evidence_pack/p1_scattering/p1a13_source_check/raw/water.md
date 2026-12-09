# P1-A13 source check: sea-water and fresh-water permittivity (Klein-Swift 1977, Meissner-Wentz 2004)

Read-only research. No project files were edited and nothing was installed. Scratch files are under
C:\Users\user\AppData\Local\Temp\claude\c70615babecbea1a\13b7f57a-f4f2-4be6-9852-c6a3a26b1224\scratchpad\
(downloaded PDFs: dl\, dl2\, dl3\; page crops: img\; code: code\mw.py and code\ks.py).

## (a) Sources read

| ID | Document | URL | Label | How it was read |
|---|---|---|---|---|
| A | L. A. Klein, C. T. Swift, "An Improved Model for the Dielectric Constant of Sea Water at Microwave Frequencies", IEEE Trans. Antennas Propagat., vol. AP-25, no. 1, pp. 104-111, Jan. 1977 | https://aquarius.oceansciences.org/docs/ed_klien_swift_1978.pdf | ORIGINAL (scan of the published journal pages 104-111; the file name says "1978", but every page header reads "IEEE Transactions on Antennas and Propagation, vol. AP-25, no. 1, January 1977") | The OCR text layer is unreliable, so I took the embedded page images out of the PDF and read pp. 106-111 visually. Every coefficient below comes from those images, not from the OCR. |
| A-ntrs | NTRS record 19770037913 (same paper) | https://ntrs.nasa.gov/api/citations/19770037913 | Metadata only | `downloadsAvailable: false`, stiType REPRINT. NTRS has no NASA technical-report version and no downloadable copy. Searching NTRS for Klein/Swift/sea-water found nothing else. |
| B | T. Meissner, F. J. Wentz, "The Complex Dielectric Constant of Pure and Sea Water From Microwave Satellite Observations", IEEE TGRS 42(9), 1836-1849, 2004 | https://images.remss.com/papers/ssmi/the_complex_dielectric_constant_of_pure_and_sea_water_from_microwave_satellite_observations.pdf | ORIGINAL (author manuscript hosted by Remote Sensing Systems; 45 manuscript pages, not the IEEE-typeset version; tables use Arabic numbering, e.g. "Table 6", where the published paper uses "Table VI") | Text extracted with pypdf, which keeps the Greek symbols, and cross-checked with pdftotext -layout. Page numbers below are manuscript page numbers. |
| B12 | T. Meissner, F. J. Wentz, "The Emissivity of the Ocean Surface Between 6-90 GHz over a Large Range of Wind Speeds and Earth Incidence Angles", IEEE TGRS 50(8), 3004-3026, 2012 | https://data.remss.com/RTM/RSS_RTM_2012/RSS_RTM_2012/meissner_wentz_TGRS_2012.pdf | ORIGINAL (author manuscript, RSS) | Appendix A (ms pp. 36-37) and Tables 6-7 (ms p. 47) |

I found no separate "Correction to ..." erratum for paper B. The 2012 paper (B12) is the relevant update: its Appendix A changes two of the 2004 sea-water sub-models. Details are in (b).

---

## (b) Extracted equations and coefficients

### (A) Klein and Swift 1977 (ORIGINAL scan)

**Debye model, eq. (5), p. 106:**
ε = ε∞ + (ε_s − ε∞) / [1 + (jωτ)^(1−α)] − jσ/(ωε0)
"where ω = 2πf is the radian frequency with f in hertz, ε∞ is the dielectric constant at infinite frequency, ε_s is the static dielectric constant, τ is the relaxation time in seconds, σ is the ionic conductivity in mhos/meter, α is an empirical parameter that describes the distribution of relaxation times, and ε0 = 8.854 × 10^−12 is the permittivity of free space in farads/meter."
- Sign convention (p. 106): "(5) was put into the form ε = ε′ − jε″". So ε″ ≥ 0.

**ε∞ and α:**
- p. 106: "best fit to available high frequency data is achieved if ε∞ is assumed a constant value of 4.9. The estimated experimental uncertainty in ε∞ is about ±20 percent."
- p. 106: Grant et al. data give α = 0.02 ± 0.007. The paper concludes "the standard Debye equation, with α = 0, provides a sufficiently accurate model".
- p. 107: for sea water "ε∞ and α were assigned constant values of 4.9 and 0.0, respectively."
- Concluding Remarks, p. 110: "a choice of ε∞ = 4.9 ± 20 percent contributes negligible error."

**Static permittivity:**
- Distilled water, eq. (8), p. 106 (regression from the L- and S-band data, α = 0):
  ε_s^DW(T) = 88.045 − 0.4147 T + 6.295 × 10^−4 T² + 1.075 × 10^−5 T³ (T in °C)
- Sea water, eqs. (13)-(15), p. 108:
  - (13) ε_s(T,S) = ε_s(T) · a(S,T)
  - (14) ε_s(T) = 87.134 − 1.949 × 10^−1 T − 1.276 × 10^−2 T² + 2.491 × 10^−4 T³
  - (15) a(S,T) = 1.000 + 1.613 × 10^−5 S T − 3.656 × 10^−3 S + 3.210 × 10^−5 S² − 4.232 × 10^−7 S³
- p. 108: "the expression does not reduce to the distilled water expression (8) when S = 0".
- p. 111: "In order to calculate the static dielectric constant of distilled water, however, (8) should be used."
- p. 107: the polynomial for ε_s was fitted to the L-band (1.43 GHz) data only. The S-band data were used only as a consistency check.

**Relaxation time, eqs. (16)-(18), p. 109.** The paper keeps Stogryn's relaxation-time expression because it judged Ho's ε″ to have systematic errors.
- (16) τ(T,S) = τ(T,0) · b(S,T)
- (17) τ(T,0) = 1.768 × 10^−11 − 6.086 × 10^−13 T + 1.104 × 10^−14 T² − 8.111 × 10^−17 T³ [s]
- (18) b(S,T) = 1.000 + 2.282 × 10^−5 S T − 7.638 × 10^−4 S − 7.760 × 10^−6 S² + 1.105 × 10^−8 S³. The paper says b(S,T) "has been modified, as explained below". The explanation is the salinity-to-normality correction in eq. (19).
- (19) N = 0.9141 S (1.707 × 10^−2 + 1.205 × 10^−5 S + 4.058 × 10^−9 S²). "For sodium chloride solutions, the factor of 0.9141 is suppressed."

**Ionic conductivity, eqs. (9)-(12), p. 107.** Provenance, quoted: "The regression equation for the ionic conductivity of sea water, as derived by Weyl [15] and modified by Stogryn, is defined through the following relationships".
- [15] is P. Weyl, "On the change in electrical conductance of seawater with temperature", Limnol. Oceanogr., vol. 9, pp. 75-78, 1964.
- [8] is A. Stogryn, "Equations for calculating the dielectric constant of saline water", IEEE Trans. MTT-19, pp. 733-736, 1971.
- The equations:
  - (9) σ(T,S) = σ(25,S) exp(−Δβ)
  - (10) Δ = 25 − T
  - (11) β = 2.033 × 10^−2 + 1.266 × 10^−4 Δ + 2.464 × 10^−6 Δ² − S (1.849 × 10^−5 − 2.551 × 10^−7 Δ + 2.551 × 10^−8 Δ²)
  - (12) σ(25,S) = S (0.182521 − 1.46192 × 10^−3 S + 2.09324 × 10^−5 S² − 1.28205 × 10^−7 S³)
- Units: "T is temperature in degrees centigrade and S is salinity in parts per thousand". σ is in mhos/m (p. 106).
- p. 107 also cites Cox [12] for conductivity accuracy: ±0.03 % for S = 30-40 ‰.

**Validity ranges and frequencies:**
- **Salinity**, p. 111: "These equations should be valid for salinities in the range 4-35‰ as these are the values from which the data used to develop ε_s were obtained." For distilled water, use (8).
- **Temperature:** the paper states no explicit temperature validity range. The data behind the fit were:
  - L-band (1.43 GHz, Ho et al., NASA CR-2458): sea-water samples of 4.14-35.25 ‰ measured at 5, 10, 20 and 30 °C (p. 105).
  - S-band (2.653 GHz, Ho and Hall 1973): 29.6-35.4 ‰ at 5.5, 15, 24 and 30 °C (p. 105).
  - So the data cover about 5-30 °C. Fig. 6 (p. 110) plots T_B from 0 to about 40 °C, but that is a model plot, not a validity statement.
- **Frequencies fitted/validated:** 1.43 GHz (L-band; the only data used to fit ε_s) and 2.653 GHz (S-band; consistency check). Distilled-water τ data are shown at both (Fig. 4, p. 108).
- **Frequency limit:**
  - Abstract and Concluding Remarks (p. 110): brightness-temperature error of at most 0.3 K "for undisturbed seas at frequencies below X-band".
  - p. 110: "as the frequency increases to X-band, ωτ ≃ 1 and the error in ε′ is maximized. At X-band, the uncertainty in ε′ is greater than one unit, and the target accuracy of 0.3 K in brightness temperature is marginal."
  - Above X-band, "the dominant source of error is ε∞".

### (B) Meissner and Wentz 2004 (ORIGINAL author manuscript, RSS)

**Model form.**
- Double Debye. The paper writes the general form, eq. (6), ms p. 11, as:
  ε(T,S) = [ε_S(T,S) − ε_1(T,S)] / [1 + iν/ν_1(T,S)] + [ε_1(T,S) − ε∞(T,S)] / [1 + iν/ν_2(T,S)] + ε∞(T,S) − iσ(T,S)/(2πε0 ν)
- "We have chosen the convention in which the imaginary part of ε is negative." ν is in GHz, and T is in °C and S in ppt (ms p. 11).
- ε_1 is "the intermediate frequency dielectric constant". ν_1 and ν_2 are the first and second Debye relaxation frequencies in GHz.
- Constant, quoted from ms p. 3 after eq. (3): 1/(2πε0) = 17.97510 GHz·m/S. σ is in S/m.
- For comparison, eq. (3) on ms p. 3 gives the Klein-Swift single-Debye (Cole-Cole) form with ε∞, ν_R and η.

**Pure water (S = 0).**
- Eq. (7), ms p. 11, is the Stogryn et al. [13] fit:
  ε_S(T, S=0) = (3.70886 × 10^4 − 8.2168 × 10^1 T) / (4.21854 × 10^2 + T)
- Eq. (8), ms p. 12:
  - ε_1(T,0) = a0 + a1 T + a2 T²
  - ν_1(T,0) = (45 + T) / (a3 + a4 T + a5 T²)
  - ε∞(T,0) = a6 + a7 T
  - ν_2(T,0) = (45 + T) / (a8 + a9 T + a10 T²)
- σ(T, S=0) = 0 (ms p. 11).

Table 3, "Parameters of the fit (8) for pure water" (ms p. 27):

| i | a_i |
|---|---|
| 0 | 5.7230 E00 |
| 1 | 2.2379 E-02 |
| 2 | -7.1237 E-04 |
| 3 | 5.0478 E00 |
| 4 | -7.0315 E-02 |
| 5 | 6.0059 E-04 |
| 6 | 3.6143 E00 |
| 7 | 2.8841 E-02 |
| 8 | 1.3652 E-01 |
| 9 | 1.4825 E-03 |
| 10 | 2.4166 E-04 |

**Sea water, eq. (17), ms p. 17:**
- ε_S(T,S) = ε_S(T,0) · exp[b0 S + b1 S² + b2 T S]
- ν_1(T,S) = ν_1(T,0) · [1 + S (b3 + b4 T + b5 T²)]
- ε_1(T,S) = ε_1(T,0) · exp[b6 S + b7 S² + b8 T S]
- ν_2(T,S) = ν_2(T,0) · [1 + S (b9 + b10 T)]
- ε∞(T,S) = ε∞(T,0) · [1 + S (b11 + b12 T)]

The order of these lines was confirmed in both text extractions.

Table 6, "Parameters of the fit (17) for sea water" (ms p. 28):

| i | b_i |
|---|---|
| 0 | -3.56417E-03 |
| 1 | 4.74868E-06 |
| 2 | 1.15574E-05 |
| 3 | 2.39357E-03 |
| 4 | -3.13530E-05 |
| 5 | 2.52477E-07 |
| 6 | -6.28908E-03 |
| 7 | 1.76032E-04 |
| 8 | -9.22144E-05 |
| 9 | -1.99723E-02 |
| 10 | 1.81176E-04 |
| 11 | -2.04265E-03 |
| 12 | 1.57883E-04 |

**Conductivity model, eqs. (11)-(16), ms pp. 16-17.**
- Provenance: "We use the most updated regression given in [13]", where [13] = Stogryn, P.A., et al., "The microwave permittivity of sea and fresh water", GenCorp Aerojet, Azusa, CA, 1995. For 20 ppt ≤ S ≤ 40 ppt it "differs by less than 0.5% from the expression given by Wentz [11]".
- The equations:
  - (11) σ(T,S) = σ(T, S=35) · R15(S) · [R_T(S)/R15(S)]
  - (12) σ(T, S=35) = 2.903602 + 8.607 × 10^−2 T + 4.738817 × 10^−4 T² − 2.991 × 10^−6 T³ + 4.3047 × 10^−9 T⁴
  - (13) R15(S) = S (37.5109 + 5.45216 S + 1.4409 × 10^−2 S²) / (1004.75 + 182.283 S + S²)
  - (14) R_T(S)/R15(S) = 1 + α0 (T − 15) / (α1 + T)
  - (15) α0 = (6.9431 + 3.2841 S − 9.9486 × 10^−2 S²) / (84.850 + 69.024 S + S²)
  - (16) α1 = 49.843 − 0.2276 S + 0.198 × 10^−2 S²
- Units: T [°C], S [ppt], σ [S/m].

**Validity ranges.**
- Abstract (ms p. 1): salinity "between 0 and 40 ppt". Pure water: "laboratory measurements in the temperature range between −20 C and +40 C including supercooled water and for frequencies up to 500 GHz". Sea water: "valid for temperatures between −2 C and +29 C and for frequencies up to at least 90 GHz".
- Conclusions (ms pp. 20-21): pure-water data go "up to 500 GHz", −20 to +40 °C. The fit "smoothly interpolates ... between 0 and 40 ppt". SSM/I validation covered 19.35, 22.235, 37.0 and 85.5 GHz, with accurate emissivities "between −2 C and +29 C".
- ms p. 20: "there are neither laboratory measurements nor microwave sensor observations for the dielectric constant of sea water available at frequencies above 90 GHz."
- Sea-water fit metadata, ms pp. 18-19:
  - Frequencies 1.4, 7.0, 10.0, 18.0, 24.0, 37.0, 85.5 and 89.0 GHz.
  - SST −2, 12, 20 and 30 °C.
  - S = 10, 20, 30, 35 and 40 ppt at 37 GHz and below, with ε taken from the Wentz [11] model. S = 35 only at 85.5 and 89 GHz, from Guillou et al. Pure-water points (S = 0) were added from the new pure-water fit.
  - Because of this, ν_2 and ε∞ get only a linear salinity dependence.
- At low frequency the model is "a modified version of the Klein-Swift model" (abstract).

**2012 update (B12, ORIGINAL author manuscript), Appendix A, ms pp. 36-37:**
- "small adjustments of the Debye parameters ... The changes concern the expressions for the salinity dependence of the static dielectric constant ε_S(T,S) and the 1st Debye relaxation frequency f_1(T,S) of equation (17) in [26]."
- (29) ε_S(T,S) = ε_S(T,S=0) · exp[b0 S + b1 S² + b2 T S]. Table 6 (ms p. 47): b0 = −3.33330E-03, b1 = 4.74868E-06, b2 = 0.
- (30) f_1(T,S) = f_1(T,S=0) · [1 + S (d0 + d1 T + d2 T² + d3 T³ + d4 T⁴)]. Table 7 (ms p. 47): d0 = 0.23232E-02, d1 = −0.79208E-04, d2 = 0.36764E-05, d3 = −0.35594E-06, d4 = 0.89795E-08.
- Footnote on Table 7: "The sign of the coefficient d3 is incorrect in the published version." So the IEEE-typeset 2012 paper has the wrong sign for d3, and the RSS copy is the corrected one.
- "All other coefficients including the values for pure water (S = 0) and the conductivity of sea water are the same as in [26]."
- B12 covers 6-90 GHz emissivity. It says L-band is still "the final missing stone".

---

## (c) Computed values (model B only)

Code: C:\Users\user\AppData\Local\Temp\claude\c70615babecbea1a\13b7f57a-f4f2-4be6-9852-c6a3a26b1224\scratchpad\code\mw.py (Python with numpy).
- It implements eqs. (6), (7), (8), (11)-(17) with Tables 3 and 6, and the conductivity term σ · 17.97510/ν (ν in GHz).
- It reports ε′ = Re ε and ε″ = −Im ε, so ε = ε′ − jε″ with ε″ ≥ 0.

**Implementation check against the paper's own Table 2 "fit" columns** (pure water, ms pp. 25-27):
- 88 of the 106 rows match to within 0.005 in both Re and Im (rounding level): Barthel 25 °C, 1.7-89 GHz; Kaatze −4 to 30 °C, 5-60 GHz; Hasted 10-40 °C, 100-410 GHz.
- The 18 Bertolini 9.61 GHz rows differ by up to 1.1 in Re, with signs that scatter randomly. The most likely cause is that Table 2 lists rounded integer temperatures while the fit was evaluated at the actual measurement temperatures. These rows do not indicate an implementation error.

### Derived Debye parameters at T = 20 °C

| | ε_S | ε_1 | ε∞ | ν_1 [GHz] | ν_2 [GHz] | σ [S/m] |
|---|---|---|---|---|---|---|
| S = 35, MW2004 | 71.80299 | 5.49306 | 4.35468 | 17.83959 | 105.79501 | 4.79127 |
| S = 0, MW2004 | 80.21935 | 5.88563 | 4.19112 | 16.74509 | 247.30438 | 0 |

### Primary result: MW2004 as published (Tables 3 and 6)

| Case | f [GHz] | Term 1 (ε_S−ε_1)/(1+iν/ν_1) | Term 2 (ε_1−ε∞)/(1+iν/ν_2) | σ/(2πε0ν) | **ε′** | **ε″** |
|---|---|---|---|---|---|---|
| Sea, S = 35, 20 °C | 1.4 | 65.9040 − 5.1720i | 1.1382 − 0.0151i | 61.5168 | **71.397** | **66.704** |
| Sea, S = 35, 20 °C | 5.4 | 60.7442 − 18.3871i | 1.1354 − 0.0580i | 15.9488 | **66.234** | **34.394** |
| Sea, S = 35, 20 °C | 9.6 | 51.4197 − 27.6704i | 1.1291 − 0.1025i | 8.9712 | **56.903** | **36.744** |
| Fresh, S = 0, 20 °C | 1.4 | 73.8177 − 6.1717i | 1.6945 − 0.0096i | 0 | **79.703** | **6.181** |
| Fresh, S = 0, 20 °C | 5.4 | 67.3316 − 21.7133i | 1.6937 − 0.0370i | 0 | **73.216** | **21.750** |
| Fresh, S = 0, 20 °C | 9.6 | 55.9457 − 32.0738i | 1.6920 − 0.0657i | 0 | **61.829** | **32.139** |

Worked arithmetic for sea water at 1.4 GHz:
- ε′ = 65.9040 + 1.1382 + 4.35468 = 71.397
- ε″ = 5.1720 + 0.0151 + 61.5168 = 66.704

### Variant: MW2004 with the 2012 Appendix A update (sea water only)

This uses B12 Tables 6 and 7 with the corrected d3. At S = 35, T = 20 °C it gives ε_S = 71.80229 and ν_1 = 17.21324 GHz; all other parameters are unchanged.

| f [GHz] | ε′ | ε″ |
|---|---|---|
| 1.4 | 71.366 | 66.890 |
| 5.4 | 65.858 | 34.945 |
| 9.6 | 56.061 | 37.281 |

Pure water is unchanged by the update.

### Cross-check only (not the requested result): Klein-Swift

Code: C:\Users\user\AppData\Local\Temp\claude\c70615babecbea1a\13b7f57a-f4f2-4be6-9852-c6a3a26b1224\scratchpad\code\ks.py. Model A at 20 °C, with ε∞ = 4.9, α = 0, ε0 = 8.854e-12. For S = 0 it uses eq. (8) for ε_s and σ = 0.

| Case | 1.4 GHz | 5.4 GHz | 9.6 GHz |
|---|---|---|---|
| S = 35 | 72.044 − j66.850 | 66.602 − j34.973 | 56.850 − j37.455 |
| S = 0 | 79.592 − j6.094 | 73.314 − j21.530 | 62.165 − j32.038 |

These agree with MW2004 to within about 1 % in ε′ and 2 % in ε″, so the B implementation looks sane.

---

## (d) Gaps and ambiguities

1. **Sign convention.**
   - MW2004 uses e^{iωt}-style notation with i and "the imaginary part of ε is negative" (ms p. 11).
   - KS77 writes ε = ε′ − jε″ (p. 106). But on p. 110 it quotes "ε = 75 + j42" for 1.43 GHz, S = 20 ‰, T = 20 °C, which is a sign slip relative to its own convention.
   - Both papers agree that the loss is positive when written as ε″ = −Im ε. The tables above report ε″ ≥ 0.
2. **ε0 and the conductivity constant.**
   - KS77 uses ε0 = 8.854 × 10^−12 F/m with f in Hz.
   - MW2004 uses 1/(2πε0) = 17.97510 GHz·m/S with ν in GHz, which implies ε0 ≈ 8.8542 × 10^−12.
   - The difference is below 0.01 % and does not matter.
3. **Salinity units.**
   - Both papers use "ppt" or ‰ (KS77 uses the chlorinity-based definition S = 1.805·Cl + 0.030, Table V, p. 109).
   - Neither uses PSS-78 "psu". Treating S = 35 psu as S = 35 ppt is the conventional approximation and is not stated in either paper.
4. **Which MW coefficients to use.**
   - The published 2004 Table VI and the 2012 Appendix A differ for b0, b1, b2 and for the ν_1 salinity polynomial (b3-b5 replaced by d0-d4).
   - At S = 35, 20 °C the effect is up to 0.84 in ε′ and 0.54 in ε″ at 9.6 GHz, and 0.03 / 0.19 at 1.4 GHz.
   - The published 2012 IEEE version has the wrong sign on d3 (RSS footnote). Anyone using the 2012 update should take d3 = −0.35594E-06 from the RSS copy.
5. **Frequency validity at 1.4 GHz for MW.**
   - The 2004 sea-water fit includes 1.4 GHz metadata, but those points are taken from the Wentz [11] model, not from L-band measurements.
   - B12 explicitly leaves L-band to future work. I did not check later RSS updates for Aquarius/SMAP; the search snippets point to Le Vine et al. 2022 at NTRS 20220017165, which I did not read.
   - So 1.4 GHz results from MW are inside the fitted metadata range but not validated against L-band data in B or B12.
   - 5.4 GHz lies between metadata frequencies 1.4 and 7.0 GHz. 9.6 GHz is close to 10.0 GHz.
6. **Temperature validity of KS.** The paper states only a salinity range (4-35 ‰). Its temperature basis is the data, about 5-30 °C. 20 °C is within both models' ranges (MW sea water is −2 to +29 °C).
7. **Fresh water in KS.** KS eqs. (13)-(15) do not reduce to eq. (8) at S = 0. The paper says to use (8) for distilled water. MW2004 sea-water eq. (17) does reduce exactly to the pure-water fit at S = 0.
8. **The documents read are not the IEEE-typeset versions.**
   - B and B12 are author manuscripts from RSS, so page numbers are manuscript pages and table numbers are Arabic (the published paper uses roman numerals, e.g. "Table VI of [26]").
   - The digits were confirmed with two independent text extractions (pypdf and pdftotext), and for the pure-water coefficients by reproducing 88 Table 2 values to ±0.005.
   - A is a scan of the journal pages. Its OCR text layer is unreliable (for example, it garbles "1.075 × 10^−5"), so I read every KS coefficient from the page images.
9. **Not found.** NTRS has no NASA technical-report version of Klein-Swift; record 19770037913 is metadata only, with no download.
