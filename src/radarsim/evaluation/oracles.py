"""IF-08 independent reference models (no imports from IF-04/05/06; see _physics.py).

UF-08-01 theoretical_psf          UF-08-02 reference_bp
UF-08-03 predict_nesz             UF-08-04 stop_and_go_budget_extremes
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError
from . import _physics as ph


# ------------------------------------------------------------------ UF-08-01
def window_psf_metrics(kind: str, nbar=None, sll_db=None, taper=None) -> dict:
    """Numerical IRW (resolution units), PSLR, ISLR (first-null mainlobe, ±16 units) of a window,
    optionally multiplied by an amplitude taper(u) (e.g. the two-way antenna pattern over the aperture)."""
    d, p = window_psf(kind, nbar, sll_db, taper)
    return psf_metrics(d, p)


def window_psf(kind: str, nbar=None, sll_db=None, taper=None, extent: float = 16.0):
    """psf(δ) = ∫ W(u) taper(u) e^{j2π u δ} du on δ = ±extent units, step 1/64 (W even -> real part)."""
    u = (np.arange(8192) + 0.5) / 8192 - 0.5
    W = ph.window_on_band(kind, u, nbar, sll_db)
    if taper is not None:
        W = W * taper(u)
    d = np.arange(-int(extent * 64), int(extent * 64) + 1) / 64.0
    p = np.zeros_like(d)
    for s in range(0, d.size, 512):
        p[s:s + 512] = (np.cos(2 * np.pi * np.outer(d[s:s + 512], u)) @ W) / u.size
    return d, p


def psf_metrics(d: np.ndarray, p: np.ndarray) -> dict:
    pw = p * p / (p[d.size // 2] ** 2)
    c = d.size // 2
    i = c
    while pw[i + 1] >= 0.5:
        i += 1
    x0, x1 = d[i], d[i + 1]
    half = x0 + (0.5 - pw[i]) * (x1 - x0) / (pw[i + 1] - pw[i])
    irw = 2 * half
    j = c
    while j + 1 < d.size and pw[j + 1] <= pw[j]:
        j += 1
    null_found = j + 1 < d.size
    main = slice(2 * c - j, j + 1)
    side = np.concatenate([pw[:2 * c - j], pw[j + 1:]])
    pslr = 10 * math.log10(side.max()) if side.size else -math.inf
    e_main = np.trapezoid(pw[main], d[main])
    e_tot = np.trapezoid(pw, d)
    islr = 10 * math.log10((e_tot - e_main) / e_main)
    return {"irw_units": irw, "pslr_db": pslr, "islr_db": islr, "first_null_units": d[j],
            "mainlobe_boundary": "first_null" if null_found else "minimum"}


def theoretical_psf(validated_config, range_window: dict, az_window: dict, incidence_rad: float,
                    slant_range_m: float | None = None, antenna_taper: bool = True) -> dict:
    vc = validated_config
    if not (incidence_rad > 1e-3):
        raise EvaluationError("theory", "grazing incidence")
    B = vc["radar.bandwidth_hz"]
    lam = ph.C / vc["radar.f_c_hz"]
    psi = vc.derived.processed_aperture_rad
    L_a = vc["radar.antenna_length_m"]
    psi_eff = min(psi, lam / L_a)
    tp = vc["radar.pulse_width_s"]
    # range: window x |S(f)|² of the LFM (Fresnel ripple of the matched-filter output spectrum)
    rtaper = (lambda u: np.abs(ph.lfm_spectrum(u * B, B, tp)) ** 2) if antenna_taper else None
    r = window_psf_metrics(range_window["kind"], range_window.get("nbar"), range_window.get("sll_db"), rtaper)
    # azimuth: window x two-way antenna amplitude taper sinc²(L_a sin ψ / λ) across the processed aperture
    taper = (lambda u: np.sinc(L_a * np.sin(u * psi_eff) / lam) ** 2) if antenna_taper else None
    if antenna_taper:
        # polar k-space: the azimuth wavenumber of range frequency f scales by (1 + f/f_c); the azimuth cut is
        # the range-spectrum-weighted average of the azimuth PSF evaluated at (1 + f/f_c)·δ
        d40, pa = window_psf(az_window["kind"], az_window.get("nbar"), az_window.get("sll_db"), taper, 20.0)
        d = d40[np.abs(d40) <= 16.0]
        f_c = vc["radar.f_c_hz"]
        uf = (np.arange(256) + 0.5) / 256 - 0.5
        Rf = ph.window_on_band(range_window["kind"], uf, range_window.get("nbar"), range_window.get("sll_db")) \
            * np.abs(ph.lfm_spectrum(uf * B, B, tp)) ** 2
        h = np.zeros_like(d)
        for fu, rw_ in zip(uf * B, Rf):
            h += rw_ * np.interp((1.0 + fu / f_c) * d, d40, pa)
        a = psf_metrics(d, h / Rf.sum())
    else:
        a = window_psf_metrics(az_window["kind"], az_window.get("nbar"), az_window.get("sll_db"))
    rg_unit = ph.C / (2 * B) / math.sin(incidence_rad)
    az_unit = lam / (2 * psi_eff)
    return {"range": {"irw_m": r["irw_units"] * rg_unit, "pslr_db": r["pslr_db"], "islr_db": r["islr_db"],
                      "unit_m": rg_unit, "mainlobe_boundary": r["mainlobe_boundary"]},
            "azimuth": {"irw_m": a["irw_units"] * az_unit, "pslr_db": a["pslr_db"], "islr_db": a["islr_db"],
                        "unit_m": az_unit, "mainlobe_boundary": a["mainlobe_boundary"]},
            "convention": "±16 resolution units, first-null mainlobe, L_eff = min(processed aperture, λR/L_a)"
                          + (", azimuth includes two-way antenna taper" if antenna_taper else "")}


# ------------------------------------------------------------------ UF-08-02
def reference_bp(raw: np.ndarray, platform_pos: np.ndarray, platform_vel: np.ndarray, validated_config,
                 grid_x: np.ndarray, grid_y: np.ndarray, grid_z: float, delay_model: str,
                 t_win_s: float, n_scatterers: int | None = None, method: str = "gauss") -> np.ndarray:
    """Interpolation-free BP: per pixel delay the compressed spectrum is inverse-DFT'd directly.

    method "direct" sums the inverse DFT explicitly; "gauss" evaluates the same trigonometric sum
    with an independent Gaussian-gridding NUFFT to ~1e-12 relative accuracy (default, fast)."""
    vc = validated_config
    if raw is None:
        raise EvaluationError("reference_bp", "raw required")
    if grid_x.size * grid_y.size > 256 * 256 or (n_scatterers is not None and n_scatterers > 1000):
        raise EvaluationError("reference_bp", "size limit exceeded (grid <= 256^2, scatterers <= 1e3)")
    B = vc["radar.bandwidth_hz"]
    tp = vc["radar.pulse_width_s"]
    f_s = vc["radar.f_s_hz"]
    f_c = vc["radar.f_c_hz"]
    K, n_fast = raw.shape
    n_rep = int(math.ceil(tp * f_s))
    n_fft = n_fast + n_rep - 1
    f = np.fft.fftfreq(n_fft, 1.0 / f_s)
    Wk = vc["processing.range_window.kind"]
    W = ph.window_on_band(Wk, f / B, vc["processing.range_window.nbar"], vc["processing.range_window.sll_db"])
    S = f_s * ph.lfm_spectrum(f, B, tp) * ph.rx_filter(f, f_s, vc["receiver.filter.kind"], vc["receiver.filter.rolloff"])
    band = W > 0
    fb = f[band]
    df = f_s / n_fft
    modes = np.round(fb / df).astype(np.int64)
    H = (np.conj(S) * W)[band]
    yy, xx = np.meshgrid(grid_y, grid_x, indexing="ij")
    pix = np.column_stack([xx.ravel(), yy.ravel(), np.full(xx.size, float(grid_z))])
    psi_ap = vc.derived.processed_aperture_rad
    wts = ph.az_weights(platform_pos, platform_vel, pix, vc["processing.az_window.kind"],
                        vc["processing.az_window.nbar"], vc["processing.az_window.sll_db"], psi_ap)
    tau0, rate = ph.delays(platform_pos, platform_vel, pix, delay_model)
    kappa = B / tp
    acc = np.zeros(pix.shape[0], np.complex128)
    for k in range(K):
        if not np.any(wts[k]):
            continue
        C = np.fft.fft(np.asarray(raw[k], dtype=np.complex128), n_fft)[band] * H
        tq = tau0[k] + (f_c * rate[k] / kappa if delay_model == "exact" else 0.0)
        tc = 0.5 * (tq.min() + tq.max())
        Cc = C * np.exp(2j * np.pi * fb * (tc - t_win_s))
        rc = ph.trig_sum(Cc, modes, 2 * np.pi * df * (tq - tc), method) / n_fft
        acc += wts[k] * rc * np.exp(2j * np.pi * f_c * tau0[k])
        if not np.all(np.isfinite(acc)):
            raise EvaluationError("reference_bp", f"non-finite accumulation at pulse {k}")
    return acc.reshape(grid_y.size, grid_x.size)


# ------------------------------------------------------------------ UF-08-03
def predict_nesz(validated_config, grid_x: np.ndarray, grid_y: np.ndarray, grid_z: float,
                 platform_pos: np.ndarray, platform_vel: np.ndarray):
    """Stripmap NESZ for integrated-energy (σ⁰) calibration:
        NESZ = 4 (4π)³ R³ v k T0 F L B sinθ / (Pt <G²>_w λ³ c tp PRF)
    R, θ at closest approach; <G²>_w the azimuth-weight-squared mean of the one-way gain squared
    over the processed aperture (antenna taper and processed-aperture ratio). Range/azimuth window
    SNR losses cancel for σ⁰ (signal energy and noise power scale by the same Σ W²), so no window
    factor appears; see docs/nesz_derivation.md."""
    vc = validated_config
    lam = ph.C / vc["radar.f_c_hz"]
    B = vc["radar.bandwidth_hz"]
    tp = vc["radar.pulse_width_s"]
    prf = vc["radar.prf_hz"]
    F = 10 ** (vc["radar.noise_figure_db"] / 10)
    L = 10 ** (vc["radar.loss_db"] / 10)
    Pt = vc["radar.pt_w"]
    yy, xx = np.meshgrid(grid_y, grid_x, indexing="ij")
    pix = np.column_stack([xx.ravel(), yy.ravel(), np.full(xx.size, float(grid_z))])
    G = ph.one_way_gain(platform_pos, platform_vel, pix, vc["radar.look_side"], vc["radar.look_angle_rad"],
                        vc["radar.antenna_length_m"], vc["radar.antenna_height_m"], lam)
    w = ph.az_weights(platform_pos, platform_vel, pix, vc["processing.az_window.kind"],
                      vc["processing.az_window.nbar"], vc["processing.az_window.sll_db"],
                      vc.derived.processed_aperture_rad)
    w2 = w * w
    with np.errstate(invalid="ignore", divide="ignore"):
        g2 = np.sum(w2 * G * G, axis=0) / np.sum(w2, axis=0)
    d = platform_pos[:, None, :] - pix[None, :, :]
    R_all = np.linalg.norm(d, axis=-1)
    i = np.argmin(R_all, axis=0)
    R = R_all[i, np.arange(pix.shape[0])]
    cos_t = d[i, np.arange(pix.shape[0]), 2] / R
    sin_t = np.sqrt(1 - cos_t ** 2)
    v = float(np.mean(np.linalg.norm(platform_vel, axis=1)))
    nesz = 4 * (4 * math.pi) ** 3 * R ** 3 * v * ph.KB * ph.T0 * F * L * B * sin_t / (Pt * g2 * lam ** 3 * ph.C * tp * prf)
    g0 = 4 * math.pi * vc["radar.antenna_length_m"] * vc["radar.antenna_height_m"] / lam ** 2
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(g2 > 1e-6 * g0 * g0, 10 * np.log10(nesz), np.nan)
    derivation = ("NESZ = 4 (4pi)^3 R^3 v k T0 F L B sin(theta) / (Pt <G^2>_w lambda^3 c tp PRF); "
                  "window losses cancel for integrated-energy sigma0; <G^2>_w over processed aperture")
    return out.reshape(grid_y.size, grid_x.size), derivation


# ------------------------------------------------------------------ UF-08-04
BANDSET_ORACLE = {"L": (1.3e9, 80e6), "C": (5.4e9, 300e6), "X": (9.65e9, 600e6)}
EARTH_R = 6_371_000.0


def stop_and_go_budget_extremes(extremes: list) -> dict:
    """Each extreme: {band, alt_m, speed_mps, look_deg, L_a_m, tp_s, prf_hz (optional)}."""
    results = []
    for ex in extremes:
        band = ex.get("band")
        if band not in BANDSET_ORACLE:
            raise EvaluationError("delay_budget", "unsupported band")
        f_c, B = BANDSET_ORACLE[band]
        alt, v, look = ex["alt_m"], ex["speed_mps"], math.radians(ex["look_deg"])
        R0 = alt / math.cos(look)
        rec = {"band": band, "alt_m": alt, "speed_mps": v, "look_deg": ex["look_deg"], "slant_range_m": R0}
        if R0 > 50_000.0:
            rec.update({"skipped": "slant range > 50 km"})
            results.append(rec)
            continue
        lam = ph.C / f_c
        L_a = ex.get("L_a_m", 1.0)
        tp = ex.get("tp_s", 10e-6)
        psi = ex.get("aperture_rad", 0.886 * lam / L_a)
        prf = ex.get("prf_hz", max(1.2 * 2 * v * 0.886 / L_a, 100.0) * 1.5)
        ground = alt * math.tan(look)
        x0 = np.array([0.0, 0.0, 0.0])
        T = R0 * psi / v
        n = max(3, int(math.ceil(T * prf)))
        t = (np.arange(n) - (n - 1) / 2) / prf
        p = np.column_stack([v * t, np.full(n, ground), np.full(n, alt)])
        vel = np.tile([v, 0.0, 0.0], (n, 1))
        te, rate = ph.delays(p, vel, x0[None, :], "exact")
        ts, _ = ph.delays(p, vel, x0[None, :], "stop_and_go")
        if n < 3:
            rec.update({"residual_rad": math.nan, "shift_px": math.nan, "exceeds": True})
            results.append(rec)
            continue
        dphi = 2 * math.pi * f_c * (te[:, 0] - ts[:, 0])
        A = np.column_stack([np.ones(n), t])
        coef, *_ = np.linalg.lstsq(A, dphi, rcond=None)
        res = float(np.max(np.abs(dphi - A @ coef)))
        az_px = (lam / (2 * psi)) / 2.0
        rg_px = (ph.C / (2 * B) / math.sin(look)) / 2.0
        shift_m = abs(coef[1]) / (2 * math.pi) * lam * R0 / (2 * v)
        dr_m = abs(float(np.mean(te[:, 0] - ts[:, 0]))) * ph.C / 2 / math.sin(look)   # ground (F-284, P22-D9)
        kappa = B / tp
        coup = float(np.max(np.abs(f_c * rate[:, 0] / kappa))) * ph.C / 2 / math.sin(look) / rg_px
        shift_px = max(shift_m / az_px, dr_m / rg_px)
        rec.update({"residual_rad": res, "shift_px": shift_px, "coupling_shift_px": coup,
                    "enu_plane_height_offset_m": ground ** 2 / (2 * EARTH_R),
                    "exceeds": bool(res > math.pi / 8 or shift_px > 0.1 or coup > 0.1)})
        results.append(rec)
    return {"conditions": results,
            "limits": {"residual_rad": math.pi / 8, "shift_px": 0.1, "coupling_shift_px": 0.1},
            "pixel_convention": "grid spacing = resolution unit / 2"}
