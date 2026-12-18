# UF Chain Validation Report — P1-5 구현 후 3-Gate 검증

- Project:   RADAR 고충실도 모의 모델 (항공기 SAR, P0 + P1-3 + P1-2 + P1-1 + P1-4 + P1-5 체적·수면 산란)
- Date:      2026-12-18
- Commit:    기준 커밋 71d57ab 뒤의 작업 트리입니다(이 검증에서 고친 것은 아직 커밋하지 않음).
- Validator: uf-chain-validator(공유 스킬)와 프로젝트 검사 스크립트(`evidence_pack/validation/`)
- Scope:     UF 159개(P1-5 신규 14, 개정 25 포함), IF-01 .. IF-12, REQ 49개. `tests/ir`, `src/irsim`은 다른 세션의 작업이라 뺐습니다.
- 이전 판정: `uf_chain_validation_post_impl_20261216.md`(P1-4 범위 145 UF, PASS). P1-5 구현 뒤 첫 검증입니다.

## Summary

| Gate | Result | Issues |
|---|---|---|
| Gate 1 — Implementation / Runtime | **PASS** | 검토 지적 21건(20항목): FAIL 3건과 WARN·INFO 11항목을 코드로 고침, 5항목은 문서로 정리, 1항목은 설계 질문으로 남김(A11) |
| Gate 2 — Document-to-Test-Plan    | **PASS** | 0. 새 시험 15개 함수(17건)를 해당 UF에 선언. UF-local 모듈은 모두 90 % 이상 |
| Gate 3 — Evidence Pack            | **PASS** | 0. 건너뛴 시험 없음 |

Overall: **PASS**. 다시 실행하지 않은 것과 남은 설계 질문은 "남은 사항"에 적었습니다.

## 실행한 검사

| 검사 | 결과 | 증적 (`evidence_pack/validation/`) |
|---|---|---|
| `validate_requirements.py` / `validate_if_design.py` / `validate_uf_design.py` | REQ 49 / IF 12·UF 159 / UF 159 통과 | — |
| `validate_test_paths.py --root . --strict` | 선언 848건: OK 848 / PLANNED 0 / MISSING 0 / GHOST_FUNC 0 | `test_paths_strict_20261218.txt` |
| `validate_uf_views.py --root .` | SKIP(선택 보기 없음, 요구되지 않음) | — |
| 공통 데이터형 필드 검사 | 51행, 실패 0(LandCover 11/11). 검사기가 `geo.landcover`를 찾지 않던 것을 고침. VolumeSpec은 클래스가 아니라 정규화된 config 하위 사전이라 SKIP(`rd/if_list.md`에 적음) | `check_contract_fields.py`, `contract_fields_20261218.txt` |
| UF → 코드 대응(P1-5 신규 14, 개정 25) | 39/39 존재 | `check_p15_uf_code_map.py`, `p15_uf_code_map_20261218.txt` |
| 소유자 선언 대조 | 159/159 일치. UF-local 135 / guard-rail+chain 14 / IF-acceptance 10 | `check_ownership.py`, `ownership_20261218.txt` |
| 런타임 스모크 P1-5(이번에 추가, 아래) | CPU, GPU×2 PASS(장면 A·B) | `runtime_smoke_p15.py`, `runtime_smoke_p15_20261218.txt` |
| 전체 시험 a: GEOREG0 세 파일을 뺀 전부(`coverage run`, 별도 프로세스 포함) | **849 passed, 0 skipped, 0 failed**, 3시간 2분 | `pytest_3gate_20261218a.log`, `junit_3gate_20261218a.xml` |
| 전체 시험 b: GEOREG0 세 파일(토지 피복 E2E, P1-5 회귀, geo 장면 E2E) | **9 passed, 0 skipped, 0 failed**, 5시간 32분 | `pytest_3gate_20261218b.log`, `junit_3gate_20261218b.xml` |
| 라인 커버리지(a + b 합침) | 96 %(12,781줄 중 472줄 미실행). 90 % 미만 모듈 없음(최저 `evaluation/evaluate.py` 90 %) | `coverage_full_20261218.json`, `coverage_by_module_20261218.txt` |
| UF별 증적 대응(a + b junit 합침) | **159 PASS**(UF-local 135, guard-rail+chain 14, IF-acceptance 10) | `uf_evidence_20261218.txt` |
| REQ별 증적 대응 | 49/49 PASS | `req_evidence_20261218.txt` |
| 검토 지적 처분표 | 20항목 처분, 고친 것마다 71d57ab에서 실패하고 지금 통과하는 시험 | `p15_review_disposition_20261218.md` |

증적 스크립트는 junit 파일 하나를 받으므로 a와 b를 합친 파일(세션 임시 폴더)로 돌렸습니다. 두 원본 junit은 위 경로에 있습니다.

## Gate 1 Findings

uf.md의 P1-5 블록(신규 14, 개정 25)을 코드와 대조했습니다. 무맥락 검토자 두 명(읽기 전용)이 나눠 보았습니다. A는 config·장면 쪽(IF-01, 02, 03, 10, 11, 12), B는 신호·평가·산출물·실행기(IF-04, 07, 08, 09)를 맡았습니다. 지적마다 이 세션에서 재현한 뒤에만 채택했습니다. 고친 것마다 시험을 먼저 썼고, 바뀐 `src/radarsim` 파일만 되돌린 71d57ab 코드에서 실패함을 확인했습니다. 전체 처분은 `evidence_pack/validation/p15_review_disposition_20261218.md`에 있습니다.

| 위치 | Status | 문제 | 수정 (적용함) |
|---|:---:|---|---|
| `geo/landcover.py`, `geo/scene.py`, `scene_volume.py` (UF-11-07, 01-12, 03-27, 12-05) | FAIL→FIXED | 지형 메시는 영역 정사각형 밖까지 뻗는데, 토지 피복은 정사각형 안에서만 검사했습니다. 그래서 밖의 nodata는 SceneError가 되었고, 정사각형만 덮는 래스터는 잡히지 않은 ValueError를 냈습니다. 밖에만 있는 체적 분류는 채널 규칙을 건너뛰어, 체적 행 없이 수관 감쇠만 받은 행을 만들었습니다. | `check_terrain_vertices`가 지형 꼭짓점마다 범위·nodata·분류표를 검사하고 꼭짓점 분류를 `codes_in_region`에 합칩니다. UF-03-27은 검사한 분류 밖의 행 분류에 SceneError를 냅니다. GEOREG0는 꼭짓점·행 분류가 영역 분류와 같아 산출물이 그대로입니다. |
| `trajectory.py` (UF-02-05) | FAIL→FIXED | 실제 궤적의 입사각 재검사가 kind volume 표적의 지면을 건너뛰었습니다. | 펼친 지면을 검사합니다(키 `scene.targets[i].ground.scattering`). |
| `config/volume.py` (UF-01-12) | FAIL→FIXED | 체적 겹침 규칙이 3D 다각형으로 준 분포 면을 보지 않았습니다. | 모든 면 다각형의 xy 투영으로 판정합니다. |
| `raytracing/mixed.py`, `scene.py` (UF-10-09) | WARN→FIXED | 토지 피복의 물 행이 2차 이상 혼합 경로에 Bragg 모델 없이 0 dB sigma0 행으로 들어갔습니다. 함께 찾은 것: geo 기록이 체적 행이 있을 때만 토지 피복 기록을 실었습니다. | 물 분류마다 bragg_wind 모델과 물 재질을 가진 면을 따로 만듭니다. geo 기록은 토지 피복이 있으면 늘 싣습니다. |
| `config/volume.py` (UF-01-12, UF-01-02) | WARN/INFO→FIXED | 토지 피복 오류 키에 표적 경로가 없었습니다(A5). 정수가 아닌 분류 키는 잘렸습니다(10.7 → 10, A12). 물 매개변수 없는 물 분류는 검증을 통과하고 장면에서 실패했습니다(F-09). | 키 `scene.targets[i].land_cover.classes.<code>`를 씁니다. 분류 키는 정수나 십진 숫자 문자열만 받고, 아니면 type_mismatch입니다. 물 분류에 `material.water`가 없으면 missing_required입니다. |
| `products/metadata.py`, `scene.py` (UF-07-01) | WARN→FIXED | 체적·수관 행이 없는 토지 피복 실행은 토지 피복 가정 문장을 잃고 단일 재질 지면 문장(P1-A34)을 남겼습니다. 물 분류에는 Bragg 문장이 없었습니다(F-01). | 토지 피복을 쓰면 늘 `land_cover` 표시를 하고, 새 `land_cover_water` 표시와 문장(P1-A42, P1-A43)을 둡니다. |
| `evaluation/volume_eval.py` (UF-08-41, 08-42) | WARN→FIXED | 수면 지표가 예측이 NaN인 화소까지 평균했습니다(F-02, 지금은 검증이 그런 면을 막아 잠재 결함). 분류 불일치는 판정 화소에서만 검사했습니다(F-04). 거리 침식 여유는 중앙 입사각의 h_v·cot을 썼습니다(F-05). 정답 지도의 방위 기울기는 거리 기울기와 같은 결상 이동으로 환산해야 했습니다(F-07). | NaN 화소를 양쪽 평균에서 빼고 `n_nan_excluded`로 기록합니다. 재질 4인 모든 화소에서 분류를 검사하고, 사유 문구는 "too few vegetation pixels: 0 < 1000"입니다. 여유는 식생 화소의 h_v·cot θ_i 최댓값입니다. s_a = g_a / (1 + g_r cot θ_i)입니다. |
| `evaluation/volume_pred.py` (UF-08-40) | INFO→FIXED | RVoG 닫힌 식이 아주 작은 κ에서 정밀도를 잃었습니다(F-08). | expm1을 씁니다. |
| `scattering/volume.py`, `scattering/wind_sea.py` (UF-03-24, 03-25) | INFO→FIXED | 오류 상세에 위치가 없었습니다(A10). | 첫 오류 원소의 색인과 위치를 적습니다. |

**문서 정리(모두 "3-Gate(2026-12-18)" 표시):** 코드가 옳고 문서가 달랐던 곳입니다.
- 규칙은 표적 순서가 아니라 단계별로 돕니다(A4, UF-01-12).
- 체적 스트림은 삼각형·분류별로 부릅니다. κ·γ⁰·밀도가 분류마다 다르기 때문입니다(A6, UF-03-27).
- 난수 순서와 위치 변환은 구현 순서로 고쳐 적었습니다(A7, UF-03-25).
- 오류형은 프로젝트 오류 클래스(SignalError, EvaluationError)입니다(A8·F-03, UF-03-26, 04-17, 08-39 ~ 41).
- 체적 영역 예측은 지면 항을 포함하는 식입니다(F-06, UF-08-30).
- `rd/if_list.md`의 VolumeSpec은 config 단위의 정규화된 하위 사전입니다.
- 새 시험은 UF-11-07, 03-27, 10-09, 01-12, 02-05, 08-42, 08-40, 08-41, 07-01, 03-05의 Unit Verification에 선언했습니다.

**런타임 스모크 P1-5(`runtime_smoke_p15.py`):**
- 장면 A(합성): 상자 건물, 수관 둘(앞·뒤), Bragg 바다, VV, max_order 2. CPU 대비 GPU 최대 |ΔSLC|/max|SLC| = 1.42·10⁻⁸이고 GPU 두 실행은 비트 동일합니다. 경고는 허용된 DIELECTRIC_EXTRAPOLATED뿐입니다. 체적 지표는 뒤 수관 −0.25 dB, 앞 수관 +2.29 dB, 수면 0.1 dB입니다. 앞 수관 값은 벽 layover가 겹친 결과라 참고값입니다(수락 장면이 아님).
- 장면 B(geo): 기울어진 DEM, 분류 10/50/80, HV, 정답 지도. CPU 대비 GPU 8.43·10⁻¹⁰, GPU 두 실행 비트 동일, 정답 지도 일곱 종이 모든 실행에서 같습니다. 재질 0 ~ 5가 모두 나오고 vegetation_consistency는 −0.17 dB(6,236 화소)입니다. 물이 있어도 HV 결과가 같은 것은 1차 Bragg의 HV가 0이기 때문입니다(Elfouhaily SPM 규약).

**GEOREG0 수치:** 산출물(SLC·정답 지도)은 그대로이고 식생 지표만 F-05·F-07로 조금 바뀌었습니다. −0.508 dB(12,703 화소)에서 −0.513 dB(12,576 화소)가 되었습니다(수락 ±1 dB, ≥ 10³ 화소). 식생 비율 판정은 22.87 % 대 23.19 %로 같습니다(Q-55). 회귀 16종과 land_cover 없는 GEOREG0 해시는 변경 전 기록과 같습니다(`test_configs_without_p15_keys_match_recorded_hashes`). `reports/impl/uf_impl_report_20261217_p15.md`에 새 수치를 덧붙였습니다.

**사슬 연속성:** 통합·E2E 시험이 모두 통과했습니다. 경계 변경은 오류 키·사유 문구, 선택 기록 필드(`n_nan_excluded`), metadata 표시 `land_cover_water` 추가뿐입니다. 수정 파일의 줄바꿈 형식은 모두 그대로입니다. 이번 검증 중 CRLF로 바뀐 `rd/if_list.md`와 줄바꿈이 섞여 커밋된 `tests/p15_support.py`는 LF로 되돌렸습니다.

## Gate 2 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| 소유자 선언 | PASS | 159/159 선언, uf.md와 if_decomposition.md 불일치 0 |
| 시험 경로 존재 | PASS | 848/848. 새 시험 15개 함수(매개변수 포함 17건)를 해당 UF의 Verification Plan에 선언 |
| UF-local 커버리지 ≥ 90 % | PASS | P1-5 모듈: `config/volume.py` 94 %, `geo/landcover.py` 92 %, `scattering/volume.py` 96 %, `scattering/wind_sea.py` 100 %, `scene_volume.py` 97 %, `evaluation/volume_pred.py` 93 %, `evaluation/volume_eval.py` 98 %, `raytracing/mixed.py` 98 %, `trajectory.py` 96 %, `products/metadata.py` 93 %. 전체 최저는 `evaluation/evaluate.py` 90 % |
| 벤치마크 실행기(UF-09-08) | PASS | `raytracing_benchmark.py` 100 %(별도 프로세스 커버리지 설정 사용) |
| Beyonce 규칙 | PASS | 시험을 지우거나 약하게 바꾸지 않았습니다. 바뀐 동작(오류 키, 사유 문구, 침식 여유, 방위 기울기)은 시험도 함께 바꾸거나 더했습니다 |
| 시험 이름 품질 | PASS | 새 시험은 동작과 조건을 이름에 씁니다(예: `test_range_margin_uses_each_pixels_incidence`) |

## Gate 3 Findings

| 항목 | Status | 내용 |
|---|:---:|---|
| UF-local·사슬 증적 | PASS | **159 PASS**(UF-local 135, guard-rail+chain 14, IF-acceptance 10), junit에 통과 기록이 있습니다 |
| REQ 증적 | PASS | 49/49 PASS. P1-5 수락 실측값은 `reports/impl/uf_impl_report_20261217_p15.md`와 `evidence_pack/p1_volume/`에 있습니다 |
| 건너뛴 시험 | PASS | 0건(a 849, b 9) |
| 증적 시점 | PASS | 두 실행 모두 소스와 시험의 마지막 수정 뒤에 시작했습니다. 그 뒤에는 문서와 보고서만 바뀌었습니다 |
| 선택 보기(uf_split) | SKIP | 없음, 요구되지 않음 |

시험이 다시 쓴 기록 중 P1-5 결과는 남겼습니다. `evidence_pack/p1_volume/georeg0/land_cover_run.json`(식생 지표), `evidence_pack/p1_volume/water/water0_sigma0.json`(`n_nan_excluded` 추가), `reports/performance/p1_volume_georeg0.json`입니다. 시간 필드만 바뀐 `block_error.json`, `georeg0_class_shares.json`, P1-4 기록 `p1_geo_georeg0.json`은 되돌렸습니다. `reports/performance/p1_raytracing_urban0.json`과 `evidence_pack/p1_raytracing/urban0/equivalence.json`은 이 검증 전부터 바뀐 채였으므로 손대지 않았습니다.

## 남은 사항

- **A11(설계 질문, 미해결):** 토지 피복 수관 꼭대기는 수신 창의 장면 영역(UF-01-03)에 들어가지 않습니다. 명세가 kind volume 표적만 나열하기 때문입니다. GEOREG0 수관(≤ 24 m)은 창 안쪽 깊이 있어 영향이 없습니다. 높은 수관이 영역 가장자리에 있는 장면이라면 반영 여부를 정해야 합니다.
- **GEOREG0 본 실행의 산출물 해시는 land_cover 실행에 대해 기록하지 않습니다.** 이번 수정 중 그 산출물에 닿을 수 있는 것은 꼭짓점 분류 검사(A1)와 혼합 경로의 물 면(A9)입니다. GEOREG0는 꼭짓점 분류가 영역 분류와 같고 물이 없으며 max_order 1이라 바뀌지 않습니다. 시험 b의 토지 피복 E2E는 새 코드로 다시 돌아 통과했습니다.
- P1-5 가정 P1-A38 ~ P1-A47은 Unvalidated입니다.
