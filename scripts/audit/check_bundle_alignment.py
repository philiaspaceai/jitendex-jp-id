#!/usr/bin/env python3
"""check_bundle_alignment.py — cek apakah bundle.en.entry_raw tiap slot == entri sumber
pada (bank,index) yang sama (deteksi bundle salah ambil untuk term/reading duplikat).

Output default: work/bundle_mismatch.json  ([[bank,idx], ...])

Jalankan:  python3 scripts/check_bundle_alignment.py
"""
import argparse
import glob
import json
import os
import re
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC_ZIP = os.path.join(BASE, "dictionaries", "jitendex.zip")


def load_src():
    z = zipfile.ZipFile(SRC_ZIP)
    names = sorted([n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)],
                   key=lambda n: int(re.search(r"\d+", n).group(0)))
    out = {}
    for bn in names:
        bno = int(re.search(r"\d+", bn).group(0))
        for i, e in enumerate(json.loads(z.read(bn))):
            out[(bno, i)] = (e[0], e[1], e[6])
    return out


SRC = load_src()


def work(paths):
    bad = []
    for p in paths:
        m = re.search(r"bank(\d+)/(\d+)_bundle\.json$", p)
        bank, idx = int(m.group(1)), int(m.group(2))
        try:
            b = json.load(open(p))
        except Exception:
            bad.append([bank, idx, "LOADERR"]); continue
        en = b.get("en")
        if not en:
            bad.append([bank, idx, "NO_EN"]); continue
        raw = en["entry_raw"]
        if SRC.get((bank, idx)) != (raw[0], raw[1], raw[6]):
            bad.append([bank, idx])
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", default=os.path.join(BASE, "work", "bundle_mismatch.json"))
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(BASE, "work", "fetch", "bank*", "*_bundle.json")))
    chunks = [files[i::8] for i in range(8)]
    allbad = []
    with ProcessPoolExecutor(max_workers=4) as pool:
        for r in pool.map(work, chunks):
            allbad.extend(r)
    json.dump(allbad, open(a.out, "w"))
    print(f"bundles: {len(files)}  mismatch: {len(allbad)}  -> {a.out}")


if __name__ == "__main__":
    main()
