"""Common data types shared by all IFs (rd/if_list.md "공통 데이터형").

Arrays held by frozen containers are made read-only where the contract says the
object is immutable. Field names follow the IF contract; fields added beyond the
contract are optional and documented (additive extension only).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator, Mapping

import numpy as np


def _ro(a: np.ndarray) -> np.ndarray:
    a = np.asarray(a)
    if isinstance(a, np.memmap):
        return a
    a = a.view()
    a.flags.writeable = False
    return a


# --------------------------------------------------------------------- IF-01
@dataclass(frozen=True)
class ConfigValue:
    value: Any
    unit: str
    defaulted: bool


@dataclass(frozen=True)
class WindowSpec:
    kind: str = "uniform"            # uniform | hamming | taylor
    nbar: int | None = None
    sll_db: float | None = None

    def as_dict(self) -> dict:
        d: dict = {"kind": self.kind}
        if self.kind == "taylor":
            d["nbar"] = int(self.nbar)
            d["sll_db"] = float(self.sll_db)
        return d


@dataclass(frozen=True)
class ReceiverFilterSpec:
    kind: str = "ideal_nyquist"      # ideal_nyquist | raised_cosine
    rolloff: float | None = None

    def as_dict(self) -> dict:
        return {"kind": self.kind, "rolloff": self.rolloff}


@dataclass(frozen=True)
class DerivedQuantities:
    wavelength_m: float
    theta_az_3db_rad: float
    theta_el_3db_rad: float
    doppler_bw_hz: float
    slant_res_m: float
    ground_res_range_m: float
    az_res_m: float
    r_min_m: float
    r_max_m: float
    t_win_s: float
    n_fast: int
    n_rep: int
    n_pulses: int
    processed_aperture_rad: float
    resolution_cell_area_m2: float
    # additive fields
    chirp_rate_hz_per_s: float = 0.0
    slant_res_unit_m: float = 0.0       # c/(2B)
    ground_res_unit_m: float = 0.0      # c/(2B sin(theta_i))
    az_res_unit_m: float = 0.0          # lambda/(2 Psi)
    incidence_center_rad: float = 0.0
    t0_pulse_s: float = 0.0             # first pulse time
    speed_mps: float = 0.0
    # P1-3 (2026-12-05): trajectory-free cell area c/2B · λ/2Ψ and the processed sub-apertures
    density_cell_slant_m2: float = 0.0
    subapertures: tuple = ()
    # P1-2 (2026-12-07): run channel and theta_loc range (rad) of each scattering face (None = back-facing)
    polarization: str | None = None
    face_incidence_rad: dict = field(default_factory=dict)
    # P1-1 (2026-12-10): inline/file meshes, block size actually used (deg, None = pulse update or no mesh) and the
    # theta_loc range of each rough scattering face of a mesh target
    meshes: dict = field(default_factory=dict)
    raytracing_block_deg: float | None = None
    mesh_face_incidence_rad: dict = field(default_factory=dict)
    # P1-4 (2026-12-14): the GeoScene of a geo target (IF-11), None without one
    geo_scene: object | None = None
    # P1-5 (2026-12-17): rho_r * rho_az cell of the volume rows (= density_cell_slant_m2), None without volume rows
    volume_cell_m2: float | None = None
    # P2-1 (2026-12-18): generated flight (flight_plan only), pulse default rule and the ellipsoid-scene flag
    flight_states: object | None = None
    pulse_rule: str = "legacy"                 # legacy | beam_centre (beam_centre only with flight_plan)
    earth_curvature: bool = False
    # 3-Gate 2026-12-19: {file-mesh target id: reference point [3] (mean of the loaded ENU vertices)} for the
    # curvature move of file meshes; None without earth_curvature or file meshes
    curvature_mesh_refs: dict | None = None
    # P2-2 (2026-12-21): the atmosphere model (UF-04-21, None without scene.atmosphere) and the far-end receive
    # window extension in m (P22-D4, 0 without refractivity)
    atmosphere: object | None = None
    atmosphere_window_m: float = 0.0


@dataclass(frozen=True)
class SubapertureSpec:
    """Sub-aperture: pulses with |ψ − center| ≤ width/2 (ψ sign as UF-05-05: pixel ahead of platform is +)."""
    center_rad: float
    width_rad: float

    def as_dict(self) -> dict:
        return {"center_rad": float(self.center_rad), "width_rad": float(self.width_rad)}


@dataclass(frozen=True)
class ValidatedConfig:
    values: Mapping[str, ConfigValue]
    derived: DerivedQuantities
    config_hash: str
    warnings: tuple = ()

    def __getitem__(self, key: str) -> Any:
        return self.values[key].value

    def get(self, key: str, default: Any = None) -> Any:
        cv = self.values.get(key)
        return default if cv is None else cv.value

    def require_key(self, key: str) -> Any:
        return self.values[key].value

    def plain(self) -> dict:
        return {k: v.value for k, v in self.values.items()}


# --------------------------------------------------------------------- IF-02
@dataclass(frozen=True)
class EnuFrame:
    lat0_deg: float = 0.0
    lon0_deg: float = 0.0
    h0_m: float = 0.0


@dataclass(frozen=True)
class StateVectors:
    t_s: np.ndarray
    pos_m: np.ndarray
    vel_mps: np.ndarray
    # P2-1 (2026-12-18): attitude (roll, pitch, yaw rad, ZYX about NED(a)) and the input frame. Not part of to_bytes,
    # so input_hash keeps its definition (the npz bytes of the attitude columns are not hashed).
    attitude_rad: np.ndarray | None = None
    frame_in: str = "enu"                      # enu | ecef | geodetic | flight_plan

    def to_bytes(self) -> bytes:
        return (np.ascontiguousarray(self.t_s, dtype=np.float64).tobytes()
                + np.ascontiguousarray(self.pos_m, dtype=np.float64).tobytes()
                + np.ascontiguousarray(self.vel_mps, dtype=np.float64).tobytes())


@dataclass(frozen=True)
class PlatformState:
    t_s: np.ndarray
    pos_m: np.ndarray
    vel_mps: np.ndarray
    frame: EnuFrame
    source: str
    # P2-1 (2026-12-18, all optional): pulse attitude (roll, pitch, yaw rad, yaw continuous), pulse antenna axes
    # (rows a, e, d; only when attitude.antenna != velocity) and the aperture reference direction u_ref
    attitude_rad: np.ndarray | None = None
    antenna_axes: np.ndarray | None = None
    aperture_ref: np.ndarray | None = None

    @property
    def n_pulses(self) -> int:
        return int(self.t_s.shape[0])


@dataclass(frozen=True)
class FlightStates:
    """IF-02 -> IF-01 (P2-1): the generated flight at the generation sample rate (UF-02-08, UF-02-09)."""
    states: StateVectors                       # E, with attitude (nominal + perturbation)
    nominal_attitude_rad: np.ndarray           # [M,3] before the perturbation
    turbulence: dict | None                    # {delta_p_m [M,3] (air axes fwd, right, down), attitude_perturbation_rad
                                               #  [M,3], rms {position_m [3], attitude_rad [3]}} | None
    segments: tuple                            # ({kind, t_start_s, t_end_s, window_s}, ...)
    crab_rad: np.ndarray                       # [M] air-velocity direction minus ground track, right +
    nominal_pos_m: np.ndarray | None = None    # [M,3] E, before the turbulence


@dataclass(frozen=True)
class BeamCentre:
    """UF-02-12: per point, the pulse of minimum |u| and the squint of the line of sight to the point there."""
    pulse_index: np.ndarray                    # int64 [P]
    squint_rad: np.ndarray                     # float64 [P], ahead +
    u_min: np.ndarray                          # float64 [P]
    psi_first_rad: np.ndarray                  # float64 [P]
    psi_last_rad: np.ndarray                   # float64 [P]


# --------------------------------------------------------------------- IF-03
@dataclass(frozen=True)
class TargetRecord:
    id: str
    kind: str                         # point | surface | canonical
    index: slice
    nominal_pos_m: np.ndarray
    sigma_m2: float | None = None
    sigma0_db: float | None = None
    polygon_m: np.ndarray | None = None
    pattern: str | None = None
    # P1-3 optional fields (2026-12-05)
    normal: np.ndarray | None = None
    area_true_m2: float | None = None
    density_rule: str | None = None
    n_points: int | None = None
    texture: dict | None = None
    microstructure: dict | None = None
    epoch_sigma_m: np.ndarray | None = None
    # P1-2 optional fields (2026-12-07)
    material: "MaterialRecord | None" = None
    scattering: "ScatteringSpec | None" = None
    scattering_matrix: np.ndarray | None = None
    channel: str | None = None
    # P1-1 optional fields (2026-12-10): mesh targets (kind building | mesh)
    n_triangles: int | None = None
    faces: tuple | None = None            # per-face TargetRecord (id = face_id) of a mesh target
    source: Any = None                    # "building" | "inline" | {file, sha256, units_m, transform}
    # P1-5 optional fields (2026-12-17): canopy volume rows and land-cover classes
    volume: dict | None = None            # {canopy_height_m, extinction_db_per_m, gamma0_db, density, n_volume, volume_index}
    land_cover: dict | None = None        # geo terrain: {class_sub_scatterers, class_volume_scatterers}

    def summary(self) -> dict:
        d = {"id": self.id, "kind": self.kind, "index": [self.index.start, self.index.stop],
             "nominal_pos_m": [float(v) for v in self.nominal_pos_m]}
        if self.sigma_m2 is not None:
            d["sigma_m2"] = float(self.sigma_m2)
        if self.sigma0_db is not None:
            d["sigma0_db"] = float(self.sigma0_db)
        if self.polygon_m is not None:
            d["polygon_m"] = [[float(c) for c in v] for v in self.polygon_m]
        if self.pattern is not None:
            d["pattern"] = self.pattern
        for name in ("normal", "epoch_sigma_m"):
            v = getattr(self, name)
            if v is not None:
                d[name] = [float(c) for c in v]
        if self.area_true_m2 is not None:
            d["area_true_m2"] = float(self.area_true_m2)
        if self.density_rule is not None:
            d["density_rule"] = self.density_rule
        if self.n_points is not None:
            d["n_points"] = int(self.n_points)
        if self.texture is not None:
            d["texture"] = _plain(self.texture)
        if self.microstructure is not None:
            d["microstructure"] = _plain(self.microstructure)
        if self.material is not None:
            d["material"] = self.material.summary()
        if self.scattering is not None:
            d["scattering"] = self.scattering.summary()
        if self.scattering_matrix is not None:
            m = np.asarray(self.scattering_matrix, dtype=np.complex128)
            d["scattering_matrix"] = [[[float(m[i, j].real), float(m[i, j].imag)] for j in range(2)] for i in range(2)]
        if self.channel is not None:
            d["channel"] = self.channel
        if self.n_triangles is not None:
            d["n_triangles"] = int(self.n_triangles)
        if self.faces is not None:
            d["faces"] = [f.id for f in self.faces]
        if self.source is not None:
            d["source"] = _plain(self.source)
        if self.volume is not None:
            v = dict(self.volume)
            if isinstance(v.get("volume_index"), slice):
                v["volume_index"] = [v["volume_index"].start, v["volume_index"].stop]
            d["volume"] = _plain(v)
        if self.land_cover is not None:
            d["land_cover"] = _plain(self.land_cover)
        return d


def _plain(v):
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [_plain(x) for x in (v.tolist() if isinstance(v, np.ndarray) else v)]
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    return v


@dataclass(frozen=True)
class PolarimetricSet:
    """IF-08 (P1-2 2026-12-07): runs of one scene that differ only in radar.polarization (2 to 4 channels)."""
    bundles: dict
    scatterers: dict
    platform_state: Any
    validated_config: dict


@dataclass(frozen=True)
class MaterialRecord:
    """Complex permittivity record (UF-03-12, P1-2 2026-12-07; Q-28).

    eps = eps' - j eps'' (e^{jwt} convention, Im <= 0); None for a perfect conductor (metal).
    model in {hallikainen1985, klein_swift1977, itu_p2040_4, pec, user}.
    """
    name: str
    eps: complex | None
    pec: bool
    model: str
    extrapolated: bool = False

    def summary(self) -> dict:
        d = {"name": self.name, "model": self.model, "extrapolated": bool(self.extrapolated), "pec": bool(self.pec)}
        if self.eps is not None:
            d["eps"] = [float(self.eps.real), float(self.eps.imag)]
        return d


@dataclass(frozen=True)
class ScatteringSpec:
    """Surface roughness model (P1-2 2026-12-07): model in {spm, oh}; P1-5 (2026-12-17) bragg_wind (Elfouhaily
    wind sea, rms_height_m = sqrt(int S dk) of that spectrum, used only by the coherent reflection of IF-10)."""
    model: str
    rms_height_m: float
    corr_length_m: float | None = None
    correlation: str | None = None
    rho_hhvv: complex | None = None
    u10_m_s: float | None = None              # P1-5 bragg_wind
    wind_dir_rad: float | None = None         # P1-5 bragg_wind: direction the wind blows from, from north clockwise

    def summary(self) -> dict:
        if self.model == "bragg_wind":
            return {"model": self.model, "u10_m_s": float(self.u10_m_s),
                    "wind_dir_deg": float(np.degrees(self.wind_dir_rad)), "rms_height_m": float(self.rms_height_m)}
        d = {"model": self.model, "rms_height_m": float(self.rms_height_m)}
        if self.corr_length_m is not None:
            d["corr_length_m"] = float(self.corr_length_m)
        if self.correlation is not None:
            d["correlation"] = self.correlation
        if self.rho_hhvv is not None:
            d["rho_hhvv"] = [float(complex(self.rho_hhvv).real), float(complex(self.rho_hhvv).imag)]
        return d


@dataclass(frozen=True)
class FaceFrame:
    """Planar face frame (UF-03-06): right-handed orthonormal u, v, normal; normal = Newell (CCW front side)."""
    origin_m: np.ndarray
    u: np.ndarray
    v: np.ndarray
    normal: np.ndarray
    uv_m: np.ndarray
    area_m2: float
    planarity_m: float

    def to_uv(self, pos_m: np.ndarray) -> np.ndarray:
        d = np.asarray(pos_m, dtype=np.float64) - self.origin_m
        return np.column_stack([d @ self.u, d @ self.v])

    def to_xyz(self, uv: np.ndarray) -> np.ndarray:
        uv = np.asarray(uv, dtype=np.float64)
        return self.origin_m + uv[:, :1] * self.u + uv[:, 1:2] * self.v


@dataclass(frozen=True)
class Scatterers:
    pos_m: np.ndarray
    sigma_m2: np.ndarray
    phase0_rad: np.ndarray
    pattern_id: np.ndarray
    patterns: tuple = ()
    targets: tuple = ()
    pattern_refs: tuple = ()          # per-target pattern name (pre-assembly)
    # P1-2 (2026-12-07): (phi', phi'') [N, 2] rad of scattering-face points, other rows 0; None without polarization
    pol_phase_rad: np.ndarray | None = None
    # P1-1 (2026-12-10): SceneMesh triangle of each mesh point (-1 elsewhere; None without mesh targets); the IF-10
    # visibility / block gating; number of IF-03 rows (rows >= n_base are equivalent scatterers)
    tri_id: np.ndarray | None = None
    illumination: "Illumination | None" = None
    n_base: int | None = None
    # P1-5 (2026-12-17): canopy attenuation of single-bounce rows, dipole directions of volume rows, the volume rows
    canopy: "CanopyRows | None" = None
    dipole_u: np.ndarray | None = None
    volume_rows: slice | None = None

    @property
    def n(self) -> int:
        return int(self.pos_m.shape[0])

    @staticmethod
    def empty() -> "Scatterers":
        return Scatterers(np.zeros((0, 3)), np.zeros(0), np.zeros(0), np.zeros(0, np.int32))


@dataclass(frozen=True)
class CanopyRows:
    """P1-5 (UF-03-05): per-row canopy layer of the IF-03 rows (length N_base). Row n, pulse k: power factor
    exp(-2 kappa d / (n . los)) (UF-04-17); depth 0 = no canopy."""
    depth_m: np.ndarray                   # float64 [N] >= 0
    layer_normal: np.ndarray              # float64 [N, 3] unit
    kappa_np_per_m: np.ndarray            # float64 [N] >= 0


# --------------------------------------------------------------------- P1-1 mesh and ray tracing (2026-12-10)
@dataclass(frozen=True)
class MeshSource:
    """IF-01 (UF-01-09): inline or file mesh in ENU metres."""
    kind: str                             # inline | obj | stl
    vertices_m: np.ndarray
    triangles: np.ndarray
    tri_group: np.ndarray
    group_names: tuple
    sha256: str | None = None
    file: str | None = None
    units_m: float | None = None
    transform: dict | None = None
    n_skipped_statements: int = 0
    normal_mismatch_fraction: float | None = None

    def source_record(self):
        if self.file is None:
            return "inline"
        return {"file": self.file, "sha256": self.sha256, "units_m": self.units_m, "transform": self.transform}


@dataclass(frozen=True)
class MeshFace:
    """IF-03: one face of the scene mesh (building polygon, mesh group or flat surface target)."""
    face_id: str
    target_id: str
    surface: str                          # rough | smooth
    sigma0_db: float | None = None
    scattering: ScatteringSpec | None = None
    material: MaterialRecord | None = None
    normal: np.ndarray | None = None      # planar faces only

    @property
    def reflector(self) -> bool:          # Q-35: only faces with a material reflect
        return self.material is not None

    @property
    def rms_height_m(self) -> float:
        return float(self.scattering.rms_height_m) if self.scattering is not None else 0.0


@dataclass(frozen=True)
class SceneMesh:
    """IF-03 (UF-03-20): triangles of mesh targets and flat surface targets; independent of the trajectory."""
    vertices_m: np.ndarray                # float64 [V, 3]
    triangles: np.ndarray                 # int32 [T, 3], counter-clockwise from outside
    tri_normal: np.ndarray                # float64 [T, 3]
    tri_area_m2: np.ndarray               # float64 [T]
    tri_face: np.ndarray                  # int32 [T]
    faces: tuple                          # MeshFace

    @property
    def n_triangles(self) -> int:
        return int(self.triangles.shape[0])

    def bbox(self) -> tuple[np.ndarray, np.ndarray]:
        return self.vertices_m.min(axis=0), self.vertices_m.max(axis=0)


@dataclass(frozen=True)
class BlockPlan:
    """IF-10 (UF-10-01)."""
    update: str                           # block | pulse
    block_deg: float | None
    block_of_pulse: np.ndarray            # int32 [K]
    center_pulse: np.ndarray              # int32 [B]
    radar_pos_m: np.ndarray               # float64 [B, 3]
    ref_point_m: np.ndarray               # float64 [3]
    angle_rad: np.ndarray                 # float64 [K], accumulated squint angle

    @property
    def n_blocks(self) -> int:
        return int(self.center_pulse.shape[0])


@dataclass(frozen=True)
class VisibilityMask:
    """IF-10: packed visibility bits [N, ceil(B/8)], little bit order, 1 = visible."""
    bits: np.ndarray
    n_blocks: int

    @staticmethod
    def pack(v: np.ndarray) -> "VisibilityMask":
        v = np.asarray(v, dtype=bool)
        return VisibilityMask(np.packbits(v, axis=1, bitorder="little"), int(v.shape[1]))

    def unpack(self, rows: slice | None = None, blocks=None) -> np.ndarray:
        """uint8 [n, b] of the given rows (slice) and block indices (array or slice; default all)."""
        b = self.bits if rows is None else self.bits[rows]
        if blocks is None:
            blocks = np.arange(self.n_blocks)
        elif isinstance(blocks, slice):
            blocks = np.arange(self.n_blocks)[blocks]
        blocks = np.asarray(blocks, dtype=np.int64)
        return (b[:, blocks >> 3] >> (blocks & 7).astype(np.uint8)) & 1


@dataclass(frozen=True)
class Illumination:
    """IF-10: per-pulse factor f(n, k). Rows < n_base follow the visibility bits, later rows are on for block_of_pulse
    in [row_blocks[n, 0], row_blocks[n, 1])."""
    block_of_pulse: np.ndarray            # int32 [K]
    visibility: VisibilityMask
    row_blocks: np.ndarray                # int32 [N, 2], (-1, -1) for rows < n_base


@dataclass(frozen=True)
class EquivalentScatterers:
    """IF-10: multi-bounce returns as point scatterers of the run channel."""
    pos_m: np.ndarray                     # float64 [M, 3]
    amp_m: np.ndarray                     # complex128 [M], |amp|^2 = RCS m^2
    order: np.ndarray                     # int8 [M]
    kind: np.ndarray                      # int8 [M], 0 = coherent chain, 1 = mixed path
    block_range: np.ndarray               # int32 [M, 2]
    path_tri: np.ndarray                  # int32 [M, 3]
    scat_index: np.ndarray                # int64 [M]

    @property
    def n(self) -> int:
        return int(self.pos_m.shape[0])

    @staticmethod
    def empty() -> "EquivalentScatterers":
        return EquivalentScatterers(np.zeros((0, 3)), np.zeros(0, np.complex128), np.zeros(0, np.int8),
                                    np.zeros(0, np.int8), np.zeros((0, 2), np.int32), np.zeros((0, 3), np.int32),
                                    np.zeros(0, np.int64))

    @staticmethod
    def concat(parts) -> "EquivalentScatterers":
        parts = [p for p in parts if p.n]
        if not parts:
            return EquivalentScatterers.empty()
        return EquivalentScatterers(*(np.concatenate([getattr(p, f) for p in parts]) for f in (
            "pos_m", "amp_m", "order", "kind", "block_range", "path_tri", "scat_index")))

    def take(self, idx) -> "EquivalentScatterers":
        return EquivalentScatterers(*(getattr(self, f)[idx] for f in (
            "pos_m", "amp_m", "order", "kind", "block_range", "path_tri", "scat_index")))


@dataclass(frozen=True)
class RaytracingSummary:
    shadow: bool
    max_order: int
    update: str
    block_deg: float | None
    ray_spacing_lambda: float
    cell_m: float
    n_blocks: int
    block_center_pulses: tuple
    rays_by_order: dict
    equivalents_by_order: dict
    families: dict
    grazing: dict
    n_occluded_pairs: int
    bvh: dict
    stage_s: dict

    def as_dict(self) -> dict:
        return {"shadow": bool(self.shadow), "max_order": int(self.max_order), "update": self.update,
                "block_deg": None if self.block_deg is None else float(self.block_deg),
                "ray_spacing_lambda": float(self.ray_spacing_lambda), "cell_m": float(self.cell_m),
                "n_blocks": int(self.n_blocks), "block_center_pulses": [int(x) for x in self.block_center_pulses],
                "rays_by_order": {str(k): int(v) for k, v in sorted(self.rays_by_order.items())},
                "equivalents_by_order": {str(k): int(v) for k, v in sorted(self.equivalents_by_order.items())},
                "families": {k: {"order": int(v["order"]), "n_paths": int(v["n_paths"]),
                                 "sum_abs2_m2": float(v["sum_abs2_m2"])} for k, v in sorted(self.families.items())},
                "grazing": {k: float(v) for k, v in sorted(self.grazing.items())},
                "n_occluded_pairs": int(self.n_occluded_pairs), "bvh": {k: int(v) for k, v in self.bvh.items()},
                "stage_s": {k: float(v) for k, v in self.stage_s.items()}}


@dataclass(frozen=True)
class TracedScene:
    scatterers: Scatterers
    blocks: BlockPlan
    equivalents: EquivalentScatterers
    summary: RaytracingSummary


# --------------------------------------------------------------------- IF-11 / IF-12 (P1-4, 2026-12-14)
@dataclass(frozen=True)
class GeoRaster:
    """IF-11 (UF-11-01): single-band DEM with post coordinates (UTM m or EPSG 4326 deg)."""
    heights: np.ndarray                   # float32 [rows, cols], m
    post_x: np.ndarray                    # float64 [cols]
    post_y: np.ndarray                    # float64 [rows]
    crs: int
    nodata: float | None
    raster_type: str                      # point | area
    file: str
    sha256: str


@dataclass(frozen=True)
class GeoBuildingRow:
    """IF-11 (UF-11-02): one row of a GeoPackage building table; attributes as stored."""
    fid: int
    osm_id: str | None
    building: str | None
    height_raw: str | None
    levels_raw: str | None
    geom_type: str
    parts: list                           # [[outer float64 [n, 2], inner ...], ...] in the input CRS


@dataclass(frozen=True)
class BuildingRecord:
    """IF-11 (UF-11-06): what was made of one building part, written to metadata.scene_geo.buildings."""
    id: str
    osm_id: str | None
    building: str | None
    height_m: float | None
    height_source: str | None             # osm_height | levels | default
    levels: int | None
    base_z_m: float | None
    roof_z_m: float | None
    holes: int
    included: bool
    reason: str | None

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("id", "osm_id", "building", "height_m", "height_source", "levels", "base_z_m",
                                              "roof_z_m", "holes", "included", "reason")}


@dataclass(frozen=True)
class GeoScene:
    """IF-11 (UF-11-07): terrain mesh and LOD1 buildings of a geo target in the local ENU of the frame."""
    geo_id: str
    terrain: MeshSource                   # kind geo_dem, group ground
    terrain_dem_index: np.ndarray         # int32 [V, 2], source DEM (row, col) of each vertex
    buildings: tuple                      # building target dicts (REQ-031 form), included buildings only
    footprints_xy: tuple                  # float64 [n, 2] per included building
    records: tuple                        # BuildingRecord per table row part, table order
    source: dict                          # {dem: {file, sha256, crs}, buildings: {file, sha256, crs, table}}
    region: dict                          # {center_lat_deg, center_lon_deg, size_m}
    terrain_info: dict                    # {n_cells, n_triangles, height_range_m, dem_cells_with_buildings}
    timing_s: dict = field(default_factory=dict, compare=False)   # {read, terrain, buildings}; not in metadata
    land_cover: Any = None                # P1-5 (UF-11-07): geo.landcover.LandCover of the land_cover key, else None
    frame: "EnuFrame | None" = None       # P1-5: the frame the GeoScene was built in (land-cover lookups)

    def as_metadata(self, frame) -> dict:
        d = {"source": self.source, "origin": {"lat0_deg": frame.lat0_deg, "lon0_deg": frame.lon0_deg,
                                              "h0_m": frame.h0_m},
             "region": self.region, "terrain": self.terrain_info, "buildings": [r.as_dict() for r in self.records]}
        if self.land_cover is not None:                     # P1-5 (UF-07-02)
            d["land_cover"] = self.land_cover.as_metadata()
        return d


@dataclass(frozen=True)
class TruthMaps:
    """IF-12 (UF-12-04): truth maps on the SLC grid."""
    terrain_height_m: np.ndarray          # float32 [Ny, Nx], NaN = no terrain point
    building: np.ndarray                  # int32 [Ny, Nx], 0 or 1-based index into GeoScene.records
    shadow: np.ndarray                    # uint8 [Ny, Nx]
    layover: np.ndarray                   # uint8 [Ny, Nx]
    material: np.ndarray                  # uint8 [Ny, Nx], 0 none, 1 ground, 2 roof, 3 wall
    legend: dict
    track_origin_m: np.ndarray            # float64 [3]
    track_dir: np.ndarray                 # float64 [3]
    terrain_foldover_pixels: int
    omitted_targets: tuple = ()           # ids of the other scene targets, which the maps leave out (IF-12)
    # P1-5 (UF-12-05): with land cover, material also takes 4 vegetation and 5 water, plus two maps
    canopy_height_m: np.ndarray | None = None     # float32 [Ny, Nx] m, h_v of the terrain point, 0 outside vegetation
    land_cover_code: np.ndarray | None = None     # uint8 [Ny, Nx], class code of the terrain point (material 1, 4, 5)

    ARRAYS = ("truth_terrain_height_m", "truth_building", "truth_shadow", "truth_layover", "truth_material")
    LAND_COVER_ARRAYS = ("truth_canopy_height_m", "truth_land_cover_code")

    def arrays(self) -> dict:
        d = {"truth_terrain_height_m": self.terrain_height_m, "truth_building": self.building,
             "truth_shadow": self.shadow, "truth_layover": self.layover, "truth_material": self.material}
        if self.canopy_height_m is not None:
            d["truth_canopy_height_m"] = self.canopy_height_m
            d["truth_land_cover_code"] = self.land_cover_code
        return d

    def as_metadata(self) -> dict:
        return {"legend": self.legend, "track_origin_m": [float(v) for v in self.track_origin_m],
                "track_dir": [float(v) for v in self.track_dir], "terrain_foldover_pixels": int(self.terrain_foldover_pixels),
                "omitted_targets": list(self.omitted_targets)}


# --------------------------------------------------------------------- IF-04
@dataclass(frozen=True)
class RangeGain:
    window: WindowSpec
    peak_gain: float
    noise_gain: float
    broadening: float
    loss_db: float
    convention: str
    # additive: continuous spectral density G(f) of the unit-echo range response,
    # r(t) = integral G(f) exp(j2 pi f t) df ; used by IF-06 Parseval calibration.
    spectrum_f_hz: np.ndarray | None = field(default=None, repr=False, compare=False)
    spectrum_density: np.ndarray | None = field(default=None, repr=False, compare=False)

    def as_dict(self) -> dict:
        return {"window": self.window.as_dict(), "peak_gain": float(self.peak_gain),
                "noise_gain": float(self.noise_gain), "broadening": float(self.broadening),
                "loss_db": float(self.loss_db), "convention": self.convention}


@dataclass(frozen=True)
class EchoStats:
    n_outside_window: int
    n_gated_pairs: int
    pulse_peak_amp: np.ndarray


@dataclass(frozen=True)
class SynthesisInfo:
    method: str
    version: str
    params: dict
    gate_db: float | None
    n_gated_pairs: int
    declared_assumptions: tuple

    def as_dict(self) -> dict:
        return {"method": self.method, "version": self.version, "params": dict(self.params),
                "gate_db": self.gate_db, "n_gated_pairs": int(self.n_gated_pairs),
                "declared_assumptions": list(self.declared_assumptions)}


@dataclass
class SynthesisReport:
    n_outside_window: int
    n_gated_pairs: int
    pulse_peak_amp: np.ndarray
    diagnostics: dict


@dataclass(frozen=True)
class PulseContributions:
    k: slice
    scat_index: np.ndarray
    pulse_index: np.ndarray
    amp_sqrt_w: np.ndarray
    tau0_s: np.ndarray
    tau_rate: np.ndarray
    phase0_rad: np.ndarray

    @property
    def m(self) -> int:
        return int(self.scat_index.shape[0])


@dataclass(frozen=True)
class RadarParams:
    Pt_w: float
    L_a_m: float
    H_a_m: float
    loss_db: float
    f_c_hz: float
    look_angle_rad: float
    look_side: str


@dataclass(frozen=True)
class TimeAxis:
    t_win_s: float
    f_s_hz: float
    n_fast: int


@dataclass(frozen=True)
class EchoData:
    kind: str
    data: np.ndarray
    t0_s: float
    f_s_hz: float
    waveform: Any
    synthesis: SynthesisInfo | None
    receiver_filter: ReceiverFilterSpec | None
    noise_enabled: bool
    noise_power_w: float
    stats: EchoStats
    rc_gain: RangeGain | None = None


@dataclass(frozen=True)
class BackendHandle:
    kind: str
    xp: Any


# --------------------------------------------------------------------- IF-05
@dataclass(frozen=True)
class BPGrid:
    x_m: np.ndarray
    y_m: np.ndarray
    z_m: Any                      # float or ndarray [Ny, Nx]
    frame: EnuFrame

    @property
    def shape(self) -> tuple[int, int]:
        return (int(self.y_m.shape[0]), int(self.x_m.shape[0]))

    @property
    def dx(self) -> float:
        return float(self.x_m[1] - self.x_m[0])

    @property
    def dy(self) -> float:
        return float(self.y_m[1] - self.y_m[0])

    def z_at(self, rows: slice, cols: slice) -> np.ndarray:
        ny = len(range(*rows.indices(self.y_m.shape[0])))
        nx = len(range(*cols.indices(self.x_m.shape[0])))
        if np.ndim(self.z_m) == 0:
            return np.full((ny, nx), float(self.z_m))
        return np.asarray(self.z_m, dtype=np.float64)[rows, cols]

    def tile_xyz(self, tile: tuple[slice, slice]) -> np.ndarray:
        """UF-05-04: pixel ENU coordinates of a tile, row-major, float64 [n_pix, 3]."""
        rows, cols = tile
        yy, xx = np.meshgrid(self.y_m[rows], self.x_m[cols], indexing="ij")
        zz = self.z_at(rows, cols)
        return np.stack([xx.ravel(), yy.ravel(), zz.ravel()], axis=1).astype(np.float64)

    def as_dict(self) -> dict:
        return {"origin_m": [float(self.x_m[0]), float(self.y_m[0])],
                "spacing_m": [self.dx, self.dy], "size": [int(self.x_m.size), int(self.y_m.size)],
                "z_m": float(self.z_m) if np.ndim(self.z_m) == 0 else "map",
                "frame": {"lat0_deg": self.frame.lat0_deg, "lon0_deg": self.frame.lon0_deg,
                          "h0_m": self.frame.h0_m}}


@dataclass(frozen=True)
class DelayBudget:
    residual_rad: float
    shift_px: float
    coupling_shift_px: float = 0.0
    detail: str = ""

    def as_dict(self) -> dict:
        return {"residual_rad": float(self.residual_rad), "shift_px": float(self.shift_px),
                "coupling_shift_px": float(self.coupling_shift_px), "detail": self.detail}


@dataclass(frozen=True)
class SLCImage:
    slc: np.ndarray
    grid: BPGrid
    range_gain: RangeGain
    az_window: WindowSpec
    upsample: int
    processing_delay_model: str
    delay_budget: DelayBudget
    interp_half_width_cells: float = 1.0
    bp_backend: str = "cpu"       # "cpu" | "gpu": where UF-05-07 accumulated the pixels
    # P1-3 (2026-12-05): complex64 [L, Ny, Nx] sub-aperture SLCs (UF-05-11) in subapertures order, else None
    slc_subaperture: np.ndarray | None = None
    subapertures: tuple = ()
    # P2-2 (2026-12-21): True/False when scene.atmosphere is present (P22-D5), None without it
    atmosphere_compensated: bool | None = None


# --------------------------------------------------------------------- IF-06
@dataclass(frozen=True)
class GeoGrid:
    tie_step_px: int
    lat_deg: np.ndarray
    lon_deg: np.ndarray
    h_m: np.ndarray
    rows: np.ndarray = field(default=None)
    cols: np.ndarray = field(default=None)


@dataclass(frozen=True)
class CalibratedImage:
    beta0_db: np.ndarray
    sigma0_db: np.ndarray
    incidence_rad: np.ndarray
    cal_map: np.ndarray
    cal_derivation: dict
    geo: GeoGrid


# --------------------------------------------------------------------- IF-07
@dataclass(frozen=True)
class FileEntry:
    name: str
    path: Path
    shape: tuple
    dtype: str
    sha256: str

    def as_dict(self) -> dict:
        return {"name": self.name, "path": self.path.name, "shape": list(self.shape),
                "dtype": self.dtype, "sha256": self.sha256}


@dataclass(frozen=True)
class ProductBundle:
    output_dir: Path
    files: tuple
    metadata_path: Path

    def file(self, name: str) -> FileEntry | None:
        for f in self.files:
            if f.name == name:
                return f
        return None


# --------------------------------------------------------------------- IF-09
@dataclass(frozen=True)
class RunResult:
    bundle: ProductBundle
    input_hash: str
    backend_used: str
    warnings: list
    metrics_path: Path | None = None
    benchmark_path: Path | None = None
    stage_records: tuple = ()


@dataclass(frozen=True)
class CoherenceEstimate:
    """IF-08 (2026-12-05): |γ| ∈ [0, 1], mean phase ∈ (−π, π], independent cells and their pixel step."""
    abs_gamma: float
    mean_phase_rad: float
    n_cells: int
    step_px: tuple

    def as_dict(self) -> dict:
        return {"abs_gamma": float(self.abs_gamma), "mean_phase_rad": float(self.mean_phase_rad),
                "n_cells": int(self.n_cells), "step_px": [int(s) for s in self.step_px]}


@dataclass(frozen=True)
class AtmosphereModel:
    """P2-2 (UF-04-21): the atmosphere of one run, a deterministic function of scene.atmosphere and f_c.

    refractivity {surface_n, scale_height_m} | None; gases {rho0_gm3, h_m [M], cum_db [M], gamma_surface_db_per_m}
    | None (cum_db = integral of gamma_gas dh from 0, dB, on h_m = 0, 10, ..., 100 000 m); rain {rate_mm_h, height_m,
    k_h, alpha_h, k_v, alpha_v} | None (P.838-3 coefficients at f_c)."""
    frame: EnuFrame
    earth_curvature: bool
    f_c_hz: float
    refractivity: dict | None = None
    gases: dict | None = None
    rain: dict | None = None


@dataclass(frozen=True)
class LegAtmosphere:
    """P2-2 (UF-04-25): per pair (delta_tau_s, amp_factor) [k, n_c]; diagnostics [2, k, n_c] (tx, rx legs)."""
    delta_tau_s: Any
    amp_factor: Any
    excess_path_m: Any = None
    attenuation_db: Any = None
    sin_elev: Any = None


@dataclass(frozen=True)
class StageRecord:
    stage: str
    wall_s: float
    peak_host_mem_b: int
    peak_device_mem_b: int | None
    backend_used: str
    status: str = "ok"


__all__ = [n for n in dir() if n[0].isupper()] + ["_ro"]


def iter_none() -> Iterator:  # pragma: no cover - helper for typing
    return iter(())
