"""UF-36: Phase Gradient Autofocus (PGA).

Implements the PGA algorithm for estimating and correcting
phase errors in the slow-time (azimuth/pulse) dimension.
"""
import numpy as np
import logging

logger = logging.getLogger(__name__)


def pga_autofocus(image: np.ndarray,
                  n_iter: int = 10,
                  n_strongest: int = 0,
                  convergence_threshold: float = 0.01) -> tuple:
    """Apply Phase Gradient Autofocus to a complex SAR image.

    PGA algorithm:
    1. Transform to range-Doppler domain (FFT along azimuth)
    2. For each iteration:
       a. Select strongest scatterers (range bins with highest energy)
       b. Circularly shift each range bin to center its peak
       c. Window to isolate dominant scatterer
       d. Estimate phase gradient from windowed data
       e. Integrate gradient to get phase error
       f. Apply phase correction
    3. Transform back to image domain

    Args:
        image: [Ny, Nx] complex SAR image.
        n_iter: Maximum number of PGA iterations.
        n_strongest: Number of strongest range bins to use (0=auto).
        convergence_threshold: Stop when phase correction RMS < this [rad].

    Returns:
        (corrected_image, phase_errors):
            corrected_image: [Ny, Nx] corrected complex image
            phase_errors: [Ny] accumulated phase error estimate
    """
    Ny, Nx = image.shape

    if n_strongest <= 0:
        n_strongest = max(Nx // 4, 10)
    n_strongest = min(n_strongest, Nx)

    # Transform to range-Doppler domain (FFT along azimuth / rows)
    rd_data = np.fft.fft(image, axis=0)
    accumulated_phase = np.zeros(Ny, dtype=np.float64)

    for iteration in range(n_iter):
        # Select range bins with highest energy
        range_energy = np.sum(np.abs(rd_data) ** 2, axis=0)
        strong_bins = np.argsort(range_energy)[-n_strongest:]

        # For each selected range bin, center on its peak
        shifted = np.zeros((Ny, n_strongest), dtype=np.complex128)
        for i, rb in enumerate(strong_bins):
            col = rd_data[:, rb].copy()
            peak_idx = np.argmax(np.abs(col))
            shifted[:, i] = np.roll(col, Ny // 2 - peak_idx)

        # Apply window to isolate dominant scatterer
        window_width = max(Ny // 4, 4)
        win = np.zeros(Ny)
        center = Ny // 2
        w0 = max(center - window_width // 2, 0)
        w1 = min(center + window_width // 2, Ny)
        win[w0:w1] = np.hanning(w1 - w0)
        windowed = shifted * win[:, np.newaxis]

        # Estimate phase gradient
        # phi_gradient[k] = angle(sum_r(G[k]*conj(G[k-1])))
        phi_gradient = np.zeros(Ny, dtype=np.float64)
        for k in range(1, Ny):
            cross = np.sum(windowed[k, :] * np.conj(windowed[k - 1, :]))
            phi_gradient[k] = np.angle(cross)

        # Integrate to get phase error
        phase_error = np.cumsum(phi_gradient)
        phase_error -= np.mean(phase_error)

        # Check convergence
        rms = np.sqrt(np.mean(phase_error ** 2))
        logger.debug(f"PGA iter {iteration}: phase RMS = {rms:.4f} rad")

        if rms < convergence_threshold:
            logger.info(f"PGA converged at iteration {iteration}, "
                        f"final RMS = {rms:.4f} rad")
            break

        # Apply correction
        correction = np.exp(-1j * phase_error)
        rd_data *= correction[:, np.newaxis]
        accumulated_phase += phase_error

    else:
        logger.info(f"PGA completed {n_iter} iterations, "
                    f"final RMS = {rms:.4f} rad")

    # Transform back to image domain
    corrected = np.fft.ifft(rd_data, axis=0).astype(np.complex64)

    total_rms = np.sqrt(np.mean(accumulated_phase ** 2))
    logger.info(f"PGA: total accumulated phase RMS = {total_rms:.4f} rad")

    return corrected, accumulated_phase


def inject_phase_error(image: np.ndarray,
                       error_type: str = 'random_walk',
                       max_error_rad: float = np.pi / 4,
                       seed: int = 42) -> tuple:
    """Inject artificial phase errors for PGA testing.

    Args:
        image: [Ny, Nx] complex SAR image.
        error_type: 'random_walk' or 'sinusoidal'.
        max_error_rad: Maximum phase error magnitude [rad].
        seed: Random seed.

    Returns:
        (corrupted_image, phase_error):
            corrupted_image: [Ny, Nx] with phase errors applied
            phase_error: [Ny] true phase error applied
    """
    Ny, Nx = image.shape
    rng = np.random.RandomState(seed)

    if error_type == 'random_walk':
        steps = rng.randn(Ny) * max_error_rad / np.sqrt(Ny)
        phase_error = np.cumsum(steps)
        phase_error -= np.mean(phase_error)
        # Scale to desired max
        if np.max(np.abs(phase_error)) > 1e-10:
            phase_error *= max_error_rad / np.max(np.abs(phase_error))
    elif error_type == 'sinusoidal':
        k_az = np.arange(Ny, dtype=np.float64)
        phase_error = max_error_rad * np.sin(2 * np.pi * k_az / Ny * 3)
    else:
        raise ValueError(f"Unknown error_type: {error_type}")

    # Apply in range-Doppler domain
    rd_data = np.fft.fft(image, axis=0)
    corruption = np.exp(1j * phase_error)
    rd_data *= corruption[:, np.newaxis]
    corrupted = np.fft.ifft(rd_data, axis=0).astype(np.complex64)

    logger.info(f"PGA: injected {error_type} phase error, "
                f"max={max_error_rad:.2f} rad, RMS={np.sqrt(np.mean(phase_error**2)):.4f} rad")

    return corrupted, phase_error
