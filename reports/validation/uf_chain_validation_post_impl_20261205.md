# UF Chain Validation Report — D-D·D-F 해소 후 재검증

- Project:   RADAR 고충실도 모의 모델 1단계 (항공기 SAR, P0 범위)
- Date:      2026-12-05
- Commit:    기준 커밋 477b979 이후의 작업 트리입니다(이 변경은 아직 커밋하지 않음).
- Validator: uf-chain-validator(공유 스킬)와 프로젝트 검사 스크립트(`evidence_pack/validation/`)
- Scope:     UF-01-01 .. UF-09-07(72개), IF-01 .. IF-09, REQ 19개
- 이전 판정: `uf_chain_validation_post_impl_20261204.md`(PASS, Gate 2·3 WARN 각 1건)

## 바뀐 것

사용자 승인(2026-12-05)으로 선택 의존성 두 개를 설치했습니다.

| 항목 | 설치 | 결과 |
|---|---|---|
| D-D FINUFFT 엔진(UF-04-15) | finufft 2.6.0 (CPU) | `test_builtin_and_finufft_engines_agree` 통과(builtin 대비 오차 −100 dB 이하). cuFINUFFT(GPU)는 설치하지 않았습니다. |
| D-F hdf5 출력(UF-07-04) | h5py 3.16.0 | `output.format: hdf5`를 구현했습니다(아래). |

**hdf5 구현 요약**
- 산출물은 `products.h5` 한 파일에 산출물 이름별 데이터셋으로 들어갑니다. `.partial`에 쓴 뒤 `os.replace`합니다.
- ArrayStore 배열은 약 64 MiB 행 묶음으로 복사합니다. 복사 뒤 `.partial`에 남은 원본은 run_scenario가 성공 후 지웁니다.
- sha256은 HDF5 컨테이너 바이트가 아니라 데이터셋의 C 순서 데이터 바이트에 대해 구합니다. 그래서 같은 배열이면 npy 실행과 해시가 같습니다.
- metadata의 산출물·platform 항목에 `dataset`을 추가했습니다(선택 필드 추가, 기존 npy 항목은 그대로).
- 평가(IF-08)와 기록 후 대조(UF-07-05)는 `load_product_array`로 두 형식을 같은 방식으로 읽습니다.

시험은 먼저 쓰고 실패를 확인한 뒤 구현했습니다(단위 시험은 import 오류, 통합 시험 2건 실패).
- `tests/unit/test_product_hdf5.py` 7건
- `tests/integration/test_hdf5_output_integration.py` 2건: 같은 설정의 npy 실행과 데이터 바이트·해시·평가 지표가 같습니다.

**Beyonce 규칙:** 설치 때문에 SKIP이 될 시험 두 개를 고쳐 계속 실행되게 했습니다. "미설치 시 거부" 경로는 `sys.modules`에 None을 넣어 미설치를 흉내 냅니다.
- `test_finufft_engine_unavailable_rejected`
- `test_write_arrays_cleanup_on_failure`의 h5py 미설치 분기

## Summary

| Gate | Result | Issues |
|------|--------|--------|
| Gate 1 — Implementation / Runtime | **PASS** | 0 |
| Gate 2 — Document-to-Test-Plan    | **PASS (WARN 1)** | 커버리지 90% 미만 모듈 1개(`evaluation/evaluate.py` 88%, IF-acceptance라 90% 대상 아님) |
| Gate 3 — Evidence Pack            | **PASS** | 0. 2026-12-04의 WARN(FINUFFT 증적 없음)이 해소됨 |

Overall: **PASS**. 제외 경로가 없습니다.

## 실행한 검사

| 검사 | 결과 | 증적 (`evidence_pack/validation/`) |
|---|---|---|
| `validate_uf_design.py rd/uf.md` | 72 UF 통과 | — |
| `validate_test_paths.py --root . --strict` | 선언 279건: OK 279 / MISSING 0 / GHOST_FUNC 0 | `test_paths_strict_20261205.txt` |
| 공통 데이터형 필드 검사 | 17/17 일치(공통 형 변경 없음) | `contract_fields_20261205.txt` |
| 런타임 스모크(CPU, GPU forbid) | 둘 다 PASS | `runtime_smoke_20261205.txt` |
| 전체 시험 `pytest tests --cov=radarsim` | **242 passed, 0 skipped**, 0 failed, 385 s, 라인 커버리지 95% | `pytest_full_20261205.log`, `junit_full_20261205.xml`, `coverage_full_20261205.json`, `coverage_by_module_20261205.txt` |
| UF별 증적 대응 | **72 PASS**(UF-local 57, guard-rail+chain 9, IF-acceptance 6), PASS* 0 | `uf_evidence_20261205.txt` |
| REQ별 증적 대응 | 19/19 PASS | `req_evidence_20261205.txt` |

**커버리지 변화:** `products/metadata.py` 88% → 91%, `signal/synth_impulse_fft.py` 100%.

## 남은 사항

- cuFINUFFT(GPU에서 engine=finufft)는 설치하지 않았습니다. GPU 백엔드에서 finufft 엔진을 고르면 `engine_unavailable`로 거부합니다. 필요하면 설치 승인을 받아 추가합니다.
- `rd/assumptions_and_constraints.md` 9행의 시간 상한 문장은 2026-12-04 보고서와 같이 그대로 둡니다(피어 세션 소유).
