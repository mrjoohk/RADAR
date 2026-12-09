# UF Implementation Report — irsim P0 6차 (IF-09 산출물, IF-11 실행 조정)

Date: 2026-12-10
Design: `rd/ir/uf.md` IF-09, IF-11, Gate G2 PASS
Code: `src/irsim/products/writer.py`, `src/irsim/runner/run.py`, `src/irsim/schemas/metadata.schema.json`, `src/irsim/types.py`(FrameProducts, IrFileEntry, IrProductBundle, IrRunResult), `pyproject.toml`(irsim 스키마 package-data 등록)
Test run: `python -m pytest tests/ir -q --cov=irsim` → 127 passed(GPU 시험 4개 실제 장치에서 실행, 느린 시험 3개 포함, 128 s), irsim 라인 커버리지 96 %

시험은 구현과 같은 차례에 썼습니다. 먼저 실행해 실패를 확인하는 RED 단계는 거치지 않았습니다.

## Implementation Status

| UF-ID | Function | Status | Tests | Notes |
|---|---|:---:|---|---|
| UF-09-01 | `irsim.products.writer.init_partial_output` | IMPLEMENTED | 이름 목록, 남은 .partial 정리, 비어 있지 않은 출력 거부 | 작업 폴더는 `<output_dir>.partial`, 배열은 radarsim ArrayStore 메모리 사상 |
| UF-09-02 | `write_frame`, `write_dead` | IMPLEMENTED | 행 기록, 재기록·범위·형상·dtype 거부 | |
| UF-09-03 | `build_metadata` | IMPLEMENTED | 추적성 2(모듈 집합 고정 비교, UNVALIDATED_MATERIAL) | 식 ID는 모듈별 `EQUATIONS` 표 |
| UF-09-04 | `validate_ir_metadata` | IMPLEMENTED | 수락·거부 5·스키마 없음 | radarsim 검사기 재사용(jsonschema 미설치라 radarsim 부분 구현 검사기 사용) |
| UF-09-05 | `finalize_products`, `write_ir_arrays` | IMPLEMENTED | 쓰기 실패 흉내, 스키마 실패, 형식 오류 → .partial 삭제 | |
| UF-11-01 | `irsim.runner.run.make_rng_streams` | IMPLEMENTED | 프레임 수 무관, 흐름 분리, seed 오류 | |
| UF-11-02 | `select_ir_backend` | IMPLEMENTED | 가짜 장치 확인으로 4가지 정책 | |
| UF-11-03 | `input_hash_and_version` | IMPLEMENTED | 해시·버전·형식 오류 | |
| UF-11-04 | `run_frame` | IMPLEMENTED | 문맥 불변, 같은 입력 같은 결과 | |
| UF-11-05 | `run_ir_scenario` | IMPLEMENTED | E2E·통합 | P1(thermal 절)은 IrSimError("p1_not_implemented") |
| UF-11-06 | `run_benchmark` | IMPLEMENTED | 필드·판정 null·한계 있을 때 판정 | 한계값은 Q-06 확정 전이라 None |

## 수락 기준 결과

| 기준 | 결과 |
|---|---|
| REQ-001 위반 10종(공개 API) | 10건 모두 key·violated_rule 일치, 출력 폴더 없음 |
| REQ-010 프레임 수 4 vs 8 | 처음 4프레임 DN·불량 화소 지도 비트 동일 |
| REQ-010 NETD E2E(LW0, 공개 API) | ±5 % 안 |
| REQ-010 1000 K 포화 | 표적 화소 포화, dn = 2^14 − 1, 경고 1회 |
| REQ-011 3프레임 실행 | 스키마 통과, 기록 sha256 = 파일, npy와 HDF5 배열 비트 동일 |
| REQ-011 쓰기 실패 흉내 | ProductError, 완성 metadata.json 없음, .partial 삭제 |
| REQ-018 CPU 두 번 실행 | 모든 배열 해시 동일 |
| REQ-018 seed만 다름 | signal_ideal 비트 동일, 잡음 잔차 상관 < 0.05 |
| REQ-018 CPU vs GPU | radiance_ap·signal_ideal 상대 ≤ 1e-6, dn ±1 DN, 다른 화소 비율 ≤ 1e-4 |
| REQ-020 추적성(P0 table 실행) | model_assumptions 모듈 집합이 고정 기대 목록과 정확히 같음, 열 모델 없음, 쓰인 소재만 기록 |

## 성능 관찰 (REQ-019는 Q-06 미정이라 판정 없음)

GEOM-IR0, MW0 640 × 512, s = 4, 3프레임, 정육면체 1개:

| 백엔드 | 전체 | 렌더링 | 복사 | 센서 |
|---|---|---|---|---|
| CPU | 98.7 s | 2.7 s | 87.8 s | 7.9 s |
| GPU | 102.5 s | 4.2 s | 89.3 s | 8.1 s |

복사 계산(표본 540만 개 × 분광 201점)이 89 %를 차지합니다. IF-07 분광 적분의 GPU 경로(설계상 GPU 단계)는 아직 구현하지 않아 GPU를 골라도 이 단계는 CPU에서 돕니다.

## 설계와 다르게 정한 점

- 포화 경고 PIXELS_SATURATED는 프레임별로 모아 실행당 1회(화소·프레임 수와 비율)로 남깁니다. 다른 프레임 경고도 같은 코드는 한 번만 남깁니다.
- metadata에 `seed`, `phase`, `radiometry_mode`, `timing_s`, `diagnostics`(렌더·검출기 진단값 합계), `projection.up_ref`, `projection.supersample`, `projection.margin_px`를 더했습니다.
- `run_ir_scenario(..., device_probe=)` 인자를 시험용으로 열었습니다(기본은 radarsim `probe_gpu`).
- `benchmark=True`는 실행 metadata의 단계 시간을 benchmark.json에 옮기는 간이 기록입니다. 반복·중앙값 측정은 `run_benchmark`입니다.

## Action Items

- [ ] IF-07 분광 적분 GPU 경로(성능 89 % 지점)
- [ ] IF-10 나머지: UF-10-05 투영 오차, UF-10-06 태양 판정, UF-10-08 ~ 10(10은 metrics.json 조립)
- [ ] P1: IF-05 열 모델, UF-02-07/10, UF-04-10/11, UF-07-05
- [ ] REQ-016 일주기 E2E(`test_diurnal_sequence_e2e.py`)는 P1 범위라 미작성
