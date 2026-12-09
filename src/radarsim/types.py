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

    @property
    def n_pulses(self) -> int:
        return int(self.t_s.shape[0])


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
    """Surface roughness model (P1-2 2026-12-07): model in {spm, oh}."""
    model: str
    rms_height_m: float
    corr_length_m: float | None = None
    correlation: str | None = None
    rho_hhvv: complex | None = None

    def summary(self) -> dict:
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

    @property
    def n(self) -> int:
        return int(self.pos_m.shape[0])

    @staticmethod
    def empty() -> "Scatterers":
        return Scatterers(np.zeros((0, 3)), np.zeros(0), np.zeros(0), np.zeros(0, np.int32))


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
