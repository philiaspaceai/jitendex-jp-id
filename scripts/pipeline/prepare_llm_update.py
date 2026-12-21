#!/usr/bin/env python3
"""prepare_llm_update.py — siapkan tasks.jsonl + bundle + brief khusus task LLM (draft-new/structure/edit).

Pakai:
  python3 scripts/pipeline/prepare_llm_update.py --update-dir work/updates/2026.11.23.0 \
      --new-zip work/upstream/jitendex-new.zip --project-dir .
"""
import argparse, json, os, re, sys, time, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts", "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "update"))
import fetch_entry as FE  # noqa: E402
import chunk_brief as CB  # noqa: E402
import change_detect as CD  # noqa: E402


def bnames(z):
    return sorted([n for n in z.namelist() if re.match(r"term_bank_\d+\.json$", n)],
                  key=lambda n: int(re.search(r"\d+", n).group(0)))


def delta_lines(eo, en):
    """Ringkasan perubahan EN (utk task draft-edit)."""
    try:
        o = CD.extract(eo); n = CD.extract(en)
    except Exception:  # noqa: BLE001
        return ["(gagal membandingkan struktur lama/baru — baca brief baru)"]
    lines = []
    if o.get("redirect") or n.get("redirect"):
        return ["(redirect)"]
    og, ng = o["groups"], n["groups"]
    oc = [len(g["senses"]) for g in og]; nc = [len(g["senses"]) for g in ng]
    if len(og) != len(ng) or oc != nc:
        lines.append("STRUKTUR berubah: %s -> %s (pakai kerangka brief baru)" % (oc, nc))
        return lines
    for gi, (ga, gb) in enumerate(zip(og, ng)):
        if ga["pos"] != gb["pos"]:
            lines.append("g%d pos berubah: %s -> %s" % (gi + 1, ga["pos"], gb["pos"]))
        for si, (sa, sb) in enumerate(zip(ga["senses"], gb["senses"])):
            tag = "g%ds%d" % (gi + 1, si + 1)
            if sa["glosses"] != sb["glosses"]:
                lines.append("%s gloss EN: %s -> %s" % (tag, sa["glosses"], sb["glosses"]))
            if sa["xrefs"] != sb["xrefs"]:
                ot = {t: g for t, h, g in sa["xrefs"]}; nt = {t: g for t, h, g in sb["xrefs"]}
                for t in nt:
                    if t not in ot: lines.append("%s xref BARU: %s (%s)" % (tag, t, nt[t]))
                    elif ot[t] != nt[t]: lines.append("%s xref gloss: %s: %r -> %r" % (tag, t, ot[t], nt[t]))
                for t in ot:
                    if t not in nt: lines.append("%s xref HAPUS: %s" % (tag, t))
            oex = {e["src"]: e for e in sa["examples"]}; nex = {e["src"]: e for e in sb["examples"]}
            if set(nex) - set(oex): lines.append("%s contoh BARU: %s" % (tag, sorted(set(nex) - set(oex))))
            if set(oex) - set(nex): lines.append("%s contoh HAPUS: %s" % (tag, sorted(set(oex) - set(nex))))
            for k in set(oex) & set(nex):
                if oex[k]["jp"] != nex[k]["jp"]: lines.append("%s contoh %s teks JP berubah" % (tag, k))
                elif oex[k]["en"] != nex[k]["en"]: lines.append("%s contoh %s teks EN berubah (terjemahan ID tidak perlu diubah)" % (tag, k))
            if sa["notes"] != sb["notes"]: lines.append("%s note: %s -> %s" % (tag, sa["notes"][:1], sb["notes"][:1]))
            if sa["infos"] != sb["infos"]: lines.append("%s info-gloss berubah" % tag)
            if sa["antonyms"] != sb["antonyms"]: lines.append("%s antonim berubah" % tag)
            if sa["spans"] != sb["spans"]: lines.append("%s span/tag sense berubah: %s -> %s" % (tag, sa["spans"], sb["spans"]))
        if not lines:
            pass
    if o.get("forms") != n.get("forms"):
        lines.append("forms (tabel bentuk) berubah — builder menyalin otomatis dari sumber baru")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--update-dir", required=True)
    ap.add_argument("--new-zip", required=True)
    ap.add_argument("--project-dir", required=True)
    ap.add_argument("--bank-mod", type=int, default=1)
    ap.add_argument("--bank-rem", type=int, default=0)
    a = ap.parse_args()
    D = a.update_dir
    tasks = [json.loads(l) for l in open(os.path.join(D, "classified.jsonl"), encoding="utf-8") if l.strip()]
    llm = [r for r in tasks if r["kind"] in ("draft-new", "draft-structure", "draft-edit")]
    print("LLM tasks:", len(llm), "shard", a.bank_rem, "/", a.bank_mod, flush=True)
    os.makedirs(os.path.join(D, "bundles"), exist_ok=True)
    os.makedirs(os.path.join(D, "briefs"), exist_ok=True)
    zn = zipfile.ZipFile(a.new_zip)
    zo_old = zipfile.ZipFile(os.path.join(a.project_dir, "dictionaries", "snapshots", "jitendex-2026.06.06.0.zip"))
    by_b = {}
    for r in llm:
        by_b.setdefault(r["b"], []).append(r)
    t0 = time.time()
    n = 0
    if True:
        for bn in bnames(zn):
            b = int(re.search(r"\d+", bn).group(0))
            if b % a.bank_mod != a.bank_rem:
                continue
            if b not in by_b: continue
            arr = json.loads(zn.read(bn))
            for r in by_b[b]:
                e = arr[r["i"]]
                tag = f"bank{b}_{r['i']:04d}"
                bp = os.path.join(D, "bundles", f"bank{b}", f"{r['i']:04d}_bundle.json")
                brp = os.path.join(D, "briefs", f"{tag}.txt")
                if os.path.exists(bp) and os.path.exists(brp):
                    n += 1
                    continue
                if (e[0], e[1], e[6]) != (r["t"], r["r"], r["s"]):
                    print("WARN identity mismatch", b, r["i"], e[0], r["t"], flush=True)
                refs = None
                if r.get("old_b") is not None:
                    p = os.path.join(a.project_dir, "work", "fetch", f"bank{r['old_b']}", f"{r['old_i']:04d}_bundle.json")
                    if os.path.exists(p):
                        try:
                            refs = json.load(open(p, encoding="utf-8")).get("refs")
                        except Exception:  # noqa: BLE001
                            refs = None
                if refs is None:
                    fetched = FE.fetch(e[0], e[1] or None)
                    refs = fetched.get("refs") or {}
                    FE._BANK_CACHE.clear()
                bundle = {"term": e[0], "reading": e[1] or "",
                          "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                          "en": {"bank": f"term_bank_{b}.json", "entry_raw": e,
                                 "summary": FE.extract_en_entry(e), "xref_pairs": FE.xref_gloss_map(e)},
                          "refs": refs}
                bd = os.path.join(D, "bundles", f"bank{b}")
                os.makedirs(bd, exist_ok=True)
                json.dump(bundle, open(os.path.join(bd, f"{r['i']:04d}_bundle.json"), "w", encoding="utf-8"), ensure_ascii=False)
                # brief
                head = []
                head.append(f"# TASK {r['kind']} | bank {b} idx {r['i']} | {e[0]}" + (f" ({e[1]})" if e[1] else ""))
                if r.get("old_b") is not None:
                    head.append("# draft lama: " + os.path.join(a.project_dir, "work", "bank" + str(r["old_b"]), f"{r['old_i']:04d}_draft.json"))
                if r["kind"] == "draft-edit" and r.get("old_b") is not None:
                    try:
                        eo = json.loads(zo_old.read(f"term_bank_{r['old_b']}.json"))[r["old_i"]]
                    except Exception:  # noqa: BLE001
                        eo = None
                    if eo is not None:
                        dl = delta_lines(eo, e)
                        if dl:
                            head.append("# PERUBAHAN dari sumber lama (terapkan ke draft lama; bagian lain dipertahankan):")
                            for x in dl: head.append("#  - " + x)
                txt = "\n".join(head) + "\n" + "\n".join(CB.brief_entry(r["i"], e[0], e[1] or "", bundle))
                open(os.path.join(D, "briefs", f"bank{b}_{r['i']:04d}.txt"), "w", encoding="utf-8").write(txt)
                n += 1
            if n % 200 < len(by_b[b]):
                print(f"  {n}/{len(llm)} ({time.time()-t0:.0f}s)", flush=True)
    print(json.dumps({"tasks": n, "seconds": round(time.time() - t0, 1)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
