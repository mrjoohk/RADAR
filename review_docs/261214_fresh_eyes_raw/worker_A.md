### 발견
- ID: A-01 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p1.md:221 / 인용: "62 × 64 정점, 30 m, float32, 비압축, PixelIsPoint, nodata −9999" / 실제 `dem_clip.tif`의 GeoKeyDirectory(34735)에는 키 1025(GTRasterTypeGeoKey) = 1, 곧 RasterPixelIsArea가 들어 있어 PixelIsPoint라는 기술은 파일과 다르다. REQ-037 규칙대로면 정점 좌표가 반 셀(15 m) 옮겨지고, Q-44의 "동쪽 여유 30 m"도 PixelIsArea 해석(마지막 셀 중심 335287.99 − 335258 = 29.99 m)에서만 맞는다(PixelIsPoint면 14.99 m).
  제안: 자료 설명을 PixelIsArea(셀 중심 = tie + 반 셀)로 고치고, REQ-037 시험에 이 파일의 정점 좌표 기대값을 명시한다.
  의존: 없음

- ID: A-02 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1019 / 인용: "buildings.table: str(없으면 features 표가 하나여야 함)" / 실제 `buildings_raw.gpkg`에는 features 표가 둘(`buildings`, `buildings_raw__buildings`, 각 563행이고 도형·속성이 같으며 뒤쪽에만 `sar_h` 열이 있음)이므로, table을 주지 않은 config는 REQ-037의 규칙대로 ConfigError(missing_required)가 된다. 그런데 REQ-037 수락(1034–1036행)과 REQ-041 Inputs(1155행), A&C 221행은 어느 표를 읽는지 적지 않았다.
  제안: GEOREG0 config와 REQ-037 수락에 table 이름을 명시하고, 자료 설명에 표가 둘이라고 적는다.
  의존: 없음

- ID: A-03 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1129 / 인용: "truth_shadow는 그 지형점에서 레이더까지의 선분이 건물 각기둥이나 다른 지형 삼각형에 막히는지(1)" / 윤곽 안 지형점(BOX0의 [y_b, y_f])에서 레이더까지 그은 선분은 자기 건물 각기둥의 앞벽이나 지붕을 지나므로, 정의를 그대로 적용하면 그림자 구간이 [y_b − h·tanθ_i, y_f]가 된다. 이는 1134행 수락 "truth_shadow = 1 구간이 [y_b − h·tan θ_i, y_b]"와 맞지 않고, REQ-041 대조 실행(1170행, shadow=false ±3 dB)에서도 부산란체가 없는 윤곽 안 화소가 그림자 화소에 섞여 대조를 어둡게 만든다.
  제안: 지형점을 담는 건물 자신을 가림 판정에서 뺄지, 윤곽 안 화소를 그림자에서 뺄지 정의에 명시한다.
  의존: 없음

- ID: A-04 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1128 / 인용: "개구 중심 레이더에서 화소 중심(높이 grid.z_m)과 같은 방위(영 도플러)·같은 거리인 점입니다. 지형점은 그런 점 중 지형 면 위의 점이고, 여럿이면 레이더에 가장 가까운 점을 씁니다." / 후보는 모두 "같은 거리" 조건을 만족하므로 레이더까지 거리가 같고, 그래서 "가장 가까운 점"이라는 선택 규칙이 후보를 가르지 못한다. 이 경우 동률 처리가 정의되지 않으므로 truth_terrain_height_m과 truth_shadow가 구현마다 달라질 수 있다.
  제안: 동률 규칙을 거리 말고 다른 기준(예: 높이가 가장 큰 점, 레이더에서 보이는 점, 또는 여럿을 모두 기록)으로 다시 정의한다.
  의존: 없음

- ID: A-05 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1070 / 인용: "모든 삼각형 법선의 z 성분이 1 − 1e-4 이상이고(지구 곡률로 기울어짐 ≤ 1e-4 rad)" / n_z ≥ 1 − 1e-4는 기울기 ≤ acos(1 − 1e-4) ≈ 1.41e-2 rad에 해당하므로, 괄호 안의 1e-4 rad 기준보다 약 140배 느슨하다(1e-4 rad라면 n_z ≥ 1 − 5e-9이어야 한다). 실제 곡률 기울기는 메시 끝 r ≈ 417 m에서 약 6.5e-5 rad라, 의도한 검사는 기울기 1e-2 rad급 결함을 잡지 못한다.
  제안: 기준을 기울기 각 ≤ 1e-4 rad(또는 n_z ≥ 1 − 5e-9)로 통일한다.
  의존: 없음

- ID: A-06 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p1.md:240 / 인용: "지형 메시: 꼭짓점 높이가 DEM 정점 값과 비트 동일(국부 원점 높이를 뺀 값)." / 같은 문서 230행은 측지 → ECEF → ENU 정확 변환을 요구하고 REQ-038(1070행)은 꼭짓점 높이를 그 변환값과 맞추라고 한다. 재계산해 보면 GEOREG0 메시 꼭짓점의 ENU z와 (DEM − 원점 높이 38.207 m)의 차이가 −13.7 mm ~ 0이므로, "비트 동일"은 올바른 구현으로 만족할 수 없다.
  제안: A&C의 기준을 REQ-038 3항처럼 "원래 DEM 정점 값이 파일 값과 비트 동일, ENU z는 변환값과 1e-9 m"로 맞춘다.
  의존: 없음

- ID: A-07 / 축: 오류 / 심각도: WARN
  위치: rd/problem_statement.md:111 / 인용: "WGS84/ECEF 전역 좌표, 지구 곡률, 궤도: P2-1(이 단계는 AOI 안의 국부 평면 좌표를 씁니다)" / 이 문장은 지구 곡률을 범위 밖으로 두지만, A&C 230행("측지 → ECEF → ENU")과 REQ-037 Constraints(1027행), REQ-038 수락(1070·1073행 "지구 곡률", "수렴각과 곡률 포함")은 ECEF를 거친 곡률 포함 변환을 요구한다. 그래서 같은 P1-4 안에서 문제 정의와 요구가 서로 어긋난다.
  제안: 문제 정의의 범위 밖 항목을 "전역 좌표·궤도"로 좁히거나, 국부 변환이 곡률을 포함한다고 명시한다.
  의존: 없음

- ID: A-08 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1137 / 인용: "truth_terrain_height_m이 화소마다 같은 거리·방위 조건을 해석적으로 푼 평면 높이와 0.01 m 이내" / UTM 격자에서 "북쪽으로 10 %" 오르는 DEM은 ENU로 옮기면 수렴각 1.14°만큼 돌아가서 x 기울기 −0.002가 생기고(x = 250 m에서 0.5 m), 곡률 때문에 최적 평면과도 최대 5.9 mm(영역 안), 모서리에서 약 1 cm 벗어난다. REQ-038(1073행)과 달리 여기에는 기준 평면이 수렴각·곡률을 포함하는지 적혀 있지 않아, 올바른 구현이 0.01 m를 넘겨 실패할 수 있다.
  제안: 기준 높이를 "같은 측지 → ENU 변환을 거친 합성 DEM 면"으로 정의하거나, 합성 DEM을 국부 ENU 평면으로 직접 정의한다.
  의존: 없음

- ID: A-09 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1076 / 인용: "지형 부산란체의 σ 합이 윤곽 밖 지형 넓이(SPM 면은 단위 σ⁰)와 1 % 이내이다(표본 수 변동)" / "지형 넓이"가 3D 넓이인지 수평 투영 넓이인지 정의되지 않았다. GEOREG0 메시(18 × 18 셀)는 3D/수평 넓이 비가 1.0127로 허용치 1 %보다 크게 차이 난다. "SPM 면은 단위 σ⁰"도 각도 의존 SPM σ⁰를 어떻게 단위로 바꾸는지 정의하지 않았다.
  제안: 기준 넓이를 3D 삼각형 넓이로 명시하고, 단위 σ⁰ 환산 방식(시험용 σ⁰ 대체 또는 σ/σ⁰(θ_loc) 합)을 적는다.
  의존: 없음

- ID: A-10 / 축: 억지 / 심각도: INFO
  위치: rd/requirements.md:1105 / 인용: "모든 포함 건물에서 base_z_m ≤ 윤곽 꼭짓점 지형 높이이며 roof_z_m − base_z_m ≥ height_m이다" / base_z_m = 꼭짓점 지형 높이 최솟값이고 roof_z_m = 중심 지형 높이 + height_m인데(1098행), 지형이 윤곽 안에서 꼭짓점보다 낮아질 수 있으므로 두 번째 부등식은 정의에서 따라 나오지 않는다. 실제 자료를 ENU에서 재계산하면 fid 288(OSM 1120136793)의 여유가 +4.7 mm이고, UTM 원좌표로 중심을 계산하면 상쇄 오차로 −2.6 cm가 되어 실패한다.
  제안: roof_z_m을 max(중심 지형 높이, base_z_m) + height_m으로 정의하거나, 수락에서 이 부등식을 뺀다.
  의존: 없음

- ID: A-11 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1098 / 인용: "base_z_m = 윤곽 꼭짓점의 지형 높이 최솟값" / 윤곽 변을 따라 가는 지형(삼각형 면)은 꼭짓점 최솟값보다 낮아질 수 있다. 재계산하면 GEOREG0 89동 중 21동에서 벽 밑과 지형 사이에 최대 0.38 m(fid 373) 틈이 생기고, 바닥면이 없으므로 이 틈이 가림 판정에서 열린다.
  제안: base_z_m을 윤곽 변 위 지형 최솟값(DEM 삼각형 모서리와의 교점 포함)으로 정의한다.
  의존: 없음

- ID: A-12 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1155 / 인용: "walls rough concrete SPM(같은 거칠기), roof rough sigma0_db −15 dB" / 벽·지붕의 density가 적혀 있지 않아, "장면 부산란체 ≤ 10⁷"(1164행)의 근거가 되는 산란체 수가 정해지지 않는다. density 10으로 가정하고 aperture_fraction 0.1(Δaz ≈ 5.65 m)에서 추정하면 지면 약 1.3M, 벽(총 넓이 28.4만 m²) 약 1.7M, 지붕 약 0.15M으로 약 3M이라 상한 안에 든다.
  제안: 벽·지붕 density를 명시한다.
  의존: 없음

- ID: A-13 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1160 / 인용: "그림자 경계에서 2셀 넘게 떨어진 화소" / "셀"이 화소 간격인지 해상도 셀(지거리 0.35 m, aperture_fraction 0.1에서 방위 약 5.65 m)인지 정의되지 않았다. 판정 화소 수(10³개 이상 조건)와 평균이 이 해석에 따라 달라진다.
  제안: 거리·방위 각각 해상도 셀 또는 화소 수로 명시한다.
  의존: 없음

- ID: A-14 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1124 / 인용: "truth_building: int32 [Ny, Nx](0 = 없음, k = metadata 건물 목록의 k번째)" / metadata.scene_geo.buildings(1094행)에는 included = false인 제외 건물도 들어 있으므로, k가 제외 건물을 포함해 센 1-기반 순번인지 정해지지 않았다.
  제안: k를 "metadata.scene_geo.buildings의 1-기반 순번(제외 건물 포함)"처럼 명시한다.
  의존: 없음

- ID: A-15 / 축: 오류 / 심각도: INFO
  위치: rd/clarification_log.md:49 / 인용: "높이가 없는 건물(379동)의 높이는? | 층수가 있으면 층수 × 2.8 m" / 재계산하면 height가 없는 행은 563 − 172 = 391행이고, 379행은 height와 building:levels가 모두 없는 행 수다. 379동에는 층수 규칙이 적용될 건물이 없으므로 숫자와 규칙 설명이 맞지 않는다.
  제안: "높이가 없는 건물(391동, 그중 층수만 있는 12동)"으로 고친다.
  의존: 없음

- ID: A-16 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1010 / 인용: "중심 위도 37.60796°, 경도 127.13076°(UTM 52N 335008, 4163961 m)" / 직접 구현한 Krüger 변환으로 37.60796°, 127.13076°를 옮기면 (335008.37, 4163961.58) m이고, 역으로 (335008, 4163961)은 37.607955°, 127.130756°이다. 그래서 config 입력(위경도) 기준 중심과 UTM 기준 중심이 약 0.68 m 다르다. 건물 수 89동은 두 중심 모두에서 같다.
  제안: 하나를 정본으로 지정하고 다른 값은 "약"으로 표기하거나 자릿수를 늘린다.
  의존: 없음

### UNVERIFIABLE
- ID: A-U01 / 위치: rd/requirements.md:1411 ("최대 호스트 메모리가 8 GB 이하이다") / 확인하려면 GEOM0의 PRF·처리 펄스 수, IF-10 가시성·경로의 메모리 모델, processing.memory_budget_gb 기본값이 필요하다. 산란체 수(약 3M 추정)만으로는 판정할 수 없다.
- ID: A-U02 / 위치: rd/requirements.md:1045 ("산출물 sha256이 P1-1 구현의 CPU 기록과 모두 같다") / 확인하려면 P1-1 CPU 해시 기록 파일의 위치와 존재 여부가 필요하다. 매니페스트 밖이라 확인하지 않았다.
- ID: A-U03 / 위치: rd/requirements.md:1031 (`data/radar_scene/dem_clip.tif`) / `data/radar_scene/` 폴더가 아직 없다(Q-45의 계획 사본). 사본이 원본과 바이트가 같은지는 사본이 만들어진 뒤에 확인할 수 있다.

### 감사 커버리지
- 읽은 파일: rd/requirements.md 1000–1184, 1395–1422행과 GEOM0·BOX0·공통 조건(8, 822–823, 1302, 1372행); rd/assumptions_and_constraints_p1.md 118–270행; rd/problem_statement.md 85–113행; rd/clarification_log.md 40–52행; reference/SAR/SAR_TERRAIN/04_processed/dem_clip.tif와 .aux.xml(태그·통계 재계산), 01_raw/osm/buildings_raw.gpkg와 03_utm/buildings_utm.gpkg(sqlite3·WKB 직접 해석).
- 재계산 결과 중 일치한 주장: 64행 × 62열, EPSG 32652, nodata −9999, 비압축, 통계 min/max/mean이 .aux.xml과 1e-4 m 안; 563행, 여러 조각 3행, height 172행, levels 184행, 둘 다 172행, 안뜰 0; Krüger 6차 변환과 QGIS 결과의 최대 차 5.1e-9 m(4469 꼭짓점); 수렴각 −1.14°; GEOREG0 건물 89동(osm_height 39, default 50, levels 0), 최고 72 m, 영역 안 DEM 기복 59.52 m; Q-44 50 m 격자 선정 1위 재현; 층당 높이 중앙값 2.78 m(p10 2.67, p90 3.13); GEOREG0 메시 최대 경사 29°, θ_loc > 70° 삼각형 0개.
- 웹 검증: Karney 2011(J. Geod. 85(8):475–485, Krüger 급수 확장) https://link.springer.com/doi/10.1007/s00190-011-0445-3 , https://geographiclib.sourceforge.io/tm.html ; Copernicus DEM이 DSM이고 EGM2008 정표고라는 점 https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_DEM_GLO30 , https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM . 세 주장 모두 공개 값과 일치한다.
- 못 읽은 파일: data/radar_scene/(없음); review_docs/261128_sar_reference_review.md(L-21 ~ L-24 원문, 매니페스트 밖); P1-1 해시 기록·IF 문서(매니페스트 밖).
