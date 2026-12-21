# UF Implementation Report — P2-2 atmospheric delay, attenuation and the stop-and-go budget (REQ-057 ~ REQ-061)

Date: 2026-12-21
Gate G2: PASS (`rd/uf_if_coverage_review.md`, P2-2 section)
Scope: the 15 new UFs (UF-01-14, UF-04-18 ~ 25, UF-08-50 ~ 55) and the 18 revised UFs. Design commit 57797ea.
Not committed.

## Summary

| Item | Result |
|---|---|
| New UFs | 15 / 15 implemented |
| Revised UFs | 18 / 18 implemented (UF-08-12 calls UF-08-55 for `eval_spec.metrics` "atmosphere") |
| UF → code map | `evidence_pack/p2_atmosphere/uf_code_map_20261221.md` |
| `(PLANNED P2-2)` markers | all 86 removed from `rd/uf.md`; the 81 named tests exist |
| Ownership | 188 UF, 0 mismatches (UF-local 161, guard-rail+chain 17, IF-acceptance 10) |
| Pre-change records | taken on 57797ea before any `src/` edit: ATT0, CRAB0, TURB0A, CURV0 CPU hashes (`p22_baseline_before_cpu.json`), the delay model of all 25 regression scenes (`p22_delay_choices_before_cpu.json`). The P1-5 16-scene records and `p21_baseline_before_cpu.json` stay valid because `src/radarsim` did not change between 643627e and 57797ea |
| Unit tests | 934 passed, 0 failed, 0 skipped on the final code (`evidence_pack/p2_atmosphere/regression/run_unit_final.log`) |
| P2-2 integration and e2e | 7 / 7 imaging integration, 1 / 1 polarimetric e2e (final code, `run_p22_final.log`), CPU/GPU equivalence 5 / 5 (SLC relative difference ATM0 comp 3.6·10⁻¹³, ATM0 nocomp 1.0·10⁻¹³, ATM1 HH and HV 0, ATM1S VV comp 2.8·10⁻⁹ with face-mean σ⁰ 7·10⁻¹¹ dB; limits 10⁻⁴ and 0.01 dB; every GPU rerun bit-identical), delay-model choice 25 / 25 unchanged |
| Regression (REQ-061) | passed (1 h 31 min, CPU): ATT0, CRAB0, CURV0, TURB0A equal to `p22_baseline_before_cpu.json`; CURVED, FOREST0, GEOREG0, SUBAP, WATER0 equal to the P2-1 record `p21_baseline_before_cpu.json` (`p22_baseline_after_cpu.json`, `p21_scenes_after_p22_cpu.json`, `run_regression.log`) |
| Performance record | passed: `reports/performance/p2_atmosphere.json`, ATM0 comp / nocomp, ATM1 HH / HV, ATM1S VV comp on CPU and GPU, stages config, atmosphere, raw, bp, calibration; peak host memory at most 5.5 GB (ATM1S CPU), device 2.1 GB. ATM1S totals: CPU 967 s, GPU 228 s. The atmosphere time sums the calls to UF-04-21 and UF-04-25 inside the other stages, over all worker threads, so on CPU it can exceed the run total (ATM1S CPU 1465 s) |
| Acceptance | REQ-057 ~ REQ-061 met (REQ-057 acceptance 2 after the Q-67 sag correction) |
| RED step | not shown: the library and the tests were written in the same pass, so no test was run against missing code first. The tests assert the acceptance values of the requirements (validation examples, independent integrals, IF-08 predictions), not the implementation |

## New code

| Area | Files |
|---|---|
| ITU-R tables (two extraction paths, P22-D8) | `itu_tables.py` (line parse, `gen_itu_tables.py`), `evaluation/itu_tables_ref.py` (word positions, `gen_itu_tables_ref.py`); value for value equal |
| Atmosphere library (UF-04-18 ~ 25) | `atmosphere.py` |
| Config (UF-01-02, 01-03, 01-14) | `config/atmosphere.py`, `config/schema.py`, `config/validate.py` |
| Synthesis (UF-04-05, 04-14, 04-15) | `signal/geometry.py`, `signal/contributions.py`, `signal/echo.py`, `signal/synth_impulse_fft_gpu.py` |
| Imaging (UF-05-07 ~ 09) | `imaging/bp.py`, `imaging/bp_gpu.py` (kernels `bp_block_atm`, `bp_block_pc_atm` generated from the existing sources; `bp_block` and `bp_block_pc` unchanged), `imaging/form_slc.py`, `imaging/delay_model.py` |
| Calibration (UF-06-02) | `calibration/calibrate.py` |
| Products (UF-07-01 ~ 03) | `products/atmosphere_meta.py`, `products/metadata.py`, `schemas/metadata.schema.json` |
| IF-08 (UF-08-04, 08-50 ~ 55) | `evaluation/atmosphere_ref.py`, `evaluation/atmosphere_eval.py`, `evaluation/oracles.py` |
| Runner (UF-09-04, 09-05, 09-08) | `runner/core.py`, `runner/raytracing_benchmark.py` |
| Types | `types.py` (`AtmosphereModel`, `LegAtmosphere`; optional `DerivedQuantities.atmosphere`, `atmosphere_window_m`, `SLCImage.atmosphere_compensated`) |
| Tests | `tests/p22_support.py` (ATM0, ATM0F, ATM1, ATM1S, TURN0); unit `test_atmosphere_attenuation.py`, `test_atmosphere_path.py`, `test_atmosphere_reference.py`, `test_atmosphere_image_prediction.py`, `test_p22_config_rules.py` and additions to ten existing files; integration `test_atmosphere_imaging_integration.py`, `test_p22_regression_integration.py`; e2e `test_atmosphere_polarimetric_e2e.py` |

## Acceptance results (evidence in `evidence_pack/p2_atmosphere/`)

| REQ | Check | Measured | Limit |
|---|---|---|---|
| 057 | 10⁴ pairs, flat heights, (315, 7350) and (400, 6000) | closed form vs IF-08 integral within the limit for every pair | max(0.1 mm, 10⁻⁵ ΔL) |
| 057 | same pairs, curvature, (315, 7350) | worst 2.0·10⁻⁵ relative with the Q-67 sag correction (0.44 % without it) | max(1 mm, 5·10⁻³ ΔL) |
| 057 | same pairs, curvature, (400, 6000) | worst 2.8·10⁻⁵ relative (0.54 % and 249 pairs above 0.5 % without it); 6.8·10⁻⁴ at the config bound H = 1000 m | max(1 mm, 5·10⁻³ ΔL) |
| 057 | ATM0 origin target, per-pulse phase vs vacuum raw (424 pulses within 20 dB) | worst 0.0009 rad from −2π f_c (ΔL_tx + ΔL_rx)/c (mean −654 rad; `delay/atm0_phase_history.json`) | 0.05 rad |
| 057 | metadata reference excess path | IF-08 integral within 0.1 mm (1.6159 m one way) | 0.1 mm |
| 057 / 058 | config errors | N_s −1, H_m 0, rate 0 / −1, height 9000 → out_of_range; rain without height_m → missing_required; compensation without atmosphere → conflicting_fields | — |
| 058 | γ_gas, chain vs IF-08, 4 heights × 3 bands | within 1 % (both agree to about 10⁻⁶) | 1 % |
| 058 | IF-08 γ vs ITU-R validation examples | P.676-13 SpAtt 29 frequencies and P.838-3 Sp.Att 16 rows within 10⁻⁶ relative (chain also within 5·10⁻¹⁵) | 10⁻⁶ |
| 058 | γ_R chain vs IF-08, 9.65 GHz, 1/10/50 mm/h, 0/45/90°, H/V | within 10⁻⁶ dB/km | 10⁻⁶ dB/km |
| 058 | 10⁴ pairs, ATM1 atmosphere, both height definitions | leg attenuation within 0.001 dB | 0.001 dB |
| 058 | ATM1 peak intensity ratio per channel | HH −1.7000 / −1.7000, HV −1.6331 / −1.6330, VH −1.6331 / −1.6330, VV −1.5661 / −1.5661 dB (measured / predicted) | 0.05 dB |
| 059 | ATM0, ATM0F compensated | peaks within 0.002 px (ATM0) and 5·10⁻⁵ px (ATM0F) of the true positions | 0.1 px |
| 059 | ATM0, ATM0F uncompensated | ATM0 shifts 12.93 ~ 12.98 px within 0.0003 px, ATM0F 57.637 px against 57.6375 px predicted on the true ellipsoid line; ATM0 centre ≥ 5 px | 0.1 px |
| 059 | ATM1S σ⁰ (400 m surface), compensated vs no atmosphere | HH and VV within 6·10⁻⁷ dB | ±0.05 dB |
| 059 | ATM1S σ⁰ bias, uncompensated | HH −1.70006 vs −1.70010 dB, VV −1.56619 vs −1.56622 dB predicted | ±0.05 dB |
| 059 | metadata and model assumptions | `metadata.atmosphere` with model, params, compensation, reference legs; P2-A11 ~ A17, A20 sentences; none without an atmosphere | — |
| 060 | TURB0A, TURN0 judgement points | residual ≤ 1.3·10⁻⁷ rad, shift ≤ 3·10⁻⁷ px | π/8 rad, 0.1 px |
| 060 | TURN0 phase difference vs 2π/λ·\|û·½aτ²\| | within 0.1 % (about 9·10⁻⁷ rad) | ±20 % |
| 060 | straight vs bent ray, ATM0 / ATM0F and an altitude × slant-range grid | at most 8.8 mm (0.070 slant pixel, altitude 500 m at 50 km) | 0.1 slant pixel |
| 060 | closed form vs ellipsoid straight line | with the sag correction ATM0F 0.08 mm, grid at most 0.31 mm (endpoint-linear form: 24.5 mm and 67 mm) | recorded |
| 060 | F-284 | UF-05-09 and UF-08-04 project the range shift to the ground; all 25 regression scenes keep stop_and_go (largest budget shift 0.0145 px, set by the azimuth term) | — |
| 061 | see Summary | | |

## Implementation adjustments (recorded in `rd/uf.md` as 구현 반영)

1. UF-01-14 is split over three places (combination rules after normalisation, the empty block during normalisation,
   the 100 km height rule once the trajectory and scene bounds exist). Rule names and keys are unchanged.
2. UF-01-02 writes the sub-block defaults into the normalized block; there is no per-key defaulted flag inside it.
3. UF-06-02 computes K_g on the host when it has to undo attenuation, for both backends (the P2-1 precedent for
   attitude axes and beam-centre windows). The GPU K_g kernel is unchanged.
4. UF-08-51 uses a vectorised composite Gauss–Legendre rule (orders 24 and 48 must agree within 10⁻⁹) instead of
   scipy.quad, and adds the height definition `geodetic_linear` (the model definition of Q-62).
5. Q-67 (2026-12-21, your decision): on curved scenes the closed form adds the first-order sag term of the leg height
   h(s) = h_lin(s) − q·s(1−s), q = D²/(2 R_e), R_e the Gaussian mean radius at the frame latitude. Raw synthesis (CPU and
   GPU), BP compensation (CPU and both GPU kernels) and the receive window use the same expression; IF-08 integrates the
   term separately (64-point Gauss–Legendre). UF-08-52 therefore predicts curved scenes on the true ellipsoid line.
   Attenuation keeps the endpoint-linear heights of REQ-058 acceptance 3; its sag effect is recorded in P2-A21.
6. The ATM0 and ATM0F grids are ±45 m in azimuth (the IF table said ±20 / ±10 m): the ±16-cell PSF chip needs
   ±36 m. `rd/if_list.md` records this.
7. UF-07-02 builds the reference point from the configured grid when no SLC is produced.
8. UF-09-08 reuses `run_platform_benchmark` with a `stages` argument.

## Open items

1. **Attenuation sag on curved scenes: kept as is (Q-68, your decision 2026-12-21).** Against the true ellipsoid
   line the endpoint-linear attenuation differs per leg by at most 0.006 dB (gas) and 0.094 dB (rain) for ground
   scatterers within 50 km, 0.79 dB (rain) on the REQ-058 test grid, and about 4.7 dB (rain) on low-elevation legs just
   below the rain height (an earlier, narrower probe said 3.1 dB). `evidence_pack/p2_atmosphere/attenuation/
   attenuation_sag_check.py` measures this with the IF-08 integral alone; run it first if attenuation or σ⁰ on a curved
   scene looks wrong. A correction would compute the rain length below h_R on the parabolic height, add a first-order
   gas term, and move REQ-058 acceptance 3 to the true line.
2. The regression run started at 01:28, before the Q-67 source edits (01:48 ~ 02:03). Every Q-67 change sits behind an
   atmosphere-block check (`validate.py`, `form_slc.py`, `bp_gpu.py`) or the `atmosphere_pair` evaluation key, so the
   regression scenes, which have neither, run the same code. The equivalence and performance runs started at 03:00,
   after the edits.
