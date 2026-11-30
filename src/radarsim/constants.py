"""Physical constants (uf.md header)."""
C0 = 299_792_458.0          # m/s
K_BOLTZMANN = 1.380649e-23  # J/K
T0_K = 290.0                # K
WGS84_A = 6_378_137.0       # m
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)
WGS84_B = WGS84_A * (1.0 - WGS84_F)

# L/C/X band limits (assumptions_and_constraints.md): (f_lo, f_hi, bandwidth cap)
BANDS = {
    "L": (1.0e9, 2.0e9, 150e6),
    "C": (4.0e9, 8.0e9, 500e6),
    "X": (8.0e9, 12.0e9, 1.0e9),
}

# Reference test set (requirements.md)
BANDSET = {
    "L": (1.3e9, 80e6),
    "C": (5.4e9, 300e6),
    "X": (9.65e9, 600e6),
}

PSF_MARGIN_CELLS = 16
