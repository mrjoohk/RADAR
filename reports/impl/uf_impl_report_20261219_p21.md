# UF Implementation Report — P2-1 earth curvature, flight plan and turbulence, attitude pointing (REQ-050 ~ REQ-056)

Date: 2026-12-19
Gate G2: PASS (`rd/uf_if_coverage_review.md`, P2-1 section)
Scope: the 14 new UFs (UF-01-13, UF-02-07 ~ 12, UF-03-28, UF-08-44 ~ 49) and the 28 revised UFs, plus one UF the design
missed (UF-05-09). Design commit c547e2d. Not committed.

## Summary

| Item | Result |
|---|---|
| New UFs | 14 / 14 implemented |
| Revised UFs | 28 / 28 implemented, plus UF-05-09 (chain gap found while implementing) |
| UF → code map | 0 missing (`evidence_pack/validation/check_p21_uf_code_map.py`, table in `evidence_pack/p2_platform/uf_code_map_20261219.md`) |
| `(PLANNED P2-1)` markers | all 113 removed from `rd/uf.md`; declared test references 966 / 966 present, 0 planned, 0 missing (uf-chain-validator `validate_test_paths.py`). Three planned names had a hyphen (`..._1e-6`, `..._1e-4_rad`, `..._1e-12`); the functions use `_1e_6`, `_1e_4_rad`, `_1e_12` and `rd/uf.md` now says so |
| Ownership | 173 UF, 0 mismatches with `rd/if_decomposition.md` (UF-local 148, guard-rail+chain 15, IF-acceptance 10) |
| Unit tests | 836 passed, 0 failed, 0 skipped (`evidence_pack/validation/junit_unit_20261219_p21.xml`, slow and GPU tests included) |
| RED check | the new unit tests run against the pre-P2-1 code (a worktree of c547e2d): 7 of 8 new files fail at import (no P2-1 modules) and all 6 config-rule tests fail on their assertions |
| P2-1 integration and e2e tests | 16 run on the final code: 15 passed, 1 failed (`test_turb0_focus_and_intensity_ratio`, azimuth PSLR, below), 0 skipped (`evidence_pack/validation/junit_p21_integration_20261219.xml`; GPU present). After the Q-60 decision the three TURB0 e2e tests were rerun: 3 passed, 0 skipped (`evidence_pack/validation/junit_p21_turb_e2e_20261219.xml`), so 16 / 16 pass. The five-scene regression test is run on its own (next rows) |
| Regression, P1-5 16 scenes (CPU sha256) | 16 / 16 equal to the records (`evidence_pack/p2_platform/regression/p21_regression16_cpu_20261219.txt`) |
| Regression, GEOREG0, FOREST0, WATER0, REQ-013 curved trajectory, REQ-015 sub-apertures | 5 / 5 equal: every product sha256 (raw, slc, σ⁰, GEOREG0 slc/σ⁰ and five truth maps) matches the record made on c547e2d in a detached worktree (`p21_baseline_before_cpu.json`, `p21_baseline_after_cpu.json`; GEOREG0 3,699 s) |
| Older PSF/position tests after the evaluation change (their reports `reports/psf_bandset/summary.json` and `reports/fast_mode/*.json` moved by ≤ 0.01 % at this stage; after the 3-Gate chip fix B1 the full run measures IRW ≤ 0.0083 %, PSLR/ISLR ≤ 0.052 dB against HEAD) | 13 / 13 passed in the 10 files that measure PSF, position or point RCS (`evidence_pack/validation/junit_older_eval_20261219_p21.xml`) |
| Acceptance | REQ-050 ~ REQ-056 met. REQ-055's azimuth PSLR criterion was changed to "LEVEL0-5 value ±0.3 dB" by your decision (Q-60, below) |

## New code

| Area | Files |
|---|---|
| Config (UF-01-02, UF-01-03, UF-01-13) | `config/platform.py` (flight-plan normalisation, P2-1 rules, flight generation call, beam-centre pulse default, consumer views); `config/schema.py`, `config/validate.py`, `config/geo.py` |
| External frames, attitude, axes, beam centre (UF-02-07, 02-10 ~ 12) | `attitude.py` |
| Flight plan and turbulence (UF-02-08, 02-09) | `flight.py` |
| Ellipsoid scene (UF-03-28) | `curvature.py` |
| IF-02 entry (UF-02-03 ~ 06) | `trajectory.py` |
| Synthesis (UF-04-03, 04-14, 04-15) | `signal/geometry.py`, `signal/contributions.py`, `signal/synth_impulse_fft_gpu.py` |
| Imaging (UF-05-04 ~ 10) | `imaging/form_slc.py`, `imaging/bp.py`, `imaging/bp_gpu.py` (a second kernel `bp_block_pc` built from the same source; the source of `bp_block` is unchanged), `imaging/delay_model.py` |
| Calibration (UF-06-01, 06-02) | `calibration/calibrate.py` |
| Products (UF-07-01 ~ 04) | `products/platform_meta.py`, `products/metadata.py`, `schemas/metadata.schema.json` |
| Independent references and metrics (UF-08-06, 08-12, 08-44 ~ 49) | `evaluation/platform_ref.py`, `evaluation/p21_eval.py`, `evaluation/evaluate.py`, `evaluation/metrics.py` |
| Runner (UF-09-01, 09-05, 09-08, UF-12-04) | `runner/core.py` (`make_turbulence_rng`, flight-generation and attitude stages, `truth_track`), `runner/raytracing_benchmark.py` (`run_platform_benchmark`) |
| Types | `types.py` (FlightStates, BeamCentre; optional fields of StateVectors, PlatformState, DerivedQuantities; `StateVectors.to_bytes` unchanged, so input_hash keeps its definition) |
| Errors | `errors.py` (warning code APERTURE_TRUNCATED) |

## Acceptance results (evidence in `evidence_pack/p2_platform/`)

| REQ | Check | Measured | Limit |
|---|---|---|---|
| 050 | one track as ENU, ECEF and geodetic npz | pulse positions 1.9e-9 m, velocities 3.7e-7 m/s, SLC 3.1e-8 relative | 1e-8 m, 1e-6 m/s, 1e-5 |
| 050 | 50 Hz sinusoidal attitude, SLERP | line of sight within 1e-4 rad | 1e-4 rad |
| 051 | level flight, turn, wind, climb | ellipsoid height 5e-9 m; ground speed 7e-14 relative; turn radius 2e-7 relative; crab equals asin(W_⊥/(V_a cos γ)) to 1e-9 rad per sample | 1 mm, 1e-6, 1e-4, 1e-9 rad |
| 052 | 64 realisations x 600 s | worst 1/3-octave band 0.60 dB; std ratios 0.985 ~ 1.041 | ±1 dB, ±5 % |
| 052 | TURB0A products | pulse positions = Hermite of platform_flight (1e-9 m), platform_attitude = SLERP of platform_flight (1e-9 deg) | — |
| 053 | 10^4 random attitudes, 12 mount/side combinations (kept samples > 30,000) | axes within 1e-12 rad of the independent rotation; level body_fixed = A9 with the ellipsoid normal (1e-12 rad) | 1e-12 rad |
| 053 | ATT0 / ATT0S pulse peaks (674 / 668 pulses within 6 dB) | 0.036 / 0.036 dB; ATT0S vs body_fixed prediction 10.6 dB | ±0.2 dB; ≥ 1 dB |
| 053 | CRAB0 and no-wind run | offsets ≤ 0.004 px; azimuth IRW along the beam-centre line of sight 0.1 % from theory (ψ_c 2.12°); intensity ratio 0.00003 dB from prediction; Doppler −1.1e-4 PRF | 0.1 px, ±2 %, ±0.3 dB, ±0.02 PRF |
| 053 | CRAB0-D (400 m x 400 m surface) | σ⁰ −10.07 vs −10.01 dB without wind; Doppler −8.0e-4 PRF | ±0.3 dB, ±0.02 PRF |
| 053 | CRAB0 sub-apertures at ψ_c ∓ Ψ/4 | offsets ≤ 0.073 px; ratio −0.067 vs −0.065 dB predicted | 0.1 px, ±0.3 dB |
| 053 | t0_s shifted by half the pulse span | one APERTURE_TRUNCATED (uncovered 1.000, minimum covered 0.500); none by default | — |
| 053 | rule errors | stabilized without source → missing_required; s_m 50° → out_of_range; body_fixed + truth_maps → conflicting_fields; beam above horizon → TrajectoryError with the time | — |
| 054 | 10^4 points within 50 km | ellipsoid height within 1e-6 m (independent geodesy), x, y unchanged | 1e-6 m |
| 054 | 200 m square at (0, 8000) | normal = ellipsoid normal within 1e-9 rad, vertex distances within 1e-9 m | — |
| 054 | CURV0 | peak 0.002 px from the independent true position (z −5.03 m); tangent-plane control moves it 5.02 m | 0.1 px; ≥ 4 m |
| 055 | TURB0 (5 targets, CPU) | offsets ≤ 0.016 px; IRW within 0.9 %; range PSLR within 0.21 dB of theory; azimuth PSLR within 0.041 dB of LEVEL0-5 (against theory +0.38 (c), +0.35 (w), +0.21 (e), +0.07 (s), −0.04 (n) dB, recorded only); intensity ratios within 0.02 dB | 0.1 px, ±2 %, range ±0.3 dB of theory, azimuth ±0.3 dB of LEVEL0-5 (Q-60), ±0.3 dB |
| 055 | nominal-trajectory control | peaks drop 48 ~ 60 dB | > 3 dB |
| 055 | TURB0A | offsets ≤ 0.044 px; intensity ratios within 0.09 dB | 0.1 px, ±0.3 dB |
| 056 | ATT0, CRAB0, TURB0A, CURV0: CPU vs GPU, GPU repeat | SLC 4e-10 ~ 1.3e-9; GPU SLC sha256 equal; platform_state bit-identical | ≤ 1e-4 |
| 056 | performance record | `reports/performance/p2_platform.json`, all stages, host memory ≤ 1.2 GB | ≤ 8 GB |

## Decided: REQ-055 azimuth PSLR in TURB0 (Q-60)

TURB0's five targets are 20 m apart (about 18 azimuth resolution cells). The far sidelobes of the neighbours (amplitude
about 1/(π·18) ≈ 0.018 of their peak) add coherently to the centre target's first sidelobe (0.22 of its peak), which
moves the measured PSLR by up to about ±0.7 dB. The turbulence-free LEVEL0-5 run, with the same layout, has the same
deviations (+0.40, +0.39 dB). TURB0 differs from LEVEL0-5 by at most 0.05 dB, and a single target on the same grid
matches theory to 0.02 dB. The REQ wording "PSLR 이론값 ±0.3 dB" therefore cannot be met by this scene. The test
`test_turb0_focus_and_intensity_ratio` asserted the REQ as written and failed on targets c and w.

Decision (2026-12-19, Q-60 in `rd/clarification_log.md`): the azimuth PSLR is judged against the LEVEL0-5 value of the
same target ±0.3 dB, which isolates the turbulence effect; the range PSLR keeps the theory ±0.3 dB. `rd/requirements.md`
REQ-055, the coverage row in `rd/uf_if_coverage_review.md` and the test were changed accordingly. The test still records
the azimuth PSLR against theory. Rerun: TURB0 − LEVEL0-5 azimuth PSLR −0.020 (c), +0.014 (e), −0.002 (n), −0.002 (s),
−0.041 (w) dB; all three TURB0 e2e tests pass.

## Changes to the design during implementation

- **UF-05-09 stop-and-go budget (not in the P2-1 revision list).** With aperture_ref the budget now uses the beam-centre
  window. With the ψ = 0 window a 2.1° crab had no pulse in the window, the budget became inf and the metadata check
  failed (found by the CRAB0 integration test).
- **UF-08-06 chip spectrum.** The BP image carries a spatial carrier: in range 2 f_c sinθ/c per metre, in azimuth
  2 sinψ/λ for a squinted aperture. At a grid spacing of half the resolution unit the range carrier aliases to
  f_c/(2B) ≈ 8.04 cycles per sample, i.e. next to zero, which `fft_interpolate_2d` and `trig_line` assume. Any other
  spacing wraps the band and breaks the cuts. This was pre-existing: a straight-line P0 scene at 2.5x oversampling gave a
  range IRW of 0.30 x theory. TURB0A's azimuth carrier (u_ref 1.1° off x) did the same and gave false 0.33 px offsets.
  `metrics.centre_spectrum` now demodulates each chip to its power centroid; magnitudes do not change. The older
  PSF/position tests were rerun (13 / 13 passed).
- **UF-02-08.** The foot-point rate is integrated in its exact form φ̇ = V_N/(M + h), λ̇ = V_E/((N + h) cos φ) instead of
  ṡ = V_h R_α/(R_α + h). The state carries the foot-point geodesic azimuth; the course and the wind components refer to
  the velocity direction at flight height (they differ by about e²h/R ≈ 2e-6 rad).
- **UF-03-28.** The rotation R is applied to points, surface polygons and inline mesh vertices. Buildings and volumes
  (vertical prisms), canonical targets (one scalar orientation) and file meshes (only translate_m can change) are moved
  by r' − r only: their schema cannot carry a tilt. The tilt left out is horizontal distance / R (1.3 mrad at 8 km).
  The REQ-054 checks (point, 200 m square, building distances) are met.
- **UF-07-02.** metadata already had a top-level `platform` object; the P2-1 keys are added to it. ECEF/geodetic input
  or attitude columns record `frame_in` and `attitude` even without P2-1 config keys; an ENU file without them keeps the
  P1-5 metadata.
- **UF-01-13.** Field ranges are checked during normalisation, combinations and sources before derivation, the
  generated-flight limits right after generation, so the generator never runs on an out-of-range plan.
- **UF-08-45, UF-08-48, UF-08-49.** Per-pulse range gates [K, 2]; base-10 1/3-octave centres (21 bands, 0.0501 ~
  5.012 Hz); `eval_spec["p21"] = {items, reference_dir}` with an extra `psf` item.
- **Test scenes.** The P2-1 scenes use an azimuth spacing of unit / 2.5 and a range spacing of 0.99 x unit / 2: u_ref of a
  geodesic, crabbed or turbulent flight is not exactly +x, so the half-unit grid fails the rotated Nyquist rule
  (UF-01-04), and the range spacing keeps the range carrier near zero. ATT0's npz carries positions and attitude on the
  same 100 Hz samples (one t_s per file); the IF table gave 100 Hz positions and 50 Hz attitude.

## Not done

- Lint: no ruff/pyflakes on this PC; a manual pass removed unused imports and long lines.
- The 36 fixes of the P2-1 design audit (2026-12-19) were not re-checked independently.
- 3-Gate validation: done after this report, PASS (`reports/validation/uf_chain_validation_post_impl_20261219.md`). It fixed 21 of 26 review findings in code and tests (A11 only in part); dispositions are in `evidence_pack/validation/p21_review_disposition_20261219.md`. The chip fix B1 also changes the P1-1 record `evidence_pack/p1_raytracing/canonical/order3.json`, whose co-pol phase stays at 180°.
