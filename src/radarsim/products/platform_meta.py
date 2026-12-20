"""IF-07 P2-1 (2026-12-18): platform products (UF-07-04) and the P2-1 platform record (UF-07-02), assumption
sentences (UF-07-01).

The P2-1 record extends the existing metadata.platform object (source, n_pulses, file, frame) with the optional keys
mode, frame_in, attitude, flight_plan, turbulence, aperture and earth_curvature; a run without P2-1 keys has none of
them, so its metadata is unchanged.
"""
from __future__ import annotations

import math

import numpy as np

YAW_NOTE = "yaw continuous; the 360 deg multiple puts the trajectory source's first yaw in [0, 360)"


def _deg(a) -> np.ndarray:
    return np.degrees(np.asarray(a, dtype=np.float64))


def platform_arrays(requested, vc, ps) -> dict:
    """platform_attitude -> platform_attitude_deg [K,3]; platform_flight -> the seven generation-rate arrays."""
    from ..trajectory import yaw_anchor_rad
    out = {}
    if "platform_attitude" in requested:
        if ps.attitude_rad is None:
            from ..errors import ProductError
            raise ProductError("requested product 'platform_attitude' not available (no attitude source)")
        out["platform_attitude_deg"] = _deg(ps.attitude_rad)
    if "platform_flight" in requested:
        fs = vc.derived.flight_states
        if fs is None:
            from ..errors import ProductError
            raise ProductError("requested product 'platform_flight' not available (no flight plan)")
        st = fs.states
        anchor = yaw_anchor_rad(float(st.attitude_rad[0, 2]))
        att = np.asarray(st.attitude_rad, dtype=np.float64).copy()
        att[:, 2] += anchor
        M = st.t_s.shape[0]
        tb = fs.turbulence
        out.update({
            "platform_flight_t_s": np.asarray(st.t_s, dtype=np.float64),
            "platform_flight_pos_m": np.asarray(st.pos_m, dtype=np.float64),
            "platform_flight_vel_mps": np.asarray(st.vel_mps, dtype=np.float64),
            "platform_flight_attitude_deg": _deg(att),
            "platform_flight_nominal_pos_m": np.asarray(fs.nominal_pos_m, dtype=np.float64),
            "platform_flight_delta_p_m": np.zeros((M, 3)) if tb is None else np.asarray(tb["delta_p_m"], np.float64),
            "platform_flight_attitude_perturbation_deg": np.zeros((M, 3)) if tb is None
            else _deg(tb["attitude_perturbation_rad"]),
        })
    return out


def _minmax(a) -> dict:
    a = np.asarray(a, dtype=np.float64)
    return {"min": float(a.min()), "max": float(a.max())}


def platform_record(vc, ps, frame_in: str, grid=None) -> dict | None:
    """The P2-1 keys of metadata.platform (None without P2-1 keys)."""
    from ..config.platform import antenna_mode, has_p21_keys
    if not has_p21_keys(vc.values) and frame_in == "enu" and ps.attitude_rad is None:
        return None                     # a P1-5 run (ENU input, no attitude, no P2-1 key): metadata unchanged
    ant = antenna_mode(vc.values)
    rec: dict = {"mode": vc["platform.mode"], "frame_in": frame_in}
    if ant != "velocity" or ps.attitude_rad is not None:
        a = {"antenna": ant, "mount_squint_deg": math.degrees(vc.get("radar.mount_squint_rad") or 0.0),
             "look_angle_deg": math.degrees(vc["radar.look_angle_rad"])}
        if ps.attitude_rad is not None:
            att = _deg(ps.attitude_rad)
            for i, n in enumerate(("roll", "pitch", "yaw")):
                a[f"{n}_deg"] = _minmax(att[:, i])
        rec["attitude"] = a
    fs = vc.derived.flight_states
    if fs is not None:
        rec["flight_plan"] = {"plan": vc["platform.flight_plan"],
                              "segments": [{"kind": s["kind"], "t_start_s": s["t_start_s"], "t_end_s": s["t_end_s"],
                                            "window_s": list(s["window_s"])} for s in fs.segments],
                              "crab_deg": _minmax(_deg(fs.crab_rad))}
        if fs.turbulence is not None:
            from ..flight import turbulence_defaults
            rms = fs.turbulence["rms"]
            rec["turbulence"] = {"parameters": turbulence_defaults(vc["platform.flight_plan"]["turbulence"]),
                                 "stream": "turbulence",
                                 "rms": {"position_m": [float(x) for x in rms["position_m"]],
                                         "attitude_deg": [float(x) for x in _deg(rms["attitude_rad"])]}}
    if ps.aperture_ref is not None:
        ap = {"u_ref": [float(x) for x in ps.aperture_ref], "pulse_rule": vc.derived.pulse_rule}
        if grid is not None:
            from ..attitude import find_beam_centre
            from ..imaging.form_slc import pulse_along_axes
            ny, nx = grid.shape
            rr, cc = (0, ny // 2, ny - 1), (0, nx // 2, nx - 1)
            pts = np.array([[grid.x_m[c], grid.y_m[r], float(grid.z_at(slice(r, r + 1), slice(c, c + 1))[0, 0])]
                            for r in rr for c in cc])
            _, bc = find_beam_centre(ps.pos_m, ps.vel_mps, pulse_along_axes(ps), pts, u_ref=ps.aperture_ref)
            psi = _deg(bc.squint_rad)
            ap["psi_c_deg"] = {"grid_centre": float(psi[4]), "min": float(psi.min()), "max": float(psi.max())}
        rec["aperture"] = ap
    if getattr(vc.derived, "earth_curvature", False):
        from ..config.platform import frame_of
        from ..curvature import reference_geodetic
        fr = frame_of(vc.values)
        rec["earth_curvature"] = {"targets": reference_geodetic(list(vc["scene.targets"]), fr,
                                                                getattr(vc.derived, "curvature_mesh_refs", None))}
    return rec


def p21_flags(vc) -> dict | None:
    """Execution-trace flags of the P2-1 paths (UF-07-01 sentences)."""
    from ..config.platform import antenna_mode, has_p21_keys
    if not has_p21_keys(vc.values):
        return None
    fs = vc.derived.flight_states
    ant = antenna_mode(vc.values)
    return {"flight_plan": fs is not None, "turbulence": fs is not None and fs.turbulence is not None,
            "attitude": ant if ant != "velocity" else None,
            "earth_curvature": bool(getattr(vc.derived, "earth_curvature", False))}


def p21_assumptions(fl: dict | None) -> dict:
    """P2-A1 .. P2-A8, P2-A10 sentences from the P2-1 flags; none without them."""
    if not fl:
        return {}
    out = {}
    if fl.get("flight_plan") or fl.get("earth_curvature"):
        out["p21_heights"] = "heights are WGS84 ellipsoid heights; geoid (orthometric) heights are not modelled (P2-A1)"
    if fl.get("flight_plan"):
        out["p21_flight_kinematics"] = ("point-mass kinematics on the ellipsoid, g = 9.80665 m/s^2, coordinated turns "
                                        "without sideslip, pitch = path angle, constant roll and pitch rates (P2-A2)")
        out["p21_round_trip_delay"] = ("round-trip delay with the constant-velocity model of the transmit state; "
                                       "turbulent acceleration during the round trip is not modelled (P2-A10)")
    if fl.get("turbulence"):
        out["p21_turbulence"] = ("frozen-field (Taylor) Dryden gusts, MIL-F-8785C 3.7.1.2, independent axes "
                                 "(air-velocity forward, right, down) (P2-A3); first-order response T_r and "
                                 "first-order path hold T_ap (P2-A4); independent first-order Gauss-Markov attitude "
                                 "perturbation (P2-A5)")
    if fl.get("attitude"):
        out["p21_antenna_mount"] = ("rigid antenna fixed to the airframe, phase centre at the platform position "
                                    "(no lever arm) (P2-A6)")
        if fl["attitude"] == "stabilized":
            out["p21_stabilized"] = "the stabilised mount removes roll and pitch completely (P2-A7)"
    if fl.get("earth_curvature"):
        out["p21_ellipsoid_scene"] = ("synthetic targets moved rigidly to the tangent plane at their reference point; "
                                      "curvature inside a target is neglected (P2-A8)")
    return out
