#!/usr/bin/env python3
"""
entry_builder.py v2 — Ubah DRAFT (output LLM) + bundle sumber menjadi entri Yomitan v3
yang identik secara struktur dengan Jitendex JP-EN (termasuk varian layout A/B/C,
redirect, tabel bentuk, kotak asal bahasa, antonim, grafis, span sense).

Varian layout sumber (terverifikasi dari 40+ bank):
  A. 1 grup, 1 sense  -> div.sense-group > [span pos..., div.sense > [span sense..., ul.glossary, extra-info?]]
  B. >=2 grup, semua grup 1 sense -> ul.sense-groups > li.sense-group[nomor] > [span pos..., div.sense > [...]]
  C. lainnya (ada grup >=2 sense) -> ul.sense-groups > li.sense-group > [span pos..., ol > li.sense[nomor] ...]
  Nomor sense selalu kontinu lintas grup (①..㉕, ㉖..).
  Formulir: li.forms (dlm ul) utk B/C; div.forms (sibling) utk A.
  Redirect: definitions = [{structured-content redirect-glossary...}, [term, ["redirected from X"]]]

Draft format: lihat repo/docs/draft-spec.md
"""
import argparse, copy, json, os, re, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_entry import fetch, flatten, clean, find_node, as_list  # noqa: E402

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(BASE, "docs")
QUEUE = os.path.join(BASE, "work", "review_queue.jsonl")

SPAN_CONTENTS = ("part-of-speech-info", "misc-info", "field-info", "dialect-info", "lang-source-wasei")
PASSTHRU_EXTRAS = ("antonym", "lang-source", "graphic")


def load_tsv(path):
    m = {}
    if not os.path.exists(path):
        return m
    with open(path) as f:
        for line in f:
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) >= 2:
                m[parts[0]] = parts[1:]
    return m


def sense_num(n):
    if 1 <= n <= 20:
        return chr(0x2460 + n - 1)
    if 21 <= n <= 35:
        return chr(0x3251 + n - 21)
    return str(n)


def gd(node):
    d = node.get("data") if isinstance(node, dict) else None
    return d.get("content") if isinstance(d, dict) else None


class Builder:
    def __init__(self, bundle, draft):
        self.bundle = bundle
        self.draft = draft
        self.warnings = []
        self.queue = []
        self.en = bundle["en"]
        self.src_entry = self.en["entry_raw"]
        self.summary = self.en["summary"]
        self.posmap = load_tsv(os.path.join(DOCS, "pos-map.tsv"))
        self.labelmap = load_tsv(os.path.join(DOCS, "label-map.tsv"))
        self.tagmap = load_tsv(os.path.join(DOCS, "tag-map.tsv"))
        self.titlesmap = load_tsv(os.path.join(DOCS, "titles-map.tsv"))
        self.src_pos_spans = {}
        for g in self.summary["groups"]:
            for p in g["pos"]:
                self.src_pos_spans.setdefault(p["code"], p)
        self.ex_boxes = {}
        self.xref_anchors = {}
        self.all_nodes = []
        self._collect(self.src_entry[5])

    # ------------------------------------------------------------- collect --
    def _collect(self, node):
        self.all_nodes.append(node)
        if isinstance(node, dict):
            d = node.get("data")
            if isinstance(d, dict) and d.get("content") == "example-sentence" and d.get("source"):
                self.ex_boxes[str(d["source"])] = node
            if isinstance(d, dict) and d.get("content") == "xref-content":
                for ch in as_list(node.get("content")):
                    if isinstance(ch, dict) and ch.get("tag") == "a":
                        term = clean(flatten(ch.get("content")))
                        self.xref_anchors.setdefault(term, ch)
            for v in node.values():
                self._collect(v)
        elif isinstance(node, list):
            for v in node:
                self._collect(v)

    # --------------------------------------------------------------- misc ----
    def label(self, key, default):
        v = self.labelmap.get(key)
        return v[0] if v else default

    def tr_title(self, s):
        if not isinstance(s, str):
            return s
        m = re.match(r"^(.+) is the old character form of (.+)$", s)
        if m:
            return f"{m.group(1)} adalah bentuk karakter lama dari {m.group(2)}"
        v = self.titlesmap.get(s)
        return v[0] if v else s

    def translate_tree(self, node):
        """Terjemahkan span ber-kode, label, judul (tooltip) di seluruh subtree."""
        if isinstance(node, dict):
            if node.get("tag") == "span" and isinstance(node.get("content"), str) \
                    and node.get("lang") != "id":
                m = re.match(r"^(.+?)\s+only$", node["content"])
                if m:
                    node["content"] = f"hanya {m.group(1)}"
                    node["lang"] = "id"
            d = node.get("data")
            if isinstance(d, dict):
                c = d.get("content")
                code = d.get("code")
                if node.get("tag") == "span" and c in SPAN_CONTENTS and code:
                    ent = self.posmap.get(code)
                    if ent:
                        node["content"] = ent[0]
                        if len(ent) > 1:
                            node["title"] = ent[1]
                    else:
                        self.warnings.append(f"span code tanpa padanan: {code}")
                elif c == "lang-source-wasei":
                    node["content"] = self.label("wasei", "wasei")
                    node["title"] = self.tr_title("Loanwords coined in Japan")
                elif c == "forms-label" and isinstance(node.get("content"), str):
                    node["content"] = self.label("forms", "bentuk")
                elif c == "lang-source-label" and isinstance(node.get("content"), str):
                    node["content"] = self.label("Language of Origin", "Bahasa Asal")
                elif c == "lang-source-content":
                    items = node.get("content")
                    was_str = isinstance(items, str)
                    if was_str:
                        items = [items]
                    if isinstance(items, list):
                        changed = False
                        for idx, it in enumerate(items):
                            if isinstance(it, str):
                                m = re.match(r"^([A-Za-z][A-Za-z .'\-]+): (.*)$", it, re.S)
                                if m and self.labelmap.get(m.group(1)):
                                    items[idx] = f"{self.label(m.group(1), m.group(1))}: {m.group(2)}"
                                    changed = True
                        if was_str and changed:
                            node["content"] = items[0]
                elif c == "reference-label" and isinstance(node.get("content"), str):
                    node["content"] = self.label(node["content"], node["content"])
                    node["lang"] = "id"
            if isinstance(node.get("title"), str):
                node["title"] = self.tr_title(node["title"])
            for v in node.values():
                self.translate_tree(v)
        elif isinstance(node, list):
            for v in node:
                self.translate_tree(v)

    def translate_tags(self, tags):
        if not tags:
            return tags
        out = []
        for tok in tags.split(" "):
            key = tok.replace("\xa0", " ")
            ent = self.tagmap.get(key)
            if ent:
                val = ent[0]
                out.append(val.replace(" ", "\xa0") if " " in val else val)
            else:
                out.append(tok)
        return " ".join(out)

    def extra_box(self, kind, label, text, cls=None, lbl=None):
        lbl_key = {"info-gloss": "info-gloss-label", "sense-note": "sense-note-label"}.get(kind, f"{kind}-label")
        cls_key = cls or {"info-gloss": "info-gloss-content", "sense-note": "sense-note-content"}.get(kind, f"{kind}-content")
        return {
            "tag": "div",
            "data": {"class": "extra-box", "content": kind},
            "content": [
                {"tag": "div", "data": {"class": "extra-label", "content": lbl or lbl_key}, "content": label},
                {"tag": "div", "data": {"class": "extra-content", "content": cls_key}, "content": text},
            ],
        }

    def pos_span(self, code):
        src = self.src_pos_spans.get(code)
        lab = ttl = None
        if code in self.posmap:
            lab = self.posmap[code][0]
            ttl = self.posmap[code][1] if len(self.posmap[code]) > 1 else None
        if lab is None and src:
            lab, ttl = src["label"], src["title"]
        if lab is None:
            lab = code
            self.warnings.append(f"pos code tanpa label: {code}")
        kind = "part-of-speech-info"
        for n in self.all_nodes:
            if isinstance(n, dict) and n.get("tag") == "span" and (n.get("data") or {}).get("code") == code:
                kind = (n.get("data") or {}).get("content", kind)
                break
        span = {"tag": "span", "data": {"class": "tag", "code": code, "content": kind}, "content": lab}
        if ttl:
            span["title"] = ttl
        return span

    # --------------------------------------------------------------- boxes ---
    def example_box(self, ex, num, multi=False):
        src = str(ex["src"])
        box = self.ex_boxes.get(src)
        if not box:
            self.warnings.append(f"contoh src={src} tidak ditemukan di sumber -> dilewati")
            return None
        box = copy.deepcopy(box)
        for part in as_list(box.get("content")):
            if isinstance(part, dict) and gd(part) == "example-sentence-b":
                new = [{"tag": "span", "lang": "id", "content": ex["id"]}]
                if multi:
                    new.append({"tag": "span", "data": {"content": "attribution-footnote"}, "content": f"[{num}]"})
                part["content"] = new
        return box

    def xref_box(self, xr):
        a_node = self.xref_anchors.get(xr["term"])
        if a_node is not None:
            a_node = copy.deepcopy(a_node)
            a_node["lang"] = "ja"
            a_node.pop("data", None)
            if not a_node.get("href"):
                a_node["href"] = "?query=" + urllib.parse.quote(xr["term"]) + "&wildcards=off"
        else:
            self.warnings.append(f"xref '{xr['term']}' tak ada di sumber -> link pencarian dibuat")
            a_node = {"tag": "a", "lang": "ja",
                      "href": "?query=" + urllib.parse.quote(xr["term"]) + "&wildcards=off",
                      "content": xr["term"]}
        return {
            "tag": "div",
            "data": {"class": "extra-box", "content": "xref"},
            "content": [
                {"tag": "div", "data": {"content": "xref-content"}, "content": [
                    {"tag": "span", "lang": "id", "data": {"content": "reference-label"},
                     "content": self.label("See also", "Lihat juga")},
                    a_node,
                ]},
                {"tag": "div", "data": {"content": "xref-glossary"}, "content": xr["gloss"]},
            ],
        }

    # ---------------------------------------------------- struktur sumber ----
    def _collect_boxes(self, node):
        """Kembalikan [(kind, node)] utk elemen dlm extra-info; buka wrapper berlapis
        (wrapper bisa memuat >1 kotak sekaligus)."""
        if isinstance(node, dict):
            k = gd(node)
            if k:
                return [(k, node)]
            out = []
            for ch in as_list(node.get("content")):
                out.extend(self._collect_boxes(ch))
            return out
        return []

    def src_sense_tree(self):
        """Kembalikan struktur sumber: {'mode': 'redirect'|'A'|'B'|'C'|'?',
        'groups': [{'spans_extra': [...], 'senses': [{'spans': [...], 'extras': [(kind,node)]}]}]}"""
        out = {"mode": "?", "groups": []}
        defs = self.src_entry[5]
        if not isinstance(defs, list) or not defs:
            return out
        first = defs[0]
        c = first.get("content") if isinstance(first, dict) else None
        # redirect: content dict ATAU def kedua berbentuk [term, [label]]
        if isinstance(c, dict) and gd(c) == "redirect-glossary":
            out["mode"] = "redirect"
            return out
        if not isinstance(c, list):
            return out
        # cari rules by content
        def children(n):
            return [x for x in as_list(n.get("content")) if isinstance(x, dict)]

        sg_ul = next((n for n in c if gd(n) == "sense-groups"), None)
        if sg_ul is not None:
            lis = [x for x in children(sg_ul) if gd(x) == "sense-group"]
            counts = []
            groups = []
            for li in lis:
                ch = children(li)
                ol = next((y for y in ch if y.get("tag") == "ol"), None)
                divs = [y for y in ch if gd(y) == "sense"]
                n = len(children(ol)) if ol is not None else len(divs)
                counts.append(n)
                ginfo = {"spans_extra": [y for y in ch if y.get("tag") == "span" and gd(y) is None],
                         "senses": []}
                sense_nodes = children(ol) if ol is not None else divs
                for sn in sense_nodes:
                    sch = children(sn)
                    spans = [y for y in sch if y.get("tag") == "span"]
                    extras = []
                    for y in sch:
                        if y.get("tag") != "div":
                            continue
                        if gd(y) == "extra-info":
                            for wrap in children(y):
                                extras.extend(self._collect_boxes(wrap))
                        elif gd(y) in PASSTHRU_EXTRAS or gd(y) == "info-gloss":
                            extras.append((gd(y), y))
                    ginfo["senses"].append({"spans": spans, "extras": extras})
                groups.append(ginfo)
            out["groups"] = groups
            if len(groups) == 1 and counts[0] == 1:
                out["mode"] = "A"
            elif len(groups) > 1 and all(n == 1 for n in counts):
                out["mode"] = "B"
            else:
                out["mode"] = "C"
            return out
        sg_div = next((n for n in c if gd(n) == "sense-group"), None)
        if sg_div is not None:
            ch = children(sg_div)
            divs = [y for y in ch if gd(y) == "sense"]
            ginfo = {"spans_extra": [y for y in ch if y.get("tag") == "span" and gd(y) is None], "senses": []}
            for sn in divs:
                sch = children(sn)
                spans = [y for y in sch if y.get("tag") == "span"]
                extras = []
                for y in sch:
                    if gd(y) == "extra-info":
                        for wrap in children(y):
                            extras.extend(self._collect_boxes(wrap))
                    elif gd(y) in PASSTHRU_EXTRAS or gd(y) == "info-gloss":
                        extras.append((gd(y), y))
                ginfo["senses"].append({"spans": spans, "extras": extras})
            out["groups"] = [ginfo]
            out["mode"] = "A" if len(divs) == 1 else "C"
            return out
        return out

    # ------------------------------------------------------------- builds ----
    def sense_extras(self, sense, srci, num):
        """Bangun daftar extra (generated + passthrough) mengikuti urutan sumber."""
        gen = []
        for ex in sense.get("examples", []):
            n = num["ex"].get(str(ex["src"]))
            if n:
                gen.append(("example-sentence", lambda e=ex, nn=n: self.example_box(e, nn, multi=self.used_count > 1)))
        if sense.get("xrefs"):
            for xr in sense["xrefs"]:
                gen.append(("xref", lambda x=xr: self.xref_box(x)))
        if sense.get("note"):
            gen.append(("sense-note", lambda s=sense: self.extra_box("sense-note", self.label("Note", "Catatan"), s["note"])))
        for a in sense.get("antonyms", []):
            gen.append(("antonym", lambda a=a: {
                "tag": "div", "data": {"class": "extra-box", "content": "antonym"},
                "content": [
                    {"tag": "div", "data": {"content": "antonym-content"}, "content": [
                        {"tag": "span", "lang": "id", "data": {"content": "reference-label"},
                         "content": self.label("Antonym", "Antonim")},
                        {"tag": "a", "lang": "ja",
                         "href": "?query=" + urllib.parse.quote(a["term"]) + "&wildcards=off",
                         "content": a["term"]},
                    ]},
                    {"tag": "div", "data": {"content": "antonym-glossary"}, "content": a["gloss"]},
                ]}))
        if sense.get("explanation"):
            gen.append(("info-gloss", lambda s=sense: self.extra_box(
                "info-gloss", self.label("Explanation", "Penjelasan"), s["explanation"])))
        if sense.get("literally"):
            gen.append(("info-gloss-literal", lambda s=sense: self.extra_box(
                "info-gloss", self.label("Literally", "Secara harfiah"), s["literally"])))
        if sense.get("explanation2"):
            gen.append(("info-gloss", lambda s=sense: self.extra_box(
                "info-gloss", self.label("Explanation", "Penjelasan"), s["explanation2"])))
        if sense.get("literally2"):
            gen.append(("info-gloss-literal", lambda s=sense: self.extra_box(
                "info-gloss", self.label("Literally", "Secara harfiah"), s["literally2"])))
        if sense.get("figuratively"):
            gen.append(("info-gloss-figurative", lambda s=sense: self.extra_box(
                "info-gloss", self.label("Figuratively", "Secara kiasan"), s["figuratively"])))
        if sense.get("figuratively2"):
            gen.append(("info-gloss-figurative", lambda s=sense: self.extra_box(
                "info-gloss", self.label("Figuratively", "Secara kiasan"), s["figuratively2"])))
        expected = [k for k, _ in gen]
        used = [False] * len(gen)
        out = []

        def take(kind):
            for i, (k, f) in enumerate(gen):
                if not used[i] and k == kind:
                    used[i] = True
                    return f()
            return None

        src_extras = srci.get("extras", []) if srci else []
        for kind, node in src_extras:
            if kind == "info-gloss":
                # bedakan kotak 'Literally' vs 'Explanation' dari label sumber
                labtxt = None

                def _find_lab(n):
                    if isinstance(n, dict):
                        dd = n.get("data") or {}
                        if dd.get("content") == "info-gloss-label" and isinstance(n.get("content"), str):
                            return n["content"]
                        for vv in n.values():
                            rr = _find_lab(vv)
                            if rr:
                                return rr
                    elif isinstance(n, list):
                        for xx in n:
                            rr = _find_lab(xx)
                            if rr:
                                return rr
                    return None

                labtxt = _find_lab(node)
                got = take({"Literally": "info-gloss-literal",
                            "Figuratively": "info-gloss-figurative"}.get(labtxt, "info-gloss"))
                if got is not None:
                    out.append(got)
                    continue
                node = self._unwrap_box(copy.deepcopy(node))
                self.translate_tree(node)
                self.warnings.append("kotak 'Explanation' disalin dengan teks sumber (belum diterjemahkan) — masuk review queue")
                self.queue.append({"issue": "explanation-unt", "term": self.src_entry[0]})
                out.append(node)
                continue
            if kind in ("example-sentence", "xref", "sense-note", "antonym"):
                got = take(kind)
                if got is not None:
                    out.append(got)
                    continue
                if kind in PASSTHRU_EXTRAS:
                    node = self._unwrap_box(copy.deepcopy(node))
                    if kind == "antonym":
                        self._fix_antonym(node, sense)
                    out.append(node)
                    continue
            elif kind in PASSTHRU_EXTRAS:
                node = self._unwrap_box(copy.deepcopy(node))
                if kind == "antonym":
                    self._fix_antonym(node, sense)
                out.append(node)
                continue
            else:
                # jenis tak dikenal dari sumber: salin apa adanya (aman)
                node = copy.deepcopy(node)
                out.append(node)
        for i, (k, f) in enumerate(gen):
            if not used[i]:
                out.append(f())
        return [{"tag": "div", "content": b} for b in out]

    def _fix_antonym(self, node, sense):
        """Ganti glossary antonim EN dgn gloss ID dari draft bila ada."""
        terms = {}
        for a in sense.get("antonyms", []):
            terms[a["term"]] = a["gloss"]

        def sub(n):
            if isinstance(n, dict):
                if gd(n) == "antonym-glossary":
                    for t, g in terms.items():
                        n["content"] = g
                        return True
                    return False
                for v in n.values():
                    if sub(v):
                        return True
            elif isinstance(n, list):
                for v in n:
                    if sub(v):
                        return True
            return False

        if terms:
            sub(node)
        else:
            self.warnings.append("kotak antonim disalin; glossary EN belum diterjemahkan — masuk review queue")
            self.queue.append({"issue": "antonym-unt", "term": self.src_entry[0]})

    def _unwrap_box(self, node):
        """Buka wrapper div tanpa data (sumber kadang membungkus kotak sekali lagi)."""
        while isinstance(node, dict) and gd(node) is None:
            ch = [x for x in as_list(node.get("content")) if isinstance(x, dict)]
            if len(ch) == 1 and len(as_list(node.get("content"))) == 1:
                node = ch[0]
            else:
                break
        return node

    def _iter(self, node):
        if isinstance(node, dict):
            for v in node.values():
                yield from self._iter(v)
        elif isinstance(node, list):
            for v in node:
                yield from self._iter(v)

    def sense_block(self, sense, srci, num, numbered):
        content = []
        # span level-sense: dari draft 'tags' (kode) + kode span sumber (summary.span_codes)
        tags = sense.get("tags") or []
        used_codes = set()
        for code in tags:
            if code not in used_codes:
                content.append(self.pos_span(code))
                used_codes.add(code)
        if srci:
            for sp in (srci.get("spans") or []):
                sp = copy.deepcopy(sp)
                self.translate_tree(sp)
                content.append(sp)
            for code in (srci.get("span_codes") or []):
                if code in used_codes:
                    continue
                content.append(self.pos_span(code))
                used_codes.add(code)
        extras = self.sense_extras(sense, srci, num)
        content.append({"tag": "ul", "data": {"content": "glossary"},
                        "content": [{"tag": "li", "content": g} for g in sense["glosses"]]})
        if extras:
            content.append({"tag": "div", "data": {"content": "extra-info"}, "content": extras})
        node = {"tag": "li", "data": {"content": "sense"}, "content": content}
        if numbered:
            node["style"] = {"listStyleType": f'"{sense_num(num["sense"])}"'}
        return node

    def build_forms(self, layout_mode):
        """Salin node forms dari sumber; fallback: bangun dari summary."""
        src_forms = next((n for n in self.all_nodes if isinstance(n, dict) and gd(n) == "forms"
                          and n.get("tag") in ("li", "div")), None)
        if src_forms is not None:
            node = copy.deepcopy(src_forms)
            self.translate_tree(node)
            return node
        if self.summary.get("forms"):
            forms = [f.lstrip("- ").strip() for f in self.summary["forms"]]
            self.warnings.append("node forms sumber tak ditemukan; dibangun dari ringkasan")
            return {"tag": "li" if layout_mode != "A" else "div", "data": {"content": "forms"}, "content": [
                {"tag": "span", "title": self.label("spelling and reading variants", "varian ejaan dan bacaan"),
                 "data": {"class": "tag", "content": "forms-label"}, "content": self.label("forms", "bentuk")},
                {"tag": "ul", "content": [{"tag": "li", "content": f} for f in forms]},
            ]}
        return None

    def attribution(self, used_srcs):
        """Atribusi mengikuti pola Jitendex: tanpa contoh = JMdict saja;
        1 contoh = 'JMdict | Tatoeba(link)'; >=2 contoh = 'JMdict | Tatoeba [1][2]...'."""
        src_attr = next((n for n in self.all_nodes if isinstance(n, dict)
                         and gd(n) == "attribution"), None)
        jm = None
        if src_attr:
            for it in as_list(src_attr.get("content")):
                if isinstance(it, dict) and it.get("tag") == "a" and "edrdg" in (it.get("href") or ""):
                    jm = copy.deepcopy(it)
                    break
        if jm is None:
            seq = self.src_entry[6]
            jm = {"tag": "a", "href": f"https://www.edrdg.org/jmwsgi/entr.py?svc=jmdict&q={seq}",
                  "content": "JMdict"}
        if not used_srcs:
            content = [jm]
        elif len(used_srcs) == 1:
            content = [jm, " | ", {"tag": "a", "href": f"https://tatoeba.org/en/sentences/show/{used_srcs[0]}",
                                   "content": "Tatoeba"}]
        else:
            content = [jm, " | Tatoeba "]
            for i, src in enumerate(used_srcs, 1):
                content.append({"tag": "a", "href": f"https://tatoeba.org/en/sentences/show/{src}",
                                "content": f"[{i}]"})
        return {"tag": "div", "data": {"content": "attribution"}, "content": content}

    # --------------------------------------------------------------- build --
    def build_redirect(self):
        defs = self.src_entry[5]
        out_defs = []
        for item in defs:
            if isinstance(item, dict):
                it = copy.deepcopy(item)
                self.translate_tree(it)
                out_defs.append(it)
            elif isinstance(item, list) and len(item) == 2 and isinstance(item[1], list):
                term, labels = item
                labels = [re.sub(r"^redirected from ", "dialihkan dari ", str(x)) for x in labels]
                out_defs.append([term, labels])
            else:
                out_defs.append(item)
        tags = self.translate_tags(self.src_entry[2])
        entry = [self.draft["term"], self.draft.get("reading", self.src_entry[1]), tags or self.src_entry[2],
                 self.src_entry[3], self.src_entry[4],
                 out_defs if out_defs and isinstance(out_defs[0], list) else out_defs,
                 self.src_entry[6], ""]
        return entry

    def build(self):
        d = self.draft
        src = self.src_sense_tree()
        if src.get("mode") == "redirect":
            return self.build_redirect()

        # nomor contoh: urutan pemakaian pertama
        ex_num, order = {}, []
        for g in d.get("groups", []):
            for s in g.get("senses", []):
                for ex in s.get("examples", []):
                    k = str(ex["src"])
                    if k not in ex_num:
                        order.append(k)
                        ex_num[k] = len(order)
        num = {"sense": 0, "ex": ex_num}
        self.used_count = len(order)

        groups = d.get("groups", [])
        counts = [len(g.get("senses", [])) for g in groups]
        n_groups = len(groups)
        total = sum(counts)
        if n_groups == 1 and total == 1:
            mode = "A"
        elif n_groups > 1 and all(c == 1 for c in counts):
            mode = "B"
        else:
            mode = "C"
        if src.get("mode") in ("A", "B", "C") and src["mode"] != mode:
            self.warnings.append(f"layout sumber {src['mode']} vs output {mode} (jumlah sense berubah)")

        src_groups = src.get("groups", [])

        def srci_for(gi, si):
            if gi < len(src_groups) and si < len(src_groups[gi]["senses"]):
                return src_groups[gi]["senses"][si]
            return None

        def group_spans(gi):
            if gi < len(src_groups):
                return src_groups[gi].get("spans_extra", [])
            return []

        # nomor di grup (mode B) atau di sense (mode C)
        sense_blocks = []
        for gi, g in enumerate(groups):
            senses = []
            for si, s in enumerate(g.get("senses", [])):
                if mode == "C":
                    num["sense"] += 1
                senses.append(self.sense_block(s, srci_for(gi, si), num, numbered=(mode == "C")))
            gi_spans = [self.pos_span(c) for c in g.get("pos", [])]
            for sp in group_spans(gi):
                sp = copy.deepcopy(sp)
                self.translate_tree(sp)
                gi_spans.append(sp)
            sense_blocks.append((gi_spans, senses))

        forms_node = self.build_forms(mode)

        if mode == "A":
            spans, senses = sense_blocks[0]
            # mode A: sense tanpa li -> div
            div_sense = senses[0]
            div_sense["tag"] = "div"
            div_sense.pop("style", None)
            top_sg = {"tag": "div", "data": {"content": "sense-group"}, "content": spans + [div_sense]}
            spine = [top_sg]
            if forms_node is not None:
                forms_node["tag"] = "div"
                spine.append(forms_node)
        else:
            lis = []
            for gi, (gi_spans, senses) in enumerate(sense_blocks):
                li = {"tag": "li", "data": {"content": "sense-group"}, "content": list(gi_spans)}
                if mode == "C":
                    li["content"].append({"tag": "ol", "content": senses})
                else:
                    li["style"] = {"listStyleType": f'"{sense_num(gi + 1)}"'}
                    for s in senses:
                        s["tag"] = "div"
                        s.pop("style", None)
                        li["content"].append(s)
                lis.append(li)
            if forms_node is not None:
                forms_node["tag"] = "li"
                lis.append(forms_node)
            spine = [{"tag": "ul", "lang": "ja", "data": {"content": "sense-groups"}, "content": lis}]

        top = [self.extra_box("info-gloss", self.label("Konsep", "Konsep"), d["concept"])]
        if d.get("kanji_box"):
            top.append(self.extra_box("sense-note", d["kanji_box"].get("label", self.label("Kanji", "Kanji")),
                                      d["kanji_box"]["content"]))
        top.extend(spine)
        top.append(self.attribution(order))

        tags = self.translate_tags(self.src_entry[2])
        entry = [d["term"], d.get("reading", self.src_entry[1]), tags or self.src_entry[2], self.src_entry[3],
                 self.src_entry[4], [{"type": "structured-content", "content": top}], self.src_entry[6], ""]
        return entry

    # --------------------------------------------------------------- entry ----
    def finish(self, entry):
        self.translate_tree(entry)
        return entry


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("draft")
    ap.add_argument("--bundle", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    draft = json.load(open(a.draft))
    bundle = json.load(open(a.bundle)) if a.bundle else fetch(draft["term"], draft.get("reading"))
    b = Builder(bundle, draft)
    entry = b.finish(b.build())
    out = a.out or os.path.join(BASE, "work", f"built_{draft['term']}.json")
    json.dump([entry], open(out, "w"), ensure_ascii=False, indent=1)
    print(f"entry: {out} ({os.path.getsize(out)/1024:.1f} KB) mode={b.src_sense_tree().get('mode')}")
    if b.warnings:
        print(f"WARNINGS ({len(b.warnings)}):")
        for w in b.warnings[:20]:
            print("  -", w)
    if b.queue:
        with open(QUEUE, "a") as f:
            for q in b.queue:
                f.write(json.dumps(q, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
