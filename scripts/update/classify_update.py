#!/usr/bin/env python3
"""classify_update.py — klasifikasikan diff Jitendex (changed/added/removed) menjadi jenis tugas update.

Keluaran di <out>:
  classified.jsonl    {"b","i","t","r","s","kind","old_b","old_i","issues"}
                      kind: draft-new | draft-structure | draft-edit | rebuild | redirect | patch-fields
  identity_fix.jsonl  {"old_b","old_i","b","i","t","r","s","also_changed"}
  classify_report.json

Pakai:
  python3 scripts/update/classify_update.py \
      --old-zip dictionaries/snapshots/jitendex-2026.06.06.0.zip \
      --new-zip work/upstream/jitendex-new.zip \
      --old-manifest upstream/manifest.jsonl.gz --new-manifest work/upstream/manifest.jsonl.gz \
      --base-zip work/base/jitendex-jp-id.zip --update-dir work/updates/2026.11.23.0
"""
import argparse, collections, gzip, json, os, re, sys, zipfile


def bnames(z):
    return sorted([n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)],
                  key=lambda n: int(re.search(r"\d+", n).group(0)))


def is_redirect(e):
    defs = e[5] if len(e) > 5 else None
    if isinstance(defs, list) and defs and isinstance(defs[0], dict):
        c = defs[0].get("content")
        return isinstance(c, dict) and (c.get("data") or {}).get("content") == "redirect-glossary"
    return False


def load_jsonl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old-zip", required=True)
    ap.add_argument("--new-zip", required=True)
    ap.add_argument("--old-manifest", required=True)
    ap.add_argument("--new-manifest", required=True)
    ap.add_argument("--base-zip", required=True)
    ap.add_argument("--update-dir", required=True)
    a = ap.parse_args()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import change_detect as CD

    D = a.update_dir
    changed = load_jsonl(os.path.join(D, "changed.jsonl"))
    added = load_jsonl(os.path.join(D, "added.jsonl"))
    removed = load_jsonl(os.path.join(D, "removed.jsonl"))
    report = {"changed": len(changed), "added": len(added), "removed": len(removed)}

    # ---- old manifest compact ----
    old_rows = []
    op = gzip.open if a.old_manifest.endswith(".gz") else open
    with op(a.old_manifest, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line); old_rows.append((r["b"], r["i"], r["t"], r["r"], r["s"]))
    report["old_manifest_rows"] = len(old_rows)

    # ---- base identity mismatch vs old manifest ----
    old_by_b = collections.defaultdict(list)
    for b, i, t, r, s in old_rows:
        old_by_b[b].append((t, r, s))
    old_cnt = {b: collections.Counter(v) for b, v in old_by_b.items()}
    zb = zipfile.ZipFile(a.base_zip)
    mism = []
    for bn in bnames(zb):
        b = int(re.search(r"\d+", bn).group(0))
        arr = json.loads(zb.read(bn))
        bc = collections.Counter((e[0], e[1], e[6]) for e in arr)
        oc = old_cnt.get(b, collections.Counter())
        extra = list((bc - oc).elements()); missing = list((oc - bc).elements())
        used = [False] * len(missing)
        for e in extra:
            hit = None
            for j, m in enumerate(missing):
                if not used[j] and m[2] == e[2]:
                    hit = j; break
            if hit is not None:
                used[hit] = True
                mism.append((b, e, missing[hit]))
        for j, m in enumerate(missing):
            if not used[j]:
                mism.append((b, None, m))
    report["base_mismatch"] = len(mism)
    report["base_mismatch_src_none"] = sum(1 for x in mism if x[1] is None)

    need_ids = set()
    for _, e, src in mism:
        if e: need_ids.add(e)
        if src: need_ids.add(src)
    old_slot = {}
    for b, i, t, r, s in old_rows:
        k = (t, r, s)
        if k in need_ids and k not in old_slot:
            old_slot[k] = (b, i)
    new_present = collections.defaultdict(list)
    npf = gzip.open if a.new_manifest.endswith(".gz") else open
    with npf(a.new_manifest, "rt", encoding="utf-8") as f:
        for line in f:
            if not line.strip(): continue
            r = json.loads(line); k = (r["t"], r["r"], r["s"])
            if k in need_ids:
                new_present[k].append((r["b"], r["i"]))
    changed_ids = {(r["t"], r["r"], r["s"]) for r in changed}
    ident_fix = []
    stat = collections.Counter()
    for bank, base_id, src_id in mism:
        if base_id is None:
            stat["base_none"] += 1; continue
        if src_id is None:
            stat["src_none"] += 1; continue
        if src_id in new_present and old_slot.get(src_id):
            nb, ni = new_present[src_id][0]
            ob, oi = old_slot[src_id]
            ident_fix.append({"old_b": ob, "old_i": oi, "b": nb, "i": ni,
                              "t": src_id[0], "r": src_id[1], "s": src_id[2],
                              "also_changed": src_id in changed_ids})
            stat["identity_fix"] += 1
        elif base_id in new_present:
            stat["renamed_to_base_in_new"] += 1
        else:
            stat["neither_in_new"] += 1
    report["identity"] = dict(stat)
    report["identity_also_changed"] = sum(1 for x in ident_fix if x["also_changed"])

    # ---- classify changed ----
    content = {"gloss", "xref", "note", "info-gloss", "antonym", "ex-added", "ex-removed", "ex-jp-changed"}
    kinds = collections.Counter(); issue_counts = collections.Counter(); sub = collections.Counter()
    out = []
    by_old_b = collections.defaultdict(list)
    for r in changed: by_old_b[r["old_b"]].append(r)
    zo, zn = zipfile.ZipFile(a.old_zip), zipfile.ZipFile(a.new_zip)
    cache = {}
    for bn in bnames(zo):
        ob = int(re.search(r"\d+", bn).group(0))
        if ob not in by_old_b: continue
        oarr = json.loads(zo.read(bn))
        for r in by_old_b[ob]:
            nb = r["b"]
            if nb not in cache:
                if len(cache) >= 3: cache.clear()
                cache[nb] = json.loads(zn.read(f"term_bank_{nb}.json"))
            en = cache[nb][r["i"]]; eo = oarr[r["old_i"]]
            row = {"b": r["b"], "i": r["i"], "t": r["t"], "r": r["r"], "s": r["s"],
                   "old_b": r["old_b"], "old_i": r["old_i"]}
            if eo[5] == en[5]:
                kind = "patch-fields"
                row["issues"] = ["score" if eo[2] == en[2] and eo[3] == en[3] else "tags/rules"]
            elif is_redirect(eo) and is_redirect(en):
                kind = "redirect"; row["issues"] = ["redirect"]
            else:
                issues, det = CD.classify(eo, en)
                row["issues"] = issues
                for it in issues: issue_counts[it] += 1
                if "structure" in issues:
                    kind = "draft-structure"
                elif set(issues) & content:
                    kind = "draft-edit"
                elif "redirect-target" in issues:
                    kind = "redirect"
                else:
                    kind = "rebuild"
                    if issues: sub[tuple(issues)] += 1
            row["kind"] = kind
            kinds[kind] += 1
            out.append(row)
    # ---- classify added ----
    by_b = collections.defaultdict(list)
    for r in added: by_b[r["b"]].append(r)
    for bn in bnames(zn):
        b = int(re.search(r"\d+", bn).group(0))
        if b not in by_b: continue
        arr = json.loads(zn.read(bn))
        for r in by_b[b]:
            e = arr[r["i"]]
            kind = "redirect" if is_redirect(e) else "draft-new"
            kinds[kind] += 1
            out.append({"b": b, "i": r["i"], "t": r["t"], "r": r["r"], "s": r["s"],
                        "old_b": None, "old_i": None, "kind": kind, "issues": []})
    # write
    with open(os.path.join(D, "classified.jsonl"), "w", encoding="utf-8") as f:
        for r in out: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(D, "identity_fix.jsonl"), "w", encoding="utf-8") as f:
        for r in ident_fix: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    report["kinds"] = dict(kinds)
    report["issue_counts"] = dict(issue_counts)
    report["rebuild_subsets"] = {str(k): v for k, v in sub.most_common()}
    with open(os.path.join(D, "classify_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
