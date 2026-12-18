#!/usr/bin/env python3
"""source_manifest.py — buat manifest identitas stabil untuk satu snapshot Jitendex.

Manifest = JSONL (gzip) satu baris per entri sumber:
  {"b": bank, "i": index, "t": term, "r": reading, "s": seq, "h": sha1(entry_json)}

`h` = sha1 dari json.dumps(entry, ensure_ascii=False) — content hash stabil.
Identitas stabil untuk diff antar revisi: (t, r, s) + h (lihat update_from_source.py).

Pakai:
  python3 scripts/source_manifest.py dictionaries/jitendex.zip -o dictionaries/snapshots/<name>.manifest.jsonl.gz
  python3 scripts/source_manifest.py dictionaries/jitendex.zip --meta dictionaries/snapshots/<name>.meta.json
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import sys
import time
import zipfile

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def zip_banks(z):
    names = [n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)]
    return sorted(names, key=lambda n: int(re.search(r"\d+", n).group(0)))


def entry_hash(e):
    s = json.dumps(e, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def build_manifest(zip_path):
    z = zipfile.ZipFile(zip_path)
    rows = []
    for bn in zip_banks(z):
        bno = int(re.search(r"\d+", bn).group(0))
        for i, e in enumerate(json.loads(z.read(bn))):
            rows.append({"b": bno, "i": i, "t": e[0], "r": e[1], "s": e[6], "h": entry_hash(e)})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--meta", default=None)
    a = ap.parse_args()
    rows = build_manifest(a.zip)
    out = a.out or (os.path.splitext(a.zip)[0] + ".manifest.jsonl.gz")
    with gzip.open(out, "wt", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"manifest: {out} ({len(rows)} entri)")
    if a.meta:
        z = zipfile.ZipFile(a.zip)
        idx = {}
        try:
            idx = json.loads(z.read("index.json"))
        except Exception:
            pass
        meta = {
            "zip": os.path.basename(a.zip),
            "sha256": hashlib.sha256(open(a.zip, "rb").read()).hexdigest(),
            "size_bytes": os.path.getsize(a.zip),
            "revision": idx.get("revision") or idx.get("version") or "unknown",
            "title": idx.get("title"),
            "entries": len(rows),
            "banks": len(zip_banks(z)),
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        json.dump(meta, open(a.meta, "w"), ensure_ascii=False, indent=1)
        print(f"meta: {a.meta} rev={meta['revision']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
