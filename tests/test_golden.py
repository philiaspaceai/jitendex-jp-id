#!/usr/bin/env python3
"""Smoke test: cek beberapa entri penting ada dan kotak contohnya ber-terjemahan.

Pakai: python3 tests/test_golden.py --zip dist/jitendex-jp-id.zip
"""
import argparse, json, os, sys, zipfile, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default=os.path.join(ROOT, "dist", "jitendex-jp-id.zip"))
    a = ap.parse_args()
    golden = json.load(open(os.path.join(ROOT, "golden", "entries.json")))
    z = zipfile.ZipFile(a.zip)
    banks = sorted([n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)],
                   key=lambda n: int(re.search(r"\d+", n).group(0)))
    found = {}
    for bn in banks:
        for e in json.loads(z.read(bn)):
            for g in golden:
                if e[0] == g["term"] and e[1] == g["reading"] and e[0] not in found:
                    s = json.dumps(e[5], ensure_ascii=False)
                    found[e[0]] = {"examples": s.count('"content": "example-sentence-b"'),
                                   "lang_id": s.count('"lang": "id"')}
    bad = 0
    for g in golden:
        f = found.get(g["term"])
        ok = bool(f) and f["examples"] >= g.get("min_examples", 1) and f["lang_id"] >= g.get("min_examples", 1)
        print(("OK " if ok else "FAIL "), g["term"], g["reading"], f)
        bad += 0 if ok else 1
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
