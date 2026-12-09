# IR 설계 고침 diff (2026-12-09, 무맥락 감사 반영)

> 모든 수정은 '이전 문자열 → 새 문자열' 정확 치환이고, 각 이전 문자열은 파일에 정확히 한 번 있었습니다. 경로는 `rd/ir/` 기준입니다.
> if_list.md에는 위 치환 뒤 3건을 다시 고쳤습니다(아래 '후속 치환'). uf_if_coverage_review.md 수정은 끝에 있습니다.

## requirements.md (36건)

### requirements.md #1
- 이전:
```
최상위 키는 {run, scene, platform, sensor, atmosphere, solar, thermal(P1), output}이고, 키마다 단위가 이름에 붙습니다(_m, _mm, _um, _deg, _k, _s, _hz, _mps).
```
- 새:
```
최상위 키는 {run, scene, platform, sensor, render, atmosphere, solar, thermal(P1), output}이고, 키마다 단위가 이름에 붙습니다(_m, _mm, _um, _urad, _deg, _k, _mk, _c, _s, _h, _hz, _mps, _hpa, _per_km, _pct, _e, _eps, _dn). 내부 SI 변환 규칙은 uf.md UF-01-02의 접미사 표가 정본입니다. _c(섭씨)는 굴절 보정 입력 solar.temp_c에만 씁니다.
```

### requirements.md #2
- 이전:
```
응시점 시선 천정각 85°(시야 위쪽이 수평선 위)
```
- 새:
```
응시점 시선 천정각 89.5°(SENSSET 세 센서 모두 시야 위쪽이 수평선 위)
```

### requirements.md #3
- 이전:
```
    solar.spectrum: {model ∈ {blackbody, table}, table_path: str(model = table일 때, λ_um·E W/(m²·μm) 두 열, 1 AU 기준)}

```
- 새:
```
    solar.spectrum: {model ∈ {blackbody, table}, table_path: str(model = table일 때, λ_um·E W/(m²·μm) 두 열, 1 AU 기준)}
    solar.enabled: bool(기본 true). false면 모든 프레임을 below_horizon = true로 다뤄 태양 직달·태양 반사·그림자 항을 끄고, 태양 각도는 그대로 기록하며 metadata에 solar_enabled = false를 남깁니다(시험·대기 검증용).

```

### requirements.md #4
- 이전:
```
    Given 2026년 하지·동지 정오(UTC 기준 경도 0° 남중 시각), 위도 0°·36°·60°,
    When  천정각을 계산하면,
    Then  |위도 − 적위| 기준값 대비 ≤ 0.05°이다(적위는 같은 날 독립 근사식, 굴절 끈 상태로 비교).
```
- 새:
```
    Given 2026년 하지·동지, 경도 0°, 위도 0°·36°·60°, 굴절 끔,
    When  그날 천정각 최솟값을 1분 간격 탐색으로 구하면,
    Then  |위도 − 적위| 대비 ≤ 0.1°이다. 적위 기준은 평가 쪽에 독립 구현한 Spencer(1971) 급수이고(문헌 최대 오차 약 0.035°, 원문 대조 필요), 남중 시각은 탐색으로 찾으므로 균시차 식에 의존하지 않는다.
```

### requirements.md #5
- 이전:
```
    sensor.frame: {t0_s ≥ 0(scene.time_utc 기준), frame_rate_hz, n_frames}
```
- 새:
```
    sensor.frame: {t0_s ≥ 0(scene.time_utc 기준), frame_rate_hz, n_frames, geometry ∈ {track, fixed}(기본 track)}. fixed면 모든 프레임이 첫 프레임의 플랫폼 위치·자세를 씁니다(시각만 바뀌는 일주기 영상열용).
```

### requirements.md #6
- 이전:
```
    f̂ = (aim − pos)/|aim − pos|입니다. 기준 위쪽 벡터는 ẑ이고, |f̂·ẑ| > 0.99면 비행 방향 수평 성분입니다.
```
- 새:
```
    f̂ = (aim − pos)/|aim − pos|입니다. 기준 위쪽 벡터는 실행 전체에서 하나로 고정합니다. 모든 프레임에서 |f̂·ẑ| ≤ 0.99면 ẑ이고, 한 프레임이라도 넘으면 모든 프레임에서 첫 프레임 비행 방향의 수평 성분입니다(프레임 사이 영상 회전 불연속 방지). 고정한 위쪽 벡터와 |f̂·위쪽| > 0.99인 프레임이 있으면 GeometryError(degenerate_pointing)입니다.
```

### requirements.md #7
- 이전:
```
이며, 응시점 시선 천정각이 45° ± 1e-9°이다.
```
- 새:
```
이며, 첫 프레임의 응시점 시선 천정각이 45° ± 1e-9°이다(GEOM-IR0의 첫 프레임 위치 정의).
    Given 같은 config에 geometry = fixed,
    When  3프레임의 자세를 계산하면,
    Then  세 프레임의 pos_m·R_cam2enu가 비트 동일하다.
```

### requirements.md #8
- 이전:
```
    render.engine: str(기본 builtin), render.shadow_texel_m: float > 0(기본 = 응시점 GSD/(2s))
```
- 새:
```
    render.engine: str(기본 builtin), render.shadow_texel_m: float > 0(기본 = 응시점 GSD 두 성분 중 작은 값/(2s))
    초표본 격자 크기 Hs·Ws = (ny + 2M)s·(nx + 2M)s ≤ 6×10⁷(메모리 8 GB 제약, 넘으면 REQ-001 검증에서 ConfigError(sample_grid_too_large))
```

### requirements.md #9
- 이전:
```
      - 시선 경로 길이 R_v = h_sensor / cos θ_v이고, τ_v = exp(−β·R_v), L_path = (1 − τ_v)·B_λ(λ, T_air)입니다.
      - τ_s = exp(−β·H_s / cos θ_s)입니다. 태양이 수평선 아래면 0입니다.
```
- 새:
```
      - β는 지면 소광계수이고, 소광계수는 높이에 따라 β·e^{−z/H_s}로 줄어듭니다. 시선·태양·하늘 경로가 모두 이 한 연직 분포를 씁니다.
      - τ_v = exp(−β·H_s·(1 − e^{−h_sensor/H_s}) / cos θ_v), L_path = (1 − τ_v)·B_λ(λ, T_air)입니다. 센서 고도가 H_s보다 높아도 시선 광학 두께가 전층(β·H_s)을 넘지 않습니다.
      - τ_s = exp(−β·H_s / cos θ_s)입니다(전층). 태양이 수평선 아래면 0입니다.
```

### requirements.md #10
- 이전:
```
시선 천정각 0°·45°·60°, 태양 끔,
```
- 새:
```
시선 천정각 0°·45°·60°, solar.enabled = false,
```

### requirements.md #11
- 이전:
```
    photon_radiance: float64 [표본], photons/(s·m²·sr) = ∫ η(λ)·L_ap(λ)·λ/(hc) dλ(photon 검출기)
    power_radiance: float64 [표본], W/(m²·sr) = ∫ α(λ)·L_ap(λ) dλ(bolometer)
```
- 새:
```
    photon_radiance: float64 [표본], photons/(s·m²·sr) = ∫ R(λ)·η(λ)·L_ap(λ)·λ/(hc) dλ(photon 검출기)
    power_radiance: float64 [표본], W/(m²·sr) = ∫ R(λ)·α(λ)·L_ap(λ) dλ(bolometer)
```

### requirements.md #12
- 이전:
```
    분광 적분은 사다리꼴 공식입니다. 격자는 응답 대역 [λ_min, λ_max]의 균등 L점입니다(기본 200).
```
- 새:
```
    R(λ)는 광학·필터의 상대 응답이고, η(λ)·α(λ)는 검출기 응답입니다. 검출기 신호는 R과 η(또는 α)를 함께 곱하고, L_ap_band와 밝기온도는 R만 씁니다.
    분광 적분은 복합 Simpson 공식입니다. 격자는 응답 대역 [λ_min, λ_max]의 균등 L점이고 L은 홀수입니다(기본 201). 사다리꼴(L = 200)은 SW0 200 K에서 상대 오차 6.8e-4로 아래 수락 기준을 넘고, Simpson(L = 201)은 SENSSET 세 평탄 응답·200 ~ 1000 K에서 ≤ 3e-7입니다(설계 중 scipy quad 대조 계산).
```

### requirements.md #13
- 이전:
```
T ∈ {200, 300, 500, 1000} K, 대기 none, 태양 끔, SENSSET 세 응답,
```
- 새:
```
T ∈ {200, 300, 500, 1000} K, 대기 none, solar.enabled = false, SENSSET 세 응답,
```

### requirements.md #14
- 이전:
```
대비 상대 오차 ≤ 1e-6이다(기본 L = 200).
```
- 새:
```
대비 상대 오차 ≤ 1e-6이다(기본 L = 201).
```

### requirements.md #15
- 이전:
```
    When  화소별 시간 표준편차를 DN → 전자로 환산하고, 같은 장면 301 K 실행과의 평균 차로 나누어 시간 NETD를 측정하면,
```
- 새:
```
    When  화소별 시간 표준편차(ddof = 1)의 전 화소 RMS를 DN → 전자로 환산하고, 같은 장면 301 K 실행과의 전 화소 평균 신호 차로 나누어 시간 NETD를 측정하면,
```

### requirements.md #16
- 이전:
```
    dn, signal_ideal, saturated, dead, radiance_ap(화소 평균 L_ap_band),
```
- 새:
```
    dn, signal_ideal, saturated, dead, radiance_ap(화소 영역 [−½, ½]p 평균 L_ap_band, 짝수 s는 경계 표본 반가중, IF-07),
```

### requirements.md #17
- 이전:
```
frames[t_utc, pos_m, sun],
```
- 새:
```
frames[t_utc, pos_m, R_cam2enu, sun], 투영 재현값(aim_point_m, focal_m, pitch_m, nx, ny),
```

### requirements.md #18
- 이전:
```
    배열 기록은 `radarsim.products.metadata.write_arrays`와 `sha256_file`을 재사용합니다.
```
- 새:
```
    배열 기록은 irsim 전용 함수가 합니다. `radarsim.products.metadata.write_arrays`는 배열 이름을 radarsim 산출물(ARRAY_NAMES)로 제한해 그대로 쓸 수 없습니다. `sha256_file`은 재사용하고, `.partial` 폴더에 쓴 뒤 os.replace로 옮기는 방식을 따릅니다.
```

### requirements.md #19
- 이전:
```
    평가 모듈은 irsim 사슬 모듈(scene, render, radiometry, sensor)을 import하지 않습니다.
```
- 새:
```
    평가 모듈은 irsim 사슬 모듈(scene, geometry, render, thermal, atmosphere, radiometry, sensor)을 import하지 않습니다.
```

### requirements.md #20
- 이전:
```
    Then  irsim.scene·render·radiometry·sensor 모듈이 하나도 없다.
```
- 새:
```
    Then  irsim.scene·geometry·render·thermal·atmosphere·radiometry·sensor 모듈이 하나도 없다.
```

### requirements.md #21
- 이전:
```
thermal.sun_samples_per_facet ≥ 4(기본 16)
```
- 새:
```
thermal.sun_samples_per_facet: 제곱수 ≥ 4(기본 16), thermal.sample_seed: int ≥ 0(기본 0)
```

### requirements.md #22
- 이전:
```
    ThermalFacets: 객체 면(세분 후)과 지면 셀, 그리고 소재별 원거리 지면 면(그림자 없음, V_sky = 1)입니다.
```
- 새:
```
    ThermalFacets: 객체 면(세분 후)과 지면 셀, 그리고 원거리 지면 면(지면 영역마다 1개 + 배경 1개, 그림자 없음, V_sky = 1)입니다.
```

### requirements.md #23
- 이전:
```
    V_sky는 코사인 가중 반구 방향 집합에 대한 정사영 가림 판정으로 구합니다. 방향마다 깊이 지도 하나를 쓰고, 래스터 엔진은 REQ-006과 같습니다.
```
- 새:
```
    V_sky는 상반구 Fibonacci 격자 방향 D개(균등 입체각 2π/D, 결정적)마다 정사영 가림 판정을 하고, V = (1/π)·Σ 보임·max(0, n̂·ω)·2π/D로 구합니다. 방향마다 깊이 지도 하나를 쓰고, 래스터 엔진은 REQ-006과 같습니다.
```

### requirements.md #24
- 이전:
```
    lit_fraction은 면 위 표본점(층화 표본, seed 고정)의 그림자 지도 판정 평균에 max(0, n̂·ŝ) > 0 조건을 더한 값입니다.
```
- 새:
```
    lit_fraction은 면 위 표본점(층화 표본, thermal.sample_seed에서 뽑고 run.seed와 독립)의 그림자 지도 판정 평균에 max(0, n̂·ŝ) > 0 조건을 더한 값입니다.
```

### requirements.md #25
- 이전:
```
    격자 셀 크기가 ground_extent에 비해 커서 셀 수 > 4×10⁶이면 ConfigError(thermal_grid_too_large)입니다.
```
- 새:
```
    격자 셀 크기가 ground_extent에 비해 작아 셀 수 > 4×10⁶이면 ConfigError(thermal_grid_too_large)입니다. 열 상태 메모리 추정(N_f·J_max·8 B × 8 배열) > 4 GB이거나 프레임 온도 K·N_f·4 B > 1 GB이면 ConfigError(thermal_memory_too_large)입니다(REQ-001 검증 단계).
```

### requirements.md #26
- 이전:
```
    고정 온도 부품: parts[].temperature_k가 있는 면은 풀지 않고 그 값을 씁니다.

```
- 새:
```
    고정 온도 부품: parts[].temperature_k가 있는 면은 풀지 않고 그 값을 씁니다.
    시험용 앞면 경계(config 키 아님, 풀이 함수 인자): front_bc ∈ {energy_balance(기본), dirichlet(t → K)}. dirichlet은 아래 해석해 수락 시험에서만 씁니다.

```

### requirements.md #27
- 이전:
```
    Given 단일층 판(두께 0.1 m, k = 1, ρc_p = 2e6), 앞면 고정 온도 350 K·뒷면 고정 300 K,
```
- 새:
```
    Given 단일층 판(두께 0.1 m, k = 1, ρc_p = 2e6), 앞면 front_bc = dirichlet 350 K·뒷면 fixed_temp 300 K,
```

### requirements.md #28
- 이전:
```
    Given 두께 2 m 균질 토양(κ = 5e-7 m²/s, 층 100개), 표면 온도를 T₀ + 10 K·sin(ωt)(주기 24 h)로 강제, 10일 적분,
```
- 새:
```
    Given 두께 2 m 균질 토양 단일층(κ = 5e-7 m²/s, 절점은 층 절점 규칙으로 자동, 약 68개), 표면 온도를 front_bc = dirichlet T₀ + 10 K·sin(ωt)(주기 24 h)로 강제, 10일 적분,
```

### requirements.md #29
- 이전:
```
    times_utc는 오름차순이어야 하고, 프레임마다 태양·자세·대기를 새로 계산합니다.
```
- 새:
```
    times_utc는 오름차순이어야 하고, 프레임마다 태양·자세·대기를 새로 계산합니다. 몇 시간 간격 영상열은 sensor.frame.geometry = fixed와 함께 씁니다. track이면 플랫폼이 시각 차만큼 이동해(12 h면 최소 2160 km) 시야 검사에서 거부됩니다.
```

### requirements.md #30
- 이전:
```
    Given 열 모델로 구한 면 온도를 temperature_map으로 넘긴 P0 실행과 같은 시각의 P1 실행(주변 복사 끔: V_sky = 1인 열린 평판 장면),
    When  radiance_ap를 비교하면,
```
- 새:
```
    Given 열 모델로 구한 면 온도를 temperature_map으로 넘긴 P0 실행과 같은 시각의 P1 실행. 장면은 지면 위 열린 수평 평판 하나(평판 V_sky = 1, 평판 삼각형 변 ≤ max_facet_m이라 세분 없음)이고, 지면은 두 실행 모두 같은 고정 온도 영역,
    When  평판 화소(진실 object_id = 평판, 가장자리 1화소 제외)의 radiance_ap를 비교하면,
```

### requirements.md #31
- 이전:
```
    Given 정오와 자정 두 시각의 times_utc, 흑색 도장 금속판과 토양 지면,
```
- 새:
```
    Given 정오와 자정 두 시각의 times_utc, geometry = fixed, 흑색 도장 금속판과 토양 지면,
```

### requirements.md #32
- 이전:
```
    Given 지면 위 점표적 9개(30 K 더 뜨거운 0.2 m 정사각, 영상 전역에 분포), 해석 MTF가 알려진 광학,
    When  각 표적 응답의 질량 중심을 구하면,
```
- 새:
```
    Given 지면 위 표적 9개(30 K 더 뜨거운 정사각, 한 변 = 그 센서 응시점 GSD 큰 성분의 3배, 영상 전역에 분포), s = 8, 해석 MTF가 알려진 광학,
    When  각 표적 응답의 배경 차감 질량 중심을 구하면,
```

### requirements.md #33
- 이전:
```
    GPU 장치 난수는 쓰지 않습니다.
- Acceptance Criteria:
    Given 같은 config·seed로 CPU 두 번 실행,
```
- 새:
```
    GPU 장치 난수는 쓰지 않습니다.
    열 면 표본점은 thermal.sample_seed(기본 0)에서 뽑고 run.seed와 독립입니다. 그래서 seed만 다른 실행의 signal_ideal이 같습니다.
- Acceptance Criteria:
    Given 같은 config·seed로 CPU 두 번 실행,
```

### requirements.md #34
- 이전:
```
    Then  model_assumptions가 각 실행에서 실제로 호출된 모듈 집합과 정확히 같고(P0 실행에 열 모델 항목 없음),
```
- 새:
```
    Then  model_assumptions의 module 집합이 시나리오별 기대 목록(시험 고정값으로 적어 둔 P0 table 실행용·P1 실행용 목록)과 정확히 같고(P0 실행에 열 모델 항목 없음),
```

### requirements.md #35
- 이전:
```
분광 200점, P1 면 10⁵개 × 층 20개 × 48 h 예열 + 프레임 24장)
```
- 새:
```
분광 201점, P1 면 10⁵개 × 층 20개 × 48 h 예열 + 프레임 24장(geometry = fixed))
```

### requirements.md #36
- 이전:
```
> 1 GB이면 ConfigError(thermal_memory_too_large)입니다(REQ-001 검증 단계).
```
- 새:
```
> 1 GB이면 ConfigError(thermal_memory_too_large)입니다(열 면 구성 직후, 시간 적분 전).
```

## assumptions_and_constraints.md (11건)

### assumptions_and_constraints.md #1
- 이전:
```
  센서의 분광 응답은 세 범위 중 하나 안에 있어야 하고, 그 대역 라벨이 소재의 대역별 값을 고릅니다.
```
- 새:
```
  센서의 분광 응답은 세 범위 중 하나 안에 있어야 하고, 그 대역 라벨이 소재의 대역별 값을 고릅니다.
  허용 범위는 사용자 대역(Q-02: SWIR 1–2.5, MWIR 3–5, LWIR 8–12 μm)을 포함하되, 실제 센서 응답의 끝단(InGaAs 0.9 μm 시작, MWIR 필터 5.5 μm까지, 비냉각 볼로미터 7–14 μm)을 받도록 넓혔습니다. 범위는 대역 라벨을 고르는 데만 쓰고, 사용자 대역 밖 응답을 오류로 막지 않습니다(SW0의 0.9–1.0 μm 포함).
```

### assumptions_and_constraints.md #2
- 이전:
```
  - 플랫폼 고도 3000 m, 속도 100 m/s, 북향 직선 수평 비행
  - 응시점 = 장면 원점, 응시점의 시선 천정각 45°(경사거리 약 4243 m)
```
- 새:
```
  - 플랫폼 고도 3000 m, 속도 100 m/s, 북향 직선 수평 비행(heading_deg = 0)
  - 첫 프레임(t = 0) 플랫폼 위치 (−3000, 0, 3000) m ENU: 응시점의 서쪽에서 동쪽을 보는 측방 응시
  - 응시점 = 장면 원점, 첫 프레임에서 응시점의 시선 천정각 45°(경사거리 약 4243 m). 프레임이 지나면 플랫폼이 북쪽으로 이동해 천정각이 조금씩 커집니다.
```

### assumptions_and_constraints.md #3
- 이전:
```
  - 300 K 장면에서 MW0의 신호는 약 3.5e5 e⁻(우물의 5 %)입니다.
  - SW0에서 태양을 받는 반사율 0.3 면의 신호는 약 4e5 e⁻(우물의 67 %)입니다.
```
- 새:
```
  - 300 K 흑체 장면(대기 none)에서 MW0의 신호는 약 3.5e5 e⁻(우물의 5 %)입니다.
  - SW0에서 GEOM-IR0 시각(태양 천정각 약 14.5°, d ≈ 1.016 AU)에 태양을 받는 수평 Lambert 면(반사율 0.3, 대기 none)의 신호는 약 4.9e5 e⁻(우물의 82 %)입니다.
```

### assumptions_and_constraints.md #4
- 이전:
```
- **좌표계:** 장면 원점 접평면 ENU(x = East, y = North, z = Up), 타원체 WGS84입니다. 측지 변환은 `radarsim.calibration.geodesy`를 씁니다.
```
- 새:
```
- **좌표계:** 장면 원점 접평면 ENU(x = East, y = North, z = Up), 타원체 WGS84입니다. 측지 변환은 `radarsim.calibration.geodesy`를 씁니다.
- **각도 규약:**
  - platform.heading_deg는 북 기준 시계방향입니다(0 = 북, 90 = 동). radarsim 궤적 함수에는 x축 기준 반시계 π/2 − heading으로 바꿔 넘깁니다.
  - 태양 방위각은 북 기준 시계방향입니다.
  - 객체 yaw_deg·pitch_deg·roll_deg는 ZYX 내재 회전 R = Rz(yaw)·Ry(pitch)·Rx(roll)이고, 각 회전은 오른손 규칙입니다(yaw 양수 = 위에서 볼 때 반시계, +x → +y).
```

### assumptions_and_constraints.md #5
- 이전:
```
  - 태양 위치: 기준 예제 대비 천정각·방위각 ≤ 0.02°(천정각 < 80°)
```
- 새:
```
  - 태양 위치: 기준 예제 대비 천정각·방위각 ≤ 0.02°(천정각 < 80°), 남중 천정각은 Spencer 적위 기준 대비 ≤ 0.1°
```

### assumptions_and_constraints.md #6
- 이전:
```
| scene.time_utc | ISO 8601 UTC(`Z`), 1950-01-01 ~ 2050-12-31 |
```
- 새:
```
| scene.time_utc | ISO 8601 UTC(`Z` 또는 `+00:00`), 1950-01-01 ~ 2050-12-31 |
```

### assumptions_and_constraints.md #7
- 이전:
```
| 분광 표본 수 | 16 ~ 4000(기본 200) | ConfigError(out_of_range) |
```
- 새:
```
| 분광 표본 수 | 17 ~ 4001, 홀수(Simpson 적분, 기본 201) | ConfigError(out_of_range) |
```

### assumptions_and_constraints.md #8
- 이전:
```
| 초표본 s | 1 ~ 16(기본 4) | ConfigError(out_of_range) |
```
- 새:
```
| 초표본 s | 1 ~ 16(기본 4) | ConfigError(out_of_range) |
| 초표본 격자 | Hs·Ws = (ny + 2M)s·(nx + 2M)s ≤ 6×10⁷(메모리 8 GB) | ConfigError(sample_grid_too_large) |
```

### assumptions_and_constraints.md #9
- 이전:
```
| 열 층(P1) | 1 ~ 50층, 두께 ≥ 1e-4 m, k·ρ·c_p > 0 | ConfigError(out_of_range) |
```
- 새:
```
| 열 층(P1) | 1 ~ 50층, 두께 ≥ 1e-4 m, k·ρ·c_p > 0(층 안 절점 수는 자동) | ConfigError(out_of_range) |
| 열 상태 메모리(P1) | 추정 N_f·J_max·8 B × 8 ≤ 4 GB, 프레임 온도 K·N_f·4 B ≤ 1 GB | ConfigError(thermal_memory_too_large) |
```

### assumptions_and_constraints.md #10
- 이전:
```
가중 스펙트럼은 SW 대역이 태양 반사 스펙트럼(5772 K 흑체) × 응답이고, MW·LW 대역이 T_ref 흑체(기본 300 K) × 응답입니다.
```
- 새:
```
가중 스펙트럼은 SW 대역이 태양 반사 스펙트럼(5772 K 흑체) × 상대 응답 R × 검출기 가중 D이고, MW·LW 대역이 T_ref 흑체(optics.weight_t_ref_k, 기본 300 K) × R × D입니다. D는 photon이면 η·λ/(hc), bolometer면 α입니다.
```

### assumptions_and_constraints.md #11
- 이전:
```
반사된 하늘 복사는 ρ_DHR(θ_r) · L_sky · V_sky입니다.
```
- 새:
```
반사된 하늘 복사는 ρ_DHR(θ_r) · L_sky · V_sky입니다. P0와 thermal 절 없는 실행에서는 V_sky = 1입니다.
```

## if_list.md (28건)

### if_list.md #1
- 이전:
```
  - config는 이름 접미사의 단위(_um, _mm, _deg 등)로 받고 IF-01이 바꿉니다.
  - 분광 복사휘도는 내부에서 W/(m²·sr·m)이고, 산출물·표는 W/(m²·sr·μm)입니다. 변환은 IF-06(표 입력)과 IF-09(기록)에서만 합니다.
```
- 새:
```
  - config는 이름 접미사의 단위(_um, _mm, _deg, _mk, _pct, _per_km 등)로 받고 IF-01이 바꿉니다. 접미사별 변환표의 정본은 uf.md UF-01-02입니다.
  - 분광 복사휘도는 내부에서 W/(m²·sr·m), 분광 조도는 W/(m²·m)이고, 입력 표는 μm 기준(W/(m²·sr·μm), W/(m²·μm))입니다. 변환은 표를 읽는 IF에서만 합니다: IF-02(소재 분광 표의 λ), IF-03(태양 분광 조도 표), IF-06(대기 표). 산출물에는 분광 배열이 없고 대역량(W/(m²·sr))만 기록합니다.
```

### if_list.md #2
- 이전:
```
    | `ConfigError` | IF-01, IF-02(소재·매핑), IF-06(표 범위), IF-05(기상 범위) | `violated_rule: str`, `value` |
    | `SceneError` | IF-02 | `object_id: str \| None` |
    | `GeometryError` | IF-03 | `t_s: float \| None` |
```
- 새:
```
    | `ConfigError` | IF-01, IF-02(소재·매핑), IF-03(시각·태양 표), IF-04(엔진 이름), IF-05(기상 범위), IF-06(표 범위), IF-11(seed) | `violated_rule: str`, `value` |
    | `SceneError` | IF-02 | `object_id: str \| None` |
    | `GeometryError` | IF-01(궤적·응시 사전 검사), IF-03 | `t_s: float \| None` |
```

### if_list.md #3
- 이전:
```
같은 code·key·detail로 위 하위형에 옮기고, 원 예외는 `__cause__`로 둡니다. 대응은 radarsim ConfigError → ConfigError, TrajectoryError → GeometryError, BackendError → BackendError입니다(D-IR7).
```
- 새:
```
같은 key·detail로 위 하위형에 옮기고, 원 예외는 `__cause__`로 둡니다. radarsim ConfigError는 code가 항상 "config_error"이고 규칙이 `violated_rule`에 있으므로 `violated_rule`을 그대로 옮깁니다. 그 밖의 radarsim 오류는 code를 옮깁니다. 대응은 radarsim ConfigError → ConfigError, TrajectoryError → GeometryError, BackendError → BackendError, ProductError → ProductError(path 유지)이고, 그 밖의 RadarSimError(예: trace_context의 "nested_trace")는 IrSimError 기반형(code 유지)입니다(D-IR7).
```

### if_list.md #4
- 이전:
```
    - `EMISSIVITY_ANGLE_CLAMPED`, `SKY_LW_ESTIMATED`,
```
- 새:
```
    - `EMISSIVITY_ANGLE_CLAMPED`(IF-07이 소재 모델의 클램프 개수를 받아 실행당 1회 기록), `SKY_LW_ESTIMATED`,
```

### if_list.md #5
- 이전:
```
열 면 표본점은 `SeedSequence(run.seed, spawn_key=(7,))`에서 뽑습니다.
```
- 새:
```
열 면 표본점은 `SeedSequence(thermal.sample_seed, spawn_key=(7,))`에서 뽑습니다(기본 0, run.seed와 독립이라 seed만 다른 실행의 signal_ideal이 같음).
```

### if_list.md #6
- 이전:
```
`values: Mapping[str, ConfigValue(value, unit, defaulted)]`(radarsim ConfigValue 재사용);
```
- 새:
```
`values: Mapping[str, IrConfigValue(value, unit, defaulted: bool, source: str \| None)]`(irsim 자체 형. radarsim ConfigValue에는 source 필드가 없음; source는 "preset:<이름>" 또는 None);
```

### if_list.md #7
- 이전:
```
`gsd_aim_m: float64`;
```
- 새:
```
`gsd_aim_m: (float64, float64)`(응시점 GSD (R·IFOV, R·IFOV/cos θ_v,aim), 첫 프레임 기준);
```

### if_list.md #8
- 이전:
```
`lam_m: float64 [L]`(균등, 응답 대역 [λ_min, λ_max]); `w_trap: float64 [L]`(사다리꼴 가중, Σ = λ_max − λ_min);
```
- 새:
```
`lam_m: float64 [L]`(균등, 응답 대역 [λ_min, λ_max], L 홀수); `w_quad: float64 [L]`(복합 Simpson 가중 Δλ/3·(1, 4, 2, …, 4, 1), Σ = λ_max − λ_min);
```

### if_list.md #9
- 이전:
```
`ir: IrMaterialModel`(`emissivity(lam_m [L], cos_theta [N]) → float64 [N, L]`, `brdf_eval(lam_m, wi [N,3], wr [N,3], n [N,3]) → float64 [N, L]`,
```
- 새:
```
`ir: IrMaterialModel`(분광 격자를 생성 때 묶음. `emissivity(cos_theta [N]) → float64 [N, L]`, `brdf_eval(wi [N,3], wr [N,3], n [N,3]) → float64 [N, L]`, `clamp_count(cos_theta [N]) → int`(θ > θ_max 표본 수, 경고용),
```

### if_list.md #10
- 이전:
```
| `SolarSpectrum` | IF-03 | `e_sun(lam_m [L], earth_sun_au) → float64 [L]` W/(m²·m), 대기 상단 법선; `source: str` |
```
- 새:
```
| `SolarSpectrum` | IF-03 | 분광 격자를 생성 때 묶음. `e_sun(earth_sun_au) → float64 [L]` W/(m²·m), 대기 상단 법선; `source: str` |
```

### if_list.md #11
- 이전:
```
`l_det: float64 [Hs,Ws]` — photon이면 photons/(s·m²·sr)(η 가중), bolometer면 W/(m²·sr)(α 가중);
```
- 새:
```
`l_det: float64 [Hs,Ws]` — photon이면 photons/(s·m²·sr)(R·η·λ/(hc) 가중), bolometer면 W/(m²·sr)(R·α 가중);
```

### if_list.md #12
- 이전:
```
`far_ground: material_idx → facet`;
```
- 새:
```
`far_ground: region_idx → facet`(지면 영역마다 1개, −1 = 배경 1개);
```

### if_list.md #13
- 이전:
```
`files: list[FileEntry(name, path, shape, dtype, unit, sha256)]`;
```
- 새:
```
`files: list[IrFileEntry(name, path, shape, dtype, unit, sha256)]`(irsim 자체 형. radarsim FileEntry에는 unit이 없음);
```

### if_list.md #14
- 이전:
```
    config: dict | pathlib.Path(.yaml/.yml/.json, UTF-8), 키 집합은 IrConfigSchema(키별 type·unit·range·default·consumers)
    sensor.preset: str ∈ {SW0, MW0, LW0} | 없음

```
- 새:
```
    config: dict | pathlib.Path(.yaml/.yml/.json, UTF-8), 키 집합은 IrConfigSchema(키별 type·unit·range·default·consumers)
    sensor.preset: str ∈ {SW0, MW0, LW0} | 없음
    state_vectors: StateVectors | None(IF-11 API 인자. 주면 platform 절이 없어야 하고, 시야·궤적 사전 검사에 씀)

```

### if_list.md #15
- 이전:
```
    preset 값은 개별 키가 없을 때만 채우고 defaulted = true, source = "preset:<이름>"으로 표시합니다.
    시야 검사(view_above_horizon)는 IF-03의 핀홀 광선 식을 독립 구현하지 않고, IF-01 파생량 계산 UF에서 공통 수식(UF-03-04와 같은 정의)을 씁니다. 수식의 정본은 uf.md UF-03-04입니다.
    분광 격자 기본 L = 200입니다.
```
- 새:
```
    preset 값은 개별 키가 없을 때만 채우고 defaulted = true, source = "preset:<이름>"으로 표시합니다(IrConfigValue).
    시야 검사(view_above_horizon)는 IF-03의 자세·광선 식을 독립 구현하지 않고 그대로 부릅니다. 수식의 정본은 uf.md UF-03-04(자세)와 UF-03-06(광선)입니다. 검사는 모든 프레임의 플랫폼 위치·자세에서 합니다(UF-03-07로 위치 계산).
    분광 격자 기본 L = 201(홀수)입니다.
    메모리 사전 검사: 초표본 격자 Hs·Ws ≤ 6×10⁷, (P1) 열 상태 추정 ≤ 4 GB, 프레임 온도 K·N_f·4 B ≤ 1 GB(N_f는 객체 면 + 지면 셀 + 원거리 면의 사전 추정).
```

### if_list.md #16
- 이전:
```
    - 응답이 BANDS 두 범위에 걸침 → ConfigError("band_out_of_range")
- Linked REQs: REQ-001
```
- 새:
```
    - 응답이 BANDS 두 범위에 걸침 → ConfigError("band_out_of_range")
    - 메모리 추정 초과 → ConfigError("sample_grid_too_large" / "thermal_memory_too_large")
    - 궤적 범위 밖·상태벡터가 프레임 시각을 덮지 않음·응시 퇴화 → GeometryError(t_s) 또는 ConfigError(radarsim 궤적 검사에서 옮김)
- Linked REQs: REQ-001
```

### if_list.md #17
- 이전:
```
platform 절 또는 StateVectors(t_s [N], pos_m [N,3], vel_mps [N,3]), sensor.frame{t0_s, frame_rate_hz, n_frames | times_utc}, sensor.aim_point_m [3], solar.spectrum
```
- 새:
```
platform 절 또는 StateVectors(t_s [N], pos_m [N,3], vel_mps [N,3]), sensor.frame{t0_s, frame_rate_hz, n_frames | times_utc, geometry ∈ {track, fixed}}, sensor.aim_point_m [3], solar{spectrum, enabled}
```

### if_list.md #18
- 이전:
```
    times_utc가 주어지면 플랫폼 시각은 첫 times_utc를 기준으로 상대 초입니다. 외부 상태벡터는 모든 프레임 시각을 덮어야 합니다.
```
- 새:
```
    times_utc가 주어지면 플랫폼 시각은 첫 times_utc를 기준으로 상대 초입니다. 외부 상태벡터는 모든 프레임 시각을 덮어야 합니다.
    geometry = fixed면 모든 프레임이 첫 프레임의 플랫폼 위치·속도·자세를 쓰고, 태양·대기만 프레임 시각으로 새로 계산합니다(일주기 영상열). track이면 플랫폼이 프레임 시각대로 움직입니다.
    위쪽 기준 벡터는 실행 전체에서 하나로 고정합니다(REQ-005).
    solar.enabled = false면 모든 SunState가 below_horizon = true입니다(각도는 기록).
```

### if_list.md #19
- 이전:
```
    (P1) facets: ThermalFacets, directions: float64 [D,3](코사인 가중 반구), 표본점 float64 [N_f, S, 3]
```
- 새:
```
    (P1) facets: ThermalFacets, directions: float64 [D,3](상반구 Fibonacci 격자, 균등 입체각 2π/D; 코사인 가중은 V 합에서 max(0, n̂·ω)로 넣음), 표본점 float64 [N_f, S, 3]
```

### if_list.md #20
- 이전:
```
    엔진 계약은 `RasterEngine.raster(tris_proj float64 [F,3,3], width, height) → (depth float64 [H,W], tri_id int32 [H,W])`입니다. 투영 종류(원근 / 정사영)는 호출자가 미리 적용합니다. builtin 엔진은 CPU(NumPy, 삼각형 묶음 반복)와 GPU(CuPy RawKernel, 원자적 최소 깊이 + 같은 깊이는 작은 tri_id)를 가집니다.
```
- 새:
```
    엔진 계약은 `RasterEngine.raster(tris float64 [F,3,3](x, y, q), width, height) → (key float32 [H,W](빈 표본 −inf), tri_id int32 [H,W](빈 표본 −1))`입니다. 표본마다 q가 가장 큰 삼각형을 남기고, 같은 키면 작은 tri_id를 남깁니다. q는 원근이면 1/z_cam, 정사영이면 태양(또는 하늘) 방향 좌표이고, 투영 종류는 호출자가 미리 적용합니다. builtin 엔진은 CPU(NumPy, 삼각형 묶음 반복)와 GPU(CuPy RawKernel, (float32 키, tri_id) 64비트 묶음 atomicMax)를 가지며 같은 규칙입니다. 정본은 uf.md UF-04 래스터 공통 규약입니다.
```

### if_list.md #21
- 이전:
```
    - 격자 셀 수 > 4×10⁶ → ConfigError(thermal_grid_too_large)

```
- 새:
```
    - 격자 셀 수 > 4×10⁶ → ConfigError(thermal_grid_too_large), 열 상태·프레임 온도 메모리 추정 초과 → ConfigError(thermal_memory_too_large)(IF-01 사전 검사와 같은 식, 세분 뒤 실제 N_f로 다시 확인)

```

### if_list.md #22
- 이전:
```
    radiance_ap: float32 [ny,nx](화소 안 s × s 표본 l_band 평균),
```
- 새:
```
    radiance_ap: float32 [ny,nx](화소 영역 [−½, ½]p의 l_band 평균. s가 홀수면 s × s 블록 평균, 짝수면 경계를 공유하는 (s + 1) × (s + 1) 블록의 사다리꼴 가중(끝 ½) 평균, 정본 UF-07-06),
```

### if_list.md #23
- 이전:
```
    분광 적분은 표본 묶음(기본 2¹⁸ 표본 × L) 단위입니다. 묶음 크기는 결과에 영향을 주지 않습니다(같은 묶음 내 합 순서 고정, 묶음 간 독립).
    밝기온도 역산은 대역 플랑크 표(T 100 ~ 3000 K, 0.01 K 간격)의 단조 보간 + Newton 2회입니다.
```
- 새:
```
    분광 적분은 표본 묶음(기본 2¹⁶ 표본 × L) 단위입니다. λ 축 합은 j = 0 … L − 1 순서의 고정 누적 루프이고 행렬곱(BLAS)을 쓰지 않습니다. 그래서 같은 백엔드에서 묶음 크기만 다른 두 호출의 결과가 비트 동일합니다. CPU·GPU 사이는 REQ-018 허용 오차를 따릅니다.
    밝기온도 역산은 대역 플랑크 표(T 100 ~ 3000 K, 1 K 간격, 실행당 1회)의 단조 보간 + 해석 미분 Newton 3회입니다.
    소재 모델의 방향 방사율 클램프 개수(clamp_count)를 모아, 0보다 크면 실행당 한 번 경고 EMISSIVITY_ANGLE_CLAMPED(개수)를 남깁니다.
```

### if_list.md #24
- 이전:
```
    배열 쓰기는 `radarsim.products.metadata.write_arrays`와 `sha256_file`을 재사용합니다.
```
- 새:
```
    배열 쓰기는 irsim 전용 함수(`write_ir_arrays`)가 합니다. radarsim `write_arrays`는 배열 이름을 radarsim ARRAY_NAMES로 제한하고 FileEntry에 unit이 없어 재사용하지 않습니다. `sha256_file`과 `allocate_array_store`(ArrayStore)는 재사용합니다.
    metadata frames에는 프레임마다 t_utc, pos_m, R_cam2enu, sun을 쓰고, 투영 재현값(aim_point_m, focal_m, pitch_m, nx, ny)을 씁니다(IF-10 투영 오차 측정의 입력).
```

### if_list.md #25
- 이전:
```
    독립 기준 함수: planck_band_ref, brightness_inverse_ref, mtf_ref, project_ref, sun_position_reference_cases, dhr_quadrature_ref(BRDF), svf_analytic_ref, heat_conduction_ref(해석해 3종)
```
- 새:
```
    독립 기준 함수(UF 이름): planck_band_reference(밝기온도 역산 포함, UF-10-01), mtf_reference, project_points_reference(투영 오차 측정 UF-10-05 안), sun_position_reference, dhr_quadrature_reference(BRDF), svf_analytic_reference, heat_conduction_reference(해석해 3종)
```

### if_list.md #26
- 이전:
```
    `irsim.evaluation`은 irsim.scene·render·thermal·atmosphere·radiometry·sensor를 import하지 않습니다.
```
- 새:
```
    `irsim.evaluation`은 irsim.scene·geometry·render·thermal·atmosphere·radiometry·sensor를 import하지 않습니다.
```

### if_list.md #27
- 이전:
```
| D-IR6 | P1에서 열 면 = 렌더 면(세분된 메시) + 지면 격자 셀 + 소재별 원거리 지면입니다.
```
- 새:
```
| D-IR6 | P1에서 열 면 = 렌더 면(세분된 메시) + 지면 격자 셀 + 원거리 지면(지면 영역마다 1개 + 배경 1개)입니다.
```

### if_list.md #28
- 이전:
```
trace·select_backend·write_arrays는 재사용합니다.
```
- 새:
```
trace·select_backend·sha256_file·allocate_array_store는 재사용합니다. write_arrays는 배열 이름이 radarsim 산출물로 제한돼 재사용하지 않습니다(irsim 전용 기록 함수).
```

## if_decomposition.md (20건)

### if_decomposition.md #1
- 이전:
```
`IF-acceptance` = IF 범위에서만 판정.
```
- 새:
```
`IF-acceptance` = IF 범위에서만 판정. uf.md의 Ownership 값 `guard-rail+chain`은 여기의 `guard-rail + IF-chain`과 같은 뜻입니다(두 검사 도구의 표기 차이).
```

### if_decomposition.md #2
- 이전:
```
│     Input:  raw_config, IrConfigSchema → Output: normalized (Mapping[str, ConfigValue])
│     Note: 점 표기 펼침, preset 채움, 단위 변환(_um → m, _deg → rad 등),
```
- 새:
```
│     Input:  raw_config, IrConfigSchema → Output: normalized (Mapping[str, IrConfigValue])
│     Note: 점 표기 펼침, preset 채움(source 표시), 접미사 단위 변환(_um, _mm, _deg, _urad, _mk, _pct, _per_km, _hpa, _h 등, 표는 UF-01-02),
```

### if_decomposition.md #3
- 이전:
```
균등 L점, 사다리꼴 가중
```
- 새:
```
균등 L점(L 홀수), 복합 Simpson 가중
```

### if_decomposition.md #4
- 이전:
```
│     Note: 첫·끝 프레임 자세에서 IFOV, GSD,
```
- 새:
```
│     Note: 모든 프레임 자세에서 IFOV, GSD(첫 프레임), 초표본 격자 메모리 상한,
```

### if_decomposition.md #5
- 이전:
```
└── UF-01-07: validate_ir_config           [depends on UF-01-01 ~ 06]
```
- 새:
```
└── UF-01-07: validate_ir_config           [depends on UF-01-01 ~ 06, UF-03-03, UF-03-07]
```

### if_decomposition.md #6
- 이전:
```
│     Input:  objects, RawMesh usemtl, keep mask, material index → Output:
```
- 새:
```
│     Input:  objects, RawMesh usemtl, keep mask, material index(UF-02-11이 먼저 정한 소재 이름 → 색인) → Output:
```

### if_decomposition.md #7
- 이전:
```
      Note: 객체 병합, 빈 장면 경고, 소재 레코드 조립
```
- 새:
```
      Note: 쓰인 소재 이름의 색인을 먼저 정함(UF-02-08·09 입력), 객체 병합, 빈 장면 경고, 소재 레코드 조립
```

### if_decomposition.md #8
- 이전:
```
[→ sequential] (UF-04-04 ‖ UF-04-07) → UF-04-03 → UF-04-01/02 → UF-04-05 → UF-04-06 → UF-04-08 → UF-04-09 → UF-04-12
```
- 새:
```
[→ sequential] UF-04-04 → UF-04-03 → UF-04-01/02 → UF-04-05 → UF-04-06 → UF-04-07(범위가 렌더 표본점에 의존) → UF-04-08 → UF-04-09 → UF-04-12
```

### if_decomposition.md #9
- 이전:
```
│     Input:  tris_proj float64 [F,3,3] (화면 x, y, 깊이), W, H → Output: depth float64 [H,W], tri_id int32 [H,W]
│     Note: 경계 상자 + 모서리 함수, 표본 중심 판정, 상단-왼쪽 규칙, 같은 깊이는 작은 tri_id
```
- 새:
```
│     Input:  tris float64 [F,3,3] (화면 x, y, q), W, H → Output: key float32 [H,W](빈 −inf), tri_id int32 [H,W](빈 −1)
│     Note: 경계 상자 + 모서리 함수, 표본 중심 판정, 상단-왼쪽 규칙, q 최대(float32 키) + 같은 키는 작은 tri_id
```

### if_decomposition.md #10
- 이전:
```
│     Note: CuPy RawKernel, 64비트 (깊이 비트, tri_id) 결합 원자적 최솟값
```
- 새:
```
│     Note: CuPy RawKernel, 64비트 (float32 키 비트, tri_id) 결합 atomicMax, CPU와 같은 규칙
```

### if_decomposition.md #11
- 이전:
```
│     Input:  facets, mesh, directions [D,3], 가중 → Output: v_sky [N_f]
│     Note: 방향마다 정사영 깊이 지도, 면 표본점 가림 판정, 코사인 가중 합
```
- 새:
```
│     Input:  facets, mesh, directions [D,3](Fibonacci 균등 입체각) → Output: v_sky [N_f]
│     Note: 방향마다 정사영 깊이 지도, 면 표본점 가림 판정, max(0, n·ω) 가중 합
```

### if_decomposition.md #12
- 이전:
```
+ 소재별 원거리 면, 층화 표본점
```
- 새:
```
+ 원거리 면(지면 영역마다 1개 + 배경 1개), 층화 표본점(thermal.sample_seed)
```

### if_decomposition.md #13
- 이전:
```
│     Note: 표(100 ~ 3000 K, 0.01 K) + Newton 2회, 범위 밖 NaN
```
- 새:
```
│     Note: 표(100 ~ 3000 K, 1 K) + 해석 미분 Newton 3회, 범위 밖 NaN
```

### if_decomposition.md #14
- 이전:
```
→ Output: T [Hs,Ws], (P1) v_sky [Hs,Ws]
│     Note: hit_kind별 조회
```
- 새:
```
→ Output: mat_idx int16 [Hs,Ws], T [Hs,Ws], (P1) v_sky [Hs,Ws]
│     Note: hit_kind별 조회
```

### if_decomposition.md #15
- 이전:
```
│     Note: REQ-008 식, 묶음 단위 분광 적분(사다리꼴 × 응답 / η·λ/hc / α)
```
- 새:
```
│     Note: REQ-008 식, 묶음 단위 분광 적분(Simpson 가중 × R / R·η·λ/hc / R·α, λ 고정 순서 누적)
```

### if_decomposition.md #16
- 이전:
```
│     Note: 여유 제외, 화소 s × s 블록 평균
```
- 새:
```
│     Note: 여유 제외, 화소 영역 평균(홀수 s는 s × s 블록, 짝수 s는 (s + 1)² 사다리꼴 가중)
```

### if_decomposition.md #17
- 이전:
```
      Note: 조립, 경고(SUPERSAMPLING_LOW, PIXELS_SATURATED)
```
- 새:
```
      Note: 조립(경고는 하위 UF가 남김: SUPERSAMPLING_LOW는 UF-08-03, PIXELS_SATURATED는 UF-08-05·06)
```

### if_decomposition.md #18
- 이전:
```
      Note: radarsim write_arrays(npy·hdf5) 재사용, sha256, .partial → 최종 이름, 실패 시 정리
```
- 새:
```
      Note: irsim 전용 write_ir_arrays(npy·hdf5, radarsim sha256_file·ArrayStore 재사용), .partial → 최종 이름, 실패 시 정리
```

### if_decomposition.md #19
- 이전:
```
│     Note: 기준값은 출처 표기 상수(원문 대조 후 확정), 독립 적위 근사식
```
- 새:
```
│     Note: 기준값은 출처 표기 상수(원문 대조 후 확정), Spencer(1971) 적위 급수 + 천정각 최솟값 탐색
```

### if_decomposition.md #20
- 이전:
```
| UF-01-02 | IF-01 | normalize_ir_config | dict | Mapping[str, ConfigValue] |
```
- 새:
```
| UF-01-02 | IF-01 | normalize_ir_config | dict | Mapping[str, IrConfigValue] |
```

## uf.md (66건)

### uf.md #1
- 이전:
```
time_utc: str ISO 8601 `Z` (필수)
```
- 새:
```
time_utc: str ISO 8601 `Z` 또는 `+00:00` (필수)
```

### uf.md #2
- 이전:
```
frame{t0_s (0), frame_rate_hz, n_frames (1), times_utc: list[str] (없음)}, spectral{band_um [2] \| response{lambda_um[], value[]}, n_lambda (200)}
```
- 새:
```
frame{t0_s (0), frame_rate_hz, n_frames (1), times_utc: list[str] (없음), geometry ∈ {track, fixed} (track)}, spectral{band_um [2] \| response{lambda_um[], value[]}, n_lambda (201, 홀수)}
```

### uf.md #3
- 이전:
```
| render | engine (builtin), shadow_texel_m (= min(gsd_aim)/(2s)) |
```
- 새:
```
| render | engine (builtin), shadow_texel_m (= min(gsd_aim_m 두 성분)/(2s)) |
```

### uf.md #4
- 이전:
```
svf_directions (256), sun_samples_per_facet (16),
```
- 새:
```
svf_directions (256), sun_samples_per_facet (16, 제곱수), sample_seed (0),
```

### uf.md #5
- 이전:
```
      - normalized: Mapping[str, ConfigValue(value, unit, defaulted: bool)], 길이 m, 파장 m, 각도 rad, 시각 datetime(UTC)
```
- 새:
```
      - normalized: Mapping[str, IrConfigValue(value, unit, defaulted: bool, source: str | None)], 길이 m, 파장 m, 각도 rad, 온도 K, 비율 무차원, 시각 datetime(UTC)
```

### uf.md #6
- 이전:
```
    단위 접미사(_um → ×1e-6 m, _mm → ×1e-3 m, _deg → rad, _urad → ×1e-6 rad)로 변환하고, time_utc는 ISO 8601 `Z` 또는 `+00:00`만 받아 datetime(UTC)으로 바꿉니다.
```
- 새:
```
    접미사로 변환합니다: _um ×1e-6 m, _mm ×1e-3 m, _deg → rad, _urad ×1e-6 rad, _mk ×1e-3 K, _pct ×1e-2, _per_km ×1e-3 m⁻¹, _h ×3600 s, _hpa·_c·_e·_eps·_dn·_m·_k·_s·_hz·_mps는 그대로입니다. time_utc는 ISO 8601 `Z` 또는 `+00:00`만 받아 datetime(UTC)으로 바꿉니다.
```

### uf.md #7
- 이전:
```
    photon이면 t_int_s ≤ 1/frame_rate_hz를 검사합니다. 소재 수준의 온도 누락은 IF-02가 검사합니다.
```
- 새:
```
    photon이면 t_int_s ≤ 프레임 간격(frame_rate_hz면 1/frame_rate_hz, times_utc면 최소 간격, 프레임 1장이면 검사 없음)을 확인합니다. sun_samples_per_facet은 제곱수여야 합니다. 소재 수준의 온도 누락은 IF-02가 검사합니다.
```

### uf.md #8
- 이전:
```
    - t_int_s > 1/frame_rate_hz: ConfigError(key="sensor.detector.t_int_s", violated_rule="out_of_range")
```
- 새:
```
    - t_int_s > 프레임 간격: ConfigError(key="sensor.detector.t_int_s", violated_rule="out_of_range")
    - sun_samples_per_facet이 제곱수가 아님(예: 10): ConfigError(key="thermal.sun_samples_per_facet", violated_rule="out_of_range")
```

### uf.md #9
- 이전:
```
- Goal: 센서 분광 응답에서 대역 라벨과 균등 분광 격자·사다리꼴 가중·검출기 가중을 만든다
```
- 새:
```
- Goal: 센서 분광 응답에서 대역 라벨과 균등 분광 격자·Simpson 구적 가중·검출기 가중을 만든다
```

### uf.md #10
- 이전:
```
n_lambda int ∈ [16, 4000]}
```
- 새:
```
n_lambda int ∈ [17, 4001] 홀수}
```

### uf.md #11
- 이전:
```
      - grid: SpectralGrid(lam_m float64 [L], w_trap float64 [L],
```
- 새:
```
      - grid: SpectralGrid(lam_m float64 [L], w_quad float64 [L],
```

### uf.md #12
- 이전:
```
λ_j = λ_min + j·Δλ(L점), w_trap은 양 끝 Δλ/2, 나머지 Δλ입니다.
```
- 새:
```
λ_j = λ_min + j·Δλ(L점, L 홀수), w_quad는 복합 Simpson 가중 Δλ/3·(1, 4, 2, 4, …, 2, 4, 1)입니다.
```

### uf.md #13
- 이전:
```
    - n_lambda < 16: UF-01-02에서 이미 거부(방어적 재검사 시 ConfigError("out_of_range"))
```
- 새:
```
    - n_lambda < 17 또는 짝수: UF-01-02에서 이미 거부(방어적 재검사 시 ConfigError("out_of_range"))
```

### uf.md #14
- 이전:
```
- Goal: 첫·마지막 프레임 기하에서 IFOV·응시점 GSD·시선 천정각 범위·여유 화소를 계산하고 시야가 지면 아래를 향하는지 검사한다
```
- 새:
```
- Goal: 모든 프레임 기하에서 IFOV·응시점 GSD·시선 천정각 범위·여유 화소를 계산하고 시야가 지면 아래를 향하는지 검사한다
```

### uf.md #15
- 이전:
```
      - normalized: Mapping[str, ConfigValue], grid: SpectralGrid
      - positions: float64 [2,3] m ENU(첫·마지막 프레임 플랫폼 위치, UF-03-07 순수 함수로 계산), vel: float64 [2,3] m/s
```
- 새:
```
      - normalized: Mapping[str, IrConfigValue], grid: SpectralGrid
      - positions: float64 [K,3] m ENU(모든 프레임 플랫폼 위치, UF-03-07 순수 함수로 계산, geometry = fixed면 같은 행 K개), vel: float64 [K,3] m/s
```

### uf.md #16
- 이전:
```
두 프레임 자세(UF-03-04)에서 여유를 포함한 시야를 9 × 9 광선(UF-03-06)으로 덮습니다.
```
- 새:
```
위쪽 기준(UF-03-04 규칙, 실행 전체 고정)을 정한 뒤 모든 프레임 자세에서 여유를 포함한 시야를 9 × 9 광선(UF-03-06)으로 덮습니다. 직선 궤적이 응시점 위를 지나도 중간 프레임을 놓치지 않습니다.
```

### uf.md #17
- 이전:
```
    - 시선 천정각이 89.9°를 넘는 광선: ConfigError("view_above_horizon")(지평선 근접 거부)
```
- 새:
```
    - 시선 천정각이 89.9°를 넘는 광선: ConfigError("view_above_horizon")(지평선 근접 거부)
    - Hs·Ws = (ny + 2M)s·(nx + 2M)s > 6×10⁷(예: 640 × 512, s = 16): ConfigError(key="sensor.supersample", violated_rule="sample_grid_too_large")
    - K가 커서(10⁴) 자세 계산이 많음: 프레임 위치가 같은 행은 한 번만 계산(fixed면 1회)
```

### uf.md #18
- 이전:
```
    로드 → 정규화 → 키 조합 → 분광 격자 → (UF-03-03으로 프레임 시각, UF-03-07로 첫·끝 위치) → 파생량 → 해시 순서로 부릅니다.
```
- 새:
```
    로드 → 정규화 → 키 조합 → 분광 격자 → (UF-03-03으로 프레임 시각, UF-03-07로 모든 프레임 위치) → 파생량 → 해시 순서로 부릅니다.
```

### uf.md #19
- 이전:
```
      - emis: EmissivityModel(kind, emissivity(cos_theta: float64 [N]) → float64 [N, L] ∈ [0, 1], is_gray_isotropic: bool)
```
- 새:
```
      - emis: EmissivityModel(kind, emissivity(cos_theta: float64 [N]) → float64 [N, L] ∈ [0, 1], clamp_count(cos_theta [N]) → int, is_gray_isotropic: bool) — 상태 없는 순수 함수
```

### uf.md #20
- 이전:
```
    spectral_directional은 (θ, λ) 이중 선형 보간이고, θ > θ_max면 θ_max 값을 쓰며 경고 EMISSIVITY_ANGLE_CLAMPED를 1회 남깁니다.
```
- 새:
```
    spectral_directional은 (θ, λ) 이중 선형 보간이고, θ > θ_max면 θ_max 값을 씁니다. 그런 표본 수는 clamp_count가 돌려주고, 경고 EMISSIVITY_ANGLE_CLAMPED는 IF-07(UF-07-05)이 실행당 1회 남깁니다.
```

### uf.md #21
- 이전:
```
    N(θ_i)는 상반구에서 ∫ D cos θ_r dΩ_r를 θ_i 0 ~ 89.9°(0.1° 간격 900점)마다 θ_r 128점 Gauss–Legendre × φ_r 256점 수치 적분으로 미리 구하고, 질의 때 선형 보간합니다.
```
- 새:
```
    N(θ_i) = ∫ D·max(0, cos θ_r) dΩ_r를 거울 방향을 극으로 둔 좌표(ψ, β)에서 ψ ∈ [0, min(π, 8σ_l)] 128점 Gauss–Legendre × β 256점으로 θ_i 0 ~ 89.9°(0.1° 간격 900점)마다 미리 구하고, 질의 때 선형 보간합니다. 엽 폭에 맞춘 좌표라 σ_l = 0.5°에서도 엽 안 표본이 줄지 않습니다.
```

### uf.md #22
- 이전:
```
    - θ_i ≥ 89.9°: 표 끝값 사용
```
- 새:
```
    - θ_i ≥ 89.9°: 표 끝값 사용
    - σ_l = 0.5°(하한): 표의 N을 독립 고밀도 적분(ψ 1024점)과 비교해 상대 ≤ 1e-5(단위 시험)
```

### uf.md #23
- 이전:
```
arcmin × (P/1010)·(283/(273 + T))이고, 겉보기 고도 > −1°에서만 더합니다.
```
- 새:
```
arcmin × (P/1010)·(283/(273 + T))이고(h는 굴절 전 참고도), 참고도 h > −1°에서만 더합니다.
```

### uf.md #24
- 이전:
```
      - pos_m: float64 [3], aim_m: float64 [3], vel_mps: float64 [3], focal_m > 0, pitch_m > 0, nx, ny: int
```
- 새:
```
      - pos_m: float64 [3], aim_m: float64 [3], up_ref: float64 [3] 단위(실행 전체 고정, 호출자가 정함), focal_m > 0, pitch_m > 0, nx, ny: int
```

### uf.md #25
- 이전:
```
    f̂ = (aim − pos)/|aim − pos|입니다. 위쪽 기준은 ẑ이고, |f̂·ẑ| > 0.99면 속도의 수평 성분을 정규화해 씁니다.
```
- 새:
```
    f̂ = (aim − pos)/|aim − pos|입니다. up_ref는 호출자(UF-01-05, UF-03-08)가 실행당 한 번 정합니다: 모든 프레임에서 |f̂·ẑ| ≤ 0.99면 ẑ, 아니면 첫 프레임 속도의 수평 성분(정규화)입니다.
```

### uf.md #26
- 이전:
```
    - 천저 응시(|f̂·ẑ| > 0.99)이고 속도 수평 성분 < 1e-6 m/s: GeometryError("undefined_roll")
```
- 새:
```
    - up_ref를 속도로 정해야 하는데 첫 프레임 속도 수평 성분 < 1e-6 m/s: GeometryError("undefined_roll")(호출자 단계)
    - |f̂·up_ref| > 0.99인 프레임(고정 위쪽과 시선이 거의 평행): GeometryError("degenerate_pointing")
```

### uf.md #27
- 이전:
```
      - t_s: float64 [K] 상대 초
    Output:
      - pos_m: float64 [K,3] ENU, vel_mps: float64 [K,3]
```
- 새:
```
      - t_s: float64 [K] 상대 초, geometry ∈ {track, fixed}(기본 track)
    Output:
      - pos_m: float64 [K,3] ENU, vel_mps: float64 [K,3]
```

### uf.md #28
- 이전:
```
직선이면 `radarsim.trajectory.straight_line_trajectory(start, speed, heading, t_s)`이고, 외부면 `check_state_vectors` → `hermite_interpolate(sv, t_s)`입니다.
```
- 새:
```
직선이면 `radarsim.trajectory.straight_line_trajectory(start, speed, heading, t_s)`이고, 외부면 `check_state_vectors` → `hermite_interpolate(sv, t_s)`입니다. geometry = fixed면 t_s[0] 한 시각으로 구해 K행으로 복제합니다.
```

### uf.md #29
- 이전:
```
    - K = 1(직선): radarsim 함수가 1개 시각을 받는지 확인 시험, 안 받으면 2개로 만들어 첫 행만 반환
```
- 새:
```
    - K = 1: 두 radarsim 함수 모두 길이 1 배열을 그대로 받습니다(직선은 t − t[0] = 0, Hermite는 구간 색인을 clip, src/radarsim/trajectory.py 확인). 단위 시험으로 고정
```

### uf.md #30
- 이전:
```
    UF-03-03 → UF-03-07 → 프레임마다 UF-03-04와 UF-03-01을 부르고 묶습니다.
```
- 새:
```
    UF-03-03 → UF-03-07 → 모든 프레임 f̂로 up_ref를 한 번 정함 → 프레임마다 UF-03-04와 UF-03-01을 부르고 묶습니다.
    solar.enabled = false면 모든 SunState(와 IF-05의 sun_at 결과)를 below_horizon = true로 바꾸고 각도는 그대로 둡니다.
```

### uf.md #31
- 이전:
```
    - W·H > 16384: RenderError("raster_too_large")
```
- 새:
```
    - W > 16384 또는 H > 16384: RenderError("raster_too_large")(면적 상한은 UF-04-04의 6×10⁷)
```

### uf.md #32
- 이전:
```
- Goal: 태양 방향 정사영으로 메시 깊이 지도(그림자 지도)를 만든다
```
- 새:
```
- Goal: 주어진 방향(태양 또는 하늘 방향) 정사영으로 메시 깊이 지도(그림자 지도)를 만든다
```

### uf.md #33
- 이전:
```
      - mesh: SceneMesh, sun: SunState(below_horizon = false), bbox_points: float64 [P,3](덮어야 할 점들의 경계 상자 꼭짓점), texel_m: float > 0
```
- 새:
```
      - mesh: SceneMesh, w: float64 [3] 단위 방향(w_z > 0; 태양이면 SunState.dir_enu, SVF면 하늘 방향 ω), bbox_points: float64 [P,3](덮어야 할 점들의 경계 상자 꼭짓점), texel_m: float > 0(그림자·SVF 모두 render.shadow_texel_m)
```

### uf.md #34
- 이전:
```
    w = 태양 방향, u = normalize(ẑ × w)(태양이 천정 근처면 x̂ × w), v = w × u입니다.
```
- 새:
```
    u = normalize(ẑ × w)(w가 천정 근처면 x̂ × w), v = w × u입니다.
```

### uf.md #35
- 이전:
```
    - below_horizon = true: 호출하지 않음(호출되면 RenderError("sun_below_horizon"))
```
- 새:
```
    - w_z ≤ 0(태양 수평선 아래): 호출하지 않음(호출되면 RenderError("direction_below_horizon"))
```

### uf.md #36
- 이전:
```
      - smap: ShadowMap, points: float64 [N,3], normals: float64 [N,3] 단위, sun: SunState
```
- 새:
```
      - smap: ShadowMap, points: float64 [N,3], normals: float64 [N,3] 단위, w: float64 [3] 단위(smap을 만든 방향)
```

### uf.md #37
- 이전:
```
    점의 (u, v)로 최근접 텍셀의 키 K를 읽고, K ≤ w·P + bias면 일사입니다. bias = 1.5·texel·min(tan θ_i, 10), cos θ_i = n·w입니다.
    n·w ≤ 0(면이 태양을 등짐)이거나 태양이 수평선 아래면 0입니다.
```
- 새:
```
    점의 (u, v)로 최근접 텍셀의 키 K를 읽고, K ≤ w·P + bias면 일사(가리지 않음)입니다. bias = 1.5·texel·min(tan θ_i, 10) + 2⁻²¹·max(|K|, 1 m)이고, 둘째 항은 float32 키 반올림 여유(약 4 ulp)라 θ_i = 0 면의 자기 그림자를 막습니다. cos θ_i = n·w입니다.
    n·w ≤ 0(면이 그 방향을 등짐)이면 0입니다.
```

### uf.md #38
- 이전:
```
    - 지면 점(n = ẑ): 같은 규칙
```
- 새:
```
    - 지면 점(n = ẑ): 같은 규칙
    - 정면 입사(n = w, tan θ_i = 0): float32 반올림 여유 항만으로 자기 그림자 없음(단위 시험)
```

### uf.md #39
- 이전:
```
방향마다 UF-04-07(방향 = 그 하늘 방향)로 깊이 지도를 만들고 UF-04-08로 표본점 가림을 판정합니다.
```
- 새:
```
방향마다 UF-04-07(w = 그 하늘 방향, texel = render.shadow_texel_m, 8192² 상한 규칙 동일)로 깊이 지도를 만들고 UF-04-08(같은 w)로 표본점 가림을 판정합니다.
```

### uf.md #40
- 이전:
```
    - S가 제곱수가 아님: ⌈√S⌉² 표본을 만든 뒤 앞 S개 사용(결정적)
```
- 새:
```
    - S가 제곱수가 아님: UF-01-03이 거부(방어적 재검사 시 ConfigError("out_of_range")). 앞 S개만 쓰면 층이 한쪽에 몰려 면 평균이 편향되므로 잘라 쓰지 않음
    - 열 상태 메모리 추정(N_f·J_max·8 B × 8 배열) > 4 GB 또는 K·N_f·4 B > 1 GB: ConfigError(key="thermal", violated_rule="thermal_memory_too_large")(J_max는 층 구성에서 미리 셈)
```

### uf.md #41
- 이전:
```
지면 셀의 총 두께 < 3·√(2κ_eff/ω)이면 경고 THERMAL_DEPTH_SHALLOW를 남깁니다.
```
- 새:
```
지면 셀의 총 두께 < 3·√(2κ_eff/ω)이면 경고 THERMAL_DEPTH_SHALLOW를 남깁니다. κ_eff = k_eff/(ρc)_eff, k_eff = Σd_i / Σ(d_i/k_i)(직렬), (ρc)_eff = Σ(ρc)_i d_i / Σd_i입니다.
```

### uf.md #42
- 이전:
```
      - T: float64 [N_f, J_max] K, grid: LayerGrid, forcing_n, forcing_n1: Forcing(t_n, t_{n+1}), eps_lw float64 [N_f], dt: float s
```
- 새:
```
      - T: float64 [N_f, J_max] K, grid: LayerGrid, forcing_n, forcing_n1: Forcing(t_n, t_{n+1}), eps_lw float64 [N_f], dt: float s
      - front_bc: "energy_balance"(기본) | ("dirichlet", T₀(t) → K)(시험용 인자, config 키 아님; 해석해 수락 시험에서 표면 절점을 주어진 값으로 고정)
```

### uf.md #43
- 이전:
```
    예열 구간에서는 초기 T_air + 10 K인 탐침 사본을 같은 일괄 풀이에 붙여 함께 풀고,
```
- 새:
```
    본 해는 모든 절점을 t_start의 T_air로 두고 시작합니다(고정 온도 면 제외). 예열 구간에서는 초기 T_air + 10 K인 탐침 사본을 같은 일괄 풀이에 붙여 함께 풀고,
```

### uf.md #44
- 이전:
```
에너지 잔차는 Σ q_surf·dt + 뒷면 유속 − Σ C ΔT를 면별로 누적해 상대값 최대를 기록합니다.
```
- 새:
```
에너지 잔차는 Σ(q_surf + q_back)·dt − Σ C ΔT(J/m², 유입 +)를 면별로 누적해 상대값 최대를 기록합니다.
```

### uf.md #45
- 이전:
```
      - beta: float64 [L] 1/m(스칼라는 상수 배열),
```
- 새:
```
      - beta: float64 [L] 1/m(지면 소광계수, config _per_km에서 ×1e-3 변환, 스칼라는 상수 배열),
```

### uf.md #46
- 이전:
```
    τ_v(θ) = exp(−β·h_sensor/cos θ), L_path = (1 − τ_v)·B_λ(T_air)입니다. τ_s = exp(−β·H_s/cos θ_s)이고 태양 아래면 0입니다.
```
- 새:
```
    소광계수 β·e^{−z/H_s} 한 연직 분포에서 τ_v(θ) = exp(−β·H_s·(1 − e^{−h_sensor/H_s})/cos θ), L_path = (1 − τ_v)·B_λ(T_air)입니다. τ_s = exp(−β·H_s/cos θ_s)(전층)이고 태양 아래면 0입니다.
```

### uf.md #47
- 이전:
```
    - β = 0: τ = 1, L_path = 0, E_sky = 0(none과 같음)
```
- 새:
```
    - β = 0: τ = 1, L_path = 0, E_sky = 0(none과 같음)
    - h_sensor ≫ H_s(15 km, H_s 2 km): 시선 광학 두께가 전층 β·H_s/cos θ에 다가가고 넘지 않음(시험)
```

### uf.md #48
- 이전:
```
(태양 아래면 tau_s = 0, e_sky·l_path는 표의 최대 θ_s 행이 90° 이상을 덮을 때만 허용).
```
- 새:
```
(태양 아래면 tau_s = 0이고, e_sky·l_path는 θ_s를 표의 최대 행으로 잘라 그 행 값을 씁니다. 야간 프레임이 있으면 최대 행 ≥ 90°를 UF-06-05가 보장).
```

### uf.md #49
- 이전:
```
    - θ_s가 표 범위 밖(태양 위): ConfigError(key="atmosphere.path", violated_rule="table_coverage")
```
- 새:
```
    - θ_s가 표 범위 밖(태양 위): ConfigError(key="atmosphere.path", violated_rule="table_coverage")
    - 태양 아래인데 표의 최대 θ_s 행 < 90°: ConfigError("table_coverage")(UF-06-05 선검사 뒤라 방어적)
```

### uf.md #50
- 이전:
```
    - 모든 프레임이 야간: θ_s 피복 검사 생략
```
- 새:
```
    - 야간 프레임(solar.enabled = false 포함)이 하나라도 있음: 표의 최대 θ_s 행 ≥ 90°인지 검사, 아니면 ConfigError("table_coverage")(야간 행 없음). 모든 프레임이 야간이면 태양 위 피복 검사는 생략
```

### uf.md #51
- 이전:
```
> 기호: 분광 격자 λ_j, 사다리꼴 가중 w_j, 상대 응답 R_j, 검출기 가중 D_j = η_j·λ_j/(hc)(photon) 또는 α_j(bolometer). 대역량 l_band = Σ_j w_j R_j L_j, l_det = Σ_j w_j D_j L_j.
```
- 새:
```
> 기호: 분광 격자 λ_j, Simpson 구적 가중 w_j(SpectralGrid.w_quad), 상대 응답 R_j(광학·필터), 검출기 가중 D_j = η_j·λ_j/(hc)(photon) 또는 α_j(bolometer). 대역량 l_band = Σ_j w_j R_j L_j, l_det = Σ_j w_j R_j D_j L_j(검출기 신호는 필터 응답과 검출기 응답을 함께 곱함).
```

### uf.md #52
- 이전:
```
    l_band = L·(w R), l_det = L·(w D)를 행렬-벡터 곱으로 줄입니다. 묶음 안 합 순서는 λ 오름차순으로 고정합니다.
```
- 새:
```
    l_band = Σ_j L_j·(w_j R_j), l_det = Σ_j L_j·(w_j R_j D_j)를 j = 0 … L − 1 순서의 고정 누적 루프로 줄입니다(행렬곱·BLAS를 쓰지 않아 합 순서가 정해짐).
```

### uf.md #53
- 이전:
```
    - 묶음 크기만 다른 두 호출: 결과 비트 동일(시험)
```
- 새:
```
    - 묶음 크기만 다른 두 호출(같은 백엔드): 결과 비트 동일(시험). 표본마다 같은 순서로 누적하므로 묶음 경계와 무관
```

### uf.md #54
- 이전:
```
    - 소재 모델 호출 실패(non_unit_direction): RadiometryError 전파
```
- 새:
```
    - 소재 모델 호출 실패(non_unit_direction): RadiometryError 전파
    - 방향 방사율 θ > θ_max 표본: 소재 모델 clamp_count를 모아 0보다 크면 실행당 1회 경고 EMISSIVITY_ANGLE_CLAMPED(개수)
```

### uf.md #55
- 이전:
```
weight: float64 [L](A8 가중 스펙트럼 × D)
```
- 새:
```
weight: float64 [L](A8 가중 스펙트럼 B × R × D)
```

### uf.md #56
- 이전:
```
    가중 W는 SW 대역이면 B(λ, 5772 K)·D, MW·LW면 B(λ, T_ref)·D입니다.
```
- 새:
```
    가중 W는 SW 대역이면 B(λ, 5772 K)·R·D, MW·LW면 B(λ, T_ref)·R·D입니다(T_ref = optics.weight_t_ref_k, A8).
```

### uf.md #57
- 이전:
```
    T_ref 흑체가 시야를 채우고 대기가 없을 때의 P(T) = FF·p²·π/(1 + 4F²)·[τ_o·Σ w α B(λ, T) + (1 − τ_o)·Σ w α B(λ, T_optics)·[optics_emission]]입니다.
```
- 새:
```
    T_ref(= detector.netd_ref_k) 흑체가 시야를 채우고 대기가 없을 때의 P(T) = FF·p²·π/(1 + 4F²)·[τ_o·Σ w R α B(λ, T) + (1 − τ_o)·Σ w R α B(λ, T_optics)·[optics_emission]]입니다(l_det와 같은 R·α 가중).
```

### uf.md #58
- 이전:
```
    프레임마다 t_utc·pos_m·태양(zenith, azimuth, below_horizon)을 기록하고, 값은 JSON 직렬화 가능 형태(유한 float, 목록)로 바꿉니다.
```
- 새:
```
    프레임마다 t_utc·pos_m·R_cam2enu·태양(zenith, azimuth, below_horizon)을 기록하고, 투영 재현값(aim_point_m, focal_m, pitch_m, nx, ny)과 solar_enabled를 적습니다. 값은 JSON 직렬화 가능 형태(유한 float, 목록)로 바꿉니다.
```

### uf.md #59
- 이전:
```
    `radarsim.products.metadata.write_arrays(arrays = {name: "store"}, format, array_store)`로 배열을 쓰고 sha256을 받습니다.
```
- 새:
```
    irsim `write_ir_arrays(arrays, format, array_store)`로 배열을 쓰고 `radarsim.products.metadata.sha256_file`(npy) 또는 데이터 바이트 SHA-256(hdf5)을 받습니다. radarsim write_arrays는 ARRAY_NAMES 밖 이름을 거부해 쓰지 않습니다.
```

### uf.md #60
- 이전:
```
> 격리 규칙: `src/irsim/evaluation/`는 irsim.scene·render·thermal·atmosphere·radiometry·sensor를 import하지 않습니다
```
- 새:
```
> 격리 규칙: `src/irsim/evaluation/`는 irsim.scene·geometry·render·thermal·atmosphere·radiometry·sensor를 import하지 않습니다
```

### uf.md #61
- 이전:
```
    미분 → Hann 창 → FFT 크기 → DC 정규화를 하고, bin의 sinc(1/4) 보정을 나눕니다.
```
- 새:
```
    중앙 차분 미분 → Hann 창 → FFT 크기 → DC 정규화를 하고, bin 평균과 중앙 차분의 전달 함수 sinc(ν·Δ)·sinc(2ν·Δ)(Δ = 1/4 화소, ν cyc/px, sinc(x) = sin(πx)/(πx))로 나눕니다.
```

### uf.md #62
- 이전:
```
pose 기록값(metadata: origin, R, focal, pitch, nx, ny)
```
- 새:
```
pose 기록값(metadata frames[k]: pos_m, R_cam2enu와 투영 재현값 focal_m, pitch_m, nx, ny; UF-09-03이 기록)
```

### uf.md #63
- 이전:
```
하지·동지 정오 사례는 독립 적위 근사(Spencer 1971 급수)로 |φ − δ| 기준값을 만들어 굴절 끈 상태로 비교합니다.
```
- 새:
```
하지·동지 사례는 sun_fn으로 그날 천정각 최솟값을 1분 간격 탐색해 구하고(굴절 끔), 독립 적위 근사(Spencer 1971 급수, 원문 대조 필요)로 만든 |φ − δ|와 ≤ 0.1°로 비교합니다.
```

### uf.md #64
- 이전:
```
      - seed: int ≥ 0, n_frames: int ≥ 1
```
- 새:
```
      - seed: int ≥ 0(run.seed), n_frames: int ≥ 1, sample_seed: int ≥ 0(thermal.sample_seed, 기본 0)
```

### uf.md #65
- 이전:
```
facet = Generator(PCG64(SeedSequence(seed, spawn_key = (7,))))입니다.
```
- 새:
```
facet = Generator(PCG64(SeedSequence(sample_seed, spawn_key = (7,))))이고 run.seed와 독립입니다(seed만 다른 실행의 signal_ideal이 같음).
```

### uf.md #66
- 이전:
```
Mapping[str, ConfigValue] (2곳: UF-01-03·UF-01-06 입력)
```
- 새:
```
Mapping[str, IrConfigValue]
```

## clarification_log.md (2건)

### clarification_log.md #1
- 이전:
```
삼각형 10⁵개, 분광 200점.
```
- 새:
```
삼각형 10⁵개, 분광 201점.
```

### clarification_log.md #2
- 이전:
```
48 h 예열 + 1 h 간격 프레임 24장,
```
- 새:
```
48 h 예열 + 1 h 간격 프레임 24장(geometry = fixed),
```

## if_list.md 후속 치환 (3건, 열 메모리 검사 위치를 IF-01 → IF-05로 옮김)

- 이전: "메모리 사전 검사: 초표본 격자 Hs·Ws ≤ 6×10⁷, (P1) 열 상태 추정 ≤ 4 GB, 프레임 온도 K·N_f·4 B ≤ 1 GB(N_f는 객체 면 + 지면 셀 + 원거리 면의 사전 추정)."
- 새: "메모리 사전 검사: 초표본 격자 Hs·Ws ≤ 6×10⁷입니다. (P1) 열 상태 메모리는 메시를 읽어야 면 수를 알 수 있어 IF-05가 열 면을 만든 직후 검사합니다."
- 이전: "- 메모리 추정 초과 → ConfigError(\"sample_grid_too_large\" / \"thermal_memory_too_large\")"
- 새: "- 초표본 격자 메모리 추정 초과 → ConfigError(\"sample_grid_too_large\")"
- 이전: "열 상태·프레임 온도 메모리 추정 초과 → ConfigError(thermal_memory_too_large)(IF-01 사전 검사와 같은 식, 세분 뒤 실제 N_f로 다시 확인)"
- 새: "열 상태(N_f·J_max·8 B × 8) > 4 GB 또는 프레임 온도(K·N_f·4 B) > 1 GB → ConfigError(thermal_memory_too_large)(열 면 구성 직후, 시간 적분 전)"

## uf_if_coverage_review.md (5건)

- 머리말 '대조 스크립트 통과' 문장을 '일회성 셸 명령으로 확인, 스크립트는 저장하지 않음'으로 바꾸고, 개정 2026-12-09 문단을 더함
- IF-07 플랑크·대역 적분 행 판정에 Simpson L = 201 근거와 사다리꼴 미달 기록을 더함
- §3에 CB-4(UF-09-03 → UF-10-05, metadata R_cam2enu) 행과 IF 사이 사슬 설명을 더함
- §5 원문 대조 목록에 Michalsky 남반구 방위 확인 항목을 더함
- 감사 리포트 파일 이름 참조를 `review_docs/261209_1700_ir_fresh_eyes_audit.md`로 고침
