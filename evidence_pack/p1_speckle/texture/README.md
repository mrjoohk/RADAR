# REQ-016 texture evidence (2026-12-05)

`k_distribution_fit.json` is written by
`tests/integration/test_k_distribution_speckle_integration.py::test_textured_surface_intensity_is_k_distributed`.

## Window choice

REQ-016 does not fix the processing windows. The acceptance test uses Hamming windows in range and azimuth.

Diagnostic (one face, ν = 1, patch 4.5·ρ_az, 1520 patches, full 3 dB beam, seed 3):

| windows | speckle-only ratio I/(μ·τ) ENL | K-S p vs K(ν = 1) | ν̂ |
|---|---|---|---|
| uniform | 0.013 | 0.0013 | 1.13 |
| Hamming | 0.92 | 0.95 | 1.01 |
| Taylor (nbar 5, −35 dB) | 0.53 | 0.58 | 1.00 |

With uniform windows about 5 % of the PSF energy lies beyond ±2.25 resolution units. Light from bright
neighbour patches then fills the centre of dark patches. At ν = 1, one patch in ten has τ < 0.1, so the lower
tail of the sample is filled in and K-S rejects the K-distribution. Hamming sidelobes (−43 dB) remove this.

## Sample size

The ±25 % ν̂ criterion needs more than the 2000-patch minimum to pass reliably. A Monte Carlo check of the
moment estimate on ideal K samples (2000 trials) gave these pass rates:

| patches | ν = 1 | ν = 4 |
|---|---|---|
| 2000 | 0.89 | 0.77 |
| 5000 | 0.97 | 0.94 |
| 10000 | 1.00 | 0.99 |

The test uses about 4900 patches per ν (70 × 72, minus the 3-resolution-unit inset).

## Density 40 and the ν = 4 bias (Q-22, 2026-12-05)

The acceptance test now runs at density 40 (Q-22). Each ν runs as its own scene, because one face at density 40
holds about 9.2·10⁶ of the 10⁷ scene limit.

At density 40, K-S passes in every run. The moment estimate at ν = 4 is low in all five seeds:
2.99 / 3.42 / 3.47 / 3.58 / 3.81 (evaluator values for seeds 3–7). Seed 3 is the test seed, and 2.99 misses the ±25 % band.
Pooled over the 23 800 interior patches, ν̂ = 3.38. A Monte Carlo with i.i.d. exponential speckle on the
realized τ put that at p = 0.005, and this was first reported as a systematic −14 % bias. The investigation
below (2026-12-06) does not support that claim.

## F-1 investigation (2026-12-06, `f1_root_cause_20261206.json`)

1. **Synthesis and imaging are exact.** At 312 patch centres of seed 3, the chain SLC equals an aperture-centre
   direct sum over the scene's own scatterers (|γ| = 0.998, residual power 0.6 %). The sum also reproduces the
   twelve brightest outliers. The low ν̂ is therefore a property of the scatterer set, not of raw synthesis,
   back-projection or calibration.
2. **The scatterer set is random.** It has no duplicate positions and Poisson cell counts (var/mean 1.0006).
   Phases show no spatial clustering from 2 cm to 50 cm, with or without the imaging phase 4πR/λ. The raw PCG64
   phase draw is independent of the same point's position draws (Fourier dependence ≤ 5·10⁻⁴, noise 3·10⁻⁴).
3. **Ideal imaging is unbiased.** Independent random scatterers under the same Hamming PSF and τ field give
   ν̂ ≈ 4.0 (15 realizations).
4. **Seed 3 is a tail draw.** On the same seed-3 positions and τ, 40 fresh phase sets give ν̂ = 4.25 ± 0.52
   (p5 3.55). This spread matches i.i.d. exponential speckle (sd 0.51). The original phases give 2.96; shifting
   them by one index gives 4.74.
5. **No clear bias on new seeds.** Seeds 8–17 were run with the direct sum, comparing the original phases with 8
   fresh phase sets per seed. The original ν̂ averaged 3.76 and the fresh 3.97: a paired difference of
   −0.21 ± 0.11 (−5 %, 1.9σ). The rank sum was 29 against an expected 40 ± 8. All ten pass ±25 %.

Conclusion: no defect was found in the chain. The test failure comes from the sampling spread of the moment
estimator. At about 4900 patches its sd is about 0.45–0.5 at ν = 4, so the ±25 % band (±1.0) is missed in roughly
5–10 % of seeds. Over 15 seeds, the original-phase ν̂ failed once (seed 3, the test seed). A small residual
tendency (about −5 %) is possible but not significant, and no mechanism for it was found. (Revised below under "Pooled ν̂".)

## Pooled ν̂ (Q-23, 2026-12-06, `k_distribution_fit.json`)

The user chose to judge ν̂ on more patches. The REQ-016 test now runs four scenes per ν (seeds 3–6, 4896 patches
each) and pools ⟨I⟩ and ⟨I²⟩ weighted by patch count. K-S and β⁰ still use the seed-3 scene.

| ν | per-scene ν̂ (seeds 3, 4, 5, 6) | pooled ν̂ (19 584 patches) | band | K-S p (seed 3) |
|---|---|---|---|---|
| 1 | 1.025, 0.948, 1.004, 1.002 | 0.992 | 0.75–1.25 | 0.389 |
| 4 | 2.986, 3.423, 3.470, 3.580 | 3.350 | 3.0–5.0 | 0.616 |

The test passes. At ν = 4, however, the pooled value is 16 % low, and the margin to the band (0.35) is only about
1.4 sd of the pooled estimate (≈ 0.25). Seeds 4–6 are the same seeds that ran low before, so this run adds no new
evidence on bias.

Revised reading of F-1: over all 15 seeds run so far (3–7 through the chain, 8–17 through the direct sum), the
original-phase ν̂ averages 3.66. That is −8.5 %, about 2.6 standard errors below 4.0, while fresh phases on the
same scatterers average 4.0–4.25. Item 5 above judged seeds 8–17 alone (−5 %, 1.9σ); taken together with seeds
3–7, a downward bias of roughly 5–10 % at ν = 4 is likely. ν = 1 shows none (pooled 0.99). No mechanism has been
found: the checks in items 1–3 still hold. (Superseded on 2026-12-07: see "Bias study".)

## Bias study (2026-12-07, `f1_bias_study_20261207.json`)

Seeds 18–47 and 101–160 were fixed before running. Each seed builds the REQ-016 ν = 4 scene and evaluates the
direct sum over its own scatterers at 4760 interior patch centres (`f1_bias_study_direct_sum.py`; the direct sum
equals the chain SLC, item 1). The scene's own phases ("orig") are compared with four i.i.d. uniform phase sets on
the same scatterers ("fresh").

| seeds | n | orig mean ν̂ | fresh mean ν̂ | paired orig − fresh | rank of orig among 4 fresh (0…4) |
|---|---|---|---|---|---|
| 18–47 | 30 | 4.08 | 4.01 | +0.08 ± 0.09 | 5, 3, 5, 14, 3 |
| 101–160 | 60 | 4.06 | 4.04 | +0.02 ± 0.08 | 11, 16, 9, 13, 11 |

Conclusion: ν̂ at ν = 4 is not biased. The scene's phases behave like fresh i.i.d. phases, and small seeds are not
special. Over the 90 seeds, the single-scene ν̂ has mean 4.07 and sd 0.56; 7 of 90 (7.8 %) fall outside [3.0, 5.0],
which matches the 5–10 % estimate. The four-scene pooled estimate has sd ≈ 0.28, so the band is about 3.6 sd wide
on each side. The low values of seeds 3–17 (mean 3.65) were not reproduced and are treated as chance. Seed 3 was
examined because it failed, which inflated that early estimate.

A seed-100 decomposition shows where the spread comes from. The realized texture moment ⟨τ²⟩/⟨τ⟩² is 1.24, close
to 1.25 expected. The speckle moment ⟨S²⟩/⟨S⟩² (S = I/τ) varies from 1.96 to 2.07 between phase sets, and τ and S
are uncorrelated. Because r = ν̂⁻¹ ≈ (⟨τ²⟩/⟨τ⟩²)(⟨S²⟩/⟨S⟩²)/2 − 1 and 1/ν = 0.25 is small, a 1 % change in the speckle
moment moves ν̂ by about 0.2. This is why ν̂ at ν = 4 needs many patches.

The REQ-016 test keeps seeds 3–6. Its pooled ν̂ of 3.35 is low because those seeds ran low, not because of a bias.
The seeds were not changed, to avoid picking seeds by their results.
