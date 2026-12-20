import inspect, math, numpy as np
import radarsim.evaluation.platform_ref as pr
src=inspect.getsource(pr.vincenty_inverse)
# mutation 1: drop the higher-order (Bb/4 ...) part of delta sigma
m1=src.replace("dsig = Bb * ss * (c2sm + Bb / 4.0 *","dsig = Bb * ss * (c2sm + 0.0 *").replace("def vincenty_inverse","def mut1")
# mutation 2: use the spherical formula s = a*sigma (drop A, dsig) — gross
m2=src.replace("s = B_WGS * Aa * (sig - dsig)","s = B_WGS * Aa * sig").replace("def vincenty_inverse","def mut2")
ns=dict(vars(pr)); exec(m1,ns); exec(m2,ns)
lat1,lon1=math.radians(37.5),math.radians(127.0)
for lat2d,lon2d in ((37.52,127.03),(37.48,126.95),(37.5,127.05)):
    lat2,lon2=math.radians(lat2d),math.radians(lon2d)
    X=pr.geodetic_to_ecef_ref(np.array([lat1,lat2]),np.array([lon1,lon2]),np.zeros(2))
    chord=float(np.linalg.norm(X[1]-X[0]))
    for name,f in (("orig",pr.vincenty_inverse),("mut1",ns["mut1"]),("mut2",ns["mut2"])):
        s=f(lat1,lon1,lat2,lon2)[0]
        print(lat2d,lon2d,name,"s=%.6f s/chord-1=%.2e pass(<=1e-6)=%s"%(s,s/chord-1,abs(s/chord-1)<=1e-6))
