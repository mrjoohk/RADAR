# UF Chain Validation Report — P1-4 구현 후 3-Gate 검증

- Project:   RADAR 고충실도 모의 모델 (항공기 SAR, P0 + P1-3 + P1-2 + P1-1 + P1-4 장면 정답 데이터)
- Date:      2026-12-16
- Commit:    기준 커밋 81cf4d1 뒤의 작업 트리입니다(이 검증에서 고친 것은 아직 커밋하지 않음).
- Validator: uf-chain-validator(공유 스킬)와 프로젝트 검사 스크립트(`evidence_pack/validation/`)
- Scope:     UF 145개(P1-4 신규 13, 개정 14 포함), IF-01 .. IF-12, REQ 42개. `tests/ir`, `src/irsim`은 다른 세션의 작업이라 뺐습니다.
- 이전 판정: `uf_chain_validation_post_impl_20261211.md`(P1-1 범위 132 UF, PASS). P1-4 구현 뒤 첫 검증입니다.

## Summary

| Gate | Result | Issues |
|---|---|---|
| Gate 1 — Implementation / Runtime | **PASS** | 결함 10건 발견, 모두 고침. 문서 불일치를 바로잡음. WARN 3건은 설계대로 둠 |
| Gate 2 — Document-to-Test-Plan    | **PASS** | 소유자 불일치 1건(P0부터 있던 것), 커버리지 미달 모듈 2개를 고침. 벤치마크 실행기 커버리지는 WARN |
| Gate 3 — Evidence Pack            | **PASS** | 0. 건너뛴 시험 없음 |

Overall: **PASS**. 다시 실행하지 않은 것은 "남은 사항"에 적었습니다.

## 실행한 검사

| 검사 | 결과 | 증적 (`evidence_pack/validation/`) |
|---|---|---|
| `validate_requirements.py` / `validate_if_design.py` / `validate_uf_design.py` | REQ 42 / IF 12·UF 145 / UF 145 통과 | — |
| `validate_test_paths.py --root . --strict` | 선언 749건: OK 749 / PLANNED 0 / MISSING 0 / GHOST_FUNC 0 | `test_paths_strict_20261216.txt` |
| `validate_uf_views.py --root .` | SKIP(선택 보기 없음, 요구되지 않음) | — |
| 공통 데이터형 필드 검사 | 46/46 일치(TruthMaps 10/10, omitted_targets 추가 뒤 다시 실행) | `contract_fields_20261216.txt` |
| UF → 코드 대응(P1-4 신규 13, 개정 14) | 27/27 존재 | `check_p14_uf_code_map.py`, `p14_uf_code_map_20261216.txt` |
| 소유자 선언 대조(이번에 스크립트로 만듦) | 145/145 일치(고친 뒤). UF-local 122 / guard-rail+chain 13 / IF-acceptance 10 | `check_ownership.py`, `ownership_20261216.txt` |
| 런타임 스모크 P1-4(이번에 추가, 아래) | CPU, GPU×2 PASS | `runtime_smoke_p14.py`, `runtime_smoke_p14_20261216.txt` |
| 고친 코드의 GEOREG0 정답 지도 불변 | 정답 지도 5종과 truth_consistency가 81cf4d1 코드와 같음 | `check_p14_fix_invariance.py`, `p14_fix_invariance_20261216.txt` |
| 전체 시험 `coverage run -m pytest tests --ignore=tests/ir` | **763 passed, 0 skipped, 0 failed**, 3826 s(GPU 호스트). 같은 날 커버리지 없이 돈 752건 실행(95분)보다 빨라, 그때 늘어난 30분은 이 코드 때문이 아닌 것으로 봅니다 | `pytest_3gate_20261216.log`, `junit_3gate_20261216.xml` |
| 라인 커버리지 | 96%(11,350줄 중 430줄 미실행). 90% 미만은 `raytracing_benchmark.py` 하나(아래 WARN) | `coverage_full_20261216.json`, `coverage_by_module_20261216.txt` |
| UF별 증적 대응 | **145 PASS**(UF-local 122, guard-rail+chain 13, IF-acceptance 10), junit에 통과 기록이 있습니다 | `uf_evidence_20261216.txt` |
| REQ별 증적 대응 | 42/42 PASS | `req_evidence_20261216.txt` |
| P0·P1-3 GPU 회귀(전체 시험 안) | 11/11 일치(2026-12-16 새 드라이버 기록) | `evidence_pack/p1_scene/p13_regression_gpu_20261216.txt` |

`junit_full_20261216.xml`(752건)은 커밋 81cf4d1에 들어간 구현 보고서의 증적이라 그대로 두고, 이번 실행은 `junit_3gate_20261216.xml`로 남겼습니다.

## Gate 1 Findings

uf.md의 IF-11·IF-12 블록과 개정 블록(계약, Edge Case)을 코드와 대조했습니다. 무맥락 검토자 두 명(읽기 전용)이 IF-11과 IF-12를 나눠 보았고, 지적마다 작은 탐침으로 재현한 뒤에만 채택했습니다. 고친 것마다 시험을 먼저 쓰고 실패를 확인했습니다.

| 위치 | Status | 문제 | 수정 (적용함) |
|---|:---:|---|---|
| `config/geo.py` (UF-01-02) | FAIL→FIXED | geo 표적의 dem·buildings·region·height_rule에 모르는 키, 빠진 필수 키, 사전이 아닌 값을 주면 모두 상위 키의 type_mismatch였습니다. Edge Case는 키마다 unknown_key / missing_required / type_mismatch입니다. | `_sub_keys`로 하위 키를 판정하고, file·table의 문자열 형도 따로 검사합니다. |
| `geo/readers.py` (UF-11-01, UF-11-02) | FAIL→FIXED | 화소 자료가 잘린 GeoTIFF는 OSError가 그대로 나갔고(Pillow가 화소를 늦게 읽어 `np.asarray`에서 남), `gpkg_geometry_columns` 행이 없는 GeoPackage는 TypeError였습니다. 고리가 0개인 Polygon은 고리 없는 부분 하나로 읽었습니다. | 잘린 화소는 source_unreadable, 형상 열 없음은 `buildings.file` unsupported_format입니다. 고리가 0개인 Polygon은 부분 0개(빈 형상)로 읽습니다. |
| `geo/buildings.py` (UF-11-06) | FAIL→FIXED | 빈 고리나 비유한 꼭짓점이 있는 행에서 예외가 나 장면 전체가 실패했습니다. 계약은 건물 문제를 BuildingRecord.reason으로 남기고 빼는 것입니다. | "empty polygon", "non-finite vertex" 사유로 뺍니다. |
| `geo/buildings.py` (UF-11-05) | FAIL→FIXED | 층수 문자열에 ASCII가 아닌 숫자(예: 위첨자 ²)가 있으면 `str.isdigit`을 통과한 뒤 int 변환에서 ValueError가 났습니다. | ASCII 숫자만 받고, 아니면 사유와 함께 다음 규칙(기본 층수)으로 넘어갑니다. |
| `geo/scene.py` (UF-11-07) | WARN→FIXED | 지형 메시를 건물 없이 한 번 만들고 버린 뒤 다시 만들었습니다(결과는 같고 시간만 낭비). | 덮개(정리한 건물 윤곽)를 먼저 구하고 지형을 한 번 만듭니다. |
| `truth/maps.py` (UF-12-01) | FAIL→FIXED | 영역이 궤적을 넘어 반대쪽까지 펼쳐지면, 지형 위 점의 영 도플러 근을 궤적 반대쪽에서도 받아 정답 지도에 섞었습니다. | 관측 쪽 근만 받습니다. |
| `truth/maps.py` (UF-12-01) | FAIL→FIXED | 격자 좌표가 유한하지 않아도 검사 없이 계산했습니다. | TruthMapError("geometry")입니다. |
| `types.py`, `runner/core.py`, 스키마 (UF-12-04) | FAIL→FIXED | geo 표적과 함께 둔 점·면 표적은 정답 지도에 들어가지 않는데, 그 사실이 어디에도 기록되지 않았습니다. | TruthMaps와 metadata.truth_maps에 `omitted_targets`(선택 필드)를 더했습니다. |
| `runner/core.py` (UF-09-05) | FAIL→FIXED | 실패한 실행을 정리할 때 정답 지도와 slc_subaperture 배열 파일을 지우지 않았습니다. | products.metadata의 ARRAY_NAMES를 모두 지웁니다. |
| `evaluation/truth_eval.py` (UF-08-38) | FAIL→FIXED | 침식 반경을 궤적이 x축 방향이라고 가정하고 정했습니다. 궤적이 기울면 방위·거리 해상도가 바뀌어 들어갑니다. | 궤적 방향에 투영한 반경 ceil(2·w/Δ)를 씁니다(축 방향 궤적은 값이 같음). |

**문서 바로잡음(모두 "(3-Gate 2026-12-16)" 표시):** 코드가 옳고 문서가 달랐던 곳입니다.
- `rd/uf.md`: UF-01-02(height_rule 기본값은 IF-11이 합침, 하위 키 오류 종류), UF-01-11(규칙 실행 순서), UF-01-09·UF-11-04·UF-11-06(MeshSource 삼각형은 int64), UF-11-06(제외 사유), UF-11-07(덮개 먼저 한 번 만듦), UF-12-01(1e-6 m 반올림 중복 제거, 관측 쪽 근, 궤적 수평 투영, 비유한 격자), UF-12-03(spacing_m 입력 없음, 반 화소 간격), UF-12-04(omitted_targets), UF-08-38(az_dir, 투영 반경), UF-03-05(면 이름 `<geo id>:ground`), UF-09-05(정리 범위).
- `rd/if_list.md`: `<geo id>:ground`, layover 표본 간격, 중심점 정의, TruthMaps 행(track_dir 수평 단위 벡터, omitted_targets), IF-07 metadata.truth_maps.
- `rd/if_decomposition.md`: UF-03-05 이름, UF-12-03 입력.

**WARN, 설계대로 둠:**
- truth_consistency는 slc 산출물이 있을 때만 잽니다. slc가 없으면 P1-1 지표와 같이 "image" skipped("no slc product")로 기록됩니다.
- UF-12-01 중복 제거의 반올림 경계에 걸리는 점은 문구만 고쳤습니다(1e-6 m 반올림 뒤 같은 값끼리 하나).
- frame이 기본값이고 max_order도 없는 config는 frame 오류를 먼저 냅니다(UF-01-11 규칙 순서, 문서에 적음).

**런타임 스모크 P1-4(`runtime_smoke_p14.py`):** 기울어진 DEM 위에 건물 네 동을 둡니다(osm 높이 "12", 층수 "4"인 apartments, 기본값 house, 안뜰 구멍이 있는 9 m 건물). 점 형상 행 하나를 더하고 max_order 2로 slc, beta0_db, sigma0_db, truth_maps와 truth_consistency를 냅니다.
- 세 실행 모두 허용된 경고(MESH_FACE_GRAZING)만 냅니다. 높이 출처 세 종류, 구멍 1개, 점 행 제외 사유("unsupported geometry"), 정답 지도 범례와 `omitted_targets == []`를 확인했습니다.
- GPU 두 실행은 비트 동일하고, CPU 대비 최대 |ΔSLC|/max|SLC| = 7.1·10⁻⁸입니다(REQ-023 ≤ 10⁻⁴). 정답 지도는 세 실행이 모두 같습니다.
- 이 장면의 그림자 깊이는 −6.4 dB입니다. 정답 지도 결함이 아니라 영상 물리의 한계입니다. 그림자가 같은 거리에 있는 앞벽 이중 반사선(최대 +31.6 dB)의 방위 부엽 안에 있습니다(`p14_smoke_shadow_depth_probe.py`: max_order 1이면 +13.9 dB, 거리·방위 Taylor 창을 쓰면 max_order 2도 그림자 평균이 −6.7 → −17.3 dB). REQ-041의 GEOREG0 본 실행은 max_order 1(Q-46)이라 영향이 없습니다. 아래 "남은 사항"에 적었습니다.

**고친 코드의 GEOREG0 불변(`check_p14_fix_invariance.py`):** GEOREG0 GeoScene을 다시 만들고, 기록된 metadata로 격자를 다시 세워 정답 지도를 다시 계산했습니다. 고친 코드의 정답 지도는 81cf4d1 코드로 같은 방법으로 계산한 지도와 같습니다. truth_consistency도 같습니다(깊이 18.4197 dB, 그림자 11,858, 지면 192,855 화소). 지형 높이는 본 실행 지도와 534,306 화소 중 13개가 최대 9.5·10⁻⁷ m 다른데, 81cf4d1 코드에서도 똑같이 다르므로 metadata에서 격자를 다시 세울 때의 반올림입니다.

**사슬 연속성:** 통합·E2E 시험이 모두 통과했습니다. 경계 변경은 선택 필드 추가(omitted_targets)뿐입니다. 수정 파일의 줄바꿈 형식은 모두 그대로입니다.

## Gate 2 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| 소유자 선언 | FAIL→FIXED | 145개 모두 선언했습니다. 이번에 uf.md와 if_decomposition.md를 기계로 대조하는 `check_ownership.py`를 만들었고, UF-06-02 한 건이 달랐습니다(P0 설계부터). uf.md는 guard-rail+chain, if_decomposition.md는 IF-acceptance였습니다. 시험 계획(방어 시험 + 사슬 시험)이 uf.md와 맞으므로 if_decomposition.md를 고쳤습니다. |
| 시험 경로 존재 | PASS | 749/749. Gate 1 수정에 따른 새 시험 9건과 커버리지 보강 시험 2건을 해당 UF의 Verification Plan에 선언했습니다. |
| UF-local 커버리지 ≥ 90% | FAIL→FIXED | `config/geo.py` 87%, `geo/scene.py` 84%였습니다. id·file·table·size_m 형 오류, height_rule 범위·형 오류, geo 표적 두 개, 읽기 오류의 키 접두 시험을 더해 `config/geo.py` 99%, `geo/scene.py` 100%입니다. `config/geo.py`에 남은 158행은 같은 개수 검사가 UF-01-10 전에 먼저 걸려 config 검증으로는 닿지 않는 방어 줄입니다. |
| 벤치마크 실행기(UF-09-08) | WARN | `raytracing_benchmark.py` 75%입니다(2026-12-11 87%). 남은 줄은 별도 프로세스에서 도는 `_child`이고, P1-4에서 더한 geo 기록 부분도 거기 있어 커버리지에 잡히지 않습니다. 기록 필드는 `test_geo_record_name_and_fields`가 실제 실행으로 확인합니다. |
| Beyonce 규칙 | PASS | 시험을 지우거나 약하게 바꾸지 않았습니다. 바뀐 동작(하위 키 오류 종류)은 시험도 함께 바꿨습니다. |
| 시험 이름 품질 | PASS | 새 시험은 동작과 조건을 이름에 씁니다. |

## Gate 3 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| UF-local·사슬 증적 | PASS | **145 PASS**(UF-local 122, guard-rail+chain 13, IF-acceptance 10), junit에 통과 기록이 있습니다 |
| REQ 증적 | PASS | 42/42 PASS. P1-4 수락 실측값은 `reports/impl/uf_impl_report_20261214_p14_scene.md`와 `evidence_pack/p1_scene/`에 있습니다. |
| 건너뛴 시험 | PASS | 0건 |
| 증적 시점 | PASS | 전체 시험은 소스와 시험의 마지막 수정 뒤에 실행했습니다. 그 뒤에는 문서만 바뀌었습니다. |
| 선택 보기(uf_split) | SKIP | 없음, 요구되지 않음 |

## 남은 사항

- **GEOREG0 본 실행(CPU 74분, GPU 15분)은 다시 하지 않았습니다.** 고친 코드로 정답 지도와 truth_consistency를 다시 계산해 81cf4d1 결과와 같음을 보였고(위), SLC 경로(IF-03 ~ IF-05, IF-10)는 이번 수정이 건드리지 않았습니다.
- **P1-2·P1-1 CPU 회귀 장면은 다시 하지 않았습니다.** 이번 수정은 geo 표적, truth_maps 산출물, 실패 정리, truth_consistency 지표에서만 타는 코드입니다. 전체 시험 안의 P0·P1-3 GPU 회귀는 11/11 일치합니다.
- **스모크 장면의 그림자 깊이 −6.4 dB.** 강한 이중 반사선과 같은 거리에 있는 그림자는 방위 부엽으로 채워져 UF-08-38 지표(해상 셀 2개 침식)가 음수가 될 수 있습니다. 지표를 max_order 2 이상의 도심 장면에 쓰려면 Taylor 창을 쓰거나, 강한 산란체 근처를 그림자 표본에서 빼는 규칙이 필요합니다(설계 변경이라 하지 않음).
- `cupyx.scatter_add` 폐기 예정 경고가 계속 납니다(동작은 정상).
- P1-4 가정 P1-A30 ~ P1-A36은 Unvalidated입니다.
