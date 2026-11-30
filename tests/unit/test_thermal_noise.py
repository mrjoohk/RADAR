"""UF-04-11 add_thermal_noise (REQ-004)."""
import numpy as np
import pytest
from scipy import stats

from radarsim.constants import K_BOLTZMANN, T0_K
from radarsim.errors import SignalError
from radarsim.runner import make_rng_streams
from radarsim.signal.noise import ThermalNoise, add_thermal_noise


def test_noise_power_within_0p05db():
    _, rng = make_rng_streams(1)
    z = np.zeros((1000, 1000), np.complex64)
    out, p = add_thermal_noise(z, "raw", 3.0, 96e6, rng, True)
    expect = K_BOLTZMANN * T0_K * 10 ** 0.3 * 96e6
    assert p == pytest.approx(expect, rel=1e-12)
    meas = np.mean(np.abs(out.astype(np.complex128)) ** 2)
    assert abs(10 * np.log10(meas / expect)) <= 0.05
    rho = np.corrcoef(out.real.ravel(), out.imag.ravel())[0, 1]
    assert abs(rho) <= 0.01 and out.dtype == np.complex64


def test_noise_circular_gaussian_ks():
    _, rng = make_rng_streams(1)
    out, p = add_thermal_noise(np.zeros((1000, 1000), np.complex64), "raw", 3.0, 96e6, rng, True)  # REQ-004 case
    sd = np.sqrt(p / 2)
    x = out.real.ravel().astype(np.float64) / sd
    y = out.imag.ravel().astype(np.float64) / sd
    assert stats.kstest(x, "norm").pvalue >= 0.05 and stats.kstest(y, "norm").pvalue >= 0.05


def test_noise_disabled_byte_identical():
    base = (np.arange(64, dtype=np.float32).reshape(4, 16) * (1 + 1j)).astype(np.complex64)
    _, r1 = make_rng_streams(9)
    _, r2 = make_rng_streams(9)
    a, _ = add_thermal_noise(base, "raw", 3.0, 96e6, r1, True)
    b, _ = add_thermal_noise(base, "raw", 3.0, 96e6, r2, True)
    assert a.tobytes() == b.tobytes()
    _, r3 = make_rng_streams(9)
    st = r3.bit_generator.state
    c, p = add_thermal_noise(base, "raw", 3.0, 96e6, r3, False)
    assert c.tobytes() == base.tobytes() and p == 0.0 and r3.bit_generator.state == st
    tn = ThermalNoise("raw", 3.0, 96e6, make_rng_streams(9)[1], True)
    tn.add(base[:2], 0)
    with pytest.raises(SignalError) as ei:
        tn.add(base[2:], 3)  # skips pulse 2
    assert "out of order" in ei.value.detail
    with pytest.raises(SignalError):
        ThermalNoise("rc", 3.0, 96e6, r3, True, None)


def test_rc_noise_matches_compressed_white_noise_stats():
    from radarsim.signal.waveform import make_lfm_waveform
    from radarsim import windows as win
    from radarsim.types import WindowSpec
    wf = make_lfm_waveform(80e6, 2e-6, 96e6)
    n_fft = 1024
    S = wf.spectrum(n_fft)
    W = win.band_window(WindowSpec("hamming"), 80e6, 96e6, n_fft)
    filt = np.conj(S) * W
    noise_gain = np.sum(np.abs(S) ** 2 * W ** 2) / n_fft
    _, rng = make_rng_streams(3)
    blk = np.zeros((400, 600), np.complex128)
    out, p = add_thermal_noise(blk, "rc", 3.0, 96e6, rng, True, filt)
    meas = np.mean(np.abs(out) ** 2)
    assert abs(10 * np.log10(meas / (p * noise_gain))) <= 0.1
    # same statistics as compressing white raw noise through the truth matched filter
    _, rng2 = make_rng_streams(4)
    white, _ = add_thermal_noise(np.zeros((400, n_fft), np.complex128), "raw", 3.0, 96e6, rng2, True)
    comp = np.fft.ifft(np.fft.fft(white, axis=1) * filt, axis=1)
    assert abs(10 * np.log10(np.mean(np.abs(comp) ** 2) / meas)) <= 0.1
