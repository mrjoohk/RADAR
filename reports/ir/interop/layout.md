# 인계 자산으로 장면 배치 (REQ-028, UF-12-19, 2026-12-16)

## 무엇을 하나

Blender 인계 키트로 만든 자산(`assets/<id>/export/<id>.glb`와 `asset.json`)을 배치 파일대로 놓고, irsim 실행 config를 만듭니다.

- 고정 배치: 위치 `at_m: [x, y]`와 회전 `yaw_deg`
- 흩뿌리기: 다각형 안에 `count`개를 `seed`로 정해지는 무작위 위치·회전으로 놓습니다. 같은 seed면 결과가 같습니다.
- 겹침 검사
  - 발자국은 `asset.json`의 `dimensions_m` x·y 직사각형을 회전한 것입니다(원점 = 바닥 가운데, 인계 규칙).
  - 고정 배치끼리 겹치면 오류입니다. 흩뿌린 자산은 고정 배치와 서로를 `min_gap_m`만큼 피합니다.
  - 다각형이 오목해도 발자국 전체가 그 안에 있어야 합니다.
- 땅 범위: 발자국이 기본 config의 `thermal.ground_extent_m` 밖으로 나가면 경고 `LAYOUT_OUTSIDE_GROUND`를 냅니다. `--fit-ground`를 주면 모든 발자국 + 5 m를 덮도록 넓힙니다.

## 쓰는 법

```yaml
# village.layout.yaml
assets_root: ../models          # 인계 프로젝트 폴더(배치 파일 기준 상대 경로 가능)
place:
  - {asset: house_concrete_a, id: house_1, at_m: [-14, 6], yaw_deg: 0}
  - asset: conifer_a
    id: grove                   # grove_1, grove_2, ...
    scatter: {polygon_m: [[-22, -22], [8, -22], [8, -4], [-22, -4]], count: 14, seed: 3,
              min_gap_m: 0.5, yaw_deg: random}
```

```powershell
python -m irsim.interop.cli layout village.layout.yaml --base base_config.yaml --fit-ground -o run_config.yaml
```

- 출력: 자산별 id·위치·회전 표를 찍고, 기본 config의 `scene.objects` 뒤에 자산을 붙인 config를 씁니다.

**실내 공기(REQ-037)**: 배치 항목에 `enclosure`를 주면, 놓인 물체(흩뿌리기는 사본마다)의 `thermal.enclosures` 항목이 붙습니다.
```yaml
  - asset: house_concrete_a
    id: house_1
    at_m: [-14, 6]
    enclosure: {air_changes_per_hour: 0.5, parts: [M_Walls, M_Roof, M_Window, M_Door]}
```
- `parts`는 공간을 감싸는 부품(재질 슬롯 이름)입니다. 현관 차양처럼 밖으로 나온 판은 빼야 부피와 실내 판정이 맞습니다. 빼면 그 부품은 평소처럼 바깥 공기와 대류합니다.
- `parts`를 적지 않으면 자산 `asset.json`의 `enclosure_parts`를 씁니다(인계 키트의 본보기 주택은 M_Walls, M_Roof, M_Window, M_Door). 둘 다 없으면 물체 전체가 공간입니다.
- 기본 config에 thermal 절이 없으면(P0) enclosure는 빠지고 경고 `LAYOUT_ENCLOSURE_WITHOUT_THERMAL`이 납니다.
- 쓰는 값의 뜻은 `reports/ir/p1_chain/glass_transmission.md`의 REQ-031 절에 있습니다.
- 기본 config에는 장면 원점, 날씨, 센서 같은 나머지 설정을 둡니다.
- 만든 config는 그대로 `run_ir_scenario`에 넣으면 됩니다.

## 시연: 본보기 자산 마을

`evidence_pack/ir/layout/village.py`, `village.layout.yaml`
- 자산: 인계 키트의 본보기 주택 4채(그중 한 채 15°, 한 채 90° 회전)와 침엽수 20그루(숲 14, 생울타리 6)
- 주택마다 실내 공기(환기 시간당 0.5회)를 둡니다(REQ-037). `parts`는 적지 않아 자산의 `enclosure_parts`(차양 뺌)를 씁니다.
- 땅: 아스팔트 길과 맨땅
- 날씨·시각: 주기 시연과 같은 날(2026-06-12)의 00시·12시, LW0, 예열 168 h

![마을 LWIR](../../../evidence_pack/ir/layout/village_lwir.png)

| 소재 | 00시 | 12시 | 실내 공기 없을 때 00시 | 12시 |
|---|---:|---:|---:|---:|
| 기온 | 288.7 K | 298.7 K | | |
| 실내 공기(네 채) | 293.5 ~ 293.6 K | 305.4 ~ 305.5 K | | |
| 맨땅 | 287.0 K | 323.0 K | 286.7 K | 318.1 K |
| 아스팔트 | 291.4 K | 317.7 K | 289.6 K | 314.5 K |
| 콘크리트 벽 | 291.0 K | 301.2 K | 289.3 K | 300.0 K |
| 점토 기와 지붕 | 286.1 K | 321.3 K | 285.5 K | 313.4 K |
| 침엽수 잎(`air`) | 288.6 K | 298.9 K | 288.5 K | 298.8 K |

- 영상 화소 평균 밝기온도입니다. 왼쪽 두 열은 2026-12-19 대류 계수 기본값을 복사를 뺀 2.8 + 3.0·V로 바꾼 뒤(A14)의 값입니다. "실내 공기 없을 때"는 REQ-037·039와 대류 계수 변경 전의 같은 시연 값이라, 두 열의 차에는 실내 공기와 대류 계수의 영향이 섞여 있습니다. 대류 계수 변경 전(REQ-039 뒤) 값은 실내 공기 292.6 ~ 292.7 / 303.2 ~ 303.4 K, 맨땅 286.9 / 318.3 K, 기와 지붕 286.1 / 317.1 K였습니다.
- 공간 부피는 네 채 모두 182.4 m³입니다(차양 뺌).
- 실내 공기는 바깥보다 밤에 약 5 K, 낮에 약 6.7 K 높습니다(대류 계수 변경 전 4 K, 4.5 K). 대류 계수 변경 전에 잰 값으로, 기와 지붕은 뒷면이 바깥 공기 대신 더운 실내 공기와 맞닿아 낮에 3.7 K 더 뜨거웠습니다. 실측과 대조하지 않았습니다.
- 흩뿌리기 시도 수: 숲 38번, 생울타리 53번
- 열 계산 수렴 경고가 없습니다(탐침 차 0.001 K). 리셋 전에는 맨땅 지면 셀 10300개와 먼 지면 2개에서 경고(최대 0.278 K)가 났고, 경고는 예열을 약 1606 h로 늘려야 한다고 어림했습니다(REQ-038·039, `reports/ir/p1_chain/spinup_convergence.md`).
- 실행 시간(GPU 64 s)은 GPU를 다른 세션과 같이 썼는지 확인하지 않았으므로 성능 수치로 쓰지 않습니다.
- 처음 배치 파일에는 생울타리를 폭 5 m 띠에 8그루로 두었는데, "8그루 중 7그루만 놓음" 오류가 났습니다. 무작위로 돌린 3 m 나무는 대각선이 4.2 m라 그 띠에 다 들어가지 않습니다. 겹침 검사가 의도대로 막은 것이라, 띠를 7 m로 넓히고 6그루로 줄였습니다.

## 한계

- 땅은 평평하다고 봅니다(z = 0). 지형 높이는 다루지 않습니다.
- 발자국은 직사각형이라 원뿔 나무처럼 바닥이 둥근 자산은 실제보다 넓게 잡힙니다. 그래서 나무끼리 실제 간격은 더 넓습니다.
- 흩뿌리기는 차례로 놓는 무작위 방식이라, 빽빽하게 채우기는 이론상 최대의 약 75%에서 막힙니다. 막히면 오류가 납니다(놓은 수 / 요청 수).
- `min_gap_m`는 두 직사각형을 각각 절반씩 넓혀 겹침을 보는 방식입니다. 모서리끼리 가까운 곳은 실제 간격의 최대 √2배까지 보수적으로 막습니다.

## 시험

- `tests/ir/unit/test_layout.py` 5개
  - 결정성과 다각형·간격 지키기, 발자국 기하
  - 오류 10가지(겹침, 흩뿌리기 실패, 자산 없음, 치수 없음, id 겹침, 모르는 키 등)
  - 땅 범위 경고와 넓히기
  - 명령줄(`--fit-ground` 포함 YAML 출력)
- `tests/ir/integration/test_layout_integration.py`: 배치한 config로 P1을 돌려 네 물체가 모두 영상 진실에 나오는지 봅니다.
- 시연을 돌리다가 `--fit-ground`가 NumPy 실수를 config에 넣어 YAML로 쓰지 못하는 버그를 찾았습니다. 고쳤고, 고치기 전 코드에서 실패하는 시험으로 남겼습니다.
