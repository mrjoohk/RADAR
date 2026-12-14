"""UF-08-31 shadow_interval, UF-08-33 reference_bistatic_spm, UF-08-34 predict_double_bounce and
UF-08-36 predict_mesh_rcs: independent predictions for P1-1 (REQ-032 ~ REQ-034).

Independence rule: nothing is imported from radarsim.raytracing, radarsim.scattering, radarsim.mesh, radarsim.scene or
radarsim.config. The bistatic SPM amplitudes come from a numerical solution of the first-order boundary conditions, not
from the closed form the chain uses.
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError
from ._physics import C as C0
from ._physics import window_on_band
from .surface_ref import _fresnel, reference_surface_backscatter

PEC_EPS = 1e10 + 0j                    # perfect conductor in the linear solve
GRAZING_COS = math.cos(math.radians(70.0))


# ------------------------------------------------------------------ UF-08-31
def shadow_interval(y_front: float, y_back: float, height_m: float, incidence_rad: float) -> dict:
    """Image intervals (ground-range axis, + towards the radar) of a box on flat ground:
    dark = (y_back - h tan(theta), y_front), layover = (y_front, y_front + h cot(theta))."""
    if not (height_m > 0.0 and 0.0 < incidence_rad < math.pi / 2 and y_back < y_front):
        raise EvaluationError("shadow", "invalid box geometry")
    t = math.tan(incidence_rad)
    return {"dark_m": (y_back - height_m * t, y_front), "layover_m": (y_front, y_front + height_m / t)}


# ------------------------------------------------------------------ UF-08-33
def _unit(a):
    return a / np.linalg.norm(a, axis=-1, keepdims=True)


def _hv(k, kk):
    """h = z x k / |.|, v = h x k / kk of complex wave vectors [n, 3] (local frame, z = surface normal)."""
    t = np.sqrt(k[:, 0] ** 2 + k[:, 1] ** 2 + 0j)
    h = np.stack([-k[:, 1], k[:, 0], np.zeros(len(k))], axis=1) / t[:, None]
    return h, np.cross(h, k) / kk


def _spm_fields(Ki: np.ndarray, Ks: np.ndarray, eps: complex) -> np.ndarray:
    """[n, 2, 2] first-order scattered amplitude (rows h_s, v_s; columns h_i, v_i) per unit height Fourier amplitude
    exp(-j (Ks - Ki).r), k = 1: tangential E and H continuity on z = f(x, y), Fresnel field at zeroth order."""
    n = len(Ki)
    nn = np.sqrt(eps)
    z = np.array([0.0, 0.0, 1.0])

    def kz(K, e):
        q = np.sqrt(e - (K ** 2).sum(axis=1) + 0j)
        return np.where(q.imag > 0, -q, q)

    def vec(K, q):
        return np.concatenate([K.astype(complex), q[:, None]], axis=1)

    def H(k, E):
        return np.cross(k, E)

    ki, kr, kt = vec(Ki, -kz(Ki, 1.0)), vec(Ki, kz(Ki, 1.0)), vec(Ki, -kz(Ki, eps))
    ks, kd = vec(Ks, kz(Ks, 1.0)), vec(Ks, -kz(Ks, eps))
    hi, vi = _hv(ki, 1.0)
    br, bt, bs, bd = _hv(kr, 1.0), _hv(kt, nn), _hv(ks, 1.0), _hv(kd, nn)
    grad = -1j * np.concatenate([Ks - Ki, np.zeros((n, 1))], axis=1)
    A0 = np.stack([np.concatenate([E[:, :2], H(kr, E)[:, :2]], axis=1) for E in br]
                  + [-np.concatenate([E[:, :2], H(kt, E)[:, :2]], axis=1) for E in bt], axis=2)
    A1 = np.stack([np.concatenate([np.cross(z, E)[:, :2], np.cross(z, H(ks, E))[:, :2]], axis=1) for E in bs]
                  + [-np.concatenate([np.cross(z, E)[:, :2], np.cross(z, H(kd, E))[:, :2]], axis=1) for E in bd], axis=2)
    out = np.empty((n, 2, 2), complex)
    for p, Ei in enumerate((hi, vi)):
        b = -np.concatenate([Ei[:, :2], H(ki, Ei)[:, :2]], axis=1)
        x = np.linalg.solve(A0, b[:, :, None])[:, :, 0]
        waves = [(1.0, ki, Ei), (1.0, kr, x[:, :1] * br[0] + x[:, 1:2] * br[1]),
                 (-1.0, kt, x[:, 2:3] * bt[0] + x[:, 3:4] * bt[1])]
        jump = []
        for field in (lambda k, E: E, H):
            s = 0.0
            for sg, k, E in waves:
                F = field(k, E)
                s = s + sg * (np.cross(z, -1j * k[:, 2:3] * F) - np.cross(grad, F))
            jump.append(s[:, :2])
        y = np.linalg.solve(A1, -np.concatenate(jump, axis=1)[:, :, None])[:, :, 0]
        out[:, :, p] = y[:, :2]
    return out


def reference_bistatic_spm(spec, eps, k_rad_per_m: float, normal, k_in, k_out):
    """(f [n, 2, 2], (h_i, v_i, h_s, v_s)): |f|^2 = first-order SPM sigma0, rows (h_s, v_s), columns (h_i, v_i).

    f = -sqrt(16 pi k^4 cos^2(ti) cos^2(ts) S(q)) alpha, alpha from the linear solve; shadowed pairs give 0."""
    nrm = _unit(np.asarray(normal, float))
    ki, ko = np.asarray(k_in, float), np.asarray(k_out, float)
    e1 = np.cross(nrm, [1.0, 0.0, 0.0] if abs(nrm[0]) < 0.9 else [0.0, 1.0, 0.0])
    e1 = _unit(e1)
    M = np.stack([e1, np.cross(nrm, e1), nrm])                   # rows: local axes
    li, lo = ki @ M.T, ko @ M.T
    ok = (li[:, 2] < -1e-6) & (lo[:, 2] > 1e-6)
    f = np.zeros((len(ki), 2, 2), complex)
    for a in (li, lo):                                           # along the normal: a tiny tangential part
        small = np.hypot(a[:, 0], a[:, 1]) < 1e-9
        a[small, 0] = 1e-9
    e = PEC_EPS if isinstance(eps, str) else complex(eps)
    Ki, Ks = li[:, :2], lo[:, :2]
    ci, cs = -li[:, 2], lo[:, 2]
    if np.any(ok):
        alpha = _spm_fields(Ki[ok], Ks[ok], e) / (-2j * ci[ok])[:, None, None]
        q = k_rad_per_m * np.linalg.norm(Ks[ok] - Ki[ok], axis=1)
        s2, l = float(spec.rms_height_m) ** 2, float(spec.corr_length_m)
        S = s2 * l * l / (4 * np.pi) * np.exp(-(q * l) ** 2 / 4) if spec.correlation == "gaussian" \
            else s2 * l * l / (2 * np.pi) / (1 + (q * l) ** 2) ** 1.5
        f[ok] = -np.sqrt(16 * np.pi * k_rad_per_m ** 4 * ci[ok] ** 2 * cs[ok] ** 2 * S)[:, None, None] * alpha
    hi = _unit(np.cross(nrm, li @ M))
    hs = _unit(np.cross(nrm, lo @ M))
    return f, (hi, np.cross(hi, ki), hs, np.cross(hs, ko))


# ------------------------------------------------------------------ UF-08-34
def _reflection(eps, rms_height_m: float, k: float, theta: float) -> tuple[complex, complex]:
    """Coherent reflection (horizontal, vertical in the plane-of-incidence sense) with the roughness loss."""
    if isinstance(eps, str):
        rh, rv = -1.0 + 0j, 1.0 + 0j
    else:
        rh, rv = (complex(x[0]) for x in _fresnel(complex(eps), np.array([theta])))
    f = math.exp(-2.0 * (k * rms_height_m * math.cos(theta)) ** 2)
    return rh * f, rv * f


def near_field_loss(k: float, height_m: float, incidence_rad: float, range_m: float) -> float:
    """|int_0^1 exp(j c t^2) dt|^2, c = k h^2 sin^2(theta) / R: spherical-wave loss over the wall height (Q-36)."""
    c = k * height_m ** 2 * math.sin(incidence_rad) ** 2 / range_m
    t = np.linspace(0.0, 1.0, max(1001, int(40 * c) + 1))
    return float(abs(np.trapezoid(np.exp(1j * c * t * t), t)) ** 2)


def _aperture_weight(u, psi_rad: float, az_window: dict):
    """Power weight of the pulse at u * psi off broadside: azimuth window and two-way antenna pattern
    (az_window["antenna_wavelengths"] = L_a / lambda; left out when missing)."""
    w = np.asarray(window_on_band(az_window["kind"], u, az_window.get("nbar"), az_window.get("sll_db")))
    return (w * np.sinc(az_window.get("antenna_wavelengths", 0.0) * np.sin(u * psi_rad)) ** 2) ** 2


def aperture_mean_sinc2(k: float, length_m: float, psi_rad: float, az_window: dict) -> float:
    """Mean of sinc^2(k L sin(psi)) over the processed aperture +-psi/2, weighted by the pulse power."""
    u = np.linspace(-0.5, 0.5, 40001)
    w2 = _aperture_weight(u, psi_rad, az_window)
    x = k * length_m * np.sin(u * psi_rad)
    return float(np.sum(w2 * np.sinc(x / np.pi) ** 2) / np.sum(w2))


def _radar_hv(k):
    h = _unit(np.stack([-k[:, 1], k[:, 0], np.zeros(len(k))], axis=1))
    return h, np.cross(h, k)


def _reflect_vectors(E, k1, nrm, eps, rms, k):
    """Field vectors [n, 3] after a specular reflection, and the reflected direction."""
    c = -(k1 @ nrm)
    th = np.arccos(np.clip(c, 0.0, 1.0))
    if isinstance(eps, str):
        rh, rv = np.full(len(k1), -1.0 + 0j), np.full(len(k1), 1.0 + 0j)
    else:
        rh, rv = _fresnel(complex(eps), th)
    f = np.exp(-2.0 * (k * rms * c) ** 2)
    k2 = k1 + 2.0 * c[:, None] * nrm
    s = _unit(np.cross(k1, nrm))
    pi, po = np.cross(s, k1), np.cross(s, k2)
    return ((f * rh * np.sum(s * E, axis=1))[:, None] * s + (f * rv * np.sum(pi * E, axis=1))[:, None] * po), k2


def family_sum(points, sigma_m2, n_s, scat, eps_s, n_r, offset_r, eps_r, rms_r, inside, radar_pos, k, channel) -> float:
    """Sum of |a|^2 of the order-2 reciprocal pairs of one family at one radar position.

    points [n, 3] with normal n_s scatter (scat: spec or None = sigma0 face), the plane n_r.x = offset_r reflects where
    inside(p_r) is true."""
    R = np.asarray(radar_pos, float)
    hr = R @ n_r - offset_r
    hs = points @ n_r - offset_r
    good = hs > 1e-6
    if hr <= 0 or not np.any(good):
        return 0.0
    p, sg, hs = points[good], sigma_m2[good], hs[good]
    Rm = R - 2.0 * hr * n_r
    pr = p + (hs / (hs + hr))[:, None] * (Rm - p)
    ok = inside(pr)
    p, sg, pr = p[ok], sg[ok], pr[ok]
    if not len(p):
        return 0.0
    k1, u = _unit(pr - R), _unit(R - p)
    h1, v1 = _radar_hv(k1)
    hb, vb = _radar_hv(-u)
    b = (hb, vb)
    a = []
    for E in (h1, v1):
        Er, k2 = _reflect_vectors(E.astype(complex), k1, n_r, eps_r, rms_r, k)
        a.append(Er)
    lim = GRAZING_COS if scat is not None else 0.0
    valid = (-(k2 @ n_s) > lim) & (u @ n_s > lim)
    if scat is not None and scat.model == "spm":
        f, (hi, vi, ho, vo) = reference_bistatic_spm(scat, eps_s, k, n_s, k2, u)
    else:
        hi, ho = _unit(np.cross(n_s, k2)), _unit(np.cross(n_s, u))
        vi, vo = np.cross(hi, k2), np.cross(ho, u)
        f = np.zeros((len(p), 2, 2), complex)
        if scat is None:
            f[:, 0, 0], f[:, 1, 1] = -1.0, 1.0
        else:
            raise EvaluationError("double_bounce", "family prediction needs an spm or sigma0 face")
    X = np.empty((len(p), 2, 2), complex)
    for q in range(2):
        inc = np.stack([np.sum(hi * a[q], axis=1), np.sum(vi * a[q], axis=1)], axis=1)
        s = np.einsum("nab,nb->na", f, inc)
        E = ho * s[:, :1] + vo * s[:, 1:]
        for r in range(2):
            X[:, r, q] = np.sum(b[r] * E, axis=1)
    i, j = ("HV".index(channel[0]), "HV".index(channel[1]))
    amp = np.where(valid, X[:, i, j] + X[:, j, i], 0.0)
    return float(np.sum(sg * np.abs(amp) ** 2))


def predict_double_bounce(box: dict, ground: dict, wall: dict, radar: dict, channel: str, centers=None,
                          max_order: int = 2, others=()) -> dict:
    """Independent double-bounce prediction of one box wall on flat ground (UF-08-34).

    Args:
        box: {length_m, height_m, base (point [3] on the wall base, middle), azimuth [3], outward [3] (wall normal)}.
        ground, wall: {scattering | None, eps (complex | "pec" | None), sigma0_lin | None, points [n, 3], sigma_m2 [n],
            polygon [m, 2] (ground only)}.
        radar: {center [3], k, psi_rad, az_window, line_region (callable: image-plane points -> bool mask)}.
        centers: radar positions [B, 3] of the block centres (None: no family sums).
        others: further rough faces (dicts with scattering, eps, points, sigma_m2, normal) for the single-scatter part.
    Returns:
        {line_m, energy_m2 {coherent, incoherent, single, total}, families, hh_vv_db, phase_hhvv_deg}.
    """
    k = radar["k"]
    L, h = box["length_m"], box["height_m"]
    base, az, out_n = (np.asarray(box[q], float) for q in ("base", "azimuth", "outward"))
    d = np.asarray(radar["center"], float) - base
    R = float(np.linalg.norm(d))
    th = math.acos(d[2] / R)
    up = np.array([0.0, 0.0, 1.0])
    coherent, ratio, phase = 0.0, None, None
    both = ground["eps"] is not None and wall["eps"] is not None
    if max_order >= 2 and both:
        gh, gv = _reflection(ground["eps"], ground["scattering"].rms_height_m if ground["scattering"] else 0.0, k, th)
        wh, wv = _reflection(wall["eps"], wall["scattering"].rms_height_m if wall["scattering"] else 0.0, k,
                             math.pi / 2 - th)
        geo = 16.0 * math.pi * (math.sin(th) * L * h) ** 2 * (k / (2 * math.pi)) ** 2 * near_field_loss(k, h, th, R) \
            * aperture_mean_sinc2(k, L, radar["psi_rad"], radar["az_window"])
        coherent = {"HH": abs(gh * wh) ** 2, "VV": abs(gv * wv) ** 2}.get(channel, 0.0) * geo
        if channel in ("HH", "VV"):
            ratio = 20.0 * math.log10(abs(gh * wh) / abs(gv * wv))
            phase = math.degrees(np.angle(-gh * wh * np.conj(gv * wv)))
    families = None
    if centers is not None:
        families = {"ground_wall": 0.0, "wall_ground": 0.0}
        if max_order >= 2:
            poly = np.asarray(ground["polygon"], float)

            def in_ground(p):
                return _in_polygon(p[:, 0], p[:, 1], poly)

            def in_wall(p):
                t = (p - base) @ az
                zz = p[:, 2] - base[2]
                return (np.abs(t) <= L / 2) & (zz >= 0.0) & (zz <= h)

            for c in centers:
                if ground["eps"] is not None:
                    families["ground_wall"] += family_sum(
                        wall["points"], wall["sigma_m2"], out_n, wall["scattering"], wall["eps"], up, base[2],
                        ground["eps"], ground["scattering"].rms_height_m if ground["scattering"] else 0.0, in_ground, c,
                        k, channel)
                if wall["eps"] is not None:
                    families["wall_ground"] += family_sum(
                        ground["points"], ground["sigma_m2"], up, ground["scattering"], ground["eps"], out_n,
                        float(base @ out_n), wall["eps"], wall["scattering"].rms_height_m if wall["scattering"] else 0.0,
                        in_wall, c, k, channel)
    incoherent = 0.0 if not families else sum(families.values()) / len(centers)
    single = 0.0
    for part, n_hat in [(ground, up), (wall, out_n)] + [(o, np.asarray(o["normal"], float)) for o in others]:
        p = part["points"]
        if not len(p):
            continue
        img = p + np.outer(p[:, 2] - base[2], _ground_dir(d)) / math.tan(th)
        sel = radar["line_region"](img)
        if n_hat is up:
            sel &= (p - base) @ _ground_dir(d) >= 0.0              # behind the wall base: in the shadow
        if not np.any(sel):
            continue
        s0 = _visible_fraction(d / R, n_hat, az, radar["psi_rad"], radar["az_window"])
        if s0 == 0.0:
            continue
        if part["scattering"] is not None:
            c = float(np.clip((d / R) @ n_hat, -1.0, 1.0))
            if c <= GRAZING_COS:
                continue
            key = {"HH": "sigma0_hh", "VV": "sigma0_vv"}.get(channel, "sigma0_hv")
            s0 *= float(reference_surface_backscatter(part["scattering"], part["eps"], k, [math.acos(c)])[key][0])
        single += s0 * float(np.sum(part["sigma_m2"][sel]))
    return {"line_m": float(base @ _ground_dir(d)), "families": families, "hh_vv_db": ratio, "phase_hhvv_deg": phase,
            "energy_m2": {"coherent": coherent, "incoherent": incoherent, "single": single,
                          "total": coherent + incoherent + single}}


def _visible_fraction(u0, n_hat, az, psi_rad: float, az_window: dict) -> float:
    """Window-squared weighted part of the aperture in which a face with normal n_hat looks at the radar."""
    u = np.linspace(-0.5, 0.5, 2001)
    w2 = _aperture_weight(u, psi_rad, az_window)
    look = u0[None] * np.cos(u * psi_rad)[:, None] + np.sin(u * psi_rad)[:, None] * az
    return float(np.sum(w2 * (look @ n_hat > 0.0)) / np.sum(w2))


def _ground_dir(d):
    g = np.array([d[0], d[1], 0.0])
    return g / np.linalg.norm(g)


def _in_polygon(x, y, poly):
    inside = np.zeros(x.shape, bool)
    for (x1, y1), (x2, y2) in zip(poly, np.roll(poly, -1, axis=0)):
        cond = (y1 > y) != (y2 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            inside ^= cond & (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1)
    return inside


# ------------------------------------------------------------------ UF-08-36
def predict_mesh_rcs(shape: str, dims_m, wavelength_m: float, psi_rad: float, az_window: dict, eps="pec") -> dict:
    """Image RCS of a plate (azimuth a, b), dihedral (fold a along azimuth, b) or triangular trihedral (a): the
    REQ-009 formula, the azimuth PO pattern over the processed aperture, and |R(0)|^2 for a dielectric plate."""
    lam = float(wavelength_m)
    if shape == "plate":
        a, b = dims_m
        rcs = 4.0 * math.pi * (a * b) ** 2 / lam ** 2
    elif shape == "dihedral":
        a, b = dims_m
        rcs = 8.0 * math.pi * (a * b) ** 2 / lam ** 2
    elif shape == "trihedral":
        (a,) = dims_m
        rcs = 4.0 * math.pi * a ** 4 / (3.0 * lam ** 2)
    else:
        raise EvaluationError("mesh_rcs", f"unknown shape {shape!r}")
    loss = 1.0 if shape == "trihedral" else aperture_mean_sinc2(2.0 * math.pi / lam, a, psi_rad, az_window)
    if not isinstance(eps, str):
        if shape != "plate":
            raise EvaluationError("mesh_rcs", "dielectric prediction is for plates")
        n = np.sqrt(complex(eps))
        rcs *= abs((1.0 - n) / (1.0 + n)) ** 2
    return {"rcs_m2": rcs * loss, "pattern_loss_db": 10.0 * math.log10(loss)}


SPEED_OF_LIGHT = C0
