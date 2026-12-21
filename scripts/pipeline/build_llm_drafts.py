#!/usr/bin/env python3
"""build_llm_drafts.py — build draft LLM (new/structure/edit) menjadi built entry utk merge.

Berbeda dari build_drafts.py (strict structure_ok), script ini mengikuti pola produksi:
  - draft wajib punya gloss tiap sense & contoh src valid;
  - jumlah sense draft >= jumlah sense sumber (gate menolak defisit; kelebihan sense dari
    rekonstruksi 4 kamus diperbolehkan).
Keluaran: <out>/bank<b>_<i:04d>.json ([entry]); error ke <update-dir>/build_llm_errors.json.

Pakai:
  python3 scripts/pipeline/build_llm_drafts.py --update-dir work/updates/2026.11.23.0 \
      --drafts work/updates/2026.11.23.0/drafts --out work/updates/2026.11.23.0/built
"""
import argparse, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts", "pipeline"))
import entry_builder as EB  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--update-dir", required=True)
    ap.add_argument("--drafts", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default=None, help="opsional: file daftar bank_index (satu per baris) utk dibuild")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tasks = [json.loads(l) for l in open(os.path.join(a.update_dir, "tasks.jsonl"), encoding="utf-8") if l.strip()]
    only = None
    if a.only:
        only = {l.strip() for l in open(a.only) if l.strip()}
    errs = []
    ok = missing = skipped = 0
    for t in tasks:
        b, i = t["b"], t["i"]
        tag = f"bank{b}_{i:04d}"
        if only is not None and tag not in only:
            skipped += 1; continue
        dp = os.path.join(a.drafts, tag + ".json")
        if not os.path.exists(dp):
            missing += 1; continue
        bp = os.path.join(a.update_dir, "bundles", f"bank{b}", f"{i:04d}_bundle.json")
        try:
            bundle = json.load(open(bp, encoding="utf-8"))
            draft = json.load(open(dp, encoding="utf-8"))
        except Exception as ex:  # noqa: BLE001
            errs.append({"b": b, "i": i, "t": t["t"], "err": f"load: {ex}"}); continue
        summary = (bundle.get("en") or {}).get("summary") or {}
        # checks
        gs = summary.get("groups") or []
        dg = draft.get("groups")
        if not isinstance(dg, list):
            errs.append({"b": b, "i": i, "t": t["t"], "err": "groups tidak ada"}); continue
        s_total = sum(len(g.get("senses") or []) for g in gs)
        d_total = sum(len(g.get("senses") or []) for g in dg)
        if d_total < s_total:
            errs.append({"b": b, "i": i, "t": t["t"], "err": f"sense deficit {d_total} < {s_total}"}); continue
        ok_src = {str(x.get("src")) for x in (summary.get("examples_all") or []) if x.get("src")}
        bad = None
        for g in dg:
            for s in (g.get("senses") or []):
                if not s.get("glosses"):
                    bad = "sense tanpa gloss"; break
                for ex in (s.get("examples") or []):
                    if str(ex.get("src")) not in ok_src or not str(ex.get("id", "")).strip():
                        bad = f"contoh invalid src={ex.get('src')}"; break
                if bad: break
            if bad: break
        if bad:
            errs.append({"b": b, "i": i, "t": t["t"], "err": bad}); continue
        try:
            bb = EB.Builder(bundle, draft)
            ent = bb.finish(bb.build())
        except Exception as ex:  # noqa: BLE001
            errs.append({"b": b, "i": i, "t": t["t"], "err": f"builder: {type(ex).__name__}: {ex}"}); continue
        src = (bundle.get("en") or {}).get("entry_raw")
        if src and (ent[0] != src[0] or (ent[1] or "") != (src[1] or "") or ent[6] != src[6]):
            errs.append({"b": b, "i": i, "t": t["t"], "err": f"identity mismatch built={[ent[0], ent[1], ent[6]]} src={[src[0], src[1], src[6]]}"}); continue
        json.dump([ent], open(os.path.join(a.out, tag + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
        ok += 1
    if a.only:
        ename = "build_llm_errors_" + os.path.splitext(os.path.basename(a.only))[0] + ".json"
    else:
        ename = "build_llm_errors.json"
    json.dump(errs, open(os.path.join(a.update_dir, ename), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"ok": ok, "missing_drafts": missing, "errors": len(errs), "skipped": skipped,
                      "total": len(tasks), "errors_sample": errs[:5]}, ensure_ascii=False))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
