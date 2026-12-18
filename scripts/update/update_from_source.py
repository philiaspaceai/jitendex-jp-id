#!/usr/bin/env python3
"""update_from_source.py — diff snapshot Jitendex lama vs zip Jitendex baru.

Masukan: manifest snapshot lama + zip baru (manifest baru dibuat di sini).
Keluaran (default work/updates/<rev>/):
  report.json     ringkasan hitungan (unchanged/changed/added/removed)
  changed.jsonl   {"b","i","t","r","s","old_b","old_i","old_h","h"}  → entri berubah (slot sama)
  added.jsonl     entri baru di sumber (belum ada di JP-ID)
  removed.jsonl   entri yang hilang dari sumber

Cara pakai (setelah Jitendex rilis baru):
  1. cp jitendex-baru.zip dictionaries/snapshots/jitendex-<rev>.zip
  2. python3 scripts/source_manifest.py dictionaries/snapshots/jitendex-<rev>.zip \
        -o dictionaries/snapshots/jitendex-<rev>.manifest.jsonl.gz \
        --meta dictionaries/snapshots/jitendex-<rev>.meta.json
  3. python3 scripts/update_from_source.py \
        --new-zip dictionaries/snapshots/jitendex-<rev>.zip \
        --old-manifest dictionaries/snapshots/jitendex-<rev_lama>.manifest.jsonl.gz \
        --out work/updates/<rev>
  4. Laporan menjadi daftar kerja pipeline perbaikan (translate/repair/rebuild).
"""
import argparse
import collections
import gzip
import json
import os
import re
import sys
import zipfile

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_manifest(path):
    op = gzip.open if path.endswith(".gz") else open
    rows = []
    with op(path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def manifest_from_zip(zip_path):
    """Manifest minimal langsung dari zip (hash per entri)."""
    import hashlib

    def h(e):
        return hashlib.sha1(json.dumps(e, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()

    z = zipfile.ZipFile(zip_path)
    names = sorted([n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)],
                   key=lambda n: int(re.search(r"\d+", n).group(0)))
    rows = []
    for bn in names:
        bno = int(re.search(r"\d+", bn).group(0))
        for i, e in enumerate(json.loads(z.read(bn))):
            rows.append({"b": bno, "i": i, "t": e[0], "r": e[1], "s": e[6], "h": h(e)})
    return rows


def diff(old_rows, new_rows):
    old_h = {r["h"] for r in old_rows}
    new_h = {r["h"] for r in new_rows}
    common = old_h & new_h
    old_g = collections.defaultdict(list)
    new_g = collections.defaultdict(list)
    for r in old_rows:
        if r["h"] not in common:
            old_g[(r["t"], r["r"], r["s"])].append(r)
    for r in new_rows:
        if r["h"] not in common:
            new_g[(r["t"], r["r"], r["s"])].append(r)
    changed, added, removed = [], [], []
    for k in set(old_g) | set(new_g):
        olds = sorted(old_g.get(k, []), key=lambda r: r["i"])
        news = sorted(new_g.get(k, []), key=lambda r: r["i"])
        for o, n in zip(olds, news):
            changed.append({"b": n["b"], "i": n["i"], "t": n["t"], "r": n["r"], "s": n["s"],
                            "old_b": o["b"], "old_i": o["i"], "old_h": o["h"], "h": n["h"]})
        if len(olds) > len(news):
            removed.extend(olds[len(news):])
        elif len(news) > len(olds):
            added.extend(news[len(olds):])
    return {"unchanged": len(common), "changed": changed, "added": added, "removed": removed}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-zip", required=True)
    ap.add_argument("--old-manifest", required=True, help="manifest jsonl(.gz) snapshot lama")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    old_rows = load_manifest(a.old_manifest)
    new_rows = manifest_from_zip(a.new_zip)
    d = diff(old_rows, new_rows)

    out = a.out or os.path.join(BASE, "work", "updates", "latest")
    os.makedirs(out, exist_ok=True)
    report = {"new_zip": a.new_zip, "old_manifest": a.old_manifest,
              "old_entries": len(old_rows), "new_entries": len(new_rows),
              "unchanged": d["unchanged"],
              "changed_n": len(d["changed"]), "added_n": len(d["added"]), "removed_n": len(d["removed"])}
    json.dump(report, open(os.path.join(out, "report.json"), "w"), ensure_ascii=False, indent=1)
    for name, rows in (("changed", d["changed"]), ("added", d["added"]), ("removed", d["removed"])):
        with open(os.path.join(out, f"{name}.jsonl"), "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
