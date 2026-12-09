"""UF-08-04 make_fpn_maps, UF-08-05 photon_detector (IR:REQ-010)."""
from __future__ import annotations

import numpy as np
import pytest

from irsim.errors import ConfigError, IrRunLog, SensorError
from irsim.sensor.detector import make_fpn_maps, photon_detector

PITCH, FF = 15e-6, 0.9


def test_fpn_maps_statistics_and_determinism():
    a, da = make_fpn_maps(0.02, 1000.0, 0.001, 200, 300, np.random.default_rng(7))
    b, db = make_fpn_maps(0.02, 1000.0, 0.001, 200, 300, np.random.default_rng(7))
    assert np.array_equal(a.gain, b.gain) and np.array_equal(a.offset, b.offset) and np.array_equal(da, db)
    assert abs(a.gain.std() - 0.02) < 0.001 and abs(a.gain.mean() - 1.0) < 0.001
    assert abs(a.offset.std() - 1000.0) < 20 and da.sum() == 60
    c, _ = make_fpn_maps(0.02, 1000.0, 0.001, 200, 301, np.random.default_rng(7))
    assert c.gain.shape == (200, 301) and not np.array_equal(c.gain[:, :300], a.gain)
    z, dz = make_fpn_maps(0.0, 0.0, 0.0, 4, 5, np.random.default_rng(7))
    assert np.all(z.gain == 1.0) and np.all(z.offset == 0.0) and dz.sum() == 0
    # zero terms draw nothing: the next draw of the generator is unchanged
    g1, g2 = np.random.default_rng(3), np.random.default_rng(3)
    make_fpn_maps(0.0, 0.0, 0.0, 4, 5, g1)
    assert g1.random() == g2.random()
    big, _ = make_fpn_maps(5.0, 0.0, 0.0, 50, 50, np.random.default_rng(1))
    assert big.gain.min() >= 0.0 and big.gain.max() <= 2.0
    with pytest.raises(ConfigError) as ei:
        make_fpn_maps(0.0, 0.0, 0.2, 4, 4, np.random.default_rng(0))
    assert ei.value.violated_rule == "out_of_range"


def _irr_for_electrons(n_e, t_int):
    return n_e / (FF * PITCH ** 2 * t_int)


def test_photon_mean_variance_and_quantization():
    ny, nx, t = 400, 400, 2e-3
    fpn, dead = make_fpn_maps(0.0, 0.0, 0.0, ny, nx, np.random.default_rng(0))
    irr = np.full((ny, nx), _irr_for_electrons(3.5e5, t))
    well, bits, read, dark = 7e6, 14, 400.0, 1e6
    out = photon_detector(irr, t, well, read, dark, bits, PITCH, FF, fpn, dead, np.random.default_rng(5))
    assert np.allclose(out.signal_ideal, 3.5e5, rtol=1e-12)
    q = well / (2 ** bits - 1)
    e = out.dn.astype(float) * q
    mu = 3.5e5 + dark * t
    assert abs(e.mean() / mu - 1.0) < 1e-3
    var_expected = mu + read ** 2 + q ** 2 / 12
    assert abs(e.var() / var_expected - 1.0) < 0.02
    assert out.dn.dtype == np.uint16 and out.saturated.sum() == 0
    # same generator state → identical frame
    again = photon_detector(irr, t, well, read, dark, bits, PITCH, FF, fpn, dead, np.random.default_rng(5))
    assert np.array_equal(again.dn, out.dn)
    with pytest.raises(SensorError) as ei:
        photon_detector(-irr, t, well, read, dark, bits, PITCH, FF, fpn, dead, np.random.default_rng(5))
    assert ei.value.code == "negative_irradiance"
    huge = photon_detector(np.full((2, 2), _irr_for_electrons(1e13, t)), t, 1e14, 0.0, 0.0, 16, PITCH, FF,
                           make_fpn_maps(0, 0, 0, 2, 2, np.random.default_rng(0))[0], np.zeros((2, 2), np.uint8),
                           np.random.default_rng(2))
    assert huge.diag["poisson_normal_approx"] == 4


def test_saturation_and_dead_pixels():
    ny, nx, t = 20, 30, 2e-3
    fpn, dead = make_fpn_maps(0.0, 0.0, 0.05, ny, nx, np.random.default_rng(4))
    irr = np.full((ny, nx), _irr_for_electrons(1e5, t))
    irr[5, 5] = _irr_for_electrons(2e7, t)                              # far over the well
    if dead[5, 5]:
        dead[5, 5] = 0
    log = IrRunLog()
    out = photon_detector(irr, t, 7e6, 400.0, 1e6, 14, PITCH, FF, fpn, dead, np.random.default_rng(1), log)
    assert out.dn[5, 5] == 2 ** 14 - 1 and out.saturated[5, 5] == 1
    assert np.all(out.dn[dead == 1] == 0) and np.all(out.saturated[dead == 1] == 0)
    assert dead.sum() == 30 and log.codes() == ["PIXELS_SATURATED"]
