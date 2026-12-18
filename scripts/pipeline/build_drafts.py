#!/usr/bin/env python3
"""build_drafts.py — ubah draft JSON hasil agent menjadi entri built untuk merge.

Draft diletakkan di --drafts dengan nama `bank<b>_<i:04d>.json` (bentuk = draft-spec).
Task redirect tidak butuh draft (otomatis).
Keluaran: <out>/bank<b>_<i:04d>.json (isi [entry]) siap dipakai merge_into_zip.py.

Pakai:
  python3 scripts/pipeline/build_drafts.py --workdir work/updates/<rev> \
      --drafts work/updates/<rev>/drafts --out work/updates/<rev>/built
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts", "pipeline"))
import entry_builder as EB  # noqa: E402


def structure_ok(d, summary):
    gs = summary.get("groups", [])
    dg = d.get("groups")
    if not isinstance(dg, list) or len(dg) != len(gs):
        return False, f"jumlah grup {len(dg) if isinstance(dg, list) else None} != {len(gs)}"
    for gi, g in enumerate(gs):
        want = len(g.get("senses", []))
        got = len(dg[gi].get("senses", [])) if isinstance(dg[gi], dict) else None
        if got != want:
            return False, f"grup {gi+1}: sense {got} != {want}"
    return True, ""


def examples_ok(d, summary):
    ok_src = {str(x.get("src")) for x in (summary.get("examples_all") or []) if x.get("src")}
    for g in d.get("groups", []):
        for s in g.get("senses", []):
            for ex in (s.get("examples") or []):
                if str(ex.get("src")) not in ok_src:
                    return False
                if not str(ex.get("id", "")).strip():
                    return False
            if not s.get("glosses"):
                return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--drafts", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    errors = []
    n_ok = 0
    tasks = [json.loads(l) for l in open(os.path.join(a.workdir, "tasks.jsonl"), encoding="utf-8") if l.strip()]
    for t in tasks:
        b, i = t["b"], t["i"]
        bp = os.path.join(a.workdir, "bundles", f"bank{b}", f"{i:04d}_bundle.json")
        bundle = json.load(open(bp, encoding="utf-8"))
        if t["kind"] == "redirect":
            draft = {"term": t["t"], "reading": t.get("r") or "", "concept": "dialihkan",
                     "kanji_box": None, "groups": []}
        else:
            dp = os.path.join(a.drafts, f"bank{b}_{i:04d}.json")
            if not os.path.exists(dp):
                errors.append({"b": b, "i": i, "t": t["t"], "err": "draft tidak ada"})
                continue
            try:
                draft = json.load(open(dp, encoding="utf-8"))
            except Exception as e:  # noqa: BLE001
                errors.append({"b": b, "i": i, "t": t["t"], "err": f"JSON invalid: {e}"})
                continue
            summary = (bundle.get("en") or {}).get("summary") or {}
            ok, msg = structure_ok(draft, summary)
            if not ok:
                errors.append({"b": b, "i": i, "t": t["t"], "err": "struktur: " + msg})
                continue
            if not examples_ok(draft, summary):
                errors.append({"b": b, "i": i, "t": t["t"], "err": "glosses/examples invalid"})
                continue
        try:
            bb = EB.Builder(bundle, draft)
            ent = bb.finish(bb.build())
        except Exception as e:  # noqa: BLE001
            errors.append({"b": b, "i": i, "t": t["t"], "err": f"builder: {type(e).__name__} {e}"})
            continue
        with open(os.path.join(a.out, f"bank{b}_{i:04d}.json"), "w", encoding="utf-8") as f:
            json.dump([ent], f, ensure_ascii=False)
        n_ok += 1
    json.dump(errors, open(os.path.join(a.workdir, "build_errors.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"ok": n_ok, "errors": len(errors), "total": len(tasks)}, ensure_ascii=False))
    if errors:
        print("ERROR contoh:", errors[:5], file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
