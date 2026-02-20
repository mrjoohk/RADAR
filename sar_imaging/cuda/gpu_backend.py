"""GPU backend utilities: device detection, array transfer, memory management.

Provides a unified interface for CPU/GPU array operations.
When CuPy is available and a CUDA device is present, uses GPU.
Otherwise falls back to NumPy transparently.
"""
import numpy as np
import logging

logger = logging.getLogger(__name__)

_GPU_AVAILABLE = False
_cp = None

try:
    import cupy as cp
    if cp.cuda.runtime.getDeviceCount() > 0:
        _GPU_AVAILABLE = True
        _cp = cp
        props = cp.cuda.runtime.getDeviceProperties(0)
        _GPU_NAME = props['name'].decode() if isinstance(props['name'], bytes) else props['name']
        _GPU_VRAM_GB = props['totalGlobalMem'] / 1e9
        logger.info(f"GPU backend: {_GPU_NAME}, {_GPU_VRAM_GB:.1f} GB VRAM")
except (ImportError, Exception) as e:
    logger.info(f"GPU not available ({e}), using CPU fallback")


def is_gpu_available() -> bool:
    """Check if GPU acceleration is available."""
    return _GPU_AVAILABLE


def get_cp():
    """Get the CuPy module (raises if not available)."""
    if not _GPU_AVAILABLE:
        raise RuntimeError("CuPy/GPU not available")
    return _cp


def to_gpu(arr: np.ndarray):
    """Transfer numpy array to GPU. Returns cupy array."""
    if not _GPU_AVAILABLE:
        return arr
    return _cp.asarray(arr)


def to_cpu(arr) -> np.ndarray:
    """Transfer array to CPU. Works with both numpy and cupy arrays."""
    if not _GPU_AVAILABLE:
        return np.asarray(arr)
    if isinstance(arr, _cp.ndarray):
        return arr.get()
    return np.asarray(arr)


def sync():
    """Synchronize GPU device (wait for all pending operations)."""
    if _GPU_AVAILABLE:
        _cp.cuda.Device().synchronize()


def get_free_vram_gb() -> float:
    """Get free VRAM in GB."""
    if not _GPU_AVAILABLE:
        return 0.0
    free, total = _cp.cuda.Device().mem_info
    return free / 1e9


def clear_gpu_cache():
    """Clear GPU memory pool cache."""
    if _GPU_AVAILABLE:
        pool = _cp.get_default_memory_pool()
        pool.free_all_blocks()


class DeviceArray:
    """CPU/GPU array wrapper with explicit transfer boundary management.

    Tracks whether data resides on CPU or GPU, making host-device
    transfers visible and controllable.
    """

    def __init__(self, data, on_gpu: bool = False):
        self._data = data
        self._on_gpu = on_gpu

    @property
    def is_gpu(self) -> bool:
        return self._on_gpu

    @property
    def shape(self):
        return self._data.shape

    @property
    def dtype(self):
        return self._data.dtype

    @property
    def data(self):
        return self._data

    def to_gpu(self) -> 'DeviceArray':
        """Transfer to GPU (no-op if already there)."""
        if self._on_gpu:
            return self
        if not _GPU_AVAILABLE:
            return self
        return DeviceArray(_cp.asarray(self._data), True)

    def to_cpu(self) -> 'DeviceArray':
        """Transfer to CPU (no-op if already there)."""
        if not self._on_gpu:
            return self
        return DeviceArray(self._data.get(), False)

    def numpy(self) -> np.ndarray:
        """Get as numpy array (transfers from GPU if needed)."""
        if self._on_gpu:
            return self._data.get()
        return np.asarray(self._data)

    def __repr__(self):
        loc = "GPU" if self._on_gpu else "CPU"
        return f"DeviceArray({self.shape}, {self.dtype}, {loc})"
