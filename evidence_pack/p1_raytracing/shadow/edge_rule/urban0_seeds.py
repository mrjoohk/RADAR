"""Q-37: shadow edge rules (dB below the bright side, and the halfway rule) over seeds; run from the project root."""
import sys; sys.path[:0]=['src','tests']
import numpy as np
from radarsim.scenarios import *
from radarsim.testing import run_chain
def edge(y,q,level,start,direction):
    i=int(np.argmin(abs(y-start)))
    while 0<i<len(y)-1:
        j=i+direction
        if q[i]<level<=q[j]: return y[i]+(y[j]-y[i])*(level-q[i])/(q[j]-q[i])
        i=j
    return np.nan
for seed in (1,2,3,4):
    c=urban0_config('HH',{'max_order':1},seed=seed); r=run_chain(c,backend='gpu'); g=c['grid']
    x,y=(g['origin_m'][i]+g['spacing_m'][i]*np.arange(g['size'][i]) for i in (0,1)); B=10**(np.asarray(r['cal'].beta0_db)/10)
    for xc,far in ((-40,-60.06),(0,-70.12),(40,-80.181)):
        p=B[:,abs(x-xc)<=6].mean(1); db=10*np.log10(p); gl=10*np.log10(p[(y<far-1.4)&(y>-98.5)].mean())
        dk=10*np.log10(p[(y>far+.7)&(y<-30.7)].mean())
        print(seed,xc,{L:round((edge(y,db,gl-L,far+4,-1)-far)/.3533,2) for L in (3,4.5,6,8,10)},'mid',round((edge(y,db,(gl+dk)/2,far+4,-1)-far)/.3533,2))
