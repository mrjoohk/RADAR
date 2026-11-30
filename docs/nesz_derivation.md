# NESZ 독립 예측식 유도 (UF-08-03)

코드: `src/radarsim/evaluation/oracles.py::predict_nesz`. 이 코드는 IF-04/05/06 모듈을 import하지 않습니다.

## 식

```
NESZ = 4 (4π)³ R³ v k T0 F L B sinθ / (Pt ⟨G²⟩_w λ³ c tp PRF)
```

- R, θ: 화소의 최근접 경사거리와 그 시점의 입사각
- v: 플랫폼 속도
- ⟨G²⟩_w: 처리 개구 안에서 방위 가중 w_k²로 평균한 단방향 이득의 제곱
  - 안테나 패턴 테이퍼와 처리 개구 비율(Ψ/θ_az)을 함께 반영합니다.
- B: 대역폭, tp: 펄스 폭, PRF: 펄스 반복 주파수

## 유도

1. 원시 잡음 전력은 N0 = k·T0·F·f_s(표본당)입니다.
2. σ⁰ 규약에서 측정 NESZ는 잡음만 있는 화소의 E|slc|²/K_g입니다.
   - 잡음 분산: N0 · noise_gain · Σ_k w_k², noise_gain = Σ|S_rx|²W²/n_fft
   - K_g: `docs/calibration_derivation.md`의 식
3. LFM의 대역 내 스펙트럼이 평탄하다고 근사합니다: |S_rx|² ≈ f_s²·tp/B.
   - 그러면 noise_gain ≈ f_s·tp·⟨W²⟩이고, ∫G²/(f_c + f) df ≈ f_s² tp² ⟨W²⟩/(B f_c)입니다.
4. 두 식의 비를 취하면 윈도우 항 ⟨W²⟩가 지워집니다.
   - 방위 가중 w_k도 신호와 잡음에 같은 Σw² 꼴로 들어가므로 ⟨G²⟩_w만 남습니다.
   - 즉 적분 에너지 기반 σ⁰ 보정에서는 거리·방위 윈도우의 SNR 손실이 신호와 잡음에 똑같이 작용해 상쇄됩니다. 윈도우 보정 인자는 1입니다.
5. 브로드사이드에서 Δψ = v/(PRF·R·sinθ)를 대입하고, f_c/c = 1/λ를 쓰면 위 식이 나옵니다.

## 설계 문서와 다른 점

uf.md UF-08-03에는 식이 `2(4π)³R³ v k T0 F L sinθ / (Pt G² λ³ c tp PRF)`로 적혀 있습니다. 이 식은 두 가지 이유로 고쳤습니다.

- 차원이 맞지 않습니다. 대역폭 B가 빠져 결과가 시간(s) 차원이 됩니다.
- 계수가 다릅니다. 이 구현의 해상도 정의(δ_rg = c/(2B sinθ), δ_az = λ/(2Ψ))에서는 계수가 4입니다.

설계에 적힌 "윈도우 SNR 손실 보정"은 위 4단계의 이유로 1이 됩니다.

## 검증

- `tests/integration/test_noise_nesz_integration.py`: C 대역, 측정값과 예측값의 차이 ≤ 0.5 dB
- `tests/e2e/test_nesz_bandset_e2e.py`: 전 대역, Pt를 10배로 올리면 −10 ± 0.3 dB
- 사전 점검(L 대역, Pt 100 W): 측정 −59.33 dB, 예측 −59.25 dB
