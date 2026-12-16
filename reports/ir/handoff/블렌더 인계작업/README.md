# irsim용 3D 모델

irsim(적외선 영상 시뮬레이터)과 Unity·Unreal에서 함께 쓸 3D 모델을 Blender로 만드는 프로젝트입니다.

- 규칙과 완료 기준: [docs/handoff.md](docs/handoff.md)
- 에이전트 규칙: [AGENTS.md](AGENTS.md)
- 소재 요청: [reports/material_requests.md](reports/material_requests.md)

## 시작

```powershell
. .\scripts\env.ps1
& $env:IRSIM_BLENDER -b --python-exit-code 3 -P scripts\build_example.py -- assets
python scripts\check_asset.py example_house_a
python scripts\render_ir.py example_house_a example_conifer_a
```

`build_example.py`는 본보기 자산 두 개(`example_house_a`, `example_conifer_a`)를 만듭니다. 위 명령으로 환경이 맞는지 먼저 확인한 뒤, 본보기 자산은 지워도 됩니다.

## 폴더

| 위치 | 내용 |
|---|---|
| `scripts/env.ps1` | Blender·irsim 경로 설정(PowerShell에서 `. .\scripts\env.ps1`) |
| `scripts/build_example.py` | bpy로 모델을 처음부터 만드는 본보기 |
| `scripts/check_asset.py` | 자산 하나의 완료 기준 검사(결과는 `assets/<id>/check/`) |
| `scripts/check_mesh.py` | 태그·치수·면 품질 검사(Blender 안에서 실행, check_asset이 부름) |
| `scripts/render_ir.py` | 자산을 맨땅에 놓고 irsim 열 계산으로 LWIR 영상(00시·12시)을 만듦(결과는 `check/`) |
| `templates/asset.json` | 자산 메타데이터 양식 |
| `assets/<asset_id>/` | 자산별 source·export·check와 asset.json |
| `reports/` | 작업 보고, 소재 요청 |

## 자산 상태

| asset_id | 내용 | 1 태그 | 2 irsim | 3 미리 보기 | 4 치수 | 5 면 | 6 엔진 | 삼각형 | 비고 |
|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | |
