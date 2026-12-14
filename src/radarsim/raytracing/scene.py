"""UF-10-10 trace_scene: IF-10 entry point. Visibility, specular chains and mixed paths -> TracedScene."""
from __future__ import annotations

import dataclasses
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ..constants import C0
from ..errors import RaytracingError
from ..trace import set_flag, traced
from ..types import (BackendHandle, EquivalentScatterers, Illumination, PlatformState, RaytracingSummary, Scatterers,
                     SceneMesh, TracedScene, ValidatedConfig, _ro)
from .blocks import plan_blocks
from .bvh import build_bvh
from .chains import MeshDevice, trace_chains
from .intersect import Intersector
from .mixed import trace_mixed_paths
from .visibility import compute_visibility

CELL_FRACTION = 0.4              # equivalent-scatterer cell in units of min(c/2B, lambda/2Psi) (P11-D13)


def _sync(backend: BackendHandle) -> None:
    if backend.kind == "gpu":
        backend.xp.cuda.Device().synchronize()


def append_equivalents(sc: Scatterers, eq: EquivalentScatterers, illumination: Illumination) -> Scatterers:
    """Base rows unchanged, equivalent scatterers appended as isotropic points (P11-D2)."""
    n, m = sc.n, eq.n
    if m == 0:
        return dataclasses.replace(sc, illumination=illumination, n_base=n)
    ph = np.mod(np.angle(eq.amp_m), 2.0 * math.pi)
    ph[ph >= 2.0 * math.pi] = 0.0
    pol = sc.pol_phase_rad
    return dataclasses.replace(
        sc, pos_m=_ro(np.concatenate([sc.pos_m, eq.pos_m])),
        sigma_m2=_ro(np.concatenate([sc.sigma_m2, np.abs(eq.amp_m) ** 2])),
        phase0_rad=_ro(np.concatenate([sc.phase0_rad, ph])),
        pattern_id=_ro(np.concatenate([sc.pattern_id, np.full(m, -1, np.int32)])),
        pol_phase_rad=None if pol is None else _ro(np.concatenate([pol, np.zeros((m, 2))])),
        tri_id=_ro(np.concatenate([sc.tri_id, np.full(m, -1, np.int32)])), illumination=illumination, n_base=n)


@traced("IF-10.trace_scene")
def trace_scene(validated_config: ValidatedConfig, platform_state: PlatformState, scatterers: Scatterers,
                scene_mesh: SceneMesh, backend: BackendHandle) -> tuple[TracedScene, list]:
    """(TracedScene, warnings) of a scene with mesh targets.

    Raises:
        RaytracingError: no mesh, or multi-bounce requested without a polarization channel.
        BackendError: GPU failure (IF-09 applies its fallback policy).
    """
    vc = validated_config
    if scene_mesh is None:
        raise RaytracingError("no mesh")
    d = vc.derived
    max_order = int(vc["raytracing.max_order"])
    shadow = bool(vc["raytracing.shadow"])
    update = vc["raytracing.update"]
    spacing_lambda = float(vc["raytracing.ray_spacing_lambda"])
    channel = vc.get("radar.polarization")
    reflect = any(f.reflector for f in scene_mesh.faces) and (
        max_order >= 2 or any(f.surface == "smooth" for f in scene_mesh.faces))
    if channel is None and (max_order >= 2 or any(f.surface == "smooth" for f in scene_mesh.faces)):
        raise RaytracingError("multi-bounce paths need radar.polarization")
    lam = C0 / vc["radar.f_c_hz"]
    k = 2.0 * math.pi / lam
    cell = CELL_FRACTION * min(d.slant_res_unit_m, d.az_res_unit_m)
    ox, oy = vc["grid.origin_m"]
    dx, dy = vc["grid.spacing_m"]
    nx, ny = vc["grid.size"]
    center = np.array([ox + (nx - 1) * dx / 2.0, oy + (ny - 1) * dy / 2.0, vc["grid.z_m"]])
    plan = plan_blocks(platform_state, center, update, d.raytracing_block_deg)
    stage = {}
    t0 = time.perf_counter()
    bvh = build_bvh(scene_mesh)
    ix = Intersector(scene_mesh, backend, bvh)
    _sync(backend)
    stage["bvh"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    budget = 0.25 * vc["processing.memory_budget_gb"] * (1 << 30)
    vis, grazing, occluded, fp = compute_visibility(scatterers, scene_mesh, ix, plan, shadow, budget)
    _sync(backend)
    stage["visibility"] = time.perf_counter() - t0
    parts, n_rays, families = [], {}, {}
    t0 = time.perf_counter()
    if reflect:
        md = MeshDevice(scene_mesh, ix)
        lo, hi = scene_mesh.bbox()

        def block(b: int):
            rays: dict = {}
            try:
                return trace_chains(ix, md, plan.radar_pos_m[b], 0.5 * (lo + hi), spacing_lambda * lam, max_order, k,
                                    channel, cell, rays), rays
            except RaytracingError as exc:
                raise exc.in_block(b) from exc

        workers = 1
        if backend.kind == "cpu":                       # blocks are independent; results are taken in block order
            w = vc["processing.workers"]
            workers = min(plan.n_blocks, min(os.cpu_count() or 1, 8) if w is None else int(w))
        if workers > 1:
            with ThreadPoolExecutor(max_workers=workers) as ex:
                results = list(ex.map(block, range(plan.n_blocks)))
        else:
            results = map(block, range(plan.n_blocks))
        for b, ((pos, amp, order, path), rays) in enumerate(results):
            for m, c in rays.items():
                n_rays[m] = n_rays.get(m, 0) + c
            m = len(amp)
            if m:
                parts.append(EquivalentScatterers(pos, amp, order, np.zeros(m, np.int8),
                                                  np.tile(np.array([[b, b + 1]], np.int32), (m, 1)), path,
                                                  np.full(m, -1, np.int64)))
        _sync(backend)
    stage["chains"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    if reflect and max_order >= 2:
        mixed, families = trace_mixed_paths(scatterers, scatterers.n, scene_mesh, ix, plan, fp, max_order, k, channel)
        parts.append(mixed)
        _sync(backend)
    stage["mixed"] = time.perf_counter() - t0
    eq = EquivalentScatterers.concat(parts)
    eq = eq.take(np.lexsort((eq.kind, eq.block_range[:, 0])))        # stable: start block, kind, creation order
    if eq.n and not (np.all(np.isfinite(eq.pos_m)) and np.all(np.isfinite(eq.amp_m))):
        raise RaytracingError("non-finite equivalent scatterer")
    rows = np.full((scatterers.n + eq.n, 2), -1, np.int32)
    rows[scatterers.n:] = eq.block_range
    ill = Illumination(plan.block_of_pulse, vis, rows)
    out = append_equivalents(scatterers, eq, ill)
    count = {int(o): int(np.count_nonzero(eq.order == o)) for o in np.unique(eq.order)}
    summary = RaytracingSummary(shadow, max_order, update, plan.block_deg, spacing_lambda, cell, plan.n_blocks,
                                tuple(int(x) for x in plan.center_pulse), n_rays, count, families, grazing, occluded,
                                {"n_nodes": bvh.n_nodes, "depth": bvh.depth}, stage)
    set_flag("raytracing", {"shadow": shadow, "max_order": max_order, "update": update, "block_deg": plan.block_deg,
                            "ray_spacing_lambda": spacing_lambda, "cell_m": cell, "polarized": channel is not None})
    warnings = [("MESH_FACE_GRAZING", f"face {f}: {100.0 * v:.2f} % of the (point, block) pairs facing the radar are "
                                      f"above 70 deg and contribute 0") for f, v in sorted(grazing.items())]
    return TracedScene(out, plan, eq, summary), warnings
