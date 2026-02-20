# Review of `project_next.md` Against `sar_summary.md`

## Overall Verdict
- The direction in `project_next.md` is broadly reasonable and technically aligned with the current implementation summary.
- The roadmap is strong on algorithm/performance ideas, but weak on execution discipline (prioritization, measurable exit criteria, risk controls, and engineering hygiene).
- Main gap: it reads like a technical wish list, not yet an executable delivery plan.

## Findings (Ordered by Severity)

## High

1. Missing milestone structure and success gates
- Issue: Tasks are detailed, but there is no phased delivery plan with clear "done" criteria per phase.
- Risk: Work can expand without closure; hard to decide when a phase is complete.
- Needed:
  - Phase-based milestones (e.g., P1 perf, P2 image quality, P3 physics, P4 validation).
  - For each milestone: target metrics, datasets, test list, and pass/fail thresholds.

2. Benchmark claims are not tied to a reproducible benchmark protocol
- Issue: Speedup numbers are presented, but no fixed benchmark protocol is defined in `project_next.md`.
- Risk: Future comparisons become unreliable.
- Needed:
  - Define benchmark matrix: scene size, pulses, Nr, GPU model, warm-up, repeat count, median/p95.
  - Separate micro-benchmark (kernel-only) and E2E benchmark.

3. Physics upgrades are proposed without a validation ladder
- Issue: Frequency-dependent RCS, multi-bounce, and layover integration are proposed, but acceptance criteria are not operationalized.
- Risk: Higher model complexity without trustworthy validation.
- Needed:
  - For each new physics feature: analytic sanity tests + controlled synthetic scenes + tolerance ranges.
  - Add "physics regression" tests distinct from runtime/perf tests.

## Medium

4. GPU-resident pipeline direction is good, but data contract for device-resident arrays is unspecified
- Issue: The roadmap proposes GPU-resident stage chaining, but does not define backend/data ownership boundaries.
- Risk: Hidden host-device copies and fragile code paths.
- Needed:
  - Explicit backend contract (CPU ndarray vs CuPy array lifecycle).
  - Single place to control transfers and fallback behavior.

5. Risk analysis for the proposed 2D raw-echo kernel is incomplete
- Issue: The proposal is valid, but contention/memory behavior and fallback strategy are not planned.
- Risk: Kernel may regress on some scene regimes.
- Needed:
  - Kernel strategy alternatives (atomic path vs segmented reduction path).
  - Runtime guardrails: auto-select kernel variant by `N`, `K`, `Nr`, and VRAM.

6. Quality roadmap misses artifact-focused image criteria
- Issue: Quality section mentions windowing/autofocus, but not explicit artifact metrics.
- Risk: "Improvement" can be subjective.
- Needed:
  - Add quantitative artifact checks: seam energy at tile boundaries, phase continuity, residual blur score.

## Low

7. Engineering hygiene and repository operations are not in roadmap scope
- Issue: No plan for build/release hygiene (large artifacts, cache files, dependency pinning, CI gates).
- Risk: Team velocity and reproducibility degrade over time.
- Needed:
  - `.gitignore`/artifact policy, optional Git LFS policy.
  - Version pinning and CI jobs (unit, integration, benchmark smoke, lint/type checks).

## What Is Already Reasonable
- Prioritizing UF-28 and UF-27 bottlenecks first.
- Moving toward GPU-resident execution.
- Adding image-quality controls (windowing/autofocus).
- Extending physics realism after baseline performance is stabilized.
- Recognizing test coverage gaps (UF-21/22/25).

## Missing Parts to Add to `project_next.md`

1. Execution plan table
- Columns: Workstream, Owner, ETA, Dependencies, Exit Criteria, Risks.

2. Acceptance criteria per workstream
- Performance: e.g., E2E latency target on fixed benchmark set.
- Quality: PSLR/ISLR/IRW thresholds and seam/phase artifact thresholds.
- Physics: per-feature synthetic validation cases.

3. Benchmark protocol appendix
- Hardware/software lock, run repetitions, statistical reporting, and artifact storage format.

4. Risk register
- Kernel contention risk, VRAM overflow risk, numerical stability risk, fallback correctness risk.

5. Delivery order refinement
- Suggested:
  1) Reproducible benchmark harness
  2) GPU-resident pipeline refactor + UF-28 kernel upgrade
  3) UF-27 stitch/window improvements
  4) Metric expansion (IRW/NESZ) and validation gates
  5) Physics upgrades (freq-RCS, multi-bounce, layover integration)

## Suggested Decision
- Proceed with the current direction, but first convert the roadmap into milestone-driven execution with measurable gates.
- Treat performance and validation infrastructure as Phase 0, before adding major physics complexity.
