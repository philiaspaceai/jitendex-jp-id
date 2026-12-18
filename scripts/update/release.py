#!/usr/bin/env python3
"""release.py — terbitkan rilis baru Jitendex JP-ID di GitHub Releases.

Langkah:
  1. cek `index.json` di root repo (revision harus sama dengan --revision).
  2. cek zip memuat index.json yang sama dengan root.
  3. update `upstream.lock.json` (dictionary.revision, released_at) + `CHANGELOG.md`.
  4. commit + push ke repo.
  5. `gh release create v<revision>` dengan asset zip + index.json.
  6. verifikasi `releases/latest/download/index.json` berisi revision tersebut.

Butuh: GH_TOKEN (token akun pemilik repo) di environment.

Pakai:
  GH_TOKEN=... python3 scripts/update/release.py --revision 2026.12.18.0 \
      --zip dist/jitendex-jp-id.zip --notes-file docs/changelog-2026.12.18.0.md
"""
import argparse
import base64
import datetime
import json
import os
import subprocess
import sys
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_REPO = "philiaspaceai/jitendex-jp-id"


def sh(cmd, env=None, cwd=ROOT):
    print("$", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=cwd, env=env, text=True)
    if r.returncode:
        raise SystemExit(f"command gagal ({r.returncode}): {' '.join(cmd)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--revision", required=True)
    ap.add_argument("--zip", default=os.path.join(ROOT, "dist", "jitendex-jp-id.zip"))
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--notes-file", default=None)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    tok = os.environ.get("GH_TOKEN")
    if not tok and not a.dry_run:
        raise SystemExit("GH_TOKEN belum di-set")

    idx = json.load(open(os.path.join(ROOT, "index.json"), encoding="utf-8"))
    if idx.get("revision") != a.revision:
        raise SystemExit(f"index.json revision {idx.get('revision')} != --revision {a.revision}; jalankan make_index.py dulu")
    with zipfile.ZipFile(a.zip) as z:
        zidx = json.loads(z.read("index.json"))
    if zidx != idx:
        raise SystemExit("index.json di dalam zip != index.json repo (rebuild zip dulu)")

    # provenance
    lockp = os.path.join(ROOT, "upstream.lock.json")
    if os.path.exists(lockp):
        lock = json.load(open(lockp, encoding="utf-8"))
        lock.setdefault("dictionary", {})["revision"] = a.revision
        lock["dictionary"]["released_at"] = datetime.datetime.now().strftime("%Y-%m-%d")
        json.dump(lock, open(lockp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # changelog
    chp = os.path.join(ROOT, "CHANGELOG.md")
    ch = open(chp, encoding="utf-8").read() if os.path.exists(chp) else "# Changelog\n"
    if a.revision not in ch.split("\n")[0:30]:
        notes = open(a.notes_file, encoding="utf-8").read() if a.notes_file else f"Rilis {a.revision}."
        entry = f"\n## {a.revision} — {datetime.date.today().isoformat()}\n\n{notes.strip()}\n"
        ch = ch.replace("\n## ", entry + "\n## ", 1) if "\n## " in ch else ch + entry
        open(chp, "w", encoding="utf-8").write(ch)

    if a.dry_run:
        print("DRY-RUN: selesai (tanpa commit/push/release)")
        return 0

    env = dict(os.environ, GH_TOKEN=tok)
    sh(["git", "add", "-A"], env=env)
    r = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
    if r.returncode:
        sh(["git", "commit", "-m", f"Release v{a.revision}"], env=env)
    # push dengan header token (tidak menulis token ke .git/config)
    auth = base64.b64encode(f"x-access-token:{tok}".encode()).decode()
    sh(["git", "-c", f"http.extraHeader=AUTHORIZATION: basic {auth}", "push", "origin", "HEAD:main"], env=env)

    notes_file = a.notes_file or os.path.join(ROOT, "CHANGELOG.md")
    sh(["gh", "release", "create", f"v{a.revision}", a.zip, os.path.join(ROOT, "index.json"),
        "--repo", a.repo, "--title", f"Jitendex JP-ID {a.revision}", "--notes-file", notes_file], env=env)

    url = f"https://github.com/{a.repo}/releases/latest/download/index.json"
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url + f"?t={int(time.time())}", timeout=30) as r:
                got = json.load(r)
            if got.get("revision") == a.revision:
                print("VERIFIED", url, "revision", got["revision"])
                return 0
            print("menunggu CDN ...", got.get("revision"))
        except Exception as e:  # noqa: BLE001
            print("cek ulang:", e)
        time.sleep(5)
    raise SystemExit("GAGAL verifikasi URL rilis")


if __name__ == "__main__":
    sys.exit(main())
