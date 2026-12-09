"""UF-03-18 canonical_scattering and UF-08-29 pauli_components (REQ-029, P1-A15)."""
import math

import numpy as np
import pytest

from radarsim.errors import EvaluationError, SceneError
from radarsim.evaluation.polarimetry import pauli_components
from radarsim.scattering.smatrix import canonical_scattering

CH = ("HH", "HV", "VH", "VV")


# ---------------------------------------------------------------- UF-03-18
def test_canonical_bsa_matrices():
    for shape in ("plate", "trihedral", "sphere"):
        s, g, p = canonical_scattering({"kind": "canonical", "shape": shape}, "HH")
        assert np.array_equal(s, np.eye(2, dtype=complex)) and g == 1.0 and p == 0.0
        assert canonical_scattering({"kind": "canonical", "shape": shape}, "HV")[1] == 0.0
    s, _, _ = canonical_scattering({"kind": "canonical", "shape": "dihedral"}, "HH")
    assert np.array_equal(s, np.diag([1.0, -1.0]).astype(complex))
    assert canonical_scattering({"kind": "canonical", "shape": "dihedral"}, "VV")[2] == pytest.approx(math.pi)
    s, _, _ = canonical_scattering({"kind": "canonical", "shape": "dihedral", "orientation_deg": 30.0}, "HH")
    c, sn = math.cos(math.radians(60)), math.sin(math.radians(60))
    assert np.allclose(s, [[c, sn], [sn, -c]], atol=1e-15) and s[0, 1] == s[1, 0]
    s, g, p = canonical_scattering({"kind": "point"}, "VV")
    assert np.array_equal(s, np.eye(2, dtype=complex)) and g == 1.0 and p == 0.0


def test_dihedral_22p5deg_equal_hh_and_hv_magnitude():
    t = {"kind": "canonical", "shape": "dihedral", "orientation_deg": 22.5}
    g_hh = canonical_scattering(t, "HH")[1]
    g_hv = canonical_scattering(t, "HV")[1]
    assert 10 * math.log10(g_hv / g_hh) == pytest.approx(0.0, abs=1e-12)
    assert canonical_scattering(t, "VH")[1] == g_hv


def test_point_matrix_channel_gain_and_phase():
    t = {"kind": "point", "scattering_matrix": [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.5], [-0.5, 0.0]]]}
    want = {"HH": (1.0, 0.0), "HV": (0.25, math.pi / 2), "VH": (0.25, math.pi / 2), "VV": (0.25, math.pi)}
    for ch in CH:
        s, g, p = canonical_scattering(t, ch)
        assert g == pytest.approx(want[ch][0], rel=1e-15) and p == pytest.approx(want[ch][1], abs=1e-15)
        assert s.dtype == np.complex128 and s.shape == (2, 2)


def test_zero_element_gives_zero_gain_and_zero_phase():
    s, g, p = canonical_scattering({"kind": "canonical", "shape": "trihedral"}, "HV")
    assert g == 0.0 and p == 0.0
    s, g, p = canonical_scattering({"kind": "canonical", "shape": "dihedral", "orientation_deg": 0.0}, "VH")
    assert g == 0.0 and p == 0.0


def test_canonical_scattering_rejects_invalid_inputs():
    nonrec = {"kind": "point", "scattering_matrix": [[[1, 0], [0, 0.5]], [[0, 0.4], [-0.5, 0]]]}
    with pytest.raises(SceneError, match="invalid scattering matrix"):
        canonical_scattering(nonrec, "HH")
    with pytest.raises(SceneError, match="invalid scattering matrix"):
        canonical_scattering({"kind": "point", "scattering_matrix": [[[0, 0], [0, 0]], [[0, 0], [0, 0]]]}, "HH")
    with pytest.raises(SceneError, match="orientation only for dihedral"):
        canonical_scattering({"kind": "canonical", "shape": "trihedral", "orientation_deg": 10.0}, "HH")
    with pytest.raises(SceneError, match="unknown polarization channel"):
        canonical_scattering({"kind": "canonical", "shape": "plate"}, "RR")


# ---------------------------------------------------------------- UF-08-29
def test_pauli_components_trihedral_dihedral_and_cross():
    hh = np.array([1.0, 1.0, 0.3 + 0.1j], dtype=np.complex64)
    hv = np.array([0.0, 0.0, 0.2j], dtype=np.complex64)
    vv = np.array([1.0, -1.0, 0.1], dtype=np.complex64)
    odd, even, cross = pauli_components(hh, hv, vv)
    assert odd.dtype == np.float64
    assert even[0] == 0.0 and odd[0] == 4.0       # trihedral: s_hh = s_vv
    assert odd[1] == 0.0 and even[1] == 4.0       # dihedral psi = 0
    assert cross[2] == pytest.approx(4 * 0.04, rel=1e-6)
    assert odd[2] == pytest.approx(abs(complex(0.4, 0.1)) ** 2, rel=1e-6)
    e = pauli_components(np.array([], complex), np.array([], complex), np.array([], complex))
    assert all(x.shape == (0,) for x in e)


def test_pauli_components_reject_length_mismatch():
    with pytest.raises(EvaluationError, match="input mismatch"):
        pauli_components(np.ones(2, complex), np.ones(3, complex), np.ones(2, complex))
    with pytest.raises(EvaluationError, match="input mismatch"):
        pauli_components(np.array([np.inf + 0j]), np.ones(1, complex), np.ones(1, complex))


# ---------------------------------------------------------------- UF-03-02, UF-03-05 (P1-2 revisions)
def _scene(targets, channel):
    from radarsim.scenarios import geom0_config
    from radarsim.testing import run_chain
    cfg = geom0_config("X", targets=targets, extra={"platform": {"n_pulses": 24}})
    if channel is not None:
        cfg["radar"]["polarization"] = channel
    return run_chain(cfg, "scene")["sc"]


def test_point_targets_record_matrix_and_channel():
    t = [{"id": "tri", "kind": "canonical", "shape": "trihedral", "position_m": [0.0, 0.0, 0.0], "dims_m": [1.0]},
         {"id": "dih", "kind": "canonical", "shape": "dihedral", "position_m": [0.0, 10.0, 0.0], "dims_m": [1.0, 1.0],
          "orientation_deg": 22.5},
         {"id": "p", "kind": "point", "position_m": [5.0, 0.0, 0.0], "sigma_m2": 3.0,
          "scattering_matrix": [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.5], [-0.5, 0.0]]]}]
    base = _scene([t[0]], None)
    assert base.targets[0].scattering_matrix is None and base.targets[0].channel is None
    hv = _scene(t, "HV")
    rcs = base.sigma_m2[0]
    tri, dih, p = hv.targets
    assert all(r.channel == "HV" for r in hv.targets)
    assert np.array_equal(tri.scattering_matrix, np.eye(2)) and hv.sigma_m2[tri.index][0] == 0.0
    assert hv.phase0_rad[tri.index][0] == 0.0
    c, s = np.cos(np.radians(45.0)), np.sin(np.radians(45.0))
    assert np.allclose(dih.scattering_matrix, [[c, s], [s, -c]], atol=1e-15)
    assert hv.sigma_m2[p.index][0] == pytest.approx(3.0 * 0.25, rel=1e-15)
    assert hv.phase0_rad[p.index][0] == pytest.approx(np.pi / 2, abs=1e-15)
    hh = _scene([t[0]], "HH")
    assert hh.sigma_m2[0] == rcs and hh.phase0_rad[0] == base.phase0_rad[0]
    # recorded in the scene truth summary as [re, im]
    assert p.summary()["scattering_matrix"] == [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.5], [-0.5, 0.0]]]


def test_assemble_applies_gain_and_phase_after_microstructure():
    t = [{"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 4.0,
          "microstructure": {"m": 4, "size_m": [0.05, 0.05, 0.05]},
          "scattering_matrix": [[[1.0, 0.0], [0.0, 0.5]], [[0.0, 0.5], [-0.5, 0.0]]]}]
    hh = _scene(t, "HH")
    vv = _scene(t, "VV")
    assert hh.n == vv.n == 4
    assert np.array_equal(hh.pos_m, vv.pos_m)
    assert np.allclose(hh.sigma_m2, 1.0, rtol=1e-15)                       # sigma / m, gain 1
    assert np.allclose(vv.sigma_m2, 0.25, rtol=1e-15)                      # sigma / m * |S_vv|^2
    # the micro-point phases (drawn by the microstructure) are shifted by arg S_vv = pi after the split
    assert np.allclose(np.mod(vv.phase0_rad - hh.phase0_rad, 2 * np.pi), np.pi, atol=1e-12)
    assert len(set(np.round(hh.phase0_rad, 12))) == 4
