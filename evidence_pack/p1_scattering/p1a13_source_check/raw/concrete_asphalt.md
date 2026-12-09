# P1-A13: CONCRETE and ASPHALT complex relative permittivity at L / C / X (source verification)

Convention: eps_r = eps' - j eps''. Frequencies: L = 1.25 GHz, C = 5.4 GHz (5.3 also shown), X = 9.6 GHz.

## Bottom line

- ITU-R P.2040-4 (09/2025), the edition in force, Table 3 "Examples of material properties", covers both materials across all three bands:
  - **Concrete:** valid 1-100 GHz.
  - **Asphalt concrete:** valid 1-40 GHz.
- **Recommended values (ITU-R P.2040-4 Table 3, eq. 57-59):**

  | Material | L 1.25 GHz | C 5.4 GHz | X 9.6 GHz |
  |---|---|---|---|
  | CONCRETE | 5.24 - j0.791 | 5.24 - j0.575 | 5.24 - j0.508 |
  | ASPHALT | 4.83 - j0.212 | 4.83 - j0.379 | 4.83 - j0.477 |

- **Validity:** every band falls inside the stated range. The ITU says these ranges "are not hard limits but are indicative of the measurements used to derive the models".
- **Gap:** I found no openly readable peer-reviewed asphalt measurement that gives eps'' at L, C or X band (details in section d).

## (a) Sources read

| # | Source | Label | URL | How read / status |
|---|---|---|---|---|
| S1 | Recommendation ITU-R P.2040-4 (09/2025), "Effects of building materials and structures on radio-wave propagation in the range of 1 MHz to 450 GHz", history (2013-2015-2021-2023-2025) | ORIGINAL | https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.2040-4-202509-I!!MSW-E.docx (PDF edition: https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.2040-4-202509-I!!PDF-E.pdf) | Full text read from ITU's official Word (MSW) edition, opened read-only in MS Word. The PDF edition could not be text-extracted: the local copy is DRM-wrapped on this PC, and the ITU server rejects scripted requests. |
| S2 | Recommendation ITU-R P.2040-2 (09/2021) | ORIGINAL (superseded edition) | https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.2040-2-202109-S!!MSW-E.docx | Read the same way. Used only to compare editions. |
| S3 | Xie Z., Chen X., Wang J., Chen J., "Three-Dimensional Meso-Structure-Based Model for Evaluating the Complex Permittivity of Asphalt Concrete", Materials 17(8):1900, 2024, doi:10.3390/ma17081900 | ORIGINAL (peer-reviewed, open access) | https://www.mdpi.com/1996-1944/17/8/1900 | Read through WebFetch, which returns only fragments; quotes below are verbatim fragments. S-band only (2.6-3.9 GHz). |
| S4 | Al-Qadi I.L., Ghodgaonkar D.K., Varadan V.K., Varadan V.V., "Effect of Moisture on Asphaltic Concrete at Microwave Frequencies", IEEE TGRS 29(5):710-717, 1991, doi:10.1109/TGRS.1991.817705 | SECONDARY (university repository record quoting the abstract) | https://experts.illinois.edu/en/publications/effect-of-moisture-on-asphaltic-concrete-at-microwave-frequencies/ | Abstract only. The full text is paywalled. Ku band, 12.4-18.0 GHz. |
| S5 | Shang J.Q., Umana J.A., Bartlett F.M., Rossiter J.R., "Measurement of Complex Permittivity of Asphalt Pavement Materials", J. Transp. Eng. 125(4):347-356, 1999 | SECONDARY (Crossref and Semantic Scholar metadata only) | https://api.crossref.org/works/10.1061/(ASCE)0733-947X(1999)125:4(347) | Only metadata was readable: the ASCE page returned 403, no abstract is available, and there is no open PDF. No values taken. |
| S6 | Hoegh K. et al., "Toward Core-Free Pavement Compaction Evaluation...", Geosciences 9(7):280, 2019 | ORIGINAL | https://www.mdpi.com/2076-3263/9/7/280 | Read. Gives only a real dielectric constant from GPR; the read text states no frequency and no eps''. Not usable. |

Attempted but unreadable:
- TRR 1317 paper (1991), https://onlinepubs.trb.org/Onlinepubs/trr/1991/1317/1317-013.pdf. A search snippet said it covers asphalt at 1, 3 and 8.5 GHz, but the connection was reset on every attempt.
- DTIC ADA123806: 403.
- Louisiana Tech dissertation: 403.
- Aalto doctoral thesis (Huuskonen-Snicker 2016, 7-17 GHz free-space work on asphalt): PDF returned 403; only the abstract page was read, and it gives no asphalt eps values.
- PMC copy of S3: CAPTCHA.
- English P.2040-3 (08/2023) I-edition docx and PDF: 404.

## (b) Extracted values (verbatim from S1, ITU-R P.2040-4)

### Model, §3 "Compilations of electrical properties of materials" (printed p. 24-25)

- Eq. (57): eps_r' = a f^b
- Eq. (58): sigma = c f^d
- Units: "where f is frequency in GHz and σ is in S/m. (εr′ is dimensionless.) The values of a, b, c and d are given in Table 3."
- Eq. (59): "If required, the imaginary part of the relative permittivity εr″ can be obtained from the conductivity and frequency: ε″ = 17.98σ / f"

### Sign convention, §2.1.2

- Eq. (10): eps_rc = eps_r' - j eps_r'' = eps/eps_0 - j sigma/(omega eps_0)
- Eq. (11): eps_r'' = sigma/(omega eps_0)
- Note in S1: "the sign of the imaginary part of εrc is arbitrary and reflects the sign convention in equation (4)."
- Eq. (12): sigma = 0.05563 eps_r'' f_GHz
- Cross-check of the constant: 1/(2π·10^9·8.8541878128e-12) = 17.9751, which rounds to 17.98.

### Table 3, "Examples of material properties"

| Material class (verbatim) | a | b | c (S/m) | d | Frequency range (GHz) | Printed page |
|---|---|---|---|---|---|---|
| Concrete | 5.24 | 0 | 0.0462 | 0.7822 | 1-100 | 25 |
| Concrete | 5.17 | 0 | 0.0145 | 1.0900 | 110-330 | 25 (not applicable here) |
| Asphalt concrete | 4.83 | 0 | 0.0108 | 1.3969 | 1-40 | 26 ("TABLE 3 (end)") |

Notes under Table 3 (p. 26, verbatim):
- "The frequency ranges given in Table 3 are not hard limits but are indicative of the measurements used to derive the models."
- "The loss tangents of all the dielectric materials in Table 3 are less than 0.5 over the frequency ranges specified."

Page-number caveat: pages come from MS Word's layout of the official ITU docx. Word reports 30 pages, the same count as the PDF. Table 3 starts on printed page 25 (physical page 27); the asphalt row is on printed page 26. The table of contents lists §3 at page 24, which matches. Check against the PDF before citing a page number in a formal document.

### Edition history

- P.2040-2 (09/2021), Table 3 "Material properties", printed p. 23: has the same Concrete row (5.24 / 0 / 0.0462 / 0.7822 / 1-100) and no asphalt row. The asphalt concrete row was added after 2021, in -3 or -4. I could not check P.2040-3 (404).
- Table 3 does not name the measurement source of the asphalt row. §3 says only that data were collated from eight sets of material electrical properties "given in the open literature".

### Supplementary measurement (S3, Xie et al. 2024, §4.1-4.2), outside the target bands

- Method: "the complex permittivity of asphalt concrete and asphalt binder was measured through the rectangular waveguide method" (Keysight E5071C VNA, ASTM D5568-14).
- Frequency range: "the complex permittivity ranging from 2.6 to 3.9 GHz was gauged".
- Specimen: "PG 76-22 asphalt and basalt aggregates ... asphalt content of 4.3% by weight" and "target air void content of 6% by volume". No moisture condition is stated.
- Results (basalt first, asphalt concrete second): the real part "fluctuated in a range of 7.391–7.776 and 6.185–6.790, respectively"; the imaginary part has "a range of 0.272–0.322 and 0.198–0.278, respectively".
- So for asphalt concrete: eps' = 6.185-6.790 and eps'' = 0.198-0.278 over 2.6-3.9 GHz. These come from text ranges; the paper gives point values only in Fig. 6.

## (c) Computed values per band

Method: eps' = a·f^0 = a. sigma = c·f^d. eps'' = 17.98·sigma/f, with f in GHz. Using the exact 17.9751 changes eps'' only in the 4th decimal (shown as "exact").

### CONCRETE (S1 Table 3: a = 5.24, b = 0, c = 0.0462, d = 0.7822; valid 1-100 GHz)

| Band | f (GHz) | f^0.7822 | sigma = 0.0462·f^d (S/m) | eps'' = 17.98·sigma/f | eps' | tan δ | In validity range? |
|---|---|---|---|---|---|---|---|
| L | 1.25 | 1.190702 | 0.055010 | 17.98·0.055010/1.25 = 0.7913 (exact 0.7911) | 5.24 | 0.151 | YES (1-100) |
| C | 5.4 | 3.740059 | 0.172791 | 17.98·0.172791/5.4 = 0.5753 (exact 0.5752) | 5.24 | 0.110 | YES |
| C | 5.3 | n/a | 0.170283 | 0.5777 | 5.24 | 0.110 | YES |
| X | 9.6 | 5.865872 | 0.271003 | 17.98·0.271003/9.6 = 0.5076 (exact 0.5074) | 5.24 | 0.097 | YES |

**Recommended concrete values:** L 5.24 - j0.791, C 5.24 - j0.575, X 5.24 - j0.508.

Sensitivity across the L band: eps'' = 0.831 at 1.0 GHz and 0.772 at 1.4 GHz. 1.0 GHz is exactly the lower edge of the validity range.

### ASPHALT (S1 Table 3 "Asphalt concrete": a = 4.83, b = 0, c = 0.0108, d = 1.3969; valid 1-40 GHz)

| Band | f (GHz) | f^1.3969 | sigma = 0.0108·f^d (S/m) | eps'' = 17.98·sigma/f | eps' | tan δ | In validity range? |
|---|---|---|---|---|---|---|---|
| L | 1.25 | 1.365758 | 0.014750 | 17.98·0.014750/1.25 = 0.2122 (exact 0.2121) | 4.83 | 0.044 | YES (1-40) |
| C | 5.4 | 10.545832 | 0.113895 | 17.98·0.113895/5.4 = 0.3792 (exact 0.3791) | 4.83 | 0.079 | YES |
| C | 5.3 | n/a | 0.110960 | 0.3764 | 4.83 | 0.078 | YES |
| X | 9.6 | 23.557798 | 0.254424 | 17.98·0.254424/9.6 = 0.4765 (exact 0.4764) | 4.83 | 0.099 | YES |

**Recommended asphalt values:** L 4.83 - j0.212, C 4.83 - j0.379, X 4.83 - j0.477.

Sensitivity across the L band: eps'' = 0.194 at 1.0 GHz and 0.222 at 1.4 GHz.

### Cross-check against S3 (S-band, not a target band)

- The ITU asphalt model at 2.6-3.9 GHz gives eps' = 4.83 and eps'' of about 0.28-0.33 (my computation from the same parameters).
- S3 measured eps' = 6.185-6.790 and eps'' = 0.198-0.278 on one dense basalt mix.
- eps'' agrees in order of magnitude. eps' is about 1.4-2.0 higher in S3. This shows the mix and aggregate dependence; S1 Table 3 values are "examples", not universal constants.

## (d) Gaps and flags

1. **No out-of-range bands.** L, C and X all fall inside the stated range for both Table 3 rows: concrete 1-100 GHz, asphalt concrete 1-40 GHz. L at 1.25 GHz sits near the 1 GHz lower edge, and anything below 1 GHz (such as P band) would fall outside.
2. **Asphalt: no peer-reviewed eps'' measurement read for L, C or X.** The only primary source covering these bands is the ITU-R P.2040-4 Table 3 fit, and it does not name the measurement behind it.
   - S3 (open access) is S-band only.
   - S4 (12.4-18 GHz, Ku) and S5 were not readable beyond metadata or abstract.
   - S6 gives a real part only.
   - The TRR 1317 paper (reportedly 1, 3 and 8.5 GHz) could not be retrieved.
   - So no independent measured value is available to me for asphalt at 1.25, 5.4 or 9.6 GHz.
3. **Concrete.** ITU covers all three bands, so I did not consult a separate concrete paper.
4. **Real part is frequency-independent by design (b = 0) in both rows.** Only eps'' varies with frequency. Neither row models moisture, and S3 shows mix-dependent spread. Treat these as nominal dry values.
5. **Page numbers come from the official ITU Word edition, not the PDF.** The PDF could not be machine-read on this PC (DRM wrapping and ITU's block on scripted requests).
6. **Edition dependence.** P.2040-2 (2021) has no asphalt row, so asphalt must be cited to P.2040-4 (09/2025), the edition in force. Concrete parameters are the same in -2 and -4.
