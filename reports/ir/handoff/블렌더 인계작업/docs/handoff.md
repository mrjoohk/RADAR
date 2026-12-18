# 인계 자료: irsim용 3D 모델 제작 (Blender)

Date: 2026-12-15
받는 쪽: 새 프로젝트 폴더에서 일하는 Antigravity 에이전트
보내는 쪽: RADAR 저장소의 irsim(적외선 영상 시뮬레이터) 작업
이 문서의 원본: `K:\01.workspace\AI_workspace\RADAR\reports\ir\handoff\블렌더 인계작업\docs\handoff.md`

`블렌더 인계작업` 폴더의 내용 전체(AGENTS.md, README.md, docs, scripts, templates, reports)를 새 프로젝트 폴더에 그대로 복사해서 씁니다. 이 문서는 그 안의 `docs/handoff.md`입니다.

---

## 1. 무엇을 하는가

irsim은 3D 모델의 소재·온도·시각에 따라 LWIR·MWIR·SWIR 영상을 만듭니다. 이 프로젝트는 irsim에 넣을 **3D 모델을 Blender로 만드는 일**입니다.

모델은 세 곳에서 씁니다.
1. irsim: GLB로 읽어 열 계산과 적외선 영상을 만듭니다.
2. Unity·Unreal: 같은 모델을 FBX로 엔진 장면에 넣습니다.
3. 검토: .blend 원본을 사람이 Blender에서 엽니다.

그래서 모델마다 **모양**뿐 아니라 **부품별 IR 소재 태그**가 필요합니다. 태그가 열·방사 계산의 입력이 됩니다.

## 2. 경계 (반드시 지킬 것)

- 작업은 **새 프로젝트 폴더 안에서만** 합니다. 폴더 이름과 위치는 사용자가 정합니다(예: `K:\01.workspace\AI_workspace\IR_ASSETS`).
- RADAR 저장소(`K:\01.workspace\AI_workspace\RADAR`)는 **읽기 전용**입니다. 그 안의 irsim 도구는 실행해도 됩니다. 파일을 고치거나 더하거나 커밋하면 안 됩니다.
- 소재 DB(`RADAR\data\materials\*.yaml`)는 고치지 않습니다. 필요한 소재가 없으면 9장의 "요청 목록"에 적어 넘깁니다.
- Blender 설정·확장(`tools\blender-5.3.1-windows-x64\portable\`)을 바꾸지 않습니다.
- 다음 셋은 사용자의 허락 없이 하지 않습니다:
  - 패키지 설치
  - 인터넷에서 모델·텍스처 내려받기
  - git push
- 실제 상용 게임·영화 자산이나 특정 실존 장비를 그대로 베끼지 않습니다. 모양은 일반형으로 새로 만듭니다. 외부 자산을 쓸 때는 사용자 허락을 받고, CC0 같은 사용 가능 라이선스만 쓰며, 출처를 남깁니다(6장 asset.json).

## 3. 작업 환경

| 항목 | 위치·값 |
|---|---|
| Blender | 5.3.1 휴대판 `K:\01.workspace\AI_workspace\tools\blender-5.3.1-windows-x64\blender.exe` |
| Blender 설정 | 같은 폴더의 `portable\` (Windows 사용자 폴더가 아님) |
| irsim 태그 확장 | `irsim_tags` 0.1.1, 설치·활성화되어 있음 |
| 소재 목록 | `K:\01.workspace\AI_workspace\tools\irsim_materials.json` (확장이 읽음. 29종, 이름 힌트 42개) |
| irsim 명령줄 | `python -m irsim.interop.cli …` (RADAR의 `src`를 PYTHONPATH에 둠) |
| 시연 파일 | `K:\01.workspace\AI_workspace\tools\irsim_ui_demo.blend` (태그 붙은 전차 예) |

새 PowerShell 창마다 프로젝트 폴더에서 한 번 실행합니다. `IRSIM_BLENDER`, `PYTHONPATH`, `$IRDB`(소재 DB), `$IRCAT`(소재 목록)을 설정합니다.

```powershell
. .\scripts\env.ps1
```

처음에는 본보기 자산으로 환경을 확인합니다. 두 자산 모두 1·2·4·5·6이 PASS여야 합니다(3은 MANUAL).

```powershell
& $env:IRSIM_BLENDER -b --python-exit-code 3 -P scripts\build_example.py -- assets
```
```powershell
python scripts\check_asset.py example_house_a
```

화면 없이 Blender 스크립트를 돌리는 방법입니다(모델 생성 스크립트 권장, 5장).

```powershell
& $env:IRSIM_BLENDER -b --python-exit-code 3 -P scripts\build_house_concrete_a.py -- assets
```

`--factory-startup`을 붙이면 확장이 꺼집니다. 확장 연산자(`bpy.ops.irsim.*`)를 쓰는 스크립트에서는 붙이지 마세요.

## 4. 폴더 구조와 산출물

```
<새 프로젝트>/
  AGENTS.md                      ← 에이전트 규칙(10장)
  README.md                      ← 자산 목록과 상태
  docs/handoff.md                ← 이 문서
  scripts/env.ps1                ← 경로 설정
  scripts/build_example.py       ← 본보기 모델 생성 스크립트
  scripts/build_<asset_id>.py    ← 모델을 처음부터 만드는 bpy 스크립트(권장)
  scripts/check_asset.py         ← 완료 기준 검사(8장)
  scripts/check_mesh.py          ← 태그·치수·면 검사(check_asset이 Blender에서 부름)
  scripts/render_ir.py           ← 자산을 맨땅에 놓고 irsim 열 계산으로 LWIR 영상 만들기(기준 3)
  templates/asset.json           ← 메타데이터 양식
  assets/<asset_id>/
    source/<asset_id>.blend      ← 원본(태그 포함)
    export/<asset_id>.glb        ← irsim용 (확장의 Export GLB for irsim)
    export/<asset_id>_unity.fbx  ← 엔진용(선택, 7장 설정)
    export/<asset_id>_unreal.fbx
    check/<asset_id>.summary.json ← check_asset 결과 요약(기준별 PASS·FAIL)
    check/<asset_id>.check.txt   ← irsim-map check 출력
    check/<asset_id>.mesh.json   ← check_mesh 결과(치수, 삼각형 수, 면 문제)
    check/<asset_id>_lw.glb      ← irsim-map preview 결과(LWIR ε 색)
    check/<asset_id>.png         ← 확인용 렌더 한 장(선택)
    asset.json                   ← 6장 메타데이터
  check/ir_<asset_id…>_LW0.png    ← render_ir 영상(00시·12시)과 같은 이름의 .json(부품별 밝기온도)
  reports/handoff_<날짜>.md      ← 작업 보고(11장)
  reports/material_requests.md   ← 소재 요청 목록(9장)
```

`<asset_id>`는 소문자와 밑줄만 씁니다(예: `tracked_vehicle_a`, `house_concrete_a`).

## 5. 모델링 규칙

### 좌표·크기
- Blender 기본 단위(미터, Z 위)를 씁니다. 장면 단위 배율은 1.0을 유지합니다.
- 원점은 바닥 가운데(지면 z = 0)에 둡니다. 차량은 앞이 +X입니다.
- 내보내기 전에 모든 객체의 변환을 적용합니다(Ctrl+A ▸ All Transforms). 음수 배율이 없어야 합니다.
- 실제 크기로 만듭니다. 사양 치수와 1 % 안이어야 합니다(asset.json에 적음).

### 면
- 법선은 바깥을 향합니다. 닫힌 부피는 가능하면 manifold로 만듭니다.
- **반대 방향 면이 겹치지 않게 합니다.** 예: 엔진 덮개 바닥이 차체 윗면에 딱 붙는 경우. 이런 면은 영상에서 깜빡이고 열 계산도 흐려집니다. 서로 붙는 부품은 덮히는 면을 지우거나 5 mm 이상 띄웁니다.
- **모든 소재에 Backface Culling을 켭니다**(소재 속성 ▸ Settings). glTF는 이 설정을 `doubleSided`로 옮기는데, 꺼 두면 irsim은 그 면을 양면으로 보고도 한쪽만 열 계산을 해서 `DOUBLE_SIDED_SOLVED` 경고를 냅니다. 아래 얇은 판만 예외입니다. 사이드바 ▸ Check tags도 이런 부품을 "two-sided"로 표시합니다.
- 아주 가늘고 긴 삼각형은 피합니다. irsim이 열 계산 때 면을 0.3 ~ 1 m 단위로 다시 나누기 때문입니다.
- 삼각형 예산(LOD0)은 차량 2만, 건물 1만, 나무 5천 이하가 기준입니다. 넘으면 보고서에 이유를 적습니다. irsim 열 계산은 건물 한 채가 1만 삼각형까지는 시간 차이가 작고(34개 27초, 8천 개 33초), 3만을 넘으면 세 배 넘게 늘어납니다.

### 두께와 판
- 장갑판·벽처럼 두꺼운 것은 닫힌 부피로 만듭니다. 두께는 소재 값을 쓰고, 다르면 태그로 덮어씁니다(`irsim_thickness_m`).
- 덮개·측면 스커트·지붕 기와처럼 **양쪽이 다 바깥에 드러난 얇은 판**은 한 겹 면으로 만들고 `irsim_back = exposed`를 붙입니다. 두께는 `irsim_thickness_m`으로 줍니다. 이 판의 소재는 Backface Culling을 꺼 둡니다(양쪽에서 보이고, irsim이 양쪽을 다 풉니다).

### 부품과 소재 이름
- **열적으로 다른 부분마다 소재(material) 슬롯을 따로 둡니다.** 소재 슬롯 이름이 irsim의 부품 이름이 됩니다.
  - 차량: 차체, 포탑, 궤도·바퀴, 엔진 덮개, 배기구, 창, 덮개
  - 건물: 벽, 지붕, 창, 문
- 이름은 `M_<부품>`으로 짓습니다(예: `M_Hull`, `M_EngineDeck`, `M_Exhaust`, `M_Window`). 한 모델 안에서 겹치지 않아야 합니다.
- 엔진·배기구처럼 **시나리오마다 온도가 바뀌는 부품은 따로 떼고, 온도는 붙이지 않습니다.** 온도는 irsim 실행 설정에서 줍니다.
- 엔진용 메시 이름: 본체는 `SM_<Asset>_LOD0`입니다. 충돌 메시는 `UCX_<…>`입니다(irsim은 무시). 낮은 LOD(`_LOD1` …)는 선택입니다.

### UV
- irsim은 텍스처 색을 쓰지 않습니다. 위장 무늬처럼 한 면 안에서 소재가 바뀌는 경우만 UV가 필요합니다(소재 맵). 그때는 0 ~ 1 안에 겹치지 않게 폅니다.
- 엔진용 보기 텍스처는 선택입니다. 텍스처 파일은 `export/` 옆에 두고 라이선스를 적습니다.

### 재현성
- 가능하면 모델을 bpy 스크립트(`scripts/build_<asset_id>.py`)로 만듭니다. 그 스크립트가 .blend 저장, GLB 내보내기, asset.json 쓰기까지 하게 하면 검토와 수정이 쉽습니다. `scripts/build_example.py`가 그 본보기입니다(벽 안의 창·문, 얇은 판, `air` 잎).
- 손으로 만든 경우에는 그 사실과 Blender 버전을 asset.json에 적습니다.

## 6. IR 태그 규칙

태그는 Blender 사용자 속성이고, `irsim_tags` 확장으로 붙입니다.

| 위치 | 기능 |
|---|---|
| 속성 ▸ 소재 ▸ irsim IR | 소재 슬롯에 태그 |
| 속성 ▸ 객체 ▸ irsim IR | 객체에 태그(객체 태그가 그 객체 소재들의 태그보다 우선) |
| 3D 뷰 ▸ 사이드바(N) ▸ irsim | 미리 보기, 점검, 이름으로 태그, 내보내기 |

| 속성 | 값 | 언제 |
|---|---|---|
| `irsim_material` | 아래 소재 id | **모든 부품에 필수** |
| `irsim_temperature_k` | 켈빈 숫자, 또는 `air`, `air+2`, `air-1`(그 시각 기온 + 차이) | 열 자료가 없는 소재(물·눈·풀·잎)에 필수. 그 밖에는 붙이지 않음 |
| `irsim_thickness_m` | 첫 층 두께 m | 실제 두께가 소재 기본값과 다를 때 |
| `irsim_back` | `exposed`, `adiabatic`, 또는 JSON | 얇은 판은 `exposed` |

스크립트로 붙일 때는 같은 이름의 사용자 속성을 직접 넣어도 됩니다.

```python
mat["irsim_material"] = "concrete_wall"
leaf_mat["irsim_material"] = "foliage_deciduous"; leaf_mat["irsim_temperature_k"] = "air"
skirt_mat["irsim_material"] = "armor_cover"; skirt_mat["irsim_back"] = "exposed"; skirt_mat["irsim_thickness_m"] = 0.01
```

사용할 수 있는 소재는 다음과 같습니다. 값은 대역 평균 방사율과 태양 흡수율 α이고, 출처는 RADAR `reports/ir/p1_chain/material_sources*.md`에 있습니다. `blackbody`와 `gray_0p7`은 시험용이므로 쓰지 않습니다.

| id | LW ε | MW ε | SW ε | α | 열 계산 |
|---|---|---|---|---|---|
| `aluminum_bare` | 0.05 | 0.07 | 0.27 | - | 아니오 → `temperature_k` 필요 |
| `armor_carc383` | 0.95 | 0.86 | 0.61 | 0.75 | 예 |
| `armor_cover` | 0.80 | 0.80 | 0.89 | 0.89 | 예 |
| `armor_lowe` | 0.50 | 0.50 | 0.50 | 0.71 | 예 |
| `armor_olive` | 0.95 | 0.86 | 0.89 | 0.89 | 예 |
| `asphalt` | 0.95 | 0.93 | 0.89 | 0.91 | 예 |
| `asphalt_shingle` | 0.95 | 0.92 | 0.81 | 0.83 | 예 |
| `brick_wall` | 0.94 | 0.72 | 0.60 | 0.76 | 예 |
| `concrete_pavement` | 0.93 | 0.92 | 0.64 | 0.69 | 예 |
| `concrete_wall` | 0.93 | 0.92 | 0.64 | 0.69 | 예 |
| `copper_bare` | 0.02 | 0.06 | 0.33 | 0.60 | 예 |
| `copper_oxidized` | 0.97 | 0.88 | 0.78 | 0.79 | 예 |
| `foliage_conifer` | 0.99 | 0.99 | 0.60 | - | 아니오 → `temperature_k` 필요 |
| `foliage_deciduous` | 0.98 | 0.98 | 0.54 | - | 아니오 → `temperature_k` 필요 |
| `glass_window` | 0.83 | 0.906 (투과 0.06) | 0.239 (투과 0.698) | 0.15 | 예 |
| `grass_dry` | 0.94 | 0.77 | 0.37 | - | 아니오 → `temperature_k` 필요 |
| `grass_green` | 0.98 | 0.99 | 0.56 | - | 아니오 → `temperature_k` 필요 |
| `marble` | 0.93 | 0.96 | 0.15 | 0.25 | 예 |
| `paint_black_metal` | 0.93 | 0.93 | 0.96 | 0.96 | 예 |
| `roof_tile_clay` | 0.94 | 0.91 | 0.83 | 0.86 | 예 |
| `rubber_black` | 0.91 | 0.94 | 0.94 | 0.94 | 예 |
| `snow` | 0.99 | 0.99 | 0.45 | - | 아니오 → `temperature_k` 필요 |
| `soil_dry` | 0.96 | 0.84 | 0.66 | 0.80 | 예 |
| `steel_galvanized` | 0.79 | 0.68 | 0.79 | 0.80 | 예 |
| `track` | 0.91 | 0.94 | 0.94 | 0.94 | 예 |
| `water` | 0.99 | 0.98 | 0.98 | - | 아니오 → `temperature_k` 필요 |
| `wood_pine` | 0.94 | 0.82 | 0.21 | 0.41 | 예 |

- `aluminum_bare`는 열 자료가 없습니다. 맨 알루미늄 부품에는 `temperature_k`를 주거나, 9장 요청 목록에 열 자료를 요청합니다.
- 소재가 확실하지 않으면 가장 가까운 것을 고르고, asset.json의 `assumptions`에 이유를 적습니다.
- 사이드바의 **Tag from names**는 이름으로 소재를 추측합니다. 결과를 반드시 하나씩 확인합니다.
- 지면(땅, 도로, 잔디밭)은 모델로 만들지 않습니다. irsim 실행 설정의 지면 구역으로 줍니다. 단 엔진 장면용 바닥 타일이 따로 필요하면 그 자산을 만듭니다.

### asset.json

양식은 `templates/asset.json`입니다. `dimensions_m`은 사양 치수(모델에서 잰 값이 아님)이고, `category`는 `vehicle`, `building`, `tree`, `prop` 중 하나입니다. 검사는 이 둘로 치수(1 %)와 삼각형 예산을 봅니다.

```json
{
  "id": "house_concrete_a",
  "title": "콘크리트 단층 주택",
  "category": "building",
  "dimensions_m": {"x": 8.0, "y": 6.0, "z": 4.6},
  "triangles_lod0": 412,
  "parts": [{"material_slot": "M_Walls", "irsim_material": "concrete_wall", "note": ""},
            {"material_slot": "M_Window", "irsim_material": "glass_window", "note": "SWIR 투과 0.70: 창 안쪽이 보이므로 실내 면을 모델링"}],
  "hot_parts": [],
  "assumptions": ["지붕 기와 아래는 통풍된다고 보고 exposed"],
  "made_by": "scripts/build_house_concrete_a.py",
  "blender": "5.3.1",
  "provenance": "original",
  "license": "project internal"
}
```

## 7. 내보내기

- **irsim용 GLB:** 사이드바 ▸ Export GLB for irsim을 씁니다. 스크립트에서는 `bpy.ops.irsim.export_glb(filepath=…)`입니다. 미터 단위, +Y 위, 사용자 속성이 extras로 나갑니다.
- **엔진용 FBX(선택):** Blender FBX 내보내기에 아래 값을 쓰고, 사용자 속성(Custom Properties)을 켭니다. Unity·Unreal 안에서 실제로 확인된 값은 아닙니다(엔진이 설치되어 있지 않음).
  - Unity: Forward −Z, Up Y, Apply Scalings = FBX Units Scale, Apply Transform 켬
  - Unreal: Forward −Y, Up Z, Apply Scalings = FBX Units Scale
- **엔진 쪽에서 FBX를 다시 irsim으로:** RADAR의 `irsim-map convert`가 처리합니다. 받는 쪽에서 할 일은 없습니다.

## 8. 완료 기준 (자산마다)

한 번에 검사합니다. 결과는 `assets/<asset_id>/check/`에 남고, 하나라도 FAIL이면 종료 코드가 1입니다.

```powershell
python scripts\check_asset.py house_concrete_a
```

| # | 확인 | 방법 | 기준 |
|---|---|---|---|
| 1 | 태그 누락 없음 | check_mesh(.blend). Blender 안에서는 사이드바 ▸ Check tags | 모든 부품에 `irsim_material` |
| 2 | irsim이 읽음·소재 해석 | `irsim-map check` | 끝에 `OK`, 종료 코드 0, `no_thermal` 부품 없음 |
| 3 | 소재·열 영상 눈 확인 | ① `irsim-map preview --quantity lw` 결과(`check/<id>_lw.glb`)를 Blender에서 열기 ② `render_ir.py`로 만든 LWIR 영상 보기(아래) | ① 자홍(값 없음) 면이 없고, 금속·유리처럼 ε가 낮은 부품만 어두움 ② 모든 부품이 보이고 온도가 그럴듯함. **사람이 봄(MANUAL)** |
| 4 | 크기 | check_mesh: 경계 상자와 asset.json `dimensions_m` 비교 | 축마다 1 % 안 |
| 5 | 면 품질 | check_mesh | 음수 배율(거울) 없음, 1 mm² 미만 면 없음, 닫힌 메시의 법선이 바깥, 5 mm 안에 마주 보는 반대 방향 면 없음, Backface Culling이 꺼진 부품은 `irsim_back = exposed`이거나 고정 온도가 있음 |
| 6 | 엔진용(만든 경우) | `export/<id>_unity.fbx`, `_unreal.fbx`를 `irsim-map convert`로 다시 GLB로 만들어 2·4 검사 | 2·4와 같은 결과. FBX가 없으면 N/A |

경고(WARN)는 실패가 아니지만 보고서에 이유를 적습니다: 배율 미적용, 원점이 바닥 가운데가 아님, 삼각형 수가 asset.json과 다름 또는 예산 초과.

면 검사의 "마주 보는 면"은 각 면의 중심에서 찾으므로, 면 중심을 덮지 않는 작은 겹침은 놓칠 수 있습니다. 3번 미리 보기를 볼 때 깜빡이는 곳이 없는지도 함께 봅니다.

개별 명령으로 돌릴 때는 다음과 같습니다.

```powershell
python -m irsim.interop.cli check assets\house_concrete_a\export\house_concrete_a.glb --materials-db $IRDB | Tee-Object assets\house_concrete_a\check\house_concrete_a.check.txt
```
```powershell
python -m irsim.interop.cli preview assets\house_concrete_a\export\house_concrete_a.glb --materials-db $IRDB --quantity lw -o assets\house_concrete_a\check\house_concrete_a_lw.glb
```

`irsim-map check`의 상태 `no_thermal`은 열 자료가 없는 소재에 고정 온도가 없다는 뜻입니다. `irsim-map check`는 이것을 통과로 치지만, 그대로 두면 열 계산 실행 때 오류가 나므로 `check_asset.py`는 FAIL로 봅니다. `irsim_temperature_k`(숫자 또는 `air`)를 붙여 `ok`로 만듭니다.

### 실제 IR 영상 확인 (기준 3의 ②)

`render_ir.py`는 자산을 맨땅(`soil_dry`) 위에 x 방향으로 3 m 간격으로 세우고, irsim의 열 계산 전체(P1)를 돌려 현지 00시와 12시의 LWIR 영상을 만듭니다. 날씨는 RADAR에 있는 실측 여름날(NASA POWER, 북위 36° 동경 127°, 2026-06-12)이고, 남쪽 45° 위에서 봅니다. 한 번에 1분쯤 걸립니다.

```powershell
python scripts\render_ir.py house_concrete_a
python scripts\render_ir.py house_concrete_a conifer_a --view-from n
```

- 결과: `check/ir_<asset_id…>_LW0.png`(두 시각 나란히)와 `.json`(자산·소재별 평균 밝기온도와 화소 수, irsim 경고).
- 볼 것: 12시에 지붕·맨 금속판이 기온보다 뜨겁고, 00시에 지붕·얇은 판이 기온보다 차가운지. 잎·풀(`air`)은 기온과 거의 같아야 합니다. 부품 하나만 유난히 튀면 소재나 태그를 다시 봅니다.
- 반대편 면의 부품(예: 북쪽 벽의 창)은 `--view-from n`(또는 `e`, `w`)으로 봅니다.
- 경고 `THERMAL_NOT_CONVERGED`(차이 0.5 K 안팎)는 예열 시간이 짧아서이며 이 확인에는 문제가 없습니다. 더 줄이려면 `--spinup-h 168`.
- 영상에 자산이 아예 없으면 FAIL(종료 코드 1)입니다. 그 밖의 판단은 사람이 합니다.
- 이것은 겉모양 확인이지 예측값이 아닙니다. 정식 시나리오 실행은 RADAR 쪽에서 합니다.

## 9. 처음 만들 자산 (제안, 사용자 확정 필요)

| 순서 | asset_id | 내용 | 부품(소재 슬롯 → 소재) |
|---|---|---|---|
| 1 | `tracked_vehicle_a` | 일반형 궤도 차량(길이 약 7 m, 실존 차량 복제 아님) | M_Hull·M_Turret → armor_olive, M_Track → track, M_EngineDeck → armor_olive(온도는 시나리오), M_Exhaust → track(시나리오), M_SideSkirt → armor_cover + exposed |
| 2 | `wheeled_truck_a` | 일반형 6륜 트럭(길이 약 8 m) | M_Cab·M_Body → armor_olive, M_Tyre → rubber_black, M_Window → glass_window, M_Canvas → armor_cover + exposed, M_Exhaust(시나리오) |
| 3 | `house_concrete_a` | 콘크리트 단층 주택 8 × 6 m | M_Walls → concrete_wall, M_Roof → roof_tile_clay + exposed, M_Window → glass_window, M_Door → wood_pine |
| 4 | `shed_brick_a` | 벽돌 창고 5 × 4 m | M_Walls → brick_wall, M_Roof → steel_galvanized |
| 5 | `tree_conifer_a`, `tree_deciduous_a` | 높이 7 m 안팎 나무 | M_Foliage → foliage_*(temperature_k: air), M_Trunk → wood_pine |
| 6 | `props_road_a` | 가드레일, 표지판, 콘크리트 블록 | steel_galvanized, aluminum_bare(temperature_k 필요), concrete_wall |

차량은 RADAR의 시연 전차(`evidence_pack/ir/p1_chain/diurnal_demo/make_demo.py`의 `tank`) 크기를 참고할 수 있습니다. 다만 모양은 더 자세하게 새로 만듭니다.

**요청 목록:** 소재 DB에 없는 소재가 필요하면 `reports/material_requests.md`에 적습니다. 무엇을, 어느 부품에, 왜 쓰는지와 쓸 만한 자료가 있으면 그 출처를 적습니다. RADAR 쪽이 출처를 찾아 DB에 넣습니다.

## 10. AGENTS.md

복사한 폴더의 `AGENTS.md`가 에이전트 규칙입니다(경계, 작업 방식, 검사, 보고). 이 문서와 어긋나면 이 문서를 따르고, 어긋난 곳을 보고서에 적습니다.

## 11. 보고 형식

작업 단위마다 `reports/handoff_<YYYYMMDD>.md`를 남깁니다.
- 자산별 상태 표: asset_id, 완료 기준 1 ~ 6의 통과 여부, 삼각형 수, 치수
- 소재를 고른 근거와 가정
- 확인하지 못한 것(예: 엔진 안 표시)
- 소재 요청 목록과 사용자에게 물을 것

RADAR 쪽은 이 보고와 `assets/*/export/*.glb`를 받아 irsim P1 실행으로 영상을 확인합니다.

## 부록: 알아 둘 irsim의 한계

- 유리(`glass_window`)는 SWIR에서 70 %, MWIR에서 6 %를 통과시킵니다(LWIR은 불투명). 창 너머가 보이므로, SWIR로 볼 차량·건물은 창 안쪽(좌석, 실내 벽·바닥)을 면으로 만들어야 합니다. 실내가 비어 있으면 바깥 벽의 안쪽 면이 보이고 경고 `BACK_FACES_THROUGH_GLASS`가 납니다.
- 유리를 비스듬히 볼수록, 또 햇빛이 비스듬히 들수록 덜 통과하고 더 반사합니다(SW 60°에서 투과 0.70 → 0.60). 반사는 거울처럼 해 방향으로만 모여(엽 0.5°), 해·카메라 각도가 맞는 유리는 SWIR에서 크게 번쩍입니다. 굽은 앞유리의 반짝임은 면 법선을 따르므로, 곡면을 잘게 나눌수록 반짝임이 매끄럽게 움직입니다(면 사이 각이 크면 반짝임이 면 하나 단위로 켜졌다 꺼집니다).
- 영상에서는 유리를 여러 장(기본 4장)까지 봅니다. 앞유리 너머 뒷유리도 보이고 판마다 빛이 줄어듭니다. 열 계산에서도 유리를 지난 햇빛이 판마다 줄어 실내 면을 데웁니다(수직 77.5 %, 60°에서 68 %).
- 유리는 별도 소재 슬롯(`M_Window` → `glass_window`)으로 주세요. 재질 지도(텍스처) 안에서만 유리로 칠한 부분은 불투명하게 그려지고 경고 `MAPPED_GLASS_OPAQUE`가 납니다. 같은 자리에 앞뒤 두 장으로 만든 유리는 한 장으로 셉니다.
- 실내 공기는 실행 config의 `thermal.enclosures`(배치 파일에서는 항목의 `enclosure`)에 적은 물체만 풉니다(공기 온도 하나, 환기 횟수는 사용자가 정함). 그러려면 그 자산의 바깥 껍질(차체·벽·지붕·유리)이 공간을 감싸야 합니다. 면은 바깥을 향하고, 바닥이 없으면 땅(z = 0)에 닿아야 합니다. 틈이 크면 부피와 안·밖 판정이 틀립니다. 현관 차양처럼 껍질 밖으로 나온 판은 따로 재질 슬롯을 두면, 실행할 때 `parts`로 공간에서 뺄 수 있습니다. 실내 공기를 풀 자산은 `asset.json`에 공간을 이루는 슬롯 목록 `enclosure_parts`(예: `["M_Walls", "M_Roof", "M_Window", "M_Door"]`)를 적어 주세요. 배치 도구가 그 목록을 씁니다.
- 물·눈·풀·잎은 열 계산이 없습니다. `air`(기온 따라가기)는 1차 대용입니다. 햇빛 아래 잎은 실제로 기온보다 몇 K 높습니다.
- 한 부품 = 한 소재입니다. 한 면 안의 무늬는 소재 맵(UV + 그림)으로만 됩니다. 소재 맵이 필요하면 요청 목록에 적습니다.
- 소재 값은 실험실 시료 기준이고 status가 unvalidated입니다. 실제 표면은 오염·풍화로 다릅니다.
