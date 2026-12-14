"""UF-03-23 bistatic_spm (REQ-034, P1-A22)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evidence_pack" / "p1_raytracing" / "source_check" / "scripts"))

from radarsim.scattering import bistatic_spm, channel_response  # noqa: E402
from radarsim.scattering.bistatic import spectrum  # noqa: E402
from radarsim.types import MaterialRecord, ScatteringSpec  # noqa: E402

K = 2 * np.pi * 9.65e9 / 299792458.0
SPM = ScatteringSpec("spm", 1e-3, 1e-2, "gaussian")
EXPO = ScatteringSpec("spm", 1e-3, 1e-2, "exponential")
SOIL = MaterialRecord("user", 9.04 - 2.61j, False, "user")
PEC = MaterialRecord("metal", None, True, "pec")
rng = np.random.default_rng(7)


def _unit(a):
    return a / np.linalg.norm(a, axis=-1, keepdims=True)


def _dirs(n, m):
    """m random (k_in, k_out) pairs on the front side of the plane with normal n."""
    a, b = _unit(rng.normal(size=(m, 3))), _unit(rng.normal(size=(m, 3)))
    a *= -np.sign(a @ n)[:, None]
    b *= np.sign(b @ n)[:, None]
    return a, b


def test_backscatter_limit_matches_p12_channel_response():
    """k_out = -k_in reproduces the complex P1-2 channel amplitudes in the radar basis, for both spectra (1e-7: the
    P1-2 code carries sqrt(1 - |rho|^2) ~ 1.5e-8 of rounding)."""
    for spec in (SPM, EXPO):
        for mat in (SOIL, PEC):
            for _ in range(20):
                n = _unit(np.array([rng.uniform(-.4, .4), rng.uniform(-.2, .5), 1.0]))
                los = _unit(np.array([rng.uniform(-.05, .05), 1.0, 1.0]))[None]
                k = -los
                f, (hi, vi, hs, vs) = bistatic_spm(spec, mat, K, n, k, los)
                h = _unit(np.cross([0, 0, 1.0], k))
                e = {"H": h[0], "V": np.cross(h, k)[0]}
                ref = abs(f[0, 0, 0]) + abs(f[0, 1, 1])
                for ch in ("HH", "HV", "VH", "VV"):
                    q = e[ch[1]]
                    out = hs[0] * (f[0, 0] @ [hi[0] @ q, vi[0] @ q]) + vs[0] * (f[0, 1] @ [hi[0] @ q, vi[0] @ q])
                    s, p = channel_response(ch, spec, mat, K, n, los, np.ones(1), np.zeros(1), np.zeros((1, 2)))
                    assert abs(e[ch[0]] @ out - np.sqrt(s[0]) * np.exp(1j * p[0])) <= 1e-7 * ref


def test_reciprocity_of_bistatic_amplitudes():
    """|f_pq(k_in -> k_out)| = |f_qp(-k_out -> -k_in)|."""
    n = _unit(np.array([0.2, 0.1, 1.0]))
    ki, ko = _dirs(n, 200)
    a, _ = bistatic_spm(SPM, SOIL, K, n, ki, ko)
    b, _ = bistatic_spm(SPM, SOIL, K, n, -ko, -ki)
    np.testing.assert_allclose(np.abs(a), np.abs(np.transpose(b, (0, 2, 1))), rtol=1e-9, atol=1e-15)


def test_matches_maxwell_perturbation_solution():
    """The amplitudes equal the first-order Maxwell boundary-value solution (independent linear solve)."""
    from bistatic_spm_check import first
    for _ in range(50):
        ti, ts = rng.uniform(.1, 1.2, 2)
        ph, e = rng.uniform(-3, 3), complex(rng.uniform(2, 20), -rng.uniform(0, 8))
        Ki = np.sin(ti) * np.array([1.0, 0.0])
        Ks = np.sin(ts) * np.array([np.cos(ph), np.sin(ph)])
        M = np.array([first(Ki, Ks, e, p) for p in "hv"]).T            # unit height, k = 1
        ki = np.array([[*Ki, -np.cos(ti)]])
        ko = np.array([[*Ks, np.cos(ts)]])
        f, _ = bistatic_spm(ScatteringSpec("spm", 1e-3, 1e-2, "gaussian"), MaterialRecord("user", e, False, "user"), 1.0,
                            np.array([0, 0, 1.0]), ki, ko)
        g = np.sqrt(16 * np.pi * np.cos(ti) ** 2 * np.cos(ts) ** 2 * spectrum(SPM, np.linalg.norm(Ks - Ki)))
        # M = -1j * 2 cos(ti) * alpha, f = -g alpha
        np.testing.assert_allclose(f[0] / -g, M / (-1j * 2 * np.cos(ti)), rtol=1e-9, atol=1e-12)


def test_pec_limit_matches_large_epsilon():
    """The perfect-conductor branch is the limit of a very large permittivity."""
    n = np.array([0, 0, 1.0])
    ki, ko = _dirs(n, 50)
    keep = (np.abs(ki[:, 2]) > .2) & (ko[:, 2] > .2)
    a, _ = bistatic_spm(SPM, PEC, K, n, ki[keep], ko[keep])
    b, _ = bistatic_spm(SPM, MaterialRecord("user", 1e14 + 0j, False, "user"), K, n, ki[keep], ko[keep])
    np.testing.assert_allclose(a, b, rtol=1e-5, atol=1e-9 * np.abs(a).max())


def test_spectrum_integral_equals_height_variance():
    """The 2-D spectrum integrates to the height variance; shadowed pairs scatter nothing."""
    for spec, qmax in ((SPM, 5e3), (EXPO, 5e6)):
        q = np.concatenate([np.linspace(0, 1e3, 200001), np.geomspace(1e3, qmax, 400001)[1:]])
        v = 2 * np.pi * q * spectrum(spec, q)
        assert abs(np.trapezoid(v, q) / 1e-6 - 1) < 1e-3
    f, _ = bistatic_spm(SPM, SOIL, K, np.array([0, 0, 1.0]), np.array([[0.6, 0, 0.8]]), np.array([[0, 0.6, 0.8]]))
    assert np.all(f == 0)
