import copy, traceback
from p21_support import flight_config, level_plan
from radarsim.config import validate_config

def run(name, cfg):
    try:
        validate_config(cfg); print(name, "-> PASSED (no error)")
    except Exception as e:
        print(name, "->", type(e).__name__, getattr(e, "key", None), getattr(e, "violated_rule", None), str(e)[:160])

# 1. mode flight_plan without flight_plan
cfg = flight_config(level_plan()); del cfg["platform"]["flight_plan"]
run("mode=flight_plan, no flight_plan", cfg)
# 2. a full orbit: aperture reference undefined over all generated samples
plan = level_plan(); plan["segments"] = [{"kind": "turn", "duration_s": 70.0, "bank_deg": 45.0}]
run("70 s 45deg turn (orbit)", flight_config(plan))
# 3. left bank with look angle 75 deg right: beam above horizon in IF-01 beam-centre rule
plan = level_plan(); plan["segments"] = [{"kind": "level", "duration_s": 20.0}, {"kind": "turn", "duration_s": 20.0, "bank_deg": -30.0}, {"kind": "level", "duration_s": 20.0}]
cfg = flight_config(plan); cfg["radar"]["look_angle_deg"] = 75.0
run("look 75 right + bank -30", cfg)
