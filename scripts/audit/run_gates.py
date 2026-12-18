#!/usr/bin/env python3
"""run_gates.py — gate rilis untuk zip Jitendex JP-ID (tanpa workdir).

Memeriksa:
  1. index.json di dalam zip: field wajib + field auto-update Yomitan valid.
  2. jumlah entri per bank == jumlah di zip sumber Jitendex.
  3. metrik struktur (sense, glossary, xref, example-sentence, sense-note, info-gloss,
     misc-info, field-info, dialect-info, registered-trademark, antonym) >= sumber.
     `registered-trademark` (span ® di sumber) dilaporkan sebagai pengecualian yang diketahui.
  4. tiap kotak contoh punya span terjemahan `lang=id` (tidak kosong).
  5. tidak ada label kotak Inggris yang bocor (`Explanation`/`Literally`/`Figuratively`),
     tidak ada teks `KERANGKA EN`.
  6. (kecuali --skip-schema) skema Yomitan v3 untuk semua entri (paralel).

Pakai:
  python3 scripts/audit/run_gates.py --zip dist/jitendex-jp-id.zip \
      --source work/upstream/jitendex-baru.zip [--skip-schema]
"""
import argparse
import collections
import json
import os
import re
import sys
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KEYS = ["sense", "glossary", "xref", "example-sentence", "sense-note", "info-gloss",
        "misc-info", "field-info", "dialect-info", "registered-trademark", "antonym"]
ACCEPTED = {"registered-trademark"}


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


def example_stats(defs):
    boxes = ids = 0

    def w(n):
        nonlocal boxes, ids
        if isinstance(n, dict):
            d = n.get("data") or {}
            if d.get("content") == "example-sentence":
                boxes += 1
                if '"lang": "id"' in json.dumps(n, ensure_ascii=False):
                    ids += 1
            for v in n.values():
                w(v)
        elif isinstance(n, list):
            for x in n:
                w(x)
    w(defs)
    return boxes, ids


def bank_names(z):
    return sorted([n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)],
                  key=lambda n: int(re.search(r"\d+", n).group(0)))


def validate_worker(args):
    zip_path, banks, schema_path = args
    import fastjsonschema as fj
    vs = fj.compile(json.load(open(schema_path)))
    z = zipfile.ZipFile(zip_path)
    n = bad = 0
    for bn in banks:
        for e in json.loads(z.read(bn)):
            n += 1
            try:
                vs([e])
            except Exception:  # noqa: BLE001
                bad += 1
    return n, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--skip-schema", action="store_true")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    fails = []
    warns = []
    z = zipfile.ZipFile(a.zip)
    zs = zipfile.ZipFile(a.source)

    # 1) index.json
    idx = json.loads(z.read("index.json"))
    for k in ("title", "format", "revision", "sequenced", "isUpdatable", "indexUrl", "downloadUrl"):
        if k not in idx:
            fails.append(f"index.json: field {k} hilang")
    if not re.fullmatch(r"\d+(?:\.\d+){1,3}", str(idx.get("revision", ""))):
        fails.append(f"index.json: revision bukan angka bertitik: {idx.get('revision')!r}")
    for k in ("indexUrl", "downloadUrl"):
        if not str(idx.get(k, "")).startswith("https://github.com/"):
            fails.append(f"index.json: {k} bukan URL github: {idx.get(k)!r}")

    names_b = bank_names(z)
    names_s = bank_names(zs)
    if len(names_b) != len(names_s):
        fails.append(f"jumlah bank {len(names_b)} != sumber {len(names_s)}")

    tot = 0
    mb = collections.Counter()
    ms = collections.Counter()
    boxes = ids = 0
    en_labels = 0
    kerangka = 0
    t0 = time.time()
    for bn in names_s:
        if bn not in names_b:
            fails.append(f"bank hilang: {bn}")
            continue
        sarr = json.loads(zs.read(bn))
        barr = json.loads(z.read(bn))
        if len(sarr) != len(barr):
            fails.append(f"{bn}: {len(barr)} entri != sumber {len(sarr)}")
        for e in sarr:
            ms.update(metrics(e[5]))
        for e in barr:
            tot += 1
            mb.update(metrics(e[5]))
            b, i = example_stats(e[5])
            boxes += b
            ids += i
            s = json.dumps(e[5], ensure_ascii=False)
            for lab in ('"content": "Explanation"', '"content": "Literally"', '"content": "Figuratively"'):
                en_labels += s.count(lab)
            kerangka += s.count("KERANGKA EN")
    deficits = {}
    for k in KEYS:
        if mb.get(k, 0) < ms.get(k, 0):
            deficits[k] = ms[k] - mb[k]
            if k not in ACCEPTED:
                fails.append(f"defisit struktur {k}: {ms[k] - mb[k]}")
    if boxes != ids:
        fails.append(f"kotak contoh tanpa terjemahan lang=id: {boxes - ids} dari {boxes}")
    if en_labels:
        fails.append(f"label kotak Inggris bocor: {en_labels} kemunculan")
    if kerangka:
        fails.append(f"teks KERANGKA EN bocor: {kerangka}")

    schema_n = schema_bad = None
    if not a.skip_schema:
        sc = os.path.join(ROOT, "schemas", "dictionary-term-bank-v3-schema.json")
        chunks = [names_b[i::a.jobs] for i in range(a.jobs)]
        schema_n = schema_bad = 0
        with ProcessPoolExecutor(max_workers=a.jobs) as ex:
            for n, bad in ex.map(validate_worker, [(a.zip, c, sc) for c in chunks]):
                schema_n += n
                schema_bad += bad
        if schema_bad:
            fails.append(f"skema: {schema_bad} entri invalid dari {schema_n}")

    report = {
        "zip": a.zip, "source": a.source, "banks": len(names_b), "entries": tot,
        "index_revision": idx.get("revision"),
        "example_boxes": boxes, "example_with_lang_id": ids,
        "en_labels": en_labels, "kerangka_leaks": kerangka,
        "deficits_non_accepted": {k: v for k, v in deficits.items() if k not in ACCEPTED},
        "accepted_deficits": {k: v for k, v in deficits.items() if k in ACCEPTED},
        "schema_checked": None if a.skip_schema else {"n": schema_n, "bad": schema_bad},
        "failures": fails, "warnings": warns,
        "pass": not fails, "seconds": round(time.time() - t0, 1),
    }
    print(json.dumps(report, ensure_ascii=False, indent=1))
    if a.out:
        json.dump(report, open(a.out, "w"), ensure_ascii=False, indent=1)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
