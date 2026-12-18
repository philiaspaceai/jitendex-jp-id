#!/usr/bin/env python3
"""
fetch_entry.py — Ambil 1 entri dari Jitendex (EN) + 4 kamus monolingual (JP),
lalu bungkus jadi 1 bundle JSON untuk drafter (LLM).

Pemakaian:
    python3 scripts/fetch_entry.py 掛ける
    python3 scripts/fetch_entry.py 掛ける --reading かける --out work/bundle_kakeru.json

Desain:
- Index term->lokasi dibangun sekali per sumber (cache di work/idx_<src>.json).
- Bundle berisi:
    en : entri Jitendex lengkap (raw) + ringkasan per-sense utk drafter
    refs: teks datar per kamus (koujien/oubunsha/sanseido/shinmeikai)
"""
import json, os, re, sys, zipfile, time, argparse
import unicodedata

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DICT_DIR = os.path.join(BASE, "dictionaries")
WORK = os.path.join(BASE, "work")
os.makedirs(WORK, exist_ok=True)

SOURCES = {
    "jitendex": os.path.join(DICT_DIR, "jitendex.zip"),
    "koujien": os.path.join(DICT_DIR, "references", "koujien.zip"),
    "oubunsha": os.path.join(DICT_DIR, "references", "oubunsha.zip"),
    "sanseido": os.path.join(DICT_DIR, "references", "sanseido.zip"),
    "shinmeikai": os.path.join(DICT_DIR, "references", "shinmeikai.zip"),
}

# ---------------------------------------------------------------- flatten ---

def flatten(node, seen_ruby=False):
    """Structured content -> teks datar yang enak dibaca LLM."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, (int, float)):
        return str(node)
    if isinstance(node, list):
        return "".join(flatten(x) for x in node)
    if isinstance(node, dict):
        tag = node.get("tag")
        if tag == "rt":
            return ""  # furigana parent, dibuang
        if tag == "ruby":
            return flatten(node.get("content"))
        content = node.get("content", "")
        txt = flatten(content)
        if tag == "div":
            return "\n" + txt
        if tag == "li":
            return "\n- " + txt
        if tag == "br":
            return "\n"
        return txt
    return ""


def clean(text):
    if not isinstance(text, str):
        text = str(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def as_list(x):
    """Structured content: 'content' bisa list, dict tunggal, string, atau None."""
    if x is None:
        return []
    if isinstance(x, list):
        return x
    return [x]


# ------------------------------------------------------------ annotation ----

def annotations(node):
    """Kumpulkan semua nilai data.content yang muncul (utk audit)."""
    out = set()
    if isinstance(node, dict):
        d = node.get("data") or {}
        if isinstance(d, dict):
            c = d.get("content")
            if isinstance(c, str):
                out.add(c)
        for v in node.values():
            out |= annotations(v)
    elif isinstance(node, list):
        for v in node:
            out |= annotations(v)
    return out


# --------------------------------------------------------------- indexing ---

def bank_names(z):
    return sorted(
        [n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)],
        key=lambda n: int(re.search(r"(\d+)", n).group(1)),
    )


def build_index(src, path, with_readings=False):
    """Indeks headword -> locs. with_readings: juga indeks field bacaan (bantu
    entri katakana/varian ejaan yang headword kamusnya kanji). Tulis atomik."""
    idx_path = os.path.join(WORK, f"idx2_{src}{'_r' if with_readings else ''}.json")
    mem = _IDX_CACHE.get(idx_path)
    if mem is not None:
        return mem  # cache memori: hindari load ulang dari disk per entri (10x speedup)
    if os.path.exists(idx_path):
        try:
            with open(idx_path) as f:
                idx = json.load(f)
            _IDX_CACHE[idx_path] = idx
            return idx
        except (json.JSONDecodeError, OSError):
            pass  # cache korup/separuh tulis -> bangun ulang
    t0 = time.time()
    z = zipfile.ZipFile(path)
    idx = {}
    for bi, bn in enumerate(bank_names(z)):
        for ei, e in enumerate(json.loads(z.read(bn))):
            keys = [e[0]]
            if with_readings and len(e) > 1 and e[1] and e[1] != e[0]:
                keys.append(e[1])
            for k in keys:
                idx.setdefault(k, []).append([bi, ei, e[0]])
    tmp = idx_path + f".tmp{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(idx, f, ensure_ascii=False)
    os.replace(tmp, idx_path)
    print(f"  [index] {src}{'/readings' if with_readings else ''}: {len(idx)} kunci ({time.time()-t0:.0f}s)",
          file=sys.stderr)
    _IDX_CACHE[idx_path] = idx
    return idx


_ZIP_CACHE = {}
_BANK_CACHE = {}
_BNS_CACHE = {}
_IDX_CACHE = {}


def _zip_for(path):
    z = _ZIP_CACHE.get(path)
    if z is None:
        z = zipfile.ZipFile(path)
        _ZIP_CACHE[path] = z
    return z


def load_entry(src, path, loc):
    z = _zip_for(path)
    bns = _BNS_CACHE.get(path)
    if bns is None:
        bns = bank_names(z)
        _BNS_CACHE[path] = bns
    key = (path, loc[0])
    bank = _BANK_CACHE.get(key)
    if bank is None:
        bank = json.loads(z.read(bns[loc[0]]))
        _BANK_CACHE[key] = bank
    return bank[loc[1]], bns[loc[0]]


# ---------------------------------------------------- extract dari Jitendex --

def find_node(node, pred):
    if isinstance(node, dict):
        if pred(node):
            return node
        for v in node.values():
            r = find_node(v, pred)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = find_node(v, pred)
            if r is not None:
                return r
    return None


def extract_xref_box(box):
    """box = div.extra-box[content=xref]; ambil pasangan (a, xref-glossary)."""
    pairs = []
    for xn in as_list(box.get("content")):
        if isinstance(xn, dict) and (xn.get("data") or {}).get("content") == "xref-content":
            cur = None
            for ch in as_list(xn.get("content")):
                if not isinstance(ch, dict):
                    continue
                dc = (ch.get("data") or {}).get("content")
                if ch.get("tag") == "a":
                    cur = {"term": clean(flatten(ch.get("content"))), "href": ch.get("href"), "gloss": ""}
                    pairs.append(cur)
                elif cur is not None and dc == "xref-glossary":
                    cur["gloss"] = clean(flatten(ch.get("content")))
    return pairs


def extract_sense(box_wrapper, sense):
    """box_wrapper: elemen dalam extra-info (mungkin dibungkus dict 'content')."""
    box = box_wrapper
    if isinstance(box, dict) and isinstance(box.get("content"), dict):
        box = box["content"]
    if not isinstance(box, dict):
        return
    bd = box.get("data") or {}
    bc = bd.get("content")
    if bc == "example-sentence":
        ex = {"key": bd.get("sentence-key"), "src": bd.get("source"), "jp": "", "en": ""}
        for part in box.get("content", []):
            if not isinstance(part, dict):
                continue
            pc = (part.get("data") or {}).get("content")
            if pc == "example-sentence-a":
                ex["jp"] = clean(flatten(part.get("content")))
            elif pc == "example-sentence-b":
                txt = clean(flatten(part.get("content")))
                ex["en"] = re.sub(r"\[\d+\]\s*$", "", txt).strip()
        sense["examples"].append(ex)
    elif bc == "xref":
        sense["xrefs"].extend(extract_xref_box(box))
    elif bc == "sense-note":
        for part in box.get("content", []):
            if isinstance(part, dict) and (part.get("data") or {}).get("content") == "sense-note-content":
                sense["notes"].append(clean(flatten(part.get("content"))))


def _box_kind(node):
    d = node.get("data") if isinstance(node, dict) else None
    return d.get("content") if isinstance(d, dict) else None


def _handle_box(node, sense, examples_all):
    """Tangani satu kotak (example/xref/sense-note) & lampirkan ke sense aktif."""
    kind = _box_kind(node)
    if kind == "example-sentence":
        ex = {"key": (node.get("data") or {}).get("sentence-key"),
              "src": (node.get("data") or {}).get("source"), "jp": "", "en": ""}
        for part in as_list(node.get("content")):
            if not isinstance(part, dict):
                continue
            pc = _box_kind(part)
            if pc == "example-sentence-a":
                ex["jp"] = clean(flatten(part.get("content")))
            elif pc == "example-sentence-b":
                txt = clean(flatten(part.get("content")))
                ex["en"] = re.sub(r"\[\d+\]\s*$", "", txt).strip()
        examples_all.append(ex)
        if sense is not None:
            sense["examples"].append(ex)
    elif kind == "xref":
        if sense is not None:
            sense["xrefs"].extend(extract_xref_box(node))
    elif kind == "sense-note":
        note = ""
        for part in as_list(node.get("content")):
            if isinstance(part, dict) and _box_kind(part) == "sense-note-content":
                note = clean(flatten(part.get("content")))
        if sense is not None and note:
            sense["notes"].append(note)


def _deep_boxes(node, sense, examples_all):
    """Cari semua kotak contoh/xref/catatan di dalam subtree & lampirkan."""
    if isinstance(node, dict):
        if _box_kind(node) in ("example-sentence", "xref", "sense-note"):
            _handle_box(node, sense, examples_all)
            # tetap telusuri isi (contoh bisa memuat keyword spans; tidak ada kotak bersarang normal)
        for v in node.values():
            _deep_boxes(v, sense, examples_all)
    elif isinstance(node, list):
        for v in node:
            _deep_boxes(v, sense, examples_all)


def _collect_box_kinds(node, out):
    """Flatten wrapper berlapis -> daftar (kind, node)."""
    if isinstance(node, dict):
        k = (node.get("data") or {}).get("content")
        if k:
            out.append((k, node))
            return
        for ch in as_list(node.get("content")):
            _collect_box_kinds(ch, out)


def _walk_nodes(n):
    yield n
    if isinstance(n, dict):
        for v in n.values():
            yield from _walk_nodes(v)
    elif isinstance(n, list):
        for v in n:
            yield from _walk_nodes(v)


def extract_en_entry(entry):
    """Ringkas entri Jitendex utk drafter.

    Mendukung semua varian layout (A: div.sense-group 1-sense, B: grup 1-sense
    ber-nomor, C: ol>li ber-nomor) + redirect + extra-info bersarang.
    Per sense dihasilkan: glosses, notes, examples, xrefs, span_codes
    (kode span level-sense), boxes (jenis kotak lain: lang-source/graphic/
    info-gloss/antonim), antonyms [{term, gloss}].
    """
    defs = entry[5]
    root = None
    for d in defs:
        if isinstance(d, dict) and d.get("type") == "structured-content":
            root = d
            break
    groups = []
    examples_all = []
    forms = None
    layout = None
    if root:
        gul = find_node(root, lambda n: n.get("tag") == "ul" and (n.get("data") or {}).get("content") == "sense-groups")
        if gul is not None:
            lis = [x for x in as_list(gul.get("content")) if isinstance(x, dict)]
            layout = "C"
        else:
            lis = [x for x in as_list(root.get("content")) if isinstance(x, dict)
                   and (x.get("data") or {}).get("content") == "sense-group"]
            layout = "A" if lis else None
        # forms: div sibling (A) atau li.forms (B/C)
        cands = [x for x in as_list(root.get("content"))] + [x for x in as_list((gul or {}).get("content"))]
        for cand in cands:
            if isinstance(cand, dict) and (cand.get("data") or {}).get("content") == "forms":
                ul = find_node(cand, lambda n: n.get("tag") == "ul")
                if ul:
                    forms = [clean(flatten(x)).lstrip("- ").strip() for x in as_list(ul.get("content"))]
        for li in lis:
            lc = (li.get("data") or {}).get("content")
            if lc != "sense-group":
                continue
            g = {"pos": [], "senses": [], "mode": None}
            ol = None
            div_sense = None
            for ch in as_list(li.get("content")):
                if not isinstance(ch, dict):
                    continue
                dc = (ch.get("data") or {}).get("content")
                if ch.get("tag") == "span" and dc in ("part-of-speech-info", "misc-info", "field-info", "dialect-info"):
                    g["pos"].append({
                        "code": (ch.get("data") or {}).get("code"),
                        "label": clean(flatten(ch.get("content"))),
                        "title": ch.get("title"),
                    })
                elif ch.get("tag") == "ol":
                    ol = ch
                elif dc == "sense":
                    div_sense = ch
            number_on_group = bool((li.get("style") or {}).get("listStyleType"))
            if ol is not None:
                g["mode"] = "ol"
                sense_nodes = as_list(ol.get("content"))
            elif div_sense is not None:
                g["mode"] = "div"
                sense_nodes = [div_sense]
            else:
                g["mode"] = None
                sense_nodes = []
            g["number_pos"] = "group" if number_on_group else ("sense" if ol is not None else None)
            for si, sli in enumerate(sense_nodes, 1):
                sense = {"no": si, "glosses": [], "notes": [], "examples": [], "xrefs": [],
                         "span_codes": [], "boxes": [], "antonyms": []}
                if isinstance(sli, str):
                    txt = clean(sli).lstrip("- ").strip()
                    if txt:
                        sense["glosses"].append(txt)
                    g["senses"].append(sense)
                    continue
                if not isinstance(sli, dict):
                    continue
                for ch in as_list(sli.get("content")):
                    if isinstance(ch, dict) and ch.get("tag") == "span":
                        code = (ch.get("data") or {}).get("code")
                        if code:
                            sense["span_codes"].append(code)
                for ch in as_list(sli.get("content")):
                    if isinstance(ch, str):
                        txt = clean(ch).lstrip("- ").strip()
                        if txt:
                            sense["glosses"].append(txt)
                        continue
                    if not isinstance(ch, dict):
                        continue
                    dc = (ch.get("data") or {}).get("content")
                    if ch.get("tag") == "ul" and dc == "glossary":
                        for gli in as_list(ch.get("content")):
                            gtxt = clean(flatten(gli)).lstrip("- ").strip()
                            sense["glosses"].append(gtxt)
                    elif dc == "extra-info":
                        _deep_boxes(ch, sense, examples_all)
                        for wrap in as_list(ch.get("content")):
                            pairs = []
                            _collect_box_kinds(wrap, pairs)
                            for kk, node in pairs:
                                if kk in ("example-sentence", "xref", "sense-note"):
                                    continue
                                sense["boxes"].append(kk)
                                if kk == "antonym":
                                    term = gloss = None
                                    for m in _walk_nodes(node):
                                        if isinstance(m, dict):
                                            mc = (m.get("data") or {}).get("content")
                                            if mc == "antonym-glossary":
                                                gloss = clean(flatten(m.get("content")))
                                            elif m.get("tag") == "a" and term is None:
                                                term = clean(flatten(m.get("content")))
                                    sense["antonyms"].append({"term": term, "gloss": gloss})
                    else:
                        _deep_boxes(ch, sense, examples_all)
                g["senses"].append(sense)
            groups.append(g)
        if gul is not None and groups and all(g["mode"] == "div" for g in groups):
            layout = "B" if len(groups) > 1 else "A"
            if len(groups) == 1 and sum(len(g["senses"]) for g in groups) == 1:
                layout = "A"
    return {
        "tags": entry[2], "rules": entry[3], "score": entry[4], "seq": entry[6],
        "groups": groups, "examples_all": examples_all,
        "forms": forms, "layout": layout,
        "annotation_kinds": sorted(annotations(root)) if root else [],
    }


def xref_gloss_map(entry):
    """Ambil pasangan xref link -> gloss persis dari raw (a + xref-glossary span)."""
    pairs = []

    def walk(node):
        if isinstance(node, dict):
            if (node.get("data") or {}).get("content") == "xref-content":
                cur = None
                for ch in node.get("content", []):
                    if not isinstance(ch, dict):
                        continue
                    dc = (ch.get("data") or {}).get("content")
                    if ch.get("tag") == "a" and dc == "xref":
                        cur = {"term": clean(flatten(ch.get("content"))), "href": ch.get("href"), "gloss": ""}
                        pairs.append(cur)
                    elif cur is not None and dc == "xref-glossary":
                        cur["gloss"] = clean(flatten(ch.get("content")))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(entry[5])
    return pairs


_KATA_TO_HIRA = str.maketrans({chr(c): chr(c - 0x60) for c in range(0x30A1, 0x30F7)})


def kana_fold(s):
    """Katakana -> hiragana (untuk pencocokan kunci kamus)."""
    return s.translate(_KATA_TO_HIRA) if s else s


# ---------------------------------------------------------------- main ------

def fetch(term, reading=None, raw_refs=False):
    bundle = {"term": term, "reading": reading, "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "en": None, "refs": {}}

    # --- Jitendex ---
    idx = build_index("jitendex", SOURCES["jitendex"])
    loc = idx.get(term) or []
    best = None
    for b, i, *_ in loc:
        e, bn = load_entry("jitendex", SOURCES["jitendex"], [b, i])
        if reading and e[1] != reading:
            continue
        best = (e, bn)
        if reading:
            break
    if best:
        e, bn = best
        bundle["en"] = {
            "bank": bn,
            "entry_raw": e,
            "summary": extract_en_entry(e),
            "xref_pairs": xref_gloss_map(e),
        }

    # --- 4 kamus JP ---
    # Kunci lookup: headword + reading + NFKC + kana-fold + semua varian dari tabel forms.
    # Setiap kunci dicatat bersama flag "head" (= headword persis sama dgn term).
    raw_keys = []
    for k in (term, reading or ""):
        if k:
            raw_keys.append((k, k == term))
    if bundle["en"]:
        for fm in (bundle["en"]["summary"].get("forms") or []):
            if isinstance(fm, dict):
                for fk in (fm.get("text") or "", fm.get("reading") or ""):
                    if fk:
                        raw_keys.append((fk, fk == term))
    keys = []  # [(key, is_head)]
    for k, is_head in raw_keys:
        for kk in (unicodedata.normalize("NFKC", k), kana_fold(unicodedata.normalize("NFKC", k))):
            if kk and all(kk != kx for kx, _ in keys):
                keys.append((kk, is_head))
    for src in ("koujien", "oubunsha", "sanseido", "shinmeikai"):
        path = SOURCES[src]
        if not os.path.exists(path):
            continue
        idx = build_index(src, path, with_readings=True)
        cand = []   # [(loc, is_head, head)]
        seen = {}
        for k, is_head in keys:
            for loc in (idx.get(k) or []):
                if len(cand) >= 40:
                    break
                bi, ei, hd = loc
                t = (bi, ei)
                if t not in seen or (is_head and not seen[t][0]):
                    seen[t] = (is_head, hd)
                    cand.append(([bi, ei], is_head, hd))
        # urutkan: headword persis di depan (paling relevan), sisanya menyusul
        cand.sort(key=lambda x: (0 if x[2] == term else 1, 0 if x[1] else 1))
        hits = []
        loaded = 0
        for (b, i), is_head, hd in cand:
            if len(hits) >= 8 or loaded >= 14:
                break
            loaded += 1
            e, bn = load_entry(src, path, [b, i])
            if not (hd == term or is_head) and reading and e[1]:
                a, b2 = kana_fold(e[1]), kana_fold(reading)
                if not (a.startswith(b2) or b2.startswith(a)):
                    continue
            item = {"head": e[0], "bank": bn, "reading": e[1], "tags": e[2], "rules": e[3],
                    "flat": clean(flatten(e[5]))}
            if raw_refs:
                item["raw"] = e[5]
            hits.append(item)
        bundle["refs"][src] = hits
    return bundle


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("term")
    ap.add_argument("--reading", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--raw-refs", action="store_true")
    a = ap.parse_args()

    t0 = time.time()
    b = fetch(a.term, a.reading, a.raw_refs)
    out = a.out or os.path.join(WORK, f"bundle_{a.term}.json")
    with open(out, "w") as f:
        json.dump(b, f, ensure_ascii=False, indent=1)

    en = b["en"]
    print(f"bundle: {out}")
    print(f"size: {os.path.getsize(out)/1024:.1f} KB | waktu: {time.time()-t0:.1f}s")
    if en:
        s = en["summary"]
        print(f"EN: {s['tags']} | rules: {s['rules']} | seq {s['seq']} | bank {en['bank']}")
        print(f"  grup: {len(s['groups'])}, sense total: {sum(len(g['senses']) for g in s['groups'])}")
        print(f"  contoh: {len(s['examples_all'])}, forms: {s['forms']}")
    for k, v in b["refs"].items():
        tot = sum(len(x["flat"]) for x in v)
        print(f"  ref {k}: {len(v)} hit, {tot} char")
    print("\n--- preview refs ---")
    for k, v in b["refs"].items():
        if v:
            print(f"\n### {k} ({len(v[0]['flat'])} char)")
            print(v[0]["flat"][:400])


if __name__ == "__main__":
    main()
