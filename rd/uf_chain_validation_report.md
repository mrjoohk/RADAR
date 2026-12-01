# UF Chain Validation Report

> **2026-12-01 구현 후 재검증:** [reports/validation/uf_chain_validation_post_impl_20261201.md](../reports/validation/uf_chain_validation_post_impl_20261201.md) — Gate 1 PASS, Gate 2 PASS(WARN), Gate 3 PASS(WARN), Overall PASS. 아래는 구현 전 설계 단계 판정입니다.

- Project:           RADAR 고충실도 모의 모델 1단계 (항공기 SAR)
- Commit:            — (git 저장소 아님)
- Date:              2026-11-28
- Validator Version: uf-chain-validator (사용자 공유 스킬) + 설계 단계 간선 검사 스크립트
- UF Scope:          UF-01-01 .. UF-09-07 (72개)
- IF Scope:          IF-01 .. IF-09
- 단계:              구현 전 설계 검증. `src/`, `tests/`, `evidence_pack/`이 아직 없습니다.

## Summary

| Gate | Result | Issues |
|------|--------|--------|
| Gate 1 — Implementation / Runtime | PASS (설계 수준) — 런타임 스모크 N/A | 6건 발견·6건 수정 |
| Gate 2 — Document-to-Test-Plan    | PASS (설계 수준) — 시험 파일 미작성 227건 DEFERRED | 9건 발견·9건 수정 |
| Gate 3 — Evidence Pack            | N/A — 증적 없음(구현 전), uf_split 보기 SKIP | 0 |

Overall: **PASS (구현 착수 가능)**. 구현이 끝났다는 판정은 아닙니다. 구현 후 Gate 1 런타임, Gate 2 `--strict`, Gate 3를 다시 돌려야 합니다.

실행한 검사:

| 검사 | 결과 |
|---|---|
| `uf-designer/scripts/validate_uf_design.py rd/uf.md` | 통과, 72 UF blocks |
| `if-designer/scripts/validate_if_design.py` | 통과, 9 IF / 72 UF |
| `uf-chain-validator/scripts/validate_test_paths.py --root .` | 선언 227건: OK 0 / PLANNED 0 / MISSING 227 / GHOST_FUNC 0 |
| `uf-chain-validator/scripts/validate_uf_views.py --root .` | SKIP(선택 보기 없음) |
| `uf-chain-validator/scripts/validate_contract_fields.py .` | NOT CONFIGURED(`rd/contracts.json` 없음, 코드 없음) |
| 설계 간선 검사(형·shape 표기, ID·소유자 일치, 의존 간선 87개 이름 대조, REQ 시험 귀속) | 아래 Findings |

## Gate 1 Findings

| UF-ID | Status | Issue Type | Location | Fix (적용함) |
|------:|:----:|---------|----------|--------|
| UF-04-16 | FAIL→FIXED | I/O 형 미지정 | rd/uf.md UF-04-16 Input `scene_set` | `list[ConformanceScene(validated_config, platform_state, scatterers)]`, 3개 장면, 고정 seed로 명시 |
| UF-08-08 | FAIL→FIXED | ndarray shape 누락 | rd/uf.md UF-08-08 Input `sigma0_chip_lin` | `[m_y, m_x]` 추가 |
| UF-05-04 → 05-05/05-07 | FAIL→FIXED | 암묵 형 변환(BPGrid·tile → 화소 좌표 [n_pix,3]) | rd/uf.md UF-05-04 Output | `grid.tile_xyz(tile) → pix_xyz_m float64 [n_pix,3]`를 유일한 생성 경로로 명시 |
| UF-05-07 | FAIL→FIXED | fast 모드에서 공급되지 않는 입력(chirp_rate: rc에는 waveform 없음) | rd/uf.md UF-05-07 Input | `chirp_rate: float64 \| None`(fast rc면 None, 결합 이동 0) |
| UF-04-05 | WARN→FIXED | 분해 트리의 잘못된 의존(UF-04-04 출력을 쓰지 않음) | rd/if_decomposition.md UF-04-05 | 의존 표기를 "PlatformState·산란체 좌표 입력, UF-04-04와 독립"으로 수정 |
| UF-04-10 | WARN→FIXED | 분해 트리의 낡은 의존(UF-04-05·08 → 실제 입력은 UF-04-14 기여 스트림) | rd/if_decomposition.md UF-04-10 | `[depends on UF-04-14]` |

**간선 검사 상세:** 분해 트리의 의존 간선 87개 중 31개는 출력 이름이 소비 UF 입력 이름과 바로 일치합니다. 나머지 56개는 하나씩 분류했고, 모두 정상 연결입니다.

| 분류 | 수 | 예 |
|---|---|---|
| 조립 UF가 하위 UF를 내부 호출(데이터가 조립 UF 입력으로 들어오지 않음) | 43 | UF-05-01~07·09 → UF-05-08, UF-08-01~11 → UF-08-12 |
| 공유 함수 호출 | 2 | UF-04-05 → UF-05-07, UF-05-06 → UF-05-07 |
| 요청 객체 안에 포함 | 4 | UF-04-01·04-14 → UF-04-09·04-15 (`SynthesisRequest.waveform`·`.contributions`) |
| 이름만 다르고 형 동일, 또는 조립 UF·ArrayStore·명시 변환 경유 | 7 | UF-04-10 rc_block → UF-04-11 block, UF-04-09·15 out(ArrayStore) → UF-04-11, UF-03-02·03 partial → UF-03-05 partials, UF-05-04 → UF-05-05(tile_xyz), UF-07-01 → UF-07-02(한 줄 입력 목록) |

검사 스크립트의 남은 1건(UF-01-04 `derived: DerivedQuantities`)은 형 이름 패턴의 오탐이라 수정하지 않았습니다.

**ID·소유자 일치:** 72개 모두 uf.md = if_decomposition.md 표 = 트리입니다. Parent IF 일치, Verification Owner 일치(UF-local 57 / guard-rail+chain 8 / IF-acceptance 7).

**런타임 스모크:** N/A(코드 없음). 계약 필드 검사(`validate_contract_fields.py`)는 구현을 시작할 때 `rd/contracts.json`에 공통 데이터형(EchoData, SLCImage, SynthesisRequest 등) 필드 목록을 등록하면 켤 수 있습니다.

## Gate 2 Findings

| 항목 | Status | 내용 | Fix (적용함) |
|---|:---:|---|---|
| 소유자 선언 | PASS | 72개 모두 Ownership 선언 | — |
| guard-rail+chain / IF-acceptance 사슬 시험 | PASS | 15개 모두 integration·e2e·conformance 경로를 사슬 검증으로 지정, 단위 시험을 주 커버리지로 둔 경우 없음 | — |
| UF-local 커버리지 목표 | PASS | 57개 모두 ≥ 90% | — |
| REQ 시험 모듈 귀속 | WARN→FIXED | REQ Tests에 있으나 어느 UF 검증 계획에도 없던 모듈 9개 | 아래 표대로 해당 조립·수락 UF의 Chain Verification에 시험 함수와 함께 연결 |
| 시험 이름 품질 | PASS | 동작·조건을 설명하는 이름, `test_case1` 같은 무의미 이름 없음 | — |
| 시험 파일 존재 | DEFERRED | 선언 227건 모두 MISSING(구현 전), GHOST_FUNC 0 | 구현 단계에서 생성. 구현 완료 판정 시 `--strict`로 다시 확인 |

| REQ 시험 모듈 | 연결한 UF |
|---|---|
| tests/e2e/test_invalid_scenario_rejected_e2e.py (REQ-001) | UF-01-06 |
| tests/e2e/test_curved_trajectory_focus_e2e.py (REQ-013) | UF-02-06 |
| tests/e2e/test_fast_mode_e2e.py (REQ-010) | UF-04-12 |
| tests/e2e/test_rotation_invariance_e2e.py (REQ-008) | UF-04-14 |
| tests/integration/test_waveform_matched_filter_integration.py (REQ-002·005) | UF-05-08 |
| tests/e2e/test_point_target_chain_e2e.py (REQ-003·006·022) | UF-05-08 |
| tests/integration/test_noise_nesz_integration.py (REQ-004·021) | UF-06-05 |
| tests/integration/test_metrics_on_chain_integration.py (REQ-012) | UF-08-12 |
| tests/integration/test_fast_vs_truth_integration.py (REQ-010) | UF-08-12 |

UF 계획에만 있고 REQ Tests에는 없는 단위 시험 모듈 16개(test_antenna_gain.py, test_geodesy.py 등)는 UF를 더 잘게 나눈 데서 생긴 것입니다. 정보로만 기록합니다.

## Gate 3 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| UF-local 증적 | N/A | `evidence_pack/` 없음. PASS를 주장하는 UF가 아직 없으므로 FAIL 조건에 해당하지 않음 |
| 사슬 시험 증적 | N/A | 같음 |
| uf_split 보기 | SKIP | 선택 보기 없음, 요구되지 않음 |

## Proposed Fixes

이번 검증에서 찾은 15건은 모두 문서에 반영했습니다(rd/uf.md, rd/if_decomposition.md). 구현 단계에서 할 일은 다음과 같습니다.

1. 구현과 함께 선언된 시험 227건을 만들고, `validate_test_paths.py --strict`로 MISSING 0과 GHOST_FUNC 0을 확인합니다.
2. `rd/contracts.json`에 공통 데이터형 필드 목록을 등록해 Gate 1 계약 필드 검사를 켭니다.
3. 구현 후 같은 3-Gate 검증을 다시 실행합니다(런타임 스모크: GEOM0 X-band 점표적 1개 truth 실행).
