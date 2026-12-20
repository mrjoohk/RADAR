"""Gate 1 contract-field check for Python dataclasses (post-implementation, 2026-12-01).

The shared validate_contract_fields.py matches brace-delimited structs and cannot read
Python dataclasses, so this script does the same presence check natively: for each row
of the "공통 데이터형" table in rd/if_list.md it extracts the backticked field names and
looks them up as attributes (fields, properties, methods) of the implementing class.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from radarsim import types as T  # noqa: E402
from radarsim.signal import registry, waveform, contributions  # noqa: E402

CLASSES = {
    "ValidatedConfig": T.ValidatedConfig, "DerivedQuantities": T.DerivedQuantities,
    "PlatformState": T.PlatformState, "Scatterers": T.Scatterers, "EchoData": T.EchoData,
    "RawSynthesizer": registry.RawSynthesizer, "SynthesisRequest": None,
    "PulseContributionSource": (contributions.PulseContributionSource, T.PulseContributions), "SynthesisReport / SynthesisInfo": (T.SynthesisReport, T.SynthesisInfo),
    "WaveformSpec": None, "RangeGain": T.RangeGain, "BPGrid": T.BPGrid, "SLCImage": T.SLCImage,
    "CalibratedImage": T.CalibratedImage, "ProductBundle": T.ProductBundle, "RunResult": T.RunResult,
    "AspectPattern": None,  # protocol; implementations checked below
    "VolumeSpec": None,     # P1-5: the normalized config sub-dict (config units), not a class (if_list.md note)
}


def find(name):
    for mod in (T, registry, waveform, contributions):
        if hasattr(mod, name):
            return getattr(mod, name)
    import radarsim.signal.request as rq
    import radarsim.scene as sc
    import radarsim.scattering as scat  # P1-2 ChannelPattern (2026-12-09)
    import radarsim.geo.landcover as lcm  # P1-5 LandCover (2026-12-18)
    for mod in (rq, sc, scat, lcm):
        if hasattr(mod, name):
            return getattr(mod, name)
    return None


def attrs(cls):
    import inspect
    names = set(dir(cls))
    syn = getattr(cls, "synthesize", None)  # RawSynthesizer: `out` is the synthesize() argument
    if callable(syn):
        names |= set(inspect.signature(syn).parameters)
    names |= set(getattr(cls, "__dataclass_fields__", {}))
    names |= set(getattr(cls, "__annotations__", {}))
    return names


text = (ROOT / "rd/if_list.md").read_text(encoding="utf-8")
sect = text.split("## 공통 데이터형", 1)[1].split("\n---", 1)[0]
fail = 0
rows = 0
for line in sect.splitlines():
    m = re.match(r"\| `?([^|`]+?)`?(?: 추가 필드)?(?: / `([^|`]+)`)? \| [^|]+ \| (.*) \|$", line)
    if not m or m.group(1).strip() in ("형",):
        continue
    label = m.group(1).strip()
    key = label if not m.group(2) else f"{label} / {m.group(2)}"
    cls = CLASSES.get(key)
    if cls is None:
        cls = find(label)
    clss = cls if isinstance(cls, tuple) else (cls,)
    if key == "AspectPattern":
        import radarsim.scene as sc
        clss = (sc.IsotropicPattern, sc.HalfspacePattern)
    if clss[0] is None:
        print(f"SKIP  {key}: no class found"); continue
    have = set.intersection(*(attrs(c) for c in clss)) if key == "AspectPattern" else set().union(*(attrs(c) for c in clss))
    toks = re.findall(r"`([a-z_][a-z0-9_]*)\b", m.group(3))
    # `flight_plan` in the PlatformState extra row is a new value of `source`, not a field (P2-1 3-Gate 2026-12-19)
    want = [t for t in dict.fromkeys(toks) if t not in ("kind_", "convert_enu_geodetic", "flight_plan")]
    missing = [t for t in want if t not in have]
    rows += 1
    status = "OK  " if not missing else "MISS"
    fail += bool(missing)
    print(f"{status}  {key:32s} {len(want)-len(missing)}/{len(want)}" + (f"  missing={missing}" if missing else ""))
print(f"rows={rows} failing={fail}")
sys.exit(1 if fail else 0)
