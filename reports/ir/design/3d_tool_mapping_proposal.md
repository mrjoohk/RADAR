# 3D 도구와 irsim의 IR 계수 연동 설계 제안

Date: 2026-12-14
상태: 2026-12-14 사용자가 USD 먼저, 다음 glTF로 진행을 정함. S1 ~ S3의 핵심(매핑 파일, 태그, 부품 두께·뒷면·고정 온도, USD·glTF 읽기, 결과 내보내기)은 구현했습니다(REQ-021·022, IF-12, `reports/ir/interop/usd_gltf_interop.md`). 이어서 명령줄 도구(init·check·preview)와 소재 확인용 내보내기도 구현했습니다. S4 중 얇은 판(`back: {type: exposed}`)과 텍스처 소재 맵(REQ-023)도 구현했습니다. Unity·Unreal FBX는 Blender를 백그라운드로 불러 바꾸는 연동을 구현했습니다(REQ-024, `reports/ir/interop/engine_bridge.md`). Blender 애드온(irsim_tags 확장: 목록에서 고르기, ε·α 미리 보기, 점검, 내보내기)도 구현했습니다(REQ-025, `reports/ir/interop/blender_addon.md`). 엔진 장면에 흔한 소재 18종(콘크리트·벽돌·유리·나무·지붕재·금속·식생·물)과 이름 힌트도 더했습니다(REQ-026, `reports/ir/p1_chain/material_sources_environment.md`). PBR 추정은 아직입니다.
관련: REQ-002(3D 모델 적재), REQ-003·REQ-013(소재 DB), REQ-015(열 모델), Q-10(OBJ 외 형식, 미해결)

## 1. 하려는 것

어떤 3D 도구(Blender, Maya, 3ds Max, Unity, Unreal, Omniverse, CAD 등)로 만든 모델이든, 면마다 "무슨 소재이고 어떤 열 조건인가"를 붙여 irsim에 넘기는 방법을 정합니다. 방향은 둘입니다.

- **들여오기:** 모델링할 때 붙인 소재·부품 정보를 irsim이 읽어 IR 계수(방사율, 태양 흡수율, 열물성)로 바꿉니다.
- **내보내기:** irsim이 계산한 면 온도·밝기온도를 원래 3D 도구에서 볼 수 있게 돌려줍니다.

## 2. 지금 상태

| 항목 | 현재 | 문제 |
|---|---|---|
| 형식 | OBJ만 | 대부분의 도구가 쓰는 glTF·USD·FBX를 못 읽음 |
| 소재 연결 | OBJ `usemtl` 이름 → config `parts` → 소재 DB id | 연결이 config 안에 손으로 적혀 있어, 모델 파일과 따로 놂 |
| 부품 조건 | `parts`에 소재와 고정 온도만 | 두께·열원 같은 부품별 열 조건을 줄 곳이 없음(두께가 소재 값에 묶여 있음) |
| 면별 값 | `temperature_map_path`: 삼각분할 전 면 순서의 .npy | 도구마다 면 순서가 달라져 깨지기 쉬움 |
| 텍스처 | 없음 | 한 면 안에서 소재가 바뀌는 경우(위장 무늬, 녹)를 표현 못함 |
| 결과 확인 | npy 배열과 그림 | 3D 도구에서 결과를 겹쳐 볼 수 없음 |

## 3. 원칙

1. **3D 파일에는 숫자가 아니라 이름표를 넣습니다.** 면에는 소재 id(예: `armor_olive`)만 붙이고, 방사율·열물성 숫자는 irsim 소재 DB 한 곳에 둡니다. 출처·근거 등급이 DB에 함께 있고, 값을 고쳐도 모델을 다시 내보낼 필요가 없습니다. NVIDIA Omniverse의 센서용 소재(USD 소재에 `asphalt` 같은 이름표만 붙임)와 DIRSIG의 소재 맵(그림의 값 → 소재 표)도 같은 방식입니다.
2. **특정 도구에 묶이지 않습니다.** 거의 모든 도구가 내보낼 수 있는 표준 형식 둘(glTF 2.0 = ISO/IEC 12113, OpenUSD)과 지금의 OBJ를 받습니다. FBX·STEP 등은 변환 도구를 거칩니다.
3. **태그를 못 넣는 도구도 쓸 수 있어야 합니다.** 매핑 정보를 세 곳에서 찾고 앞의 것이 이깁니다: ① 모델 파일 안의 태그, ② 모델 옆의 매핑 파일, ③ 이름 규칙.
4. **소재와 부품 조건을 나눕니다.** 같은 도료라도 두께·뒷면 조건·열원은 부품마다 다릅니다. 소재(물질의 성질), 부품(그 모델에서의 쓰임), 장면 상태(엔진 가동 같은 시나리오)를 다른 층에 둡니다.
5. **조용히 틀리지 않습니다.** 매핑되지 않은 면, 모르는 소재, 단위·축 의심, 뒤집힌 면은 오류나 경고로 드러내고, 무엇을 어디서 가져왔는지 metadata에 남깁니다.

## 4. 데이터 구조

```
3D 모델 파일 ──(태그)──┐
매핑 파일 *.irmap.yaml ─┼─▶ 해석(resolve) ─▶ 부품 표(part → 소재 id + 부품 조건) ─▶ 기존 irsim 사슬
이름 규칙 ─────────────┘          │                                          │
                                  ▼                                          ▼
                          소재 DB(숫자·출처)                        결과를 모델에 다시 입힘
```

| 층 | 어디에 | 내용 | 예 |
|---|---|---|---|
| 소재 | 소재 DB(`data/materials/*.yaml`, 지금 그대로) | 방사율, 태양 흡수율, 층 물성, 출처 | `armor_olive` |
| 별칭 | 소재 DB 옆 별칭 표(새로) | 바깥 이름표 → irsim 소재 id | SimReady `steel`+`paint` → `armor_olive` |
| 부품 | 모델 태그 또는 매핑 파일 | 소재 id, 두께 덮어쓰기, 열 역할, 고정 온도 | 엔진 덮개: `heat_source`, 335 K |
| 장면 상태 | 시나리오 config(지금 그대로) | 시간에 따라 바뀌는 조건 | 12시부터 엔진 가동 |

**열 역할(role)** 은 부품이 열 모델에서 어떻게 다뤄질지 정합니다.

| role | 뜻 |
|---|---|
| `solved` (기본) | 열 모델로 온도를 풂. 두께·층은 소재 값, 부품에서 두께만 덮어쓸 수 있음 |
| `fixed` | 주어진 온도(K)로 고정 |
| `heat_source` | 뒷면에 열 흐름이나 고정 온도를 줌(엔진실 안쪽 등). 기존 `back` 조건을 부품 단위로 씀 |
| `thin_shell` | 양쪽이 모두 바깥에 드러난 얇은 판(덮개, 측면 스커트). 지금 열 모델은 한쪽만 풀어서 새 기능이 필요 |
| `ignore` | 영상에서는 그리되 열 모델에서 뺌(안테나 등 아주 작은 부품) |

## 5. 형식별 태그 방법

### glTF 2.0 (.gltf, .glb)

단위는 m, 위쪽은 +Y로 규격이 정해져 있어 축 실수가 줄어듭니다. 소재(material)마다 `extras`에 태그를 넣습니다. glTF 규격은 응용별 속성을 `extras`에 두는 것을 허용하고, 널리 쓰일 때 확장(extension)으로 올리는 길을 둡니다.

```json
"materials": [{
  "name": "Hull_Paint",
  "pbrMetallicRoughness": {"baseColorFactor": [0.29, 0.33, 0.2, 1]},
  "extras": {"irsim": {"material": "armor_olive", "role": "solved", "thickness_m": 0.02}}
}]
```

- 노드(node) `extras`에도 같은 태그를 허용하고, 노드 태그가 소재 태그보다 우선합니다(같은 도료를 쓰는 부품마다 두께가 다를 때).
- `doubleSided: true`인 소재가 `solved`면 경고합니다. 얇은 판일 가능성이 높아 `thin_shell`을 검토하라는 뜻입니다.
- Blender의 glTF 내보내기가 사용자 속성을 `extras`로 내보내는 옵션을 가진 것으로 알고 있으나, 문서 사이트가 자동 접근을 막아 확인하지 못했습니다. 구현 전에 확인합니다. (2026-12-14 Blender 5.3.1로 확인: `export_extras=True`면 객체·소재 사용자 속성이 extras로 나감. `engine_bridge.md`)

### OpenUSD (.usd, .usda, .usdc)

Material prim에 속성을 붙입니다. NVIDIA SimReady 규칙과 같은 자리입니다.

```
def Material "Hull_Paint" {
    token irsim:material = "armor_olive"
    token irsim:role = "solved"
    float irsim:thicknessM = 0.02
}
```

- `irsim:` 태그가 없고 `omni:simready:nonvisual:base`·`coating`이 있으면 별칭 표로 바꿉니다(예: `steel`+`paint` → `armor_olive`). 별칭으로 정한 소재는 결과 metadata에 "별칭"으로 표시합니다.
- 단위(`metersPerUnit`)와 위쪽(`upAxis`)을 파일에서 읽습니다.
- USD는 시간 표본을 지원해, 8프레임의 면 온도를 한 파일에 시간축으로 돌려주기 좋습니다(7절).
- 읽으려면 `usd-core` 패키지가 필요합니다. 설치는 승인 후에 합니다.

### OBJ (지금)

`usemtl` 이름이 부품 이름입니다. 태그를 넣을 자리가 없으므로 매핑 파일이나 이름 규칙을 씁니다.

### 그 밖(FBX, 3DS, STEP, OpenFlight 등)

직접 읽지 않고, 도구에서 glTF로 내보내거나 변환기(Blender, Assimp 등)를 거칩니다. CAD는 테셀레이션할 때 바디 이름이 남도록 하고, 그 이름으로 매핑 파일을 씁니다.

## 6. 매핑 파일(*.irmap.yaml)

모델 파일을 고칠 수 없거나 태그를 못 넣는 도구를 위한 것입니다. 모델 옆에 둡니다.

```yaml
irmap_version: 1
model:
  path: tank.glb
  sha256: 3f1c…            # 모델이 바뀌면 경고
  units: m                 # glTF·USD는 파일 값을 쓰고, 다르면 오류
  up_axis: y
materials_db: data/materials/irsim_reference.yaml
parts:
  - match: {material: "Hull_*"}           # glTF 소재 이름, OBJ usemtl, USD 소재 경로
    material: armor_olive
    thickness_m: 0.02
  - match: {node: "/Tank/Turret/*"}
    material: armor_olive
    thickness_m: 0.04
  - match: {material: "EngineDeck"}
    material: armor_olive
    role: heat_source
    back: {type: fixed_temp, t_k: 335.0}
  - match: {material: "Track*"}
    material: track
unmapped: error            # error | warn_default
default_material: null
```

- `match`는 정확한 이름 또는 `*` 패턴이고, 여러 규칙이 맞으면 더 구체적인 것(노드 > 소재, 정확 > 패턴)이 이깁니다. 같은 수준에서 둘이 맞으면 오류입니다.
- 매핑 파일은 지금 config의 `parts`를 대신합니다. config에는 `mesh_path`와 `mapping_path`만 남깁니다. 기존 `parts` 방식은 그대로 둡니다.

## 7. irsim 쪽 처리

1. **형식별 읽기:** 메시 로더 등록 구조(UF-02-01)에 glTF 로더를 더합니다. glTF는 JSON과 이진 버퍼라 NumPy만으로 읽을 수 있습니다(새 패키지 없이). USD는 패키지 승인 후.
2. **해석:** 태그 → 매핑 파일 → 이름 규칙 → 별칭 순으로 각 면의 부품·소재·역할을 정해, 지금의 내부 부품 표로 바꿉니다. 그 뒤 사슬(열 모델, 복사, 센서)은 바꾸지 않습니다.
3. **해석 보고:** 소재별 면적, 매핑 안 된 면(면적 %), 별칭·기본값으로 정한 부품, 모델·매핑 파일·DB의 해시를 metadata와 따로 된 표로 남깁니다.
4. **검사:** 단위·축(모델 크기가 상식 범위인가: 전차가 6 cm나 6 km면 오류), 뒤집힌 면(`FACES_SEEN_FROM_BEHIND`), `doubleSided`인 `solved` 부품.
5. **면별 값의 기준:** 면 순서 대신 정점 속성으로 줍니다. glTF는 정점 속성(`_IR_TEMPERATURE` 같은 사용자 속성, 밑줄로 시작)으로, USD는 primvar로 받습니다. 도구가 면을 다시 나눠도 값이 따라갑니다.

## 8. 결과를 3D 도구로 돌려주기

| 형식 | 담는 방법 | 볼 수 있는 곳 |
|---|---|---|
| glTF | 면 온도를 정점 색(`COLOR_0`)으로 칠한 복사본 + `extras`에 색 눈금 | 거의 모든 도구 |
| USD | primvar `irsim:temperature_k`를 프레임 시각의 시간 표본으로 | USD 지원 도구에서 시간 슬라이더로 |
| 영상 투영 | 밝기온도 영상을 카메라 투영 텍스처로 | 카메라 자세를 함께 내보낼 때 |

먼저 "소재 확인용"(ε·α로 색칠)을 내보내면, 계산 전에 매핑이 맞는지 3D 도구에서 눈으로 확인할 수 있습니다.

## 9. 도구 쪽 지원(선택)

필수는 아닙니다. 매핑 파일만으로 어떤 도구든 쓸 수 있고, 아래는 작업을 편하게 할 뿐입니다.

- **명령줄 도구:** `irsim-map init model.glb`(모델의 소재·노드 이름으로 매핑 파일 초안 생성), `check`(해석 보고), `preview`(ε·α로 색칠한 glTF 생성).
- **Blender 애드온:** 소재 DB 목록에서 골라 태그를 붙이는 패널, ε로 미리 보기.
- **Unity·Unreal:** 편집기 스크립트로 매핑 파일을 쓰거나, 소재 이름 규칙을 맞춰 두는 정도로 시작합니다.

## 10. 겉모양에서 추정(선택, 기본 꺼짐)

태그가 하나도 없을 때 PBR 값으로 후보를 제안할 수 있습니다. 예를 들어 metallic ≥ 0.5면 맨 금속, 아니면 baseColor 밝기로 태양 흡수율을 어림합니다. 가시광 색은 적외 방사율을 거의 알려 주지 않으므로(검은 도료와 저방사 도료가 같은 색일 수 있음), 결과에 "추정"으로 표시하고 경고를 남기는 제안 기능으로만 둡니다.

## 11. 단계

| 단계 | 내용 | 새 패키지 | 대략 규모 |
|---|---|---|---|
| S1 | 매핑 파일, glTF 로더, 해석·보고, 명령줄 `init`·`check` | 없음 | UF 6 ~ 8개 |
| S2 | glTF 태그, 부품 두께·역할(`fixed`, `heat_source`, `ignore`), 소재 확인용 내보내기 | 없음 | UF 4 ~ 5개 |
| S3 | USD 읽기·쓰기, SimReady 별칭, 시간별 결과 내보내기 | `usd-core` | UF 5 ~ 6개 |
| S4 | 얇은 판(`thin_shell`) 열 모델, 텍스처 소재 맵(그림 값 → 소재 표) | 없음 | 열 모델·렌더 변경 |

S1만으로도 "어떤 도구든 glTF로 내보내고 매핑 파일을 쓰면 된다"가 됩니다. S4는 열 모델과 렌더러를 바꾸므로 따로 설계합니다.

## 12. 위험

- **이름이 바뀜:** 도구에서 소재 이름을 고치면 매핑이 끊깁니다. 모델 해시가 바뀌면 경고하고, 해석 보고에서 매핑 안 된 면을 드러냅니다.
- **단위·축 실수:** glTF·USD는 파일 값을 쓰고, OBJ는 지금처럼 config에서 받습니다. 크기 검사를 둡니다.
- **얇은 판:** 덮개·스커트처럼 양쪽이 드러난 판은 지금 열 모델이 한쪽만 풀어 온도가 틀립니다. S4 전까지는 경고로 드러냅니다.
- **DB가 바뀜:** 결과에 DB 해시를 남겨, 같은 모델이라도 DB가 다르면 구별합니다.

## 13. 정해야 할 것

1. 실제로 쓰는 3D 도구와 형식은 무엇입니까? (Q-10) 이것으로 S1에서 glTF와 USD 중 무엇을 먼저 할지 정합니다.
2. USD를 쓴다면 `usd-core` 설치를 허용합니까?
3. 한 면 안에서 소재가 바뀌는 텍스처 소재 맵(S4)이 필요합니까?
4. 소재 id를 외부 분류(SimReady 이름표 등)에 맞출 필요가 있습니까, 아니면 irsim id만 쓰면 됩니까?

## 참고

- glTF 2.0 규격(ISO/IEC 12113:2022), `extras`와 확장 규칙: https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html
- NVIDIA OVRTX, Non-Visual Materials(`omni:simready:nonvisual:base`·`coating`·`attributes`, Material prim에 붙임, 라이다·레이더·음향용이며 열·적외는 다루지 않음): https://nvidia-omniverse.github.io/ovrtx/0.6.0/sensors/nonvisual_materials.html
- DIRSIG 소재 DB 형식, 소재 맵(그림 + 값→소재 표): https://dirsig.cis.rit.edu/docs/new/mat.html
- 확인하지 못한 것: OpenFlight 면 기록의 IR 소재 코드, OGC CDB 기본 소재 표의 내용.
