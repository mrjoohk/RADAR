"""IF-03 P1-2 physical scattering (2026-12-07): permittivity, Fresnel, surface models, polarization basis,
channel amplitudes and canonical scattering matrices (UF-03-12 ~ UF-03-18).

IF-08 reference models (radarsim.evaluation.dielectric_ref, surface_ref, polarimetry) must not import this
package (P12-D8 independence rule).
"""
from .dielectric import material_record
from .fresnel import fresnel_coefficients
from .surface import SurfaceBackscatter, surface_backscatter
from .basis import polarization_frame
from .channel import CHANNELS, ChannelPattern, channel_response, pol_phases
from .smatrix import canonical_scattering
from .reflection import coherent_reflection, reflect_field
from .bistatic import bistatic_spm

__all__ = ["CHANNELS", "ChannelPattern", "SurfaceBackscatter", "bistatic_spm", "canonical_scattering", "channel_response",
           "coherent_reflection", "fresnel_coefficients", "material_record", "reflect_field", "pol_phases", "polarization_frame", "surface_backscatter"]
