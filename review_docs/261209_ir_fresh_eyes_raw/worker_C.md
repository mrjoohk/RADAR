### 발견
- ID: C-01 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:729 / 인용: "W·H > 16384: RenderError(\"raster_too_large\")" / 설명: 같은 UF의 입력(uf.md:718 "W: int, H: int(표본 격자 크기 ≤ 16384)")은 변마다 상한인데 Edge Case는 넓이 W·H로 거부한다. 이대로면 128×128을 넘는 격자(UF-04-04의 Hs·Ws ≤ 6×10⁷, UF-04-07의 8192²)가 모두 거부되어 렌더링 사슬이 동작하지 않는다. / 제안: Edge Case를 "W > 16384 또는 H > 16384"로 고쳐 입력 계약과 맞춘다.
  의존: 없음

- ID: C-02 / 축: 억지 / 심각도: WARN
  위치: rd/ir/uf.md:1246 / 인용: "τ_v(θ) = exp(−β·h_sensor/cos θ), L_path = (1 − τ_v)·B_λ(T_air)입니다. τ_s = exp(−β·H_s/cos θ_s)" / 설명: 한 "균질층" 모델 안에서 시선 경로는 β가 센서 고도(최대 15 km)까지 일정하다고 보고, 태양 경로와 E_sky는 척도고도 H_s(기본 2000 m)까지의 기둥만 쓴다. 그래서 h_sensor > H_s이면 천저 시선 광학두께가 대기 전체 수직 기둥보다 커져 연직 분포가 서로 모순된다(requirements.md:240-241도 같다). / 제안: 시선 광학두께를 β·H_s·(1 − e^{−h_sensor/H_s})/cos θ처럼 같은 연직 분포에서 유도하거나, 두 경로에 다른 분포를 쓰는 근거를 적는다.
  의존: 없음

- ID: C-03 / 축: 모호함 / 심각도: WARN
  위치: rd/ir/uf.md:66 / 인용: "단위 접미사(_um → ×1e-6 m, _mm → ×1e-3 m, _deg → rad, _urad → ×1e-6 rad)로 변환하고" / 설명: config에는 netd_mk, fpn_gain_pct, extinction_per_km(uf.md:18-21)도 있는데 변환 규칙과 담당 UF가 정해져 있지 않다. 소비하는 쪽은 각각 NETD를 K로(uf.md:1624 "N(0, NETD·dn_per_k)"), σ_g를 비율로(uf.md:1574), β를 1/m로(uf.md:1242 "beta: float64 [L] 1/m") 가정해서, 그대로 구현하면 잡음 1000배, FPN 100배, 소광 1000배 오차가 날 수 있다. / 제안: UF-01-02 변환표에 _mk → ×1e-3 K, _pct → ×1e-2, _per_km → ×1e-3 m⁻¹를 추가하거나, 소비 UF에 변환 책임을 명시한다.
  의존: 없음

- ID: C-04 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:1527 / 인용: "가중 W는 SW 대역이면 B(λ, 5772 K)·D, MW·LW면 B(λ, T_ref)·D입니다." / 설명: A8(assumptions_and_constraints.md:115)은 가중 스펙트럼을 "흑체 × 응답"으로 정의하는데, UF-08-02는 응답 R 대신 검출기 가중 D(η·λ/hc 또는 α)를 쓴다. 응답 표가 평탄하지 않거나 photon 검출기의 λ 인자가 붙으면 다색 회절 MTF 가중이 문서마다 달라진다. / 제안: A8과 UF-08-02 가운데 하나로 가중 정의(R·D, R, D 중 무엇인지)를 통일한다.
  의존: 없음

- ID: C-05 / 축: 모호함 / 심각도: WARN
  위치: rd/ir/uf.md:1313 / 인용: "대역량 l_band = Σ_j w_j R_j L_j, l_det = Σ_j w_j D_j L_j." / 설명: 검출기 신호 l_det에는 상대 응답 R_j가 빠져 있다. 그래서 spectral.response 표(필터 형상)를 qe 스칼라와 함께 주면 DN은 필터 형상을 무시하고, radiance_ap·밝기온도(R 가중)와 DN(R 미가중)이 서로 다른 분광으로 계산된다. response와 qe_table의 역할 구분이 정의되어 있지 않다. / 제안: l_det에 R_j를 곱할지, 아니면 response 표가 곧 QE라는 규칙을 명시하고 qe와 함께 주면 거부할지 정한다.
  의존: 없음

- ID: C-06 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:146 / 인용: "positions: float64 [2,3] m ENU(첫·마지막 프레임 플랫폼 위치, UF-03-07 순수 함수로 계산)" / 설명: 시야 하향 검사와 view_zenith_range는 첫·마지막 프레임에서만 계산한다. 응시점 위를 지나는 직선 비행이나 Hermite 보간 외부 궤적에서는 중간 프레임의 시선 천정각이 이 범위를 벗어나거나 수평선 위를 향할 수 있다. 그런데 UF-04-05(uf.md:822 "IF-01이 거부했으므로 방어적")와 UF-06-04/05의 표 피복 검사는 이 범위가 모든 프레임을 덮는다고 전제한다. / 제안: 모든 프레임(또는 충분히 촘촘한 시각 표본)의 자세로 시야 검사와 범위를 계산하거나, 전제가 성립하는 궤적 조건을 명시한다.
  의존: 없음

- ID: C-07 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:891 / 인용: "K ≤ w·P + bias면 일사입니다. bias = 1.5·texel·min(tan θ_i, 10)" / 설명: 지도 키 K는 float32로 반올림한 q이고(uf.md:711) 비교 대상 w·P는 float64다. 태양을 정면으로 받는 면(θ_i = 0)에서는 bias = 0이라, 반올림이 올림으로 떨어지는 텍셀에서 자기 그림자(acne)가 생긴다. / 제안: bias에 float32 양자화 상수항(예: |q|·2⁻²³의 몇 배)을 더하거나, 비교도 float32 키 기준으로 정의한다.
  의존: 없음

- ID: C-08 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:366 / 인용: "θ_r 128점 Gauss–Legendre × φ_r 256점 수치 적분으로 미리 구하고" / 설명: σ_l 하한은 0.5°인데(uf.md:360), 격자 간격은 θ_r 평균 약 0.70°, φ_r 1.41°로 엽 폭보다 넓어 N(θ_i)의 적분 오차가 % 수준이 될 수 있다. 그러면 독립 구적법(UF-10-07)으로 잰 ρ_DHR가 1 − ε에서 s_f·(N 오차)만큼 벗어나, 수락 허용치 ±1e-4(assumptions_and_constraints.md:71)를 지키지 못할 수 있다. / 제안: N(θ_i) 적분을 거울 방향 주변 적응 세분이나 σ_l 의존 점 수로 바꾸거나, σ_l 하한을 격자 해상도에 맞게 올린다.
  의존: 없음

- ID: C-09 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:1170 / 인용: "에너지 잔차는 Σ q_surf·dt + 뒷면 유속 − Σ C ΔT를 면별로 누적해" / 설명: 첫 항과 셋째 항은 J/m²인데 "뒷면 유속"은 W/m²라 차원이 맞지 않는다. 이 값은 진단값 energy_residual_rel과 통합 시험의 판정 근거다. / 제안: "뒷면 유속·dt"로 고치고 부호 규약(유입 +)을 명시한다.
  의존: 없음

- ID: C-10 / 축: 모호함 / 심각도: WARN
  위치: rd/ir/uf.md:1271 / 인용: "e_sky·l_path는 표의 최대 θ_s 행이 90° 이상을 덮을 때만 허용" / 설명: 태양이 수평선 아래이고 표가 90° 이상을 덮지 않을 때의 동작(오류인지, 값 0인지, 끝값인지)이 정의되어 있지 않다. UF-06-05는 "모든 프레임이 야간: θ_s 피복 검사 생략"(uf.md:1299)이라 사전 검증도 빠진다. / 제안: 야간 프레임에서 표가 θ_s ≥ 90°를 덮지 않을 때의 처리를 하나로 정하고, UF-06-05 검사 규칙에도 반영한다.
  의존: 없음

- ID: C-11 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:1394 / 인용: "chunk: int(기본 2¹⁶)" / 설명: if_list.md:239는 같은 분광 적분 묶음의 기본값을 "기본 2¹⁸ 표본 × L"로 적어 두 문서의 수치가 다르다. 묶음 크기는 메모리 상한(8 GB)과 직결된다. / 제안: 두 문서의 기본 묶음 크기를 하나로 맞춘다.
  의존: 없음

- ID: C-12 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:1348 / 인용: "T = 100 ~ 3000 K, 1 K 간격 표로 만들고(실행당 1회 캐시), 단조 보간으로 초기값을 얻습니다." / 설명: if_list.md:240은 "0.01 K 간격) 단조 보간 + Newton 2회"인데 UF-07-02는 1 K 간격 + Newton 3회(uf.md:1349)다. 역산 알고리즘의 수치 규약이 문서마다 다르다. / 제안: 표 간격과 Newton 횟수를 한 정본으로 통일한다.
  의존: 없음

- ID: C-13 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:720 / 인용: "key: float32 [H,W](빈 표본 −inf), tri_id: int32 [H,W](빈 표본 −1)" / 설명: if_list.md:166의 엔진 계약은 "(depth float64 [H,W], tri_id int32 [H,W])"와 "원자적 최소 깊이"다. 반면 UF-04는 float32 키, q 최대(uf.md:711 "q가 가장 큰 삼각형"), atomicMax(uf.md:751)로 반환형, 정밀도, 비교 방향이 모두 다르다. / 제안: if_list의 RasterEngine 계약을 UF-04 래스터 공통 규약(float32 q 최대 + 작은 tri_id)으로 갱신하거나 그 반대로 통일한다.
  의존: 없음

- ID: C-14 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:939 / 인용: "상반구(z > 0)에 Fibonacci 격자 방향 D개를 놓고 각 방향의 입체각은 2π/D입니다." / 설명: if_list.md:159는 입력을 "directions: float64 [D,3](코사인 가중 반구)"로 정의한다. UF-04-10은 균등 입체각 방향에 max(0, n·ω)를 따로 곱하므로(uf.md:940), if_list 계약대로 코사인 가중 방향을 넘기면 cos가 두 번 곱해진다. / 제안: 방향 분포(균등 입체각인지 코사인 가중인지)와 가중식을 두 문서에서 일치시킨다.
  의존: 없음

- ID: C-15 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:1017 / 인용: "원거리 면은 영역마다 1개 + 배경 1개입니다." / 설명: if_list.md:73은 "far_ground: material_idx → facet", D-IR6(if_list.md:376)은 "소재별 원거리 지면"으로 소재 단위로 정의한다. 같은 소재에 고정 온도가 다른 두 영역이 있으면 매핑이 모호하고 면 개수도 달라진다. / 제안: 원거리 면 단위(영역별인지 소재별인지)를 하나로 정하고 ThermalFacets.far_ground 키 형식을 맞춘다.
  의존: 없음

- ID: C-16 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:148 / 인용: "gsd_aim_m: (float64, float64) = (R·IFOV, R·IFOV/cos θ_v,aim)" / 설명: uf.md:6은 공유 자료형의 정본을 if_list로 선언하는데, if_list.md:58은 "gsd_aim_m: float64" 스칼라다. config 기본값 "shadow_texel_m (= min(gsd_aim)/(2s))"(uf.md:20)은 튜플을 전제한다. / 제안: IrDerived.gsd_aim_m 형식을 if_list와 uf.md에서 통일한다.
  의존: 없음

- ID: C-17 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:1449 / 인용: "s가 짝수면 중심 기준 ±s/2 표본(경계 공유) (s + 1) × (s + 1) 블록에 사다리꼴 가중(끝 ½)을 써서" / 설명: if_list.md:235는 radiance_ap를 "화소 안 s × s 표본 l_band 평균"으로 정의해, 기본값 s = 4에서 두 문서의 평균 방식과 결과값이 다르다. / 제안: if_list의 radiance_ap 정의를 UF-07-06 규칙으로 갱신한다.
  의존: 없음

- ID: C-18 / 축: 오류 / 심각도: INFO
  위치: rd/ir/uf.md:548 / 인용: "e_sun(earth_sun_au: float) → float64 [L] W/(m²·m) ≥ 0" / 설명: if_list.md:69는 "e_sun(lam_m [L], earth_sun_au)"이고, 방사율·BRDF 평가 함수도 if_list.md:60은 lam_m 인자를 받지만 uf.md:332 "emissivity(cos_theta: float64 [N])"·uf.md:363은 받지 않는다. 공유 자료형의 메서드 서명이 서로 다르다. / 제안: 격자를 생성 시점에 묶는지 호출 인자로 받는지 정해 서명을 통일한다.
  의존: 없음

- ID: C-19 / 축: 오류 / 심각도: WARN
  위치: rd/ir/uf.md:1023 / 인용: "S가 제곱수가 아님: ⌈√S⌉² 표본을 만든 뒤 앞 S개 사용(결정적)" / 설명: 층화 격자에서 앞 S개만 쓰면 표본이 면의 일부 층에 몰려, 일사 비율·조망 계수의 면 평균이 공간적으로 편향된다. / 제안: 제곱수가 아닌 S를 거부하거나, 층을 고르게 솎는 규칙(예: 등간격 선택)을 쓴다.
  의존: 없음

- ID: C-20 / 축: 억지 / 심각도: WARN
  위치: rd/ir/uf.md:1399 / 인용: "l_band = L·(w R), l_det = L·(w D)를 행렬-벡터 곱으로 줄입니다. 묶음 안 합 순서는 λ 오름차순으로 고정합니다." / 설명: 행렬-벡터 곱(BLAS/cuBLAS)은 내부 합산 순서를 호출자가 고정할 수 없다. 따라서 "묶음 크기만 다른 두 호출: 결과 비트 동일"(uf.md:1402)과 D-IR8의 비트 동일 보장은 근거 없이 단정한 것이다. / 제안: 고정 순서 누적 루프를 명시하거나, 비트 동일 대신 허용 오차 기준으로 바꾼다.
  의존: 없음

- ID: C-21 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/uf.md:1649 / 인용: "T_ref 흑체가 시야를 채우고 대기가 없을 때의 P(T)" / 설명: 같은 기호 T_ref가 UF-08-02(uf.md:1527)에서는 optics.weight_t_ref_k, UF-08-07에서는 detector.netd_ref_k로 보이는데, 어느 키인지 명시되지 않았다(두 키 모두 기본 300 K, uf.md:17·19). / 제안: 두 UF에서 T_ref가 가리키는 config 키를 명시한다.
  의존: 없음

- ID: C-22 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/uf.md:1169 / 인용: "예열 구간에서는 초기 T_air + 10 K인 탐침 사본을 같은 일괄 풀이에 붙여" / 설명: 탐침의 초기값만 있고 본 해의 초기 온도 분포(전 절점 T_air인지 등)가 어느 UF에도 정의되어 있지 않다. / 제안: UF-05-07에 본 해의 초기 조건을 명시한다.
  의존: 없음

- ID: C-23 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/uf.md:1070 / 인용: "지면 셀의 총 두께 < 3·√(2κ_eff/ω)이면 경고 THERMAL_DEPTH_SHALLOW" / 설명: 다층에서 κ_eff를 어떻게 계산하는지(두께 가중 평균, 직렬 합성 등) 정의가 없다. / 제안: κ_eff 산식을 명시한다.
  의존: 없음

- ID: C-24 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/uf.md:523 / 인용: "겉보기 고도 > −1°에서만 더합니다" / 설명: Sæmundsson 식은 참고도(true altitude)를 입력으로 받는다. 적용 조건을 굴절을 더한 뒤에야 알 수 있는 겉보기 고도로 걸면 판정 순서가 순환된다. / 제안: 적용 조건을 참고도 기준 임계로 바꾼다.
  의존: 없음

- ID: C-25 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/uf.md:1870 / 인용: "bin의 sinc(1/4) 보정을 나눕니다" / 설명: 1/4 화소 bin의 MTF 감쇠는 주파수에 따라 달라지는 sinc(ν/4)인데, 상수처럼 적혀 있다. 미분(차분) 연산에 대한 보정 여부도 적혀 있지 않다. / 제안: 보정식을 sinc(ν·Δ_bin)(ν cyc/px)으로 명시하고, 차분 보정 포함 여부를 적는다.
  의존: 없음

- ID: C-26 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/uf.md:677 / 인용: "K = 1(직선): radarsim 함수가 1개 시각을 받는지 확인 시험, 안 받으면 2개로 만들어 첫 행만 반환" / 설명: 동작이 설계 단계에서 정해지지 않았다. 두 번째 시각을 어떻게 만드는지(간격)도 정의되어 있지 않다. / 제안: 재사용 함수의 K = 1 동작을 확인한 결과로 한 가지 경로를 확정한다.
  의존: 없음

- ID: C-27 / 축: 억지 / 심각도: INFO
  위치: rd/ir/uf.md:598 / 인용: "위쪽 기준은 ẑ이고, |f̂·ẑ| > 0.99면 속도의 수평 성분을 정규화해 씁니다." / 설명: 영상열 중에 임계(천저 약 8.1°)를 넘으면 위쪽 기준이 ẑ에서 속도 방향으로 바뀌어, 측방·후방 응시에서는 영상 roll이 최대 90 ~ 180° 불연속으로 바뀐다. 이 불연속을 다루는 규칙이나 근거가 없다. / 제안: 실행 내 기준을 고정하거나 연속 전환 규칙을 정의한다.
  의존: 없음

- ID: C-28 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/uf.md:939 / 인용: "방향마다 UF-04-07(방향 = 그 하늘 방향)로 깊이 지도를 만들고 UF-04-08로 표본점 가림을 판정합니다." / 설명: UF-04-07의 입력은 "sun: SunState(below_horizon = false)… texel_m"(uf.md:863)인데, 하늘 방향을 SunState로 넘기는 방법과 이때 쓸 texel_m의 출처가 정의되어 있지 않다. / 제안: UF-04-07/08 입력을 방향 벡터로 일반화하고, SVF용 texel_m 규칙을 명시한다.
  의존: 없음

- ID: C-29 / 축: 오류 / 심각도: INFO
  위치: rd/ir/uf.md:66 / 인용: "time_utc는 ISO 8601 `Z` 또는 `+00:00`만 받아" / 설명: 같은 문서 config 표(uf.md:14 "time_utc: str ISO 8601 `Z`")와 assumptions_and_constraints.md:84 "ISO 8601 UTC(`Z`)"는 `Z`만 허용한다. / 제안: 허용 형식을 한쪽으로 통일한다.
  의존: 없음

- ID: C-30 / 축: 모호함 / 심각도: INFO
  위치: rd/ir/uf.md:96 / 인용: "photon이면 t_int_s ≤ 1/frame_rate_hz를 검사합니다." / 설명: frame_rate_hz 대신 times_utc를 줄 때(UF-01-03 규칙상 둘 중 하나) 적분시간 상한 검사 기준이 정의되어 있지 않다. / 제안: times_utc의 최소 간격을 기준으로 검사하는 등 규칙을 정한다.
  의존: 없음

### UNVERIFIABLE
- ID: CU-01 / 위치: rd/ir/uf.md:38, 672, 1699, 1770, 1793, 2086, 2109, 2180 (`radarsim.config.validate.load_config_source`, `radarsim.trajectory.straight_line_trajectory`·`check_state_vectors`·`hermite_interpolate`, `radarsim.runner.array_store.allocate_array_store`, `radarsim.products.metadata.validate_metadata`·`write_arrays`, `radarsim.runner.core.select_backend`, `StateVectors.to_bytes`, radarsim runner 피크 RSS 함수) / 확인에 필요한 정보: 매니페스트 밖 src/radarsim/ 소스에서 각 API가 있는지와 그 서명·heading 규약·K = 1 지원 여부
- ID: CU-02 / 위치: rd/ir/uf.md:336 ("R_h·R_v(RADAR REQ-026 식)") / 확인에 필요한 정보: 매니페스트 밖 RADAR rd/requirements.md의 REQ-026 프레넬 식 원문(부호 규약 e^{jωt}과 일치하는지)
- ID: CU-03 / 위치: rd/ir/uf.md:1939 ("기준 예제(NREL SPA 보고서 예제, 원문 대조 후 상수 확정)") / 확인에 필요한 정보: 기준 예제의 시각·위치·천정각·방위각 값이 파일에 없어, 수치가 공개 값과 맞는지 판정할 수 없음. 상수가 확정된 뒤의 evidence_pack/ir/solar/ 기록이 필요함
- 참고(웹 검증, 결함 아님): Michalsky(1988), Solar Energy 40(3):227–235가 실재하고 1950–2050 적용 범위가 맞음을 확인함(https://eurekamag.com/research/088/310/088310615.php, https://solposx.readthedocs.io/en/latest/generated/solposx.solarposition.michalsky.html). Sæmundsson 굴절식이 참고도 입력·arcmin 출력이며 1.02/tan(h + 10.3/(h + 5.11)) 형태임을 확인함(https://Www.Wikipedia.org/wiki/Atmospheric_refraction, https://www.orekit.org/static/jacoco/org.orekit.models.earth/EarthStandardAtmosphereRefraction.java.html). Swinbank(1963) 5.31×10⁻¹³ T⁶ W/m²를 확인함(https://repository.rothamsted.ac.uk/id/eprint/23729, https://ecp.iopan.pl/oceanologia/433zapad.pdf). σT_sun⁴·(R_sun/1 AU)²를 assumptions 상수로 계산하면 약 1361.1 W/m²로, A11의 TSI 1361 W/m²와 맞음.

### 감사 커버리지
- 읽은 파일: rd/ir/uf.md(1–2192행 전체), rd/ir/assumptions_and_constraints.md(전체), rd/ir/if_list.md(전체), rd/ir/requirements.md(225–384행 REQ-007 ~ REQ-010 정독, 나머지는 키워드 검색 결과 행만)
- 못 읽은 파일과 사유: rd/ir/requirements.md의 REQ-001 ~ 006·011 ~ 020 본문(교차 확인이 필요한 부분만 읽음), rd/ir/if_decomposition.md·clarification_log.md·problem_statement.md(매니페스트 밖), src/radarsim/ 소스와 RADAR rd/requirements.md(매니페스트 밖이라 CU-01·CU-02로 분류)
