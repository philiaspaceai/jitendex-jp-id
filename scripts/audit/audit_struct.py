#!/usr/bin/env python3
"""audit_struct.py — GATE kelengkapan struktur JP-ID vs Jitendex sumber (bundle-aware).

Untuk tiap slot (bank, index):
  - ref = bundle.en.entry_raw bila bundle valid (selalu); dianggap "aligned" bila
    (term, reading, seq) sama dengan sumber pada slot itu.
  - entri "mismatch" (bundle salah ambil) dihitung terpisah — pembandingnya bundle-nya sendiri.
Keluaran: hitungan n_less / deficit per kategori (sense, glossary, xref, example-sentence,
forms, sense-note, lang-source, info-gloss, graphic, dialect-info, misc-info, field-info,
registered-trademark, redirect-glossary, antonym) + total deficit aligned.

Pakai:  python3 scripts/audit_struct.py [--json work/audit_struct.json]
"""
import argparse
import collections
import json
import os
import re
import zipfile
from concurrent.futures import ProcessPoolExecutor

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KEYS = ["sense", "glossary", "xref", "example-sentence", "forms", "sense-note", "lang-source",
        "info-gloss", "graphic", "dialect-info", "misc-info", "field-info",
        "registered-trademark", "redirect-glossary", "antonym"]
MISMATCH = {(r[0], r[1]) for r in json.load(open(os.path.join(BASE, "work", "bundle_mismatch.json")))}


def metrics(defs):
    c = collections.Counter()

    def w(n):
        if isinstance(n, dict):
            d = n.get("data")
            if isinstance(d, dict):
                v = d.get("content")
                if isinstance(v, str) and v in KEYS:
                    c[v] += 1
            for v in n.values():
                w(v)
        elif isinstance(n, list):
            for x in n:
                w(x)
    w(defs)
    return c


def slice_bank(bank):
    z = zipfile.ZipFile(os.path.join(BASE, "dictionaries", "jitendex.zip"))
    src = json.loads(z.read(f"term_bank_{bank}.json"))
    out = {"less": collections.Counter(), "def": collections.Counter(), "n": 0,
           "mism_n": 0, "mism_less": collections.Counter(), "mism_def": collections.Counter()}
    for i, e in enumerate(src):
        b = json.load(open(os.path.join(BASE, "work", f"bank{bank}", f"{i:04d}_built.json")))[0]
        bm = metrics(b[5])
        if (bank, i) in MISMATCH:
            out["mism_n"] += 1
            bb = json.load(open(os.path.join(BASE, "work", "fetch", f"bank{bank}", f"{i:04d}_bundle.json")))
            sm = metrics(bb["en"]["entry_raw"][5])
            for k in KEYS:
                s, t = sm.get(k, 0), bm.get(k, 0)
                if t < s:
                    out["mism_less"][k] += 1
                    out["mism_def"][k] += s - t
            continue
        out["n"] += 1
        sm = metrics(e[5])
        for k in KEYS:
            s, t = sm.get(k, 0), bm.get(k, 0)
            if t < s:
                out["less"][k] += 1
                out["def"][k] += s - t
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=os.path.join(BASE, "work", "audit_struct.json"))
    a = ap.parse_args()
    banks = list(range(1, 218))
    agg = {"less": collections.Counter(), "def": collections.Counter(),
           "mism_less": collections.Counter(), "mism_def": collections.Counter(), "n": 0, "mism_n": 0}
    with ProcessPoolExecutor(max_workers=4) as pool:
        for r in pool.map(slice_bank, banks):
            for k in ("less", "def", "mism_less", "mism_def"):
                agg[k].update(r[k])
            agg["n"] += r["n"]
            agg["mism_n"] += r["mism_n"]
    print("aligned:", agg["n"], "mismatch:", agg["mism_n"], "total:", agg["n"] + agg["mism_n"])
    print(f"{'metric':22s} {'n_less':>8s} {'deficit':>8s} | {'mism_n':>7s} {'mism_def':>8s}")
    for k in KEYS:
        print(f"{k:22s} {agg['less'][k]:8d} {agg['def'][k]:8d} | {agg['mism_less'][k]:7d} {agg['mism_def'][k]:8d}")
    tot = sum(agg["less"][k] for k in KEYS)
    print("sum entry-kategori defisit (aligned):", tot)
    out = {k: (dict(v) if isinstance(v, collections.Counter) else v) for k, v in agg.items()}
    out["total_def_categories"] = tot
    json.dump(out, open(a.json, "w"))
    print("saved:", a.json)


if __name__ == "__main__":
    main()
