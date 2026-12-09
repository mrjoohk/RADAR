# UF Implementation Report — P1-2 chain integration (REQ-026 ~ REQ-030), phase 2

Date: 2026-12-09
Gate G2: PASS (`rd/uf_if_coverage_review.md`, P1-2 section)
Phase 1 (the 13 stand-alone physics UFs): `reports/impl/uf_impl_report_20261209_p12_physics.md`.
Scope: UF-08-30 and the 19 revised UFs. These connect config, trajectory, scene, synthesis (CPU and GPU), products, evaluation and the runner.

## Summary

| Item | Result |
|---|---|
| New UFs | 14 / 14 implemented (UF-08-30 in this phase; the other 13 in phase 1) |
| Revised UFs | 18 / 18 implemented; UF-04-11 is a no-change note |
| Declared test references in `rd/uf.md` | 427 / 427 present (all IFs) |
| P1-2 integration and e2e tests | 15 passed on the GPU backend (`preferred_backend`) |
| REQ-028 regression (P0 5 + P1-3 6) | GPU pre-check 11/11 equal to the device record. CPU record check (`regression_check.py check --backend cpu`, 2026-12-09) 11/11 equal to the CPU record, exit 0, scene run time 5,837 s in total (REQ016 texture scene 4,920 s). Log `evidence_pack/p1_scattering/regression_check_cpu_20261209.log`. |
| Full test suite | 477 passed, 0 failed, 0 skipped (`evidence_pack/p1_scattering/p12_full_suite_20261209.txt`) |

## UF → code mapping (revisions)

| UF-ID | Code | Tests |
|---|---|---|
| UF-01-02 | `config/schema.py` (`radar.polarization` with `omit_when_absent`, target fields, `SCATTERING_FIELDS`/`MATERIAL_FIELDS`/`SOIL_FIELDS`/`WATER_FIELDS`); `config/validate.py` (`_complex2`, `_complex_matrix`, `_normalize_scattering`, `_normalize_material`; `orientation_deg` → `orientation_rad`) | `test_config_validation.py::test_p12_keys_*` |
| UF-01-03 | `validate.py::_face_incidence` (UF-01-08 on the nominal straight track); `DerivedQuantities.polarization`, `.face_incidence_rad` | `test_derived_face_incidence_range_on_nominal_track` |
| UF-01-04 | `validate.py::_p12_rule_violations` (fixed order after the P1-3 rules), `_p12_warnings`; 4 warning codes in `errors.WARNING_CODES` | `test_p12_rule_violations_each_raise_matching_rule`, `test_p12_validity_boundaries_and_warnings` |
| UF-01-05 | `validate.py::_canon` (complex → [re, im]) | `test_config_hash_unchanged_without_p12_keys` (P0 5 and P1-3 6 config hashes equal the records) |
| UF-02-05 | `trajectory.py::_recheck_face_incidence` | `test_platform_trajectory.py::test_geometry_recheck_face_incidence_validity_on_real_track` |
| UF-03-02, 03-05 | `scene.py::build_scene` (canonical/point gain and phase after the microstructure, `_apply_channel_gain`; sigma0_db faces σ = 0 in HV/VH; `pol_phase_rad` after assembly; execution-trace flags) | `test_scattering_matrix.py::test_point_targets_record_matrix_and_channel`, `::test_assemble_applies_gain_and_phase_after_microstructure`, `test_polarimetric_amplitudes.py::test_assemble_*` |
| UF-03-04 | `scattering/channel.py::ChannelPattern` (`evaluate` raises, `evaluate_complex` = UF-03-17); reserved `face:` name kept | `test_channel_pattern_*` |
| UF-03-07, 03-08 | `scene_structure.py::target_uses_p1` (scattering → slant_cell), `sample_face(sigma0_db=None)` (unit σ⁰) | `test_tilted_surface.py::test_density_rule_slant_cell_for_scattering_faces`, `::test_scattering_face_unit_sigma0_sum_equals_true_area` |
| UF-04-07 | `signal/geometry.py::aspect_sigma_phase`, `has_channel_pattern` (`aspect_sigma` unchanged) | `test_aspect_sigma_channel_pattern_returns_pair_phase`, `test_scatterer_contract.py::test_aspect_sigma_without_channel_pattern_unchanged` |
| UF-04-14 | `signal/contributions.py` (per-pair phase only when a ChannelPattern exists; `_merge_by_pulse` generalised; `worker_memory_bytes(…, polarimetric)`) | `test_raw_echo_radar_equation.py::test_contributions_carry_pair_phase_from_channel_pattern` |
| UF-04-15 | `signal/synth_impulse_fft_gpu.py::_aspect_sigma` (the ChannelPattern runs on the device with cupy through the same UF-03-13 ~ 17 code; `xp` argument) | `test_gpu_channel_pattern_matches_cpu_per_channel`, `test_gpu_hv_vh_raw_bit_identical` (both ran on the GPU) |
| UF-07-01 | `products/metadata.py::_p1_assumptions` (polarization_basis, surface_scattering, dielectric, sigma0_db_polarization) | `test_model_assumptions_include_p12_flags` |
| UF-07-02 | `collect_metadata` (`polarization`), `_jsonable` (complex), `TargetRecord.summary` (material, scattering, scattering_matrix, channel) | `test_metadata_records_polarization_and_material`, `test_metadata_config_values_complex_as_re_im` |
| UF-07-03 | `schemas/metadata.schema.json` (optional `polarization` and scene_truth fields only) | `test_schema_accepts_polarization_and_rejects_bad_channel` |
| UF-08-12 | `evaluation/evaluate.py::_scattering_prediction` (distributed), `p1_eval.py` (faces: predicted β⁰ and σ⁰); HV/VH sigma0_db faces skipped with "zero cross-pol by P1-A16" | integration tests below |
| UF-08-30 | `evaluation/pol_eval.py::evaluate_polarimetric_set` (+ `face_prediction`, `predict_cells`, `face_points`); `types.PolarimetricSet`; `scenarios.polarimetric_channel_configs` | integration and e2e tests below |
| UF-09-01 | `runner/core.py::make_rng_streams(…, channel)`, `make_pol_rng` | `test_rng_streams.py::test_pol_stream_shared_across_channels_noise_per_channel`, `::test_no_channel_keeps_p13_streams` |
| UF-09-05 | `runner/core.py::_run_once` (channel noise stream, pol stream into IF-03); `testing.run_chain` does the same | `test_polarimetric_coherence_integration.py::test_p0_and_p13_configs_match_recorded_hashes` |

## Acceptance results (GPU backend, evidence in `evidence_pack/p1_scattering/`)

| REQ | Check | Measured | Limit |
|---|---|---|---|
| REQ-026 | chain vs independent copy (soil, water, ITU) | ≤ 1e-12 relative | ≤ 1e-12 |
| REQ-026 | Klein-Swift vs Meissner-Wentz at BANDSET | ≤ 10 % (`dielectric/reference_values.json`) | ±10 % |
| REQ-027 | SPM σ⁰ vs prediction at look 30/45/60° | +0.10 / −0.04 / −0.04 dB; HH/VV ≤ 0.001 dB | ±0.5 dB, ±0.3 dB |
| REQ-027 | Oh σ⁰ (HH, HV, VV) vs prediction | ≤ 0.04 dB; ratios ≤ 0.06 dB; ≥ 15 694 cells | ±0.5 dB, ±0.3 dB, ≥ 10⁴ |
| REQ-028 | SPM \|γ_hhvv\|, phase vs arg(R_s R_p*) | 0.999997; 0.0001° | ≥ 0.98; ±5° |
| REQ-028 | Oh \|γ_hhhv\|; rho 0.5 \|γ_hhvv\| | 0.007; 0.508 | ≤ 0.05; 0.50 ± 0.05 |
| REQ-028 | HV = VH without noise; empty-area \|γ\| with noise | raw and SLC sha256 equal; 0.014 (11 648 cells) | bit-identical; ≤ 0.05 |
| REQ-029 | trihedral HH/VV, phase, RCS | 0.00004 dB, −0.0005°, −0.005 dB | ±0.1 dB, ±5°, ±0.5 dB |
| REQ-029 | dihedral ψ = 0 phase, HV; ψ = 22.5 HV/HH | 180.0000°, −124.7 dB; −0.000001 dB | 180 ± 5°, ≤ −40 dB; ±0.2 dB |
| REQ-029 | user matrix ratios, phases | exact to 1e-9 dB, 1e-8° | ±0.1 dB, ±5° |
| REQ-029 | Pauli trihedral even/odd, dihedral odd/even, surface odd > even | −118 dB, −116 dB, 0.0107 > 0.0018 | ≤ −30 dB |
| REQ-030 | θ̂_or vs Lee (ω 0/10/20°) | 0.009°, 14.008°, 27.231° | ±2° |
| REQ-030 | ω = 20° HV/VV vs rotated prediction; VV β⁰ | 0.019 dB; ≤ 0.06 dB | ±0.5 dB |
| REQ-030 | flat face σ⁰_hv / σ⁰_vv | −51.5 dB (sidelobes of the sloped faces) | ≤ −40 dB |

## Findings and decisions during implementation

1. **One formula for CPU and GPU (UF-04-15).**
   - `fresnel`, `surface`, `basis` and `channel` take an `xp` array module. The GPU synthesizer evaluates the ChannelPattern with cupy through the same functions, so the device formula is the chain formula itself, not a copy.
   - The `BackendError` fallback that the design kept for a device without the formula is not needed.
2. **2D-format scattering faces keep a 2D outline in TargetRecord.**
   - `sample_face` records a 3D polygon. With that, UF-08-12 `distributed` skipped such faces as "3D face".
   - The record now keeps the configured 2D outline; z is in `nominal_pos_m`. P1-3 records are unchanged.
3. **Bug in a test helper (caught before any run).** `tests/p12_support.py::slope_face` first used +x as the uphill azimuth direction. In GEOM0, â = k̂ × ẑ is −x, so the helper was fixed to follow the IF-03 sign convention.
4. **The orientation metric in UF-08-30 stays a region metric.** When a region has fewer than 1000 cells, its channel-missing reasons are not reached, because the cell-count skip comes first. The skipped-reasons test uses a region with enough cells.
5. **Polarimetric worker memory, measured (UF-04-14).**
   - One 8-pulse task with N = 113 487 scatterers peaked at 721 B per scatterer without a ChannelPattern and 822 B with one.
   - The extra is about 101 B per scatterer. Chunking keeps the ChannelPattern temporaries bounded.
   - The design estimate of 2048 B was replaced with 128 B (measured + 20 %). Evidence: `evidence_pack/p1_scattering/worker_memory/polarimetric_worker_memory_20261209.json`.

## Test runs

- Full suite before the worker-memory constant change: 477 passed, 0 failed, 0 skipped (23 min, GPU host). The contribution, synthesizer and amplitude unit tests were rerun after the change and pass.
- New P1-2 integration and e2e tests: 15 passed. GPU runs took 1.3 s to 20 s per test.
- Full suite (`pytest tests`, all markers): recorded in `evidence_pack/p1_scattering/p12_full_suite_20261209.txt`.

## Remaining before closing P1-2

- Hallikainen and Lee originals (P1-A13 / P1-A17 stay Unvalidated).
- REQ-024 re-measurement is not affected: the reference scene has no polarization keys, and the pair-phase array is built only with a ChannelPattern.
