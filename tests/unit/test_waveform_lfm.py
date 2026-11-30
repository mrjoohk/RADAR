"""UF-04-01 make_lfm_waveform (REQ-002)."""
import numpy as np
import pytest

from radarsim.constants import BANDSET
from radarsim.errors import SignalError
from radarsim.signal.waveform import make_lfm_waveform
from radarsim.types import ReceiverFilterSpec


def test_instantaneous_frequency_linear_within_0p01B():
    B, tp, fs = 80e6, 10e-6, 96e6
    wf = make_lfm_waveform(B, tp, fs)
    ph = np.unwrap(np.angle(wf.replica))
    finst = np.diff(ph) * fs / (2 * np.pi)
    t = (np.arange(finst.size) + 0.5 - (wf.n_rep - 1) / 2) / fs
    coef = np.polyfit(t, finst, 1)
    assert np.max(np.abs(finst - np.polyval(coef, t))) <= 0.01 * B
    assert coef[0] == pytest.approx(B / tp, rel=1e-3)
    assert finst[0] == pytest.approx(-B / 2, abs=0.01 * B) and finst[-1] == pytest.approx(B / 2, abs=0.01 * B)


def test_autocorrelation_width_and_energy():
    for _band, (fc, B) in BANDSET.items():
        fs = 1.2 * B
        for tp in (2e-6, 10e-6, 40e-6):
            wf = make_lfm_waveform(B, tp, fs)
            r = wf.replica
            n = r.size
            nfft = 2 * n
            ac = np.fft.ifft(np.abs(np.fft.fft(r, nfft)) ** 2)
            up = 64
            A = np.fft.fft(ac)
            big = np.zeros(nfft * up, complex)
            big[:nfft // 2] = A[:nfft // 2]
            big[-nfft // 2:] = A[-nfft // 2:]
            p = np.abs(np.fft.ifft(big)) ** 2
            p /= p[0]
            i = int(np.argmax(p < 0.5))
            width = 2 * (i - 1 + (0.5 - p[i - 1]) / (p[i] - p[i - 1])) / (fs * up)
            assert abs(width - 0.886 / B) / (0.886 / B) <= 0.02, (B, tp)
            energy = np.sum(np.abs(r) ** 2) / fs
            assert abs(energy - n / fs) / (n / fs) <= 1e-3
            assert abs(n / fs - tp) <= 1 / fs


def test_evaluate_matches_replica_at_sample_times():
    wf = make_lfm_waveform(300e6, 2e-6, 360e6)
    t = (np.arange(wf.n_rep) - (wf.n_rep - 1) / 2) / 360e6
    assert np.array_equal(wf.evaluate(t), wf.replica)
    edge = wf.evaluate(np.array([1e-6, -1e-6, 1.0000001e-6]))
    assert abs(edge[0]) == pytest.approx(1.0) and abs(edge[1]) == pytest.approx(1.0) and edge[2] == 0
    with pytest.raises(SignalError):
        wf.evaluate(np.array([np.nan]))
    with pytest.raises(SignalError):
        make_lfm_waveform(80e6, 1e-9, 96e6)  # replica too short


def test_spectrum_applies_receiver_filter():
    B, tp, fs = 300e6, 2e-6, 360e6
    n = 2048
    wf = make_lfm_waveform(B, tp, fs)
    S2 = wf.spectrum(n, oversample=2)
    f2 = np.fft.fftfreq(2 * n, 1 / (2 * fs))
    assert np.all(S2[np.abs(f2) >= fs / 2 * (1 - 1e-12)] == 0)
    inb = np.abs(f2) < fs / 2 * 0.999
    assert np.all(np.abs(S2[inb]) > 0)
    # inside the passband: (os f_s)·S(f)·exp(-j2πf D/f_s) with the closed-form S(f)
    d = (wf.n_rep - 1) / (2 * fs)
    ref = 2 * fs * wf.continuous_spectrum(f2[inb]) * np.exp(-2j * np.pi * f2[inb] * d)
    assert np.allclose(S2[inb], ref)
    # the band-limited spectrum agrees with the oversampled replica FFT (DFT convention check)
    t = (np.arange(64 * wf.n_rep) - (64 * wf.n_rep - 1) / 2) / (64 * fs)
    dense = wf.evaluate(t)
    S_dense = np.fft.fft(dense, 64 * n) * np.exp(2j * np.pi * np.fft.fftfreq(64 * n, 1 / (64 * fs))
                                                 * ((64 * wf.n_rep - 1) / (2 * 64 * fs) - d)) / 64.0
    f64 = np.fft.fftfreq(64 * n, 1 / (64 * fs))
    S1 = wf.spectrum(n)
    f1 = np.fft.fftfreq(n, 1 / fs)
    idx = np.round(f1 / (fs / n)).astype(int) % (64 * n)
    band = np.abs(f1) <= B / 2
    err = np.linalg.norm(S1[band] - S_dense[idx][band]) / np.linalg.norm(S1[band])
    assert err < 1e-2 and np.allclose(f64[idx], f1)
    rc = make_lfm_waveform(B, tp, fs, ReceiverFilterSpec("raised_cosine", 0.1))
    Sr = rc.spectrum(n, oversample=2)
    mid = np.argmin(np.abs(f2 - 0.5 * (0.9 * fs / 2 + fs / 2)))
    assert abs(Sr[mid]) == pytest.approx(0.5 * abs(S2[mid]), rel=0.05)
    assert np.allclose(Sr[np.abs(f2) <= 0.9 * fs / 2], S2[np.abs(f2) <= 0.9 * fs / 2])
