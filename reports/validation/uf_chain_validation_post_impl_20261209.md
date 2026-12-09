# UF Chain Validation Report — P1-2 구현 후 3-Gate 검증

- Project:   RADAR 고충실도 모의 모델 (항공기 SAR, P0 + P1-3 + P1-2 물리 산란·편파)
- Date:      2026-12-09
- Commit:    기준 커밋 e738d4b(P1-2 구현). 이 검증에서 고친 사항(줄바꿈 복원, 검사 스크립트 보강, P1-2 스모크 추가)은 아직 커밋하지 않았습니다.
- Validator: uf-chain-validator(공유 스킬)와 프로젝트 검사 스크립트(`evidence_pack/validation/`)
- Scope:     UF 106개(P0 72 + P1-3 20 + P1-2 신규 14, P1-2 개정 포함), IF-01 .. IF-09, REQ 30개
- 이전 판정: `uf_chain_validation_post_impl_20261207.md`(P1-3 범위 92 UF, PASS). P1-2 구현(2026-12-09) 뒤 첫 구현 후 검증입니다.

## Summary

| Gate | Result | Issues |
|------|--------|--------|
| Gate 1 — Implementation / Runtime | **PASS** | 1건(커밋에서 CRLF 파일 4개가 LF로 바뀜), 작업 트리에서 고침 |
| Gate 2 — Document-to-Test-Plan    | **PASS** | 0. 90% 미만 모듈 0개, 지운 시험 0개 |
| Gate 3 — Evidence Pack            | **PASS** | 0. 건너뛴 시험 없음 |

Overall: **PASS**. 제외 경로가 없습니다.

## 실행한 검사

| 검사 | 결과 | 증적 (`evidence_pack/validation/`) |
|---|---|---|
| `validate_requirements.py` / `validate_if_design.py` / `validate_uf_design.py` | REQ 30 / IF 9·UF 106 / UF 106 통과 | — |
| `validate_test_paths.py --root . --strict` | 선언 489건: OK 489 / PLANNED 0 / MISSING 0 / GHOST_FUNC 0 | `test_paths_strict_20261209.txt` |
| `validate_uf_views.py --root .` | SKIP(선택 보기 없음, 요구되지 않음) | — |
| 공통 데이터형 필드 검사 | 29/29 일치(P1-2 `MaterialRecord`, `ScatteringSpec`, `PolarimetricSet`, `ChannelPattern`, `TargetRecord`·`DerivedQuantities`·`Scatterers` 추가 필드 포함) | `contract_fields_20261209.txt` |
| UF → 코드 대응 | 106/106. P1-2 신규·개정 UF는 모두 `uf_impl_report_20261209_p12_physics.md`·`uf_impl_report_20261209_p12_chain.md`의 대응표에 있습니다. | `reports/impl/` |
| 소유자 선언 대조 | 106/106이 `if_decomposition.md` 요약표와 일치 | — |
| 런타임 스모크 P0(CPU, GPU forbid) | 둘 다 PASS | `runtime_smoke_20261209.txt` |
| 런타임 스모크 P1-3 | CPU·GPU×2 PASS, GPU 비트 동일, CPU 대비 1.5·10⁻¹⁰ | `runtime_smoke_p13_20261209.txt` |
| 런타임 스모크 P1-2(이번에 추가, 아래) | CPU·GPU 각 4채널 PASS | `runtime_smoke_p12_20261209.txt` |
| 전체 시험 `coverage run -m pytest tests`(e738d4b) | **477 passed, 0 skipped, 0 failed**, 1590 s(GPU 호스트), 라인 커버리지 96% | `pytest_full_20261209.log`, `junit_full_20261209.xml`, `coverage_full_20261209.json`, `coverage_by_module_20261209.txt` |
| UF별 증적 대응 | **106 PASS**(UF-local 88, guard-rail+chain 10, IF-acceptance 8), PASS* 0 | `uf_evidence_20261209.txt` |
| REQ별 증적 대응 | 30/30 PASS | `req_evidence_20261209.txt` |
| REQ-028 회귀(P0 5 + P1-3 6) | GPU 기록 11/11, CPU 기록 11/11 일치 | `evidence_pack/p1_scattering/regression_check_{gpu,cpu}_20261209.log` |

pytest-cov는 이 환경(Python 3.14)에서 numpy import 오류를 내서 `python -m coverage run --source=radarsim -m pytest tests`로 쟀습니다.

## Gate 1 Findings

| 위치 | Status | 문제 | 수정 (작업 트리에 적용함) |
|---|:---:|---|---|
| e738d4b의 `src/radarsim/scene.py`, `src/radarsim/signal/echo.py`, `src/radarsim/testing.py`, `tests/integration/test_eval_skipped_reasons_integration.py` | WARN→FIXED | 기준 커밋 4b4daad에서 CRLF이던 네 파일이 P1-2 구현 커밋에서 LF로 바뀌었습니다. 줄바꿈 형식 보존 규칙을 어겼고, diff가 파일 전체로 커져 리뷰와 `git blame`을 가립니다. 내용 변경은 줄바꿈을 무시하면 110줄 추가·7줄 삭제입니다. 그 밖의 수정 파일은 줄바꿈이 그대로입니다(수정 파일 전체를 대조함). | 네 파일을 CRLF로 되돌렸습니다(줄 수 415·145·167·118 그대로, `git diff --ignore-cr-at-eol` 차이 0). 관련 시험 32개를 다시 실행해 통과했습니다. 다음 커밋에 들어갑니다. |
| `evidence_pack/validation/check_contract_fields.py` | FIXED | `ChannelPattern`이 `radarsim.scattering`에 있어 검사 스크립트가 클래스를 찾지 못하고 SKIP했습니다(28행 검사). | 찾는 모듈에 `radarsim.scattering`을 더했습니다. 29행 모두 일치합니다. |

**런타임 스모크 P1-2(`runtime_smoke_p12.py`):** 한 장면에 P1-2 장면 키를 모두 씁니다. SOIL0 SPM 평면, 방위 경사 10°인 Oh 면, 방위각 22.5° 이면체(1 m), 상호 산란 행렬을 준 점표적, scene.seed 7입니다. HH·HV·VH·VV를 CPU와 GPU(`gpu_fallback=forbid`)에서 각각 실행하고, 백엔드마다 `evaluate_polarimetric_set`을 실행했습니다.
- 8개 실행 모두 경고 0, SLC 유한하고 0이 아님, metadata `polarization = {channel, basis: BSA}`, scene_seed, TargetRecord의 material·scattering·scattering_matrix, model_assumptions의 polarization_basis·surface_scattering·dielectric이 기록됩니다.
- HV와 VH의 SLC는 두 백엔드에서 모두 비트 동일합니다(상호성, 잡음 끔).
- CPU 대비 GPU의 최대 |ΔSLC|/max|SLC|는 3.5·10⁻⁹입니다(REQ-023 ≤ 10⁻⁴).
- pol_metrics.json에 채널 4개, 표적 2개(dih, pt)가 측정됐습니다. 면 두 개는 작아서 "insufficient independent cells"(45·24 < 1000)로 skipped됩니다. 스모크는 "측정 또는 사유 있는 skipped"를 확인합니다.
- 첫 실행은 이면체를 0.3 m로 잡아 기존 광학 영역 검사(min_dim < 10λ, SceneError)에 걸렸습니다. 스모크 설정의 잘못이라 1 m로 고쳐 다시 실행했습니다.

**사슬 연속성:** 통합 시험과 E2E 시험이 모두 통과했습니다. P1-2에서 바뀐 경계는 모두 선택 필드 추가입니다(TargetRecord·DerivedQuantities·Scatterers 추가 필드, metadata의 polarization·scene_truth 필드, metrics.json의 predicted_sigma0_db, 새 pol_metrics.json). 채널 복소 계수는 기존 PulseContributions의 쌍별 진폭·위상에 접혀 합성기 계약은 그대로입니다. P0 5종과 P1-3 6종의 산출물 sha256이 P1-2 변경 전 CPU 기록과 같습니다(REQ-028).

## Gate 2 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| 소유자 선언 | PASS | 106개 모두 선언했습니다(UF-local 88 / guard-rail+chain 10 / IF-acceptance 8). `if_decomposition.md` 요약표와 106/106 일치합니다. |
| 시험 경로 존재(`--strict`) | PASS | 489/489. `(PLANNED P1-2)` 표시는 남아 있지 않습니다. |
| guard-rail+chain·IF-acceptance 사슬 시험 | PASS | 18개 UF 모두 사슬 시험 경로를 선언했고, 모두 통과했습니다. |
| UF-local 커버리지 ≥ 90% | PASS | 90% 미만 모듈이 없습니다(가장 낮은 모듈 `runner/array_store.py`·`runner/core.py` 91%). P1-2 새 모듈: `scattering/*` 97 ~ 100%, `config/incidence.py` 100%, `evaluation/dielectric_ref.py` 98%, `surface_ref.py` 100%, `polarimetry.py` 100%, `pol_eval.py` 92%. 전체 96%(이전 95%). |
| Beyonce 규칙 | PASS | 4b4daad → e738d4b에서 지운 시험 함수가 없습니다. 시험 함수 110개를 추가했습니다. diff에 `test_uf_08_12_*` 두 개가 지워진 것처럼 보였지만, 줄바꿈 변경 때문이었고 두 시험은 그대로 있습니다(Gate 1 첫 항목). |
| 시험 이름 품질 | PASS | 새 시험은 동작과 조건을 이름에 씁니다(예: `test_tilted_face_chain_orientation_has_lee_sign`, `test_gpu_hv_vh_raw_bit_identical`). |

## Gate 3 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| UF-local 증적 | PASS | 88/88, junit에 통과 기록이 있습니다. |
| 사슬 증적 | PASS | guard-rail+chain 10, IF-acceptance 8 모두 통과 기록이 있습니다. |
| REQ 증적 | PASS | 30/30. P1-2 수락 실측값은 `reports/impl/uf_impl_report_20261209_p12_chain.md`와 `evidence_pack/p1_scattering/<주제>/`에 있습니다. |
| 건너뛴 시험 | PASS | 0건 |
| 증적 시점 | PASS | junit·커버리지는 커밋 e738d4b에서 만든 것입니다. 그 뒤 바뀐 것은 줄바꿈과 검사 스크립트뿐이라 시험 판정에 영향이 없습니다. P1-2 수락 JSON은 2026-12-09 실행 결과입니다. |

## 남은 사항

- Hallikainen 1985 계수표와 Lee 2000·2002 식은 원문(IEEE)을 열람하지 못해 P1-A13·P1-A17이 Unvalidated입니다. 수락 허용치 P1-A9 ~ P1-A16도 Unvalidated입니다.
- Klein-Swift "발표값" 대조는 p. 110의 75 − j42(1.43 GHz, S = 20 ‰, T = 20 °C)를 썼습니다. 사용자 확인을 받지 않았습니다.
- 위 줄바꿈 복원과 검사 스크립트·스모크 추가는 아직 커밋하지 않았습니다.
