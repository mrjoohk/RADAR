"""UF-10-01 plan_blocks: azimuth-angle blocks of the aperture (REQ-035, P11-D9)."""
from __future__ import annotations

import math

import numpy as np

from ..errors import RaytracingError
from ..types import BlockPlan, PlatformState


def squint_to_point(pos_m: np.ndarray, vel_mps: np.ndarray, point: np.ndarray) -> np.ndarray:
    """Angle between the line of sight to `point` and the zero-Doppler plane (+ ahead of the platform), rad."""
    d = np.asarray(point, np.float64) - np.asarray(pos_m, np.float64)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    u = np.asarray(vel_mps, np.float64)
    u = u / np.linalg.norm(u, axis=1, keepdims=True)
    return np.arcsin(np.clip(np.einsum("ij,ij->i", d, u), -1.0, 1.0))


def plan_blocks(platform_state: PlatformState, ref_point_m, update: str, block_deg: float | None) -> BlockPlan:
    """Split the pulses by the accumulated squint angle seen from ref_point_m.

    Args:
        platform_state: K >= 2 pulses.
        ref_point_m: [3] m, image grid centre.
        update: "block" | "pulse".
        block_deg: block width in degrees (ignored for "pulse").
    Returns:
        BlockPlan; a block's centre pulse is the middle index of its pulses (the lower one for an even count).
    Raises:
        RaytracingError: invalid input (internal invariant).
    """
    K = platform_state.n_pulses
    ref = np.asarray(ref_point_m, np.float64)
    if K < 2 or ref.shape != (3,) or update not in ("block", "pulse") or (
            update == "block" and not (block_deg is not None and math.isfinite(block_deg) and block_deg > 0.0)):
        raise RaytracingError("invalid block plan input")
    psi = squint_to_point(platform_state.pos_m, platform_state.vel_mps, ref)
    acc = np.concatenate([[0.0], np.cumsum(np.abs(np.diff(psi)))])
    if update == "pulse":
        block = np.arange(K, dtype=np.int32)
        center = np.arange(K, dtype=np.int32)
        width = None
    else:
        width = float(block_deg)
        _, block = np.unique(np.floor(acc / math.radians(width)).astype(np.int64), return_inverse=True)
        block = block.astype(np.int32)
        first = np.searchsorted(block, np.arange(block[-1] + 1), side="left")
        last = np.searchsorted(block, np.arange(block[-1] + 1), side="right") - 1
        center = ((first + last) // 2).astype(np.int32)
    return BlockPlan(update, width, block, center, np.asarray(platform_state.pos_m, np.float64)[center].copy(), ref, acc)
