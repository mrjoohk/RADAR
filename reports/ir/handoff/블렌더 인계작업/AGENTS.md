# 프로젝트 규칙: irsim용 3D 모델 제작

이 폴더는 irsim(적외선 영상 시뮬레이터)에 넣을 3D 모델을 Blender로 만드는 프로젝트다. 목적, 모델링·태그 규칙, 완료 기준은 `docs/handoff.md`를 따른다. 작업을 시작하기 전에 그 문서를 끝까지 읽는다.

## 경계
- 이 폴더 밖은 읽기 전용이다. 특히 `K:\01.workspace\AI_workspace\RADAR`와 `K:\01.workspace\AI_workspace\tools\blender-5.3.1-windows-x64\portable`은 고치지 않는다. RADAR 안의 irsim 명령은 실행해도 된다.
- 소재 DB는 고치지 않는다. 없는 소재는 `reports/material_requests.md`에 적는다.
- 패키지 설치, 외부 모델·텍스처 내려받기, git push는 사용자 허락 뒤에만 한다.
- 실존 상용 자산이나 특정 실존 장비를 그대로 베끼지 않는다. 외부 자산은 허락받은 CC0 등만 쓰고 출처를 asset.json에 남긴다.

## 작업 방식
- 새 PowerShell 창마다 `. .\scripts\env.ps1`을 먼저 실행한다.
- 모델은 가능하면 `scripts/build_<asset_id>.py`(bpy 스크립트)로 만든다. `scripts/build_example.py`를 본보기로 쓴다.
- 모든 메시 부품(소재 슬롯)에 `irsim_material` 태그를 붙인다. 소재 id는 `docs/handoff.md` 6장 표(= `tools\irsim_materials.json`)에 있는 것만 쓴다.
- 자산마다 `python scripts\check_asset.py <asset_id>`를 돌려 완료 기준 1·2·4·5·6을 통과시키고, 3은 LWIR 미리 보기(Blender)와 `python scripts\render_ir.py <asset_id>`의 LWIR 영상을 눈으로 확인하고 본 것을 보고서에 적는다. 결과 파일은 `assets/<asset_id>/check/`(render_ir는 `check/`)에 남긴다.
- 통과하지 못한 항목을 통과로 적지 않는다. 확인하지 않은 것은 확인하지 않았다고 적는다.
- 작업을 마치면 `reports/handoff_<YYYYMMDD>.md`에 자산별 상태, 통과·실패 항목, 가정, 소재 요청, 사용자에게 물을 것을 적는다.
- `README.md`의 자산 표를 최신으로 유지한다.
