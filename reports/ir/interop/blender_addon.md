# Blender irsim 태그 도구 (irsim_tags 확장)

Date: 2026-12-14
관련: REQ-025, UF-12-16 export_material_catalog, UF-12-17 tag_in_blender, UF-12-02(평면 태그 키 읽기)
자료: `evidence_pack/ir/blender_addon/`

## 무엇을 하나

모델을 만드는 사람이 Blender 안에서 바로 IR 소재를 정합니다. 매핑 파일을 따로 쓸 필요가 없습니다.

| 위치 | 기능 |
|---|---|
| 속성 ▸ 소재 ▸ irsim IR | 활성 소재에 irsim 소재 id(검색 목록), 고정 온도, 첫 층 두께, 뒷면 조건을 붙이고 지움. 고른 소재의 ε(SW·MW·LW)와 α 표시 |
| 속성 ▸ 객체 ▸ irsim IR | 같은 일을 객체에. 객체 태그가 그 객체 소재의 태그보다 우선 |
| 3D 뷰 ▸ 사이드바(N) ▸ irsim | 목록 상태·다시 읽기, LWIR·MWIR·SWIR ε 또는 태양 α 색 미리 보기(회색 0 ~ 1, 자홍 = 없음)와 되돌리기, Tag from names(태그 없는 소재를 이름 힌트로 채움, REQ-026), 점검(태그 없음·목록에 없는 id, 그리고 Backface Culling이 꺼졌는데 `exposed`도 고정 온도도 없는 양면 부품을 사이드바에 나열), irsim용 GLB 내보내기 |

태그는 Blender 사용자 속성(Custom Properties)일 뿐입니다. 그래서 .blend, glTF, FBX 어디로 저장해도 따라갑니다.

| 속성 | 값 |
|---|---|
| `irsim_material` | 소재 id |
| `irsim_temperature_k` | 고정 온도 K(150 ~ 2000), 또는 `air`·`air+2`(그 시각 기온 + 차이, REQ-027. 온도 창의 Follow air temperature) |
| `irsim_thickness_m` | 첫 층 두께 m(1e-4 ~ 10) |
| `irsim_back` | `exposed`·`adiabatic` 같은 유형 이름, 또는 `{"type": "convective", "t_k": 300, "h_wm2k": 5}` 같은 JSON |

irsim의 glTF 읽기가 extras의 이 평면 키를 직접 읽도록 바꿨습니다(UF-12-02). 따라서 Blender 기본 glTF 내보내기로 저장한 파일도 그대로 됩니다(“Include ▸ Custom Properties”를 켜야 함. 확장의 내보내기 단추는 이것을 켜 둠). FBX와 .blend는 `irsim-map convert`(UF-12-14)가 같은 키를 옮깁니다.

소재 목록은 irsim 소재 DB에서 만듭니다. DB를 고치면 다시 만들고, 사이드바의 Load catalog를 누릅니다.

```powershell
python -m irsim.interop.cli catalog -o K:\01.workspace\AI_workspace\tools\irsim_materials.json
```

## 설치한 것

- Blender 휴대판 옆에 `portable` 폴더를 만들었습니다. 이제 이 Blender의 설정과 확장은 `K:\01.workspace\AI_workspace\tools\blender-5.3.1-windows-x64\portable\`에 저장됩니다. Windows 사용자 폴더(AppData)는 쓰지 않습니다.
- 확장 `irsim_tags` 0.1.0을 Blender 공식 명령(`blender --command extension build`, `install-file -r user_default -e`)으로 만들고 설치해 켰습니다.
- 소재 목록 경로를 `K:\01.workspace\AI_workspace\tools\irsim_materials.json`으로 설정해 저장했습니다. Blender를 새로 띄우면 소재가 바로 올라옴을 확인했습니다(처음 11종, 2026-12-14 환경 소재를 더해 29종과 이름 힌트 42개).
- 확장 원본은 `src/irsim/interop/blender/irsim_tags/`입니다. 고친 뒤 다시 설치하는 명령입니다.

```powershell
& "K:\01.workspace\AI_workspace\tools\blender-5.3.1-windows-x64\blender.exe" --command extension build --source-dir src\irsim\interop\blender\irsim_tags --output-dir $env:TEMP
```
```powershell
& "K:\01.workspace\AI_workspace\tools\blender-5.3.1-windows-x64\blender.exe" --command extension install-file -r user_default -e "$env:TEMP\irsim_tags-0.1.1.zip"
```

Blender 확장은 bpy를 쓰므로 GPL 호환이어야 합니다. 그래서 이 폴더의 manifest에만 GPL-3.0-or-later를 적었습니다. 저장소의 다른 코드 라이선스에는 영향이 없습니다. 배포할 때 이 점을 확인해 주세요.

## 화면 확인

Blender를 화면에 띄워 시연 전차(`K:\01.workspace\AI_workspace\tools\irsim_ui_demo.blend`: 몸체·궤도·덱 태그, 배기구는 일부러 비움)로 눌러 보았습니다.

| 소재 패널(M_deck) | 사이드바 점검 결과 |
|---|---|
| ![소재 패널](../../../evidence_pack/ir/blender_addon/ui_material_panel.jpg) | ![사이드바](../../../evidence_pack/ir/blender_addon/ui_sidebar_check.jpg) |

| LWIR 미리 보기(뒤에서 본 모습, 태그 없는 배기구 자홍) | 뒷면 조건 창(convective를 고르면 T·h 칸이 나옴) |
|---|---|
| ![미리 보기](../../../evidence_pack/ir/blender_addon/ui_preview_lwir_rear.jpg) | ![뒷면 창](../../../evidence_pack/ir/blender_addon/ui_back_dialog.jpg) |

- 소재 검색 창은 목록 11개를 보이고, 글자를 치면 걸러지며, 고르면 패널 값과 ε·α 줄이 바로 바뀝니다. 항목 위에 마우스를 두면 출처가 툴팁으로 나옵니다.
- 화면을 보고 두 가지를 고쳤습니다.
  - 점검 결과가 콘솔에만 나왔는데, Windows에서는 콘솔이 숨어 있어 볼 수 없었습니다. 이제 사이드바에 최대 12줄까지 나열합니다.
  - 태그 칸 이름이 `material:`, `thickness m`처럼 제각각이던 것을 Material, Thickness [m], Back face, Fixed temp [K]로 맞췄습니다.
- 확인한 불편함: 이 전차 소재들은 LWIR ε가 0.91 ~ 0.95라 미리 보기 회색 차이가 눈으로는 거의 안 보입니다. 값이 다른 소재(알루미늄 0.05 등)가 섞여야 대비가 드러납니다.
- irsim IR 패널은 소재 탭 맨 아래에 붙습니다. Blender는 확장 패널을 기본 패널보다 위에 두지 못하게 합니다(`bl_order` 최소 0). 패널 머리의 ⠿ 손잡이로 끌어 올리면 그 파일에서 자리를 기억합니다.

## 검증

화면 없는 Blender에서 확장을 등록하고 사용자가 하는 순서대로 연산자를 불렀습니다(`tests/ir/blender/drive_tags_addon.py`). 결과는 `evidence_pack/ir/blender_addon/drive.json`에 있습니다.

| 확인 | 결과 |
|---|---|
| 목록 읽기 | 오류 없음(시험 당시 11종, 지금 29종·힌트 42개) |
| Tag from names | 태그 없는 `M_Brick_Clay_Old` → brick_wall, 태그 있는 소재는 그대로 |
| 소재 태그 | M_Hull = armor_olive, 두께 0.012 m. M_Lid = armor_cover, back exposed |
| 객체 태그(우선) | Lid = track, 320 K, back convective(300 K, 5 W/m²K) |
| 잘못된 입력 | 목록에 없는 id는 Blender가 거부, 두께 50 m는 범위 오류 |
| LWIR 미리 보기 | M_Hull 0.95, M_Lid 0.80(목록 값과 같음), 태그 없는 M_Spare 자홍 |
| 태양 α 미리 보기 | M_Hull 0.89 |
| 되돌리기 | 세 소재 모두 원래 색(0.2, 0.4, 0.6), 보관 속성 남지 않음 |
| 점검 | 처음: Spare 태그 없음. 손으로 넣은 `old_paint` 뒤: Spare unknown, 사이드바 목록에도 Spare 한 줄 |
| irsim이 읽은 태그 | 확장의 GLB 내보내기, Blender FBX, .blend 세 경우 모두 소재 태그 2개와 노드 태그 2개가 같은 값 |

Lid는 소재 태그(armor_cover)와 객체 태그(track)를 둘 다 가집니다. irsim에서도 node 태그가 이겨 track이 됩니다(UF-12-04 우선순위). 미리 보기는 소재 색만 바꾸므로 객체 태그가 있으면 그 사실을 알림으로 띄웁니다.

시험:
- `tests/ir/unit/test_tag_props.py` 7개: 평면 키·JSON·충돌·깨진 JSON, glTF 평면 extras 읽기, 소재 목록 값(미리 보기 값과 같음).
- `tests/ir/integration/test_tags_addon_integration.py` 6개: 연산자, 미리 보기·점검, 세 저장 형식의 태그, 확장 패키지 빌드. Blender가 없으면 건너뛰고, 건너뛴 시험은 통과로 세지 않습니다. 이번에는 모두 실제로 돌았습니다.
- 전체 IR 시험: 256개 통과, 건너뜀 0(새 시험 13개), 커버리지 96 %(`mapping.py` 94 %, `cli.py` 87 %). Blender 안에서 도는 확장 코드는 pytest-cov 측정 밖이고, 위 통합 시험이 연산자를 모두 지나갑니다.

## 한계

- 화면 확인은 사람이 하듯 눌러 본 것이고 자동 시험은 아닙니다. 자동 시험은 화면 없이 연산자와 속성을 확인합니다.
- 미리 보기는 소재 단위 색입니다. 객체 태그나 텍스처 소재 맵(REQ-023) 무늬는 색으로 보이지 않습니다.
- 소재 맵(`material_map`)은 이 도구로 붙이지 않습니다. 매핑 파일이나 config로 줍니다.
- 양면 점검(0.1.1, 2026-12-16): Blender 소재는 기본으로 Backface Culling이 꺼져 있고, glTF 내보내기는 이를 `doubleSided`로 씁니다. irsim은 이런 부품을 한쪽만 풀며 `DOUBLE_SIDED_SOLVED` 경고를 냅니다. 점검은 이런 부품을 "two-sided"로 표시합니다. 자동으로 고치지는 않습니다.
- Unity·Unreal 편집기 안의 태그 도구는 없습니다. 엔진에서 가져온 모델은 Blender에서 태그를 붙이거나 매핑 파일을 씁니다.
