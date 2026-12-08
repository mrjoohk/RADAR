import sys, json, copy, tempfile, time
from pathlib import Path
root = Path(__file__).resolve().parents[2]; out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_suffix(".json")
sys.path[:0] = [str(root/"src")]
from radarsim.runner import run_scenario
cfgs = json.loads((root/"evidence_pack/p1_scattering/p13_configs.json").read_text(encoding="utf-8"))
res_all = {}
with tempfile.TemporaryDirectory() as d:
    for name, cfg in cfgs.items():
        c = copy.deepcopy(cfg); c["run"]["backend"] = "gpu"
        t0 = time.perf_counter()
        r = run_scenario(c, output_dir=Path(d)/name, options={"backend": "gpu", "profile": True})
        wall = time.perf_counter() - t0
        st = {rec.stage: round(rec.wall_s, 2) for rec in r.stage_records}
        res_all[name] = {"wall_s": round(wall, 1), "backend_used": r.backend_used, "stages_s": st}
        print(name, res_all[name], flush=True)
out.write_text(json.dumps(res_all, indent=1), encoding="utf-8")
