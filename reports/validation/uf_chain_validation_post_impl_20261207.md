# UF Chain Validation Report — P1-3 구현 후 3-Gate 검증

- Project:   RADAR 고충실도 모의 모델 (항공기 SAR, P0 + P1-3 원인 수준 스페클·탈상관)
- Date:      2026-12-07
- Commit:    기준 커밋 477b979 이후의 작업 트리입니다(P1-3 구현과 이 검증의 수정 사항은 아직 커밋하지 않음).
- Validator: uf-chain-validator(공유 스킬)와 프로젝트 검사 스크립트(`evidence_pack/validation/`)
- Scope:     UF 92개(P0 72 + P1-3 신규 20, 개정 12), IF-01 .. IF-09, REQ 25개
- 이전 판정: `uf_chain_validation_post_impl_20261205.md`(P0 범위 72 UF, PASS). P1-3 구현(2026-12-05)과 Q-22·Q-23 결정 뒤 첫 구현 후 검증입니다.

## Summary

| Gate | Result | Issues |
|------|--------|--------|
| Gate 1 — Implementation / Runtime | **PASS** | 2건 발견(IF-08 skipped 계약 위반), 수정함 |
| Gate 2 — Document-to-Test-Plan    | **PASS** | 선언한 동작에 시험 없음 1건(UF-08-12 skip 경로) 보강. 90% 미만 모듈 0개 |
| Gate 3 — Evidence Pack            | **PASS** | 0. 건너뛴 시험 없음 |

Overall: **PASS**. 제외 경로가 없습니다.

## 실행한 검사

| 검사 | 결과 | 증적 (`evidence_pack/validation/`) |
|---|---|---|
| `validate_requirements.py` / `validate_if_design.py` / `validate_uf_design.py` | REQ 25 / IF 9·UF 92 / UF 92 통과 | — |
| `validate_test_paths.py --root . --strict` | 선언 383건: OK 383 / MISSING 0 / GHOST_FUNC 0 | `test_paths_strict_20261207.txt` |
| `validate_uf_views.py --root .` | SKIP(선택 보기 없음, 요구되지 않음) | — |
| 공통 데이터형 필드 검사 | 22/22 일치(P1-3 `FaceFrame`, `TargetRecord` 추가 필드, `DerivedQuantities` 추가 필드, `SubapertureSpec`, `CoherenceEstimate` 포함) | `contract_fields_20261207.txt` |
| UF → 코드 대응 | 92/92 대응, 대응한 함수·클래스 모두 존재 | `reports/impl/uf_impl_report_20261128.md`, `uf_impl_report_20261205_p13.md` |
| 소유자 선언 대조 | 92/92가 `if_decomposition.md` 요약표와 일치 | — |
| 런타임 스모크 P0(CPU, GPU forbid) | 둘 다 PASS | `runtime_smoke_20261207.txt` |
| 런타임 스모크 P1-3(이번에 추가, 아래) | CPU·GPU×2 PASS | `runtime_smoke_p13_20261207.txt` |
| 전체 시험 `pytest tests --cov=radarsim`(수정 후) | **335 passed, 0 skipped, 0 failed**, 1246 s, 라인 커버리지 95% | `pytest_full_20261207.log`, `junit_full_20261207.xml`, `coverage_full_20261207.json`, `coverage_by_module_20261207.txt` |
| UF별 증적 대응 | **92 PASS**(UF-local 75, guard-rail+chain 10, IF-acceptance 7), PASS* 0 | `uf_evidence_20261207.txt` |
| REQ별 증적 대응 | 25/25 PASS | `req_evidence_20261207.txt` |

수정 전 실행(333 passed, 커버리지 95%, `evaluate.py` 85%·`p1_eval.py` 84%)은 `*_20261207_prefix.*`로 남겼습니다.

## Gate 1 Findings

| 위치 | Status | 문제 | 수정 (적용함) |
|---|:---:|---|---|
| `evaluation/evaluate.py::evaluate_products` (UF-08-12) | FAIL→FIXED | sigma0_db 산출물 없이 point_rcs·distributed·nesz를 요청하면 값도 skipped 기록도 없이 빠졌습니다. IF-08 계약(`rd/if_list.md` 309행: "지표 성립 조건 미충족 → 오류가 아니라 해당 키 생략 + skipped 목록에 사유 기록")과 UF-08-12 Edge Case 1을 어깁니다. | 세 지표 모두 `skipped`에 `reason: "sigma0_db product required"`를 기록합니다(point_rcs·distributed는 표적별). |
| `evaluation/p1_eval.py::p1_metrics` speckle (UF-08-12, UF-08-13 ~ 15) | FAIL→FIXED | speckle 영역이 작아 자기공분산 lag 쌍이 없으면 `EvaluationError("autocovariance", "no pairs for lag")`가 그대로 올라가, 산출물을 쓴 뒤 `run_scenario` 전체가 실패했습니다. 같은 조건에서 face_radiometry·texture는 "insufficient …"로 skipped합니다. | 부개구 \|γ\|·다중 look ENL 묶음과 자기공분산을 각각 감싸, 추정기의 EvaluationError를 `speckle.subaperture` / `speckle.autocovariance` skipped(reason = detail)로 기록하고 평가를 계속합니다. |

- 시험: `tests/integration/test_eval_skipped_reasons_integration.py`
  - `test_uf_08_12_missing_products_are_skipped_with_reason`: 시험을 먼저 쓰고 실패(실행 전체가 EvaluationError로 실패)를 확인한 뒤 고쳤습니다. 변이 확인: distributed 수정만 되돌리면 `('distributed', 'flat')` 누락으로 실패하고, 복원하면 통과합니다.
  - `test_uf_08_12_curved_track_skips_p1_metrics`: 외부 궤적(옆 방향 0.2 m 흔들림)에서 face_radiometry·texture·speckle이 "trajectory not straight"로 skipped합니다. 이미 있던 동작을 덮는 시험이라 처음부터 통과합니다.
- uf.md 반영: UF-08-12 Edge Cases 2건 추가, Chain Verification에 위 두 시험 추가.

**공통 데이터형:** 22개 형이 모두 일치합니다. 검사 스크립트(`check_contract_fields.py`)가 "`TargetRecord` 추가 필드"처럼 이름 뒤에 글이 붙은 행을 읽지 못해 P1-3 추가 필드 두 행을 건너뛰고 있었습니다. 정규식을 고쳐 두 행을 포함했습니다(20행 → 22행).

**런타임 스모크 P1-3(`runtime_smoke_p13.py`):** 한 장면에 P1-3 장면 키를 모두 씁니다. 15° 기울어진 감마 텍스처 면, 수평면, 미세 군집 점표적, scene.seed 7입니다. 평가(face_radiometry, texture)까지 CPU 1회, GPU 2회(`gpu_fallback=forbid`)를 실행했습니다.
- 세 실행 모두 경고 0, SLC 유한, metadata에 scene_seed·TargetRecord 추가 필드(normal, texture, microstructure, density_rule=slant_cell)·model_assumptions(texture, microstructure)가 기록됩니다.
- 면이 작아 face_radiometry·texture는 skipped(사유 있음)로 기록됩니다. 스모크는 "측정 또는 사유 있는 skipped"를 확인합니다.
- GPU 두 실행의 SLC는 비트 동일하고, CPU 대비 최대 |ΔSLC|/max|SLC| = 1.5·10⁻¹⁰(REQ-023 ≤ 10⁻⁴)입니다.

**사슬 연속성:** 통합 시험과 E2E 시험이 모두 통과했습니다. P1-3에서 바뀐 경계는 모두 선택 필드 추가입니다(TargetRecord·DerivedQuantities 추가 필드, metadata의 subapertures·scene_seed·epoch, metrics.json의 faces·speckle·texture·target_aspect와 texture의 mean_intensity·mean_intensity_sq). P0 기준 config 5종의 산출물 sha256은 P1-3 변경 전 기록과 같습니다. 이번 전체 시험에서도 `test_tilted_surface_radiometry_integration.py::test_p0_configs_match_recorded_hashes`가 통과했습니다(`evidence_pack/p1_speckle/p0_regression_hashes_20261205.json`).

## Gate 2 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| 소유자 선언 | PASS | 92개 모두 선언했습니다(UF-local 75 / guard-rail+chain 10 / IF-acceptance 7). `if_decomposition.md` 요약표와 92/92 일치합니다. |
| 시험 경로 존재(`--strict`) | PASS | 383/383 |
| guard-rail+chain·IF-acceptance 사슬 시험 | PASS | 17개 UF 모두 사슬 시험 경로를 선언했고, 모두 통과했습니다. |
| 선언한 동작의 시험 | WARN→FIXED | UF-08-12의 skip 경로(필수 산출물 없음, 부개구 SLC 없음, 직선이 아닌 궤적)를 실행하는 시험이 없었습니다. 위 두 시험으로 보강했고, 그 과정에서 Gate 1의 두 결함을 찾았습니다. |
| UF-local 커버리지 ≥ 90% | PASS | 90% 미만 모듈이 없습니다. `evaluation/evaluate.py` 85% → 93%, `evaluation/p1_eval.py` 84% → 93%(둘 다 IF-acceptance 소속이라 90% 대상은 아님). 전체 95%. |
| Beyonce 규칙 | PASS | 시험을 지우거나 약하게 바꾸지 않았습니다. 이번 검증에서 시험 2개를 추가했습니다. Q-23 때 바꾼 REQ-016 시험은 판정을 장면 4개 합산으로 넓혔고(K-S·β⁰는 그대로), 단위 시험 1개를 추가했습니다. |
| 시험 이름 품질 | PASS | 새 시험은 `test_uf_08_12_<동작>_<조건>` 형식입니다. |

## Gate 3 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| UF-local 증적 | PASS | 75/75, junit에 통과 기록이 있습니다. |
| 사슬 증적 | PASS | guard-rail+chain 10, IF-acceptance 7 모두 통과 기록이 있습니다. |
| REQ 증적 | PASS | 25/25. P1-3 수락 실측값은 `reports/impl/uf_impl_report_20261205_p13.md`와 `evidence_pack/p1_speckle/<주제>/`에 있습니다. |
| 건너뛴 시험 | PASS | 0건 |
| 증적 시점 | PASS | 모든 증적은 마지막 코드 변경(2026-12-07 평가기 수정) 뒤에 만든 것입니다. P1-3 수락 JSON은 2026-12-05·06 실행 결과이고, 이번 수정은 그 지표의 계산을 바꾸지 않습니다(전체 시험 재실행으로 같은 판정 확인). |

## 남은 사항

- 수락 허용치 P1-A7(`rd/assumptions_and_constraints_p1.md`)은 아직 "Unvalidated"입니다. Q-22·Q-23은 판정 조건(density, 패치 수)만 정했고 허용치 값 자체는 확정하지 않았습니다.
- CPU 전용 환경에서 P1-3 무거운 장면의 시간은 재지 않았습니다(GPU가 있으면 GPU로 실행). 전체 시험은 이제 약 21분입니다(REQ-016 시험 680 s).
- `test_uf_08_12_curved_track_skips_p1_metrics`는 기존 동작을 덮는 시험이라 RED 단계가 없었습니다.
