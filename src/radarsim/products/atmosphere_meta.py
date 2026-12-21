"""IF-07 P2-2 (2026-12-21): metadata.atmosphere (UF-07-02) and the P2-2 model-assumption sentences (UF-07-01)."""
from __future__ import annotations

import math

import numpy as np

MODEL_TEXT = {"refractivity": "exponential N = N_s exp(-h/H), ITU-R P.453-14 eq. (11) reference profile",
              "gases": "ITU-R P.676-13 Annex 1 line-by-line through the ITU-R P.835-7 Annex 1 reference atmosphere",
              "rain": "ITU-R P.838-3 eqs (1)-(5), uniform below the rain height"}


def atmosphere_flags(vc) -> dict | None:
    atm = getattr(vc.derived, "atmosphere", None)
    if atm is None:
        return None
    return {"refractivity": atm.refractivity is not None, "gases": atm.gases is not None,
            "rain": atm.rain is not None, "compensation": bool(vc.get("processing.atmosphere_compensation"))}


def p22_assumptions(fl: dict | None) -> dict:
    """P2-A11 .. P2-A17, P2-A20 sentences from the P2-2 flags; none without them."""
    if not fl:
        return {}
    out = {"atmosphere": "stratified troposphere along straight legs (scene.atmosphere); radar.loss_db holds no "
                         "atmospheric loss (P2-2 constraint, replaces A4)",
           "p22_stratified": "horizontally uniform, time-invariant stratified atmosphere: N, gas and rain gamma "
                             "depend on height only (P2-A11)",
           "p22_no_ionosphere": "no ionosphere: the platform is below it (P2-A15)",
           "p22_round_trip": "constant-velocity round trip of the transmit state for the delay legs (P2-A16)"}
    if fl.get("refractivity"):
        out["p22_straight_path"] = ("straight transmit and receive legs; ray bending is a second-order optical-path "
                                    "effect recorded in the budget (P2-A12)")
    if fl.get("refractivity") or fl.get("gases"):
        out["p22_non_dispersive"] = ("non-dispersive troposphere; gas attenuation at f_c over the whole band "
                                     "(P2-A13)")
    if fl.get("rain"):
        out["p22_rain"] = ("uniform rain below the rain height; no rain delay, volume scattering or "
                           "depolarization (P2-A14)")
        out["p22_rain_polarization"] = ("rain polarization tilt H 0, V 90 deg in the local horizontal basis; "
                                        "attitude roll does not rotate it (P2-A20)")
    if fl.get("compensation"):
        out["p22_compensation"] = ("imaging and calibration undo the atmosphere with the true model and "
                                   "parameters (P2-A17)")
    return out


def _reference_pulse(ps, vc, point: np.ndarray) -> int:
    """Weighted centre pulse of the processed-aperture window at one point (UF-05-05, as the image uses it)."""
    from ..imaging.bp import azimuth_weights
    from ..signal.geometry import antenna_frame
    from ..config import az_window_spec
    aw = az_window_spec(vc.values)
    psi = vc.derived.processed_aperture_rad
    pts = point.reshape(1, 3)
    if ps.aperture_ref is None:
        u_along = antenna_frame(ps.vel_mps, vc["radar.look_side"], vc["radar.look_angle_rad"])[0]
        w = azimuth_weights(ps.pos_m, u_along, pts, aw, psi)
    else:
        from ..attitude import find_beam_centre
        from ..imaging.form_slc import pulse_along_axes
        _u, bc = find_beam_centre(ps.pos_m, ps.vel_mps, pulse_along_axes(ps), pts, u_ref=ps.aperture_ref)
        w = azimuth_weights(ps.pos_m, None, pts, aw, psi, u_ref=ps.aperture_ref, psi_c=bc.squint_rad)
    w = np.asarray(w)[:, 0]
    if not np.any(w > 0):
        return ps.n_pulses // 2
    return int(round(float(np.sum(np.arange(w.size) * w) / np.sum(w))))


def _config_grid(vc, ps):
    """The BP grid of the config, built as form_slc_image builds it (UF-05-04)."""
    from ..config.validate import grid_spacing_limits
    from ..imaging.form_slc import curvature_z_map
    from ..imaging.grid import make_bp_grid
    spec = {"origin_m": vc["grid.origin_m"], "spacing_m": vc["grid.spacing_m"], "size": vc["grid.size"],
            "z_m": vc["grid.z_m"]}
    if getattr(vc.derived, "earth_curvature", False):
        spec["z_m"] = curvature_z_map(spec, ps.frame)
    heading = None if ps.aperture_ref is None else float(np.arctan2(ps.aperture_ref[1], ps.aperture_ref[0]))
    grid, _tiles = make_bp_grid(spec, ps.frame, vc["processing.tile_pixels"],
                                grid_spacing_limits(vc.values, vc.derived, heading))
    return grid


def atmosphere_record(vc, ps, grid) -> dict | None:
    """metadata.atmosphere: model, params, compensation, f_c and the grid-centre reference legs (UF-07-02)."""
    atm = getattr(vc.derived, "atmosphere", None)
    if atm is None:
        return None
    from ..atmosphere import pair_atmosphere
    from ..signal.geometry import two_way_delay
    params = {k: v for k, v in (("refractivity", atm.refractivity),
                                ("gases", None if atm.gases is None else {"rho0_gm3": atm.gases["rho0_gm3"]}),
                                ("rain", None if atm.rain is None else {"rate_mm_h": atm.rain["rate_mm_h"],
                                                                        "height_m": atm.rain["height_m"]}))
              if v is not None}
    rec = {"model": {k: MODEL_TEXT[k] for k in params}, "params": params,
           "compensation": bool(vc.get("processing.atmosphere_compensation")), "f_c_hz": atm.f_c_hz}
    if grid is None:                                     # no image: the configured grid defines the reference point
        grid = _config_grid(vc, ps)
    r, c = grid.y_m.size // 2, grid.x_m.size // 2
    x = np.array([grid.x_m[c], grid.y_m[r], float(grid.z_at(slice(r, r + 1), slice(c, c + 1))[0, 0])])
    k = _reference_pulse(ps, vc, x)
    p, v = ps.pos_m[[k]], ps.vel_mps[[k]]
    tau, _ = two_way_delay(p, v, x[None, :], "exact")
    ch = vc.derived.polarization
    legs = pair_atmosphere(p, v, x[None, :], tau, atm, ch, "exact", diagnostics=True)
    att = {"channel": {"tx": float(legs.attenuation_db[0, 0, 0]), "rx": float(legs.attenuation_db[1, 0, 0]),
                       "round_trip": float(legs.attenuation_db[:, 0, 0].sum())}}
    if atm.rain is not None:
        for pol in ("H", "V"):
            lp = pair_atmosphere(p, v, x[None, :], tau, atm, pol * 2, "exact", diagnostics=True, terms="attenuation")
            att[pol] = {"tx": float(lp.attenuation_db[0, 0, 0]), "rx": float(lp.attenuation_db[1, 0, 0])}
    rec["reference"] = {
        "pixel_index": [int(r), int(c)], "point_m": [float(q) for q in x], "pulse_index": int(k),
        "excess_path_m": {"tx": float(legs.excess_path_m[0, 0, 0]), "rx": float(legs.excess_path_m[1, 0, 0])},
        "attenuation_db": att,
        "elevation_deg": {"tx": math.degrees(math.asin(float(np.clip(legs.sin_elev[0, 0, 0], -1, 1)))),
                          "rx": math.degrees(math.asin(float(np.clip(legs.sin_elev[1, 0, 0], -1, 1))))}}
    return rec
