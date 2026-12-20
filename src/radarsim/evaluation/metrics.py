"""IF-08 image quality metrics (REQ-012 conventions).

UF-08-05 extract_point_chip    UF-08-06 measure_psf_cuts   UF-08-07 measure_peak_offset
UF-08-08 point_rcs_integral    UF-08-09 distributed_stats  UF-08-10 measure_nesz
UF-08-11 compare_to_reference
"""
from __future__ import annotations

import math

import numpy as np

from ..errors import EvaluationError


class Skipped(Exception):
    """Metric precondition not met (reported in metrics.json 'skipped', not an error)."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


# ------------------------------------------------------------------ UF-08-05
def extract_point_chip(slc: np.ndarray, x_m: np.ndarray, y_m: np.ndarray, target_pos_m, resolution_m: tuple,
                       factor: int = 8, target_id: str = "target", cells: float = 16.0):
    """Chip ±cells resolution units around the |slc| peak near the target, FFT-interpolated by factor.

    resolution_m = (range_unit_ground, azimuth_unit) in metres along y (range) and x (azimuth)
    for heading-0 grids; for other headings both are applied as (y, x) extents.
    Returns chip [M_y, M_x], (cx [M_x], cy [M_y]), raw chip (uninterpolated, band-centred: magnitude only), (r0, c0)
    offsets. The interpolated chip keeps the SLC phase (P2-1 3-Gate 2026-12-19)."""
    if factor < 8:
        raise EvaluationError("psf", "interpolation factor below 8")
    s = np.asarray(slc)
    dx = float(x_m[1] - x_m[0])
    dy = float(y_m[1] - y_m[0])
    rr, ra = resolution_m
    if dx > ra / 2 * (1 + 1e-9) or dy > rr / 2 * (1 + 1e-9):
        raise Skipped("grid undersampled")
    tx, ty = float(target_pos_m[0]), float(target_pos_m[1])
    ci = int(round((tx - x_m[0]) / dx))
    ri = int(round((ty - y_m[0]) / dy))
    sx = max(1, int(math.ceil(2 * ra / dx)))
    sy = max(1, int(math.ceil(2 * rr / dy)))
    r0, r1 = max(0, ri - sy), min(s.shape[0], ri + sy + 1)
    c0, c1 = max(0, ci - sx), min(s.shape[1], ci + sx + 1)
    if r0 >= r1 or c0 >= c1:
        raise EvaluationError("psf", f"{target_id}: target outside grid")
    win = np.abs(s[r0:r1, c0:c1])
    if not np.any(win > 0):
        raise EvaluationError("psf", f"{target_id}: no peak near target")
    pr, pc = np.unravel_index(np.argmax(win), win.shape)
    pr += r0
    pc += c0
    hx = int(math.ceil(cells * ra / dx))
    hy = int(math.ceil(cells * rr / dy))
    if pr - hy < 0 or pr + hy >= s.shape[0] or pc - hx < 0 or pc + hx >= s.shape[1]:
        raise EvaluationError("psf", f"{target_id}: chip exceeds grid")
    seg = np.asarray(s[pr - hy:pr + hy + 1, pc - hx:pc + hx + 1], dtype=np.complex128)
    chip, raw = interpolate_chip(seg, factor)
    cx = x_m[pc - hx] + np.arange(chip.shape[1]) * dx / factor
    cy = y_m[pr - hy] + np.arange(chip.shape[0]) * dy / factor
    return chip, (cx, cy), raw, (pr - hy, pc - hx)


def centre_spectrum(raw: np.ndarray) -> np.ndarray:
    """Demodulate a chip so that its spectrum is centred on zero along each axis (circular power centroid).

    The BP image carries a spatial carrier (range: 2 f_c sin(theta) / c per metre; azimuth: 2 sin(psi) / lambda for a
    squinted aperture) that aliases to grid-spacing-dependent frequencies. fft_interpolate_2d and trig_line assume a
    band around zero; a band across +-1/2 cycle per sample is split and the interpolated magnitude rings. The phase
    ramp changes no magnitude (P2-1, 2026-12-19)."""
    a = np.asarray(raw, dtype=np.complex128)
    ky, kx = spectrum_centre(a)
    return a * np.exp(-2j * np.pi * (ky * np.arange(a.shape[0])[:, None] + kx * np.arange(a.shape[1])[None, :]))


def spectrum_centre(a: np.ndarray) -> tuple[float, float]:
    """(ky, kx) cycles per sample: circular power centroid of the chip spectrum along each axis (0, 0 if empty)."""
    ny, nx = a.shape
    P = np.abs(np.fft.fft2(a)) ** 2
    if not np.any(P > 0):
        return 0.0, 0.0
    ky = np.angle(np.sum(P.sum(axis=1) * np.exp(2j * np.pi * np.arange(ny) / ny))) / (2 * np.pi)
    kx = np.angle(np.sum(P.sum(axis=0) * np.exp(2j * np.pi * np.arange(nx) / nx))) / (2 * np.pi)
    return float(ky), float(kx)


def interpolate_chip(seg: np.ndarray, factor: int) -> tuple[np.ndarray, np.ndarray]:
    """(interpolated chip, band-centred samples) of an SLC chip: demodulate by the spectrum centre, interpolate,
    then put the carrier back on the fine grid. The magnitude is the band-centred interpolation; the phase follows the
    SLC with the same convention as fft_interpolate_2d of the chip itself, so channels read through this function
    keep their relative phase (P1-2; 3-Gate 2026-12-19, B1)."""
    seg = np.asarray(seg, dtype=np.complex128)
    ky, kx = spectrum_centre(seg)
    raw = seg * np.exp(-2j * np.pi * (ky * np.arange(seg.shape[0])[:, None] + kx * np.arange(seg.shape[1])[None, :]))
    chip = fft_interpolate_2d(raw, factor)
    fy = np.arange(chip.shape[0]) / factor
    fx = np.arange(chip.shape[1]) / factor
    return chip * np.exp(2j * np.pi * (ky * fy[:, None] + kx * fx[None, :])), raw


def fft_interpolate_2d(a: np.ndarray, factor: int) -> np.ndarray:
    ny, nx = a.shape
    A = np.fft.fftshift(np.fft.fft2(a))
    my, mx = ny * factor, nx * factor
    B = np.zeros((my, mx), np.complex128)
    oy, ox = (my - ny) // 2, (mx - nx) // 2
    B[oy:oy + ny, ox:ox + nx] = A
    return np.fft.ifft2(np.fft.ifftshift(B)) * factor * factor


def trig_line(raw: np.ndarray, r_pos: np.ndarray, c_pos: np.ndarray) -> np.ndarray:
    """Band-limited (trigonometric) interpolation of a chip at fractional (row, col) positions."""
    ny, nx = raw.shape
    A = np.fft.fft2(raw) / (ny * nx)
    ky = np.fft.fftfreq(ny) * ny
    kx = np.fft.fftfreq(nx) * nx
    if ny % 2 == 0:
        ky[ny // 2] = 0.0  # symmetric treatment of the Nyquist bin
    if nx % 2 == 0:
        kx[nx // 2] = 0.0
    ey = np.exp(2j * np.pi * np.outer(r_pos, ky) / ny)
    ex = np.exp(2j * np.pi * np.outer(c_pos, kx) / nx)
    return np.einsum("pi,ij,pj->p", ey, A, ex)


# ------------------------------------------------------------------ UF-08-06
def _cut_metrics(d: np.ndarray, p: np.ndarray) -> dict:
    c = int(np.argmax(p))
    pk = p[c]
    q = p / pk
    i = c
    while i + 1 < q.size and q[i + 1] >= 0.5:
        i += 1
    j = c
    while j - 1 >= 0 and q[j - 1] >= 0.5:
        j -= 1
    if i + 1 >= q.size or j - 1 < 0:
        raise EvaluationError("psf", "mainlobe exceeds chip")
    xr = d[i] + (0.5 - q[i]) * (d[i + 1] - d[i]) / (q[i + 1] - q[i])
    xl = d[j] - (0.5 - q[j]) * (d[j] - d[j - 1]) / (q[j - 1] - q[j])
    irw = xr - xl
    a = c
    while a + 1 < q.size and q[a + 1] <= q[a]:
        a += 1
    b = c
    while b - 1 >= 0 and q[b - 1] <= q[b]:
        b -= 1
    out = {"irw_m": float(irw)}
    if a + 1 >= q.size or b - 1 < 0:
        out["skipped"] = "no sidelobe in chip"
        return out
    side = np.concatenate([q[:b], q[a + 1:]])
    out["pslr_db"] = float(10 * math.log10(side.max()))
    e_main = np.trapezoid(q[b:a + 1], d[b:a + 1])
    e_tot = np.trapezoid(q, d)
    out["islr_db"] = float(10 * math.log10((e_tot - e_main) / e_main))
    return out


def measure_psf_cuts(raw_chip: np.ndarray, peak_rc: tuple, axes_dirs: tuple, spacing: tuple,
                     half_extent_m: tuple, n: int = 4097) -> dict:
    """IRW/PSLR/ISLR along the range and azimuth ground directions through the peak.

    raw_chip: uninterpolated chip (row = y, col = x); peak_rc: fractional peak (row, col) in the chip;
    axes_dirs: (range_dir [2], azimuth_dir [2]) unit vectors in (x, y); spacing: (dx, dy);
    half_extent_m: (range, azimuth) half lengths of the cuts (±16 resolution units)."""
    dx, dy = spacing
    out = {}
    for name, direc, half in (("range", axes_dirs[0], half_extent_m[0]), ("azimuth", axes_dirs[1], half_extent_m[1])):
        d = np.linspace(-half, half, n)
        cols = peak_rc[1] + d * direc[0] / dx
        rows = peak_rc[0] + d * direc[1] / dy
        ok = (rows >= 0) & (rows <= raw_chip.shape[0] - 1) & (cols >= 0) & (cols <= raw_chip.shape[1] - 1)
        d, rows, cols = d[ok], rows[ok], cols[ok]
        p = np.abs(trig_line(raw_chip, rows, cols)) ** 2
        out[name] = _cut_metrics(d, p)
    return out


# ------------------------------------------------------------------ UF-08-07
def subpixel_peak(chip: np.ndarray) -> tuple[float, float, int, int]:
    a = np.abs(chip) ** 2
    r, c = np.unravel_index(np.argmax(a), a.shape)
    if r == 0 or c == 0 or r == a.shape[0] - 1 or c == a.shape[1] - 1:
        raise EvaluationError("position", "peak at chip edge")

    def parab(m1, m0, p1):
        den = m1 - 2 * m0 + p1
        return 0.0 if den == 0 else 0.5 * (m1 - p1) / den
    dr = parab(a[r - 1, c], a[r, c], a[r + 1, c])
    dc = parab(a[r, c - 1], a[r, c], a[r, c + 1])
    return r + dr, c + dc, int(r), int(c)


def measure_peak_offset(chip: np.ndarray, chip_axes: tuple, target_pos_m, spacing: tuple, axes_dirs: tuple,
                        height_mismatch: bool = False) -> tuple[float, float]:
    """Signed (range, azimuth) offset of the interpolated peak from the truth position, in grid pixels."""
    if height_mismatch:
        raise Skipped("height mismatch")
    cx, cy = chip_axes
    pr, pc, _, _ = subpixel_peak(chip)
    px = cx[0] + pc * (cx[1] - cx[0])
    py = cy[0] + pr * (cy[1] - cy[0])
    dxy = np.array([px - target_pos_m[0], py - target_pos_m[1]])
    rdir, adir = (np.asarray(v, float) for v in axes_dirs)
    dx, dy = spacing
    pix_r = abs(rdir[0]) * dx + abs(rdir[1]) * dy
    pix_a = abs(adir[0]) * dx + abs(adir[1]) * dy
    return float(dxy @ rdir / pix_r), float(dxy @ adir / pix_a)


# ------------------------------------------------------------------ UF-08-08
def point_rcs_integral(sigma0_chip_lin: np.ndarray, background_lin: float, pixel_area_m2: float) -> float:
    if not pixel_area_m2 > 0:
        raise EvaluationError("point_rcs", "pixel area must be > 0")
    s = float(np.sum(np.asarray(sigma0_chip_lin, dtype=np.float64) - background_lin) * pixel_area_m2)
    if not s > 0:
        raise EvaluationError("point_rcs", "no energy above background")
    return 10 * math.log10(s)


# ------------------------------------------------------------------ UF-08-09
def _inside(x, y, poly):
    ins = np.zeros(x.shape, bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        cond = (y1 > y) != (y2 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            xc = (x2 - x1) * (y - y1) / (y2 - y1) + x1
        ins ^= cond & (x < xc)
    return ins


def _edge_dist(x, y, poly):
    d = np.full(x.shape, np.inf)
    n = len(poly)
    for i in range(n):
        a = np.asarray(poly[i], float)
        b = np.asarray(poly[(i + 1) % n], float)
        ab = b - a
        t = np.clip(((x - a[0]) * ab[0] + (y - a[1]) * ab[1]) / (ab @ ab), 0, 1)
        d = np.minimum(d, np.hypot(x - (a[0] + t * ab[0]), y - (a[1] + t * ab[1])))
    return d


def distributed_stats(sigma0_lin: np.ndarray, x_m: np.ndarray, y_m: np.ndarray, polygon_m, irw_m: tuple,
                      spacing_m: tuple | None = None, min_cells: int = 1000, noise_included: bool = False,
                      mc_samples: int = 999) -> dict:
    """σ⁰ mean (dB), ENL, exponential-fit K-S (Lilliefors, Monte Carlo) from independent samples.

    Samples: inside the polygon, >= 2 IRW from its edges, every spacing_m (default 2 IRW) per axis."""
    from scipy import stats
    irw_r, irw_a = irw_m
    sx, sy = spacing_m if spacing_m is not None else (2 * irw_a, 2 * irw_r)
    dx = float(x_m[1] - x_m[0])
    dy = float(y_m[1] - y_m[0])
    stepx = max(1, int(round(sx / dx)))
    stepy = max(1, int(round(sy / dy)))
    poly = np.asarray(polygon_m, float)
    yy, xx = np.meshgrid(y_m[::stepy], x_m[::stepx], indexing="ij")
    vals = np.asarray(sigma0_lin, dtype=np.float64)[::stepy, ::stepx]
    sel = _inside(xx, yy, poly) & (_edge_dist(xx, yy, poly) >= 2 * max(irw_r, irw_a))
    v = vals[sel]
    floored = v <= 1e-20 * 1.0000001
    v = v[~floored]
    if v.size < min_cells:
        raise EvaluationError("distributed", f"insufficient independent cells: {v.size} < {min_cells}")
    mean = float(np.mean(v))
    enl = mean * mean / float(np.var(v))
    res = stats.goodness_of_fit(stats.expon, v, known_params={"loc": 0.0}, statistic="ks",
                                n_mc_samples=mc_samples, rng=np.random.default_rng(12345))
    return {"mean_db": 10 * math.log10(mean), "enl": enl, "ks_p": float(res.pvalue), "n_cells": int(v.size),
            "n_floored_excluded": int(np.count_nonzero(floored)), "noise_included": bool(noise_included)}


# ------------------------------------------------------------------ UF-08-10
def measure_nesz(sigma0_lin: np.ndarray, region_mask: np.ndarray, noise_enabled: bool, min_pixels: int = 10_000):
    """Returns (nesz_db | None, reason | None)."""
    if not noise_enabled:
        return None, "noise disabled"
    m = np.asarray(region_mask, bool)
    if np.count_nonzero(m) < min_pixels:
        return None, "insufficient noise-only pixels"
    v = np.asarray(sigma0_lin, dtype=np.float64)[m]
    if np.any(v <= 1e-20 * 1.0000001):
        raise EvaluationError("nesz", "floored pixels in noise region")
    return float(10 * math.log10(np.mean(v))), None


# ------------------------------------------------------------------ UF-08-11
def compare_to_reference(slc: np.ndarray, slc_ref: np.ndarray, target_px: list) -> dict:
    a = np.asarray(slc, dtype=np.complex128)
    b = np.asarray(slc_ref, dtype=np.complex128)
    if a.shape != b.shape:
        raise EvaluationError("reference_bp", "shape mismatch")
    eb = float(np.sum(np.abs(b) ** 2))
    if eb == 0:
        raise EvaluationError("reference_bp", "empty reference")
    err = 10 * math.log10(max(float(np.sum(np.abs(a - b) ** 2)), 1e-300) / eb)
    loss = [float(20 * math.log10(abs(a[r, c]) / abs(b[r, c]))) for r, c in target_px]
    return {"error_energy_db": err, "peak_loss_db": loss}
