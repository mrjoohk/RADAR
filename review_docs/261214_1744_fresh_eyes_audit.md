# Fresh-Eyes Audit — P1-4 요구사항(REQ-037 ~ REQ-042)과 가정·제약

- 일시: 2026-12-14 17:44 / 모드: A(설계 문서 자체 감사와 기존 계약 대조, P1-4 코드 없음) / 성격: 자문(advisory). 메인이 근거·필수 기준·권한·데이터 위험·범위로 처분했습니다.
- 감사자: 무맥락 서브에이전트 2기입니다. 매니페스트·루브릭·출력 형식만 전달했고, 세션 해석은 주입하지 않았습니다.
- 원 보고: `review_docs/261214_fresh_eyes_raw/worker_A.md`(식·출처·수치 재계산·실현 가능성), `review_docs/261214_fresh_eyes_raw/worker_B.md`(기존 계약 대조·실현 가능성)

## 0. 기계 검사 선행 결과 (Step 0.5)
- **graph_checks:** 미설정이라 실행하지 않았습니다(`graph/checks_config.json` 없음). KNOWN-OPEN 0 / NEW 0.
- **대신 돌린 프로젝트 검사**(감사 전과 수정 후 모두 실행, 감사자에게는 결과를 주지 않음):
  - `validate_requirements.py rd/requirements.md`: PASS(REQ 42개)
  - `validate_test_paths.py --strict`: 감사 전 MISSING 9(새 시험 경로에 표시 없음) → `(PLANNED P1-4)` 표시 뒤 OK 661 / PLANNED 9 / MISSING 0. 수정 후도 같음

## 1. 범위
| 에이전트 | 담당 | 파일 |
|---|---|---|
| A | P1-4 절의 기하·좌표 식, 외부 출처, 수치 재계산, 수락 수치의 실현 가능성 | rd/requirements.md(P1-4 절, REQ-042), rd/assumptions_and_constraints_p1.md P1-4 절, rd/problem_statement.md P1-4 절, rd/clarification_log.md Q-38 ~ Q-45, `reference/SAR/SAR_TERRAIN`의 원자료 4개(읽기 전용) |
| B | P1-4 절과 기존 REQ-001 ~ 036·P1-1 계약·config 규칙·metadata 스키마·산출물 계약의 모순, 실현 가능성 | 위 4개 + rd/if_list.md, src/radarsim/config/{schema,validate,mesh}.py, mesh.py, scene.py, types.py, errors.py, products/metadata.py, schemas/metadata.schema.json, evaluation/raytracing_eval.py |

- **커버리지 결손:** B는 rd/assumptions_and_constraints.md(P0)와 if_list.md 전문을 읽지 않았습니다(초점 밖). 두 감사자 모두 `data/radar_scene/`(아직 없음)을 읽지 못했습니다.

## 2. 이전 감사/대장 대조표 (필수)
| 구분 | 건수 | 목록 |
|---|---|---|
| RECURRING | 2 | F-169(판정 영역의 단위·범위 미정: P1-1 F-134·F-135와 같은 부류), F-179(metadata 계약 확장 미기재: P1-1 F-152와 같은 영역) |
| NEW | 21 | F-158 ~ F-168, F-170 ~ F-178, F-180 |
| RESOLVED | 0 | — |
- **재발률:** 2/23.
- **비교 범위와 한계:** `graph/edges.csv`의 F-001 ~ F-042(P1-2)와 F-127 ~ F-157(P1-1)과 대조했습니다. F-043 ~ F-126은 다른 하위 과제(IR 모의기) 감사라 비교하지 않았습니다. P1-4 문서는 오늘 처음 작성했습니다.

## 3. 통계
원 발견은 A 16건, B 19건, 합계 35건입니다. 같은 결함을 두 감사자가 보고한 12쌍(A-02/B-01, A-03/B-04, A-05/B-05, A-06/B-07, A-07/B-14, A-08/B-06, A-10/B-02, A-13/B-11, A-14/B-19, A-15/B-15, A-16/B-13, A-01 일부/B-12)을 병합해 ACCEPTED는 23건입니다. A-01의 주된 주장은 기각했습니다(§5).

| 축 \ 심각도 | CRITICAL | WARN | INFO |
|---|---|---|---|
| 오류 | 0 | 8 (F-159, F-160, F-161, F-162, F-163, F-166, F-175, F-176) | 4 (F-171, F-172, F-173, F-178) |
| 모호함 | 0 | 6 (F-158, F-164, F-165, F-169, F-174, F-177) | 5 (F-167, F-168, F-170, F-179, F-180) |
| 억지 | 0 | 0 | 0 |
| 환각 | 0 | 0 | 0 |

## 4. ACCEPTED

공통 채택 근거:
- **인용:** 모든 인용을 해당 file:line에서 직접 대조했고 A-01을 뺀 모두가 일치했습니다.
- **자료 주장:** 메인이 원자료로 확인했습니다.
  - `buildings_raw.gpkg`의 features 표는 `buildings`와 `buildings_raw__buildings` 둘이고, 차이는 `sar_h` 열 하나입니다.
  - height 없는 행 391, 그중 층수가 있는 행 12, 둘 다 없는 행 379입니다.
  - GEOREG0의 fid 289(OSM 높이 62 m) 꼭짓점 최대 E = 335280.75로, 마지막 정점 열 335272.99보다 7.76 m 동쪽입니다.
  - DEM GeoKey 1025 = 2(PixelIsPoint)입니다. 바르게 계산하면 동쪽 여유는 14.99 m이고, 확정 영역의 건물 89동·OSM 높이 39동·기복 59.52 m는 그대로입니다.
- **코드 주장:** `config/schema.py:97-99` frame.lat0_deg·lon0_deg·h0_m(기본 0), `products/metadata.py:210-211` metadata.platform.frame, `calibration/geodesy.py:58-63` frame 기준 ECEF·ENU 변환이 있습니다(F-175).
- **수치 주장:** 메인이 다시 계산했습니다. Krüger 6차 변환과 QGIS 결과의 최대 차는 5.1e-9 m이고, GEOREG0 중심 정본은 (37.60795474°, 127.13075599°), 중심 DEM 높이(이중선형)는 38.145 m입니다.

| ID | 원 ID | 심각도 | 위치 | 요지 | 처분(라우팅: 같은 세션, 요구사항 문서 개정) |
|---|---|---|---|---|---|
| F-158 | A-02, B-01 | WARN | REQ-037·041 | features 표가 둘이라 table 없는 수락 config가 거부됨 | 공통 조건과 A&C에 표가 둘임을 적고, 수락·GEOREG0 config에 table "buildings"를 명시. "table 없음 + 표 둘" 오류 사례를 실제 파일로 |
| F-159 | A-03, B-04 | WARN | REQ-040 | 윤곽 안 지형점도 가려져 truth_shadow 구간이 [.., y_f]가 됨 | truth_shadow는 윤곽 밖 지형점만, 윤곽 안은 truth_building으로만 나타냄. REQ-041 그림자 화소에 truth_building = 0 추가 |
| F-160 | A-04 | WARN | REQ-040 | 같은 거리의 후보를 "가장 가까운 점"으로 가를 수 없음 | 지형 겹침 화소는 모든 점이 결상되고, 지도에는 가장 높은 점, 그런 화소 수를 terrain_foldover_pixels에 기록 |
| F-161 | A-05, B-05 | WARN | REQ-038 | n_z 기준이 141배 느슨 | 법선과 국부 천정 사이 각 ≤ 1e-4 rad로 직접 판정 |
| F-162 | A-06, B-07 | WARN | A&C P1-4 Accuracy | "꼭짓점 높이 비트 동일"이 곡률 낙차와 양립 불가 | 원천 DEM 값 비트 동일 + ENU 좌표는 따로 옮긴 값과 1e-9 m |
| F-163 | A-07, B-14 | WARN | problem_statement 범위 밖 | 지구 곡률을 범위 밖으로 두었으나 변환이 곡률을 포함 | 범위 밖을 "궤도, 전역 좌표 장면·궤적 계산"으로 좁히고 곡률은 자료 변환에만 들어감을 명시 |
| F-164 | A-08, B-06 | WARN | REQ-038·040 | 합성 경사 DEM의 CRS·방향·기준값 미정 | 합성 DEM은 UTM 52N 격자 방향. REQ-038은 평면 법선을 수렴각 γ만큼 돌린 해석 법선 대비 2e-4 rad, REQ-040은 같은 DEM을 ENU로 옮긴 면에서 이분법으로 따로 푼 높이 대비 0.01 m |
| F-165 | A-09 | WARN | REQ-038 | σ 합 기준 넓이 미정(3D/수평 1.3 % 차) | 윤곽 밖 지형의 3D 삼각형 넓이 합 × σ⁰(SPM은 1) |
| F-166 | A-10, B-02 | WARN | REQ-039 | roof−base ≥ h가 보장되지 않음 | roof_z = max(중심 지형, base_z) + 규칙 높이, building.height_m = roof_z − base_z |
| F-167 | A-11 | INFO | REQ-039 | 꼭짓점 최솟값 바닥은 벽 밑에 틈을 남김 | base_z = 윤곽 변 위 지형 최솟값(지형 삼각형 모서리 교점 포함) |
| F-168 | A-12 | INFO | REQ-041 | 벽·지붕 density 미기재 | density 10 명시, surface 기본 density 10 |
| F-169 | A-13, B-11 | WARN | REQ-041 | "2셀" 단위·방향 미정 | 거리 방향 2 지거리 해상도 셀, 방위 방향 2 방위 해상도 셀 |
| F-170 | A-14, B-19 | INFO | REQ-040 | truth_building 번호 기준 미정 | metadata 건물 목록(제외·조각마다 한 항목)의 1부터 센 순번, 지도에는 포함 건물만 |
| F-171 | A-15, B-15 | INFO | Q-43 | 379동 → 391동(층수만 12동) | 질문 문구를 고치고 감사 반영 표시 |
| F-172 | A-16, B-13 | INFO | 공통 조건 | 위경도 5자리와 UTM이 0.68 m 어긋남 | 위경도(8자리)를 정본으로, UTM은 환산값으로 |
| F-173 | B-12, A-01 일부 | INFO | Q-44 | 동쪽 여유 30 m → 15 m | Q-44에 계산 오류와 재계산 결과(확정 영역 유지)를 기록 |
| F-174 | B-03 | WARN | REQ-039 | 꼭짓점이 DEM 밖인 건물 규칙 없음(fid 289) | 그 건물을 빼고 reason "footprint outside DEM". GEOREG0 기대값을 포함 88동(OSM 높이 38, 규칙 높이 50)으로. 메시는 포함 건물 윤곽과 겹치는 셀까지 덮음 |
| F-175 | B-08 | WARN | 공통 조건·REQ-037 | 새 국부 원점이 기존 frame 계약과 이중 | 국부 ENU 원점은 기존 frame. geo 표적이 있으면 frame.lat0·lon0를 config에 직접 써야 하고(missing_required), region 중심은 frame에서 5 km 안. GEOREG0 config는 frame을 영역 중심과 DEM 높이 38.145 m로 |
| F-176 | B-09 | WARN | REQ-037 | 회귀 집합에 P1-1 메시 장면 없음 | P1-1 수락 장면(REQ-031 ~ 035마다 첫 장면)의 해시를 P1-4 코드 변경 전에 CPU로 기록해 회귀 집합에 넣음 |
| F-177 | B-10 | WARN | 공통 조건 | geo 표적이 P1-1 메시 표적인지 미정 | 메시 표적 부류로 정의(raytracing.max_order 필수). REQ-040 합성 config에 raytracing {max_order 1} |
| F-178 | B-16 | INFO | Q-42 | 재질 지도 "두 값"과 REQ-040 네 값 불일치 | Q-42에 감사 반영 주석(지면은 한 값, 지도는 네 값) |
| F-179 | B-17 | INFO | REQ-037·040 | 스키마 확장·산출물 이름 미기재 | metadata.scene_geo·truth_maps를 최상위 선택 객체로 스키마에 추가, 산출물 이름 truth_maps 하나가 배열 다섯을 씀 |
| F-180 | B-18 | INFO | REQ-042 | 허용 목록 미정의 | {WORKERS_CAPPED, MESH_FACE_GRAZING} 명시 |

## 5. REJECTED

| 원 ID | 판정 | 근거 |
|---|---|---|
| A-01(주된 주장) | REJECTED-MISQUOTE | "dem_clip.tif의 GeoKey 1025 = 1(PixelIsArea)"이라 했으나, 파일의 GeoKeyDirectory 항목은 (1025, 0, 1, 2)이고 2는 RasterPixelIsPoint입니다(같은 값이 `03_utm/dem_utm.tif`, `01_raw/dem/test_2x2_dem_raw.tif`에도 있음). 감사자 B도 PixelIsPoint로 확인했습니다. A-01이 함께 지적한 동쪽 여유 오류는 맞아 F-173으로 받았습니다. |

## 6. UNVERIFIABLE

| 원 ID | 내용 | 처분 |
|---|---|---|
| A-U01, B-U02 | 8 GB 메모리, 산란체 ≤ 10⁷, 판정 화소 수 ≥ 10³은 GEOREG0의 격자·PRF·메모리 모델이 있어야 판정 가능 | IF 설계에서 산란체 수·격자를 추정해 확정(REQ-041에 이미 명시). 감사자 추정은 약 3 ~ 3.5·10⁶개 |
| A-U02 | P1-1 CPU 해시 기록의 위치 | 메인 확인: P0·P1-3은 `evidence_pack/p1_raytracing/p11_regression_cpu_20261210.txt`, P1-2는 `p12_regression_hashes.json`. P1-1 장면 해시는 F-176에 따라 P1-4 코드 변경 전에 새로 기록 |
| A-U03, B-U01 | `data/radar_scene/` 사본이 아직 없음 | 구현 첫 단계에서 사본을 만들고 원본과 sha256을 대조 |

## 7. 후속 라우팅
- 모든 ACCEPTED는 같은 세션에서 문서를 고쳤습니다(`rd/requirements.md`, `rd/assumptions_and_constraints_p1.md`, `rd/problem_statement.md`, `rd/clarification_log.md`). 대장 F-158 ~ F-180은 fixed입니다. 고침 확인(독립)은 하지 않았습니다.
- 수정 뒤 `validate_requirements.py`는 PASS(REQ 42개)이고, `validate_test_paths.py --strict`는 MISSING 0입니다. Gate G1은 PASS 그대로입니다.
- 사용자 결정이 필요한 항목은 없습니다. 영역(Q-44)은 바르게 다시 계산해도 확정 영역이 가장 높은 점수(OSM 높이 39동)라 그대로 둡니다. 포함 건물은 fid 289가 빠져 88동입니다.
