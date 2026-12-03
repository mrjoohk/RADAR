# PROJECT_RULES.md — RADAR 고충실도 모의 모델

## 목적과 환경

- 대상·목적: 항공기 탑재 SAR(L/C/X 대역) 고충실도 신호 사슬 모의 모델. 1단계 범위는 `review_docs/261128_sar_reference_review.md` §5.2의 P0입니다. 후속 단계는 P1(장면·전자기 충실도)과 P2(시스템·플랫폼·운용 모드)입니다.
- 주요 입력·정본:
  - 설계: `rd/requirements.md`(REQ), `rd/if_list.md`·`rd/if_decomposition.md`(IF), `rd/uf.md`(UF 정본), `rd/clarification_log.md`(결정 기록)
  - 구현: `src/radarsim/`
  - 시험: `tests/{unit,integration,e2e,conformance}/`
  - 결과: `reports/`
  - 증적: `evidence_pack/`
- 실행 환경·검사: Python 3.14, NumPy, SciPy, PyYAML, pytest. 전체 시험은 `python -m pytest tests`(약 10분)입니다. 빠른 확인은 `python -m pytest tests -m "not slow"`입니다.
- 프로젝트 제약:
  - `reference/`는 수정하거나 git에 추가하지 않습니다.
  - 패키지(CuPy, FINUFFT/cuFINUFFT, h5py 등)는 사용자 확인 전에 설치하지 않습니다.
  - 건너뛴(skip) 시험은 통과로 세지 않습니다.

## 작업 운영

- workflow_mode: lightweight
- 설계 흐름: core-engineering 순서(REQ → IF → UF → 검증 → 구현)를 따릅니다. 요구사항 기준을 바꿀 때는 `rd/clarification_log.md`에 결정 행을 남깁니다.
- 병렬 작업: 같은 파일의 writer는 하나입니다. 피어 세션이 쓰는 `review_docs/261128_raw_synthesis_*`는 그 세션이 소유합니다.
- 승인 경계:
  - 커밋은 사용자가 요청할 때만 합니다.
  - 원격은 `origin`(mrjoohk/RADAR) `main`입니다.

## 진척도 보고 지침

사용자가 진척도를 묻거나 단계(마일스톤)를 마쳤을 때, 전체 설계·구현 대비 진척도를 진행 막대로 보고합니다.

1. **형식:** 코드 블록 안에 한 줄씩 씁니다. 형식은 `항목명  [████████░░░░░░░░░░░░]  40%  (4/10)`입니다.
   - 막대는 20칸입니다. 칸 하나가 5%입니다.
   - 백분율 옆에 근거가 되는 개수(완료/전체)를 붙입니다.
2. **보고 축:** 아래 세 축을 따로 보고합니다. 하나로 섞은 단일 수치는 만들지 않습니다.
   - **설계·구현 단계(현재 단계 범위):**
     - REQ 확정, IF 설계, UF 설계(uf.md와 구현의 일치 포함)
     - UF 구현(IMPLEMENTED 수 / 전체 UF 수)
     - 시험(통과 / 수집된 시험 수)
     - 구현 후 3-Gate 검증(통과한 Gate 수 / 3)
   - **요구사항 수락:** 수락 기준을 실측으로 충족한 REQ 수 / 전체 REQ 수. 부분 충족과 GATE-BLOCKED는 미완료로 세고, 이름을 따로 적습니다.
   - **전체 로드맵:** P0·P1·P2 항목별 완료 수 / 항목 수(검토 문서 §5.2 기준). 설계를 시작하지 않은 단계는 0%로 둡니다.
3. **셈 규칙:**
   - 계산 가능한 것만 셉니다. 추정치는 쓰지 않습니다.
   - skip, 미시험, 코드만 있고 실행하지 않은 경로, 문서와 어긋난 구현은 완료로 세지 않습니다.
   - 근거 파일(보고서, 로그)을 함께 적습니다.
4. **함께 쓸 것:** 막대 아래에 다음을 적습니다.
   - 미완료 항목과 그 이유(결정 대기, 설치 대기, 미착수)
   - 다음 단계 제안

## 현재 미해결 사항 (2026-12-01 갱신)

- **D-C (해결 2026-12-01):** CuPy 14.2(CUDA 13.1)를 설치하고 impulse_fft GPU 경로(float64)를 구현했습니다. REQ-023 GPU 등가 시험이 RTX 5080에서 PASS했습니다. GPU 누적을 정수 고정소수점(int64 두 워드)으로 바꿔, 같은 설정·seed의 GPU 실행은 raw·SLC가 실행 간 비트 동일합니다(float64 원자적 덧셈 대비 차이 3e-15 이하, 시간 1.23–1.33배). GPU와 CPU 사이는 비트 동일이 아니라 REQ-023 허용 오차(1e-4) 안에서 같습니다. BP(IF-05)와 보정(IF-06)도 GPU 경로(화소당 스레드 하나의 펄스 오름차순 누적)가 있어 실행 간 비트 동일이고, 기본 장면에서 CPU보다 14–24배, 160×160 격자에서 188배 빠릅니다(`evidence_pack/perf_bp_gpu_20261201/`).
- **D-D:** FINUFFT 엔진은 시험하지 않았습니다. 설치 전에 피어 세션의 확인이 필요합니다.
- **D-E:** 자세(요) 입력이 없습니다. P2에서 검토합니다.
- **D-F:** hdf5 출력이 없습니다. h5py가 필요합니다.
- **REQ-024:** Q-05(CPU 8코어, 메모리 8 GB)가 정해져 GATE-BLOCKED가 풀렸습니다. CPU 펄스 병렬화(`processing.workers`)와 작업자 sweep 벤치마크(`reports/performance/benchmark.json`)를 구현했습니다. Q-06 트레이드오프 실험(2026-12-02, `evidence_pack/q06_tradeoff_20261202/`) 뒤 사용자가 기준 장면(X 400 m, 셀 0.35 × 2.26 m, `scenarios.q06_reference_config`)과 상한(전체 사슬 CPU 8코어 ≤ 30분, GPU ≤ 30초)을 정했습니다. 수락 실행(2026-12-03, `evidence_pack/req024_reference_20261203/`)은 GPU 22.9초 PASS, CPU 11.5분 **PASS**입니다(37.8분 FAIL → CPU BP 8스레드 병렬화 뒤 30.8분 FAIL → raw 산란체 묶음 기본값 수정 뒤 692 s PASS). 보정(IF-06)은 GPU 경로와 CPU 스레드를 추가했고, 보정 메모리 폭증·좁은 격자 실패·Windows 메모리 계측 0 버그를 고쳤습니다. 같은 프로세스에서 raw 합성(작업자 8)이 실행마다 느려지던 원인은 Windows 힙 단편화였습니다(8스레드가 16–508 KB 임시 배열을 동시에 할당·해제). `processing.scatterer_chunk` 기본값을 작업자 1이면 4096, 2 이상이면 16384로 정해 고쳤습니다(1 MiB 이상 배열은 힙을 거치지 않음). 산란체 1 000만 개를 넘는 km급 장면은 장면 타일 합성이 필요합니다.
- 구현 후 3-Gate 검증은 2026-12-01에 PASS했고, REQ-024 작업 뒤 2026-12-04에 다시 PASS했습니다(`reports/validation/uf_chain_validation_post_impl_20261204.md`). 이 재검증에서 성공한 실행 뒤 `.partial`에 요청하지 않은 중간 배열(raw 등)이 남던 문제를 고쳤고, GPU 실행 도중 실패 시 CPU 재실행 시험을 추가했습니다. 전체 시험 232 passed, 1 skipped(FINUFFT), REQ 19개 선언 시험 모두 통과. uf.md는 구현과 동기화했습니다.
