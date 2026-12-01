import sys, numpy as np
from decimal import Decimal as D, getcontext
getcontext().prec = 50
sys.path.insert(0, r"K:\01.workspace\AI_workspace\RADAR\src")
from snap import make_scene, old_two_way_delay
from radarsim.constants import C0
from radarsim.signal.geometry import two_way_delay
sc = make_scene(20000, 256, 1000.0, 40.0, seed=11)
ps = sc.platform_state
rng = np.random.default_rng(0)
ks = rng.integers(0, ps.n_pulses, 400); ns = rng.integers(0, sc.scatterers.n, 400)
eo = en = 0.0
for k, n in zip(ks, ns):
    p, v, x = ps.pos_m[k:k+1], ps.vel_mps[k:k+1], sc.scatterers.pos_m[n:n+1]
    to = old_two_way_delay(p, v, x)[0][0, 0]; tn = two_way_delay(p, v, x, "exact")[0][0, 0]
    c = D(repr(C0)); d = [D(repr(float(p[0, i]))) - D(repr(float(x[0, i]))) for i in range(3)]
    vv = [D(repr(float(v[0, i]))) for i in range(3)]
    r = sum(di * di for di in d).sqrt(); dv = sum(a * b for a, b in zip(d, vv)); v2 = sum(a * a for a in vv)
    t = 2 * (c * r + dv) / (c * c - v2)
    eo = max(eo, abs(float(D(repr(float(to))) - t))); en = max(en, abs(float(D(repr(float(tn))) - t)))
print(f"400 random pairs, wide scene: max |tau - tau_50digit| old iteration {eo:.2e} s, closed form {en:.2e} s")
