#!/usr/bin/env python3
"""audit_examples.py — hitung kotak contoh yang belum punya terjemahan Indonesia.

Scan semua work/bank*/*_built.json: kotak data.content == "example-sentence",
cari span lang=id di example-sentence-b; kosong = perlu diisi.

Pakai: python3 scripts/audit_examples.py [--json work/audit_examples.json]
"""
import argparse
import collections
import glob
import json
import os
from concurrent.futures import ProcessPoolExecutor

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _boxes(n, out):
    if isinstance(n, dict):
        d = n.get("data")
        if isinstance(d, dict) and d.get("content") == "example-sentence":
            out.append(n)
            return out
        for v in n.values():
            _boxes(v, out)
    elif isinstance(n, list):
        for x in n:
            _boxes(x, out)
    return out


def _kids(node, name):
    c = node.get("content")
    if isinstance(c, dict):
        c = [c]
    res = []
    if isinstance(c, list):
        for ch in c:
            if isinstance(ch, dict) and isinstance(ch.get("data"), dict) and ch["data"].get("content") == name:
                res.append(ch)
    return res


def _lang_spans(n, lang, out):
    if isinstance(n, dict):
        if n.get("tag") == "span" and n.get("lang") == lang:
            out.append(n)
            return out
        for v in n.values():
            _lang_spans(v, lang, out)
    elif isinstance(n, list):
        for x in n:
            _lang_spans(x, lang, out)
    return out


def _text(span):
    c = span.get("content")
    if isinstance(c, str):
        return c
    parts = []

    def rec(x):
        if isinstance(x, str):
            parts.append(x)
        elif isinstance(x, list):
            for y in x:
                rec(y)
        elif isinstance(x, dict):
            if x.get("tag") in ("rt", "rp"):
                return
            rec(x.get("content"))
    rec(c)
    return "".join(parts)


def scan_chunk(paths):
    st = collections.Counter()
    affected = []
    for p in paths:
        for e in json.load(open(p, encoding="utf-8")):
            bx = _boxes(e[5], [])
            if not bx:
                continue
            st["entries_with_examples"] += 1 if bx else 0
            for b in bx:
                st["boxes"] += 1
                spans = []
                for bn in _kids(b, "example-sentence-b"):
                    _lang_spans(bn, "id", spans)
                txt = "".join(_text(s) for s in spans).strip()
                if not spans:
                    st["missing_span"] += 1
                    affected.append([p, e[0], e[1], (b.get("data") or {}).get("sentence-key", ""), "NO_SPAN"])
                elif not txt:
                    st["empty"] += 1
                    affected.append([p, e[0], e[1], (b.get("data") or {}).get("sentence-key", ""), "EMPTY"])
                else:
                    st["nonempty"] += 1
    return st, affected


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=os.path.join(BASE, "work", "audit_examples.json"))
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(BASE, "work", "bank*", "*_built.json")))
    chunks = [files[i::4] for i in range(4)]
    st = collections.Counter()
    affected = []
    with ProcessPoolExecutor(max_workers=4) as pool:
        for s, aff in pool.map(scan_chunk, chunks):
            st.update(s)
            affected.extend(aff)
    print(dict(st))
    print("affected_boxes:", len(affected))
    json.dump({"summary": dict(st), "affected": affected}, open(a.json, "w"), ensure_ascii=False)
    print("saved:", a.json)


if __name__ == "__main__":
    main()
