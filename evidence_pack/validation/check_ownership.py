"""Gate 2: every UF's Ownership in rd/uf.md equals the Verification Owner of its leaf in rd/if_decomposition.md.
Usage: check_ownership.py"""
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
norm = {"guard-rail + IF-chain": "guard-rail+chain", "guard-rail+chain": "guard-rail+chain",
        "UF-local": "UF-local", "IF-acceptance": "IF-acceptance"}
uf = {}
for b in re.split(r"\n(?=- UF-ID: )", (ROOT / "rd/uf.md").read_text(encoding="utf-8").replace("\r\n", "\n")):
    m = re.match(r"- UF-ID: (UF-\d\d-\d\d)", b)
    if m:
        uf[m.group(1)] = norm[re.search(r"Ownership: ([\w+-]+)", b).group(1)]
dec = {}
cur = None
for line in (ROOT / "rd/if_decomposition.md").read_text(encoding="utf-8").splitlines():
    m = re.search(r"[├└]── (UF-\d\d-\d\d):", line)
    if m:
        cur = m.group(1)
    m = re.search(r"Verification Owner: (guard-rail \+ IF-chain|guard-rail\+chain|UF-local|IF-acceptance)", line)
    if m and cur:
        dec.setdefault(cur, norm[m.group(1)])
bad = [(k, uf.get(k), dec.get(k)) for k in sorted(set(uf) | set(dec)) if uf.get(k) != dec.get(k)]
for b in bad:
    print("MISMATCH", *b)
print(f"uf.md {len(uf)} UF, if_decomposition {len(dec)} leaves, mismatches {len(bad)};", dict(Counter(uf.values())))
sys.exit(1 if bad else 0)
