"""IF-08 independence rule: oracles do not import IF-04/05/06 (or the shared window module)."""
import ast
import subprocess
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[2] / "src" / "radarsim"
ORACLES = [PKG / "evaluation" / "_physics.py", PKG / "evaluation" / "oracles.py",
           # P1-3 (2026-12-05): measurements and predictions keep the same rule
           PKG / "evaluation" / "speckle.py", PKG / "evaluation" / "coherence_pred.py",
           PKG / "evaluation" / "face_projection.py",
           # P1-2 (2026-12-07): reference permittivity, surface models and polarimetry (P12-D8)
           PKG / "evaluation" / "dielectric_ref.py", PKG / "evaluation" / "surface_ref.py",
           PKG / "evaluation" / "polarimetry.py", PKG / "evaluation" / "pol_eval.py",
           # P1-1 (2026-12-10): ray tracing predictions and measurements
           PKG / "evaluation" / "raytracing_pred.py", PKG / "evaluation" / "raytracing_eval.py"]
BANNED = ("radarsim.signal", "radarsim.imaging", "radarsim.calibration", "radarsim.windows",
          "radarsim.scattering", "radarsim.config.incidence", "radarsim.raytracing", "radarsim.mesh")


def _imports(path: Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:  # relative: resolve against radarsim.evaluation
                parts = ["radarsim", "evaluation"][: 2 - (node.level - 1)]
                base = ".".join(parts + ([base] if base else []))
            out.add(base)
            out |= {f"{base}.{a.name}" for a in node.names}
    return out


def test_oracles_do_not_import_chain():
    for f in ORACLES:
        bad = {m for m in _imports(f) if m.startswith(BANNED) or m in ("radarsim.windows",)}
        assert not bad, (f.name, bad)
    code = ("import sys; sys.path.insert(0, %r); import radarsim.evaluation.oracles, radarsim.evaluation._physics, "
            "radarsim.evaluation.speckle, radarsim.evaluation.coherence_pred, radarsim.evaluation.face_projection, "
            "radarsim.evaluation.dielectric_ref, radarsim.evaluation.surface_ref, radarsim.evaluation.polarimetry, "
            "radarsim.evaluation.pol_eval, radarsim.evaluation.raytracing_pred, radarsim.evaluation.raytracing_eval; "
            "print(sorted(m for m in sys.modules if m.startswith(%r)))" % (str(PKG.parent), BANNED))
    loaded = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert loaded == "[]", loaded


P21_REFS = [PKG / "evaluation" / "platform_ref.py", PKG / "evaluation" / "p21_eval.py"]
P21_BANNED = BANNED + ("radarsim.attitude", "radarsim.flight", "radarsim.trajectory", "radarsim.curvature",
                       "radarsim.config.platform")


def test_p21_references_do_not_import_chain():
    """P2-1 (UF-08-44 .. UF-08-49): the platform references import neither IF-02 (attitude, flight, trajectory),
    the UF-03-28 curvature module nor IF-04/05/06 modules, statically and when loaded."""
    for f in P21_REFS:
        bad = {m for m in _imports(f) if m.startswith(P21_BANNED)}
        assert not bad, (f.name, bad)
    code = ("import sys; sys.path.insert(0, %r); import radarsim.evaluation.platform_ref, radarsim.evaluation.p21_eval; "
            "print(sorted(m for m in sys.modules if m.startswith(%r)))" % (str(PKG.parent), P21_BANNED))
    loaded = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert loaded == "[]", loaded
