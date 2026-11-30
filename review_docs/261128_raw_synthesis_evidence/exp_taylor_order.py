"""Taylor order of the intra-pulse Doppler expansion (impulse_fft TAYLOR_ORDER) vs accuracy and time.
Accuracy: REQ-003 X conformance scene vs direct (os_factor 16), and medium scene vs order 2.
Usage: python exp_taylor_order.py"""
import sys
sys.argv = [sys.argv[0], "none"]
sys.path.insert(0, ".")
import exp_cost_breakdown as E  # noqa: E402

SI = E.SI
scX = [s for s in E.default_scene_set() if s.band == "X"][0]
refX, _, _ = E._synth("direct", {"os_factor": 16}, scX)
scA = E.make_scene(40000, 64, 150.0, 40.0)
pcs, _, m = E.pcs_of(scA)
orig = SI.TAYLOR_ORDER
ref2 = None
for order in (2, 1, 0):
    SI.TAYLOR_ORDER = order
    try:
        for taps, beta in ((32, 8.0), (12, 10.0)):
            a, _, _ = E._synth("impulse_fft", {"taps": taps, "kaiser_beta": beta}, scX)
            tm = E.Timer()
            out, _ = E.synth_replica(scA, pcs, taps=taps, beta=beta, tm=tm)
            if order == 2 and taps == 32:
                ref2 = out
            print(f"order {order} taps {taps:2d}: conformance X raw {E._err_db(a, refX):7.1f} dB, in-band "
                  f"{E.inband_err(a, refX, scX):7.1f} dB | medium scene vs order 2/taps 32 in-band "
                  f"{E.inband_err(out, ref2, scA) if ref2 is not out else float('-inf'):7.1f} dB, synthesis "
                  f"{sum(tm.t.values()):5.2f} s (accumulate {tm.t['accumulate']:4.2f} s)")
    finally:
        SI.TAYLOR_ORDER = orig
