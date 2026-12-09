# Port of n=1 term of I2EM_Bistat_model (mrs.eecs.umich.edu module10_1.m) in backscatter,
# compared to first-order SPM 8 k^4 s^2 cos^4 |alpha|^2 W(2k sin th), W from roughness_spectrum n=1.
import numpy as np
def Fpp(ud, is_, Rvi, Rhi, er, k, kz, ksz, s, cs, ss, css, cf, cfs, sfs):
    if is_ == 1:
        Gqi = ud*kz; Gqti = ud*k*np.sqrt(er-s**2); qi = ud*kz
        c11 = k*cfs*(ksz-qi)
        c21 = cs*(cfs*(k**2*s*cf*(ss*cfs-s*cf)+Gqi*(k*css-qi))+k**2*cf*s*ss*sfs**2)
        c31 = k*s*(s*cf*cfs*(k*css-qi)-Gqi*(cfs*(ss*cfs-s*cf)+ss*sfs**2))
        c41 = k*cs*(cfs*css*(k*css-qi)+k*ss*(ss*cfs-s*cf))
        c51 = Gqi*(cfs*css*(qi-k*css)-k*ss*(ss*cfs-s*cf))
        c12 = k*cfs*(ksz-qi)
        c22 = cs*(cfs*(k**2*s*cf*(ss*cfs-s*cf)+Gqti*(k*css-qi))+k**2*cf*s*ss*sfs**2)
        c32 = k*s*(s*cf*cfs*(k*css-qi)-Gqti*(cfs*(ss*cfs-s*cf)-ss*sfs**2))
        c42 = k*cs*(cfs*css*(k*css-qi)+k*ss*(ss*cfs-s*cf))
        c52 = Gqti*(cfs*css*(qi-k*css)-k*ss*(ss*cfs-s*cf))
    else:
        Gqs = ud*ksz; Gqts = ud*k*np.sqrt(er-ss**2); qs = ud*ksz
        c11 = k*cfs*(kz+qs)
        c21 = Gqs*(cfs*(cs*(k*cs+qs)-k*s*(ss*cfs-s*cf))-k*s*ss*sfs**2)
        c31 = k*ss*(k*cs*(ss*cfs-s*cf)+s*(kz+qs))
        c41 = k*css*(cfs*(cs*(kz+qs)-k*s*(ss*cfs-s*cf))-k*s*ss*sfs**2)
        c51 = -css*(k**2*ss*(ss*cfs-s*cf)+Gqs*cfs*(kz+qs))
        c12 = k*cfs*(kz+qs)
        c22 = Gqts*(cfs*(cs*(kz+qs)-k*s*(ss*cfs-s*cf))-k*s*ss*sfs**2)
        c32 = k*ss*(k*cs*(ss*cfs-s*cf)+s*(kz+qs))
        c42 = k*css*(cfs*(cs*(kz+qs)-k*s*(ss*cfs-s*cf))-k*s*ss*sfs**2)
        c52 = -css*(k**2*ss*(ss*cfs-s*cf)+Gqts*cfs*(kz+qs))
    q = kz; qt = k*np.sqrt(er-s**2)
    vv = ((1+Rvi)*(-(1-Rvi)*c11/q+(1+Rvi)*c12/qt) + (1-Rvi)*((1-Rvi)*c21/q-(1+Rvi)*c22/qt)
          + (1+Rvi)*((1-Rvi)*c31/q-(1+Rvi)*c32/er/qt) + (1-Rvi)*((1+Rvi)*c41/q-er*(1-Rvi)*c42/qt)
          + (1+Rvi)*((1+Rvi)*c51/q-(1-Rvi)*c52/qt))
    hh = ((1+Rhi)*((1-Rhi)*c11/q-er*(1+Rhi)*c12/qt) - (1-Rhi)*((1-Rhi)*c21/q-(1+Rhi)*c22/qt)
          - (1+Rhi)*((1-Rhi)*c31/q-(1+Rhi)*c32/qt) - (1-Rhi)*((1+Rhi)*c41/q-(1-Rhi)*c42/qt)
          - (1+Rhi)*((1+Rhi)*c51/q-(1-Rhi)*c52/qt))
    return vv, hh

def run(thdeg, er, ks, kl, corr, offset):
    k = 1.0; sig = ks/k; L = kl/k
    th = np.deg2rad(thdeg)
    cs = np.cos(th+offset); s = np.sin(th+offset)
    ss = np.sin(th); css = np.cos(th)  # ths = thi (code uses no offset for thetas)
    phi = 0.0; cf, sf = 1.0, 0.0
    phs = np.pi; cfs, sfs = np.cos(phs), np.sin(phs)
    kz = k*cs; ksz = k*css
    rt = np.sqrt(er-s*s)
    Rvi = (er*cs-rt)/(er*cs+rt); Rhi = (cs-rt)/(cs+rt)
    wvnb = k*np.sqrt((ss*cfs-s*cf)**2+(ss*sfs-s*sf)**2)
    W1 = L**2*(1+(wvnb*L)**2)**-1.5 if corr == 'exp' else L**2/2*np.exp(-(wvnb*L)**2/4)
    fvv = 2*Rvi*(s*ss-(1+cs*css)*cfs)/(cs+css)
    fhh = -2*Rhi*(s*ss-(1+cs*css)*cfs)/(cs+css)
    F = [Fpp(ud, i, Rvi, Rhi, er, k, kz, ksz, s, cs, ss, css, cf, cfs, sfs) for ud, i in [(1,1),(1,2),(-1,1),(-1,2)]]
    qi = k*cs; qs = k*css; n = 1
    Ivv = (kz+ksz)*fvv*np.exp(-sig**2*kz*ksz) + 0.25*(F[0][0]*np.exp(-sig**2*(qi**2-qi*(ksz-kz))) + F[2][0]*np.exp(-sig**2*(qi**2+qi*(ksz-kz))) + F[1][0]*np.exp(-sig**2*(qs**2-qs*(ksz-kz))) + F[3][0]*np.exp(-sig**2*(qs**2+qs*(ksz-kz))))
    Ihh = (kz+ksz)*fhh*np.exp(-sig**2*kz*ksz) + 0.25*(F[0][1]*np.exp(-sig**2*(qi**2-qi*(ksz-kz))) + F[2][1]*np.exp(-sig**2*(qi**2+qi*(ksz-kz))) + F[1][1]*np.exp(-sig**2*(qs**2-qs*(ksz-kz))) + F[3][1]*np.exp(-sig**2*(qs**2+qs*(ksz-kz))))
    a0 = W1*sig**2
    pref = k**2/2*np.exp(-sig**2*(kz**2+ksz**2))
    s_vv = pref*abs(Ivv)**2*a0; s_hh = pref*abs(Ihh)**2*a0
    # SPM with Hajnsek diss. eq (6.2) R_S, R_P (theta without offset)
    c = np.cos(th); sn = np.sin(th); r = np.sqrt(er-sn**2)
    RS = (c-r)/(c+r); RP = (er-1)*(sn**2-er*(1+sn**2))/(er*c+r)**2
    Wspm = L**2*(1+(2*k*sn*L)**2)**-1.5 if corr == 'exp' else L**2/2*np.exp(-(k*L*sn)**2)
    spm_hh = 8*k**4*sig**2*c**4*abs(RS)**2*Wspm
    spm_vv = 8*k**4*sig**2*c**4*abs(RP)**2*Wspm
    return s_vv, s_hh, spm_vv, spm_hh

for corr in ['gauss', 'exp']:
    for off in [0.0, 0.01]:
        for th in [20, 40, 60]:
            for er in [5+0.5j, 15+3j]:
                svv, shh, pvv, phh = run(th, er, 0.01, 1.0, corr, off)
                print(f"{corr:5s} off={off} th={th} er={er}: I2EM(n=1)/SPM  vv={svv/pvv:.4f} hh={shh/phh:.4f}")
