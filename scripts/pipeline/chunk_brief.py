#!/usr/bin/env python3
"""chunk_brief.py — "briefing sheet" ringkas untuk 1 chunk (bank, chunk).

Ganti membaca 10 bundle satu per satu: SATU perintah ini mencetak semua info
yang dibutuhkan untuk menulis draft —
  - identitas entri + layout + status redirect (fast-lane)
  - kerangka EN (grup/pos/sense/gloss, forms, contoh dengan src, xref/antonim/note)
  - teks 4 kamus monolingual (head + isi), sudah ditata berdampingan
Juga ditulis ke work/briefs/bank<B>_chunk<CCC>.md.

Pakai: python3 scripts/chunk_brief.py <bank> <chunk> [--size 10]
"""
import argparse, json, os, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from fetch_entry import fetch  # noqa: E402

Z = os.path.join(BASE, "dictionaries", "jitendex.zip")
DICT_SRC = ("koujien", "oubunsha", "sanseido", "shinmeikai")
TEXT_CAP = 1200  # potong teks kamus per hit (char)


def _trim(t, n=TEXT_CAP):
    t = t or ""
    return t if len(t) <= n else t[:n] + " …(dipotong; buka bundle utk lengkap)"


def load_or_fetch(bank, i, term, reading):
    p = os.path.join(BASE, "work", "fetch", f"bank{bank}", f"{i:04d}_bundle.json")
    if os.path.exists(p):
        try:
            with open(p) as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            pass
    b = fetch(term, reading or None)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + f".tmp{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(b, f, ensure_ascii=False)
    os.replace(tmp, p)
    return b


def brief_entry(idx, term, reading, b):
    out = []
    en = b.get("en")
    s = (en or {}).get("summary") or {}
    refs = b.get("refs") or {}
    layout = s.get("layout") or "?"
    redirect = False
    raw = (en or {}).get("entry_raw") or []
    defs = raw[5] if len(raw) > 5 else None
    if isinstance(defs, list) and defs and isinstance(defs[0], dict):
        c = defs[0].get("content")
        redirect = isinstance(c, dict) and ((c.get("data") or {}).get("content") == "redirect-glossary")

    head = f"## {idx:04d}  {term}" + (f" ({reading})" if reading else "")
    if redirect:
        out.append(f"{head}  [REDIRECT — draft & built sudah otomatis; LEWATI]")
        out.append("")
        return out
    groups = s.get("groups") or []
    ng = len(groups)
    ns = sum(len(g.get("senses") or []) for g in groups)
    out.append(f"{head}  [layout {layout} | {ng} grup / {ns} sense]")

    forms = s.get("forms") or []
    if forms:
        out.append(f"  forms : " + ", ".join(forms))
    for gi, g in enumerate(groups, 1):
        posc = ", ".join(p.get("code", "?") for p in (g.get("pos") or []))
        posl = "; ".join(p.get("label", "?") for p in (g.get("pos") or []))
        out.append(f"  g{gi}  pos: {posc or '-'}" + (f"   ({posl})" if posl else ""))
        for sn in (g.get("senses") or []):
            n = sn.get("no", "?")
            gl = "; ".join((sn.get("glosses") or [])[:6])
            parts = [f"s{n}  kerangka EN: {gl or '-'}"]
            if sn.get("span_codes"):
                parts.append("span: " + ",".join(str(x) for x in sn["span_codes"]))
            exs = sn.get("examples") or []
            if exs:
                parts.append("contoh: " + " ; ".join(
                    f"[{e.get('src','')}] {(e.get('jp') or '')[:80]}" for e in exs[:4]))
            xr = sn.get("xrefs") or []
            if xr:
                parts.append("xref: " + ", ".join(
                    f"{x.get('term','')}({x.get('gloss','')})" if isinstance(x, dict) else str(x) for x in xr[:4]))
            an = sn.get("antonyms") or []
            if an:
                parts.append("ant: " + ", ".join(
                    f"{x.get('term','')}({x.get('gloss','')})" if isinstance(x, dict) else str(x) for x in an[:4]))
            nt = sn.get("notes") or []
            if nt:
                parts.append("note: " + " ; ".join(str(x)[:60] for x in nt[:3]))
            bx = sn.get("boxes") or []
            if bx:
                parts.append("box: " + json.dumps(bx, ensure_ascii=False)[:140])
            out.append("  | ".join(parts))

    out.append("  KAMUS (utamakan head == term; head lain = varian/homonim):")
    any_ref = False
    for src in DICT_SRC:
        hits = refs.get(src) or []
        if not hits:
            out.append(f"    {src:<10}: —kosong—")
            continue
        any_ref = True
        for h in hits[:4]:
            hd = h.get("head") or h.get("reading") or ""
            out.append(f"    {src:<10} [{hd}]: {_trim(h.get('flat',''))}")
    if not any_ref:
        out.append("    !! TANPA DASAR 4 KAMUS — rekonstruksi dari JMdict + pengetahuan; catat di summary.")
    if not en:
        out.append("  !! bundle.en KOSONG (entri tidak ditemukan di Jitendex) — periksa/re-fetch.")
    out.append("")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bank", type=int)
    ap.add_argument("chunk", type=int)
    ap.add_argument("--size", type=int, default=10)
    a = ap.parse_args()

    with zipfile.ZipFile(Z) as z:
        entries = json.loads(z.read(f"term_bank_{a.bank}.json"))
    start = a.chunk * a.size
    chunk = entries[start:start + a.size]
    if not chunk:
        print(f"chunk {a.chunk} kosong utk bank {a.bank}")
        return 1

    lines = [f"# BRIEF bank {a.bank} chunk {a.chunk} (entri {start:04d}-{start+len(chunk)-1:04d})",
             "# Sumber makna = 4 kamus di bawah; kerangka EN hanya PETA struktur (jangan diterjemahkan mentah).",
             ""]
    for k, e in enumerate(chunk):
        i = start + k
        term, reading = e[0], (e[1] if len(e) > 1 else None)
        b = load_or_fetch(a.bank, i, term, reading)
        lines.extend(brief_entry(i, term, reading, b))

    text = "\n".join(lines)
    outdir = os.path.join(BASE, "work", "briefs")
    os.makedirs(outdir, exist_ok=True)
    outfile = os.path.join(outdir, f"bank{a.bank}_chunk{a.chunk:03d}.md")
    with open(outfile, "w") as f:
        f.write(text)
    print(text)
    print(f"\n(brief tersimpan: {outfile}; {len(text)} char)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
