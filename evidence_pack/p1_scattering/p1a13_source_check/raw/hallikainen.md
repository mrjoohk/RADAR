# Source check: Hallikainen et al. 1985, "Microwave Dielectric Behavior of Wet Soil, Part I" (IEEE TGRS GE-23(1):25-34)

## Main result

**I could not read the original paper.** No open-access, author or repository copy could be fetched. Because of that, none of these could be checked against the original: the table number, the page numbers, the units of m_v, S and C, the measured-data tables, or the validity limits.

- **Abstract:** read from an index page that reproduces the publisher abstract.
- **Coefficients:** come only from SECONDARY sources.
- **Full table:** only one secondary source (IJRASET 2024) has all 9 frequencies × (ε′, ε″).
- **Partial cross-checks:** three or four other independent secondary sources cover 1.4, 6, 8 and 10 GHz.
- **No second source** was found for the 4, 12, 14, 16 and 18 GHz rows.

---

## (a) Sources read

### Attempts at the original (none gave readable full text)

| Source | URL | Outcome |
|---|---|---|
| IEEE TGRS paper on ResearchGate | https://www.researchgate.net/publication/3204378_Microwave_Dielectric_Behavior_of_Wet_Soil-Part_1_Empirical_Models_and_Experimental_Observations | HTTP 403 to WebFetch. The browser pane also got a 403. I made no further attempt (no bypass). |
| DTIC ADA134651 (Ulaby, Wu, Hallikainen, Dobson, an earlier RSL report: "Part I: Experimental Observations at 1.4 and 5 GHz") | https://apps.dtic.mil/sti/pdfs/ADA134651.pdf, https://apps.dtic.mil/sti/tr/pdf/ADA134651.pdf, https://apps.dtic.mil/sti/citations/ADA134651 | HTTP 403 or truncated stream. Not read. This is a related earlier report, **not** the 1985 Part I paper. |
| NTRS 19850014924 | https://ntrs.nasa.gov/api/citations/19850014924/downloads/19850014924.pdf | Not this paper: it is T. J. Schmugge, "Microwave Remote Sensing of Soil Moisture" (Feb 1985), a scanned PDF. Not relevant. |
| UMich MRS code 4.7 | https://mrs.eecs.umich.edu/codes/Module4_7/Module4_7.html | Names no model and gives no coefficients. Not usable. |

### What was read from the original

The abstract (ORIGINAL abstract text, as reproduced on an index page): NYCU Academic Hub, https://scholar.nycu.edu.tw/en/publications/microwave-dielectric-behavior-of-wet-soil-part-i-empirical-models/

The same page lists: pp. 25–34, 10 pages, vol. GE-23, issue 1, Jan 1985, DOI 10.1109/TGRS.1985.289497.

### SECONDARY sources read (all from the page text, URL given)

| ID | Source | URL | What it gives |
|---|---|---|---|
| S1 | K. Kumari, Vishu, V. K. Gupta, "Dielectric Studies of Soil at Various Microwave Frequencies," IJRASET, 2024, DOI 10.22214/ijraset.2024.64957 | https://www.ijraset.com/research-paper/dielectric-studies-of-soil-at-various-microwave-frequencies | **Full table.** Table:3 is ε′ and Table:4 is ε″, at 1.4, 4, 6, 8, 10, 12, 14, 16 and 18 GHz. I parsed the raw HTML table cells myself. HTML only, no page numbers. |
| S2 | JPL DESCANSO Sci-Tech Book Series vol. 2, Chapter 5, "Applications: Measurement of Surface Soil Moisture" | https://descanso.jpl.nasa.gov/SciTechBook/series2/06Chap5_110106_amf.pdf | Book p. 210 (PDF p. 10): Eqs. (5.1-17) to (5.1-20). Gives **1.4 GHz only**, ε′ and ε″, plus a worked loam example. |
| S3 | A. Singh et al., ISPRS Annals IV-5, 2018, pp. 197–, DOI 10.5194/isprs-annals-IV-5-197-2018 | https://isprs-annals.copernicus.org/articles/IV-5/197/2018/isprs-annals-IV-5-197-2018.pdf | Page 2 (journal p. 198): Eqs. (6) to (10). Gives **1.4 and 6 GHz**, ε′ and ε″. |
| S4 | K. Ben Khadhra, "Surface Parameter Estimation using Bistatic Polarimetric X-band Measurements," DLR Forschungsbericht 2008-20 | https://elib.dlr.de/55970/1/thesis.pdf | Thesis p. 40 (PDF p. 60): Table 3.1 and Eq. (3.25). Gives **8 and 10 GHz**, ε′ and ε″. |
| S5 | E. Harmsen, H. Parsiani, M. Torres, ASAE Meeting Paper 032278, 2003 | https://academic.uprm.edu/hdc/abe/PRAGWATER/review%20of%20several%20dielectric%20contant%20functions%20copy.pdf | pp. 3–4, Eq. (5). Gives **1.4 GHz ε′ only**. |
| S6 | Y. Jia et al., ISPRS Archives XLIII-B3-2022, p. 249– | https://isprs-archives.copernicus.org/articles/XLIII-B3-2022/249/2022/isprs-archives-XLIII-B3-2022-249-2022.pdf | Gives the equation form (p. 249, Eq. 2) and **different** "Hallikainen" coefficients (p. 251). See (c). |
| S7 | A. Singh et al., Geographies 2022, 2(4), 734–742 | https://www.mdpi.com/2673-7086/2/4/45/htm | Gives the form and caveats only, no coefficients. |

The MSState thesis (https://scholarsjunction.msstate.edu/cgi/viewcontent.cgi?article=2936&context=td) returned 403 and was not read.

---

## (b) Extracted items

### 1. Polynomial form

**From the original abstract (verbatim):**

> "The dielectric data as measured at room temperature are summarized at each frequency by polynomial expressions dependent upon both the volumetric moisture content m_v and the percentage of sand and clay contained in the soil; separate polynomial expressions are given for the real and imaginary parts of the dielectric constant."

So the original abstract confirms three things:
- one fit per frequency;
- the variables are m_v plus percent sand and percent clay;
- there are separate coefficient sets for ε′ and ε″.

**Equation as given by the SECONDARY sources:**

- S2, Eq. (5.1-17), p. 210:
  `ε = (a0 + a1 S + a2 C) + (b0 + b1 S + b2 C) m_v + (c0 + c1 S + c2 C) m_v²`
  S2 says: "This form is applicable to both the real and imaginary parts of the dielectric constant. The coefficients are functions of frequency, with values reported from 1.4 GHz to 18 GHz."
- S3 Eq. (6) and S5 Eq. (5) give the same form.
- S4 Eq. (3.25) has a typo: it prints "(c0 + c1S + c2)" with the C missing.

The original's equation number could not be checked.

**Units of S and C:**
- **Percent** in S2, S3 ("percentage of sand and clay"), S4 and S5 ("S is percent of sand and C is percent of clay").
- S1 says "percentage weight".
- S6 says "volume percentage". This conflicts with S1, and the original could not be checked.
- S2's worked example confirms percent units:
  - S2 Eq. (5.1-20), "typical loam", gives ε′ = 2.2575 + 22.9925 m_v + 101.8015 m_v².
  - S2 Fig. 5-5 uses a sandy loam with 51.5 % sand and 13.5 % clay.
  - Putting S = 51.5 and C = 13.5 into the 1.4 GHz ε′ coefficients below gives exactly 2.2575, 22.9925 and 101.8015. I did this arithmetic myself.
  - So S and C are percent, and the 1.4 GHz ε′ signs are confirmed.

**Units of m_v:** no source I read states them explicitly for this model.
- S5 plots θv from 0 to 0.40.
- S2's coefficient magnitudes (a constant term of about 2–3, c0 ≈ 119) only make sense if m_v is a fraction (cm³/cm³). This is my inference; no source states it.
- The original's definition could not be checked.

### 2. Coefficient table (SECONDARY: S1, cross-checked as noted)

ε′ (real part). Source: S1, Table:3, raw HTML values.

| f (GHz) | a0 | a1 | a2 | b0 | b1 | b2 | c0 | c1 | c2 | Cross-check |
|---|---|---|---|---|---|---|---|---|---|---|
| 1.4 | 2.862 | -0.012 | 0.001 | 3.803 | 0.462 | -0.341 | 119.006 | -0.5 | 0.633 | S2, S3, S5 agree. S2's loam arithmetic confirms the signs. |
| 4 | 2.927 | -0.012 | -0.001 | 5.505 | 0.371 | 0.062 | 114.856 | -0.389 | -0.547 | none found |
| 6 | 1.993 | 0.002 | 0.015 | 38.086 | -0.176 | -0.633 | 10.72 | 1.256 | 1.522 | S3 agrees (prints 10.720) |
| 8 | 1.997 | 0.002 | 0.018 | 25.579 | -0.017 | -0.412 | 39.793 | 0.723 | 0.941 | S4 agrees |
| 10 | 2.502 | -0.003 | -0.003 | 10.101 | 0.221 | -0.004 | 77.482 | -0.061 | -0.135 | S4 agrees |
| 12 | 2.2 | -0.001 | 0.012 | 26.473 | 0.013 | -0.523 | 34.333 | 0.284 | 1.062 | none found |
| 14 | 2.301 | 0.001 | 0.009 | 17.918 | 0.084 | -0.282 | 50.149 | 0.012 | 0.387 | none found |
| 16 | 2.237 | 0.002 | 0.009 | 15.505 | 0.076 | -0.217 | 48.26 | 0.168 | 0.289 | none found |
| 18 | 1.912 | 0.007 | 0.021 | 29.123 | -0.19 | -0.545 | 6.96 | 0.822 | 1.195 | none found |

ε″ (imaginary part). Source: S1, Table:4, raw HTML values.

| f (GHz) | a0 | a1 | a2 | b0 | b1 | b2 | c0 | c1 | c2 | Cross-check |
|---|---|---|---|---|---|---|---|---|---|---|
| 1.4 | 0.356 | -0.003 | -0.008 | 5.507 | 0.044 | -0.002 | 17.753 | -0.313 | 0.206 | S2 and S3 agree. S2's PDF math layout is hard to read; S3 is clear. |
| 4 | 0.004 | 0.001 | 0.002 | 0.951 | 0.005 | -0.01 | 16.759 | 0.192 | 0.29 | none found |
| 6 | -0.123 | 0.002 | 0.003 | 7.502 | -0.058 | -0.116 | 2.942 | **0.452** | 0.543 | **S3 gives c1 = −0.452.** See (c). Everything else agrees. |
| 8 | -0.201 | 0.003 | 0.003 | 11.266 | -0.085 | -0.155 | 0.194 | 0.584 | 0.581 | S4 agrees |
| 10 | -0.07 | 0 | 0.001 | 6.62 | 0.015 | -0.081 | 21.578 | 0.293 | 0.332 | S4 agrees (prints -0.070, 0.000, 6.620) |
| 12 | -0.142 | 0.001 | 0.003 | 11.868 | -0.059 | -0.225 | 7.817 | 0.57 | 0.801 | none found |
| 14 | -0.096 | 0.001 | 0.002 | 8.583 | -0.005 | -0.153 | 28.707 | 0.297 | 0.357 | none found |
| 16 | -0.027 | -0.001 | 0.003 | 6.179 | 0.074 | -0.086 | 35.126 | 0.143 | 0.206 | none found |
| 18 | -0.071 | 0 | 0.003 | 6.938 | 0.029 | -0.128 | 29.945 | 0.275 | 0.377 | none found |

Notes on the table:
- S1 drops trailing zeros (for example 2.2, -0.5, 48.26, 6.96, 0). Where S3 or S4 cover a row, they print three decimals.
- Search-engine snippets of the ResearchGate text layer of the original showed the strings "119.006", "-0.500", "0.633", "48.260", "26.473", "15.505", "29.123", "1.912", "2.942", "0.452" and "0.543". This hints that the original table holds these numbers. But I did not read that page, so it is **not** verification. Signs and positions are unknown.
- One snippet also showed "-0.101" next to 119.006, -0.500 and 0.633. I could not place it.

### 3. Frequency range, soil texture and moisture range

- **Original abstract:** "five different soil types at frequencies between 1.4 and 18 GHz". Soil texture effect is "most pronounced at frequencies below 5 GHz". Fits are for data "measured at room temperature".
- **SECONDARY S1, S3 and S7:** the coefficient frequencies are 1.4, 4, 6, 8, 10, 12, 14, 16 and 18 GHz. S7 says "nine discrete set of frequencies".
  - S5 lists "1.4, 6, 8 10 12, 14, 16 and 18 GHz" (no 4 GHz).
  - S1's text also mentions "2.5 GHz", but its tables have no 2.5 GHz row.
- **Sand/clay percentages and moisture range of the five soils:** not found in any source I read. The original's soil table could not be checked.

### 4. Measured-data table in the original

Could not be checked. The original was not read.

### 5. Validity limits and caveats

**From the original abstract only:**
- the fits are for room-temperature data;
- it gives the frozen-soil observation that "a fraction of the soil water component remains liquid even at temperatures of -240°C". That is the index page's text, probably a typo for −24 °C, and it is unverified.

**SECONDARY caveats:**
- **Upper moisture limit:** S3 (p. 2) says "Both these empirical models (Dobson et al., 1984, Hallikainen et al., 1985) are valid only up to a VWC of 50% (Nolan and Fatland, 2003)". S7 says the same and adds "the sample size for calibrating coefficients in the Hallikainen model is small (N < 100)".
- **Discrete frequencies only:** S6 (p. 249) says the coefficients are "obtained at a few fixed frequency points".
- **Clay at low moisture:** S5 (p. 8) says "For clay at low moisture contents, the Hallikainen model actually decreases slightly, which appears to be physically unrealistic".
- **None of these caveats** could be traced to text in the original.

---

## (c) Disagreements between sources

1. **6 GHz ε″, coefficient c1:**
   - S1 (IJRASET Table:4) gives **+0.452**.
   - S3 (ISPRS 2018, Eq. 10) gives "(2.942 − 0.452S + 0.543C)", i.e. **−0.452**.
   - All other 6 GHz values agree between the two. **Unresolved** without the original.
   - Context only, not evidence: in S1, every other ε″ c1 from 4 to 18 GHz is positive, and only the 1.4 GHz value (−0.313) is negative.
2. **S6 (ISPRS 2022, p. 251) gives a completely different 1.4 GHz "Hallikainen" set:** a0=2.378, a1=0.326, a2=-0.046, b0=10.750, b1=59.894, b2=15.704, c0=73.555, c1=-58.372, c2=-14.154.
   - These do not match S1, S2, S3 or S5. They look like a refit, perhaps using fractional S and C. S6 does not say where they come from.
   - A search result pointed to Zeng et al. 2012, who refit the Hallikainen form to Dobson-model output. I did not read that paper.
   - Do not use S6's set as the original table.
3. **What S and C are measured as:** S1 says "percentage weight" and S6 says "volume percentage". The original was not checked.
4. **Frequency lists:** S5 leaves out 4 GHz, and S1's prose adds 2.5 GHz with no table row.
5. **Typo in S4:** Eq. (3.25) drops the C in the c2 term. Its Table 3.1 values match S1.

Agreement summary:
- **1.4 GHz:** ε′ agrees across 4 sources (S1, S2, S3, S5); ε″ agrees across 3 (S1, S2, S3).
- **6 GHz:** S1 and S3 agree except ε″ c1.
- **8 and 10 GHz:** S1 and S4 agree exactly.
- **4, 12, 14, 16 and 18 GHz:** single-source (S1 only).

## (d) What I could not find

- Any readable copy of the original paper (IEEE paywall; the ResearchGate and DTIC copies returned 403).
- The original's equation number, table number, and the page numbers of the coefficient table.
  - One search-engine summary claimed the coefficient table is "Table II", but I did not read a page saying so. Unverified.
- The original's statement of m_v units and whether S and C are by weight.
- The texture (sand/silt/clay %) and moisture range of the five soils, and any measured-data table.
- Any validity limits stated by the original authors.
- A second independent source for the 4, 12, 14, 16 and 18 GHz rows.
- How I fetched the PDFs: WebFetch saved them on this PC inside a DRM wrapper ("BMS DocuRay" header), so they could not be read locally. I extracted PDF text in memory with pypdf and wrote nothing to disk.
