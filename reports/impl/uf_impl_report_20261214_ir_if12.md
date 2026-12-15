# UF Implementation Report — irsim IF-12 (3D 모델 교환)

Date: 2026-12-14
GATE-G2: PASS (`rd/ir/uf_if_coverage_review.md`, IF-12 행 추가, UNCOVERED 0)
설계: REQ-021, REQ-022, IF-12, UF-12-01 ~ 08 (2026-12-14 추가). 사용자 결정: Q-10(USD 먼저, 다음 glTF), Q-11(usd-core 설치 허용)

## Implementation Status

| UF-ID | 함수 | 위치 | Status | 시험 |
|---|---|---|:---:|---|
| UF-12-01 | read_usd_mesh | src/irsim/interop/usd_io.py | IMPLEMENTED | test_usd_loader.py 3개 |
| UF-12-02 | read_gltf_mesh | src/irsim/interop/gltf_io.py | IMPLEMENTED | test_gltf_loader.py 3개 |
| UF-12-03 | load_mapping_file | src/irsim/interop/mapping.py | IMPLEMENTED | test_part_mapping.py::test_load_mapping_file |
| UF-12-04 | resolve_parts | src/irsim/interop/mapping.py | IMPLEMENTED | test_part_mapping.py 2개 |
| UF-12-05 | derive_part_materials | src/irsim/interop/mapping.py | IMPLEMENTED | test_part_mapping.py::test_derived_materials, 통합 두께 비 |
| UF-12-06 | aggregate_face_temperature | src/irsim/interop/mapping.py | IMPLEMENTED | test_face_temperature.py |
| UF-12-07 | export_usd_results | src/irsim/interop/export.py | IMPLEMENTED | test_model_export_integration.py::test_usd_round_trip |
| UF-12-08 | export_gltf_results | src/irsim/interop/export.py (+ gltf_io.write_glb_triangles) | IMPLEMENTED | test_model_export_integration.py::test_gltf_round_trip |
| UF-12-09 | model_digest | src/irsim/interop/digest.py | IMPLEMENTED | test_model_digest.py 2개 |
| UF-12-10 | init_mapping, check_mapping, main | src/irsim/interop/cli.py | IMPLEMENTED | test_mapping_cli.py 2개 |
| UF-12-11 | preview_materials | src/irsim/interop/cli.py | IMPLEMENTED | test_mapping_cli.py::test_preview_colours_match_material_values |
| UF-12-12 | load_material_map | src/irsim/interop/texture.py | IMPLEMENTED | test_material_map.py 2개 |
| UF-12-13 | assign_texture_materials (+ TextureMaps.sample_material) | src/irsim/interop/texture.py | IMPLEMENTED | test_material_map.py::test_subdivided_faces_keep_uv, test_material_map_integration.py 3개 |
| UF-12-14 | import_engine_model (+ find_blender, run_bridge) | src/irsim/interop/bridge.py, blender/irsim_bridge.py(Blender 안) | IMPLEMENTED | test_engine_bridge.py 3개, test_engine_bridge_integration.py 5개 |
| UF-12-15 | export_engine_results (+ inspect_engine_file) | src/irsim/interop/bridge.py, blender/irsim_bridge.py | IMPLEMENTED | test_engine_bridge.py 2개, test_engine_bridge_integration.py 4개 |
| UF-12-16 | export_material_catalog (명령 catalog) | src/irsim/interop/cli.py | IMPLEMENTED | test_tag_props.py::test_material_catalog |
| UF-12-17 | irsim_tags Blender 확장 (+ mapping.collect_tag_props) | src/irsim/interop/blender/irsim_tags/, src/irsim/interop/mapping.py | IMPLEMENTED | test_tag_props.py 6개, test_tags_addon_integration.py 7개 |
| UF-12-18 | load_name_hints, hint_for (+ init 힌트, 확장 Tag from names) | src/irsim/interop/mapping.py, cli.py, blender/irsim_tags | IMPLEMENTED | test_name_hints.py 4개, test_tags_addon_integration.py::test_tag_from_names |
| UF-01-08 | parse_air, encode_air, is_air, resolve_air (+ config temp 형, 열 모델·복사 반영) | src/irsim/types.py, config/validate.py, thermal/model.py, radiometry/radiance.py | IMPLEMENTED | test_air_temperature.py 3개, test_air_temperature_integration.py |

바뀐 기존 UF:

- UF-02-01: 확장자별 로더 등록(`scene.mesh.load_model`, `ImportedMesh`)
- UF-02-11: 모델 로드 → 부품 해석 → 파생 소재 → 사용 소재 순으로 재구성. OBJ + config parts(매핑 파일 없음)는 이전 경로 그대로이고, 두께·뒷면이 없으면 파생 단계를 부르지 않아 추적 기록도 같음
- UF-02-10: 세분할 때 `src_face`(원본 면 색인)를 물려줌
- UF-01: `axes`(OBJ만 필수, USD·glTF 금지), `parts`(OBJ만 필수), `parts.*.thickness_m`·`back`, `mapping_path`, `output.face_temperature`(P1만). axes 누락 검사가 정규화에서 키 규칙 단계로 옮겨졌고 같은 key·rule로 납니다
- UF-09: `face_temperature_k` 배열(REQ-011의 [K, ny, nx] 규칙 예외), metadata `scene_models`

## I/O Chain Validation

| 연결 | 출력 | 입력 | 일치 |
|---|---|---|:---:|
| UF-12-01/02 → UF-12-04 | ImportedMesh(RawMesh m·z-up, node_path, 태그) | ImportedMesh | ✅ |
| UF-12-03 → UF-12-04 | IrMap | IrMap \| None | ✅ |
| UF-12-04 → UF-12-05 | parts {key: 조건 + origin} | 같은 dict | ✅ |
| UF-12-05 → UF-02-08 | 부품 → 소재 이름(파생 포함), RawMesh.usemtl = 부품 키 | parts{key: {material, temperature_k}} | ✅ |
| UF-05 → UF-12-06 | t_frames_k [K, N_f], SceneMesh.src_face | 같음 | ✅ |
| UF-12-06 → UF-12-07/08 | face_temperature_k.npy [K, ΣF_src] + metadata.scene_models | run_dir | ✅ |
| UF-12-14 → UF-12-02 | .glb(m, +Y up, extras.irsim) | glTF 파일 | ✅ |
| UF-12-08 → UF-12-15 | .glb(COLOR_0, _TEMPERATURE_K) | Blender glTF 가져오기(속성 float) | ✅ |

## 검증

- IR 시험 215개 통과(연동 24개), 커버리지 96 %(interop 모듈 89 ~ 96 %). UF-12-09 ~ 11은 2026-12-14 두 번째 단계에서 추가
- OBJ 회귀: 같은 OBJ 장면의 P0·P1 배열이 이전 커밋 04ea4da와 비트 동일
- 전차 형식 동등성(`evidence_pack/ir/interop/format_equivalence.json`): USD는 OBJ와 면 온도 0.001 K 안(세분 수정 뒤), glTF는 열 표본 오차 범위(시드만 바꾼 OBJ와 같은 크기)

## Action Items

- [x] 명령줄 도구(`irsim-map init/check/preview`)와 소재 확인용 내보내기(ε·α 색칠)
- [x] glTF 외부 .bin과 USD 하위 층의 해시 반영
- [x] Blender 애드온(소재 DB에서 골라 태그 붙이기, ε·α 미리 보기, 점검, 내보내기): irsim_tags 확장(REQ-025, UF-12-17). 화면은 GUI로 띄워 확인(점검 목록을 사이드바에 표시하도록 고침)
- [x] 얇은 판 열 모델(`back: exposed`)과 텍스처 소재 맵(REQ-023)
- [x] Unity·Unreal FBX 연동(Blender 경유, REQ-024). 엔진 안 확인은 엔진 설치 뒤
- [ ] 면 순서와 무관한 열 표본 시드(면 위치 기반)로 형식 간 결과를 비트 동일하게 만들지 검토
