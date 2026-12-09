"""UF-01-04 build_spectral_grid (IR:REQ-001, REQ-008 Simpson weights)."""
from __future__ import annotations

import numpy as np
import pytest

from irsim.config.validate import build_spectral_grid, simpson_weights
from irsim.errors import ConfigError

PHOTON = {"kind": "photon", "qe": 0.8}
BOLO = {"kind": "bolometer", "absorptance": 0.9}


def test_band_label_grid_and_weights():
    for band_um, det, label in (((0.9e-6, 1.7e-6), PHOTON, "SW"), ((3.7e-6, 4.8e-6), PHOTON, "MW"),
                                ((8e-6, 12e-6), BOLO, "LW")):
        g, b = build_spectral_grid({"band_um": band_um, "n_lambda": 201}, det)
        assert b == label and g.n == 201
        assert g.lam_m[0] == band_um[0] and g.lam_m[-1] == band_um[1]
        assert np.allclose(np.diff(g.lam_m), (band_um[1] - band_um[0]) / 200, rtol=1e-9, atol=0)
        assert g.w_quad.sum() == pytest.approx(band_um[1] - band_um[0], rel=1e-14)
        d = (band_um[1] - band_um[0]) / 200
        assert g.w_quad[0] == pytest.approx(d / 3) and g.w_quad[1] == pytest.approx(4 * d / 3)
        assert g.w_quad[2] == pytest.approx(2 * d / 3) and g.w_quad[-1] == pytest.approx(d / 3)
        assert np.all(g.resp_rel == 1.0)
        if det is PHOTON:
            assert np.all(g.qe == 0.8) and g.absorptance is None
        else:
            assert np.all(g.absorptance == 0.9) and g.qe is None
    # Simpson integrates a cubic exactly
    g, _ = build_spectral_grid({"band_um": (8e-6, 12e-6), "n_lambda": 17}, BOLO)
    x = g.lam_m * 1e6
    assert np.sum(g.w_quad * 1e6 * x ** 3) == pytest.approx((12 ** 4 - 8 ** 4) / 4, rel=1e-13)
    with pytest.raises(ConfigError):
        simpson_weights(0.0, 1.0, 4)
    # a band straddling SW and MW is rejected (REQ-001 AC: 2.0–3.5 um)
    with pytest.raises(ConfigError) as ei:
        build_spectral_grid({"band_um": (2.0e-6, 3.5e-6), "n_lambda": 201}, PHOTON)
    assert ei.value.violated_rule == "band_out_of_range"
    with pytest.raises(ConfigError) as ei:
        build_spectral_grid({"band_um": (5.6e-6, 6.5e-6), "n_lambda": 201}, PHOTON)
    assert ei.value.violated_rule == "band_out_of_range"
    for L in (15, 202):
        with pytest.raises(ConfigError) as ei:
            build_spectral_grid({"band_um": (8e-6, 12e-6), "n_lambda": L}, BOLO)
        assert ei.value.violated_rule == "out_of_range"


def test_response_table_interpolation_and_rejections():
    resp = {"lambda_m": (3.0e-6, 3.5e-6, 4.5e-6, 5.0e-6), "value": (0.0, 2.0, 2.0, 0.0)}
    g, b = build_spectral_grid({"response": resp, "n_lambda": 21}, PHOTON)
    assert b == "MW" and g.lam_m[0] == 3.0e-6 and g.lam_m[-1] == 5.0e-6      # zero end points bound the band
    assert g.resp_rel.max() == 1.0 and g.resp_rel[0] == 0.0 and g.resp_rel[-1] == 0.0
    assert g.resp_rel[2] == pytest.approx(0.4) and g.lam_m[2] == pytest.approx(3.2e-6)
    qe_tab = {"lambda_m": (2.9e-6, 5.1e-6), "value": (0.5, 0.9)}
    g2, _ = build_spectral_grid({"response": resp, "n_lambda": 21}, {"kind": "photon", "qe_table": qe_tab})
    assert g2.qe[0] == pytest.approx(0.5 + 0.4 * 0.1 / 2.2)
    bad = [
        ({"lambda_m": (3.0e-6, 3.0e-6), "value": (1.0, 1.0)}, "invalid_response"),
        ({"lambda_m": (3.0e-6, 4.0e-6), "value": (0.0, 0.0)}, "invalid_response"),
        ({"lambda_m": (3.0e-6, 4.0e-6), "value": (1.0, -0.1)}, "invalid_response"),
        ({"lambda_m": (2.0e-6, 3.5e-6), "value": (1.0, 1.0)}, "band_out_of_range"),
    ]
    for r, rule in bad:
        with pytest.raises(ConfigError) as ei:
            build_spectral_grid({"response": r, "n_lambda": 21}, PHOTON)
        assert ei.value.violated_rule == rule
    with pytest.raises(ConfigError) as ei:
        build_spectral_grid({"band_um": (3.7e-6, 4.8e-6), "n_lambda": 21},
                            {"kind": "photon", "qe_table": {"lambda_m": (3.8e-6, 4.8e-6), "value": (1, 1)}})
    assert ei.value.violated_rule == "table_coverage"
    with pytest.raises(ConfigError) as ei:
        build_spectral_grid({"band_um": (3.7e-6, 4.8e-6), "n_lambda": 21},
                            {"kind": "photon", "qe_table": {"lambda_m": (3.0e-6, 5.0e-6), "value": (1, 1.2)}})
    assert ei.value.violated_rule == "out_of_range"
    with pytest.raises(ConfigError) as ei:
        build_spectral_grid({"band_um": (4.8e-6, 3.7e-6), "n_lambda": 21}, PHOTON)
    assert ei.value.violated_rule == "invalid_response"
