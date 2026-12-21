"""ConfigSchema: static registry of config keys (IF-01, REQ-001/REQ-025).

Every key declares type, SI unit, range, default and consuming modules. Keys ending in
``_deg`` are converted to radians during normalisation and stored under the ``_rad`` name.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

REQUIRED = object()


@dataclass(frozen=True)
class KeySpec:
    key: str
    type: str                      # float|int|bool|str|enum|vec2|vec3|int2|list|dict
    unit: str                      # SI unit, "1" for dimensionless, "deg" converted to rad
    default: Any = REQUIRED
    lo: float | None = None
    hi: float | None = None
    lo_open: bool = False
    hi_open: bool = False
    choices: tuple = ()
    nullable: bool = False
    consumers: tuple = ()
    truth: bool = True             # used by truth-mode path
    doc: str = ""
    # P1-3 (2026-12-05): a key the user did not give is left out of the normalized config (and so out of
    # config_hash); P0 configs keep their key set and hash
    omit_when_absent: bool = False

    @property
    def required(self) -> bool:
        return self.default is REQUIRED


@dataclass(frozen=True)
class ConfigSchema:
    keys: dict = field(default_factory=dict)

    def __contains__(self, key: str) -> bool:
        return key in self.keys

    def get(self, key: str) -> KeySpec | None:
        return self.keys.get(key)

    def leaf_prefixes(self) -> set:
        return {k for k, s in self.keys.items() if s.type in ("dict", "list")}


def _k(*args, **kw) -> KeySpec:
    return KeySpec(*args, **kw)


_SPECS = [
    # run
    _k("run.mode", "enum", "1", "truth", choices=("truth", "fast"), consumers=("IF-04", "IF-05", "IF-07")),
    _k("run.seed", "int", "1", 0, lo=0, hi=2 ** 63 - 1, consumers=("IF-09",)),
    _k("run.backend", "enum", "1", "auto", choices=("auto", "cpu", "gpu"), consumers=("IF-09",)),
    _k("run.gpu_fallback", "enum", "1", "allow", choices=("allow", "forbid"), consumers=("IF-09",)),
    # radar
    _k("radar.f_c_hz", "float", "Hz", lo=0.0, lo_open=True, consumers=("IF-04", "IF-05", "IF-06")),
    _k("radar.bandwidth_hz", "float", "Hz", lo=0.0, lo_open=True, consumers=("IF-04", "IF-05")),
    _k("radar.f_s_hz", "float", "Hz", lo=0.0, lo_open=True, consumers=("IF-04", "IF-05")),
    _k("radar.pulse_width_s", "float", "s", lo=1e-6, consumers=("IF-04",)),
    _k("radar.prf_hz", "float", "Hz", lo=0.0, lo_open=True, consumers=("IF-02",)),
    _k("radar.pt_w", "float", "W", lo=0.0, lo_open=True, consumers=("IF-04", "IF-06")),
    _k("radar.antenna_length_m", "float", "m", lo=0.0, lo_open=True, consumers=("IF-04", "IF-06")),
    _k("radar.antenna_height_m", "float", "m", lo=0.0, lo_open=True, consumers=("IF-04", "IF-06")),
    _k("radar.loss_db", "float", "dB", 0.0, lo=0.0, consumers=("IF-04", "IF-06")),
    _k("radar.noise_figure_db", "float", "dB", 3.0, lo=0.0, hi=15.0, consumers=("IF-04",)),
    _k("radar.look_angle_deg", "float", "deg", lo=15.0, hi=75.0, consumers=("IF-04",)),
    _k("radar.look_side", "enum", "1", "right", choices=("right", "left"), consumers=("IF-04",)),
    # P2-1 (2026-12-18, optional, omitted when absent): mount squint s_m, nose side + (attitude pointing only)
    _k("radar.mount_squint_deg", "float", "deg", None, lo=-45.0, hi=45.0, nullable=True, omit_when_absent=True,
       consumers=("IF-02", "IF-08")),
    # P1-2 (2026-12-07, optional, omitted when absent): one polarization channel per run, BSA (REQ-028)
    _k("radar.polarization", "enum", "1", None, choices=("HH", "HV", "VH", "VV"), nullable=True,
       omit_when_absent=True, consumers=("IF-01", "IF-03", "IF-07", "IF-09"),
       doc="radar channel of this run; absent = polarization-free run (P0/P1-3 behaviour)"),
    # receiver
    _k("receiver.filter.kind", "enum", "1", "ideal_nyquist", choices=("ideal_nyquist", "raised_cosine"),
       consumers=("IF-04", "IF-05")),
    _k("receiver.filter.rolloff", "float", "1", None, lo=0.0, hi=0.2, lo_open=True, nullable=True,
       consumers=("IF-04",)),
    # platform
    _k("platform.mode", "enum", "1", "straight_line", choices=("straight_line", "external", "flight_plan"),
       consumers=("IF-02",)),
    # P2-1: position_m and speed_mps are required unless mode = flight_plan (checked in normalize_config); a config
    # that gives them normalises exactly as before
    _k("platform.position_m", "vec3", "m", None, nullable=True, omit_when_absent=True, consumers=("IF-02",),
       doc="nominal platform ENU position at t = 0 (aperture centre); z = altitude"),
    _k("platform.speed_mps", "float", "m/s", None, lo=50.0, hi=300.0, nullable=True, omit_when_absent=True,
       consumers=("IF-02",)),
    _k("platform.heading_deg", "float", "deg", 0.0, consumers=("IF-02",),
       doc="flight direction, counter-clockwise from +x (East)"),
    _k("platform.n_pulses", "int", "1", None, lo=2, nullable=True, consumers=("IF-02",)),
    _k("platform.t0_s", "float", "s", None, nullable=True, consumers=("IF-02",),
       doc="first pulse time; default centres the aperture on t = 0"),
    _k("platform.external.source", "str", "1", None, nullable=True, consumers=("IF-02",),
       doc="npz file with t_s, pos_m, vel_mps"),
    # P2-1 (2026-12-18, optional, omitted when absent; defaults are filled where used, not in the normalized config)
    _k("platform.flight_plan", "dict", "1", None, nullable=True, omit_when_absent=True, consumers=("IF-01", "IF-02"),
       doc="{start, course_deg, airspeed_mps, wind?, segments, sample_rate_hz?, turbulence?} (REQ-051, REQ-052)"),
    _k("platform.attitude.antenna", "enum", "1", None, choices=("velocity", "body_fixed", "stabilized"),
       nullable=True, omit_when_absent=True, consumers=("IF-02", "IF-04", "IF-05", "IF-06"),
       doc="antenna pointing; absent = velocity (A9)"),
    # frame
    _k("frame.lat0_deg", "float", "deg", 0.0, lo=-90.0, hi=90.0, consumers=("IF-06",)),
    _k("frame.lon0_deg", "float", "deg", 0.0, lo=-180.0, hi=360.0, consumers=("IF-06",)),
    _k("frame.h0_m", "float", "m", 0.0, consumers=("IF-06",)),
    # scene
    _k("scene.targets", "list", "1", (), consumers=("IF-03",),
       doc="list of target dicts; field units are carried in the field names"),
    _k("scene.patterns", "list", "1", (), consumers=("IF-03",)),
    # P2-1 (2026-12-18, optional): synthetic targets and grid z read as ellipsoid height - h0 (REQ-054)
    _k("scene.earth_curvature", "bool", "1", None, nullable=True, omit_when_absent=True,
       consumers=("IF-01", "IF-03", "IF-05", "IF-06")),
    # P2-2 (2026-12-21, optional, omitted when absent): troposphere along the legs (REQ-057, REQ-058)
    _k("scene.atmosphere", "dict", "1", None, nullable=True, omit_when_absent=True,
       consumers=("IF-01", "IF-04", "IF-05", "IF-06", "IF-07"),
       doc="{refractivity {surface_n N-unit, scale_height_m m}?, gases {rho0_gm3 g/m3}?, rain {rate_mm_h mm/h, "
           "height_m m}?} (P22-D7)"),
    # P1-3 (2026-12-05, optional, omitted when absent)
    _k("scene.seed", "int", "1", None, lo=0, hi=2 ** 63 - 1, nullable=True, omit_when_absent=True,
       consumers=("IF-03", "IF-09"), doc="scene stream seed; default run.seed (REQ-017)"),
    _k("scene.epoch", "dict", "m", None, nullable=True, omit_when_absent=True, consumers=("IF-03", "IF-09"),
       doc="{sigma_m: [3] m >= 0, seed: int >= 0, targets: list[str] | None}: inter-pass displacement (REQ-018)"),
    # P1-1 (2026-12-10, optional, omitted when absent; defaults filled only when a raytracing key is given)
    _k("raytracing.max_order", "int", "1", None, nullable=True, omit_when_absent=True, consumers=("IF-01", "IF-10"),
       doc="interactions per path, 1 to 3; required with building or mesh targets (REQ-031)"),
    _k("raytracing.shadow", "bool", "1", None, nullable=True, omit_when_absent=True, consumers=("IF-10",)),
    _k("raytracing.update", "enum", "1", None, choices=("block", "pulse"), nullable=True, omit_when_absent=True,
       consumers=("IF-01", "IF-10")),
    # unit "degree" (not "deg"): kept in degrees, compared with the candidate sizes of REQ-035 and recorded as given
    _k("raytracing.block_deg", "float", "degree", None, nullable=True, omit_when_absent=True, consumers=("IF-01",)),
    _k("raytracing.ray_spacing_lambda", "float", "1", None, lo=0.0, hi=2.0, lo_open=True, nullable=True,
       omit_when_absent=True, consumers=("IF-10",)),
    # grid
    _k("grid.origin_m", "vec2", "m", consumers=("IF-05",)),
    _k("grid.spacing_m", "vec2", "m", consumers=("IF-05",)),
    _k("grid.size", "int2", "1", consumers=("IF-05",)),
    _k("grid.z_m", "float", "m", 0.0, consumers=("IF-05",)),
    # processing
    _k("processing.range_window.kind", "enum", "1", "uniform", choices=("uniform", "hamming", "taylor"),
       consumers=("IF-05",)),
    _k("processing.range_window.nbar", "int", "1", 5, lo=2, hi=64, consumers=("IF-05",)),
    _k("processing.range_window.sll_db", "float", "dB", -35.0, lo=-60.0, hi=-20.0, consumers=("IF-05",)),
    _k("processing.az_window.kind", "enum", "1", "uniform", choices=("uniform", "hamming", "taylor"),
       consumers=("IF-05",)),
    _k("processing.az_window.nbar", "int", "1", 5, lo=2, hi=64, consumers=("IF-05",)),
    _k("processing.az_window.sll_db", "float", "dB", -35.0, lo=-60.0, hi=-20.0, consumers=("IF-05",)),
    _k("processing.upsample", "int", "1", 8, lo=8, hi=64, consumers=("IF-05",)),
    _k("processing.interp_half_width_cells", "float", "resolution_cell", 1.0, lo=0.5, hi=8.0,
       consumers=("IF-05",)),
    _k("processing.processed_aperture_deg", "float", "deg", None, lo=0.0, hi=90.0, lo_open=True,
       hi_open=True, nullable=True, consumers=("IF-05",)),
    _k("processing.delay_model", "enum", "1", "auto", choices=("auto", "stop_and_go", "exact"),
       consumers=("IF-05",)),
    _k("processing.on_all_outside", "enum", "1", "error", choices=("error", "continue"), consumers=("IF-04",)),
    _k("processing.pulse_block", "int", "1", 64, lo=1, hi=1_000_000, consumers=("IF-04", "IF-05")),
    _k("processing.tile_pixels", "int", "1", 4096, lo=1024, hi=1 << 26, consumers=("IF-05",)),
    _k("processing.scatterer_chunk", "int", "1", None, lo=1024, hi=1 << 20, nullable=True, consumers=("IF-04",)),
    # None = min(os.cpu_count(), 8); the raw output is bit-identical for every value (REQ-023, REQ-024)
    _k("processing.workers", "int", "1", None, lo=1, hi=256, nullable=True, consumers=("IF-04",)),
    _k("processing.memory_budget_gb", "float", "GB", 8.0, lo=0.0, lo_open=True, consumers=("IF-04",)),
    # P2-2 (2026-12-21): BP and calibration undo the atmosphere with the same model (REQ-059); default true with
    # scene.atmosphere, not allowed without it
    _k("processing.atmosphere_compensation", "bool", "1", None, nullable=True, omit_when_absent=True,
       consumers=("IF-05", "IF-06")),
    _k("processing.subaperture", "list", "rad", None, nullable=True, omit_when_absent=True, consumers=("IF-05",),
       doc="[{center_deg, width_deg > 0}] (1..16), stored as {center_rad, width_rad} (REQ-015)"),
    # noise
    _k("noise.enable", "bool", "1", True, consumers=("IF-04",)),
    # synthesis
    _k("synthesis.method", "str", "1", "impulse_fft", consumers=("IF-04",)),
    _k("synthesis.params", "dict", "1", {}, consumers=("IF-04",),
       doc="validated against the selected RawSynthesizer params_schema"),
    _k("synthesis.gate_db", "float", "dB", None, hi=0.0, nullable=True, consumers=("IF-04",)),
    # calibration
    _k("calibration.tie_step_px", "int", "1", 32, lo=2, hi=4096, consumers=("IF-06",)),
    # output
    _k("output.products", "list", "1", ("raw", "slc", "beta0_db", "sigma0_db"), consumers=("IF-07",)),
    _k("output.format", "enum", "1", "npy", choices=("npy", "hdf5"), consumers=("IF-07",)),
]

DEFAULT_SCHEMA = ConfigSchema({s.key: s for s in _SPECS})

PRODUCT_NAMES = ("raw", "rc", "slc", "beta0_db", "sigma0_db", "slc_subaperture", "truth_maps",    # truth_maps: P1-4
                 "platform_attitude", "platform_flight")                                         # P2-1

# Per-kind target field schema: field -> (type, unit, required)
TARGET_FIELDS = {
    "point": {"id": ("str", "1", True), "kind": ("str", "1", True), "position_m": ("vec3", "m", True),
              "sigma_m2": ("float", "m^2", True), "pattern": ("str", "1", False),
              "microstructure": ("dict", "m", False),
              # P1-2: [[hh, hv], [vh, vv]], each element [re, im] (REQ-029)
              "scattering_matrix": ("list", "1", False)},
    "canonical": {"id": ("str", "1", True), "kind": ("str", "1", True), "position_m": ("vec3", "m", True),
                  "shape": ("str", "1", True), "dims_m": ("list", "m", True), "pattern": ("str", "1", False),
                  # P1-2: dihedral line-of-sight rotation psi, stored as orientation_rad (REQ-029)
                  "orientation_deg": ("float", "deg", False)},
    "surface": {"id": ("str", "1", True), "kind": ("str", "1", True), "polygon_m": ("list", "m", True),
                "z_m": ("float", "m", False), "sigma0_db": ("float", "dB", False),
                "density": ("int", "1", False), "pattern": ("str", "1", False),
                "texture": ("dict", "m", False), "microstructure": ("dict", "m", False),
                # P1-2: exactly one of sigma0_db and scattering (UF-01-04 key-combination rules)
                "scattering": ("dict", "m", False), "material": ("dict", "1", False)},
    # P1-1 (REQ-031): field rules in config/mesh.py (normalize_mesh_target)
    "building": {}, "mesh": {},
    # P1-4 (REQ-037): field rules in config/geo.py (normalize_geo_target)
    "geo": {},
    # P1-5 (REQ-044): field rules in config/volume.py (normalize_volume_target)
    "volume": {},
}
# P1-3 sub-fields (2026-12-05): field -> (type, unit, required)
TEXTURE_FIELDS = {"model": ("str", "1", False), "nu": ("float", "1", True), "patch_m": ("float", "m", True)}
MICROSTRUCTURE_FIELDS = {"m": ("int", "1", True), "size_m": ("list", "m", True)}
EPOCH_FIELDS = {"sigma_m": ("list", "m", True), "seed": ("int", "1", True), "targets": ("list", "1", False)}
SUBAPERTURE_FIELDS = {"center_deg": ("float", "deg", True), "width_deg": ("float", "deg", True)}
PATTERN_FIELDS = {"name": ("str", "1", True), "kind": ("str", "1", True), "normal": ("vec3", "1", False)}
# P1-2 sub-fields (2026-12-07): field -> (type, unit, required); complex values are [re, im]
SCATTERING_FIELDS = {"model": ("str", "1", True), "rms_height_m": ("float", "m", True),
                     "corr_length_m": ("float", "m", False), "correlation": ("str", "1", False),
                     "rho_hhvv": ("complex", "1", False)}
MATERIAL_FIELDS = {"name": ("str", "1", False), "soil": ("dict", "1", False), "water": ("dict", "1", False),
                   "eps": ("list", "1", False)}
SOIL_FIELDS = {"mv": ("float", "cm^3/cm^3", True), "sand_pct": ("float", "%", True), "clay_pct": ("float", "%", True)}
WATER_FIELDS = {"salinity_ppt": ("float", "ppt", True), "temp_c": ("float", "degC", True)}
SCATTERING_MODELS = ("spm", "oh")
CORRELATIONS = ("gaussian", "exponential")
MATERIAL_NAMES = ("soil", "water", "concrete", "asphalt", "metal")
