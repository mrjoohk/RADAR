# Fresh-Eyes Audit — P1-5 요구사항(REQ-043 ~ REQ-049)과 가정·제약

- 일시: 2026-12-17 09:19 시작
- 대상: 미커밋 P1-5 문서(요구사항 단계). 커밋 5d6aeaf 위의 작업 트리
- 감사자: 대화 맥락이 없는 새 에이전트 2명(A, B), 같은 스폰 템플릿. 원 보고는 `review_docs/261217_fresh_eyes_raw/worker_A.md`, `worker_B.md`
- 성격: 자문. 처분과 문서 수정은 메인이 했습니다.

## 0. 기계 검사 선행 결과 (Step 0.5)
- **graph_checks:** 미설정이라 실행하지 않았습니다(`graph/checks_config.json` 없음). KNOWN-OPEN 0 / NEW 0.
- **대신 돌린 프로젝트 검사**(감사 전과 수정 후 모두 실행, 감사자에게는 결과를 주지 않음):
  - `validate_requirements.py rd/requirements.md`: PASS(REQ 49개)
  - `validate_test_paths.py`: OK 753 / PLANNED 11(`(PLANNED P1-5)`) / MISSING 0. 수정 후도 같음

## 1. 범위
| 에이전트 | 담당 | 파일 |
|---|---|---|
| A | 물리·수식(체적 σ⁰ 층 적분과 τ², 무작위 쌍극자 편파, RVoG, Elfouhaily-Bragg 규약, 그림자 속 식생 기하), 수락 수치의 실현 가능성, 실현 가능성 스크립트와 문서 수치의 일치 | rd/requirements.md P1-5 절·REQ-049(기존 REQ 대조), rd/assumptions_and_constraints_p1.md P1-5 절(P1-2 절 대조), rd/clarification_log.md Q-48 ~ Q-54, rd/problem_statement.md P1-5 절, evidence_pack/p1_volume/, data/radar_scene/README.md |
| B | 기존 REQ·IF·UF 계약과의 모순(키, 재질 값, 산출물, 오류 규칙, 회귀), 판정 가능성, 경계 조건표와 수락 기준의 일치, 문서 간 수치·ID·참조, 자료 출처·라이선스 | 위 파일 + rd/if_list.md, rd/uf.md(대조용) |

- **커버리지 결손:** 두 감사자 모두 검토 문서 원본(`review_docs/261128_sar_reference_review.md`)은 매니페스트 밖이라 읽지 않았습니다. B는 원 타일을 볼 수 없어 원 타일 sha256을 재현하지 못했습니다(U-B05, 메인이 임시 사본으로 다시 계산해 해소).

## 2. 이전 감사/대장 대조표 (필수)
| 구분 | 건수 | 목록 |
|---|---|---|
| RECURRING | 5 | F-186(셀 수 근거: F-006·F-007), F-189(비교 영역 미정: F-128), F-191(정답 지도·metadata 계약 확장: F-178·F-179), F-192(density 규칙: F-154·F-168), F-202(판정 영역의 범위: F-169) |
| NEW | 21 | F-181 ~ F-185, F-187, F-188, F-190, F-193 ~ F-201, F-203 ~ F-206 |
| RESOLVED | 0 | — |
- **재발률:** 5/26.
- **비교 범위와 한계:** `graph/edges.csv`의 F-001 ~ F-042(P1-2), F-127 ~ F-157(P1-1), F-158 ~ F-180(P1-4)과 제목·위치로 대조했습니다. F-043 ~ F-126은 다른 하위 과제(IR 모의기)라 비교하지 않았습니다.
- **반복 패턴:** 판정 영역·셀 수·계약 확장의 미정은 P1-2부터 매 단계 나옵니다. 다음 단계(IF 설계)에서 새 산출물·metadata 키·판정 영역을 정할 때, 셀 수 계산과 계약 확장 목록을 먼저 적는 것이 좋습니다.

## 3. 통계
원 발견은 A 17건, B 22건, 합계 39건입니다. 같은 결함을 두 감사자가 보고한 쌍(A-01/B-02, A-02/B-03, A-03/B-04, A-04/B-01, A-05/B-12, A-08/B-05, A-09/B-06/B-07, A-12/B-17, A-13/B-19, A-14/B-18, A-15/B-20)과 A-06·A-07(같은 결함, 두 장면)을 병합해 ACCEPTED 26건(WARN 14, INFO 12, RECURRING 5)입니다. REJECTED는 0건입니다.

| 축 \ 심각도 | CRITICAL | WARN | INFO |
|---|---|---|---|
| 오류 | 0 | 9 (F-181, F-183, F-184, F-185, F-186, F-187, F-190, F-192, F-194) | 6 (F-195, F-196, F-198, F-203, F-204, F-197) |
| 모호함 | 0 | 5 (F-182, F-188, F-189, F-191, F-193) | 5 (F-199, F-200, F-202, F-205, F-206) |
| 억지 | 0 | 0 | 0 |
| 환각 | 0 | 0 | 1 (F-201) |

## 4. ACCEPTED

모든 항목은 인용을 직접 열어 원문과 대조했습니다(①), 파일 안 해명이 없었고(②), 고치면 판정이 가능해지거나 수치가 맞게 됩니다(③).

| ID | 원 ID | 심각도 | 요지 | 처분(고친 곳) |
|---|---|---|---|---|
| F-181 | A-01, B-02 | WARN | 기준 위도 37.620667°가 실제 37.6206666…°와 3.3e-7° 차(허용 1e-9°) | REQ-043: 기준을 39 − 16552/12000으로 |
| F-182 | A-02, B-03 | WARN | '영역 안 화소 수'의 영역·포함 규칙·기준값 없음 | 화소 중심을 frame ENU로 옮겨 GEOREG0 사각형 안인 화소로 정의하고 정수 개수 {10: 583, 30: 10, 40: 53, 50: 3014, 60: 12}를 `region_counts.py`로 계산해 증적에 기록, REQ-043에 기입 |
| F-183 | A-03, B-04 | WARN | 부산란체 비율 비교가 건물 윤곽 안 제외를 반영하지 않음 | 분모를 '영역 안·건물 윤곽 밖 지형 메시 면적(1 m 이하 표본)'으로. REQ-048의 4 비율 기준도 같은 정의로 |
| F-184 | A-04, B-01 | WARN | 'k_z h_v < π'가 B⊥ 20 m에서 거짓 | REQ-045: 근거를 arg γ = k_z h_c < π(3.27 rad, 2.10 rad 명시)로 |
| F-185 | A-05, B-12 | WARN | Cox·Munk '10 % 안'이 증적과 불일치 | P1-A43·PROJECT_RULES: '5.9 ~ 11.6 % 큼' |
| F-186 | A-06, A-07, U-B03 | WARN | aperture_fraction 미정으로 독립 셀 10⁴ 미달 가능 | 공통 조건에 aperture_fraction 0.5(Δaz ≈ 1.13 m)와 독립 셀 계산식·장면별 셀 수, FOREST1을 300 m × 300 m로 |
| F-187 | A-08, B-05 | WARN | 경사 지형 θ 정의 이중, β⁰/σ⁰ 판정량 불일치 | A&C 기호에 θ, α, α_r, θ_n 정의. 경사 체적식 σ⁰_h와 면적 환산 F = sin θ_i cos α_r / sin(θ_i − α_r). Accuracy·REQ-048 판정량을 σ⁰ 산출물로 통일 |
| F-188 | A-09, B-06, B-07 | WARN | 체적 ground와 GROUND0 관계, 혼합 경로 τ² 미정 | 체적 표적의 지면 부산란체 = 같은 id·surface 다각형의 부산란체(비트 동일), τ²는 단일 반사에만, 다각형 겹침은 ConfigError(conflicting_fields). REQ-047 장면에서 GROUND0는 체적 바닥을 빼고, 비교 config는 체적 표적을 같은 다각형 표적으로 바꾼 것 |
| F-189 | B-08 | WARN | 열린 수관 구역의 한계 없음 | REQ-047: d ∈ [25 m, 60 m − (h_v cot θ + 2 셀)], 방위는 어두운 구역과 같음 |
| F-190 | B-09 | WARN | water 분류의 material 없음, 쓰지 않는 분류의 경고 규칙 없음 | REQ-048: material water {salinity 0, temp 15}. REQ-043·A&C: 영역에 없는 코드는 모델·재질·경고를 만들지 않음 |
| F-191 | B-10 | WARN | 재질 4·5 배정·우선순위·여섯째 배열 조건 미정 | 지형 점 분류 기준, 지붕 > 벽 > 식생·물 > 지면, truth_canopy_height_m은 land_cover를 쓸 때만 |
| F-192 | B-11 | WARN | 체적 density 규칙이 P1-3과 다름 | ρ_r·ρ_az 수평 면적당 정수 ≥ 10, SceneError(P1-3과 같음) |
| F-193 | B-13 | WARN | geo 표적의 체적 부산란체 생성 규칙 없음 | REQ-043·A&C: 지형 삼각형마다 수평 면적 × density / (ρ_r ρ_az)개, 분류 volume만 남김, 건물 윤곽 안 제외, 체적 전용 스트림·삼각형 순서 |
| F-194 | A-11, U-B05 | WARN | 수관 높이 잘라 내기 검사 기록 없음 | 증적에 원 타일 sha256 재계산, 수관 높이 check_clip·재절단 비트 동일 추가. LZW라 Pillow로 잘랐으므로 독립 대조가 아님을 증적과 Q-53에 명시 |
| F-195 | A-10 | INFO | 열린 조건이 유도값과 다름 | 'd ≥ H tan θ = 15 m', 25 m는 여유값이라고 명시 |
| F-196 | A-12, B-17 | INFO | AOI 비율이 실제로는 잘라 낸 창 값 | A&C·PROJECT_RULES·P1-A44: '잘라 낸 창(AOI + 약 200 m)' |
| F-197 | A-13, B-19 | INFO | '초지·맨땅 0.3 %' 합계로 읽힘 | REQ-048: 정수 개수 기반 비율로 나눠 적음 |
| F-198 | A-14, B-18 | INFO | stats.py GEOREG0 줄이 nodata 포함 | stats.py 수정, 다시 실행한 줄을 증적에 추가 |
| F-199 | A-15, B-20 | INFO | τ² 분모가 dB 차로 읽힘 | REQ-044: 선형 차(1 − 10⁻⁴) |
| F-200 | A-16 | INFO | 합성 래스터 nodata 위치·codes 미정 | REQ-043: 분류 10 블록 안, codes [10] |
| F-201 | A-17 | INFO | −6 ~ −8 dB 출처 없음 | P1-A38에서 정량값을 빼고 '출처 확인 뒤 비교'로 |
| F-202 | B-14 | INFO | max h_v·θ 범위와 식생 부엽 보호 기준 미정 | REQ-048: 장면 최대 h_v, σ⁰ 산출물의 θ_i, 기준은 식생 예측 평균 |
| F-203 | B-15 | INFO | 정답 지도 등가 판정 범위 | REQ-049: geo 표적 config(REQ-048)만 |
| F-204 | B-16 | INFO | 회귀 기록에 정답 지도 해시 없음 | REQ-049: GEOREG0 정답 지도 다섯 sha256을 변경 전에 기록·판정 |
| F-205 | B-21 | INFO | 자료 값 60 m 초과 동작 없음 | 60 m로 자르고 canopy_height_source.clipped로 셈(경계 조건표·REQ-043) |
| F-206 | B-22 | INFO | 문제 정의가 확정 결정을 반영하지 않음 | problem_statement P1-5: 자료 입수와 확정된 범위 밖 목록 |

## 5. REJECTED
없음.

## 6. UNVERIFIABLE

| 원 ID | 내용 | 처분 |
|---|---|---|
| U-A01, U-B04 | Elfouhaily 외(1997)의 F_m 정의, u*·C_d 식 등 상수 | 결함으로 세지 않음. 문서가 이미 '기억에서 옮김, 구현 전 원문 대조'(P1-A43)라 적었고, IF·UF 설계 또는 구현 첫 단계에서 원문 확인 증적을 만듭니다 |
| U-A04 | Attema·Ulaby, Treuhaft·Siqueira, Papathanassiou·Cloude 식 번호 | 서지는 감사자가 실재를 확인. 식 번호 대조는 위와 같이 구현 전 |
| U-A02, U-B02 | CMOD 계열보다 '몇 dB 낮다'의 정량 근거 | 대조 주장 자체를 P1-A42에서 뺐습니다('정량 대조는 하지 않았음'). 남은 값(−11.0 dB, HH/VV 약 −8 dB)은 증적 파일 값 |
| U-A03 | GEOREG0 식생 화소 수 ≥ 10³와 ±1 dB의 통계 여유 | IF 설계에서 GEOREG0 격자(지거리 0.35 m, 방위 5.64 m)와 나무 화소 583개(약 3.4 ha)로 여백을 뺀 화소 수를 추정해 확정 |
| U-B01 | ETH 데이터셋 DOI 10.3929/ethz-b-000609802의 실재 | 메인 확인: ETH 공유 URL이 doi.org/10.3929/ethz-b-000609802 → ETH Research Collection의 데이터셋 기록 "ETH_GlobalCanopyHeight_10m_2020_version1"(CC BY 4.0, 오픈 액세스)로 넘어가는 것을 2026-12-17 브라우저로 확인. 해소 |
| U-B05 | 원 타일 sha256 재현 | 메인이 임시 사본으로 다시 계산해 기록과 같음을 확인(증적 덧붙임). 해소 |

## 7. 후속 라우팅
- 모든 ACCEPTED는 같은 세션에서 문서를 고쳤습니다(`rd/requirements.md`, `rd/assumptions_and_constraints_p1.md`, `rd/problem_statement.md`, `rd/clarification_log.md`, `PROJECT_RULES.md`, `evidence_pack/p1_volume/source_data/`). 대장 F-181 ~ F-206은 fixed입니다. 고침 확인(독립)은 하지 않았습니다.
- 수정 뒤 `validate_requirements.py`는 PASS(REQ 49개)이고, `validate_test_paths.py`는 MISSING 0입니다. Gate G1은 PASS 그대로입니다.
- 사용자 결정이 필요한 항목은 없습니다. 새로 정한 값(aperture_fraction 0.5, FOREST1 300 m, 담수 material, 60 m 자르기, 체적 표적과 지면 다각형의 겹침 금지)은 기존 결정 Q-48 ~ Q-54 안의 세부입니다.
- IF 설계로 넘길 것: Elfouhaily·RVoG 원문 대조(P1-A43), GEOREG0 식생 판정 화소 수 추정(U-A03), 경사 체적식과 면적 환산 F의 독립 예측 구현.
