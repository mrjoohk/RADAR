# UF Implementation Report — P1-2 physics units (REQ-026 ~ REQ-030), phase 1

Date: 2026-12-09
Gate G2: PASS (`rd/uf_if_coverage_review.md`, P1-2 section, 2026-12-07; audit applied 2026-12-08; Q-28 applied 2026-12-08)
Scope: the 13 stand-alone P1-2 UFs: the physics of IF-03, the incidence range of IF-01 and the independent references of IF-08.
- The tests were written first. All six unit files failed at import (`ModuleNotFoundError`) before any code existed.
- Phase 2 is not started. It covers UF-08-30 and the 19 revised UFs (config, scene assembly, synthesis on CPU and GPU, metadata, evaluation, runner).

## Summary

| Item | Result |
|---|---|
| New UFs implemented | 13 / 14. UF-08-30 (IF-acceptance) is phase 2. |
| Revised UFs | 0 / 19 (phase 2) |
| Declared unit tests of these UFs (`rd/uf.md`) | 55 / 55 present |
| New unit tests | 93 passed. This includes 2 tests added for the chain's sign of β; see below. |
| Full unit suite | 374 passed, 0 failed, 0 skipped |
| Coverage of the new modules | 95–100 % (target ≥ 90 %) |
| Mutation checks | 4 deliberate faults, all caught by the tests: a 6 GHz Hallikainen coefficient sign, a 1e-9 change to Klein-Swift, the sign of β in UF-03-15, and the sign of β inside UF-03-17. |
| P0 / P1-3 regression | Not affected. No existing code path changed; `types.py` only gained two new dataclasses. The REQ-028 hash check is still due in phase 2. |

## UF → code mapping

| UF-ID | Code | Status | Tests |
|---|---|:---:|---|
| UF-01-08 | `config/incidence.py::face_incidence_range` | IMPLEMENTED | `test_surface_scattering_models.py::test_face_incidence_range_*` (3) |
| UF-03-12 | `scattering/dielectric.py::material_record` | IMPLEMENTED | `test_dielectric.py` (9 declared, plus 2 more: the DESCANSO loam example and negative loss rejected) |
| UF-03-13 | `scattering/fresnel.py::fresnel_coefficients` | IMPLEMENTED | `test_fresnel.py` (4 declared, plus the range/empty edge case) |
| UF-03-14 | `scattering/surface.py::surface_backscatter` (+ `bragg_coefficients`) | IMPLEMENTED | `test_surface_scattering_models.py` (8 declared, plus 3 edge cases) |
| UF-03-15 | `scattering/basis.py::polarization_frame` | IMPLEMENTED | `test_polarization_basis.py` (4) |
| UF-03-16 | `scattering/channel.py::pol_phases` | IMPLEMENTED | `test_polarimetric_amplitudes.py` (3) |
| UF-03-17 | `scattering/channel.py::channel_response` | IMPLEMENTED | `test_polarimetric_amplitudes.py` (5 declared, plus 3 more), `test_polarization_basis.py::test_rotation_preserves_span_per_point` |
| UF-03-18 | `scattering/smatrix.py::canonical_scattering` | IMPLEMENTED | `test_scattering_matrix.py` (4 declared, plus the invalid-input case) |
| UF-08-25 | `evaluation/dielectric_ref.py::reference_dielectric` | IMPLEMENTED | `test_dielectric.py::test_reference_*` (3 declared, plus the model/material mismatch case) |
| UF-08-26 | `evaluation/surface_ref.py::reference_surface_backscatter` | IMPLEMENTED | `test_surface_scattering_models.py::test_reference_*` (3) |
| UF-08-27 | `evaluation/surface_ref.py::reference_orientation` (+ `reference_basis_rotation`) | IMPLEMENTED | `test_polarization_basis.py::test_reference_*` (3) |
| UF-08-28 | `evaluation/polarimetry.py::orientation_estimator` | IMPLEMENTED | `test_polarization_basis.py::test_estimator_*` (3) |
| UF-08-29 | `evaluation/polarimetry.py::pauli_components` | IMPLEMENTED | `test_scattering_matrix.py::test_pauli_*` (2) |
| UF-08-30 | — | NOT STARTED (phase 2) | integration and e2e tests in `rd/uf.md` |

New shared types: `types.py::MaterialRecord` and `types.py::ScatteringSpec`. Both are additive, as listed in `rd/if_list.md`.

## Independence (P12-D8)

- **Separate copies of coefficients and formulas.** `evaluation/dielectric_ref.py`, `surface_ref.py` and `polarimetry.py` keep their own transcription of every coefficient and formula, in a different structure from the chain code: per-term dicts and Horner form, against coefficient tuples in the chain.
- **The chain is cross-checked against them.** Agreement is required to relative 1e-12 for soil, water and ITU at the BANDSET frequencies, and for SPM and Oh on a 0–70° grid.
- **The import ban is enforced.** `tests/unit/test_reference_independence.py` now also covers these three modules. It bans `radarsim.scattering` and `radarsim.config.incidence`, both statically and in a fresh interpreter.

## Findings and decisions made during implementation

1. **Published Klein-Swift value for REQ-026.**
   - The acceptance asks for "L band ±2 % of the value printed in Klein-Swift". KS77 prints no permittivity table at the BANDSET frequencies.
   - The test therefore uses the one value the paper does print: 75 − j42 at 1.43 GHz, S = 20 ‰, T = 20 °C (p. 110; printed as "+j42", a sign slip).
   - At 1.3 GHz the chain is checked instead against the independent transcription, to 1e-12.
2. **UF-03-17's sign of β was not covered by the declared tests.**
   - Span and channel powers do not depend on the sign of β, so a sign error in the rotation inside `channel_response` passed every declared test. A mutation check showed this.
   - Two tests were added:
     - `test_tilted_face_chain_orientation_has_lee_sign`: the chain amplitudes go through the IF-08 estimator, and the result must equal the signed Lee 2000 angle.
     - `test_tilted_face_ensemble_power_matches_reference_rotation`: chain ensemble powers on a tilted Oh face must match IF-08 path 1 within 1.5 %.
3. **No measured soil values.** UF-08-25 returns `measured = None` for every combination, because the Hallikainen original (which holds the measured tables) could not be read (P1-A13). `evidence_pack/p1_scattering/dielectric/reference_values.json` therefore has no residual entries yet. It is written in phase 2 together with the source strings, which carry "unvalidated" for Hallikainen.
4. **The soil eps″ can go negative.** At 6 GHz with m_v = 0 and sand = clay = 0, the Hallikainen polynomial gives eps″ < 0. The chain raises `SceneError("dielectric model out of physical range")` and does not clip, as UF-03-12 requires. IF-01 does not reject this input up front, so such a config fails at scene build.

## I/O chain (phase-1 units)

| Producer → consumer | Output | Input | Match |
|---|---|---|:---:|
| UF-03-12 → UF-03-13 / 03-14 | `MaterialRecord.eps` complex / `pec` bool | `eps` complex, `pec` | ✅ |
| UF-03-13 → UF-03-14 (Oh Γ_h, Γ_v) | complex128 [n] | complex128 [n] | ✅ |
| UF-03-15 → UF-03-17 | θ_loc, β float64 [n], front bool [n] | same | ✅ |
| UF-03-14 → UF-03-17 | σ⁰ float64 [n], u, ρ complex128 [n] | same | ✅ |
| UF-03-16 → UF-03-17 | pol_phase_rad float64 [N, 2] (sliced to [n, 2]) | float64 [n, 2] | ✅ |
| UF-08-25 → UF-08-26 → UF-08-27 | eps complex or "pec" → dict of float64 [n] / complex128 [n] | same | ✅ |
| UF-08-28 / 08-29 ← SLC samples | complex64 / complex128 [n] | promoted to complex128 | ✅ |

## Remaining work (phase 2)

- **Config:**
  - UF-01-02 schema: keys, complex [re, im], `omit_when_absent` on `radar.polarization`.
  - UF-01-03: `polarization` and `face_incidence_rad`.
  - UF-01-04: rules and the warnings `DIELECTRIC_EXTRAPOLATED`, `OH_KL_OUTSIDE_DATA`, `OH_MV_OUTSIDE_DATA`, `OH_LOW_INCIDENCE`. They must be added to `errors.WARNING_CODES`.
  - UF-01-05: hashing of complex values.
- **Trajectory:** UF-02 actual-trajectory validity check.
- **Scene:**
  - UF-03-02 and UF-03-04: register the ChannelPattern, and make `evaluate` without phase raise.
  - UF-03-05: assembly order, `pol_phase_rad`, TargetRecord fields.
  - UF-03-07 and UF-03-08: scattering faces use the slant-cell rule and unit σ⁰.
- **Synthesis:**
  - UF-04-07 and UF-04-14: per-pair phase.
  - UF-04-15: device ChannelPattern on the GPU.
- **Products:** UF-07-01 to UF-07-03 (metadata and schema).
- **Evaluation:** UF-08-12 predictions and UF-08-30 `evaluate_polarimetric_set`.
- **Runner:** UF-09-01 `rng_pol` and per-channel noise streams; UF-09-05 wiring and `polarimetric_channel_configs`.
- **Integration and e2e tests** listed under UF-08-30.
- **REQ-028 regression:** GPU pre-check, then the CPU record.
