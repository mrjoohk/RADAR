# M4 — 기여 계산 최적화 증적 (2026-12-01)

기준: 커밋 9ca5c03. 변경: `src/radarsim/signal/contributions.py`, `src/radarsim/signal/geometry.py`.

| 후보 | 내용 | 결과 |
|---|---|---|
| 1 블록 정렬 | lexsort 대신 펄스별 개수로 바로 배치(계수 정렬) | 후보 1만 적용한 트리(커밋 src + 새 contributions.py)에서 3개 장면의 기여 배열·raw(impulse_fft, direct)가 비트 동일 |
| 2 exact 지연 | 고정점 반복 → 닫힌 해 τ = 2(c·r_tx + d_tx·v)/(c² − ‖v‖²), 수신 다리는 ‖d_rx‖ = cτ − r_tx, d_rx·v = d_tx·v + τ‖v‖² | max\|Δτ\| 2.03e-20 s(상대 4.3e-16), max\|Δτ̇\| 5.3e-23. 50자리 기준 대비 오차 이전 1.12e-20 s, 이후 1.41e-20 s(동등) |
| 3 중복 기하 | p − x와 ‖p − x‖를 비공개 도우미로 한 번만 계산해 UF-04-04·05가 공유 | 공개 함수 시그니처(UF 계약) 변경 없음. 공개 함수 호출과 비트 동일 |

- raw 변화(후보 1+2+3): impulse_fft 상대 L2 −167 dB, direct −167 dB(complex64 반올림 이하).
- 적합성(impulse_fft, 4장면): raw·in-band 오차 변화 ≤ 2.3e-5 dB, 판정 PASS 유지.
- 전체 시험: 200 passed, 2 skipped(GPU·FINUFFT), 0 failed. strict 시험 경로 243/243.

| 장면 | contributions alone | 전체(new defaults) |
|---|---|---|
| medium N 40000, K 64 | 0.58 s → 0.28 s (2.07×) | 1.47 s → 1.19 s (−19%) |
| wide N 20000, K 256 | 1.16 s → 0.60 s (1.93×) | 3.32 s → 2.78 s (−16%) |

파일: `bench_before.txt`, `bench_after.txt`(exp_new_defaults.py, 3회 중앙값), `snapshot_compare_all_candidates.txt`(snap.py compare), `snap.py`, `hp.py`(50자리 기준 비교).
