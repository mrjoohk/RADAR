import numpy as np, cmath, math
import radarsim.evaluation.metrics as M
from radarsim.evaluation.pol_eval import _peak_values
n=96; dx=0.25
x=np.arange(n)*dx; y=np.arange(n)*dx
X,Y=np.meshgrid(x,y)
x0=x[48]+0.5*dx; y0=y[48]+0.1*dx           # midway between two columns
res=(1.0,1.0)
psf=np.sinc((X-x0)/res[1]*1.0)*np.sinc((Y-y0)/res[0])
car=np.exp(2j*np.pi*(0.45*np.arange(n)[None,:]+0.3*np.arange(n)[:,None]))   # spatial carrier (cycles/sample)
hh=psf*car
vv=-hh.copy()
# tip VV's max to the neighbouring column (tiny perturbation, 1e-3 relative)
vv[48,48]*=1.002
hh[48,49]*=1.002
slcs={"HH":hh,"VV":vv}
pv=_peak_values(slcs,x,y,np.array([x0,y0,0.0]),res)
print("chips cut at same origin?", M.extract_point_chip(hh,x,y,[x0,y0],res,8,"a",cells=4.0)[3], M.extract_point_chip(vv,x,y,[x0,y0],res,8,"b",cells=4.0)[3])
print("HH-VV phase (deg), expect +-180:", math.degrees(cmath.phase(pv["VV"]/pv["HH"])), " |VV/HH|:", abs(pv["VV"]/pv["HH"]))
# same with centre_spectrum disabled (pre-change behaviour)
M.centre_spectrum=lambda a: np.asarray(a,dtype=np.complex128)
pv0=_peak_values(slcs,x,y,np.array([x0,y0,0.0]),res)
print("pre-change  HH-VV phase (deg):", math.degrees(cmath.phase(pv0["VV"]/pv0["HH"])), " |VV/HH|:", abs(pv0["VV"]/pv0["HH"]))
