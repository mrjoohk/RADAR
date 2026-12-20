import math, numpy as np
from p21_support import FRAME, level_plan
from radarsim.types import EnuFrame
from radarsim.config.platform import normalize_flight_plan, judgement_points
from radarsim.flight import generate_flight_plan, apply_turbulence
from radarsim.attitude import interpolate_attitude, aperture_reference, convert_external_states
from radarsim.curvature import move_points
fr = EnuFrame(**FRAME)
# polar latitude t_s
p = normalize_flight_plan({"start": {"lat_deg": 89.85, "lon_deg": 0.0, "h_m": 5000.0}, "course_deg": 0.0,
                           "airspeed_mps": 300.0, "segments": [{"kind": "level", "duration_s": 60.0}]})
try: generate_flight_plan(p, EnuFrame(89.85, 0.0, 0.0))
except Exception as e: print("polar:", type(e).__name__, "t_s =", getattr(e, "t_s", "?"), "|", e)
# zero sigma bitwise
nom, segs, crab = generate_flight_plan(normalize_flight_plan(level_plan(10.0, wind={"speed_mps": 5.0, "from_deg": 10.0})), fr)
fs = apply_turbulence({"sigma_mps": [0.0, 0.0, 0.0]}, nom, segs, crab, 100.0, np.random.default_rng(1), fr)
print("sigma0: array_equal pos/vel:", np.array_equal(fs.states.pos_m, nom.pos_m), np.array_equal(fs.states.vel_mps, nom.vel_mps),
      "| bytes equal pos/vel/att:", fs.states.pos_m.tobytes() == nom.pos_m.tobytes(), fs.states.vel_mps.tobytes() == nom.vel_mps.tobytes(),
      fs.states.attitude_rad.tobytes() == nom.attitude_rad.tobytes(), "| neg-zero count in nominal vel:", int(np.sum((nom.vel_mps == 0) & np.signbit(nom.vel_mps))))
# yaw 359 -> 1
t = np.array([0.0, 1.0]); a = np.radians([[0, 0, 359.0], [0, 0, 1.0]])
print("yaw 359->1 at t=0.5:", np.degrees(interpolate_attitude(a, t, np.array([0.5, 1.0]))[:, 2]))
# aperture reference with a vertical-only velocity sample
try: print("u_ref with zero-horizontal sample:", aperture_reference(np.array([[0, 0, 100.0], [100, 0, 0], [100, 0, 0]])))
except Exception as e: print("u_ref:", type(e).__name__, e)
# geodetic npz: missing t_s / non-finite
try: convert_external_states({"frame": np.array("utm"), "t_s": np.arange(3.0)}, fr)
except Exception as e: print("utm:", e)
# grid corners vs centre: IF-01/IF-02 use one plane at the moved centre height
corn = move_points(np.array([[-2000., 6000., 0.], [2000., 10000., 0.], [0., 8000., 0.]]), fr)[:, 2]
print("moved z: corner(-2k,6k)=%.3f corner(2k,10k)=%.3f centre=%.3f" % tuple(corn))
