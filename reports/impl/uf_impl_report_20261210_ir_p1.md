# UF Implementation Report — irsim P1 (열 시그니처: IF-05, P1 UF 12개)

Date: 2026-12-10
Design: `rd/ir/uf.md` IF-05, UF-02-07/10, UF-04-10/11, UF-07-05, Gate G2 PASS
Code: `src/irsim/thermal/{facets,model}.py`, `src/irsim/scene/thermal_scene.py`, `src/irsim/render/thermal_geometry.py`, `src/irsim/radiometry/radiance.py`(UF-07-05), `src/irsim/runner/run.py`(P1 실행 경로), `src/irsim/types.py`(열 자료형)
Test run: `python -m pytest tests/ir -q --cov=irsim` → 164 passed(GPU 시험 실제 장치 실행, 217 s), irsim 라인 커버리지 97 %

시험은 구현과 같은 차례에 썼습니다. 먼저 실행해 실패를 확인하는 RED 단계는 거치지 않았습니다.

## Implementation Status

| UF-ID | Function | Status | Tests |
|---|---|:---:|---|
| UF-02-07 | `irsim.scene.thermal_scene.build_thermal_material` | IMPLEMENTED | 정상 3 + 오류 11 |
| UF-02-10 | `subdivide_mesh` | IMPLEMENTED | 변 길이·면적·법선·속성 보존, 오류 2 |
| UF-04-10 | `irsim.render.thermal_geometry.sky_view_factors` | IMPLEMENTED | 열린 면·벽·협곡 해석값, 방향 수 검사 |
| UF-04-11 | `lit_fraction` | IMPLEMENTED | 기둥 그림자 셀, 야간 |
| UF-05-01 | `irsim.thermal.facets.build_thermal_facets` | IMPLEMENTED | 면 수·매핑·층화 표본, 오류 3 |
| UF-05-02 | `irsim.thermal.model.load_weather` | IMPLEMENTED | 보간·피복·범위·열 누락 |
| UF-05-03 | `build_layer_grid` | IMPLEMENTED | 열용량·저항 합, 얇은·깊은 층, 메모리 상한, 얕은 깊이 경고 |
| UF-05-04 | `surface_forcing` | IMPLEMENTED | 단파·장파·대류 항, Swinbank 경고 |
| UF-05-05 | `thermal_step`(`ThermalStepper`) | IMPLEMENTED | 정상 판·주기 강제·복사 평형 해석해 |
| UF-05-06 | `env_temperature` | IMPLEMENTED | 세 모드·오류 |
| UF-05-07 | `run_thermal` | IMPLEMENTED | 고정 온도만·air 모드·잔차, 통합 2 |
| UF-07-05 | `p1_sample_radiance` | IMPLEMENTED | P0 환원 ≤ 1e-12, 주변 복사 항, 글린트, GPU ≤ 1e-12 |

## 수락 기준 결과

| 기준 | 결과 |
|---|---|
| REQ-014 V_sky(1024 방향) | 열린 면 1, 벽 0.5, 협곡 바닥 0.447 대비 ±0.01·±0.01·±0.02 안 |
| REQ-014 기둥 그림자 셀 일사 비율 | 완전 그늘 0, 완전 밖 1, 경계 셀 ±0.1 |
| REQ-015 정상 판 | 해석해 대비 최대 1.7e-13 K(허용 1e-6) |
| REQ-015 주기 강제(10일, 토양 69절점) | 진폭 최대 0.9 %(허용 1 %), 지연 최대 0.16 % 주기(허용 2 %) |
| REQ-015 얇은 판 복사 평형 | ≤ 0.01 K |
| REQ-015 에너지 잔차 | 실행 예에서 7e-11(허용 1e-6) |
| REQ-016 P0 비트 동일(회색·Lambert, thermal 없음) | 비트 동일 |
| REQ-016 열 온도를 온도 지도로 넘긴 P0와 판 화소 비교 | 상대 ≤ 1e-9, 온도 비트 동일 |
| REQ-016 정오·자정 영상열 | 진실 온도가 열 모델 출력과 비트 동일, 정오 판 밝기온도가 10 K 이상 높음 |

## 설계와 다르게 정한 점

- **열 질의용 그림자 판정(UF-04-10·11):** 열린 평판의 V_sky가 1이 아니라 0.9999로 나왔습니다. 지평선 가까운 방향에서 텍셀 편향이 상한(tan 10)에 걸려 자기 면·같은 평면의 이웃 삼각형을 가림으로 판정했기 때문입니다. 그림자 지도가 고른 최근접 삼각형의 평면까지 방향 w로 잰 거리가 0보다 클 때만 가림으로 판정하도록 바꿨습니다. 렌더링 그림자(UF-04-08)는 설계대로 두었습니다.
- **그림자 지도 범위:** 열 질의에서는 지도를 표본점 범위로만 잡습니다(조회가 그 안에서만 일어나므로 결과 동일).
- **절점 배치:** 층마다 n개 절점(표면·뒷면 포함, 구간 n − 1개), 층 경계 절점 공유입니다. 구간이 층을 걸치지 않아 직렬 합성은 필요 없습니다. 2 m 토양이 69절점이 되는 수락 기준과 일치합니다.
- **시간 단계 풀이:** 소재가 같은 면은 행렬이 같아 소재별로 한 번 소거해 두고 단계마다 표면 식과 대입만 합니다. 일괄 Thomas 풀이와 최대 1.8e-11 K 차이입니다.
- **UF-07-05 GPU 경로:** 설계는 P1 복사의 GPU 경로를 따로 정하지 않았습니다. 회색·Lambert 소재는 장치에서, 나머지 소재는 방사율·BRDF만 호스트에서 구해 장치로 보냅니다.
- **수락 시험 조건:** 온도 지도 등가 시험은 판을 삼각형 두 개로 적어 면마다 다른 온도를 넘깁니다(두 삼각형 온도가 6e-5 K 다름).

## 성능

LW0 640 × 512, 3프레임(정오·오후·자정), 열 면 17,081개, 예열 48 h, dt 60 s(3600 단계), GPU: 전체 약 116 s(열 모델 108 s, 복사 3.4 s, 렌더 2.9 s). 열 모델 준비는 첫 구현의 387 s에서 줄었습니다. CPU 전체 실행은 시간이 길어 재지 않았습니다.

1 m 토양층은 48 h 예열로 0.68 K까지만 수렴해 경고 THERMAL_NOT_CONVERGED가 남습니다. 설계가 의도한 경고입니다.

## Action Items

- [ ] 글린트 통합 시험(`test_brdf_radiometry_integration.py`): 단위 시험으로만 확인했습니다.
- [ ] 시험용 열 물성(`data/materials/irsim_reference.yaml`)의 출처 확보(임시 값)
- [ ] 열 모델 시간 적분 가속(일사 질의가 단계의 절반에서 새로 계산됨)
