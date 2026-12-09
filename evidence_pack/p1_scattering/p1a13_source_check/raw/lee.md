# P1-a13 source check: Lee et al. 2000 (A) and Lee et al. 2002 (B), orientation-angle shifts from terrain slopes

## Bottom line
- I could not read either original paper. Both are closed access: OpenAlex reports `oa_status: closed` for 10.1109/36.868874 and 10.1109/36.981347, and Semantic Scholar reports `CLOSED` for (A). IEEE Xplore shows "Need Full-Text" for both. ResearchGate, CORE, DTIC and scholar.archive.org all refused automated access (403 or a verification page). I found no author or institutional copy.
- The only original text I read is the two IEEE Xplore abstracts (A: https://ieeexplore.ieee.org/document/868874, B: https://ieeexplore.ieee.org/document/981347).
- Everything else below comes from SECONDARY sources. The slope relation and the circular-polarization (CP) estimator are each given identically by 3 or more sources. Two of them are independent of the NRL group: Sauer et al. (DLR, 2012) and Yang et al. (MDPI, 2022). Hajnsek (2001) gives the same results but its symbols were garbled in extraction.
- No source I read gives the azimuth-slope sign direction, the look-angle definition beyond its name, or the BSA/FSA convention. These need the original Fig. 1 of (A) or the text of (B).

## (a) Sources read
| # | Source | Type | URL |
|---|---|---|---|
| S0a | IEEE Xplore abstract of (A) | ORIGINAL (abstract only) | https://ieeexplore.ieee.org/document/868874 |
| S0b | IEEE Xplore abstract of (B) | ORIGINAL (abstract only) | https://ieeexplore.ieee.org/document/981347 |
| S1 | J.S. Lee, D.L. Schuler, T.L. Ainsworth, W.-M. Boerner, "Polarization orientation estimation and applications: a review", IGARSS 2003, pp. 428-430 (doi 10.1109/IGARSS.2003.1293798) | SECONDARY, written by the same authors. It cites [3] = (A) and [4] = (B). | https://forum.step.esa.int/uploads/default/original/2X/3/3e0075751d6d9ae2979ef7af4d4e915742e28946.pdf |
| S2 | S. Sauer, T. Jagdhuber, F. Kugler, S.-K. Lee, K. Papathanassiou (DLR), "Orientation angle estimation over forested terrain using P-band POLSAR data", IGARSS 2012 | SECONDARY, independent. Its eqs. (1)-(5) all cite [4] = (A). | https://elib.dlr.de/76879/1/20120601104157_701704_3256.pdf |
| S3 | I. Hajnsek, Dissertation, FSU Jena 2001, Sec. 7.4, pp. 149-155 | SECONDARY, independent (Boerner was a reviewer). It cites "LEE et al. 2000" = (A). | https://elib.dlr.de/6080/1/diss_hajnsek.pdf |
| S4 | C. Yang et al., "A Novel Topography Retrieval Algorithm Based on Single-Pass Polarimetric SAR Data and Terrain Dependent Error Analysis", Remote Sens. 2022, 14, 3176 | SECONDARY, independent. Eq. (2) cites [5]=(A), [15], [16]. Eq. (3) cites [17]=(B). | https://www.mdpi.com/2072-4292/14/13/3176/htm (read through WebFetch; equations came back flattened) |
| S5 | A. Bhattacharya, arXiv:1704.07372 | SECONDARY, attribution only | https://arxiv.org/pdf/1704.07372 |

All PDFs were read through text extraction (pdftotext and pypdf). Page rendering was not available, so I could not see any figure image. Greek letters in S1 and S3 came out as Symbol-font glyphs. I rebuilt them by reading the duplicated glyphs (for example "θθθθ"), and S2 confirms each rebuilt formula character for character.

## (b) Formulas, verbatim as extracted

### (A) Slope relation (original not read)
- S1, eq. (1), p. 428: "tan θ = tan ω / (− tan γ cos φ + sin φ)". The source text reads: "In (1), φ is radar look angle, tan ω is the azimuth slope, and tan γ is the slope in the ground range direction."
  - The equation is introduced as "The induced polarization orientation angle shift θ is the angle that rotates the incidence plane (ŷ, ẑ) about the line of sight to the surface normal by the following equation [3]", where [3] = (A).
- S2, eq. (1), p. 1: "tan θ = tan ω / (− tan γ cos φ + sin φ)" (1). The source text reads: "θ represents the orientation angle shift, ω the azimuth slope angle, γ the slope in the ground range direction, and φ the radar look angle." It cites [4] = (A).
- S3, eq. (7.37), p. 152: "tan φ = tan α_az / (− tan α_rg cos θ + sin θ)". In Hajnsek's notation φ is the orientation angle and θ is the look angle. It cites LEE et al. 2000.
- S4, eq. (2): "tan ξ = tan ω /(− tan γ cos ϕ + sin ϕ), − π/2 ≤ ξ ≤ π/2". The source text reads: "ω is the azimuth slope angle, γ is the ground range slope angle, and ϕ is the radar look angle."
- All four sources agree on the form. The equation number in (A) itself is unknown.
- S3 also attributes a local incidence angle formula to Lee et al. 2000, eq. (7.34), p. 151: "cos(θ0) = (tan α_rg sin θ + cos θ) / sqrt(1 + tan² α_rg + tan² α_az)".

### Does (A) contain a CP estimator? Yes, according to the original abstract (S0a)
The abstract of (A) states: "three new methods to implement this second approach. One is based on the right-right and left-left circular polarizations". S2, S3 and S5 attribute the RR-LL estimator to (A), and S4 attributes it to (B).

### (B) CP estimator (original not read; S2 gives it explicitly and cites (A))
- S2 eq. (2): "SRR = (SHH − SVV + i2SHV)/2 ; SLL = (SVV − SHH + i2SHV)/2." (2)
  - The convention uses `i`, not `j`, a factor of 1/2, and no 1/√2 on S_HV.
- S2 eq. (3): "θ = [Arg(⟨SRR S*LL⟩) + π]/4" (3). The source text reads "where Arg is the arctangent."
- S2 eq. (4): "For θ > π/4 replace θ by (θ − π/2)." (4)
- S2 eq. (5): "Arg(⟨SRR S*LL⟩) = tan⁻¹( −4Re(⟨(SHH − SVV) S*HV⟩) / (−⟨|SHH − SVV|²⟩ + 4⟨|SHV|²⟩) )" (5)
- S2 states the output range: "The unambigiously measurable range of the orientation angle is limited between −45° and 45° [4]."
- S1 gives the same estimator in two steps, eqs. (4)-(5), p. 429:
  - θ = η if η ≤ π/4, and θ = η − π/2 if η > π/4.
  - η = ¼[ tan⁻¹( −4Re(⟨(S̃HH − S̃VV) S̃*HV⟩) / (−⟨|S̃HH − S̃VV|²⟩ + 4⟨|S̃HV|²⟩) ) + π ].
  - The source text reads: "The arctangent in (5) is computed in the range of (−π, π)."
  - S1 gives the rotation behaviour in eq. (2): "S̃RR = SRR e^{−i2θ}, S̃LL = SLL e^{i2θ}, S̃RL = SRL". Eq. (3) follows: "⟨S̃RR S̃*LL⟩ = ⟨SRR S*LL⟩ e^{−i4θ}".
  - S1 states: "Other combinations of circular polarizations can introduce bias and errors [4]", where [4] = (B).
- S4 eqs. (3)-(4) have the same η form and folding rule, and cite (B). The text reads: "arctan(·) is computed in the range of [−π, π]" and "the POA range is limited to [−π/4, π/4]."
- S3 gives an equivalent form in the T matrix, eqs. (7.40)-(7.42), p. 154:
  - "φ = (f + π)/4", with f = arctan(…2…{T23}/(T33 − T22)). The operator before T23 was lost in extraction. It is consistent with −2Re{T23} when T is built from k = [HH+VV, HH−VV, 2HV]/√2.
  - The folding rule reads "For θ > π/4, replace θ by (θ − π/2)", and the stated range is −π/4 to π/4.
- I checked algebraically that S2 eq. (5) follows exactly from the S2 eq. (2) definitions. That is my own check, not a source quote: SRR·SLL* = (−|HH−VV|² + 4|HV|² − 4i·Re((HH−VV)HV*))/4.

## (c) Sign and angle conventions
- **Range slope:** positive means facing the radar. S1, p. 428: "orientation angle measurements overestimate the actual azimuth slope angles, when the range slope is positive (toward the radar), and may underestimate them, if the range slope is negative." This matches the denominator (sin φ − tan γ cos φ), which shrinks as γ grows. For small range slope, S1 states the "overestimate [factor] (1/ sin φ)."
- **Geometry (S1):** "H is parallel to the horizontal plane (x̂, ŷ), and V is in the incidence plane". The incidence plane is (ŷ, ẑ), so x̂ is azimuth and ŷ is ground range. For a horizontal patch, the normal lies in the incidence plane and there is no shift.
- **S3 axes:** S3 defines y along ground range and x along azimuth. It sets tan α_rg := −n_y/n_z and tan α_az := −n_x/n_z (7.31), and cos θ0 = e_h·n = −n_y sin θ + n_z cos θ (7.33).
  - Warning: as extracted, the intermediate eqs. (7.32), (7.35) and (7.36) in S3 do not reproduce (7.37) with consistent signs. Some minus signs are probably lost in extraction, so do not take sign conventions from S3.
- **Azimuth-slope direction:** no source I read states which along-track direction counts as positive.
  - S4's Fig. 1 caption says only: "The azimuth slope is negative and the ground range slope is positive". I could not see the figure.
  - The look angle is defined only as "radar look angle". No source says whether it is measured from nadir or how it relates to the incidence angle. S3 uses it as the rotation angle about the azimuth axis from ground to radar coordinates.
- **Scattering-matrix convention (BSA/FSA):** not stated in any source read. S2 uses `i`.
- **Orientation-angle sign, my own numerical check (not a source statement).** I used the S2 definitions with S0 = diag(1, 0.4) rotated by 10°.
  - S' = R S Rᵀ with R = [[c, s], [−s, c]] gives an estimate of −10°, with S_RR phase −2θ and S_LL phase +2θ.
  - S' = Rᵀ S R gives +10°, with S_RR phase +2θ and S_LL phase −2θ.
  - S1's eq. (2)-(3) as extracted (S̃RR ∝ e^{−i2θ}, ⟨S̃RR S̃LL*⟩ ∝ e^{−i4θ}) would therefore make the estimator in S1's own eqs. (4)-(5) return −θ. Either S1 defines S_RR differently from S2 (S1 gives no S_RR definition in H/V terms), or S1 has a sign slip, or the extraction is wrong.
  - Only the original (A) or (B) can settle which rotation sense is "positive θ" for the estimator and how it maps to positive ω.

## (d) Gaps
1. Verbatim text, equation numbers and page numbers in the originals (A) and (B) were not obtained. Getting them needs IEEE access, for example the user's library. All formulas above are secondary.
2. Whether (B) restates the slope relation from (A) is unconfirmed. S1 (by the same authors) says "Lee [4] and Pottier [6] have found that orientation shifts are also affected by the radar look angle and the range slope", with [4] = (B). That suggests (B) discusses it, but I did not see it.
3. Still unknown:
   - the positive direction of the azimuth slope;
   - the look-angle definition;
   - whether the azimuth slope is ω or tan ω. S1 and S2 call "tan ω the azimuth slope" and ω the "azimuth slope angle".
   - BSA/FSA convention.
   - the mapping between the estimator's sign and the geometric θ. Fig. 1 of (A) is not readable in any source I read.
4. Whether (B) prints S_RR and S_LL with `j` or `i`, or uses a different normalisation, is unknown. The definitions above come only from S2, which cites (A).

## Process notes
- Opening an IEEE Xplore PDF link (for the open-access Wang/Ainsworth/Lee 2022 JSTARS paper) in the Browser pane triggered a file-save dialog on the user's screen. I did not retry it.
- A follow-up curl download of that PDF was denied by the permission classifier, and I did not work around it.
- Nothing was installed and no project files were edited. Temporary downloads are in the scratchpad dl_* folders.
