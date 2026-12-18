#!/usr/bin/env python3
"""validate_all.py — validasi skema Yomitan v3 untuk seluruh `work/bank*/*_built.json`.

Paralel (ProcessPoolExecutor). Dipakai terpisah dari build_final.py supaya zip bisa
di-rakit ulang cepat (`build_final.py --skip-validate`) tanpa mengulang validasi 432k
entri — hasil validasi tetap sah karena build hanya membaca file yang sama.

Jalankan dari venv proyek:
  .venv/bin/python -u scripts/validate_all.py --jobs 4
"""
import argparse
import glob
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCHEMA = os.path.join(BASE, "schemas", "dictionary-term-bank-v3-schema.json")


def _validate_chunk(arg):
    paths, schema_path = arg
    import fastjsonschema as fj
    vs = fj.compile(json.load(open(schema_path)))
    n = bad = 0
    examples = []
    for p in paths:
        arr = json.load(open(p))
        for e in arr:
            n += 1
            try:
                vs([e])
            except Exception as ex:  # noqa: BLE001
                bad += 1
                if len(examples) < 10:
                    examples.append((p, str(ex)[:200]))
    return n, bad, examples


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join(BASE, "work", "bank*", "*_built.json")))
    print(f"built files: {len(files)}", flush=True)
    t0 = time.time()
    chunks = [files[i::a.jobs] for i in range(a.jobs)]
    total = bad = 0
    exs = []
    with ProcessPoolExecutor(max_workers=a.jobs) as pool:
        for n, b, ex in pool.map(_validate_chunk, [(c, SCHEMA) for c in chunks]):
            total += n
            bad += b
            exs.extend(ex)
    print(f"validasi skema: {total - bad}/{total} OK, bad={bad} ({time.time() - t0:.0f}s)", flush=True)
    for e in exs[:10]:
        print("  FAIL", e, flush=True)
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
