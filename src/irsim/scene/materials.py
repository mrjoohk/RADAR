"""IF-02 material DB, emissivity and BRDF models.

UF-02-04 load_material_records   UF-02-05 build_emissivity_model   UF-02-06 build_brdf_model

ρ_DHR = 1 − ε − τ (Kirchhoff; τ = 0 for opaque surfaces, A4). A band_gray material may carry a
band transmittance τ (thin pane such as window glass, IR:REQ-029); ε is then its absorptance. With a band
refractive index n as well, ε, τ and ρ follow the incidence angle as a slab with Fresnel faces (IR:REQ-034,
slab_angular). The lobe BRDF is the project-defined
normalized model of IR:REQ-013 (A15): its directional-hemispherical reflectance equals
ρ_DHR by construction up to the precomputed normalization table.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from radarsim import errors as _rs
from radarsim.config.validate import load_config_source
from radarsim.scattering.fresnel import fresnel_coefficients
from radarsim.trace import traced

from ..errors import ConfigError, RadiometryError, translate_radarsim_error
from ..numerics import interp_knots, interp_rows
from ..types import SpectralGrid, ro

RECORD_KEYS = ("id", "status", "infrared", "thermal", "microwave")
IR_MODELS = ("band_gray", "spectral", "spectral_directional", "nk")
BAND_KEYS = {"SW": "sw", "MW": "mw", "LW": "lw"}
UNIT_TOL = 1e-9


# ------------------------------------------------------------------ UF-02-04
def _yaml_files(paths) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            files.extend(sorted(q for q in path.iterdir() if q.suffix.lower() in (".yaml", ".yml") and q.is_file()))
        else:
            files.append(path)
    return files


@traced("irsim.scene.load_material_records")
def load_material_records(paths) -> dict[str, dict]:
    """Read material DB YAML files into id → raw record (UF-02-04).

    Each file has a top-level ``materials`` list. The microwave section is deep-copied and kept
    uninterpreted.
    """
    records: dict[str, dict] = {}
    for path in _yaml_files(paths):
        if path.suffix.lower() not in (".yaml", ".yml"):
            raise ConfigError("scene.materials_db", "unsupported_format", str(path), str(path))
        try:
            doc = load_config_source(path)
        except _rs.RadarSimError as exc:
            err = translate_radarsim_error(exc)
            if isinstance(err, ConfigError):
                raise ConfigError("scene.materials_db", err.violated_rule, f"{path}: {exc.detail}") from exc
            raise err from exc
        mats = doc.get("materials")
        if not isinstance(mats, list):
            raise ConfigError("scene.materials_db", "parse_error", f"{path}: top-level 'materials' list missing")
        for i, rec in enumerate(mats):
            if not isinstance(rec, dict) or not isinstance(rec.get("id"), str) or not rec["id"]:
                raise ConfigError("scene.materials_db", "missing_required", f"{path}: materials[{i}].id")
            mid = rec["id"]
            key = f"materials.{mid}"
            for name in rec:
                if name not in RECORD_KEYS:
                    raise ConfigError(f"{key}.{name}", "unknown_key", str(path))
            if mid in records:
                raise ConfigError(key, "duplicate_material", f"{path} and {records[mid]['path']}", mid)
            status = rec.get("status", "unvalidated")
            if status not in ("validated", "unvalidated"):
                raise ConfigError(f"{key}.status", "invalid_choice", str(status), status)
            ir = rec.get("infrared")
            if not isinstance(ir, dict):
                raise ConfigError(f"{key}.infrared", "missing_required", str(path))
            src = ir.get("source")
            if src is None or (isinstance(src, str) and not src.strip()) or not isinstance(src, (str, dict)):
                raise ConfigError(f"{key}.infrared.source", "missing_source", str(path))
            records[mid] = {"id": mid, "status": status, "infrared": copy.deepcopy(ir),
                            "thermal": copy.deepcopy(rec.get("thermal")),
                            "microwave": copy.deepcopy(rec.get("microwave")), "path": str(path)}
    return records


# ------------------------------------------------------------------ helpers
def _arr(key: str, v, name: str) -> np.ndarray:
    if not isinstance(v, (list, tuple)) or len(v) == 0:
        raise ConfigError(f"{key}.{name}", "shape_mismatch", "expected a non-empty list")
    try:
        a = np.asarray(v, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{key}.{name}", "shape_mismatch", str(exc)) from exc
    if not np.all(np.isfinite(a)):
        raise ConfigError(f"{key}.{name}", "non_finite", "")
    return a


def _lam_table(key: str, ir: dict, grid: SpectralGrid) -> np.ndarray:
    lam = _arr(key, ir.get("lambda_um"), "lambda_um") * 1e-6
    if lam.ndim != 1 or lam.size < 2 or np.any(np.diff(lam) <= 0):
        raise ConfigError(f"{key}.lambda_um", "shape_mismatch", "lambda_um must increase, ≥ 2 values")
    if grid.lam_m[0] < lam[0] or grid.lam_m[-1] > lam[-1]:
        raise ConfigError(f"{key}.lambda_um", "table_coverage",
                          f"table [{lam[0] * 1e6:.4g}, {lam[-1] * 1e6:.4g}] um does not cover the grid")
    return lam


def _unit_interval(key: str, a: np.ndarray) -> None:
    if np.any(a < 0) or np.any(a > 1):
        raise ConfigError(key, "out_of_range", "values must be in [0, 1]")


# ------------------------------------------------------------------ UF-02-05
@dataclass(frozen=True)
class EmissivityModel:
    """ε(λ_j, θ) on the bound spectral grid. Stateless."""

    kind: str
    lam_m: np.ndarray
    eps_const: np.ndarray | None = None     # [L] for band_gray / spectral
    theta_x: np.ndarray | None = None       # [T] increasing (deg for directional, cos θ for nk)
    table: np.ndarray | None = None         # [T, L]
    theta_max_deg: float = 90.0
    band_value: float | None = None         # band_gray scalar
    tau_value: float = 0.0                  # band transmittance (band_gray only), 0 = opaque
    slab_n: float | None = None             # band refractive index of a transmissive pane (REQ-034), None = isotropic

    @property
    def is_gray_isotropic(self) -> bool:
        return self.kind == "band_gray" and self.slab_n is None

    def emissivity(self, cos_theta) -> np.ndarray:
        c = np.clip(np.asarray(cos_theta, dtype=np.float64).reshape(-1), 0.0, 1.0)
        if self.slab_n is not None:
            eps, _ = slab_angular(self.slab_n, self.band_value, self.tau_value, c)
            return np.repeat(eps[:, None], self.lam_m.size, axis=1)
        if self.eps_const is not None:
            return np.broadcast_to(self.eps_const, (c.size, self.lam_m.size)).copy()
        if self.kind == "nk":
            return interp_rows(self.theta_x, self.table, c)
        theta = np.degrees(np.arccos(c))
        return interp_rows(self.theta_x, self.table, np.minimum(theta, self.theta_max_deg))

    def transmittance(self, cos_theta) -> np.ndarray:
        """Band transmittance at the incidence cos θ → float64 [N] (constant unless slab_n is set)."""
        c = np.clip(np.asarray(cos_theta, dtype=np.float64).reshape(-1), 0.0, 1.0)
        if self.slab_n is None:
            return np.full(c.size, self.tau_value)
        return slab_angular(self.slab_n, self.band_value, self.tau_value, c)[1]

    def clamp_count(self, cos_theta) -> int:
        if self.kind != "spectral_directional":
            return 0
        c = np.clip(np.asarray(cos_theta, dtype=np.float64).reshape(-1), 0.0, 1.0)
        return int(np.count_nonzero(np.degrees(np.arccos(c)) > self.theta_max_deg + 1e-9))


def nk_emissivity(n: float, k: float, theta_rad) -> np.ndarray:
    """ε(θ) = 1 − (|R_h|² + |R_v|²)/2 for ε_c = (n − jk)² (A18; radarsim REQ-026 Fresnel)."""
    rh, rv = fresnel_coefficients(complex(n, -k) ** 2, theta_rad)
    return 1.0 - 0.5 * (np.abs(rh) ** 2 + np.abs(rv) ** 2)


def slab_angular(n: float, eps0: float, tau0: float, cos_theta) -> tuple[np.ndarray, np.ndarray]:
    """(ε(θ), τ(θ)) of a pane with band values ε0, τ0 at normal incidence and refractive index n (REQ-034).

    Slab with two Fresnel faces r_s, r_p and incoherent multiple reflections; the internal pass t0 is solved
    from τ0 = (1 − r0)²·t0/(1 − r0²·t0²) and grows to t0^(1/cos θ_t) inside. τ and R are the s/p means. The
    model R is mapped onto the material's R0 = 1 − ε0 − τ0 by R0 + (1 − R0)·(R_m(θ) − R_m(0))/(1 − R_m(0)), so
    θ = 0 returns ε0, τ0 exactly and grazing incidence tends to R → 1. ε = max(0, 1 − τ − R).
    """
    c = np.clip(np.asarray(cos_theta, dtype=np.float64).reshape(-1), 0.0, 1.0)
    r0 = ((n - 1.0) / (n + 1.0)) ** 2
    if tau0 > 0.0:
        t0 = (-(1.0 - r0) ** 2 + math.sqrt((1.0 - r0) ** 4 + 4.0 * tau0 ** 2 * r0 ** 2)) / (2.0 * tau0 * r0 ** 2)
    else:
        t0 = 0.0
    ct = np.sqrt(np.maximum(0.0, 1.0 - (1.0 - c * c) / (n * n)))
    den_s, den_p = c + n * ct, n * c + ct
    rs = np.where(den_s > 0, ((c - n * ct) / np.where(den_s > 0, den_s, 1.0)) ** 2, 1.0)
    rp = np.where(den_p > 0, ((n * c - ct) / np.where(den_p > 0, den_p, 1.0)) ** 2, 1.0)
    x = t0 ** (1.0 / ct) if t0 > 0.0 else np.zeros_like(ct)

    def slab(r):
        d = 1.0 - r * r * x * x
        return (1.0 - r) ** 2 * x / d, r + r * (1.0 - r) ** 2 * x * x / d
    ts, rs_ = slab(rs)
    tp, rp_ = slab(rp)
    tau = 0.5 * (ts + tp)
    rm = 0.5 * (rs_ + rp_)
    rm0 = r0 + r0 * (1.0 - r0) ** 2 * t0 * t0 / (1.0 - r0 * r0 * t0 * t0)
    big_r0 = 1.0 - eps0 - tau0
    refl = big_r0 + (1.0 - big_r0) * (rm - rm0) / (1.0 - rm0)
    eps = np.maximum(0.0, 1.0 - tau - refl)
    exact = c >= 1.0
    eps[exact], tau[exact] = eps0, tau0
    return eps, tau


def _band_refractive_index(key: str, spec, bk: str):
    """Band refractive index of a transmissive band_gray material: mapping {sw, mw, lw} → n ∈ (1, 4], or None."""
    if spec is None:
        return None
    if not isinstance(spec, dict):
        raise ConfigError(f"{key}.refractive_index", "type_mismatch", "expected a mapping {sw, mw, lw}")
    for name, v in spec.items():
        if name not in BAND_KEYS.values():
            raise ConfigError(f"{key}.refractive_index.{name}", "unknown_key", "")
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            raise ConfigError(f"{key}.refractive_index.{name}", "type_mismatch", repr(v), v)
        if not 1.0 < v <= 4.0:
            raise ConfigError(f"{key}.refractive_index.{name}", "out_of_range", f"{v} not in (1, 4]", v)
    return None if bk not in spec else float(spec[bk])


def _band_transmittance(key: str, spec, bk: str, eps: float) -> float:
    """Band transmittance of a band_gray material: mapping {sw, mw, lw} → τ, missing bands 0."""
    if spec is None:
        return 0.0
    if not isinstance(spec, dict):
        raise ConfigError(f"{key}.transmittance", "type_mismatch", "expected a mapping {sw, mw, lw}")
    for name, v in spec.items():
        if name not in BAND_KEYS.values():
            raise ConfigError(f"{key}.transmittance.{name}", "unknown_key", "")
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            raise ConfigError(f"{key}.transmittance.{name}", "type_mismatch", repr(v), v)
        if not 0.0 <= v <= 1.0:
            raise ConfigError(f"{key}.transmittance.{name}", "out_of_range", f"{v} not in [0, 1]", v)
    tau = float(spec.get(bk, 0.0))
    if eps + tau > 1.0 + UNIT_TOL:
        raise ConfigError(f"{key}.transmittance.{bk}", "out_of_range", f"emissivity {eps} + transmittance {tau} > 1",
                          tau)
    return tau


_NK_THETA_DEG = np.round(np.arange(0.0, 90.0, 0.1), 10)       # 0 … 89.9


@traced("irsim.scene.build_emissivity_model", assumptions=("A4", "A18"))
def build_emissivity_model(material_id: str, infrared: dict, band: str, grid: SpectralGrid) -> EmissivityModel:
    """Emissivity model on the sensor grid from a material's infrared section (UF-02-05)."""
    key = f"materials.{material_id}.infrared"
    model = infrared.get("model", "band_gray")
    lam = grid.lam_m
    L = lam.size
    for field_name in ("transmittance", "refractive_index"):
        if field_name in infrared and model != "band_gray":
            raise ConfigError(f"{key}.{field_name}", "conflicting_fields",
                              f"{field_name} needs model band_gray, not {model!r}")
    if model == "band_gray":
        bk = BAND_KEYS[band]
        for name in BAND_KEYS.values():
            if name in infrared:
                v = infrared[name]
                if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
                    raise ConfigError(f"{key}.{name}", "type_mismatch", repr(v), v)
                if not 0.0 <= v <= 1.0:
                    raise ConfigError(f"{key}.{name}", "out_of_range", f"{v} not in [0, 1]", v)
        if bk not in infrared:
            raise ConfigError(f"{key}.{bk}", "missing_band_value", f"{band} sensor needs '{bk}'")
        e = float(infrared[bk])
        tau = _band_transmittance(key, infrared.get("transmittance"), bk, e)
        n = _band_refractive_index(key, infrared.get("refractive_index"), bk)
        return EmissivityModel("band_gray", lam, eps_const=ro(np.full(L, e)), band_value=e, tau_value=tau,
                               slab_n=n if (n is not None and tau > 0.0) else None)
    if model == "spectral":
        lt = _lam_table(key, infrared, grid)
        if ("emissivity" in infrared) == ("reflectance" in infrared):
            raise ConfigError(key, "shape_mismatch", "give exactly one of emissivity, reflectance")
        name = "emissivity" if "emissivity" in infrared else "reflectance"
        vals = _arr(key, infrared[name], name)
        if vals.shape != lt.shape:
            raise ConfigError(f"{key}.{name}", "shape_mismatch", f"{vals.shape} vs lambda {lt.shape}")
        _unit_interval(f"{key}.{name}", vals)
        eps_t = vals if name == "emissivity" else 1.0 - vals
        return EmissivityModel("spectral", lam, eps_const=ro(interp_knots(lam, lt, eps_t)))
    if model == "spectral_directional":
        lt = _lam_table(key, infrared, grid)
        th = _arr(key, infrared.get("theta_deg"), "theta_deg")
        if th.ndim != 1 or th.size < 2 or np.any(np.diff(th) <= 0) or th[-1] > 90.0:
            raise ConfigError(f"{key}.theta_deg", "shape_mismatch", "theta_deg must increase within [0, 90]")
        if th[0] != 0.0:
            raise ConfigError(f"{key}.theta_deg", "table_coverage", "theta_deg must start at 0")
        e = _arr(key, infrared.get("emissivity"), "emissivity")
        if e.shape != (th.size, lt.size):
            raise ConfigError(f"{key}.emissivity", "shape_mismatch", f"{e.shape} vs ({th.size}, {lt.size})")
        _unit_interval(f"{key}.emissivity", e)
        tab = np.stack([interp_knots(lam, lt, row) for row in e])
        return EmissivityModel("spectral_directional", lam, theta_x=ro(th), table=ro(tab),
                               theta_max_deg=float(th[-1]))
    if model == "nk":
        lt = _lam_table(key, infrared, grid)
        n = _arr(key, infrared.get("n"), "n")
        k = _arr(key, infrared.get("k"), "k")
        if n.shape != lt.shape or k.shape != lt.shape:
            raise ConfigError(f"{key}.n", "shape_mismatch", "n, k must match lambda_um")
        if np.any(n < 1.0):
            raise ConfigError(f"{key}.n", "out_of_range", "n < 1")
        if np.any(k < 0.0):
            raise ConfigError(f"{key}.k", "out_of_range", "k < 0")
        ng, kg = interp_knots(lam, lt, n), interp_knots(lam, lt, k)
        th = np.radians(_NK_THETA_DEG)
        tab = np.empty((th.size + 1, L))
        for j in range(L):
            tab[:-1, j] = nk_emissivity(ng[j], kg[j], th)
        tab[-1] = 0.0                                          # θ = 90°: grazing, |R| = 1
        cos_x = np.concatenate([np.cos(th), [0.0]])[::-1]      # increasing cos θ
        return EmissivityModel("nk", lam, theta_x=ro(cos_x), table=ro(tab[::-1]))
    raise ConfigError(f"{key}.model", "invalid_choice", f"{model!r} not in {list(IR_MODELS)}", model)


# ------------------------------------------------------------------ UF-02-06
_N_THETA_TABLE = 900
_THETA_TABLE = np.radians(np.arange(_N_THETA_TABLE) * 0.1)       # 0 … 89.9°


def lobe_norm_table(sigma_rad: float, n_psi: int = 128, n_beta: int = 256) -> np.ndarray:
    """N(θ_i) = ∫ D(ψ)·max(0, cos θ_r) dΩ_r on θ_i = 0 … 89.9° (0.1°), mirror-centred (ψ, β) grid."""
    psi_max = min(math.pi, 8.0 * sigma_rad)
    x, w = np.polynomial.legendre.leggauss(n_psi)
    psi = 0.5 * psi_max * (x + 1.0)
    wpsi = 0.5 * psi_max * w
    beta = 2.0 * math.pi * np.arange(n_beta) / n_beta
    cb = np.cos(beta)
    d = np.exp(-psi ** 2 / (2.0 * sigma_rad ** 2)) * np.sin(psi) * wpsi        # [P]
    out = np.empty(_N_THETA_TABLE)
    cp, sp = np.cos(psi), np.sin(psi)
    for i, th in enumerate(_THETA_TABLE):
        cos_r = cp[:, None] * math.cos(th) + sp[:, None] * math.sin(th) * cb[None, :]
        out[i] = float(np.sum(d[:, None] * np.maximum(cos_r, 0.0))) * (2.0 * math.pi / n_beta)
    return out


@dataclass(frozen=True)
class BrdfModel:
    kind: str                       # lambert | lobe
    emis: EmissivityModel
    specular_fraction: float = 0.0
    sigma_rad: float = 0.0
    norm_table: np.ndarray | None = None
    fallback_lambert: np.ndarray | None = None   # bool [900], N ≤ 0 rows (not expected in range)

    def rho_dhr(self, cos_theta) -> np.ndarray:
        return 1.0 - self.emis.emissivity(cos_theta) - self.emis.transmittance(cos_theta)[:, None]

    def brdf_eval(self, wi, wr, n) -> np.ndarray:
        """f_r [N, L] sr⁻¹ for unit directions wi (to source), wr (to viewer), n (normal)."""
        wi = np.asarray(wi, dtype=np.float64).reshape(-1, 3)
        wr = np.asarray(wr, dtype=np.float64).reshape(-1, 3)
        nn = np.asarray(n, dtype=np.float64).reshape(-1, 3)
        for a in (wi, wr, nn):
            if a.size and np.max(np.abs(np.linalg.norm(a, axis=1) - 1.0)) > UNIT_TOL:
                raise RadiometryError("non_unit_direction", "wi, wr and n must be unit vectors (1e-9)")
        ci = np.einsum("ij,ij->i", nn, wi)
        cr = np.einsum("ij,ij->i", nn, wr)
        valid = (ci > 0) & (cr > 0)
        rho = self.rho_dhr(np.clip(ci, 0.0, 1.0))
        if self.kind == "lambert" or self.specular_fraction == 0.0:
            f = rho / math.pi
        else:
            m = 2.0 * ci[:, None] * nn - wi
            cpsi = np.clip(np.einsum("ij,ij->i", m, wr), -1.0, 1.0)
            psi = np.arccos(cpsi)
            dl = np.exp(-psi ** 2 / (2.0 * self.sigma_rad ** 2))
            th = np.degrees(np.arccos(np.clip(ci, 0.0, 1.0)))
            nrm = np.interp(np.minimum(th, 89.9), np.arange(_N_THETA_TABLE) * 0.1, self.norm_table)
            sf = self.specular_fraction
            lobe = np.where(np.isnan(nrm), 1.0 / math.pi, dl / np.where(np.isnan(nrm), 1.0, nrm))
            f = rho * ((1.0 - sf) / math.pi + sf * lobe[:, None])     # N ≤ 0 rows fall back to lambert
        return np.where(valid[:, None], f, 0.0)


@traced("irsim.scene.build_brdf_model", assumptions=("A4", "A15"))
def build_brdf_model(material_id: str, brdf: dict | None, emis: EmissivityModel) -> BrdfModel:
    """Kirchhoff-consistent lambert or normalized-lobe BRDF (UF-02-06)."""
    key = f"materials.{material_id}.infrared.brdf"
    if brdf is None:
        return BrdfModel("lambert", emis)
    if not isinstance(brdf, dict):
        raise ConfigError(key, "type_mismatch", "expected a mapping")
    for name in brdf:
        if name not in ("model", "specular_fraction", "lobe_width_deg"):
            raise ConfigError(f"{key}.{name}", "unknown_key", "")
    model = brdf.get("model", "lambert")
    if model == "lambert":
        return BrdfModel("lambert", emis)
    if model != "lobe":
        raise ConfigError(f"{key}.model", "invalid_choice", str(model), model)
    sf, sl = brdf.get("specular_fraction"), brdf.get("lobe_width_deg")
    for name, v in (("specular_fraction", sf), ("lobe_width_deg", sl)):
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            raise ConfigError(f"{key}.{name}", "missing_required" if v is None else "type_mismatch", repr(v))
    if not 0.0 <= sf <= 1.0:
        raise ConfigError(f"{key}.specular_fraction", "out_of_range", f"{sf}", sf)
    if not 0.5 <= sl <= 45.0:
        raise ConfigError(f"{key}.lobe_width_deg", "out_of_range", f"{sl}", sl)
    sigma = math.radians(sl)
    table = lobe_norm_table(sigma)
    bad = table <= 0
    return BrdfModel("lobe", emis, float(sf), sigma, ro(np.where(bad, np.nan, table)), ro(bad))


# ------------------------------------------------------------------ MaterialRecord
@dataclass(frozen=True)
class IrMaterialModel:
    """Emissivity + BRDF bound to the spectral grid (if_list.md MaterialRecord.ir)."""

    emis: EmissivityModel
    brdf: BrdfModel

    @property
    def kind(self) -> str:
        return self.emis.kind

    @property
    def brdf_kind(self) -> str:
        return self.brdf.kind

    def emissivity(self, cos_theta) -> np.ndarray:
        return self.emis.emissivity(cos_theta)

    @property
    def tau(self) -> float:
        """Band transmittance at normal incidence (0 for opaque materials)."""
        return self.emis.tau_value

    def transmittance(self, cos_theta) -> np.ndarray:
        """Band transmittance at the incidence cos θ → float64 [N] (REQ-034)."""
        return self.emis.transmittance(cos_theta)

    def brdf_eval(self, wi, wr, n) -> np.ndarray:
        return self.brdf.brdf_eval(wi, wr, n)

    def clamp_count(self, cos_theta) -> int:
        return self.emis.clamp_count(cos_theta)


@dataclass(frozen=True)
class MaterialRecord:
    id: str
    index: int
    ir: IrMaterialModel
    thermal: Any = None
    source: Any = None
    status: str = "unvalidated"
    microwave: dict | None = None
    path: str = ""
    extra: dict = field(default_factory=dict)
