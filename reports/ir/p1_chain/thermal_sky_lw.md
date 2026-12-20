# 열 모델의 하늘 장파: 날씨 값과 맑은 하늘 값

Date: 2026-12-21
관련: A14, UF-05-04 surface_forcing, `atmosphere_sources.md`, `sky_uncertainty.md`(영상 쪽 하늘)
자료:
- `evidence_pack/ir/atmosphere_sources/fetch_power_lw.py` → `power_lw_20260604_20260614.csv`
- `evidence_pack/ir/sky_sensitivity/thermal_sky.py` → `thermal_sky.json`
- `evidence_pack/ir/sky_sensitivity/run_thermal_sky.py` → `thermal_sky_run.json`

## 문제

열 모델은 하늘 장파를 날씨 CSV의 `dlw_wm2`에서 받습니다. 이 값은 NASA POWER의 ALLSKY_SFC_LW_DWN(CERES SYN1deg, 구름 포함)이고, 모든 면의 진실 온도에 들어갑니다. 지금까지는 영상 쪽 하늘(LWIR 창 대역)만 따졌고, 이 값은 같은 날씨의 맑은 하늘 값과 견주지 않았습니다.

## 한 일

1. 같은 지점(36°N 127°E)과 기간의 POWER 맑은 하늘 값(CLRSKY_SFC_LW_DWN)을 받았습니다. 받은 all-sky 값은 날씨 CSV의 `dlw_wm2`와 모든 시각에서 같습니다(차 0.00 W/m²).
2. 같은 기온·수증기압으로 맑은 하늘 광대역 식 여섯 개를 계산했습니다. 식과 계수는 Flerchinger 외 2009 표 1에서 화면으로 직접 읽었습니다.
   - 그 논문(초록)은 맑은 하늘에서 Dilley & O'Brien, Prata, Ångström 식이 가장 잘 맞았다고 적습니다. 시간 값의 RMSD는 약 23 W/m²입니다.
   - 표 각주는 Prata와 Dilley의 w를 모두 4650·e/T로 적습니다. 이는 kg/m²(mm) 값이고, Prata 식의 w(cm)는 그 1/10로 썼습니다. 그대로 넣으면 Prata 방사율이 거의 1이 됩니다.
   - Ångström 식은 각주대로 e를 kPa로 넣으면 다른 식보다 40–55 W/m² 낮습니다. hPa로 읽은 값을 나란히 두었고, 원래 단위는 확인하지 못해 결론에서 뺐습니다.
3. 일주기 시연을 하늘 장파만 바꿔 다시 돌렸습니다. 예열 168 h와 그날 전체에서 `dlw_wm2` 열만 바꿨고, 영상 하늘과 나머지는 그대로입니다.

## 날씨 값과 맑은 하늘 값 (W/m²)

| 구간 | 구름 % | POWER all-sky(모델) | POWER 맑은 하늘 | Dilley | Prata | Brutsaert | Swinbank | Idso-2 | Ångström(hPa) |
|---|---|---|---|---|---|---|---|---|---|
| 시연일 밤 00–05시 KST | 4–6 | 308–311 | 304–309 | 321–323 | 326–328 | 327–329 | 303–307 | 351–353 | 320–322 |
| 시연일 오후 13–17시 KST | 17–38 | 369–379 | 350–357 | 344–353 | 361–372 | 361–372 | 371–384 | 373–384 | 362–372 |
| 시연일 24 h 평균 | 17 | 337.5 | 329.3 | 335.1 | 346.9 | 347.2 | 341.2 | 365.0 | 344.3 |
| 예열 창 192 h 평균 | 53 | 351.4 | 332.0 | 332.8 | 344.1 | 344.4 | 337.3 | 362.4 | 341.5 |

- **구름 몫:** 시연일의 구름 장파는 평균 8 W/m²(0.4–24 W/m²)이고, 오후에 큽니다. 예열 창은 구름이 평균 53 %(0.5–100 %)여서 평균 19 W/m²(최대 64 W/m²)입니다. 모델은 이것을 날씨 그대로 받으므로 맞게 들어갑니다. 다만 "맑은 날" 시연은 아닙니다.
- **밤:** 구름이 거의 없는데도 POWER는 Dilley·Prata·Brutsaert보다 11–20 W/m² 낮습니다. 비슷한 것은 Swinbank뿐입니다. 식들의 시간 RMSD(약 23 W/m²) 안이라 어느 쪽이 틀렸다고 할 수는 없습니다. 밤 역전층이 있으면 실제 하늘은 지면 기온 식보다 따뜻해야 하는데, POWER는 오히려 차갑습니다.
- **오후:** POWER all-sky는 구름 몫만큼 맑은 하늘 식보다 크고, POWER 맑은 하늘 값은 Dilley와 비슷합니다.
- Idso-2는 이 날씨에서 다른 식보다 10–30 W/m² 높습니다.

## 영상과 진실 온도 (차, K)

시각(KST) 00, 03, 06, 09, 12, 15, 18, 21의 프레임입니다. 각 경우에서 모델을 뺀 값입니다.

| 경우 | 토양 진실 온도 | 차량 진실 온도(네 대) | 저방사 도료 대비 | 기준 도장 대비 | 엔진 가동 대비 | 위장 덮개 대비 |
|---|---|---|---|---|---|---|
| POWER 맑은 하늘 | −0.34 ~ −0.99 | −0.15 ~ −0.85 | 0.14 ~ 0.42 | 0.00 ~ 0.20 | 0.05 ~ 0.24 | 0.12 ~ 0.27 |
| Dilley | +0.54 ~ −1.21 | +0.76 ~ −1.06 | −0.19 ~ +0.52 | −0.10 ~ +0.31 | −0.06 ~ +0.27 | −0.03 ~ +0.34 |
| Prata | +1.03 ~ −0.29 | +1.11 ~ −0.29 | −0.39 ~ +0.13 | −0.17 ~ +0.14 | −0.19 ~ +0.07 | −0.13 ~ +0.14 |

- 진실 온도는 1.2 K 안쪽, 대비는 0.5 K 안쪽으로 바뀝니다.
  - Dilley·Prata는 밤에 하늘이 따뜻해져 진실 온도가 0.1–1.1 K 오릅니다.
  - 오후·저녁에는 구름 몫이 빠져 진실 온도가 내려갑니다(Dilley 18시 −1.2 K).
- 모든 소재가 함께 움직여서 대비는 진실 온도보다 덜 바뀝니다. 토양 밝기온도도 진실 온도의 약 0.8배로 따라 움직입니다.
- **방사율 0.95 안팎의 소재에서는 이쪽이 더 큰 하늘 항입니다.** 영상 하늘(`sky_uncertainty.md`)은 기준 도장·엔진 가동 대비를 0.02 K 이하로 바꿨고, 열 모델 하늘은 0.3 K까지 바꿉니다.
  - 기준 도장 대비가 15시에 −0.22 K로 열 교차에 가까워, 0.1–0.2 K 차로 교차 시각이 조금 움직일 수 있습니다.
- **저방사 도료에서는 영상 하늘이 더 큽니다.** 영상 하늘 쪽은 2.5 K 폭이고, 열 모델 하늘은 0.5 K 이하입니다.

## 해석

- 열 모델의 하늘 장파는 날씨(CERES)의 구름 포함 값이 맞게 들어가 있습니다. 맑은 하늘 식과의 차는 오후에는 구름 몫, 밤에는 POWER가 식보다 11–20 W/m² 차가운 것이 대부분입니다.
- 그 차가 진실 온도를 1.2 K 안쪽으로 바꿉니다. 모델 기본값(날씨 값)은 바꾸지 않았습니다. 같은 날 실측(Q-09)이 없으면 POWER와 식 가운데 어느 쪽이 맞는지 정하지 못합니다.
- 두 하늘(열 모델의 광대역, 영상의 창 대역)은 대역이 달라 직접 견줄 수 없습니다. 둘이 같은 대기에서 나왔다는 보장은 여전히 없습니다. 열 모델 쪽은 구름을 담고 영상 쪽(homogeneous)은 맑은 하늘입니다. 그래서 구름 낀 시각에는 영상의 하늘 반사가 열 모델이 받은 하늘보다 차가운 쪽으로 어긋납니다.

## 남은 것

- 밤에 POWER가 맑은 하늘 식보다 차가운 이유(CERES의 연직 분포, 격자 평균, 지형)는 따지지 않았습니다.
- Ångström 식의 e 단위는 원문으로 확인해야 합니다.
- 영상 쪽 하늘(homogeneous)은 맑은 하늘만 다룹니다. 날씨의 구름을 창 대역에 넣으면 저방사 도료의 18시 대비가 1.4–2.1 K 바뀝니다(`sky_uncertainty.md` "구름"). 2026-12-21부터 `atmosphere.homogeneous.clouds: weather`로 넣을 수 있습니다(REQ-044, 기본은 꺼짐).

## 다시 재는 법

```
python evidence_pack/ir/atmosphere_sources/fetch_power_lw.py 20260604 20260614 > evidence_pack/ir/atmosphere_sources/power_lw_20260604_20260614.csv
python evidence_pack/ir/sky_sensitivity/thermal_sky.py evidence_pack/ir/sky_sensitivity/thermal_sky.json
PYTHONPATH=src python evidence_pack/ir/sky_sensitivity/run_thermal_sky.py <work_dir> evidence_pack/ir/sky_sensitivity/thermal_sky_run.json
```

첫 줄은 인터넷이 필요합니다(2026-12-21에 받음). `run_thermal_sky.py`는 네 경우를 돌립니다. `<work_dir>`는 비어 있어야 합니다.

## 출처

- NASA POWER Hourly API v2, ALLSKY_SFC_LW_DWN·CLRSKY_SFC_LW_DWN: https://power.larc.nasa.gov
- Flerchinger, Xaio, Marks, Sauer, Yu (2009), Water Resources Research 45, W03423, 표 1과 초록(사본): https://opus.lib.uts.edu.au/bitstream/10453/12351/1/2008006445OK.pdf
