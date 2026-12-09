"""SENSSET reference sensors (rd/ir/assumptions_and_constraints.md, A7 — representative values).

Values are in config units (before suffix conversion), keyed by dotted config keys.
"""
from __future__ import annotations

_COMMON = {
    "sensor.fpa.nx": 640,
    "sensor.fpa.ny": 512,
    "sensor.optics.t_optics_k": 293.0,
    "sensor.optics.jitter_urad": 10.0,
    "sensor.detector.adc_bits": 14,
    "sensor.detector.dead_fraction": 0.001,
}

SENSSET = {
    "SW0": {**_COMMON,
            "sensor.spectral.band_um": [0.9, 1.7],
            "sensor.fpa.pitch_um": 15.0, "sensor.fpa.fill_factor": 1.0,
            "sensor.optics.focal_mm": 200.0, "sensor.optics.f_number": 2.0, "sensor.optics.tau": 0.85,
            "sensor.detector.kind": "photon", "sensor.detector.qe": 0.75,
            "sensor.detector.t_int_s": 1.0e-4, "sensor.detector.well_e": 6.0e5,
            "sensor.detector.read_noise_e": 50.0, "sensor.detector.dark_current_eps": 2.0e5,
            "sensor.detector.fpn_gain_pct": 1.0, "sensor.detector.fpn_offset_e": 100.0},
    "MW0": {**_COMMON,
            "sensor.spectral.band_um": [3.7, 4.8],
            "sensor.fpa.pitch_um": 15.0, "sensor.fpa.fill_factor": 0.9,
            "sensor.optics.focal_mm": 200.0, "sensor.optics.f_number": 4.0, "sensor.optics.tau": 0.80,
            "sensor.detector.kind": "photon", "sensor.detector.qe": 0.80,
            "sensor.detector.t_int_s": 2.0e-3, "sensor.detector.well_e": 7.0e6,
            "sensor.detector.read_noise_e": 400.0, "sensor.detector.dark_current_eps": 1.0e6,
            "sensor.detector.fpn_gain_pct": 2.0, "sensor.detector.fpn_offset_e": 1000.0},
    "LW0": {**_COMMON,
            "sensor.spectral.band_um": [8.0, 12.0],
            "sensor.fpa.pitch_um": 12.0, "sensor.fpa.fill_factor": 0.8,
            "sensor.optics.focal_mm": 50.0, "sensor.optics.f_number": 1.0, "sensor.optics.tau": 0.90,
            "sensor.detector.kind": "bolometer", "sensor.detector.absorptance": 0.90,
            "sensor.detector.netd_mk": 50.0, "sensor.detector.netd_ref_k": 300.0,
            "sensor.detector.dn_per_k": 40.0,
            "sensor.detector.fpn_gain_pct": 2.0, "sensor.detector.fpn_offset_dn": 20.0},
}

# A preset key is not filled when the user gave any of its alternatives.
ALTERNATIVES = {
    "sensor.spectral.band_um": ("sensor.spectral.response",),
    "sensor.detector.qe": ("sensor.detector.qe_table",),
    "sensor.detector.absorptance": ("sensor.detector.absorptance_table",),
}
