"""Q-36: p_eq = R_c + (L_tot/2) unit((p1+pm)/2 - R_c). Phase error against the exact image-path length for
chains of 2 and 3 mirrors with random planes near the scene centre, at the block centre and at the block edge (GEOM0, X)."""
import numpy as np
rng=np.random.default_rng(3); lam=299792458/9.65e9; k=2*np.pi/lam
Rc=np.array([0.,5000,5000]); R0=np.linalg.norm(Rc); nrm=np.linalg.norm
refl=lambda x,n,q: x-2*((x-q)@n)*n
def rand_plane(size):
    if rng.random()<.5: n=np.array([0,0,1.])
    else:
        a=np.radians(rng.uniform(-60,60)); n=np.array([np.sin(a),np.cos(a),0])
    return n,rng.uniform(-size,size,3)*[1,1,0]
def chain(R,planes,pm):
    """mirrors planes[0..], then PO point pm. Returns hits p1..pm and total path R->...->pm->R for a fixed pm."""
    src=[R]
    for n,q in planes: src.append(refl(src[-1],n,q))
    hits=[pm]; x=pm
    for i in range(len(planes)-1,-1,-1):
        n,q=planes[i]; d=x-src[i+1]; t=((q-src[i+1])@n)/(d@n); x=src[i+1]+t*d; hits.insert(0,x)
    return hits, nrm(src[-1]-pm)+nrm(R-pm)
for size in (15.,30.):
    for m in (2,3):
        old=[];cen=[];edge={.2:[], .4:[]}
        while len(cen)<4000:
            planes=[rand_plane(size) for _ in range(m-1)]; pm=rng.uniform(-size,size,3)
            h,L=chain(Rc,planes,pm); p1=h[0]; legs=[nrm(h[i+1]-h[i]) for i in range(len(h)-1)]; dint=sum(legs)
            if not all(np.isfinite(h[0])) or max(nrm(x) for x in h)>2*size: continue
            # keep physical order only: unfolded path must equal the traced one
            if abs(nrm(Rc-p1)+dint+nrm(Rc-pm)-L)>1e-6: continue
            mid=(p1+pm)/2; u=(Rc-mid)/nrm(Rc-mid)
            far=mid-dint/2*u; q=Rc+(mid-Rc)/nrm(mid-Rc)*L/2
            old.append(k*abs(2*nrm(Rc-far)-L)); cen.append(k*abs(2*nrm(Rc-q)-L))
            for half in edge:
                R=Rc+np.array([R0*np.tan(np.radians(half)),0,0]); _,Lp=chain(R,planes,pm)
                edge[half].append(k*abs(2*nrm(R-q)-Lp))
        f=lambda a:'rms %.3g max %.3g'%(np.sqrt(np.mean(np.square(a))),max(a))
        print('scene +-%d m, m=%d: phase error rad | old formula at centre: %s | new at centre: %s | new at +0.2 deg: %s | new at +0.4 deg: %s'%(size,m,f(old),f(cen),f(edge[.2]),f(edge[.4])))
