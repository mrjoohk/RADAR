"""SynthesisRequest — input bundle of a RawSynthesizer (if_list.md common types)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..types import BackendHandle, PlatformState, RadarParams, ReceiverFilterSpec, Scatterers, TimeAxis


@dataclass(frozen=True)
class SynthesisRequest:
    platform_state: PlatformState
    scatterers: Scatterers
    waveform: Any
    t_axis: TimeAxis
    radar: RadarParams
    receiver_filter: ReceiverFilterSpec
    gate_db: float | None
    params: dict
    backend: BackendHandle
    contributions: Any
