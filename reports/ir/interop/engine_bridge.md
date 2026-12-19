# Unity·Unreal 모델 연동 (Blender 경유)

Date: 2026-12-14
관련: REQ-024, UF-12-14 import_engine_model, UF-12-15 export_engine_results, REQ-022(결과 GLB에 `_TEMPERATURE_K` 추가)
자료: `evidence_pack/ir/engine_bridge/`

## 흐름

```
Unity / Unreal 프로젝트                       irsim
  모델 FBX (또는 glTF·USD·.blend) ──convert──▶ model.irsim.glb ──init/check──▶ model.irsim.irmap.yaml
                                     (Blender)                                       │
                                                                      config(mesh_path, mapping_path)
                                                                                     ▼
  FBX/GLB + .irsim.json ◀──export── 실행 폴더(face_temperature_k, 영상)  ◀── run_ir_scenario
     (정점 색, UV irsim_T)  (Blender)
```

FBX는 공개 사양이 없는 형식이라 irsim이 직접 읽지 않고, Blender를 화면 없이(`blender -b`) 불러 바꿉니다. Blender 쪽 스크립트는 `src/irsim/interop/blender/irsim_bridge.py` 하나이고, bpy와 표준 라이브러리만 씁니다.

### 한 면·양면 (2026-12-16)

FBX와 OBJ에는 면을 한쪽만 그릴지 정하는 값이 없고, Blender는 이 파일들을 양면으로 읽습니다. 그래서 이전에는 엔진 모델을 바꾸면 모든 부품이 glTF `doubleSided`가 되었고, irsim 열 계산에서 부품마다 `DOUBLE_SIDED_SOLVED`(양면인데 한쪽만 계산) 경고가 났습니다. Unity·Unreal의 머티리얼은 따로 정하지 않으면 한쪽만 그립니다. 이제 `convert`는 FBX·OBJ의 부품을 한 면으로 씁니다. 예외는 `irsim_back = exposed` 태그가 붙은 얇은 판이고, 이 판은 양면으로 남아 irsim이 양쪽을 다 풉니다. glTF·USD·.blend는 원본의 설정을 그대로 따릅니다. 양면으로 남은 부품은 `convert` 출력의 `two-sided:` 줄과 보고(`double_sided`)에 나옵니다.

- 확인: 인계 본보기 주택의 Unity FBX를 바꾸면 `two-sided: M_Canopy`(exposed 차양)만 남습니다. irsim 열 계산(LW0, 00시·12시)에서 양면 경고가 없고, 부품별 밝기온도는 Blender GLB로 돌린 결과와 0.8 K 안에서 같습니다(차양 316.1 K와 315.3 K. 나머지는 0.2 K 안).
- 엔진에서 일부러 양면으로 둔 머티리얼(풀 카드 등)은 FBX로 그 사실이 넘어오지 않습니다. 얇은 판이면 `irsim_back = exposed`를, 잎·풀이면 고정 온도(`air`)를 붙입니다. 고정 온도 부품은 양면이어도 경고가 없습니다.

## 설치한 도구

| 도구 | 판 | 위치 | 비고 |
|---|---|---|---|
| Blender | 5.3.1 (2026-12-08) | `K:\01.workspace\AI_workspace\tools\blender-5.3.1-windows-x64\` | blender.org 공식 휴대판 zip(425 MB), SHA-256을 공식 체크섬 파일과 대조. 관리자 권한 없이 압축만 풂 |

Unity와 Unreal은 설치하지 않았습니다. 둘 다 계정 로그인과 라이선스 활성화가 필요해 제가 대신 할 수 없습니다. 그래서 엔진 안에서 가져오기·셰이더가 실제로 도는지는 확인하지 못했습니다. 엔진이 받을 FBX·GLB는 Blender로 다시 읽어 형상과 값을 검사했습니다.

irsim은 Blender를 다음 순서로 찾습니다. `--blender` 인자 → 환경 변수 `IRSIM_BLENDER` → PATH의 `blender` → `C:\Program Files\Blender Foundation\Blender*\`. 휴대판을 쓰므로 환경 변수를 한 번 등록해 두면 됩니다.

```powershell
setx IRSIM_BLENDER "K:\01.workspace\AI_workspace\tools\blender-5.3.1-windows-x64\blender.exe"
```

## 사용법

아래 명령은 저장소 폴더에서 `$env:PYTHONPATH = "src"`를 먼저 하거나, `pip install -e .`로 설치한 뒤 씁니다(설치하면 `irsim-map convert …`로도 부를 수 있음).

### 1. 엔진에서 모델 내보내기

- **Unreal:** 콘텐츠 브라우저에서 스태틱 메시 우클릭 → Asset Actions → Export → FBX. 원본 FBX가 있으면 그것을 그대로 씁니다.
- **Unity:** 원본 FBX(Assets 폴더의 .fbx)를 그대로 씁니다. 씬에서 만든 모델은 FBX Exporter 패키지로 내보냅니다.
- **Blender에서 만든 모델:** .blend를 바로 넣어도 됩니다.

LOD와 충돌 메시는 엔진 이름 규칙으로 알아보고 뺍니다: `UCX_`·`UBX_`·`USP_`·`UCP_` 접두사(Unreal 충돌), `_LOD1` 이상. 필요하면 `--keep-lods`, `--keep-collision`을 씁니다.

### 2. 변환

```powershell
python -m irsim.interop.cli convert Tank.fbx -o Tank.irsim.glb
```

출력: GLB(m, +Y up, 소재마다 원시)와 보고 `Tank.irsim.glb.bridge.json`(버린 객체, 소재 목록, 크기). 크기가 0.05 m보다 작거나 2 km보다 크면 단위를 의심하라는 경고가 나옵니다. 단위 정보가 없는 OBJ는 `--scale`, `--obj-up`으로 맞춥니다.

### 3. 소재 매핑

엔진 소재 이름(예: `M_Hull`, `MI_Tank_Camo`)이 irsim 부품 키가 됩니다. 기존 매핑 도구(UF-12-10)를 그대로 씁니다. `init`은 `M_Concrete_Tiles` → concrete_wall처럼 이름 힌트로 후보를 채우고 `# name hint: check`를 붙입니다(REQ-026, `material_sources_environment.md`). 콘크리트·벽돌·유리·나무·지붕재·금속·식생·물 소재가 있습니다.

```powershell
python -m irsim.interop.cli init Tank.irsim.glb
python -m irsim.interop.cli check Tank.irsim.glb --mapping Tank.irsim.irmap.yaml
```

모델링 도구에서 직접 표시할 수도 있습니다. 객체나 소재에 사용자 속성(Custom Property)을 달면 변환 때 glTF 태그(REQ-021)가 됩니다.

| 속성 | 값 | 예 |
|---|---|---|
| `irsim_material` | 소재 id | `armor_olive` |
| `irsim_temperature_k` | 고정 온도 K | `420` |
| `irsim_thickness_m` | 첫 층 두께 m | `0.004` |
| `irsim_back` | 뒷면 유형 이름 또는 JSON | `exposed` |
| `irsim` | 위를 묶은 JSON 문자열 | `{"material": "track", "back": {"type": "exposed"}}` |

Blender에서는 irsim_tags 확장으로 목록에서 골라 붙일 수 있습니다(`blender_addon.md`). Maya·3ds Max의 사용자 속성은 FBX 객체 속성으로 넘어옵니다(시험에서 확인). Blender가 쓴 FBX는 소재 속성도 넘어옴을 확인했습니다(`blender_addon.md`). Unity·Unreal 자체는 FBX로 내보낼 때 사용자 속성을 싣지 않으므로, 엔진에서 가져온 모델은 매핑 파일을 씁니다.

### 4. 실행

config의 객체에 `mesh_path: Tank.irsim.glb`, `mapping_path: Tank.irsim.irmap.yaml`을 주고, 엔진으로 돌려보낼 때는 `output.face_temperature: true`(P1)를 켭니다.

### 5. 결과를 엔진으로

```powershell
python -m irsim.interop.cli export RUN_DIR -o Tank_12h_unity.fbx --engine unity --frame 1
python -m irsim.interop.cli export RUN_DIR -o Tank_12h_unreal.fbx --engine unreal --frame 1
```

| 담는 곳 | 내용 | 정밀도 |
|---|---|---|
| 정점 색 | (T − lo)/(hi − lo) 선형 회색, 자홍 = 값 없음 | 엔진에서 8비트(눈금 범위/255) |
| UV 맵 `irsim_T` | U = 온도 K, V = 1(값 있음)/0 | FBX는 배정밀도. Unity는 float32. Unreal은 기본 16비트 반정밀도라 300 K에서 0.25 K 간격이므로 스태틱 메시의 **Use Full Precision UVs**를 켜야 함 |
| 곁 파일 `*.irsim.json` | 프레임 UTC, 색 눈금 lo·hi, 부품 평균 온도, config 해시 | — |

GLB로 내보내면(`-o x.glb`) glTF가 UV 이름을 저장하지 않아 `irsim_T`가 `TEXCOORD_0`(유일한 UV)입니다.

엔진 쪽 표시(시험하지 않음): Unity Shader Graph에서 UV0의 x, Unreal 머티리얼에서 TexCoord[0].R이 온도 K입니다. 색 눈금 lo·hi는 곁 파일에 있습니다.

## 검증

### 시연: 전차를 Unreal·Unity FBX로 만들어 한 바퀴

`evidence_pack/ir/engine_bridge/engine_pipeline.py`. 일주기 시연 전차(OBJ)를 Blender로 Unreal 방식(cm, Z-up)과 Unity 방식(m, Y-up) FBX로 만들었습니다. 각각 LOD0·LOD1, UCX_ 충돌 상자, `M_<부품>` 소재를 넣었습니다.

**변환(엔진 FBX → irsim GLB)**

| | Unreal FBX | Unity FBX |
|---|---|---|
| 버린 객체 | SM_Model_LOD1(lod), UCX_SM_Model_00(collision) | 같음 |
| 삼각형 | 150 (OBJ 150) | 150 |
| 부품 면적 m² (body / track / deck / exhaust) | 87.137 / 38.8377 / 7.432 / 0.525 — OBJ와 같음 | 같음 |
| OBJ 면 중심이 GLB 면 위에 있는 거리(최대) | 1.9e-7 m | 4.5e-7 m |
| 같은 방향 면 법선 내적(최소) / 부품 일치 | 1.000 / 예 | 1.000 / 예 |

Blender는 다각형을 irsim과 다른 방식으로 삼각형으로 나눕니다. 그래서 삼각형이 1:1로 대응하지 않고, 면 중심이 상대 모델의 같은 부품, 같은 방향 면 위에 있는지로 비교했습니다.

**P1 실행(LW0, 2026-06-11 15:00Z·06-12 03:00Z = 현지 00시·12시)**

매핑 파일은 `init`으로 만든 초안에 소재를 채웠고 `check`가 통과했습니다.

| 비교 | 부품 면적 가중 평균 온도 최대 차 | 밝기온도 99 % 분위 차 |
|---|---|---|
| Unreal FBX 경유 GLB − OBJ | 0.057 K | 1.15 K |
| OBJ(표본 시드 1) − OBJ | 0.031 K | 0.93 K |

삼각형 분할과 면 순서가 달라 열 면과 태양 표본 추출이 달라집니다(`usd_gltf_interop.md`의 glTF 경우와 같은 원인). 같은 OBJ를 시드만 바꿔 돌린 차이와 같은 크기입니다. 면 하나하나의 온도는 분할이 달라 직접 비교하지 않았습니다.

표와 되돌리기 결과는 2026-12-19 대류 계수 기본값을 2.8 + 3.0·V로 바꾼 뒤(A14) 다시 돌린 값입니다. 12시 부품 평균이 1 ~ 4.5 K 올랐고(차체 310.5 → 314.0 K), 비교의 결론과 되돌리기 오차 0.0 K는 그대로입니다. 엔진 파일(FBX·GLB)과 곁 파일도 다시 만들었습니다.

**되돌리기(12시 결과 → 엔진 파일 → Blender로 다시 읽기)**

| 파일 | 삼각형 | 위치 차(최대) | irsim_T − 면 온도(최대) | UV 맵 |
|---|---|---|---|---|
| tank_12h_unity.fbx | 150 | 1.8e-7 m | 0.0 K | irsim_T |
| tank_12h_unreal.fbx | 150 | 4.5e-7 m | 0.0 K | irsim_T |
| tank_12h.glb | 150 | 0 m | 0.0 K | UVMap(= TEXCOORD_0) |

처음에는 온도를 정점 색에서 되살렸는데, Blender가 색을 8비트로 읽어 0.21 K 오차가 났습니다. 그래서 결과 GLB에 부동소수 속성 `_TEMPERATURE_K`를 더하고(REQ-022, UF-12-08), 내보내기는 그 값을 씁니다. glTF 접근자에는 NaN을 쓸 수 없어서 값 없는 면은 0 K로 적습니다.

### 시험

- `tests/ir/unit/test_engine_bridge.py` 5개: Blender 찾기 순서, 인자 방어, 보고 없이 끝난 Blender, 부품 평균. Blender 없이 돕니다.
- `tests/ir/integration/test_engine_bridge_integration.py` 9개: Unreal·Unity FBX 변환(LOD·충돌 제거, 면적·경계·방향, 사용자 속성 태그), .blend 태그(평면·JSON)와 scale 경고, keep 옵션, 읽을 수 없는 FBX → tool_failed, 결과 되돌리기 3가지(Unity FBX, Unreal FBX, GLB, 값 없는 면 V = 0), 모델이 바뀐 뒤 내보내기 → model_changed.
  - Blender가 없으면 건너뜁니다. 건너뛴 시험은 통과로 세지 않습니다. 이번에는 `IRSIM_BLENDER`를 지정해 모두 실제로 돌렸습니다.
- Blender 안에서 도는 `irsim_bridge.py`는 pytest-cov 측정 범위 밖입니다. 위 통합 시험이 그 스크립트의 변환, 되돌리기, 확인 명령을 모두 지나갑니다.
- 전체 IR 시험: 243개 통과, 건너뜀 0(새 시험 14개), 커버리지 96 %(`bridge.py` 96 %). 전차 형식 동등성(`format_equivalence.json`)을 다시 돌려 USD 0.001 K·glTF 0.88 K·시드 0.60 K로 이전과 같음을 확인했습니다.

## 한계

- 엔진 안의 가져오기, 셰이더, 단위 설정은 엔진이 없어 확인하지 못했습니다. FBX 축 설정은 흔히 쓰는 값입니다(Unity: −Z 앞, Y 위, 변환 굽기. Unreal: −Y 앞, Z 위, 단위는 가져오기가 변환). Blender 왕복으로는 맞지만 엔진에서 한 번 확인이 필요합니다.
- 스켈레탈 메시는 정지 자세로만 바뀝니다(애니메이션·스킨 미포함).
- 엔진 머티리얼의 텍스처(위장 무늬 등)를 소재 맵(REQ-023)으로 자동으로 바꾸지는 않습니다. 소재 맵 그림은 따로 만들어 매핑 파일에 줍니다. 변환된 GLB에는 UV(`TEXCOORD_0`)가 남습니다.
- 내보내기는 프레임 하나씩입니다(엔진의 정점 색·UV 채널 수 제한 때문). 여러 시각은 `--frame`을 바꿔 여러 파일로 냅니다.
