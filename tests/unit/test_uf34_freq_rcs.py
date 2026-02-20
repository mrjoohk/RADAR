"""Unit tests for UF-34: Frequency-Dependent RCS."""
import numpy as np
import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from sar_imaging.uf.uf34_freq_rcs import (
    apply_freq_rcs, compute_freq_rcs_scaling, MATERIAL_FREQ_RESPONSE, F_REF,
)
from sar_imaging.data_contracts import Scatterers


def _make_scatterers(n=10):
    return Scatterers(
        sx=np.zeros(n, dtype=np.float32),
        sy=np.zeros(n, dtype=np.float32),
        sz=np.zeros(n, dtype=np.float32),
        s_rcs=np.ones(n, dtype=np.float32),
    )


def test_freq_rcs_no_material_map():
    """Without material map, RCS should be unchanged."""
    scat = _make_scatterers(10)
    result = apply_freq_rcs(scat, fc_hz=15e9)
    np.testing.assert_array_equal(result.s_rcs, scat.s_rcs)


def test_freq_rcs_concrete_is_unity():
    """Concrete material should have unity scaling at any frequency."""
    scale = compute_freq_rcs_scaling(15e9, 'concrete')
    assert scale == 1.0


def test_freq_rcs_metal_increases_with_freq():
    """Metal RCS should increase with frequency."""
    scale_low = compute_freq_rcs_scaling(5e9, 'metal')
    scale_high = compute_freq_rcs_scaling(15e9, 'metal')
    assert scale_high > scale_low, "Metal RCS should increase with frequency"


def test_freq_rcs_vegetation_decreases_with_freq():
    """Vegetation RCS should decrease with frequency."""
    scale_low = compute_freq_rcs_scaling(5e9, 'vegetation')
    scale_high = compute_freq_rcs_scaling(15e9, 'vegetation')
    assert scale_high < scale_low, "Vegetation RCS should decrease with frequency"


def test_freq_rcs_reference_freq_is_unity():
    """At reference frequency, all materials should scale to ~1.0."""
    for material in MATERIAL_FREQ_RESPONSE:
        scale = compute_freq_rcs_scaling(F_REF, material)
        np.testing.assert_allclose(scale, 1.0, atol=1e-6,
                                    err_msg=f"{material} at f_ref should be 1.0")


def test_freq_rcs_apply_with_material_map():
    """apply_freq_rcs should scale RCS per material type."""
    scat = _make_scatterers(4)
    material_map = np.array([0, 1, 2, 3], dtype=np.int32)  # metal, concrete, veg, water
    fc = 15e9
    result = apply_freq_rcs(scat, fc_hz=fc, material_map=material_map)
    # Concrete (idx 1) should be unchanged
    assert result.s_rcs[1] == 1.0
    # Metal (idx 0) should be > 1 at higher freq
    assert result.s_rcs[0] > 1.0


def test_freq_rcs_unknown_material_raises():
    """Unknown material name should raise ValueError."""
    with pytest.raises(ValueError, match="Unknown material"):
        compute_freq_rcs_scaling(10e9, 'unknown_material')
