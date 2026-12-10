"""BOX1 front-wall dihedral (X band, GEOM0): phase error of p_eq and block-vs-pulse difference.
Frame: radar (X, 5000, 5000); wall plane y=0, x in [-30,30], z in [0,15]; ground z=0, y>=0.
Scalar model: unit amplitude per pm sample; both bounce orders."""
import numpy as np
lam=299792458/9.65e9; k=2*np.pi/lam; Y=Z=5000.; R0=np.hypot(Y,Z)
psi_ap=0.886*lam/1.0
L,h=60.,15.; dx=0.1; dz=0.25
xs=np.arange(-L/2-0.5,L/2+0.5,dx)+dx/2
t=np.arange(0,h,dz)+dz/2
XX,TT=[a.ravel() for a in np.meshgrid(xs,t,indexing='ij')]
def tubes(Xc,order):
    """pm, p1, lit mask for radar at (Xc,Y,Z). order 'gw': ground then wall; 'wg': wall then ground."""
    R=np.array([Xc,Y,Z])
    if order=='gw':
        pm=np.stack([XX,0*XX,TT],1); src=R*[1,1,-1]         # image in ground
        f=(0-src[2])/(pm[:,2]-src[2]); p1=src+(pm-src)*f[:,None]
        lit=np.abs(pm[:,0])<=L/2
    else:
        pm=np.stack([XX,TT,0*XX],1); src=R*[1,-1,1]         # image in wall
        f=(0-src[1])/(pm[:,1]-src[1]); p1=src+(pm-src)*f[:,None]
        lit=(np.abs(p1[:,0])<=L/2)&(p1[:,2]<=h)
    return R,src,pm,p1,lit
nrm=lambda a:np.sqrt((a*a).sum(-1))
def peq(R,pm,p1,mode):
    d=nrm(pm-p1); mid=(p1+pm)/2
    if mode=='far':                                          # design: mid - d/2 * u
        u=R-mid; u=u/nrm(u)[:,None]; return mid-(d/2)[:,None]*u
    tot=nrm(R-p1)+d+nrm(R-pm); v=mid-R; return R+v/nrm(v)[:,None]*(tot/2)[:,None]   # exact at centre
half=R0*psi_ap/2+L/2+2
Xk=np.arange(-half,half,100/300.); psi=np.arctan2(-Xk,R0)
def sig(block_rad,mode):
    s=np.zeros(Xk.size,complex); a=np.abs(psi-psi[0])
    blk=np.floor(a/block_rad).astype(int) if block_rad else np.arange(Xk.size)
    for b in np.unique(blk):
        idx=np.flatnonzero(blk==b); Xc=Xk[idx[(len(idx)-1)//2]]
        for o in ('gw','wg'):
            R,src,pm,p1,lit=tubes(Xc,o); q=peq(R,pm[lit],p1[lit],mode)
            for i in idx:
                s[i]+=np.exp(-2j*k*nrm(np.array([Xk[i],Y,Z])-q)).sum()
    return s
def truth():
    s=np.zeros(Xk.size,complex)
    for i,X in enumerate(Xk):
        for o in ('gw','wg'):
            R,src,pm,p1,lit=tubes(X,o); pm=pm[lit]
            s[i]+=np.exp(-1j*k*(nrm(R-pm)+nrm(src-pm))).sum()
    return s
xi=np.arange(-45,45,0.25)
def image(s):
    D=np.sqrt(R0**2+(Xk[None]-xi[:,None])**2); w=np.abs(np.arctan2(Xk[None]-xi[:,None],R0))<=psi_ap/2
    return (w*s*np.exp(2j*k*D)).sum(1)
E=lambda z:(np.abs(z)**2).sum()
st=truth(); It=image(st); sp=sig(0,'far'); Ip=image(sp); se=sig(0,'ex'); Ie=image(se)
db=lambda v:10*np.log10(v)
print('aperture deg',np.degrees(psi_ap),'pulses',Xk.size)
c=k*h*h*Y**2/R0**3; tt=np.linspace(0,1,20001); print('quadratic phase at wall top rad',c,'analytic loss dB',db(abs(np.trapezoid(np.exp(1j*c*tt**2),tt))**2))
print('line energy rel. to exact-path PO: far p_eq %.2f dB, centre-exact p_eq %.3f dB'%(db(E(Ip)/E(It)),db(E(Ie)/E(It))))
print('diff energy vs exact-path PO: far %.1f dB, centre-exact %.1f dB'%(db(E(Ip-It)/E(It)),db(E(Ie-It)/E(It))))
for deg in (0.8,0.4,0.2,0.1,0.05,0.025):
    r=[]
    for m,I0 in (('far',Ip),('ex',Ie)): r.append(db(E(image(sig(np.radians(deg),m))-I0)/E(I0)))
    print('block %.3f deg: diff vs pulse far %.1f dB, centre-exact %.1f dB'%(deg,*r))
