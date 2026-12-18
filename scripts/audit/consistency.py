#!/usr/bin/env python3
"""
consistency.py — lint mutu entri JP-ID hasil build.

Pakai:
    .venv/bin/python scripts/consistency.py shards/*.json
    .venv/bin/python scripts/consistency.py shards/golden_掛ける.json --strict
"""
import argparse, glob, json, os, re, sys

# kata fungsi Inggris yang harus tidak muncul di teks Indonesia.
# Catatan: 'a', 'i', 'as', 'are', 'at', 'out' sengaja TIDAK dimasukkan — sering false positive
# (angka Romawi 'Perang Dunia I', 'AS'=Amerika Serikat, satuan luas 'are', simbol '@', istilah bisbol 'out', placeholder 'perusahaan A').
EN_STOP = set("""the an of to in on for with and or is was were be been being this that these those
it its by from into over under about after before between during through he she they we you his her
their our your my not no do does did done have has had will would shall should can could may might must
something someone thing things also only just more most very much many some any each every other another
such than then them him us up down off again once here there when where why how what which who whom
up about like get got make made take took see saw say said go went come came want need use used
computer analyzer dictionary language grammar english japanese""".split())

JP_RE = re.compile(r"[぀-ゟ゠-ヿ一-鿿㐀-䶿]")

def walk(node):
    yield node
    if isinstance(node, dict):
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)

def text_nodes(entry):
    """Ambil (kind, text) dari teks yang tampil ke pengguna."""
    out = []
    def rec(n, kind=None):
        if isinstance(n, str):
            if kind and n.strip():
                out.append((kind, n))
            return
        if isinstance(n, list):
            for x in n:
                rec(x, kind)
            return
        if isinstance(n, dict):
            d = n.get("data") or {}
            k = d.get("content") if isinstance(d, dict) else None
            cls = d.get("class") if isinstance(d, dict) else None
            kk = kind
            if k in ("glossary", "info-gloss-content", "sense-note-content", "xref-glossary",
                     "example-sentence-b"):
                kk = k
            if cls == "tag" and isinstance(k, str):
                kk = "tag"
            rec(n.get("content"), kk)
    defs = entry[5]
    rec(defs)
    return out

def check_entry(e):
    issues = []
    term = e[0]
    defs = e[5]
    if not defs or not isinstance(defs[0], dict) or defs[0].get("type") != "structured-content":
        issues.append("definitions[0] bukan structured-content")
        return issues
    nodes = list(walk(defs[0]))
    # entri redirect: aturan berbeda
    c0 = defs[0].get("content")
    if isinstance(c0, dict) and (c0.get("data") or {}).get("content") == "redirect-glossary":
        for d in defs:
            if isinstance(d, list) and len(d) == 2 and isinstance(d[1], list):
                for lab in d[1]:
                    if re.match(r"^redirected from", str(lab)):
                        issues.append("label redirect belum diterjemahkan")
        return issues
    # konsep box
    has_concept = any(isinstance(n, dict) and (n.get("data") or {}).get("content") == "info-gloss"
                      and "Konsep" in str(n) for n in nodes)
    if not has_concept:
        issues.append("kotak Konsep tidak ditemukan")
    # sense-groups (layout A: div.sense-group tunggal) + gloss
    sg = [n for n in nodes if isinstance(n, dict) and (n.get("data") or {}).get("content") in ("sense-groups", "sense-group")]
    if not sg:
        issues.append("sense-groups/sense-group tidak ditemukan")
    gloss_uls = [n for n in nodes if isinstance(n, dict) and (n.get("data") or {}).get("content") == "glossary"]
    n_gloss = sum(len(g.get("content", [])) for g in gloss_uls)
    if n_gloss == 0:
        issues.append("tidak ada gloss")
    # teks: panjang + bahasa
    for kind, t in text_nodes(e):
        if kind == "glossary":
            if len(t) > 90:
                issues.append(f"gloss terlalu panjang ({len(t)}): {t[:40]}…")
            low = f" {t.lower()} "
            bad = [w for w in EN_STOP if f" {w} " in low]
            if bad:
                issues.append(f"kata Inggris di gloss: {bad[:3]} di '{t[:50]}'")
            if not JP_RE.search(t) and re.match(r"^[a-zA-Z ,;()\-]+$", t) and " " in t:
                # teks murni latin — pastikan bukan kalimat Inggris
                pass
        elif kind == "info-gloss-content":
            if len(t) > 260:
                issues.append(f"konsep terlalu panjang ({len(t)})")
        elif kind == "example-sentence-b":
            low = f" {t.lower()} "
            bad = [w for w in EN_STOP if f" {w} " in low]
            if bad:
                issues.append(f"kata Inggris di terjemahan contoh: {bad[:3]} ({t[:40]})")
    # lang=en yang tersisa
    for n in nodes:
        if isinstance(n, dict) and n.get("lang") == "en":
            issues.append(f"node lang=en tersisa: {str(n.get('content'))[:40]}")
    return issues

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--strict", action="store_true", help="exit 1 bila ada isu")
    a = ap.parse_args()
    paths = []
    for pat in a.files:
        paths.extend(sorted(glob.glob(pat)))
    total = badn = 0
    for p in paths:
        bank = json.load(open(p))
        for i, e in enumerate(bank):
            total += 1
            issues = check_entry(e)
            if issues:
                badn += 1
                print(f"[{p} #{i}] {e[0]} ({e[1]})")
                for isu in issues[:8]:
                    print("   -", isu)
    print(f"\nlint: {total - badn}/{total} entri bersih, {badn} bermasalah")
    if a.strict and badn:
        sys.exit(1)

if __name__ == "__main__":
    main()
