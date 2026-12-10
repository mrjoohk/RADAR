"""First-order SPM bistatic amplitudes from Maxwell boundary conditions (no formula assumed), vs closed form.
exp(+jwt); z<f: dielectric eps (eps' - j eps''), z>f: air. f(r)=h * sum over Q of F(Q) exp(-jQ.r): single Fourier term h*exp(-jQ.r).
Zeroth order: Fresnel. First order: expand n x E, n x H continuity at z=f, n=(-fx,-fy,1)."""
import numpy as np
rng=np.random.default_rng(1); k=1.0
def cvec(a): return np.array(a,complex)
def waves(K,eps):
    kz0=np.sqrt(k*k-K@K+0j); kz1=np.sqrt(eps*k*k-K@K+0j)
    if kz1.imag>0: kz1=-kz1
    return kz0,kz1
def hv(kvec,kk):
    """h = z x k /|..|, v = h x k  (complex-safe; kk = wavenumber of medium)."""
    K=np.hypot(kvec[0].real,kvec[1].real)
    h=np.array([-kvec[1],kvec[0],0])/K
    v=np.cross(h,kvec)/kk
    return h,v
H=lambda kvec,E: np.cross(kvec,E)/k          # eta0*H, mu=1 both media
def zero(Ki,eps,pol):
    kz0,kz1=waves(Ki,eps); n=np.sqrt(eps)
    ki=cvec([*Ki,-kz0]); kr=cvec([*Ki,kz0]); kt=cvec([*Ki,-kz1])
    hi,vi=hv(ki,k); Ei=hi if pol=='h' else vi
    # solve r_h,r_v,t_h,t_v by tangential continuity
    br=hv(kr,k); bt=hv(kt,k*n)
    A=np.zeros((4,4),complex); b=np.zeros(4,complex)
    for j,E in enumerate(br): A[:,j]=[*E[:2],*H(kr,E)[:2]]
    for j,E in enumerate(bt): A[:,2+j]=[*(-E[:2]),*(-H(kt,E)[:2])]
    b[:]=[*(-Ei[:2]),*(-H(ki,Ei)[:2])]
    x=np.linalg.solve(A,b)
    up=[(ki,Ei),(kr,x[0]*br[0]+x[1]*br[1])]; dn=[(kt,x[2]*bt[0]+x[3]*bt[1])]
    return up,dn
def first(Ki,Ks,eps,pol):
    """scattered E amplitude [h_s,v_s] per unit height-Fourier amplitude at Q=Ks-Ki."""
    up,dn=zero(Ki,eps,pol); Q=Ks-Ki; n=np.sqrt(eps)
    kz0,kz1=waves(Ks,eps); ks=cvec([*Ks,kz0]); kd=cvec([*Ks,-kz1])
    grad=-1j*cvec([*Q,0])                       # grad f
    z=cvec([0,0,1])
    def jump(field):                           # tangential [z x F]1 + f dz(z x F0) - grad f x F0 at z=0
        s=np.zeros(3,complex)
        for sg,L in ((1,up),(-1,dn)):
            for kv,E in L:
                F=field(kv,E)
                s+=sg*(np.cross(z,-1j*kv[2]*F)-np.cross(grad,F))
        return s
    bE=jump(lambda kv,E:E); bH=jump(lambda kv,E:H(kv,E))
    bs=hv(ks,k); bd=hv(kd,k*n)
    A=np.zeros((4,4),complex)
    for j,E in enumerate(bs): A[:,j]=[*np.cross(z,E)[:2],*np.cross(z,H(ks,E))[:2]]
    for j,E in enumerate(bd): A[:,2+j]=[*(-np.cross(z,E)[:2]),*(-np.cross(z,H(kd,E))[:2])]
    x=np.linalg.solve(A,-np.array([*bE[:2],*bH[:2]]))
    return x[:2]
def alpha(thi,ths,ph,e):
    ci,cs=np.cos(thi),np.cos(ths); si,ss=np.sin(thi),np.sin(ths)
    wi,ws=np.sqrt(e-si*si+0j),np.sqrt(e-ss*ss+0j); c,s=np.cos(ph),np.sin(ph)
    d=lambda a,b:(e-1)/(a*b)
    hh=d(cs+ws,ci+wi)*c
    vh=d(e*cs+ws,ci+wi)*ws*s                    # v_s <- h_i
    hv_=d(cs+ws,e*ci+wi)*wi*s                   # h_s <- v_i
    vv=d(e*cs+ws,e*ci+wi)*(e*si*ss-ws*wi*c)
    return np.array([[hh,hv_],[vh,vv]])
if __name__=='__main__':
    worst=0; sg=None
    for _ in range(300):
        thi,ths=rng.uniform(.05,1.3,2); ph=rng.uniform(-np.pi,np.pi); e=complex(rng.uniform(2,30),-rng.uniform(0,10))
        Ki=np.sin(thi)*np.array([1.,0]); Ks=np.sin(ths)*np.array([np.cos(ph),np.sin(ph)])
        M=np.array([first(Ki,Ks,e,p) for p in 'hv']).T      # [h_s,v_s] x [h_i,v_i]
        C=2*k*np.cos(thi)*alpha(thi,ths,ph,e)
        r=M/C; worst=max(worst,np.abs(np.abs(r)-1).max())
        sg=r if sg is None else np.vstack([sg,r])
    sg=sg.reshape(-1,2,2)
    print('max | |numeric/closed| -1 |',worst); print('phase factor per element (first, spread):'); 
    for i in range(2):
        for j in range(2): print('hv'[i]+'s<-'+'hv'[j]+'i',np.round(sg[0,i,j],6),'spread',np.abs(sg[:,i,j]-sg[0,i,j]).max())
    # backscatter vs project Bragg coefficients
    import sys; sys.path.insert(0,'src')
    from radarsim.scattering.surface import bragg_coefficients
    from radarsim.types import MaterialRecord
    import inspect
    e=9.04-2.61j; m=MaterialRecord(name='user',eps=e,pec=False,model='user',extrapolated=False)
    for d in (20,45,65):
        t=np.radians(d); rs,rp=bragg_coefficients(m,np.array([t])); a=alpha(t,t,np.pi,e)
        print(d,'R_s/alpha_hh',rs[0]/a[0,0],'R_p/alpha_vv',rp[0]/a[1,1],'hv',abs(a[0,1]))
    # double-bounce geometry: bistatic near specular vs monostatic
    for th in (45,):
        t=np.radians(th); e2=5.24-0.51j; aa=alpha(t,t,0.0,e2); bb=alpha(t,t,np.pi,e2)
        print('specular-direction alpha hh,vv',np.abs(aa.diagonal()),'backscatter',np.abs(bb.diagonal()))
