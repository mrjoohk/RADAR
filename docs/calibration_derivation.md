# 방사 보정 지도 K_g 유도 (UF-06-02)

코드: `src/radarsim/calibration/calibrate.py`. 규약은 uf.md IF-06 머리말과 같습니다.

## 정의

- K_g(x): 화소 x에 놓인 σ = 1 m² 점표적의 영상 적분 에너지 ∫|slc|² dA (지상 격자 면적).
- 분포 표적은 E|slc|² = σ⁰·K_g입니다. 따라서 σ⁰ = |slc|²/K_g, β⁰ = σ⁰/sinθ_i, cal_map = K_g·sinθ_i입니다.

## 유도

1. 펄스 k의 거리 압축 응답(단위 진폭 에코)은 r(t) = ∫ G(f) e^{j2πft} df입니다.
   - G(f)는 `RangeGain.spectrum_density`입니다. truth 모드에서는 |S_rx(f)|²·W(f)/f_s, fast 모드에서는 G_c·W(f)입니다.
2. 화소 x에서 BP는 위상을 보상해 더합니다.
   - x' 위치 산란체의 기여는 w_k·A_k·r(Δτ)·e^{j2πf_cΔτ}입니다.
   - Δτ = 2û_k·(x' − x)/c이고, û_k는 산란체에서 레이더로 향하는 단위벡터입니다.
3. 이 기여는 지상 평면파의 합으로 쓸 수 있습니다.
   - 진폭은 w_k A_k G(f) df이고, 파수는 k = 2π(f_c + f)·2û_{h,k}/c입니다.
   - 펄스마다 k-공간의 한 반직선을 채우고, 반직선 사이 각 간격은 Δψ_k입니다(ψ: 수평 시선의 방위각).
4. 펄스와 주파수 표본을 연속 밀도로 바꾼 뒤 Parseval을 적용합니다. 극좌표 면적요소는 k_r dk_r dψ입니다.

   ```
   K_g(x) = Σ_k  w_k² P_k c² / (4 sin²θ_k Δψ_k) · ∫ G(f)² |H_i(f)|² / (f_c + f) df
   ```

   - P_k = A_k² = Pt·G_k²·λ²/((4π)³·R_k⁴·L)는 단위 σ의 수신 전력입니다.
   - sinθ_k = |û_{h,k}|입니다.
   - H_i는 BP 거리 보간기(창 sinc)의 주파수 응답이며, 분수 위치에 대해 평균한 값을 씁니다.
5. 검산: uniform 윈도우, 일정 진폭, 펄스 N개라고 두면 위 식은 K_g = peak²·δ_rg·δ_az로 줄어듭니다.
   - peak = g·N·A, δ_rg = c/(2B sinθ), δ_az = λ/(2Ψ)입니다.
   - 이는 2D sinc² 적분과 같습니다.

## 계산 방법

- 결합점 격자(기본 32화소)에서 계산하고, log K_g를 이중 3차 스플라인으로 보간합니다.
- 결합점 중간점에서 보간 오차가 0.01 dB를 넘으면 간격을 절반으로 줄입니다. 4화소 간격에서도 넘으면 화소마다 직접 계산합니다.

## 검증

| 시험 | 결과 |
|---|---|
| 점표적 RCS (σ = 10 m²) | L/C/X 9.94–9.95 dBsm. ±16셀 칩 밖 sinc² 꼬리 때문에 −0.05 dB |
| σ⁰ = −10 dB 분포면 | 기준 ±0.5 dB (`tests/integration/test_slc_to_sigma0_integration.py`, `tests/e2e/test_radiometry_bandset_e2e.py`) |
| NESZ | 독립 예측(`docs/nesz_derivation.md`)과 0.1 dB 이내 |
