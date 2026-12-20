import math, numpy as np
from p21_support import FRAME
import radarsim.evaluation.platform_ref as pr
from radarsim.attitude import build_antenna_axes
from radarsim.types import EnuFrame
rng=np.random.default_rng(1)
K=200
pos=np.column_stack([rng.uniform(-3e4,3e4,K),rng.uniform(-3e4,3e4,K),rng.uniform(3e3,8e3,K)])
att=np.column_stack([rng.uniform(-10,10,K),rng.uniform(-5,5,K),rng.uniform(0,360,K)])
for side in ("right","left"):
  for ant in ("body_fixed","stabilized"):
    for sq in (0.0,3.0):
        a_ref=pr.pointing_axes(pos,np.zeros((K,3)),att,{"look_angle_deg":40.0,"look_side":side,"mount_squint_deg":sq},ant,FRAME)
        a_ch=build_antenna_axes(pos,np.radians(att),EnuFrame(**FRAME),math.radians(40.0),math.radians(sq),side,ant)
        print(side,ant,sq,"max|diff|=%.2e"%np.max(np.abs(a_ref-a_ch)))
