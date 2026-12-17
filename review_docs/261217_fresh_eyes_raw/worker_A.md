### 발견
- ID: A-01 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1207 / 인용: "왼쪽 위 화소 모서리가 (127.1105°, 37.620667°) ± 1e-9°" / 두 파일의 실제 tie 위도는 37.620666666666665°(source_data_20261217.txt:9, 재판독 확인)라서 37.620667°와 3.3e-7° 차이가 납니다. 허용치 1e-9°보다 330배 크므로, 정상 판독기여도 이 수락 기준을 통과할 수 없습니다. / 제안: 기준값을 37.620666666…°(= 원 타일 원점 − 16552/12000°)로 적거나, 허용치를 반올림 자릿수에 맞추십시오.
  의존: 없음
- ID: A-02 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1207 / 인용: "영역 안 분류별 화소 수가 `evidence_pack/p1_volume/source_data/source_data_20261217.txt`의 값과 같다" / 증적에 있는 화소 수는 잘라 낸 창 전체(263×309)의 값({10: 51542, …})뿐이고, GEOREG0 값은 반올림한 백분율({10: 15.8, …} % of 3672)뿐입니다. 그래서 "영역"이 무엇인지도, 영역 경계에 걸친 화소를 넣을지(stats.py는 int 절사)도 정해지지 않아 기준값을 고정할 수 없습니다. / 제안: 영역과 화소 포함 규칙을 정의하고, 그 규칙의 분류별 정수 화소 수를 증적에 기록하십시오.
  의존: 없음
- ID: A-03 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1213 / 인용: "분류별 지면 부산란체 비율이 영역 안 분류별 화소 비율 대비 ±1 %p이고" / P1-4 제약은 "건물 윤곽 안의 지형 부산란체는 만들지 않습니다"(assumptions_and_constraints_p1.md:232)이고, 부산란체 밀도는 경사면 면적(P1-D1, :12)에 비례합니다. GEOREG0는 건물지가 82 %이므로 건물지 분류의 부산란체 비율이 화소 비율보다 체계적으로 낮아져 ±1 %p를 넘을 가능성이 큽니다. REQ-048(:1350)은 같은 비교에서 "지붕·벽 화소를 뺀 지면 기준"을 두었으나 이 기준에는 그런 단서가 없습니다. / 제안: 비교 분모를 건물 윤곽 밖·면적 가중 화소 비율로 정의하십시오.
  의존: 없음
- ID: A-04 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1263 / 인용: "k_z h_v < π라 위상이 감기지 않습니다" / L 대역 GEOM0(R = 7071 m, θ = 45°)에서 B⊥ = 20 m이면 k_z = 0.218 rad/m이고 k_z·h_v = 0.218 × 15 = 3.27 rad > π입니다(rvog_20261217.txt의 "kz  0.218"로 재계산). 예측 위상 중심의 위상(k_z·h_c ≈ 2.10 rad)이 π보다 작아 결론은 맞지만, 근거로 든 부등식은 거짓입니다. / 제안: 근거를 "k_z·h_c < π"로 고치거나, B⊥ 상한을 k_z h_v < π(B⊥ < 19.2 m)에 맞추십시오.
  의존: 없음
- ID: A-05 / 축: 오류 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p1.md:330 / 인용: "실현 가능성 계산의 평균 제곱 기울기가 Cox·Munk 깨끗한 해면 값과 10 % 안에서 맞았으나(U10 5·10·15 m/s)" / 증적 bragg_elfouhaily_20261217.txt의 mss는 0.0317/0.0286, 0.0605/0.0542, 0.0845/0.0798입니다. 차이는 +10.8 %, +11.6 %, +5.9 %이므로 U10 5·10 m/s에서는 10 %를 넘습니다(스크립트를 다시 실행해 출력이 같음을 확인함). / 제안: "5.9 ~ 11.6 % 크다"처럼 실제 값으로 고치십시오.
  의존: 없음
- ID: A-06 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1234 / 인용: "독립 셀 ≥ 10⁴입니다." / 공통 조건(:1186)에 aperture_fraction이 없습니다. P1-3 공통값 ρ_az ≈ 2.26 m(:426)를 쓰면 FOREST0(100 m × 100 m)에서 평가 여백(h_v cot θ + 2 지거리 셀, 2 방위 셀)을 뺀 독립 셀이 look 30°에서 약 161 × 40 = 6.4×10³, 45°에서 약 1.0×10⁴(경계값)입니다. 그래서 선언된 10⁴를 만족하지 못합니다(ρ_az 1.13 m면 1.35×10⁴). / 제안: P1-5 공통 조건에 aperture_fraction을 정하고, 각 look에서 셀 수가 10⁴ 이상임을 보이십시오.
  의존: 없음
- ID: A-07 / 축: 오류 / 심각도: WARN
  위치: rd/requirements.md:1264 / 인용: "독립 셀 ≥ 10⁴입니다." / FOREST1(L 대역 80 MHz, ρ_r = 1.87 m, 지거리 2.65 m, 200 m × 200 m)에서 거리 여백 15·cot45° + 2 × 2.65 = 20.3 m를 양쪽에서 빼면 거리 셀이 약 60개입니다. 그래서 ρ_az 2.26 m면 약 5.1×10³ 셀이고, 10⁴를 넘으려면 ρ_az가 약 1.13 m 이하여야 하는데 그 설정이 명시되지 않았습니다. / 제안: FOREST1의 aperture_fraction(또는 영역 크기)을 정해 셀 수 10⁴를 보장하십시오.
  의존: 없음
- ID: A-08 / 축: 모호함 / 심각도: WARN
  위치: rd/assumptions_and_constraints_p1.md:279 / 인용: "θ = 펄스별 국부 입사각(체적은 수직 기준, 수면은 면 법선 기준)" / 체적의 θ를 "국부 입사각"이면서 "수직 기준"이라고 정의해 기울어진 지형에서 의미가 둘로 갈립니다. 사슬은 "층 위 … 국부 평면 근사로 경로"(:287)를 쓰는데, 경사 α에서 그 경로는 (h_v − z)·cos α / cos θ_loc입니다. 그런데 REQ-048 예측은 "정답 지도의 지형에서 구한 국부 입사각으로 체적 예측식"(requirements.md:1345)이라서 τ²·cos θ·면적 정규화를 어느 θ로 할지 정해지지 않았습니다. / 제안: 경사 지형의 체적 예측식(θ 기준, cos α 인자, 면적 기준)을 한 식으로 정의하십시오.
  의존: 없음
- ID: A-09 / 축: 모호함 / 심각도: WARN
  위치: rd/requirements.md:1313 / 인용: "BOX1 + 앞벽(+y 쪽) 앞에 같은 체적 표적, raytracing {max_order 2, shadow true}, 체적 표적이 있는 config와 없는 config" / 체적 표적은 자기 ground surface(τ²가 곱해짐, :1187)를 가지는데, GROUND0와 겹칠 때 지면이 어느 쪽인지 정해지지 않았습니다. 또 혼합 경로(지면 결맞음 반사 + 부산란체 쌍정)에서 수관 아래 지면 부산란체에 τ²를 곱하는지도 정해지지 않았습니다(Q-54는 "식생은 자기 아래 지면만 감쇠"). 곱한다면 :1327의 "등가 산란체 배열 … 비트 동일"과 모순됩니다. / 제안: 이 장면의 지면 구성과, 다중 반사 경로에서 수관 아래 지면 τ²를 적용하는지를 명시하십시오.
  의존: 없음
- ID: A-10 / 축: 오류 / 심각도: INFO
  위치: rd/requirements.md:1317 / 인용: "열린 수관은 d ≥ H + 10 m입니다(높이 z인 점은 레이더 쪽으로 z·cot θ 옮겨 보임)" / 같은 기하(look 45°, 영상 거리 D = d − z, 가림 조건 d < H − z)로 유도하면, 모든 높이의 원천이 열리는 조건은 D ≥ H·tan θ = 15 m입니다. 25 m는 이 조건에서 유도되지 않습니다. 수락 구역 d ≥ 25 m는 보수적이어서 판정에는 지장이 없습니다. / 제안: 조건을 "d ≥ H tan θ = 15 m"로 적고, 25 m는 여유값이라고 따로 밝히십시오.
  의존: 없음
- ID: A-11 / 축: 오류 / 심각도: WARN
  위치: rd/clarification_log.md:59 / 인용: "내려받은 타일의 sha256, 잘라 내기 검사(Pillow 전체 판독 후 자른 값과 비트 동일)는 `evidence_pack/p1_volume/source_data/`에 있습니다" / source_data_20261217.txt의 check_clip 결과는 "nodata 0" 한 줄(WorldCover)뿐이고, "re-clip byte-identical"도 worldcover_aoi.tif만 있습니다. canopy_height_aoi.tif(nodata 255)의 잘라 내기 검사 기록은 없습니다. / 제안: 수관 높이 파일의 check_clip 출력을 증적에 더하거나, 검사 범위를 WorldCover로 한정해 적으십시오.
  의존: 없음
- ID: A-12 / 축: 오류 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:278 / 인용: "AOI 안 분류 비율은 나무 63 %, 건물지 32 %, 초지 3 %, 농경지 0.7 %, 맨땅 0.4 %, 물 1 화소" / 이 비율은 잘라 낸 창 전체(AOI + 약 200 m 여백, 81 267 화소, source_data_20261217.txt:7·10)의 값입니다. README가 정의한 AOI(127.1125 ~ 127.1342°, 37.6008 ~ 37.6186°)의 값이 아닙니다. / 제안: "잘라 낸 창(AOI + 200 m) 안"으로 고치십시오.
  의존: 없음
- ID: A-13 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1338 / 인용: "농경지 1.6 %, 초지·맨땅 0.3 %" / 증적(source_data_20261217.txt:11)은 초지 0.3 %, 맨땅 0.3 %로 각각 0.3 %입니다(합 0.6 %). 그래서 이 표기는 합계로 읽힐 수 있습니다. / 제안: "초지 0.3 %, 맨땅 0.3 %"로 나누어 적으십시오.
  의존: 없음
- ID: A-14 / 축: 오류 / 심각도: INFO
  위치: evidence_pack/p1_volume/source_data/stats.py:8 / 인용: "v = h[rr, cc][lc[rr, cc] == 10].astype(float); print(\"GEOREG0 tree px\", v.size, \"median height\", np.median(v), \"p95\", np.percentile(v, 95))" / GEOREG0 나무 화소 통계에서 nodata 255를 빼지 않아 출력이 "p95 255.0"으로 오염됐습니다(582 화소 중 34 화소가 nodata). 중앙값 16 m는 nodata를 빼고 다시 계산해도 16 m라 문서 수치는 맞습니다. / 제안: 다른 줄과 같이 h != 255 조건을 더하십시오.
  의존: 없음
- ID: A-15 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1240 / 인용: "두 실행의 평균 σ⁰ 차를 지면 σ⁰ 차(0 dB − (−40 dB))로 나누면" / dB 값의 뺄셈(40 dB)으로 표기했지만, 실제 의도는 선형 차(1 − 10⁻⁴)로 나누는 것입니다. 이 표기는 dB 차로 나누는 것으로 오독될 수 있습니다. / 제안: "선형 지면 σ⁰ 차(1 − 10⁻⁴)"로 적으십시오.
  의존: 없음
- ID: A-16 / 축: 모호함 / 심각도: INFO
  위치: rd/requirements.md:1208 / 인용: "4 × 4 화소 합성 래스터(분류 10·30·50·80이 2 × 2 블록씩, 수관 높이 nodata 1 화소 포함)" / nodata 화소가 어느 분류 블록에 있는지 정하지 않았습니다. canopy_height.codes에 든 분류(10)가 아니면 기본 h_v도 쓰이지 않고 default 집계도 0이 되므로, :1210의 "canopy_height_source.default가 1"이 성립하지 않습니다. / 제안: nodata 화소를 분류 10 블록 안에 두고, 그 config의 codes를 명시하십시오.
  의존: 없음
- ID: A-17 / 축: 환각 / 심각도: INFO
  위치: rd/assumptions_and_constraints_p1.md:325 / 인용: "실제 수관은 줄기·가지 방향이 있어 교차 편파 비가 보통 −6 ~ −8 dB이고" / 정량 주장인데 근거 열에는 "Q-48, RVoG 기본 가정"만 있고, 이 수치의 출처가 없습니다. / 제안: 측정 문헌 출처를 달거나, 정량값을 빼십시오.
  의존: 없음

### UNVERIFIABLE
- ID: U-A01 / 위치: evidence_pack/p1_volume/feasibility/bragg_elfouhaily.py:34–35, :26 ("fm = lpm * jp * np.exp(-0.25 * (k / KM - 1) ** 2)", "ustar = np.sqrt((0.8 + 0.065 * u10) * 1e-3) * u10") / 확인에 필요한 정보: Elfouhaily 외(1997) 원문의 F_m 정의(L_PM·J_p 인자 포함 여부)와 원문이 쓴 u*·C_d 식. 문서 스스로도 기억에서 옮긴 값이라고 밝혔습니다(P1-A43). 논문 서지(JGR 102(C7), 15781–15796, doi 10.1029/97JC00467)는 실재를 확인했습니다: https://archimer.ifremer.fr/doc/00091/20226
- ID: U-A02 / 위치: rd/assumptions_and_constraints_p1.md:329 ("−11.0 dB로 경험식(CMOD 계열)보다 몇 dB 낮고") / 확인에 필요한 정보: C 대역 VV, 30°, U10 10 m/s 풍상의 CMOD5(또는 지정 모델) 값. "몇 dB"의 정량 근거가 문서에 없습니다.
- ID: U-A03 / 위치: rd/requirements.md:1344, :1353 ("식생 영역 경계에서 거리 방향 (max h_v · cot θ + 2 지거리 셀)", "식생 화소가 10³개 이상") / 확인에 필요한 정보: GEOREG0 나무 영역의 공간 분포와 영상 화소 간격, 그리고 max h_v(자료 최대 29 m)를 여백으로 깎은 뒤 남는 화소 수와 독립 셀 수. ±1 dB의 통계 여유는 파일만으로 판정할 수 없습니다.
- ID: U-A04 / 위치: rd/assumptions_and_constraints_p1.md:280 (출처 인용 Attema·Ulaby 1978, Treuhaft·Siqueira 2000, Papathanassiou·Cloude 2001) / 서지는 실재하고 권·호가 일치합니다(https://scilit.com/publications/882d8c26f58c8d810deac5248897f969, https://earthref.org/ERR/62928/, https://cceo.gsfc.nasa.gov/veg3dbiomass/PapCloude2001.pdf). 다만 문서가 원문의 식 번호를 대지 않아, 예측식의 꼴이 원문 식과 같은지는 원문 열람이 필요합니다(P1-A43이 구현 전 대조를 약속함).

### 감사 커버리지
- 읽은 파일:
  - rd/requirements.md: 1~8, 426, 520~580, 680~719, 822~823, 1100~1365, 1609~1636행
  - rd/assumptions_and_constraints_p1.md 전체
  - rd/clarification_log.md: 40~107행
  - rd/problem_statement.md: 100~133행
  - evidence_pack/p1_volume/feasibility/의 4개 파일 전부(두 스크립트를 다시 실행해 출력이 txt와 같음을 확인)
  - evidence_pack/p1_volume/source_data/의 4개 파일 전부(stats.py를 다시 실행함)
  - data/radar_scene/README.md
  - data/radar_scene/worldcover_aoi.tif와 canopy_height_aoi.tif의 태그·sha256(README 값과 일치)
- 못 읽은 파일과 사유: REQ-031·REQ-033 본문은 BOX1·GROUND0 정의 줄과 :952 예측 줄만 대조했습니다. 참조된 review_docs/261128_sar_reference_review.md §5.2 P1-5(L-20)는 매니페스트 밖이라 읽지 않았습니다.
