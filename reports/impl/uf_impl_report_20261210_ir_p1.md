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
| REQ-015 주기 강제(10일, 토양 69절점) | 깊이 0.05·0.1·0.2 m에서 진폭 ±1 %, 지연 ±2 % 주기 안(절점 사이는 로그 진폭·위상 보간). 가장 가까운 절점에서 잰 값은 진폭 최대 0.9 %, 지연 최대 0.16 % |
| REQ-015 얇은 판 복사 평형 | ≤ 0.01 K |
| REQ-015 에너지 잔차 | 실행 예에서 7e-11(허용 1e-6) |
| REQ-016 P0 비트 동일(회색·Lambert, thermal 없음) | 비트 동일 |
| REQ-016 열 온도를 온도 지도로 넘긴 P0와 판 화소 비교 | 상대 ≤ 1e-9, 온도 비트 동일 |
| REQ-016 정오·자정 영상열 | 화소마다 거리·광선으로 다시 찾은 열 면의 온도와 진실 온도가 비트 동일(면 경계 2 mm 안은 맞닿은 면 허용), 정오 판 밝기온도가 10 K 이상 높음 |

## 설계와 다르게 정한 점

- **열 질의용 그림자 판정(UF-04-10·11):** 아래 '후속 수정' 1번을 따릅니다. 커밋 4cb4155의 평면 거리 방식은 곡면에서 틀려 교체했습니다. 렌더링 그림자(UF-04-08)는 설계대로입니다.
- **절점 배치:** 층마다 n개 절점(표면·뒷면 포함, 구간 n − 1개), 층 경계 절점 공유입니다. 구간이 층을 걸치지 않아 직렬 합성은 필요 없습니다. 2 m 토양이 69절점이 되는 수락 기준과 일치합니다.
- **시간 단계 풀이:** 소재가 같은 면은 행렬이 같아 소재별로 한 번 소거해 두고 단계마다 표면 식과 대입만 합니다. 일괄 Thomas 풀이와 최대 1.8e-11 K 차이입니다.
- **UF-07-05 GPU 경로:** 설계는 P1 복사의 GPU 경로를 따로 정하지 않았습니다. 회색·Lambert 소재는 장치에서, 나머지 소재는 방사율·BRDF만 호스트에서 구해 장치로 보냅니다.
- **수락 시험 조건:** 온도 지도 등가 시험은 판을 삼각형 두 개로 적어 면마다 다른 온도를 넘깁니다(두 삼각형 온도가 6e-5 K 다름).

## 후속 수정 (4cb4155 이후. 1~4번은 fb9e43b)

1. **곡면 가림 판정 오류:** 4cb4155는 최근접 삼각형의 평면을 무한히 연장해 비교해서, 볼록한 돔에서 이웃 면을 가림으로 잘못 봤습니다(V_sky 오차 최대 0.31). 설계의 그림자 지도 방식도 텍셀보다 얇게 투영되는 면을 놓쳐 오목한 그릇에서 0.045까지 어긋났습니다. 이제 열 질의(UF-04-10·11)는 텍셀 격자를 쓰지 않고 **표본점 위치에서 삼각형을 래스터**합니다(`occluded_along`, 불규칙 깊이 버퍼). 렌더링 그림자(UF-04-07·08)는 설계대로입니다.

   전수 광선 추적 대비 V_sky 최대 오차(면 510개, 반지름 3 m, 64방향):

   | 형상 | 텍셀 | 4cb4155 | 설계(키 비교) | 수정 뒤(텍셀 무관) |
   |---|---|---|---|---|
   | 볼록한 돔 | 0.10 m | 0.312 | 0.000 | 0 |
   | 볼록한 돔 | 0.04 m | 0.229 | 0.000 | 0 |
   | 오목한 그릇 | 0.10 m | 0.029 | 0.045 | 0 |
   | 오목한 그릇 | 0.04 m | 0.014 | 0.020 | 0 |

   시험 `test_thermal_occlusion_curved.py`는 돔·그릇·바닥 셀의 일사 비율이 광선 추적과 완전히 같고 V_sky가 1e-12 안임을 봅니다. 설계와 다른 점: UF-04-10·11은 UF-04-07·08을 부르도록 되어 있습니다. `sky_view_factors`·`lit_fraction`은 texel 대신 `FacetVisibility`(점·메시를 한 번 올려 두는 객체, CPU·GPU)를 받습니다.
2. **GPU 실패 시 CPU 재실행(UF-11-05):** BackendError가 재실행되지 않았고, GPU와 무관한 오류는 두 번 실행됐습니다. 장치 오류만 재실행하고, 버린 실행의 경고와 추적 기록을 지웁니다.
3. **시험 보강:** 주기 강제의 측정 깊이, 일주기의 화소별 온도 대응, 글린트 통합 시험. 코드를 일부러 망가뜨린 5가지를 새 시험이 모두 잡는 것을 확인했습니다.

4. **속도 개선:** (a) 가림 질의 GPU 커널(FMA 축약 끔, CPU와 같은 식·순서), (b) CPU 질의에서 어두운 점과 후보 조기 제거, (c) 열전도 상태를 소재 묶음 배열로 유지해 단계별 복사 제거. 면 온도는 개선 전과 비트 동일합니다(면 38,485개 장면, CPU·GPU 모두).
5. **뒤집힌 면 경고:** 시연 영상에서 찾은 문제입니다. 온도를 푸는 면이 뒤에서 보이면 경고 `FACES_SEEN_FROM_BEHIND`를 남깁니다. 자세한 내용은 `reports/ir/p1_chain/diurnal_demo.md`에 있습니다.

6. **소재 값 교체:** `data/materials/irsim_reference.yaml`의 임시 값을 문헌·공개 측정 값으로 바꾸고 차량 소재 5종을 더했습니다. 출처와 범위는 `reports/ir/p1_chain/material_sources.md`에 있습니다. 시험 6개를 더했고, 옛 값을 적어 둔 시험 1개(`test_scene_assembly`)를 새 값에 맞췄습니다. 소스 코드는 바꾸지 않았습니다.

7. **날씨·대기와 기온 연결:** 새 설정 `atmosphere.homogeneous.t_air_source: weather`로 영상의 경로·하늘 복사가 프레임 시각의 기상 기온을 씁니다(UF-06-05, REQ-007 수정). 시연은 NASA POWER 실측 날씨와 문헌 흡수 자료로 만든 대기 감쇠를 씁니다(`reports/ir/p1_chain/atmosphere_sources.md`). 시험 3개를 더했습니다.

시험(7번까지): IR 191개 통과(커버리지 97 %). radarsim 코드는 바꾸지 않아 RADAR 시험은 다시 돌리지 않았습니다.

8. **양면이 드러난 얇은 판(2026-12-14):** 뒷면 조건 `exposed`와 뒷면 열 면(UF-05-08)을 더했습니다. 풀이기가 두 표면의 에너지 수지를 함께 풀고, 뒤에서 본 화소는 뒷면 온도를 씁니다. 자세한 내용은 `reports/ir/p1_chain/thin_shell.md`에 있습니다. IR 218개 통과.
9. **세분 T자 이음매와 공유 변 교차(2026-12-14):** P1 영상에 판 아래 땅이 비치는 틈(밝기온도 최대 0.6 K)이 있었습니다. 세분을 변 중점 공유 방식으로 바꾸고, 공유 변 위 표본의 교차 판정과 래스터 변 함수를 고쳤습니다. `reports/ir/interop/material_map.md`. IR 229개 통과.

시험(4번까지): IR 177개 통과(커버리지 97 %), RADAR 443개 통과(slow 34개 제외, 1번 최종 수정 전에 실행. 1번은 radarsim을 건드리지 않음).

## 성능

LW0 640 × 512, 3프레임(정오·오후·자정), 열 면 17,081개, 예열 48 h, dt 60 s(3600 단계):

| 백엔드 | 전체 | 열 모델 준비 | 복사 | 렌더 |
|---|---|---|---|---|
| GPU | 75 s(개선 전 116 s) | 65 s | 4.7 s | 3.9 s |
| CPU | 201 s(개선 전 286 s) | 69 s | 117 s | 3.2 s |

면이 많은 장면(돔 메시 21,060면, 열 면 38,485개)의 열 모델 준비 시간:

| 예열 | 개선 전(CPU) | CPU | GPU |
|---|---|---|---|
| 24 h | 285 s | 157 s | 38 s |
| 48 h(기본) | 재지 않음 | 269 s | 71 s |

1 m 토양층은 48 h 예열로 0.68 K까지만 수렴해 경고 THERMAL_NOT_CONVERGED가 남습니다. 설계가 의도한 경고입니다.

## Action Items

- [x] 시험용 열 물성(`data/materials/irsim_reference.yaml`)의 출처 확보. 직접 잰 값은 아니고 기상도 합성 자료라 절대 온도는 검증되지 않음
- [ ] 남은 병목: GPU는 열전도 풀이(CPU에서 돎), CPU는 복사 계산과 가림 질의
