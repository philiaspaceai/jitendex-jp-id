#!/usr/bin/env python3
"""mechanical_build.py — bangun entri built utk task non-LLM (patch field / rebuild / redirect / identity-fix).

Masukan: <update-dir>/{classified.jsonl,identity_fix.jsonl}; zip sumber baru; zip base;
draft lama di <work-dir>/bank<old_b>/<old_i:04d>_draft.json.
Keluaran: <out>/bank<b>_<i:04d>.json (isi [entry]) di koordinat sumber baru.

Pakai:
  python3 scripts/update/mechanical_build.py --update-dir work/updates/2026.11.23.0 \
      --old-zip dictionaries/snapshots/jitendex-2026.06.06.0.zip \
      --new-zip work/upstream/jitendex-new.zip --base-zip work/base/jitendex-jp-id.zip \
      --work-dir . --out work/updates/2026.11.23.0/built
"""
import argparse, collections, json, os, re, sys, zipfile


def bnames(z):
    return sorted([n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)],
                  key=lambda n: int(re.search(r"\d+", n).group(0)))


def load_jsonl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--update-dir", required=True)
    ap.add_argument("--old-zip", required=True)
    ap.add_argument("--new-zip", required=True)
    ap.add_argument("--base-zip", required=True)
    ap.add_argument("--work-dir", required=True, help="folder proyek yg berisi bank<N>/<i>_draft.json")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    sys.path.insert(0, os.path.join(ROOT, "scripts", "pipeline"))
    import entry_builder as EB
    import fetch_entry as FE

    D = a.update_dir
    tasks = load_jsonl(os.path.join(D, "classified.jsonl"))
    idfix = load_jsonl(os.path.join(D, "identity_fix.jsonl"))
    classified = {(r["b"], r["i"]): r for r in tasks}
    llm_kinds = {"draft-new", "draft-structure", "draft-edit"}
    llm_slots = {(r["b"], r["i"]) for r in tasks if r["kind"] in llm_kinds}

    # identity-fix: skip slots yang akan dibuat LLM; sisanya rebuild dgn identitas sumber
    idfix_use = [x for x in idfix if (x["b"], x["i"]) not in llm_slots]
    idfix_slots = {(x["b"], x["i"]) for x in idfix_use}

    os.makedirs(a.out, exist_ok=True)
    tagmap = EB.load_tsv(os.path.join(ROOT, "docs", "tag-map.tsv"))

    def translate_tags(tags):
        if not tags:
            return tags
        out = []
        for tok in tags.split(" "):
            key = tok.replace("\xa0", " ")
            ent = tagmap.get(key)
            if ent:
                val = ent[0]
                out.append(val.replace(" ", "\xa0") if " " in val else val)
            else:
                out.append(tok)
        return " ".join(out)

    counts = collections.Counter(); errors = []
    zn = zipfile.ZipFile(a.new_zip)
    new_banks = {}

    def get_new_bank(b):
        if b not in new_banks:
            if len(new_banks) >= 3: new_banks.clear()
            new_banks[b] = json.loads(zn.read(f"term_bank_{b}.json"))
        return new_banks[b]

    # ---- 1) patch-fields ----
    patch = [r for r in tasks if r["kind"] == "patch-fields" and (r["b"], r["i"]) not in idfix_slots]
    want = {(r["t"], r["r"], r["s"]) for r in patch}
    slots = collections.defaultdict(list)
    if want:
        zb = zipfile.ZipFile(a.base_zip)
        for bn in bnames(zb):
            bno = int(re.search(r"\d+", bn).group(0))
            arr = json.loads(zb.read(bn))
            for i, e in enumerate(arr):
                k = (e[0], e[1], e[6])
                if k in want:
                    slots[k].append((bno, i))
        # assign slots
        assign = {}
        for r in patch:
            k = (r["t"], r["r"], r["s"])
            if not slots.get(k):
                errors.append({"kind": "patch-fields", "err": "no base slot", "t": r["t"], "i": r["i"]}); continue
            assign[(r["b"], r["i"])] = slots[k].pop(0)
        # group by base bank lalu proses berurutan
        by_bb = collections.defaultdict(list)
        for (nb, ni), (bb, bi) in assign.items():
            by_bb[bb].append(((nb, ni), bi))
        for bb, items in by_bb.items():
            arr = json.loads(zb.read(f"term_bank_{bb}.json"))
            for (nb, ni), bi in items:
                base_e = arr[bi]
                r = classified[(nb, ni)]
                ne = get_new_bank(nb)[ni]
                if (ne[0], ne[1], ne[6]) != (r["t"], r["r"], r["s"]):
                    errors.append({"kind": "patch-fields", "err": "new identity mismatch", "b": nb, "i": ni}); continue
                e = [base_e[0], base_e[1], translate_tags(ne[2]) or ne[2], ne[3], ne[4],
                     base_e[5], base_e[6], ""]
                json.dump([e], open(os.path.join(a.out, f"bank{nb}_{ni:04d}.json"), "w", encoding="utf-8"), ensure_ascii=False)
                counts["patch-fields"] += 1
        # sisa slot tak terpakai (harusnya 0)
        left = sum(len(v) for v in slots.values())
        if left: errors.append({"kind": "patch-fields", "err": f"unused base slots {left}"})

    # ---- 2) rebuild / redirect / identity-fix ----
    rows = []
    for r in tasks:
        if r["kind"] == "rebuild" and (r["b"], r["i"]) not in idfix_slots:
            rows.append((r, "rebuild"))
        elif r["kind"] == "redirect":
            rows.append((r, "redirect"))
    for x in idfix_use:
        rows.append((x, "identity-fix"))
    rows.sort(key=lambda t: (t[0]["b"], t[0]["i"]))
    cur_b = None
    for r, mode in rows:
        b, i = r["b"], r["i"]
        if b != cur_b:
            cur_b = b
            arr = get_new_bank(b)
        arr = get_new_bank(b)
        e = arr[i]
        if (e[0], e[1], e[6]) != (r["t"], r["r"], r["s"]):
            errors.append({"kind": mode, "err": "source identity mismatch", "b": b, "i": i,
                           "want": [r["t"], r["r"], r["s"]], "got": [e[0], e[1], e[6]]})
            continue
        summary = FE.extract_en_entry(e)
        bundle = {"term": e[0], "reading": e[1], "en": {"bank": f"term_bank_{b}.json", "entry_raw": e,
                                                        "summary": summary, "xref_pairs": FE.xref_gloss_map(e)}}
        if mode in ("rebuild", "identity-fix"):
            dp = os.path.join(a.work_dir, f"bank{r['old_b']}", f"{r['old_i']:04d}_draft.json")
            if not os.path.exists(dp):
                errors.append({"kind": mode, "err": "old draft missing", "b": b, "i": i, "path": dp}); continue
            draft = json.load(open(dp, encoding="utf-8"))
            gs = summary.get("groups", [])
            dg = draft.get("groups", [])
            d_total = sum(len(g.get("senses", [])) for g in dg)
            s_total = sum(len(g.get("senses", [])) for g in gs)
            # Draft produksi boleh punya sense LEBIH banyak dari sumber (rekonstruksi 4 kamus).
            # Yang tidak boleh: draft kurang sense dari sumber (defisit gate).
            if d_total < s_total:
                errors.append({"kind": mode, "err": f"draft sense deficit {d_total} vs {s_total}",
                               "b": b, "i": i, "t": e[0]}); continue
            draft = json.loads(json.dumps(draft))  # copy
            dg = draft.get("groups", [])
            draft["term"] = e[0]
            draft["reading"] = e[1]
            if len(gs) == len(dg):
                for gi, g in enumerate(dg):
                    g["pos"] = [p["code"] for p in gs[gi].get("pos", []) if p.get("code")]
            else:
                counts["warn:group-count-diff"] += 1
            try:
                bb = EB.Builder(bundle, draft)
                ent = bb.finish(bb.build())
            except Exception as ex:  # noqa: BLE001
                errors.append({"kind": mode, "err": f"builder {type(ex).__name__}: {ex}", "b": b, "i": i, "t": e[0]}); continue
        else:  # redirect
            draft = {"term": e[0], "reading": e[1] or "", "concept": "dialihkan", "kanji_box": None, "groups": []}
            try:
                bb = EB.Builder(bundle, draft)
                ent = bb.finish(bb.build())
            except Exception as ex:  # noqa: BLE001
                errors.append({"kind": mode, "err": f"builder {type(ex).__name__}: {ex}", "b": b, "i": i, "t": e[0]}); continue
        if ent[0] != e[0] or (ent[1] or "") != (e[1] or "") or ent[6] != e[6]:
            errors.append({"kind": mode, "err": "built identity mismatch", "b": b, "i": i,
                           "built": [ent[0], ent[1], ent[6]], "src": [e[0], e[1], e[6]]}); continue
        json.dump([ent], open(os.path.join(a.out, f"bank{b}_{i:04d}.json"), "w", encoding="utf-8"), ensure_ascii=False)
        counts[mode] += 1

    json.dump(errors, open(os.path.join(D, "mechanical_errors.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"built": dict(counts), "errors": len(errors), "errors_sample": errors[:5]}, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
