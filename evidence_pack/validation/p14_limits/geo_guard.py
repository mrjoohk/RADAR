import json, math, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from guard import masks, lin, leakage
from radarsim.config import validate_config
W = Path(sys.argv[1])
job = json.loads((W / "cpu_job.json").read_text(encoding="utf-8"))
dv = validate_config(job["config"]).derived
md = json.loads((W / "cpu/metadata.json").read_text(encoding="utf-8"))
z = {k: np.load(W / "cpu" / f"{k}.npy") for k in ("beta0_db", "truth_shadow", "truth_building", "truth_layover", "truth_material")}
gr = md["imaging"]["grid"]; dx, dy = gr["spacing_m"][:2]; rg, ra = dv.ground_res_unit_m, dv.az_res_unit_m
print("GEOREG0 cpu", z["beta0_db"].shape, "res", rg, ra, "spacing", dx, dy, "window", job["config"].get("processing"))
s, g = masks(z, rg, ra, dx, dy)
I = lin(z["beta0_db"]); G = I[g].mean()
dbm = lambda m: 10 * math.log10(I[m].mean())
print(f"base depth {10*math.log10(G) - dbm(s):.2f} dB n_s {s.sum()} n_g {g.sum()}; median depth {10*math.log10(np.median(I[g])/np.median(I[s])):.2f}")
L = leakage(I, "uniform", rg, ra, dx, dy)
print(f"leakage in shadow re ground: median {10*math.log10(np.median(L[s])/G):.1f} dB, 90th pct {10*math.log10(np.percentile(L[s],90)/G):.1f}")
for T in (10, 13, 16):
    k = s & (L < G * 10 ** (-T / 10))
    print(f"guard T{T}: depth {10*math.log10(G) - dbm(k):.2f} dB, n {k.sum()} ({100*k.sum()/s.sum():.0f} %)")
