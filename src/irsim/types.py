"""Shared data types (rd/ir/if_list.md 공유 자료형).

Arrays stored in these types are made read-only on construction where the
contract says the value is immutable for the rest of the run.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from types import MappingProxyType
from typing import Any, Mapping

import numpy as np


def ro(a) -> np.ndarray:
    """Return a read-only float/int array view (copy when the input is writable elsewhere)."""
    arr = np.array(a, copy=True)
    arr.flags.writeable = False
    return arr


@dataclass(frozen=True)
class IrConfigValue:
    """One normalized config value. ``unit`` is the internal SI unit ("" if dimensionless)."""

    value: Any
    unit: str
    defaulted: bool
    source: str | None = None


@dataclass(frozen=True)
class SpectralGrid:
    """Uniform spectral grid with composite-Simpson weights (UF-01-04)."""

    lam_m: np.ndarray            # float64 [L], L odd
    w_quad: np.ndarray           # float64 [L], Δλ/3·(1,4,2,…,4,1), Σ = λmax − λmin
    resp_rel: np.ndarray         # float64 [L] ∈ [0, 1]
    qe: np.ndarray | None = None             # photon
    absorptance: np.ndarray | None = None    # bolometer

    @property
    def n(self) -> int:
        return int(self.lam_m.shape[0])


@dataclass(frozen=True)
class IrDerived:
    ifov_rad: float
    gsd_aim_m: tuple[float, float]
    view_zenith_range_rad: tuple[float, float]
    margin_px: int
    spectral: SpectralGrid
    band: str


@dataclass(frozen=True)
class ValidatedIrConfig:
    values: Mapping[str, IrConfigValue]
    config_hash: str
    derived: IrDerived
    phase: str                   # "P0" | "P1"

    def get(self, key: str, default: Any = None) -> Any:
        v = self.values.get(key)
        return default if v is None else v.value

    def has(self, key: str) -> bool:
        return key in self.values


@dataclass(frozen=True)
class SunState:
    zenith_rad: float
    azimuth_rad: float
    dir_enu: np.ndarray          # float64 [3], ground → sun unit vector
    earth_sun_au: float
    below_horizon: bool


@dataclass(frozen=True)
class CameraPose:
    origin_m: np.ndarray         # float64 [3]
    R_cam2enu: np.ndarray        # float64 [3,3], columns (r̂, d̂, f̂)
    focal_m: float
    pitch_m: float
    nx: int
    ny: int


@dataclass(frozen=True)
class FrameSet:
    t_s: np.ndarray              # float64 [K]
    t_utc: tuple[datetime, ...]
    pos_m: np.ndarray            # float64 [K,3]
    poses: tuple[CameraPose, ...]
    suns: tuple[SunState, ...]
    up_ref: np.ndarray = field(default_factory=lambda: ro(np.array([0.0, 0.0, 1.0])))

    @property
    def k(self) -> int:
        return int(self.t_s.shape[0])


@dataclass(frozen=True)
class SceneMesh:
    """All object triangles in ENU (IF-02). F = 0 is a valid empty scene."""

    vertices: np.ndarray             # float64 [V,3] m
    faces: np.ndarray                # int32 [F,3]
    normal: np.ndarray               # float64 [F,3] unit, counter-clockwise side
    area_m2: np.ndarray              # float64 [F] > 0
    material_idx: np.ndarray         # int16 [F]
    object_idx: np.ndarray           # int16 [F]
    part_idx: np.ndarray             # int16 [F], index into part_names[object]
    fixed_temperature_k: np.ndarray  # float64 [F], NaN = solved by the thermal model (P1); is_air = follows air
    object_ids: tuple[str, ...]
    part_names: tuple[tuple[str, ...], ...] = ()
    src_face: np.ndarray | None = None   # int32 [F], face index in the object's loaded model (IF-12)
    n_src: tuple[int, ...] = ()          # faces of each object's loaded model
    models: tuple = ()                   # per object: {id, mesh_path, format, sha256, mapping…} (IF-12)
    texture: Any = None                  # TextureMaps when parts use material maps (REQ-023)

    def sample_material(self, face, point) -> np.ndarray:
        """Material index of samples on faces (texture maps looked up at the sample point)."""
        base = self.material_idx[face]
        if self.texture is None:
            return base
        return self.texture.sample_material(face, point, self.vertices, self.faces, base).reshape(np.shape(face))

    @property
    def n_faces(self) -> int:
        return int(self.faces.shape[0])


# ------------------------------------------------------------------ air-following temperature (REQ-027)
# A fixed temperature may follow the weather air temperature of each time: "air", "air+2.5", "air-1".
# Inside irsim it is stored in the same float arrays as fixed temperatures, as AIR_BASE_K + offset; no real
# temperature is that low. Use is_air / resolve_air rather than reading the value.
AIR_BASE_K = -1.0e4
AIR_OFFSET_MAX_K = 50.0
_AIR_RE = re.compile(r"\s*air\s*(?:([+-])\s*(\d+(?:\.\d*)?|\.\d+))?\s*", re.IGNORECASE)


def parse_air(v) -> float | None:
    """Offset [K] of an "air[+-N]" string, None when v is not such a string."""
    if not isinstance(v, str):
        return None
    m = _AIR_RE.fullmatch(v)
    if m is None:
        return None
    return 0.0 if m.group(1) is None else (1.0 if m.group(1) == "+" else -1.0) * float(m.group(2))


def encode_air(offset_k: float) -> float:
    return AIR_BASE_K + float(offset_k)


def is_air(t) -> np.ndarray:
    """True where a fixed temperature follows the air temperature."""
    return np.asarray(t, dtype=np.float64) < 0.5 * AIR_BASE_K


def resolve_air(t, t_air_k: float) -> np.ndarray:
    """Fixed temperatures with the air-following ones replaced by t_air + offset (NaN stays NaN)."""
    t = np.asarray(t, dtype=np.float64)
    return np.where(is_air(t), t - AIR_BASE_K + float(t_air_k), t)


def describe_temperature(t: float):
    """A fixed temperature for reports: the number, or the "air[+-N]" form it came from."""
    if t is None or not is_air(t):
        return t
    off = float(t) - AIR_BASE_K
    return "air" if off == 0.0 else f"air{off:+g}"


@dataclass(frozen=True)
class GroundRegion:
    polygon_m: np.ndarray            # float64 [M,2], counter-clockwise
    material_idx: int
    fixed_temperature_k: float       # NaN = solved (P1); is_air = follows the air temperature


@dataclass(frozen=True)
class GroundModel:
    """z = 0 plane: regions in input order (first wins on overlap) and a background."""

    regions: tuple[GroundRegion, ...]
    background_material_idx: int
    background_temperature_k: float


@dataclass(frozen=True)
class AtmosphereState:
    """Per-frame atmosphere on the spectral grid (IF-06).

    tau_v(theta_v [N]) → [N, L]; l_path(theta_v [N]) → [N, L] W/(m²·sr·m);
    tau_s [L]; e_sky [L] W/(m²·m).
    """

    tau_v: Any
    l_path: Any
    tau_s: np.ndarray
    e_sky: np.ndarray


@dataclass(frozen=True)
class SampleField:
    """Supersample grid [Hs, Ws] = [(ny + 2M)s, (nx + 2M)s] (IF-04 → IF-07)."""

    hit_kind: np.ndarray         # int8 {0 object, 1 ground region, 2 background}
    face_idx: np.ndarray         # int32, −1 for ground
    region_idx: np.ndarray       # int16, −1 for background or object
    point_m: np.ndarray          # float64 [Hs,Ws,3]
    range_m: np.ndarray          # float64
    normal_eff: np.ndarray       # float64 [Hs,Ws,3]
    cos_view: np.ndarray         # float64 ∈ (0, 1]
    view_zenith_rad: np.ndarray  # float64
    sunlit: np.ndarray           # uint8
    offaxis_cos: np.ndarray      # float64
    sunlit_set: bool = False     # True once UF-04-12 has filled sunlit
    sun_factor: np.ndarray | None = None   # float64, direct-sun transmission through glass (None = 1)

    @property
    def shape(self) -> tuple[int, int]:
        return tuple(self.hit_kind.shape)


@dataclass(frozen=True)
class GlassLayer:
    """Nearest transmissive surface in front of the visible opaque one (IR:REQ-029, UF-04-13).

    ``sample`` holds only the masked samples (1-D, hit_kind 0); the full-grid SampleField keeps
    the opaque surface seen through the pane.
    """

    mask: np.ndarray             # bool [Hs,Ws]
    sample: SampleField          # [n] with n = mask.sum()
    behind: "GlassLayer | None" = None   # next pane behind this one (REQ-032); its mask ⊂ this mask


@dataclass(frozen=True)
class TruthGeom:
    """Pixel-resolution geometric truth layers from the pixel-centre samples (UF-04-09)."""

    material_id: np.ndarray      # int16 [ny,nx]
    object_id: np.ndarray        # int16 [ny,nx], −1 = ground
    range_m: np.ndarray          # float32 [ny,nx]
    view_zenith_deg: np.ndarray  # float32 [ny,nx]
    sunlit: np.ndarray           # uint8 [ny,nx]


@dataclass(frozen=True)
class SampleRadiance:
    l_band: np.ndarray           # float64 [Hs,Ws] W/(m²·sr), response weighted
    l_det: np.ndarray            # float64 [Hs,Ws] photons/(s·m²·sr) or W/(m²·sr)
    temperature_k: np.ndarray    # float64 [Hs,Ws]


@dataclass(frozen=True)
class FpnMaps:
    gain: np.ndarray             # float64 [ny,nx] ~ N(1, σ_g), clipped to [0, 2]
    offset: np.ndarray           # float64 [ny,nx] ~ N(0, σ_o) (e⁻ or DN)


@dataclass(frozen=True)
class FocalPlaneImage:
    irr_px: np.ndarray           # float64 [ny,nx], l_det units × sr
    mtf: Any                     # SystemMtf


@dataclass(frozen=True)
class DetectorOutput:
    dn: np.ndarray               # uint16 [ny,nx]
    signal_ideal: np.ndarray     # float64 [ny,nx] (e⁻ or continuous DN)
    saturated: np.ndarray        # uint8 [ny,nx]
    dead: np.ndarray             # uint8 [ny,nx]
    fpn: FpnMaps
    diag: dict = field(default_factory=dict)


@dataclass(frozen=True)
class FrameProducts:
    """One frame's outputs (IF-11 → IF-09)."""

    dn: np.ndarray
    signal_ideal: np.ndarray
    saturated: np.ndarray
    radiance_ap: np.ndarray
    brightness_temp_k: np.ndarray
    truth: dict                  # truth layer name (without "truth_") → [ny,nx] array


@dataclass(frozen=True)
class IrFileEntry:
    name: str
    path: Any                    # pathlib.Path
    shape: tuple
    dtype: str
    unit: str
    sha256: str
    dataset: str | None = None   # hdf5 dataset name


@dataclass(frozen=True)
class IrProductBundle:
    output_dir: Any
    files: list
    metadata_path: Any


@dataclass(frozen=True)
class IrRunResult:
    bundle: IrProductBundle
    config_hash: str
    input_hash: str
    backend_used: str
    warnings: list
    benchmark_path: Any = None


@dataclass(frozen=True)
class BackSpec:
    """Back-face boundary: adiabatic | fixed_temp (t_k) | convective (h_wm2k, t_k) | heat_flux (q_wm2, into the slab)
    | exposed (the back is an outside surface with its own energy balance, UF-05-08)."""

    type: str
    t_k: float = math.nan
    h_wm2k: float = 0.0
    q_wm2: float = 0.0


@dataclass(frozen=True)
class ThermalMaterial:
    alpha_s: float
    eps_lw: float
    layers: np.ndarray           # float64 [J_l, 4]: thickness_m, k_wmk, rho_kgm3, cp_jkgk
    back: BackSpec
    source: Any
    tau_s: float = 0.0           # broadband solar transmittance of a pane (REQ-030), 0 = opaque
    n_s: float | None = None     # solar-band refractive index: τ_s follows the incidence angle (REQ-035)


@dataclass(frozen=True)
class ThermalFacets:
    """Thermal facets: object faces (1:1 with SceneMesh faces), ground cells, far-ground facets."""

    n_object: int
    ground_grid: tuple           # (x0, y0, cell_m, nx_c, ny_c)
    far_index: dict              # region_idx (−1 = background) → facet index
    center_m: np.ndarray         # float64 [N_f,3]
    normal: np.ndarray           # float64 [N_f,3]
    area_m2: np.ndarray          # float64 [N_f]
    material_idx: np.ndarray     # int16 [N_f]
    kind: np.ndarray             # int8 {0 object, 1 ground_cell, 2 far_ground, 3 back of an exposed object face}
    fixed_temperature_k: np.ndarray  # float64 [N_f], NaN = solved; is_air = follows the air temperature
    back_of: np.ndarray | None = None    # int64 [N_f], object face → its back facet (−1 none), UF-05-08

    @property
    def n(self) -> int:
        return int(self.kind.shape[0])

    def facet_of(self, sample: "SampleField") -> np.ndarray:
        """Facet index per sample: object face, ground cell, or the far facet of its region."""
        out = np.empty(sample.hit_kind.shape, dtype=np.int32)
        obj = sample.hit_kind == 0
        out[obj] = sample.face_idx[obj]
        if self.back_of is not None and np.any(obj):
            face = sample.face_idx[obj]
            back = self.back_of[face]
            behind = np.einsum("ij,ij->i", sample.normal_eff[obj], self.normal[face]) < 0.0
            out[obj] = np.where(behind & (back >= 0), back, face)
        g = ~obj
        x0, y0, cell, nxc, nyc = self.ground_grid
        px, py = sample.point_m[..., 0], sample.point_m[..., 1]
        ix = np.floor((px - x0) / cell).astype(np.int64)
        iy = np.floor((py - y0) / cell).astype(np.int64)
        inside = g & (ix >= 0) & (ix < nxc) & (iy >= 0) & (iy < nyc)
        out[inside] = self.n_object + iy[inside] * nxc + ix[inside]
        far = g & ~inside
        if np.any(far):
            lut = np.array([self.far_index[r] for r in range(-1, max(self.far_index) + 1)], dtype=np.int32)
            out[far] = lut[sample.region_idx[far].astype(np.int64) + 1]
        return out


@dataclass(frozen=True)
class ThermalResult:
    t_frames_k: np.ndarray       # float32 [K, N_f]
    t_env_k: np.ndarray          # float64 [K]
    v_sky: np.ndarray            # float64 [N_f]
    report: dict


def frozen_mapping(d: dict) -> Mapping:
    return MappingProxyType(dict(d))
