import sys
import radarsim.evaluation.p21_eval as p, radarsim.evaluation.evaluate, radarsim.evaluation.metrics
ban=("radarsim.signal","radarsim.imaging","radarsim.calibration","radarsim.attitude","radarsim.flight","radarsim.trajectory","radarsim.curvature","radarsim.config.platform","radarsim.scene","radarsim.config.geo")
print(sorted(m for m in sys.modules if m.startswith(ban)))
print(sorted(m for m in sys.modules if m.startswith("radarsim")))
