"""UF-05-03 upsample_rc, UF-05-06 interpolate_range."""
import numpy as np
import pytest

from radarsim.errors import ConfigError, ImagingError
from radarsim.imaging.interp import half_taps, interpolate_range, upsample_rc


def _bandlimited(n, fs, B, seed=0):
    rng = np.random.default_rng(seed)
    X = np.zeros(n, complex)
    f = np.fft.fftfreq(n, 1 / fs)
    band = np.abs(f) <= B / 2
    X[band] = rng.standard_normal(band.sum()) + 1j * rng.standard_normal(band.sum())
    return np.fft.ifft(X), X, f


def test_upsample_preserves_original_samples():
    for n in (101, 128, 1):
        x, _, _ = _bandlimited(max(n, 2), 1.0, 0.8)
        x = x[:n] if n == 1 else x
        up, (t0, fu, m) = upsample_rc(x[None, :], (5.0, 1.0, x.size), 8)
        assert m == 8 * x.size and fu == 8.0 and t0 == 5.0
        assert np.allclose(up[0, ::8], x, atol=1e-12 * np.abs(x).max())
    with pytest.raises(ImagingError):
        upsample_rc(np.zeros((1, 4)), (0, 1, 4), 4)


def test_upsample_bandlimited_tone_exact():
    n, fs = 200, 10.0
    k = 17
    t = np.arange(n) / fs
    tone = np.exp(2j * np.pi * (k * fs / n) * t)
    up, (_, fu, m) = upsample_rc(tone[None, :], (0.0, fs, n), 8)
    tu = np.arange(m) / fu
    assert np.allclose(up[0], np.exp(2j * np.pi * (k * fs / n) * tu), atol=1e-12)


def test_interp_error_below_minus50db_on_bandlimited_signal():
    fs, B = 1.2, 1.0
    x, X, f = _bandlimited(512, fs, B, 3)
    up, ax = upsample_rc(x[None, :], (0.0, fs, x.size), 8)
    rng = np.random.default_rng(5)
    q = rng.uniform(50 / fs, 450 / fs, 2000)
    vals = interpolate_range(up[0], ax, q, 1.0, B)
    exact = np.array([np.sum(X * np.exp(2j * np.pi * f * qq)) / x.size for qq in q])
    err = 10 * np.log10(np.sum(np.abs(vals - exact) ** 2) / np.sum(np.abs(exact) ** 2))
    assert err <= -50.0


def test_interp_support_defined_in_resolution_cells():
    # the same half-width in cells gives the same support in seconds whatever the sample rate
    for fs_up in (8 * 96e6, 16 * 96e6):
        h = half_taps(1.0, fs_up, 80e6)
        assert h == int(np.ceil(fs_up / 80e6))
        assert abs(h / fs_up - 1 / 80e6) <= 1 / fs_up
    assert half_taps(2.0, 8 * 96e6, 80e6) == int(np.ceil(2 * 8 * 96e6 / 80e6))
    for bad in (0.4, 9.0):
        with pytest.raises(ConfigError) as ei:
            half_taps(bad, 1e9, 1e8)
        assert (ei.value.key, ei.value.violated_rule) == ("processing.interp_half_width_cells", "out_of_range")


def test_interp_out_of_axis_zero():
    line = np.ones(100, complex)
    ax = (0.0, 10.0, 100)
    v = interpolate_range(line, ax, np.array([-5.0, 20.0, 5.0]), 1.0, 1.0)
    assert v[0] == 0 and v[1] == 0 and abs(v[2] - 1) < 1e-12
    edge = interpolate_range(line, ax, np.array([0.05]), 1.0, 1.0)[0]
    assert abs(edge - 1) > 1e-3  # taps beyond the axis count as zero signal (no renormalisation)
    with pytest.raises(ImagingError):
        interpolate_range(line, ax, np.array([np.nan]), 1.0, 1.0)


def test_kernel_table_matches_exact_kernel():
    """Tabulated Kaiser-sinc (radarsim.kernels) equals the closed-form kernel to < 1e-6 of its peak."""
    from radarsim.kernels import kaiser_sinc_exact, kernel_weights
    rng = np.random.default_rng(8)
    pos = rng.uniform(0, 1000, 5000)
    for taps, beta in ((32, 8.0), (20, 8.0), (64, 12.0)):
        idx, w = kernel_weights(pos, taps, beta)
        exact = kaiser_sinc_exact(idx - pos[:, None], taps / 2, beta)
        assert np.max(np.abs(w - exact)) <= 1e-6
