"""SBR tube PO normalisation: amplitude per tube 2*sqrt(pi)*A_tube/lam at the last specular bounce, against REQ-009 formulas.
Orthographic ray grid perpendicular to LOS; m = max bounce only (specular return)."""
import numpy as np
lam=299792458/9.65e9; C=2*np.sqrt(np.pi)/lam
def grid(u,s,off,half=1.2):
    e1=np.cross(u,[0,0,1.]) if abs(u[2])<.9 else np.cross(u,[1.,0,0]); e1/=np.linalg.norm(e1); e2=np.cross(u,e1)
    g=np.arange(-half,half,s); A,B=np.meshgrid(g+off[0]*s,g+off[1]*s); return 5*u+A.ravel()[:,None]*e1+B.ravel()[:,None]*e2
def hit(o,d,faces):
    t=np.full(len(o),np.inf); f=np.full(len(o),-1)
    for i,(ax,inside) in enumerate(faces):
        with np.errstate(divide='ignore',invalid='ignore'): ti=-o[:,ax]/d[:,ax]
        ti=np.where(np.isfinite(ti)&(ti>1e-9),ti,np.inf); p=o+np.where(np.isfinite(ti),ti,0)[:,None]*d
        ok=np.isfinite(ti)&inside(p)&(ti<t); t[ok]=ti[ok]; f[ok]=i
    return t,f
def chain(u,faces,s,off,mtarget):
    o=grid(u,s,off); d=np.repeat(-u[None],len(o),0); alive=np.ones(len(o),bool); n=np.zeros(len(o),int)
    for _ in range(3):
        t,f=hit(o,d,faces); h=alive&(f>=0); n[h]+=1; alive=h
        o=np.where(h[:,None],o+np.where(h,np.where(np.isfinite(t),t,0),0)[:,None]*d,o)
        for i,(ax,_i) in enumerate(faces): d[h&(f==i),ax]*=-1
    return (n==mtarget).sum()*s*s
a=1.0; dih=[(1,lambda p:(abs(p[:,0])<=a/2)&(p[:,2]>=0)&(p[:,2]<=a)),(2,lambda p:(abs(p[:,0])<=a/2)&(p[:,1]>=0)&(p[:,1]<=a))]
tri=[(i,(lambda i:lambda p:(np.delete(p,i,1)>=0).all(1)&(np.delete(p,i,1).sum(1)<=a))(i)) for i in range(3)]
plate=[(1,lambda p:(abs(p[:,0])<=a/2)&(abs(p[:,2])<=a/2))]
cases={'plate':(np.array([0,1.,0]),plate,1,4*np.pi*a**4/lam**2),'dihedral':(np.array([0,1,1])/2**.5,dih,2,8*np.pi*a**4/lam**2),'trihedral':(np.array([1,1,1])/3**.5,tri,3,4*np.pi*a**4/3/lam**2)}
rng=np.random.default_rng(0)
for q in (0.5,1.0,2.0):
    for nme,(u,fc,m,ref) in cases.items():
        e=[10*np.log10((C*chain(u,fc,q*lam,rng.random(2),m))**2/ref) for _ in range(12)]
        print('spacing %.1f lam %-9s err dB min %.2f max %.2f mean %.2f'%(q,nme,min(e),max(e),np.mean(e)))
k=2*np.pi/lam
for h in (1,5,10,15,20,30):
    c=k*h*h*.5/(5000*2**.5); tt=np.linspace(0,1,20001); print('wall h %d m: quad phase %.2f rad, far-field overestimate %.2f dB'%(h,c,-10*np.log10(abs(np.trapezoid(np.exp(1j*c*tt**2),tt))**2)))
