import math, numpy as np
from p21_support import FRAME
from radarsim.evaluation.p21_eval import p21_metrics
class T: id="p0"; nominal_pos_m=np.zeros(3); sigma_m2=1.0
class VC:
    class derived: processed_aperture_rad=0.0069
K=8; t=(np.arange(K)-K/2)/300.
ps=np.column_stack([t,100*t,np.full(K,5000.),np.full(K,5000.),np.full(K,100.),np.zeros(K),np.zeros(K)])
md={"platform":{"attitude":{"antenna":"velocity"},"frame":FRAME,"mode":"flight_plan"},
    "radar":{"look_angle_rad":math.radians(45),"look_side":"right","wavelength_m":0.031,"prf_hz":300.0,
             "antenna_length_m":1.0,"antenna_height_m":0.15,"pt_w":1000.,"loss_db":0.,"f_s_hz":720e6,
             "bandwidth_hz":600e6,"pulse_width_s":2e-6},
    "receiver_filter":{"kind":"ideal_nyquist"},
    "imaging":{"grid":{"origin_m":[-32.,-32.],"spacing_m":[1.,1.],"size":[64,64]},"az_window":{"kind":"uniform"}}}
X,Y=np.meshgrid(np.arange(64)-32.,np.arange(64)-32.)
arr={"platform_state":ps,"slc":np.sinc(X/1.1)*np.sinc(Y/0.3)+0j}
try:
    out=p21_metrics({"items":["peaks"]},md,arr,[T()],VC(),(0.3,1.1),np.array([0,-1.]),np.array([1.,0]))
    print("ok",out)
except Exception as e: print("EXC",type(e).__module__,type(e).__name__,e)
