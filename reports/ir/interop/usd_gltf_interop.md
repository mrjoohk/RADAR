# irsim USD·glTF 연동

Date: 2026-12-14
관련: REQ-021, REQ-022, IF-12(UF-12-01 ~ 08), 제안서 `reports/ir/design/3d_tool_mapping_proposal.md`
자료: `evidence_pack/ir/interop/`

## 된 것

| 기능 | 내용 |
|---|---|
| USD 읽기 | `.usd`·`.usda`·`.usdc`. 단위(metersPerUnit)·위쪽 축(upAxis)·월드 변환·GeomSubset 소재 결합·leftHanded 면 방향을 처리 |
| glTF 읽기 | `.gltf`(base64 또는 같은 폴더의 .bin)·`.glb`. 노드 TRS·행렬 누적, 거울 변환이면 면 방향 뒤집기. TRIANGLES만 |
| 소재 지정 | 파일 안 태그, 매핑 파일(`*.irmap.yaml`), config `parts`, SimReady 이름표 별칭 중 앞의 것이 이김 |
| 부품 조건 | 고정 온도, 첫 층 두께, 뒷면 조건을 부품마다. 두께·뒷면이 바뀌면 파생 소재 `armor_olive@thickness_m=0.01`을 만듦 |
| 면 온도 산출 | `output.face_temperature: true`면 `face_temperature_k.npy` [프레임, 원본 면] |
| 결과 내보내기 | USD: 원본을 참조하는 층에 면 온도 primvar와 색을 프레임별 시간 표본으로. glTF: 한 프레임의 면 색을 칠한 .glb |
| 경고 | 별칭으로 정함, 매핑 파일의 모델 해시 불일치, 기본 소재로 채움, 양면 소재를 열 모델로 풂 |

OBJ와 기존 `parts`·`axes` 방식은 그대로입니다. 같은 OBJ 장면을 이전 커밋(04ea4da)과 지금 코드로 돌려 P0 배열 12개, P1 배열 13개가 비트 단위로 같음을 확인했습니다. metadata에는 `scene_models`(모델 해시, 부품별 출처·소재·면적)가 더해집니다.

## 쓰는 법

USD 모델의 Material prim에 소재 id를 붙여 두면 config에는 경로만 적습니다.

```
def Material "body" { token irsim:material = "armor_olive" }
```

```yaml
scene:
  objects:
    - {id: tank, mesh_path: tank.usda, position_m: [0, 0, 0]}
output: {face_temperature: true}
```

태그를 넣지 못하는 도구는 glTF로 내보내고 매핑 파일을 씁니다.

```yaml
# tank.irmap.yaml
irmap_version: 1
parts:
  - {match: {material: body}, material: armor_olive, thickness_m: 0.02}
  - {match: {material: "track*"}, material: track}
  - {match: {node: /World/Tank/EngineDeck}, material: armor_olive, back: {type: fixed_temp, t_k: 335.0}}
```

```python
from irsim.interop.export import export_usd_results, export_gltf_results
export_usd_results("runs/usd", "result.usda")          # USD 도구에서 시간 슬라이더로 프레임 확인
export_gltf_results("runs/gltf", "result.glb", frame=4)
```

## 확인

**시험:** IR 210개 통과(커버리지 96 %, 새 interop 모듈 90 ~ 92 %). 새 시험 19개.

- 같은 정육면체를 OBJ, USD(cm 단위, Y-up, 부모 이동), glTF(노드 이동)로 읽은 장면의 꼭짓점이 1e-9 m 안에서 같고 소재·면적이 같음
- 출처 우선순위 6단계, 모호한 규칙, 매핑 누락, 기본 소재 경고
- 두께 0.01 m와 0.04 m 부품의 열용량 비가 4(상대 1e-12)
- USD·glTF 내보내기 왕복: 면 값이 산출물과 일치, 모델을 고치면 `model_changed` 오류

**시연 전차로 같은 계산(`format_equivalence.py`):** 같은 전차를 OBJ, USD(태그), glTF(매핑 파일)로 넣고 열 모델까지 풀었습니다(LWIR, 00시·12시, 면 150개).

| 비교(OBJ 기준) | 면 온도 최대 차 | 밝기온도 최대 차 | 밝기온도 99 % 지점 |
|---|---|---|---|
| USD | 0.00003 K | 0.00003 K | 0 K |
| glTF | 0.98 K | 2.5 K | 0.01 K |
| (참고) OBJ, 표본 시드만 바꿈 | 0.73 K | 3.2 K | 1.0 K |

USD는 면 순서가 OBJ와 같아 float32 반올림 수준으로 같습니다. glTF는 부품별로 면을 다시 묶어 순서가 달라졌습니다. 열 모델은 면마다 무작위 표본점으로 그늘 비율을 구하는데, 순서가 바뀌면 표본점도 바뀝니다. 그 차이는 같은 OBJ의 시드만 바꾼 경우와 같은 크기여서 glTF 처리 오류가 아니라 표본 오차로 봅니다.

## 한계

- glTF 결과 파일은 원본 노드 구조를 유지하지 않고, 부품별 원시에 월드 좌표 삼각형으로 씁니다.
- glTF의 외부 .bin 파일은 config 해시와 모델 해시에 들어가지 않습니다. .bin만 바꾸면 알아채지 못합니다. .glb는 해당 없습니다.
- USD 인스턴스(instance proxy) 메시는 읽지만, 결과를 덧입히지 못해 건너뛴 경로를 결과 층에 적습니다.
- USD 태그로는 소재·고정 온도·두께만 받습니다. 뒷면 조건은 매핑 파일이나 config로 줍니다.
- 양면 얇은 판(덮개, 스커트)의 열 모델은 아직 한쪽만 풉니다. 경고 `DOUBLE_SIDED_SOLVED`로 드러냅니다(제안서 S4).
- 텍스처로 한 면 안에서 소재를 바꾸는 기능은 없습니다(제안서 S4).
- 열 모델의 그늘 비율 표본 오차(면 온도 최대 약 1 K)는 이번 일과 별개로 이미 있던 것입니다. 면당 표본 수(`thermal.sun_samples_per_facet`, 기본 16)를 늘리면 줄어듭니다.

## 의존성

USD에는 `usd-core`(PyPI, TOST-1.0, 26.11 설치)가 필요합니다. `pyproject.toml`에 선택 의존성 `usd`로 적었습니다. 없는 환경에서는 USD 경로가 `ConfigError(unsupported_format)`를 내고, USD 시험은 건너뜁니다. glTF는 NumPy만 씁니다.
