# irsim 시연의 날씨와 대기 값

Date: 2026-12-14
자료와 스크립트: `evidence_pack/ir/atmosphere_sources/`

시연의 합성 날씨(매일 같은 맑은 날)와 임시 대기 감쇠(대역당 상수 하나)를 실제 날씨와 문헌 흡수 자료로 바꿨습니다. 영상의 하늘·경로 복사도 이제 열 모델과 같은 기온을 씁니다.

## 날씨

NASA POWER 시간 자료(MERRA-2 기상, CERES 복사), 36°N 127°E, 2026-06-04 ~ 06-14 UTC.

| 항목 | 2026-06-12 (KST) 범위 | 평균 |
|---|---|---|
| 기온 | 288.0 ~ 299.6 K | 293.6 K |
| 풍속(2 m) | 0.9 ~ 2.9 m/s | 1.6 m/s |
| 직달 일사 | 0 ~ 752 W/m² | |
| 하늘 장파 | 308 ~ 379 W/m² | 338 W/m² |
| 구름양 | 4 ~ 38 % | 17 % |

- 6월 중 맑은 날을 골랐습니다(일사 비 0.96, 강수 0). 앞의 일주일(예열 기간)은 6월 8일에 0.1 mm 비가 왔을 뿐 대체로 말랐습니다. 마른 토양 값(`material_sources.md`)과 맞습니다.
- POWER 시간 값은 그 시각에서 시작하는 한 시간의 평균입니다. 맑은 하늘 일사를 태양 고도에 맞춰 보면 30분 뒤로 옮길 때 가장 잘 맞아(잔차 25 W/m², 옮기지 않으면 58 W/m²) 각 행을 HH:30에 둡니다.
- 위성·재분석 값이라 한 지점의 실측과는 다릅니다. 구름이 조금 있는 시각(13 ~ 17시)은 직달 일사가 들쭉날쭉합니다.

## 대기 감쇠

homogeneous 모델의 지면 소광계수 β(λ)를 대역마다 파장 표로 줬습니다. 그날 평균 절대습도 12.4 g/m³(가강수량 2.5 cm)를 썼습니다.

| 대역 | 파장 범위 | 근거 | 등급 |
|---|---|---|---|
| LWIR | 7.5 ~ 13 µm | Passman–Larmore 수증기·CO₂ 표(Minkina & Klecha 2016 재수록, CC BY) | A |
| MWIR | 3.6 ~ 4.0 µm | Bird & Riordan 1984(SERI/TR-215-2436) 표 2-1의 Leckner 계수, 1 km 경로 | A |
| MWIR | 4.0 ~ 4.85 µm | 표를 찾지 못함. 4.2 ~ 4.4 µm CO₂ 흡수로 불투명하다는 점만 확실 | C |
| SWIR | 0.88 ~ 1.74 µm | Bird & Riordan 표 2-1, 연직 기주 | A |
| 에어로졸 | SWIR | Kruse식 3.91/V·(λ/0.55)^−1.3, 시정 V = 23 km 가정 | B, V는 C |
| 에어로졸 | MWIR·LWIR | 0.02 /km(연직 광학 두께 약 0.04, NASA TM-75852) | A |

1 km 수평 경로의 대역 평균 투과율은 SWIR 0.76, MWIR 0.51, LWIR 0.79입니다(이전 임시 값 0.92, 0.86, 0.86). MWIR이 가장 많이 줄었고, 대부분 4.2 ~ 4.4 µm 흡수대 때문입니다.

### 하늘 복사 대조

같은 β로 만든 LWIR 하늘의 천정 방사율은 0.37입니다. Idso(1981)의 8 ~ 14 µm 경험식은 그날 0.39 ~ 0.58입니다. 이 모델의 하늘이 조금 차게 나옵니다. 이유는 두 가지로 봅니다. Passman–Larmore 표에는 수증기 연속 흡수가 약하게 들어 있고, Idso 식은 먼지 많은 애리조나 자료에서 나왔습니다(영국 자료로는 약 10 % 낮게 고친 예가 있음). 차이가 영상에 주는 영향은 확인하지 않았습니다.

## 기온의 연결

이전에는 열 모델이 기상 자료의 기온(낮밤 변화)을 쓰고, 영상의 경로·하늘 복사는 config의 고정값 293 K를 썼습니다. `atmosphere.homogeneous.t_air_source: weather`를 더해 프레임 시각의 기상 기온을 쓰게 했습니다.

- 설정: `t_air_k` 대신 `t_air_source: weather`. 둘 다 주면 conflicting_fields, thermal 절이 없으면 missing_required입니다. 주지 않으면 이전과 같고 config 해시도 바뀌지 않습니다.
- metadata `atmosphere_source.t_air_k`에 프레임별 기온 목록이 남습니다.
- 시험: 설정 규칙, 프레임별 상태(단위), 날씨를 따른 프레임이 그 시각 기온으로 고정한 실행과 비트 동일함(통합).
- 설계 문서: REQ-007, UF-06-05, IF-06 계약, config 키 표를 고쳤습니다.

## 남은 한계

- 하늘 장파는 아직 두 곳에서 따로 옵니다. 열 모델은 POWER의 광대역 하늘 장파를, 영상은 위 β로 만든 대역 하늘을 씁니다. 기온은 같아졌지만 두 하늘이 같은 대기에서 나왔다는 보장은 없습니다.
- homogeneous 모델은 산란이 없습니다. SWIR 그늘에는 하늘 확산광이 들어오지 않아 실제보다 어둡습니다.
- 대기 RT 도구(Q-05, libRadtran·MODTRAN)는 아직 정하지 않았습니다. 도구를 쓰면 table 모델로 바꿀 수 있습니다.

## 출처

- NASA POWER Hourly API v2.10, https://power.larc.nasa.gov
- Minkina, Klecha (2016), J. Sens. Sens. Syst. 5, 17–23, https://doi.org/10.5194/jsss-5-17-2016 (Passman & Larmore 1956, Gaussorgues 1994의 표 재수록)
- Bird, Riordan (1984), SERI/TR-215-2436, 식 2-8, 2-11, 표 2-1. https://docs.nlr.gov/docs/legosti/old/2436.pdf
- Paramonova 외 (1979), NASA TM-75852, https://ntrs.nasa.gov/citations/19790023919
- Kruse식: URSI GA 2005 논문 F01P.7(검색 발췌만 봄)
- Idso (1981), Water Resources Research 17, 295–304. 8 ~ 14 µm 식은 Buckley 외(arXiv astro-ph/9810496)에 인용된 것을 씀
