"""IF-05 thermal model.

UF-05-02 load_weather        UF-05-03 build_layer_grid   UF-05-04 surface_forcing
UF-05-05 thermal_step        UF-05-06 env_temperature    UF-05-07 run_thermal

Facet nodes j = 0 (surface) … J_f − 1 (back) are vertex-centred: a layer of n nodes spans n − 1
equal segments, interface nodes are shared, end nodes carry half a segment of capacity, and
each segment's conductance is k/Δz (segments never straddle a layer boundary).
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

from radarsim.trace import traced

from ..constants import SIGMA_SB
from ..errors import ConfigError, IrRunLog, ThermalError
from ..numerics import array_module
from ..types import AIR_BASE_K, BackSpec, SunState, ThermalFacets, ThermalResult, is_air

OMEGA_DAY = 2.0 * math.pi / 86400.0
J_LIMIT = 200
LIT_REUSE_DEG = 0.25           # sun-direction change within which a sunlit fraction is reused (UF-05-07)
LIT_CACHE_BYTES = 512 * 1024 ** 2
MEM_STATE_B = 4 * 1024 ** 3
MEM_FRAMES_B = 1 * 1024 ** 3
SWINBANK = 5.31e-13
PROBE_K = 10.0                 # spin-up probe: initial offset of the probe copy (UF-05-07)
CONVERGED_K = 0.1              # probe difference at the first frame above which the run is not converged
ESTIMATE_MAX_X = 100.0         # REQ-038: a spin-up estimate above this multiple of the spin-up is no estimate
PROBE_RATE_DAY_S = 86400.0     # REQ-038: the two probe readings are whole days apart (same time of day)
LIMITS = {"t_air_k": (200.0, 330.0), "wind_mps": (0.0, 60.0), "dni_wm2": (0.0, 1500.0), "dhi_wm2": (0.0, 1500.0),
          "dlw_wm2": (50.0, 600.0), "q_gkg": (0.0, 40.0), "p_kpa": (50.0, 110.0),        # q, p: REQ-042
          "cloud_pct": (0.0, 100.0)}                                                     # REQ-044


# ------------------------------------------------------------------ UF-05-02
@dataclass(frozen=True)
class WeatherSeries:
    t0: datetime
    t_s: np.ndarray
    cols: dict           # name → float64 [Nw]; dlw_wm2 may be absent

    @property
    def has_dlw(self) -> bool:
        return "dlw_wm2" in self.cols

    def at(self, t_s: float) -> dict:
        return {k: float(np.interp(t_s, self.t_s, v)) for k, v in self.cols.items()}


@traced("irsim.thermal.load_weather", assumptions=("A14",))
def load_weather(path: str | Path, t_start: datetime, t_end: datetime) -> WeatherSeries:
    """Weather CSV (time_utc, t_air_k, wind_mps, dni_wm2, dhi_wm2[, dlw_wm2]) covering [t_start, t_end]."""
    from ..config.validate import parse_utc

    key = "thermal.weather_path"
    try:
        with Path(path).open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
    except OSError as exc:
        raise ConfigError(key, "source_unreadable", f"{path}: {exc}") from exc
    if not rows:
        raise ConfigError(key, "missing_required", "empty weather table")
    need = ("time_utc", "t_air_k", "wind_mps", "dni_wm2", "dhi_wm2")
    for c in need:
        if c not in rows[0]:
            raise ConfigError(key, "missing_required", f"column {c!r}")
    names = [c for c in LIMITS if c in rows[0]]
    times = [parse_utc(key, r["time_utc"]) for r in rows]
    t = np.array([(x - t_start).total_seconds() for x in times])
    if np.any(np.diff(t) <= 0):
        raise ConfigError(key, "non_monotonic", "time_utc must strictly increase")
    cols = {}
    for c in names:
        try:
            a = np.array([float(r[c]) for r in rows])
        except (TypeError, ValueError) as exc:
            raise ConfigError(key, "parse_error", f"column {c}: {exc}") from exc
        lo, hi = LIMITS[c]
        if np.any(~np.isfinite(a)) or np.any(a < lo) or np.any(a > hi):
            raise ConfigError(key, "out_of_range", f"column {c} outside [{lo}, {hi}]")
        cols[c] = a
    if t[0] > 0 or t[-1] < (t_end - t_start).total_seconds():
        raise ConfigError(key, "weather_coverage", f"table [{times[0]}, {times[-1]}] does not cover "
                                                   f"[{t_start}, {t_end}]")
    return WeatherSeries(t_start, t, cols)


# ------------------------------------------------------------------ UF-05-03
@dataclass(frozen=True)
class LayerGrid:
    j_max: int
    C: np.ndarray            # [N_f, J_max] J/(m²·K)
    G: np.ndarray            # [N_f, J_max − 1] W/(m²·K), 0 beyond the facet's nodes
    n_nodes: np.ndarray      # int [N_f], 0 = not solved
    back: tuple              # BackSpec per facet (None if not solved)
    total_depth_m: np.ndarray
    diag: dict


def _layer_nodes(layers: np.ndarray, scale: float) -> list:
    out = []
    for d, k, rho, cp in layers:
        kappa = k / (rho * cp)
        dz_max = 0.25 * math.sqrt(2.0 * kappa / OMEGA_DAY) * scale
        out.append(max(3, math.ceil(d / dz_max - 1e-12)))
    return out


@traced("irsim.thermal.build_layer_grid", assumptions=("A14",))
def build_layer_grid(facets: ThermalFacets, materials: Sequence, n_frames: int,
                     log: IrRunLog | None = None) -> LayerGrid:
    """Finite-volume node grid per solved facet; memory pre-check right after J_max is known (UF-05-03)."""
    solved = np.isnan(facets.fixed_temperature_k) & (facets.kind != 3)     # back facets have no own column
    mats = {m.index: m for m in materials}
    plans: dict[int, tuple] = {}
    diag = {"dz_scaled_materials": []}
    for mi in np.unique(facets.material_idx[solved]):
        m = mats[int(mi)]
        if m.thermal is None:
            raise ConfigError(f"materials.{m.id}.thermal", "missing_required", "solved facets need thermal data")
        layers = np.asarray(m.thermal.layers)
        scale = 1.0
        nodes = _layer_nodes(layers, scale)
        while sum(nodes) - (len(nodes) - 1) > J_LIMIT:
            scale *= 1.1
            nodes = _layer_nodes(layers, scale)
        if scale > 1.0:
            diag["dz_scaled_materials"].append(m.id)
        plans[int(mi)] = (layers, nodes)
    nf = facets.n
    j_max = max([sum(n) - (len(n) - 1) for _, n in plans.values()] + [1])
    if nf * j_max * 8 * 8 > MEM_STATE_B or n_frames * nf * 4 > MEM_FRAMES_B:
        raise ConfigError("thermal", "thermal_memory_too_large",
                          f"N_f = {nf}, J_max = {j_max}, K = {n_frames}")
    C = np.zeros((nf, j_max))
    G = np.zeros((nf, max(j_max - 1, 0)))
    n_nodes = np.zeros(nf, dtype=np.int64)
    depth = np.zeros(nf)
    back: list = [None] * nf
    templates = {}
    for mi, (layers, nodes) in plans.items():
        c_t, g_t = [0.0], []
        for (d, k, rho, cp), n in zip(layers, nodes):
            h = d / (n - 1)
            for _ in range(n - 1):
                c_t[-1] += 0.5 * rho * cp * h
                c_t.append(0.5 * rho * cp * h)
                g_t.append(k / h)
        templates[mi] = (np.array(c_t), np.array(g_t), float(layers[:, 0].sum()))
    for f in np.nonzero(solved)[0]:
        mi = int(facets.material_idx[f])
        c_t, g_t, dep = templates[mi]
        n = c_t.size
        C[f, :n] = c_t
        G[f, :n - 1] = g_t
        n_nodes[f] = n
        depth[f] = dep
        back[f] = mats[mi].thermal.back
    warned = False
    for mi, (layers, _) in plans.items():
        cells = solved & (facets.kind == 1) & (facets.material_idx == mi)
        if not np.any(cells) or warned:
            continue
        d, k, rho, cp = layers.T
        k_eff = d.sum() / np.sum(d / k)
        rc_eff = np.sum(rho * cp * d) / d.sum()
        skin = math.sqrt(2.0 * k_eff / rc_eff / OMEGA_DAY)
        if d.sum() < 3.0 * skin and log is not None:
            log.warn("THERMAL_DEPTH_SHALLOW", f"{mats[mi].id}: depth {d.sum():.3g} m < 3 × {skin:.3g} m")
            warned = True
    return LayerGrid(j_max, C, G, n_nodes, tuple(back), depth, diag)


# ------------------------------------------------------------------ UF-05-04
@dataclass(frozen=True)
class Forcing:
    q_sw: np.ndarray
    lw_in: np.ndarray
    h_c: float
    t_air: float
    h_c_f: np.ndarray | None = None      # per-facet overrides (REQ-031 enclosed air): convection coefficient,
    t_air_f: np.ndarray | None = None    # air temperature at the front and
    t_back: np.ndarray | None = None     # temperature behind convective backs; None = h_c, t_air, material t_k


def _hc(f: Forcing, idx):
    return f.h_c if f.h_c_f is None else f.h_c_f[idx]


def _ta(f: Forcing, idx):
    return f.t_air if f.t_air_f is None else f.t_air_f[idx]


@traced("irsim.thermal.surface_forcing", assumptions=("A14",))
def surface_forcing(t_s: float, sun: SunState, lit: np.ndarray, v_sky: np.ndarray, weather: WeatherSeries,
                    facets: ThermalFacets, alpha_s: np.ndarray, t_env: float, convection: tuple,
                    log: IrRunLog | None = None, diag: dict | None = None, v_sky_sw=None) -> Forcing:
    """Absorbed short-wave, incoming long-wave, convection coefficient and air temperature (UF-05-04).

    v_sky_sw (sky view through panes, REQ-030) weights the diffuse short-wave; v_sky (panes opaque,
    as glass is in the long-wave) weights the sky long-wave. Without panes both are v_sky.

    Array arguments may be CuPy arrays (GPU backend); the result then lives on the device.
    """
    xp = array_module(v_sky)
    w = weather.at(t_s)
    v = xp.clip(v_sky, 0.0, 1.0)
    dni = w["dni_wm2"]
    if sun.below_horizon:
        if dni > 0 and diag is not None:
            diag["dni_below_horizon_steps"] = diag.get("dni_below_horizon_steps", 0) + 1
        direct = xp.zeros(facets.n)
    else:
        direct = dni * xp.maximum(0.0, facets.normal @ xp.asarray(sun.dir_enu)) * lit
    v_sw = v if v_sky_sw is None else xp.clip(v_sky_sw, 0.0, 1.0)
    q_sw = alpha_s * (direct + w["dhi_wm2"] * v_sw)
    if weather.has_dlw:
        dlw = w["dlw_wm2"]
    else:
        dlw = SWINBANK * w["t_air_k"] ** 6
        if log is not None and "SKY_LW_ESTIMATED" not in log.codes():
            log.warn("SKY_LW_ESTIMATED", "no dlw_wm2 column; Swinbank (1963) estimate used")
    lw_in = dlw * v + (1.0 - v) * SIGMA_SB * t_env ** 4
    return Forcing(q_sw, lw_in, convection[0] + convection[1] * w["wind_mps"], w["t_air_k"])


# ------------------------------------------------------------------ UF-05-05
class _Group:
    """Facets sharing one layer stack and back condition: constant matrix, eliminated once from the back."""

    def __init__(self, pos: np.ndarray, C: np.ndarray, G: np.ndarray, back: BackSpec, dt: float):
        n = C.size
        self.pos, self.n, self.C, self.G, self.back = pos, n, C, G, back
        gl = np.concatenate([[0.0], G])
        gr = np.concatenate([G, [0.0]])
        diag = C / dt + 0.5 * (gl + gr)
        off = -0.5 * G
        if back.type == "convective":
            diag[-1] += 0.5 * back.h_wm2k
        fixed = back.type == "fixed_temp"
        be = diag.copy()
        m = np.zeros(n)                                  # multiplier folding row j into row j − 1
        for j in range(n - 1, 0, -1):
            if fixed and j == n - 1:
                m[j] = off[j - 1]                        # x_j = T_b moved to the right-hand side
                continue
            m[j] = off[j - 1] / be[j]
            be[j - 1] -= off[j - 1] * m[j]
        self.off, self.be, self.m, self.fixed = off, be, m, fixed
        self.cdt = C / dt


class ThermalStepper:
    """Crank–Nicolson stepping of every solved facet (UF-05-05), grouped by identical layer stacks.

    State T is [R, J_max] like the LayerGrid (inactive nodes untouched). The tridiagonal matrix of
    a group is constant, so each step needs one upward elimination of the right-hand side, two
    scalar surface solves (T⁴ linearization + one Newton re-linearization) and one back-substitution.
    """

    def __init__(self, grid: LayerGrid, rows: np.ndarray, eps_lw: np.ndarray, dt: float,
                 back_index: np.ndarray | None = None):
        self.rows, self.dt, self.R = rows, dt, rows.size
        self.eps = eps_lw[rows] if eps_lw.shape[0] != rows.size else eps_lw
        self.eps_all = eps_lw
        self.back_index = None if back_index is None else np.asarray(back_index, dtype=np.int64)
        groups: dict = {}
        for p, r in enumerate(rows):
            n = int(grid.n_nodes[r])
            key = (n, grid.C[r, :n].tobytes(), grid.G[r, :n - 1].tobytes(), grid.back[r])
            groups.setdefault(key, []).append(p)
        self.groups = []
        for (n, _, _, back), pos in groups.items():
            r0 = rows[pos[0]]
            self.groups.append(_Group(np.array(pos), grid.C[r0, :n].copy(), grid.G[r0, :n - 1].copy(), back, dt))
            if back.type == "exposed":
                bad = self.back_index is None or np.any(self.back_index[np.array(pos)] < 0)
                if bad:
                    raise ThermalError("missing_back_facet", "an exposed back needs a back facet (UF-05-08)",
                                       facet_index=int(r0))

    def split(self, T: np.ndarray) -> list[np.ndarray]:
        """[R, J_max] → one [n, N] array per group (node-major, so every node row is contiguous)."""
        return [np.ascontiguousarray(T[g.pos, :g.n].T) for g in self.groups]

    def surface(self, xs: list[np.ndarray]) -> np.ndarray:
        """Surface temperature of every row [R]."""
        out = np.empty(self.R)
        for g, x in zip(self.groups, xs):
            out[g.pos] = x[0]
        return out

    def _advance_exposed(self, g, x, f_n, f_n1, rows, eps):
        """Both surfaces carry an energy balance; the matrix changes each step, so solve it here (Thomas)."""
        brows = self.back_index[g.pos]
        eps_b = self.eps_all[brows] if self.eps_all.shape[0] > brows.max() else eps
        flux = g.G[:, None] * (x[1:] - x[:-1])
        rhs = g.cdt[:, None] * x
        rhs[:-1] += 0.5 * flux
        rhs[1:] -= 0.5 * flux
        sf_n = _surface_flux(x[0], f_n, eps, rows)
        sb_n = _surface_flux(x[-1], f_n, eps_b, brows)
        rhs[0] += 0.5 * sf_n
        rhs[-1] += 0.5 * sb_n
        gl = np.concatenate([[0.0], g.G])
        gr = np.concatenate([g.G, [0.0]])
        diag0 = g.C / self.dt + 0.5 * (gl + gr)
        off = -0.5 * g.G
        tf, tb = x[0].copy(), x[-1].copy()
        for _ in range(2):                                          # linearize, then one Newton re-solve
            s0f, s1f = _linearized(tf, f_n1, eps, rows)
            s0b, s1b = _linearized(tb, f_n1, eps_b, brows)
            d = np.repeat(diag0[:, None], x.shape[1], axis=1)
            d[0] += 0.5 * s1f
            d[-1] += 0.5 * s1b
            r = rhs.copy()
            r[0] += 0.5 * s0f
            r[-1] += 0.5 * s0b
            for j in range(1, g.n):                                 # Thomas, forward sweep
                w = off[j - 1] / d[j - 1]
                d[j] = d[j] - w * off[j - 1]
                r[j] = r[j] - w * r[j - 1]
            y = np.empty_like(x)
            y[-1] = r[-1] / d[-1]
            for j in range(g.n - 2, -1, -1):
                y[j] = (r[j] - off[j] * y[j + 1]) / d[j]
            tf, tb = y[0], y[-1]
        if not (y.min() > 0 and y.max() < np.inf):
            bad = np.any(~np.isfinite(y) | (y <= 0), axis=0)
            raise ThermalError("non_physical_temperature", "non-finite or ≤ 0 K temperature",
                               facet_index=int(rows[np.argmax(bad)]))
        qs = 0.5 * (sf_n + (s0f - s1f * y[0]))
        qb = 0.5 * (sb_n + (s0b - s1b * y[-1]))
        return y, qs, qb, g.C @ (y - x)

    def last_node(self, xs: list[np.ndarray]) -> np.ndarray:
        """Deepest-node temperature of every row [R] (the back surface of a convective back)."""
        out = np.empty(self.R)
        for g, x in zip(self.groups, xs):
            out[g.pos] = x[-1]
        return out

    def back_surface(self, xs: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
        """(back facet indices, back-node temperatures) of the exposed rows."""
        idx, val = [], []
        for g, x in zip(self.groups, xs):
            if g.back.type == "exposed":
                idx.append(self.back_index[g.pos])
                val.append(x[-1])
        if not idx:
            return np.empty(0, dtype=np.int64), np.empty(0)
        return np.concatenate(idx), np.concatenate(val)

    def step(self, T: np.ndarray, f_n: Forcing, f_n1: Forcing, front_bc="energy_balance", t_n1: float | None = None
             ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """advance() on the [R, J_max] layout."""
        ys, q_surf, q_back, _ = self.advance(self.split(T), f_n, f_n1, front_bc, t_n1)
        T_out = T.copy()
        for g, y in zip(self.groups, ys):
            T_out[g.pos, :g.n] = y.T
        return T_out, q_surf, q_back

    def advance(self, xs: list[np.ndarray], f_n: Forcing, f_n1: Forcing, front_bc="energy_balance",
                t_n1: float | None = None) -> tuple[list[np.ndarray], np.ndarray, np.ndarray, np.ndarray]:
        """(group states after the step, q_surf [R], q_back [R], stored heat Σ C ΔT [R] J/m²)."""
        dt = self.dt
        ys = []
        q_surf = np.zeros(self.R)
        q_back = np.zeros(self.R)
        stored = np.zeros(self.R)
        dirichlet = isinstance(front_bc, tuple) and front_bc[0] == "dirichlet"
        for g, x in zip(self.groups, xs):                          # x [n, N]
            n, pos = g.n, g.pos
            rows = self.rows[pos]
            eps = self.eps[pos]
            if g.back.type == "exposed" and not dirichlet:
                y, qs, qb, heat = self._advance_exposed(g, x, f_n, f_n1, rows, eps)
                q_surf[pos], q_back[pos], stored[pos] = qs, qb, heat
                ys.append(y)
                continue
            flux = g.G[:, None] * (x[1:] - x[:-1])                 # into node j from node j + 1
            rhs = g.cdt[:, None] * x
            rhs[:-1] += 0.5 * flux
            rhs[1:] -= 0.5 * flux
            s_n = np.zeros(pos.size) if dirichlet else _surface_flux(x[0], f_n, eps, rows)
            rhs[0] += 0.5 * s_n
            bt, bh, bq = g.back.t_k, g.back.h_wm2k, g.back.q_wm2
            qb_n = 0.0
            bt_n = bt if f_n.t_back is None else f_n.t_back[rows]
            bt_1 = bt if f_n1.t_back is None else f_n1.t_back[rows]
            if g.back.type == "heat_flux":
                rhs[-1] += bq
            elif g.back.type == "convective":
                qb_n = bh * (bt_n - x[-1])
                rhs[-1] += 0.5 * qb_n + 0.5 * bh * bt_1
            elif g.fixed:
                qb_n = g.G[-1] * (x[-1] - x[-2])
                rhs[-1] = bt
            for j in range(n - 1, 0, -1):                          # upward elimination
                rhs[j - 1] -= g.m[j] * rhs[j]
            if dirichlet:
                t0_new = np.full(pos.size, front_bc[1](t_n1))
                s0 = s1 = None
            else:
                t_star = x[0]
                hc1, ta1 = _hc(f_n1, rows), _ta(f_n1, rows)
                for _ in range(2):                                  # linearize, then one Newton re-solve
                    s1 = 4.0 * eps * SIGMA_SB * t_star ** 3 + hc1
                    s0 = (f_n1.q_sw[rows] + eps * f_n1.lw_in[rows] + 3.0 * eps * SIGMA_SB * t_star ** 4
                          + hc1 * ta1)
                    t_star = (rhs[0] + 0.5 * s0) / (g.be[0] + 0.5 * s1)
                t0_new = t_star
            y = np.empty_like(x)
            y[0] = t0_new
            for j in range(1, n):
                y[j] = bt if (g.fixed and j == n - 1) else (rhs[j] - g.off[j - 1] * y[j - 1]) / g.be[j]
            if not (y.min() > 0 and y.max() < np.inf):              # also catches NaN
                bad = np.any(~np.isfinite(y) | (y <= 0), axis=0)
                raise ThermalError("non_physical_temperature", "non-finite or ≤ 0 K temperature",
                                   facet_index=int(rows[np.argmax(bad)]))
            if g.back.type == "heat_flux":
                qb = np.full(pos.size, bq)
            elif g.back.type == "convective":
                qb = 0.5 * (qb_n + bh * (bt_1 - y[-1]))
            elif g.fixed:
                qb = 0.5 * (qb_n + g.G[-1] * (y[-1] - y[-2]))
            else:
                qb = np.zeros(pos.size)
            cnt = n - 1 if g.fixed else n                           # a fixed back node stores nothing
            heat = g.C[:cnt] @ (y[:cnt] - x[:cnt])
            stored[pos] = heat
            if dirichlet:
                q_surf[pos] = heat / dt - qb
            else:
                q_surf[pos] = 0.5 * (s_n + (s0 - s1 * y[0]))
            q_back[pos] = qb
            ys.append(y)
        return ys, q_surf, q_back, stored


def _linearized(t_star, forcing: Forcing, eps, idx):
    """s(T) ≈ s0 − s1·T around t_star (absorbed short-wave + long-wave in − emission + convection)."""
    hc, ta = _hc(forcing, idx), _ta(forcing, idx)
    s1 = 4.0 * eps * SIGMA_SB * t_star ** 3 + hc
    s0 = forcing.q_sw[idx] + eps * forcing.lw_in[idx] + 3.0 * eps * SIGMA_SB * t_star ** 4 + hc * ta
    return s0, s1


def _surface_flux(t0, forcing: Forcing, eps, rows):
    hc, ta = _hc(forcing, rows), _ta(forcing, rows)
    return forcing.q_sw[rows] + eps * forcing.lw_in[rows] - eps * SIGMA_SB * t0 ** 4 + hc * (ta - t0)


@traced("irsim.thermal.thermal_step")
def thermal_step(T: np.ndarray, grid: LayerGrid, rows: np.ndarray, forcing_n: Forcing, forcing_n1: Forcing,
                 eps_lw: np.ndarray, dt: float, front_bc="energy_balance", t_n1: float | None = None,
                 back_index: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """One Crank–Nicolson step with linearized surface radiation and one Newton re-solve (UF-05-05).

    T [R, J_max] holds the solved facets listed in rows (indices into the grid/forcing arrays).
    run_thermal keeps one ThermalStepper for the whole run instead of calling this.
    front_bc: "energy_balance" or ("dirichlet", callable t → K) for analytic tests.
    Returns (T_next, q_surf_mean [R], q_back_mean [R]) with fluxes positive into the slab.
    """
    return ThermalStepper(grid, np.asarray(rows), eps_lw, dt, back_index).step(T, forcing_n, forcing_n1, front_bc, t_n1)


# ------------------------------------------------------------------ UF-05-06
@traced("irsim.thermal.env_temperature")
def env_temperature(t_surface: np.ndarray, facets: ThermalFacets, mode: str, t_air: float) -> float:
    """Area-weighted mean of object and ground-cell facets (scene_mean) or the air temperature (UF-05-06)."""
    if mode == "air":
        return float(t_air)
    xp = array_module(t_surface)
    sel = facets.kind != 2
    a = facets.area_m2[sel]
    if a.sum() <= 0:
        return float(t_air)
    t = t_surface[sel]
    if xp.any(~xp.isfinite(t)):
        raise ThermalError("non_finite_env", "NaN in facet temperatures")
    return float(xp.sum(a * t) / a.sum())


# ------------------------------------------------------------------ UF-05-07
@traced("irsim.thermal.run_thermal", assumptions=("A14",))
def run_thermal(facets: ThermalFacets, points: np.ndarray, grid: LayerGrid, materials: Sequence,
                weather: WeatherSeries, sun_at: Callable[[datetime], SunState],
                lit_at: Callable[[SunState], np.ndarray], v_sky: np.ndarray, frame_times: Sequence[datetime],
                dt_s: float, spinup_h: float, convection: tuple, t_env_mode: str,
                log: IrRunLog | None = None, backend: str = "cpu", v_sky_sw: np.ndarray | None = None,
                enclosures=None, labels: Sequence[str] | None = None, mean_reset: bool = False) -> ThermalResult:
    """Integrate from first frame − spin-up to the last frame; frame temperatures by linear interpolation.

    backend "gpu" keeps the layer states, forcing and step arithmetic on the device (thermal/gpu.py); the
    sun visibility queries and the frame temperatures stay on the host.
    enclosures (thermal/enclosure.py, REQ-031): each enclosure's air is one node, stepped after the facets
    with their new temperatures; the facets see the node's value from the step before.
    labels (REQ-038): one name per facet (object/part, ground); a not-converged run reports its facets by name
    with the spin-up that would bring each under CONVERGED_K. None groups the facets by kind.
    mean_reset (REQ-039): at the end of each of the first floor(D/2) whole spin-up days (D = whole days of
    spin-up), the day-mean node profile of every adiabatic- or fixed-back column is replaced by its steady profile
    (uniform at the day-mean surface temperature; linear in thermal resistance to a fixed back), the diurnal swing
    kept. The probe copy gets the same treatment, so the convergence check still measures what is left.
    The probe copy has its own enclosure air nodes, also started PROBE_K warmer, and they are compared with the
    facets (REQ-040). The check scales each probe difference by max(1, |last-day mean − start| / PROBE_K): the
    start error a value actually had, so report.start_memory_k (and the warning) is never below init_sensitivity_k.
    """
    log = log if log is not None else IrRunLog()
    nf = facets.n
    mats = {m.index: m for m in materials}
    solved_rows = np.nonzero(grid.n_nodes > 0)[0]
    gpu = backend == "gpu" and solved_rows.size > 0
    if gpu:
        import cupy as xp
        from types import SimpleNamespace

        from .gpu import GpuThermalStepper as Stepper
        dev = SimpleNamespace(n=nf, normal=xp.asarray(facets.normal), kind=xp.asarray(facets.kind),
                              area_m2=xp.asarray(facets.area_m2))
        host = lambda a: a.get()                                        # noqa: E731
    else:
        xp, Stepper, dev, host = np, ThermalStepper, facets, (lambda a: a)
    fixed_h = np.asarray(facets.fixed_temperature_k, dtype=np.float64)
    air_h = is_air(fixed_h)
    fixed, air_mask = xp.asarray(fixed_h), xp.asarray(air_h)

    def fixed_at(t_air):                # REQ-027: air-following fixed facets take this step's air temperature
        return xp.where(air_mask, fixed - AIR_BASE_K + float(t_air), fixed)
    alpha = np.zeros(nf)
    eps = np.zeros(nf)
    for f in solved_rows:
        th = mats[int(facets.material_idx[f])].thermal
        alpha[f], eps[f] = th.alpha_s, th.eps_lw
    back_index = None
    if facets.back_of is not None:
        back_index = facets.back_of[solved_rows]
        has = back_index >= 0
        alpha[back_index[has]], eps[back_index[has]] = alpha[solved_rows[has]], eps[solved_rows[has]]
    t_first, t_last = frame_times[0], frame_times[-1]
    t_start = t_first - timedelta(hours=spinup_h)
    tf = np.array([(t - t_start).total_seconds() for t in frame_times])
    n_steps = int(math.ceil(tf[-1] / dt_s - 1e-9))
    report = {"converged": True, "init_sensitivity_k": 0.0, "start_memory_k": 0.0, "energy_residual_rel": 0.0,
              "n_steps": n_steps}
    if solved_rows.size == 0:
        air = [weather.at((t - weather.t0).total_seconds())["t_air_k"] for t in frame_times]
        t_frames = np.stack([fixed_at(a) for a in air]).astype(np.float32)
        t_env = np.array([env_temperature(fixed_at(a), facets, t_env_mode, a) for a in air])
        return ThermalResult(t_frames, t_env, v_sky, report)

    def wt(t_rel):                      # weather time axis is relative to weather.t0
        return t_rel + (t_start - weather.t0).total_seconds()

    w0 = weather.at(wt(0.0))
    J = grid.j_max
    R = solved_rows.size
    T = np.full((R, J), w0["t_air_k"])
    lastn = grid.n_nodes[solved_rows] - 1
    fixed_back = np.array([grid.back[r].type == "fixed_temp" for r in solved_rows])
    if np.any(fixed_back):
        T[np.nonzero(fixed_back)[0], lastn[fixed_back]] = [grid.back[r].t_k for r in solved_rows[fixed_back]]
    probe_on = tf[0] > 0
    Tp = T + PROBE_K if probe_on else None
    if Tp is not None and np.any(fixed_back):
        Tp[np.nonzero(fixed_back)[0], lastn[fixed_back]] = T[np.nonzero(fixed_back)[0], lastn[fixed_back]]
    surf = np.where(air_h, fixed_h - AIR_BASE_K + float(w0["t_air_k"]), fixed_h)
    surf[solved_rows] = T[:, 0]
    if back_index is not None:
        has = back_index >= 0
        surf[back_index[has]] = T[has, lastn[has]]
    t_env = env_temperature(surf, facets, t_env_mode, w0["t_air_k"])
    surf = xp.asarray(surf)
    rows_x = xp.asarray(solved_rows)
    v_sky_x, alpha_x = xp.asarray(v_sky), xp.asarray(alpha)
    v_sw_x = None if v_sky_sw is None else xp.asarray(v_sky_sw)
    # Sunlit fractions are reused while the sun stays within LIT_REUSE_DEG of a direction already solved: first the
    # one in use, then any earlier one (the sun retraces its path each spin-up day). Kept up to LIT_CACHE_BYTES.
    cur = {"key": None, "dir": None, "lit": None}
    seen_dirs = np.empty((0, 3))
    seen_lit: list = []
    cache_left = LIT_CACHE_BYTES

    def _close(a, b):
        return math.degrees(math.acos(min(1.0, float(np.dot(a, b))))) < LIT_REUSE_DEG

    def forcing_at(step):
        nonlocal seen_dirs, cache_left
        t_utc = t_start + timedelta(seconds=step * dt_s)
        sun = sun_at(t_utc)
        if sun.below_horizon:
            if cur["key"] != "night":
                cur.update(key="night", dir=None, lit=xp.asarray(lit_at(sun)))
        elif not (cur["dir"] is not None and _close(sun.dir_enu, cur["dir"])):
            d = np.asarray(sun.dir_enu, dtype=np.float64)
            k = int(np.argmax(seen_dirs @ d)) if len(seen_lit) else -1
            if k >= 0 and _close(d, seen_dirs[k]):
                cur.update(key=k, dir=seen_dirs[k], lit=xp.asarray(seen_lit[k]))
            else:
                lit = np.asarray(lit_at(sun))
                report["lit_queries"] = report.get("lit_queries", 0) + 1
                if lit.nbytes <= cache_left:
                    seen_dirs = np.vstack([seen_dirs, d])
                    seen_lit.append(lit)
                    cache_left -= lit.nbytes
                cur.update(key=("new", step), dir=d, lit=xp.asarray(lit))
        return surface_forcing(wt(step * dt_s), sun, cur["lit"], v_sky_x, weather, dev, alpha_x, t_env,
                               convection, log, report, v_sw_x)

    enc = _EnclosureAir(enclosures, facets, grid, solved_rows, w0["t_air_k"], dt_s, xp, v_sky_x, eps)
    # REQ-040: the probe copy has its own air nodes, started PROBE_K warmer like its layers
    enc_p = (_EnclosureAir(enclosures, facets, grid, solved_rows, w0["t_air_k"] + PROBE_K, dt_s, xp, v_sky_x, eps)
             if enc.n and probe_on else None)

    def forcing_pair(step):
        """(forcing of the main solution, forcing of the probe copy or None) at one step."""
        base = forcing_at(step)
        return enc.apply(base, t_env), (None if enc_p is None else enc_p.apply(base, t_env))

    stepper = Stepper(grid, solved_rows, eps, dt_s, back_index)
    f_n, fp_n = forcing_pair(0)
    t_frames = np.zeros((len(frame_times), nf), dtype=np.float32)
    env_frames = np.zeros(len(frame_times))
    resid = xp.zeros(R)
    gross = xp.zeros(R)
    advance = traced("irsim.thermal.thermal_step")(stepper.advance)
    state = stepper.split(T)
    probe_state = None if Tp is None else stepper.split(Tp)
    k_next = 0
    prev_surf, prev_env = surf.copy(), t_env
    prev_probe = None if probe_state is None else stepper.surface(probe_state)
    prev_air = enc.t_air.copy()
    air_frames = np.zeros((len(frame_times), enc.n))
    # REQ-039: mean-profile resets at the end of spin-up days 1 … n_reset (first half of the spin-up)
    resets = _ResetPlan(stepper.groups, xp) if mean_reset else None
    n_reset = math.floor(tf[0] / PROBE_RATE_DAY_S + 1e-9) // 2 if resets and resets.any else 0
    t_c = n_reset * PROBE_RATE_DAY_S
    # REQ-038: first of the two probe readings, whole days before the first frame (same time of day) and near the
    # middle of what follows the last reset; the middle itself when that is shorter than two days
    days = math.floor(0.5 * (tf[0] - t_c) / PROBE_RATE_DAY_S)
    t_rate = tf[0] - days * PROBE_RATE_DAY_S if days >= 1 else 0.5 * (t_c + tf[0])
    probe_a = None
    report["mean_resets"] = n_reset
    prev_air_p = None if enc_p is None else enc_p.t_air.copy()
    air_names = [f"{n} (air)" for n in enc.e.names] if enc.n else []
    # REQ-040: surface (and air) means over the last day before the first frame, to size the start error
    t_mean0 = tf[0] - min(PROBE_RATE_DAY_S, tf[0])
    mean_acc = {"s": None, "a": None, "n": 0}
    for step in range(n_steps):
        f_n1, fp_n1 = forcing_pair(step + 1)
        state, q_s, q_b, stored = advance(state, f_n, f_n1)
        resid += (q_s + q_b) * dt_s - stored
        gross += xp.abs(q_s) * dt_s
        if probe_state is not None:
            probe_state = advance(probe_state, f_n if fp_n is None else fp_n, f_n1 if fp_n1 is None else fp_n1)[0]
        if n_reset and (step + 1) * dt_s <= t_c + 1e-9:
            resets.add(state, probe_state)
            if (step + 1) * dt_s >= resets.done * PROBE_RATE_DAY_S + PROBE_RATE_DAY_S - 1e-9:
                resets.apply(state, probe_state)
        surf = fixed_at(f_n1.t_air)
        surf[rows_x] = stepper.surface(state)
        b_idx, b_val = stepper.back_surface(state)
        surf[b_idx] = b_val
        t1 = (step + 1) * dt_s
        env_new = env_temperature(surf, dev, t_env_mode, f_n1.t_air)
        if enc.n:
            enc.advance(surf, stepper.last_node(state), f_n1.t_air)
        if enc_p is not None and probe_state is not None:
            surf_p = fixed_at(f_n1.t_air)
            surf_p[rows_x] = stepper.surface(probe_state)
            pb_idx, pb_val = stepper.back_surface(probe_state)
            surf_p[pb_idx] = pb_val
            enc_p.advance(surf_p, stepper.last_node(probe_state), f_n1.t_air)
        if probe_state is not None and t_mean0 + 1e-9 < t1 <= tf[0] + 1e-9:
            s_now = surf[rows_x]
            mean_acc["s"] = s_now.copy() if mean_acc["s"] is None else mean_acc["s"] + s_now
            mean_acc["a"] = enc.t_air.copy() if mean_acc["a"] is None else mean_acc["a"] + enc.t_air
            mean_acc["n"] += 1
        if probe_state is not None and probe_a is None and t1 >= t_rate - 1e-9:
            d_air = np.abs(enc_p.t_air - enc.t_air) if enc_p is not None else np.empty(0)
            probe_a = (t1, np.concatenate([host(xp.abs(stepper.surface(probe_state) - surf[rows_x])), d_air]))
        while k_next < len(frame_times) and tf[k_next] <= t1 + 1e-9:
            w = 1.0 - (t1 - tf[k_next]) / dt_s
            t_frames[k_next] = host(((1.0 - w) * prev_surf + w * surf).astype(np.float32))
            env_frames[k_next] = (1.0 - w) * prev_env + w * env_new
            air_frames[k_next] = (1.0 - w) * prev_air + w * enc.t_air
            if k_next == 0 and probe_state is not None:
                probe = (1.0 - w) * prev_probe + w * stepper.surface(probe_state)
                main = (1.0 - w) * prev_surf[rows_x] + w * surf[rows_x]
                diff = host(xp.abs(probe - main))
                if enc_p is not None:                       # REQ-040: the air nodes are compared too
                    air_p = (1.0 - w) * prev_air_p + w * enc_p.t_air
                    diff = np.concatenate([diff, np.abs(air_p - air_frames[k_next])])
                report["init_sensitivity_k"] = float(diff.max())
                scale = _start_scale(mean_acc, enc_p is not None, float(w0["t_air_k"]), host, diff.size)
                memory = diff * scale
                worst = float(memory.max())
                report["start_memory_k"] = worst
                if worst > CONVERGED_K:
                    report["converged"] = False
                    names = np.concatenate([_facet_groups(facets, labels)[solved_rows],
                                            np.array(air_names if enc_p is not None else [], dtype=object)])
                    scaled_a = None if probe_a is None else (probe_a[0], probe_a[1] * scale)
                    groups, need_h = _unconverged(memory, scaled_a, float(tf[0]), names, t_c)
                    report["unconverged"], report["spinup_needed_h"] = groups, need_h
                    log.warn("THERMAL_NOT_CONVERGED", _not_converged_detail(memory, groups, need_h,
                                                                            report["init_sensitivity_k"]))
                probe_state, enc_p = None, None
            k_next += 1
        prev_probe = None if probe_state is None else stepper.surface(probe_state)
        prev_surf, prev_env = surf.copy(), env_new
        prev_air = enc.t_air.copy()
        prev_air_p = None if enc_p is None else enc_p.t_air.copy()
        t_env = env_new
        f_n, fp_n = f_n1, (None if enc_p is None else fp_n1)
    rel = xp.abs(resid) / xp.maximum(gross, 1e-300)
    report["energy_residual_rel"] = float(rel.max())
    if enc.n:
        report["enclosures"] = enc.report(air_frames)
    return ThermalResult(t_frames, env_frames, v_sky, report)


class _ResetPlan:
    """Day-mean node profiles of the adiabatic- and fixed-back groups, and their reset (REQ-039).

    The time mean of a periodic conduction state is the steady profile: uniform behind an adiabatic back, linear
    in thermal resistance to a fixed back. A reset shifts each node by (steady − day mean), so the diurnal swing
    stays and only the slow part, still carrying the start temperature, is replaced.
    """

    def __init__(self, groups, xp):
        self.xp, self.idx, self.weight = xp, [], {}
        for i, g in enumerate(groups):
            if g.back.type == "adiabatic":
                self.idx.append(i)
            elif g.back.type == "fixed_temp":
                r = np.concatenate([[0.0], np.cumsum(1.0 / g.G)])
                self.idx.append(i)
                self.weight[i] = (xp.asarray((r / r[-1])[:, None]), float(g.back.t_k))
        self.any = bool(self.idx)
        self.sums, self.n, self.done = {}, 0, 0

    def add(self, state, probe):
        for k, xs in (("s", state), ("p", probe)):
            if xs is None:
                continue
            for i in self.idx:
                acc = self.sums.get((k, i))
                self.sums[(k, i)] = xs[i].copy() if acc is None else acc + xs[i]
        self.n += 1

    def apply(self, state, probe):
        for k, xs in (("s", state), ("p", probe)):
            if xs is None:
                continue
            for i in self.idx:
                mean = self.sums[(k, i)] / self.n
                if i in self.weight:
                    w, t_back = self.weight[i]
                    steady = mean[0:1] + (t_back - mean[0:1]) * w
                else:
                    steady = mean[0:1]
                xs[i] += steady - mean
        self.sums, self.n = {}, 0
        self.done += 1


def _facet_groups(facets: ThermalFacets, labels) -> np.ndarray:
    """Name of each facet for the convergence report: the given labels, else its kind."""
    if labels is not None:
        return np.asarray(labels, dtype=object)
    kinds = np.array(["object", "ground", "far ground", "back"], dtype=object)
    return kinds[np.asarray(facets.kind, dtype=np.int64)]


def _unconverged(d_b: np.ndarray, probe_a, t_b: float, names: np.ndarray, t_0: float = 0.0):
    """Not-converged facets grouped by name, and the spin-up that would bring them under CONVERGED_K (REQ-038).

    The probe difference is read twice, d_a at t_a and d_b at the first frame t_b; times count from t_0, the spin-up
    start or the last mean reset (REQ-039). The tail is fitted as d ∝ t^(−p), p = ln(d_a / d_b) / ln(t_b / t_a):
    heat soaking into deep ground falls as t^(−1/2), and an exponential tail is overestimated, never
    underestimated. A facet then needs a spin-up of t_0 + t_b · (d_b / CONVERGED_K)^(1/p). A facet whose
    difference did not shrink, or that would need more than ESTIMATE_MAX_X times the spin-up, has no estimate
    (None), and then neither has its group nor the run.
    """
    bad = d_b > CONVERGED_K
    need_s = np.full(d_b.shape, np.nan)
    if probe_a is not None and t_0 < probe_a[0] < t_b:
        t_a, t_b = probe_a[0] - t_0, t_b - t_0
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):   # a barely shrinking tail → inf
            p = np.log(probe_a[1] / d_b) / math.log(t_b / t_a)
            ok = bad & np.isfinite(p) & (p > 0.0)
            need_s[ok] = t_0 + t_b * np.exp(np.log(d_b[ok] / CONVERGED_K) / p[ok])
        need_s[need_s > ESTIMATE_MAX_X * (t_0 + t_b)] = np.nan          # a barely shrinking tail: no estimate
    groups = []
    for name in np.unique(names[bad]):
        sel = bad & (names == name)
        e = need_s[sel]
        need = None if np.any(~np.isfinite(e)) else int(math.ceil(float(e.max()) / 3600.0))
        groups.append({"group": str(name), "facets": int(sel.sum()), "max_k": round(float(d_b[sel].max()), 3),
                       "spinup_needed_h": need})
    groups.sort(key=lambda g: -g["max_k"])
    needs = [g["spinup_needed_h"] for g in groups]
    return groups, (None if None in needs else max(needs))


def _start_scale(acc: dict, with_air: bool, t_start: float, host, size: int) -> np.ndarray:
    """max(1, |last-day mean − start temperature| / PROBE_K) per compared value (REQ-040).

    The probe tells how much of a PROBE_K start error is left; a facet whose start was off by more (a slab under
    glass starts at the air temperature, some 35 K below its mean) keeps proportionally more of it.
    """
    if not acc["n"]:
        return np.ones(size)
    parts = [host(acc["s"]) / acc["n"]] + ([acc["a"] / acc["n"]] if with_air else [])
    off = np.abs(np.concatenate(parts) - t_start)
    return np.maximum(1.0, off / PROBE_K)


def _not_converged_detail(diff: np.ndarray, groups: list, need_h, probe_k: float | None = None) -> str:
    """Warning text: count and worst start memory, the worst groups, the spin-up estimate."""
    top = ", ".join(f"{g['group']} {g['facets']} ({g['max_k']:.3f} K)" for g in groups[:5])
    more = f" and {len(groups) - 5} more" if len(groups) > 5 else ""
    tail = (f"a spin-up of about {need_h} h would bring them under {CONVERGED_K} K" if need_h is not None
            else "the difference did not shrink over the last part of the spin-up, no estimate")
    probe = "" if probe_k is None else f" (probe {probe_k:.3f} K for a {PROBE_K:g} K start offset)"
    return (f"{int(np.sum(diff > CONVERGED_K))} facets, max remaining start error {float(diff.max()):.3f} K{probe}; "
            f"{top}{more}; {tail}")


class _EnclosureAir:
    """Air nodes of the enclosures inside run_thermal: per-facet forcing overrides and the node step.

    Inside fronts convect to the air node (h_inside) and exchange their non-sky long-wave with the mean
    radiant temperature T_mrt of the enclosure's surfaces. An inward convective back has one combined
    coefficient h (convection + radiation, e.g. 7.7 = 1/0.13 for glass): its convective part h_c =
    min(h_inside, h) goes to the air node, the rest h_r = h − h_c to T_mrt, so its back temperature is the
    operative (h_c·T_a + h_r·T_mrt)/h. T_mrt weights each surface by its radiative conductance (A·4εσT³
    for fronts, A·h_r for backs), so the net long-wave exchange inside sums to zero to first order (REQ-031).
    """

    def __init__(self, enclosures, facets: ThermalFacets, grid: LayerGrid, solved_rows: np.ndarray, t0: float,
                 dt: float, xp, v_sky=None, eps_lw=None):
        self.n = 0 if enclosures is None else enclosures.n
        self.t_air = np.full(self.n, float(t0))
        self.t_mrt = self.t_air.copy()
        if not self.n:
            return
        from .enclosure import step_enclosure_air
        self._step = step_enclosure_air
        self.e, self.dt, self.xp, self.nf = enclosures, dt, xp, facets.n
        area = np.asarray(facets.area_m2)
        fi = np.nonzero((enclosures.front >= 0) & (area > 0))[0]
        pos_of = np.full(facets.n, -1, dtype=np.int64)
        pos_of[solved_rows] = np.arange(solved_rows.size)
        bi = np.nonzero((enclosures.back >= 0) & (pos_of >= 0))[0]
        bi = bi[[grid.back[r].type == "convective" for r in bi]] if bi.size else bi
        self.fe, self.be = enclosures.front[fi], enclosures.back[bi]
        self.fw = enclosures.h_inside[self.fe] * area[fi]                   # W/K, inside fronts → air
        bh = np.array([grid.back[r].h_wm2k for r in bi], dtype=np.float64)
        bc = np.minimum(enclosures.h_inside[self.be], bh)
        self.bw = bc * area[bi]                                             # W/K, inward backs → air
        self.mix_air = np.where(bh > 0, bc / np.where(bh > 0, bh, 1.0), 1.0)    # share of T_a in the operative
        self.brw = (bh - bc) * area[bi]                                     # W/K, inward backs ↔ T_mrt
        self.ha = (np.bincount(self.fe, self.fw, self.n) + np.bincount(self.be, self.bw, self.n))
        self.fa = area[fi]
        eps = np.ones(facets.n) if eps_lw is None else np.asarray(eps_lw, dtype=np.float64)
        self.f_rad = 4.0 * eps[fi] * SIGMA_SB * self.fa                     # × T³ → W/K
        self.not_sky = 1.0 - xp.clip(xp.asarray(v_sky)[xp.asarray(fi)], 0.0, 1.0)
        tb = np.zeros(facets.n)
        for r in solved_rows:
            if grid.back[r].type == "convective":
                tb[r] = grid.back[r].t_k
        self.fi, self.bi_pos = xp.asarray(fi), xp.asarray(pos_of[bi])
        self.fi_h, self.bi = fi, xp.asarray(bi)
        self.h_front = xp.asarray(enclosures.h_inside[self.fe])
        self.mix_x = xp.asarray(self.mix_air)
        self.tb_base = xp.asarray(tb)
        self.n_front = np.bincount(self.fe, minlength=self.n)
        self.n_back = np.bincount(self.be, minlength=self.n)

    def apply(self, f: Forcing, t_env: float) -> Forcing:
        """Per-facet overrides for one forcing (the air and T_mrt of the step before)."""
        if not self.n:
            return f
        xp = self.xp
        lw = f.lw_in.copy()
        mrt = xp.asarray(self.t_mrt[self.fe])
        lw[self.fi] = lw[self.fi] + self.not_sky * SIGMA_SB * (mrt ** 4 - float(t_env) ** 4)
        hc = xp.full(self.nf, float(f.h_c))
        ta = xp.full(self.nf, float(f.t_air))
        hc[self.fi] = self.h_front
        ta[self.fi] = xp.asarray(self.t_air[self.fe])
        tb = self.tb_base.copy()
        tb[self.bi] = self.mix_x * xp.asarray(self.t_air[self.be]) + (1.0 - self.mix_x) * xp.asarray(self.t_mrt[self.be])
        return Forcing(f.q_sw, lw, f.h_c, f.t_air, hc, ta, tb)

    def advance(self, surf, last_node, t_out: float) -> None:
        xp = self.xp
        ts = surf[self.fi]
        tbk = last_node[self.bi_pos]
        ts, tbk = (ts.get(), tbk.get()) if xp is not np else (ts, tbk)
        hat = np.bincount(self.fe, self.fw * ts, self.n) + np.bincount(self.be, self.bw * tbk, self.n)
        wf = self.f_rad * ts ** 3
        wsum = np.bincount(self.fe, wf, self.n) + np.bincount(self.be, self.brw, self.n)
        wt = np.bincount(self.fe, wf * ts, self.n) + np.bincount(self.be, self.brw * tbk, self.n)
        self.t_mrt = np.where(wsum > 0, wt / np.maximum(wsum, 1e-300), self.t_mrt)
        self.t_air = self._step(self.t_air, float(t_out), self.dt, self.e.volume_m3, self.e.ach_per_h, self.ha, hat)

    def report(self, air_frames: np.ndarray) -> dict:
        return {name: {"volume_m3": float(self.e.volume_m3[i]), "air_changes_per_hour": float(self.e.ach_per_h[i]),
                       "inside_fronts": int(self.n_front[i]), "inward_backs": int(self.n_back[i]),
                       "air_k": [float(v) for v in air_frames[:, i]]}
                for i, name in enumerate(self.e.names)}
