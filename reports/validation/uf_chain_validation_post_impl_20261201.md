# UF Chain Validation Report — 구현 후 3-Gate

- Project:   RADAR 고충실도 모의 모델 1단계 (항공기 SAR, P0 범위)
- Date:      2026-12-01
- Commit:    기준 커밋 0a1fa0e 이후의 작업 트리입니다(이 검증의 수정 사항은 아직 커밋하지 않음).
- Validator: uf-chain-validator(공유 스킬)와 프로젝트 검사 스크립트(`evidence_pack/validation/`)
- Scope:     UF-01-01 .. UF-09-07(72개), IF-01 .. IF-09
- 이전 판정: `rd/uf_chain_validation_report.md`(2026-11-28, 구현 전 설계 검증)는 구현 착수 가능까지만 판정했습니다. 이 보고서는 그 보고서가 남긴 구현 후 재검증입니다.

## Summary

| Gate | Result | Issues |
|------|--------|--------|
| Gate 1 — Implementation / Runtime | **PASS** | 3건 발견, 3건 모두 수정 |
| Gate 2 — Document-to-Test-Plan    | **PASS (WARN 1)** | 커버리지 1건 보강. 환경 의존 분기는 사유를 기록 |
| Gate 3 — Evidence Pack            | **PASS (WARN 1)** | 시험을 건너뛴 경로 2건은 증적 없음으로 분리 |

Overall: **PASS**. 1단계(P0) UF 사슬의 구현·문서·증적이 서로 맞습니다.

아래 두 경로는 완료로 세지 않았습니다. 건너뛴 시험은 통과로 세지 않는다는 프로젝트 규칙 때문입니다.
- **UF-04-15 FINUFFT 엔진(D-D):** 라이브러리 미설치로 시험하지 못했습니다.
- **UF-09-05 GPU 등가(D-C):** GPU 장치와 CuPy가 없어 시험하지 못했습니다.

### 실행한 검사

| 검사 | 결과 | 증적 |
|---|---|---|
| `uf-designer/scripts/validate_uf_design.py rd/uf.md` | 72 UF 통과 | — |
| `if-designer/scripts/validate_if_design.py` | 9 IF / 72 UF 통과 | — |
| `uf-chain-validator/scripts/validate_test_paths.py --root . --strict` | 선언 241건: OK 241 / MISSING 0 / GHOST_FUNC 0 | `evidence_pack/validation/test_paths_strict_20261201.txt` |
| `uf-chain-validator/scripts/validate_uf_views.py --root .` | SKIP(선택 보기 없음, 요구되지 않음) | — |
| 공통 데이터형 필드 검사(Python 전용, 아래 설명) | 17/17 형 일치 | `evidence_pack/validation/contract_fields_20261201.txt` |
| 런타임 스모크: `run_scenario`, GEOM0 X 대역 점표적 1개, truth 모드, 평가 포함 | PASS(5.0 s). 산출물 5개, SLC 피크가 격자 중심 (39, 39)/(80, 80), 경고 0건 | `evidence_pack/validation/runtime_smoke_20261201.txt` |
| 전체 시험 `pytest tests --cov=radarsim` | 198 passed, 2 skipped, 0 failed, 508 s, 라인 커버리지 94.7% | `evidence_pack/validation/pytest_full_20261201.log`, `junit_full_20261201.xml`, `coverage_full_20261201.json` |
| UF별 증적 대응(junit 기준) | 70 PASS, 2 PASS*(건너뛴 경로 제외 통과) | `evidence_pack/validation/uf_evidence_20261201.txt` |

## Gate 1 Findings

| UF-ID | Status | Issue Type | Location | Fix (적용함) |
|------:|:----:|---------|----------|--------|
| UF-01-02, 04-01, 04-02, 04-05, 04-09, 04-15, 04-16, 05-08, 05-09, 06-02, 07-03, 07-04, 08-02, 08-03, 08-09 | FAIL→FIXED | 설계 문서와 구현 불일치(구현 보고서의 "설계와 다르게 구현한 점" 1~14와 M1~M3가 uf.md에 없음) | rd/uf.md 해당 블록 | 알고리즘 요약·I/O 계약에 구현 내용을 반영하고 "구현 반영 2026-12-01"로 표시. 상세는 아래 표 |
| UF-04-02 (IF-04) | FAIL→FIXED | 플러그인 params 계약에 `taylor_order` 누락 | rd/if_list.md IF-04 | 선택 필드로 추가(기존 필드는 유지하고 기본값만 갱신) |
| — | FAIL→FIXED | 죽은 코드 `kernel_ft`·`_kernel_ft_table` | src/radarsim/signal/synth_impulse_fft.py | 아무 데서도 호출하지 않아 제거(실제 경로는 `_kernel_ft_on_grid`). 해당 단위 시험 통과 |

**uf.md 반영 내용:**

| UF | 반영한 구현 |
|---|---|
| UF-04-01 | S(f) Fresnel 닫힌식, 모멘트 스펙트럼 M_m(f), Nyquist 빈 허용오차 |
| UF-04-02·04-15 | taps 12, kaiser_beta 10, taylor_order(0~2, 기본 1) 추가, Taylor 보정·포락선 항·표 커널·deconvolution |
| UF-04-05 | τ̇ = (ṙ_tx + ṙ_rx)/(c − ṙ_rx) |
| UF-04-09 | 펄스 끝 면적 표본화와 수렴률 |
| UF-04-16 | 넓은 방위 X 장면 추가, 판별 시험 선언 |
| UF-05-08 | truth rc 산출물 |
| UF-05-09 | 화소 환산 간격 |
| UF-06-02 | 유도한 K_g 식 |
| UF-07-03 | 내장 스키마 검증기 |
| UF-07-04 | hdf5 미구현 표시(D-F), Windows memmap 처리 |
| UF-08-02 | Gaussian gridding NUFFT |
| UF-08-03 | NESZ 식 정정(B 누락, 계수 4) |
| UF-08-09 | scipy Lilliefors |
| UF-01-02 | 스키마 정본 위치 |

**공통 데이터형 필드 검사:**
- 공유 스크립트 `validate_contract_fields.py`는 중괄호로 묶인 struct/class 본문만 읽습니다. 그래서 Python dataclass에는 쓸 수 없습니다(NOT APPLICABLE).
- 대신 `evidence_pack/validation/check_contract_fields.py`가 같은 존재 검사를 합니다.
  - `rd/if_list.md` "공통 데이터형" 표의 필드 이름을 실제 클래스(dataclass 필드, 속성, 메서드, `synthesize()` 인자)와 대조합니다.
  - 17개 형이 모두 일치합니다. AspectPattern은 두 구현(Isotropic, Halfspace)의 공통 속성으로 검사했습니다.

**사슬 연속성:** 통합 시험 15개 파일과 E2E 시험 11개 파일이 모두 통과했습니다. IF 경계의 형 변환 누락은 없습니다.

## Gate 2 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| 소유자 선언 | PASS | 72개 모두 선언(UF-local 57 / guard-rail+chain 8 / IF-acceptance 7) |
| 시험 경로 존재(`--strict`) | PASS | 241/241 |
| guard-rail+chain·IF-acceptance 사슬 시험 | PASS | 15개 모두 integration·e2e·conformance 경로가 있고 통과 |
| UF-local 커버리지 ≥ 90% | WARN→부분 보강 | 아래 참조 |
| Beyonce 규칙 | PASS | 시험을 지우거나 약하게 바꾸지 않음. 단위 시험 4개 추가 |
| 시험 이름 품질 | PASS | 동작·조건을 설명하는 이름 |

**커버리지 (전체 시험 기준):**

| 모듈 | 커버리지 |
|---|---|
| 48개 중 45개 모듈 | ≥ 90% |
| `evaluation/evaluate.py` | 87.3% |
| `products/metadata.py` | 88.3% |
| `runner/core.py` | 84.7% |

- **evaluate.py:** UF-08-12(IF-acceptance)라서 90% 목표 대상이 아닙니다.
- **새로 추가한 시험(보강):**
  - `test_schema_reports_type_range_and_pattern_violations` (UF-07-03)
  - `test_write_arrays_rejects_unknown_format` (UF-07-04)
  - `test_invalid_backend_choice_rejected` (UF-09-02)
  - `test_metadata_records_range_gain_without_imaging` (UF-07-02)
- **남은 미실행 줄은 모두 이 PC에서 실행할 수 없는 환경 의존 분기입니다:**

| 함수 | 미실행 분기 |
|---|---|
| validate_metadata (UF-07-03) | jsonschema가 설치됐을 때의 분기. 미설치라 내장 검증기 경로만 실행 |
| write_arrays (UF-07-04) | h5py가 있을 때의 hdf5 분기, 디스크 OSError 분기 |
| probe_gpu·select_backend (UF-09-02) | CuPy 실장치 분기 |
| hardware_spec·_peak_rss·code_version | POSIX 전용(`resource`, `os.sysconf`) 분기와 예외 분기 |
| synth_impulse_fft (UF-04-15) | FINUFFT 엔진 호출 분기. 이 모듈은 95% |

## Gate 3 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| UF-local 증적 | PASS | 57개 중 56개는 선언한 시험 전부가 이번 junit에서 통과했습니다. UF-04-15는 FINUFFT 엔진 시험 1개만 SKIP입니다. 구현 보고서도 이 경로를 미시험으로 적고 있어 PASS 주장과 충돌하지 않습니다. |
| 사슬 시험 증적 | PASS | guard-rail+chain 8개와 IF-acceptance 7개의 사슬 시험이 모두 통과했습니다. 예외는 UF-09-05의 GPU 등가 시험 1개로, 장치가 없어 SKIP입니다. |
| 증적 신선도 | PASS | 마지막 코드 수정(죽은 코드 제거, 시험 추가) 뒤에 전체 시험을 다시 돌렸습니다. |
| uf_split 보기 | SKIP | 선택 보기 없음, 요구되지 않음 |

WARN: 건너뛴 경로 2건(D-C GPU, D-D FINUFFT)은 증적이 없습니다. 설치·장치 결정 전까지 1단계 완료 판정에서 제외 항목으로 유지합니다.

## Proposed Fixes / 후속

1. **D-C:** CuPy 설치와 GPU 장치를 확보하면 GPU 경로를 구현하고 `test_gpu_slc_within_1e4_and_backend_used_gpu`를 실행합니다. 이것이 REQ-023을 닫는 조건입니다.
2. **D-D:** FINUFFT 설치를 결정하면 `test_builtin_and_finufft_engines_agree`를 실행합니다. 설치 전에 피어 세션의 확인이 필요합니다.
3. **D-F:** h5py 설치를 결정한 뒤 UF-07-04 hdf5를 구현합니다.
4. **REQ-024:** Q-05·Q-06을 확정하면 벤치마크 판정 기준을 추가합니다.
5. **공유 스킬 개선 제안:** `validate_contract_fields.py`에 Python dataclass 지원을 넣으면 이 프로젝트의 별도 검사 스크립트가 필요 없어집니다. 공유 라이브러리는 수정하지 않았습니다.
