"""Q-37: shadow edge rules (dB below the bright side, and the halfway rule) over seeds; run from the project root."""
import sys; sys.path[:0]=['src','tests']
import numpy as np, copy
from radarsim.scenarios import *
from radarsim.testing import run_chain
conc=rough_spm({'name':'concrete'})
KW=dict(aperture_fraction=0.5,range_window="taylor",az_window="taylor",grid_cells=grid_cells_for(40.0,30.0,0.5),products=('slc','beta0_db'))
b=box0_building(); b['walls'][1:]=[conc]*3
def edge(y,q,level,start,direction):
    """first crossing outward from the dark middle"""
    i=int(np.argmin(abs(y-start)))
    while 0<i<len(y)-1:
        j=i+direction
        if q[i]<level<=q[j]: return y[i]+(y[j]-y[i])*(level-q[i])/(q[j]-q[i])
        i=j
    return np.nan
res={}
for seed in range(1,13):
    c=mesh_config([ground0((80.,80.),sigma0_db=-15.),b],{'max_order':1},polarization='HH',seed=seed,**KW)
    r=run_chain(c,backend='gpu'); g=c['grid']; x,y=(g['origin_m'][i]+g['spacing_m'][i]*np.arange(g['size'][i]) for i in (0,1))
    p=10**(np.asarray(r['cal'].beta0_db)/10)[:,abs(x)<=6].mean(1); db=10*np.log10(p)
    m=lambda a,bb:10*np.log10(p[(y>a)&(y<bb)].mean())
    gl=10*np.log10(p[((y<-16.4)&(y>-38))|((y>16.4)&(y<38))].mean()); ll=m(5.7,14.3); dk=m(-14.3,4.3)
    for L in (3,4.5,6,8,10): res.setdefault(L,[]).append((edge(y,db,gl-L,-5,-1)+15, edge(y,db,ll-L,-5,1)-5))
    res.setdefault('mid',[]).append((edge(y,db,(gl+dk)/2,-5,-1)+15, edge(y,db,(gl+dk)/2,-5,1)-5))
    res.setdefault('depth',[]).append((gl-dk,))
gr=.3533
for k,v in res.items():
    a=np.array(v)
    if k=='depth': print('depth',a.min(),a.max()); continue
    a/=gr; print(k,'far mean %.2f sd %.2f max %.2f'%(a[:,0].mean(),a[:,0].std(),abs(a[:,0]).max()),'near mean %.2f sd %.2f max %.2f'%(a[:,1].mean(),a[:,1].std(),abs(a[:,1]).max()))
