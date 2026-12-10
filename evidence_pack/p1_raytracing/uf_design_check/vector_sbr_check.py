"""UF-design check (P1-1): vector SBR/PO and mixed-path amplitude conventions against REQ-009 and P1-2 code.
Fields are 3-vectors; S_pq = e_p . E_out(e_q) with the radar h, v vectors on transmit and receive (P1-2 BSA).
Tube PO: S = 2 sqrt(pi)/lam * A_tube * w * e_p . E_r,  w = prod sinc(g.a_i/2), g = k(k_in - u), a_i footprint edges."""
import sys; sys.path.insert(0,'src'); sys.path.insert(0,'evidence_pack/p1_raytracing/source_check/scripts')
import numpy as np
from radarsim.scattering.fresnel import fresnel_coefficients
from radarsim.scattering.channel import channel_response
from radarsim.types import MaterialRecord, ScatteringSpec
from bistatic_spm_check import alpha
lam=299792458/9.65e9; k=2*np.pi/lam; C=2*np.sqrt(np.pi)/lam
unit=lambda a: a/np.linalg.norm(a,axis=-1,keepdims=True)
def hv(kv):
    h=np.cross([0,0,1.],kv); n=np.linalg.norm(h,axis=-1,keepdims=True); h=np.where(n>1e-12,h/np.where(n>1e-12,n,1),[1.,0,0]); return h,np.cross(h,kv)
def reflect(E,kin,n,eps,ks=0.):
    """E [m,3,2] (two transmit channels) -> reflected; Fresnel s/p with P1-2 sign convention, roughness factor."""
    c=-(kin@n); th=np.arccos(np.clip(c,0,1)); rs,rp=fresnel_coefficients(1 if eps is None else eps,np.minimum(th,np.pi/2-1e-9),pec=eps is None)
    s=np.cross(kin,n); m=np.linalg.norm(s,axis=1,keepdims=True); alt=np.cross(n,[1.,0,0]) if abs(n[0])<.9 else np.cross(n,[0,1.,0]); s=np.where(m>1e-9,s/np.where(m>1e-9,m,1),unit(alt))
    kout=kin-2*(kin@n)[:,None]*n; pi_=np.cross(s,kin); po=np.cross(s,kout); f=np.exp(-2*(ks*np.cos(th))**2)
    Es=np.einsum('ij,ijc->ic',s,E); Ep=np.einsum('ij,ijc->ic',pi_,E)
    return (f*rs)[:,None,None]*s[:,:,None]*Es[:,None,:]+(f*rp)[:,None,None]*po[:,:,None]*Ep[:,None,:],kout
class Face:
    def __init__(s,o,a,b,tri=False,eps=None): s.o,s.a,s.b=map(lambda q:np.array(q,float),(o,a,b)); s.n=unit(np.cross(s.a,s.b)); s.tri=tri; s.eps=eps
    def hit(s,p,d):
        den=d@s.n; t=np.where(abs(den)>1e-12,((s.o-p)@s.n)/np.where(abs(den)>1e-12,den,1),np.inf); x=p+np.where(np.isfinite(t),t,0)[:,None]*d-s.o
        u,v=x@s.a/(s.a@s.a),x@s.b/(s.b@s.b); ok=(t>1e-6)&np.isfinite(t)&(u>=0)&(v>=0)&((u+v<=1) if s.tri else ((u<=1)&(v<=1))); return np.where(ok,t,np.inf)
def trace(faces,Rdir,Rpos,ctr,half,step,mmax,off=(.5,.5)):
    """rays from Rpos (point radar) through a grid at ctr; returns S [2,2] at exact-path phase (p_eq), by order."""
    uc=unit(Rpos-ctr); Lref=np.linalg.norm(Rpos-ctr); e1=unit(np.cross(uc,[0,0,1.])); e2=np.cross(e1,uc)
    g=np.arange(-half,half,step); A,B=np.meshgrid(g+off[0]*step,g+off[1]*step); tgt=ctr+A.ravel()[:,None]*e1+B.ravel()[:,None]*e2
    p=np.repeat(Rpos[None],len(tgt),0); d=unit(tgt-p); h,v=hv(d); E=np.stack([h,v],2).astype(complex); c=[np.repeat(e1[None],len(p),0),np.repeat(e2[None],len(p),0)]
    L=np.zeros(len(p)); p1=None; out={}; alive=np.arange(len(p)); first=np.zeros((len(p),3)); ref=-unit(Rpos-ctr); hr,vr=hv(ref[None]); 
    for m in range(1,mmax+1):
        T=np.stack([f.hit(p,d) for f in faces]); fi=T.argmin(0); t=T.min(0); ok=np.isfinite(t); p,d,E,L,first,fi,t=[q[ok] for q in (p,d,E,L,first,fi,t)]; c=[q[ok] for q in c]
        if not len(p): break
        p=p+t[:,None]*d; L=L+t; first=p.copy() if m==1 else first; keep=np.zeros(len(p),bool); S=np.zeros((len(p),2,2),complex); En=np.zeros_like(E); kn=d.copy(); cn=[q.copy() for q in c]
        for i,f in enumerate(faces):
            j=np.flatnonzero((fi==i)&(d@f.n<0))
            if not j.size: continue
            Er,ko=reflect(E[j],d[j],f.n,f.eps); u=unit(Rpos-p[j]); sc=step*(L[j]/Lref)
            a=[sc[:,None]*(q[j]-((q[j]@f.n)/(d[j]@f.n))[:,None]*d[j]) for q in c]; gvec=k*(d[j]-u)
            w=np.ones(j.size)
            for q in a: w=w*np.sinc((gvec*q).sum(1)/2/np.pi)
            rh,rv=hv(-u); Sj=np.stack([np.einsum('ij,ijc->ic',rh,Er),np.einsum('ij,ijc->ic',rv,Er)],1)
            vis=(u@f.n>0); S[j]=(C*sc**2*w*vis)[:,None,None]*Sj; keep[j]=True; En[j],kn[j]=Er,ko
            for q in (0,1): cn[q][j]=c[q][j]-2*(c[q][j]@f.n)[:,None]*f.n
        Ltot=L+np.linalg.norm(Rpos-p,axis=1); out[m]=(S*np.exp(-1j*k*(Ltot-2*Lref))[:,None,None]).sum(0); p,d,E,L,first=[q[keep] for q in (p,kn,En,L,first)]; c=[q[keep] for q in cn]
    return out
if __name__=='__main__':
    R=7071.; Rp=R*np.array([0,1,1])/2**.5; o=np.zeros(3); db=lambda x:10*np.log10(abs(x)**2+1e-300)
    plate=lambda eps:[Face(np.array([.5,0,0])-.5*unit(np.array([0,-1,1.])),[-1,0,0],unit(np.array([0,-1,1.])),eps=eps)]
    if plate(None)[0].n@Rp<0: print('plate normal flipped')
    dih=[Face([-.5,0,0],[1,0,0],[0,1,0]),Face([.5,0,0],[-1,0,0],[0,0,1])]
    r=unit(np.array([0,1,1.])); ax=np.array([[1,-1,0],[1,1,-2],[1,1,1]],float); ax=unit(ax)         # rotate (1,1,1) onto LOS
    B=np.stack([np.array([1.,0,0]),np.cross(r,[1.,0,0]),r]); M=B.T@ax; X=[M@e for e in np.eye(3)]
    tri=[Face(o,X[i],X[(i+1)%3],tri=True) for i in range(3)]
    for nm,fc,mm,ref in (('plate',plate(None),3,4*np.pi/lam**2),('dihedral',dih,3,8*np.pi/lam**2),('trihedral',tri,3,4*np.pi/3/lam**2)):
        out=trace(fc,r,Rp,np.array([0,.0,.0]) if nm!='dihedral' else np.array([0,.5,.5])*0.5,1.3,.5*lam,mm); S=sum(out.values()); s1=out[1]
        print('%-9s HH err %.2f dB VV err %.2f dB  HH-VV phase %.1f deg  HV/HH %.1f dB  | m=1 only HH %.1f dB rel'%(nm,db(S[0,0])-10*np.log10(ref),db(S[1,1])-10*np.log10(ref),np.degrees(np.angle(S[0,0]*S[1,1].conj())),db(S[0,1])-db(S[0,0]),db(s1[0,0])-db(S[0,0])))
    e=5.24-.51j; a=sum(trace(plate(e),r,Rp,o,.8,.5*lam,1).values()); b=sum(trace(plate(None),r,Rp,o,.8,.5*lam,1).values())
    print('concrete/metal plate HH dB %.3f, |R(0)|^2 dB %.3f'%(db(a[0,0])-db(b[0,0]),10*np.log10(abs((1-np.sqrt(e))/(1+np.sqrt(e)))**2)))
    # flat smooth roof 20 m at 45 deg (far from specular): grating-lobe test of the sinc weight
    roof=[Face([-10,-10,0],[20,0,0],[0,20,0])]
    for q in (.5,.37):
        s=trace(roof,r,Rp,o,15.,q*lam,1)[1]; print('20 m metal roof at 45 deg, spacing %.2f lam: HH %.1f dBsm (specular peak %.1f)'%(q,db(s[0,0]),10*np.log10(4*np.pi*400**2/lam**2)))
    # SPM bistatic vector form: monostatic limit against P1-2 channel_response, tilted face, all channels
    rng=np.random.default_rng(5); worst=0
    sp=ScatteringSpec('spm',1e-3,1e-2,'gaussian'); mat=MaterialRecord('user',9.04-2.61j,False,'user')
    def spm_vec(n,ki,ko,E,eps,s,l):
        z=np.array(n); ci,co=-(ki@z),ko@z; hi=unit(np.cross(z,ki)); vi=np.cross(hi,ki); hs=unit(np.cross(z,ko)); vs=np.cross(hs,ko)
        ti,to=ki-(ki@z)*z,ko-(ko@z)*z; ph=np.arctan2(np.cross(ti,to)@z,ti@to); A=alpha(np.arccos(ci),np.arccos(co),ph,eps)
        q2=k*k*((to-ti)@(to-ti)); spec=s*s*l*l/(4*np.pi)*np.exp(-q2*l*l/4); g=np.sqrt(16*np.pi*k**4*ci**2*co**2*spec)
        return -g*(hs*(A[0,0]*(hi@E)+A[0,1]*(vi@E))+vs*(A[1,0]*(hi@E)+A[1,1]*(vi@E)))
    for _ in range(200):
        n=unit(np.array([rng.uniform(-.4,.4),rng.uniform(-.2,.6),1.])); u=unit(Rp+rng.uniform(-300,300,3))
        if n@u<.35: continue
        kv=-u; h,v=hv(kv[None]); ev=(h[0],v[0])
        for i,ci in enumerate('HV'):
            for j,cj in enumerate('HV'):
                val=ev[i]@spm_vec(n,kv,u,ev[j],mat.eps,1e-3,1e-2)
                sg,ph=channel_response(ci+cj,sp,mat,k,n,u[None],np.ones(1),np.zeros(1),np.zeros((1,2)))
                w=np.sqrt(sg[0])*np.exp(1j*ph[0]); worst=max(worst,abs(val-w)/np.sqrt(max(sg[0],1e-12)) if sg[0]>1e-10 else 0)
    print('monostatic limit: max rel. diff vs channel_response (complex, 4 channels)',worst)
