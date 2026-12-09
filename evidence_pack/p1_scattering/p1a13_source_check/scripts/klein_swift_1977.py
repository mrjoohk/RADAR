import numpy as np
# Klein & Swift 1977 eqs (5),(8),(9)-(18); eps_inf=4.9, alpha=0, eps0=8.854e-12
def ks(f_GHz, T, S):
    if S == 0:
        epsS = 88.045 - 0.4147*T + 6.295e-4*T**2 + 1.075e-5*T**3          # (8) distilled
        sig = 0.0
    else:
        epsS = (87.134 - 1.949e-1*T - 1.276e-2*T**2 + 2.491e-4*T**3) * \
               (1.000 + 1.613e-5*S*T - 3.656e-3*S + 3.210e-5*S**2 - 4.232e-7*S**3)   # (13)-(15)
        D = 25 - T                                                          # (10)
        beta = 2.033e-2 + 1.266e-4*D + 2.464e-6*D**2 - S*(1.849e-5 - 2.551e-7*D + 2.551e-8*D**2)  # (11)
        sig25 = S*(0.182521 - 1.46192e-3*S + 2.09324e-5*S**2 - 1.28205e-7*S**3)  # (12)
        sig = sig25*np.exp(-D*beta)                                         # (9)
    tau = (1.768e-11 - 6.086e-13*T + 1.104e-14*T**2 - 8.111e-17*T**3) * \
          (1.000 + 2.282e-5*S*T - 7.638e-4*S - 7.760e-6*S**2 + 1.105e-8*S**3)  # (16)-(18)
    w = 2*np.pi*f_GHz*1e9; e0 = 8.854e-12; einf = 4.9
    e = einf + (epsS - einf)/(1 + 1j*w*tau) - 1j*sig/(w*e0)               # (5), alpha=0
    return e, epsS, tau, sig
for S in (35.0, 0.0):
    for f in (1.4, 5.4, 9.6):
        e, epsS, tau, sig = ks(f, 20.0, S)
        print(f'S={S} f={f}: epsS={epsS:.4f} tau={tau*1e12:.4f} ps sigma={sig:.4f} S/m -> eps\'={e.real:.3f} eps"={-e.imag:.3f}')
