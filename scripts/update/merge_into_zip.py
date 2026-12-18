#!/usr/bin/env python3
"""merge_into_zip.py — rakit zip JP-ID baru dari zip rilis sebelumnya + sumber Jitendex baru.

Cara kerja (tanpa perlu workdir 432k entri):
  - manifest lama memberi hash tiap entri sumber lama; base zip = hasil build versi lama.
  - iterasi entri di zip sumber BARU sesuai urutan banknya:
      * hash sumber tidak berubah  -> ambil entri built dari base zip (dicocokkan via
        kunci identitas (term, reading, seq)).
      * hash berubah / entri baru  -> ambil dari --built-dir (hasil scripts/pipeline/build_drafts.py,
        nama file: bank<b>_<i:04d>.json, isi [entry]).
  - meta kamus (index.json, styles.css, tag_bank_1.json) diambil dari repo ini;
    media (svg/font/gambar) diambil dari zip sumber baru.

Pakai:
  python3 scripts/update/merge_into_zip.py \
      --base-zip work/base/jitendex-jp-id.zip \
      --source-zip work/upstream/jitendex-baru.zip \
      --old-manifest upstream/manifest.jsonl.gz \
      --built-dir work/updates/<rev>/built \
      --out dist/jitendex-jp-id.zip
"""
import argparse
import collections
import gzip
import hashlib
import json
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MEDIA_PREFIX = ("images/", "fonts/", "gaiji/")
MEDIA_EXT = (".avif", ".svg", ".woff2", ".ttf", ".otf")


def ent_hash(e):
    return hashlib.sha1(json.dumps(e, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def load_manifest(path):
    op = gzip.open if path.endswith(".gz") else open
    rows = []
    with op(path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def bank_names(z):
    return sorted([n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)],
                  key=lambda n: int(re.search(r"\d+", n).group(0)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-zip", required=True)
    ap.add_argument("--source-zip", required=True)
    ap.add_argument("--old-manifest", required=True)
    ap.add_argument("--built-dir", default=None, help="hasil build entri changed/added (opsional bila tak ada perubahan)")
    ap.add_argument("--index", default=os.path.join(ROOT, "index.json"))
    ap.add_argument("--assets-dir", default=os.path.join(ROOT, "assets"))
    ap.add_argument("--out", default=os.path.join(ROOT, "dist", "jitendex-jp-id.zip"))
    a = ap.parse_args()

    old_rows = load_manifest(a.old_manifest)
    old_h = {r["h"] for r in old_rows}
    zb = zipfile.ZipFile(a.base_zip)
    zs = zipfile.ZipFile(a.source_zip)

    # map identitas -> antrean entri built lama
    base_entries = {}
    for bn in bank_names(zb):
        bno = int(re.search(r"\d+", bn).group(0))
        arr = json.loads(zb.read(bn))
        for i, e in enumerate(arr):
            base_entries[(bno, i)] = e
    pools = collections.defaultdict(collections.deque)
    for r in sorted(old_rows, key=lambda r: (r["b"], r["i"])):
        e = base_entries.get((r["b"], r["i"]))
        if e is not None:
            pools[(r["t"], r["r"], r["s"])].append(e)

    if a.built_dir and not os.path.isdir(a.built_dir) and old_h:
        print(f"ERROR: --built-dir tidak ada: {a.built_dir}", file=sys.stderr)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    counts = {}
    missing = []
    used_base = used_new = 0

    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as zo:
        zo.write(a.index, "index.json")
        for fn in ("styles.css", "tag_bank_1.json"):
            zo.write(os.path.join(a.assets_dir, fn), fn)
        for bn in bank_names(zs):
            bno = int(re.search(r"\d+", bn).group(0))
            src = json.loads(zs.read(bn))
            out = []
            for i, e in enumerate(src):
                t, r, s = e[0], e[1], e[6]
                if ent_hash(e) in old_h:
                    pool = pools.get((t, r, s))
                    if pool:
                        out.append(pool.popleft())
                        used_base += 1
                        continue
                p = None
                if a.built_dir:
                    p = os.path.join(a.built_dir, f"bank{bno}_{i:04d}.json")
                if p and os.path.exists(p):
                    arr = json.load(open(p, encoding="utf-8"))
                    out.append(arr[0] if isinstance(arr, list) and arr else arr)
                    used_new += 1
                else:
                    missing.append({"b": bno, "i": i, "term": t, "reading": r, "seq": s})
            zo.writestr(bn, json.dumps(out, ensure_ascii=False))
            counts[bn] = len(out)

        for n in zs.namelist():
            if n.startswith(MEDIA_PREFIX) or n.endswith(MEDIA_EXT):
                zo.writestr(n, zs.read(n))

    print(json.dumps({"out": a.out, "banks": len(counts), "entries": sum(counts.values()),
                      "from_base": used_base, "from_new": used_new, "missing": len(missing)},
                     ensure_ascii=False))
    if missing:
        print("ERROR: entri changed/added tanpa hasil build:", missing[:10], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
