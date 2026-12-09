import numpy as np
# Meissner & Wentz 2004 (author manuscript, RSS) -- eqs (6),(7),(8),(11)-(17), Tables 3 and 6
a = [5.7230e0, 2.2379e-2, -7.1237e-4, 5.0478e0, -7.0315e-2, 6.0059e-4,
     3.6143e0, 2.8841e-2, 1.3652e-1, 1.4825e-3, 2.4166e-4]          # Table 3
b = [-3.56417e-3, 4.74868e-6, 1.15574e-5, 2.39357e-3, -3.13530e-5, 2.52477e-7,
     -6.28908e-3, 1.76032e-4, -9.22144e-5, -1.99723e-2, 1.81176e-4,
     -2.04265e-3, 1.57883e-4]                                          # Table 6
# Meissner & Wentz 2012 Appendix A, Tables 6 and 7 (update of eps_S and nu1 salinity dependence)
b12 = [-3.33330e-3, 4.74868e-6, 0.0]
d12 = [0.23232e-2, -0.79208e-4, 0.36764e-5, -0.35594e-6, 0.89795e-8]  # d3 sign per RSS-copy footnote
F = 17.97510   # 1/(2 pi eps0) in GHz m / S, as stated after eq (3)

def pure(T):
    epsS = (3.70886e4 - 8.2168e1*T)/(4.21854e2 + T)                  # (7)
    eps1 = a[0] + a[1]*T + a[2]*T**2                                  # (8)
    nu1 = (45 + T)/(a[3] + a[4]*T + a[5]*T**2)
    einf = a[6] + a[7]*T
    nu2 = (45 + T)/(a[8] + a[9]*T + a[10]*T**2)
    return epsS, eps1, einf, nu1, nu2

def sigma(T, S):
    if S == 0: return 0.0
    s35 = 2.903602 + 8.607e-2*T + 4.738817e-4*T**2 - 2.991e-6*T**3 + 4.3047e-9*T**4   # (12)
    R15 = S*(37.5109 + 5.45216*S + 1.4409e-2*S**2)/(1004.75 + 182.283*S + S**2)       # (13)
    al0 = (6.9431 + 3.2841*S - 9.9486e-2*S**2)/(84.850 + 69.024*S + S**2)            # (15)
    al1 = 49.843 - 0.2276*S + 0.198e-2*S**2                                          # (16)
    RTR15 = 1 + al0*(T - 15)/(al1 + T)                                               # (14)
    return s35*R15*RTR15                                                             # (11)

def params(T, S, update2012=False):
    epsS0, eps10, einf0, nu10, nu20 = pure(T)                          # (17)
    if update2012:
        epsS = epsS0*np.exp(b12[0]*S + b12[1]*S**2 + b12[2]*T*S)       # 2012 (29)
        nu1 = nu10*(1 + S*(d12[0] + d12[1]*T + d12[2]*T**2 + d12[3]*T**3 + d12[4]*T**4))  # 2012 (30)
    else:
        epsS = epsS0*np.exp(b[0]*S + b[1]*S**2 + b[2]*T*S)
        nu1 = nu10*(1 + S*(b[3] + b[4]*T + b[5]*T**2))
    eps1 = eps10*np.exp(b[6]*S + b[7]*S**2 + b[8]*T*S)
    nu2 = nu20*(1 + S*(b[9] + b[10]*T))
    einf = einf0*(1 + S*(b[11] + b[12]*T))
    return epsS, eps1, einf, nu1, nu2, sigma(T, S)

def eps(nu, T, S, update2012=False):
    epsS, eps1, einf, nu1, nu2, sig = params(T, S, update2012)
    # (6): paper convention, imaginary part negative
    return (epsS - eps1)/(1 + 1j*nu/nu1) + (eps1 - einf)/(1 + 1j*nu/nu2) + einf - 1j*sig*F/nu

if __name__ == '__main__':
    np.set_printoptions(precision=6)
    print('--- validation vs MW2004 Table 2 "fit" columns (pure water) ---')
    for nu, T, re_fit, im_fit in [(1.7,25,77.83,6.42),(4,25,75.35,14.59),(9.61,0,43.61,41.05),(9.61,-21,15.56,29.61),(60,30,13.74,22.92),(50,20,13.32,22.71)]:
        e = eps(nu, T, 0)
        print(f'nu={nu:6.2f} T={T:4d}  computed {e.real:7.3f} {-e.imag:7.3f}   Table2 fit {re_fit} {im_fit}')
    for S in (35.0, 0.0):
        for upd in (False, True):
            if S == 0 and upd: continue
            p = params(20.0, S, upd)
            print(f'\n=== T=20 C, S={S} ({"2004 + 2012 update" if upd else "2004 original"}) ===')
            print('eps_S=%.5f eps_1=%.5f eps_inf=%.5f nu1=%.5f GHz nu2=%.5f GHz sigma=%.5f S/m' % p)
            for nu in (1.4, 5.4, 9.6):
                epsS, eps1, einf, nu1, nu2, sig = p
                t1 = (epsS-eps1)/(1+1j*nu/nu1); t2 = (eps1-einf)/(1+1j*nu/nu2); t3 = sig*F/nu
                e = eps(nu, 20.0, S, upd)
                print(f'  {nu:4.1f} GHz: term1={t1.real:.4f}{t1.imag:+.4f}j  term2={t2.real:.4f}{t2.imag:+.4f}j  sigma/(2pi e0 nu)={t3:.4f}  ->  eps\'={e.real:.3f}  eps\"={-e.imag:.3f}')
