"""CUDA/GPU acceleration backend for SAR imaging pipeline.

Provides GPU-accelerated versions of compute-intensive modules
using CuPy. Falls back to CPU (NumPy) when GPU is unavailable.
"""
