"""IrConfigSchema — the code canon of the config key table (rd/ir/uf.md "config 키 정본").

Ranges are checked in the config's own units (before suffix conversion), following
rd/ir/assumptions_and_constraints.md §Boundary Conditions. Where that table gives no bound
the range below only rejects physically meaningless values; such bounds are marked "guard".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

REQUIRED = object()   # sentinel: no default, must be present when its section is present
OPTIONAL = object()   # sentinel: no default, may be absent


@dataclass(frozen=True)
class K:
    """One leaf key.

    type: float | int | bool | str | choice | vec | strlist | time | timelist | table |
          float_or_table | subset | polygon | temp (float, or "air[+-N]" = follow the air temperature)
    """

    type: str
    default: Any = OPTIONAL
    lo: float | None = None
    hi: float | None = None
    lo_open: bool = False
    hi_open: bool = False
    choices: tuple = ()
    length: int | None = None
    odd: bool = False


@dataclass(frozen=True)
class Section:
    fields: dict
    conditional: bool = False   # absent → nothing filled, required keys not enforced


@dataclass(frozen=True)
class ObjList:
    item: dict
    default: Any = REQUIRED


@dataclass(frozen=True)
class MapOf:
    item: dict
    default: Any = REQUIRED


@dataclass(frozen=True)
class IrConfigSchema:
    root: dict = field(default_factory=dict)
    required_sections: tuple = ("scene", "sensor", "atmosphere")


TRUTH_LAYERS = ("material_id", "object_id", "temperature_k", "range_m", "sunlit",
                "view_zenith_deg", "v_sky")
T_RANGE = dict(lo=150.0, hi=2000.0)

_OBJECT = {
    "id": K("str", REQUIRED),
    "mesh_path": K("str", REQUIRED),
    "axes": K("choice", choices=("z_up", "y_up")),                 # OBJ only (checked in key rules)
    "scale": K("float", 1.0, lo=0.0, lo_open=True),
    "position_m": K("vec", (0.0, 0.0, 0.0), length=3),
    "yaw_deg": K("float", 0.0, lo=-360.0, hi=360.0),      # guard
    "pitch_deg": K("float", 0.0, lo=-360.0, hi=360.0),    # guard
    "roll_deg": K("float", 0.0, lo=-360.0, hi=360.0),     # guard
    "parts": MapOf({"material": K("str", REQUIRED), "temperature_k": K("temp", **T_RANGE),
                    "thickness_m": K("float", lo=1e-4), "back": K("mapping"), "material_map": K("mapping")},
                   default=OPTIONAL),
    "mapping_path": K("str"),
    "temperature_k": K("temp", **T_RANGE),
    "temperature_map_path": K("str"),
}
_REGION = {
    "polygon_m": K("polygon", REQUIRED),
    "material": K("str", REQUIRED),
    "temperature_k": K("temp", **T_RANGE),
}

DETECTOR_PHOTON_KEYS = ("qe", "qe_table", "t_int_s", "well_e", "read_noise_e", "dark_current_eps",
                        "fpn_offset_e")
DETECTOR_BOLO_KEYS = ("absorptance", "absorptance_table", "netd_mk", "netd_ref_k", "dn_per_k",
                      "fpn_offset_dn")

DEFAULT_SCHEMA = IrConfigSchema(root={
    "run": Section({
        "seed": K("int", 0, lo=0),
        "backend": K("choice", "auto", choices=("auto", "cpu", "gpu")),
        "gpu_fallback": K("choice", "allow", choices=("allow", "forbid")),
    }),
    "output": Section({
        "format": K("choice", "npy", choices=("npy", "hdf5")),
        "truth": K("subset", TRUTH_LAYERS, choices=TRUTH_LAYERS),
        "face_temperature": K("bool"),                                 # P1 only, absent = false
    }),
    "scene": Section({
        "origin": Section({
            "lat_deg": K("float", REQUIRED, lo=-89.0, hi=89.0),
            "lon_deg": K("float", REQUIRED, lo=-180.0, hi=180.0),
            "h_m": K("float", 0.0, lo=-500.0, hi=9000.0),
        }),
        "time_utc": K("time", REQUIRED),
        "materials_db": K("strlist", ("data/materials",)),
        "objects": ObjList(_OBJECT),
        "ground": Section({
            "regions": ObjList(_REGION, default=()),
            "background": Section({
                "material": K("str", REQUIRED),
                "temperature_k": K("temp", **T_RANGE),
            }),
        }),
    }),
    "platform": Section({
        "start_position_m": K("vec", REQUIRED, length=3),
        "speed_mps": K("float", REQUIRED, lo=50.0, hi=300.0),
        "heading_deg": K("float", REQUIRED, lo=-360.0, hi=360.0),   # guard
    }, conditional=True),
    "sensor": Section({
        "preset": K("choice", choices=("SW0", "MW0", "LW0")),
        "aim_point_m": K("vec", REQUIRED, length=3),
        "supersample": K("int", 4, lo=1, hi=16),
        "frame": Section({
            "t0_s": K("float", 0.0, lo=0.0),
            "frame_rate_hz": K("float", lo=0.0, hi=1000.0, lo_open=True),
            "n_frames": K("int", 1, lo=1, hi=10000),
            "times_utc": K("timelist"),
            "geometry": K("choice", "track", choices=("track", "fixed")),
        }),
        "spectral": Section({
            "band_um": K("vec", length=2),
            "response": K("table"),
            "n_lambda": K("int", 201, lo=17, hi=4001, odd=True),
        }),
        "optics": Section({
            "focal_mm": K("float", REQUIRED, lo=5.0, hi=2000.0),
            "f_number": K("float", REQUIRED, lo=0.7, hi=16.0),
            "tau": K("float", REQUIRED, lo=0.05, hi=1.0),
            "t_optics_k": K("float", 293.0, **T_RANGE),
            "aberration_sigma_um": K("float", 0.0, lo=0.0, hi=1000.0),   # guard
            "jitter_urad": K("float", 0.0, lo=0.0, hi=1e4),              # guard
            "cos4": K("bool", True),
            "optics_emission": K("bool", True),
            "weight_t_ref_k": K("float", 300.0, **T_RANGE),
        }),
        "fpa": Section({
            "nx": K("int", REQUIRED, lo=16, hi=4096),
            "ny": K("int", REQUIRED, lo=16, hi=4096),
            "pitch_um": K("float", REQUIRED, lo=2.0, hi=50.0),
            "fill_factor": K("float", 1.0, lo=0.0, hi=1.0, lo_open=True),
        }),
        "detector": Section({
            "kind": K("choice", REQUIRED, choices=("photon", "bolometer")),
            "qe": K("float", lo=0.0, hi=1.0, lo_open=True),
            "qe_table": K("table"),
            "t_int_s": K("float", lo=0.0, lo_open=True),
            "well_e": K("float", lo=0.0, lo_open=True),
            "read_noise_e": K("float", lo=0.0),
            "dark_current_eps": K("float", lo=0.0),
            "absorptance": K("float", lo=0.0, hi=1.0, lo_open=True),
            "absorptance_table": K("table"),
            "netd_mk": K("float", lo=0.0, lo_open=True),
            "netd_ref_k": K("float", 300.0, lo=150.0, hi=400.0),
            "dn_per_k": K("float", lo=0.0, lo_open=True),
            "adc_bits": K("int", REQUIRED, lo=8, hi=16),
            "fpn_gain_pct": K("float", 0.0, lo=0.0, hi=100.0),
            "fpn_offset_e": K("float", lo=0.0),
            "fpn_offset_dn": K("float", lo=0.0),
            "dead_fraction": K("float", 0.0, lo=0.0, hi=0.1),
        }),
    }),
    "render": Section({
        "engine": K("str", "builtin"),
        "shadow_texel_m": K("float", lo=0.0, lo_open=True),
        "max_glass_layers": K("int", 4, lo=1, hi=16),        # REQ-032; guard
    }),
    "atmosphere": Section({
        "model": K("choice", REQUIRED, choices=("none", "homogeneous", "table")),
        "homogeneous": Section({
            "extinction_per_km": K("float_or_table", REQUIRED, lo=0.0, hi=100.0),   # guard
            "t_air_k": K("float", lo=200.0, hi=330.0),
            "t_air_source": K("choice", choices=("config", "weather")),      # absent = config
            "scale_height_m": K("float", 2000.0, lo=0.0, lo_open=True),
            "diffuse_sun": K("choice", "none", choices=("none", "weather")),  # REQ-041: weather DHI in the sky
            "humidity_source": K("choice", choices=("none", "weather")),      # REQ-042; absent = none
            "water_extinction_per_km": K("float_or_table", lo=0.0, hi=10.0),  # per (g/m³) of water vapour
            "reference_humidity_gm3": K("float", lo=0.0, lo_open=True, hi=60.0),  # humidity of extinction_per_km
            "mixed_extinction_per_km": K("float_or_table", lo=0.0, hi=100.0),     # REQ-043: well-mixed gas (CO₂)
            "mixed_scale_height_m": K("float", lo=0.0, lo_open=True),            # absent = 8000 in the model
            "clouds": K("choice", choices=("none", "weather")),                 # REQ-044; absent = none
            "cloud_temperature_offset_k": K("float", lo=0.0, hi=80.0),          # absent = 11 in the model
            "cloud_emissivity": K("float", lo=0.0, lo_open=True, hi=1.0),       # absent = 1 in the model
        }, conditional=True),
        "table": Section({"path": K("str", REQUIRED)}, conditional=True),
    }),
    "solar": Section({
        "spectrum": Section({
            "model": K("choice", "blackbody", choices=("blackbody", "table")),
            "table_path": K("str"),
        }),
        "pressure_hpa": K("float", 1013.25, lo=300.0, hi=1100.0),
        "temp_c": K("float", 15.0, lo=-60.0, hi=60.0),
        "enabled": K("bool", True),
    }),
    "thermal": Section({
        "weather_path": K("str", REQUIRED),
        "dt_s": K("float", 60.0, lo=10.0, hi=900.0),
        "spinup_h": K("float", 48.0, lo=24.0),
        "mean_reset": K("bool", True),                       # REQ-039: steady deep profiles in the spin-up
        "ground_cell_m": K("float", 0.5, lo=0.0, lo_open=True),
        "ground_extent_m": K("vec", length=4),
        "max_facet_m": K("float", 1.0, lo=0.0, lo_open=True),
        "svf_directions": K("int", 256, lo=16, hi=65536),     # guard
        "sun_samples_per_facet": K("int", 16, lo=1, hi=1024),  # guard; square checked in UF-01-03
        "sample_seed": K("int", 0, lo=0),
        "convection": Section({                              # h = a + b·V, convection only (A14): long-wave
            "a": K("float", 2.8, lo=0.0),                    # radiation is its own term, so McAdams' 5.7 + 3.8·V
            "b": K("float", 3.0, lo=0.0),                    # (radiation included) would count it twice
        }),
        "t_env_mode": K("choice", "scene_mean", choices=("scene_mean", "air")),
        "enclosures": ObjList({                              # REQ-031 enclosed air
            "object": K("str", REQUIRED),
            "air_changes_per_hour": K("float", REQUIRED, lo=0.0, hi=100.0),          # guard
            "h_inside_wm2k": K("float", 2.5, lo=0.0, lo_open=True, hi=50.0),         # guard
            "parts": K("strlist"),                           # REQ-037: the parts that bound the air (default all)
        }, default=()),
    }, conditional=True),
})

# Unit suffixes → (internal unit, factor). Absent suffixes are unitless.
# _deg is handled as radians conversion; _c stays °C (refraction input only).
SUFFIX_UNITS = {
    "_um": ("m", 1e-6), "_mm": ("m", 1e-3), "_m": ("m", 1.0),
    "_deg": ("rad", None), "_urad": ("rad", 1e-6),
    "_mk": ("K", 1e-3), "_k": ("K", 1.0), "_c": ("degC", 1.0),
    "_pct": ("", 1e-2), "_per_km": ("1/m", 1e-3), "_h": ("s", 3600.0), "_s": ("s", 1.0),
    "_hz": ("Hz", 1.0), "_mps": ("m/s", 1.0), "_hpa": ("hPa", 1.0),
    "_e": ("e-", 1.0), "_eps": ("e-/s", 1.0), "_dn": ("DN", 1.0),
}

# Keys whose value is a file or directory path (content goes into the config hash).
PATH_KEYS = ("scene.materials_db", "atmosphere.table.path", "solar.spectrum.table_path",
             "thermal.weather_path")
OBJECT_PATH_FIELDS = ("mesh_path", "temperature_map_path", "mapping_path")
