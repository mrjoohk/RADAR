# 식 출처 대조: 태양 위치, 굴절, 적위 기준, 대류 계수, 하늘 장파

Date: 2026-12-19 (2026-12-20 NREL 원문, Swinbank 초록, Idso 식의 천정 해석, Passman–Larmore 표의 Beer 꼴, Kimball 반구 환산, 밤낮 유효 방사율 추가; 2026-12-21 맑은 하늘 광대역 식)
관련: A10, A14, REQ-004, REQ-043, UF-03-01 solar_position, UF-10-06 evaluate_solar, UF-05-02 열 강제력
자료: `evidence_pack/ir/source_check/` (`check_solar.py`, `solar_check.json`)

## 목적

`rd/ir/uf_if_coverage_review.md`의 "원문 대조 대기 출처" 목록을 처리합니다. 식의 상수와 꼴을 읽을 수 있는 출처와 맞춰 보았고, 읽은 것과 읽지 못한 것을 나눠 적습니다.

출판사 원문(Elsevier, Wiley)과 NREL 서버는 이 환경에서 열리지 않았습니다(403, 이름 풀이 실패). 그래서 대부분은 원문을 옮긴 2차 자료와 대조했습니다. 2차 자료와 맞았다고 해서 원문 대조가 끝난 것은 아닙니다. 그래서 가정의 상태는 그대로 Unvalidated입니다.

## 요약

| 항목 | 대조한 자료 | 결과 | 상태 |
|---|---|---|---|
| Michalsky(1988) 상수 | sunae.f(Michalsky·Wiscombe 수정판 Fortran) | 모든 상수 일치. 방위각 꼴이 달라 수치로 비교 → 차 1e-10° | 2차 확인 |
| 남반구 방위 문제 | sunae.f, solposx 문서 | atan2 꼴이라 해당 없음. 수치 비교로 확인 | 확인 |
| Sæmundsson 굴절 | Wikipedia "Atmospheric refraction"(Meeus 1991 인용) | 상수 1.02, 10.3, 5.11과 보정 인자 일치 | 2차 확인 |
| NREL SPA 예제 | NREL/TP-560-34302(2008 개정) A.5절·표 A5.1, pvlib `tests/test_spa.py` | 입력과 천정각 50.11162°, 방위각 194.34024°(pvlib 194.340241°) 일치. 기준 상태를 validated로 바꿈(2026-12-20) | 원문 확인 |
| Spencer(1971) 적위 | 논문 재수록(Sundial 메일링 리스트, 1998) | 계수 일치. **하루 기준(d = 0의 시각)이 달랐음 → 고침** | 재수록 확인 |
| McAdams h = 5.7 + 3.8·V | 검색 요약(건물 에너지 검토 논문, Palyvos 2008 표) | 꼴과 계수 일치. 같은 표가 2.8 + 3.0·V를 "복사를 뺀 개정값"으로 적음 → 복사 포함 합계 계수. **기본값을 2.8 + 3.0·V로 바꿈**(2026-12-19) | 2차 확인 |
| Swinbank(1963) | 초록(OpenAlex에 실린 출판사 초록, 2026-12-20) | R = 5.31×10⁻¹⁴·T⁶ mW·cm⁻²(= 5.31×10⁻¹³·T⁶ W/m²), 확률 오차 0.5 mW·cm⁻² 미만 | 초록 확인 |
| Idso 8–14 µm 식의 뜻 | Buckley 외 1999(arXiv astro-ph/9810496, 4.2절 식 3), Flerchinger 외 2009 표 2(Kimball 1982 꼴), Idso 1981 초록 | 천정 방사율(반구 아님), e는 mb. kPa 꼴은 계수 2.98×10⁻⁶(Flerchinger 표에서 확인). Kimball 꼴은 이 값을 ε8z로 적고 반구 창 투과율을 1 − ε8z·(1.4 − 0.4·ε8z)로 바꿔 씀 → 천정 값으로 쓰는 것과 맞음. 초록은 천정·반구를 밝히지 않음. 같은 논문의 영국 수정식(식 4)은 글("약 10 % 낮춤")과 계산 결과가 맞지 않아 쓰지 않음(2026-12-20) | 2차 확인 |
| 수증기 연속 흡수(8–14 µm) | NASA TP 1357(1979) 18쪽 식 10–11(McClatchey & D'Agati 인용) | C_s = (4.18 + 5578·e^{−7.87×10⁻³ν})·e^{1800(1/T − 1/296)}, C_N = 0.002·C_s, (pr-cm)⁻¹·atm⁻¹. 그날 습도에서 Passman–Larmore 표의 10–10.5 µm 흡수와 같은 크기 → 표에 이미 들어 있다고 보고 **더하지 않음**(2026-12-19) | 2차 확인 |
| Passman–Larmore 표의 흡수량 의존 | Minkina & Klecha 2016 표 1·2(재수록, CC BY) | 수증기 0.2–20 mm, CO₂ 0.2–20 km에서 단위 양당 −ln t가 일정 → Beer 꼴. 습도 비례(REQ-042)와 경사 경로 1/cos θ가 표와 맞음. 선 포화는 표로 알 수 없음(2026-12-20) | 재수록 확인 |
| 밤낮 유효 방사율 차 | Alados-Arboledas & Jiménez 1988 초록(Springer) | 맑은 하늘 유효 방사율이 밤낮으로 다르게 움직이고 상공 조건과 관련됨. 지면 값만 쓰는 식은 시간 단위로 정확하지 않아 시각 보정항을 제안. 광대역 자료. Idso 일교차의 남는 몫을 읽는 데 씀(2026-12-20, `sky_sensitivity.md` "밤에 남는 차") | 초록 확인 |
| 맑은 하늘 광대역 하향 장파 식 | Flerchinger 외 2009 표 1(사본, 화면으로 읽음)과 초록 | Dilley & O'Brien, Prata, Brutsaert, Idso-2, Swinbank, Ångström의 계수를 표대로 씀. 각주의 w = 4650·e/T는 kg/m²(mm)라 Prata(cm)에는 1/10로 씀. Ångström은 각주대로 e를 kPa로 넣으면 다른 식보다 40–55 W/m² 낮아 단위를 확인하지 못함. 초록: Dilley·Prata·Ångström이 맑은 하늘에서 가장 잘 맞고 시간 RMSD 약 23 W/m²(2026-12-21, `thermal_sky_lw.md`) | 2차 확인 |
| Kimball 1982 구름 항 | Flerchinger 외 2009 표 2와 2.4절(사본, 화면으로 읽음) | L_d = L_clr + τ8·c·f8·σT_c⁴, f8 = −0.6732 + 0.6240×10⁻²·T_c − 0.9140×10⁻⁵·T_c². Flerchinger는 이를 한 층, 방사율 1.0, T_c = 기온 − 11 K(여름 높고 겨울 낮게 ±2 K)로 줄였고, 권운 같은 얇은 구름은 방사율이 평균 0.5라고 적음(2026-12-21, `sky_uncertainty.md` "구름") | 2차 확인 |

## 1. Michalsky(1988) 태양 위치 (A10, UF-03-01)

**대조 자료**
- `https://kcg.chpc.utah.edu/radiant/sunae.f`: Michalsky 알고리즘의 수정판 Fortran입니다(Wiscombe, RCS 1996-05-30).
- 머리말에 따르면 논문 부록의 프로그램에는 오류가 있어 쓰면 안 됩니다. 이 수정판이 그 대안입니다.
- 정확도는 0.01° 이내, 유효 기간은 1950–2050년입니다.

**상수**

| 양 | sunae.f | irsim |
|---|---|---|
| 기준 시각 | JD − 2451545.0(J2000.0) | 같음 |
| 평균 경도 | 280.460 + 0.9856474·n | 같음 |
| 평균 근점이각 | 357.528 + 0.9856003·n | 같음 |
| 황경 | + 1.915·sin g + 0.020·sin 2g | 같음 |
| 황도 경사 | 23.439 − 0.0000004·n | 같음 |
| GMST | 6.697375 + 0.0657098242·n + hour | 같음 |
| 지구–태양 거리 | 1.00014 − 0.01671·cos g − 0.00014·cos 2g | 같음 |

sunae.f의 주석도 GMST에서 hour를 항성시로 바꾸지 않는다고 적습니다. n에 하루의 소수 부분이 이미 들어 있기 때문입니다. irsim의 주석과 같은 설명입니다.

**식의 꼴이 다른 곳**
- 적경
  - sunae.f: atan에 사분면 보정을 따로 합니다.
  - irsim: atan2를 씁니다.
- 방위각
  - sunae.f: asin을 쓰고, sin δ − sin(el)·sin φ의 부호로 가지를 나눕니다.
  - irsim: atan2(−sin H, tan δ·cos φ − sin φ·cos H)를 씁니다.
- 수치 비교
  - 1950–2050년과 위도 −89…89°에서 무작위로 20,000개를 뽑아 비교했습니다. 굴절은 껐습니다.
  - 고도각 차는 최대 1.4e-13°, 방위각 차는 최대 1.0e-10°입니다. 두 식은 같은 값을 냅니다.
  - 비교 표본에는 남반구가 절반 들어 있습니다. Spencer(1989)가 지적한 원 논문의 남반구 방위 문제는 irsim에 해당하지 않습니다.

**굴절**
- sunae.f는 Almanac B62의 식을 씁니다. 표준대기 고정값이고, 기압·기온 입력이 없습니다.
- irsim은 기압과 기온을 받는 Sæmundsson 식을 씁니다(2절). A10의 "Michalsky + 대기 굴절 보정"은 이 조합을 뜻합니다.

**읽지 못한 것**
- 논문 본문과 정오표(Solar Energy 41:113, 43:323)
- Spencer(1989) 논평 본문

## 2. Sæmundsson 굴절 (UF-03-01)

**대조 자료:** `https://en.wikipedia.org/wiki/Atmospheric_refraction`의 "Calculating refraction" 절입니다. 이 절은 Meeus(1991)를 인용합니다.

**식**
- R[′] = 1.02·cot(h + 10.3/(h + 5.11))
- h는 참 고도[°]입니다(Bennett 식은 겉보기 고도를 씁니다).
- 식은 기압 101.0 kPa, 기온 10 °C를 가정합니다. 다른 조건에서는 (P/101 kPa)·(283/(273 + T))를 곱합니다.

**irsim**
- `refraction_deg`는 1.02 / tan(h + 10.3/(h + 5.11))에 (P/1010 hPa)·(283/(273 + T))를 곱합니다. 출처와 같은 식입니다.
- h ≤ −1°이면 0을 냅니다.

**읽지 못한 것:** Meeus 책 본문과 Sæmundsson(1986) 원문

## 3. NREL SPA 예제 (REQ-004)

**대조 자료**
- 2026-12-19에는 NREL 보고서(NREL/TP-560-34302)를 받으려 했지만, `midcdmz.nrel.gov`와 `www.nrel.gov` 모두 이름 풀이가 되지 않았습니다. 그래서 pvlib의 `tests/test_spa.py`를 읽었습니다. 그 파일은 출처를 따로 적지 않지만, 보고서 예제와 같은 입력을 씁니다.
- 2026-12-20 보고서를 `docs.nlr.gov`에서 열어 A.5절과 표 A5.1을 PDF 글자층으로 읽었습니다(2008년 1월 개정판, 40쪽).
  - 입력: 2003-10-17 12:30:30 LST, TZ −7 h, 경도 −105.1786°, 위도 39.742476°, 기압 820 mbar, 고도 1830.14 m, 기온 11 °C, ΔT 67 s. pvlib과 같습니다.
  - 표 A5.1: JD 2452930.312847, 지구중심 적위 −9.31434°, 위상 천정각 50.11162°, 위상 방위각 194.34024°, 경사면 입사각 25.18700°.
  - 원문은 방위각을 소수 5자리(194.34024°)로 적습니다. pvlib의 194.340241°는 그 자릿수까지 같습니다. 그리스 문자 기호는 글자층에서 빠져, 값의 뜻은 표 순서와 본문 정의로 맞췄습니다.
- 이로써 `solar_reference.REFERENCE_CASES`의 SPA 예제 상태를 validated로 바꿨습니다. 하지·동지 사례(Spencer 기준)는 unvalidated로 둡니다.

**예제 값(pvlib)**
- 입력
  - 시각: 2003-10-17 12:30:30, UTC−7
  - 위치: 위도 39.742476°, 경도 −105.1786°, 고도 1830.14 m
  - 대기: 기압 820, 기온 11 °C
  - ΔT 67 s, 굴절 0.5667
- 출력
  - 천정각 θ = 50.11162°
  - 방위각 Φ = 194.340241°(북에서 동쪽으로)
  - 지구중심 적위 δ = −9.31434°

**REQ-004 값과의 관계**
- REQ-004의 천정각 50.11162°는 pvlib과 같습니다.
- 방위각은 REQ-004가 194.34024°로 적었습니다. pvlib은 194.340241°입니다. 시험과 평가의 기준값을 더 긴 자릿수로 바꿨습니다.

**irsim 결과**
- 천정각 −0.0008°, 방위각 −0.0033°입니다. 허용치는 0.02°입니다.
- Michalsky의 정확도(0.01°) 안에 듭니다.
- ΔT를 쓰지 않는 차이(UT와 TT)도 이 안에 들어갑니다.

## 4. Spencer(1971) 적위 기준 (UF-10-06)

**대조 자료:** `https://www.mail-archive.com/sundial@uni-koeln.de/msg01050.html`. Search 2(5):172를 그대로 옮긴 재수록입니다(1998).

**계수**
- 0.006918 − 0.399912 cos Γ + 0.070257 sin Γ − 0.006758 cos 2Γ + 0.000907 sin 2Γ − 0.002697 cos 3Γ + 0.001480 sin 3Γ [rad]
- irsim의 계수와 부호가 모두 같습니다.

**하루 기준(고친 것)**
- 원문: Γ = 2π·d/365입니다. d는 1950년 Nautical Almanac의 일련번호로, 1월 1일이 0이고 12월 31일이 364입니다.
- irsim(고치기 전): d를 정오 기준으로 셌습니다. 즉 (doy − 1) + (hour − 12)/24입니다.
- 두 기준을 시간마다 Michalsky 적위와 비교했습니다(`solar_check.json`).

| 해 | d를 0시부터 | d를 12시부터(고치기 전) |
|---|---|---|
| 2024 | 최대 0.044°, 평균 0.023° | 최대 0.238°, 평균 0.149° |
| 2025 | 최대 0.339°, 평균 0.215° | 최대 0.533°, 평균 0.343° |
| 2026 | 최대 0.244°, 평균 0.153° | 최대 0.439°, 평균 0.281° |
| 2027 | 최대 0.150°, 평균 0.091° | 최대 0.345°, 평균 0.219° |

- 모든 해에서 0시 기준이 0.19–0.2° 더 가깝습니다. 그래서 `spencer_declination_rad`를 0시 기준((doy − 1) + hour/24)으로 고쳤습니다.
- 해마다 오차가 달라지는 까닭은 두 가지입니다.
  - 윤년 주기 안에서의 위치. 재수록본은 이 효과를 춘·추분 무렵 ±10′로 적습니다.
  - 1950년 이후 달력과 계절의 어긋남. 4년 평균 365.25일과 회귀년 365.2422일의 차입니다.
- 그래서 원문의 최대 오차 0.0006 rad(0.034°)는 1950년 자료에만 맞습니다. Wikipedia "Position of the Sun"도 이 식의 오차를 최대 0.28°로 적습니다.
- 평가에서의 영향
  - Spencer는 평가의 남중 천정각 기준(허용 0.1°)에만 쓰입니다.
  - 판정은 하지와 동지에서만 합니다. 이때는 적위가 천천히 변하므로 위 오차가 거의 드러나지 않습니다. 고친 뒤에도 기존 시험이 통과합니다.
  - 춘·추분 근처에서 이 기준을 쓰면 0.1° 허용치를 넘을 수 있습니다. 그래서 docstring에 적어 두었습니다.

## 5. McAdams 대류 계수 h = 5.7 + 3.8·V (A14)

**대조 자료**
- 검색 결과 요약 두 개만 확인했습니다.
  - 건물 에너지 모의 검토 논문은 McAdams 꼴을 5.7 + 3.8·V로 적습니다. 같은 표의 Nusselt–Jurges 꼴은 5.8 + 3.94·V입니다.
  - Palyvos(2008)의 표는 이 꼴을 매끈한 판의 평행류 풍동 측정(V < 5 m/s)으로 분류합니다.
- 원문(McAdams 1954)과 Duffie & Beckman 본문은 읽지 못했습니다.

**복사 포함 여부(2026-12-19 추가 확인)**
- Palyvos(2008) 표의 검색 요약은 2.8 + 3.0·V를 같은 풍동 자료를 "복사를 빼도록 고친" 값으로 적습니다. 흔히 Watmuff 외(1977)로 인용되지만, 이 귀속은 확인하지 못했습니다.
- 그러니 5.7 + 3.8·V는 가열 판의 대류 + 복사 합계 계수입니다. 리뷰 본문(Scribd)과 PDF 두 개는 본문을 읽지 못했습니다.
- irsim은 장파 복사를 따로 계산합니다(순장파 항). 합계 계수를 쓰면 그 복사 몫(이 시연의 풍속 0.9–2.9 m/s에서 3.6–5.2 W/(m²·K))을 두 번 셉니다.
- 코드 쪽 중복은 없습니다. 방출 항과 대류 항이 한 번씩만 들어가는지는 `tests/ir/unit/test_surface_energy_balance.py::test_steady_plate_counts_long_wave_and_convection_once`가 확인합니다.
- 사용자 결정(2026-12-19)으로 기본값을 2.8 + 3.0·V로 바꿨습니다(A14, `reports/ir/p1_chain/convection_sensitivity.md`). `thermal.convection.a`·`b`로 장면마다 바꿀 수 있습니다.

## 6. Swinbank(1963) 하늘 장파 (A14)

**대조 자료**
- 출판사(Wiley)는 403을 냈고, 2026-12-20 브라우저로 열었을 때는 봇 확인 화면이 나와 더 진행하지 않았습니다.
- 2026-12-20 OpenAlex(공개 서지 DB)에 실린 출판사 초록을 읽었습니다. 초록은 R = 5.31×10⁻¹⁴·T⁶ mW·cm⁻²(T in K)로 적고, 이는 5.31×10⁻¹³·T⁶ W·m⁻²와 같습니다. 확률 오차는 0.5 mW·cm⁻²(5 W·m⁻²) 미만입니다. 같은 초록은 σT⁴에 대한 선형 회귀식도 적지만, 그 식의 계수는 글자 변환에서 깨져 읽지 못했습니다(irsim은 쓰지 않음).

**irsim:** `SWINBANK = 5.31e-13`이고 T_air⁶에 곱합니다. 요약과 같은 값입니다. 이 식은 기상 자료에 하늘 장파 열이 없을 때만 쓰이고, 그때는 경고 `SKY_LW_ESTIMATED`가 남습니다.

## 7. 수증기 연속 흡수 (REQ-042, `reports/ir/p1_chain/sky_sensitivity.md`)

**대조 자료**
- Roberts, Selby, Biberman(1976, Applied Optics 15, 2085; DTIC ADA025377)은 DTIC가 점검 중이라 열지 못했습니다.
- NASA TP 1357(1979) 18쪽이 McClatchey & D'Agati의 식을 싣고 있습니다. 브라우저에서 PDF 글자층을 뽑아 읽었고, 식 10·11과 단위 문장은 화면으로 직접 확인했습니다.
  - C_s(ν, T) = C_s(ν, 296)·exp[1800·(1/T − 1/296)] (식 10)
  - C_s(ν, 296) = 4.18 + 5578·exp(−7.87×10⁻³·ν) (식 11)
  - C_N(ν, T) = 0.002·C_s(ν, T), 단위 (pr-cm)⁻¹·atm⁻¹. 흡수 계수는 (C_s·p + C_N·P)·w입니다(같은 쪽 앞 문단의 C = C_s·p + C_B·P 꼴).

**irsim:** 식을 코드에 넣지 않았습니다. 대조 스크립트(`evidence_pack/ir/sky_sensitivity/continuum_check.py`)에서만 씁니다. 그날 습도(16.8 hPa)에서 1 pr-cm당 연속 흡수는 10 µm 0.12, 10.5 µm 0.14이고, Passman–Larmore 표는 0.12, 0.12입니다. 표에 이미 들어 있다고 보고 더하지 않았습니다(두 번 세지 않도록). 표가 어떤 측정·계산에서 왔는지는 원문을 읽지 못해 확인하지 않았습니다.

## 8. Idso(1981) 8–14 µm 식 (REQ-043, `reports/ir/p1_chain/sky_sensitivity.md`)

**대조 자료**
- 원 논문(Water Resources Research 17, 295–304)은 열리는 사본을 찾지 못했습니다.
- 초록(OpenAlex): 피닉스에서 전 파장 하늘 열복사와 그중 8–14 µm, 10.5–12.5 µm 몫, 지면 기온과 수증기압을 쟀고, 수증기에 따른 방사율 변화를 물 이량체로 설명해 8–14 µm, 10.5–12.5 µm, 전 파장의 실효 방사율 식(식 15–17)을 냈다고 적습니다. 천정 값인지 반구 값인지는 적지 않습니다.
- Flerchinger 외 2009(Water Resources Research 45, W03423, UTS 저장소 사본) 표 2의 Kimball 외 1982 구름 보정:
  - ε8z = 0.24 + 2.98×10⁻⁶·e_o²·exp(3000/T_o), e_o는 kPa, T_o는 K. irsim 대조식의 mb 꼴(2.98×10⁻⁸)과 같은 식입니다.
  - 창 투과율 τ8 = 1 − ε8z·(1.4 − 0.4·ε8z). 반구로 받는 구름 몫에 쓰는 값이라, ε8z를 천정 값으로 보고 반구로 바꾸는 꼴입니다. 글에는 z의 뜻이 적혀 있지 않아 이것은 해석입니다.
- 결론: Buckley 외 1999의 "천정" 기술과 Kimball 꼴이 서로 맞습니다. 앞의 비교(모델 천정 방사율 대 Idso) 방식은 그대로 둡니다.

**곁에서 본 것(2026-12-20에 재었음):** Kimball의 환산으로 모델 천정 방사율(밤 0.42)을 반구로 바꾸면 0.51입니다. 모델의 반구 값은 파장마다 확산 인자 1.66을 써서 0.58입니다. 이 차를 `sky_sensitivity.md`의 "반구 환산" 절에서 쟀습니다.
- Kimball 외 1982 초록(OpenAlex)은 구름 몫이 "8–14 µm 창"을 지나 내려온다고 보고, 창 투과율을 앞선 맑은 하늘 식에서 가져온다고만 적습니다. 1.4 − 0.4·ε8z 꼴이 어떤 측정에서 나왔는지는 초록에 없습니다.
- Berdahl & Martin 1982(LBL-15367, eScholarship 스캔본)도 읽었습니다. 광대역 맑은 하늘 방사율의 이슬점 식이고(천정각 0–80°의 복사를 가중 합해 반구 값을 만듦), 창 대역의 천정·반구 관계는 싣지 않아 이번 대조에는 쓰지 못했습니다.

## 9. Passman–Larmore 표의 흡수량 의존 (REQ-042, REQ-043)

**원문:** Minkina & Klecha 2016(JSSS 5, 17–23, CC BY 3.0) 표 1·2. Gaussorgues 1994를 거쳐 Passman & Larmore 1956의 표를 옮긴 것입니다. 수증기는 가강수량 0.2–20 mm, CO₂는 거리 0.2–20 km의 투과율이 7.5–13 µm에 있습니다(전문 XML에서 읽음, 2026-12-20).

**확인:** 단위 양당 −ln(투과율)이 양과 무관합니다. 10 µm 수증기 0.0124/mm(1 mm 미만은 반올림 탓으로 0.010–0.012), 7.5 µm 0.27/mm, 12.5 µm CO₂ 0.066/km입니다(`evidence_pack/ir/sky_sensitivity/hemispheric_conversion.json`의 beer_check). 표가 Beer 법칙 꼴로 만들어졌다는 뜻입니다.

**irsim:** 시연은 표의 10 mm 열과 1 km 열만 씁니다. 표가 Beer 꼴이므로 다른 양·경사 경로로 늘리는 방식(REQ-042의 습도 비례, 하늘의 1/cos θ)은 표와 어긋나지 않습니다. 반대로 실제 대기에서 강한 선이 포화해 경사 경로의 흡수가 덜 느는지는 이 표로는 알 수 없습니다.

## 바꾼 것

**코드**
- `irsim.evaluation.solar_reference.spencer_declination_rad`
  - 하루 기준을 원문대로 1월 1일 0시 = 0으로 고쳤습니다.
  - 계수를 `SPENCER_DEC`로 모았습니다.
  - docstring에 오차 범위를 적었습니다.
- SPA 예제 기준 방위각을 194.340241°로 바꿨습니다.
  - `solar_reference.REFERENCE_CASES`의 출처 문구도 고쳤고, 상태는 unvalidated로 두었습니다.
- `solar_position` 모듈 docstring에 대조 결과를 적었습니다.

**시험**
- `tests/ir/unit/test_solar_position.py::test_spencer_reference_counts_days_from_0h_on_1_january`
  - 2024년 1월 1일 0시에 Γ = 0입니다.
  - 2024년 한 해 동안 Spencer와 체인 적위의 차가 0.05° 이하입니다. 정오 기준이면 0.24°라 실패합니다.

**문서**
- A10, A14, REQ-004의 원문 대조 문구
- `uf_if_coverage_review.md`의 남은 사항

## 남은 것

다음 원문은 열리는 환경에서 읽어야 합니다.
- Michalsky(1988) 본문과 정오표(OpenAlex에도 초록 없음)
- Meeus(1991) 16장(책)
- McAdams(1954), Watmuff 외(1977), 또는 Duffie & Beckman 3.15절. 복사를 뺀 개정값과 그 귀속을 원문으로 확인해야 합니다. Watmuff 외는 학술 DB에서 찾지 못했습니다.
- Roberts, Selby, Biberman(1976): DTIC가 2026-12-20에도 점검 중이었습니다(HTML판 ADA025377이 있음).
- Passman & Larmore(1956): RAND 저자 목록에 없고 사본을 찾지 못했습니다. 연속 흡수가 표에 들어 있는지, 들어 있다면 어느 습도의 자료인지는 여전히 원문으로 확인해야 합니다. 그 습도에 따라 모델 하늘의 밤 천정 방사율이 0.37–0.53으로 갈립니다(`sky_sensitivity.md` "밤에 남는 차").
- Idso(1981) 본문: 초록만 읽었습니다.
- Kimball 외(1982) 본문: 1.4 − 0.4·ε8z 환산의 근거. 초록만 읽었습니다.
- Ångström(1918) 식의 수증기압 단위(Flerchinger 표 각주는 kPa).
- 2026-12-20 확인을 마친 것: NREL 표 A5.1(원문), Swinbank 초록, Idso 식의 천정 해석(2차 출처 둘), Passman–Larmore 표의 Beer 꼴(Minkina & Klecha 표 1·2)

## 출처

- sunae.f: https://kcg.chpc.utah.edu/radiant/sunae.f
- solposx Michalsky 문서: https://solposx.readthedocs.io/en/stable/generated/solposx.solarposition.michalsky.html
- Wikipedia, Atmospheric refraction: https://en.wikipedia.org/wiki/Atmospheric_refraction
- Wikipedia, Position of the Sun: https://en.wikipedia.org/wiki/Position_of_the_Sun
- pvlib SPA 시험: https://raw.githubusercontent.com/pvlib/pvlib-python/main/tests/test_spa.py
- Spencer(1971) 재수록: https://www.mail-archive.com/sundial@uni-koeln.de/msg01050.html
- pvlib declination_spencer71 문서: https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.solarposition.declination_spencer71.html
- Swinbank(1963) DOI(봇 확인으로 열리지 않음): https://doi.org/10.1002/qj.49708938105 , 초록: https://api.openalex.org/works/doi:10.1002/qj.49708938105
- NREL/TP-560-34302(2008 개정): https://docs.nlr.gov/docs/fy08osti/34302.pdf
- Idso(1981) 초록: https://api.openalex.org/works/doi:10.1029/WR017i002p00295
- Flerchinger 외(2009) 사본: https://opus.lib.uts.edu.au/bitstream/10453/12351/1/2008006445OK.pdf
- Kimball 외(1982) 초록: https://api.openalex.org/works/doi:10.1029/WR018i004p00931
- Berdahl & Martin(1982), LBL-15367: https://escholarship.org/uc/item/3d17x714
- Minkina & Klecha(2016) 전문 XML: https://jsss.copernicus.org/articles/5/17/2016/jsss-5-17-2016.xml
- Palyvos(2008) 리뷰 사본(본문 열리지 않음, 표 내용은 검색 요약): https://www.scribd.com/document/367609908/palyvos2008-pdf
- NASA TP 1357(1979), 18쪽: https://ntrs.nasa.gov/citations/19790005436
- Roberts, Selby, Biberman(1976) 초록: https://opg.optica.org/abstract.cfm?URI=ao-15-9-2085
- Alados-Arboledas & Jiménez(1988), Boundary-Layer Meteorology 45, 93–101, 초록: https://link.springer.com/article/10.1007/BF00120817
