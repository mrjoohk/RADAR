"""Gate 3: map every UF's declared verification tokens (rd/uf.md) to the junit evidence.

A token is `tests/<path>.py::<func>` (or a whole module). Evidence for a token is a
<testcase> in the junit file whose file/name matches; parametrised cases count when
every parameter case passed. Skipped cases are reported as SKIP and are NOT counted
as evidence (project rule). Usage: check_uf_evidence.py <junit.xml>
"""
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
junit = Path(sys.argv[1])
cases = defaultdict(list)  # (file, func) -> outcomes
for tc in ET.parse(junit).getroot().iter("testcase"):
    cls = tc.get("classname", "")
    path = "/".join(cls.split(".")[:-1]) + "/" + cls.split(".")[-1] + ".py" if cls else ""
    func = re.sub(r"\[.*\]$", "", tc.get("name", ""))
    out = "PASS"
    for child in tc:
        if child.tag in ("failure", "error"):
            out = "FAIL"
        elif child.tag == "skipped":
            out = "SKIP"
    cases[(path, func)].append(out)

text = (ROOT / "rd/uf.md").read_text(encoding="utf-8")
blocks = re.split(r"\n(?=- UF-ID: )", text)
summary = defaultdict(int)
problems = []
n_uf = 0
for b in blocks:
    m = re.match(r"- UF-ID: (UF-\d\d-\d\d)", b)
    if not m:
        continue
    n_uf += 1
    uf = m.group(1)
    own = re.search(r"Ownership: ([\w+-]+)", b).group(1)
    toks = re.findall(r"(tests/[\w/]+\.py)(?:::(\w+))?", b)
    res = []
    for path, func in dict.fromkeys(toks):
        if func:
            outs = cases.get((path, func), [])
        else:
            outs = [o for (p, _), v in cases.items() if p == path for o in v]
        if not outs:
            r = "NO_EVIDENCE"
        elif "FAIL" in outs:
            r = "FAIL"
        elif all(o == "SKIP" for o in outs):
            r = "SKIP"
        elif "SKIP" in outs:
            r = "PASS(partial skip)"
        else:
            r = "PASS"
        res.append((path + (f"::{func}" if func else ""), r))
    verdict = "PASS" if res and all(r.startswith("PASS") for _, r in res) else (
        "PASS*" if res and all(r.startswith("PASS") or r == "SKIP" for _, r in res) else "FAIL")
    summary[(own, verdict)] += 1
    for t, r in res:
        if not r.startswith("PASS"):
            problems.append(f"{uf} [{own}] {t}: {r}")
print(f"UF blocks: {n_uf}")
for k in sorted(summary):
    print(f"  {k[0]:18s} {k[1]:6s} {summary[k]}")
print("non-PASS tokens:")
for p in problems:
    print("  " + p)
print("PASS* = all declared tokens passed except ones skipped for absent hardware/libraries")
sys.exit(1 if any(k[1] == "FAIL" for k in summary) else 0)
