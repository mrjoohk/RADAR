# UF Implementation Report — P1-3 (REQ-014 ~ REQ-019)

Date: 2026-12-05
Gate G2: PASS (`rd/uf_if_coverage_review.md`, P1-3 section)
Scope: 20 new UFs and 12 revised UFs of `rd/uf.md`; tests were written before the code (each unit file was run red first).

## Summary

| Item | Result |
|---|---|
| New UFs implemented | 20 / 20 (no stubs) |
| Revised UFs implemented | 12 / 12 |
| P0 regression (5 reference configs) | raw / slc / β⁰ / σ⁰ sha256 equal to the pre-change record; config_hash equal too |
| Declared test references (strict) | 380 OK / 0 planned / 0 missing / 0 ghost |
| Full test suite | 333 passed, 0 failed, 0 skipped (after Q-23, 2026-12-06) |
| Decisions | D-A and D-B decided by the user (Q-22, both recommended options); pooled ν̂ for REQ-016 (Q-23). F-1 closed: no ν̂ bias (90-seed study) |

## UF → code mapping

| UF-ID | Code | Status | Tests |
|---|---|:---:|---|
| UF-01-02 (rev.) | `config/schema.py` (`omit_when_absent`, new keys, sub-field tables), `config/validate.py::normalize_config` | IMPLEMENTED | `test_config_validation.py::test_p1_keys_*` |
| UF-01-03 (rev.) | `config/validate.py::compute_derived_quantities`, `scene_regions`, `range_extent_per_pulse` (3D faces, interior foot point) | IMPLEMENTED | `test_derived_includes_slant_cell_and_subapertures`, `test_receive_window_covers_3d_polygon_vertices` |
| UF-01-04 (rev.) | `config/validate.py::_p1_rule_violations` (fixed order after the P0 rules) | IMPLEMENTED | `test_p1_rule_violations_each_raise_matching_rule`, `test_subaperture_outside_beam_rejected`, `test_point_microcluster_1m_accepted_surface_limit_enforced` |
| UF-01-05 (rev.) | unchanged hash code; absent P1 keys never enter the normalized mapping | IMPLEMENTED | `test_config_hash_unchanged_without_p1_keys` (against `evidence_pack/p1_speckle/p0_config_hashes_20261205.json`, recorded before any code change) |
| UF-03-05 (rev.) | `scene.py::build_scene`, `assemble_scatterers` (records kept with `dataclasses.replace`), `_sample_polygon_points` (shared RNG order) | IMPLEMENTED | `test_scatterer_contract.py::test_assemble_*`, `test_scene_seed_sharing.py` |
| UF-03-06 | `scene_structure.py::face_frame` | IMPLEMENTED | `test_tilted_surface.py::test_face_frame_*` |
| UF-03-07 | `scene_structure.py::select_density_rule` | IMPLEMENTED | `test_density_rule_selection_matrix`, `test_slant_cell_independent_of_trajectory` |
| UF-03-08 | `scene_structure.py::sample_face` | IMPLEMENTED | `test_face_*` |
| UF-03-09 | `scene_structure.py::apply_texture` | IMPLEMENTED | `test_texture_field.py` |
| UF-03-10 | `scene_structure.py::make_microclusters` | IMPLEMENTED | `test_microcluster.py` |
| UF-03-11 | `scene_structure.py::apply_epoch_displacement` | IMPLEMENTED | `test_epoch_displacement.py` |
| UF-05-08 (rev.) | `imaging/form_slc.py::form_slc` (one squint evaluation, full + sub-aperture weights per tile) | IMPLEMENTED | `test_backprojection.py::test_form_slc_full_aperture_bytes_unchanged_with_subapertures` |
| UF-05-10 | `imaging/bp.py::subaperture_weights` (+ `squint_angles`) | IMPLEMENTED | `test_subaperture_weights.py` |
| UF-05-11 | `imaging/bp.py::backproject_block(sub_w, sub_acc)`; `imaging/bp_gpu.py` (window centre argument, one launch per sub-aperture) | IMPLEMENTED | `test_subaperture_accumulator_shape_and_dtype`, `test_subaperture_cpu_gpu_equivalent` (GPU ran) |
| UF-07-01 (rev.) | `products/metadata.py::_p1_assumptions` | IMPLEMENTED | `test_model_assumptions_include_p1_flags` |
| UF-07-02 (rev.) | `products/metadata.py::collect_metadata` (`scene_seed`, `epoch`, `subapertures`), `schemas/metadata.schema.json` (optional properties) | IMPLEMENTED | `test_metadata_records_p1_scene_fields` |
| UF-07-04 (rev.) | `products/metadata.py` (`slc_subaperture` in `ARRAY_NAMES`, `write_products`) | IMPLEMENTED | `test_write_arrays_accepts_slc_subaperture[npy, hdf5]` |
| UF-08-12 (rev.) | `evaluation/evaluate.py` + `evaluation/p1_eval.py::p1_metrics` | IMPLEMENTED | integration tests below |
| UF-08-13 | `evaluation/speckle.py::coherence` | IMPLEMENTED | `test_speckle_metrics.py` |
| UF-08-14 | `evaluation/speckle.py::multilook_enl` | IMPLEMENTED | 〃 |
| UF-08-15 | `evaluation/speckle.py::intensity_autocovariance` | IMPLEMENTED | 〃 |
| UF-08-16 | `evaluation/coherence_pred.py::predict_subaperture_coherence` | IMPLEMENTED | `test_coherence_predictions.py` |
| UF-08-17 | `evaluation/coherence_pred.py::predict_intensity_autocovariance` | IMPLEMENTED | 〃 |
| UF-08-18 | `evaluation/coherence_pred.py::predict_pair_coherence` | IMPLEMENTED | 〃 |
| UF-08-19 | `evaluation/coherence_pred.py::predict_microcluster_coherence` | IMPLEMENTED | 〃 (Monte Carlo check) |
| UF-08-20 | `evaluation/face_projection.py::project_face` (+ `ground_pixel_indices`) | IMPLEMENTED | `test_face_projection.py` |
| UF-08-21 | `evaluation/speckle.py::k_distribution_fit` (`k_cdf` with `kve`) | IMPLEMENTED | `test_speckle_metrics.py` |
| UF-08-22 | `evaluation/speckle.py::phase_height_slope` | IMPLEMENTED | 〃 |
| UF-08-23 | `evaluation/speckle.py::target_values` | IMPLEMENTED | 〃 |
| UF-08-24 | `evaluation/pair.py::evaluate_pair` | IMPLEMENTED | REQ-017/018/019 integration and e2e tests |
| UF-09-01 (rev.) | `runner/core.py::make_rng_streams(seed, scene_seed)`, `make_epoch_rng(epoch_seed)` | IMPLEMENTED | `test_rng_streams.py` |
| UF-09-05 (rev.) | `runner/core.py::_run_once` (scene/epoch streams, `slc_subaperture` stub release) | IMPLEMENTED | integration tests |
| P1-D6 helper | `scenarios.py::insar_pair_configs` | IMPLEMENTED | pass-pair tests |

The new evaluation modules (`speckle`, `coherence_pred`, `face_projection`) are in the IF-08 independence check
(`tests/unit/test_reference_independence.py`): they import nothing from IF-04/05/06 or `radarsim.windows`.

## Design-text changes made during implementation

Recorded in `rd/uf.md` and `rd/if_list.md` with "구현 반영 2026-12-05":

1. **UF-03-06 planarity.** It is now the largest distance of a vertex from the Newell plane of the other
   vertices. The mean-plane distance shows a single vertex's offset at about 1/4. A vertex 4 mm off would then
   pass, which contradicts REQ-014's "one vertex more than 1 mm off the plane".
2. **UF-08-22 slope estimator.** The slope is Σw·Δφ / Σw·(h̄_b+1 − h̄_b), using bin mean heights. Heights are
   quantised by image rows, so dividing by the bin width biased the slope by +4.3 % on the +10° face
   (exact geometric slope −8.845 rad/m, old estimate −9.22, new −8.87).
3. **UF-08-24 flattening.** A region whose height spread covers ≥ 3 bins has its interferogram flattened with
   the fitted slope before |γ|. Without it the topographic fringes cancel the sum (+10° face: 0.017 → 0.627,
   prediction 0.646). Mean powers of both passes are also recorded (REQ-018 intensity check).
4. **UF-09-01 API.** The function is split into two so the P0 return arity stays unchanged.
5. **UF-08-12 chips.** Point-target chips are extracted only when psf/position/point_rcs is requested.
   Before, a `target_aspect`-only evaluation failed on edge targets.

## Acceptance results (integration / e2e, GPU backend)

| REQ | Test | Measured | Criterion | Result |
|---|---|---|---|---|
| REQ-014 | tilted faces β⁰, density 40 (measured − predicted) | flat −0.065 / +20° −0.072 / −20° −0.066 dB | ±0.5 dB | PASS |
| REQ-014 | tilted faces K-S (exponential, ≥ 10⁴ cells), density 40 | flat p = 0.352, +20° 0.344, −20° 0.581 (11 970 – 12 084 cells) | p ≥ 0.05 | PASS (Q-22) |
| REQ-014 | back-facing face last in list | raw/slc sha256 equal | bit-identical | PASS |
| REQ-014 | P0 configs | 5/5 equal to recorded hashes | equal | PASS |
| REQ-014 | 1 polygon vs 64 triangles (400 m, 192 546 cells) | ENL 0.953 vs 0.960; β⁰ −8.495 vs −8.505 dB | ΔENL ≤ 0.1, Δβ⁰ ≤ 0.2 dB | PASS |
| REQ-015 | sub-aperture overlap 0/0.25/0.5/0.75 | 0.012/0.292/0.544/0.771 vs 0.000/0.292/0.542/0.769 | ±0.05 | PASS |
| REQ-015 | 4-look ENL | 3.74 (10 300 cells) | 4.0 ± 0.4 | PASS |
| REQ-015 | autocovariance 0 ~ 3 units | max \|Δ\| 0.015 | ≤ 0.05 | PASS |
| REQ-016 | K-distribution ν = 1 / 4, density 40; K-S and β⁰ on seed 3, ν̂ pooled over seeds 3–6 (Hamming, 4 × 4896 patches, Q-23) | K-S p 0.389 / 0.616; pooled ν̂ 0.992 / 3.350; β⁰ −8.60 / −8.51 vs −8.49 dB | p ≥ 0.05, ±25 %, ±0.5 dB | PASS (ν = 4 margin 0.35; F-1 closed: no bias, 2026-12-07) |
| REQ-017 | B⊥ = 0/110/220 m | 1.000/0.742/0.473 vs 1.00/0.75/0.50 | ±0.05 | PASS |
| REQ-017 | SNR = 1 | 0.509 | 0.50 ± 0.05 | PASS |
| REQ-017 | +10° face phase slope / flat phase | −8.87 vs k_z 8.85 (0.2 %); 0.016 rad | ±5 %; ≤ 0.05 rad | PASS |
| REQ-018 | σ = 1.65 / 2.91 mm | 0.799 / 0.499 vs 0.80 / 0.50 | ±0.05 | PASS |
| REQ-018 | displaced A / static B | 0.500 / 1.000 | 0.50 ± 0.05 / ≥ 0.99 | PASS |
| REQ-019 | micro-cluster aspect, D = 1 m, processed aperture 0.5 beam | 0.744 vs prediction 0.733 (1024 targets) | ±0.05 of prediction "≈ 0.7" | PASS (Q-22) |
| REQ-019 | D = 0 | 0.9995 | ≥ 0.99 | PASS |
| REQ-019 | volume D_n = 0.3 m, B⊥ = 110 m | 0.529 vs 0.546 | ±0.05 | PASS |
| REQ-019 | flat micro-cluster vs none | \|γ\| 0.539 vs 0.533; β⁰ −8.495 vs −8.548 dB | Δ\|γ\| ≤ 0.03, Δβ⁰ ≤ 0.2 dB | PASS |

Evidence JSON: `evidence## Decisions D-A and D-B (Q-22, 2026-12-05)

The user chose both recommended options (`rd/clarification_log.md` Q-22).

- **D-A:** the statistical acceptance of REQ-014 and REQ-016 runs at density 40. A finite random-phasor sum has
  ENL ≈ 1/(1 + 1/N_eff), with N_eff ≈ 3.2·density in X × GEOM0. Density 10 gives ENL ≈ 0.97, which a K-S test on
  10⁴ cells resolves (2 of 4 seeds failed); density 40 gives about 0.99 (4 of 4 passed). The minimum density stays 10.
- **D-B:** the point-target micro-cluster limit is now max(ρ_r, ρ_az) (P1-D2 revised). Surfaces keep
  0.5·min(ρ_r, ρ_az). REQ-019 now runs at processed aperture 0.5 beam (ρ_az ≈ 1.13 m), where D = 1 m is allowed
  and the prediction is 0.733.

Changed: `rd/requirements.md` (REQ-014, REQ-016, REQ-019), `rd/if_list.md`, `rd/uf.md` (UF-01-04),
`rd/assumptions_and_constraints_p1.md`, `rd/clarification_log.md`, `config/validate.py` (limit and detail text),
`test_config_validation.py`, and the three integration tests. The REQ-016 test runs one scene per ν, because one face at
density 40 holds about 9.2·10⁶ of the 10⁷ scene limit.

## Open finding F-1 — ν̂ at ν = 4 misses the band on the test seed (REQ-016)

At density 40, the test seed gives ν̂ = 2.99 against the ±25 % band [3.0, 5.0]. K-S passes (p 0.62).

Investigation (2026-12-06, `evidence_pack/p1_speckle/texture/README.md`, `f1_root_cause_20261206.json`):

- The chain SLC equals a direct sum over the scene's own scatterers (|γ| 0.998). Raw synthesis and imaging are not
  the cause.
- The scatterer set is random: no duplicate positions, Poisson cell counts, no phase clustering, and the raw
  PCG64 draws are independent.
- On the test seed's scatterers, 40 fresh phase sets give ν̂ = 4.25 ± 0.52. The test seed's 2.96 is a tail draw.
- On ten new seeds, the original phases average 3.76 and fresh phases 3.97 (paired −0.21 ± 0.11, not significant).
  All ten pass.

Correction: the earlier statement that this is a systematic −14 % bias (pooled seeds 3–7, p = 0.005) was not
confirmed. Seeds 3–7 happened to run low. No chain defect was found. The cause of the failure is the sampling
spread of the moment estimator at about 4900 patches (sd ≈ 0.5 at ν = 4). The ±25 % band is about two standard
deviations, so roughly 5–10 % of seeds fail even with a correct chain. This reading was revised on 2026-12-06: see "Decision Q-23 and F-1 status" below.

## Decision Q-23 and F-1 status (2026-12-06)

The user chose to judge ν̂ on more patches (`rd/clarification_log.md` Q-23). The REQ-016 test runs four scenes
per ν (seeds 3–6) and pools ⟨I⟩, ⟨I²⟩ by patch count. K-S and β⁰ stay on the seed-3 scene. For pooling,
`k_distribution_fit` (UF-08-21) now also returns m1 = ⟨I⟩ and m2 = ⟨I²⟩, and metrics.json `texture` gains the
optional keys `mean_intensity` and `mean_intensity_sq` (additive change, `rd/if_list.md`). New unit test:
`test_speckle_metrics.py::test_k_fit_moments_pool_to_the_whole_sample_nu_hat`. Changed documents:
`rd/requirements.md` (REQ-016 AC), `rd/uf.md` (UF-08-21), `rd/if_list.md`, `rd/assumptions_and_constraints_p1.md`,
`rd/clarification_log.md`.

Result: pooled ν̂ = 0.992 (ν = 1) and 3.350 (ν = 4). The test passes, and takes 680 s instead of about 170 s.

F-1 was then left open as a possible bias (superseded below, 2026-12-07). All four seeds at ν = 4 are low (2.99, 3.42, 3.47, 3.58).
Over the 15 seeds run so far, the original-phase ν̂ averages 3.66 (−8.5 %, about 2.6 standard errors), while fresh
phases on the same scatterers average 4.0–4.25. The earlier statement "−5 %, not significant" judged seeds 8–17
alone; taken together, a downward bias of roughly 5–10 % at ν = 4 is likely. Its cause has not been found. The
chain still equals the scatterer sum, and ideal imaging of independent scatterers is unbiased.

## F-1 closed — no ν̂ bias (2026-12-07)

A bias study on 90 seeds fixed before running (18–47 and 101–160) compared the scene's own phases with fresh i.i.d.
phases on the same scatterers. It used the direct sum, which equals the chain SLC. The paired difference was
+0.08 ± 0.09 (30 seeds) and +0.02 ± 0.08 (60 seeds), and the ranks were uniform. Over the 90 seeds, the single-scene
ν̂ has mean 4.07 and sd 0.56, and 7.8 % fall outside [3.0, 5.0]. The four-scene pooled estimate has sd ≈ 0.28.

So there is no bias. The low values of seeds 3–17 (mean 3.65) were chance, and the earlier "5–10 % bias likely"
reading is withdrawn. The test keeps seeds 3–6; choosing new seeds by their result would bias the test.
Evidence: `evidence_pack/p1_speckle/texture/f1_bias_study_20261207.json`, README "Bias study".

## Test run

After Q-23, `python -m pytest` (whole suite, GPU present): **333 passed, 0 failed, 0 skipped** in 1239 s
(`evidence_pack/validation/pytest_full_q23_20261206.log`, `junit_full_q23_20261206.xml`). The REQ-016 test alone
takes 680 s. Validators pass (25 REQs, 9 IFs / 92 UFs, 92 UF blocks); strict test-path check 381 OK
(`test_paths_strict_q23_20261206.txt`).

After Q-22, `python -m pytest` (whole suite, GPU present): **331 passed, 1 failed, 0 skipped** in 744 s
(`evidence_pack/validation/pytest_full_q22_20261205.log`, `junit_full_q22_20261205.xml`). The only failure is
`test_k_distribution_speckle_integration.py::test_textured_surface_intensity_is_k_distributed` (F-1: ν̂ 2.99).

Before Q-22: 330 passed, 2 failed (D-A, D-B), 0 skipped in 622 s (`pytest_full_p13_20261205.log`).

Other checks:

- Design validators pass: requirements 25 REQs, IF 9 IFs / 92 UFs, UF 92 blocks.
- Strict test-path check: 380 OK (`evidence_pack/validation/test_paths_strict_p13_20261205.txt`).

## Not done / not verified

- Nothing is committed.
- CPU-only timing of the heavy P1-3 scenes was not measured. They run on the GPU when CuPy has a device;
  on the CPU they would take tens of minutes (REQ-024 reference rate ≈ 0.6 µs per pulse-scatterer pair).
- The acceptance tolerances P1-A7 remain "Unvalidated" in `rd/assumptions_and_constraints_p1.md`. Q-22 decided
  the density and size limit only; the tolerance values themselves are not confirmed.
- F-1 is closed (no bias, 90-seed direct-sum study). The study used the direct sum, not the full chain; the two agree
  at |γ| 0.998 on seed 3 and within 0.1 in ν̂ on seeds 4–7.
