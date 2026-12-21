#!/usr/bin/env python3
"""Deep semantic diff of Jitendex entries whose definitions changed (old -> new)."""
import json, re, zipfile, collections, hashlib, sys, os

OLD = ""
NEW = ""
D = ""


def bnames(z):
    return sorted([n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)],
                  key=lambda n: int(re.search(r"\d+", n).group(0)))


def as_list(x):
    if x is None: return []
    if isinstance(x, list): return x
    return [x]


def flatten(n):
    if n is None: return ""
    if isinstance(n, str): return n
    if isinstance(n, (int, float)): return str(n)
    if isinstance(n, list): return "".join(flatten(x) for x in n)
    if isinstance(n, dict):
        t = n.get("tag")
        if t == "rt": return ""
        if t == "ruby": return flatten(n.get("content"))
        txt = flatten(n.get("content", ""))
        if t in ("div", "li"): return "\n" + txt
        if t == "br": return "\n"
        return txt
    return ""


def clean(s):
    s = re.sub(r"[ \t]+", " ", s or "")
    s = re.sub(r"\n{2,}", "\n", s)
    return s.strip()


def gd(n):
    return (n.get("data") or {}).get("content") if isinstance(n, dict) else None


BOX_KINDS = ("example-sentence", "xref", "sense-note", "info-gloss", "antonym",
             "lang-source", "graphic", "forms")


def box_info(node):
    """Extract semantic content of a box node."""
    kind = gd(node)
    if kind == "example-sentence":
        d = node.get("data") or {}
        src = str(d.get("source") or "")
        key = d.get("sentence-key")
        jp = en = ""
        for part in as_list(node.get("content")):
            if isinstance(part, dict):
                pc = gd(part)
                if pc == "example-sentence-a":
                    jp = clean(flatten(part.get("content")))
                elif pc == "example-sentence-b":
                    en = re.sub(r"\[\d+\]\s*$", "", clean(flatten(part.get("content")))).strip()
        return ("example", {"src": src, "key": key, "jp": jp, "en": en})
    if kind == "xref":
        pairs = []
        for sub in as_list(node.get("content")):
            if not isinstance(sub, dict):
                continue
            sc = gd(sub)
            if sc == "xref-content":
                for ch in as_list(sub.get("content")):
                    if isinstance(ch, dict) and ch.get("tag") == "a":
                        pairs.append([clean(flatten(ch.get("content"))), ch.get("href"), ""])
            elif sc == "xref-glossary" and pairs:
                pairs[-1][2] = clean(flatten(sub.get("content")))
        return ("xref", pairs)
    if kind == "sense-note":
        label = text = ""
        for part in as_list(node.get("content")):
            if isinstance(part, dict):
                pc = gd(part)
                if pc == "sense-note-label":
                    label = clean(flatten(part.get("content")))
                elif pc == "sense-note-content":
                    text = clean(flatten(part.get("content")))
        return ("note", {"label": label, "text": text})
    if kind == "info-gloss":
        label = text = ""
        for part in as_list(node.get("content")):
            if isinstance(part, dict):
                pc = gd(part)
                if pc == "info-gloss-label":
                    label = clean(flatten(part.get("content")))
                elif pc == "info-gloss-content":
                    text = clean(flatten(part.get("content")))
        return ("info", {"label": label, "text": text})
    if kind == "antonym":
        term = gloss = ""
        def walk(n):
            nonlocal term, gloss
            if isinstance(n, dict):
                c = gd(n)
                if c == "antonym-glossary":
                    gloss = clean(flatten(n.get("content")))
                elif n.get("tag") == "a" and not term:
                    term = clean(flatten(n.get("content")))
                for v in n.values(): walk(v)
            elif isinstance(n, list):
                for v in n: walk(v)
        walk(node)
        return ("antonym", {"term": term, "gloss": gloss})
    if kind == "lang-source":
        label = text = ""
        for part in as_list(node.get("content")):
            if isinstance(part, dict):
                pc = gd(part)
                if pc == "lang-source-label":
                    label = clean(flatten(part.get("content")))
                elif pc == "lang-source-content":
                    text = clean(flatten(part.get("content")))
        return ("lang-source", {"label": label, "text": text})
    if kind == "graphic":
        img = attrib = ""
        for part in as_list(node.get("content")):
            if isinstance(part, dict):
                if part.get("tag") == "img":
                    img = part.get("path")
                elif gd(part) == "graphic-attribution":
                    attrib = clean(flatten(part.get("content")))
        return ("graphic", {"img": img, "attrib": attrib})
    return ("other:" + str(kind), clean(flatten(node))[:300])


def collect_boxes(node, out):
    """Recursively collect boxes (kind,node) under an extra-info wrapper."""
    if isinstance(node, dict):
        k = gd(node)
        if k in ("example-sentence", "xref", "sense-note", "info-gloss", "antonym", "lang-source", "graphic"):
            out.append(box_info(node))
            return
        if k:
            # wrapper with data: recurse
            for ch in as_list(node.get("content")):
                collect_boxes(ch, out)
            return
        for ch in as_list(node.get("content")):
            collect_boxes(ch, out)
    elif isinstance(node, list):
        for ch in node:
            collect_boxes(ch, out)


def extract(e):
    defs = e[5]
    res = {"redirect": False, "groups": [], "forms": None, "attribution": None,
           "top_other": [], "redirect_info": None, "layout": None}
    root = None
    for d in defs:
        if isinstance(d, dict) and d.get("type") == "structured-content":
            root = d
            break
    # redirect detection
    rnode = None
    if root is not None and gd(root) == "redirect-glossary":
        rnode = root
    elif root is not None:
        for n in _walk(root):
            if gd(n) == "redirect-glossary":
                rnode = n; break
    if rnode is not None:
        res["redirect"] = True
        res["redirect_info"] = clean(flatten(rnode.get("content")))
        # second def item [term, labels]
        for d in defs:
            if isinstance(d, list) and len(d) == 2:
                res["redirect_info"] = {"target": clean(flatten(d[0])),
                                        "labels": [clean(flatten(x)) for x in as_list(d[1])]}
        return res
    if root is None:
        return res

    content = root.get("content")
    if not isinstance(content, list):
        res["top_other"].append(("root-nonlist", str(content)[:200]))
        return res

    sgul = next((n for n in content if isinstance(n, dict) and n.get("tag") == "ul" and gd(n) == "sense-groups"), None)
    sgdiv = next((n for n in content if isinstance(n, dict) and gd(n) == "sense-group"), None)
    groups = []
    if sgul is not None:
        glis = [x for x in as_list(sgul.get("content")) if isinstance(x, dict) and gd(x) == "sense-group"]
        for x in as_list(sgul.get("content")):
            if isinstance(x, dict) and gd(x) == "forms":
                res["forms"] = _forms_sig(x)
        res["layout"] = "C"
    elif sgdiv is not None:
        glis = [sgdiv]
        res["layout"] = "A"
    else:
        glis = []
    for gi, gli in enumerate(glis):
        g = {"pos": [], "senses": []}
        children = [x for x in as_list(gli.get("content")) if isinstance(x, dict)]
        sense_nodes = []
        for ch in children:
            dc = gd(ch)
            if ch.get("tag") == "span":
                if dc is None or dc in ("part-of-speech-info", "misc-info", "field-info", "dialect-info"):
                    code = (ch.get("data") or {}).get("code")
                    if code or dc:
                        g["pos"].append(code or clean(flatten(ch.get("content"))))
            elif ch.get("tag") == "ol":
                for li in as_list(ch.get("content")):
                    if isinstance(li, dict):
                        sense_nodes.append(li)
            elif dc == "sense":
                sense_nodes.append(ch)
        # in mode B, each group's single sense may be a div.sense child
        for sn in sense_nodes:
            s = {"spans": [], "glosses": [], "notes": [], "examples": [], "xrefs": [],
                 "antonyms": [], "infos": [], "langs": [], "graphics": [], "other": []}
            for ch in as_list(sn.get("content")):
                if isinstance(ch, str):
                    t = clean(ch).lstrip("- ").strip()
                    if t: s["glosses"].append(t)
                    continue
                if not isinstance(ch, dict): continue
                dc = gd(ch)
                if ch.get("tag") == "span":
                    code = (ch.get("data") or {}).get("code")
                    if code or dc:
                        s["spans"].append(code or clean(flatten(ch.get("content"))))
                elif ch.get("tag") == "ul" and dc == "glossary":
                    for li in as_list(ch.get("content")):
                        s["glosses"].append(clean(flatten(li)).lstrip("- ").strip())
                elif dc == "extra-info":
                    boxes = []
                    for wrap in as_list(ch.get("content")):
                        collect_boxes(wrap, boxes)
                    _route_boxes(s, boxes)
                elif dc in ("antonym", "lang-source", "graphic", "info-gloss", "sense-note"):
                    boxes = []
                    collect_boxes(ch, boxes)
                    _route_boxes(s, boxes)
            g["senses"].append(s)
        groups.append(g)
    res["groups"] = groups

    # top-level items (outside sense groups)
    for ch in content:
        if not isinstance(ch, dict): continue
        dc = gd(ch)
        if ch is sgul or ch is sgdiv: continue
        if dc == "forms":
            res["forms"] = _forms_sig(ch)
        elif dc == "attribution":
            res["attribution"] = clean(flatten(ch.get("content")))
        elif dc in ("graphic", "lang-source", "info-gloss", "sense-note"):
            boxes = []
            collect_boxes(ch, boxes)
            res["top_other"].extend([k + "|" + json.dumps(v, ensure_ascii=False, sort_keys=True) for k, v in boxes])
        elif dc == "sense-group" or ch.get("tag") == "ul" and dc == "sense-groups":
            pass
        else:
            res["top_other"].append((str(dc) + "|" + clean(flatten(ch))[:200]))
    return res


def _route_boxes(s, boxes):
    for k, v in boxes:
        if k == "example": s["examples"].append(v)
        elif k == "xref": s["xrefs"].extend(v)
        elif k == "note": s["notes"].append(v.get("text") or json.dumps(v, ensure_ascii=False))
        elif k == "info": s["infos"].append(v)
        elif k == "antonym": s["antonyms"].append(v)
        elif k == "lang-source": s["langs"].append(v)
        elif k == "graphic": s["graphics"].append(v)
        else: s["other"].append(k)


def _walk(n):
    if isinstance(n, dict):
        yield n
        for v in n.values():
            yield from _walk(v)
    elif isinstance(n, list):
        for v in n:
            yield from _walk(v)


def _forms_sig(node):
    """Exact canonical form-node signature (raw JSON)."""
    return json.dumps(node, ensure_ascii=False, sort_keys=True)


def _forms_sig_old(node):
    """Canonical text summary of forms table: rows of [row-label, cell classes/text]."""
    rows = []
    def table_walk(n):
        if isinstance(n, dict):
            if n.get("tag") == "tr":
                cells = []
                for c in as_list(n.get("content")):
                    if isinstance(c, dict):
                        cls = (c.get("data") or {}).get("class")
                        cells.append({"tag": c.get("tag"), "cls": cls,
                                      "txt": clean(flatten(c.get("content")))[:120],
                                      "title": c.get("title")})
                rows.append(cells)
                return
            for v in n.values(): table_walk(v)
        elif isinstance(n, list):
            for v in n: table_walk(v)
    table_walk(node)
    return json.dumps(rows, ensure_ascii=False, sort_keys=True)


def sig_hash(x):
    return hashlib.sha1(json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def classify(oe, ne):
    o = extract(oe); n = extract(ne)
    issues = set()
    detail = {}
    if o["redirect"] != n["redirect"]:
        return ["kind-change"], detail
    if o["redirect"]:
        if o["redirect_info"] != n["redirect_info"]:
            return ["redirect-target"], detail
        return [], detail
    # structure
    og, ng = o["groups"], n["groups"]
    ocounts = [len(g["senses"]) for g in og]
    ncounts = [len(g["senses"]) for g in ng]
    if len(og) != len(ng) or ocounts != ncounts:
        issues.add("structure")
        detail["old_groups"] = ocounts
        detail["new_groups"] = ncounts
        # still compare pos codes flattened
    # group pos codes
    opos = [g["pos"] for g in og]
    npos = [g["pos"] for g in ng]
    if opos != npos:
        issues.add("pos")
        detail["old_pos"] = opos
        detail["new_pos"] = npos
    # per-sense comparisons when counts align
    if len(og) == len(ng) and ocounts == ncounts:
        for gi, (a, b) in enumerate(zip(og, ng)):
            for si, (x, y) in enumerate(zip(a["senses"], b["senses"])):
                tag = f"g{gi}s{si}"
                if x["spans"] != y["spans"]:
                    issues.add("sense-span")
                if x["glosses"] != y["glosses"]:
                    issues.add("gloss")
                    detail.setdefault("gloss", []).append(tag)
                if x["notes"] != y["notes"]:
                    issues.add("note")
                    detail.setdefault("note", []).append(tag)
                # examples
                ox = {ex["src"]: ex for ex in x["examples"]}
                nx = {ex["src"]: ex for ex in y["examples"]}
                added = [s for s in nx if s not in ox]
                removed = [s for s in ox if s not in nx]
                if added: issues.add("ex-added"); detail.setdefault("ex_added", []).append(tag + ":" + ",".join(added))
                if removed: issues.add("ex-removed"); detail.setdefault("ex_removed", []).append(tag + ":" + ",".join(removed))
                for s in nx:
                    if s in ox:
                        if ox[s]["jp"] != nx[s]["jp"]:
                            issues.add("ex-jp-changed"); detail.setdefault("ex_jp", []).append(f"{tag}:{s}")
                        elif ox[s]["en"] != nx[s]["en"]:
                            issues.add("ex-en-only"); detail.setdefault("ex_en", []).append(f"{tag}:{s}")
                if [ex["src"] for ex in x["examples"]] != [ex["src"] for ex in y["examples"]]:
                    issues.add("ex-order")
                # xrefs
                oxr = {(t, g2): h for t, h, g2 in x["xrefs"]}
                nxr = {(t, g2): h for t, h, g2 in y["xrefs"]}
                if oxr != nxr:
                    issues.add("xref")
                    detail.setdefault("xref", []).append(tag)
                # antonyms
                if x["antonyms"] != y["antonyms"]:
                    issues.add("antonym"); detail.setdefault("antonym", []).append(tag)
                if x["infos"] != y["infos"]:
                    issues.add("info-gloss"); detail.setdefault("info", []).append(tag)
                if x["langs"] != y["langs"]:
                    issues.add("lang-source"); detail.setdefault("lang", []).append(tag)
                if x["graphics"] != y["graphics"]:
                    issues.add("graphic"); detail.setdefault("graphic", []).append(tag)
                if x["other"] != y["other"]:
                    issues.add("other"); detail.setdefault("other", []).append(tag)
    if o["forms"] != n["forms"]:
        issues.add("forms-changed")
    if o["attribution"] != n["attribution"]:
        issues.add("attribution")
    if o["top_other"] != n["top_other"]:
        issues.add("top-other")
    if o["layout"] != n["layout"]:
        issues.add("layout")
    return sorted(issues), detail


def main():
    rows = [json.loads(l) for l in open(f"{D}/changed.jsonl", encoding="utf-8") if l.strip()]
    by_old = collections.defaultdict(list)
    for r in rows:
        by_old[r["old_b"]].append(r)
    zo, zn = zipfile.ZipFile(OLD), zipfile.ZipFile(NEW)
    new_cache = {}
    pairs = []
    for bn in bnames(zo):
        ob = int(re.search(r"\d+", bn).group(0))
        if ob not in by_old: continue
        oarr = json.loads(zo.read(bn))
        for r in by_old[ob]:
            nb = r["b"]
            if nb not in new_cache:
                if len(new_cache) > 12: new_cache.clear()
                new_cache[nb] = json.loads(zn.read(f"term_bank_{nb}.json"))
            ne = new_cache[nb][r["i"]]
            oe = oarr[r["old_i"]]
            if oe[5] != ne[5]:
                pairs.append((r, oe, ne))
    print("defs-changed pairs:", len(pairs))
    combo = collections.Counter()
    out = []
    for r, oe, ne in pairs:
        iss, det = classify(oe, ne)
        combo[tuple(iss)] += 1
        out.append({"b": r["b"], "i": r["i"], "old_b": r["old_b"], "old_i": r["old_i"],
                    "t": r["t"], "r": r["r"], "s": r["s"], "issues": iss, "detail": det,
                    "redirect": extract(ne)["redirect"]})
    json.dump(out, open("/home/renren/.hermes/cache/scratch/jitendex_analysis/defs_diff.json", "w"), ensure_ascii=False)
    print("\n== issue combos ==")
    for c, n in combo.most_common(60):
        print(f"{n:>6}  {c}")
    # aggregate issue presence
    agg = collections.Counter()
    for x in out:
        for i in x["issues"]:
            agg[i] += 1
    print("\n== issue presence ==")
    for k, v in agg.most_common():
        print(f"{v:>6}  {k}")


if __name__ == "__main__":
    main()
