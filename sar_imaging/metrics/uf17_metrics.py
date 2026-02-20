"""UF-17 / UF-26: Quality Metrics.

Computes SNR, PSLR, ISLR for point targets, and extended metrics (ENL).
"""
import numpy as np
from typing import Dict, Any, Optional, Tuple
import logging

logger = logging.getLogger(__name__)


def compute_snr(image: np.ndarray, signal_mask: Optional[np.ndarray] = None) -> float:
    """Compute signal-to-noise ratio in dB.

    If signal_mask is None, use peak region vs border region.
    """
    intensity = np.abs(image) ** 2
    if signal_mask is not None:
        signal = intensity[signal_mask]
        noise = intensity[~signal_mask]
    else:
        # Use center 25% as signal, outer 25% as noise
        Ny, Nx = intensity.shape
        cy, cx = Ny // 2, Nx // 2
        qy, qx = Ny // 4, Nx // 4
        signal = intensity[cy-qy:cy+qy, cx-qx:cx+qx]
        noise_region = np.concatenate([
            intensity[:qy, :].ravel(),
            intensity[-qy:, :].ravel(),
        ])
        noise = noise_region if len(noise_region) > 0 else np.array([1e-30])

    sig_power = np.mean(signal) if len(signal) > 0 else 1e-30
    noise_power = np.mean(noise) if len(noise) > 0 else 1e-30
    noise_power = max(noise_power, 1e-30)

    snr_db = 10.0 * np.log10(sig_power / noise_power)
    return float(snr_db)


def find_peak(image: np.ndarray) -> Tuple[int, int]:
    """Find the peak pixel location in the intensity image."""
    intensity = np.abs(image) ** 2
    idx = np.argmax(intensity)
    iy, ix = np.unravel_index(idx, intensity.shape)
    return int(iy), int(ix)


def compute_pslr_islr(image: np.ndarray,
                      peak_yx: Optional[Tuple[int, int]] = None,
                      cut_radius: int = 64,
                      mainlobe_null_search: int = 20) -> Dict[str, float]:
    """Compute PSLR and ISLR from a point target response.

    Uses 1D range and azimuth cuts through the peak.

    Args:
        image: [Ny, Nx] complex SLC.
        peak_yx: (iy, ix) peak location. None = auto-detect.
        cut_radius: Half-width of the 1D cut.
        mainlobe_null_search: Search radius for first null.

    Returns:
        Dict with pslr_range_db, pslr_az_db, islr_range_db, islr_az_db.
    """
    if peak_yx is None:
        peak_yx = find_peak(image)
    iy, ix = peak_yx

    Ny, Nx = image.shape
    results = {}

    for axis_name, axis_idx, center_idx, size in [
        ('range', 1, ix, Nx),
        ('az', 0, iy, Ny),
    ]:
        # Extract 1D cut
        if axis_name == 'range':
            start = max(center_idx - cut_radius, 0)
            end = min(center_idx + cut_radius + 1, Nx)
            cut = np.abs(image[iy, start:end]) ** 2
            peak_local = center_idx - start
        else:
            start = max(center_idx - cut_radius, 0)
            end = min(center_idx + cut_radius + 1, Ny)
            cut = np.abs(image[start:end, ix]) ** 2
            peak_local = center_idx - start

        if len(cut) < 3:
            results[f'pslr_{axis_name}_db'] = 0.0
            results[f'islr_{axis_name}_db'] = 0.0
            continue

        peak_val = cut[peak_local]
        if peak_val < 1e-30:
            results[f'pslr_{axis_name}_db'] = 0.0
            results[f'islr_{axis_name}_db'] = 0.0
            continue

        # Find mainlobe extent (first nulls on each side)
        null_left = peak_local
        for i in range(peak_local - 1, max(peak_local - mainlobe_null_search, 0) - 1, -1):
            if cut[i] > cut[i + 1]:
                null_left = i + 1
                break
            null_left = i

        null_right = peak_local
        for i in range(peak_local + 1, min(peak_local + mainlobe_null_search, len(cut) - 1)):
            if cut[i] > cut[i - 1]:
                null_right = i - 1
                break
            null_right = i

        # Mainlobe and sidelobe masks
        mainlobe_mask = np.zeros(len(cut), dtype=bool)
        mainlobe_mask[null_left:null_right + 1] = True
        sidelobe_mask = ~mainlobe_mask

        mainlobe_energy = np.sum(cut[mainlobe_mask])
        sidelobe_energy = np.sum(cut[sidelobe_mask])

        # PSLR: peak sidelobe / main peak
        if np.any(sidelobe_mask):
            peak_sidelobe = np.max(cut[sidelobe_mask])
            pslr_db = 10.0 * np.log10(max(peak_sidelobe, 1e-30) / peak_val)
        else:
            pslr_db = -50.0

        # ISLR: sidelobe energy / mainlobe energy
        if mainlobe_energy > 1e-30:
            islr_db = 10.0 * np.log10(max(sidelobe_energy, 1e-30) / mainlobe_energy)
        else:
            islr_db = 0.0

        results[f'pslr_{axis_name}_db'] = float(pslr_db)
        results[f'islr_{axis_name}_db'] = float(islr_db)

    # Overall PSLR/ISLR (worst case of range and azimuth)
    results['pslr_db'] = max(results.get('pslr_range_db', -50),
                             results.get('pslr_az_db', -50))
    results['islr_db'] = max(results.get('islr_range_db', -50),
                             results.get('islr_az_db', -50))

    return results


def compute_enl(intensity: np.ndarray,
                roi: Optional[np.ndarray] = None) -> float:
    """Compute Equivalent Number of Looks (ENL).

    ENL = (mean^2) / variance for homogeneous regions.
    """
    if roi is not None:
        data = intensity[roi]
    else:
        data = intensity.ravel()

    data = data[data > 0]
    if len(data) < 10:
        return 1.0

    mean_val = np.mean(data)
    var_val = np.var(data)
    if var_val < 1e-30:
        return float('inf')

    return float(mean_val ** 2 / var_val)


def compute_dynamic_range(image: np.ndarray) -> float:
    """Compute dynamic range in dB."""
    intensity = np.abs(image) ** 2
    intensity = intensity[intensity > 0]
    if len(intensity) < 2:
        return 0.0
    max_val = np.max(intensity)
    # Use 5th percentile as noise floor (avoid exact zeros)
    noise_floor = np.percentile(intensity, 5)
    if noise_floor < 1e-30:
        noise_floor = np.min(intensity[intensity > 0])
    if noise_floor < 1e-30:
        return 0.0
    return float(10.0 * np.log10(max_val / noise_floor))


def compute_irw(image: np.ndarray,
                peak_yx: Optional[Tuple[int, int]] = None,
                pixel_spacing_m: float = 1.0,
                cut_radius: int = 64) -> Dict[str, float]:
    """Compute Impulse Response Width (IRW) at -3dB.

    Measures the -3dB mainlobe width in range and azimuth directions.

    Returns:
        Dict with irw_range_px, irw_az_px, irw_range_m, irw_az_m.
    """
    if peak_yx is None:
        peak_yx = find_peak(image)
    iy, ix = peak_yx
    Ny, Nx = image.shape
    results = {}

    for axis_name, center_idx, size in [
        ('range', ix, Nx),
        ('az', iy, Ny),
    ]:
        start = max(center_idx - cut_radius, 0)
        end = min(center_idx + cut_radius + 1, size)

        if axis_name == 'range':
            cut = np.abs(image[iy, start:end]) ** 2
        else:
            cut = np.abs(image[start:end, ix]) ** 2

        peak_local = center_idx - start
        if len(cut) < 3 or cut[peak_local] < 1e-30:
            results[f'irw_{axis_name}_px'] = float('nan')
            results[f'irw_{axis_name}_m'] = float('nan')
            continue

        peak_val = cut[peak_local]
        threshold = peak_val * 0.5  # -3dB

        # Find -3dB crossings
        left_3db = float(peak_local)
        for i in range(peak_local - 1, -1, -1):
            if cut[i] < threshold:
                denom = cut[i + 1] - cut[i]
                if denom > 0:
                    frac = (threshold - cut[i]) / denom
                    left_3db = i + frac
                else:
                    left_3db = float(i)
                break

        right_3db = float(peak_local)
        for i in range(peak_local + 1, len(cut)):
            if cut[i] < threshold:
                denom = cut[i - 1] - cut[i]
                if denom > 0:
                    frac = (threshold - cut[i]) / denom
                    right_3db = i - frac
                else:
                    right_3db = float(i)
                break

        irw_px = float(right_3db - left_3db)
        results[f'irw_{axis_name}_px'] = irw_px
        results[f'irw_{axis_name}_m'] = irw_px * pixel_spacing_m

    return results


def compute_nesz(image: np.ndarray,
                 noise_percentile: float = 10.0) -> float:
    """Compute Noise-Equivalent Sigma Zero (NESZ).

    Estimates NESZ from the lower percentile of intensity distribution.

    Returns:
        NESZ value in dB (relative to peak).
    """
    intensity = np.abs(image) ** 2
    intensity = intensity[intensity > 0]
    if len(intensity) < 10:
        return float('nan')

    noise_level = np.percentile(intensity, noise_percentile)
    peak_level = np.max(intensity)

    if noise_level < 1e-30 or peak_level < 1e-30:
        return float('nan')

    return float(10.0 * np.log10(noise_level / peak_level))


def compute_phase_stability(image: np.ndarray,
                            peak_yx: Optional[Tuple[int, int]] = None,
                            radius: int = 3) -> float:
    """Compute phase stability around peak (std in radians)."""
    if peak_yx is None:
        peak_yx = find_peak(image)
    iy, ix = peak_yx
    Ny, Nx = image.shape

    y0, y1 = max(iy - radius, 0), min(iy + radius + 1, Ny)
    x0, x1 = max(ix - radius, 0), min(ix + radius + 1, Nx)

    patch = image[y0:y1, x0:x1]
    intensity = np.abs(patch) ** 2
    mask = intensity > np.max(intensity) * 0.1

    if np.sum(mask) < 3:
        return float('nan')

    phases = np.angle(patch[mask])
    center_phase = np.angle(image[iy, ix])
    phase_diff = np.angle(np.exp(1j * (phases - center_phase)))
    return float(np.std(phase_diff))


def compute_tile_seam_metrics(image: np.ndarray,
                              tile_size: int = 128,
                              overlap: int = 16) -> Dict[str, float]:
    """Compute tile boundary artifact metrics.

    Returns:
        Dict with seam_energy_ratio, phase_rms_rad, blur_ratio.
    """
    intensity = np.abs(image) ** 2
    Ny, Nx = image.shape
    step = tile_size - overlap
    if step <= 0:
        return {'seam_energy_ratio': 1.0, 'phase_rms_rad': 0.0, 'blur_ratio': 1.0}

    seam_width = 2
    seam_mask = np.zeros((Ny, Nx), dtype=bool)

    for pos in range(step, max(Ny, Nx), step):
        if pos < Ny:
            y0, y1 = max(pos - seam_width, 0), min(pos + seam_width, Ny)
            seam_mask[y0:y1, :] = True
        if pos < Nx:
            x0, x1 = max(pos - seam_width, 0), min(pos + seam_width, Nx)
            seam_mask[:, x0:x1] = True

    seam_vals = intensity[seam_mask]
    if len(seam_vals) < 1:
        return {'seam_energy_ratio': 1.0, 'phase_rms_rad': 0.0, 'blur_ratio': 1.0}

    seam_var = np.var(seam_vals) if len(seam_vals) > 1 else 0
    total_var = np.var(intensity) if intensity.size > 1 else 1e-30
    seam_energy_ratio = float(seam_var / max(total_var, 1e-30))

    # Phase continuity at seams
    phase = np.angle(image)
    phase_diffs = []
    for pos in range(step, Ny, step):
        if pos < Ny - 1:
            diff = np.angle(np.exp(1j * (phase[pos, :] - phase[pos - 1, :])))
            phase_diffs.extend(diff.tolist())
    for pos in range(step, Nx, step):
        if pos < Nx - 1:
            diff = np.angle(np.exp(1j * (phase[:, pos] - phase[:, pos - 1])))
            phase_diffs.extend(diff.tolist())

    phase_rms = float(np.sqrt(np.mean(np.array(phase_diffs) ** 2))) \
        if phase_diffs else 0.0

    return {
        'seam_energy_ratio': seam_energy_ratio,
        'phase_rms_rad': phase_rms,
        'blur_ratio': 1.0,
    }


def compute_all_metrics(image: np.ndarray,
                        scene_type: str = 'point_target') -> Dict[str, Any]:
    """Compute all quality metrics.

    Args:
        image: [Ny, Nx] complex SLC.
        scene_type: 'point_target' or 'urban'.

    Returns:
        Dict of metrics.
    """
    metrics = {}
    metrics['snr_db'] = compute_snr(image)
    metrics['dynamic_range_db'] = compute_dynamic_range(image)

    intensity = np.abs(image) ** 2
    metrics['peak_intensity'] = float(np.max(intensity))
    metrics['mean_intensity'] = float(np.mean(intensity))

    if scene_type == 'point_target':
        irf = compute_pslr_islr(image)
        metrics.update(irf)
        irw = compute_irw(image)
        metrics.update(irw)
        metrics['nesz_db'] = compute_nesz(image)
        metrics['phase_stability_rad'] = compute_phase_stability(image)

    metrics['enl'] = compute_enl(intensity)

    logger.info(f"Metrics: SNR={metrics['snr_db']:.1f} dB, "
                f"DR={metrics['dynamic_range_db']:.1f} dB")
    if 'pslr_db' in metrics:
        logger.info(f"  PSLR={metrics['pslr_db']:.1f} dB, "
                    f"ISLR={metrics['islr_db']:.1f} dB")
    if 'irw_range_px' in metrics:
        logger.info(f"  IRW: range={metrics['irw_range_px']:.2f} px, "
                    f"az={metrics['irw_az_px']:.2f} px")

    return metrics
