"""Generate src/radarsim/evaluation/itu_tables_ref.py (IF-08, UF-08-50) from the ITU-R PDFs in reference/ITU-R.

Extraction path (P22-D8, IF-08 side): word boxes (pymupdf get_text("words")). Each table cell is the set of numeric
words on one text row (same baseline within 2 pt) whose x centre is nearest to a column header word (f0, a1 .. a6 /
b1 .. b6; j, aj, bj, cj, m, c). Words in one cell are joined in x order (the "1 780.000000" thousands space). This
path does not use line splitting, so an error of the chain generator (gen_itu_tables.py) shows as a mismatch.

Run: PYTHONIOENCODING=utf-8 python -P evidence_pack/p2_atmosphere/source_check/gen_itu_tables_ref.py"""
import hashlib
import pathlib
import re

import pymupdf

ROOT = pathlib.Path(__file__).resolve().parents[3]
REF = ROOT / "reference" / "ITU-R"
P676 = REF / "R-REC-P.676-13-202208-I!!PDF-E.pdf"
P838 = REF / "R-REC-P.838-3-200503-I!!PDF-E.pdf"
OUT = ROOT / "src" / "radarsim" / "evaluation" / "itu_tables_ref.py"
NUMW = re.compile(r"^[–-]?[0-9.]+$")


def rows_by_baseline(words, tol=2.0):
    rows = []
    for w in sorted(words, key=lambda w: (w[3], w[0])):
        if rows and abs(rows[-1][0] - w[3]) <= tol:
            rows[-1][1].append(w)
        else:
            rows.append([w[3], [w]])
    return rows


def cell_values(row_words, centres):
    """Assign numeric words to the nearest column centre; join words of one cell in x order."""
    cells = {k: [] for k in centres}
    for w in sorted(row_words, key=lambda w: w[0]):
        if not NUMW.match(w[4]):
            return None
        xc = 0.5 * (w[0] + w[2])
        k = min(centres, key=lambda c: abs(centres[c] - xc))
        cells[k].append(w[4])
    return {k: float("".join(v).replace("–", "-")) for k, v in cells.items() if v}


def p676_tables(doc):
    """Return {'a': rows, 'b': rows} with rows (f0, x1 .. x6) in document order."""
    out = {"a": [], "b": []}
    for pg in (9, 10, 11):
        words = doc[pg].get_text("words")
        rows = rows_by_baseline(words)
        active = None
        for _y, rw in rows:
            texts = [w[4] for w in rw]
            if "f0" in texts and ("a1" in texts or "b1" in texts):
                kind = "a" if "a1" in texts else "b"
                centres = {w[4]: 0.5 * (w[0] + w[2]) for w in rw}
                active = (kind, centres)
                continue
            if active is None:
                continue
            kind, centres = active
            vals = cell_values(rw, centres)
            if vals is None:
                active = None if any(t.startswith("TABLE") for t in texts) else active
                continue
            names = ["f0"] + [f"{kind}{i}" for i in range(1, 7)]
            if set(vals) == set(names):
                out[kind].append(tuple(vals[n] for n in names))
    return out


def p838_tables(doc):
    words = doc[1].get_text("words")
    rows = rows_by_baseline(words)
    tabs, cur, centres = {}, None, None
    for _y, rw in rows:
        texts = [w[4] for w in rw]
        if texts[:2] == ["Coefficients", "for"]:
            cur = {"kH": "KH", "kV": "KV", "\uf061H": "AH", "\uf061V": "AV"}[texts[2]]   # alpha = Symbol U+F061
            tabs[cur] = {"a": [], "b": [], "c": [], "m": None, "c0": None}
            centres = None
            continue
        if cur and texts and texts[0] == "j":
            centres = {"j": None}
            names = ["j", "a", "b", "c", "m", "c0"]
            centres = {n: 0.5 * (w[0] + w[2]) for n, w in zip(names, rw)}
            continue
        if cur and centres:
            vals = cell_values(rw, centres)
            if vals is None:
                continue
            t = tabs[cur]
            # m and c sit in a merged cell, vertically centred over the rows: take them from whichever row has them
            if "m" in vals or "c0" in vals:
                assert t["m"] is None and {"m", "c0"} <= set(vals), (cur, vals)
                t["m"], t["c0"] = vals["m"], vals["c0"]
            if "j" in vals:
                assert vals["j"] == len(t["a"]) + 1, (cur, vals)
                t["a"].append(vals["a"]); t["b"].append(vals["b"]); t["c"].append(vals["c"])
    return {k: {"a": tuple(v["a"]), "b": tuple(v["b"]), "c": tuple(v["c"]), "m": v["m"], "c0": v["c0"]}
            for k, v in tabs.items()}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    t676 = p676_tables(pymupdf.open(P676))
    oxy, wat = t676["a"], t676["b"]
    assert (len(oxy), len(wat)) == (44, 35) and wat[-1][0] == 1780.0, (len(oxy), len(wat))
    t838 = p838_tables(pymupdf.open(P838))
    assert [len(t838[k]["a"]) for k in ("KH", "KV", "AH", "AV")] == [4, 4, 5, 5]

    def fmt_rows(rows):
        return "\n".join("    (" + ", ".join(repr(v) for v in r) + ")," for r in rows)

    def fmt_tab(t):
        return ("{" + f"\"a\": {t['a']!r}, \"b\": {t['b']!r}, \"c\": {t['c']!r}, \"m\": {t['m']!r}, "
                f"\"c0\": {t['c0']!r}" + "}")

    src = f'''"""IF-08 copy of the ITU-R tables for the independent atmosphere reference (UF-08-50).

GENERATED by evidence_pack/p2_atmosphere/source_check/gen_itu_tables_ref.py from the ITU-R PDFs (do not edit):
  Rec. ITU-R P.676-13 (08/2022), Annex 1, Tables 1 and 2, pp. 8-10, sha256 {sha(P676)}
  Rec. ITU-R P.838-3 (03/2005), Tables 1-4, p. 2, sha256 {sha(P838)}
Extraction: word positions and column headers (IF-08 side of P22-D8), independent of the chain's line parser.
"""

OXYGEN = (
{fmt_rows(oxy)}
)

WATER = (
{fmt_rows(wat)}
)

KH = {fmt_tab(t838["KH"])}
KV = {fmt_tab(t838["KV"])}
AH = {fmt_tab(t838["AH"])}
AV = {fmt_tab(t838["AV"])}
'''
    OUT.write_text(src, encoding="utf-8")
    print("wrote", OUT, len(oxy), len(wat))


if __name__ == "__main__":
    main()
