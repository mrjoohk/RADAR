# P2-1 implementation review: dispositions (3-Gate, 2026-12-19)

Two independent read-only reviewers checked the P2-1 implementation against `rd/uf.md`. Neither was given this session's conclusions.
- Reviewer A covered config, trajectory, attitude and curvature: UF-01-02/03/04/13, UF-02-03 to 12, UF-03-05 and UF-03-28.
- Reviewer B covered signal, imaging, calibration, products, runner and evaluation: UF-04, 05, 06, 07, 08-06/12/44 to 49, 09 and 12-04.

Their reports and probe scripts are in `p21_review_20261219/`. Every finding with a probe was rerun in this session before it was accepted.

For each fix, a new test was written first and run against the unfixed code:
- Reviewer A's set: 11 tests failed before their fixes. The two weak-test additions (A10, A11) passed, as expected, because they add checks rather than change behaviour.
- Reviewer B's set: 5 tests failed before their fixes. B6 is a stricter reference test and passed.

All of these pass on the fixed code.

## Dispositions

| ID | Sev | Disposition | What was done | Test (failed before the fix, passes now) |
|---|---|---|---|---|
| A1 | FAIL | FIXED | `check_p21_rules`: `platform.mode` = `flight_plan` without `platform.flight_plan` now raises ConfigError(platform.flight_plan, missing_required). It used to raise a bare KeyError | test_p21_config_rules::test_flight_plan_mode_without_plan_is_missing_required |
| A2 | FAIL | FIXED | `validate_config` wraps TrajectoryErrors from the beam-centre stage (UF-02-11/12). They become ConfigError(platform.flight_plan, out_of_range), with the message, t_s and run.seed in the detail | test_p21_config_rules::test_beam_centre_trajectory_errors_become_config_errors_with_seed |
| A3 | FAIL | FIXED | The reference point of a file mesh is the mean of its loaded ENU vertices. IF-01 computes it (`file_mesh_refs`) and passes it on as `DerivedQuantities.curvature_mesh_refs` to IF-03 and to the metadata. The 50 km rule uses the same point. Before, normalisation always wrote `translate_m` = [0, 0, 0], so a file mesh 8 km out was not lowered and one 60 km out was accepted | test_earth_curvature::test_file_mesh_reference_is_its_loaded_vertex_mean |
| A4 | FAIL | FIXED | A 2-D surface keeps its 2-D form when R = I, so a target at the frame origin is unchanged (UF-03-28 edge case). With R ≠ I it still becomes the rotated 3-D polygon. The rotation is required by the spec, and the change of sampling path is recorded in uf.md | test_earth_curvature::test_flat_surface_at_origin_keeps_its_form |
| A5 | FAIL (low) | FIXED | `_load_npz` reads only t_s, pos_m, vel_mps and the P2-1 fields. A P1-5 npz with an extra object field loads again | test_geodetic_trajectory::test_legacy_npz_with_an_extra_object_field_still_loads |
| A6 | WARN | FIXED | With earth_curvature, the receive-window regions add the grid at the lowest and highest moved height of a 9 × 9 lattice (`curvature_grid_view`, `grid.z_span_m`). IF-01 and the IF-02 recheck share this. The grid-centre plane stays last (incidence); the multi-bounce margin excludes the grid regions | test_earth_curvature::test_receive_window_regions_bracket_the_curved_grid |
| A7 | WARN | FIXED | (a) ConfigErrors from the flight-path geometry (side, window, pulse count, flight too short) now carry run.seed, and "too short" also gives the shortfall in generation samples. (b) The uf.md edge case named scene_outside_window, which IF-01 cannot produce (its window is built from the generated pulses), so it was rewritten to the rule that can fail, echo_exceeds_pri | test_p21_config_rules::test_flight_geometry_errors_carry_run_seed_and_shortfall |
| A8 | WARN | FIXED | For flight_plan, the side check now runs on every generated pulse (`check_side_per_pulse`), not only at the aperture centre | test_p21_config_rules::test_side_check_on_every_pulse |
| A9 | WARN | FIXED | "polar latitude" now carries the start time of the integration step that reached the limit | test_flight_plan::test_polar_latitude_error_carries_the_sample_time |
| A10 | WARN (test) | FIXED | New test: every P2-1 field is checked at its boundary (passes) and just outside it, with the exact key; duration 0 and −1 are included | test_p21_config_rules::test_flight_plan_field_boundaries_pass_and_exact_keys (new check; passes on the current code) |
| A11 | WARN (test) | PARTLY FIXED | New test: r_min and r_max are the range extent from the generated pulse positions ± 16 cells (1e-9 relative), and differ from the nominal line. Not added: a PRF that passes on the line but fails on the turn. The PRF rule on the generated flight is covered by test_prf_rules_use_generated_flight | test_config_validation::test_receive_window_uses_generated_pulse_positions (new check; passes on the current code) |
| A12 | WARN (test) | FIXED | The inline-mesh transform branch was removed: normalisation drops transform for inline meshes, so the branch could not be reached. The existing test now covers an inline mesh only; the file-mesh path is tested under A3 | test_earth_curvature::test_canonical_orientation_and_mesh_reference_point (edited), A3 test |
| A13 | INFO | ACCEPTED-AS-DESIGN | IF-01 fixes u_ref on the unpadded interval; IF-02 uses all pulses. Measured difference: TURB0 3.0e-5 rad, CRAB0 2.2e-12, a turn during the aperture 1.7e-6, the combined smoke scene 4.0e-5 rad. The largest is 0.29 % of Ψ, inside the 0.01 Ψ pulse margin. Recorded in uf.md UF-01-03 | measurement above (this session) |
| A14 | INFO | FIXED | `aperture_reference` raises TrajectoryError for a sample with zero horizontal speed instead of returning NaN | test_attitude_pointing::test_aperture_reference_refuses_zero_horizontal_speed |
| A15 | INFO | FIXED | The time of a non-finite turbulent state now also accounts for the attitude | test_turbulence::test_non_finite_attitude_reports_its_sample_time |
| B1 | FAIL | FIXED | The chip demodulation added for UF-08-06 returned a chip demodulated by its own carrier, which broke P1-2 channel phases (HH−VV 112° instead of 180°). It now happens only inside `metrics.interpolate_chip`: demodulate, interpolate, then put the carrier back on the fine grid. The fallback slice in `pol_eval._peak_values` uses the same function. Probe: 180.000°, \|VV/HH\| 1.000 | test_quality_metrics::test_point_chip_keeps_the_sample_phase, test_polarimetric_peak_values_keep_the_channel_phase |
| B2 | FAIL (corner) | FIXED | pulse_profile skips a target that has no selected pulse; there is no more `np.max` on an empty array | test_platform_references::test_p21_pulse_profile_skips_targets_without_pulses_or_gain |
| B3 | WARN | FIXED | G < 1e-12 on every pulse now gives "target outside beam" instead of inf. A zero measured or predicted peak skips the intensity ratio | same test (strict JSON) |
| B4 | WARN | FIXED | Chip `Skipped` and EvaluationError in peaks, psf, sub-apertures and curvature are now recorded per target in `skipped`, and the evaluation continues | test_platform_references::test_p21_chip_skips_are_recorded_not_raised |
| B5 | WARN | FIXED | The curvature true position is solved from the config target with UF-08-47 `height_above`, independent of the chain's metadata record. The distance to the record point is written as `record_error_m` | test_platform_references::test_p21_curvature_true_position_is_independent_of_the_record |
| B6 | WARN (test) | FIXED | New Vincenty test against the chord arc on the normal-section radius, s = c(1 + c²/24R²). The model error is about 1e-11, so the test holds 1e-9 relative. The old 1e-6 test still passed when the series' B/4 term was dropped | test_platform_references::test_vincenty_against_normal_section_arc_1e_9 (new check; passes on the current code) |
| B7 | INFO | FIXED | Sub-apertures now give one row per (target, l), with the ratio on rows l ≥ 1. The azimuth resolution unit is derived as Ψ/width_l instead of a fixed 2× | chain: test_attitude_pointing_integration::test_crab_subapertures_peaks_and_ratio |
| B8 | INFO | ACCEPTED-AS-DESIGN (documented) | The chip demodulation applies to every run, P0 included. uf.md UF-08-06 now says so. Measured effect against HEAD (full run, 2026-12-20): in reports/psf_bandset/summary.json the IRW changed by ≤ 0.0083 % and PSLR/ISLR by ≤ 0.052 dB (largest: L-band Hamming range PSLR −40.171 → −40.119 dB, theory −40.086 dB). The fast-mode differences in reports/fast_mode/*.json changed by ≤ 0.0032 dB. All older PSF/position tests pass in the full run. (An earlier draft said ≤ 0.01 %, which holds for the IRW only.) The B1 peak readout also changes the P1-1 canonical record evidence_pack/p1_raytracing/canonical/order3.json: dihedral HH 28.278 → 28.318, co-pol phase still 180.0° ± 0.003°, cross-pol −85.9 → −94.2 dB. A rerun reproduces that file byte for byte | full run a/b |
| B9 | INFO | DOC FIXED | The spec said the p21 block is omitted when there is no P2-1 record. The code writes skipped {p21, "no P2-1 platform record"}; uf.md now describes that | — |
| B10 | INFO | FIXED | The skip entry is named after the requested item (peaks or psf) | covered by the B4 test |
| B11 | INFO | DEFERRED (documented) | With P2-1 axes or aperture_ref, K_g runs on the CPU even on the GPU backend: same values, slower, not recorded. uf.md UF-06-02 notes this as a follow-up (calib_gpu has no per-pulse axes or per-pixel ψ_c) | — |

## Not covered by the reviews

- Neither reviewer ran the E2E or long integration tests. They run in the full test run (part a and part b).
- Reviewer B did not compare the UF-07-01 assumption sentences with rd/assumptions_and_constraints_p2.md word by word.
- The chain's raw-echo amplitude and sign convention were not derived independently. They are covered indirectly by the ATT0 pulse-profile (±0.2 dB) and CRAB0 Doppler acceptance tests.

## Added after the full run (2026-12-20)

- The full run's coverage put `curvature.py` (UF-03-28, UF-local) at 89 %. Four tests were added for the branches no test reached: volume targets (2-D and 3-D footprints), the vertex mean of a 3-D polygon, a file mesh without a loaded reference point, an empty normal input, and a Newton solve that does not converge. These test branches that were already implemented and change no code, so they passed on their first run. `curvature.py` is now at 100 %. They ran as part c (`pytest_3gate_20261219c.log`, `junit_3gate_20261219c.xml`) together with the whole of `test_earth_curvature.py` and `test_backprojection.py`.
- `test_backprojection::test_tile_uses_per_pixel_beam_centre` computed 20·log10(a/b) and gave a divide-by-zero warning when b was 0. It now checks a > 10^(10/20)·b, which is the same 10 dB condition without the division.
