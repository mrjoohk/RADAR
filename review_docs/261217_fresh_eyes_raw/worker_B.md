### 발견
- ID: B-01 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1263 / 인용: "k_z h_v < π라 위상이 감기지 않습니다." / 같은 행이 인용한 evidence_pack/p1_volume/feasibility/rvog_20261217.txt:5는 B⊥ 20 m에서 "kz  0.218"을 기록합니다. h_v 15 m를 곱하면 k_z h_v = 3.27 rad > π라 적힌 조건은 거짓입니다(B⊥ 20 m에서 위상이 감기지 않는 실제 이유는 위상 k_z·h_c ≈ 2.1 rad < π이기 때문입니다). / 근거를 "arg γ = k_z h_c < π"로 바꾸거나, B⊥ 20 m는 k_z h_v > π임을 적으세요.
  의존: 없음
- ID: B-02 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1207 / 인용: "왼쪽 위 화소 모서리가 (127.1105°, 37.620667°) ± 1e-9°" / 파일의 tie 위도는 37.620666666666665(source_data_20261217.txt:7, 실측 동일)입니다. 37.620667과의 차이가 3.3e-7°라 허용치 1e-9°를 330배 넘으므로, 판독기가 올바르게 동작해도 이 수락 기준은 실패합니다. / 기준값을 16000−16552/12000 꼴의 정확한 값(37.620666666…)으로 쓰거나, 허용치를 반올림 자릿수에 맞추세요.
  의존: 없음
- ID: B-03 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1207 / 인용: "영역 안 분류별 화소 수가 `evidence_pack/p1_volume/source_data/source_data_20261217.txt`의 값과 같다" / 인용한 파일에는 잘라 낸 래스터 전체의 개수("values: {10: 51542, …}", :8)와 GEOREG0의 0.1 % 단위 비율("GEOREG0 {10: np.float64(15.8), …} % of 3672", :12)만 있고, "영역 안" 분류별 화소 수는 없습니다. 이 Given에는 영역도 지정되지 않았습니다. / 대상 영역(파일 전체 또는 GEOREG0)과 그 영역의 정수 개수를 evidence에 기록한 뒤 참조하세요.
  의존: 없음
- ID: B-04 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1213 / 인용: "분류별 지면 부산란체 비율이 영역 안 분류별 화소 비율 대비 ±1 %p이고" / REQ-038(1065행)은 "포함된 건물 윤곽 안(수평 투영)의 점은 버립니다"라고 정합니다. GEOREG0 건물지(50) 82 %는 88동의 윤곽을 포함하므로, 분류 50의 지면 부산란체 비율은 화소 비율보다 체계적으로 낮습니다. REQ-048(1350행)은 같은 비교에서 "(지붕·벽 화소를 뺀 지면 기준)"이라고 이를 빼는데, 이 기준은 빼지 않습니다. / 분모를 "건물 윤곽 밖 화소"로 한정하거나, 윤곽 안 면적을 보정한 예측 비율로 판정하세요.
  의존: 없음
- ID: B-05 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p1.md:301 / 인용: "실제 영역(GEOREG0): 식생 화소 β⁰ 평균이 정답 지도(분류, h_v, 국부 입사각)로 따로 계산한 예측 평균 대비 ±1 dB." / REQ-048(rd/requirements.md:1345, 1352–1353)은 "체적 예측식(REQ-044)의 σ⁰"와 "식생 화소의 σ⁰ 평균"으로 판정합니다. 지형이 있는 장면에서는 β⁰와 σ⁰의 국부 입사각 정규화가 달라, 두 문서가 서로 다른 양을 판정합니다. / 판정량을 하나(σ⁰ 산출물의 정규화 정의 포함)로 통일하세요.
  의존: 없음
- ID: B-06 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1327 / 인용: "다중 반사 등가 산란체 배열(위치, 경로 길이, 진폭)이 비트 동일하다." / 체적 표적의 지면에는 "감쇠 τ²가 곱해짐"(1187행)이고, Q-54는 "식생은 자기 아래 지면만 감쇠시키고"라고 정합니다. BOX1 앞벽(concrete SPM, 재질 면) 앞의 GROUND0는 REQ-034(950행)의 "벽 반사 → 지면 부산란체" 가족(진폭 2Γ·a_s)을 만듭니다. 체적을 바로 그 지면 위에 두므로, a_s에 τ²가 들어가면 진폭이 바뀌어 비트 동일이 깨집니다. 혼합 경로의 a_s에 τ²를 적용하는지는 어디에도 정의되지 않았습니다. / 혼합 경로에서 지면 부산란체 진폭이 τ²를 받는지 명시하고, AC3를 그에 맞추세요.
  의존: 없음
- ID: B-07 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1312 / 인용: "건물 뒤(−y 쪽) 지면에 붙인 체적 표적 80 m(방위) × 60 m(거리), h_v 5 m, κ_e 0.5 dB/m, γ⁰_v −10 dB, 지면 GROUND0" / 체적 표적 스키마(1187행)는 자기 `ground: surface`를 가집니다. "지면 GROUND0"가 체적의 ground 값인지 별도 표적인지 알 수 없습니다. 별도 표적이면 체적 아래 지면이 두 번 생기고, ground 값이면 AC3의 "체적 표적이 없는 config"에서 그 지면이 사라져 경로가 달라집니다. / 체적 표적과 GROUND0의 관계(겹침 금지 또는 ground 생략 규칙)를 명시하세요.
  의존: 없음
- ID: B-08 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1320 / 인용: "d ∈ [2 지거리 셀, 5 m − 2 지거리 셀], 방위 방향 건물 끝에서 2 방위 셀 안쪽인 화소와 d ≥ 25 m인 화소의 β⁰ 평균을 비교하면" / 체적은 거리 방향 60 m인데 "d ≥ 25 m" 구역에는 위쪽 한계가 없습니다. 그래서 체적 밖 GROUND0 화소와 체적 먼 가장자리(1188행의 h_v·cot θ + 2셀 여유를 빼지 않은 화소)가 "열린 수관" 평균에 섞입니다. / 열린 구역을 [25 m, 60 m − (h_v·cot θ + 2셀)]처럼 위쪽 한계와 방위 범위까지 정하세요.
  의존: 없음
- ID: B-09 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1340 / 인용: "80: water(U10 5 m/s, wind_dir_deg 0)" / REQ-043의 water 분류는 "{kind "water", u10_m_s, wind_dir_deg, material(water)}"(1195행)이고, REQ-026은 "water: {salinity_ppt …, temp_c …}(name = water일 때 필수)"(646행)입니다. 수락 config에 material 값이 없어 적힌 그대로면 ConfigError(missing_required)가 납니다. 또 X 대역 water는 if_list.md:128에 따라 DIELECTRIC_EXTRAPOLATED를 내는데, 이 경고는 1350행 허용 목록 {WORKERS_CAPPED, MESH_FACE_GRAZING}에 없습니다. 영역에 코드 80이 없을 때 이 경고를 내는지도 정해지지 않았습니다. / 수락 config에 water material(염도·온도)을 적고, 쓰이지 않는 분류의 경고 발생 여부와 허용 목록을 맞추세요.
  의존: 없음
- ID: B-10 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p1.md:293 / 인용: "정답 지도의 재질 값에 식생(4)·물(5)을 더하고, land_cover를 쓰면 SLC 격자의 수관 높이 지도(truth_canopy_height_m, 식생 밖 0)를 더합니다." / 기존 계약은 "material은 지붕 > 벽 > 지면 우선입니다"(rd/if_list.md:549), TruthMaps material ∈ {0 없음, 1 지면, 2 지붕, 3 벽}, 산출물 truth_maps는 "배열 다섯"(if_list.md:88, 366, P14-D6)입니다. 다음이 정의되지 않았습니다. 4·5가 지형점의 분류에서 오는지, 수관 높이만큼 layover된 위치에서 오는지. 지붕·벽과의 우선순위. 여섯째 배열을 언제 쓰는지(REQ-048 Outputs 1342행에는 조건이 없음). / 4·5의 배정 규칙, 우선순위, 조건부 여섯째 배열을 REQ-048 Constraints에 명시하세요.
  의존: 없음
- ID: B-11 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p1.md:310 / 인용: "| 체적 density | 지거리 해상도 셀당 정수 ≥ 1(기본 10) | ConfigError(out_of_range) |" / 같은 절 287행은 "수평 위치는 P1-3 밀도 규칙(지거리 해상도 셀당 density개, 기본 10)"을 따른다고 합니다. 그런데 P1-3 규칙은 "해상도 셀당 정수 ≥ 10 … SceneError"(27행)이고, 셀은 궤적과 무관한 ρ_r·ρ_az(12행, P1-D1)입니다. 하한(1 대 10), 오류 종류(ConfigError 대 SceneError), 셀 정의(지거리 대 ρ_r·ρ_az)가 서로 다릅니다. / P1-3 규칙을 그대로 쓸지 체적 전용 규칙을 둘지 정하고, 하한·오류·셀 정의를 하나로 맞추세요.
  의존: 없음
- ID: B-12 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p1.md:330 / 인용: "실현 가능성 계산의 평균 제곱 기울기가 Cox·Munk 깨끗한 해면 값과 10 % 안에서 맞았으나(U10 5·10·15 m/s)" / 근거 파일 bragg_elfouhaily_20261217.txt:38–39는 "mss 0.0317  Cox-Munk 0.0286"(+10.8 %)와 "mss 0.0605  Cox-Munk 0.0542"(+11.6 %)를 기록합니다. 세 풍속 중 둘이 10 %를 넘으므로 이 주장은 증적과 맞지 않습니다. / 실제 차이(최대 약 12 %)를 적으세요.
  의존: 없음
- ID: B-13 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1198 / 인용: "지면 부산란체마다 분류 코드와 모델 종류, 체적 부산란체 집합(REQ-044), 수면 부산란체(REQ-046)" / REQ-044의 체적 부산란체는 다각형 표적(1187행 vertices, base_z_m) 기준으로 정의됩니다. geo 표적에서 분류가 volume인 화소 영역에 체적 부산란체를 어떻게 배치하는지(지형 삼각형마다인지, 지면 부산란체마다인지, 화소마다인지, 층 위 면과 경로를 기울어진 지형에서 어떻게 정하는지)는 1201행 규칙에 없습니다. 1201행 규칙은 지면 부산란체의 분류만 다룹니다. / geo 표적에서 체적 부산란체를 만드는 규칙(위치 표본, 밀도 기준 면, 난수 순서)을 Constraints에 명시하세요.
  의존: 없음
- ID: B-14 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1344 / 인용: "식생 영역 경계에서 거리 방향 (max h_v · cot θ + 2 지거리 셀), … 부엽 보호(REQ-041)는 같은 방식으로 적용합니다." / "max h_v"의 범위(장면 전체인지 해당 식생 패치인지)와 θ(개구 중심 입사각인지 국부 입사각인지)가 정의되지 않았습니다. REQ-041의 부엽 보호(1163행)는 그림자 화소에 대해 "지면 화소 β⁰ 평균보다 10 dB 넘게 낮은" 누설로 정의되어 있어, 식생 화소에 적용할 기준값이 불명입니다. / 두 항목의 범위와 식생 화소용 부엽 보호 기준을 명시하세요.
  의존: 없음
- ID: B-15 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1626 / 인용: "정답 지도가 두 백엔드에서 비트 동일하다." / 등가 config에는 FOREST0와 WATER0(다각형 장면)가 들어 있습니다. 그런데 정답 지도는 GeoScene에서만 만들어집니다(rd/if_list.md:551, 554 "geo_scene 없이 호출 … TruthMapError"). 그래서 이 판정은 REQ-048 config에만 적용됩니다. / "geo 표적이 있는 config(REQ-048)에 한해"로 범위를 한정하세요.
  의존: 없음
- ID: B-16 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1356 / 인용: "P1-4 GEOREG0 기록과 SLC·정답 지도 다섯이 비트 동일하다(REQ-049)." / 참조한 REQ-049의 회귀 기준은 "raw(있으면)·SLC·σ⁰ sha256"(1623행)뿐이고 정답 지도 해시는 기록·판정하지 않습니다. 그래서 REQ-048이 REQ-049에 기대는 정답 지도 회귀를 받쳐 주는 기록이 없습니다. / REQ-049 회귀 기록에 GEOREG0 정답 지도 다섯의 sha256을 넣으세요.
  의존: 없음
- ID: B-17 / 축: 오류 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:278 / 인용: "AOI 안 분류 비율은 나무 63 %, 건물지 32 %, 초지 3 %, 농경지 0.7 %, 맨땅 0.4 %, 물 1 화소이고" / 이 비율은 source_data_20261217.txt:8의 래스터 전체(81 267 화소)로 계산한 값입니다. 그 래스터는 "AOI + about 200 m margin"(:6)으로 자른 것이라 AOI 자체의 비율이 아닙니다. 같은 행의 "수관 높이 중앙값은 AOI 23 m"도 같습니다. / "AOI + 200 m 잘라 낸 영역"으로 고쳐 쓰세요.
  의존: 없음
- ID: B-18 / 축: 오류 / 심각도: INFO
  위치: evidence_pack/p1_volume/source_data/stats.py:12 / 인용: "v = h[rr, cc][lc[rr, cc] == 10].astype(float); print("GEOREG0 tree px", v.size, "median height", np.median(v), "p95", np.percentile(v, 95))" / 전체 분류 통계(같은 파일)와 달리 nodata 255를 빼지 않아, 출력이 "p95 255.0"(source_data_20261217.txt:21)입니다. 재계산하니 nodata 34화소를 빼도 중앙값은 16.0이라 문서 값(16 m)은 유지되지만, p95는 의미가 없습니다. / GEOREG0 통계에서도 h != 255를 걸러 다시 기록하세요.
  의존: 없음
- ID: B-19 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1338 / 인용: "GEOREG0는 건물지 82 %, 나무 16 %, 농경지 1.6 %, 초지·맨땅 0.3 %입니다." / 증적(source_data_20261217.txt:12)에서 초지(30)와 맨땅(60)은 각각 0.3 %로, 합하면 0.6 %입니다. / "초지 0.3 %, 맨땅 0.3 %"로 쓰세요.
  의존: 없음
- ID: B-20 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1240 / 인용: "두 실행의 평균 σ⁰ 차를 지면 σ⁰ 차(0 dB − (−40 dB))로 나누면" / 나눗셈 분모는 선형 차 1 − 10⁻⁴이어야 하는데, 표기는 dB 차(40 dB)로 읽힙니다. 이 식에 쓰는 κ_e의 Np/m 환산도 REQ에는 없고 A&C 279행에만 있습니다. / 분모를 "선형 σ⁰ 차(1 − 10⁻⁴)"로 적으세요.
  의존: 없음
- ID: B-21 / 축: 모호함 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:307 / 인용: "| h_v | 0 < h_v ≤ 60 m | ConfigError(out_of_range) |" / 이 범위는 config 값에만 적용됩니다. 수관 높이 자료의 화소 값(uint8, nodata 255를 빼면 최대 254 m)이 60 m를 넘을 때의 동작은 경계 조건표와 REQ-043 1201행에 없습니다. / 자료 값이 범위를 넘을 때의 동작(거부, 잘라 냄, 기본값 대체)을 경계 조건표에 더하세요.
  의존: 없음
- ID: B-22 / 축: 모호함 / 심각도: INFO
  위치: rd/problem_statement.md:128 / 인용: "토지 피복 자료가 없습니다(`SAR_TERRAIN`의 OSM은 건물만, Q-42)." / Q-50·Q-53(clarification_log.md:56, 59)으로 WorldCover·ETH 자료를 받았지만 문제 정의는 그대로입니다. 130행 "범위 밖(잠정, 명확화에서 확정합니다)"도 Q-48 ~ Q-54에서 확정되지 않았습니다. / 확정된 결정으로 갱신하거나, 범위 밖 항목의 확정 위치를 적으세요.
  의존: 없음

### UNVERIFIABLE
- ID: U-B01 / 위치: data/radar_scene/README.md:31, rd/clarification_log.md:58 ("doi 10.3929/ethz-b-000609802") / 웹 검색으로 이 데이터셋 DOI의 실재를 확인하지 못했습니다. 검색 결과에서는 논문 DOI 10.1038/s41559-023-02206-6과 CC BY 4.0 라이선스만 확인됐습니다(https://research-collection.ethz.ch/handle/20.500.11850/636572?show=full, https://langnico.github.io/globalcanopyheight). ETH Research Collection의 데이터셋 기록을 직접 열람해야 합니다.
- ID: U-B02 / 위치: rd/assumptions_and_constraints_p1.md:329 ("경험식(CMOD 계열)보다 몇 dB 낮고") / C 대역 VV, 30°, 10 m/s 풍상의 CMOD5 값이 출처 없이 비교되었습니다. CMOD5 원문 또는 계산값이 필요합니다.
- ID: U-B03 / 위치: rd/requirements.md:1258, 1264 (FOREST1 "독립 셀 ≥ 10⁴") / L 대역 지거리 셀은 약 2.65 m(c/2B / sin 45°)이고, 평가 영역은 약 160 m × 196 m입니다. FOREST1에 aperture_fraction이 정해지지 않아 방위 셀 크기를 알 수 없고, 그래서 10⁴ 셀 달성 여부를 판정할 수 없습니다. L 대역 방위 해상도의 기본 처리 개구와 안테나 길이가 필요합니다.
- ID: U-B04 / 위치: rd/assumptions_and_constraints_p1.md:290, 330 (Elfouhaily 상수, C_d = (0.8 + 0.065 U10)·10⁻³) / 문서 스스로 "기억에서 옮긴 값"이라고 적었습니다. Elfouhaily 외(1997) 원문의 식 번호와 상수 대조가 필요합니다.
- ID: U-B05 / 위치: evidence_pack/p1_volume/source_data/source_data_20261217.txt:2–5 (내려받기 URL, 원 타일 sha256) / 원 타일은 임시 폴더에만 있었습니다. 그래서 원 타일 sha256과 "Pillow crop of the source: True"를 재현할 수 없습니다. 원 타일 사본이 필요합니다.

### 감사 커버리지
- 읽은 파일:
  - rd/requirements.md: 819–1637행. P1-1·P1-4·P1-5 절, NFR, REQ-049를 읽었고, REQ-017·REQ-026 관련 행과 GEOM0·BANDSET 정의는 검색으로 확인했습니다.
  - rd/assumptions_and_constraints_p1.md: 전체.
  - rd/clarification_log.md: 전체.
  - rd/problem_statement.md: 80–134행.
  - data/radar_scene/README.md: 전체.
  - evidence_pack/p1_volume/: source_data_20261217.txt, stats.py, check_clip.py, rvog.py, rvog_20261217.txt, bragg_elfouhaily.py, bragg_elfouhaily_20261217.txt.
  - rd/if_list.md: 20–35, 535–560행과 TruthMaps·scene_geo·경고·violated_rule 검색 결과.
  - rd/uf.md: density·ScatteringSpec 검색 결과만.
- 수행한 실측(읽기 전용):
  - 두 래스터의 sha256을 계산했고 README 값과 일치했습니다.
  - shape (263, 309), 분류별 개수, tie·scale·nodata, GEOREG0 나무 화소 중앙값(nodata 포함·제외 모두 16.0)을 확인했습니다.
  - k_z·h_v를 재계산했습니다(B⊥ 20 m에서 3.27 rad).
- 못 읽은 파일과 사유:
  - rd/requirements.md 1–818행(REQ-001 ~ REQ-030 본문): 검색으로 필요한 행만 확인했습니다.
  - rd/uf.md 전체: 대조용이라 검색만 했습니다.
  - evidence_pack/p1_volume/source_data/clip_cog.py: 출력 기록만 확인했습니다.
  - review_docs/261128_sar_reference_review.md(L-20 근거): 매니페스트 밖입니다.
  - 내려받은 원 타일: 저장소에 없습니다.
