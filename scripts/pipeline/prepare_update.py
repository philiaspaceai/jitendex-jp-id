#!/usr/bin/env python3
"""prepare_update.py — dari diff upstream, siapkan tugas draft untuk entri changed/added.

Masukan : zip Jitendex baru + manifest upstream lama (upstream/manifest.jsonl.gz).
Keluaran : <out>/tasks.jsonl, <out>/bundles/bank<b>/<i:04d>_bundle.json,
           <out>/briefs/bank<b>_<i:04d>.txt, <out>/report.json

Prasyarat:
  - `dictionaries/jitendex.zip` tidak dipakai di sini; sumber diambil dari --new-zip.
  - Untuk bundle (teks 4 kamus monolingual) perlu `dictionaries/references/*.zip`
    (tidak didistribusikan repo; sediakan sendiri) + `dictionaries/jitendex.zip` agar
    `fetch_entry.py` bisa membangun index. Letakkan zip baru di path itu bila belum ada.

Pakai:
  python3 scripts/pipeline/prepare_update.py --new-zip work/upstream/jitendex-baru.zip \
      --old-manifest upstream/manifest.jsonl.gz --out work/updates/<rev>
"""
import argparse
import json
import os
import sys
import zipfile
import importlib.util


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PIPE = os.path.join(ROOT, "scripts", "pipeline")
UPD = os.path.join(ROOT, "scripts", "update")
sys.path.insert(0, PIPE)

import fetch_entry as FE  # noqa: E402
import chunk_brief as CB  # noqa: E402

U = _load("update_from_source", os.path.join(UPD, "update_from_source.py"))


def is_redirect(e):
    defs = e[5] if len(e) > 5 else None
    if isinstance(defs, list) and defs and isinstance(defs[0], dict):
        c = defs[0].get("content")
        return isinstance(c, dict) and (c.get("data") or {}).get("content") == "redirect-glossary"
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-zip", required=True)
    ap.add_argument("--old-manifest", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    old_rows = U.load_manifest(a.old_manifest)
    new_rows = U.manifest_from_zip(a.new_zip)
    d = U.diff(old_rows, new_rows)
    tasks = d["changed"] + d["added"]
    os.makedirs(a.out, exist_ok=True)
    zs = zipfile.ZipFile(a.new_zip)
    banks = {}
    counts = {"tasks": len(tasks), "redirect": 0, "draft": 0}
    with open(os.path.join(a.out, "tasks.jsonl"), "w", encoding="utf-8") as tf:
        for row in tasks:
            b, i = row["b"], row["i"]
            if b not in banks:
                banks[b] = json.loads(zs.read(f"term_bank_{b}.json"))
            e = banks[b][i]
            red = is_redirect(e)
            kind = "redirect" if red else "draft"
            counts[kind] += 1
            tf.write(json.dumps({"b": b, "i": i, "t": e[0], "r": e[1], "s": e[6], "kind": kind},
                                ensure_ascii=False) + "\n")
            # bundle: en dari slot sumber yang benar + refs 4 kamus via fetch()
            bundle = FE.fetch(e[0], e[1] or None)
            bundle["term"] = e[0]
            bundle["reading"] = e[1] or ""
            bundle["en"] = {"bank": f"term_bank_{b}.json", "entry_raw": e,
                            "summary": FE.extract_en_entry(e), "xref_pairs": FE.xref_gloss_map(e)}
            bd = os.path.join(a.out, "bundles", f"bank{b}")
            os.makedirs(bd, exist_ok=True)
            json.dump(bundle, open(os.path.join(bd, f"{i:04d}_bundle.json"), "w", encoding="utf-8"),
                      ensure_ascii=False)
    # tulis brief satu per satu (folder briefs)
    bdir = os.path.join(a.out, "briefs")
    os.makedirs(bdir, exist_ok=True)
    for row in tasks:
        b, i = row["b"], row["i"]
        p = os.path.join(a.out, "bundles", f"bank{b}", f"{i:04d}_bundle.json")
        bd = json.load(open(p, encoding="utf-8"))
        if is_redirect(bd["en"]["entry_raw"]):
            continue
        with open(os.path.join(bdir, f"bank{b}_{i:04d}.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(CB.brief_entry(i, bd["term"], bd.get("reading") or "", bd)))
    counts.update({"unchanged": d["unchanged"], "removed": len(d["removed"])})
    json.dump(counts, open(os.path.join(a.out, "report.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(counts, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
