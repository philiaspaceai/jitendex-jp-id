#!/usr/bin/env python3
"""merge_into_zip.py (v2, identity-safe + low-memory) — rakit zip JP-ID baru dari zip rilis lama + sumber baru.

Perubahan v2:
  - Pool entri base dibangun dari IDENTITAS ENTRI BASE SENDIRI (term, reading, seq), bukan dari
    asumsi urutan (b,i) == manifest lama (base zip diurut per bank berdasarkan seq).
  - Tidak memuat 432k entri base ke memori: hanya indeks identitas -> slot; bank base dibaca
    on-demand dgn cache kecil.
  - Setiap entri output diverifikasi identitasnya == slot sumber; mismatch = gagal.

Pakai (sama seperti v1):
  python3 scripts/update/merge_into_zip.py --base-zip work/base/jitendex-jp-id.zip \
      --source-zip work/upstream/jitendex-new.zip --old-manifest upstream/manifest.jsonl.gz \
      --built-dir work/updates/<rev>/built --out dist/jitendex-jp-id.zip
"""
import argparse, collections, gzip, hashlib, json, os, re, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MEDIA_PREFIX = ("images/", "fonts/", "gaiji/")
MEDIA_EXT = (".avif", ".svg", ".woff2", ".ttf", ".otf")


def ent_hash(e):
    return hashlib.sha1(json.dumps(e, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def bank_names(z):
    return sorted([n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)],
                  key=lambda n: int(re.search(r"\d+", n).group(0)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-zip", required=True)
    ap.add_argument("--source-zip", required=True)
    ap.add_argument("--old-manifest", required=True)
    ap.add_argument("--built-dir", default=None)
    ap.add_argument("--index", default=os.path.join(ROOT, "index.json"))
    ap.add_argument("--assets-dir", default=os.path.join(ROOT, "assets"))
    ap.add_argument("--out", default=os.path.join(ROOT, "dist", "jitendex-jp-id.zip"))
    ap.add_argument("--cache-banks", type=int, default=6)
    a = ap.parse_args()

    # old hashes (streaming)
    old_h = set()
    op = gzip.open if a.old_manifest.endswith(".gz") else open
    with op(a.old_manifest, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                old_h.add(json.loads(line)["h"])
    print(f"old hashes: {len(old_h)}", flush=True)

    zb = zipfile.ZipFile(a.base_zip)
    zs = zipfile.ZipFile(a.source_zip)

    # identity index base zip: (t,r,s) -> list of (bank, idx)
    base_idx = collections.defaultdict(list)
    nb = 0
    for bn in bank_names(zb):
        bno = int(re.search(r"\d+", bn).group(0))
        arr = json.loads(zb.read(bn))
        for i, e in enumerate(arr):
            base_idx[(e[0], e[1], e[6])].append((bno, i))
        nb += 1
        if nb % 40 == 0:
            print(f"  base index bank {nb}", flush=True)

    bank_cache = collections.OrderedDict()

    def base_entry(bno, i):
        if bno not in bank_cache:
            if len(bank_cache) >= a.cache_banks:
                bank_cache.popitem(last=False)
            bank_cache[bno] = json.loads(zb.read(f"term_bank_{bno}.json"))
        return bank_cache[bno][i]

    if a.built_dir and not os.path.isdir(a.built_dir) and old_h:
        print(f"ERROR: --built-dir tidak ada: {a.built_dir}", file=sys.stderr)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    counts = {}
    missing = []
    ident_bad = []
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
                sel = None
                if ent_hash(e) in old_h:
                    pool = base_idx.get((t, r, s))
                    if pool:
                        bb, bi = pool.pop(0)
                        sel = base_entry(bb, bi)
                        used_base += 1
                if sel is None:
                    p = None
                    if a.built_dir:
                        p = os.path.join(a.built_dir, f"bank{bno}_{i:04d}.json")
                    if p and os.path.exists(p):
                        arr = json.load(open(p, encoding="utf-8"))
                        sel = arr[0] if isinstance(arr, list) and arr else arr
                        used_new += 1
                    else:
                        missing.append({"b": bno, "i": i, "term": t, "reading": r, "seq": s})
                        out.append(e)
                        continue
                if (sel[0], sel[1], sel[6]) != (t, r, s):
                    ident_bad.append({"b": bno, "i": i, "want": [t, r, s],
                                      "got": [sel[0], sel[1], sel[6]]})
                out.append(sel)
            zo.writestr(bn, json.dumps(out, ensure_ascii=False))
            counts[bn] = len(out)
            if bno % 20 == 0:
                print(f"  merged bank {bno}...", flush=True)

        for n in zs.namelist():
            if n.startswith(MEDIA_PREFIX) or n.endswith(MEDIA_EXT):
                zo.writestr(n, zs.read(n))

    report = {"out": a.out, "banks": len(counts), "entries": sum(counts.values()),
              "from_base": used_base, "from_new": used_new, "missing": len(missing),
              "identity_mismatch": len(ident_bad)}
    print(json.dumps(report, ensure_ascii=False))
    if missing:
        print("ERROR: entri changed/added tanpa hasil build:", missing[:10], file=sys.stderr)
    if ident_bad:
        print("ERROR: identitas output != slot sumber:", ident_bad[:10], file=sys.stderr)
    return 1 if (missing or ident_bad) else 0


if __name__ == "__main__":
    sys.exit(main())
