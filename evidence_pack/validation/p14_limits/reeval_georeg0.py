"""Re-evaluate the truth_consistency of a finished GEOREG0 benchmark run (RADAR_GEOREG0_WORK layout: <work>/cpu, <work>/gpu,
<work>/<backend>_job.json) with the current evaluation code (sidelobe guard, REQ-041 revision 2026-12-16).

The products are not touched; only evaluation/metrics.json of each backend is rewritten through evaluate_products. The
previous metrics.json is kept as evaluation/metrics_before_guard.json. Only truth_consistency was requested in the benchmark
run, so no scatterers are needed (the point and surface lists are empty).
Usage: python reeval_georeg0.py <work dir>"""
import json
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from radarsim.config import validate_config
from radarsim.evaluation import evaluate_products
from radarsim.types import ProductBundle

work = Path(sys.argv[1])
for b in ("cpu", "gpu"):
    job = json.loads((work / f"{b}_job.json").read_text(encoding="utf-8"))
    spec = job["options"].get("eval_spec")
    assert spec == {"metrics": ["truth_consistency"]}, spec
    run = work / b
    vc = validate_config(job["config"])
    bundle = ProductBundle(run, (), run / "metadata.json")
    st = np.load(run / "platform_state.npy")
    ps = SimpleNamespace(pos_m=st[:, 1:4], vel_mps=st[:, 4:7])
    with tempfile.TemporaryDirectory() as tmp:
        paths = evaluate_products(bundle, SimpleNamespace(targets=()), ps, vc, spec, report_dir=tmp)
        new = json.loads(Path(paths["metrics"]).read_text(encoding="utf-8"))
        old_path, keep = run / "evaluation" / "metrics.json", run / "evaluation" / "metrics_before_guard.json"
        old = json.loads(old_path.read_text(encoding="utf-8"))
        if not keep.exists():
            shutil.copyfile(old_path, keep)
        shutil.copyfile(paths["metrics"], old_path)
    print(b, "before", json.dumps(old.get("truth_consistency")))
    print(b, "after ", json.dumps(new.get("truth_consistency")), "skipped", new.get("skipped"))
