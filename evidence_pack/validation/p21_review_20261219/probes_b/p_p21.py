import math, numpy as np, json
from p21_support import FRAME
from radarsim.evaluation.p21_eval import p21_metrics
class T:
    id="p0"; nominal_pos_m=np.zeros(3); sigma_m2=1.0
class VC:
    class derived: processed_aperture_rad=0.0069
K=8
t=(np.arange(K)-K/2)/300.
ps=np.column_stack([t,100*t,np.full(K,5000.),np.full(K,5000.),np.full(K,100.),np.zeros(K),np.zeros(K)])
att=np.column_stack([np.zeros(K),np.zeros(K),np.full(K,90.)])
def md(ant):
    return {"platform":{"attitude":{"antenna":ant},"frame":FRAME,"mode":"flight_plan"},
      "radar":{"look_angle_rad":math.radians(45),"look_side":"right","wavelength_m":0.031,"prf_hz":300.0,
               "antenna_length_m":1.0,"antenna_height_m":0.15,"pt_w":1000.,"loss_db":0.,"f_s_hz":720e6,
               "bandwidth_hz":600e6,"pulse_width_s":2e-6},
      "receiver_filter":{"kind":"ideal_nyquist"},"fast_time":{"t0_s":2*7071.0/3e8-1e-6}}
# (1) stabilized, raw all zero -> sel empty -> contrast np.max on empty
arr={"platform_state":ps,"platform_attitude_deg":att,"raw":np.zeros((K,4000),np.complex64)}
try:
    out=p21_metrics({"items":["pulse_profile"]},md("stabilized"),arr,[T()],VC(),(0.3,1.1),np.array([0,-1.]),np.array([1.,0]))
    print("1 ok",out)
except Exception as e: print("1 EXC",type(e).__name__,e)
# (2) target behind antenna (G=0 for all pulses), raw noise -> max_abs_diff inf
class T2(T): nominal_pos_m=np.array([0.,10000.,0.])   # left side of a right-looking antenna
rng=np.random.default_rng(0)
arr2={"platform_state":ps,"platform_attitude_deg":att,"raw":(rng.standard_normal((K,4000))+0j).astype(np.complex64)}
with np.errstate(all="ignore"):
    out=p21_metrics({"items":["pulse_profile"]},md("body_fixed"),arr2,[T2()],VC(),(0.3,1.1),np.array([0,-1.]),np.array([1.,0]))
print("2",out["pulse_profile"], "skipped:",out["skipped"])
print("2 json strict:", end=" ")
try: json.dumps(out, allow_nan=False); print("ok")
except ValueError as e: print("ValueError", e)
