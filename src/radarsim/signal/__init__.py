"""IF-04 — signal synthesis (waveform -> echo -> noise)."""
from .waveform import WaveformSpec, make_lfm_waveform, receiver_response
from .registry import (ParamSpec, RawSynthesizer, check_synthesis_params, lookup_synthesizer,
                       register_raw_synthesizer, registered_methods, resolve_raw_synthesizer)
from .geometry import (antenna_frame, antenna_gain, aspect_sigma, illumination_gate,
                       pulse_scatterer_geometry, radar_equation_amplitude, two_way_delay)
from .contributions import PulseContributionSource, make_pulse_contributions
from .request import SynthesisRequest
from .noise import ThermalNoise, add_thermal_noise, noise_power_w
from .fast import compute_range_gain, mf_fft_length, rc_axis, synthesize_ideal_rc
from .echo import radar_params, receiver_filter_spec, synthesize_echo, waveform_from_config

__all__ = [n for n in dir() if not n.startswith("_")]
