"""REQ-025: banned appearance-tuning functions never exist or run in truth mode (UF-09-05 trace)."""
import ast
import re
from pathlib import Path

from radarsim.runner import last_trace, run_scenario
from radarsim.scenarios import geom0_config

PKG = Path(__file__).resolve().parents[2] / "src" / "radarsim"
BANNED = re.compile(r"(brightness.*rcs|rcs.*brightness|range.*norm.*gain|r\d*_?power.*gain|r_?squared.*gain|"
                    r"image.*speckle|speckle.*multipl|multiplicative.*speckle|edge_boost|role_boost)", re.I)


def test_banned_functions_never_called(tmp_path):
    defined = []
    for f in PKG.rglob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                defined.append(node.name)
    assert not [n for n in defined if BANNED.search(n)]
    cfg = geom0_config("X", grid_cells=(6, 6), targets=[
        {"id": "p", "kind": "point", "position_m": [0.0, 0.0, 0.0], "sigma_m2": 1.0},
        {"id": "s", "kind": "surface", "polygon_m": [[-3, -1], [3, -1], [3, 1], [-3, 1]], "sigma0_db": -15.0}],
        extra={"platform": {"n_pulses": 160}})
    run_scenario(cfg, output_dir=tmp_path / "run")
    tr = last_trace()
    assert tr.flags["mode"] == "truth"
    assert not [m for m in tr.module_ids if BANNED.search(m)]
    assert {"IF-04.synthesize_echo", "IF-05.form_slc", "IF-06.calibrate_slc", "synthesizer.impulse_fft"} <= set(tr.module_ids)
