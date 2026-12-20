# Assumptions and Constraints — IR 센서 모의기 (irsim)

> 입력: `rd/ir/problem_statement.md`, `rd/ir/clarification_log.md`(Q-01 ~ Q-10)
> ID 범위: 이 폴더 전용입니다.

## 공통 정의

- **물리 상수:**
  - h = 6.62607015e-34 J·s
  - c = 299 792 458 m/s
  - k_B = 1.380649e-23 J/K
  - σ_SB = 5.670374419e-8 W/(m²·K⁴)
  - 태양 유효온도 T_sun = 5772 K, 태양 반지름 R_sun = 6.957e8 m, 1 AU = 1.495978707e11 m
- **플랑크 분광 복사휘도:** B_λ(λ, T) = 2hc² / λ⁵ / (exp(hc / (λ k_B T)) − 1), 단위 W/(m²·sr·m)입니다. 산출물과 표의 분광 단위는 W/(m²·sr·μm)이고, 대역 적분량은 W/(m²·sr)입니다.
- **대역 표기 BANDS:**

  | 대역 | 허용 범위 |
  |---|---|
  | SW | 0.9 ~ 2.5 μm |
  | MW | 3.0 ~ 5.5 μm |
  | LW | 7.0 ~ 14.0 μm |

  센서의 분광 응답은 세 범위 중 하나 안에 있어야 하고, 그 대역 라벨이 소재의 대역별 값을 고릅니다.
  허용 범위는 사용자 대역(Q-02: SWIR 1–2.5, MWIR 3–5, LWIR 8–12 μm)을 포함하되, 실제 센서 응답의 끝단(InGaAs 0.9 μm 시작, MWIR 필터 5.5 μm까지, 비냉각 볼로미터 7–14 μm)을 받도록 넓혔습니다. 범위는 대역 라벨을 고르는 데만 쓰고, 사용자 대역 밖 응답을 오류로 막지 않습니다(SW0의 0.9–1.0 μm 포함).
- **기준 기하 GEOM-IR0:**
  - 장면 원점 위도 36.0°, 경도 127.0°, 높이 0 m
  - 플랫폼 고도 3000 m, 속도 100 m/s, 북향 직선 수평 비행(heading_deg = 0)
  - 첫 프레임(t = 0) 플랫폼 위치 (−3000, 0, 3000) m ENU: 응시점의 서쪽에서 동쪽을 보는 측방 응시
  - 응시점 = 장면 원점, 첫 프레임에서 응시점의 시선 천정각 45°(경사거리 약 4243 m). 프레임이 지나면 플랫폼이 북쪽으로 이동해 천정각이 조금씩 커집니다.
  - 시각 2026-06-21T03:00:00Z(현지 정오 무렵, 맑음)
- **기준 센서 SENSSET:** 대표값 제안이며 Unvalidated입니다(A7, Q-08).

  | 항목 | SW0 (InGaAs) | MW0 (InSb, 냉각) | LW0 (비냉각 볼로미터) |
  |---|---|---|---|
  | 분광 응답 | 0.9–1.7 μm, QE 0.75 평탄 | 3.7–4.8 μm, QE 0.80 평탄 | 8–12 μm, 흡수율 0.90 평탄 |
  | FPA | 640 × 512, 피치 15 μm, FF 1.0 | 640 × 512, 피치 15 μm, FF 0.9 | 640 × 512, 피치 12 μm, FF 0.8 |
  | 광학 | f 200 mm, F/2.0, τ_o 0.85 | f 200 mm, F/4.0, τ_o 0.80 | f 50 mm, F/1.0, τ_o 0.90 |
  | 검출기 형식 | photon | photon | bolometer |
  | 적분시간 | 0.1 ms | 2 ms | — |
  | 우물 용량 | 6.0e5 e⁻ | 7.0e6 e⁻ | — |
  | 읽기 잡음 | 50 e⁻ | 400 e⁻ | — |
  | 암전류 | 2.0e5 e⁻/s | 1.0e6 e⁻/s | — |
  | 볼로미터 제원 | — | — | NETD 50 mK(300 K, F/1), 감도 40 DN/K |
  | ADC | 14 bit | 14 bit | 14 bit |
  | FPN(이득 / 오프셋) | 1 % / 100 e⁻ | 2 % / 1000 e⁻ | 2 % / 20 DN |
  | 불량 화소 | 0.1 % | 0.1 % | 0.1 % |
  | 광학 온도 | 293 K | 293 K | 293 K |
  | 지터 | 10 μrad rms | 10 μrad rms | 10 μrad rms |

  - 300 K 흑체 장면(대기 none)에서 MW0의 신호는 약 3.5e5 e⁻(우물의 5 %)입니다.
  - SW0에서 GEOM-IR0 시각(태양 천정각 약 14.5°, d ≈ 1.016 AU)에 태양을 받는 수평 Lambert 면(반사율 0.3, 대기 none)의 신호는 약 4.9e5 e⁻(우물의 82 %)입니다.
  - 두 값은 설계 중 계산한 점검값이며 수락 기준이 아닙니다.

- **좌표계:** 장면 원점 접평면 ENU(x = East, y = North, z = Up), 타원체 WGS84입니다. 측지 변환은 `radarsim.calibration.geodesy`를 씁니다.
- **각도 규약:**
  - platform.heading_deg는 북 기준 시계방향입니다(0 = 북, 90 = 동). radarsim 궤적 함수에는 x축 기준 반시계 π/2 − heading으로 바꿔 넘깁니다.
  - 태양 방위각은 북 기준 시계방향입니다.
  - 객체 yaw_deg·pitch_deg·roll_deg는 ZYX 내재 회전 R = Rz(yaw)·Ry(pitch)·Rx(roll)이고, 각 회전은 오른손 규칙입니다(yaw 양수 = 위에서 볼 때 반시계, +x → +y).
- **영상 좌표:**
  - 화소 (row, col)의 중심은 초점면 좌표 x_fp = (col − (nx − 1)/2)·p, y_fp = ((ny − 1)/2 − row)·p입니다.
  - 열(col)은 카메라 오른쪽, 행(row)은 카메라 아래쪽으로 증가합니다.

## Constraints

- **Performance:** 기준 장면과 상한은 Q-06에서 정했습니다(2026-12-18). P0 1프레임 GPU ≤ 5 s, CPU 8코어 ≤ 120 s, P1 열 모델 CPU 8코어 ≤ 10 min, 피크 메모리 ≤ 8 GB입니다(REQ-019).
- **Memory:** 호스트 피크 메모리 ≤ 8 GB(RADAR Q-05와 같은 기준 하드웨어, A17)입니다. 분광 계산은 표본 묶음(chunk) 단위로 하고, 분광 축 × 초표본 전체 배열을 한 번에 만들지 않습니다.
- **Accuracy:** 수락 허용치는 제안값입니다(A16).
  - 플랑크 대역 적분: 고정밀 기준 대비 상대 오차 ≤ 1e-6
  - 밝기온도 역변환: ≤ 1e-3 K(200–1000 K)
  - 사슬 일관성(잡음 없음, 대기·광학 손실 없음, 흑체 평판): 밝기온도 오차 ≤ 0.01 K
  - 태양 위치: 기준 예제 대비 천정각·방위각 ≤ 0.02°(천정각 < 80°), 남중 천정각은 Spencer 적위 기준 대비 ≤ 0.1°
  - 투영 면적: ≤ 0.5 %(400 화소 이상 다각형)
  - MTF: 해석 MTF 대비 절대 ±0.02(나이퀴스트까지)
  - NETD: 해석·지정값 대비 ±5 %
  - 열 해석해: 진폭 ±1 %, 위상 지연 ±2 % 주기
  - 조망 계수: ±0.01(열린 면·수직 벽), ±0.02(협곡)
  - BRDF 방향-반구 반사율: 1 − ε 대비 ±1e-4
- **Reproducibility:**
  - 같은 config와 seed를 CPU에서 실행하면 DN이 비트 단위로 같습니다.
  - GPU와 CPU의 잡음 없는 복사휘도는 상대 1e-6 이내로 같습니다. DN은 ±1 DN 이내이고, 다른 화소의 비율은 ≤ 1e-4입니다(REQ-018).
- **Regulations / Compliance:**
  - `radarsim` 코드를 변경하지 않습니다.
  - 패키지 설치는 사용자 확인 뒤에만 합니다.
  - 소재·대기 자료에는 출처를 기록합니다.

## Boundary Conditions

| 입력 | 범위 | 범위 밖 처리 |
|---|---|---|
| scene.time_utc | ISO 8601 UTC(`Z` 또는 `+00:00`), 1950-01-01 ~ 2050-12-31 | ConfigError(out_of_range / parse_error) |
| scene.origin(lat, lon, h) | lat ∈ [−89, 89]°, lon ∈ [−180, 180]°, h ∈ [−500, 9000] m | ConfigError(out_of_range) |
| 플랫폼 | 고도 500 ~ 15000 m, 속도 50 ~ 300 m/s(A2), 외부 상태벡터 ≥ 50 Hz | ConfigError / TrajectoryError |
| 메시 | OBJ, 삼각형 1 ~ 5×10⁶개, 꼭짓점 좌표 유한 | SceneError |
| 퇴화 삼각형(면적 < 1e-12 m²) | 제거 | 경고 `DEGENERATE_FACES_REMOVED` |
| 온도(P0 입력) | 150 ~ 2000 K | ConfigError(out_of_range) |
| 방사율 | [0, 1] | ConfigError(out_of_range) |
| 센서 분광 응답 | BANDS 중 한 범위 안, 응답 ≥ 0, 최댓값 > 0 | ConfigError(band_out_of_range / invalid_response) |
| 분광 표본 수 | 17 ~ 4001, 홀수(Simpson 적분, 기본 201) | ConfigError(out_of_range) |
| FPA | nx, ny ∈ [16, 4096], 피치 2 ~ 50 μm, FF ∈ (0, 1] | ConfigError(out_of_range) |
| 광학 | 초점거리 5 ~ 2000 mm, F/# 0.7 ~ 16, τ_o ∈ [0.05, 1] | ConfigError(out_of_range) |
| 초표본 s | 1 ~ 16(기본 4) | ConfigError(out_of_range) |
| 초표본 격자 | Hs·Ws = (ny + 2M)s·(nx + 2M)s ≤ 6×10⁷(메모리 8 GB), Hs, Ws ≤ 16384(래스터 변 상한). 640 × 512(M = 4)면 s ≤ 13 | ConfigError(sample_grid_too_large) |
| 프레임 | frame_rate (0, 1000] Hz, n_frames 1 ~ 10000, t_int ∈ (0, 1/frame_rate] | ConfigError(out_of_range) |
| 시야 | 시야 가장자리(여유 포함) 광선이 모두 지면 평면 아래를 향함 | ConfigError(view_above_horizon) |
| 태양 고도 ≤ 0° | 태양 직달·태양 경로 항 0(야간), 하늘 확산은 표를 따름 | 오류 아님, metadata `sun.below_horizon = true` |
| 대기 표 | λ·시선 천정각·태양 천정각 격자가 요청 범위를 덮음 | ConfigError(table_coverage), 외삽 없음 |
| 열 모델 시간 간격(P1) | dt ∈ [10, 900] s, 예열 ≥ 24 h(기본 48 h) | ConfigError(out_of_range) |
| 열 층(P1) | 1 ~ 50층, 두께 ≥ 1e-4 m, k·ρ·c_p > 0(층 안 절점 수는 자동) | ConfigError(out_of_range) |
| 열 상태 메모리(P1) | 추정 N_f·J_max·8 B × 8 ≤ 4 GB, 프레임 온도 K·N_f·4 B ≤ 1 GB | ConfigError(thermal_memory_too_large) |
| 빈 장면(객체 0개) | 지면만 렌더링 | 경고 `EMPTY_SCENE` |

## Assumptions — to be validated

| # | Assumption | Validation Method | Status |
|---|-----------|-------------------|--------|
| A1 | 항공기 하향 관측·지상 장면입니다. 지면은 ENU z = 0의 평면 다각형입니다(지형 DEM은 P2). | 사용자 확인 | Unvalidated |
| A2 | 플랫폼 범위(고도 0.5–15 km, 속도 50–300 m/s)는 RADAR와 같습니다. `radarsim.trajectory`의 검사·보간을 그대로 재사용하기 위해서입니다. 저고도 UAV는 P2입니다. | 사용자 확인 | Unvalidated |
| A3 | 3D 모델은 Wavefront OBJ입니다. 다각형 면은 부채꼴로 삼각분할하고, 단위는 m × scale, 축 규약(z_up / y_up)은 config에서 필수로 받습니다. `usemtl` 그룹 이름이 소재·부품 매핑 키입니다. | 시험 메시 왕복 대조 | Unvalidated |
| A4 | 모든 표면은 불투명합니다(투과 0). 키르히호프 법칙에 따라 방향-반구 반사율 ρ_DHR(λ, θ) = 1 − ε(λ, θ)입니다. P0 반사는 Lambert(ρ_DHR/π)입니다. | 문헌 | Unvalidated |
| A5 | 단일 반사입니다. 관측 휘도는 방출과 태양·하늘 반사(P0), 그리고 T_env 회색체 주변 복사의 반사(P1)입니다. 면 사이 다중 반사는 P2입니다. | 다중 반사 장면 비교(P2) | Unvalidated |
| A6 | 대기는 수평 균질입니다. 경로량은 시선 천정각과 태양 천정각에만 의존합니다(상대 방위·인접 효과 무시). 표는 센서 고도 하나에 대해 만듭니다. 장면이 작아 장면 안 태양 방향은 같습니다. | 표 생성 도구로 방위 의존성 크기 확인 | Unvalidated |
| A7 | SENSSET의 제원은 대표 제안값입니다. | 실제 센서 제원(Q-08) | Unvalidated |
| A8 | PSF는 대역당 다색 MTF 하나입니다. 가중 스펙트럼은 SW 대역이 태양 반사 스펙트럼(5772 K 흑체) × 상대 응답 R × 검출기 가중 D이고, MW·LW 대역이 T_ref 흑체(optics.weight_t_ref_k, 기본 300 K) × R × D입니다. D는 photon이면 η·λ/(hc), bolometer면 α입니다. 화소마다 스펙트럼이 다른 효과는 무시합니다. | 단색 PSF 합성과의 차이 측정 | Unvalidated |
| A9 | 카메라는 고정 응시점을 봅니다(stare). 자세 입력은 없고 지터는 가우시안 MTF로만 넣습니다. 적분시간 동안의 움직임 번짐은 무시합니다(P2). | 적분시간 × 시선 각속도 < 0.1 IFOV 점검 | Unvalidated |
| A10 | 태양 위치는 Michalsky(1988, Astronomical Almanac 알고리즘)와 대기 굴절 보정(Sæmundsson)으로 계산합니다. 상수는 sunae.f(수정판 Fortran), 굴절식은 Meeus 인용 2차 자료, SPA 예제는 pvlib 사본과 대조했고(2026-12-19), 2026-12-20 보고서 원문 표 A5.1과도 대조했습니다(reports/ir/sources/source_check.md). Michalsky 논문 원문 대조는 남았습니다. | 원문 대조, 기준 예제(NREL SPA 보고서 예제) 비교 | Unvalidated |
| A11 | 기본 태양 스펙트럼은 5772 K 흑체를 1 AU에서 TSI 1361 W/m²가 되도록 둔 것이고, 일-지 거리로 보정합니다. 실측 스펙트럼(ASTM E-490 등)은 표 입력으로 받습니다. SW 대역에서 흑체 근사의 차이는 수 % ~ 10 %로 추정합니다. | 표 입력과 비교 | Unvalidated |
| A12 | 하늘 복사는 등방(L_sky = E_sky / π)입니다. 반사된 하늘 복사는 ρ_DHR(θ_r) · L_sky · V_sky입니다. P0와 thermal 절 없는 실행에서는 V_sky = 1입니다. homogeneous 대기의 E_sky는 천정 기주를 확산 인자 1.66으로 바꾼 등온층 값입니다. 2026-12-20 대조에서 LWIR 반구 방사율은 정확한 등온층과 0.01 안쪽이었고, Kimball 외 1982 환산보다 0.07, 기온 감소(6.5 K/km) 대기보다 0.10 높았습니다. 저방사 도료(ε 0.50)의 대비가 1–1.6 K 바뀌는 크기입니다(reports/ir/p1_chain/sky_sensitivity.md "반구 환산"). | 문헌, 실측 하늘 복사 대조(Q-09) | Unvalidated |
| A13 | 검출기 모델은 두 가지입니다. photon은 선형 응답, 포아송 산탄 잡음, 가우시안 읽기 잡음입니다. bolometer는 NETD와 감도(DN/K)로 매개화하고 열 시정수는 없습니다. | NETD 측정 대조 | Unvalidated |
| A14 | (P1) 열 모델의 가정은 다음과 같습니다. 각 면은 법선 방향 1D 전도이고 측면 전도는 없습니다. 열물성은 온도와 무관합니다. 대류 계수 h = a + b·v는 대류만의 계수이고 기본값은 a = 2.8, b = 3.0 W/(m²·K)입니다. 장파 복사는 순장파 항으로 따로 세기 때문입니다. 2026-12-18까지의 기본값 McAdams 5.7 + 3.8·V는 가열 판 풍동 측정(Jürges)의 대류 + 복사 합계 계수이고, 2.8 + 3.0·V는 같은 자료에서 복사를 뺀 개정값입니다(Watmuff 외 1977; Palyvos 2008 표의 검색 요약으로 확인, 원문 미확인). 바꾸면서 일주기 시연의 낮 표면 온도가 4–10 K 오르고 LWIR 대비가 최대 2 K 바뀌었습니다(reports/ir/p1_chain/convection_sensitivity.md). 실측 대조(Q-09)로 다시 확인해야 합니다. 하늘 장파는 기상 입력을 쓰고, 없으면 Swinbank(1963) L↓ = 5.31e-13·T_air⁶(초록과 대조, 2026-12-20)을 쓰며 경고를 남깁니다. 주변 교환 온도 T_env는 직전 시간 단계 장면 표면 온도의 면적 가중 평균입니다. 주변 면에서 반사되어 오는 단파는 무시합니다. | 해석해 대조, 원문 대조 | Unvalidated |
| A15 | (P1) BRDF는 이 프로젝트가 정의한 정규화 엽 모델입니다(REQ-013). ρ_DHR = 1 − ε을 구성상 정확히 지키지만 상반성(reciprocity)은 보장하지 않습니다. 문헌 모델은 P2입니다. | 수치 적분 대조 | Unvalidated |
| A16 | 위 Accuracy 허용치는 제안값입니다. 사용자 확인 전까지 수락 판정에 씁니다. | 사용자 확인 | Unvalidated |
| A17 | 기준 하드웨어는 RADAR와 같습니다(CPU 8코어, RAM 8 GB). GPU는 선택 가속입니다. | 사용자 확인(Q-06) | Unvalidated |
| A18 | (P1) n·k 표 소재의 방향 방사율은 매끈한 면 프레넬 식입니다. ε(λ, θ) = 1 − (\|R_h\|² + \|R_v\|²)/2이고, ε_c = (n − jk)²(e^{jωt} 규약)입니다. R_h·R_v 식은 RADAR REQ-026과 같습니다. | 해석값 대조 | Unvalidated |
| A19 | (P1·P0 공통) 창유리 같은 얇은 판은 대역 투과율 τ 하나로 다룹니다(REQ-029). τ는 대역 안에서 회색입니다. 소재에 대역 굴절률 refractive_index가 있으면 τ > 0인 대역의 ε·τ·ρ는 입사각을 따릅니다(Fresnel 두 면 + 다중 반사 판, REQ-034). 없으면 각도와 무관한 수직 입사 값입니다. 반사는 소재의 BRDF로 퍼뜨립니다. glass_window는 반사율 전부를 0.5° 엽에 모읍니다(거울 반사, REQ-036; 폭은 태양 원반 반지름 0.27°와 판유리 굽음을 어림한 가정). 투과하지 않는 대역(유리의 LW)은 등방입니다. 영상에서는 시선과 햇빛 모두 판을 render.max_glass_layers(기본 4)장까지 깊이 벗기기로 찾아 판마다 τ배가 됩니다(REQ-032). 다음 판은 시선으로 1 mm(먼 거리에서는 거리의 2⁻²⁰) 이상, 태양 쪽으로 1 mm 이상 떨어져야 따로 셉니다. 더 가까운 두 판과 같은 자리의 양면 판은 한 장입니다. 더 깊은 판은 빠지고 시선·햇빛 모두 세어 경고 GLASS_LAYERS_TRUNCATED가 납니다. 태양을 등진 점은 햇빛 계수 1입니다. 열 모델의 판 가림도 표본점마다 지나는 판의 τ를 모두 곱하고, 같은 자리에 겹친 판 면은 한 번만 셉니다(REQ-033). 재질 지도로만 칠한 유리(면 소재는 불투명)는 불투명으로 그리고 반사율 1 − ε를 쓰며 경고 MAPPED_GLASS_OPAQUE가 납니다. 열 모델(REQ-030)에서는 광대역 태양 투과율 τ_s로 직달·산란 햇빛이 판을 지나지만, 장파(하늘 복사)에는 판이 불투명합니다. 열 소재에 refractive_index가 있으면 τ_s도 같은 판 모델로 입사각을 따릅니다(REQ-035). 판 자신의 태양 흡수율 α_s는 각도와 무관합니다. 판 안의 공기는 thermal.enclosures에 적은 물체만 풉니다(A20). | 기울어진 입사의 프레넬 투과 감소(θ 60°에서 수직 대비 약 10 % 감소) 대조 | Unvalidated |
| A20 | (P1) thermal.enclosures의 물체 안 공기는 잘 섞인 노드 하나입니다(REQ-031). 안쪽 앞면은 h_inside(기본 2.5 W/(m²·K), ISO 6946 수평 대류)로, 안을 향한 convective 뒷면의 합계 계수 h(대류 + 복사)는 대류 몫 min(h_inside, h)는 공기와, 나머지 복사 몫은 평균 복사 온도 T_mrt와 주고받습니다(뒤쪽 온도 = 작용 온도). 바깥 공기와는 시간당 환기 횟수로 섞입니다. 안쪽 앞면의 하늘 아닌 장파는 장면 환경 온도 대신 T_mrt와 주고받습니다. T_mrt는 공간을 마주한 면의 복사 전도(앞면 A·4εσT³, 뒷면 A·h_r) 가중 평균이라, 안쪽 장파 교환의 합이 1차까지 0입니다(면끼리의 시야 인자는 풀지 않음). 면은 한 걸음 전의 공기 온도를 씁니다(공기는 면의 새 온도로 후진 오일러). 바닥 없는 껍질은 땅(z = 0)이 닫습니다(땅에 닿지 않으면 경고 ENCLOSURE_OPEN_ABOVE_GROUND). 땅에 놓인 바닥(z ≤ 2 mm) 밑의 지면 셀은 공기와 마주하지 않습니다. 공기 밀도·비열은 20 °C 값으로 고정입니다. | 닫힌 온실·주차 차량 실측 공기 온도와 대조, dt 60 s와 900 s 결과 차(시연에서 0.8 K 이하) | Unvalidated |
