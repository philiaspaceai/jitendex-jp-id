#!/usr/bin/env python3
"""
validate.py — validasi file term bank Yomitan v3 terhadap schema resmi Yomitan.

Pakai:
    .venv/bin/python scripts/validate.py work/built_smoke.json
    .venv/bin/python scripts/validate.py shards/*.json
"""
import argparse, glob, json, os, sys

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCHEMA = os.path.join(BASE, "schemas", "dictionary-term-bank-v3-schema.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    a = ap.parse_args()

    import fastjsonschema as fj
    validate = fj.compile(json.load(open(SCHEMA)))

    paths = []
    for pat in a.files:
        paths.extend(sorted(glob.glob(pat)))
    total = okc = 0
    bad = []
    for p in paths:
        bank = json.load(open(p))
        if not isinstance(bank, list):
            print(f"SKIP {p}: bukan list")
            continue
        for i, e in enumerate(bank):
            total += 1
            try:
                validate([e])
                okc += 1
            except fj.JsonSchemaException as ex:
                bad.append((p, i, str(ex)[:160]))
    print(f"validasi: {okc}/{total} entri OK")
    for p, i, msg in bad[:10]:
        print(f"  FAIL {p}[{i}]: {msg}")
    sys.exit(0 if not bad else 1)


if __name__ == "__main__":
    main()
