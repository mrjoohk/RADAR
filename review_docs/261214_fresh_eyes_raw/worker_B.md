# Worker B — P1-4 신규 요구사항 독립 감사 (Mode A)

### 발견

- ID: B-01 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1036, rd/requirements.md:1156 (대조: rd/requirements.md:1019, :1040–1042) / 인용: "563개 표 행이 모두 읽히고" · "GEOREG0 geo 표적: ground rough SOIL0 SPM" · "buildings.table: str(없으면 features 표가 하나여야 함)"
  설명: 인용 원본 `reference/SAR/SAR_TERRAIN/01_raw/osm/buildings_raw.gpkg`(Q-45에 따르면 `data/radar_scene/`에 그대로 복사될 파일)의 gpkg_contents에는 features 표가 둘(`buildings`, `buildings_raw__buildings`, 둘 다 563행, 같은 도형)입니다. REQ-037 수락 2와 REQ-041 config에는 `table`이 없으므로, REQ-037 자체 규칙(수락 4: "features 표가 둘인데 table이 없는 GeoPackage" → missing_required)대로라면 실제 수락 자료가 거부됩니다.
  제안: REQ-037 수락 2와 REQ-041(REQ-042) 입력에 buildings.table을 적거나, 사본을 만들 때 features 표를 하나만 남기도록 정하십시오.
  의존: 없음(sqlite3로 원본 GeoPackage를 직접 읽음)

- ID: B-02 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1098, rd/requirements.md:1105 / 인용: "base_z_m = 윤곽 꼭짓점의 지형 높이 최솟값, roof_z_m = 윤곽 중심의 지형 높이 + height_m" · "모든 포함 건물에서 base_z_m ≤ 윤곽 꼭짓점 지형 높이이며 roof_z_m − base_z_m ≥ height_m이다"
  설명: 지형이 오목하거나 윤곽이 오목하면 중심의 지형 높이가 꼭짓점 높이의 최솟값보다 낮을 수 있어, 이 규칙으로는 불변식이 보장되지 않습니다. 실제 DEM에서 대각선 (i,j)–(i+1,j+1) 삼각형 보간으로 GEOREG0 89동을 계산(UTM 격자 근사)해 보니 fid 252·284·285·295 네 동에서 중심 높이가 최솟값보다 0.02–0.20 m 낮았습니다. 따라서 REQ-039 수락 2는 거짓이 되고, 극단적인 경우 REQ-031 building의 height_m ≤ 0이 되어 P1-1 규칙(ConfigError(out_of_range))으로 장면 전체가 거부될 수 있습니다.
  제안: roof_z_m을 max(중심 지형 높이, base_z_m) + height_m처럼 불변식을 보장하는 식으로 바꾸거나 수락 기준을 고치고, building 표적에 넣는 height_m(규칙 높이와 roof_z_m − base_z_m 중 어느 것인지)을 명시하십시오.
  의존: 없음(원본 DEM·UTM GeoPackage를 직접 계산)

- ID: B-03 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1098, rd/requirements.md:1065 / 인용: "지형 높이는 지형 메시의 삼각형 면 위 값입니다." · "메시는 잘라 내지 않습니다(영역보다 최대 한 셀 넓음)."
  설명: 포함 조건은 윤곽 "중심"만 보므로 윤곽이 지형 메시나 DEM 밖으로 나갈 수 있는데, 그런 꼭짓점의 지형 높이를 정하는 규칙이 없습니다. 실제 GEOREG0 건물 fid 289(OSM height 62)의 꼭짓점 하나가 DEM의 마지막 정점 열(E 335272.99)보다 7.8 m 동쪽에 있어, base_z_m을 정의대로 계산할 수 없습니다.
  제안: 메시·DEM 밖 꼭짓점의 처리(메시 확장, 최근접 삼각형 외삽, 해당 건물 제외와 사유 기록 중 하나)를 경계 조건표와 REQ-039에 정하십시오.
  의존: 없음

- ID: B-04 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1134 (대조: rd/requirements.md:1129, :885, rd/assumptions_and_constraints_p1.md:241) / 인용: "truth_shadow = 1 구간이 [y_b − h·tan θ_i, y_b]" · "truth_shadow는 그 지형점에서 레이더까지의 선분이 건물 각기둥이나 다른 지형 삼각형에 막히는지(1)"
  설명: 윤곽 안 [y_b, y_f]의 지형점도 레이더 쪽 선분이 건물 각기둥(지붕·앞벽)에 막히므로, 제약의 정의대로라면 truth_shadow = 1 구간은 REQ-032의 해석 어두운 구간 [y_b − h·tan θ_i, y_f]가 됩니다("건물 바닥 아래 지면은 앞벽·지붕에 가려짐"). 수락 기준의 [.., y_b]와는 10 m(약 28 지거리 셀) 차이라 ±1셀 허용치로 흡수할 수 없고, P1-A36 허용치(:241)의 "P1-1 해석 구간 대비"와도 맞지 않습니다.
  제안: 윤곽 안 지형점을 truth_shadow에서 빼는 규칙을 제약에 넣거나, 수락 구간을 [y_b − h·tan θ_i, y_f]로 고치십시오.
  의존: 없음

- ID: B-05 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1070 / 인용: "모든 삼각형 법선의 z 성분이 1 − 1e-4 이상이고(지구 곡률로 기울어짐 ≤ 1e-4 rad)"
  설명: n_z ≥ 1 − 1e-4는 기울기 ≤ arccos(1 − 1e-4) ≈ 1.41e-2 rad와 같아서, 괄호 안의 1e-4 rad보다 약 141배 느슨합니다. 실제 곡률 기울기는 메시 모서리(약 396 m)에서도 약 6e-5 rad이므로, 이 기준으로는 1e-4 rad 수준의 법선 오류를 잡지 못합니다.
  제안: n_z ≥ cos(1e-4) ≈ 1 − 5e-9로 바꾸거나, 법선과 국부 천정 사이의 각도로 직접 판정하십시오.
  의존: 없음

- ID: B-06 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1073, rd/requirements.md:1137 / 인용: "모든 삼각형의 기울기가 평면 기울기 대비 1e-3 rad 이내이다(수렴각과 곡률 포함)" · "화소마다 같은 거리·방위 조건을 해석적으로 푼 평면 높이와 0.01 m 이내"
  설명: 합성 DEM의 CRS와, "동쪽·북쪽"이 UTM 격자 기준인지 진북 기준인지, 기준값에 수렴각·곡률이 들어가는지가 정의되지 않았습니다. 격자 수렴각 −1.14°(Δλ·sinφ) 때문에 10 % 경사면의 법선 방향은 약 2.0e-3 rad 달라지고(> 1e-3), 동서 ±250 m에서 높이가 약 ±0.5 m 달라지며, 곡률 낙차는 354 m에서 약 9.8 mm로 0.01 m 허용치와 맞먹습니다. 기준을 어떻게 읽느냐에 따라 판정이 뒤집힙니다.
  제안: 합성 DEM의 CRS와 경사 방향(격자 또는 진북)을 정하고, 기준값을 "UTM→측지→ENU로 옮긴 평면" 같은 식으로 명시하십시오.
  의존: 없음

- ID: B-07 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p1.md:240 (대조: rd/requirements.md:1027, :1070) / 인용: "지형 메시: 꼭짓점 높이가 DEM 정점 값과 비트 동일(국부 원점 높이를 뺀 값)."
  설명: REQ-037·REQ-038은 꼭짓점을 측지 → ECEF → ENU 정확 변환으로 구하므로, ENU z는 DEM − 원점 높이에서 곡률 낙차 d²/2R(메시 모서리에서 약 12 mm)만큼 다릅니다. 따라서 "비트 동일(원점 높이를 뺀 값)"은 성립할 수 없고, REQ-038 수락 3("원래 DEM 정점 값이 파일 값과 비트 동일")과도 판정 대상이 다릅니다.
  제안: 허용치 문장을 REQ-038 수락 3과 같이 "꼭짓점의 원천 DEM 값이 파일 값과 비트 동일"로 고치십시오.
  의존: 없음

- ID: B-08 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1010 (대조: rd/if_list.md:13, src/radarsim/config/schema.py:97–99, src/radarsim/products/metadata.py:210–211, :256–258) / 인용: "국부 좌표는 GEOREG0 중심에 접하는 ENU이고, z = 0은 그 점의 DEM 높이입니다."
  설명: 기존 계약은 장면 ENU 원점을 `frame.lat0_deg/lon0_deg/h0_m`(EnuFrame, 기본 0, 0, 0)로 두며 "1단계의 모든 기하 계산은 이 ENU 안에서" 합니다. IF-06은 이 frame으로 metadata.platform.frame과 metadata.geo의 위경도 tie 점을 만듭니다. 새 요구사항은 지역 중심을 둘째 원점으로 두면서 frame.*와의 관계(일치 강제, 자동 설정, 충돌 거부)를 정하지 않았습니다. 그래서 기본 frame으로 실행하면 metadata.geo가 (0°, 0°) 부근을 가리켜 metadata.scene_geo.origin과 모순됩니다.
  제안: geo 표적이 있으면 frame.*를 region 중심·DEM 높이로 정하거나, 둘이 다를 때 ConfigError를 내는 규칙을 REQ-037에 넣으십시오.
  의존: 없음

- ID: B-09 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1043–1045, rd/assumptions_and_constraints_p1.md:228 (대조: rd/problem_statement.md:105) / 인용: "Given geo 표적이 없는 P0 기준 config 5종과 P1-2 수락 장면 6종" · "새 설정 키를 쓰지 않은 config는 P0·P1-3·P1-2·P1-1과 비트 동일한 결과를 내야 합니다."
  설명: P1-4는 P1-1 메시 경로(IF-01 메시 규칙, IF-03 메시 장면, 가시성)를 바꾸는데, 회귀 집합에는 building·mesh·raytracing을 쓰는 P1-1 장면이 하나도 없습니다(P1-3도 범위가 미정입니다). 그래서 문제 정의의 "P1-1과 비트 동일" 제약은 관측되지 않는 선언으로 남습니다.
  제안: 회귀 집합에 P1-1 수락 장면(예: REQ-031 BOX0 다섯 형식, REQ-032/034 장면) 해시를 넣으십시오.
  의존: 없음

- ID: B-10 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1011 (대조: rd/assumptions_and_constraints_p1.md:193, :197, src/radarsim/config/mesh.py:371–377) / 인용: "장면에 geo 표적은 하나까지이고, 다른 표적(점, 면, 건물, 메시)과 함께 쓸 수 있습니다."
  설명: P1-1 규칙은 "메시가 없으면 raytracing 키를 쓸 수 없음 → unknown_key"이고, building·mesh가 있으면 max_order가 필수입니다. 그런데 geo 표적이 이 "메시 표적"에 드는지, 즉 raytracing이 필수인지 허용인지 금지인지가 정해지지 않았습니다. raytracing이 없는 REQ-040 수락 1 config(:1132)가 통과할지 missing_required로 거부될지 판단할 수 없습니다.
  제안: geo 표적에서 raytracing.max_order가 필수인지와 P1-1 경계 조건 두 행을 어떻게 바꾸는지 P1-4 경계 조건표에 적으십시오.
  의존: 없음

- ID: B-11 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1160 / 인용: "그림자 경계에서 2셀 넘게 떨어진 화소, 지면 화소는 ... 그 경계에서 2셀 넘게 떨어진 화소입니다."
  설명: "셀"이 격자 화소인지 해상도 셀인지, 2차원 마스크에서 거리·방위 어느 방향인지가 정의되지 않았습니다. aperture_fraction 0.1에서는 방위 해상도(약 5.65 m)가 지거리 셀(약 0.35 m)의 약 16배라, 방위 PSF가 밝은 지면을 그림자 가장자리로 번지게 하는 폭이 해석에 따라 크게 달라지고 10 dB 판정이 그에 좌우됩니다.
  제안: 경계 여유를 방향별 해상도 셀 수(예: 거리 2 지거리 셀, 방위 2 Δaz)로 정의하십시오.
  의존: 없음

- ID: B-12 / 축: 오류 / 심각도: INFO
  위치: rd/clarification_log.md:50 / 인용: "AOI 동쪽 가장자리라 동쪽 여유는 30 m입니다"
  설명: dem_clip.tif는 PixelIsPoint(GTRasterTypeGeoKey = 2)이고 마지막 정점 열이 E = 335272.99이므로, REQ-037의 "tie 점이 정점" 규약으로는 영역 동쪽 끝(335258)에서 여유가 약 15 m입니다. 30 m는 GDAL식 반 셀 확장 범위(335287.99)에서 잰 값으로 보입니다.
  제안: 여유 값을 정점 규약에 맞춰 약 15 m로 고치십시오(B-03과 관련).
  의존: 없음

- ID: B-13 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1010 / 인용: "중심 위도 37.60796°, 경도 127.13076°(UTM 52N 335008, 4163961 m)"
  설명: UTM (335008, 4163961)을 직접 역변환하면 (37.6079547°, 127.1307560°)이고, 반올림한 위경도를 다시 UTM으로 옮기면 (335008.37, 4163961.58)이 되어 두 정의가 약 0.68 m 어긋납니다. config는 위경도를 쓰므로(REQ-037 입력), 정답 지도·국부 원점이 어느 정의를 따르는지가 문서에 따라 갈립니다(건물 89·39·50동 집계는 두 정의에서 같음을 확인했습니다).
  제안: GEOREG0의 정본 정의를 하나로 정하고 위경도를 더 많은 자릿수로 적으십시오.
  의존: 없음

- ID: B-14 / 축: 오류 / 심각도: INFO
  위치: rd/problem_statement.md:111 (대조: rd/requirements.md:1027, :1070) / 인용: "WGS84/ECEF 전역 좌표, 지구 곡률, 궤도: P2-1(이 단계는 AOI 안의 국부 평면 좌표를 씁니다)"
  설명: 문제 정의는 지구 곡률과 ECEF를 범위 밖으로 두었지만, REQ-037·REQ-038은 측지 → ECEF → ENU 정확 변환을 쓰고 "지구 곡률로 기울어짐", "(수렴각과 곡률 포함)"을 수락 대상으로 삼습니다.
  제안: 범위 밖 문장을 "전역 좌표계로 하는 결상·궤도"로 좁히십시오.
  의존: 없음

- ID: B-15 / 축: 오류 / 심각도: INFO
  위치: rd/clarification_log.md:49 / 인용: "높이가 없는 건물(379동)의 높이는? | 층수가 있으면 층수 × 2.8 m"
  설명: 원본 집계로는 height가 없는 행이 391(= 563 − 172)이고, 379는 height와 층수가 모두 없는 행입니다. 그래서 질문의 대상(379동)에는 답의 "층수가 있으면" 분기(12동)가 해당하지 않습니다.
  제안: "높이가 없는 건물(391동, 그중 층수도 없는 379동)"으로 고치십시오.
  의존: 없음

- ID: B-16 / 축: 오류 / 심각도: INFO
  위치: rd/clarification_log.md:48 (대조: rd/requirements.md:1126) / 인용: "지면 전체를 한 재질로 둡니다(재질 지도는 건물·지면 두 값)."
  설명: REQ-040의 truth_material은 {0 없음, 1 지면, 2 지붕, 3 벽} 네 값이라 Q-42의 "두 값"과 다릅니다.
  제안: Q-42 기록이나 REQ-040 범례 중 하나를 다른 쪽에 맞추십시오.
  의존: 없음

- ID: B-17 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1025, rd/requirements.md:1126 (대조: src/radarsim/schemas/metadata.schema.json:6, src/radarsim/config/schema.py:165) / 인용: "metadata.scene_geo: {dem: {file, sha256, crs}, ...}" · "metadata.truth_maps.legend"
  설명: metadata 스키마는 최상위 additionalProperties: false이고 PRODUCT_NAMES에는 truth_maps가 없습니다. REQ-031은 "metadata.raytracing(최상위 선택 객체, 스키마에 추가)"라고 명시했지만, 새 REQ는 scene_geo·truth_maps의 스키마 추가와, 산출물 이름 하나(truth_maps)가 products 항목 다섯 개로 펼쳐지는 방식을 정하지 않았습니다.
  제안: REQ-037·REQ-040 출력에 스키마 추가와 products 키 이름(파일 다섯 개)을 명시하십시오.
  의존: 없음

- ID: B-18 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1411 / 인용: "두 실행 모두 허용 목록 밖의 경고 없이 끝나고"
  설명: REQ-042 안에서 "허용 목록"이 정의되지 않았습니다(REQ-036·REQ-041은 {WORKERS_CAPPED, MESH_FACE_GRAZING}로 적음).
  제안: 집합을 명시하십시오.
  의존: 없음

- ID: B-19 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1124 / 인용: "truth_building: int32 [Ny, Nx](0 = 없음, k = metadata 건물 목록의 k번째)"
  설명: metadata.scene_geo.buildings에는 included = false 항목도 있습니다. 그래서 k가 1부터 세는지, 제외 건물도 세는지, 여러 조각 건물(`:b<fid>_<k>`)이 항목 하나인지 여러 개인지가 정해지지 않았습니다.
  제안: 색인 기준(1부터, 전체 목록 순서)을 명시하십시오.
  의존: 없음

### UNVERIFIABLE

- ID: B-U01 / 위치: rd/requirements.md:1010, :1031–1036 (`data/radar_scene/`) / 확인에 필요한 정보: `data/radar_scene/` 폴더가 아직 없습니다(`data/`에는 materials만 있음). 수치 검증은 `reference/SAR/SAR_TERRAIN/` 원본으로 했습니다. 사본이 원본과 바이트 동일한지는 사본이 생긴 뒤 sha256으로 확인해야 합니다.
- ID: B-U02 / 위치: rd/requirements.md:1156 / 확인에 필요한 정보: GEOREG0의 SLC 격자(origin·spacing·size·grid.z_m)와 창이 정의되지 않았습니다. 그래서 산란체 ≤ 10⁷, 메모리 ≤ 8 GB, 그림자·지면 화소 각 10³ 이상이 성립하는지는 IF 설계의 산란체 수 추정이 있어야 판정할 수 있습니다(개략 추정으로는 약 3.5·10⁶개).

### 감사 커버리지
- 읽은 파일: rd/requirements.md(REQ-031 ~ REQ-042 구간 전체, 820–1421행, GEOM0 정의 8행), rd/assumptions_and_constraints_p1.md(전체), rd/problem_statement.md 80–113행, rd/clarification_log.md 30–59행, rd/if_list.md(키워드 검색 발췌: 좌표계 13행, 공통 데이터형 70–80행, IF-03·IF-07·IF-08 계약 발췌), src/radarsim/errors.py, src/radarsim/config/schema.py, src/radarsim/config/validate.py, src/radarsim/config/mesh.py, src/radarsim/mesh.py, src/radarsim/scene.py, src/radarsim/schemas/metadata.schema.json, src/radarsim/products/metadata.py(185–274행), src/radarsim/evaluation/raytracing_eval.py(115–264행과 정의 목록).
- 수치 교차 검증(매니페스트 문서가 인용한 원자료, 읽기 전용): reference/SAR/SAR_TERRAIN/04_processed/dem_clip.tif(+ .aux.xml), 01_raw/osm/buildings_raw.gpkg, 03_utm/buildings_utm.gpkg. 확인한 것은 64×62·EPSG 32652·PixelIsPoint·nodata −9999·GDAL 통계 일치, 563행·여러 조각 3·height 172·levels 184·둘 다 172, 층당 높이 중앙값 2.78 m(10–90 % 2.67–3.13), GEOREG0 89동/39/0/50·최고 72 m·기복 59.52 m입니다. 직접 구현한 Krüger 6차 변환은 QGIS 변환본과 4469개 꼭짓점에서 최대 3.6e-9 m 차이였습니다. 계산 스크립트는 세션 scratchpad(임시 폴더)에만 두었습니다.
- 웹 검증: Karney(2011) "Transverse Mercator with an accuracy of a few nanometers", J. Geodesy 85(8):475–485가 실재하고 Krüger 급수를 확장했음을 확인했습니다(https://link.springer.com/doi/10.1007/s00190-011-0445-3, https://arxiv.org/abs/1002.1417).
- 못 읽은 파일과 사유: rd/assumptions_and_constraints.md(P0)는 P1-4 대조에 필요한 항목이 P1 파일과 if_list에서 확인되어 열지 않았습니다. src/radarsim/types.py, src/radarsim/scenarios.py, src/radarsim/runner/core.py는 키워드 검색(frame·EnuFrame) 범위로만 확인했습니다. if_list.md 전문(671행)은 발췌만 읽었습니다.
