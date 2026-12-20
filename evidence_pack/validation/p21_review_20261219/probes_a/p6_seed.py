from p21_support import flight_config, level_plan
from radarsim.config import validate_config
for dur in (8.0, 15.0):
    cfg = flight_config(level_plan(dur, turbulence={"sigma_mps": [1.5, 1.5, 1.5]}), seed=7)
    try: vc = validate_config(cfg); print(dur, "s: passed, n_pulses", vc.derived.n_pulses)
    except Exception as e: print(dur, "s:", type(e).__name__, e.key, e.violated_rule, "| detail:", e.detail)
cfg = flight_config(level_plan(turbulence={"sigma_mps": [1.5, 1.5, 1.5]}), seed=7)
cfg["radar"]["look_side"] = "left"
try: validate_config(cfg)
except Exception as e: print("wrong side:", type(e).__name__, e.key, e.violated_rule, "| detail:", e.detail)
