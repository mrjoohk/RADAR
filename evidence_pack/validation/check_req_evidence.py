"""Requirement acceptance evidence: map every REQ's declared test tokens (rd/requirements.md) to the junit
evidence. Same matching and SKIP rule as check_uf_evidence.py (skipped cases are not evidence).
Usage: check_req_evidence.py <junit.xml>"""
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
cases = defaultdict(list)
for tc in ET.parse(Path(sys.argv[1])).getroot().iter("testcase"):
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

text = (ROOT / "rd/requirements.md").read_text(encoding="utf-8").replace("\r\n", "\n")
fails = 0
for b in re.split(r"\n(?=### REQ-)", text):
    m = re.match(r"### (REQ-\d{3})", b)
    if not m:
        continue
    toks = list(dict.fromkeys(re.findall(r"(tests/[\w/]+\.py)(?:::(\w+))?", b)))
    res = []
    for path, func in toks:
        outs = cases.get((path, func), []) if func else [o for (p, _), v in cases.items() if p == path for o in v]
        r = ("NO_EVIDENCE" if not outs else "FAIL" if "FAIL" in outs else
             "SKIP" if all(o == "SKIP" for o in outs) else "PASS(partial skip)" if "SKIP" in outs else "PASS")
        res.append((path + (f"::{func}" if func else ""), r))
    ok = bool(res) and all(r == "PASS" for _, r in res)
    fails += not ok
    print(f"{m.group(1)} tokens {len(res):2d} -> {'PASS' if ok else 'NOT PASS'}")
    for t, r in res:
        if r != "PASS":
            print(f"    {t}: {r}")
print("PASS = every declared test token has junit evidence and none failed or was skipped")
sys.exit(1 if fails else 0)
